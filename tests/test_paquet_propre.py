"""C9-T4 e1 — le paquet d'un client ne porte rien d'un autre, et ce qu'on y lit est vrai.

Les valeurs du cabinet pilote ne sont écrites NULLE PART ici : elles sont lues à l'exécution dans
le commit en production au cabinet, déjà public. Un échec nomme le fichier et la nature, jamais la
valeur : le journal de l'intégration continue est public. D'où les `assertEqual(..., [])` sur des
couples (fichier, nature), et aucun `assertIn` d'une valeur dans un texte.

Ce qui n'est PAS cherché : les cinq couleurs du pilote (`formulaire/style.css`, décision D-O2
encore ouverte) et les images (icônes et logo par défaut), qu'une recherche de texte ne voit pas.

Le paquet est le VRAI, fabriqué par `outils/faire-paquet.sh` dans une copie `git ls-files -z` du
dépôt : un fichier neuf doit donc être indexé pour y figurer.

    python3 -m unittest tests.test_paquet_propre
"""

import ast
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
import zipfile
from html.parser import HTMLParser
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "serveur"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_paquet  # noqa: E402

# Le commit en production au cabinet (les valeurs cherchées) et celui que le jour J livre (les
# listes que la mise à jour installée appliquera). Des SHA complets, jamais des étiquettes.
REFERENCE_DU_PILOTE = "d43350a0cf20fef5672eadc7bcb6f67e156dc977"
REFERENCE_DU_CLIENT_DE_MISE_A_JOUR = "25364a6a0c5ef764b765e89654df090cb20822b4"

CLIENT = "cabinet-99"
SCRIPTS_DU_POSTE_NU = ("preparer-poste.ps1", "installer-poste.ps1", "Installer.cmd",
                       "desinstaller-poste.ps1", "Desinstaller.cmd")
# Le produit s'installe là chez tout le monde : ce n'est pas une valeur du pilote.
DOSSIER_DU_PRODUIT = "c:\\bilanposturo"
OUTILS = all(shutil.which(n) for n in ("sh", "zip", "unzip", "python3", "git"))
SECOURS = RACINE / "outils" / "paquet" / "secours.html"


# ---------------------------------------------------------------------------
# Les valeurs du pilote
# ---------------------------------------------------------------------------

def lire_au_commit(commit, chemin):
    resultat = subprocess.run(["git", "show", "%s:%s" % (commit, chemin)],
                              cwd=str(RACINE), capture_output=True)
    if resultat.returncode != 0:
        raise AssertionError("%s illisible au commit %s : un clone complet est requis"
                             % (chemin, commit[:10]))
    return resultat.stdout


def normaliser(texte):
    """Casse ignorée ; `\\\\` d'un JSON ou d'un code source ramené à `\\`."""
    return texte.replace("\\\\", "\\").casefold()


def valeurs_du_pilote():
    """{nature: [valeurs normalisées]}. Échoue si une nature est vide : la garde ne garderait rien."""
    mode_d_emploi = lire_au_commit(REFERENCE_DU_PILOTE, "docs/Mode_emploi.md").decode("utf-8")
    page = lire_au_commit(REFERENCE_DU_PILOTE, "formulaire/index.html").decode("utf-8")
    adresses = re.findall(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])", mode_d_emploi)
    chemins = [c.rstrip(".,;:\\") for c in
               re.findall(r"[A-Za-z]:\\[^\s`\"'<>|)]+", mode_d_emploi)]
    chemins = [c for c in chemins if not normaliser(c).startswith(DOSSIER_DU_PRODUIT)]
    bloc = re.search(r'<section id="infos_podo">(.*?)</section>', page, re.DOTALL)
    lignes = [] if bloc is None else [
        html.unescape(ligne).strip() for ligne in re.split(r"<[^>]*>|\n", bloc.group(1))]
    valeurs = {
        "adresse IP du pilote": adresses,
        "dossier du pilote": chemins,
        "identité du pilote": [ligne for ligne in lignes if len(ligne) >= 4],
    }
    for nature, liste in valeurs.items():
        if not liste:
            raise AssertionError("aucune valeur de nature « %s » au commit de référence" % nature)
    return {nature: sorted({normaliser(v) for v in liste}) for nature, liste in valeurs.items()}


def natures_trouvees(octets, valeurs):
    texte = normaliser(octets.decode("utf-8", "replace"))
    return sorted(nature for nature, liste in valeurs.items() if any(v in texte for v in liste))


# ---------------------------------------------------------------------------
# La fabrication
# ---------------------------------------------------------------------------

def copier_le_depot():
    """Copie par `git ls-files -z`, jamais par arborescence : la racine du dépôt porte les données
    réelles d'un cabinet."""
    liste = subprocess.run(["git", "ls-files", "-z"], cwd=str(RACINE), capture_output=True,
                           check=True)
    copie = os.path.realpath(tempfile.mkdtemp(prefix="bilan-propre-"))
    for brut in liste.stdout.split(b"\0"):
        source = RACINE / os.fsdecode(brut)
        if brut and source.is_file():
            cible = Path(copie) / os.fsdecode(brut)
            cible.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(str(source), str(cible))
    schema = Path(copie) / "clients" / CLIENT / "schema.json"
    schema.parent.mkdir(parents=True, exist_ok=True)
    # Un schéma minimal, propre à ce client fictif : rien n'est repris d'un client réel.
    schema.write_bytes(b'{\n  "version": 2,\n  "blocs": [\n    {"type": "fictif-99"}\n  ]\n}\n')
    return copie


def fabriquer(copie, *arguments, commit=None, cache=None):
    env = dict(os.environ)
    env.pop("BILAN_COMMIT", None)
    if commit is not None:
        env["BILAN_COMMIT"] = commit
    if cache is not None:
        env["BILAN_CACHE_FOURNITURES"] = cache
    return subprocess.run(["sh", "outils/faire-paquet.sh"] + list(arguments), cwd=copie,
                          capture_output=True, text=True, env=env, timeout=300)


def contenu(archive):
    """{chemin relatif à la racine du paquet: octets}."""
    with zipfile.ZipFile(str(archive)) as z:
        return {nom.split("/", 1)[1]: z.read(nom) for nom in z.namelist()
                if not nom.endswith("/")}


def preparer_le_poste_nu(exterieur, copie, schema_de_l_atelier=None):
    """L'atelier et le cache, HORS de la copie du dépôt. Rend (atelier, cache)."""
    atelier = os.path.join(exterieur, "travail")
    cache = os.path.join(exterieur, "cache")
    os.makedirs(atelier)
    identite = {cle: "valeur-fictive-de-" + cle for cle in test_paquet.maj.serveur.CLES_CABINET}
    identite["logo"] = ""
    with open(os.path.join(atelier, "identite-cabinet.json"), "wb") as f:
        f.write(json.dumps(identite, ensure_ascii=False, indent=2).encode("utf-8"))
    if schema_de_l_atelier is not None:
        with open(os.path.join(atelier, "schema.json"), "wb") as f:
            f.write(schema_de_l_atelier)
    # Les fausses fournitures de tests/test_paquet.py : aucun réseau, aucun gros fichier.
    test_paquet.PaquetPosteNu._poser_de_fausses_epingles(
        types.SimpleNamespace(dossier=copie, cache=cache))
    return atelier, cache


def schema_de(copie, client):
    with open(os.path.join(copie, "clients", client, "schema.json"), "rb") as f:
        return f.read()


class _Copie(unittest.TestCase):

    def copie(self):
        dossier = copier_le_depot()
        self.addCleanup(shutil.rmtree, dossier, ignore_errors=True)
        exterieur = os.path.realpath(tempfile.mkdtemp(prefix="bilan-propre-hors-"))
        self.addCleanup(shutil.rmtree, exterieur, ignore_errors=True)
        return dossier, exterieur

    def exiger_les_archives(self, copie, resultat, nombre):
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        archives = sorted(Path(copie).glob("BilanPosturo-*.zip"))
        self.assertEqual(len(archives), nombre, resultat.stdout)
        return archives


# ---------------------------------------------------------------------------
# Le paquet d'un autre client
# ---------------------------------------------------------------------------

@unittest.skipUnless(OUTILS, "sh, zip, unzip, python3 et git requis pour fabriquer le paquet")
class PaquetDUnAutreClient(unittest.TestCase):
    """Le paquet standard et le paquet poste nu d'un client fictif, fabriqués une fois."""

    @classmethod
    def setUpClass(cls):
        cls.valeurs = valeurs_du_pilote()
        cls.copie = copier_le_depot()
        cls.addClassCleanup(shutil.rmtree, cls.copie, ignore_errors=True)
        exterieur = os.path.realpath(tempfile.mkdtemp(prefix="bilan-propre-hors-"))
        cls.addClassCleanup(shutil.rmtree, exterieur, ignore_errors=True)
        atelier, cache = preparer_le_poste_nu(exterieur, cls.copie, schema_de(cls.copie, CLIENT))
        resultat = fabriquer(cls.copie, CLIENT, "--poste-nu", "--atelier", atelier, cache=cache)
        if resultat.returncode != 0:
            raise AssertionError("faire-paquet.sh a échoué : " + resultat.stderr)
        standard = list(Path(cls.copie).glob("BilanPosturo-2*.zip"))
        poste_nu = list(Path(cls.copie).glob("BilanPosturo-poste-nu-*.zip"))
        if (len(standard), len(poste_nu)) != (1, 1):
            raise AssertionError("deux archives attendues : " + resultat.stdout)
        cls.standard = contenu(standard[0])
        cls.poste_nu = contenu(poste_nu[0])
        cls.paquets = (("standard", cls.standard), ("poste nu", cls.poste_nu))

    def test_aucune_valeur_du_pilote(self):
        for script in SCRIPTS_DU_POSTE_NU:
            self.assertIn(script, self.poste_nu, "la recherche ne couvrirait pas ce script")
        fautes = [(paquet, chemin, nature)
                  for paquet, fichiers in self.paquets
                  for chemin, octets in sorted(fichiers.items())
                  if not chemin.startswith("formulaire/lib/")
                  for nature in natures_trouvees(octets, self.valeurs)]
        self.assertEqual(fautes, [], "(paquet, fichier, nature) ; la valeur n'est pas affichée")

    def test_temoin_la_recherche_trouve_ce_qui_y_etait(self):
        # Sans ce témoin, une recherche cassée rendrait « aucune valeur » pour toujours.
        natures = natures_trouvees(
            lire_au_commit(REFERENCE_DU_PILOTE, "docs/Mode_emploi.md"), self.valeurs)
        self.assertIn("adresse IP du pilote", natures)
        self.assertIn("dossier du pilote", natures)
        natures = natures_trouvees(
            lire_au_commit(REFERENCE_DU_PILOTE, "formulaire/index.html"), self.valeurs)
        self.assertIn("identité du pilote", natures)

    def test_aucun_fichier_du_pilote(self):
        def empreinte(octets):
            return hashlib.sha256(octets.replace(b"\r\n", b"\n")).hexdigest()
        interdits = {
            empreinte((RACINE / "formulaire" / "index-v1.html").read_bytes()):
                "la fiche de secours du pilote",
            empreinte((RACINE / "clients" / "cabinet-01" / "schema.json").read_bytes()):
                "le schéma du pilote",
        }
        fautes = [(paquet, chemin, interdits[empreinte(octets)])
                  for paquet, fichiers in self.paquets
                  for chemin, octets in sorted(fichiers.items())
                  if empreinte(octets) in interdits]
        self.assertEqual(fautes, [])

    def test_aucun_autre_client_n_est_cite(self):
        fautes = [(paquet, chemin)
                  for paquet, fichiers in self.paquets
                  for chemin, octets in sorted(fichiers.items())
                  if not chemin.startswith("formulaire/lib/")
                  and set(re.findall(rb"cabinet-[0-9]{2,}", octets)) - {CLIENT.encode("ascii")}]
        self.assertEqual(fautes, [])

    def test_la_page_de_secours_est_celle_de_l_outil(self):
        for paquet, fichiers in self.paquets:
            with self.subTest(paquet):
                self.assertTrue(fichiers["formulaire/index-v1.html"] == SECOURS.read_bytes(),
                                "formulaire/index-v1.html n'est pas outils/paquet/secours.html")

    def test_le_paquet_dit_lequel_il_est(self):
        version = json.loads(
            (RACINE / "formulaire" / "version.json").read_text(encoding="utf-8"))["version"]
        for paquet, fichiers in self.paquets:
            with self.subTest(paquet):
                lignes = fichiers.get("docs/PAQUET.txt", b"").decode("utf-8").splitlines()
                self.assertEqual(len(lignes), 4, lignes)
                self.assertEqual(lignes[0], "client : " + CLIENT)
                self.assertEqual(lignes[1], "version : " + version)
                self.assertRegex(lignes[2], r"^fabrique le : [0-9]{4}-[0-9]{2}-[0-9]{2}$")
                # La copie n'est pas un dépôt Git et BILAN_COMMIT n'est pas donné.
                self.assertEqual(lignes[3], "commit : inconnu")

    def test_les_documents_cites_sont_dans_le_paquet(self):
        citation = re.compile(r"docs[\\/]+([A-Za-z0-9_.\\/-]*[A-Za-z0-9_-]\.(?:md|txt))")
        lus = []
        for paquet, fichiers in self.paquets:
            sources = {nom: fichiers[nom].decode("utf-8")
                       for nom in ("LISEZMOI.txt", "docs/Mode_emploi.md")}
            # Les messages que les scripts du poste nu affichent ; leurs commentaires, non.
            for script in SCRIPTS_DU_POSTE_NU:
                if script in fichiers:
                    sources[script] = "\n".join(
                        ligne for ligne in fichiers[script].decode("utf-8-sig").splitlines()
                        if re.match(r"\s*(?:Write-|throw|echo )", ligne))
            for nom, texte in sorted(sources.items()):
                for cite in citation.findall(texte):
                    chemin = "docs/" + re.sub(r"[\\/]+", "/", cite)
                    lus.append(chemin)
                    with self.subTest(paquet=paquet, source=nom, cite=chemin):
                        self.assertIn(chemin, sorted(fichiers))
        self.assertIn("docs/Mode_emploi.md", lus, "aucune citation lue : la garde est aveugle")

    def test_ni_les_documents_anglais_ni_la_fiche_d_exploitation(self):
        for paquet, fichiers in self.paquets:
            with self.subTest(paquet):
                self.assertEqual(
                    [c for c in fichiers
                     if re.search(r"USER-GUIDE|READ-ME-FIRST|exploitation", c)], [])

    def test_le_paquet_neuf_satisfait_les_listes_du_client_de_mise_a_jour_installe(self):
        # Le `maj.py` du jour J, exécuté tel quel depuis son commit : sa liste blanche et ses
        # pièces indispensables jugent le paquet neuf, pas une transcription.
        ancien = os.path.realpath(tempfile.mkdtemp(prefix="bilan-ancien-maj-"))
        self.addCleanup(shutil.rmtree, ancien, ignore_errors=True)
        os.mkdir(os.path.join(ancien, "serveur"))
        liste = subprocess.run(
            ["git", "ls-tree", "-z", "--name-only", REFERENCE_DU_CLIENT_DE_MISE_A_JOUR, "serveur/"],
            cwd=str(RACINE), capture_output=True)
        self.assertEqual(liste.returncode, 0, "un clone complet est requis")
        modules = [os.fsdecode(c) for c in liste.stdout.split(b"\0") if c.endswith(b".py")]
        self.assertIn("serveur/maj.py", modules)
        for chemin in modules:
            with open(os.path.join(ancien, *chemin.split("/")), "wb") as f:
                f.write(lire_au_commit(REFERENCE_DU_CLIENT_DE_MISE_A_JOUR, chemin))
        programme = (
            "import json, sys\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "import maj\n"
            "chemins = json.load(sys.stdin)\n"
            "print(json.dumps({\n"
            "    'refuses': [c for c in chemins if not maj.chemin_admis(c)],\n"
            "    'manquantes': [p for p in maj.PIECES_INDISPENSABLES if p not in chemins]}))\n")
        resultat = subprocess.run(
            [sys.executable, "-I", "-B", "-c", programme, os.path.join(ancien, "serveur")],
            input=json.dumps(sorted(self.standard)), capture_output=True, text=True, timeout=120)
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        verdict = json.loads(resultat.stdout)
        self.assertEqual(verdict["refuses"], [])
        # La liste des clés de publication n'existe pas tant que la vraie clé n'est pas faite.
        self.assertEqual([p for p in verdict["manquantes"]
                          if p != "serveur/cles_publication.json"], [])

    def test_les_titres_cites_par_la_page_d_etat_existent(self):
        with open(str(RACINE / "serveur" / "serveur.py"), encoding="utf-8") as f:
            arbre = ast.parse(f.read())
        chaines = [n.value.replace("\xa0", " ") for n in ast.walk(arbre)
                   if isinstance(n, ast.Constant) and isinstance(n.value, str)
                   and "mode d'emploi" in n.value]
        cites = [titre for chaine in chaines
                 for titre in re.findall(r"mode d'emploi, « ([^»]+?) »", chaine)]
        self.assertEqual(len(cites), sum(c.count("mode d'emploi") for c in chaines),
                         "un renvoi au mode d'emploi ne cite pas de titre")
        self.assertGreaterEqual(len(set(cites)), 3, "aucun renvoi lu : la garde est aveugle")
        titres = [ligne.lstrip("#").strip().replace("\xa0", " ")
                  for ligne in self.standard["docs/Mode_emploi.md"].decode("utf-8").splitlines()
                  if ligne.startswith("#")]
        for cite in sorted(set(cites)):
            with self.subTest(cite):
                self.assertTrue(any(t.startswith(cite) for t in titres),
                                "aucun titre du mode d'emploi ne commence par ce renvoi")


# ---------------------------------------------------------------------------
# La page de secours
# ---------------------------------------------------------------------------

class _Balises(HTMLParser):

    def __init__(self):
        super().__init__()
        self.balises = []
        self.attributs = []

    def handle_starttag(self, tag, attrs):
        self.balises.append(tag)
        self.attributs.extend(attrs)


class PageDeSecours(unittest.TestCase):
    """La page reçoit la politique de navigation seule du serveur : rien d'actif n'y entre."""

    def test_ni_script_ni_gestionnaire_ni_formulaire(self):
        texte = SECOURS.read_text(encoding="utf-8")
        page = _Balises()
        page.feed(texte)
        self.assertEqual([b for b in page.balises
                          if b in ("script", "form", "iframe", "object", "embed")], [])
        self.assertEqual([n for n, _ in page.attributs if n.startswith("on")], [])
        self.assertEqual([v for _, v in page.attributs
                          if (v or "").strip().lower().startswith("javascript:")], [])
        self.assertNotRegex(texte, r"(?i)<script|<form|\son[a-z]+\s*=")
        # Autonome : rien n'est chargé d'ailleurs, et le retour au formulaire reste relatif.
        self.assertEqual([v for n, v in page.attributs if n in ("src", "href")], ["./"])

    def test_elle_dit_ce_qu_elle_est_et_ce_qu_il_faut_faire(self):
        plat = " ".join(SECOURS.read_text(encoding="utf-8").split())
        for phrase in ("Ce cabinet n'a pas de formulaire de secours.",
                       "La saisie en cours et les bilans en attente sont gardés dans la tablette",
                       "n'effacez pas les données du navigateur",
                       "sur papier", "appelez le support"):
            with self.subTest(phrase):
                self.assertIn(phrase, plat)


# ---------------------------------------------------------------------------
# Le pilote, le commit et l'atelier
# ---------------------------------------------------------------------------

@unittest.skipUnless(OUTILS, "sh, zip, unzip, python3 et git requis pour fabriquer le paquet")
class PaquetDuPilote(_Copie):

    def test_le_pilote_garde_sa_fiche_de_secours(self):
        copie, _ = self.copie()
        archive, = self.exiger_les_archives(copie, fabriquer(copie, "cabinet-01"), 1)
        self.assertTrue(
            contenu(archive)["formulaire/index-v1.html"]
            == (RACINE / "formulaire" / "index-v1.html").read_bytes(),
            "l'index-v1.html du paquet cabinet-01 n'est pas celui du dépôt")


@unittest.skipUnless(OUTILS, "sh, zip, unzip, python3 et git requis pour fabriquer le paquet")
class CommitDuPaquet(_Copie):

    def commit_ecrit(self, copie, **options):
        archive, = self.exiger_les_archives(copie, fabriquer(copie, CLIENT, **options), 1)
        return contenu(archive)["docs/PAQUET.txt"].decode("utf-8").splitlines()[3]

    def test_bilan_commit_l_emporte(self):
        copie, _ = self.copie()
        self.assertEqual(self.commit_ecrit(copie, commit="0123abc"), "commit : 0123abc")

    def test_dans_un_depot_le_commit_est_celui_de_git_jamais_une_etiquette(self):
        copie, _ = self.copie()

        def git(*arguments):
            return subprocess.run(
                ["git", "-c", "user.name=essai", "-c", "user.email=essai", "-c",
                 "commit.gpgsign=false", "-c", "tag.gpgsign=false"] + list(arguments),
                cwd=copie, capture_output=True, text=True, check=True).stdout.strip()
        git("init", "-q")
        git("add", "-A")
        git("commit", "-q", "-m", "essai")
        # Une étiquette annotée que `git describe` préférerait : elle porterait un nom.
        git("tag", "-a", "-m", "essai", "etiquette-d-essai")
        self.assertEqual(self.commit_ecrit(copie),
                         "commit : " + git("rev-parse", "--short", "HEAD"))


@unittest.skipUnless(OUTILS, "sh, zip, unzip, python3 et git requis pour fabriquer le paquet")
class AtelierEtClient(_Copie):
    """Constat 12 : l'identité d'un client ne part pas avec le schéma d'un autre."""

    def fabriquer_avec(self, schema_de_l_atelier):
        copie, exterieur = self.copie()
        atelier, cache = preparer_le_poste_nu(exterieur, copie, schema_de_l_atelier)
        return copie, fabriquer(copie, CLIENT, "--poste-nu", "--atelier", atelier, cache=cache)

    def test_un_atelier_au_schema_d_un_autre_est_refuse_sans_archive(self):
        autre = (RACINE / "clients" / "cabinet-01" / "schema.json").read_bytes()
        copie, resultat = self.fabriquer_avec(autre)
        self.assertEqual(resultat.returncode, 2, resultat.stderr)
        self.assertIn("schema.json", resultat.stderr)
        self.assertEqual(list(Path(copie).glob("BilanPosturo-*")), [],
                         "un refus ne doit laisser ni archive ni dossier de paquet")

    def test_un_atelier_sans_schema_est_signale_et_la_fabrication_continue(self):
        copie, resultat = self.fabriquer_avec(None)
        self.exiger_les_archives(copie, resultat, 2)
        self.assertRegex(resultat.stderr, r"ATTENTION.*schema\.json")


if __name__ == "__main__":
    unittest.main()
