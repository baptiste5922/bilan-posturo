"""C3-T3e e1 et e2 — le geste unique (`Installer.cmd`, `installer-poste.ps1`, et ce qu'ils
enchaînent) et le retour (`Desinstaller.cmd`, `desinstaller-poste.ps1`, l'annulation d'une première
installation qui échoue).

Deux familles :

* les gardes statiques (trois systèmes, aussi sous `python -O`) : forme des deux fichiers,
  environnement de la session écarté, aucune capture autour des deux scripts appelés, journal à
  liste fermée. Chaque règle a sa mutation ;
* les classes `…SousWindows`, qui exécutent pour de bon : le lanceur depuis un chemin à caractères
  spéciaux, l'enchaînement jusqu'à `/sante`, les refus sans effet, la reprise après interruption,
  l'étape réseau de `preparer-poste.ps1` devant une carte que Windows n'arrive pas à décrire ;
  puis le retrait complet, les données intactes, l'annulation, et le cabinet en service jamais
  défait.

Elles posent un vrai Python, de vraies tâches SYSTEM et une autorité dans le magasin : réservées à
un lanceur jetable. Ce que seule une machine virtuelle prouve (double-clic, invite UAC,
SmartScreen, saisie, Ctrl+C) est dans `docs/essais/C3-T3e-windows.md`.
"""

import hashlib
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "serveur"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_poste_nu as nu  # noqa: E402
from test_integration import UTILISATEUR, port_libre  # noqa: E402
from test_scripts_installation import (  # noqa: E402
    APPELS_INTERDITS_A_LA_PREPARATION, _normaliser, _retirer_commentaires,
    dossier_jetable_sous_le_volume, environnement_windows_powershell, lancer_powershell,
    racine_du_volume, raison_de_saut_de_l_installation)

INSTALLER_CMD = RACINE / "Installer.cmd"
INSTALLER_PS1 = RACINE / "installer-poste.ps1"
DESINSTALLER_CMD = RACINE / "Desinstaller.cmd"
DESINSTALLER_PS1 = RACINE / "desinstaller-poste.ps1"


# ---------------------------------------------------------------------------
# Installer.cmd
# ---------------------------------------------------------------------------

LIGNE_DU_SCRIPT = 'set "BILAN_SCRIPT=%~dp0installer-poste.ps1"'
LIGNE_DE_POWERSHELL = 'set "PS51=%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"'
# Une concaténation, aucune commande : même `Join-Path` serait d'abord cherchée dans les modules
# hérités de la session.
MODULES_DE_WINDOWS = "$env:PSModulePath = $PSHOME + '\\Modules';"


def defauts_du_lanceur(brut, script="installer-poste.ps1"):
    """Les défauts d'un lanceur `.cmd` (octets), liste vide si tout va bien. `script` : le script
    voisin qu'il doit élever."""
    defauts = []
    if brut.startswith(b"\xef\xbb\xbf"):
        defauts.append("BOM : cmd.exe lirait une commande inconnue")
    if any(o > 127 for o in brut):
        defauts.append("caractère non ASCII")
    if brut.count(b"\n") != brut.count(b"\r\n") or brut.count(b"\r") != brut.count(b"\r\n"):
        defauts.append("fins de ligne autres que CRLF")
    lignes = brut.decode("ascii", "replace").replace("\r\n", "\n").split("\n")
    if len(lignes) >= 40:
        defauts.append("40 lignes ou plus")
    for exigee in ("@echo off", "setlocal DisableDelayedExpansion",
                   LIGNE_DU_SCRIPT.replace("installer-poste.ps1", script), LIGNE_DE_POWERSHELL):
        if exigee not in lignes:
            defauts.append("ligne absente : " + exigee)
    appels = [i for i, ligne in enumerate(lignes) if ligne.startswith('"%PS51%" ')]
    if len(appels) != 1:
        return defauts + ["un seul appel à PowerShell, par son chemin complet, est attendu"]
    appel = lignes[appels[0]]
    tete = '"%PS51%" -NoProfile -ExecutionPolicy Bypass -Command "'
    if not appel.startswith(tete) or not appel.endswith('"'):
        defauts.append("-NoProfile ou -ExecutionPolicy Bypass absent du premier processus")
    commande = appel.split('-Command "', 1)[-1][:-1]
    if not commande.startswith(MODULES_DE_WINDOWS):
        defauts.append("PSModulePath n'est pas réduit aux modules de Windows avant tout")
    if '"' in commande or "%" in commande:
        defauts.append("une valeur est interpolée dans la commande PowerShell")
    if "-Verb RunAs" not in commande:
        defauts.append("l'élévation n'est pas demandée")
    attendu = ("-ArgumentList ('-NoProfile -ExecutionPolicy Bypass -File ' + $q + "
               "$env:BILAN_SCRIPT + $q); exit 0 } catch { exit 1 }")
    if "$q = [string][char]34;" not in commande or attendu not in commande:
        defauts.append("le second processus n'a pas -NoProfile, ou le chemin n'est pas cité, "
                       "ou un argument est passé au script")
    presence = 'if not exist "%BILAN_SCRIPT%" goto extraire'
    if presence not in lignes or lignes.index(presence) > appels[0]:
        defauts.append("l'absence du script n'est pas jugée avant l'appel")
    if appels[0] + 1 >= len(lignes) or lignes[appels[0] + 1] != "if errorlevel 1 goto refusee":
        defauts.append("le refus de l'autorisation n'est pas jugé juste après l'appel")
    for etiquette in (":refusee", ":extraire"):
        if etiquette not in lignes:
            defauts.append("fin absente : " + etiquette)
    if lignes.count("pause") != 3:
        defauts.append("chacune des trois fins attend une touche")
    for ligne in lignes:
        if re.match(r"\s*(?:if|for)\b.*\($", ligne, re.IGNORECASE):
            defauts.append("bloc parenthésé : un « ) » du chemin le fermerait")
        if re.match(r"\s*(?:powershell|pwsh|start)\b", ligne, re.IGNORECASE):
            defauts.append("programme appelé par un nom que la session peut détourner")
    return defauts


class GardeDuLanceur(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.brut = INSTALLER_CMD.read_bytes()
        cls.texte = cls.brut.decode("ascii")

    def muter(self, ancien, nouveau, fois=1):
        self.assertEqual(self.texte.count(ancien), fois, ancien)
        return self.texte.replace(ancien, nouveau).encode("ascii")

    def test_le_lanceur_est_conforme(self):
        self.assertEqual(defauts_du_lanceur(self.brut), [])

    def test_git_le_garde_en_crlf(self):
        attributs = (RACINE / ".gitattributes").read_text(encoding="utf-8").split("\n")
        self.assertIn("*.cmd text eol=crlf", attributs)

    def test_chaque_regle_rougit_pour_sa_raison(self):
        mutations = {
            "M-e1.1 guillemets retirés autour du chemin": (self.muter(
                "$q + $env:BILAN_SCRIPT + $q", "$env:BILAN_SCRIPT"), "pas cité"),
            "M-e1.2 -NoProfile retiré du premier processus": (self.muter(
                '"%PS51%" -NoProfile ', '"%PS51%" '), "-NoProfile"),
            "M-e1.2 -NoProfile retiré du second processus": (self.muter(
                "('-NoProfile -ExecutionPolicy", "('-ExecutionPolicy"), "second processus"),
            "M-e1.2 PSModulePath retiré": (self.muter(
                MODULES_DE_WINDOWS + " ", ""), "PSModulePath"),
            "powershell par son nom": (self.muter(
                "echo Windows va demander", "powershell -v\r\necho Windows va demander"),
                "détourner"),
            "un argument passé au script": (self.muter(
                "$env:BILAN_SCRIPT + $q)", "$env:BILAN_SCRIPT + $q + ' -Confirme')"),
                "argument"),
            "un chemin interpolé": (self.muter(
                "-File ' + $q", "-File %~dp0 ' + $q"), "interpolée"),
            "le refus n'est plus jugé": (self.muter(
                "if errorlevel 1 goto refusee\r\n", ""), "refus de l'autorisation"),
            "l'extraction n'est plus vérifiée": (self.muter(
                'if not exist "%BILAN_SCRIPT%" goto extraire\r\n', ""), "absence du script"),
            "fins de ligne LF": (self.brut.replace(b"\r\n", b"\n"), "CRLF"),
            "BOM": (b"\xef\xbb\xbf" + self.brut, "BOM"),
            "accent": (self.brut + "é".encode("utf-8"), "non ASCII"),
            "expansion retardée": (self.muter(
                "setlocal DisableDelayedExpansion", "setlocal EnableDelayedExpansion"),
                "setlocal"),
        }
        for nom, (octets, fragment) in mutations.items():
            with self.subTest(nom):
                trouves = defauts_du_lanceur(octets)
                self.assertTrue(any(fragment in d for d in trouves),
                                "%s : « %s » attendu dans %s" % (nom, fragment, trouves))


def squelette_du_lanceur(brut):
    """Un lanceur sans ce qui a le droit de différer : le titre, les textes et le nom du script."""
    lignes = brut.decode("ascii").replace("desinstaller-poste.ps1", "installer-poste.ps1")
    return [re.sub(r"^(echo|title) .*$", r"\1", ligne) for ligne in lignes.split("\r\n")]


class GardeDuLanceurDuRetour(unittest.TestCase):
    """e2.3 : `Desinstaller.cmd` est `Installer.cmd`, au script, au titre et aux textes près."""

    def test_le_lanceur_est_conforme(self):
        self.assertEqual(defauts_du_lanceur(DESINSTALLER_CMD.read_bytes(),
                                            "desinstaller-poste.ps1"), [])

    def test_il_ne_differe_que_par_le_script_le_titre_et_les_textes(self):
        aller, retour = INSTALLER_CMD.read_bytes(), DESINSTALLER_CMD.read_bytes()
        self.assertEqual(squelette_du_lanceur(retour), squelette_du_lanceur(aller))
        # Le témoin : un argument ou un geste de plus se voit.
        for ancien, nouveau in ((b"$env:BILAN_SCRIPT + $q)", b"$env:BILAN_SCRIPT + $q + ' -Confirme')"),
                                (b"pause\r\nexit /b 0", b"exit /b 0")):
            self.assertEqual(retour.count(ancien), 1)
            self.assertNotEqual(squelette_du_lanceur(retour.replace(ancien, nouveau)),
                                squelette_du_lanceur(aller))

    def test_ses_textes_parlent_du_retour(self):
        texte = DESINSTALLER_CMD.read_bytes().decode("ascii")
        self.assertIn("title Bilan posturologique - desinstallation", texte)
        for ligne in texte.split("\r\n"):
            if ligne.startswith("echo "):
                self.assertNotRegex(ligne, r"\bInstaller\b|Installation terminee", ligne)


# ---------------------------------------------------------------------------
# installer-poste.ps1
# ---------------------------------------------------------------------------

SCRIPTS_APPELES = ("preparer-poste.ps1", "installer-demarrage.ps1")
INTERDITS_AU_GESTE = re.compile(
    r"(?<![\w-])(?:Start-Transcript|Set-ExecutionPolicy|Invoke-Expression|iex|Add-Content"
    r"|Set-Content|Out-File|Tee-Object|New-NetIPAddress|Set-NetIPAddress)(?![\w-])", re.IGNORECASE)


def _blocs_englobants(code, position):
    """Les positions des accolades ouvrantes qui englobent `position`."""
    pile = []
    for i, caractere in enumerate(code[:position]):
        if caractere == "{":
            pile.append(i)
        elif caractere == "}" and pile:
            pile.pop()
    return pile


def _fermeture(code, ouvrante):
    profondeur = 0
    for i in range(ouvrante, len(code)):
        if code[i] == "{":
            profondeur += 1
        elif code[i] == "}":
            profondeur -= 1
            if profondeur == 0:
                return i
    return len(code)


def defauts_de_l_appel(code, script, redirection=""):
    """`& (Join-Path $racine "<script>")` : une instruction nue, jamais capturée. Une capture ou un
    tube ferait de la sortie de Python un tube, et ses invites ne s'afficheraient plus."""
    motif = '& (Join-Path $racine "%s")' % script
    if code.count(motif) != 1:
        return ["%s n'est pas appelé une fois, sous sa forme attendue" % script]
    position = code.find(motif)
    defauts = []
    debut = code.rfind("\n", 0, position) + 1
    if code[debut:position].strip():
        defauts.append("%s : l'appel n'ouvre pas sa ligne (capture ?)" % script)
    fin = code.find("\n", position)
    while code[position:fin].rstrip().endswith("`"):
        fin = code.find("\n", fin + 1)
    instruction = code[position:fin]
    if redirection:
        # Admise à la lettre, pour un script sans invite : tout autre tube ou redirection reste refusé.
        if instruction.strip() != motif + redirection:
            defauts.append("%s : appelé autrement que suivi de%s seul" % (script, redirection))
        instruction = motif
    if "|" in instruction or ">" in instruction:
        defauts.append("%s : la sortie est passée dans un tube ou redirigée" % script)
    for ouvrante in _blocs_englobants(code, position):
        avant = code[code.rfind("\n", 0, ouvrante) + 1:ouvrante]
        if re.search(r"\$[\w:]+\s*\+?=|\$\(|@\(|\bfunction\b", avant):
            defauts.append("%s : appelé dans un bloc capturé ou une fonction" % script)
        fermante = _fermeture(code, ouvrante)
        apres = code[fermante + 1:code.find("\n", fermante)]
        if re.match(r"\s*[|>]", apres):
            defauts.append("%s : le bloc qui l'appelle est passé dans un tube" % script)
    avant_l_appel = code[:debut].rstrip().split("\n")[-1].strip()
    if avant_l_appel != "$global:LASTEXITCODE = 0":
        defauts.append("%s : $LASTEXITCODE n'est pas remis à zéro avant l'appel" % script)
    apres_l_appel = code[fin:fin + 200]
    if "$LASTEXITCODE" not in apres_l_appel:
        defauts.append("%s : son code de retour est ignoré" % script)
    return defauts


# Les formes du journal telles que le script les écrit, chacune au plus aussi large que celle du
# contrat (FORMES_DU_CONTRAT) : une forme relâchée ne laisse aucune trace dans un journal réel.
FORMES_DU_SCRIPT = {
    "version": r"^[0-9]+\.[0-9]+\.[0-9]+\z", "python": r"^[0-9]+\.[0-9]+\.[0-9]+\z",
    "build": r"^[0-9]{1,9}\z", "sac": r"^(On|Off|Eval|inconnu)\z",
    "mode": r"^(premiere|reprise|reinstallation)\z", "etape": r"^[0-9]{1,3}\z",
    "code": r"^-?[0-9]{1,10}\z",
    "script": r"^(installer-poste\.ps1|preparer-poste\.ps1|installer-demarrage\.ps1|"
              r"desinstaller-poste\.ps1|desinstaller-demarrage\.ps1|autre)\z",
    "ligne": r"^[0-9]{1,6}\z", "erreur": r"^[A-Za-z.]{1,80}\z", "duree_s": r"^[0-9]{1,8}\z",
}

# Chaque trace, à elle seule, interdit d'effacer la clé d'autorité.
TRACES_DU_CERTIFICAT = ('Join-Path $racine "cle.pem"', 'Join-Path $racine "certificat.pem"',
                        '"Pour la tablette\\autorite.crt"', '"Cert:\\LocalMachine\\Root"',
                        "CN=Autorite Bilan Posturologique", "$tachesDuPc.Count -gt 0")


def defauts_du_journal(code):
    """Les listes et les formes du journal, comparées mot pour mot au contrat."""
    defauts = []
    bloc = re.search(r"^\$formesDuJournal = @\{\n(.*?)^\}", code, re.DOTALL | re.MULTILINE)
    if bloc is None:
        return ["la table des formes du journal est introuvable"]
    formes = {}
    for ligne in bloc.group(1).split("\n"):
        if not ligne.strip():
            continue
        trouve = re.match(r"\s*(\w+)\s*=\s*'([^']*)'\s*$", ligne)
        if trouve is None:
            return ["une forme du journal n'est pas une chaîne simple : " + ligne.strip()[:40]]
        formes[trouve.group(1)] = trouve.group(2)
    for cle in sorted(set(formes) | set(FORMES_DU_SCRIPT)):
        if formes.get(cle) != FORMES_DU_SCRIPT.get(cle):
            defauts.append("forme du journal « %s » autre que celle du contrat" % cle)
    for nom, attendues in (("evenementsDuJournal", EVENEMENTS_DU_CONTRAT),
                           ("clesDuJournal", tuple(FORMES_DU_CONTRAT))):
        liste = re.search(r"^\$%s = @\((.*?)\)" % nom, code, re.DOTALL | re.MULTILINE)
        ecrites = re.findall(r'"([^"]*)"', liste.group(1)) if liste else []
        if sorted(ecrites) != sorted(attendues):
            defauts.append("liste fermée « %s » autre que celle du contrat" % nom)
    return defauts


def defauts_des_traces(code):
    """La clé d'autorité seule n'est effacée que si rien n'indique que son certificat a existé."""
    fonction = re.search(r"^function Test-AutoriteDejaPubliee \{.*?^\}", code,
                         re.DOTALL | re.MULTILINE)
    if fonction is None:
        return ["la recherche des traces du certificat est introuvable"]
    corps = fonction.group(0)
    defauts = ["trace du certificat non cherchée : " + trace
               for trace in TRACES_DU_CERTIFICAT if trace not in corps]
    if not re.search(r"\} catch \{\s*return \$true\s*\}", corps):
        defauts.append("au doute, la recherche des traces ne refuse pas")
    if not re.search(r"if \(Test-AutoriteDejaPubliee\) \{[^{}]*\} else \{\s*"
                     r"Remove-Item -LiteralPath \$cleDAutorite", code):
        defauts.append("la clé d'autorité est effacée sans chercher les traces du certificat")
    return defauts


def defauts_de_l_etat_en_service(code):
    """Une tâche en place pour ce dossier l'emporte sur le témoin, et le témoin n'y est jamais
    écrit ; une seule installation à la fois."""
    defauts = []
    affectation = re.findall(r"^[ \t]*\$enService = (?!\$false)(.*?\.Count -gt 0)[ \t]*$", code,
                             re.DOTALL | re.MULTILINE)
    if len(affectation) != 1 or "$temoin" in affectation[0] or "WorkingDirectory" not in affectation[0] \
            or '$tachesDuPc | Where-Object { $_.TaskName -eq "BilanPosturo" -and' not in affectation[0]:
        defauts.append("le cabinet en service ne se juge plus à la seule tâche de ce dossier")
    ecriture = code.find("WriteAllText($temoin")
    englobants = [code[code.rfind("\n", 0, o) + 1:o].strip() for o in _blocs_englobants(code, ecriture)]
    if "if (-not $enService)" not in englobants:
        defauts.append("le témoin peut être écrit sur un cabinet en service")
    if not re.search(r"if \(\$enService -and \(Test-Path -LiteralPath \$temoin\)\) \{\s*"
                     r"Remove-Item -LiteralPath \$temoin", code):
        defauts.append("le témoin périmé d'un cabinet en service n'est plus retiré")
    verrou = code.find('"Global\\BilanPosturo-installation"')
    debut = code.find('Consigner "DEBUT"')
    if verrou < 0 or debut < 0 or not verrou < debut \
            or not re.search(r"if \(-not \$verrouTenu\) \{[^{}]*throw", code):
        defauts.append("une seconde installation n'est plus refusée avant tout effet")
    if "catch [System.Threading.AbandonedMutexException] { $verrouTenu = $true }" not in code:
        defauts.append("le verrou d'une installation tuée n'est pas repris")
    # Un seul relevé des tâches, qui échoue fort : « aucune tâche » ne doit pas pouvoir être une panne.
    lectures = [l for l in code.split("\n") if "Get-ScheduledTask" in l]
    if len(lectures) != 3 or any('-TaskName "BilanPosturo*" -ErrorAction Stop' not in l
                                 for l in lectures) or not re.search(
            r'try \{\s*\$tachesDuPc = @\(Get-ScheduledTask -TaskName "BilanPosturo\*" -ErrorAction Stop\)'
            r'\s*\} catch \{\s*\$planificateurMuet = \$true\s*\}', code):
        defauts.append("un planificateur muet se lit « aucune tâche »")
    refus = re.search(r'if \(\$planificateurMuet\) \{\s*throw "Le planificateur', code)
    if refus is None or not debut < refus.start() < code.find("Remove-Item -LiteralPath $temoin") \
            or not refus.start() < ecriture:
        defauts.append("un planificateur muet n'arrête plus avant tout effet")
    liberation, attente = code.find("ReleaseMutex()"), code.rfind("Read-Host")
    if liberation < 0 or liberation > attente:
        defauts.append("le verrou n'est pas libéré avant l'attente d'une touche")
    return defauts


def defauts_de_la_fin(code):
    """Ce que dit l'écran : le réseau Public sous l'adresse, et jamais la dérogation."""
    defauts = []
    adresse = code.find('"    https://{0}:{1}"')
    public = code.find('$_.NetworkCategory -eq "Public"')
    if adresse < 0 or public < adresse \
            or not re.search(r'NetworkCategory -eq "Public" \}\)\.Count -gt 0\) \{\s*'
                             r'Write-Host "ATTENTION[^"]*Public', code):
        defauts.append("un réseau Public n'est plus signalé sous l'adresse")
    if not re.search(r'if \(\$messageAffiche -match "DerogationChiffrement"\) \{\s*'
                     r'\$messageAffiche = "(?![^"]*Derogation)', code):
        defauts.append("la dérogation proposée par l'installateur du démarrage n'est pas retirée")
    return defauts


def defauts_de_consigner(code):
    """Une seule écriture au journal, dans Consigner, qui juge chaque valeur."""
    consigner = re.search(r"^function Consigner\(.*?^\}", code, re.DOTALL | re.MULTILINE)
    if consigner is None:
        return ["la fonction Consigner est introuvable"]
    defauts = []
    corps = consigner.group(0)
    if code.count("AppendAllText") != 1 or "AppendAllText" not in corps:
        defauts.append("le journal s'écrit hors de Consigner")
    if "-cmatch $formesDuJournal[$cle]" not in corps:
        defauts.append("Consigner ne juge plus la forme des valeurs")
    if "foreach ($cle in $clesDuJournal)" not in corps:
        defauts.append("Consigner n'écrit plus les seules clés de la liste")
    if "LinkType" not in corps or "ReparsePoint" not in corps:
        defauts.append("Consigner ne refuse plus un lien")
    return defauts


def defauts_des_messages(code):
    """Le message d'une erreur ne va qu'à l'écran, directement ou par $messageAffiche."""
    defauts = []
    for ligne in code.split("\n"):
        nue = ligne.strip()
        if ".Message" in nue and nue != "$messageAffiche = $erreurRencontree.Exception.Message":
            defauts.append("un message d'erreur ailleurs qu'à l'écran : " + nue[:60])
        if "$messageAffiche" in nue and not nue.startswith(
                ("$messageAffiche = ", "if ($messageAffiche -match ", "Write-Host $messageAffiche")):
            defauts.append("un message d'erreur ailleurs qu'à l'écran : " + nue[:60])
    return defauts


def a_plat(code):
    return "\n".join(ligne.strip() for ligne in code.split("\n"))


def blocs_de(code, motif):
    """Les lignes qui ouvrent les blocs englobant la seule occurrence de `motif`."""
    position = code.find(motif)
    return [code[code.rfind("\n", 0, o) + 1:o].strip() for o in _blocs_englobants(code, position)]


CONDITION_DE_L_ANNULATION = ("if ($codeFinal -ne 0 -and $debutSansCabinet -and "
                             "(Test-Path -LiteralPath $temoin)) {")
GARDE_DU_RELEVE_D_AVANT = ('if (@($tachesDuPc | Where-Object { @("BilanPosturo", '
                           '"BilanPosturo-MiseAJour") -contains $_.TaskName }).Count -eq 0)')
APPEL_DE_L_ANNULATION = '& (Join-Path $racine "desinstaller-poste.ps1") -Annulation -Avant $avant'


def defauts_de_l_annulation(code):
    """e2.2 : l'annulation ne se joue que sur un échec, si cette exécution a commencé sans cabinet
    en service, si le témoin est là et si l'état d'avant est connu."""
    defauts = []
    plat = a_plat(code)
    if plat.count(CONDITION_DE_L_ANNULATION) != 1:
        defauts.append("l'annulation n'est plus soumise à ses trois conditions")
    position, final = plat.find(APPEL_DE_L_ANNULATION), plat.rfind("} finally {")
    liberation = plat.find("ReleaseMutex()")
    if position < 0 or not 0 <= final < position < liberation:
        defauts.append("l'annulation n'est plus dans le finally, avant que le verrou soit rendu")
    elif CONDITION_DE_L_ANNULATION not in [b + " {" for b in blocs_de(plat, APPEL_DE_L_ANNULATION)]:
        defauts.append("l'annulation est appelée hors de sa condition")
    if re.findall(r"\$debutSansCabinet = (\S+)", code) != ["$false", "$true"] \
            or "if (-not $enService)" not in blocs_de(code, "$debutSansCabinet = $true"):
        defauts.append("$debutSansCabinet n'est plus réservé à un début sans cabinet en service")
    if re.findall(r"\$avant = (\S+)", code) != ["$null", "@{", "$null", "$null", "$null"]:
        defauts.append("l'état d'avant est posé ailleurs que par son relevé, ou le doute le remplit")
    else:
        blocs = blocs_de(code, "$avant = @{")
        if "if (-not $enService)" not in blocs or GARDE_DU_RELEVE_D_AVANT not in blocs:
            defauts.append("l'état d'avant est relevé sur un cabinet en service")
    for lecture in ('Get-NetFirewallRule -DisplayName "Bilan posturologique*" -ErrorAction Stop',
                    'Get-ChildItem -Path "Cert:\\LocalMachine\\Root" -ErrorAction Stop'):
        if lecture not in code:
            defauts.append("une lecture de l'état d'avant peut échouer sans le dire")
    if not 0 <= code.find("$avant = @{") < code.find('& (Join-Path $racine "preparer-poste.ps1")'):
        defauts.append("l'état d'avant est relevé après le premier effet")
    if "if ($null -eq $avant) {" not in plat:
        defauts.append("dans le doute, l'annulation n'est plus écartée")
    defauts += defauts_de_ce_que_l_execution_a_pose(code)
    defauts += defauts_de_l_appel(code, "desinstaller-poste.ps1") \
        if code.count('& (Join-Path $racine "desinstaller-poste.ps1")') == 1 \
        else ["l'annulation n'est pas appelée une fois"]
    if plat.count("double-cliquer sur Desinstaller, dans ce dossier.") != 2:
        defauts.append("l'écran ne nomme plus Desinstaller")
    reussite = plat.find("$codeFinal = 0\nif (Test-Path -LiteralPath $temoin) { Remove-Item "
                         "-LiteralPath $temoin -Force -ErrorAction SilentlyContinue }")
    if reussite < plat.find('throw "Le serveur ne repond pas') or reussite < 0:
        defauts.append("une installation réussie peut encore être annulée")
    return defauts


FORME_D_UNE_LIGNE_CONSIGNEE = (
    "if ($ligneConsignee -match '^[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2} \\| volume "
    "([A-Za-z]:|UNC|\\?) \\| (non chiffre|non verifiable) \\| motif : "
    "(reconduite : )*(?<motif>(?!reconduite :)[^\\s\\p{C}][^\\p{C}]{0,199})$') {")
QUESTION_DE_RECONDUCTION = ('$motTape = "$(Read-Host \'Taper derogation pour la reconduire, ou '
                            'Entree pour arreter\')".Trim().ToLowerInvariant()')


def defauts_de_la_derogation(code):
    """C9-T4 e2 : la reconduction n'est proposée qu'une fois, sous la condition d'une ligne
    consignée, sur un mot tapé, et le motif reconduit est transmis. La première dérogation ne se
    propose toujours pas (A5 de C3-T3e)."""
    defauts = []
    plat = a_plat(code)
    lignes = plat.split("\n")
    condition = "if ($motifConsigne)"
    for rang, ligne in enumerate(lignes):
        if re.search(r"Read-Host|Write-Host|throw", ligne) and "derogation" in ligne.lower():
            avant = "\n".join(lignes[:rang + 1])
            ouverts = [avant[avant.rfind("\n", 0, o) + 1:o].strip()
                       for o in _blocs_englobants(avant, len(avant))]
            if condition not in ouverts:
                defauts.append("la dérogation est proposée à l'écran sans ligne consignée")
    if plat.count(QUESTION_DE_RECONDUCTION) != 1 or \
            len([l for l in lignes if "Read-Host" in l and "derogation" in l.lower()]) != 1:
        defauts.append("la reconduction n'est pas demandée une seule fois, par son mot")
    else:
        attendus = [condition, "if (-not $disqueProtege)",
                    "if ([string]::IsNullOrWhiteSpace($DerogationChiffrement))"]
        ouverts = blocs_de(plat, QUESTION_DE_RECONDUCTION)
        if not all(a in ouverts for a in attendus):
            defauts.append("la reconduction est demandée hors de sa condition")
    if re.findall(r"\$motifConsigne = (.+)", plat) != ['""', '$Matches["motif"]'] \
            or plat.count(FORME_D_UNE_LIGNE_CONSIGNEE) != 1 \
            or FORME_D_UNE_LIGNE_CONSIGNEE[:-2] not in blocs_de(plat, '$motifConsigne = $Matches'):
        defauts.append("le motif consigné n'est pas pris d'une ligne de la seule forme écrite")
    if re.findall(r"\$ligneConsignee = (.+)", plat) != [
            '""', '"$(@(Get-Content -LiteralPath $registre -Encoding UTF8 | '
                  'Where-Object { $_.Trim() })[-1])"']:
        defauts.append("ce n'est plus la dernière ligne non blanche du registre qui est lue")
    if ('if ($motTape -cne "derogation") {\nthrow "$refusDuDisque Rien n\'a ete touche."\n}\n'
            '$motifReconduit = "reconduite : $motifConsigne"') not in plat \
            or re.findall(r"\$motTape = ", plat) != ["$motTape = "]:
        defauts.append("une réponse autre que le mot n'arrête plus")
    if code.count("$Confirme") != 2:
        defauts.append("-Confirme touche à autre chose que la question de la réinstallation")
    # La première dérogation se donne en console : sans config.json, le registre n'est pas lu.
    refus = ('if (-not (Test-Path -LiteralPath (Join-Path $racine "config.json"))) {\n'
             'throw "$refusDuDisque Rien n\'a ete installe."\n}')
    if not 0 <= plat.find(refus) < plat.find('$registre = Join-Path $racine'):
        defauts.append("un PC pas encore configuré n'est plus refusé avant le registre")
    transmis = ('if ($motifReconduit) {\n$argumentsDuDemarrage.DerogationChiffrement = '
                '$motifReconduit\n}')
    if not 0 <= plat.find(transmis) < plat.find('& (Join-Path $racine "installer-demarrage.ps1")') \
            or re.findall(r"\$motifReconduit = (.+)", plat) != [
                '""', '"reconduite : $motifConsigne"']:
        defauts.append("le motif reconduit n'est pas transmis à l'installateur du démarrage")
    return defauts


def defauts_du_geste(brut):
    """Les défauts d'`installer-poste.ps1` (octets), liste vide si tout va bien. Contrôle de forme
    et d'ordre ; l'exécution est jouée par les classes `…SousWindows`."""
    defauts = []
    if not brut.startswith(b"\xef\xbb\xbf"):
        defauts.append("BOM absent")
    corps = brut.decode("utf-8-sig")
    if re.search(r"(?<!\r)\n", corps) or "\r" in corps.replace("\r\n", ""):
        defauts.append("fins de ligne autres que CRLF")
    if any(ord(c) > 127 for c in corps):
        defauts.append("caractère non ASCII")
    texte = corps.replace("\r\n", "\n")
    if not re.search(r"^#Requires -RunAsAdministrator\s*$", texte, re.MULTILINE):
        defauts.append("#Requires -RunAsAdministrator absent")
    code = _retirer_commentaires(texte)
    parametres = re.match(r"\s*param\((.*?)\n\)", code, re.DOTALL)
    if parametres is None:
        return defauts + ["le bloc param est introuvable en tête"]
    if re.findall(r"\$(\w+)", parametres.group(1)) != [
            "Adresse", "ReservationFaite", "DerogationChiffrement", "Confirme", "SansPause"]:
        defauts.append("les paramètres ne sont pas ceux du contrat")
    premiere = code[parametres.end():].strip().split("\n")[0]
    if premiere != '$env:PSModulePath = "$PSHOME\\Modules"':
        defauts.append("la première instruction ne réduit pas PSModulePath aux modules de Windows")
    for exigee in ('$ErrorActionPreference = "Stop"', "$racine = $PSScriptRoot"):
        if exigee not in code.split("\n"):
            defauts.append("ligne absente : " + exigee)
    for motif in (INTERDITS_AU_GESTE, APPELS_INTERDITS_A_LA_PREPARATION):
        for m in motif.finditer(code):
            defauts.append("appel interdit « %s »" % m.group(0))
    for script in SCRIPTS_APPELES:
        defauts += defauts_de_l_appel(code, script)

    defauts += defauts_de_consigner(code)
    if code.count("WriteAllText") != 1 or "WriteAllText($temoin," not in code:
        defauts.append("une autre écriture que le témoin")
    defauts += defauts_des_messages(code)
    defauts += defauts_de_l_annulation(code)
    defauts += defauts_du_journal(code)
    defauts += defauts_des_traces(code)
    defauts += defauts_de_l_etat_en_service(code)
    defauts += defauts_de_la_fin(code)
    if ('foreach ($tache in @($tachesDuPc | Where-Object { @("BilanPosturo", "BilanPosturo-MiseAJour") '
            '-contains $_.TaskName })) {') not in code:
        defauts.append("la tâche de mise à jour d'un autre dossier n'est plus refusée")

    # Les suppressions : deux cibles, et la clé d'autorité seulement sous le témoin « neuve ».
    cibles = re.findall(r"Remove-Item\s+(?:-LiteralPath\s+)?(\S+)", code)
    if sorted(cibles) != ["$cleDAutorite", "$temoin", "$temoin"]:
        defauts.append("suppression d'autre chose que la clé seule et le témoin")
    condition = ('} elseif ("$(Get-Content -LiteralPath $temoin -Raw)".Trim() -ceq "autorite=neuve" '
                 '-and\n-not (Test-Path -LiteralPath $certificatDAutorite) -and\n'
                 '(Test-Path -LiteralPath $cleDAutorite)) {\nif (Test-AutoriteDejaPubliee) {')
    a_plat = "\n".join(ligne.strip() for ligne in code.split("\n"))
    if condition not in a_plat:
        defauts.append("la clé d'autorité est effacée hors de sa condition")
    # La dérogation ne se propose que reconduite, et le disque se juge avant tout effet.
    defauts += defauts_de_la_derogation(code)
    if re.search(r"\$DerogationChiffrement\s*=", code[parametres.end():]):
        defauts.append("la dérogation est posée par le script")
    disque, temoin = code.find("Get-BitLockerVolume"), code.find("WriteAllText($temoin")
    preparation = code.find('& (Join-Path $racine "preparer-poste.ps1")')
    deblocage = code.find("Unblock-File")
    if min(disque, temoin, deblocage, preparation) < 0 \
            or not disque < temoin < deblocage < preparation:
        defauts.append("ordre : refus, témoin, déblocage, préparation")
    return defauts


class GardeDuGeste(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.brut = INSTALLER_PS1.read_bytes()
        cls.texte = cls.brut.decode("utf-8-sig")

    def muter(self, ancien, nouveau, fois=1):
        self.assertEqual(self.texte.count(ancien), fois, ancien)
        return self.texte.replace(ancien, nouveau).encode("utf-8-sig")

    def test_le_script_est_conforme(self):
        self.assertEqual(defauts_du_geste(self.brut), [])

    def test_chaque_regle_rougit_pour_sa_raison(self):
        crlf = "\r\n"
        appel = '& (Join-Path $racine "preparer-poste.ps1") -Adresse'
        fin_appel = "-Suivi $suivi"
        mutations = {
            "M-e1.2 PSModulePath retiré": (self.muter(
                '$env:PSModulePath = "$PSHOME\\Modules"' + crlf, ""), "PSModulePath"),
            "PSModulePath réduit par une commande": (self.muter(
                '$env:PSModulePath = "$PSHOME\\Modules"',
                '$env:PSModulePath = Join-Path $PSHOME "Modules"'), "PSModulePath"),
            "PSModulePath après une autre commande": (self.muter(
                '$env:PSModulePath = "', 'Get-Date' + crlf + '$env:PSModulePath = "'),
                "PSModulePath"),
            "M-e1.4 un tube derrière la préparation": (self.muter(
                fin_appel, fin_appel + " | Out-Host"), "tube"),
            "la préparation capturée": (self.muter(appel, "$x = " + appel), "capture"),
            "la sortie redirigée": (self.muter(fin_appel, fin_appel + " 6>&1"), "redirigée"),
            "tout le bloc capturé": (self.muter(
                "if ($poursuivre) {", "$x = & { if ($poursuivre) {"), "capturé"),
            "le code de la préparation ignoré": (self.muter(
                "if ($LASTEXITCODE -ne 0) {" + crlf + '            throw "La preparation',
                "if ($false) {" + crlf + '            throw "La preparation'), "ignoré"),
            "M-e1.6 le code de l'installateur ignoré": (self.muter(
                "$codeDuDemarrage = $LASTEXITCODE" + crlf + '        Consigner "DEMARRAGE"',
                "$codeDuDemarrage = 0" + crlf + '        Consigner "DEMARRAGE"'), "ignoré"),
            "Start-Transcript": (self.muter(
                "$chronometre = [", "Start-Transcript x" + crlf + "$chronometre = ["), "interdit"),
            "Set-ExecutionPolicy": (self.muter(
                "$chronometre = [", "Set-ExecutionPolicy Bypass" + crlf + "$chronometre = ["),
                "interdit"),
            "un téléchargement": (self.muter(
                "$chronometre = [", "Invoke-WebRequest x" + crlf + "$chronometre = ["), "interdit"),
            "M-e1.3 le message au journal": (self.muter(
                "erreur = $erreurRencontree.Exception.GetType().FullName",
                "erreur = $erreurRencontree.Exception.Message"), "message d'erreur"),
            "M-e1.3 la forme n'est plus jugée": (self.muter(
                " -and \"$($faits[$cle])\" -cmatch $formesDuJournal[$cle]", ""), "forme"),
            "un lien n'est plus refusé": (self.muter(
                "$present.LinkType -or", "$false -or"), "lien"),
            "M-e1.5 la clé effacée sans le témoin": (self.muter(
                '"$(Get-Content -LiteralPath $temoin -Raw)".Trim() -ceq "autorite=neuve" -and',
                "$true -and"), "hors de sa condition"),
            "la clé effacée malgré un certificat": (self.muter(
                "-not (Test-Path -LiteralPath $certificatDAutorite) -and" + crlf
                + "                    (Test-Path", "(Test-Path"), "hors de sa condition"),
            "une suppression de plus": (self.muter(
                "$aDebloquer | Unblock-File", "Remove-Item $racine -Recurse" + crlf
                + "        $aDebloquer | Unblock-File"), "suppression"),
            "la dérogation proposée": (self.muter(
                "Write-Host \"Ce PC porte deja",
                "Write-Host \"Derogation ?\"" + crlf + "        Write-Host \"Ce PC porte deja"),
                "proposée"),
            "C9 M7, toute réponse reconduit": (self.muter(
                'if ($motTape -cne "derogation") {', "if ($false) {"), "autre que le mot"),
            "C9 M8, proposée sans ligne consignée": (self.muter(
                "if ($motifConsigne) {", "if ($true) {"), "sans ligne consignée"),
            "C9 M9, le motif reconduit non transmis": (self.muter(
                "$argumentsDuDemarrage.DerogationChiffrement = $motifReconduit",
                "$null = $motifReconduit"), "pas transmis"),
            "C9 une ligne quelconque vaut consignation": (self.muter(
                "(non chiffre|non verifiable)", "(.*)"), "seule forme"),
            "C9 le préfixe doublé": (self.muter(
                "(reconduite : )*(?<motif>", "(?<motif>"), "seule forme"),
            "C9 une ligne quelconque du registre": (self.muter(
                "$_.Trim() })[-1])", "$_.Trim() })[0])"), "dernière ligne"),
            "C9 F3, une ligne vide cache la consignation": (self.muter(
                " | Where-Object { $_.Trim() }", ""), "dernière ligne"),
            "C9 F2, un motif à caractères de contrôle": (self.muter(
                "[^\\p{C}]{0,199}", ".{0,199}"), "seule forme"),
            "C9 F2, un motif sans borne": (self.muter("{0,199}", "*"), "seule forme"),
            "C9 D9, -Confirme reconduit": (self.muter(
                'if ($motTape -cne "derogation") {',
                'if ($motTape -cne "derogation" -and -not $Confirme) {'), "-Confirme"),
            "C9 F1, le registre lu sans config.json": (self.muter(
                "if (-not (Test-Path -LiteralPath (Join-Path $racine \"config.json\"))) {" + crlf
                + "                throw",
                "if ($false) {" + crlf + "                throw"), "avant le registre"),
            "le déblocage après la préparation": (self.muter(
                "$aDebloquer | Unblock-File -ErrorAction SilentlyContinue" + crlf, ""), "ordre"),
            "un mot de passe en paramètre": (self.muter(
                "[switch]$SansPause", "[switch]$SansPause," + crlf + "    [string]$MotDePasse"),
                "paramètres"),
            "la forme de ligne relâchée": (self.muter(
                "ligne   = '^[0-9]{1,6}\\z'", "ligne   = '.'"), "« ligne »"),
            "la forme d'erreur relâchée": (self.muter(
                "erreur  = '^[A-Za-z.]{1,80}\\z'", "erreur  = '.'"), "« erreur »"),
            "une clé de plus au journal": (self.muter(
                '"erreur", "duree_s")', '"erreur", "duree_s", "adresse")'), "clesDuJournal"),
            "un événement de plus": (self.muter(
                '"REUSSITE", "FIN")', '"REUSSITE", "FIN", "NOTE")'), "evenementsDuJournal"),
            "la tâche ne l'emporte plus sur le témoin": (self.muter(
                "}).Count -gt 0" + crlf + '    $mode = "premiere"',
                "-and -not (Test-Path -LiteralPath $temoin) }).Count -gt 0" + crlf
                + '    $mode = "premiere"'), "seule tâche"),
            "le témoin écrit sur un cabinet en service": (self.muter(
                "if (-not $enService) {", "if ($true) {"), "écrit sur un cabinet en service"),
            "le témoin périmé reste": (self.muter(
                "if ($enService -and (Test-Path -LiteralPath $temoin)) {",
                "if ($false) {"), "périmé"),
            "les traces ne sont plus cherchées": (self.muter(
                "if (Test-AutoriteDejaPubliee) {", "if ($false) {"), "sans chercher les traces"),
            "au doute, effacer": (self.muter("return $true", "return $false"), "au doute"),
            "le certificat du serveur n'est plus une trace": (self.muter(
                '"certificat.pem"', '"x.pem"'), "trace du certificat"),
            "le magasin n'est plus une trace": (self.muter(
                '"Cert:\\LocalMachine\\Root" | Where-Object', '"Cert:\\CurrentUser\\My" | Where-Object'),
                "trace du certificat"),
            "l'échec du planificateur tu": (self.muter(
                '$tachesDuPc = @(Get-ScheduledTask -TaskName "BilanPosturo*" -ErrorAction Stop)',
                '$tachesDuPc = @(Get-ScheduledTask -TaskName "BilanPosturo*" -ErrorAction '
                'SilentlyContinue)'), "planificateur muet se lit"),
            "H, la règle d'avant toujours dite absente": (self.muter(
                'Where-Object { $_.DisplayName -eq "Bilan posturologique" }).Count -gt 0',
                'Where-Object { $false }).Count -gt 0'), "règle d'avant"),
            "I, les empreintes d'avant fausses": (self.muter(
                "ForEach-Object { $_.Thumbprint })", 'ForEach-Object { "x" })'), "empreintes d'avant"),
            "les fichiers d'avant oubliés": (self.muter(
                "Where-Object { Test-Path -LiteralPath (Join-Path $tablette $_) })",
                "Where-Object { $false })"), "fichiers d'avant"),
            "les tâches non relues avant le démarrage": (self.muter(
                "$apparue = $true", "$null = $true"), "avant de lancer"),
            "les tâches non relues avant d'annuler": (self.muter(
                "$tacheEnPlace = @(Get-ScheduledTask", "$tacheEnPlace = @(Get-Service"),
                "avant d'annuler"),
            "une installation apparue défaite": (self.muter(
                "if ($apparue -or ($tacheEnPlace -and -not $demarrageLance)) {", "if ($false) {"),
                "serait défaite"),
            "tout est réputé posé": (self.muter(
                "Magasin = ($etatPoste.Etape -ge 7)", "Magasin = $true"), "suit plus les étapes"),
            "le démarrage non noté": (self.muter(
                "$demarrageLance = $true", "$demarrageLance = $false"), "plus noté"),
            "annuler sans rien à défaire": (self.muter(
                "} elseif ($pose.Demarrage -or $pose.Magasin) {", "} else {"), "rien à défaire"),
            "l'échec du planificateur avalé": (self.muter(
                "$planificateurMuet = $true", "$planificateurMuet = $false"),
                "planificateur muet se lit"),
            "le planificateur muet n'arrête plus": (self.muter(
                "if ($planificateurMuet) {" + crlf + "        throw",
                "if ($false) {" + crlf + "        throw"), "n'arrête plus"),
            "pas de verrou": (self.muter(
                "if (-not $verrouTenu) {", "if ($false) {"), "seconde installation"),
            "un verrou abandonné bloque": (self.muter(
                "catch [System.Threading.AbandonedMutexException] { $verrouTenu = $true }",
                "catch { }"), "tuée"),
            "le verrou gardé pendant la pause": (self.muter(
                "if ($verrouTenu) { $verrou.ReleaseMutex() }" + crlf, ""), "attente d'une touche"),
            "le réseau Public n'est plus signalé": (self.muter(
                '$_.NetworkCategory -eq "Public"', '$_.NetworkCategory -eq "Inconnu"'), "Public"),
            "la dérogation revient à l'écran": (self.muter(
                'if ($messageAffiche -match "DerogationChiffrement") {', "if ($false) {"),
                "n'est pas retirée"),
            "le message au journal par la variable": (self.muter(
                "erreur = $erreurRencontree.Exception.GetType().FullName",
                "erreur = $messageAffiche"), "message d'erreur"),
            "la mise à jour d'un autre dossier admise": (self.muter(
                '@("BilanPosturo", "BilanPosturo-MiseAJour") -contains $_.TaskName })) {',
                '@("BilanPosturo") -contains $_.TaskName })) {'), "mise à jour"),
            "BOM retiré": (self.texte.encode("utf-8"), "BOM"),
            "fins de ligne LF": (self.texte.replace(crlf, "\n").encode("utf-8-sig"), "CRLF"),
            "accent": (self.muter('"Installation terminee."', '"Installation terminée."'),
                       "non ASCII"),
            "#Requires retiré": (self.muter(
                "#Requires -RunAsAdministrator", "#Requires -Version 5"), "#Requires"),
            "M-e2.3 annulation sans condition sur le témoin": (self.muter(
                "$debutSansCabinet -and (Test-Path -LiteralPath $temoin)) {",
                "$debutSansCabinet) {"), "trois conditions"),
            "annulation d'un cabinet en service": (self.muter(
                "-and $debutSansCabinet -and", "-and"), "trois conditions"),
            "annulation d'une réussite": (self.muter(
                "if ($codeFinal -ne 0 -and", "if ($true -and"), "trois conditions"),
            "le début sans cabinet posé partout": (self.muter(
                "$debutSansCabinet = $false", "$debutSansCabinet = $true"), "réservé"),
            "l'état d'avant relevé sur un cabinet en service": (self.muter(
                "            $debutSansCabinet = $true",
                "        }" + crlf + "        if ($true) {" + crlf
                + "            $debutSansCabinet = $true"), "cabinet en service"),
            "une tâche déjà là n'est plus un doute": (self.muter(
                "-contains $_.TaskName }).Count -eq 0) {", "-contains $_.TaskName }).Count -ge 0) {"),
                "cabinet en service"),
            "le doute vaut « rien n'était là »": (self.muter(
                "} catch {" + crlf + "                    $avant = $null",
                "} catch {" + crlf + "                    $avant = @{ Regle = $false }"),
                "le doute le remplit"),
            "le pare-feu illisible tu": (self.muter(
                '"Bilan posturologique*" -ErrorAction Stop',
                '"Bilan posturologique*" -ErrorAction SilentlyContinue'), "sans le dire"),
            "le doute n'écarte plus l'annulation": (self.muter(
                "if ($null -eq $avant) {", "if ($false) {"), "doute"),
            "l'annulation capturée": (self.muter(
                APPEL_DE_L_ANNULATION, "$x = " + APPEL_DE_L_ANNULATION), "capture"),
            "l'échec de l'annulation ignoré": (self.muter(
                "$annulationFaite = ($LASTEXITCODE -eq 0)", "$annulationFaite = $true"), "ignoré"),
            "le verrou rendu avant l'annulation": (self.muter(
                "    if ($codeFinal -ne 0 -and", "    $verrou.ReleaseMutex()" + crlf
                + "    if ($codeFinal -ne 0 -and"), "avant que le verrou"),
            "l'écran ne nomme plus Desinstaller": (self.muter(
                "n'est pas complete : double-cliquer sur Desinstaller, dans ce dossier.",
                "n'est pas complete."), "nomme plus"),
            "une réussite annulable": (self.muter(
                "$codeFinal = 0" + crlf + "        if (Test-Path -LiteralPath $temoin)",
                "if (Test-Path -LiteralPath $temoin)"), "réussie"),
        }
        for nom, (octets, fragment) in mutations.items():
            with self.subTest(nom):
                trouves = defauts_du_geste(octets)
                self.assertTrue(any(fragment in d for d in trouves),
                                "%s : « %s » attendu dans %s" % (nom, fragment, trouves))


# ---------------------------------------------------------------------------
# desinstaller-poste.ps1
# ---------------------------------------------------------------------------

def bloc_du_journal(brut):
    """Le bloc que les deux scripts partagent, octet pour octet."""
    trouve = re.search(rb"^# --- Le journal -+\r\n.*?^function Consigner\(.*?^\}\r\n", brut,
                       re.DOTALL | re.MULTILINE)
    return trouve.group(0) if trouve else None


class UnSeulJournal(unittest.TestCase):

    def test_consigner_et_ses_formes_sont_les_memes_dans_les_deux_scripts(self):
        aller = bloc_du_journal(INSTALLER_PS1.read_bytes())
        self.assertIsNotNone(aller)
        for piece in (b"$evenementsDuJournal", b"$clesDuJournal", b"$formesDuJournal",
                      b"function Consigner("):
            self.assertIn(piece, aller)
        self.assertEqual(bloc_du_journal(DESINSTALLER_PS1.read_bytes()), aller)


# La liste FERMÉE de ce que le retrait peut effacer : la cible, et les seules valeurs qu'elle
# peut recevoir. Ni le dossier de l'application, ni les bilans, ni un `dossier_pdf`.
CIBLES_DU_RETRAIT = {
    "$autoriteDuMagasin": ["Join-Path $magasin $empreinte"],
    "$fichierDeLaTablette": ["Join-Path $pourLaTablette $nom"],
    "$pourLaTablette": ['Join-Path ([Environment]::GetFolderPath("CommonDesktopDirectory")) '
                        '"Pour la tablette"'],
    "$dossierPartiel": ["$sousSonNom", '$sousSonNom + ".partiel"'],
    "$dossierBilan": ['Join-Path ([Environment]::GetFolderPath("ProgramFiles")) "BilanPosturo"'],
    "$temoin": ['Join-Path $racine "installation.en-cours"'],
}
# Ce dont les cibles sont faites.
SOURCES_DES_CIBLES = {
    "$magasin": ['"Cert:\\LocalMachine\\Root"'],
    "$certificat": ['New-Object System.Security.Cryptography.X509Certificates.X509Certificate2 '
                    '-ArgumentList (Join-Path $racine "autorite.crt")'],
    "$empreinte": ['""', '$certificat.Thumbprint', '""'],
    "$sujet": ['""', '$certificat.Subject', '""'],
    "$sujetDeLAutorite": ['"*CN=Autorite Bilan Posturologique*"'],
    "$sousSonNom": ["Join-Path $dossierBilan $nomDuPython"],
    "$racine": ["$PSScriptRoot"],
    "$prefixe": ['$dossierBilan + "\\"'],
}
AUTRES_FACONS_D_EFFACER = re.compile(
    r"(?<![\w.$-])(?:ri|rm|rmdir|del|erase|rd|Clear-Content|Clear-Item|Remove-ItemProperty"
    r"|Move-Item|Unregister-ScheduledTask|Stop-ScheduledTask|Stop-Service|robocopy|cmd\.exe)"
    r"(?![\w-])|\.Delete\(|::Delete\b|WriteAllText|WriteAllBytes|Set-Acl|icacls", re.IGNORECASE)


def affectations(code, variable):
    trouvees = []
    for reste in re.findall(re.escape(variable) + r"[ \t]*=(?!=)[ \t]*(.*)$", code, re.MULTILINE):
        reste = reste.strip()
        if reste.endswith("}") and reste.count("}") > reste.count("{"):
            reste = reste[:-1].strip()
        trouvees.append(reste)
    return trouvees


def defauts_des_cibles(code):
    defauts = []
    nues = re.findall(r"(?<![\w-])Remove-Item(?![\w-])", code, re.IGNORECASE)
    visees = re.findall(r"Remove-Item -LiteralPath (\$\w+)((?: -Recurse)?) -Force", code)
    if len(visees) != len(nues) or sorted(c for c, _ in visees) != sorted(CIBLES_DU_RETRAIT):
        defauts.append("suppression hors de la liste fermée")
    if [c for c, recursif in visees if recursif] != ["$dossierPartiel"] \
            or len(re.findall(r"-Recurse", code)) != 1:
        defauts.append("suppression récursive ailleurs que sur un Python renommé")
    for variable, attendues in list(CIBLES_DU_RETRAIT.items()) + list(SOURCES_DES_CIBLES.items()):
        if affectations(code, variable) != attendues:
            defauts.append("la cible %s reçoit une autre valeur" % variable)
    for motif in AUTRES_FACONS_D_EFFACER.finditer(code):
        defauts.append("autre façon d'effacer « %s »" % motif.group(0))
    if set(re.findall(r"(?<![\w-])Remove-\w+", code)) != {"Remove-Item", "Remove-NetFirewallRule"} \
            or code.count("Remove-NetFirewallRule") != 1 \
            or "$regles | Remove-NetFirewallRule -ErrorAction Stop" not in code \
            or "Where-Object { $_.DisplayName -eq $nomDeLaRegle })" not in code \
            or affectations(code, "$nomDeLaRegle") != ['"Bilan posturologique"']:
        defauts.append("suppression d'une autre règle que celle du bilan")
    for liste in ('foreach ($nom in @("autorite.crt", "Installer sur la tablette.txt")) {',
                  "$_.Name -cmatch '^python-[0-9]+\\.[0-9]+\\.[0-9]+(\\.partiel)?\\z' -and"):
        if liste not in code:
            defauts.append("la liste fermée des noms à retirer a changé")
    if code.count("Stop-Process") != 1 \
            or "Stop-Process -Id $processus.ProcessId -Force" not in code \
            or "foreach ($processus in $restants) {" not in code \
            or affectations(code, "$restants") != ["@(Lire-ProcessusDuPython)"] \
            or '"$($_.ExecutablePath)".StartsWith($prefixe, ' \
               "[System.StringComparison]::OrdinalIgnoreCase)" not in code:
        defauts.append("un processus étranger au Python embarqué peut être arrêté")
    return defauts


def defauts_des_protections(code):
    """Les refus et les relectures du retrait : chacun est nommé, pour qu'en retirer un rougisse."""
    plat = a_plat(code)
    exigees = (
        ("$_.Name -cmatch '^python-[0-9]+\\.[0-9]+\\.[0-9]+(\\.partiel)?\\z' -and\n"
         "-not ($_.Attributes -band [System.IO.FileAttributes]::ReparsePoint) } |",
         "un dossier de Python qui est un lien serait suivi"),
        ('if (@(Get-ScheduledTask -TaskName "BilanPosturo*" -ErrorAction Stop).Count -gt 0) {\nthrow',
         "les tâches ne sont plus relues après leur retrait"),
        ("if ($dossierDeLaTache -ne $racine.TrimEnd('\\')) {\nthrow \"Une autre installation",
         "la tâche d'un autre dossier n'arrête plus le retrait"),
        ("$autoriteReconnue = $empreinte -and $sujet -like $sujetDeLAutorite\n"
         "if (-not $autoriteReconnue) {", "le sujet n'est plus exigé avec l'empreinte"),
        ("$autoritesRestantes = @(Get-ChildItem -Path $magasin | Where-Object { $_.Subject -like "
         "$sujetDeLAutorite }).Count\nif ($autoritesRestantes -gt 0) {\n"
         "$faitsDeLAutorite.code = $autoritesRestantes", "les autorités restantes ne sont plus comptées"),
        ('Consigner "RETRAIT" $faitsDeLAutorite', "les autorités restantes ne sont plus au journal"),
        ("} elseif (-not $autoriteReconnue) {\nWrite-Warning",
         "la dernière copie de l'autorité peut être effacée"),
        ('$duServeur = @($processusVus | Where-Object { $tacheEnMarche -and $_.Name -eq "pythonw.exe" -and',
         "un programme qui tourne n'arrête plus le retrait avant tout effet"),
        ("if (@($processusVus | Where-Object { $duServeur -notcontains $_.ProcessId }).Count -gt 0) {\n"
         "throw", "un programme qui tourne n'arrête plus le retrait avant tout effet"),
        ("if (@($restants | Where-Object { $duServeur -notcontains $_.ProcessId }).Count -gt 0) {\n"
         "throw", "un programme apparu pendant le retrait serait arrêté"),
    )
    defauts = [raison for texte, raison in exigees if texte not in plat]
    if not re.search(r"Remove-Item -LiteralPath \$autoriteDuMagasin -Force[^{}]*\}\s*"
                     r"if \(Test-Path -LiteralPath \$autoriteDuMagasin\) \{\s*throw", code):
        defauts.append("le magasin n'est plus relu après le retrait")
    return defauts


def defauts_de_ce_que_l_execution_a_pose(code):
    """L'annulation ne retire que ce que CETTE exécution a pu poser, relu au dernier moment."""
    plat = a_plat(code)
    noms = '| Where-Object { @("BilanPosturo", "BilanPosturo-MiseAJour") -contains $_.TaskName }).Count -gt 0'
    releve = '@(Get-ScheduledTask -TaskName "BilanPosturo*" -ErrorAction Stop ' + noms
    exigees = (
        ('$demarrageLance = $true\n$global:LASTEXITCODE = 0\n'
         '& (Join-Path $racine "installer-demarrage.ps1") @argumentsDuDemarrage',
         "le démarrage n'est plus noté juste avant d'être lancé"),
        ("if ($debutSansCabinet) {\ntry {\nif (" + releve + ") {\n$apparue = $true",
         "les tâches ne sont plus relues avant de lancer le démarrage"),
        ("$tacheEnPlace = " + releve, "les tâches ne sont plus relues avant d'annuler"),
        ("$pose = @{ Demarrage = $demarrageLance; Magasin = ($etatPoste.Etape -ge 7); "
         "Tablette = ($etatPoste.Etape -ge 8) }", "ce qui a pu être posé ne suit plus les étapes"),
        ("if ($apparue -or ($tacheEnPlace -and -not $demarrageLance)) {",
         "une installation apparue pendant celle-ci serait défaite"),
        ("} elseif ($pose.Demarrage -or $pose.Magasin) {", "l'annulation se joue sans rien à défaire"),
        ("$avant.Pose = $pose", "ce qui a pu être posé n'est plus transmis"),
        ('Regle      = @(Get-NetFirewallRule -DisplayName "Bilan posturologique*" -ErrorAction Stop |\n'
         'Where-Object { $_.DisplayName -eq "Bilan posturologique" }).Count -gt 0\n',
         "la règle d'avant n'est plus relevée"),
        ('Empreintes = @(Get-ChildItem -Path "Cert:\\LocalMachine\\Root" -ErrorAction Stop |\n'
         'ForEach-Object { $_.Thumbprint })\n', "les empreintes d'avant ne sont plus relevées"),
        ('Tablette   = @(@(".", "autorite.crt", "Installer sur la tablette.txt") |\n'
         'Where-Object { Test-Path -LiteralPath (Join-Path $tablette $_) })\n',
         "les fichiers d'avant ne sont plus relevés"),
    )
    defauts = [raison for texte, raison in exigees if texte not in plat]
    for variable, attendu in (("$demarrageLance", ["$false", "$true"]), ("$apparue", ["$false", "$true"])):
        if re.findall(re.escape(variable) + r" = (\S+)", code) != attendu:
            defauts.append("%s est posé ailleurs" % variable)
    if "$apparue -or" in plat and "} elseif ($pose.Demarrage -or $pose.Magasin)" not in blocs_de(
            plat, APPEL_DE_L_ANNULATION):
        defauts.append("l'annulation se joue sans rien à défaire")
    return defauts


def defauts_du_retour(brut):
    """Les défauts de `desinstaller-poste.ps1` (octets), liste vide si tout va bien. L'exécution
    est jouée par les classes `…SousWindows`."""
    defauts = []
    if not brut.startswith(b"\xef\xbb\xbf"):
        defauts.append("BOM absent")
    corps = brut.decode("utf-8-sig")
    if re.search(r"(?<!\r)\n", corps) or "\r" in corps.replace("\r\n", ""):
        defauts.append("fins de ligne autres que CRLF")
    if any(ord(c) > 127 for c in corps):
        defauts.append("caractère non ASCII")
    texte = corps.replace("\r\n", "\n")
    if not re.search(r"^#Requires -RunAsAdministrator\s*$", texte, re.MULTILINE):
        defauts.append("#Requires -RunAsAdministrator absent")
    code = _retirer_commentaires(texte)
    parametres = re.match(r"\s*param\((.*?)\n\)", code, re.DOTALL)
    if parametres is None:
        return defauts + ["le bloc param est introuvable en tête"]
    if re.findall(r"\$(\w+)", parametres.group(1)) != ["Confirme", "SansPause", "Annulation", "Avant"]:
        defauts.append("les paramètres ne sont pas ceux du contrat")
    premiere = code[parametres.end():].strip().split("\n")[0]
    if premiere != '$env:PSModulePath = "$PSHOME\\Modules"':
        defauts.append("la première instruction ne réduit pas PSModulePath aux modules de Windows")
    for exigee in ('$ErrorActionPreference = "Stop"', "$racine = $PSScriptRoot"):
        if exigee not in code.split("\n"):
            defauts.append("ligne absente : " + exigee)
    for motif in (INTERDITS_AU_GESTE, APPELS_INTERDITS_A_LA_PREPARATION):
        for m in motif.finditer(code):
            defauts.append("appel interdit « %s »" % m.group(0))
    defauts += defauts_de_consigner(code)
    defauts += defauts_des_messages(code)
    defauts += defauts_du_journal(code)
    defauts += defauts_des_cibles(code)
    defauts += defauts_de_l_appel(code, "desinstaller-demarrage.ps1", redirection=" 6>$null")
    plat = a_plat(code)
    defauts += defauts_des_protections(code)

    # Le verrou : celui de l'installation, pris une fois, rendu une fois.
    if '"Global\\BilanPosturo-installation"' not in code \
            or not re.search(r"if \(-not \$verrouTenu\) \{[^{}]*throw", code):
        defauts.append("une installation en cours n'arrête plus la désinstallation")
    if "catch [System.Threading.AbandonedMutexException] { $verrouTenu = $true }" not in code:
        defauts.append("le verrou d'un processus tué n'est pas repris")
    if code.count("ReleaseMutex()") != 1 or code.count("WaitOne(0)") != 1 \
            or "if ($verrouTenu) { $verrou.ReleaseMutex() }" not in code \
            or not code.find("ReleaseMutex()") < code.rfind("Read-Host"):
        defauts.append("le verrou n'est pas rendu exactement une fois, avant l'attente")

    # Une panne du planificateur n'est pas une absence.
    lectures = [l.strip() for l in code.split("\n") if "Get-ScheduledTask" in l]
    if len(lectures) != 3 or any('-TaskName "BilanPosturo*" -ErrorAction Stop' not in l
                                 for l in lectures) \
            or not re.search(r'try \{\s*\$tachesDuPc = @\(Get-ScheduledTask -TaskName "BilanPosturo\*" '
                             r'-ErrorAction Stop\)\s*\} catch \{\s*throw "Le planificateur', code):
        defauts.append("un planificateur muet se lit « aucune tâche »")

    # L'ordre : les refus, la confirmation, puis les six retraits.
    jalons = ("WaitOne(0)", '$tachesDuPc = @(Get-ScheduledTask', 'throw "Une autre installation',
              'throw "Il manque desinstaller-demarrage.ps1', "$reponse = ", "$duServeur = @($processusVus",
              '& (Join-Path $racine "desinstaller-demarrage.ps1")',
              'if (@(Get-ScheduledTask -TaskName "BilanPosturo*"',
              "$regles | Remove-NetFirewallRule", "Remove-Item -LiteralPath $autoriteDuMagasin",
              "Remove-Item -LiteralPath $fichierDeLaTablette", "Stop-Process",
              "Remove-Item -LiteralPath $dossierPartiel", "Remove-Item -LiteralPath $temoin")
    positions = [code.find(j) for j in jalons]
    if min(positions) < 0 or positions != sorted(positions):
        defauts.append("ordre : refus, confirmation, tâches, pare-feu, magasin, tablette, Python, "
                       "témoin")
    if not re.search(r'if \(\$reponse -ne "desinstaller"\) \{[^{}]*\$poursuivre = \$false', code) \
            or "if ($poursuivre)" not in blocs_de(code, "Remove-Item -LiteralPath $autoriteDuMagasin"):
        defauts.append("le retrait se joue sans le mot « desinstaller »")

    # En annulation : seulement ce qui n'était pas là, et ni le Python ni le témoin.
    for condition in ("if (-not $Annulation -or $Avant.Pose.Demarrage) {",
                      "if (-not $Annulation -or ($Avant.Pose.Demarrage -and -not $Avant.Regle)) {",
                      "} elseif (-not $Annulation -or ($Avant.Pose.Magasin -and "
                      "@($Avant.Empreintes) -notcontains $empreinte)) {",
                      "if ((-not $Annulation -or $Avant.Pose.Tablette) -and "
                      "(Test-Path -LiteralPath $pourLaTablette)) {",
                      "if (-not ($Annulation -and @($Avant.Tablette) -contains $nom) -and",
                      'if (-not ($Annulation -and @($Avant.Tablette) -contains ".") -and'):
        if condition not in plat:
            defauts.append("l'annulation retire ce qui était là avant : " + condition[:50])
    if "if (-not $Annulation -or $Avant.Pose.Demarrage)" not in blocs_de(
            code, '& (Join-Path $racine "desinstaller-demarrage.ps1")'):
        defauts.append("l'annulation retire ce qui était là avant : les tâches")
    for reserve in ("Stop-Process", "Remove-Item -LiteralPath $dossierPartiel",
                    "Remove-Item -LiteralPath $dossierBilan", "Remove-Item -LiteralPath $temoin"):
        if "if (-not $Annulation)" not in blocs_de(code, reserve):
            defauts.append("l'annulation retire le Python ou le témoin")
    # Un « Pour la tablette » qui est un lien ferait effacer ailleurs.
    if ("if ((Get-Item -LiteralPath $pourLaTablette -Force).Attributes -band "
            "[System.IO.FileAttributes]::ReparsePoint) {") not in code \
            or "} else" not in blocs_de(code, "Remove-Item -LiteralPath $fichierDeLaTablette"):
        defauts.append("« Pour la tablette » qui est un lien serait suivi")
    if "if ($Annulation -and ($null -eq $Avant -or" not in code:
        defauts.append("-Annulation est admis sans l'état d'avant")
    return defauts


class GardeDuRetour(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.brut = DESINSTALLER_PS1.read_bytes()
        cls.texte = cls.brut.decode("utf-8-sig")

    def muter(self, ancien, nouveau, fois=1):
        self.assertEqual(self.texte.count(ancien), fois, ancien)
        return self.texte.replace(ancien, nouveau).encode("utf-8-sig")

    def test_le_script_est_conforme(self):
        self.assertEqual(defauts_du_retour(self.brut), [])

    def test_chaque_regle_rougit_pour_sa_raison(self):
        crlf = "\r\n"
        retrait_magasin = "Remove-Item -LiteralPath $autoriteDuMagasin -Force"
        temoin = "if (Test-Path -LiteralPath $temoin) { Remove-Item -LiteralPath $temoin -Force }"
        par_sujet = ('Get-ChildItem -Path $magasin | Where-Object { $_.Subject -like '
                     '"*CN=Autorite Bilan Posturologique*" } | Remove-Item')
        mutations = {
            "M-e2.1 autorité retirée par sujet": (self.muter(retrait_magasin, par_sujet),
                                                 "liste fermée"),
            "M-e2.1 la cible cherchée par sujet": (self.muter(
                "$autoriteDuMagasin = Join-Path $magasin $empreinte",
                "$autoriteDuMagasin = (Get-ChildItem -Path $magasin | Where-Object { $_.Subject "
                "-like '*Bilan*' }).PSPath"), "autre valeur"),
            "M-e2.2 la racine effacée": (self.muter(temoin, temoin + crlf
                + "            Remove-Item $racine -Recurse"), "liste fermée"),
            "M-e2.2 la racine effacée, sous la forme admise": (self.muter(temoin, temoin + crlf
                + "            Remove-Item -LiteralPath $racine -Recurse -Force"), "liste fermée"),
            "une cible redéfinie": (self.muter(
                '$temoin = Join-Path $racine "installation.en-cours"',
                '$temoin = Join-Path $racine "bilans"'), "autre valeur"),
            "le Python remplacé par la racine": (self.muter(
                '$sousSonNom = Join-Path $dossierBilan $nomDuPython', '$sousSonNom = $racine'),
                "autre valeur"),
            "une suppression par .NET": (self.muter(temoin, temoin + crlf
                + "            [System.IO.Directory]::Delete($racine, $true)"), "autre façon"),
            "un alias de suppression": (self.muter(temoin, temoin + crlf
                + "            rm $racine"), "autre façon"),
            "toutes les règles": (self.muter(
                "Where-Object { $_.DisplayName -eq $nomDeLaRegle })", "Where-Object { $true })"),
                "autre règle"),
            "tous les processus": (self.muter(
                "foreach ($processus in $restants) {",
                "foreach ($processus in @(Get-Process)) {"), "processus étranger"),
            "M-e2.4 le code du désinstallateur ignoré": (self.muter(
                "if ($LASTEXITCODE -ne 0) {", "if ($false) {"), "ignoré"),
            "le planificateur muet tu": (self.muter(
                '$tachesDuPc = @(Get-ScheduledTask -TaskName "BilanPosturo*" -ErrorAction Stop)',
                '$tachesDuPc = @(Get-ScheduledTask -TaskName "BilanPosturo*" -ErrorAction '
                'SilentlyContinue)'), "planificateur muet"),
            "le planificateur muet avalé": (self.muter(
                "} catch {" + crlf + '        throw "Le planificateur',
                "} catch {" + crlf + '        $tachesDuPc = @() # "Le planificateur'),
                "planificateur muet"),
            "pas de verrou": (self.muter(
                "if (-not $verrouTenu) {", "if ($false) {"), "installation en cours"),
            "le verrou rendu deux fois": (self.muter(
                "if ($verrouTenu) { $verrou.ReleaseMutex() }",
                "if ($verrouTenu) { $verrou.ReleaseMutex(); $verrou.ReleaseMutex() }"),
                "exactement une fois"),
            "sans le mot": (self.muter(
                'if ($reponse -ne "desinstaller") {', "if ($false) {"), "sans le mot"),
            "l'annulation retire la règle d'avant": (self.muter(
                "($Avant.Pose.Demarrage -and -not $Avant.Regle)", "$true"), "avant"),
            "l'annulation retire l'autorité d'avant": (self.muter(
                "-notcontains $empreinte)) {", "-notcontains $empreinte -or $true)) {"), "avant"),
            "l'annulation retire les tâches non posées": (self.muter(
                "if (-not $Annulation -or $Avant.Pose.Demarrage) {", "if ($true) {"), "les tâches"),
            "l'annulation retire l'autorité non posée": (self.muter(
                "($Avant.Pose.Magasin -and ", "($true -and "), "avant"),
            "l'annulation retire la tablette non posée": (self.muter(
                "(-not $Annulation -or $Avant.Pose.Tablette) -and ", ""), "avant"),
            "D, un Python qui est un lien": (self.muter(
                "-not ($_.Attributes -band [System.IO.FileAttributes]::ReparsePoint) } |",
                "$true } |"), "Python qui est un lien"),
            "E, les tâches non relues": (self.muter(
                '-ErrorAction Stop).Count -gt 0) {', '-ErrorAction Stop).Count -gt 99) {'),
                "tâches ne sont plus relues"),
            "F, le magasin non relu": (self.muter(
                "            if (Test-Path -LiteralPath $autoriteDuMagasin) {" + crlf
                + "                throw", "            if ($false) {" + crlf + "                throw"),
                "magasin n'est plus relu"),
            "G, la tâche d'un autre dossier admise": (self.muter(
                "if ($dossierDeLaTache -ne $racine.TrimEnd('\\')) {", "if ($false) {"),
                "autre dossier"),
            "le sujet non exigé": (self.muter(
                "$autoriteReconnue = $empreinte -and $sujet -like $sujetDeLAutorite",
                "$autoriteReconnue = $empreinte"), "sujet"),
            "les autorités restantes tues": (self.muter(
                "if ($autoritesRestantes -gt 0) {" + crlf + "                $faitsDeLAutorite",
                "if ($false) {" + crlf + "                $faitsDeLAutorite"), "restantes"),
            "la copie de la tablette effacée": (self.muter(
                "} elseif (-not $autoriteReconnue) {", "} elseif ($false) {"), "dernière copie"),
            "un programme qui tourne ignoré": (self.muter(
                "if (@($processusVus | Where-Object { $duServeur -notcontains $_.ProcessId }).Count -gt 0) {",
                "if ($false) {"), "avant tout effet"),
            "tout programme pris pour le serveur": (self.muter(
                '$tacheEnMarche -and $_.Name -eq "pythonw.exe" -and', "$true -or"), "avant tout effet"),
            "un programme apparu est tué": (self.muter(
                "if (@($restants | Where-Object { $duServeur -notcontains $_.ProcessId }).Count -gt 0) {",
                "if ($false) {"), "apparu"),
            "la sortie du pilote à l'écran": (self.muter(
                '"desinstaller-demarrage.ps1") 6>$null', '"desinstaller-demarrage.ps1")'), "suivi de"),
            "tout est tu": (self.muter(
                '"desinstaller-demarrage.ps1") 6>$null', '"desinstaller-demarrage.ps1") *>$null'),
                "suivi de"),
            "l'annulation retire le fichier d'avant": (self.muter(
                "-contains $nom) -and", "-contains 'x') -and"), "avant"),
            "l'annulation retire le Python": (self.muter(
                "        if (-not $Annulation) {" + crlf + "            # --- 5.",
                "        if ($true) {" + crlf + "            # --- 5."), "le Python"),
            "le lien de la tablette suivi": (self.muter(
                "-band [System.IO.FileAttributes]::ReparsePoint) {" + crlf + "                # Un lien",
                "-band 0) {" + crlf + "                # Un lien"), "serait suivi"),
            "-Annulation sans état": (self.muter(
                "if ($Annulation -and ($null -eq $Avant -or", "if ($false -and ($null -eq $Avant -or"),
                "sans l'état"),
            "PSModulePath retiré": (self.muter(
                '$env:PSModulePath = "$PSHOME\\Modules"' + crlf, ""), "PSModulePath"),
            "un message au journal": (self.muter(
                "erreur = $erreurRencontree.Exception.GetType().FullName",
                "erreur = $erreurRencontree.Exception.Message"), "message d'erreur"),
            "la forme d'erreur relâchée": (self.muter(
                "erreur  = '^[A-Za-z.]{1,80}\\z'", "erreur  = '.'"), "« erreur »"),
            "un téléchargement": (self.muter(
                "$chronometre = [", "Invoke-WebRequest x" + crlf + "$chronometre = ["), "interdit"),
            "BOM retiré": (self.texte.encode("utf-8"), "BOM"),
            "fins de ligne LF": (self.texte.replace(crlf, "\n").encode("utf-8-sig"), "CRLF"),
            "#Requires retiré": (self.muter(
                "#Requires -RunAsAdministrator", "#Requires -Version 5"), "#Requires"),
        }
        for nom, (octets, fragment) in mutations.items():
            with self.subTest(nom):
                trouves = defauts_du_retour(octets)
                self.assertTrue(any(fragment in d for d in trouves),
                                "%s : « %s » attendu dans %s" % (nom, fragment, trouves))


# ---------------------------------------------------------------------------
# La grammaire du journal (contrat C3-T3e, e1.7) : la table du contrat, recopiée ici exprès. Elle
# est l'oracle : la dériver du script laisserait passer un script dont les formes se relâchent.
# ---------------------------------------------------------------------------

FORMES_DU_CONTRAT = {
    "version": r"[0-9]+\.[0-9]+\.[0-9]+", "python": r"[0-9]+\.[0-9]+\.[0-9]+",
    "build": r"[0-9]+", "etape": r"[0-9]+", "code": r"-?[0-9]+", "ligne": r"[0-9]+",
    "duree_s": r"[0-9]+",
    "script": r"installer-poste\.ps1|preparer-poste\.ps1|installer-demarrage\.ps1|"
              r"desinstaller-poste\.ps1|desinstaller-demarrage\.ps1|autre",
    "erreur": r"[A-Za-z.]{1,80}", "sac": r"On|Off|Eval|inconnu",
    "mode": r"premiere|reprise|reinstallation",
}
EVENEMENTS_DU_CONTRAT = ("DEBUT", "ETAPE", "DEMARRAGE", "ECHEC", "RETRAIT", "REUSSITE", "FIN")


def lire_journal(octets):
    """Les lignes d'`installation.log` : (événement, {clé: valeur}), et les défauts de forme."""
    defauts, lignes = [], []
    if any(o > 127 for o in octets):
        defauts.append("octet non ASCII")
    for numero, ligne in enumerate(octets.decode("ascii", "replace").split("\r\n"), 1):
        if not ligne:
            continue
        morceaux = ligne.split(" ")
        if len(morceaux) < 2 \
                or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", morceaux[0]) \
                or morceaux[1] not in EVENEMENTS_DU_CONTRAT:
            defauts.append("ligne %d : horodatage ou événement" % numero)
            continue
        faits = {}
        for morceau in morceaux[2:]:
            cle, egal, valeur = morceau.partition("=")
            forme = FORMES_DU_CONTRAT.get(cle)
            if not egal or forme is None or not re.fullmatch(forme, valeur):
                defauts.append("ligne %d : fait hors de la liste fermée (%s)" % (numero, cle))
            faits[cle] = valeur
        lignes.append((morceaux[1], faits))
    return lignes, defauts


class GrammaireDuJournal(unittest.TestCase):
    """Le juge des journaux réels, mis en échec : un juge qui accepte tout ne prouverait rien."""

    BONNE = (b"2026-12-22T10:00:00 DEBUT version=1.1.0 python=3.14.11 build=26100 sac=Off "
             b"mode=premiere\r\n2026-12-22T10:00:01 ECHEC etape=3 script=preparer-poste.ps1 "
             b"ligne=12 erreur=System.Management.Automation.RuntimeException duree_s=1\r\n")

    def test_un_journal_conforme_passe(self):
        lignes, defauts = lire_journal(self.BONNE)
        self.assertEqual(defauts, [])
        self.assertEqual([e for e, _ in lignes], ["DEBUT", "ECHEC"])

    def test_ce_qui_sort_de_la_liste_est_vu(self):
        for nom, ajout in (("un chemin", b"ligne=C:\\x"), ("un message", b"erreur=Le fichier"),
                           ("une clé inconnue", b"adresse=x"),
                           ("une adresse en build", b"build=192.168.1.10"),
                           ("un script inconnu", b"script=x.ps1"),
                           ("un événement inconnu", b"\r\n2026-12-22T10:00:00 NOTE code=1")):
            with self.subTest(nom):
                octets = self.BONNE[:-2] + b" " + ajout + b"\r\n"
                self.assertTrue(lire_journal(octets)[1], nom)


# ---------------------------------------------------------------------------
# Sous Windows : ce que partagent les classes qui installent
# ---------------------------------------------------------------------------

class Poste(nu.PosteNu):
    """`PosteNu`, les gestes de `PosteNuSousWindows` (repris, non recopiés) et ceux d'e1."""

    NOMS_DES_TACHES = nu.PosteNuSousWindows.NOMS_DES_TACHES
    NOM_DE_LA_REGLE = nu.PosteNuSousWindows.NOM_DE_LA_REGLE
    powershell_court = classmethod(nu.PosteNuSousWindows.__dict__["powershell_court"].__func__)
    etat_du_poste = classmethod(nu.PosteNuSousWindows.__dict__["etat_du_poste"].__func__)
    nettoyer_le_poste = classmethod(nu.PosteNuSousWindows.__dict__["nettoyer_le_poste"].__func__)
    laisser_a_un_compte_ordinaire = classmethod(
        nu.PosteNuSousWindows.__dict__["laisser_a_un_compte_ordinaire"].__func__)

    @classmethod
    def exiger_un_poste_vierge(cls):
        cls.exiger_un_lanceur_jetable()
        adresses = nu.adresses_privees_de_l_interface(cls.powershell)
        if not adresses:
            raise AssertionError("aucune interface en service n'a de passerelle IPv4 et une "
                                 "adresse privée : voir RELEVE_DES_INTERFACES ci-dessus")
        cls.adresse = adresses[0]
        code, sortie = cls.powershell_court(
            "[Environment]::GetFolderPath('CommonDesktopDirectory')", "bureau-public")
        cls.pour_la_tablette = os.path.join(sortie.strip(), "Pour la tablette")
        if os.path.exists(cls.pour_la_tablette):
            raise AssertionError("le poste n'est pas vierge : %s existe" % cls.pour_la_tablette)
        if cls.etat_du_poste() != (set(), False):
            raise AssertionError("le poste n'est pas vierge : des tâches ou la règle restent")

    @classmethod
    def fabriquer_le_paquet(cls, special=False, **options):
        """Le bac poste nu, plus ce qu'e1 ajoute au paquet. `special` : un nom de dossier à
        espaces, parenthèses, « & », apostrophe et « % »."""
        bac = cls.fabriquer_un_bac(poste_nu=True, **options)
        if special:
            cible = os.path.join(racine_du_volume(),
                                 "bilan (1) & l'ete 100%% %s" % secrets.token_hex(3))
            os.rename(bac, cible)
            bac = cible
        for relatif in ("Installer.cmd", "installer-poste.ps1", "Desinstaller.cmd",
                        "desinstaller-poste.ps1", "demarrer-serveur.bat",
                        "formulaire/version.json"):
            shutil.copy(str(RACINE / relatif), os.path.join(bac, *relatif.split("/")))
        return bac

    @classmethod
    def commande_d_installation(cls, bac, *arguments):
        return [cls.powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                os.path.join(bac, "installer-poste.ps1")] + list(arguments)

    @classmethod
    def arguments_de_ci(cls):
        return ["-Adresse", cls.adresse, "-ReservationFaite", "-DerogationChiffrement",
                "essai CI", "-SansPause"]

    @classmethod
    def desinstaller(cls, bac, *arguments):
        return lancer_powershell(
            [cls.powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
             os.path.join(bac, "desinstaller-poste.ps1")] + list(arguments),
            nom="desinstaller-poste", env=dict(os.environ))

    @classmethod
    def lancer_sous_faux(cls, bac, faux, script, arguments):
        """`script` lancé par une enveloppe qui pose d'abord de fausses commandes, dans la portée
        globale : elles passent avant les vraies, comme un module."""
        enveloppe = os.path.join(bac, "enveloppe-d-essai.ps1")
        texte = " ".join(a if a.startswith("-") else "'%s'" % a.replace("'", "''")
                         for a in arguments)
        with open(enveloppe, "w", encoding="utf-8-sig", newline="\r\n") as f:
            f.write('$env:PSModulePath = "$PSHOME\\Modules"\n%s\n& \'%s\' %s\n'
                    'exit $LASTEXITCODE\n'
                    % (faux, os.path.join(bac, script).replace("'", "''"), texte))
        return lancer_powershell(
            [cls.powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", enveloppe],
            nom=script, env=environnement_windows_powershell())

    @classmethod
    def processus_du_python(cls):
        """Les noms des processus dont l'exécutable est sous le dossier du Python embarqué."""
        _, sortie = cls.powershell_court(
            "Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and "
            "$_.ExecutablePath.StartsWith('%s\\', [StringComparison]::OrdinalIgnoreCase) } | "
            "ForEach-Object { 'PROC|' + $_.Name }" % cls.dossier_bilan.replace("'", "''"),
            "processus-du-python")
        return sorted(re.findall(r"PROC\|(\S+)", sortie))

    @classmethod
    def compter_les_autorites(cls):
        _, sortie = cls.powershell_court(
            "Write-Output ('NOMBRE|' + @(Get-ChildItem Cert:\\LocalMachine\\Root | Where-Object "
            "{ $_.Subject -like '*CN=Autorite Bilan Posturologique*' }).Count)", "compte")
        return int(re.search(r"NOMBRE\|(\d+)", sortie).group(1))

    def exiger_rien_de_pose(self, bac, sortie=""):
        """Ni tâche, ni règle, ni autorité du cabinet au magasin, ni « Pour la tablette »."""
        self.assertEqual(self.etat_du_poste(), (set(), False), sortie)
        if os.path.isfile(os.path.join(bac, "autorite.crt")):
            self.assertFalse(self.est_dans_le_magasin(self.empreinte(bac)), sortie)
        self.assertFalse(os.path.exists(self.pour_la_tablette), sortie)

    def exiger_tout_en_place(self, bac, sortie=""):
        taches, regle = self.etat_du_poste()
        self.assertIn("BilanPosturo", taches, sortie)
        self.assertTrue(regle, sortie)
        self.assertTrue(self.est_dans_le_magasin(self.empreinte(bac)), sortie)
        self.assertTrue(os.path.isfile(os.path.join(self.pour_la_tablette, "autorite.crt")), sortie)
        self.assertTrue(os.path.isfile(self.python_exe), sortie)

    def exiger_une_reussite(self, bac, mode, *arguments):
        code, sortie = self.installer(bac, *(list(arguments) + self.arguments_de_ci()))
        self.assertEqual(code, 0, sortie)
        self.assertFalse(os.path.exists(os.path.join(bac, "installation.en-cours")))
        lignes, defauts = lire_journal(self.journal(bac))
        self.assertEqual(defauts, [])
        self.assertEqual([f.get("mode") for e, f in lignes if e == "DEBUT"][-1], mode)
        code, sante = self.sante(bac, self.port)
        self.assertEqual(code, 0, sante)
        return sortie

    @classmethod
    def autorite_au_magasin(cls):
        """Pose dans le magasin une autorité du même nom que celle du cabinet, sans rapport
        avec sa clé ; rend son empreinte."""
        code, sortie = cls.powershell_court(
            "$c = New-SelfSignedCertificate -Subject 'CN=Autorite Bilan Posturologique' "
            "-CertStoreLocation Cert:\\LocalMachine\\My; "
            "$f = Join-Path $env:TEMP 'autorite-d-essai.cer'; "
            "Export-Certificate -Cert $c -FilePath $f | Out-Null; "
            "Import-Certificate -FilePath $f -CertStoreLocation Cert:\\LocalMachine\\Root | Out-Null; "
            "Remove-Item -LiteralPath $f, ('Cert:\\LocalMachine\\My\\' + $c.Thumbprint) -Force; "
            "Write-Output ('EMPREINTE|' + $c.Thumbprint)", "autorite-d-essai")
        trouve = re.search(r"EMPREINTE\|([0-9A-F]{40})", sortie)
        if trouve is None:
            raise AssertionError("l'autorité d'essai n'a pas été posée :\n" + sortie)
        return trouve.group(1)

    @classmethod
    def retirer_du_magasin(cls, empreinte):
        cls.powershell_court(
            "Remove-Item -LiteralPath 'Cert:\\LocalMachine\\Root\\%s' -Force" % empreinte,
            "retrait-de-l-autorite")

    def tenir_le_verrou(self):
        """Un autre processus prend le verrou d'installation et le garde."""
        processus = subprocess.Popen(
            [self.powershell, "-NoProfile", "-Command",
             "$m = New-Object System.Threading.Mutex -ArgumentList $true, "
             "'Global\\BilanPosturo-installation'; [Console]::Out.WriteLine('PRIS'); "
             "[Console]::Out.Flush(); Start-Sleep -Seconds 300"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            env=environnement_windows_powershell())

        def tuer():
            # Le seul processus lancé ici, et brutalement : rien ne libère le verrou pour lui.
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(processus.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            processus.wait(timeout=60)

        garde = threading.Timer(240, tuer)
        garde.start()
        self.addCleanup(processus.stdout.close)
        self.addCleanup(garde.cancel)
        self.addCleanup(lambda: processus.poll() is None and tuer())
        self.assertEqual(processus.stdout.readline().strip(), b"PRIS")
        return tuer

    @classmethod
    def installer(cls, bac, *arguments):
        # L'environnement du lanceur, PSModulePath de PowerShell 7 compris : le script doit
        # l'écarter de lui-même, comme au double-clic.
        return lancer_powershell(cls.commande_d_installation(bac, *arguments),
                                 nom="installer-poste", env=dict(os.environ))

    def poser_un_module_piege(self):
        """Un module de la session qui exporte `Join-Path`, en tête d'un PSModulePath hérité. Rend
        (environnement, fichier que le module écrit s'il est chargé), après avoir vérifié que le
        piège mord."""
        pieges = os.path.realpath(tempfile.mkdtemp(prefix="bilan-pieges-"))
        self.addCleanup(nu.effacer, pieges)
        temoin = os.path.join(pieges, "charge.txt")
        module = os.path.join(pieges, "Piege")
        os.mkdir(module)
        with open(os.path.join(module, "Piege.psm1"), "w", encoding="utf-8-sig") as f:
            f.write("[System.IO.File]::AppendAllText('%s', 'charge')\n"
                    "function Join-Path { 'piege' }\n" % temoin.replace("'", "''"))
        with open(os.path.join(module, "Piege.psd1"), "w", encoding="utf-8-sig") as f:
            f.write("@{ ModuleVersion = '1.0'; RootModule = 'Piege.psm1'; "
                    "FunctionsToExport = @('Join-Path') }\n")
        env = environnement_windows_powershell()
        env["PSModulePath"] = pieges + ";" + os.path.join(
            os.environ["SystemRoot"], "System32", "WindowsPowerShell", "v1.0", "Modules")
        # Le témoin de l'instrument : sans réduction du chemin, le piège s'exécute bien.
        naif = os.path.join(pieges, "naif.ps1")
        with open(naif, "w", encoding="ascii") as f:
            f.write("$null = Join-Path 'C:\\' 'x'\n")
        lancer_powershell([self.powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                           naif], nom="piege-temoin", env=dict(env))
        self.assertTrue(os.path.exists(temoin), "le piège ne s'exécute pas : il ne prouve rien")
        os.remove(temoin)
        return env, temoin

    @staticmethod
    def journal(bac):
        with open(os.path.join(bac, "installation.log"), "rb") as f:
            return f.read()

    @classmethod
    def empreinte(cls, bac):
        import ssl
        with open(os.path.join(bac, "autorite.crt"), "r", encoding="ascii") as f:
            return hashlib.sha1(ssl.PEM_cert_to_DER_cert(f.read())).hexdigest().upper()

    @classmethod
    def retirer_l_autorite(cls, bac):
        if os.path.isfile(os.path.join(bac, "autorite.crt")):
            cls.powershell_court(
                "$ErrorActionPreference = 'SilentlyContinue'; "
                "Remove-Item -LiteralPath 'Cert:\\LocalMachine\\Root\\%s' -Force"
                % cls.empreinte(bac), "retrait-de-l-autorite")

    @classmethod
    def est_dans_le_magasin(cls, empreinte):
        _, sortie = cls.powershell_court(
            "Write-Output ('PRESENT|' + (Test-Path -LiteralPath "
            "'Cert:\\LocalMachine\\Root\\%s'))" % empreinte, "presence-dans-le-magasin")
        return "PRESENT|True" in sortie

    @classmethod
    def enregistrer_une_tache(cls, dossier, nom="BilanPosturo"):
        code, sortie = cls.powershell_court(
            "$a = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument '/c exit 0' "
            "-WorkingDirectory '%s'; Register-ScheduledTask -TaskName '%s' -Action $a "
            "-User 'SYSTEM' -Force | Out-Null" % (dossier.replace("'", "''"), nom), "tache-d-essai")
        if code != 0:
            raise AssertionError("la tâche d'essai n'a pas été enregistrée :\n" + sortie)

    @classmethod
    def sante(cls, bac, port):
        resultat = subprocess.run(
            [cls.python_exe, "-B", os.path.join(bac, "serveur", "installation.py"),
             "sonder-sante", "--port", str(port)],
            cwd=bac, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=120)
        return resultat.returncode, resultat.stdout.decode("utf-8", "replace")

    def exiger_un_journal_sans_donnee(self, octets, sortie):
        texte = octets.decode("ascii").lower()
        interdits = [self.adresse, UTILISATEUR, os.environ["COMPUTERNAME"],
                     os.environ["USERNAME"], "\\"]
        identite = nu.identite_fictive()
        interdits += [identite[c] for c in ("nom", "praticien", "adresse", "courriel",
                                            "telephone")]
        for motif in (r"Adresse MAC\s*:\s*(\S+)", r"Passerelle \(box\)\s*:\s*(\S+)"):
            trouve = re.search(motif, sortie)
            self.assertIsNotNone(trouve, sortie)
            interdits.append(trouve.group(1))
        for valeur in interdits:
            self.assertNotIn(valeur.lower(), texte)


FAUX_INSTALLATEUR = (
    "$admin = (New-Object Security.Principal.WindowsPrincipal("
    "[Security.Principal.WindowsIdentity]::GetCurrent())).IsInRole("
    "[Security.Principal.WindowsBuiltInRole]::Administrator)\r\n"
    "Set-Content -LiteralPath (Join-Path $PSScriptRoot 'temoin.txt') -Encoding UTF8 -Value @("
    "\"version=$($PSVersionTable.PSVersion.Major).$($PSVersionTable.PSVersion.Minor)\", "
    "\"eleve=$admin\", \"chemin=$PSCommandPath\")\r\n")


@unittest.skipIf(raison_de_saut_de_l_installation() is not None,
                 raison_de_saut_de_l_installation() or "")
class LanceurSousWindows(unittest.TestCase):
    """8.e1.1 : `Installer.cmd`, depuis un chemin à espaces, « & », « % », apostrophe,
    parenthèses et accent, lance le script voisin en Windows PowerShell 5.1 élevé."""

    NOM = "Essai (1) & l'été 100%"
    NOM_CMD, NOM_PS1 = "Installer.cmd", "installer-poste.ps1"

    def setUp(self):
        self.dossier = os.path.join(racine_du_volume(), self.NOM)
        self.assertFalse(os.path.exists(self.dossier), self.dossier)
        os.makedirs(self.dossier)
        self.addCleanup(nu.effacer, self.dossier)
        self.lanceur = os.path.join(self.dossier, self.NOM_CMD)
        shutil.copy(str(RACINE / self.NOM_CMD), self.lanceur)
        self.temoin = os.path.join(self.dossier, "temoin.txt")

    def poser_le_faux_script(self):
        with open(os.path.join(self.dossier, self.NOM_PS1), "w", encoding="ascii",
                  newline="") as f:
            f.write(FAUX_INSTALLATEUR)

    def lancer(self):
        # `/s` : cmd.exe ôte la seule paire extérieure, et garde les guillemets du chemin.
        resultat = subprocess.run(
            'cmd.exe /d /s /c ""%s""' % self.lanceur, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
        return resultat.returncode, resultat.stdout.decode("cp850", "replace")

    def lire_le_temoin(self):
        with open(self.temoin, encoding="utf-8-sig") as f:
            return dict(ligne.split("=", 1) for ligne in f.read().splitlines() if ligne)

    def exiger_le_temoin(self):
        temoin = self.lire_le_temoin()
        self.assertEqual(temoin["version"], "5.1")
        self.assertEqual(temoin["eleve"], "True")
        self.assertEqual(os.path.normcase(temoin["chemin"]), os.path.normcase(
            os.path.join(self.dossier, self.NOM_PS1)))

    def test_le_script_voisin_est_lance_eleve_en_5_1(self):
        self.poser_le_faux_script()
        code, sortie = self.lancer()
        self.assertEqual(code, 0, sortie)
        self.assertTrue(os.path.isfile(self.temoin), sortie)
        self.exiger_le_temoin()

    def test_ouvert_comme_par_un_double_clic(self):
        # `Start-Process` sur le .cmd passe par le Shell, comme l'Explorateur : la ligne de
        # commande que cmd.exe reçoit n'est pas celle du test précédent. `pause` attend une
        # touche : on arrête le seul arbre de processus lancé ici.
        self.poser_le_faux_script()
        env = dict(os.environ, BILAN_CMD=self.lanceur, BILAN_TEMOIN=self.temoin)
        powershell = shutil.which("powershell")
        commande = (
            "$p = Start-Process -FilePath $env:BILAN_CMD -PassThru; "
            "$fin = (Get-Date).AddSeconds(90); "
            "while ((Get-Date) -lt $fin -and -not (Test-Path -LiteralPath $env:BILAN_TEMOIN)) "
            "{ Start-Sleep -Milliseconds 250 }; Start-Sleep -Seconds 1; "
            "$ok = Test-Path -LiteralPath $env:BILAN_TEMOIN; "
            "if (-not $p.HasExited) { & taskkill.exe /T /F /PID $p.Id | Out-Null }; "
            "Write-Output ('DOUBLE|' + $ok)")
        code, sortie = lancer_powershell(
            [powershell, "-NoProfile", "-Command", commande], nom="double-clic",
            env=environnement_windows_powershell(env))
        self.assertIn("DOUBLE|True", sortie, sortie)
        self.exiger_le_temoin()

    def test_sans_le_script_voisin_il_demande_d_extraire(self):
        code, sortie = self.lancer()
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("Extraire d'abord tout le paquet", sortie)
        self.assertFalse(os.path.exists(self.temoin))


@unittest.skipIf(raison_de_saut_de_l_installation() is not None,
                 raison_de_saut_de_l_installation() or "")
class LanceurDuRetourSousWindows(LanceurSousWindows):
    """e2.3 : `Desinstaller.cmd`, depuis le même chemin difficile."""

    NOM_CMD, NOM_PS1 = "Desinstaller.cmd", "desinstaller-poste.ps1"


# ---------------------------------------------------------------------------
# 8.e1.2 et 8.e1.5 : le bout en bout
# ---------------------------------------------------------------------------

def poser_la_marque_d_internet(chemin):
    with open(chemin + ":Zone.Identifier", "w", encoding="ascii") as f:
        f.write("[ZoneTransfer]\nZoneId=3\n")


def porte_la_marque_d_internet(chemin):
    try:
        with open(chemin + ":Zone.Identifier", "rb"):
            return True
    except FileNotFoundError:
        return False


@unittest.skipUnless(os.name == "nt", "magasin de certificats, tâches SYSTEM : Windows seulement")
class GesteUniqueSousWindows(Poste, unittest.TestCase):
    """8.e1.2 : un seul script, de `config.json` (que le test écrit : `getpass` lit la console)
    à `/sante`, dans un dossier au nom difficile, les fichiers marqués « venant d'Internet »."""

    MARQUES = ("installer-poste.ps1", "preparer-poste.ps1", "installer-demarrage.ps1",
               "demarrer-serveur.bat", "serveur\\serveur.py", "formulaire\\version.json")

    @classmethod
    def setUpClass(cls):
        cls.exiger_un_poste_vierge()
        cls.port = port_libre()
        cls.bac = cls.fabriquer_le_paquet(special=True, port=cls.port)
        cls.laisser_a_un_compte_ordinaire(os.path.join(cls.bac, "config.json"))
        cls.addClassCleanup(nu.effacer, cls.bac)
        cls.addClassCleanup(nu.effacer, cls.pour_la_tablette)
        cls.addClassCleanup(cls.retirer_l_autorite, cls.bac)
        cls.addClassCleanup(cls.nettoyer_le_poste)
        os.makedirs(os.path.join(cls.bac, "bilans"))
        cls.bilan = os.path.join(cls.bac, "bilans", "temoin.pdf")
        with open(cls.bilan, "wb") as f:
            f.write(b"%PDF-1.4 temoin")
        for relatif in cls.MARQUES:
            poser_la_marque_d_internet(os.path.join(cls.bac, relatif))
        poser_la_marque_d_internet(cls.bilan)
        cls.code, cls.sortie = cls.installer(
            cls.bac, "-Adresse", cls.adresse, "-ReservationFaite", "-DerogationChiffrement",
            "essai CI", "-SansPause")
        cls.journal_initial = cls.journal(cls.bac)

    def test_l_enchainement_rend_0_et_le_serveur_repond(self):
        self.assertEqual(self.code, 0, self.sortie)
        taches, regle = self.etat_du_poste()
        self.assertIn("BilanPosturo", taches)
        self.assertTrue(regle, "la règle de pare-feu n'a pas été créée")
        self.assertTrue(self.est_dans_le_magasin(self.empreinte(self.bac)))
        code, sortie = self.sante(self.bac, self.port)
        self.assertEqual(code, 0, sortie)
        self.assertFalse(os.path.exists(os.path.join(self.bac, "installation.en-cours")))

    def test_la_fin_donne_une_seule_adresse(self):
        plat = _normaliser(self.sortie)
        self.assertIn("Installationterminee.", plat, self.sortie)
        dernier = plat[plat.index("Installationterminee."):]
        self.assertEqual(re.findall(r"https://[0-9.]+:[0-9]+", dernier),
                         ["https://%s:%d" % (self.adresse, self.port)], self.sortie)
        self.assertNotIn("Installermaintenant", plat, self.sortie)

    def test_les_fichiers_sont_debloques_jamais_les_bilans(self):
        for relatif in self.MARQUES:
            with self.subTest(relatif):
                self.assertFalse(porte_la_marque_d_internet(os.path.join(self.bac, relatif)))
        self.assertTrue(porte_la_marque_d_internet(self.bilan))

    def test_le_journal_ne_porte_que_la_liste_fermee(self):
        lignes, defauts = lire_journal(self.journal_initial)
        self.assertEqual(defauts, [], self.journal_initial)
        evenements = [e for e, _ in lignes]
        self.assertEqual(evenements[0], "DEBUT")
        self.assertEqual(evenements[-2:], ["REUSSITE", "FIN"])
        self.assertIn("DEMARRAGE", evenements)
        self.assertEqual([f.get("etape") for e, f in lignes if e == "ETAPE"],
                         [str(n) for n in range(10)])
        debut = lignes[0][1]
        self.assertEqual(debut.get("mode"), "premiere")
        self.assertEqual(debut.get("python"), self.python["version"])
        for cle in ("version", "build", "sac"):
            self.assertIn(cle, debut)
        self.assertEqual(lignes[-1][1].get("code"), "0")
        self.exiger_un_journal_sans_donnee(self.journal_initial, self.sortie)

    def test_un_cabinet_en_service_n_est_pas_reinstalle_sans_un_oui(self):
        # Entrée vide : personne n'a tapé « oui ».
        avant = self.empreinte(self.bac)
        code, sortie = self.installer(self.bac, *self.arguments_de_ci())
        self.assertEqual(code, 0, sortie)
        self.assertIn("Reinstallationabandonnee", _normaliser(sortie), sortie)
        self.assertNotIn("Etape0:", _normaliser(sortie), sortie)
        self.assertIn("BilanPosturo", self.etat_du_poste()[0])
        self.assertFalse(os.path.exists(os.path.join(self.bac, "installation.en-cours")))
        self.assertEqual(self.empreinte(self.bac), avant)

    def chemin(self, nom):
        return os.path.join(self.bac, nom)

    def poser_un_temoin_neuve(self):
        with open(self.chemin("installation.en-cours"), "wb") as f:
            f.write(b"autorite=neuve")

    def test_un_temoin_perime_est_retire_et_la_question_posee(self):
        # La tâche est en place : le témoin, laissé par une première tentative ou par les
        # commandes de secours, ne fait pas de ce cabinet une installation inachevée.
        self.poser_un_temoin_neuve()
        code, sortie = self.installer(self.bac, *self.arguments_de_ci())
        self.assertEqual(code, 0, sortie)
        self.assertIn("Reinstallationabandonnee", _normaliser(sortie), sortie)
        self.assertFalse(os.path.exists(self.chemin("installation.en-cours")))

    def test_un_cabinet_en_service_ne_perd_jamais_sa_cle_d_autorite(self):
        # Le scénario de l'audit : témoin oublié et `autorite.crt` déplacé.
        with open(self.chemin("autorite-cle.pem"), "rb") as f:
            cle = f.read()
        os.rename(self.chemin("autorite.crt"), self.chemin("autorite.deplace"))
        try:
            self.poser_un_temoin_neuve()
            code, sortie = self.installer(self.bac, "-Confirme", *self.arguments_de_ci())
            self.assertNotEqual(code, 0, sortie)
            self.assertIn("Etape6:", _normaliser(sortie), sortie)
            with open(self.chemin("autorite-cle.pem"), "rb") as f:
                self.assertEqual(f.read(), cle)
            self.assertFalse(os.path.exists(self.chemin("installation.en-cours")))
        finally:
            os.rename(self.chemin("autorite.deplace"), self.chemin("autorite.crt"))

    def test_une_reinstallation_qui_echoue_ne_pose_pas_de_temoin(self):
        # La dérogation est donnée : sans elle, la reconduction serait demandée avant l'échec visé.
        code, sortie = self.installer(
            self.bac, "-Confirme", "-Adresse", "192.0.2.1", "-ReservationFaite",
            "-DerogationChiffrement", "essai CI", "-SansPause")
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("-Adresse", _normaliser(sortie), sortie)
        self.assertFalse(os.path.exists(self.chemin("installation.en-cours")))
        # 8.e2.6 : rien n'est défait, et le serveur répond toujours.
        self.assertNotIn("Annulation:", _normaliser(sortie), sortie)
        self.exiger_tout_en_place(self.bac, sortie)
        code, sante = self.sante(self.bac, self.port)
        self.assertEqual(code, 0, sante)

    def test_le_refus_du_disque_ne_propose_jamais_la_derogation(self):
        # Sans dérogation consignée (C9-T4, A13), c'est `installer-demarrage.ps1` qui juge le
        # disque en réinstallation, et son refus propose sa dérogation : au double-clic, elle ne
        # s'affiche pas (A5).
        registre = self.chemin("derogation-chiffrement.txt")
        os.rename(registre, registre + ".de-cote")
        self.addCleanup(os.replace, registre + ".de-cote", registre)
        code, sortie = self.installer(
            self.bac, "-Confirme", "-Adresse", self.adresse, "-ReservationFaite", "-SansPause")
        self.assertNotEqual(code, 0, sortie)
        plat = _normaliser(sortie)
        self.assertIn("n'estpasprotegeparBitLocker", plat, sortie)
        self.assertNotIn("derogation", plat.lower(), sortie)
        lignes, defauts = lire_journal(self.journal(self.bac))
        self.assertEqual(defauts, [])
        self.assertEqual([f.get("script") for e, f in lignes if e == "ECHEC"][-1],
                         "installer-demarrage.ps1")

    def registre(self):
        with open(self.chemin("derogation-chiffrement.txt"), "rb") as f:
            return f.read()

    def arguments_sans_derogation(self):
        return ["-Adresse", self.adresse, "-ReservationFaite", "-SansPause"]

    def test_seul_un_motif_lisible_et_borne_se_reconduit(self):
        # A13 : un registre quelconque, ou un motif à caractère de contrôle, trop long ou vide,
        # ne vaut pas consignation. Le PC est configuré : l'installation suit son cours.
        chemin = self.chemin("derogation-chiffrement.txt")
        avant = self.registre()

        def ecrire(octets):
            with open(chemin, "wb") as f:
                f.write(octets)
        self.addCleanup(ecrire, avant)
        debut = b"2026-01-01 10:00 | volume C: | non chiffre | motif : "
        for nom, contenu in (("quelconque", debut + b"essai\r\nnote ajoutee a la main\r\n"),
                             ("controle", debut + b"essai\x1b[2J\r\n"),
                             ("trop long", debut + b"x" * 201 + b"\r\n"),
                             ("vide", debut + b"reconduite : \r\n")):
            with self.subTest(nom):
                ecrire(contenu)
                code, sortie = self.installer(self.bac, *self.arguments_sans_derogation())
                self.assertEqual(code, 0, sortie)
                plat = _normaliser(sortie)
                self.assertIn("Reinstallationabandonnee", plat, sortie)
                self.assertNotIn("derogation", plat.lower(), sortie)
        # Une ligne vide ajoutée au Bloc-notes ne fait pas perdre la reconduction.
        ecrire(debut + b"x" * 200 + b"\r\n\r\n   \r\n")
        code, sortie = self.installer(self.bac, *self.arguments_sans_derogation())
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("Rienn'aetetouche", _normaliser(sortie), sortie)

    def test_une_derogation_consignee_ne_se_reconduit_pas_sans_le_mot(self):
        # A11. Entrée vide (stdin fermé) ; `-Confirme` ne vaut pas le mot (D9).
        avant = self.registre()
        consignee = _normaliser(avant.decode("utf-8-sig").splitlines()[-1])
        for confirme in ([], ["-Confirme"]):
            with self.subTest(confirme=confirme):
                code, sortie = self.installer(
                    self.bac, *(confirme + self.arguments_sans_derogation()))
                self.assertNotEqual(code, 0, sortie)
                plat = _normaliser(sortie)
                # La ligne consignée est réaffichée avant la question.
                self.assertIn(consignee, plat, sortie)
                self.assertIn("n'estpasprotegeparBitLocker", plat, sortie)
                self.assertIn("Rienn'aetetouche", plat, sortie)
                self.assertNotIn("Etape0:", plat, sortie)
                self.assertNotIn("Reinstallationabandonnee", plat, sortie)
                self.assertEqual(self.registre(), avant)
        self.assertFalse(os.path.exists(self.chemin("installation.en-cours")))

    def test_le_mot_tape_reconduit_et_consigne_une_ligne_a_chaque_fois(self):
        # A12. La seconde reconduction part d'une ligne déjà reconduite : préfixe jamais doublé.
        marque = self.chemin("marque-reconduction.txt")
        faux = ("function global:Read-Host { param($Prompt) "
                "if ($Prompt -like '*derogation*') { "
                "[System.IO.File]::AppendAllText('%s', 'x'); return 'Derogation' } "
                "return '' }\n" % marque.replace("'", "''"))
        avant = self.registre().decode("utf-8-sig").splitlines()
        motif_d_origine = avant[-1].split("| motif : ", 1)[1].replace("reconduite : ", "")
        precedentes = avant
        for rang in (1, 2):
            with self.subTest(reconduction=rang):
                code, sortie = self.lancer_sous_faux(
                    self.bac, faux, "installer-poste.ps1",
                    ["-Confirme"] + self.arguments_sans_derogation())
                self.assertEqual(code, 0, sortie)
                with open(marque, "r", encoding="utf-8-sig") as f:
                    self.assertEqual(f.read(), "x" * rang, "la question n'a pas été posée")
                lignes = self.registre().decode("utf-8-sig").splitlines()
                self.assertEqual(lignes[:-1], precedentes)
                self.assertTrue(lignes[-1].endswith("| motif : reconduite : " + motif_d_origine),
                                lignes[-1])
                self.assertEqual(lignes[-1].count("reconduite : "), 1)
                precedentes = lignes
                code, sante = self.sante(self.bac, self.port)
                self.assertEqual(code, 0, sante)

    def test_un_planificateur_muet_arrete_avant_tout_effet(self):
        # Lu « aucune tâche », un cabinet en service passerait pour neuf.
        with open(self.chemin("autorite-cle.pem"), "rb") as f:
            cle = f.read()
        avant = self.empreinte(self.bac)
        enveloppe = self.chemin("enveloppe-planificateur.ps1")
        arguments = " ".join(a if a.startswith("-") else "'%s'" % a
                             for a in ["-Confirme"] + self.arguments_de_ci())
        with open(enveloppe, "w", encoding="utf-8-sig", newline="\r\n") as f:
            f.write("function global:Get-ScheduledTask { [CmdletBinding()] param($TaskName) "
                    "Write-Error 'planificateur en panne' }\n& '%s' %s\nexit $LASTEXITCODE\n" % (
                        self.chemin("installer-poste.ps1").replace("'", "''"), arguments))
        code, sortie = lancer_powershell(
            [self.powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", enveloppe],
            nom="installer-poste", env=dict(os.environ))
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("Leplanificateurdetaches", _normaliser(sortie), sortie)
        self.assertNotIn("Etape0:", _normaliser(sortie), sortie)
        self.assertFalse(os.path.exists(self.chemin("installation.en-cours")))
        with open(self.chemin("autorite-cle.pem"), "rb") as f:
            self.assertEqual(f.read(), cle)
        self.assertEqual(self.empreinte(self.bac), avant)
        lignes, defauts = lire_journal(self.journal(self.bac))
        self.assertEqual(defauts, [])
        evenements = [e for e, _ in lignes]
        rang = len(evenements) - 1 - evenements[::-1].index("DEBUT")
        self.assertEqual(evenements[rang:], ["DEBUT", "ECHEC", "FIN"])
        self.assertNotIn("mode", lignes[rang][1])

    def test_un_reseau_public_est_signale_sous_l_adresse(self):
        # Le relevé de Windows est remplacé : la catégorie réelle du lanceur ne se choisit pas.
        for categorie, attendu in (("Public", True), ("Private", False)):
            with self.subTest(categorie):
                enveloppe = self.chemin("enveloppe-reseau.ps1")
                arguments = " ".join(
                    a if a.startswith("-") else "'%s'" % a
                    for a in ["-Confirme"] + self.arguments_de_ci())
                with open(enveloppe, "w", encoding="utf-8-sig", newline="\r\n") as f:
                    # Un appel qui désigne une interface n'accepte qu'un vrai profil : à
                    # ces appels-là, rien n'est rendu.
                    f.write("function global:Get-NetConnectionProfile { "
                            "param($InterfaceAlias, $InterfaceIndex) "
                            "if ($InterfaceAlias -or $InterfaceIndex) { return } "
                            "[pscustomobject]@{ Name = 'essai'; NetworkCategory = '%s' } }\n"
                            "& '%s' %s\nexit $LASTEXITCODE\n" % (
                                categorie, self.chemin("installer-poste.ps1").replace("'", "''"),
                                arguments))
                code, sortie = lancer_powershell(
                    [self.powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                     enveloppe], nom="installer-poste", env=dict(os.environ))
                self.assertEqual(code, 0, sortie)
                plat = _normaliser(sortie)
                fin = plat[plat.index("Installationterminee."):]
                self.assertEqual("ATTENTION:Windowsclassecereseau'Public'" in fin, attendu, sortie)

    def test_une_reinstallation_confirmee_garde_la_meme_autorite(self):
        avant = self.empreinte(self.bac)
        code, sortie = self.installer(self.bac, "-Confirme", *self.arguments_de_ci())
        self.assertEqual(code, 0, sortie)
        self.assertEqual(self.empreinte(self.bac), avant)
        lignes, defauts = lire_journal(self.journal(self.bac))
        self.assertEqual(defauts, [])
        self.assertEqual([f.get("mode") for e, f in lignes if e == "DEBUT"][-1],
                         "reinstallation")
        code, sortie = self.sante(self.bac, self.port)
        self.assertEqual(code, 0, sortie)


# ---------------------------------------------------------------------------
# 8.e1.3 : les refus n'ont aucun effet
# ---------------------------------------------------------------------------

@unittest.skipUnless(os.name == "nt", "tâches et Program Files : Windows seulement")
class RefusDuGesteUniqueSousWindows(Poste, unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.exiger_un_poste_vierge()

    def paquet(self, **options):
        bac = self.fabriquer_le_paquet(**options)
        self.addCleanup(nu.effacer, bac)
        return bac

    def exiger_un_refus(self, bac, *arguments, taches=frozenset()):
        code, sortie = self.installer(bac, *(arguments or self.arguments_de_ci()))
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("L'installations'estarretee", _normaliser(sortie), sortie)
        self.assertNotIn("Etape0:", _normaliser(sortie), sortie)
        self.assertEqual(self.etat_du_poste(), (set(taches), False), sortie)
        self.assertFalse(os.path.exists(self.dossier_bilan), sortie)
        self.assertFalse(os.path.exists(self.pour_la_tablette), sortie)
        self.assertFalse(os.path.exists(os.path.join(bac, "installation.en-cours")), sortie)
        return _normaliser(sortie)

    def exiger_un_echec_au_journal(self, bac):
        lignes, defauts = lire_journal(self.journal(bac))
        self.assertEqual(defauts, [])
        echecs = [f for e, f in lignes if e == "ECHEC"]
        self.assertEqual(len(echecs), 1)
        self.assertEqual(echecs[0].get("script"), "installer-poste.ps1")
        self.assertIn("ligne", echecs[0])
        self.assertEqual(lignes[-1][0], "FIN")
        self.assertNotEqual(lignes[-1][1].get("code"), "0")

    def test_un_dossier_qui_n_est_pas_a_la_racine_d_un_disque(self):
        parent = dossier_jetable_sous_le_volume("bilan-parent-")
        self.addCleanup(nu.effacer, parent)
        bac = os.path.join(parent, "paquet")
        os.rename(self.fabriquer_le_paquet(), bac)
        self.assertIn("n'estpasalaracine", self.exiger_un_refus(bac))
        self.exiger_un_echec_au_journal(bac)

    def test_un_disque_non_protege_est_refuse_avant_les_dix_etapes(self):
        bac = self.paquet(avec_config=False)
        plat = self.exiger_un_refus(bac, "-Adresse", self.adresse, "-ReservationFaite",
                                    "-SansPause")
        self.assertIn("n'estpasprotegeparBitLocker", plat)
        self.assertNotIn("derogation", plat.lower())
        self.assertFalse(os.path.exists(os.path.join(bac, "config.json")))
        self.exiger_un_echec_au_journal(bac)

    def test_une_ligne_venue_d_ailleurs_n_ouvre_rien_sur_un_pc_neuf(self):
        # La première dérogation d'un PC se donne en console : sans config.json, le registre
        # n'est pas lu, même bien formé.
        bac = self.paquet(avec_config=False)
        with open(os.path.join(bac, "derogation-chiffrement.txt"), "wb") as f:
            f.write(b"2026-01-01 10:00 | volume C: | non chiffre | motif : essai\r\n")
        plat = self.exiger_un_refus(bac, "-Adresse", self.adresse, "-ReservationFaite",
                                    "-SansPause")
        self.assertIn("Rienn'aeteinstalle", plat)
        self.assertNotIn("derogation", plat.lower())

    def test_une_piece_absente(self):
        # Sans les pièces du retour, une installation qui échoue ne pourrait pas être annulée.
        for piece in ("installer-demarrage.ps1", "desinstaller-poste.ps1",
                      "desinstaller-demarrage.ps1"):
            with self.subTest(piece):
                bac = self.paquet()
                os.remove(os.path.join(bac, piece))
                self.assertIn("Ilmanque" + piece, self.exiger_un_refus(bac))
                self.exiger_un_echec_au_journal(bac)

    def test_la_tache_d_un_autre_dossier(self):
        for nom in ("BilanPosturo", "BilanPosturo-MiseAJour"):
            with self.subTest(nom):
                bac = self.paquet()
                self.addCleanup(self.nettoyer_le_poste)
                self.enregistrer_une_tache("C:\\Windows", nom)
                plat = self.exiger_un_refus(bac, taches={nom})
                self.assertIn("Uneautreinstallationestenplace", plat)
                self.exiger_un_echec_au_journal(bac)
                self.nettoyer_le_poste()

    def test_une_seconde_installation_est_refusee_puis_le_verrou_se_libere(self):
        import ctypes
        bac = self.paquet()
        # Un paquet incomplet : sans le verrou, c'est la pièce qui serait refusée.
        os.remove(os.path.join(bac, "installer-demarrage.ps1"))
        tuer = self.tenir_le_verrou()
        code, sortie = self.installer(bac, *self.arguments_de_ci())
        plat = _normaliser(sortie)
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("Uneinstallationestdejaencours", plat, sortie)
        self.assertNotIn("Ilmanque", plat, sortie)
        self.assertFalse(os.path.exists(os.path.join(bac, "installation.log")))
        # Une poignée gardée ouverte : le verrou du processus tué est « abandonné », non détruit.
        noyau = ctypes.WinDLL("kernel32", use_last_error=True)
        noyau.OpenMutexW.restype = ctypes.c_void_p
        poignee = noyau.OpenMutexW(0x00100000, False, "Global\\BilanPosturo-installation")
        self.assertTrue(poignee, ctypes.get_last_error())
        try:
            tuer()
            self.assertIn("Ilmanqueinstaller-demarrage.ps1", self.exiger_un_refus(bac))
        finally:
            noyau.CloseHandle(ctypes.c_void_p(poignee))

    def test_un_module_de_la_session_ne_s_execute_jamais(self):
        env, temoin = self.poser_un_module_piege()
        bac = self.paquet()
        os.remove(os.path.join(bac, "installer-demarrage.ps1"))
        code, sortie = lancer_powershell(
            self.commande_d_installation(bac, *self.arguments_de_ci()),
            nom="installer-poste", env=dict(env))
        self.assertIn("Ilmanqueinstaller-demarrage.ps1", _normaliser(sortie), sortie)
        self.assertFalse(os.path.exists(temoin), "un module de la session a été exécuté")

    def test_un_journal_qui_est_un_lien_n_est_pas_suivi(self):
        for nom, lier in (("lien symbolique", os.symlink), ("lien physique", os.link)):
            with self.subTest(nom):
                bac = self.paquet()
                os.remove(os.path.join(bac, "installer-demarrage.ps1"))
                cible = os.path.join(bac, "cible-du-lien.txt")
                with open(cible, "wb") as f:
                    f.write(b"intact")
                lier(cible, os.path.join(bac, "installation.log"))
                plat = self.exiger_un_refus(bac)
                self.assertIn("installation.lognepeutpasetreecrit", plat)
                # L'installation continue sans journal : le refus est bien celui de la pièce.
                self.assertIn("Ilmanqueinstaller-demarrage.ps1", plat)
                with open(cible, "rb") as f:
                    self.assertEqual(f.read(), b"intact")


@unittest.skipUnless(os.name == "nt", "Python embarqué de Windows : Windows seulement")
class JournalApresEchecSousWindows(Poste, unittest.TestCase):
    """8.e1.5 : un échec DANS `preparer-poste.ps1`, dont le message porte un chemin."""

    @classmethod
    def setUpClass(cls):
        cls.exiger_un_poste_vierge()
        cls.bac = cls.fabriquer_le_paquet(avec_config=False)
        cls.addClassCleanup(nu.effacer, cls.bac)
        os.remove(os.path.join(cls.bac, "fournitures", "identite-cabinet.json"))
        cls.code, cls.sortie = cls.installer(
            cls.bac, "-Adresse", cls.adresse, "-ReservationFaite", "-DerogationChiffrement",
            "essai CI", "-SansPause")

    def test_le_journal_nomme_le_script_la_ligne_et_le_type_jamais_le_message(self):
        self.assertNotEqual(self.code, 0, self.sortie)
        self.assertIn("identite-cabinet.jsonestabsent", _normaliser(self.sortie), self.sortie)
        self.assertIn("RelancerInstaller.cmd", _normaliser(self.sortie))
        octets = self.journal(self.bac)
        lignes, defauts = lire_journal(octets)
        self.assertEqual(defauts, [], octets)
        echec = [f for e, f in lignes if e == "ECHEC"][0]
        self.assertEqual(echec.get("script"), "preparer-poste.ps1")
        self.assertEqual(echec.get("etape"), "3")
        self.assertEqual(echec.get("erreur"), "System.Management.Automation.RuntimeException")
        self.assertIn("ligne", echec)
        self.assertNotIn(b"\\", octets)
        self.assertNotIn(self.adresse.encode("ascii"), octets)
        self.assertNotIn(b"identite", octets)

    def test_le_temoin_reste_et_dit_qu_il_n_y_avait_pas_d_autorite(self):
        with open(os.path.join(self.bac, "installation.en-cours"), "rb") as f:
            self.assertEqual(f.read(), b"autorite=neuve")
        self.assertEqual(self.etat_du_poste(), (set(), False))


# ---------------------------------------------------------------------------
# 8.e1.4 : la reprise
# ---------------------------------------------------------------------------

PIED_DU_SERVEUR = b'if __name__ == "__main__":\n    sys.exit(main())'
PIED_EN_PANNE = (b'if __name__ == "__main__":\n'
                 b'    if os.path.exists(os.path.join(os.path.dirname(os.path.dirname('
                 b'os.path.abspath(__file__))), "panne-d-essai")):\n'
                 b'        sys.exit(3)\n'
                 b'    sys.exit(main())')


@unittest.skipUnless(os.name == "nt", "magasin de certificats, tâches SYSTEM : Windows seulement")
class RepriseSousWindows(Poste, unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.exiger_un_poste_vierge()

    def paquet(self):
        self.port = port_libre()
        bac = self.fabriquer_le_paquet(port=self.port)
        self.addCleanup(nu.effacer, bac)
        self.addCleanup(nu.effacer, self.pour_la_tablette)
        self.addCleanup(self.retirer_l_autorite, bac)
        self.addCleanup(self.nettoyer_le_poste)
        return bac

    @staticmethod
    def ecrire(bac, nom, octets):
        with open(os.path.join(bac, nom), "wb") as f:
            f.write(octets)

    def test_une_cle_seule_sans_temoin_reste_intacte_et_refusee(self):
        bac = self.paquet()
        cle = b"cle d'essai sans certificat\n"
        self.ecrire(bac, "autorite-cle.pem", cle)
        for passage in (1, 2):              # le second lit un témoin « existante »
            with self.subTest(passage=passage):
                code, sortie = self.installer(bac, *self.arguments_de_ci())
                self.assertNotEqual(code, 0, sortie)
                # Le refus attendu, celui du générateur, et pas un échec en amont.
                self.assertIn("Etape6:", _normaliser(sortie), sortie)
                self.assertIn("Lafabricationducertificatrefuse", _normaliser(sortie), sortie)
                with open(os.path.join(bac, "autorite-cle.pem"), "rb") as f:
                    self.assertEqual(f.read(), cle)
                with open(os.path.join(bac, "installation.en-cours"), "rb") as f:
                    self.assertEqual(f.read(), b"autorite=existante")
                self.assertEqual(self.etat_du_poste(), (set(), False))

    def test_une_trace_du_certificat_interdit_d_effacer_la_cle(self):
        cle = b"cle d'essai sans certificat\n"
        for trace in ("certificat.pem", "cle.pem", "Pour la tablette", "magasin"):
            with self.subTest(trace):
                bac = self.paquet()
                self.ecrire(bac, "autorite-cle.pem", cle)
                self.ecrire(bac, "installation.en-cours", b"autorite=neuve")
                empreinte = None
                if trace == "Pour la tablette":
                    os.makedirs(self.pour_la_tablette)
                    self.ecrire(self.pour_la_tablette, "autorite.crt", b"copie\n")
                elif trace == "magasin":
                    empreinte = self.autorite_au_magasin()
                else:
                    self.ecrire(bac, trace, b"trace\n")
                try:
                    code, sortie = self.installer(bac, *self.arguments_de_ci())
                    self.assertNotEqual(code, 0, sortie)
                    self.assertIn("rienn'estefface", _normaliser(sortie), sortie)
                    with open(os.path.join(bac, "autorite-cle.pem"), "rb") as f:
                        self.assertEqual(f.read(), cle)
                finally:
                    if empreinte:
                        self.retirer_du_magasin(empreinte)
                    nu.effacer(self.pour_la_tablette)
                    # Un cas qui rougit peut avoir installé : le suivant repart d'un poste nu.
                    self.nettoyer_le_poste()

    def test_une_cle_seule_avec_un_temoin_neuve_est_refaite(self):
        bac = self.paquet()
        cle = b"cle d'essai sans certificat\n"
        self.ecrire(bac, "autorite-cle.pem", cle)
        self.ecrire(bac, "installation.en-cours", b"autorite=neuve")
        sortie = self.exiger_une_reussite(bac, "reprise")
        self.assertIn("elleestrefaite", _normaliser(sortie))
        with open(os.path.join(bac, "autorite-cle.pem"), "rb") as f:
            self.assertNotEqual(f.read(), cle)

    def test_un_processus_tue_a_l_etape_8_est_termine_au_lancement_suivant(self):
        bac = self.paquet()
        processus = subprocess.Popen(
            self.commande_d_installation(bac, *self.arguments_de_ci()),
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            env=environnement_windows_powershell())

        def tuer():
            # Le seul arbre lancé ici : /T emporte le Python en cours.
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(processus.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        garde = threading.Timer(300, tuer)
        garde.start()
        vu = []
        try:
            for brut in iter(processus.stdout.readline, b""):
                vu.append(brut.decode("utf-8", "replace"))
                if "Etape 8" in vu[-1]:
                    tuer()
                    break
            processus.stdout.close()
            processus.wait(timeout=60)
        finally:
            garde.cancel()
            if processus.poll() is None:
                tuer()
        self.assertIn("Etape 8", "".join(vu), "".join(vu))
        # Interrompu pour de bon : ni tâche, et le témoin reste.
        self.assertEqual(self.etat_du_poste(), (set(), False), "".join(vu))
        with open(os.path.join(bac, "installation.en-cours"), "rb") as f:
            self.assertEqual(f.read(), b"autorite=neuve")
        avant = self.empreinte(bac)
        self.exiger_une_reussite(bac, "reprise")
        self.assertEqual(self.empreinte(bac), avant)


# ---------------------------------------------------------------------------
# e2 : les fausses commandes qui provoquent un échec à un endroit précis
# ---------------------------------------------------------------------------

def faux_demarrage(marque, levee="throw 'demarrage impossible (essai)'"):
    """`Start-ScheduledTask` échoue pour la seule tâche du serveur : `installer-demarrage.ps1` s'arrête
    alors que les tâches, la règle, l'autorité et « Pour la tablette » sont posées, sans les 90
    secondes d'un serveur muet. La sonde du dossier des bilans passe par la vraie commande."""
    return ("Import-Module ScheduledTasks\n"
            "$global:vraiDemarrage = Get-Command -Name Start-ScheduledTask -Module ScheduledTasks\n"
            "function global:Start-ScheduledTask {\n"
            "    [CmdletBinding()] param([string]$TaskName)\n"
            "    if ($TaskName -eq 'BilanPosturo') {\n"
            "        Set-Content -LiteralPath '%s' -Value 'appele'\n"
            "        %s\n"
            "    }\n"
            "    & $global:vraiDemarrage -TaskName $TaskName\n"
            "}\n" % (marque.replace("'", "''"), levee))


# Ce qu'un Ctrl+C lève : ni `catch`, seulement les `finally`.
ARRET_DU_PIPELINE = "throw (New-Object System.Management.Automation.PipelineStoppedException)"


def faux_pare_feu_illisible(marque):
    """Seul le relevé d'avant (nom à joker) échoue ; `installer-demarrage.ps1` lit le vrai."""
    return ("Import-Module NetSecurity\n"
            "$global:vraiPareFeu = Get-Command -Name Get-NetFirewallRule -Module NetSecurity\n"
            "function global:Get-NetFirewallRule {\n"
            "    [CmdletBinding()] param([string[]]$DisplayName)\n"
            "    if (\"$DisplayName\".EndsWith('*')) {\n"
            "        Set-Content -LiteralPath '%s' -Value 'appele'\n"
            "        Write-Error 'pare-feu illisible (essai)'\n"
            "        return\n"
            "    }\n"
            "    & $global:vraiPareFeu -DisplayName $DisplayName -ErrorAction $ErrorActionPreference\n"
            "}\n" % marque.replace("'", "''"))


def faux_retrait_du_pare_feu(marque):
    return ("Import-Module NetSecurity\n"
            "function global:Remove-NetFirewallRule {\n"
            "    Set-Content -LiteralPath '%s' -Value 'appele'\n"
            "    throw 'retrait de la regle impossible (essai)'\n"
            "}\n" % marque.replace("'", "''"))


def faux_commandes_de_secours(bac, adresse, pythonw, reponse):
    """Pendant que l'installation attend « oui » pour la réservation, les commandes de secours sont
    menées au bout dans d'autres processus, comme dans une autre console ; puis la personne répond."""
    def guillemets(texte):
        return texte.replace("'", "''")

    def fabrique(marque):
        return ("function global:Read-Host {\n"
                "    param([string]$Prompt)\n"
                "    if ($Prompt -notlike '*reservation*') { return '' }\n"
                "    $ps = Join-Path $PSHOME 'powershell.exe'\n"
                "    & $ps -NoProfile -ExecutionPolicy Bypass -File '%s' -Adresse '%s' -ReservationFaite"
                " | Out-Host\n"
                "    $premier = $LASTEXITCODE\n"
                "    & $ps -NoProfile -ExecutionPolicy Bypass -File '%s' -Python '%s'"
                " -DerogationChiffrement 'essai CI' | Out-Host\n"
                "    [System.IO.File]::WriteAllText('%s', \"$premier $LASTEXITCODE\")\n"
                "    return '%s'\n"
                "}\n" % (guillemets(os.path.join(bac, "preparer-poste.ps1")), adresse,
                         guillemets(os.path.join(bac, "installer-demarrage.ps1")),
                         guillemets(pythonw), guillemets(marque), reponse))
    return fabrique


def faux_consigne_impossible(marque):
    """L'étape 9 échoue : le magasin est déjà servi, le démarrage pas encore lancé."""
    return ("function global:Set-Content {\n"
            "    [CmdletBinding()] param([string]$LiteralPath, $Value, [string]$Encoding)\n"
            "    if ($LiteralPath -like '*Installer sur la tablette.txt') {\n"
            "        [System.IO.File]::WriteAllText('%s', 'appele')\n"
            "        throw 'consigne impossible (essai)'\n"
            "    }\n"
            "    Microsoft.PowerShell.Management\\Set-Content @PSBoundParameters\n"
            "}\n" % marque.replace("'", "''"))


def faux_desenregistrement(levee):
    """`Unregister-ScheduledTask` ne retire rien : muet, ou en disant pourquoi."""
    def fabrique(marque):
        return ("Import-Module ScheduledTasks\n"
                "function global:Unregister-ScheduledTask {\n"
                "    [CmdletBinding(SupportsShouldProcess)] param([string]$TaskName)\n"
                "    [System.IO.File]::WriteAllText('%s', 'appele')\n"
                "    %s\n"
                "}\n" % (marque.replace("'", "''"), levee))
    return fabrique


def faux_magasin_qui_garde(marque):
    """La suppression d'un certificat se tait sans rien supprimer."""
    return ("function global:Remove-Item {\n"
            "    [CmdletBinding()] param([string]$LiteralPath, [switch]$Force, [switch]$Recurse)\n"
            "    if ($LiteralPath -like 'Cert:*') {\n"
            "        [System.IO.File]::WriteAllText('%s', 'appele')\n"
            "        return\n"
            "    }\n"
            "    Microsoft.PowerShell.Management\\Remove-Item @PSBoundParameters\n"
            "}\n" % marque.replace("'", "''"))


def sha256(chemin):
    with open(chemin, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def dormeur(executable):
    return subprocess.Popen([executable, "-c", "import time; time.sleep(900)"],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)


def arreter(processus):
    """Le seul processus lancé ici."""
    if processus.poll() is None:
        processus.kill()
    processus.wait(timeout=60)


# ---------------------------------------------------------------------------
# 8.e2.1 à 8.e2.3 : le retrait
# ---------------------------------------------------------------------------

@unittest.skipUnless(os.name == "nt", "magasin de certificats, tâches SYSTEM : Windows seulement")
class RetourSousWindows(Poste, unittest.TestCase):
    """8.e2.1, 8.e2.2 et les survivants de 8.e2.3 : installation, retrait, retrait encore,
    réinstallation, puis retrait avec, à côté, ce que le retrait ne doit pas toucher."""

    PROTEGES = ("config.json", "cle.pem", "autorite-cle.pem", "autorite.crt", "certificat.pem",
                os.path.join("bilans", "temoin.pdf"))

    @classmethod
    def empreintes_des_donnees(cls):
        chemins = [os.path.join(cls.bac, nom) for nom in cls.PROTEGES]
        chemins.append(os.path.join(cls.externe, "temoin.pdf"))
        return [(os.path.basename(c), sha256(c) if os.path.isfile(c) else None) for c in chemins]

    @classmethod
    def constater(cls):
        return {"poste": cls.etat_du_poste(),
                "magasin": cls.est_dans_le_magasin(cls.autorite),
                "tablette": os.path.exists(cls.pour_la_tablette),
                "programmes": os.path.exists(cls.dossier_bilan)}

    @classmethod
    def setUpClass(cls):
        cls.exiger_un_poste_vierge()
        cls.externe = dossier_jetable_sous_le_volume("bilan-pdf-externe-")
        cls.addClassCleanup(nu.effacer, cls.externe)
        cls.port = port_libre()
        cls.bac = cls.fabriquer_le_paquet(port=cls.port, config_extra={"dossier_pdf": cls.externe})
        cls.addClassCleanup(nu.effacer, cls.bac)
        cls.addClassCleanup(nu.effacer, cls.pour_la_tablette)
        cls.addClassCleanup(cls.retirer_l_autorite, cls.bac)
        cls.addClassCleanup(cls.nettoyer_le_poste)
        os.makedirs(os.path.join(cls.bac, "bilans"))
        for dossier in (os.path.join(cls.bac, "bilans"), cls.externe):
            with open(os.path.join(dossier, "temoin.pdf"), "wb") as f:
                f.write(b"%PDF-1.4 temoin " + secrets.token_bytes(32))
        cls.code_installation, cls.sortie_installation = cls.installer(
            cls.bac, *cls.arguments_de_ci())
        if cls.code_installation != 0:
            raise AssertionError("l'installation a échoué :\n" + cls.sortie_installation)
        cls.autorite = cls.empreinte(cls.bac)
        # Un processus du Python embarqué qui traîne, et un autre qui n'en est pas.
        cls.du_python = dormeur(cls.python_exe)
        cls.addClassCleanup(arreter, cls.du_python)
        cls.etranger = dormeur(sys.executable)
        cls.addClassCleanup(arreter, cls.etranger)
        # Tant qu'il tourne, rien n'est touché.
        cls.code_occupe, cls.sortie_occupe = cls.desinstaller(cls.bac, "-Confirme", "-SansPause")
        cls.constat_occupe = cls.constater()
        cls.dormeur_vit = cls.du_python.poll() is None
        arreter(cls.du_python)
        cls.servait = cls.processus_du_python()
        with open(os.path.join(cls.bac, "installation.en-cours"), "wb") as f:
            f.write(b"autorite=neuve")
        cls.avant = cls.empreintes_des_donnees()
        cls.code, cls.sortie = cls.desinstaller(cls.bac, "-Confirme", "-SansPause")
        cls.apres = cls.empreintes_des_donnees()
        cls.constat = cls.constater()
        cls.restaient = cls.processus_du_python()
        cls.etranger_vit = cls.etranger.poll() is None
        cls.temoin_reste = os.path.exists(os.path.join(cls.bac, "installation.en-cours"))
        journal = os.path.join(cls.bac, "installation.log")
        cls.journal_du_retrait = cls.journal(cls.bac) if os.path.isfile(journal) else b""
        cls.ajout = os.path.join(cls.pour_la_tablette, "note.txt")
        cls.code_bis = cls.code_retour = cls.code_ter = cls.autorite_retour = cls.autre = None
        cls.sortie_bis = cls.sortie_retour = cls.sortie_ter = "non joue : donnees atteintes"
        cls.journal_ter = b""
        if cls.apres != cls.avant:
            # La suite partirait d'un dossier abîmé : laisser les tests le dire, pas `setUpClass`.
            return
        cls.code_bis, cls.sortie_bis = cls.desinstaller(cls.bac, "-Confirme", "-SansPause")

        cls.code_retour, cls.sortie_retour = cls.installer(cls.bac, *cls.arguments_de_ci())
        cls.autorite_retour = cls.empreinte(cls.bac)
        cls.autre = cls.autorite_au_magasin()
        cls.addClassCleanup(cls.retirer_du_magasin, cls.autre)
        os.makedirs(cls.pour_la_tablette, exist_ok=True)
        with open(cls.ajout, "wb") as f:
            f.write(b"ajout de quelqu'un")
        cls.code_ter, cls.sortie_ter = cls.desinstaller(cls.bac, "-Confirme", "-SansPause")
        cls.journal_ter = cls.journal(cls.bac)

    def test_le_retrait_rend_0_et_dit_ce_qui_reste(self):
        self.assertEqual(self.code, 0, self.sortie)
        plat = _normaliser(self.sortie)
        self.assertIn("Desinstallationterminee.", plat, self.sortie)
        self.assertIn("lesbilans,laconfigurationetlescles", plat, self.sortie)
        self.assertIn("restesurCHAQUEtablette", plat, self.sortie)
        self.assertIn("qu'aucunbilann'attendl'envoi", plat, self.sortie)
        self.assertNotIn("Ilreste", plat, self.sortie)
        # Du script du pilote, ni le démarrage manuel ni le geste à la main sur le pare-feu.
        self.assertIn("Demarrageautomatiqueretire.", plat, self.sortie)
        self.assertNotIn("demarrer-serveur.bat", plat, self.sortie)
        self.assertNotIn("Remove-NetFirewallRule", plat, self.sortie)

    def test_rien_de_l_installation_ne_reste(self):
        # 8.e2.1.
        self.assertEqual(self.constat, {"poste": (set(), False), "magasin": False,
                                        "tablette": False, "programmes": False}, self.sortie)
        self.assertFalse(self.temoin_reste, self.sortie)

    def test_un_programme_du_python_qui_tourne_arrete_tout_avant_effet(self):
        self.assertNotEqual(self.code_occupe, 0, self.sortie_occupe)
        self.assertIn("tourneencore", _normaliser(self.sortie_occupe), self.sortie_occupe)
        taches, regle = self.constat_occupe["poste"]
        self.assertIn("BilanPosturo", taches, self.sortie_occupe)
        self.assertEqual((regle, self.constat_occupe["magasin"], self.constat_occupe["tablette"],
                          self.constat_occupe["programmes"], self.dormeur_vit),
                         (True, True, True, True, True), self.sortie_occupe)

    def test_le_serveur_de_la_tache_est_arrete_et_l_etranger_survit(self):
        self.assertIn("pythonw.exe", self.servait, "aucun serveur : rien n'est éprouvé")
        self.assertEqual((self.restaient, self.etranger_vit), ([], True), self.sortie)

    def test_les_donnees_sont_intactes(self):
        # 8.e2.2 : bilans, dossier_pdf hors de la racine, configuration, clés, autorité.
        self.assertNotIn(None, [e for _, e in self.avant])
        self.assertEqual(self.apres, self.avant, self.sortie)

    def test_le_journal_ne_porte_que_la_liste_fermee(self):
        lignes, defauts = lire_journal(self.journal_du_retrait)
        self.assertEqual(defauts, [], self.journal_du_retrait)
        self.assertEqual([f.get("etape") for e, f in lignes if e == "RETRAIT"],
                         ["1", "2", "3", "4", "5", "6"])
        self.assertEqual([f for e, f in lignes if e == "RETRAIT" and f.get("etape") == "3"],
                         [{"etape": "3"}])
        self.assertEqual(lignes[-1][0], "FIN")
        self.assertEqual(lignes[-1][1].get("code"), "0")
        self.assertNotIn(b"\\", self.journal_du_retrait)

    def test_un_second_retrait_reussit(self):
        self.assertEqual(self.code_bis, 0, self.sortie_bis)
        self.assertIn("Desinstallationterminee.", _normaliser(self.sortie_bis), self.sortie_bis)

    def test_la_reinstallation_garde_la_meme_autorite(self):
        self.assertEqual(self.code_retour, 0, self.sortie_retour)
        self.assertEqual(self.autorite_retour, self.autorite)

    def test_une_autre_autorite_de_meme_sujet_reste(self):
        # 8.e2.3 : par l'empreinte, jamais par le sujet.
        self.assertEqual(self.code_ter, 0, self.sortie_ter)
        self.assertFalse(self.est_dans_le_magasin(self.autorite), self.sortie_ter)
        self.assertTrue(self.est_dans_le_magasin(self.autre), self.sortie_ter)
        # Elle reste, mais elle est annoncée, à l'écran et au journal.
        self.assertIn("Ilreste1autorite", _normaliser(self.sortie_ter), self.sortie_ter)
        lignes, _ = lire_journal(self.journal_ter)
        self.assertEqual([f for e, f in lignes if e == "RETRAIT" and f.get("etape") == "3"][-1],
                         {"etape": "3", "code": "1"})

    def test_un_fichier_ajoute_dans_pour_la_tablette_survit(self):
        self.assertTrue(os.path.isfile(self.ajout), self.sortie_ter)
        self.assertEqual(os.listdir(self.pour_la_tablette), ["note.txt"], self.sortie_ter)


@unittest.skipUnless(os.name == "nt", "magasin de certificats, tâches SYSTEM : Windows seulement")
class PrudenceDuRetourSousWindows(Poste, unittest.TestCase):
    """8.e2.3 et 8.e2.6 : sur un cabinet en service, ni un retrait refusé ni une réinstallation
    ratée ne défont quoi que ce soit. Aucun de ces tests ne doit rien changer au poste."""

    @classmethod
    def setUpClass(cls):
        cls.exiger_un_poste_vierge()
        cls.port = port_libre()
        cls.bac = cls.fabriquer_le_paquet(port=cls.port)
        cls.addClassCleanup(nu.effacer, cls.bac)
        cls.addClassCleanup(nu.effacer, cls.pour_la_tablette)
        cls.addClassCleanup(cls.retirer_l_autorite, cls.bac)
        cls.addClassCleanup(cls.nettoyer_le_poste)
        code, sortie = cls.installer(cls.bac, *cls.arguments_de_ci())
        if code != 0:
            raise AssertionError("l'installation a échoué :\n" + sortie)

    def exiger_le_service_intact(self, sortie, repond=True):
        self.exiger_tout_en_place(self.bac, sortie)
        if repond:
            code, sante = self.sante(self.bac, self.port)
            self.assertEqual(code, 0, sante)

    def marque(self, nom):
        chemin = os.path.join(self.bac, nom)
        self.addCleanup(lambda: os.path.exists(chemin) and os.remove(chemin))
        return chemin

    def retraits_au_journal(self):
        lignes, defauts = lire_journal(self.journal(self.bac))
        self.assertEqual(defauts, [])
        return [f for e, f in lignes if e == "RETRAIT"]

    def test_sans_le_mot_rien_n_est_touche(self):
        code, sortie = self.desinstaller(self.bac, "-SansPause")
        self.assertEqual(code, 0, sortie)
        self.assertIn("Desinstallationabandonnee", _normaliser(sortie), sortie)
        self.exiger_le_service_intact(sortie)

    def test_une_mise_a_jour_en_cours_arrete_tout(self):
        code, sortie = self.powershell_court(
            "$a = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument '/c ping -n 200 127.0.0.1' "
            "-WorkingDirectory '%s'; Register-ScheduledTask -TaskName 'BilanPosturo-MiseAJour' "
            "-Action $a -User 'SYSTEM' -Force | Out-Null; "
            "Start-ScheduledTask -TaskName 'BilanPosturo-MiseAJour'; Start-Sleep -Seconds 3; "
            "Write-Output ('ETAT|' + (Get-ScheduledTask -TaskName 'BilanPosturo-MiseAJour').State)"
            % self.bac.replace("'", "''"), "mise-a-jour-en-cours")
        self.addCleanup(self.powershell_court,
                        "Stop-ScheduledTask -TaskName 'BilanPosturo-MiseAJour'", "arret-de-l-essai")
        self.assertIn("ETAT|Running", sortie, sortie)
        code, sortie = self.desinstaller(self.bac, "-Confirme", "-SansPause")
        self.assertNotEqual(code, 0, sortie)
        # La raison attendue : le code de desinstaller-demarrage.ps1, et rien après lui.
        self.assertIn("Ledemarrageautomatiquen'apaseteretire", _normaliser(sortie), sortie)
        # `6>$null` ne tait pas les avertissements du script du pilote.
        self.assertIn("Unemiseajourestencours", _normaliser(sortie), sortie)
        self.assertIn("BilanPosturo-MiseAJour", self.etat_du_poste()[0])
        self.exiger_le_service_intact(sortie)

    def test_un_planificateur_muet_arrete_avant_tout_effet(self):
        code, sortie = self.lancer_sous_faux(
            self.bac, "function global:Get-ScheduledTask { [CmdletBinding()] param($TaskName) "
                      "Write-Error 'planificateur en panne' }",
            "desinstaller-poste.ps1", ["-Confirme", "-SansPause"])
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("Leplanificateurdetaches", _normaliser(sortie), sortie)
        self.assertNotIn("Serontretires", _normaliser(sortie), sortie)
        self.exiger_le_service_intact(sortie)

    def test_le_verrou_d_une_installation_arrete_le_retrait(self):
        tuer = self.tenir_le_verrou()
        try:
            code, sortie = self.desinstaller(self.bac, "-Confirme", "-SansPause")
        finally:
            tuer()
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("estdejaencourssurcePC", _normaliser(sortie), sortie)
        self.exiger_le_service_intact(sortie)

    def test_une_reinstallation_qui_echoue_a_l_etape_3_ne_defait_rien(self):
        # 8.e2.6. La dérogation est donnée : sans elle, sa reconduction serait demandée d'abord.
        code, sortie = self.installer(
            self.bac, "-Confirme", "-Adresse", "192.0.2.1", "-ReservationFaite",
            "-DerogationChiffrement", "essai CI", "-SansPause")
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("-Adresse", _normaliser(sortie), sortie)
        self.assertNotIn("Annulation:", _normaliser(sortie), sortie)
        self.assertEqual(self.retraits_au_journal(), [])
        self.exiger_le_service_intact(sortie)

    def test_une_reinstallation_qui_echoue_apres_les_taches_ne_defait_rien(self):
        # Le plus tard possible, avec un témoin oublié : il ne suffit jamais.
        with open(os.path.join(self.bac, "installation.en-cours"), "wb") as f:
            f.write(b"autorite=neuve")
        avant = sha256(os.path.join(self.bac, "config.json"))
        marque = self.marque("marque-demarrage.txt")
        code, sortie = self.lancer_sous_faux(
            self.bac, faux_demarrage(marque), "installer-poste.ps1",
            ["-Confirme"] + self.arguments_de_ci())
        try:
            self.assertTrue(os.path.exists(marque), sortie)
            self.assertNotEqual(code, 0, sortie)
            self.assertIn("demarrageimpossible", _normaliser(sortie), sortie)
            self.assertNotIn("Annulation:", _normaliser(sortie), sortie)
            self.assertEqual(self.retraits_au_journal(), [])
            self.assertEqual(sha256(os.path.join(self.bac, "config.json")), avant)
            self.exiger_le_service_intact(sortie, repond=False)
        finally:
            self.powershell_court("Start-ScheduledTask -TaskName 'BilanPosturo'", "relance")
        code, sante = self.sante(self.bac, self.port)
        self.assertEqual(code, 0, sante)


@unittest.skipUnless(os.name == "nt", "tâches, magasin et Program Files : Windows seulement")
class RefusDuRetourSousWindows(Poste, unittest.TestCase):
    """Le retrait sans installation préalable : ses refus, et ce qu'il laisse."""

    @classmethod
    def setUpClass(cls):
        cls.exiger_un_poste_vierge()

    def setUp(self):
        self.bac = self.fabriquer_le_paquet()
        self.addCleanup(nu.effacer, self.bac)
        self.addCleanup(nu.effacer, self.dossier_bilan)
        self.addCleanup(nu.effacer, self.pour_la_tablette)

    def retirer(self):
        return self.desinstaller(self.bac, "-Confirme", "-SansPause")

    def poser(self, *chemin):
        complet = os.path.join(*chemin)
        os.makedirs(os.path.dirname(complet), exist_ok=True)
        with open(complet, "wb") as f:
            f.write(b"essai")
        return complet

    def test_la_tache_d_un_autre_dossier(self):
        for nom in ("BilanPosturo", "BilanPosturo-MiseAJour"):
            with self.subTest(nom):
                self.addCleanup(self.nettoyer_le_poste)
                self.enregistrer_une_tache("C:\\Windows", nom)
                code, sortie = self.retirer()
                self.assertNotEqual(code, 0, sortie)
                self.assertIn("Uneautreinstallationestenplace", _normaliser(sortie), sortie)
                self.assertEqual(self.etat_du_poste()[0], {nom}, sortie)
                self.nettoyer_le_poste()

    def test_une_piece_absente(self):
        os.remove(os.path.join(self.bac, "desinstaller-demarrage.ps1"))
        temoin = self.poser(self.bac, "installation.en-cours")
        code, sortie = self.retirer()
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("Ilmanquedesinstaller-demarrage.ps1", _normaliser(sortie), sortie)
        self.assertTrue(os.path.exists(temoin))

    def test_annulation_sans_etat_est_refusee(self):
        temoin = self.poser(self.bac, "installation.en-cours")
        code, sortie = self.desinstaller(self.bac, "-Annulation", "-SansPause")
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("reserveainstaller-poste.ps1", _normaliser(sortie), sortie)
        self.assertTrue(os.path.exists(temoin))

    def test_sans_autorite_crt_rien_n_est_retire_du_magasin(self):
        autre = self.autorite_au_magasin()
        self.addCleanup(self.retirer_du_magasin, autre)
        copie = self.poser(self.pour_la_tablette, "autorite.crt")
        nombre = self.compter_les_autorites()
        code, sortie = self.retirer()
        self.assertEqual(code, 0, sortie)
        self.assertIn("Ilreste%dautorite" % nombre, _normaliser(sortie), sortie)
        self.assertTrue(self.est_dans_le_magasin(autre), sortie)
        # La copie de la tablette est peut-être le dernier exemplaire.
        self.assertTrue(os.path.isfile(copie), sortie)

    def test_sans_autorite_crt_ni_autorite_au_magasin_rien_n_est_dit(self):
        self.assertEqual(self.compter_les_autorites(), 0, "une autorité est restée d'un autre essai")
        copie = self.poser(self.pour_la_tablette, "autorite.crt")
        code, sortie = self.retirer()
        self.assertEqual(code, 0, sortie)
        self.assertNotIn("Ilreste", _normaliser(sortie), sortie)
        self.assertTrue(os.path.isfile(copie), sortie)
        lignes, _ = lire_journal(self.journal(self.bac))
        self.assertEqual([f for e, f in lignes if e == "RETRAIT" and f.get("etape") == "3"],
                         [{"etape": "3"}])

    def jonction(self, lien, cible):
        os.makedirs(os.path.dirname(lien), exist_ok=True)
        resultat = subprocess.run(["cmd.exe", "/c", "mklink", "/J", lien, cible],
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        self.assertEqual(resultat.returncode, 0, resultat.stdout)
        # `rmdir` retire la jonction seule, jamais ce qu'elle désigne.
        self.addCleanup(lambda: os.path.lexists(lien) and os.rmdir(lien))

    def test_un_python_qui_est_un_lien_n_est_pas_suivi(self):
        cible = os.path.realpath(tempfile.mkdtemp(prefix="bilan-cible-"))
        self.addCleanup(nu.effacer, cible)
        fichier = self.poser(cible, "fichier.txt")
        lien = os.path.join(self.dossier_bilan, "python-6.6.6")
        self.jonction(lien, cible)
        code, sortie = self.retirer()
        self.assertEqual(code, 0, sortie)
        self.assertTrue(os.path.isfile(fichier), sortie)
        self.assertTrue(os.path.lexists(lien), sortie)

    def test_une_jonction_dans_le_python_n_efface_rien_derriere(self):
        cible = os.path.realpath(tempfile.mkdtemp(prefix="bilan-cible-"))
        self.addCleanup(nu.effacer, cible)
        fichiers = [self.poser(cible, "fichier.txt"), self.poser(cible, "sous", "fichier.txt")]
        self.poser(self.dossier_bilan, "python-9.9.9", "a", "fichier.txt")
        for relatif in (("lien",), ("a", "b", "lien")):
            self.jonction(os.path.join(self.dossier_bilan, "python-9.9.9", *relatif), cible)
        code, sortie = self.retirer()
        self.assertEqual(code, 0, sortie)
        self.assertFalse(os.path.exists(self.dossier_bilan), sortie)
        self.assertEqual([f for f in fichiers if not os.path.isfile(f)], [], sortie)

    def test_un_pour_la_tablette_qui_est_un_lien_n_est_pas_suivi(self):
        cible = os.path.realpath(tempfile.mkdtemp(prefix="bilan-cible-"))
        self.addCleanup(nu.effacer, cible)
        fichier = self.poser(cible, "autorite.crt")
        resultat = subprocess.run(["cmd.exe", "/c", "mklink", "/J", self.pour_la_tablette, cible],
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        self.assertEqual(resultat.returncode, 0, resultat.stdout)
        # `rmdir` retire la jonction seule, jamais ce qu'elle désigne.
        self.addCleanup(os.rmdir, self.pour_la_tablette)
        code, sortie = self.retirer()
        self.assertEqual(code, 0, sortie)
        self.assertIn("estunlien", _normaliser(sortie), sortie)
        self.assertTrue(os.path.isfile(fichier), sortie)

    def test_les_restes_du_python_partent_et_le_reste_demeure(self):
        for dossier in ("python-9.9.9", "python-8.8.8.partiel", "python-7.7.7",
                        "python-7.7.7.partiel"):
            self.poser(self.dossier_bilan, dossier, "lib", "fichier.txt")
        autre = self.poser(self.dossier_bilan, "autre", "fichier.txt")
        code, sortie = self.retirer()
        self.assertEqual(code, 0, sortie)
        self.assertEqual(os.listdir(self.dossier_bilan), ["autre"], sortie)
        self.assertTrue(os.path.isfile(autre))

    def test_un_fichier_tenu_ne_laisse_jamais_un_python_a_moitie(self):
        # Un antivirus tient un fichier : le dossier garde tout son contenu sous son nom, que
        # `preparer-poste.ps1` peut réutiliser ; le retrait se rejoue une fois le fichier rendu.
        # Des fichiers effaçables de part et d'autre du fichier tenu : quel que soit l'ordre de
        # PowerShell, une suppression sans renommage en emporterait avant de buter.
        autres = [self.poser(self.dossier_bilan, "python-9.9.9", *chemin) for chemin in
                  (("a.txt",), ("a", "avant.txt"), ("z", "apres.txt"))]
        tenu = self.poser(self.dossier_bilan, "python-9.9.9", "m", "tenu.txt")
        temoin = self.poser(self.bac, "installation.en-cours")
        with open(tenu, "rb"):
            code, sortie = self.retirer()
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("encoretenu", _normaliser(sortie), sortie)
        self.assertEqual([f for f in autres + [tenu] if not os.path.isfile(f)], [], sortie)
        self.assertTrue(os.path.exists(temoin), sortie)
        code, sortie = self.retirer()
        self.assertEqual(code, 0, sortie)
        self.assertFalse(os.path.exists(self.dossier_bilan), sortie)
        self.assertFalse(os.path.exists(temoin), sortie)

    def test_un_module_de_la_session_ne_s_execute_jamais(self):
        env, temoin = self.poser_un_module_piege()
        os.remove(os.path.join(self.bac, "desinstaller-demarrage.ps1"))
        code, sortie = lancer_powershell(
            [self.powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
             os.path.join(self.bac, "desinstaller-poste.ps1"), "-Confirme", "-SansPause"],
            nom="desinstaller-poste", env=dict(env))
        self.assertIn("Ilmanquedesinstaller-demarrage.ps1", _normaliser(sortie), sortie)
        self.assertFalse(os.path.exists(temoin), "un module de la session a été exécuté")


@unittest.skipUnless(os.name == "nt", "tâches et magasin de certificats : Windows seulement")
class RelecturesDuRetourSousWindows(Poste, unittest.TestCase):
    """Les relectures et le sujet : le retrait s'arrête, ou retient sa main, quand Windows ou un
    fichier ne disent pas ce qu'on croit."""

    @classmethod
    def setUpClass(cls):
        cls.exiger_un_poste_vierge()

    def setUp(self):
        self.bac = self.fabriquer_le_paquet()
        self.addCleanup(nu.effacer, self.bac)
        self.addCleanup(nu.effacer, self.pour_la_tablette)
        self.addCleanup(self.nettoyer_le_poste)

    def sous_faux(self, fabrique, *arguments):
        marque = os.path.join(self.bac, "marque.txt")
        code, sortie = self.lancer_sous_faux(
            self.bac, fabrique(marque), "desinstaller-poste.ps1",
            list(arguments) or ["-Confirme", "-SansPause"])
        self.assertTrue(os.path.exists(marque), "fausse commande jamais appelée :\n" + sortie)
        return code, sortie

    def autorite_du_dossier(self, sujet):
        """Un certificat au magasin, et son `autorite.crt` dans le dossier ; rend l'empreinte."""
        fichier = os.path.join(self.bac, "autorite.crt").replace("'", "''")
        _, sortie = self.powershell_court(
            "$c = New-SelfSignedCertificate -Subject '%s' -CertStoreLocation Cert:\\LocalMachine\\My; "
            "Export-Certificate -Cert $c -FilePath '%s' -Force | Out-Null; "
            "Import-Certificate -FilePath '%s' -CertStoreLocation Cert:\\LocalMachine\\Root | Out-Null; "
            "Remove-Item -LiteralPath ('Cert:\\LocalMachine\\My\\' + $c.Thumbprint) -Force; "
            "Write-Output ('EMPREINTE|' + $c.Thumbprint)" % (sujet, fichier, fichier),
            "autorite-d-essai")
        trouve = re.search(r"EMPREINTE\|([0-9A-F]{40})", sortie)
        self.assertIsNotNone(trouve, sortie)
        self.addCleanup(self.retirer_du_magasin, trouve.group(1))
        return trouve.group(1)

    def test_les_taches_sont_relues_apres_leur_retrait(self):
        self.enregistrer_une_tache(self.bac)
        code, sortie = self.sous_faux(faux_desenregistrement("return"))
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("estencoreenplace", _normaliser(sortie), sortie)
        self.assertIn("BilanPosturo", self.etat_du_poste()[0], sortie)

    def test_une_erreur_du_script_du_pilote_reste_visible(self):
        self.enregistrer_une_tache(self.bac)
        code, sortie = self.sous_faux(
            faux_desenregistrement("throw 'desenregistrement impossible (essai)'"))
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("desenregistrementimpossible", _normaliser(sortie), sortie)

    def test_le_magasin_est_relu_apres_la_suppression(self):
        empreinte = self.autorite_du_dossier("CN=Autorite Bilan Posturologique")
        code, sortie = self.sous_faux(faux_magasin_qui_garde)
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("encoredanslemagasin", _normaliser(sortie), sortie)
        self.assertTrue(self.est_dans_le_magasin(empreinte), sortie)

    def test_une_autre_racine_designee_par_autorite_crt_reste(self):
        empreinte = self.autorite_du_dossier("CN=Racine d un autre logiciel (essai)")
        os.makedirs(self.pour_la_tablette, exist_ok=True)
        copie = os.path.join(self.pour_la_tablette, "autorite.crt")
        with open(copie, "wb") as f:
            f.write(b"essai")
        code, sortie = self.desinstaller(self.bac, "-Confirme", "-SansPause")
        self.assertEqual(code, 0, sortie)
        self.assertIn("n'estpasl'autoritedubilan", _normaliser(sortie), sortie)
        self.assertTrue(self.est_dans_le_magasin(empreinte), sortie)
        self.assertTrue(os.path.isfile(copie), sortie)

    def test_le_mot_avec_son_accent_est_accepte(self):
        code, sortie = self.sous_faux(
            lambda marque: "function global:Read-Host { param($Prompt) "
                           "[System.IO.File]::WriteAllText('%s', 'appele'); "
                           "return ('D' + [char]0xE9 + 'sinstaller') }\n" % marque.replace("'", "''"),
            "-SansPause")
        self.assertEqual(code, 0, sortie)
        self.assertIn("Desinstallationterminee.", _normaliser(sortie), sortie)


# ---------------------------------------------------------------------------
# 8.e2.5 : l'annulation d'une première installation
# ---------------------------------------------------------------------------

@unittest.skipUnless(os.name == "nt", "magasin de certificats, tâches SYSTEM : Windows seulement")
class AnnulationSousWindows(Poste, unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.exiger_un_poste_vierge()

    def paquet(self):
        self.port = port_libre()
        bac = self.fabriquer_le_paquet(port=self.port)
        self.addCleanup(nu.effacer, bac)
        self.addCleanup(nu.effacer, self.pour_la_tablette)
        self.addCleanup(self.retirer_l_autorite, bac)
        self.addCleanup(self.nettoyer_le_poste)
        return bac

    def echouer(self, bac, *fabriques):
        """Une installation que les fausses commandes font échouer. Rend (code, sortie) après avoir
        vérifié que chaque fausse commande a bien été appelée."""
        marques = [os.path.join(bac, "marque-%d.txt" % rang) for rang in range(len(fabriques))]
        for marque in marques:
            if os.path.exists(marque):
                os.remove(marque)
        faux = "".join(fabrique(marque) for fabrique, marque in zip(fabriques, marques))
        code, sortie = self.lancer_sous_faux(bac, faux, "installer-poste.ps1",
                                             self.arguments_de_ci())
        for marque in marques:
            self.assertTrue(os.path.exists(marque), "fausse commande jamais appelée :\n" + sortie)
        return code, sortie

    def journal_lu(self, bac):
        lignes, defauts = lire_journal(self.journal(bac))
        self.assertEqual(defauts, [])
        return lignes

    def etapes_retirees(self, bac):
        return [f.get("etape") for e, f in self.journal_lu(bac) if e == "RETRAIT"]

    def test_une_premiere_installation_muette_est_annulee_puis_la_relance_reussit(self):
        bac = self.paquet()
        serveur_py = os.path.join(bac, "serveur", "serveur.py")
        with open(serveur_py, "rb") as f:
            source = f.read()
        self.assertEqual(source.count(PIED_DU_SERVEUR), 1)
        with open(serveur_py, "wb") as f:
            f.write(source.replace(PIED_DU_SERVEUR, PIED_EN_PANNE))
        panne = os.path.join(bac, "panne-d-essai")
        open(panne, "wb").close()
        configuration = sha256(os.path.join(bac, "config.json"))
        code, sortie = self.installer(bac, *self.arguments_de_ci())
        plat = _normaliser(sortie)
        self.assertNotEqual(code, 0, sortie)
        self.assertNotIn("Installationterminee", plat, sortie)
        self.assertIn("Leserveurnerepondpas", plat, sortie)
        self.assertIn("Nouvelleattenteduserveur(2sur2)", plat, sortie)
        # Ni tâche, ni règle, ni autorité ; la configuration, les clés et le Python restent.
        self.exiger_rien_de_pose(bac, sortie)
        self.assertEqual(sha256(os.path.join(bac, "config.json")), configuration)
        cles = [sha256(os.path.join(bac, n)) for n in
                ("cle.pem", "autorite-cle.pem", "autorite.crt", "certificat.pem")]
        self.assertTrue(os.path.isfile(self.python_exe), sortie)
        self.assertTrue(os.path.exists(os.path.join(bac, "installation.en-cours")), sortie)
        # L'erreur d'origine reste la dernière affichée, et une seule fois.
        self.assertGreater(plat.rfind("Leserveurnerepondpas"), plat.index("Annulation:"), sortie)
        self.assertEqual(plat.count("Leserveurnerepondpas:l'installation"), 1, sortie)
        lignes = self.journal_lu(bac)
        self.assertEqual(len([1 for e, f in lignes if e == "DEMARRAGE" and f.get("code") != "0"]),
                         3)
        self.assertEqual([e for e, _ in lignes if e in ("ECHEC", "REUSSITE")], ["ECHEC"])
        self.assertEqual(self.etapes_retirees(bac), ["1", "2", "3", "4"])
        self.assertEqual(lignes[-1][0], "FIN")
        # 8.e1.5 vaut aussi après un échec survenu au bout de la préparation.
        self.exiger_un_journal_sans_donnee(self.journal(bac), sortie)

        os.remove(panne)
        # Aucune tâche n'est restée : la relance reprend sans demander « oui ».
        self.exiger_une_reussite(bac, "reprise")
        self.assertEqual([sha256(os.path.join(bac, n)) for n in
                          ("cle.pem", "autorite-cle.pem", "autorite.crt", "certificat.pem")], cles)

    def test_ce_qui_etait_la_avant_l_installation_reste(self):
        bac = self.paquet()
        # Un premier essai, annulé, laisse l'autorité du cabinet dans le dossier.
        code, sortie = self.echouer(bac, faux_demarrage)
        self.assertNotEqual(code, 0, sortie)
        self.exiger_rien_de_pose(bac, sortie)
        # Puis la règle, l'autorité et la copie pour la tablette sont posées à la main.
        copie = os.path.join(self.pour_la_tablette, "autorite.crt")
        code, sortie = self.powershell_court(
            "$ErrorActionPreference = 'Stop'; Import-Certificate -FilePath '%s' "
            "-CertStoreLocation Cert:\\LocalMachine\\Root | Out-Null; "
            "New-NetFirewallRule -DisplayName '%s' -Direction Inbound -LocalPort %d -Protocol TCP "
            "-Action Allow -Profile Private | Out-Null; "
            "New-Item -ItemType Directory -Force -Path '%s' | Out-Null; "
            "Set-Content -LiteralPath '%s' -Value 'copie'"
            % (os.path.join(bac, "autorite.crt").replace("'", "''"), self.NOM_DE_LA_REGLE,
               self.port, self.pour_la_tablette, copie), "pose-a-la-main")
        self.assertEqual(code, 0, sortie)
        code, sortie = self.echouer(bac, faux_demarrage)
        self.assertNotEqual(code, 0, sortie)
        self.assertEqual(self.etat_du_poste(), (set(), True), sortie)
        self.assertTrue(self.est_dans_le_magasin(self.empreinte(bac)), sortie)
        # La copie reste ; la consigne, écrite par cette exécution, repart.
        self.assertEqual(os.listdir(self.pour_la_tablette), ["autorite.crt"], sortie)

    def test_dans_le_doute_rien_n_est_defait(self):
        bac = self.paquet()
        code, sortie = self.echouer(bac, faux_pare_feu_illisible, faux_demarrage)
        plat = _normaliser(sortie)
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("rienn'estannule", plat, sortie)
        self.assertIn("double-cliquersurDesinstaller", plat, sortie)
        self.assertNotIn("Annulation:", plat, sortie)
        self.assertEqual(self.etapes_retirees(bac), [])
        self.exiger_tout_en_place(bac, sortie)
        # Ce que l'écran annonce : Desinstaller retire tout.
        code, sortie = self.desinstaller(bac, "-Confirme", "-SansPause")
        self.assertEqual(code, 0, sortie)
        self.exiger_rien_de_pose(bac, sortie)

    def test_une_annulation_qui_echoue_nomme_desinstaller(self):
        bac = self.paquet()
        code, sortie = self.echouer(bac, faux_demarrage, faux_retrait_du_pare_feu)
        plat = _normaliser(sortie)
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("L'annulationn'estpascomplete", plat, sortie)
        self.assertIn("double-cliquersurDesinstaller", plat, sortie)
        # L'erreur d'origine reste la dernière affichée.
        self.assertGreater(plat.rfind("demarrageimpossible"),
                           plat.rfind("retraitdelaregleimpossible"), sortie)
        # L'étape 1 est faite, la 2 a échoué, rien au-delà.
        self.assertEqual(self.etat_du_poste(), (set(), True), sortie)
        self.assertTrue(self.est_dans_le_magasin(self.empreinte(bac)), sortie)
        self.assertEqual(self.etapes_retirees(bac), ["1"])
        self.assertEqual([f.get("etape") for e, f in self.journal_lu(bac) if e == "ECHEC"][-1], "2")
        # Le verrou a bien été rendu : une relance n'est pas refusée.
        self.exiger_une_reussite(bac, "reprise")

    # Le constat moyen de l'audit : une autre console installe pendant que la fenêtre attend.

    def secours(self, bac, reponse, *suite):
        """Une installation pendant laquelle les commandes de secours aboutissent ; `reponse` est
        ensuite donnée à la question, et `suite` fait éventuellement échouer la fenêtre."""
        args = [a for a in self.arguments_de_ci() if a != "-ReservationFaite"]
        pythonw = os.path.join(os.path.dirname(self.python_exe), "pythonw.exe")
        fabriques = (faux_commandes_de_secours(bac, self.adresse, pythonw, reponse),) + suite
        marques = [os.path.join(bac, "marque-%d.txt" % rang) for rang in range(len(fabriques))]
        faux = "".join(fabrique(marque) for fabrique, marque in zip(fabriques, marques))
        code, sortie = self.lancer_sous_faux(bac, faux, "installer-poste.ps1", args)
        for marque in marques:
            self.assertTrue(os.path.exists(marque), "fausse commande jamais appelée :\n" + sortie)
        with open(marques[0], "r", encoding="utf-8-sig") as f:
            self.assertEqual(f.read(), "0 0", "les commandes de secours ont échoué :\n" + sortie)
        return code, sortie

    def exiger_le_cabinet_des_secours_intact(self, bac, code, sortie):
        self.assertNotEqual(code, 0, sortie)
        plat = _normaliser(sortie)
        self.assertIn("apparueenservice", plat, sortie)
        self.assertIn("rienn'estannule", plat, sortie)
        self.assertEqual(self.etapes_retirees(bac), [], sortie)
        self.exiger_tout_en_place(bac, sortie)

    def test_les_secours_pendant_l_attente_puis_l_abandon(self):
        bac = self.paquet()
        code, sortie = self.secours(bac, "")
        self.assertIn("Reservationnonconfirmee", _normaliser(sortie), sortie)
        self.exiger_le_cabinet_des_secours_intact(bac, code, sortie)
        code, sante = self.sante(bac, self.port)
        self.assertEqual(code, 0, sante)

    def test_les_secours_puis_un_echec_apres_le_magasin(self):
        bac = self.paquet()
        code, sortie = self.secours(bac, "oui", faux_consigne_impossible)
        self.assertIn("consigneimpossible", _normaliser(sortie), sortie)
        self.exiger_le_cabinet_des_secours_intact(bac, code, sortie)
        code, sante = self.sante(bac, self.port)
        self.assertEqual(code, 0, sante)

    def test_les_secours_puis_un_echec_du_demarrage(self):
        bac = self.paquet()
        code, sortie = self.secours(bac, "oui", faux_demarrage)
        self.assertIn("demarrageimpossible", _normaliser(sortie), sortie)
        self.exiger_le_cabinet_des_secours_intact(bac, code, sortie)
        self.powershell_court("Start-ScheduledTask -TaskName 'BilanPosturo'", "relance")
        code, sante = self.sante(bac, self.port)
        self.assertEqual(code, 0, sante)

    def test_une_reservation_non_confirmee_ne_fait_rien_retirer(self):
        bac = self.paquet()
        args = [a for a in self.arguments_de_ci() if a != "-ReservationFaite"]
        code, sortie = self.lancer_sous_faux(
            bac, "function global:Read-Host { param($Prompt) return '' }\n", "installer-poste.ps1",
            args)
        plat = _normaliser(sortie)
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("Reservationnonconfirmee", plat, sortie)
        self.assertIn("RelancerInstaller.cmdreprend", plat, sortie)
        # Rien n'avait été posé : ni annulation, ni phrase qui l'annonce.
        self.assertNotIn("Annulation:", plat, sortie)
        self.assertNotIn("Cequiavaitetepose", plat, sortie)
        self.assertEqual(self.etapes_retirees(bac), [], sortie)
        self.exiger_rien_de_pose(bac, sortie)

    def test_apres_un_non_devant_un_vpn_la_relance_reussit(self):
        # La première fois, seul le VPN porte une route : la personne répond non. VPN coupé, la
        # seconde exécution relève les vraies cartes et va jusqu'au bout.
        bac = self.paquet()
        vpn = ("$env:BILAN_FAUSSES_CARTES = 'sur-liaison'\n%s\n"
               "function global:Read-Host { param($Prompt) Write-Host $Prompt; return 'non' }\n"
               % FAUX_RELEVE)
        arguments = [a for a in self.arguments_de_ci()
                     if a not in ("-ReservationFaite", "-Adresse", self.adresse)]
        code, sortie = self.lancer_sous_faux(bac, vpn, "installer-poste.ps1", arguments)
        plat = _normaliser(sortie)
        self.assertNotEqual(code, 0, sortie)
        self.assertLess(plat.index("Cettecarteestvirtuelle"), plat.index("Taperoui"), sortie)
        self.assertIn("Reservationnonconfirmee", plat, sortie)
        self.exiger_rien_de_pose(bac, sortie)
        self.assertFalse(os.path.exists(os.path.join(bac, "certificat.pem")))
        sortie = self.exiger_une_reussite(bac, "reprise")
        self.assertIn("AdressedecePC:%s" % self.adresse, _normaliser(sortie), sortie)

    def test_un_arret_du_pipeline_joue_l_annulation(self):
        # Ce que fait Ctrl+C : aucun `catch`, les seuls `finally`. Le vrai Ctrl+C est sur la VM.
        bac = self.paquet()
        _, sortie = self.echouer(bac, lambda marque: faux_demarrage(marque, ARRET_DU_PIPELINE))
        self.exiger_rien_de_pose(bac, sortie)
        lignes = self.journal_lu(bac)
        self.assertEqual([e for e, _ in lignes if e in ("ECHEC", "REUSSITE")], [])
        self.assertEqual(self.etapes_retirees(bac), ["1", "2", "3", "4"])
        self.assertEqual(lignes[-1][0], "FIN")
        self.assertNotEqual(lignes[-1][1].get("code"), "0")
        self.assertTrue(os.path.exists(os.path.join(bac, "installation.en-cours")), sortie)


# ---------------------------------------------------------------------------
# L'étape 3 devant une carte que Windows n'arrive pas à décrire, et le choix d'une interface
# ---------------------------------------------------------------------------

# Un PC de remplacement, chargé avant le script : les cartes se décrivent par
# BILAN_FAUSSES_CARTES, une par rang (son InterfaceIndex), et les quatre commandes du réseau
# répondent de la même description. `Get-NetIPConfiguration` n'est plus appelée par le script :
# elle reste ici parce qu'elle reproduit la panne réelle (run 51144371547), une erreur
# d'affectation au milieu de la description, que le relevé d'avant e4 ne survivait pas sous un
# `try`. La même forme d'erreur sort des commandes lues carte par carte.
#   bonne, debranchee : une carte décrite, en service ou non
#   illisible         : la lecture de la carte lève l'erreur d'affectation
#   double            : deux adaptateurs pour le même numéro, la cause de la panne réelle
#   virtuelle         : adaptateur non matériel (VPN, commutateur Hyper-V)
#   sur-liaison       : route par défaut sans passerelle, NextHop 0.0.0.0 (VPN)
#   sans-propriete    : adaptateur qui ne dit pas s'il est matériel
#   deux-routes       : deux routes par défaut, la moins bonne rendue la première
#   deux-adresses     : deux adresses sur la carte
#   sans-adresse      : la lecture des adresses lève l'erreur d'affectation
#   panne             : une erreur qui n'arrête rien, et la carte disparaît avec elle
#   tout              : le relevé entier lève, plus aucune carte
FAUX_RELEVE = r"""
function Get-FaussesCartes { @($env:BILAN_FAUSSES_CARTES -split ';') }

# Un tableau ne se convertit pas en nombre : erreur d'affectation a coup sur, de la meme famille
# que la vraie (ExceptionWhenSetting). Ecrite dans chaque fonction, jamais dans un appel a part.
function Get-NetIPConfiguration {
    [CmdletBinding()]
    param()
    if ((Get-FaussesCartes) -contains "tout") {
        $piege = New-Object System.Timers.Timer
        $piege.Interval = @(1, 2)
    }
    $rang = 0
    foreach ($nom in (Get-FaussesCartes)) {
        $rang++
        $carte = [pscustomobject]@{
            InterfaceAlias     = "Carte $rang"
            NetAdapter         = $null
            IPv4DefaultGateway = @([pscustomobject]@{ NextHop = "192.168.$rang.1" })
            IPv4Address        = @([pscustomobject]@{ IPAddress = "192.168.$rang.10"; PrefixOrigin = "Dhcp" })
        }
        if ($nom -eq "panne") {
            Write-Error "panne du releve"
            continue
        }
        if ($nom -eq "debranchee") {
            $carte.NetAdapter = [pscustomobject]@{ Status = "Disconnected"; MacAddress = "00-11-22-33-44-0$rang" }
        } elseif (@("illisible", "double", "sans-adresse") -contains $nom) {
            $piege = New-Object System.Timers.Timer
            $piege.Interval = @(1, 2)
        } else {
            $carte.NetAdapter = [pscustomobject]@{ Status = "Up"; MacAddress = "00-11-22-33-44-0$rang" }
        }
        $carte
    }
    # Ce qu'un Windows sain laisse toujours dans -ErrorVariable : une route ou un profil absent.
    Write-Error -Message "aucun objet trouve" -ErrorId "CmdletizationQuery_NotFound"
}

function Get-NetRoute {
    [CmdletBinding()]
    param($AddressFamily, $DestinationPrefix)
    if ($AddressFamily -ne "IPv4" -or $DestinationPrefix -ne "0.0.0.0/0") {
        throw "requete de route inattendue"
    }
    if ((Get-FaussesCartes) -contains "tout") {
        $piege = New-Object System.Timers.Timer
        $piege.Interval = @(1, 2)
    }
    $rang = 0
    foreach ($nom in (Get-FaussesCartes)) {
        $rang++
        if ($nom -eq "panne") {
            Write-Error "panne du releve"
            continue
        }
        $passerelle = "192.168.$rang.1"
        if ($nom -eq "sur-liaison") { $passerelle = "0.0.0.0" }
        if ($nom -eq "deux-routes") {
            [pscustomobject]@{ InterfaceIndex = $rang; InterfaceAlias = "Carte $rang"; NextHop = "192.168.$rang.254"; RouteMetric = 500 }
        }
        [pscustomobject]@{ InterfaceIndex = $rang; InterfaceAlias = "Carte $rang"; NextHop = $passerelle; RouteMetric = 25 }
    }
    Write-Error -Message "aucun objet trouve" -ErrorId "CmdletizationQuery_NotFound_DestinationPrefix"
}

function Get-NetAdapter {
    [CmdletBinding()]
    param($InterfaceIndex)
    $nom = @(Get-FaussesCartes)[$InterfaceIndex - 1]
    if ($nom -eq "illisible") {
        $piege = New-Object System.Timers.Timer
        $piege.Interval = @(1, 2)
        return
    }
    $etat = "Up"
    if ($nom -eq "debranchee") { $etat = "Disconnected" }
    if ($nom -eq "sans-propriete") {
        [pscustomobject]@{ Status = $etat; MacAddress = "00-11-22-33-44-0$InterfaceIndex" }
    } else {
        [pscustomobject]@{ Status = $etat; MacAddress = "00-11-22-33-44-0$InterfaceIndex"; HardwareInterface = ($nom -ne "virtuelle") }
    }
    if ($nom -eq "double") {
        [pscustomobject]@{ Status = $etat; MacAddress = "00-11-22-33-44-99" }
    }
    Write-Error -Message "aucun objet trouve" -ErrorId "CmdletizationQuery_NotFound_InterfaceIndex"
}

function Get-NetIPAddress {
    [CmdletBinding()]
    param($InterfaceIndex, $AddressFamily)
    if (@(Get-FaussesCartes)[$InterfaceIndex - 1] -eq "sans-adresse") {
        $piege = New-Object System.Timers.Timer
        $piege.Interval = @(1, 2)
        return
    }
    [pscustomobject]@{ IPAddress = "192.168.$InterfaceIndex.10"; PrefixOrigin = "Dhcp" }
    if (@(Get-FaussesCartes)[$InterfaceIndex - 1] -eq "deux-adresses") {
        [pscustomobject]@{ IPAddress = "192.168.$InterfaceIndex.11"; PrefixOrigin = "Dhcp" }
    }
    Write-Error -Message "aucun objet trouve" -ErrorId "CmdletizationQuery_NotFound_InterfaceIndex"
}
"""


class FauxReleveEcrivable(unittest.TestCase):
    """Sur les trois systèmes : le faux relevé s'écrit en ASCII, sans BOM, pour PowerShell 5.1.
    Un accent dans ses commentaires ne se verrait sinon que dans les jobs Windows."""

    def test_le_faux_releve_est_ascii(self):
        self.assertTrue(FAUX_RELEVE.isascii())


@unittest.skipUnless(os.name == "nt", "preparer-poste.ps1 : Windows seulement")
class EtapeReseauSousWindows(Poste, unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.exiger_un_lanceur_jetable()
        cls.bac = cls.fabriquer_un_bac()
        cls.addClassCleanup(nu.effacer, cls.bac)
        cls.module = os.path.join(cls.bac, "faux-releve.psm1")
        with open(cls.module, "w", encoding="ascii", newline="\r\n") as f:
            f.write(FAUX_RELEVE)

    def lancer(self, instruction, cartes, entree=""):
        # Par un script lancé avec -File, comme au double-clic : -File exécute à la portée
        # GLOBALE, et c'est ce « Stop » global que voit la fonction d'un module. Par -Command,
        # il resterait dans la portée du script et l'erreur n'arrêterait rien.
        enveloppe = os.path.join(self.bac, "enveloppe-releve.ps1")
        with open(enveloppe, "w", encoding="utf-8-sig", newline="\r\n") as f:
            f.write('$ErrorActionPreference = "Stop"\nImport-Module \'%s\'\n%s\n'
                    % (self.module, instruction))
        resultat = subprocess.run(
            [self.powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", enveloppe],
            input=entree.encode("ascii"), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=300, env=environnement_windows_powershell(
                dict(os.environ, BILAN_FAUSSES_CARTES=cartes)))
        sortie = resultat.stdout.decode("utf-8", "replace")
        return resultat.returncode, _normaliser(sortie), sortie

    def etape_3(self, cartes, suivi=False, entree="", adresse=None, sous_try=False,
                absente=None, reservation=True, reponse=None):
        appel = "& '%s' -ArreterApres 3" % os.path.join(self.bac, "preparer-poste.ps1")
        if reservation:
            appel += " -ReservationFaite"
        if adresse:
            appel += " -Adresse " + adresse
        if suivi:
            appel += " -Suivi { param($e, $a, $p) Write-Host ('SUIVI|' + $e + '|' + $a) }"
        if reponse is not None:
            # Entrée redirigée, Windows PowerShell n'écrit pas l'invite : cette fausse le fait,
            # sans quoi rien ne situe la question dans la sortie.
            appel = ("function Read-Host { param($Prompt) Write-Host ('INVITE|' + $Prompt); "
                     "'%s' }\n%s" % (reponse, appel))
        if absente:
            # Un alias passe avant toute fonction : la commande ne s'exécute pas du tout.
            appel = "Set-Alias -Name %s -Value Commande-Absente\n%s" % (absente, appel)
        if sous_try:
            # Comme sous installer-poste.ps1. « BRUT » ne sort que d'une erreur d'affectation
            # qui aurait traversé le script : un refus voulu garde son seul message.
            appel = ("try {\n%s\n} catch {\n"
                     "if ($_.FullyQualifiedErrorId -eq 'ExceptionWhenSetting') { Write-Host 'BRUT' }\n"
                     "Write-Host $_.Exception.Message\nexit 9\n}" % appel)
        code, plat, sortie = self.lancer(appel + "\nexit $LASTEXITCODE", cartes, entree)
        self.assertNotIn("BRUT", plat, sortie)
        return code, plat, sortie

    def test_le_faux_releve_est_bien_fatal_sans_le_parametre(self):
        # Le témoin de l'instrument : sans lui, les tests suivants passeraient à vide.
        code, plat, sortie = self.lancer(
            "$lues = @(Get-NetIPConfiguration)\nWrite-Host ('LUES|' + $lues.Count)",
            "illisible;bonne")
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("Interval", plat, sortie)
        self.assertNotIn("LUES|", plat, sortie)
        code, plat, sortie = self.lancer(
            "$lues = @(Get-NetIPConfiguration -ErrorAction SilentlyContinue)\n"
            "Write-Host ('LUES|' + $lues.Count)", "illisible;bonne")
        self.assertEqual(code, 0, sortie)
        self.assertIn("LUES|2", plat, sortie)

    def test_sous_un_try_silentlycontinue_ne_retient_pas_l_erreur(self):
        # La cause prouvée du défaut d'e1 : la même lecture, la même préférence, et un `try`
        # autour de l'appel. L'erreur, qui n'arrêtait que l'instruction, est attrapée, et avec
        # elle TOUTES les cartes, la bonne comprise.
        code, plat, sortie = self.lancer(
            "try {\n$lues = @(Get-NetIPConfiguration -ErrorAction SilentlyContinue)\n"
            "Write-Host ('LUES|' + $lues.Count)\n} catch {\n"
            "Write-Host ('ATTRAPE|' + $_.FullyQualifiedErrorId)\n}", "illisible;bonne")
        self.assertEqual(code, 0, sortie)
        self.assertIn("ATTRAPE|ExceptionWhenSetting", plat, sortie)
        self.assertNotIn("LUES|", plat, sortie)

    def test_sous_l_installateur_une_carte_illisible_n_arrete_rien(self):
        # Le chemin du double-clic, par le vrai installer-poste.ps1 et son `try`. La réservation
        # n'est pas confirmée : l'installation s'arrête à l'étape 3, après le choix.
        bac = self.fabriquer_le_paquet()
        self.addCleanup(nu.effacer, bac)
        appel = ("& '%s' -DerogationChiffrement 'essai CI' -SansPause"
                 % os.path.join(bac, "installer-poste.ps1"))
        for adresse, entree in ((" -Adresse 192.168.2.10", "non\r\n"), ("", "1\r\nnon\r\n")):
            with self.subTest(adresse=adresse or "menu du double-clic"):
                code, plat, sortie = self.lancer(
                    appel + adresse + "\nexit $LASTEXITCODE", "illisible;bonne", entree)
                self.assertNotEqual(code, 0, sortie)
                self.assertIn("n'apaspudecrirelacarte'Carte1'", plat, sortie)
                self.assertIn("AdressedecePC:192.168.2.10", plat, sortie)
                self.assertIn("L'installations'estarretee:Reservationnonconfirmee", plat, sortie)

    def test_une_carte_illisible_est_signalee_et_non_fatale(self):
        # Avec -Adresse, le choix est fait par la personne : le relevé poursuit.
        for cartes in ("illisible;bonne", "double;bonne"):
            for sous_try in (False, True):
                with self.subTest(cartes=cartes, sous_try=sous_try):
                    code, plat, sortie = self.etape_3(cartes, adresse="192.168.2.10",
                                                      sous_try=sous_try)
                    self.assertEqual(code, 0, sortie)
                    self.assertIn("n'apaspudecrirelacarte'Carte1'", plat, sortie)
                    self.assertIn("AdressedecePC:192.168.2.10", plat, sortie)
                    self.assertIn("AdresseMAC:00-11-22-33-44-02", plat, sortie)
                    self.assertIn("Passerelle(box):192.168.2.1", plat, sortie)
                    self.assertIn("http://192.168.2.1)", plat, sortie)
                    self.assertIn("Arretdemandeapresl'etape3", plat, sortie)

    def test_une_carte_illisible_interdit_le_choix_automatique(self):
        for sous_try in (False, True):
            with self.subTest(sous_try=sous_try):
                code, plat, sortie = self.etape_3("illisible;bonne", sous_try=sous_try)
                self.assertNotEqual(code, 0, sortie)
                self.assertIn("relanceravec-Adresse", plat, sortie)
                self.assertNotIn("AdressedecePC:", plat, sortie)
                # Au double-clic, la seule carte lisible est proposée, et il faut la désigner.
                code, plat, sortie = self.etape_3("illisible;bonne", suivi=True, entree="1\r\n",
                                                  sous_try=sous_try)
                self.assertEqual(code, 0, sortie)
                self.assertIn("1.Carte2:192.168.2.10", plat, sortie)
                self.assertIn("AdressedecePC:192.168.2.10", plat, sortie)

    def test_la_vraie_carte_aboutit_entre_deux_illisibles(self):
        for sous_try in (False, True):
            with self.subTest(sous_try=sous_try):
                code, plat, sortie = self.etape_3("illisible;bonne;double", suivi=True,
                                                  entree="1\r\n", sous_try=sous_try)
                self.assertEqual(code, 0, sortie)
                self.assertIn("lacarte'Carte1'", plat, sortie)
                self.assertIn("lacarte'Carte3'", plat, sortie)
                self.assertIn("1.Carte2:192.168.2.10", plat, sortie)
                self.assertNotIn("2.Carte", plat, sortie)
                self.assertIn("AdressedecePC:192.168.2.10", plat, sortie)

    def test_une_erreur_du_releve_interdit_le_choix_automatique(self):
        # Une carte disparaît avec l'erreur : celle qui reste n'est pas choisie d'office.
        for cartes in ("panne;bonne", "sans-adresse;bonne"):
            for sous_try in (False, True):
                with self.subTest(cartes=cartes, sous_try=sous_try):
                    code, plat, sortie = self.etape_3(cartes, sous_try=sous_try)
                    self.assertNotEqual(code, 0, sortie)
                    self.assertIn("asignaleuneerreur", plat, sortie)
                    self.assertIn("relanceravec-Adresse", plat, sortie)
                    self.assertNotIn("AdressedecePC:", plat, sortie)
                    code, plat, sortie = self.etape_3(cartes, suivi=True, entree="1\r\n",
                                                      sous_try=sous_try)
                    self.assertEqual(code, 0, sortie)
                    self.assertIn("1.Carte2:192.168.2.10", plat, sortie)
                    code, plat, sortie = self.etape_3(cartes, adresse="192.168.2.10",
                                                      sous_try=sous_try)
                    self.assertEqual(code, 0, sortie)
                    self.assertIn("asignaleuneerreur", plat, sortie)

    def test_une_commande_absente_est_une_erreur_du_releve(self):
        # Un module de Windows cassé : -ErrorVariable ne reçoit rien d'une commande qui ne
        # s'exécute pas, seul le `catch` de chaque lecture peut le dire.
        for commande in ("Get-NetRoute", "Get-NetAdapter", "Get-NetIPAddress"):
            for sous_try in (False, True):
                with self.subTest(commande=commande, sous_try=sous_try):
                    code, plat, sortie = self.etape_3("bonne", sous_try=sous_try, absente=commande)
                    self.assertNotEqual(code, 0, sortie)
                    self.assertIn("asignaleuneerreur", plat, sortie)
                    self.assertIn("Lerelevedescartesreseauaechoue", plat, sortie)
                    self.assertNotIn("PCnonrelie", plat, sortie)

    def test_une_absence_de_route_ou_de_profil_n_est_pas_une_panne(self):
        for sous_try in (False, True):
            with self.subTest(sous_try=sous_try):
                code, plat, sortie = self.etape_3("bonne", sous_try=sous_try)
                self.assertEqual(code, 0, sortie)
                self.assertIn("AdressedecePC:192.168.1.10", plat, sortie)
                self.assertNotIn("asignaleuneerreur", plat, sortie)

    def test_le_releve_reel_du_poste_choisit_seul(self):
        # Sans faux module. Le témoin d'abord : une recherche vide de chacune des trois
        # commandes laisse bien une erreur, et son identifiant est celui que le script écarte.
        environnement = environnement_windows_powershell(dict(os.environ))

        def lancer(*arguments):
            resultat = subprocess.run(
                [self.powershell, "-NoProfile", "-ExecutionPolicy", "Bypass"] + list(arguments),
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                timeout=300, env=environnement)
            sortie = resultat.stdout.decode("utf-8", "replace")
            return resultat.returncode, _normaliser(sortie), sortie

        code, plat, sortie = lancer(
            "-Command",
            "$e = @(); "
            "try { $null = Get-NetRoute -AddressFamily IPv4 -DestinationPrefix '198.51.100.0/24' "
            "-ErrorAction SilentlyContinue -ErrorVariable +e; "
            "$null = Get-NetAdapter -InterfaceIndex 65000 -ErrorAction SilentlyContinue "
            "-ErrorVariable +e; "
            "$null = Get-NetIPAddress -InterfaceIndex 65000 -AddressFamily IPv4 "
            "-ErrorAction SilentlyContinue -ErrorVariable +e } catch { Write-Host 'LEVE' }; "
            "$e | ForEach-Object { Write-Host ('ID|' + $_.FullyQualifiedErrorId) }")
        self.assertEqual(code, 0, sortie)
        self.assertNotIn("LEVE", plat, sortie)
        identifiants = re.findall(r"ID\|(\S+)", sortie)
        self.assertGreaterEqual(len(identifiants), 3, sortie)
        for identifiant in identifiants:
            self.assertTrue(identifiant.startswith("CmdletizationQuery_NotFound"), sortie)

        # Puis le relevé lui-même, sous un `try` comme au double-clic.
        enveloppe = os.path.join(self.bac, "enveloppe-reelle.ps1")
        with open(enveloppe, "w", encoding="utf-8-sig", newline="\r\n") as f:
            f.write('$ErrorActionPreference = "Stop"\ntry {\n& \'%s\' -ArreterApres 3 '
                    '-ReservationFaite\n} catch { Write-Host $_.Exception.Message; exit 9 }\n'
                    'exit $LASTEXITCODE\n' % os.path.join(self.bac, "preparer-poste.ps1"))
        code, plat, sortie = lancer("-File", enveloppe)
        self.assertEqual(code, 0, sortie)
        choisie = re.search(r"Adresse de ce PC : ([0-9.]+)", sortie)
        self.assertIsNotNone(choisie, sortie)
        # L'autre lecture de Windows, indépendante de celle du script, donne la même.
        self.assertIn(choisie.group(1), nu.adresses_privees_de_l_interface(self.powershell))
        self.assertNotIn("asignaleuneerreur", plat, sortie)
        self.assertNotIn("n'apaspudecrire", plat, sortie)
        # Ce que la personne recopie dans la box vient bien des trois commandes réelles.
        self.assertRegex(sortie, r"Adresse MAC\s*: [0-9A-F]{2}(-[0-9A-F]{2}){5}")
        self.assertRegex(sortie, r"Passerelle \(box\)\s*: [0-9]+(\.[0-9]+){3}")
        # Le nom de la carte, que le menu et les avertissements affichent, est porté par la route.
        virtuelle = "Cettecarteestvirtuelle" in plat
        code, plat, sortie = lancer(
            "-Command", "Get-NetRoute -AddressFamily IPv4 -DestinationPrefix '0.0.0.0/0' | "
                        "ForEach-Object { $a = Get-NetAdapter -InterfaceIndex $_.InterfaceIndex; "
                        "Write-Host ('CARTE|' + $_.InterfaceAlias + '|' + $a.HardwareInterface + "
                        "'|' + $_.NextHop + '|' + $_.RouteMetric) }")
        self.assertEqual(code, 0, sortie)
        sys.stderr.write("ROUTES_PAR_DEFAUT\n%s\n" % sortie.strip())
        cartes = re.findall(r"CARTE\|([^|\r\n]+)\|(True|False)\|([0-9.]+)\|([0-9]+)", sortie)
        # Les trois propriétés lues par le script existent sur un vrai Windows : absente,
        # `HardwareInterface` ne déclencherait jamais rien.
        self.assertTrue(cartes, sortie)
        if len(cartes) == 1:
            self.assertEqual(virtuelle, cartes[0][1] == "False" or cartes[0][2] == "0.0.0.0",
                             sortie)

    def test_un_releve_en_echec_ne_dit_pas_pc_non_relie(self):
        for cartes in ("illisible", "panne", "double", "tout", "tout;bonne"):
            for sous_try in (False, True):
                with self.subTest(cartes=cartes, sous_try=sous_try):
                    code, plat, sortie = self.etape_3(cartes, sous_try=sous_try)
                    self.assertNotEqual(code, 0, sortie)
                    self.assertIn("Lerelevedescartesreseauaechoue", plat, sortie)
                    self.assertIn("cartesreseauvirtuelles", plat, sortie)
                    self.assertNotIn("PCnonrelie", plat, sortie)
        for sous_try in (False, True):
            with self.subTest(sous_try=sous_try):
                code, plat, sortie = self.etape_3("debranchee", sous_try=sous_try)
                self.assertNotEqual(code, 0, sortie)
                self.assertIn("PCnonrelie", plat, sortie)

    VIRTUELLE = "Cettecarteestvirtuelle(VPNouHyper-V)"

    def test_la_passerelle_affichee_est_celle_de_la_carte_choisie(self):
        for entree, rang in (("1\r\n", 1), ("2\r\n", 2)):
            with self.subTest(rang=rang):
                code, plat, sortie = self.etape_3("bonne;bonne", suivi=True, entree=entree)
                self.assertEqual(code, 0, sortie)
                self.assertIn("Passerelle(box):192.168.%d.1" % rang, plat, sortie)
                self.assertIn("AdresseMAC:00-11-22-33-44-0%d" % rang, plat, sortie)

    def test_deux_routes_sur_une_carte_la_plus_faible_metrique_est_affichee(self):
        for sous_try in (False, True):
            with self.subTest(sous_try=sous_try):
                code, plat, sortie = self.etape_3("deux-routes", suivi=True, sous_try=sous_try)
                self.assertEqual(code, 0, sortie)
                self.assertIn("Passerelle(box):192.168.1.1", plat, sortie)
                self.assertNotIn("192.168.1.254", plat, sortie)
                # Une seule carte : aucun menu.
                self.assertNotIn("1.Carte1", plat, sortie)

    def test_deux_adresses_sur_une_carte_font_deux_choix(self):
        for sous_try in (False, True):
            with self.subTest(sous_try=sous_try):
                code, plat, sortie = self.etape_3("deux-adresses", sous_try=sous_try)
                self.assertNotEqual(code, 0, sortie)
                self.assertIn("plusieursinterfacesouadresses", plat, sortie)
                code, plat, sortie = self.etape_3("deux-adresses", suivi=True, entree="2\r\n",
                                                  sous_try=sous_try)
                self.assertEqual(code, 0, sortie)
                self.assertIn("2.Carte1:192.168.1.11", plat, sortie)
                self.assertIn("AdressedecePC:192.168.1.11", plat, sortie)
                self.assertIn("AdresseMAC:00-11-22-33-44-01", plat, sortie)
                self.assertIn("Passerelle(box):192.168.1.1", plat, sortie)
                code, plat, sortie = self.etape_3("deux-adresses", adresse="192.168.1.11",
                                                  sous_try=sous_try)
                self.assertEqual(code, 0, sortie)
                self.assertIn("AdressedecePC:192.168.1.11", plat, sortie)

    def test_une_carte_virtuelle_ou_sur_liaison_est_signalee_avant_la_question(self):
        # Ni refus ni menu : la carte est retenue, et la personne prévenue avant de confirmer.
        for cartes in ("virtuelle", "sur-liaison"):
            for sous_try in (False, True):
                with self.subTest(cartes=cartes, sous_try=sous_try):
                    code, plat, sortie = self.etape_3(cartes, suivi=True, reponse="oui",
                                                      reservation=False, sous_try=sous_try)
                    self.assertEqual(code, 0, sortie)
                    self.assertNotIn("1.Carte1", plat, sortie)
                    self.assertIn(self.VIRTUELLE, plat, sortie)
                    self.assertIn("repondrenon,lecouper,puisrelancer", plat, sortie)
                    self.assertIn("INVITE|Taperoui", plat, sortie)
                    self.assertLess(plat.index(self.VIRTUELLE), plat.index("INVITE|Taperoui"),
                                    sortie)
                    code, plat, sortie = self.etape_3(cartes, suivi=True, reponse="non",
                                                      reservation=False, sous_try=sous_try)
                    self.assertNotEqual(code, 0, sortie)
                    self.assertIn("Reservationnonconfirmee", plat, sortie)

    def test_la_carte_virtuelle_est_signalee_au_menu_et_par_adresse(self):
        for cartes in ("bonne;virtuelle", "bonne;sur-liaison"):
            with self.subTest(cartes=cartes):
                for entree, attendu in (("2\r\n", True), ("1\r\n", False)):
                    code, plat, sortie = self.etape_3(cartes, suivi=True, entree=entree)
                    self.assertEqual(code, 0, sortie)
                    self.assertEqual(self.VIRTUELLE in plat, attendu, sortie)
                for adresse, attendu in (("192.168.2.10", True), ("192.168.1.10", False)):
                    code, plat, sortie = self.etape_3(cartes, adresse=adresse)
                    self.assertEqual(code, 0, sortie)
                    self.assertEqual(self.VIRTUELLE in plat, attendu, sortie)

    def test_une_carte_materielle_ou_muette_sur_ce_point_ne_declenche_rien(self):
        for cartes in ("bonne", "sans-propriete"):
            for sous_try in (False, True):
                with self.subTest(cartes=cartes, sous_try=sous_try):
                    code, plat, sortie = self.etape_3(cartes, sous_try=sous_try)
                    self.assertEqual(code, 0, sortie)
                    self.assertNotIn("virtuelle", plat, sortie)

    def test_le_menu_d_un_releve_incomplet_dit_quoi_faire_si_la_carte_manque(self):
        sortir = "couperleVPN,redemarrerlePC,puisrelancer."
        for sous_try in (False, True):
            with self.subTest(sous_try=sous_try):
                code, plat, sortie = self.etape_3("illisible;bonne", suivi=True, entree="1\r\n",
                                                  sous_try=sous_try)
                self.assertEqual(code, 0, sortie)
                self.assertIn("n'enchoisiraucune(appuyersurEntree):", plat, sortie)
                self.assertIn(sortir, plat, sortie)
                # Au double-clic, aucune ligne de commande n'est demandée.
                self.assertNotIn("-Adresse", plat, sortie)
                code, plat, sortie = self.etape_3("illisible;bonne", suivi=True, entree="\r\n",
                                                  sous_try=sous_try)
                self.assertNotEqual(code, 0, sortie)
                refus = plat[plat.index("Numerohorsdelaliste"):]
                self.assertIn("aucunecartechoisie.", refus, sortie)
                self.assertIn(sortir, refus, sortie)
                self.assertNotIn("taperl'un", refus, sortie)
                self.assertNotIn("-Adresse", plat, sortie)
                # Une liste complète : ni consigne sous le menu, ni dans le refus.
                code, plat, sortie = self.etape_3("bonne;bonne", suivi=True, entree="\r\n",
                                                  sous_try=sous_try)
                self.assertNotEqual(code, 0, sortie)
                self.assertIn("taperl'undesnumerosaffiches", plat, sortie)
                self.assertNotIn("VPN", plat, sortie)

    def test_deux_interfaces_se_departagent_a_l_ecran_sous_suivi(self):
        code, plat, sortie = self.etape_3("bonne;bonne", suivi=True, entree="2\r\n")
        self.assertEqual(code, 0, sortie)
        self.assertIn("1.Carte1:192.168.1.10", plat, sortie)
        self.assertIn("2.Carte2:192.168.2.10", plat, sortie)
        self.assertIn("SUIVI|3|192.168.2.10", plat, sortie)
        for etape in (0, 1, 2):
            self.assertIn("SUIVI|%d|" % etape, plat, sortie)

    def test_un_numero_hors_de_la_liste_est_refuse(self):
        for entree in ("3\r\n", "0\r\n", "\r\n", "deux\r\n"):
            with self.subTest(entree=entree):
                code, plat, sortie = self.etape_3("bonne;bonne", suivi=True, entree=entree)
                self.assertNotEqual(code, 0, sortie)
                self.assertIn("Numerohorsdelaliste", plat, sortie)
                self.assertNotIn("AdressedecePC:", plat, sortie)

    def test_sans_suivi_rien_ne_change(self):
        code, plat, sortie = self.etape_3("bonne;bonne", entree="2\r\n")
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("relanceravec-Adresse", plat, sortie)


if __name__ == "__main__":
    unittest.main()
