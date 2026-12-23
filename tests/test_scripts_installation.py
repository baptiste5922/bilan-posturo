"""Tests des scripts d'installation livrés au cabinet (C3-T3a).

`installer-demarrage.ps1` calculait sa racine comme le PARENT de son propre
dossier. Or le paquet le dépose à côté de `serveur\\` et `formulaire\\` : au
premier lancement chez un client, il s'arrêtait sur « serveur\\serveur.py
introuvable ». Le défaut tenait en une ligne, et aucun test ne pouvait le voir :
l'intégration continue ne vérifiait que la syntaxe des `.ps1`, et PowerShell
n'existe pas sur le poste de développement.

Deux classes :

- `RacineDesScriptsDansLePaquet` tourne partout, sans PowerShell. Elle fabrique
  le paquet RÉEL par `outils/faire-paquet.sh`, l'extrait, puis évalue le calcul
  de racine de chaque `.ps1` à l'emplacement où l'archive le livre. La position
  vient de l'archive, pas d'une constante : déplacer un script dans le paquet
  fait rougir le test.
- `ExecutionReelleSousWindows` lance un vrai `powershell.exe`, à sec
  (`-Verifier`), dans un dossier factice. Elle ne tourne que sous Windows.

Depuis C3-T3b, `InstallationSousWindows` installe pour de bon (tâches SYSTEM, règle
de pare-feu) dans un bac à sable : seulement sur un lanceur jetable, signalé par la
variable `BILAN_CI_WINDOWS_JETABLE=1`. Toutes les exécutions réelles passent
`-Python` vers une copie de Python aux droits posés par le test : le Python du
lanceur (sous `C:\\hostedtoolcache`) hérite de `C:\\`, où les utilisateurs
authentifiés modifient, et l'installateur le refuse à raison.

    python3 -m unittest tests.test_scripts_installation
"""

import io
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
import zipfile
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "serveur"))
sys.path.insert(0, str(RACINE / "tests"))

import installation  # noqa: E402
import maj  # noqa: E402
import serveur  # noqa: E402
from test_integration import (  # noqa: E402
    MODULES_VOISINS, cryptography_absente, port_libre, preparer_sandbox)

SCRIPT_INSTALLATION = RACINE / "installer-demarrage.ps1"

OUTILS_DISPONIBLES = all(
    shutil.which(n) is not None for n in ("sh", "zip", "unzip", "git"))


# ---------------------------------------------------------------------------
# Évaluateur de la racine : vocabulaire FERMÉ.
#
# Un évaluateur qui « essaie de comprendre » une ligne qu'il ne connaît pas et
# la laisse passer est un garde-fou qui ne garde rien. Toute forme hors de la
# grammaire ci-dessous fait donc échouer le test, au lieu d'être ignorée.
# ---------------------------------------------------------------------------

class FormeNonReconnue(Exception):
    pass


def _retirer_commentaires(texte):
    """Retire les commentaires d'aide `<# … #>` et les lignes `# …`.

    Seulement les lignes entières : un commentaire en fin de ligne d'affectation
    reste dans l'expression et la rend non reconnue, ce qui est voulu.
    """
    texte = re.sub(r"<#.*?#>", "", texte, flags=re.DOTALL)
    return "\n".join(
        ligne for ligne in texte.splitlines()
        if not ligne.lstrip().startswith("#"))


def _lire_script(chemin):
    # utf-8-sig : le BOM exigé par PortabiliteWindows ne doit pas coller au
    # premier jeton.
    with open(chemin, encoding="utf-8-sig", newline="") as f:
        return f.read()


def _affectations(texte, variable):
    """Toutes les expressions assignées à `$variable`, y compris dans un `if`.

    Les variables PowerShell ne distinguent pas la casse. Un opérateur composé
    (`+=`, …) lève FormeNonReconnue : il dépend de la valeur précédente.
    """
    trouvees = []
    motif = re.compile(
        r"\$" + variable + r"\s*([-+*/%]?)=(?!=)(.*)$",
        re.IGNORECASE | re.MULTILINE)
    for m in motif.finditer(texte):
        if m.group(1):
            raise FormeNonReconnue(
                "opérateur composé sur $" + variable + " : " + m.group(0).strip())
        expression = m.group(2).strip()
        # Une affectation écrite dans un `if (...) { $racine = ... }` sur une
        # seule ligne se termine par l'accolade fermante du bloc.
        if expression.endswith("}"):
            expression = expression[:-1].rstrip()
        trouvees.append(expression)
    return trouvees


def affectations_racine(texte):
    """Les affectations de `$racine`, sous la seule forme que l'évaluateur sait lire.

    `$script:racine =`, `${racine} =`, `Set-Variable -Name racine`,
    `-OutVariable racine` rétabliraient le défaut d'origine sans qu'aucune
    affectation reconnue ne bouge : le mot « racine » est donc refusé partout où
    il n'est pas précédé de `$`. Les formes à portée ou à accolades en ont une
    autre devant (`:`, `{`) ; les lectures `$racine` restent libres.
    """
    # Les noms de commande d'installation.py, LUS dans le module, peuvent porter le mot
    # « racine » (`proteger-racine`) : ce jeton exact, isolé par des blancs, n'est pas
    # une affectation. Rien d'autre n'est toléré.
    for commande in installation.COMMANDES_A_EFFET + installation.COMMANDES_EN_LECTURE:
        if "racine" in commande:
            texte = re.sub(r"(?<=\s)" + re.escape(commande) + r"(?=\s|$)", "", texte)
    for m in re.finditer(r"(?<!\$)racine", texte, re.IGNORECASE):
        ligne = texte[texte.rfind("\n", 0, m.start()) + 1:].split("\n")[0]
        raise FormeNonReconnue(
            "forme non reconnue : « racine » hors de la forme $racine "
            "(étendre l'évaluateur) : " + ligne.strip())
    return _affectations(texte, "racine")


def evaluer_racine(expression, dossier_script, chemin_script):
    """Évalue `expression` comme le ferait PowerShell, dans cette grammaire :

        expr := '(' expr ')'
              | '$PSScriptRoot'
              | '$MyInvocation.MyCommand.Path'
              | 'Split-Path' '-Parent' expr
    """
    reste = expression.strip()

    def refuser():
        raise FormeNonReconnue(
            "forme non reconnue : étendre l'évaluateur (" + expression + ")")

    def lire(reste):
        reste = reste.strip()
        if reste.startswith("("):
            if not reste.endswith(")"):
                refuser()
            return lire(reste[1:-1])
        if reste.lower() == "$psscriptroot":
            return str(dossier_script)
        if reste.lower() == "$myinvocation.mycommand.path":
            return str(chemin_script)
        m = re.match(r"split-path\s+-parent\s+(.+)$", reste, re.IGNORECASE)
        if m:
            return os.path.dirname(lire(m.group(1)))
        refuser()

    return lire(reste)


# Verbes à effet de bord : tâche planifiée, pare-feu, fichiers, services.
# `New-ScheduledTaskAction` & co. ne modifient rien et ne sont pas visés ; seul
# `New-NetFirewall*` (et `New-Item`) crée quelque chose. La liste est un motif
# sur les verbes, pas une énumération de commandes : une commande ajoutée un
# jour au script est couverte sans toucher au test.
# Depuis C3-T3b, la pose des droits et la sonde en sont aussi : un appel à icacls, ou à
# installation.py avec une commande à effet. Les commandes sont LUES dans le module
# (COMMANDES_A_EFFET), jamais recopiées : une commande ajoutée un jour y est couverte.
EFFETS_DE_BORD = re.compile(
    r"\b(?:(?:Register|Unregister|Set|Start|Stop|Restart|Remove|Add|Enable"
    r"|Disable|Invoke|Clear|Copy|Move|Rename)-\w+|New-NetFirewall\w*|New-Item"
    r"|icacls(?:\.exe)?|"
    + "|".join(re.escape(c) for c in installation.COMMANDES_A_EFFET)
    + r")(?![\w-])",
    re.IGNORECASE)


def verifier_ordre_des_effets(texte):
    """Rend la liste des défauts de l'ordre `-Verifier` ; vide si tout va bien.

    Le bloc `if ($Verifier) { … exit 0 }` doit précéder tout effet de bord. Un
    bloc déplacé après `Register-ScheduledTask` laissait la suite verte, et un
    essai à sec aurait écrasé la tâche SYSTEM de la machine d'essai.
    """
    debut = re.search(r"^[ \t]*if\s*\(\s*\$Verifier\s*\)\s*\{", texte,
                      re.IGNORECASE | re.MULTILINE)
    if debut is None:
        return ["bloc if ($Verifier) { … } introuvable"]
    profondeur, fin = 0, None
    for i in range(debut.end() - 1, len(texte)):
        if texte[i] == "{":
            profondeur += 1
        elif texte[i] == "}":
            profondeur -= 1
            if profondeur == 0:
                fin = i
                break
    if fin is None:
        return ["bloc -Verifier non refermé"]
    bloc = texte[debut.start():fin]
    sortie = re.search(r"^[ \t]*exit\s+0\s*$", bloc, re.IGNORECASE | re.MULTILINE)
    if sortie is None:
        return ["le bloc -Verifier ne contient pas « exit 0 »"]
    defauts = []
    for m in EFFETS_DE_BORD.finditer(texte[:fin]):
        defauts.append("effet de bord « {} » avant la sortie de -Verifier".format(
            m.group(0)))
    if not EFFETS_DE_BORD.search(texte[fin:]):
        defauts.append("aucun effet de bord après le bloc -Verifier : la garde "
                       "ne garderait rien")
    return defauts


# ---------------------------------------------------------------------------
# Contrôle des données réelles : le motif est celui de la CI, lu dans le fichier.
# ---------------------------------------------------------------------------

def lire_motif_des_secrets():
    """Le motif du pas « Check that no secret is committed » de la CI.

    Lu dans `.github/workflows/tests.yml` plutôt que recopié : une liste tenue à
    la main avait déjà oublié `journal.log.*`, `Bilan_entrants/` et
    `cles-editeur/`. Échoue si le motif est introuvable.
    """
    texte = (RACINE / ".github" / "workflows" / "tests.yml").read_text(
        encoding="utf-8")
    pas = texte.find("Check that no secret is committed")
    if pas < 0:
        raise RuntimeError("pas « Check that no secret is committed » introuvable")
    # Les lignes doivent se suivre : chercher chacune séparément attraperait le
    # `motif=` d'un pas voisin (celui des licences) quand celui-ci disparaît ou
    # change de forme. Depuis C5-T2b le motif compte plus de deux lignes
    # (identite-cabinet.json, adresse-publication.json) : toutes sont lues, sans
    # quoi un motif ajouté à la suite resterait invisible de cette garde.
    suite = re.search(
        r"""^\s*motif='([^'\n]+)'\s*\n"""
        r"""((?:[ \t]*(?:motif="\$motif"'[^'\n]+'|#[^\n]*)[ \t]*\n?)+)""",
        texte[pas:], re.MULTILINE)
    if suite is None:
        raise RuntimeError("les lignes motif= du contrôle des secrets "
                           "sont introuvables dans tests.yml")
    premier = suite.group(1)
    lignes = re.findall(r"""motif="\$motif"'([^'\n]+)'""", suite.group(2))
    second = "".join(lignes)
    # Garde contre un motif vidé : il doit au moins nommer les clés.
    if r"\.pem$" not in premier or "cles-editeur" not in second:
        raise RuntimeError("le motif lu dans tests.yml ne ressemble plus à "
                           "celui du contrôle des secrets")
    # Concaténation pure, comme `motif="$motif"'…'` : chaque ligne commence
    # elle-même par « | ». Un « | » de plus créerait une alternative vide, qui
    # accepte tous les chemins.
    motif = re.compile(premier + second, re.IGNORECASE)
    if motif.search("formulaire/index.html"):
        raise RuntimeError("le motif lu dans tests.yml accepte un fichier ordinaire")
    return motif


def fichiers_sensibles(dossier, motif):
    """Les fichiers de `dossier` (chemins relatifs, séparateur /) que le motif refuse."""
    trouves = []
    for chemin in Path(dossier).rglob("*"):
        if chemin.is_file():
            relatif = chemin.relative_to(dossier).as_posix()
            if motif.search(relatif):
                trouves.append(relatif)
    return sorted(trouves)


# ---------------------------------------------------------------------------
# Fabrication du paquet réel, en bac à sable.
# ---------------------------------------------------------------------------

def fabriquer_paquet_extrait():
    """Fabrique le paquet par `outils/faire-paquet.sh` et l'extrait.

    Rend (dossier_de_travail, dossier_extrait).

    La copie du dépôt se fait par `git ls-files -z` et JAMAIS par copie
    d'arborescence : la racine du dépôt porte les données réelles d'un cabinet
    (config.json, clés .pem, journaux, bilans), exclues du suivi Git, qui ne
    doivent entrer ni dans un bac à sable ni dans une archive de test.
    """
    travail = tempfile.mkdtemp(prefix="bilan-scripts-")
    try:
        liste = subprocess.run(
            ["git", "ls-files", "-z"], cwd=str(RACINE), capture_output=True)
        if liste.returncode != 0:
            raise RuntimeError(
                "git ls-files a échoué : "
                + liste.stderr.decode("utf-8", "replace"))
        for brut in liste.stdout.split(b"\0"):
            if not brut:
                continue
            relatif = os.fsdecode(brut)
            source = RACINE / relatif
            # Un fichier suivi mais supprimé de l'arbre, sans commit encore :
            # absent de la copie, comme il le serait du paquet.
            if not source.is_file():
                continue
            cible = Path(travail) / relatif
            cible.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(str(source), str(cible))

        resultat = subprocess.run(
            ["sh", "outils/faire-paquet.sh", "cabinet-01"],
            cwd=travail, capture_output=True, text=True)
        if resultat.returncode != 0:
            raise RuntimeError(
                "faire-paquet.sh a échoué : " + resultat.stdout + resultat.stderr)
        archives = list(Path(travail).glob("BilanPosturo-*.zip"))
        if len(archives) != 1:
            raise RuntimeError("une archive attendue, trouvé : " + repr(archives))

        extrait = Path(travail) / "extrait"
        with zipfile.ZipFile(str(archives[0])) as archive:
            archive.extractall(str(extrait))
        racines = [p for p in extrait.iterdir() if p.is_dir()]
        if len(racines) != 1:
            raise RuntimeError("un seul dossier attendu dans l'archive : "
                               + repr(racines))
        return travail, racines[0]
    except BaseException:
        shutil.rmtree(travail, ignore_errors=True)
        raise


@unittest.skipUnless(
    OUTILS_DISPONIBLES, "sh/zip/unzip/git requis pour fabriquer le paquet")
class RacineDesScriptsDansLePaquet(unittest.TestCase):
    """Le calcul de racine de chaque script, évalué dans le paquet livré."""

    # Jetons qui trahissent un calcul de chemin que l'évaluateur ne modélise
    # pas : un script sans `$racine` n'a aucune raison de les contenir.
    JETONS_DE_CHEMIN = ("$psscriptroot", "$myinvocation", "split-path",
                        "join-path", "set-location", "..")

    @classmethod
    def setUpClass(cls):
        cls.travail, cls.paquet = fabriquer_paquet_extrait()
        cls.scripts = sorted(cls.paquet.rglob("*.ps1"))
        cls.lanceurs = sorted(cls.paquet.rglob("*.bat"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.travail, ignore_errors=True)

    def _racines_de(self, script):
        texte = _retirer_commentaires(_lire_script(script))
        try:
            return texte, affectations_racine(texte)
        except FormeNonReconnue as erreur:
            self.fail(script.name + " : " + str(erreur))

    def test_bac_a_sable_sans_donnees_reelles(self):
        """Ni le bac à sable, ni l'archive extraite ne contiennent ce que la CI
        refuse de versionner : clés, configuration, journaux, bilans."""
        motif = lire_motif_des_secrets()
        # Le bac à sable est une copie de la racine du dépôt ; l'archive
        # extraite est jugée depuis la racine du paquet, comme au cabinet.
        extrait = Path(self.travail) / "extrait"
        trouves = [
            f for f in fichiers_sensibles(self.travail, motif)
            if not f.startswith("extrait/")]
        trouves += ["paquet/" + f for f in fichiers_sensibles(self.paquet, motif)]
        self.assertEqual(trouves, [], "données réelles dans le bac à sable")
        self.assertTrue(extrait.is_dir())

    def test_detecteur_de_donnees_reelles_mord(self):
        """Des fichiers factices de chaque forme, déposés dans un dossier
        temporaire seulement, sont tous refusés ; un fichier ordinaire passe."""
        motif = lire_motif_des_secrets()
        formes = ("config.json", "journal.log", "journal.log.1", "technique.log",
                  "technique.log.2", "serveur.pem", "autorite.crt",
                  "bilans/2026/bilan.pdf", "Bilan_entrants/x.pdf",
                  "cles-editeur/licence.key", "cles-editeur/sous/x.txt",
                  "x.p12", "x.pfx", "id_ed25519", "cle_privee.txt",
                  "cle-privee.txt")
        with tempfile.TemporaryDirectory(prefix="bilan-detecteur-") as dossier:
            for forme in formes + ("serveur/serveur.py",):
                cible = Path(dossier) / forme
                cible.parent.mkdir(parents=True, exist_ok=True)
                cible.write_bytes(b"")
            self.assertEqual(
                fichiers_sensibles(dossier, motif), sorted(formes))

    def test_au_moins_un_script_evalue(self):
        """Garde anti-vide : si l'archive ne contient plus de `.ps1` calculant
        une racine, les autres tests passeraient sans rien évaluer."""
        evalues = 0
        for script in self.scripts:
            _, racines = self._racines_de(script)
            if racines:
                evalues += 1
        self.assertGreater(
            evalues, 0,
            "aucun .ps1 de l'archive n'affecte $racine : rien n'est évalué ("
            + ", ".join(str(s.relative_to(self.paquet)) for s in self.scripts)
            + ")")

    def test_racine_contient_serveur(self):
        for script in self.scripts:
            relatif = script.relative_to(self.paquet).as_posix()
            with self.subTest(script=relatif):
                texte, racines = self._racines_de(script)
                if not racines:
                    continue
                for expression in racines:
                    try:
                        racine = evaluer_racine(
                            expression, script.parent, script)
                    except FormeNonReconnue as erreur:
                        self.fail(relatif + " : " + str(erreur))
                    self.assertTrue(
                        os.path.isfile(os.path.join(
                            racine, "serveur", "serveur.py")),
                        "{} : la racine calculée « {} » (à partir de {}) ne "
                        "contient pas serveur/serveur.py".format(
                            relatif, racine, expression))
                    self.assertTrue(
                        os.path.isdir(os.path.join(racine, "formulaire")),
                        "{} : la racine calculée « {} » ne contient pas "
                        "formulaire/".format(relatif, racine))
                self._exiger_chemins_joints_a_la_racine(relatif, texte)

    def _exiger_chemins_joints_a_la_racine(self, relatif, texte):
        attendus = (
            ("serveur", r'^Join-Path \$racine "serveur\\serveur\.py"$'),
            ("config", r'^Join-Path \$racine "config\.json"$'),
        )
        for variable, motif in attendus:
            try:
                valeurs = _affectations(texte, variable)
            except FormeNonReconnue as erreur:
                self.fail(relatif + " : " + str(erreur))
            self.assertTrue(
                valeurs, relatif + " : $" + variable + " n'est jamais affecté")
            for valeur in valeurs:
                self.assertTrue(
                    re.match(motif, valeur, re.IGNORECASE),
                    "{} : ${} doit être joint à $racine, trouvé « {} »".format(
                        relatif, variable, valeur))

    def test_verifier_precede_les_effets_de_bord(self):
        """Dans l'archive comme dans le dépôt, `-Verifier` sort avant tout effet."""
        avec_verifier = [s for s in self.scripts
                         if re.search(r"\$Verifier\b",
                                      _retirer_commentaires(_lire_script(s)),
                                      re.IGNORECASE)]
        self.assertTrue(
            avec_verifier, "aucun .ps1 de l'archive ne porte -Verifier : "
            "la garde ne garderait rien")
        for script in avec_verifier + [SCRIPT_INSTALLATION]:
            with self.subTest(script=str(script)):
                texte = _retirer_commentaires(_lire_script(script))
                self.assertEqual(verifier_ordre_des_effets(texte), [])

    def test_garde_d_ordre_de_verifier_mord(self):
        """La garde elle-même, sur des textes fabriqués."""
        bon = ("param([switch]$Verifier)\nGet-Content x\n"
               "if ($Verifier) {\n    Write-Host 'a'\n    exit 0\n}\n"
               "Register-ScheduledTask -TaskName x\n")
        self.assertEqual(verifier_ordre_des_effets(bon), [])
        apres = bon.replace("Register-ScheduledTask -TaskName x\n", "") \
            .replace("if ($Verifier)", "Register-ScheduledTask -TaskName x\n"
                     "if ($Verifier)") + "Start-ScheduledTask -TaskName x\n"
        self.assertTrue(verifier_ordre_des_effets(apres))
        self.assertTrue(verifier_ordre_des_effets(
            bon.replace("exit 0", "return")))
        self.assertTrue(verifier_ordre_des_effets(
            bon.replace("$Verifier)", "$Autre)")))
        self.assertTrue(verifier_ordre_des_effets(
            bon.replace("Register-ScheduledTask -TaskName x\n", "")))

    def test_formes_d_affectation_non_evaluees_refusees(self):
        for ligne in ("$script:racine = Split-Path -Parent $PSScriptRoot",
                      "${racine} = Split-Path -Parent $PSScriptRoot",
                      "Set-Variable -Name racine -Value (Split-Path -Parent "
                      "$PSScriptRoot)",
                      "Get-Item . -OutVariable racine"):
            with self.subTest(ligne=ligne):
                with self.assertRaises(FormeNonReconnue):
                    affectations_racine("$racine = $PSScriptRoot\n" + ligne)
        self.assertEqual(
            affectations_racine("$racine = $PSScriptRoot\nJoin-Path $racine 'x'"),
            ["$PSScriptRoot"])

    def test_forme_inconnue_refusee(self):
        """Le vocabulaire est fermé : `Resolve-Path`, par exemple, échoue au
        lieu d'être admis sur la foi de sa seule apparence."""
        for expression in ('Resolve-Path "$PSScriptRoot\\.."',
                           "Split-Path $PSScriptRoot",
                           "$PSScriptRoot + 'x'",
                           "(Get-Location).Path"):
            with self.subTest(expression=expression):
                with self.assertRaises(FormeNonReconnue):
                    evaluer_racine(expression, Path("/p"), Path("/p/s.ps1"))
        with self.assertRaises(FormeNonReconnue):
            _affectations("$racine += 'x'", "racine")
        # Les formes connues, elles, s'évaluent comme PowerShell.
        script = Path("/a/b/s.ps1")
        self.assertEqual(
            evaluer_racine("$PSScriptRoot", script.parent, script), "/a/b")
        self.assertEqual(
            evaluer_racine("Split-Path -Parent $PSScriptRoot",
                           script.parent, script), "/a")
        self.assertEqual(
            evaluer_racine(
                "Split-Path -Parent (Split-Path -Parent "
                "$MyInvocation.MyCommand.Path)", script.parent, script), "/a")

    def test_evaluation_de_toutes_les_affectations(self):
        """Le repli d'une ligne suivante est évalué comme la première affectation."""
        texte = ("$racine = $PSScriptRoot\n"
                 "if (-not $racine) { $racine = Split-Path -Parent "
                 "$MyInvocation.MyCommand.Path }\n")
        self.assertEqual(
            _affectations(texte, "racine"),
            ["$PSScriptRoot",
             "Split-Path -Parent $MyInvocation.MyCommand.Path"])

    def test_script_sans_racine_ne_calcule_aucun_chemin(self):
        for script in self.scripts:
            relatif = script.relative_to(self.paquet).as_posix()
            with self.subTest(script=relatif):
                texte, racines = self._racines_de(script)
                if racines:
                    continue
                minuscules = texte.lower()
                for jeton in self.JETONS_DE_CHEMIN:
                    self.assertFalse(
                        jeton in minuscules,
                        "{} : calcule un chemin non modélisé ({})".format(
                            relatif, jeton))

    def test_lanceur_bat_dans_son_dossier(self):
        self.assertTrue(
            self.lanceurs, "aucun lanceur .bat dans l'archive : rien à contrôler")
        for lanceur in self.lanceurs:
            relatif = lanceur.relative_to(self.paquet).as_posix()
            with self.subTest(lanceur=relatif):
                contenu = lanceur.read_text(encoding="utf-8", errors="replace")
                self.assertNotIn(
                    "..", contenu, relatif + " remonte d'un dossier")
                commandes_cd = [
                    ligne.strip() for ligne in contenu.splitlines()
                    if re.match(r"\s*cd\b", ligne, re.IGNORECASE)]
                self.assertEqual(
                    commandes_cd, ['cd /d "%~dp0"'],
                    relatif + " doit se placer dans son propre dossier")


# ---------------------------------------------------------------------------
# La seconde tâche (C5-T2b), vérifiée PAR LECTURE.
#
# Aucun lancement de powershell.exe ici, et aucune installation réelle : le délai
# de 120 s de ExecutionReelleSousWindows est celui du démarrage de PowerShell sur
# un exécuteur lent, et enregistrer des tâches SYSTEM sur l'exécuteur de la CI
# serait pire. Ce qui se lit : l'ordre, les noms, les réglages. Ce que Windows en
# fait est relevé sur la VM (fiche d'essai, partie B) et, pour le dossier protégé,
# par tests/test_maj_windows.py.
# ---------------------------------------------------------------------------

SCRIPT_DESINSTALLATION = RACINE / "desinstaller-demarrage.ps1"
NOM_TACHE_MAJ = "BilanPosturo-MiseAJour"


def _bloc_accolades(texte, debut):
    """Le texte entre l'accolade ouvrante qui suit `debut` et sa fermante."""
    ouvrante = texte.index("{", debut)
    profondeur = 0
    for i in range(ouvrante, len(texte)):
        if texte[i] == "{":
            profondeur += 1
        elif texte[i] == "}":
            profondeur -= 1
            if profondeur == 0:
                return texte[ouvrante + 1:i]
    raise ValueError("accolade non refermée")


# L'appel du contrôle préalable, seul processus admis avant la sortie de -Verifier.
APPEL_DU_CONTROLE = (r"^[ \t]*&\s+\$pythonConsole\s+-B\s+\$installation\s+controler"
                     r"\s+--python\s+\$pythonw[ \t]*$")


def defauts_de_l_installateur(texte):
    """Les défauts de la seconde tâche dans `installer-demarrage.ps1` ; liste vide
    si tout va bien. Fonction de module : un test la met en échec sur des textes
    fabriqués (une garde jamais mise en échec ne garde rien)."""
    defauts = []
    # Les commentaires peuvent nommer ce que le script ne fait pas (« aucun
    # -RestartCount ») : seul le code est jugé.
    texte = _retirer_commentaires(texte)
    sortie = re.search(r"^[ \t]*if\s*\(\s*\$Verifier\s*\)\s*\{", texte,
                       re.IGNORECASE | re.MULTILINE)
    if sortie is None:
        return ["bloc -Verifier introuvable"]
    fin_verifier = sortie.start() + len(_bloc_accolades(texte, sortie.start())) + 2
    avant, apres = texte[:fin_verifier], texte[fin_verifier:]

    # Avant la sortie de -Verifier : de simples tests de présence, aucun processus,
    # à UNE exception depuis C3-T3b : le contrôle des droits, en lecture seule, que
    # `defauts_des_droits` juge de près (sa forme exacte, son refus, son rang).
    avant = re.sub(APPEL_DU_CONTROLE, "", avant, flags=re.MULTILINE)
    for motif in (r"Start-Process", r"Start-Job", r"Invoke-\w+", r"&\s*[\$\"']",
                  r"\bpython(?:w)?\.exe\s+[\"'$]", r"ConvertFrom-Json\s*.*mise_a_jour"):
        if re.search(motif, avant, re.IGNORECASE):
            defauts.append("avant la sortie de -Verifier : %s" % motif)
    if not re.search(r"Test-Path\s+\$maj", avant, re.IGNORECASE):
        defauts.append("la présence de maj.py n'est pas testée avant -Verifier")
    if not re.search(r"Client de mise a jour :", avant):
        defauts.append("la ligne « Client de mise a jour » est absente")

    if not re.search(r'^\$maj\s*=\s*Join-Path \$racine "serveur\\maj\.py"\s*$', texte,
                     re.MULTILINE):
        defauts.append("$maj n'est pas joint à $racine")
    if len(re.findall(r"Register-ScheduledTask", apres)) != 3:
        defauts.append("trois Register-ScheduledTask attendus après -Verifier "
                       "(sonde, serveur, mise à jour)")
    if len(re.findall(r"Register-ScheduledTask", avant)) != 0:
        defauts.append("un enregistrement de tâche avant la sortie de -Verifier")
    if len(re.findall(r"Start-Process", apres)) != 1:
        defauts.append("un seul Start-Process attendu (proteger)")
    if len(re.findall(r"-RestartCount", texte)) != 1:
        defauts.append("-RestartCount doit n'apparaître qu'une fois (tâche du serveur)")

    # Le lancement de proteger : Start-Process, -B, proteger, attente du code.
    lancement = re.search(r"\$protection\s*=\s*Start-Process\b(.*?)\n\s*if\b", apres,
                          re.DOTALL | re.IGNORECASE)
    if lancement is None:
        defauts.append("le lancement de proteger est introuvable")
    else:
        for exigence in (r"-FilePath\s+\$pythonw", r"'-B'", r"\$maj", r"'proteger'", r"-Wait",
                         r"-PassThru", r"-WindowStyle\s+Hidden", r"-WorkingDirectory\s+\$racine"):
            if not re.search(exigence, lancement.group(1)):
                defauts.append("proteger : %s absent" % exigence)

    # L'enregistrement de la seconde tâche est subordonné au code de sortie.
    condition = re.search(r"if\s*\(\s*\$protection\.ExitCode\s+-ne\s+0\s*\)", apres)
    if condition is None:
        defauts.append("le code de sortie de proteger n'est pas testé")
    else:
        branche_echec = _bloc_accolades(apres, condition.start())
        reste = apres[condition.end():]
        autre = re.search(r"\}\s*else\s*\{", reste)
        if autre is None:
            defauts.append("pas de branche else après l'échec de proteger")
        else:
            branche_succes = _bloc_accolades(reste, autre.start())
            if "Register-ScheduledTask" in branche_echec:
                defauts.append("la tâche est enregistrée même quand proteger échoue")
            if "Register-ScheduledTask" not in branche_succes \
                    or "$NOM_TACHE_MAJ" not in branche_succes:
                defauts.append("la seconde tâche n'est pas enregistrée par la branche de succès")
            for exigence, motif in (
                    ("execution", r"-ExecutionTimeLimit\s+\(New-TimeSpan\s+-Hours\s+1\)"),
                    ("instances", r"-MultipleInstances\s+IgnoreNew"),
                    ("argument", r"verifier['\"]"), ("option -B", r"'-B"),
                    ("SYSTEM", r"-Principal\s+\$principal"),
                    ("répertoire", r"-WorkingDirectory\s+\$racine"),
                    ("démarrage", r"-AtStartup"), ("délai", r"PT3M"),
                    ("heure", r"-RepetitionInterval\s+\(New-TimeSpan\s+-Hours\s+1\)"),
                    ("forcer", r"-Force")):
                if not re.search(motif, branche_succes):
                    defauts.append("seconde tâche : %s absent" % exigence)
            if "-RestartCount" in branche_succes:
                defauts.append("la seconde tâche ne redémarre pas sur échec")
            if "exit" in branche_echec.lower() or "throw" in branche_echec.lower():
                defauts.append("un échec de proteger ne doit pas sauter le pare-feu")

    # Après la tâche du serveur, avant le pare-feu (dont « exit 1 » ne doit pas sauter
    # le client).
    serveur = apres.find("Register-ScheduledTask -TaskName $NOM_TACHE ")
    maj_ = apres.find("$protection")
    pare_feu = apres.find("New-NetFirewallRule")
    if not 0 <= serveur < maj_ < pare_feu:
        defauts.append("ordre : tâche du serveur, puis mise à jour, puis pare-feu")
    if NOM_TACHE_MAJ not in texte or not re.search(
            r'^\$NOM_TACHE_MAJ\s*=\s*"%s"\s*$' % NOM_TACHE_MAJ, texte, re.MULTILINE):
        defauts.append("$NOM_TACHE_MAJ absent ou différent")
    return defauts


def defauts_de_la_relance(texte):
    """C6-T14 : la tâche du SERVEUR porte un déclencheur répété. `-RestartCount` ne
    relance ni un code 1, ni un plantage, ni un processus tué (mesuré sur trois
    Windows) : sans cette répétition, un serveur tombé reste à terre jusqu'au
    prochain démarrage du PC."""
    texte = _retirer_commentaires(texte)
    enregistrement = re.search(
        r"^Register-ScheduledTask -TaskName \$NOM_TACHE (?:.*`\r?\n)*.*$", texte, re.MULTILINE)
    if enregistrement is None:
        return ["l'enregistrement de la tâche du serveur est introuvable"]
    passes = re.search(r"-Trigger\s+@\(([^)]*)\)", enregistrement.group(0))
    noms = [n.strip() for n in passes.group(1).split(",")] if passes else []
    formes = []
    for nom in noms:
        definition = re.search(r"^%s\s*=\s*((?:.*`\r?\n)*.*)$" % re.escape(nom), texte, re.MULTILINE)
        formes.append(definition.group(1) if definition else "")
    defauts = []
    if not any("-AtStartup" in f for f in formes):
        defauts.append("la tâche du serveur ne démarre pas avec le PC")
    if not any(re.search(r"-Once\b", f)
               and re.search(r"-RepetitionInterval\s+\(New-TimeSpan\s+-Minutes\s+5\)", f)
               and re.search(r"-RepetitionDuration\s+\(New-TimeSpan\s+-Days\s+7300\)", f)
               for f in formes):
        defauts.append("la tâche du serveur n'est pas relancée toutes les cinq minutes")
    reglages = re.search(r"^\$reglages\s*=((?:.*`\r?\n)*.*)$", texte, re.MULTILINE)
    if reglages is None or not re.search(r"-MultipleInstances\s+IgnoreNew", reglages.group(1)):
        defauts.append("deux serveurs pourraient tourner ensemble")
    return defauts


def defauts_de_l_arret(installateur, desinstallateur):
    """C6-T14, audit F1 : la tâche se relance seule. On la désactive avant de l'arrêter,
    et l'installateur la réactive dans un `finally` : oubliée désactivée, elle ne
    démarrerait plus, même avec le PC."""
    defauts = []
    installateur = _retirer_commentaires(installateur)
    desinstallateur = _retirer_commentaires(desinstallateur)
    if not re.search(r"try\s*\{\s*Disable-ScheduledTask -TaskName \$NOM_TACHE \| Out-Null\s+"
                     r"Stop-ScheduledTask -TaskName \$NOM_TACHE\s", installateur):
        defauts.append("installateur : la tâche n'est pas désactivée avant l'arrêt")
    arret = installateur.find("Stop-ScheduledTask -TaskName $NOM_TACHE")
    suite = installateur[arret:installateur.find("Register-ScheduledTask -TaskName $NOM_TACHE ")]
    if not re.search(r"\}\s*finally\s*\{\s*Enable-ScheduledTask -TaskName \$NOM_TACHE \| Out-Null\s*\}",
                     suite):
        defauts.append("installateur : la tâche peut rester désactivée")
    rangs = [desinstallateur.find(v + "-ScheduledTask -TaskName $NOM_TACHE ")
             for v in ("Disable", "Stop", "Unregister")]
    if min(rangs) < 0 or rangs != sorted(rangs):
        defauts.append("désinstallateur : désactiver, arrêter, puis retirer")
    return defauts


def defauts_du_desinstallateur(texte):
    """B14 : retire les deux tâches, celle de mise à jour d'abord, et refuse tant
    qu'elle tourne."""
    defauts = []
    maj_ = texte.find("Unregister-ScheduledTask -TaskName $NOM_TACHE_MAJ")
    serveur = texte.find("Unregister-ScheduledTask -TaskName $NOM_TACHE ")
    if maj_ < 0 or serveur < 0:
        defauts.append("les deux tâches ne sont pas retirées")
    elif maj_ > serveur:
        defauts.append("la tâche de mise à jour doit être retirée d'abord")
    etat = re.search(r"\.State\s+-eq\s+'Running'", texte)
    if etat is None:
        defauts.append("l'état « Running » n'est pas testé")
    else:
        branche = _bloc_accolades(texte, etat.start())
        if not re.search(r"^\s*exit\s+1\s*$", branche, re.MULTILINE):
            defauts.append("une mise à jour en cours ne fait pas sortir en code 1")
        if "Unregister" in branche or "Stop-ScheduledTask" in branche:
            defauts.append("rien ne doit être arrêté ni retiré pendant une mise à jour")
        if "reprendre" not in branche or "etat" not in branche:
            defauts.append("le message ne rappelle pas maj.py etat / reprendre")
        if maj_ >= 0 and etat.start() > maj_:
            defauts.append("le refus doit précéder le retrait")
    if "Stop-ScheduledTask -TaskName $NOM_TACHE_MAJ" in texte:
        defauts.append("la tâche de mise à jour ne s'arrête jamais de force")
    # C3-T3b : la sonde jetable de l'installateur, si une interruption en a laissé une.
    sonde = texte.find("Unregister-ScheduledTask -TaskName $NOM_TACHE_SONDE")
    repos = texte.find("Aucun demarrage automatique installe")
    if sonde < 0:
        defauts.append("la sonde orpheline n'est pas retirée")
    elif repos >= 0 and sonde > repos:
        defauts.append("la sonde orpheline doit être retirée avant la sortie « aucun démarrage »")
    if not re.search(r'^\$NOM_TACHE_SONDE\s*=\s*"BilanPosturo-Sonde"\s*$', texte, re.MULTILINE):
        defauts.append("$NOM_TACHE_SONDE absent ou différent")
    if not re.search(r'^\$NOM_TACHE_MAJ\s*=\s*"%s"\s*$' % NOM_TACHE_MAJ, texte, re.MULTILINE):
        defauts.append("$NOM_TACHE_MAJ absent ou différent")
    return defauts


class SecondeTache(unittest.TestCase):
    """B13, B14. Trois systèmes, sans paquet, sans zip, sans PowerShell."""

    @classmethod
    def setUpClass(cls):
        cls.installateur = _lire_script(SCRIPT_INSTALLATION)
        cls.desinstallateur = _lire_script(SCRIPT_DESINSTALLATION)

    def test_l_installateur_est_conforme(self):
        self.assertEqual(defauts_de_l_installateur(self.installateur), [])

    def test_la_tache_du_serveur_est_relancee(self):
        self.assertEqual(defauts_de_la_relance(self.installateur), [])

    def test_la_tache_est_desactivee_le_temps_de_l_arret(self):
        i, d = self.installateur, self.desinstallateur
        self.assertEqual(defauts_de_l_arret(i, d), [])
        cas = {
            "installateur sans désactivation": (self.muter(
                i, "Disable-ScheduledTask -TaskName $NOM_TACHE | Out-Null", ""), d),
            "jamais réactivée": (self.muter(
                i, "Enable-ScheduledTask -TaskName $NOM_TACHE | Out-Null", ""), d),
            "réactivée hors du finally": (self.muter(i, "    } finally {\r\n        Enable-", "    }\r\n    if ($true) {\r\n        Enable-"), d),
            "désinstallateur sans désactivation": (i, self.muter(
                d, "Disable-ScheduledTask -TaskName $NOM_TACHE ", "Get-ScheduledTask -TaskName $NOM_TACHE ")),
        }
        for nom, (installateur, desinstallateur) in cas.items():
            with self.subTest(nom):
                self.assertTrue(defauts_de_l_arret(installateur, desinstallateur), nom)

    def test_la_garde_de_la_relance_mord(self):
        t = self.installateur
        serveur_seul = "    -MultipleInstances IgnoreNew `\r\n    -RestartCount"
        cas = {
            "relance non passée": self.muter(
                t, "@($declencheur, $declencheurRelance)", "@($declencheur)"),
            "démarrage non passé": self.muter(
                t, "@($declencheur, $declencheurRelance)", "@($declencheurRelance)"),
            "toutes les heures": self.muter(
                t, "-RepetitionInterval (New-TimeSpan -Minutes 5)",
                "-RepetitionInterval (New-TimeSpan -Hours 1)"),
            "dix minutes seulement": self.muter(
                t, "-RepetitionInterval (New-TimeSpan -Minutes 5) `\r\n"
                   "    -RepetitionDuration (New-TimeSpan -Days 7300)",
                "-RepetitionInterval (New-TimeSpan -Minutes 5) `\r\n"
                "    -RepetitionDuration (New-TimeSpan -Minutes 10)"),
            "instances parallèles": self.muter(
                t, serveur_seul, serveur_seul.replace("IgnoreNew", "Parallel")),
        }
        for nom, texte in cas.items():
            with self.subTest(nom):
                self.assertTrue(defauts_de_la_relance(texte), nom)

    def test_la_garde_d_ordre_passe_et_voit_les_effets_apres_la_sortie(self):
        self.assertEqual(verifier_ordre_des_effets(self.installateur), [])
        apres = self.installateur[self.installateur.index("exit 0"):]
        self.assertEqual(len(re.findall(r"Register-ScheduledTask", apres)), 3)
        self.assertIsNotNone(re.search(r"Start-Process", apres))
        self.assertNotIn("Start-Process", self.installateur[:self.installateur.index("exit 0")])

    def test_le_nom_de_la_tache_et_son_argument(self):
        self.assertIn('$NOM_TACHE_MAJ = "BilanPosturo-MiseAJour"', self.installateur)
        self.assertIn("verifier", self.installateur)
        self.assertIn("'proteger'", self.installateur)
        code = _retirer_commentaires(self.installateur)
        self.assertEqual(len(re.findall(r"-RestartCount", code)), 1)

    def test_aucune_regle_de_la_mise_a_jour_n_est_recopiee_en_powershell(self):
        # La règle (adresse, plage, calme, droits du dossier) vit dans maj.py : le
        # script ne lit pas le bloc, ne connaît ni plage ni SDDL.
        sans_commentaires = _retirer_commentaires(self.installateur)
        for terme in ("mise_a_jour", "plage", "calme_minutes", "au_demarrage", "icacls",
                      "SDDL", "Set-Acl", "S-1-5-32-544", "publication"):
            self.assertNotIn(terme.lower(), sans_commentaires.lower(), terme)

    def test_le_desinstallateur_est_conforme(self):
        self.assertEqual(defauts_du_desinstallateur(self.desinstallateur), [])

    def test_les_deux_scripts_gardent_leur_forme_de_fichier(self):
        for script in (SCRIPT_INSTALLATION, SCRIPT_DESINSTALLATION):
            with self.subTest(script=script.name):
                brut = script.read_bytes()
                self.assertTrue(brut.startswith(b"\xef\xbb\xbf"), "BOM absent")
                self.assertEqual(brut.count(b"\n"), brut.count(b"\r\n"), "fins de ligne mêlées")
                self.assertEqual(brut.decode("utf-8-sig").count("\x00"), 0)

    # --- les gardes mordent ----------------------------------------------------

    def muter(self, texte, ancien, nouveau, fois=1):
        self.assertEqual(texte.count(ancien), fois, ancien)
        return texte.replace(ancien, nouveau)

    def test_la_garde_de_l_installateur_mord(self):
        t = self.installateur
        cas = {
            "Start-Process avant -Verifier": self.muter(
                t, 'Write-Host "Client de mise a jour : $presenceMaj"',
                'Start-Process notepad.exe\nWrite-Host "Client de mise a jour : $presenceMaj"'),
            "python lancé avant -Verifier": self.muter(
                t, 'Write-Host "Client de mise a jour : $presenceMaj"',
                '& $pythonw -c "1"\nWrite-Host "Client de mise a jour : $presenceMaj"'),
            "tâche enregistrée sans condition": self.muter(
                t, "if ($protection.ExitCode -ne 0)", "if ($false)"),
            "pas de limite d'une heure": self.muter(
                t, "-ExecutionTimeLimit (New-TimeSpan -Hours 1)", "-ExecutionTimeLimit (New-TimeSpan -Hours 3)"),
            "second RestartCount": self.muter(
                t, "-MultipleInstances IgnoreNew `\r\n            -ExecutionTimeLimit",
                "-MultipleInstances IgnoreNew -RestartCount 3 `\r\n            -ExecutionTimeLimit"),
            "mauvais nom": self.muter(t, '$NOM_TACHE_MAJ = "BilanPosturo-MiseAJour"',
                                      '$NOM_TACHE_MAJ = "BilanPosturo-Maj"'),
            "sans -B": self.muter(t, "'-B', ('\"' + $maj", "('\"' + $maj"),
            "sans proteger": self.muter(t, "'proteger'", "'etat'"),
            "sans attendre": self.muter(t, "-WorkingDirectory $racine -Wait -PassThru",
                                        "-WorkingDirectory $racine -PassThru"),
            "pare-feu avant": self.muter(
                t, "# --- La mise a jour automatique", "New-NetFirewallRule -x\n# --- La mise a jour automatique"),
            "sans répétition horaire": self.muter(
                t, "-RepetitionInterval (New-TimeSpan -Hours 1)", "-RepetitionInterval (New-TimeSpan -Hours 2)"),
        }
        for nom, texte in cas.items():
            with self.subTest(nom):
                self.assertTrue(defauts_de_l_installateur(texte.replace("\r\n", "\n"))
                                or verifier_ordre_des_effets(texte.replace("\r\n", "\n")), nom)

    def test_la_garde_du_desinstallateur_mord(self):
        t = self.desinstallateur
        cas = {
            "serveur retiré d'abord": t.replace(
                "Unregister-ScheduledTask -TaskName $NOM_TACHE_MAJ", "Unregister-ScheduledTask -TaskName $XX", 1)
            + "\nUnregister-ScheduledTask -TaskName $NOM_TACHE_MAJ\n",
            "pas de refus": self.muter(t, "exit 1", "exit 0"),
            "arrêt de force": t + "\nStop-ScheduledTask -TaskName $NOM_TACHE_MAJ\n",
            "état non testé": self.muter(t, "'Running'", "'Ready'"),
            "mauvais nom": self.muter(t, '"BilanPosturo-MiseAJour"', '"BilanPosturo-Maj"'),
        }
        for nom, texte in cas.items():
            with self.subTest(nom):
                self.assertTrue(defauts_du_desinstallateur(texte.replace("\r\n", "\n")), nom)


# ---------------------------------------------------------------------------
# C4-T6 : le chiffrement du volume des bilans, jugé par lecture du script.
# ---------------------------------------------------------------------------

SCRIPT_SERVEUR = RACINE / "serveur" / "serveur.py"
FICHIER_DEROGATION = "derogation-chiffrement.txt"
# Le script d'exécution réelle s'arrête ici : tout ce qui suit pose les droits, les
# tâches planifiées, le pare-feu, démarre le serveur — des effets qu'un test ne doit
# pas produire sur la machine qui le joue. Depuis C3-T3b la première section à effet
# est celle des droits, qui précède « La tache ».
BORNE_DES_EFFETS = "# --- Les droits de ce que SYSTEM execute"


def defaut_dossier_pdf_du_serveur():
    """Le défaut de `dossier_pdf`, LU dans `CONFIG_DEFAUT` de `serveur.py` (sans
    importer ni lancer le serveur) : le recopier ici à la main laisserait les
    deux dériver sans qu'aucun test ne le voie."""
    texte = SCRIPT_SERVEUR.read_text(encoding="utf-8")
    bloc = re.search(r"^CONFIG_DEFAUT\s*=\s*\{(.*?)^\}", texte,
                     re.DOTALL | re.MULTILINE)
    if bloc is None:
        raise RuntimeError("CONFIG_DEFAUT introuvable dans serveur.py")
    valeur = re.search(r'"dossier_pdf"\s*:\s*"([^"]+)"', bloc.group(1))
    if valeur is None:
        raise RuntimeError("dossier_pdf introuvable dans CONFIG_DEFAUT")
    return valeur.group(1)


def defauts_du_chiffrement(texte):
    """Les défauts du contrôle de chiffrement de `installer-demarrage.ps1` ;
    liste vide si tout va bien. Fonction de module : un test la met en échec sur
    des textes fabriqués (une garde jamais mise en échec ne garde rien)."""
    defauts = []
    code = _retirer_commentaires(texte)
    debut = re.search(r"^[ \t]*if\s*\(\s*\$Verifier\s*\)\s*\{", code,
                      re.IGNORECASE | re.MULTILINE)
    if debut is None:
        return ["bloc -Verifier introuvable"]
    fin_verifier = debut.start() + len(_bloc_accolades(code, debut.start())) + 2
    bloc_verifier, apres = code[debut.start():fin_verifier], code[fin_verifier:]
    avant = code[:debut.start()]

    if not re.search(r"param\(\s*\[switch\]\$Verifier\s*,\s*"
                     r"\[string\]\$DerogationChiffrement\s*,\s*\[string\]\$Python\s*\)",
                     code):
        defauts.append("le paramètre -DerogationChiffrement n'est pas déclaré")
    # Le défaut est celui du serveur ; il vit AVANT -Verifier, qui l'affiche.
    defaut = re.search(r'^\$dossierPdf\s*=\s*"([^"]+)"\s*$', avant, re.MULTILINE)
    if defaut is None or defaut.group(1) != defaut_dossier_pdf_du_serveur():
        defauts.append("le défaut de $dossierPdf n'est pas celui de serveur.py")
    if not re.search(r"\$configLue\.dossier_pdf", avant):
        defauts.append("dossier_pdf n'est pas lu dans config.json")
    # Motif vide refusé, même sous -Verifier et même sur un volume chiffré.
    vide = re.search(r'ContainsKey\("DerogationChiffrement"\)\s*-and\s*'
                     r"\[string\]::IsNullOrWhiteSpace\(\$DerogationChiffrement\)\)\s*\{"
                     r"\s*throw", avant)
    if vide is None:
        defauts.append("un motif vide n'est pas refusé avant -Verifier")

    # Le constat : lecture seule, avant la sortie de -Verifier.
    if "Get-BitLockerVolume" not in avant:
        defauts.append("Get-BitLockerVolume n'est pas appelé avant -Verifier")
    if not re.search(r'"\$\(\$lu\.ProtectionStatus\)"\s+-eq\s+"On"', avant):
        defauts.append("le volume n'est pas jugé chiffré sur ProtectionStatus à On")
    if not re.search(r'\$point\[1\]\s+-eq\s+":"', avant):
        defauts.append("un chemin UNC n'est pas écarté (lettre de lecteur exigée)")
    if not re.search(r"\}\s*catch\s*\{\s*\$etatChiffrement\s*=\s*\"non verifiable\"", avant):
        defauts.append("une erreur de lecture ne vaut pas « non verifiable »")
    if not re.search(r'^\$etatChiffrement\s*=\s*"non verifiable"\s*$', avant, re.MULTILINE):
        defauts.append("l'état par défaut n'est pas « non verifiable »")
    refus = re.search(r"^\$refus\s*=\s*\(\$etatChiffrement\s+-ne\s+\"chiffre\"\)\s+"
                      r"-and\s+-not\s+\$DerogationChiffrement\s*$", avant, re.MULTILINE)
    if refus is None:
        defauts.append("$refus n'est pas « non chiffré et sans dérogation »")
    if not re.search(r"Write-Host\s+\"Chiffrement :", avant):
        defauts.append("l'état du chiffrement n'est pas affiché")

    # Une jonction, un lien ou un point de montage trompe la lettre du chemin :
    # le contrôle précède la lecture BitLocker et rend « non verifiable ».
    lecture = avant.find("Get-BitLockerVolume")
    reparse = avant.find("[System.IO.FileAttributes]::ReparsePoint")
    if reparse < 0 or (lecture >= 0 and reparse > lecture):
        defauts.append("les jonctions (ReparsePoint) ne sont pas écartées avant la lecture BitLocker")
    if not re.search(r"if\s*\(-not\s+\$raison\)\s*\{\s*\$lu\s*=\s*Get-BitLockerVolume", avant):
        defauts.append("la lecture BitLocker n'est pas subordonnée à l'absence de jonction")
    if not re.search(r'\$volume\s*=\s*"UNC"', avant):
        defauts.append("un chemin UNC doit être consigné « UNC », pas son nom de partage")

    # -Verifier dit, ne fait pas.
    if not re.search(r"REFUSEE", bloc_verifier):
        defauts.append("-Verifier ne dit pas que l'installation serait refusée")
    for interdit in (r"\bthrow\b", r"Add-Content", r"Set-Content", r"Out-File"):
        if re.search(interdit, bloc_verifier, re.IGNORECASE):
            defauts.append("-Verifier ne doit pas faire « %s »" % interdit)

    # Le refus : après -Verifier, avant tout enregistrement et le pare-feu.
    decision = re.search(r"^if\s*\(\s*\$refus\s*\)\s*\{", apres, re.MULTILINE)
    if decision is None:
        defauts.append("le refus « if ($refus) » est introuvable après -Verifier")
    else:
        branche = _bloc_accolades(apres, decision.start())
        if "throw" not in branche:
            defauts.append("le refus ne s'arrête pas (throw absent)")
        if "$raison" not in branche:
            defauts.append("le message de refus ne dit pas la raison d'un état non vérifiable")
        for exigence in ("BitLocker", "-DerogationChiffrement", "derogation-chiffrement.txt",
                         "praticien"):
            if exigence not in branche:
                defauts.append("le message de refus ne dit pas « %s »" % exigence)
        # La clé de récupération reste chez le praticien : aucune invitation à
        # la confier à l'éditeur ou à la transmettre.
        if re.search(r"editeur|support|envoyer|transmettre|Tailscale|mail", branche,
                     re.IGNORECASE):
            defauts.append("le message de refus invite à confier la clé à un tiers")
        premier_effet = min(
            (apres.find(x) for x in ("Register-ScheduledTask", "New-NetFirewallRule")
             if apres.find(x) >= 0), default=-1)
        if premier_effet < 0 or decision.start() > premier_effet:
            defauts.append("le refus doit précéder la tâche planifiée et le pare-feu")

    # La consignation : après le refus, avant les effets, sans rien de patient.
    ajout = re.search(r"Add-Content\s+-Path\s+\(Join-Path\s+\$racine\s+\"%s\"\)" %
                      re.escape(FICHIER_DEROGATION), apres)
    if ajout is None:
        defauts.append("la dérogation n'est pas consignée dans %s à la racine" % FICHIER_DEROGATION)
    else:
        if decision is not None and ajout.start() < decision.start():
            defauts.append("la consignation précède le refus")
        premier_effet = apres.find("Register-ScheduledTask")
        if premier_effet >= 0 and ajout.start() > premier_effet:
            defauts.append("la consignation doit précéder la tâche planifiée")
    ligne = re.search(r"^\s*\$ligne\s*=\s*(.+)$", apres, re.MULTILINE)
    if ligne is None:
        defauts.append("la ligne de dérogation est introuvable")
    else:
        for patient in (r"\$cheminPdf", r"\$dossierPdf", r"\$racine", r"bilans"):
            if re.search(patient, ligne.group(1), re.IGNORECASE):
                defauts.append("la ligne de dérogation contient un chemin (%s)" % patient)
        for exigence in (r"Get-Date", r"\$volume", r"\$motif", r"\$etatChiffrement"):
            if not re.search(exigence, ligne.group(1)):
                defauts.append("la ligne de dérogation n'a pas « %s »" % exigence)
    # Une dérogation tient sur UNE ligne : un motif sur deux lignes la casserait.
    motif = re.search(r"^\s*\$motif\s*=\s*(.+)$", apres, re.MULTILINE)
    if motif is None or not re.search(r'-replace\s+"\[\\r\\n\]\+"\s*,\s*" "', motif.group(1)):
        defauts.append("les sauts de ligne du motif ne sont pas remplacés par une espace")
    return defauts


class ChiffrementDuVolume(unittest.TestCase):
    """C4-T6 : sans PowerShell, par lecture du script."""

    @classmethod
    def setUpClass(cls):
        cls.installateur = _lire_script(SCRIPT_INSTALLATION).replace("\r\n", "\n")

    def muter(self, texte, ancien, nouveau, fois=1):
        self.assertEqual(texte.count(ancien), fois, ancien)
        return texte.replace(ancien, nouveau)

    def test_le_script_est_conforme(self):
        self.assertEqual(defauts_du_chiffrement(self.installateur), [])

    def test_le_defaut_est_lu_dans_serveur_py(self):
        self.assertEqual(defaut_dossier_pdf_du_serveur(), "bilans")
        self.assertIn('$dossierPdf = "%s"' % defaut_dossier_pdf_du_serveur(),
                      self.installateur)

    def test_l_ordre_des_effets_reste_garde(self):
        self.assertEqual(verifier_ordre_des_effets(self.installateur), [])
        self.assertEqual(defauts_de_l_installateur(self.installateur), [])

    def test_le_refus_precede_la_tache_et_le_pare_feu(self):
        refus = self.installateur.index("\nif ($refus) {")
        self.assertLess(self.installateur.index("exit 0"), refus)
        self.assertLess(refus, self.installateur.index("Register-ScheduledTask"))
        self.assertLess(refus, self.installateur.index("New-NetFirewallRule"))
        self.assertLess(refus, self.installateur.index(BORNE_DES_EFFETS) + 1)

    def test_aucun_controle_au_demarrage_du_serveur(self):
        # Le contrôle n'intervient qu'à l'installation : serveur.py n'en sait rien.
        serveur = SCRIPT_SERVEUR.read_text(encoding="utf-8")
        self.assertNotIn("BitLocker", serveur)

    def test_la_garde_mord(self):
        t = self.installateur
        cas = {
            "paramètre retiré": self.muter(
                t, "param([switch]$Verifier, [string]$DerogationChiffrement, [string]$Python)",
                "param([switch]$Verifier, [string]$Python)"),
            "défaut du dossier faux": self.muter(
                t, '$dossierPdf = "bilans"', '$dossierPdf = "pdf"'),
            "config non lue": self.muter(
                t, "$configLue.dossier_pdf", "$configLue.autre", fois=2),
            "motif vide accepté": self.muter(
                t, "[string]::IsNullOrWhiteSpace($DerogationChiffrement)", "$false"),
            "protection non jugée": self.muter(
                t, '-eq "On"', '-ne "Off"'),
            "UNC accepté": self.muter(
                t, '$point[1] -eq ":"', '$point[1] -ne ""'),
            "erreur de lecture valant chiffré": self.muter(
                t, '} catch {\n    $etatChiffrement = "non verifiable"',
                '} catch {\n    $etatChiffrement = "chiffre"'),
            "refus ignorant l'état": self.muter(
                t, '($etatChiffrement -ne "chiffre") -and', '$false -and'),
            "refus sans arrêt": self.muter(
                t, "    throw (\"Le volume", "    Write-Host (\"Le volume"),
            "refus après la tâche": self.muter(
                t, "if ($refus) {\n    throw", "if ($false) {\n    throw")
            .replace("# --- La mise a jour automatique", "if ($refus) { throw 'x' }\n"
                     "# --- La mise a jour automatique"),
            "clé confiée à l'éditeur": self.muter(
                t, "la conserver chez le praticien",
                "la conserver chez le praticien, ou l'envoyer a l'editeur"),
            "consignation dans un autre fichier": self.muter(
                t, '(Join-Path $racine "derogation-chiffrement.txt")',
                '(Join-Path $racine "journal.log")'),
            "chemin de bilan consigné": self.muter(
                t, "-f (Get-Date -Format", "-f $cheminPdf, (Get-Date -Format"),
            "Verifier qui consigne": self.muter(
                t, "    if ($refus) {\n        Write-Warning", "    Add-Content x y\n    if ($refus) {\n        Write-Warning"),
            "jonction non cherchée": self.muter(
                t, "[System.IO.FileAttributes]::ReparsePoint", "[System.IO.FileAttributes]::Hidden"),
            "jonction cherchée après BitLocker": self.muter(
                t, "if (-not $raison) {\n            $lu = Get-BitLockerVolume",
                "if ($true) {\n            $lu = Get-BitLockerVolume"),
            "raison tue dans le refus": self.muter(
                t, "(etat : $etatChiffrement). $raison", "(etat : $etatChiffrement)."),
            "UNC consigné avec son partage": self.muter(
                t, '$volume = "UNC"', "$volume = $point"),
            "sauts de ligne du motif conservés": self.muter(
                t, '($DerogationChiffrement -replace "[\\r\\n]+", " ").Trim()',
                "$DerogationChiffrement.Trim()"),
            "état non affiché": self.muter(
                t, 'Write-Host "Chiffrement :', 'Write-Host "Etat :'),
        }
        for nom, texte in cas.items():
            with self.subTest(nom):
                self.assertTrue(defauts_du_chiffrement(texte), nom)

    def test_le_fichier_de_derogation_est_ignore_et_refuse_en_ci(self):
        gitignore = (RACINE / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn(FICHIER_DEROGATION, [l.strip() for l in gitignore])
        motif = lire_motif_des_secrets()
        self.assertIsNotNone(motif.search(FICHIER_DEROGATION))
        self.assertIsNone(motif.search("docs/recette-installation.md"))

    def test_la_recette_et_le_readme_decrivent_l_etape(self):
        recette = (RACINE / "docs" / "recette-installation.md").read_text(encoding="utf-8")
        for mot in ("-Verifier", "-DerogationChiffrement", FICHIER_DEROGATION,
                    "praticien", "Jamais chez l'éditeur", "BitLocker"):
            self.assertIn(mot, recette)
        readme = (RACINE / "README.md").read_text(encoding="utf-8")
        self.assertIn("docs/recette-installation.md", readme)


# ---------------------------------------------------------------------------
# C3-T3b : les droits de ce que SYSTEM exécute, jugés par lecture du script.
# ---------------------------------------------------------------------------

def defauts_des_droits(texte):
    """Les défauts, dans `installer-demarrage.ps1`, de l'enchaînement
    contrôle → droits → sonde → tâche → `/sante` ; liste vide si tout va bien.
    Fonction de module : un test la met en échec sur des textes fabriqués (une garde
    jamais mise en échec ne garde rien). Les noms des commandes sont LUS dans
    `serveur/installation.py`, jamais recopiés."""
    defauts = []
    code = _retirer_commentaires(texte)
    debut = re.search(r"^[ \t]*if\s*\(\s*\$Verifier\s*\)\s*\{", code,
                      re.IGNORECASE | re.MULTILINE)
    if debut is None:
        return ["bloc -Verifier introuvable"]
    fin_verifier = debut.start() + len(_bloc_accolades(code, debut.start())) + 2
    avant, apres = code[:debut.start()], code[fin_verifier:]

    for commande in ("controler", "sonder-sante"):
        if commande not in installation.COMMANDES_EN_LECTURE:
            defauts.append("« %s » n'est plus une commande en lecture seule du module" % commande)
    if "sonder-depot" not in installation.COMMANDES_A_EFFET \
            or "proteger-racine" not in installation.COMMANDES_A_EFFET:
        defauts.append("les commandes à effet du module ont changé de nom")

    if not re.search(r"param\(\s*\[switch\]\$Verifier\s*,\s*\[string\]\$DerogationChiffrement"
                     r"\s*,\s*\[string\]\$Python\s*\)", code):
        defauts.append("le paramètre -Python n'est pas déclaré")
    # Audit C3-T3b : un seul chemin, absolu et résolu, sert au contrôle et à la tâche.
    if not re.search(r"if\s*\(\s*\$Python\s*\)\s*\{\s*if\s*\(\s*-not\s*\[System\.IO\.Path\]"
                     r"::IsPathRooted\(\$Python\)\s*\)\s*\{\s*throw\s[^{}]*\}\s*"
                     r"\$pythonw\s*=\s*\[System\.IO\.Path\]::GetFullPath\(\$Python\)\s*\}\s*else\s*\{"
                     r"\s*\$pythonw\s*=\s*\(Get-Command pythonw\.exe", code):
        defauts.append("-Python ne remplace pas la recherche de pythonw.exe dans le PATH, "
                       "ou n'est pas résolu en chemin absolu avant le contrôle")
    if "icacls" in code.lower():
        defauts.append("le script ne pose aucun droit lui-même : icacls vit dans installation.py")

    # Le contrôle : AVANT -Verifier, lecture seule, son refus arrête le script.
    controle = re.search(APPEL_DU_CONTROLE, avant, re.MULTILINE)
    if controle is None:
        defauts.append("le contrôle préalable (controler --python) n'est pas lancé avant -Verifier")
    else:
        suite = avant[controle.end():controle.end() + 400]
        if not re.match(r"\s*if\s*\(\s*\$LASTEXITCODE\s+-ne\s+0\s*\)\s*\{[^}]*\bthrow\b", suite):
            defauts.append("un refus du contrôle préalable n'arrête pas le script (throw)")
    for commande in installation.COMMANDES_A_EFFET:
        if commande in avant:
            defauts.append("« %s » est appelée avant la sortie de -Verifier" % commande)

    # Les droits : après la décision sur le chiffrement et sa consignation, avant
    # TOUTE tâche (la première, celle de la sonde, comprise).
    droits = re.search(r"^[ \t]*&\s+\$pythonConsole\s+-B\s+\$installation\s+proteger-racine"
                       r"[ \t]*$", apres, re.MULTILINE)
    premiere_tache = apres.find("Register-ScheduledTask")
    decision = re.search(r"^if\s*\(\s*\$refus\s*\)\s*\{", apres, re.MULTILINE)
    consigne = apres.find("Add-Content")
    if droits is None:
        defauts.append("la pose des droits (proteger-racine) n'est pas lancée après -Verifier")
    else:
        if premiere_tache < 0 or droits.start() > premiere_tache:
            defauts.append("les droits doivent être posés avant toute tâche planifiée")
        if decision is None or droits.start() < decision.start() or droits.start() < consigne:
            defauts.append("les droits doivent venir après la décision sur le chiffrement")
        if not re.match(r"\s*if\s*\(\s*\$LASTEXITCODE\s+-ne\s+0\s*\)\s*\{[^}]*\bthrow\b",
                        apres[droits.end():droits.end() + 400]):
            defauts.append("un refus de la pose des droits n'arrête pas le script (throw)")

    # La sonde : tâche jetable, retirée dans un `finally`, verdict lu et obéi.
    enregistrement = apres.find("Register-ScheduledTask -TaskName $NOM_TACHE_SONDE")
    essai = re.search(r"\btry\s*\{", apres)
    if enregistrement < 0 or essai is None:
        defauts.append("la tâche de sonde n'est pas enregistrée dans un try")
    else:
        corps_try = _bloc_accolades(apres, essai.start())
        reste = apres[apres.index("{", essai.start()) + len(corps_try) + 2:]
        final = re.match(r"\s*finally\s*\{", reste)
        if "Register-ScheduledTask -TaskName $NOM_TACHE_SONDE" not in corps_try \
                or "Start-ScheduledTask -TaskName $NOM_TACHE_SONDE" not in corps_try:
            defauts.append("la sonde n'est ni enregistrée ni démarrée dans le try")
        if final is None:
            defauts.append("la sonde n'est pas retirée dans un finally")
        elif "Unregister-ScheduledTask -TaskName $NOM_TACHE_SONDE" not in _bloc_accolades(
                reste, 0):
            defauts.append("le finally ne retire pas la sonde")
        if droits is not None and essai.start() < droits.start():
            defauts.append("la sonde ne doit s'exécuter qu'une fois les droits posés")
        # Une sonde orpheline d'une interruption brutale est retirée avant d'enregistrer
        # la nouvelle.
        if "Unregister-ScheduledTask -TaskName $NOM_TACHE_SONDE" not in apres[:essai.start()]:
            defauts.append("une sonde orpheline n'est pas retirée au début de l'installation")
        if not re.search(r"-Execute\s+\$pythonConsole", corps_try) \
                or "sonder-depot" not in corps_try or "$installation" not in corps_try:
            defauts.append("la sonde n'exécute pas « installation.py sonder-depot » par python.exe")
        if "-Principal $principal" not in corps_try:
            defauts.append("la sonde ne s'exécute pas sous SYSTEM ($principal)")
        if "-Trigger" in corps_try:
            defauts.append("la sonde n'a aucune raison d'avoir un déclencheur")
        apres_final = reste[reste.find("{", final.end() - 1) if final else 0:]
        verdict_absent = re.search(r"if\s*\(\s*\$null\s+-eq\s+\$resultatSonde\s*\)\s*\{[^}]*\bthrow\b",
                                   apres_final)
        verdict_refus = re.search(r"if\s*\(\s*\$resultatSonde\s+-ne\s+0\s*\)\s*\{[^}]*\bthrow\b",
                                  apres_final)
        if verdict_absent is None:
            defauts.append("l'absence de verdict de la sonde n'arrête pas le script")
        if verdict_refus is None:
            defauts.append("le verdict de la sonde (code ≠ 0) n'arrête pas le script")
        for verdict in (verdict_absent, verdict_refus):
            if verdict is not None:
                tache = apres.find("Register-ScheduledTask -TaskName $NOM_TACHE ")
                position = apres.find(verdict.group(0))
                if tache < 0 or position > tache:
                    defauts.append("le verdict de la sonde doit précéder la tâche du serveur")

    # La tâche du serveur déjà en marche n'est arrêtée qu'une fois tout accepté.
    arret = apres.find("Stop-ScheduledTask -TaskName $NOM_TACHE")
    tache = apres.find("Register-ScheduledTask -TaskName $NOM_TACHE ")
    if arret < 0:
        defauts.append("une tâche du serveur en marche n'est pas arrêtée avant la réinstallation")
    elif enregistrement >= 0 and arret < apres.find("$resultatSonde -ne 0"):
        defauts.append("la tâche existante est arrêtée avant l'acceptation de la sonde")
    elif tache >= 0 and arret > tache:
        defauts.append("la tâche existante doit être arrêtée avant d'être remplacée")

    # La fin : /sante, jugé avec la chaîne du cabinet, remplace « le port écoute ».
    dernier_demarrage = apres.rfind("Start-ScheduledTask -TaskName $NOM_TACHE\n")
    fin = apres[dernier_demarrage:] if dernier_demarrage >= 0 else ""
    sante = re.search(r"^[ \t]*&\s+\$pythonConsole\s+-B\s+\$installation\s+sonder-sante\s+"
                      r"--port\s+\$port[ \t]*$", fin, re.MULTILINE)
    if dernier_demarrage < 0 or sante is None:
        defauts.append("le script ne finit pas par installation.py sonder-sante --port $port")
    else:
        refus = re.match(r"\s*if\s*\(\s*\$LASTEXITCODE\s+-ne\s+0\s*\)\s*\{(.*?)\n\}", fin[sante.end():],
                         re.DOTALL)
        if refus is None or "exit 1" not in refus.group(1):
            defauts.append("un /sante refusé ne fait pas sortir en code 1")
        elif "journal.log" not in refus.group(1) or "technique.log" not in refus.group(1):
            defauts.append("le message d'un /sante refusé ne dit pas où lire")
    if re.search(r"Get-NetTCPConnection[^\n]*Listen", fin):
        defauts.append("le verdict « le port écoute » n'a pas été remplacé par /sante")

    if not re.search(r'^\$NOM_TACHE_SONDE\s*=\s*"BilanPosturo-Sonde"\s*$', code, re.MULTILINE):
        defauts.append("$NOM_TACHE_SONDE absent ou différent")
    return defauts


def defauts_du_lanceur_manuel(texte):
    """Les défauts de `demarrer-serveur.bat` : lancé en console administrateur, il ne
    prend jamais le Python du PATH (audit C3-T3b), seulement un chemin donné."""
    defauts = []
    # C3-T3d1, F1 : l'élévation se juge sur le niveau d'intégrité du jeton, jamais par
    # `net session`, qui exige le service Serveur (LanmanServer) : arrêté, il répondait
    # « non élevé » à une console administrateur, et le Python du PATH repartait.
    if "S-1-16-12288" not in texte or "S-1-16-16384" not in texte:
        defauts.append("l'élévation n'est pas détectée sur le niveau d'intégrité du jeton")
    if "net session" in texte:
        defauts.append("l'élévation dépend encore du service Serveur (net session)")
    if 'if not "%~1"=="" set "PYTHON=%~1"' not in texte:
        defauts.append("le chemin du Python n'est pas pris en argument")
    if 'if not errorlevel 1 if "%~1"=="" (' not in texte or "exit /b 1" not in texte:
        defauts.append("l'élévation sans argument n'est pas refusée")
    if '"%PYTHON%" serveur\\serveur.py' not in texte:
        defauts.append("le serveur n'est pas lancé par la variable PYTHON")
    if re.search(r"^\s*python\s", texte, re.MULTILINE):
        defauts.append("un `python` nu est lancé")
    return defauts


SCRIPT_PREPARATION = RACINE / "preparer-poste.ps1"

# Ce qu'un poste nu n'a pas le droit de faire : `preparer-poste.ps1` ne télécharge rien (le
# Python vient de fournitures\\, rapatrié chez l'éditeur) et ne touche jamais au réseau du PC
# (D3 : la réservation se pose dans la box, l'installateur la fait confirmer).
APPELS_INTERDITS_A_LA_PREPARATION = re.compile(
    r"(?<![\w-])(?:pip(?:3)?|Invoke-WebRequest|Invoke-RestMethod|Start-BitsTransfer|bitsadmin"
    r"|curl|wget|iwr|irm|Set-NetIPAddress|New-NetIPAddress|Set-DnsClientServerAddress"
    r"|Set-NetIPInterface|netsh|Net\.WebClient|WebClient)(?![\w-])", re.IGNORECASE)

# Les écritures HORS de `Program Files\\BilanPosturo` : tout ce qui ne vient pas de la pose
# du Python. L'étape 2 (le contrôle) les précède toutes : sur un poste refusé, le seul dossier
# créé est celui du Python (C3-T3d, §6 étape 10).
ECRITURES_HORS_DU_PYTHON = re.compile(
    r"(?<![\w-])(?:proteger-racine|certificat\s+--adresse|--config|Import-Certificate"
    r"|Set-Content|Add-Content|Out-File|Copy-Item|Move-Item|Set-Acl"
    r"|Register-ScheduledTask|New-NetFirewall\w*|Set-NetFirewall\w*)(?![\w-])", re.IGNORECASE)


ETAPES_DE_LA_PREPARATION = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10)
APPEL_DE_LA_PROTECTION = "$installationPy proteger-racine"
APPEL_DU_CERTIFICAT = "$installationPy certificat --adresse $adressePc"
APPEL_DE_LA_PROTECTION_PS = "& $pythonConsole -B $installationPy proteger-racine"
# Une valeur de l'étape 3 (adresse, MAC, passerelle) dans un message de refus : elle finirait dans
# une capture d'écran envoyée au support (D-d11 : à l'écran seulement, jamais dans un refus).
VARIABLES_DE_L_ADRESSE = re.compile(r"\$(?:adresse|adressePc|mac|passerelle|octets|choix)\b", re.IGNORECASE)
# Une valeur de l'identité (C3-T3d d3) dans un message : même raison, une capture d'écran la porterait
# au support. `$fichierIdentite` (un chemin) n'en est pas une.
VARIABLES_DE_L_IDENTITE = re.compile(
    r"\$(?:identite|logo|nomLogo|sourceLogo|dossierLogo)\b", re.IGNORECASE)
# Le mot de passe n'a AUCUNE entrée dans ce script : ni paramètre, ni variable d'environnement, ni
# chaîne sécurisée, ni identifiants PowerShell. Il se tape dans `getpass`, au clavier (D6).
SECRETS_INTERDITS_A_LA_PREPARATION = re.compile(
    r"SecureString|Get-Credential|-AsPlainText|\$env:\w*(?:mot|pass|ident|pwd)"
    r"|--(?:mot|pass|identifiant|password)", re.IGNORECASE)
APPEL_DE_L_IMPORT = "& $pythonConsole -B $serveurPy --config --identite $fichierIdentite"


def defauts_de_l_adresse_et_du_certificat(code, controle):
    """Les règles des étapes 3 et 5 à 9 (C3-T3d2), jugées sur `code` (commentaires retirés) ;
    `controle` est la position de l'appel de l'étape 2. Chacune a sa mutation dans
    `PreparationDuPoste`."""
    defauts = []
    # Le magasin de la MACHINE, jamais celui d'un utilisateur : le compte qui installe n'est pas
    # forcément celui du praticien, et l'import utilisateur ouvre une boîte de dialogue.
    if "CurrentUser" in code:
        defauts.append("l'autorité est posée dans le magasin d'un utilisateur (CurrentUser)")
    if "Cert:\\LocalMachine\\Root" not in code:
        defauts.append("l'autorité n'est pas posée dans Cert:\\LocalMachine\\Root")
    # Ordre 5 -> 6 -> 7 -> 8 : la racine est protégée AVANT qu'une clé n'y soit écrite, puis
    # de nouveau pour que les clés neuves soient réservées à SYSTEM et aux administrateurs.
    protections = [m.start() for m in re.finditer(re.escape(APPEL_DE_LA_PROTECTION), code)]
    certificat = code.find(APPEL_DU_CERTIFICAT)
    magasin = code.find("Import-Certificate")
    if len(protections) != 2:
        defauts.append("la racine doit être protégée deux fois (avant et après les clés)")
    elif certificat < 0 or magasin < 0 or not protections[0] < certificat < protections[1] < magasin:
        defauts.append("l'ordre protection, certificat, protection, magasin n'est pas respecté")
    # Rien n'écrit entre l'étape 3 et la protection : c'est ce qui borne la fenêtre où un compte
    # ordinaire peut encore remplacer ce que SYSTEM exécutera (audit C3-T3d1, observation 1).
    # L'étape 4 (d3) créera config.json et sera la seule écriture admise dans cet intervalle.
    # L'étape 4 (d3) est la SEULE à écrire dans cet intervalle, et deux écritures seulement y sont
    # admises : `serveur.py --config` (qui crée config.json) et la copie du logo sous
    # `$dossierLogo` (formulaire\\images\\cabinet) ; tout le reste rougit.
    fin_etape_3 = code.find("Arreter-Si 3")
    if protections and fin_etape_3 >= 0:
        entre = code[fin_etape_3:protections[0]]
        for m in ECRITURES_HORS_DU_PYTHON.finditer(entre):
            ligne = entre[entre.rfind("\n", 0, m.start()) + 1:entre.find("\n", m.start())]
            if "--config" in m.group(0) or (m.group(0).lower() == "copy-item"
                                            and "$dossierLogo" in ligne):
                continue
            defauts.append("écriture « %s » entre l'étape 3 et la protection de la racine"
                           % m.group(0))
    # La réservation est confirmée par le praticien ou déclarée par la CI, jamais supposée.
    if not re.search(r'if \(\$ReservationFaite\) \{[^}]*\} else \{\s*\$reponse = Read-Host[^}]*'
                     r'-ne "oui"\)\s*\{\s*throw', code):
        defauts.append("la réservation de l'adresse n'est pas confirmée")
    # L'étape 3 ne choisit qu'une interface en service avec une passerelle, et refuse l'ambiguïté.
    # C3-T3e e4 : jamais `Get-NetIPConfiguration`, dont une erreur sur une seule carte, attrapée
    # par le `try` de l'installateur, emporte le relevé entier.
    if "Get-NetIPConfiguration" in code:
        defauts.append("le relevé repasse par Get-NetIPConfiguration")
    if '-DestinationPrefix "0.0.0.0/0"' not in code:
        defauts.append("la route par défaut n'est pas relevée")
    # Chaque lecture du réseau sous son propre `try`, et son erreur versée au relevé.
    for commande in ("Get-NetRoute", "Get-NetAdapter", "Get-NetIPAddress"):
        appels = re.findall(r"(?<![\w-])%s(?![\w-])" % commande, code)
        gardes = re.findall(
            r"try \{\s*\$\w+ = @\(%s [^\n]*-ErrorAction SilentlyContinue "
            r"-ErrorVariable \+erreursDuReleve\)\s*\} catch \{ \$erreursDuReleve \+= \$_ \}" % commande,
            code)
        if len(appels) != 1 or len(gardes) != 1:
            defauts.append("la lecture par %s n'est pas gardée" % commande)
    if "if ($adaptateurs.Count -eq 1) { $adaptateur = $adaptateurs[0] }" not in code:
        defauts.append("deux adaptateurs au même numéro passent pour une carte lisible")
    # La passerelle affichée : celle de la carte choisie, et de sa route de plus faible métrique.
    if "$passerelle = @($choix[0].Interface.IPv4DefaultGateway)[0].NextHop" not in code:
        defauts.append("la passerelle affichée n'est pas celle de la carte choisie")
    if "Where-Object { $_.InterfaceIndex -eq $index } | Sort-Object -Property RouteMetric)" not in code:
        defauts.append("la route de plus faible métrique n'est pas la première")
    # Audit e4, F-1 : une carte virtuelle ou sur liaison est signalée AVANT la confirmation.
    signalement = re.search(
        r"if \(\$choix\[0\]\.Interface\.NetAdapter\.HardwareInterface -eq \$false -or "
        r'\$passerelle -eq "0\.0\.0\.0"\) \{\s*Write-Warning', code)
    question = code.find("$reponse = Read-Host")
    if signalement is None or question < 0 or signalement.start() > question:
        defauts.append("une carte virtuelle n'est pas signalée avant la confirmation")
    # F-2 : sous un relevé incomplet, le menu et le refus disent quoi faire sans la bonne carte.
    consigne = re.search(
        r'if \(\$releveIncomplet\) \{\s*\$sortie = "[^"]*VPN[^"]*"\s*'
        r'Write-Host "[^"]*n\'en choisir aucune[^"]*\$sortie"\s*'
        r'\$refusDuNumero = "[^"]*\$sortie"', code)
    invite = code.find("Read-Host 'Numero de la ligne")
    if consigne is None or invite < 0 or consigne.start() > invite:
        defauts.append("le menu ne dit pas quoi faire quand la carte du cabinet manque")
    if 'throw "$refusDuNumero Aucune adresse' not in code:
        defauts.append("le refus du numéro ne reprend pas la consigne")
    # C3-T3e e1 : une carte que Windows n'arrive pas à décrire (Hyper-V) n'arrête pas le relevé ;
    # elle est signalée, interdit de choisir à la place de la personne, et un relevé en échec ne
    # se confond pas avec un PC débranché.
    if not re.search(r"\$illisibles = @\(\$releve \| Where-Object \{ -not \$_\.NetAdapter \}\)\s*"
                     r"foreach \(\$carte in \$illisibles\) \{\s*Write-Warning", code):
        defauts.append("une carte illisible n'est plus signalée")
    if "$releveIncomplet = ($illisibles.Count -gt 0 -or $pannesDuReleve.Count -gt 0) -and -not $Adresse" \
            not in code or not re.search(r"if \(\$releveIncomplet\) \{\s*throw", code):
        defauts.append("un relevé incomplet n'interdit plus le choix automatique")
    if not re.search(r'\$pannesDuReleve = @\(\$erreursDuReleve \| Where-Object \{\s*'
                     r'"\$\(\$_\.FullyQualifiedErrorId\)" -notlike "CmdletizationQuery_NotFound\*" \}\)', code):
        defauts.append("une route ou un profil absent passe pour une panne du relevé")
    if not re.search(r"if \(\$pannesDuReleve\.Count -gt 0\) \{\s*Write-Warning", code):
        defauts.append("une erreur du relevé n'est plus signalée")
    if not re.search(r"if \(\$interfaces\.Count -eq 0 -and \(\$illisibles\.Count -gt 0 -or "
                     r"\$pannesDuReleve\.Count -gt 0\)\) \{\s*throw", code):
        defauts.append("un relevé en échec se confond avec un PC non relié")
    # Sous le suivi, l'étape 10 ne demande pas de taper la commande qui va être jouée.
    retour, consigne = code.find("if ($Suivi) { return }"), code.find('"Preparation terminee.')
    if retour < 0 or retour > consigne:
        defauts.append("le double-clic demande encore de taper la commande")
    # C3-T3e e1 : le suivi est appelé à la fin de chaque étape, et sous lui seul le choix d'une
    # interface se fait à l'écran, une réponse hors de la liste étant refusée.
    if not re.search(r"function Arreter-Si\(\[int\]\$etape\) \{\s*"
                     r"if \(\$Suivi\) \{ & \$Suivi \$etape \$adressePc \$pythonw \}", code):
        defauts.append("le suivi n'est plus appelé à la fin de chaque étape")
    if not re.search(r"if \(\(\$choix\.Count -gt 1 -or \$releveIncomplet\) -and \$Suivi\) \{", code):
        defauts.append("le choix à l'écran n'est pas réservé au suivi")
    if not re.search(r"-or \[int\]\$numero -gt \$choix\.Count\) \{\s*throw", code):
        defauts.append("un numéro hors de la liste n'est pas refusé")
    if not re.search(r'Where-Object \{[^}]*\$_\.NetAdapter\.Status -eq "Up"[^}]*\$_\.IPv4DefaultGateway', code):
        defauts.append("la passerelle (interface en service) n'est pas exigée")
    for condition, motif in (("$interfaces.Count -eq 0", "l'absence d'interface n'est pas refusée"),
                             ("$choix.Count -eq 0", "une adresse désignée introuvable n'est pas refusée"),
                             ("$choix.Count -gt 1", "plusieurs interfaces ne sont pas refusées")):
        if not re.search(re.escape(condition) + r"\)\s*\{\s*throw", code):
            defauts.append(motif)
    for exigence, motif in (("$octets[0] -eq 10", "les plages privées ne sont pas jugées"),
                            ("PrefixOrigin", "une adresse posée à la main n'est pas signalée"),
                            ("NextHop", "la passerelle n'est pas affichée"),
                            ("MacAddress", "l'adresse MAC n'est pas affichée")):
        if exigence not in code:
            defauts.append(motif)
    for ligne in code.split("\n"):
        if re.match(r"\s*throw\b", ligne) and VARIABLES_DE_L_ADRESSE.search(ligne):
            defauts.append("une valeur de l'étape 3 dans un refus : " + ligne.strip()[:60])
    # L'autorité n'est dite posée qu'une fois relue par son empreinte.
    if "Thumbprint" not in code or not re.search(
            r"-not \(Test-Path -LiteralPath \(Join-Path \$magasin \$empreinteAutorite\)\)\)\s*\{\s*throw",
            code):
        defauts.append("la présence de l'autorité dans le magasin n'est pas vérifiée par l'empreinte")
    # « Pour la tablette » : le certificat PUBLIC et sa consigne, jamais une clé.
    if "Pour la tablette" not in code or "CommonDesktopDirectory" not in code:
        defauts.append("le dossier Pour la tablette est absent")
    if re.search(r"\.pem|autorite-cle|cle\.pem|PRIVATE", code, re.IGNORECASE):
        defauts.append("une clé est nommée dans le script : le dossier Pour la tablette n'en porte jamais")
    return defauts


def defauts_de_l_identite(code):
    """Les règles de l'étape 4 et du récapitulatif (C3-T3d d3), jugées sur `code` (commentaires
    retirés). Chacune a sa mutation dans `PreparationDuPoste`."""
    defauts = []
    debut = code.find('Write-Host "Etape 4 :')
    fin = code.find('Write-Host "Etape 5 :')
    if debut < 0 or fin < debut:
        return ["l'étape 4 est absente ou hors de sa place"]
    bloc = code[debut:fin]
    appel = bloc.find(APPEL_DE_L_IMPORT)
    # L'identité s'importe, au premier plan, par le serveur lui-même : le script ne la lit que
    # pour le logo, et ne la recopie jamais dans config.json.
    if bloc.count(APPEL_DE_L_IMPORT) != 1:
        defauts.append("l'identité n'est pas importée par serveur.py --config --identite")
    # Un config.json qui porte déjà un mot de passe est CONSERVÉ : l'appel est dans la branche
    # `else`, jamais dans la première (M-d3.5 : sinon un rejeu écraserait le mot de passe).
    saut = re.search(r'if \(\$identifiantsPoses\) \{\s*Write-Host "[^"]*conserve[^"]*"\s*\} else \{', bloc)
    if saut is None or appel < saut.end():
        defauts.append("un config.json qui porte un mot de passe n'est pas conservé")
    # Un mot de passe VIDE n'est pas un mot de passe : la chaîne doit avoir un contenu.
    if not re.search(r"\$configLue\.mot_de_passe -is \[string\]\) -and \$configLue\.mot_de_passe\.Trim\(\)", bloc):
        defauts.append("la présence d'un mot de passe n'est pas lue dans config.json")
    if not re.search(r"catch \{\s*throw \"config\.json est illisible", bloc):
        defauts.append("un config.json illisible peut être écrasé en silence")
    if not re.search(r"if \(-not \(Test-Path -LiteralPath \$fichierIdentite\)\) \{\s*throw", bloc):
        defauts.append("une identité absente du paquet n'est pas refusée")
    if appel >= 0 and not re.search(r"\$LASTEXITCODE -ne 0\) \{\s*throw", bloc[appel:]):
        defauts.append("le code de sortie de l'import n'est pas jugé")
    if appel >= 0 and not re.search(
            r"-not \(Test-Path -LiteralPath \$fichierConfig\)\) \{\s*throw", bloc[appel:]):
        defauts.append("config.json n'est pas relu après l'import")
    # Le logo : sa forme est jugée AVANT la copie, et la destination est sous formulaire\\images\\cabinet.
    copie = bloc.find("Copy-Item")
    forme = bloc.find("-notmatch '^images/cabinet/")
    if copie < 0 or forme < 0 or forme > copie:
        defauts.append("la forme du logo n'est pas jugée avant sa copie")
    if "formulaire\\images\\cabinet" not in bloc:
        defauts.append("le logo n'est pas copié sous formulaire\\images\\cabinet")
    # Aucune entrée pour un secret, aucune valeur d'identité dans un message.
    for m in SECRETS_INTERDITS_A_LA_PREPARATION.finditer(code):
        defauts.append("un secret a une entrée dans le script : « %s »" % m.group(0))
    for ligne in code.split("\n"):
        if re.match(r"\s*(?:throw|Write-Host|Write-Warning)\b", ligne) \
                and VARIABLES_DE_L_IDENTITE.search(ligne):
            defauts.append("une valeur de l'identité dans un message : " + ligne.strip()[:60])
    # L'étape 5 suit l'import IMMÉDIATEMENT : entre l'appel et la protection, rien n'écrit.
    protection = code.find(APPEL_DE_LA_PROTECTION)
    if appel >= 0 and protection >= 0:
        apres = code[debut + appel + len(APPEL_DE_L_IMPORT):protection]
        for m in ECRITURES_HORS_DU_PYTHON.finditer(apres):
            defauts.append("écriture « %s » entre l'import de l'identité et la protection"
                           % m.group(0))
    # Le récapitulatif donne la commande EXACTE de l'installateur, avec le Python embarqué.
    if 'Write-Host "Etape 10 :' not in code or \
            'Write-Host "    .\\installer-demarrage.ps1 -Python `\"$pythonw`\""' not in code:
        defauts.append("le récapitulatif ne donne pas la commande d'installer-demarrage.ps1")
    return defauts


def defauts_de_la_preparation(brut):
    """Les défauts de `preparer-poste.ps1` (octets), liste vide si tout va bien.

    Un contrôle d'ordre et de présence, jamais une exécution : celle-ci est jouée par
    `PythonEmbarqueSousWindows`. Chaque règle a sa mutation dans `PreparationDuPoste`."""
    defauts = []
    if not brut.startswith(b"\xef\xbb\xbf"):
        defauts.append("BOM absent")
    corps = brut.decode("utf-8-sig")
    if re.search(r"(?<!\r)\n", corps) or "\r" in corps.replace("\r\n", ""):
        defauts.append("fins de ligne autres que CRLF")
    if any(ord(c) > 127 for c in corps):
        defauts.append("caractère non ASCII (les messages s'écrivent sans accent)")
    texte = corps.replace("\r\n", "\n")
    if not re.search(r"^#Requires -RunAsAdministrator\s*$", texte, re.MULTILINE):
        defauts.append("#Requires -RunAsAdministrator absent")
    if not re.search(r'^\$ErrorActionPreference = "Stop"\s*$', texte, re.MULTILINE):
        defauts.append("$ErrorActionPreference = \"Stop\" absent")
    if not re.search(r"^\$racine = \$PSScriptRoot\s*$", texte, re.MULTILINE):
        defauts.append("la racine n'est pas le dossier du script")
    if not re.search(r'param\(\[int\]\$ArreterApres = -1, \[string\]\$Adresse = "", '
                     r"\[switch\]\$ReservationFaite, \[scriptblock\]\$Suivi\)", texte):
        defauts.append("-ArreterApres, -Adresse, -ReservationFaite ou -Suivi absent")
    code = _retirer_commentaires(texte)
    for m in APPELS_INTERDITS_A_LA_PREPARATION.finditer(code):
        defauts.append("appel interdit « %s »" % m.group(0))
    etapes = [code.find("Etape %d :" % n) for n in ETAPES_DE_LA_PREPARATION]
    if -1 in etapes or etapes != sorted(etapes):
        defauts.append("les étapes %s ne se suivent pas dans l'ordre"
                       % ", ".join(str(n) for n in ETAPES_DE_LA_PREPARATION))
    pose = code.find("Expand-Archive")
    controle = code.find("controler-poste --python")
    if pose < 0 or controle < 0 or pose > controle:
        defauts.append("le Python n'est pas posé avant d'être jugé par controler-poste")
    for m in ECRITURES_HORS_DU_PYTHON.finditer(code):
        if controle < 0 or m.start() < controle:
            defauts.append("écriture « %s » avant l'étape 2" % m.group(0))
    defauts += defauts_de_l_adresse_et_du_certificat(code, controle)
    defauts += defauts_de_l_identite(code)
    # L'empreinte de l'archive est recalculée, comparée à l'épinglée, et refusée si elle
    # diffère : tout cela AVANT d'extraire.
    empreinte = code.find("Get-FileHash")
    if empreinte < 0 or "-Algorithm SHA256" not in code[empreinte:empreinte + 80]:
        defauts.append("l'empreinte SHA-256 de l'archive n'est pas recalculée")
    elif not re.search(r"-ne \$python\.sha256\)\s*\{\s*throw", code[empreinte:pose if pose > 0 else None]):
        defauts.append("une empreinte différente de l'épinglée n'est pas refusée avant l'extraction")
    # Sans son fichier de chemins (._pth), l'isolement du Python n'existe pas : refus, et le
    # dossier partiel retiré, AVANT le renommage qui le rend définitif.
    renommage = code.find("Rename-Item")
    verification = re.search(
        r"if \(-not \(Test-Path -LiteralPath \(Join-Path \$partiel \$python\.pth\)\)\)\s*\{"
        r"\s*Remove-Item -LiteralPath \$partiel -Recurse -Force\s*throw", code)
    if verification is None or renommage < 0 or verification.start() > renommage \
            or verification.start() < pose:
        defauts.append("le fichier de chemins (._pth) n'est pas exigé entre l'extraction et le renommage")
    # Un dossier de Python déjà en place est réutilisé tel quel : la tâche peut l'exécuter.
    if re.search(r"Remove-Item\s+-LiteralPath\s+\$cible\b", code):
        defauts.append("le dossier du Python déjà en place peut être réécrit")
    if not re.search(r"if \(Test-Path -LiteralPath \$cible\) \{[^}]*reutilise tel quel", code):
        defauts.append("un dossier de Python déjà en place n'est pas réutilisé tel quel")
    return defauts


class PreparationDuPoste(unittest.TestCase):
    """C3-T3d1 : la garde statique de `preparer-poste.ps1`, et chaque règle mise en échec."""

    @classmethod
    def setUpClass(cls):
        with open(str(SCRIPT_PREPARATION), "rb") as f:
            cls.brut = f.read()
        cls.texte = cls.brut.decode("utf-8-sig")

    def muter(self, ancien, nouveau):
        self.assertEqual(self.texte.count(ancien), 1, ancien)
        return self.texte.replace(ancien, nouveau).encode("utf-8-sig")

    def test_le_script_est_conforme(self):
        self.assertEqual(defauts_de_la_preparation(self.brut), [])

    def adresse_est_privee_selon_le_script(self, texte):
        """Le prédicat `$privee` du script, traduit en Python et évalué : rien n'en est recopié
        ici, c'est le texte du script qui est jugé."""
        m = re.search(r"^\$privee = (.+?)^if \(-not \$privee\)", texte, re.MULTILINE | re.DOTALL)
        self.assertIsNotNone(m, "le prédicat $privee est introuvable")
        expression = m.group(1).replace("`\r\n", " ").replace("\r\n", " ")
        for ps, py in (("$octets", "o"), ("-eq", "=="), ("-ge", ">="), ("-le", "<="),
                       ("-and", "and"), ("-or", "or")):
            expression = expression.replace(ps, py)
        self.assertRegex(expression, r"^[ o\[\]0-9()=<>andr]+$")      # rien d'autre à évaluer
        return lambda a, b: bool(eval(expression, {"__builtins__": {}}, {"o": (a, b)}))

    def ecarts_avec_le_generateur(self, privee):
        """Les (premier, deuxième octet) où le prédicat du script et les plages IPv4 du
        générateur ne sont pas d'accord, le bouclage excepté : il vaut pour un certificat, jamais
        pour l'adresse d'un PC sur le réseau du cabinet."""
        import ast
        import ipaddress
        # La constante se lit dans la SOURCE du générateur : l'importer exigerait `cryptography`,
        # absente du Python de développement du Mac, et ce test n'en a pas besoin.
        with open(str(RACINE / "serveur" / "generer_autorite.py"), encoding="utf-8") as f:
            arbre = ast.parse(f.read())
        plages = [ast.literal_eval(n.value) for n in arbre.body
                  if isinstance(n, ast.Assign)
                  and any(getattr(c, "id", "") == "PLAGES_PERMISES" for c in n.targets)]
        self.assertEqual(len(plages), 1)
        reseaux = [ipaddress.ip_network(p) for p in plages[0] if ":" not in p]
        return [(a, b) for a in range(256) for b in range(256)
                if privee(a, b) != any(ipaddress.ip_address(bytes((a, b, 0, 1))) in r
                                       and not r.is_loopback for r in reseaux)]

    def test_les_plages_privees_du_script_sont_celles_du_generateur(self):
        # Audit C3-T3d2 : la liste était recopiée à la main (`preparer-poste.ps1`), sans lien avec
        # `PLAGES_PERMISES`. On compare, sur tout l'espace des deux premiers octets, le prédicat
        # du script aux plages du générateur.
        privee = self.adresse_est_privee_selon_le_script(self.texte)
        self.assertEqual(self.ecarts_avec_le_generateur(privee)[:5], [])

    def test_une_plage_retiree_ou_ajoutee_au_script_est_vue(self):
        # Le témoin : le même juge, sur un script dont une plage change, rougit.
        for nom, ancien, nouveau in (
                ("172.16/12 réduite", "$octets[1] -le 31", "$octets[1] -le 30"),
                ("192.168 élargie", "$octets[1] -eq 168", "$octets[1] -ge 168"),
                ("10/8 oubliée", "($octets[0] -eq 10) -or", "($octets[0] -eq 11) -or")):
            with self.subTest(nom):
                privee = self.adresse_est_privee_selon_le_script(
                    self.texte.replace(ancien, nouveau, 1))
                self.assertTrue(self.ecarts_avec_le_generateur(privee))

    def test_chaque_regle_rougit_sur_sa_mutation(self):
        crlf = "\r\n"
        mutations = {
            "BOM retiré": self.texte.encode("utf-8"),
            "fins de ligne LF": self.texte.replace(crlf, "\n").encode("utf-8-sig"),
            "accent dans le message affiché": self.muter(
                'Write-Host "Etape 0 : prealables."', 'Write-Host "Etape 0 : pr\u00e9alables."'),
            "accent dans l'en-tête": self.muter(
                "Etape 0 : prealables. Les pieces", "Etape 0 : pr\u00e9alables. Les pieces"),
            "#Requires retiré": self.muter("#Requires -RunAsAdministrator", "#Requires -Version 5"),
            "ErrorActionPreference retiré": self.muter('$ErrorActionPreference = "Stop"', "$x = 1"),
            "racine ailleurs": self.muter("$racine = $PSScriptRoot", "$racine = (Get-Location).Path"),
            "-ArreterApres retiré": self.muter(
                'param([int]$ArreterApres = -1, [string]$Adresse = "", [switch]$ReservationFaite, '
                '[scriptblock]$Suivi)', "param()"),
            "M-d1.7 Set-NetIPAddress": self.muter(
                "Arreter-Si 0" + crlf, "Arreter-Si 0" + crlf + "Set-NetIPAddress -IPAddress x" + crlf),
            "New-NetIPAddress": self.muter(
                "Arreter-Si 0" + crlf, "New-NetIPAddress -IPAddress x" + crlf + "Arreter-Si 0" + crlf),
            "Set-DnsClientServerAddress": self.muter(
                "Arreter-Si 0" + crlf, "Set-DnsClientServerAddress x" + crlf + "Arreter-Si 0" + crlf),
            "netsh": self.muter("Arreter-Si 0" + crlf, "netsh interface ip" + crlf + "Arreter-Si 0" + crlf),
            "pip": self.muter("Arreter-Si 0" + crlf, "pip install cryptography" + crlf + "Arreter-Si 0" + crlf),
            "Invoke-WebRequest": self.muter(
                "Arreter-Si 0" + crlf, "Invoke-WebRequest x" + crlf + "Arreter-Si 0" + crlf),
            "Start-BitsTransfer": self.muter(
                "Arreter-Si 0" + crlf, "Start-BitsTransfer x" + crlf + "Arreter-Si 0" + crlf),
            "curl": self.muter("Arreter-Si 0" + crlf, "curl x" + crlf + "Arreter-Si 0" + crlf),
            "écriture avant l'étape 2": self.muter(
                "Arreter-Si 1" + crlf, "Arreter-Si 1" + crlf + "& $pythonConsole installation.py proteger-racine" + crlf),
            "contrôle du poste retiré": self.muter("controler-poste --python", "sonder-sante --python"),
            "empreinte plus recalculée": self.muter("Get-FileHash -Algorithm SHA256", "Get-Item -Algorithm SHA256"),
            "M-d1.5 empreinte plus comparée": self.muter("-ne $python.sha256) {", "-eq 0) {"),
            "M-d1.6 contrôle du ._pth retiré": self.muter(
                "if (-not (Test-Path -LiteralPath (Join-Path $partiel $python.pth))) {",
                "if ($false) {"),
            "dossier existant réécrit": self.muter(
                "    # Jamais reecrit : la tache SYSTEM peut etre en train de l'executer.",
                "    Remove-Item -LiteralPath $cible -Recurse -Force"),
            "dossier existant plus réutilisé": self.muter(
                "reutilise tel quel", "remplace"),
        }
        for nom, octets in mutations.items():
            with self.subTest(nom):
                self.assertTrue(defauts_de_la_preparation(octets), nom)

    def echanger(self, premier, second):
        """Le texte du script où la PREMIÈRE occurrence de `premier` et l'unique occurrence de
        `second` ont échangé leur place, en octets."""
        self.assertEqual(self.texte.count(second), 1, second)
        echange = self.texte.replace(premier, "@@PREMIER@@", 1).replace(second, premier, 1) \
            .replace("@@PREMIER@@", second, 1)
        return echange.encode("utf-8-sig")

    def test_chaque_regle_de_l_adresse_et_du_certificat_rougit_pour_sa_raison(self):
        """C3-T3d2 : chaque mutation doit faire apparaître le défaut QUI LUI correspond, pas un
        défaut quelconque : sans cela, une règle qui ne mord plus resterait cachée derrière une
        autre (le piège le plus coûteux du dépôt)."""
        crlf = "\r\n"
        etape_7 = ('Write-Host "Etape 7 : protection des cles."' + crlf
                   + "& $pythonConsole -B $installationPy proteger-racine")
        etape_5 = ('Write-Host "Etape 5 : protection du dossier de l\'application."' + crlf
                   + "& $pythonConsole -B $installationPy proteger-racine")
        certificat = "& $pythonConsole -B $installationPy certificat --adresse $adressePc"
        # Les deux appels échangés : le certificat est fabriqué avant la première protection.
        # (la méthode vit dans la classe : un échange se fait sur le texte, pas sur des octets)
        mutations = {
            "M-d2.7 CurrentUser\\Root": (self.muter(
                'Cert:\\LocalMachine\\Root"', 'Cert:\\CurrentUser\\Root"'), "CurrentUser"),
            "plus de LocalMachine": (self.muter(
                'Cert:\\LocalMachine\\Root"', 'Cert:\\Machine\\Root"'), "LocalMachine"),
            "M-d2.6 étape 7 retirée": (self.muter(etape_7, 'Write-Host "Etape 7 : protection des cles."'),
                                       "protégée deux fois"),
            "étape 5 retirée": (self.muter(etape_5, 'Write-Host "Etape 5 : protection du dossier de l\'application."'),
                                "protégée deux fois"),
            "certificat avant la première protection": (
                self.echanger(APPEL_DE_LA_PROTECTION_PS, certificat), "ordre protection"),
            "écriture entre l'étape 3 et la protection": (self.muter(
                "Arreter-Si 3" + crlf, "Arreter-Si 3" + crlf + "Set-Content x y" + crlf),
                "entre l'étape 3"),
            "réservation jamais demandée": (self.muter("$reponse = Read-Host", "$reponse = Write-Host"),
                                            "réservation"),
            "-ReservationFaite retiré": (self.muter(
                "if ($ReservationFaite) {", "if ($false) {"), "réservation"),
            "interface sans passerelle admise": (self.muter(
                "$_.IPv4DefaultGateway -and ", ""), "passerelle"),
            "plusieurs interfaces admises": (self.muter(
                "if ($choix.Count -gt 1) {", "if ($choix.Count -gt 99) {"), "plusieurs interfaces"),
            "le relevé repasse par la fonction de Windows": (self.muter(
                "$erreursDuReleve = @()" + crlf,
                "$erreursDuReleve = @()" + crlf + "$x = Get-NetIPConfiguration" + crlf),
                "repasse par Get-NetIPConfiguration"),
            "la route par défaut n'est plus demandée": (self.muter(
                '-DestinationPrefix "0.0.0.0/0" ', ""), "route par défaut"),
            "la lecture des routes sans son catch": (self.muter(
                "+erreursDuReleve)" + crlf + "} catch { $erreursDuReleve += $_ }" + crlf + "$releve",
                "+erreursDuReleve)" + crlf + "} finally { }" + crlf + "$releve"),
                "Get-NetRoute n'est pas gardée"),
            "la lecture de la carte sans try": (self.muter(
                "try {" + crlf + "        $adaptateurs = @(Get-NetAdapter",
                "if ($true) {" + crlf + "        $adaptateurs = @(Get-NetAdapter"),
                "Get-NetAdapter n'est pas gardée"),
            "l'erreur d'une adresse n'est plus versée au relevé": (self.muter(
                "-AddressFamily IPv4 -ErrorAction SilentlyContinue -ErrorVariable +erreursDuReleve",
                "-AddressFamily IPv4 -ErrorAction SilentlyContinue"),
                "Get-NetIPAddress n'est pas gardée"),
            "la passerelle de la première route du PC": (self.muter(
                "$passerelle = @($choix[0].Interface.IPv4DefaultGateway)[0].NextHop",
                "$passerelle = $routes[0].NextHop"), "celle de la carte choisie"),
            "les routes d'une carte dans l'ordre rendu": (self.muter(
                " | Sort-Object -Property RouteMetric)", ")"), "plus faible métrique"),
            "l'adaptateur non matériel passe sans un mot": (self.muter(
                "HardwareInterface -eq $false -or ", "HardwareInterface -eq $null -or "),
                "signalée avant la confirmation"),
            "la route sur liaison passe sans un mot": (self.muter(
                ' -or $passerelle -eq "0.0.0.0"', ""), "signalée avant la confirmation"),
            "le menu incomplet n'a plus sa consigne": (self.muter(
                'Write-Host "Si la carte du cabinet', '$null = "Si la carte du cabinet'),
                "quand la carte du cabinet manque"),
            "le refus redevient « taper un numéro »": (self.muter(
                'throw "$refusDuNumero Aucune adresse',
                'throw "Numero hors de la liste. Aucune adresse'), "reprend pas la consigne"),
            "deux adaptateurs au même numéro admis": (self.muter(
                "if ($adaptateurs.Count -eq 1)", "if ($adaptateurs.Count -ge 1)"),
                "deux adaptateurs"),
            "une carte illisible n'est plus signalée": (self.muter(
                "Write-Warning (\"Windows n'a pas pu", "$null = (\"Windows n'a pas pu"),
                "plus signalée"),
            "le choix redevient automatique malgré un relevé incomplet": (self.muter(
                "if ($releveIncomplet) {" + crlf + "    throw",
                "if ($false) {" + crlf + "    throw"), "choix automatique"),
            "une erreur du relevé n'interdit plus le choix": (self.muter(
                " -or $pannesDuReleve.Count -gt 0) -and -not $Adresse", ") -and -not $Adresse"),
                "choix automatique"),
            "toute erreur passe pour une panne": (self.muter(
                '-notlike "CmdletizationQuery_NotFound*"', '-notlike "Rien*"'), "absent passe"),
            "une erreur du relevé n'est plus signalée": (self.muter(
                "if ($pannesDuReleve.Count -gt 0) {", "if ($false) {"), "plus signalée"),
            "un relevé en échec redit PC non relié": (self.muter(
                "-or $pannesDuReleve.Count -gt 0)) {", ")) {"), "non relié"),
            "l'étape 10 demande de nouveau de taper": (self.muter(
                "if ($Suivi) { return }" + crlf, ""), "de taper la commande"),
            "le suivi n'est plus appelé": (self.muter(
                "    if ($Suivi) { & $Suivi $etape $adressePc $pythonw }" + crlf, ""), "suivi"),
            "le choix à l'écran sans suivi": (self.muter(
                "$releveIncomplet) -and $Suivi", "$releveIncomplet) -and $true"),
                "réservé au suivi"),
            "un numéro hors de la liste admis": (self.muter(
                " -or [int]$numero -gt $choix.Count", ""), "hors de la liste"),
            "aucune interface admise": (self.muter(
                "if ($interfaces.Count -eq 0) {", "if ($interfaces.Count -eq 99) {"),
                "absence d'interface"),
            "plages privées non jugées": (self.muter(
                "$octets[0] -eq 10", "$octets[0] -eq 99"), "plages privées"),
            "adresse manuelle non signalée": (self.muter("PrefixOrigin", "Prefixe"), "à la main"),
            "MAC non affichée": (self.muter("MacAddress", "Mac"), "MAC"),
            "adresse dans un refus": (self.muter(
                'throw "Reservation non confirmee : la faire',
                'throw "Reservation non confirmee pour $adressePc : la faire'), "dans un refus"),
            "passerelle dans un refus": (self.muter(
                'throw "L\'adresse designee par -Adresse',
                'throw "$passerelle : L\'adresse designee par -Adresse'), "dans un refus"),
            "empreinte du magasin non vérifiée": (self.muter(
                "if (-not (Test-Path -LiteralPath (Join-Path $magasin $empreinteAutorite))) {",
                "if ($false) {"), "empreinte"),
            "une clé dans Pour la tablette": (self.muter(
                'Copy-Item -LiteralPath $fichierAutorite -Destination',
                'Copy-Item -LiteralPath (Join-Path $racine "cle.pem") -Destination'), "clé"),
            "dossier Pour la tablette retiré": (self.muter(
                'Join-Path ([Environment]::GetFolderPath("CommonDesktopDirectory")) "Pour la tablette"',
                'Join-Path $racine "tablette"'), "Pour la tablette"),
            "-Adresse retiré": (self.muter('[string]$Adresse = "", ', ""), "-Adresse"),
        }
        for nom, (octets, fragment) in mutations.items():
            with self.subTest(nom):
                trouves = defauts_de_la_preparation(octets)
                self.assertTrue(any(fragment in d for d in trouves),
                                "%s : « %s » attendu dans %s" % (nom, fragment, trouves))

    def test_chaque_regle_de_l_identite_rougit_pour_sa_raison(self):
        """C3-T3d d3 : chaque mutation de l'étape 4 ou du récapitulatif fait apparaître le défaut
        QUI LUI correspond (M-d3.5 : un config.json existant réécrit)."""
        crlf = "\r\n"
        mutations = {
            "M-d3.5 le saut du config.json existant est retiré": (self.muter(
                "if ($identifiantsPoses) {", "if ($false) {"), "n'est pas conservé"),
            "l'import n'est plus celui de l'atelier": (self.muter(
                "--config --identite $fichierIdentite", "--config"), "n'est pas importée"),
            "l'import est joué deux fois": (self.muter(
                "Arreter-Si 4" + crlf, APPEL_DE_L_IMPORT + crlf + "Arreter-Si 4" + crlf),
                "n'est pas importée"),
            "la lecture du mot de passe existant est retirée": (self.muter(
                "$configLue.mot_de_passe.Trim()", "$true"), "n'est pas lue"),
            "un config.json illisible est écrasé en silence": (self.muter(
                'throw "config.json est illisible', 'throw "config illisible'), "écrasé"),
            "une identité absente n'est plus refusée": (self.muter(
                "if (-not (Test-Path -LiteralPath $fichierIdentite)) {", "if ($false) {"),
                "identité absente"),
            "le code de sortie de l'import n'est plus jugé": (self.muter(
                "    if ($LASTEXITCODE -ne 0) {" + crlf + '        throw "La saisie',
                "    if ($false) {" + crlf + '        throw "La saisie'), "code de sortie"),
            "config.json n'est plus relu": (self.muter(
                "-not (Test-Path -LiteralPath $fichierConfig)) {", "$false) {"), "relu"),
            "la forme du logo n'est plus jugée": (self.muter(
                "-notmatch '^images/cabinet/", "-notmatch '^x/"), "forme du logo"),
            "le logo sort de formulaire\\images\\cabinet": (self.muter(
                'Join-Path $racine "formulaire\\images\\cabinet"', 'Join-Path $racine "formulaire"'),
                "sous formulaire"),
            "le logo est copié ailleurs": (self.muter(
                "-Destination (Join-Path $dossierLogo $nomLogo)",
                "-Destination (Join-Path $racine $nomLogo)"), "entre l'étape 3"),
            "une écriture après l'import": (self.muter(
                "Arreter-Si 4" + crlf, "Set-Content x y" + crlf + "Arreter-Si 4" + crlf),
                "entre l'import de l'identité"),
            "une valeur d'identité dans un refus": (self.muter(
                'throw "Le logo de l\'identite n\'a pas la forme attendue.',
                'throw "Le logo $logo de l\'identite n\'a pas la forme attendue.'),
                "valeur de l'identité"),
            "le nom du logo dans un refus": (self.muter(
                'throw "Le logo designe par l\'identite est absent',
                'throw "Le logo $nomLogo designe par l\'identite est absent'),
                "valeur de l'identité"),
            "un mot de passe en chaîne sécurisée": (self.muter(
                "Arreter-Si 4" + crlf, "$m = ConvertTo-SecureString x" + crlf + "Arreter-Si 4" + crlf),
                "secret"),
            "un mot de passe en variable d'environnement": (self.muter(
                "Arreter-Si 4" + crlf, "$m = $env:MOT_DE_PASSE" + crlf + "Arreter-Si 4" + crlf),
                "secret"),
            "le récapitulatif ne donne plus la commande": (self.muter(
                "Write-Host \"    .\\installer-demarrage.ps1 -Python", "Write-Host \"    installer"),
                "récapitulatif"),
            "le Python de la commande n'est plus passé": (self.muter(
                "-Python `\"$pythonw`\"\"", "`\"\""), "récapitulatif"),
        }
        for nom, (octets, fragment) in mutations.items():
            with self.subTest(nom):
                trouves = defauts_de_la_preparation(octets)
                self.assertTrue(any(fragment in d for d in trouves),
                                "%s : « %s » attendu dans %s" % (nom, fragment, trouves))

    def test_un_mot_de_passe_en_parametre_rougit(self):
        # Le mot de passe n'a aucune entrée non interactive (D6) : la signature du script est gardée.
        for ajout in ("[string]$MotDePasse = \"\"", "[string]$Identifiant = \"\""):
            with self.subTest(ajout):
                octets = self.muter("[scriptblock]$Suivi)", "[scriptblock]$Suivi, " + ajout + ")")
                self.assertTrue(defauts_de_la_preparation(octets))

    def test_la_forme_du_logo_du_script_est_celle_du_serveur(self):
        # La forme jugée par le script n'est pas une liste tenue à la main : elle se compare, à
        # l'octet, au motif du serveur (`FORME_LOGO_CLIENT`), ancré en fin de chaîne par `\\z`
        # (le `$` de .NET accepterait un saut de ligne final).
        trouve = re.search(r"-notmatch '(\^images/cabinet/[^']*)'", self.texte)
        self.assertIsNotNone(trouve, "la forme du logo est introuvable dans le script")
        self.assertEqual(trouve.group(1), "^" + serveur.FORME_LOGO_CLIENT.pattern + "\\z")
        prefixe = re.search(r'StartsWith\("([^"]*)"\)', self.texte)
        self.assertIsNotNone(prefixe)
        self.assertTrue(serveur.FORME_LOGO_CLIENT.pattern.startswith(prefixe.group(1)))

    def test_une_etape_avant_les_prealables_ou_dans_le_desordre_rougit(self):
        # Les étapes se lisent dans l'ordre du fichier : 1 avant 0 est un défaut.
        texte = self.texte
        a, b = texte.index("Write-Host \"Etape 0"), texte.index("Write-Host \"Etape 1")
        desordre = (texte[:a] + "Write-Host \"Etape 9 : x.\"\r\n" + texte[b:]).encode("utf-8-sig")
        self.assertTrue(defauts_de_la_preparation(desordre))

    def test_l_extraction_apres_le_controle_rougit(self):
        # Le Python doit être posé AVANT d'être jugé : un contrôle placé avant l'extraction
        # jugerait un dossier qui n'existe pas.
        crlf = "\r\n"
        texte = self.texte
        controle = "& $pythonConsole -B $installationPy controler-poste --python $pythonw" + crlf
        self.assertEqual(texte.count(controle), 1)
        deplace = texte.replace(controle, "").replace(
            "    Expand-Archive", controle + "    Expand-Archive").encode("utf-8-sig")
        self.assertTrue(defauts_de_la_preparation(deplace))

    def test_le_garde_ne_garde_rien_sans_ses_ancrages(self):
        # Le détecteur d'appels interdits voit bien ce qu'il doit voir.
        for texte in ("pip install x", "Invoke-WebRequest u", "Start-BitsTransfer", "curl x",
                      "Set-NetIPAddress", "New-NetIPAddress", "Set-DnsClientServerAddress",
                      "netsh x"):
            with self.subTest(texte):
                self.assertIsNotNone(APPELS_INTERDITS_A_LA_PREPARATION.search(texte))
        for texte in ("python-pipeline", "Expand-Archive", "$empreinte", "Get-FileHash"):
            with self.subTest(texte):
                self.assertIsNone(APPELS_INTERDITS_A_LA_PREPARATION.search(texte))

    def test_la_preparation_n_est_pas_dans_les_scripts_servis_a_la_mise_a_jour(self):
        # D-d3 : le poste nu n'est jamais une mise à jour. maj.py refuserait l'archive en
        # entier (CHEMIN_PROTEGE) si ce script y entrait ; il n'est donc pas dans la liste.
        self.assertNotIn("preparer-poste.ps1", maj.FICHIERS_RACINE_ADMIS)
        self.assertNotIn("fournitures/", maj.PREFIXES_ADMIS)


class DroitsDeLInstallateur(unittest.TestCase):
    """C3-T3b, sans PowerShell : l'enchaînement, et la garde qui le juge mise en échec."""

    @classmethod
    def setUpClass(cls):
        cls.installateur = _lire_script(SCRIPT_INSTALLATION).replace("\r\n", "\n")

    def muter(self, texte, ancien, nouveau, fois=1):
        self.assertEqual(texte.count(ancien), fois, ancien)
        return texte.replace(ancien, nouveau)

    def test_le_script_est_conforme(self):
        self.assertEqual(defauts_des_droits(self.installateur), [])
        self.assertEqual(verifier_ordre_des_effets(self.installateur), [])
        self.assertEqual(defauts_de_l_installateur(self.installateur), [])
        self.assertEqual(defauts_du_chiffrement(self.installateur), [])

    def test_le_motif_des_effets_reconnait_les_droits_et_la_sonde(self):
        for texte in ("icacls x /reset", "& $p -B $i proteger-racine", "icacls.exe y",
                      "& $p -B $i sonder-depot"):
            with self.subTest(texte):
                self.assertTrue(EFFETS_DE_BORD.search(texte), texte)
        # Les commandes en lecture seule ne sont pas des effets.
        for texte in ("& $p -B $i controler --python $x", "& $p -B $i sonder-sante --port 1"):
            with self.subTest(texte):
                self.assertIsNone(EFFETS_DE_BORD.search(texte), texte)

    def test_une_commande_a_effet_ajoutee_au_module_est_couverte(self):
        with unittest.mock.patch.object(installation, "COMMANDES_A_EFFET",
                                        installation.COMMANDES_A_EFFET + ("nettoyer-tout",)):
            motif = re.compile(
                r"\b(?:" + "|".join(re.escape(c) for c in installation.COMMANDES_A_EFFET)
                + r")(?![\w-])")
            self.assertTrue(motif.search("& $p -B $i nettoyer-tout"))
        # Et le motif du test, construit à l'import, lit bien la liste du module.
        for commande in installation.COMMANDES_A_EFFET:
            self.assertTrue(EFFETS_DE_BORD.search(commande), commande)

    def test_la_pose_des_droits_avant_la_sortie_de_verifier_rougit_la_garde_d_ordre(self):
        # M11 : l'appel déplacé avant le bloc -Verifier.
        t = self.installateur
        appel = "& $pythonConsole -B $installation proteger-racine\n"
        texte = self.muter(t, appel, "").replace(
            "if ($Verifier) {", appel + "if ($Verifier) {", 1)
        self.assertTrue(verifier_ordre_des_effets(texte))
        self.assertTrue(defauts_des_droits(texte))
        self.assertTrue(defauts_de_l_installateur(texte))

    def test_la_garde_des_droits_mord(self):
        t = self.installateur
        controle = "& $pythonConsole -B $installation controler --python $pythonw\n"
        droits = "& $pythonConsole -B $installation proteger-racine\n"
        cas = {
            "contrôle retiré": self.muter(t, controle, ""),
            "contrôle après -Verifier": self.muter(t, controle, "").replace(
                "# --- Decision sur le chiffrement", controle + "# --- Decision sur le chiffrement", 1),
            "contrôle sans arrêt": self.muter(
                t, "Controles prealables refuses (motif ci-dessus). Rien n'a ete installe, la tache existante n'a pas ete touchee.",
                "x").replace('throw "x"', 'Write-Host "x"'),
            "droits non posés": self.muter(t, droits, ""),
            "droits sans arrêt": self.muter(
                t, 'throw "Les droits du dossier de l\'application n\'ont pas pu etre poses',
                'Write-Host "Les droits du dossier de l\'application n\'ont pas pu etre poses'),
            "droits après la tâche": self.muter(t, droits, "").replace(
                "$action = New-ScheduledTaskAction -Execute $pythonw", droits +
                "$action = New-ScheduledTaskAction -Execute $pythonw", 1),
            "droits avant la décision": self.muter(t, droits, "").replace(
                "if ($refus) {\n    throw", droits + "if ($refus) {\n    throw", 1),
            "sonde non retirée dans un finally": self.muter(
                t, "} finally {\n    Unregister-ScheduledTask -TaskName $NOM_TACHE_SONDE -Confirm:$false -ErrorAction SilentlyContinue\n}",
                "} finally {\n    Write-Host 'fin'\n}"),
            "sonde sans finally": self.muter(
                t, "} finally {\n    Unregister-", "}\nif ($true) {\n    Unregister-"),
            "sonde orpheline non retirée": self.muter(
                t, "Unregister-ScheduledTask -TaskName $NOM_TACHE_SONDE -Confirm:$false -ErrorAction SilentlyContinue\n$resultatSonde = $null",
                "$resultatSonde = $null"),
            "verdict de la sonde ignoré": self.muter(
                t, "if ($resultatSonde -ne 0) {\n    throw", "if ($resultatSonde -ne 0) {\n    Write-Warning"),
            "code de la sonde non testé": self.muter(
                t, "if ($resultatSonde -ne 0) {", "if ($false) {"),
            "absence de verdict acceptée": self.muter(
                t, "if ($null -eq $resultatSonde) {\n    throw", "if ($null -eq $resultatSonde) {\n    Write-Warning"),
            "sonde avec déclencheur": self.muter(
                t, "-Principal $principal -Settings $reglagesSonde", "-Trigger $declencheur -Principal $principal -Settings $reglagesSonde"),
            "sonde sans SYSTEM": self.muter(
                t, "-Principal $principal -Settings $reglagesSonde", "-Settings $reglagesSonde"),
            "sonde par pythonw": self.muter(
                t, "New-ScheduledTaskAction -Execute $pythonConsole `\n        -Argument ('-B \"' + $installation + '\" sonder-depot')",
                "New-ScheduledTaskAction -Execute $pythonw `\n        -Argument ('-B \"' + $installation + '\" sonder-depot')"),
            "tâche existante non arrêtée": self.muter(
                t, "    Stop-ScheduledTask -TaskName $NOM_TACHE\n", "    Write-Host 'arret'\n"),
            "/sante remplacé par l'écoute du port": self.muter(
                t, "& $pythonConsole -B $installation sonder-sante --port $port\nif ($LASTEXITCODE -ne 0) {",
                "$ecoute = Get-NetTCPConnection -State Listen -LocalPort $port\nif (-not $ecoute) {"),
            "/sante refusé sans code de sortie": self.muter(
                t, "journal.log et technique.log, ou lancer demarrer-serveur.bat (console administrateur) pour afficher l'erreur.\"\n    exit 1",
                "journal.log et technique.log, ou lancer demarrer-serveur.bat (console administrateur) pour afficher l'erreur.\"\n    exit 0"),
            "/sante refusé sans dire où lire": self.muter(
                t, "Voir journal.log et technique.log", "Voir la documentation"),
            "paramètre -Python retiré": self.muter(
                t, "param([switch]$Verifier, [string]$DerogationChiffrement, [string]$Python)",
                "param([switch]$Verifier, [string]$DerogationChiffrement)"),
            "-Python ignoré": self.muter(
                t, "    $pythonw = [System.IO.Path]::GetFullPath($Python)\n", "    $pythonw = $null\n"),
            # Audit C3-T3b : un chemin relatif serait jugé ici et exécuté ailleurs.
            "-Python relatif accepté": self.muter(
                t, "    if (-not [System.IO.Path]::IsPathRooted($Python)) {",
                "    if ($false) {"),
            "-Python non résolu": self.muter(
                t, "    $pythonw = [System.IO.Path]::GetFullPath($Python)\n", "    $pythonw = $Python\n"),
            "icacls appelé par le script": t + "\nicacls $racine /reset\n",
            "nom de la sonde changé": self.muter(
                t, '$NOM_TACHE_SONDE = "BilanPosturo-Sonde"', '$NOM_TACHE_SONDE = "BilanPosturo-Essai"'),
        }
        for nom, texte in cas.items():
            with self.subTest(nom):
                self.assertTrue(defauts_des_droits(texte), nom)

    def test_le_desinstallateur_retire_la_sonde(self):
        texte = _lire_script(SCRIPT_DESINSTALLATION).replace("\r\n", "\n")
        self.assertEqual(defauts_du_desinstallateur(texte), [])
        for nom, mutation in {
            "sonde non retirée": texte.replace(
                "Unregister-ScheduledTask -TaskName $NOM_TACHE_SONDE", "Write-Host x"),
            "nom différent": texte.replace(
                '$NOM_TACHE_SONDE = "BilanPosturo-Sonde"', '$NOM_TACHE_SONDE = "BilanPosturo-Essai"'),
            "retrait après la sortie de repos": texte.replace(
                "Unregister-ScheduledTask -TaskName $NOM_TACHE_SONDE", "Write-Host x", 1)
            + "\nUnregister-ScheduledTask -TaskName $NOM_TACHE_SONDE\n",
        }.items():
            with self.subTest(nom):
                self.assertTrue(defauts_du_desinstallateur(mutation), nom)

    def test_le_nom_de_la_sonde_est_le_meme_aux_deux_endroits(self):
        motif = r'^\$NOM_TACHE_SONDE\s*=\s*"([^"]+)"\s*$'
        a = re.search(motif, self.installateur, re.MULTILINE)
        b = re.search(motif, _lire_script(SCRIPT_DESINSTALLATION), re.MULTILINE)
        self.assertTrue(a and b)
        self.assertEqual(a.group(1), b.group(1))
        # Et le motif du retrait d'une tâche du cabinet ne confond pas la sonde avec les autres.
        self.assertTrue(a.group(1).startswith("BilanPosturo-"))

    def test_l_en_tete_ne_conseille_plus_le_clic_droit(self):
        for chemin in (SCRIPT_INSTALLATION, RACINE / "docs" / "LISEZMOI.txt",
                       RACINE / "docs" / "exploitation.md"):
            self.assertEqual(
                len(re.findall("clic droit", _lire_script(chemin), re.IGNORECASE)), 0, chemin.name)
        self.assertEqual(
            len(re.findall("right-click", (RACINE / "docs" / "READ-ME-FIRST.txt").read_text(
                encoding="utf-8"), re.IGNORECASE)), 0)
        self.assertGreaterEqual(
            (RACINE / "docs" / "exploitation.md").read_text(encoding="utf-8").count(
                "pour tous les utilisateurs"), 1)
        self.assertGreaterEqual(
            len(re.findall("for all users", (RACINE / "docs" / "READ-ME-FIRST.txt").read_text(
                encoding="utf-8"), re.IGNORECASE)), 1)

    # --- Audit C3-T3b : ce que les fiches font lancer en administrateur ---------

    def test_le_lanceur_manuel_refuse_le_python_du_path_en_console_administrateur(self):
        bat = _lire_script(RACINE / "demarrer-serveur.bat").replace("\r\n", "\n")
        self.assertEqual(defauts_du_lanceur_manuel(bat), [])
        for nom, mutation in {
            "niveau d'intégrité retiré": self.muter(bat, "S-1-16-12288", "S-1-16-8192"),
            "net session rétabli": self.muter(
                bat, "whoami /groups | findstr", "net session >nul 2>&1 & rem findstr"),
            "plus de refus sans argument": self.muter(
                bat, 'if not errorlevel 1 if "%~1"=="" (', 'if not errorlevel 1 if "%~1"=="x" ('),
            "le PATH reprend la main": self.muter(
                bat, '"%PYTHON%" serveur\\serveur.py', "python serveur\\serveur.py"),
            "l'argument est ignoré": self.muter(
                bat, 'if not "%~1"=="" set "PYTHON=%~1"', "rem"),
        }.items():
            with self.subTest(nom):
                self.assertTrue(defauts_du_lanceur_manuel(mutation), nom)

    def test_les_fiches_donnent_un_python_controle_pour_toute_commande_elevee(self):
        # Audit C3-T3b (moyen) : « python … --config » en console administrateur exécuterait
        # le Python du PATH, que rien n'a contrôlé. Depuis C9-T4, les fiches livrées
        # (LISEZMOI, mode d'emploi) ne font plus lancer de commande Python : la consigne
        # vit dans exploitation.md, l'interdit les vise toujours.
        porteuses = ("exploitation.md", "READ-ME-FIRST.txt", "USER-GUIDE.md",
                     "recette-installation.md")
        for nom in porteuses + ("LISEZMOI.txt", "Mode_emploi.md"):
            texte = (RACINE / "docs" / nom).read_text(encoding="utf-8")
            with self.subTest(nom):
                if nom in porteuses:
                    self.assertIn("python.exe", texte)
                    self.assertRegex(texte, r"(?i)(PATH)")
                # Un paragraphe qui parle de console administrateur ne fait jamais lancer
                # « python serveur\\serveur.py » nu (ni « python3 »).
                for paragraphe in re.split(r"\n\s*\n", texte):
                    if "administrat" in paragraphe.lower():
                        self.assertNotRegex(
                            paragraphe, r"(?<![\\\w.])python3? +serveur[\\/]serveur\.py", paragraphe)

    def test_aucun_script_ne_fait_lancer_un_python_nu_en_console_administrateur(self):
        # Contrôle de l'auditeur : deux messages de C5-T2 donnaient encore « python serveur\\maj.py »
        # (celui du PATH, que rien n'a contrôlé).
        nu = re.compile(r"(?<![\\\w.])python3?\s+serveur\\")
        for chemin in (SCRIPT_INSTALLATION, SCRIPT_DESINSTALLATION):
            texte = _lire_script(chemin)
            with self.subTest(chemin.name):
                self.assertIsNone(nu.search(texte), chemin.name)
                self.assertIn("maj.py", texte)
        self.assertIn("$pythonConsole", self.installateur.split("proteger')")[-1].split("}")[0]
                      if "proteger')" in self.installateur else self.installateur)
        mutation = self.installateur.replace("' serveur\\maj.py proteger", " python serveur\\maj.py proteger", 1)
        self.assertIsNotNone(nu.search(mutation))

    def test_le_retour_arriere_dit_qu_il_rouvre_la_faille(self):
        # Audit C3-T3b (faible) : `icacls /inheritance:e` rend à la racine le droit de
        # modification des utilisateurs authentifiés de C:\ ; la tâche SYSTEM tourne encore.
        for nom in ("exploitation.md", "USER-GUIDE.md", "recette-installation.md"):
            texte = (RACINE / "docs" / nom).read_text(encoding="utf-8")
            with self.subTest(nom):
                i = texte.index("/inheritance:e")
                voisinage = texte[max(0, i - 700):i + 900].lower()
                self.assertTrue("rouvre" in voisinage or "reopens" in voisinage, nom)
                self.assertTrue("désinstaller" in voisinage or "desinstaller" in voisinage
                                or "uninstall" in voisinage, nom)

    def test_aucune_variable_ne_porte_le_nom_d_un_parametre_a_la_casse_pres(self):
        # Revue C3-T3b : `$Python` (le paramètre) et `$python` (le chemin résolu) étaient la
        # même variable en PowerShell, qui ne distingue pas la casse.
        texte = _retirer_commentaires(self.installateur)
        parametres = {n.lower() for n in re.findall(
            r"\[(?:string|switch)\]\$(\w+)", re.search(r"param\(.*?\)", texte, re.DOTALL).group(0))}
        self.assertEqual(parametres, {"verifier", "derogationchiffrement", "python"})
        affectees = {n.lower() for n in re.findall(r"^[ \t]*\$(\w+)\s*=", texte, re.MULTILINE)}
        self.assertEqual(parametres & affectees, set())
        self.assertIn("pythonw", affectees)
        mutation = self.muter(texte, "$pythonw = [System.IO.Path]::GetFullPath($Python)",
                              "$python = [System.IO.Path]::GetFullPath($Python)")
        affectees = {n.lower() for n in re.findall(r"^[ \t]*\$(\w+)\s*=", mutation, re.MULTILINE)}
        self.assertTrue(parametres & affectees)

    def test_le_nettoyage_du_poste_n_est_enregistre_qu_apres_le_constat_du_poste_vierge(self):
        # Audit C3-T3b (faible) : sur un poste qui porte une vraie installation, l'échec du
        # constat ne doit rien retirer. Jugé sur le texte de `setUp`, que seul Windows exécute.
        import ast
        arbre = ast.parse(Path(__file__).read_text(encoding="utf-8"))
        setup = next(
            f for c in ast.walk(arbre)
            if isinstance(c, ast.ClassDef) and c.name == "InstallationSousWindows"
            for f in c.body if isinstance(f, ast.FunctionDef) and f.name == "setUp")
        source = ast.get_source_segment(Path(__file__).read_text(encoding="utf-8"), setup)
        constat = source.index("self.etat_du_poste()")
        nettoyage = source.index("self.addCleanup(self._nettoyer_le_poste)")
        self.assertLess(constat, nettoyage)
        self.assertEqual(source.count("self._nettoyer_le_poste"), 1)

    def test_le_cas_racine_n_est_pas_confondu_avec_la_commande(self):
        # `proteger-racine` contient « racine » sans `$` devant : l'évaluateur de racine
        # le refuserait comme une affectation déguisée. Il ne tolère que ce jeton exact.
        texte = _retirer_commentaires(self.installateur)
        self.assertEqual(affectations_racine(texte), _affectations(texte, "racine"))
        for ligne in ("$script:racine = $PSScriptRoot", "Set-Variable -Name racine -Value 1",
                      "$racine = $PSScriptRoot\n& $p proteger-racine\nGet-Item . -OutVariable racine"):
            with self.subTest(ligne):
                with self.assertRaises(FormeNonReconnue):
                    affectations_racine("$racine = $PSScriptRoot\n" + ligne)


# ---------------------------------------------------------------------------
# Exécution réelle, sous Windows seulement.
# ---------------------------------------------------------------------------

def _normaliser(sortie):
    """Supprime tout blanc : PowerShell peut replier une erreur longue au milieu
    d'un mot, et la recherche d'« introuvable » ne doit pas en dépendre."""
    return re.sub(r"\s+", "", sortie)


# Borne d'un appel PowerShell. Origine : sur la CI de main 43465630699
# (windows-latest, 3.13, exécuteur lent, 10 min 30 au total), un appel `-Verifier`
# a dépassé 120 s ; la même suite était verte à la relance. La durée réelle de
# chaque appel est maintenant écrite sur stderr (« DUREE_POWERSHELL ») : à relire
# dans les journaux de CI pour resserrer cette borne sur une mesure. 300 s est
# une borne d'attente d'exécuteur, pas une tolérance : un script qui boucle
# expire quand même, et l'échec rend alors ce que PowerShell avait écrit.
DELAI_POWERSHELL = 300


def lancer_powershell(commande, delai=None, nom="powershell", env=None):
    """Lance `commande` ; rend (code de retour, sortie décodée). `env` : l'environnement
    du processus ; par défaut celui d'une console administrateur du cabinet, c'est-à-dire
    celui du test SANS `PSModulePath` (voir `environnement_windows_powershell`) : un Windows
    PowerShell 5.1 lancé par le pas de PowerShell 7 de la CI en hériterait, et perdrait les
    cmdlets de `Microsoft.PowerShell.Utility` (C3-T3d2, reliquat de C3-T3d1 : toutes les
    classes Windows, pas seulement celles de `preparer-poste.ps1`).

    Sur expiration, échoue en nommant la sortie partielle capturée avant
    l'arrêt : sans elle, on ne sait pas ce que PowerShell faisait (C7-T6).
    """
    delai = DELAI_POWERSHELL if delai is None else delai
    env = environnement_windows_powershell() if env is None else env
    debut = time.monotonic()
    try:
        resultat = subprocess.run(
            commande, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, timeout=delai, env=env)
    except subprocess.TimeoutExpired as exc:
        partielle = exc.stdout if exc.stdout is not None else exc.output
        if isinstance(partielle, bytes):
            partielle = partielle.decode("utf-8", errors="replace")
        raise AssertionError(
            "{} : aucune fin après {} s. Sortie partielle de PowerShell :\n{}"
            .format(nom, delai, partielle or "(rien n'avait encore été écrit)")
        ) from None
    finally:
        sys.stderr.write("DUREE_POWERSHELL {} : {:.1f} s\n".format(
            nom, time.monotonic() - debut))
    return resultat.returncode, resultat.stdout.decode("utf-8", errors="replace")


def environnement_windows_powershell(environnement=None):
    """L'environnement qu'une console administrateur du cabinet donne à Windows PowerShell 5.1 :
    sans `PSModulePath`. Le pas « Run tests » de la CI tourne sous PowerShell 7, dont le
    `PSModulePath` met `C:\\Program Files\\PowerShell\\7\\Modules` en tête : un 5.1 qui en
    hérite y trouve un `Microsoft.PowerShell.Utility` réservé à l'édition Core, le refuse, et
    `Get-FileHash` devient « not recognized » (run 50057781939, C3-T3d1). Retirer la variable
    rend au 5.1 ses chemins par défaut ; rien d'autre de l'environnement ne bouge."""
    source = os.environ if environnement is None else environnement
    return {nom: valeur for nom, valeur in source.items() if nom.upper() != "PSMODULEPATH"}


class LanceurPowershell(unittest.TestCase):
    """`lancer_powershell`, éprouvé avec Python comme faux PowerShell : tourne
    partout, alors que les appels réels ne tournent que sous Windows (C7-T6)."""

    def test_expiration_nomme_ce_que_faisait_le_processus(self):
        # Octets UTF-8 écrits tels quels : un print() sortirait en cp1252 sous
        # Windows, et le décodage UTF-8 du lanceur rendrait « �tape »
        # (CI du 9 décembre 2026). C'est l'encodage du faux, pas du lanceur.
        faux = [sys.executable, "-u", "-c",
                "import sys, time; "
                "sys.stdout.buffer.write('Application : étape-de-test\\n'.encode('utf-8')); "
                "sys.stdout.flush(); time.sleep(60)"]
        with self.assertRaises(AssertionError) as ctx:
            lancer_powershell(faux, delai=3, nom="essai-expire")
        message = str(ctx.exception)
        self.assertIn("essai-expire", message)
        self.assertIn("étape-de-test", message)

    def test_expiration_sans_sortie_le_dit(self):
        faux = [sys.executable, "-c", "import time; time.sleep(60)"]
        with self.assertRaises(AssertionError) as ctx:
            lancer_powershell(faux, delai=2)
        self.assertIn("rien n'avait encore été écrit", str(ctx.exception))

    def test_l_environnement_passe_au_processus(self):
        faux = [sys.executable, "-c",
                "import os; print(os.environ.get('PSMODULEPATH', 'ABSENT'), "
                "os.environ.get('TEMOIN', 'ABSENT'))"]
        env = environnement_windows_powershell(
            dict(os.environ, PSModulePath="C:\\PS7\\Modules", TEMOIN="present"))
        code, sortie = lancer_powershell(faux, nom="essai-env", env=env)
        self.assertEqual(code, 0, sortie)
        self.assertIn("ABSENT present", sortie)

    def test_sans_environnement_donne_psmodulepath_est_retire_par_defaut(self):
        # Toutes les classes Windows passent par ici : aucune ne doit hériter du PSModulePath de
        # PowerShell 7, dont la CI lance « Run tests ». Le témoin : un environnement explicite
        # est rendu tel quel.
        faux = [sys.executable, "-c",
                "import os; print(next((v for k, v in os.environ.items() "
                "if k.upper() == 'PSMODULEPATH'), 'ABSENT'), os.environ.get('TEMOIN', 'ABSENT'))"]
        with unittest.mock.patch.dict(os.environ, {"PSModulePath": "C:\\PS7\\Modules",
                                                   "TEMOIN": "present"}):
            code, sortie = lancer_powershell(faux, nom="essai-defaut")
            self.assertEqual(code, 0, sortie)
            self.assertIn("ABSENT present", sortie)
            code, sortie = lancer_powershell(faux, nom="essai-explicite", env=dict(os.environ))
            self.assertIn("C:\\PS7\\Modules present", sortie)

    def test_psmodulepath_est_retire_quelle_que_soit_la_casse(self):
        for nom in ("PSModulePath", "PSMODULEPATH", "psmodulepath"):
            with self.subTest(nom=nom):
                env = environnement_windows_powershell({nom: "x", "PATH": "p"})
                self.assertEqual(env, {"PATH": "p"})

    def test_duree_ecrite_et_resultat_rendu(self):
        faux = [sys.executable, "-c", "print('ok'); raise SystemExit(3)"]
        tampon = io.StringIO()
        with unittest.mock.patch.object(sys, "stderr", tampon):
            code, sortie = lancer_powershell(faux, nom="essai-duree")
        self.assertEqual(code, 3)
        self.assertIn("ok", sortie)
        self.assertRegex(tampon.getvalue(), r"DUREE_POWERSHELL essai-duree : \d+\.\d s")


# ---------------------------------------------------------------------------
# Un Python aux droits posés pour les tests (C3-T3b, étape 7).
#
# Le Python du lanceur CI vit sous C:\hostedtoolcache, qui hérite de C:\ : les
# utilisateurs authentifiés y MODIFIENT (relevé : exécution 48545186712). L'installateur
# le refuse à raison, et les exécutions réelles échoueraient toutes. On en fabrique donc
# une copie, une fois par module : sys.base_prefix sans site-packages, Scripts, Doc,
# include, libs ni tcl, déposée SOUS C:\ (pas sous %TEMP% : le profil du lanceur donne
# le contrôle total à son compte, qui pourrait déplacer le dossier), propriétaire
# Administrateurs, héritage coupé, SY et BA contrôle total, BU lecture et exécution.
# ---------------------------------------------------------------------------

SID_BA, SID_SY, SID_BU = "*S-1-5-32-544", "*S-1-5-18", "*S-1-5-32-545"
_PYTHON_PROTEGE = []


def icacls_ou_echec(*arguments):
    resultat = subprocess.run(
        [serveur.chemin_systeme32("icacls.exe")] + list(arguments),
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        timeout=300)
    if resultat.returncode != 0:
        raise AssertionError("icacls %s : code %d\n%s" % (
            " ".join(arguments), resultat.returncode,
            resultat.stdout.decode("utf-8", "replace")))


def proteger_comme_l_installateur(dossier):
    """Les droits que l'installateur exige d'un Python (et pose sur sa racine)."""
    icacls_ou_echec(dossier, "/inheritance:r", "/grant:r", SID_SY + ":(OI)(CI)F",
                    SID_BA + ":(OI)(CI)F", SID_BU + ":(OI)(CI)RX")
    icacls_ou_echec(dossier, "/setowner", SID_BA, "/T", "/C", "/Q")


def python_protege():
    """Le chemin du `pythonw.exe` de la copie protégée (créée au premier appel,
    effacée à la fin du module)."""
    if _PYTHON_PROTEGE:
        return _PYTHON_PROTEGE[0]
    lecteur = os.environ.get("SystemDrive", "C:") + "\\"
    dossier = os.path.join(lecteur, "bilan-python-test-" + secrets.token_hex(4))
    unittest.addModuleCleanup(shutil.rmtree, dossier, ignore_errors=True)
    shutil.copytree(sys.base_prefix, dossier, ignore=shutil.ignore_patterns(
        "site-packages", "Scripts", "Doc", "include", "libs", "tcl", "Tools",
        "__pycache__", "test", "tests", "idlelib", "turtledemo", "ensurepip"))
    proteger_comme_l_installateur(dossier)
    _PYTHON_PROTEGE.append(os.path.join(dossier, "pythonw.exe"))
    return _PYTHON_PROTEGE[0]


def poser_le_serveur_reel(dossier, port):
    """Un faux dossier d'application dont `serveur\\` porte le VRAI serveur.py,
    installation.py et leurs modules voisins : depuis C3-T3b le contrôle préalable les
    importe, et un serveur.py vide ne suffit plus. Rien n'est lancé."""
    cible = os.path.join(dossier, "serveur")
    os.makedirs(cible, exist_ok=True)
    for nom in ("serveur.py", "installation.py") + tuple(
            os.path.basename(m) for m in MODULES_VOISINS):
        shutil.copy(str(RACINE / "serveur" / nom), os.path.join(cible, nom))
    import json
    with open(os.path.join(dossier, "config.json"), "w") as f:
        json.dump({"port": port}, f)


@unittest.skipUnless(os.name == "nt", "exécution de powershell.exe : Windows seulement")
class ExecutionReelleSousWindows(unittest.TestCase):
    """`installer-demarrage.ps1 -Verifier`, exécuté pour de bon.

    Ni tâche planifiée ni règle de pare-feu : le commutateur sort avant. Le vrai
    `serveur.py` et `installation.py` sont COPIÉS dans le dossier factice (le
    contrôle préalable de C3-T3b les importe), jamais lancés ; `-Python` désigne
    la copie protégée.

    Le script exige `#Requires -RunAsAdministrator`. Si le lanceur ne l'est pas,
    le test ÉCHOUE avec un message explicite : le sauter donnerait une
    exécution réelle qui n'a jamais lieu et que personne ne verrait.
    """

    def setUp(self):
        self.dossier = dossier_jetable_sous_le_volume("bilan-ps1-")
        self.addCleanup(shutil.rmtree, self.dossier, ignore_errors=True)
        poser_le_serveur_reel(self.dossier, port_libre())

    def _lancer(self, script):
        powershell = shutil.which("powershell") or shutil.which("powershell.exe")
        if powershell is None:
            self.fail("powershell.exe est introuvable : sous Windows, c'est un "
                      "échec et non un saut")
        # La garde d'ordre est rejouée ICI, avant toute exécution : elle vit
        # aussi dans RacineDesScriptsDansLePaquet, mais cette classe est
        # sautée sous Windows faute de zip. Sans cet appel, un script où
        # l'ordre de -Verifier aurait régressé serait lancé en administrateur
        # et écraserait la tâche SYSTEM de la machine d'essai.
        defauts = verifier_ordre_des_effets(
            Path(script).read_text(encoding="utf-8-sig"))
        if defauts:
            self.fail("exécution refusée, -Verifier ne sort pas avant tout "
                      "effet de bord : " + " ; ".join(defauts))
        code, sortie = lancer_powershell(
            [powershell, "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-File", str(script), "-Verifier", "-Python", python_protege()],
            nom="-Verifier")
        brut = sortie.lower()
        if "requires" in brut and "administrat" in brut:
            self.fail(
                "le lanceur n'est pas administrateur : #Requires "
                "-RunAsAdministrator refuse le script. Ce test ne se saute pas "
                "(C3-T3a, étape 9) ; remonter au donneur d'ordre.\n" + sortie)
        return code, sortie

    def test_verifier_depuis_la_racine(self):
        script = Path(self.dossier) / "installer-demarrage.ps1"
        shutil.copy(str(SCRIPT_INSTALLATION), str(script))
        code, sortie = self._lancer(script)
        self.assertEqual(code, 0, sortie)
        trouve = re.search(r"^Application : (.+?)\s*$", sortie, re.MULTILINE)
        self.assertIsNotNone(trouve, "ligne « Application : » absente :\n" + sortie)
        # Jamais de comparaison de chaînes : le lanceur peut abréger son
        # dossier temporaire (RUNNER~1).
        self.assertTrue(
            os.path.samefile(trouve.group(1), self.dossier),
            "racine annoncée : {} ; attendue : {}".format(
                trouve.group(1), self.dossier))

    def test_lance_d_un_sous_dossier_s_arrete(self):
        """Une recherche ascendante de `serveur\\` réussirait ici, en pointant
        sur une AUTRE installation : le script doit s'arrêter (D1)."""
        sous_dossier = Path(self.dossier) / "outils"
        sous_dossier.mkdir()
        script = sous_dossier / "installer-demarrage.ps1"
        shutil.copy(str(SCRIPT_INSTALLATION), str(script))
        code, sortie = self._lancer(script)
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("introuvable", _normaliser(sortie), sortie)


SIMULATIONS = {
    "chiffre": "function Get-BitLockerVolume { [CmdletBinding()] param($MountPoint) "
               "[pscustomobject]@{ MountPoint = $MountPoint; ProtectionStatus = 'On' } }",
    "non chiffre": "function Get-BitLockerVolume { [CmdletBinding()] param($MountPoint) "
                   "[pscustomobject]@{ MountPoint = $MountPoint; ProtectionStatus = 'Off' } }",
    "erreur": "function Get-BitLockerVolume { [CmdletBinding()] param($MountPoint) "
              "throw 'lecture impossible' }",
}


@unittest.skipUnless(os.name == "nt", "exécution de powershell.exe : Windows seulement")
class ChiffrementSousWindows(unittest.TestCase):
    """C4-T6, A1 à A5 : le contrôle exécuté pour de bon, avec un
    `Get-BitLockerVolume` simulé (fonction de même nom, qui l'emporte sur le
    cmdlet) — la machine d'essai n'est jamais chiffrée ni déchiffrée.

    Le script est COUPÉ avant la tâche planifiée (`BORNE_DES_EFFETS`) : un test
    qui laisserait passer un refus ne doit pas enregistrer une tâche SYSTEM sur
    le poste qui le joue. Que le refus précède bien ces effets est gardé par
    `ChiffrementDuVolume`. Comme `ExecutionReelleSousWindows`, un lanceur non
    administrateur fait ÉCHOUER le test.
    """

    def setUp(self):
        self.dossier = dossier_jetable_sous_le_volume("bilan-chiffrement-")
        self.addCleanup(shutil.rmtree, self.dossier, ignore_errors=True)
        # Un port libre, jugé par le contrôle préalable (C3-T3b) : 8000 n'est pas à nous.
        self.port = port_libre()
        poser_le_serveur_reel(self.dossier, self.port)
        self.derogation = Path(self.dossier) / FICHIER_DEROGATION

    def _faire_jonction(self):
        """Une jonction `lien` vers un dossier `cible` : se crée sans droits
        d'administrateur. Rendu : le nom relatif de la jonction."""
        cible = os.path.join(self.dossier, "cible")
        lien = os.path.join(self.dossier, "lien")
        os.makedirs(cible)
        resultat = subprocess.run(
            ["cmd", "/c", "mklink", "/J", lien, cible], stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        self.assertEqual(resultat.returncode, 0, resultat.stdout)
        # Retirée la première (nettoyages en ordre inverse) : rmtree ne doit pas
        # la suivre.
        self.addCleanup(lambda: os.path.isdir(lien) and os.rmdir(lien))
        return "lien"

    def ecrire_config(self, valeurs):
        import json
        with open(os.path.join(self.dossier, "config.json"), "w") as f:
            json.dump(valeurs, f)

    def _lancer(self, simulation, arguments=(), remplacer=None):
        powershell = shutil.which("powershell") or shutil.which("powershell.exe")
        if powershell is None:
            self.fail("powershell.exe est introuvable : sous Windows, c'est un "
                      "échec et non un saut")
        complet = _lire_script(SCRIPT_INSTALLATION)
        defauts = verifier_ordre_des_effets(complet)
        if defauts:
            self.fail("exécution refusée : " + " ; ".join(defauts))
        coupe = complet[:complet.index(BORNE_DES_EFFETS)]
        self.assertNotIn("Register-ScheduledTask", coupe)
        self.assertNotIn("New-NetFirewallRule", coupe)
        # Ni la pose des droits ni la sonde : le script coupé ne modifie rien.
        for commande in installation.COMMANDES_A_EFFET:
            self.assertNotIn(commande, coupe)
        self.assertNotIn("icacls", coupe.lower())
        if remplacer is not None:
            self.assertIn(remplacer[0], coupe)
            coupe = coupe.replace(*remplacer)
        coupe += "Write-Host 'FIN-DU-CONTROLE'\r\n"
        script = Path(self.dossier) / "installer-demarrage.ps1"
        with open(str(script), "w", encoding="utf-8-sig", newline="") as f:
            f.write(coupe)
        appel = " ".join(list(arguments) + ["-Python", "'%s'" % python_protege()])
        lanceur = Path(self.dossier) / "lanceur.ps1"
        with open(str(lanceur), "w", encoding="ascii", newline="") as f:
            f.write("$ErrorActionPreference = 'Stop'\r\n")
            if simulation is not None:
                f.write(SIMULATIONS[simulation] + "\r\n")
            f.write("try { & '%s' %s } catch { Write-Host ('ERREUR : ' + "
                    "$_.Exception.Message); exit 1 }\r\n" % (
                        str(script).replace("'", "''"), appel))
        code, sortie = lancer_powershell(
            [powershell, "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-File", str(lanceur)], nom="chiffrement " + (simulation or "réel"))
        brut = sortie.lower()
        if "requires" in brut and "administrat" in brut:
            self.fail("le lanceur n'est pas administrateur : #Requires "
                      "-RunAsAdministrator refuse le script. Ce test ne se saute "
                      "pas ; remonter au donneur d'ordre.\n" + sortie)
        return _normaliser(sortie), sortie

    def _exiger_refus(self, plat, sortie):
        self.assertNotIn("FIN-DU-CONTROLE", plat, sortie)
        self.assertIn("BitLocker", plat, sortie)
        self.assertIn("-DerogationChiffrement", plat, sortie)
        self.assertFalse(self.derogation.exists(), "fichier de dérogation écrit")

    # A1
    def test_volume_non_chiffre_sans_derogation_refuse(self):
        plat, sortie = self._lancer("non chiffre")
        self._exiger_refus(plat, sortie)
        self.assertIn("nonchiffre", plat, sortie)

    # A2
    def test_derogation_poursuit_et_consigne(self):
        plat, sortie = self._lancer(
            "non chiffre", ["-DerogationChiffrement", "'poste de demonstration'"])
        self.assertIn("FIN-DU-CONTROLE", plat, sortie)
        self.assertTrue(self.derogation.exists(), sortie)
        contenu = self.derogation.read_text(encoding="utf-8-sig")
        lettre = os.path.splitdrive(os.path.realpath(self.dossier))[0].upper()
        self.assertRegex(contenu, r"^\d{4}-\d\d-\d\d \d\d:\d\d \| volume %s \| "
                         r"non chiffre \| motif : poste de demonstration\s*$" % re.escape(lettre))
        # Rien d'un patient ni d'un chemin de bilan au-delà de la lettre du volume.
        self.assertNotIn(os.path.basename(self.dossier), contenu)
        self.assertNotIn("bilans", contenu)

    def test_motif_vide_refuse(self):
        for simulation in ("non chiffre", "chiffre"):
            for motif in ("''", "'   '"):
                with self.subTest(simulation=simulation, motif=motif):
                    plat, sortie = self._lancer(
                        simulation, ["-DerogationChiffrement", motif])
                    self.assertNotIn("FIN-DU-CONTROLE", plat, sortie)
                    self.assertIn("motif", plat, sortie)
                    self.assertFalse(self.derogation.exists())

    # A3
    def test_volume_chiffre_ne_demande_rien_et_n_ecrit_rien(self):
        plat, sortie = self._lancer("chiffre")
        self.assertIn("FIN-DU-CONTROLE", plat, sortie)
        self.assertIn("Chiffrement:chiffre", plat, sortie)
        self.assertFalse(self.derogation.exists())

    def test_volume_chiffre_avec_motif_n_ecrit_rien(self):
        plat, sortie = self._lancer("chiffre", ["-DerogationChiffrement", "'inutile'"])
        self.assertIn("FIN-DU-CONTROLE", plat, sortie)
        self.assertFalse(self.derogation.exists())

    # A4
    def test_chemin_unc_non_verifiable_refuse(self):
        # La simulation répondrait « chiffré » : seul un refus prouve que le
        # chemin réseau n'a pas été interrogé.
        self.ecrire_config({"port": self.port, "dossier_pdf": "\\\\serveur\\partage\\bilans"})
        plat, sortie = self._lancer("chiffre")
        self._exiger_refus(plat, sortie)
        self.assertIn("nonverifiable", plat, sortie)

    def test_cmdlet_absent_non_verifiable_refuse(self):
        plat, sortie = self._lancer(
            None, remplacer=("Get-BitLockerVolume -MountPoint",
                             "Get-BitLockerVolumeInexistant -MountPoint"))
        self._exiger_refus(plat, sortie)
        self.assertIn("nonverifiable", plat, sortie)

    def test_erreur_de_lecture_non_verifiable_refuse(self):
        plat, sortie = self._lancer("erreur")
        self._exiger_refus(plat, sortie)
        self.assertIn("nonverifiable", plat, sortie)

    def test_non_verifiable_sous_derogation_est_consigne(self):
        plat, sortie = self._lancer(
            "erreur", ["-DerogationChiffrement", "'lecteur reseau'"])
        self.assertIn("FIN-DU-CONTROLE", plat, sortie)
        self.assertIn("non verifiable", self.derogation.read_text(encoding="utf-8-sig"))

    # Jonction, lien ou point de montage : la lettre du chemin ment.
    def test_jonction_non_verifiable_refuse(self):
        self.ecrire_config({"port": self.port, "dossier_pdf": self._faire_jonction()})
        # La simulation répondrait « chiffré » : seul un refus prouve que la
        # jonction a été vue avant la lecture BitLocker.
        plat, sortie = self._lancer("chiffre")
        self._exiger_refus(plat, sortie)
        self.assertIn("nonverifiable", plat, sortie)
        self.assertIn("jonction", plat, sortie)

    def test_dossier_sous_une_jonction_refuse(self):
        self._faire_jonction()
        self.ecrire_config({"port": self.port, "dossier_pdf": "lien\\bilans"})
        plat, sortie = self._lancer("chiffre")
        self._exiger_refus(plat, sortie)
        self.assertIn("jonction", plat, sortie)

    def test_jonction_sous_derogation_ne_consigne_que_la_lettre(self):
        self.ecrire_config({"port": self.port, "dossier_pdf": self._faire_jonction()})
        plat, sortie = self._lancer(
            "chiffre", ["-DerogationChiffrement", "'cible sur un autre disque'"])
        self.assertIn("FIN-DU-CONTROLE", plat, sortie)
        contenu = self.derogation.read_text(encoding="utf-8-sig")
        self.assertIn("non verifiable", contenu)
        self.assertNotIn("cible", contenu.split("motif :")[0])
        self.assertNotIn("lien", contenu)

    def test_unc_sous_derogation_consigne_unc(self):
        self.ecrire_config({"port": self.port, "dossier_pdf": "\\\\serveur\\partage\\bilans"})
        plat, sortie = self._lancer(
            "chiffre", ["-DerogationChiffrement", "'volume reseau'"])
        self.assertIn("FIN-DU-CONTROLE", plat, sortie)
        contenu = self.derogation.read_text(encoding="utf-8-sig")
        self.assertIn("volume UNC", contenu)
        self.assertNotIn("serveur", contenu)
        self.assertNotIn("partage", contenu)

    def test_motif_sur_deux_lignes_tient_sur_une_ligne(self):
        plat, sortie = self._lancer(
            "non chiffre", ["-DerogationChiffrement",
                            "('ligne un' + [char]13 + [char]10 + 'ligne deux')"])
        self.assertIn("FIN-DU-CONTROLE", plat, sortie)
        lignes = self.derogation.read_text(encoding="utf-8-sig").splitlines()
        self.assertEqual(len(lignes), 1, lignes)
        self.assertIn("motif : ligne un ligne deux", lignes[0])

    # A5
    def test_verifier_affiche_l_etat_sans_rien_modifier(self):
        for simulation, attendu in (("non chiffre", "nonchiffre"),
                                    ("erreur", "nonverifiable"), ("chiffre", "chiffre")):
            with self.subTest(simulation):
                plat, sortie = self._lancer(simulation, ["-Verifier"])
                self.assertIn("Chiffrement:" + attendu, plat, sortie)
                self.assertIn("Verificationseulement", plat, sortie)
                self.assertNotIn("FIN-DU-CONTROLE", plat, sortie)
                self.assertNotIn("ERREUR", plat, sortie)
                self.assertFalse(self.derogation.exists())
                self.assertEqual("REFUSEE" in plat, simulation != "chiffre", sortie)


def _console_est_elevee():
    import ctypes
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


@unittest.skipUnless(os.name == "nt", "cmd.exe : Windows seulement")
class LanceurManuelSousWindows(unittest.TestCase):
    """`demarrer-serveur.bat` pour de bon, avec un faux serveur.py qui n'écoute rien (audit
    C3-T3b) : en console administrateur, jamais le Python du PATH."""

    def setUp(self):
        if not _console_est_elevee():
            if os.environ.get("GITHUB_ACTIONS"):
                self.fail("le lanceur CI devrait être administrateur : ce test ne se saute pas")
            self.skipTest("console non administrateur")
        self.dossier = tempfile.mkdtemp(prefix="bilan-bat-")
        self.addCleanup(shutil.rmtree, self.dossier, ignore_errors=True)
        os.mkdir(os.path.join(self.dossier, "serveur"))
        with open(os.path.join(self.dossier, "serveur", "serveur.py"), "w") as f:
            f.write("print('FAUX-SERVEUR-LANCE')\n")
        shutil.copy(str(RACINE / "demarrer-serveur.bat"), self.dossier)

    def lancer(self, *arguments):
        resultat = subprocess.run(
            [serveur.chemin_systeme32("cmd.exe"), "/c", "demarrer-serveur.bat"] + list(arguments),
            cwd=self.dossier, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, timeout=60)
        return resultat.returncode, resultat.stdout.decode("cp850", "replace")

    def test_en_console_administrateur_sans_chemin_le_serveur_ne_part_pas(self):
        code, sortie = self.lancer()
        self.assertEqual(code, 1, sortie)
        self.assertIn("Console administrateur", sortie)
        self.assertNotIn("FAUX-SERVEUR-LANCE", sortie)

    def test_avec_le_chemin_d_un_python_le_serveur_part(self):
        code, sortie = self.lancer(sys.executable)
        self.assertEqual(code, 0, sortie)
        self.assertIn("FAUX-SERVEUR-LANCE", sortie)

    def test_service_serveur_arrete_la_console_administrateur_est_encore_reconnue(self):
        # C3-T3d1, F1. `net session` rend une erreur quand LanmanServer est inutilisable : la
        # console administrateur passait pour ordinaire et le Python du PATH repartait. Un
        # service seulement ARRÊTÉ ne suffit pas : « Server » démarre sur déclencheur (tube
        # nommé srvsvc), et `net session` le relance (run 50057781939 : code 0 après
        # Stop-Service). Le cas réel est le service DÉSACTIVÉ, durci par un poste verrouillé :
        # on le désactive donc avant de l'arrêter. Seul un lanceur jetable le permet ; le type
        # de démarrage d'origine est rétabli, puis le service redémarré, quoi qu'il arrive.
        if os.environ.get(VARIABLE_LANCEUR_JETABLE) != "1":
            if os.environ.get("GITHUB_ACTIONS"):
                self.fail("%s devrait valoir 1 sur le lanceur CI : ce test ne se saute pas"
                          % VARIABLE_LANCEUR_JETABLE)
            self.skipTest("désactive le service Serveur : réservé à un lanceur jetable (définir %s=1)"
                          % VARIABLE_LANCEUR_JETABLE)
        powershell = shutil.which("powershell") or shutil.which("powershell.exe")
        self.assertIsNotNone(powershell, "powershell.exe est introuvable")
        env = environnement_windows_powershell()
        origine = subprocess.run(
            [powershell, "-NoProfile", "-Command", "(Get-Service LanmanServer).StartType"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=120, env=env).stdout.decode("cp850", "replace").strip()
        self.assertIn(origine, ("Automatic", "Manual", "Boot", "System"), origine)
        self.addCleanup(subprocess.run, [
            powershell, "-NoProfile", "-Command",
            "Set-Service LanmanServer -StartupType %s -ErrorAction SilentlyContinue; "
            "Start-Service LanmanServer -ErrorAction SilentlyContinue" % origine],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=120, env=env)
        arret = subprocess.run(
            [powershell, "-NoProfile", "-Command",
             "Set-Service LanmanServer -StartupType Disabled -ErrorAction Stop; "
             "Stop-Service LanmanServer -Force -ErrorAction Stop; "
             "(Get-Service LanmanServer).Status"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=120, env=env)
        sortie_arret = arret.stdout.decode("cp850", "replace")
        self.assertEqual(arret.returncode, 0, sortie_arret)
        self.assertIn("Stopped", sortie_arret)
        # Le témoin : l'ancienne détection est bien aveugle dans cet état (sinon le test ne
        # prouverait rien) ; la nouvelle ne l'est pas.
        ancienne = subprocess.run(
            [serveur.chemin_systeme32("cmd.exe"), "/c", "net session >nul 2>&1"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        self.assertNotEqual(ancienne.returncode, 0, "net session répond encore : le service Serveur "
                            "n'est pas désactivé, le test ne prouverait rien")
        code, sortie = self.lancer()
        self.assertEqual(code, 1, sortie)
        self.assertIn("Console administrateur", sortie)
        self.assertNotIn("FAUX-SERVEUR-LANCE", sortie)


# ---------------------------------------------------------------------------
# C3-T3b : l'installation réelle, tâches SYSTEM comprises.
# ---------------------------------------------------------------------------

def racine_du_volume():
    """`C:\\` : un dossier neuf y est sous un parent que seuls SY et BA renomment."""
    return os.environ.get("SystemDrive", "C:") + "\\"


def dossier_jetable_sous_le_volume(prefixe):
    """Un dossier neuf à la racine du volume, hors de %TEMP% : l'installateur refuse un
    dossier dont un parent est renommable par un compte ordinaire (audit C3-T3b), et
    celui du profil l'est."""
    return tempfile.mkdtemp(prefix=prefixe, dir=racine_du_volume())


VARIABLE_LANCEUR_JETABLE = "BILAN_CI_WINDOWS_JETABLE"
NOMS_DES_TACHES = ("BilanPosturo", "BilanPosturo-MiseAJour", "BilanPosturo-Sonde")
NOM_DE_LA_REGLE = "Bilan posturologique"


def raison_de_saut_de_l_installation():
    """Pourquoi `InstallationSousWindows` est sautée, ou None. Elle enregistre de
    VRAIES tâches SYSTEM et une règle de pare-feu : seul un lanceur jetable le permet.
    Sous Windows sans la variable, le saut nomme la variable."""
    if os.name != "nt":
        return "exécution de powershell.exe : Windows seulement"
    if os.environ.get(VARIABLE_LANCEUR_JETABLE) != "1":
        return ("enregistre de vraies tâches SYSTEM et une règle de pare-feu : réservé à un "
                "lanceur jetable (définir %s=1)" % VARIABLE_LANCEUR_JETABLE)
    return None


@unittest.skipIf(raison_de_saut_de_l_installation() is not None,
                 raison_de_saut_de_l_installation() or "")
@unittest.skipIf(cryptography_absente(), "cryptography requis pour fabriquer les certificats")
class InstallationSousWindows(unittest.TestCase):
    """C3-T3b, critères 8.3, 8.4 et 8.6 : l'installateur exécuté pour de bon dans un bac à
    sable fabriqué par `preparer_sandbox` (aucune donnée réelle). Chaque test nettoie le
    poste : tâches, règle de pare-feu, processus du Python protégé, puis le bac.

    Un lanceur non administrateur fait ÉCHOUER le test (comme les autres classes)."""

    @classmethod
    def setUpClass(cls):
        cls.python = python_protege()
        cls.powershell = shutil.which("powershell") or shutil.which("powershell.exe")
        if cls.powershell is None:
            raise AssertionError("powershell.exe est introuvable : sous Windows, c'est un "
                                 "échec et non un saut")

    def setUp(self):
        # Le bac vit à la racine du volume : l'installateur refuse un dossier dont un parent
        # est renommable par un compte ordinaire, et %TEMP% du profil l'est (audit C3-T3b).
        with unittest.mock.patch.object(tempfile, "tempdir", racine_du_volume()):
            self.dossier, self.port = preparer_sandbox(avant_demarrage=self.poser_installation)
        # Dernier nettoyage (les cleanups s'exécutent en ordre inverse) : le bac.
        self.addCleanup(self._effacer_le_bac)
        # Le nettoyage du poste n'est enregistré QU'APRÈS avoir constaté le poste vierge :
        # sur un poste qui porte une vraie installation, l'échec ne retire rien (audit).
        self.assertEqual(self.etat_du_poste(), (set(), False),
                         "le poste n'est pas vierge : un essai précédent a laissé des tâches")
        self.addCleanup(self._nettoyer_le_poste)

    @staticmethod
    def poser_installation(dossier):
        shutil.copy(str(RACINE / "serveur" / "installation.py"),
                    os.path.join(dossier, "serveur", "installation.py"))
        shutil.copy(str(SCRIPT_INSTALLATION), dossier)
        shutil.copy(str(SCRIPT_DESINSTALLATION), dossier)

    # --- le poste ---------------------------------------------------------------

    def powershell_court(self, commande, nom):
        code, sortie = lancer_powershell(
            [self.powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", commande],
            nom=nom)
        return code, sortie

    def etat_du_poste(self):
        """(noms des tâches BilanPosturo*, règle de pare-feu présente ?)."""
        code, sortie = self.powershell_court(
            "$t = @(Get-ScheduledTask -TaskName 'BilanPosturo*' -ErrorAction SilentlyContinue | "
            "ForEach-Object { $_.TaskName }); "
            "$r = [bool](Get-NetFirewallRule -DisplayName '%s' -ErrorAction SilentlyContinue); "
            "Write-Output ('ETAT|' + ($t -join ',') + '|' + $r)" % NOM_DE_LA_REGLE, "etat-du-poste")
        trouve = re.search(r"ETAT\|([^|]*)\|(True|False)", sortie)
        if code != 0 or trouve is None:
            self.fail("état du poste illisible (code %s) :\n%s" % (code, sortie))
        taches = {n for n in trouve.group(1).split(",") if n}
        return taches, trouve.group(2) == "True"

    def _nettoyer_le_poste(self):
        noms = ",".join("'%s'" % n for n in NOMS_DES_TACHES)
        prefixe = os.path.dirname(self.python).replace("'", "''")
        self.powershell_court(
            "$ErrorActionPreference = 'SilentlyContinue'; "
            "foreach ($n in %s) { Stop-ScheduledTask -TaskName $n; "
            "Unregister-ScheduledTask -TaskName $n -Confirm:$false }; "
            "Remove-NetFirewallRule -DisplayName '%s'; "
            "Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and "
            "$_.ExecutablePath.StartsWith('%s', [StringComparison]::OrdinalIgnoreCase) } | "
            "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }" % (
                noms, NOM_DE_LA_REGLE, prefixe), "nettoyage")

    def _effacer_le_bac(self):
        # Le serveur vient d'être arrêté : Windows peut garder un instant ses fichiers.
        for _ in range(20):
            shutil.rmtree(self.dossier, ignore_errors=True)
            if not os.path.exists(self.dossier):
                return
            time.sleep(0.5)

    # --- l'installateur ------------------------------------------------------------

    def installer(self, *arguments, python=None, derogation=True, script="installer-demarrage.ps1"):
        commande = [self.powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                    os.path.join(self.dossier, script)]
        if script.startswith("installer"):
            commande += ["-Python", python or self.python]
            if derogation:
                commande += ["-DerogationChiffrement", "essai CI"]
        commande += list(arguments)
        code, sortie = lancer_powershell(commande, nom=script + " " + " ".join(arguments))
        brut = sortie.lower()
        if "requires" in brut and "administrat" in brut:
            self.fail("le lanceur n'est pas administrateur : #Requires -RunAsAdministrator "
                      "refuse le script. Ce test ne se saute pas.\n" + sortie)
        return code, sortie

    def exiger_une_installation_reussie(self, code, sortie):
        self.assertEqual(code, 0, sortie)
        self.assertEqual(self.etat_du_poste()[0], {"BilanPosturo"}, sortie)

    def exiger_un_refus_sans_trace(self, code, sortie, fragment):
        """Code ≠ 0, le message attendu, et AUCUNE tâche BilanPosturo* ni règle de pare-feu."""
        self.assertNotEqual(code, 0, sortie)
        self.assertIn(fragment, _normaliser(sortie), sortie)
        self.assertEqual(self.etat_du_poste(), (set(), False), sortie)

    def droits_de(self, chemin, recursif=False):
        return installation.lire_droits_windows(chemin, recursif)

    # --- 8.3 : l'installation acceptée --------------------------------------------------

    def test_le_python_protege_est_accepte_et_celui_du_lanceur_ne_l_est_pas(self):
        # Le préalable de tout le reste : la copie passe le contrôle, et les droits qu'on
        # lui a posés sont ceux que l'analyseur juge sûrs.
        installation.controler_python(self.python)
        self.assertEqual(installation.defauts_de_droits(
            os.path.dirname(self.python), "arbre", True), [])
        # Le Python du lanceur GitHub hérite de C:\ : refusé (relevé du 10 décembre 2026).
        if os.environ.get("GITHUB_ACTIONS"):
            du_lanceur = os.path.join(sys.base_prefix, "pythonw.exe")
            with self.assertRaises(installation.Refus) as ctx:
                installation.controler_python(du_lanceur)
            self.assertIn("pour tous les utilisateurs", str(ctx.exception))

    def test_installation_acceptee_puis_droits_poses(self):
        # (b) précondition : le bac, fabriqué dans %TEMP%, est inscriptible par d'autres
        # comptes que SY et BA — sans quoi le contrôle suivant ne prouverait rien.
        avant = installation.defauts_de_droits(self.dossier, "arbre", False)
        self.assertTrue(avant, "le bac devrait être inscriptible avant l'installation")

        code, sortie = self.installer()
        self.exiger_une_installation_reussie(code, sortie)           # (a)
        self.assertIn("inscriptible par SYSTEM", sortie)
        installation.sonder_sante(self.port, self.dossier, delai=30)  # (a) /sante répond

        # (b) après installation, aucun compte non sûr n'écrit, sur la racine comme sur ce
        # que SYSTEM exécute ET sert.
        for chemin in (self.dossier,
                       os.path.join(self.dossier, "serveur", "serveur.py"),
                       os.path.join(self.dossier, "serveur", "installation.py"),
                       os.path.join(self.dossier, "formulaire", "index.html"),
                       os.path.join(self.dossier, "formulaire", "script.js")):
            with self.subTest(chemin=os.path.relpath(chemin, self.dossier)):
                self.assertEqual(installation.defauts_de_droits(chemin, "arbre", False), [])
        for dossier in ("serveur", "formulaire"):
            self.assertEqual(installation.defauts_de_droits(
                os.path.join(self.dossier, dossier), "arbre", True), [], dossier)
        # Les secrets : SYSTEM et administrateurs seulement. La liste des noms vient du
        # serveur, comme dans l'installateur.
        for nom in ("config.json", serveur.NOM_AUTORITE_CLE, serveur.CONFIG_DEFAUT["cle_privee"]):
            with self.subTest(secret=nom):
                [(_, sddl)] = self.droits_de(os.path.join(self.dossier, nom))
                comptes_presents = {compte for _, _, _, compte in installation.entrees_de_droits(sddl)}
                self.assertEqual({c.upper() for c in comptes_presents}, {"SY", "BA"}, sddl)
                self.assertTrue(serveur.sddl_est_protege(sddl)[0], sddl)
        # Les utilisateurs lisent, sans plus, le reste du dossier ; ils modifient bilans\.
        [(_, sddl_certificat)] = self.droits_de(os.path.join(self.dossier, "certificat.pem"))
        self.assertIn("BU", {c for _, _, _, c in installation.entrees_de_droits(sddl_certificat)})
        [(_, sddl_bilans)] = self.droits_de(os.path.join(self.dossier, "bilans"))
        self.assertTrue(
            [e for e in installation.entrees_de_droits(sddl_bilans)
             if e[3] == "BU" and e[2] & 0x2], sddl_bilans)

    def test_un_dossier_mise_a_jour_protege_garde_ses_droits_et_son_temoin(self):
        # (c) M8 : une remise à zéro récursive de la racine le rendrait « non de confiance »,
        # et maj.py le viderait.
        mise_a_jour = os.path.join(self.dossier, "mise-a-jour")
        os.mkdir(mise_a_jour)
        with open(os.path.join(mise_a_jour, "temoin.txt"), "w") as f:
            f.write("sauvegarde du retour arriere")
        # Protégé EXACTEMENT comme le fait le client de mise à jour (propriétaire BA,
        # héritage coupé, entrée du créateur retirée) : une copie du geste ne prouverait rien.
        import maj
        maj._proteger_windows(mise_a_jour)
        icacls_ou_echec(mise_a_jour, "/setowner", SID_BA, "/T", "/C", "/Q")
        avant = self.droits_de(mise_a_jour, recursif=True)
        self.assertTrue(serveur.sddl_est_protege(avant[0][1])[0], avant)

        code, sortie = self.installer()
        self.exiger_une_installation_reussie(code, sortie)
        self.assertEqual(self.droits_de(mise_a_jour, recursif=True), avant)
        self.assertTrue(serveur.sddl_est_protege(self.droits_de(mise_a_jour)[0][1])[0])
        with open(os.path.join(mise_a_jour, "temoin.txt")) as f:
            self.assertEqual(f.read(), "sauvegarde du retour arriere")

    def test_une_seconde_installation_sur_la_premiere_serveur_en_marche(self):
        # (d) le port est tenu, mais par NOUS : accepté ; la tâche est arrêtée puis relancée.
        code, sortie = self.installer()
        self.exiger_une_installation_reussie(code, sortie)
        installation.sonder_sante(self.port, self.dossier, delai=30)
        self.assertFalse(installation.port_est_libre(self.port))
        code, sortie = self.installer()
        self.exiger_une_installation_reussie(code, sortie)
        installation.sonder_sante(self.port, self.dossier, delai=30)
        self.assertEqual(self.etat_du_poste()[0], {"BilanPosturo"})

    def test_le_desinstallateur_retire_tout_et_une_sonde_orpheline(self):
        code, sortie = self.installer()
        self.exiger_une_installation_reussie(code, sortie)
        # Une sonde laissée par une interruption brutale de l'installateur.
        code, _ = self.powershell_court(
            "Register-ScheduledTask -TaskName 'BilanPosturo-Sonde' -Action "
            "(New-ScheduledTaskAction -Execute 'cmd.exe' -Argument '/c exit 0') -Force | Out-Null",
            "sonde-orpheline")
        self.assertEqual(code, 0)
        self.assertEqual(self.etat_du_poste()[0], {"BilanPosturo", "BilanPosturo-Sonde"})
        code, sortie = self.installer(script="desinstaller-demarrage.ps1")
        self.assertEqual(code, 0, sortie)
        self.assertEqual(self.etat_du_poste()[0], set(), sortie)

    # --- 8.6 : -Verifier ne modifie toujours rien --------------------------------------

    def test_verifier_ne_modifie_rien(self):
        avant = self.droits_de(self.dossier)
        code, sortie = self.installer("-Verifier")
        self.assertEqual(code, 0, sortie)
        self.assertIn("Verificationseulement", _normaliser(sortie))
        self.assertEqual(self.etat_du_poste(), (set(), False), sortie)
        self.assertEqual(self.droits_de(self.dossier), avant,
                         "-Verifier a modifié les droits de la racine du bac")
        # Ni sonde ni dossier des bilans créé par elle.
        self.assertFalse(os.path.exists(os.path.join(self.dossier, "bilans")))

    # --- 8.4 : les refus ne laissent aucune trace ------------------------------------------

    def test_un_bac_sous_le_profil_est_refuse_meme_en_verifier(self):
        # M15 (audit, élevé) : %TEMP% du profil donne le contrôle total au compte de session,
        # donc FILE_DELETE_CHILD sur le parent : un programme de sa session renommerait le
        # dossier de l'application et en poserait un autre, que SYSTEM exécuterait.
        dossier, _ = preparer_sandbox(avant_demarrage=self.poser_installation)
        self.addCleanup(shutil.rmtree, dossier, ignore_errors=True)
        self.assertNotEqual(os.path.dirname(os.path.realpath(dossier)).lower(),
                            os.path.realpath(racine_du_volume()).lower())
        for arguments in ((), ("-Verifier",)):
            commande = [self.powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                        os.path.join(dossier, "installer-demarrage.ps1"),
                        "-Python", self.python, "-DerogationChiffrement", "essai CI"]
            code, sortie = lancer_powershell(commande + list(arguments),
                                             nom="profil " + " ".join(arguments))
            with self.subTest(arguments=arguments):
                self.assertNotEqual(code, 0, sortie)
                self.assertIn("dossierquedescomptesordinairespeuventmodifier", _normaliser(sortie),
                              sortie)
        self.assertEqual(self.etat_du_poste(), (set(), False))

    def test_une_jonction_dans_le_chemin_de_la_racine_est_refusee_meme_en_verifier(self):
        # C3-T3d1, F2 : le bac est réel, à la racine du volume, avec des droits irréprochables ;
        # seul le chemin par lequel on le lance passe par une jonction. Sans F2, les droits des
        # parents jugés étaient ceux de la cible, et l'installation passait.
        jonction = os.path.join(racine_du_volume(), "bilan-jonction-" + secrets.token_hex(4))
        resultat = subprocess.run(
            [serveur.chemin_systeme32("cmd.exe"), "/c", "mklink", "/J", jonction, self.dossier],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=60)
        self.assertEqual(resultat.returncode, 0, resultat.stdout)
        # Retirée la première des nettoyages (ordre inverse) : rmtree ne doit pas la suivre.
        self.addCleanup(lambda: os.path.isdir(jonction) and os.rmdir(jonction))
        # Témoin : par son chemin réel, -Verifier accepte ce même bac.
        code, sortie = self.installer("-Verifier")
        self.assertEqual(code, 0, sortie)
        commande = [self.powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                    os.path.join(jonction, "installer-demarrage.ps1"), "-Verifier",
                    "-Python", self.python, "-DerogationChiffrement", "essai CI"]
        code, sortie = lancer_powershell(commande, nom="jonction -Verifier")
        self.exiger_un_refus_sans_trace(code, sortie, "unlienouunejonction")

    def test_des_secrets_crees_par_un_autre_compte_sont_acceptes(self):
        # M16 (audit, moyen) : `serveur.py --config` et `generer_autorite.py`, lancés sans
        # élévation, créent les secrets au nom du praticien. L'installateur en devient le
        # propriétaire (BA), puis relit ; sans cela, le parcours des fiches était refusé
        # après avoir restreint la racine.
        # Des propriétaires non sûrs mais existants (relevé en CI : `icacls /setowner` accepte
        # ces SID ; créer un compte local jetable y échoue sur la longueur du mot de passe).
        noms = ("config.json", serveur.NOM_AUTORITE_CLE, serveur.CONFIG_DEFAUT["cle_privee"])
        proprietaires = ("*S-1-5-11", "*S-1-1-0", "*S-1-5-32-545")
        for nom, proprietaire in zip(noms, proprietaires):
            chemin = os.path.join(self.dossier, nom)
            icacls_ou_echec(chemin, "/setowner", proprietaire)
            self.assertFalse(installation.proprietaire_est_sur(serveur.proprietaire_windows(chemin)),
                             "le propriétaire de %s devrait être non sûr" % nom)
        code, sortie = self.installer()
        self.exiger_une_installation_reussie(code, sortie)
        for nom in noms:
            chemin = os.path.join(self.dossier, nom)
            with self.subTest(secret=nom):
                self.assertTrue(installation.proprietaire_est_sur(
                    serveur.proprietaire_windows(chemin)))
                self.assertEqual(installation.defauts_de_droits(chemin, "arbre", False), [])

    def test_un_python_relatif_est_refuse(self):
        # Audit (faible) : le chemin jugé est celui que la tâche exécutera.
        code, sortie = self.installer(python=os.path.join("..", "x", "pythonw.exe"))
        self.exiger_un_refus_sans_trace(code, sortie, "doitetreunchemin")

    def test_un_python_modifiable_par_les_utilisateurs_est_refuse(self):
        copie = os.path.join(os.environ.get("SystemDrive", "C:") + "\\",
                             "bilan-python-refus-" + secrets.token_hex(4))
        self.addCleanup(shutil.rmtree, copie, ignore_errors=True)
        shutil.copytree(os.path.dirname(self.python), copie)
        proteger_comme_l_installateur(copie)
        icacls_ou_echec(copie, "/grant", SID_BU + ":(OI)(CI)M")
        code, sortie = self.installer(python=os.path.join(copie, "pythonw.exe"))
        self.exiger_un_refus_sans_trace(code, sortie, "pourtouslesutilisateurs")
        self.assertIn("-Python", sortie)

    def test_un_port_tenu_par_un_autre_programme_est_refuse(self):
        with socket.create_server(("", self.port), family=socket.AF_INET6, dualstack_ipv6=True):
            code, sortie = self.installer()
        self.exiger_un_refus_sans_trace(code, sortie, "autreprogramme")

    def test_un_serveur_lance_a_la_main_arrete_l_installation(self):
        # C6-T13 : le contrôle préalable accepte le port (c'est notre serveur) ; sans
        # l'arrêt, « installé » alors que seule la fenêtre ouverte répond à /sante.
        a_la_main = subprocess.Popen(
            [os.path.join(os.path.dirname(self.python), "python.exe"), "-B",
             os.path.join("serveur", "serveur.py")],
            cwd=self.dossier, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def fermer_la_fenetre():
            a_la_main.kill()
            a_la_main.wait(timeout=10)
        self.addCleanup(fermer_la_fenetre)
        installation.sonder_sante(self.port, self.dossier, delai=30)

        code, sortie = self.installer()
        self.exiger_un_refus_sans_trace(code, sortie, "estencoretenu")
        for fragment in ("serveurlancealamain", "parunautreprogramme(lefermer,ouchangerdeport)",
                         "estarreteejusque-la"):
            self.assertIn(fragment, _normaliser(sortie), sortie)

        # Le geste du message suffit : la fenêtre fermée, le même script installe.
        fermer_la_fenetre()
        code, sortie = self.installer()
        self.exiger_une_installation_reussie(code, sortie)
        installation.sonder_sante(self.port, self.dossier, delai=30)

    def test_un_dossier_des_bilans_ferme_a_system_est_refuse_et_la_sonde_retiree(self):
        # M6 (sonde non retirée sur refus) et M7 (verdict ignoré) : la tâche de sonde s'exécute
        # pour de bon, sous SYSTEM, et se heurte à l'entrée de refus.
        bilans = os.path.join(self.dossier, "bilans")
        os.mkdir(bilans)
        icacls_ou_echec(bilans, "/deny", SID_SY + ":(OI)(CI)W")
        code, sortie = self.installer()
        self.exiger_un_refus_sans_trace(code, sortie, "nepeutpasecriredansledossierdesbilans")
        self.assertNotIn("inscriptible par SYSTEM", sortie)

    def test_un_dossier_des_bilans_sous_formulaire_est_refuse(self):
        import json
        chemin = os.path.join(self.dossier, "config.json")
        with open(chemin) as f:
            config = json.load(f)
        config["dossier_pdf"] = "formulaire/bilans"
        with open(chemin, "w") as f:
            json.dump(config, f)
        code, sortie = self.installer()
        self.exiger_un_refus_sans_trace(code, sortie, "dansledossierformulaire")
        self.assertFalse(os.path.exists(os.path.join(self.dossier, "formulaire", "bilans")))

    def test_un_dossier_des_bilans_sur_une_lettre_de_lecteur_inexistante_est_refuse(self):
        import json
        import string
        libres = [c for c in reversed(string.ascii_uppercase)
                  if not os.path.exists(c + ":\\")]
        self.assertTrue(libres, "aucune lettre de lecteur libre")
        lettre = libres[0]
        chemin = os.path.join(self.dossier, "config.json")
        with open(chemin) as f:
            config = json.load(f)
        config["dossier_pdf"] = lettre + ":\\bilans"
        with open(chemin, "w") as f:
            json.dump(config, f)
        code, sortie = self.installer()
        self.exiger_un_refus_sans_trace(code, sortie, "lecteur" + lettre + ":")


if __name__ == "__main__":
    sys.exit(unittest.main())
