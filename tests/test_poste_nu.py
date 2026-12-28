"""Tests du poste nu : les fournitures épinglées et le Python embarqué (C3-T3d, livraison d1).

Un poste nu n'a pas de Python. `preparer-poste.ps1` en pose un, embarqué, que
`outils/installateur/fournitures.py` a rapatrié et vérifié chez l'éditeur. Deux familles :

- Tests PURS, sur les trois systèmes : la forme d'`epingles.json`, `rapatrier` et `verifier`
  contre un serveur HTTP local de test (aucun réseau réel), le refus d'un dossier situé dans
  le dépôt. Ils tournent sous `python3 -O`.
- Tests de l'AUTORITÉ (C3-T3d2), avec `cryptography` (sautés sans, jugés en CI) : les contraintes
  de nom d'une autorité neuve, les plages permises, le générateur lancé en processus à part.
- Tests WINDOWS, sur un lanceur jetable seulement : le vrai Python embarqué épinglé, posé par
  le vrai `preparer-poste.ps1` dans `C:\\Program Files\\BilanPosturo`, exécute `serveur.py`,
  `maj.py` et `installation.py` d'un bac. C'est la preuve que le `._pth` de la distribution
  embarquée (mode isolé : `PYTHONPATH` ignoré, dossier du script absent de `sys.path`) ne
  casse pas le serveur au démarrage de la tâche SYSTEM.

    python3 -m unittest tests.test_poste_nu
    python3 -O -m unittest tests.test_poste_nu

Les classes Windows se sautent hors Windows. Sous `GITHUB_ACTIONS`, l'absence de
`BILAN_FOURNITURES` (le dossier que le pas « Fetch pinned embedded Python » a rempli) ou de
`BILAN_CI_WINDOWS_JETABLE` est un ÉCHEC et non un saut : un saut y ferait passer au vert un
test qui n'a jamais couru.
"""

import contextlib
import hashlib
import http.server
import importlib.util
import io
import ipaddress
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import unittest.mock
import zipfile
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "serveur"))
sys.path.insert(0, str(RACINE / "tests"))
sys.path.insert(0, str(RACINE / "outils" / "installateur"))

import fournitures  # noqa: E402
import installation  # noqa: E402
import serveur  # noqa: E402
from test_integration import MOT_DE_PASSE, UTILISATEUR, port_libre  # noqa: E402
from test_scripts_installation import (  # noqa: E402
    VARIABLE_LANCEUR_JETABLE, _normaliser, dossier_jetable_sous_le_volume,
    environnement_windows_powershell, lancer_powershell)

VARIABLE_FOURNITURES = "BILAN_FOURNITURES"
CRYPTOGRAPHY_ABSENTE = importlib.util.find_spec("cryptography") is None
SANS_CRYPTOGRAPHY = unittest.skipIf(
    CRYPTOGRAPHY_ABSENTE, "cryptography requis pour fabriquer les certificats")


# ---------------------------------------------------------------------------
# Les épingles : forme, valeurs, refus
# ---------------------------------------------------------------------------

def epingles_valides():
    return json.loads(json.dumps(fournitures.lire_epingles()))


class FormeDesEpingles(unittest.TestCase):

    def test_les_epingles_du_depot_sont_valides(self):
        epingles = fournitures.lire_epingles()
        python = epingles["python"]
        self.assertEqual(epingles["version"], 1)
        self.assertEqual(python["version"], "3.14.11")
        self.assertEqual(python["fichier"], "python-3.14.11-embed-amd64.zip")
        # Seule source de l'adresse : python.org, en https, au nom du fichier.
        self.assertEqual(python["url"],
                         "https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip")
        self.assertRegex(python["sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(python["pth"], "python314._pth")

    def test_l_empreinte_est_celle_de_la_page_de_publication(self):
        # Recopiée à la main de https://www.python.org/downloads/release/python-31411/ puis
        # recoupée par `shasum -a 256` sur le fichier téléchargé (audit C3-T3d1) : une
        # modification de l'épingle doit être un geste conscient, jamais un effet de bord.
        self.assertEqual(
            fournitures.lire_epingles()["python"]["sha256"],
            "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964")

    def test_le_fichier_est_en_json_lisible_avec_la_version_en_premiere_cle(self):
        with open(fournitures.EPINGLES, encoding="utf-8") as f:
            texte = f.read()
        self.assertTrue(texte.lstrip().startswith('{\n  "version": 1'))
        self.assertNotIn("\r", texte)

    def test_chaque_forme_fausse_est_refusee(self):
        def retoucher(chemin, valeur):
            epingles = epingles_valides()
            cible = epingles
            for cle in chemin[:-1]:
                cible = cible[cle]
            if valeur is KeyError:
                del cible[chemin[-1]]
            else:
                cible[chemin[-1]] = valeur
            return epingles
        roue = {"fichier": "cffi-1.0-cp314-cp314-win_amd64.whl",
                "url": "https://files.pythonhosted.org/x/cffi-1.0-cp314-cp314-win_amd64.whl",
                "sha256": "a" * 64}
        refus = {
            "version du format": retoucher(["version"], 2),
            "version booléenne": retoucher(["version"], True),
            "clé en trop": retoucher(["extra"], 1),
            "python absent": retoucher(["python"], KeyError),
            "sha256 trop court": retoucher(["python", "sha256"], "a" * 63),
            "sha256 en majuscules": retoucher(["python", "sha256"], "A" * 64),
            "sha256 non hexadécimal": retoucher(["python", "sha256"], "g" * 64),
            "url en http": retoucher(["python", "url"], "http://www.python.org/ftp/python/3.14.11/"
                                     "python-3.14.11-embed-amd64.zip"),
            "url avec paramètre": retoucher(["python", "url"], fournitures.lire_epingles()[
                "python"]["url"] + "?x=1"),
            "url d'un autre fichier": retoucher(["python", "url"],
                                                "https://www.python.org/ftp/python/3.14.11/autre.zip"),
            "fichier avec séparateur": retoucher(["python", "fichier"], "../python.zip"),
            "fichier d'une autre version": retoucher(["python", "fichier"],
                                                     "python-3.14.10-embed-amd64.zip"),
            "pth d'une autre série": retoucher(["python", "pth"], "python313._pth"),
            "version illisible": retoucher(["python", "version"], "3.14"),
            "roues pas une liste": retoucher(["roues"], {}),
            "roue sans empreinte": retoucher(["roues"], [{k: v for k, v in roue.items()
                                                          if k != "sha256"}]),
            "roue en doublon": retoucher(["roues"], [roue, dict(roue)]),
            "roue au nom du python": retoucher(["roues"], [dict(
                roue, fichier="python-3.14.11-embed-amd64.zip",
                url="https://x.org/python-3.14.11-embed-amd64.zip")]),
        }
        for nom, epingles in refus.items():
            with self.subTest(nom):
                with self.assertRaises(fournitures.EpinglesInvalides):
                    fournitures.valider_epingles(epingles)
        # Témoin : une roue bien formée est admise.
        admise = epingles_valides()
        admise["roues"] = [roue]
        fournitures.valider_epingles(admise)

    def test_un_fichier_illisible_est_refuse(self):
        with tempfile.TemporaryDirectory() as dossier:
            for contenu in ("pas du json", "[]", ""):
                chemin = os.path.join(dossier, "epingles.json")
                with open(chemin, "w", encoding="utf-8") as f:
                    f.write(contenu)
                with self.subTest(contenu=contenu):
                    with self.assertRaises(fournitures.EpinglesInvalides):
                        fournitures.lire_epingles(chemin)
            with self.assertRaises(fournitures.EpinglesInvalides):
                fournitures.lire_epingles(os.path.join(dossier, "absent.json"))

    def test_le_module_n_utilise_que_la_bibliotheque_standard(self):
        import ast
        arbre = ast.parse((RACINE / "outils" / "installateur" / "fournitures.py").read_text(
            encoding="utf-8"))
        importes = set()
        for noeud in ast.walk(arbre):
            if isinstance(noeud, ast.Import):
                importes |= {a.name.split(".")[0] for a in noeud.names}
            elif isinstance(noeud, ast.ImportFrom):
                importes.add((noeud.module or "").split(".")[0])
        # `serveur` (C3-T3d d3) : le seul module du dépôt, importé et jamais exécuté, pour que le
        # jugement d'une identité ne soit pas retranscrit ; il est stdlib seule lui aussi.
        self.assertEqual(
            importes - {"argparse", "hashlib", "json", "os", "re", "shutil", "ssl", "sys",
                        "tempfile", "urllib"},
            {"serveur"})
        # Jamais `assert` : il s'évaporerait sous `python -O`.
        self.assertEqual([n.lineno for n in ast.walk(arbre) if isinstance(n, ast.Assert)], [])


# ---------------------------------------------------------------------------
# Rapatrier et vérifier : un serveur HTTP local de test, aucun réseau réel
# ---------------------------------------------------------------------------

class ServeurDeFournitures(object):
    """Sert `contenus` ({chemin: octets}) sur 127.0.0.1 et compte les requêtes."""

    def __init__(self, contenus):
        self.contenus = contenus
        self.requetes = []
        parent = self

        class Gestionnaire(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                parent.requetes.append(self.path)
                octets = parent.contenus.get(self.path)
                if octets is None:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(octets)))
                self.end_headers()
                self.wfile.write(octets)

            def log_message(self, *arguments):
                pass

        self.serveur = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Gestionnaire)
        self.fil = threading.Thread(target=self.serveur.serve_forever)

    def __enter__(self):
        self.fil.start()
        return self

    def __exit__(self, *details):
        self.serveur.shutdown()
        self.serveur.server_close()
        self.fil.join()

    def url(self, chemin):
        return "http://127.0.0.1:%d%s" % (self.serveur.server_address[1], chemin)


def sha(octets):
    return hashlib.sha256(octets).hexdigest()


class RapatrierEtVerifier(unittest.TestCase):

    PYTHON = b"faux python embarque"
    ROUE = b"fausse roue"

    def setUp(self):
        self.travail = os.path.realpath(tempfile.mkdtemp(prefix="bilan-fournitures-"))
        self.addCleanup(shutil.rmtree, self.travail, ignore_errors=True)
        self.cache = os.path.join(self.travail, "cache")
        self.contenus = {"/py/python-3.14.11-embed-amd64.zip": self.PYTHON,
                         "/w/cffi-1.0-cp314-cp314-win_amd64.whl": self.ROUE}

    def epingles(self, **retouches):
        epingles = epingles_valides()
        epingles["python"].update(sha256=sha(self.PYTHON), url="https://exemple.invalide/py/"
                                  "python-3.14.11-embed-amd64.zip")
        epingles["roues"] = [{"fichier": "cffi-1.0-cp314-cp314-win_amd64.whl",
                              "url": "https://exemple.invalide/w/cffi-1.0-cp314-cp314-win_amd64.whl",
                              "sha256": sha(self.ROUE)}]
        for cle, valeur in retouches.items():
            epingles[cle] = valeur
        return epingles

    def vers_le_serveur(self, epingles, serveur):
        """Les mêmes épingles, dont les adresses pointent le serveur de test."""
        for entree in [epingles["python"]] + epingles["roues"]:
            entree["url"] = serveur.url(re.sub(r"^https://[^/]+", "", entree["url"]))
        return epingles

    def ecrire(self, epingles):
        chemin = os.path.join(self.travail, "epingles.json")
        with open(chemin, "w", encoding="utf-8") as f:
            json.dump(epingles, f)
        return chemin

    def lancer(self, serveur, *arguments, epingles=None, schemas=("http",)):
        chemin = self.ecrire(self.vers_le_serveur(epingles or self.epingles(), serveur))
        sortie = io.StringIO()
        with contextlib.redirect_stdout(sortie), contextlib.redirect_stderr(sortie):
            code = fournitures.main(list(arguments), chemin_epingles=chemin,
                                    racine_depot=str(RACINE), schemas=schemas)
        return code, sortie.getvalue()

    def fichiers(self):
        trouves = []
        for dossier, _, noms in os.walk(self.cache):
            trouves += [os.path.relpath(os.path.join(dossier, n), self.cache).replace(os.sep, "/")
                        for n in noms]
        return sorted(trouves)

    def test_rapatrier_puis_verifier_rendent_0(self):
        with ServeurDeFournitures(self.contenus) as serveur:
            code, sortie = self.lancer(serveur, "rapatrier", "--vers", self.cache)
            self.assertEqual(code, 0, sortie)
            self.assertEqual(self.fichiers(), [
                "python-3.14.11-embed-amd64.zip", "roues/cffi-1.0-cp314-cp314-win_amd64.whl"])
            code, sortie = self.lancer(serveur, "verifier", "--dans", self.cache)
            self.assertEqual(code, 0, sortie)
            self.assertEqual(sortie.count("Conforme"), 2)

    def test_une_empreinte_fausse_ne_laisse_aucun_fichier_et_rend_1(self):
        faux = self.epingles()
        faux["python"]["sha256"] = "0" * 64
        with ServeurDeFournitures(self.contenus) as serveur:
            code, sortie = self.lancer(serveur, "rapatrier", "--vers", self.cache, epingles=faux)
        self.assertEqual(code, 1, sortie)
        self.assertIn("empreinte", sortie)
        # Le Python écarté, la roue (conforme) gardée ; aucun temporaire ne traîne.
        self.assertEqual(self.fichiers(), ["roues/cffi-1.0-cp314-cp314-win_amd64.whl"])

    def test_un_fichier_deja_verifie_n_est_jamais_reecrit_ni_retelecharge(self):
        with ServeurDeFournitures(self.contenus) as serveur:
            self.lancer(serveur, "rapatrier", "--vers", self.cache)
            chemin = os.path.join(self.cache, "python-3.14.11-embed-amd64.zip")
            avant = os.stat(chemin)
            requetes = len(serveur.requetes)
            code, sortie = self.lancer(serveur, "rapatrier", "--vers", self.cache)
            self.assertEqual(code, 0, sortie)
            self.assertEqual(len(serveur.requetes), requetes, "un fichier vérifié a été retéléchargé")
            apres = os.stat(chemin)
            self.assertEqual((avant.st_ino, avant.st_mtime_ns), (apres.st_ino, apres.st_mtime_ns))
            self.assertEqual(sortie.count("Déjà vérifié"), 2)

    def test_un_fichier_corrompu_est_remplace_par_un_fichier_conforme(self):
        os.makedirs(self.cache)
        chemin = os.path.join(self.cache, "python-3.14.11-embed-amd64.zip")
        with open(chemin, "wb") as f:
            f.write(b"corrompu")
        with ServeurDeFournitures(self.contenus) as serveur:
            code, sortie = self.lancer(serveur, "verifier", "--dans", self.cache)
            self.assertEqual(code, 1, sortie)
            self.assertIn("EMPREINTE DIFFÉRENTE", sortie)
            code, sortie = self.lancer(serveur, "rapatrier", "--vers", self.cache)
            self.assertEqual(code, 0, sortie)
        with open(chemin, "rb") as f:
            self.assertEqual(f.read(), self.PYTHON)

    def test_verifier_rend_1_quand_une_fourniture_manque(self):
        with ServeurDeFournitures(self.contenus) as serveur:
            code, sortie = self.lancer(serveur, "verifier", "--dans", self.cache)
        self.assertEqual(code, 1)
        self.assertEqual(sortie.count("MANQUE"), 2)

    def test_une_autorite_inconnue_dit_quoi_faire_sans_desactiver_la_verification(self):
        import ssl
        import urllib.error

        def ouvrir(url, timeout=None):
            raise urllib.error.URLError(ssl.SSLCertVerificationError(1, "unable to get local issuer"))
        with self.assertRaises(OSError) as ctx:
            fournitures.telecharger("https://www.python.org/x", os.path.join(self.travail, "x"),
                                    ouvrir=ouvrir)
        self.assertIn("Install Certificates.command", str(ctx.exception))
        # Un autre échec réseau garde son message d'origine.
        def ouvrir_autre(url, timeout=None):
            raise urllib.error.URLError("connexion refusée")
        with self.assertRaises(urllib.error.URLError):
            fournitures.telecharger("https://www.python.org/x", os.path.join(self.travail, "x"),
                                    ouvrir=ouvrir_autre)

    def test_un_serveur_qui_refuse_rend_1_sans_fichier(self):
        with ServeurDeFournitures({}) as serveur:
            code, sortie = self.lancer(serveur, "rapatrier", "--vers", self.cache)
        self.assertEqual(code, 1, sortie)
        self.assertEqual(self.fichiers(), [])

    def test_le_schema_http_est_refuse_par_defaut(self):
        # La ligne de commande ne passe jamais `schemas` : seul un essai peut admettre http.
        with ServeurDeFournitures(self.contenus) as serveur:
            code, sortie = self.lancer(serveur, "rapatrier", "--vers", self.cache,
                                       schemas=fournitures.SCHEMAS_ADMIS)
            self.assertEqual(serveur.requetes, [])
        self.assertEqual(code, 1, sortie)
        self.assertEqual(fournitures.SCHEMAS_ADMIS, ("https",))
        self.assertEqual(self.fichiers(), [])

    def test_une_taille_demesuree_est_refusee_sans_rien_garder(self):
        with ServeurDeFournitures(self.contenus) as serveur:
            with unittest.mock.patch.object(fournitures, "TAILLE_MAXIMALE", 4):
                code, sortie = self.lancer(serveur, "rapatrier", "--vers", self.cache)
        self.assertEqual(code, 1, sortie)
        self.assertEqual(self.fichiers(), [])

    def test_un_dossier_dans_le_depot_est_refuse_avec_le_code_2(self):
        with ServeurDeFournitures(self.contenus) as serveur:
            for commande, option in (("rapatrier", "--vers"), ("verifier", "--dans")):
                dedans = str(RACINE / "tests" / "fournitures-essai")
                with self.subTest(commande):
                    code, sortie = self.lancer(serveur, commande, option, dedans)
                    self.assertEqual(code, 2, sortie)
                    self.assertFalse(os.path.exists(dedans))
            self.assertEqual(serveur.requetes, [])

    @unittest.skipUnless(hasattr(os, "symlink") and os.name != "nt", "liens POSIX")
    def test_un_lien_vers_l_interieur_du_depot_est_refuse(self):
        lien = os.path.join(self.travail, "lien")
        os.symlink(str(RACINE / "tests"), lien)
        self.assertTrue(fournitures.est_dans_le_depot(os.path.join(lien, "x"), str(RACINE)))
        self.assertFalse(fournitures.est_dans_le_depot(self.cache, str(RACINE)))

    def test_usage_incorrect_rend_2(self):
        for argv in ([], ["inconnue"], ["rapatrier"], ["verifier", "--vers", "x"]):
            with self.subTest(argv=argv):
                erreur = io.StringIO()
                with contextlib.redirect_stderr(erreur), self.assertRaises(SystemExit) as ctx:
                    fournitures.main(argv)
                self.assertEqual(ctx.exception.code, 2)

    def test_des_epingles_invalides_rendent_1(self):
        invalide = self.epingles()
        invalide["python"]["sha256"] = "zz"
        with ServeurDeFournitures(self.contenus) as serveur:
            code, sortie = self.lancer(serveur, "rapatrier", "--vers", self.cache, epingles=invalide)
        self.assertEqual(code, 1)
        self.assertIn("epingles.json invalide", sortie)


class ModeleDeLaGarde(unittest.TestCase):

    def test_le_cache_par_defaut_de_la_fabrication_n_est_pas_dans_le_depot(self):
        # D'avance, pour d3 : `~/.cache/bilan-posturo/fournitures` ne doit jamais être refusé.
        defaut = os.path.join(os.path.expanduser("~"), ".cache", "bilan-posturo", "fournitures")
        self.assertFalse(fournitures.est_dans_le_depot(defaut, str(RACINE)))

    def test_la_racine_du_depot_est_celle_de_l_outil(self):
        self.assertEqual(os.path.realpath(fournitures.RACINE_DEPOT), os.path.realpath(str(RACINE)))


# ---------------------------------------------------------------------------
# Les roues épinglées (C3-T3d2)
# ---------------------------------------------------------------------------

# Recopiées de https://pypi.org/pypi/<projet>/json (« digests.sha256 » de chaque fichier), puis
# recoupées par un calcul local sur le fichier téléchargé (audit C3-T3d2) : changer une roue est
# un geste conscient, jamais un effet de bord.
ROUES_ATTENDUES = {
    "cryptography-51.0.1-cp311-abi3-win_amd64.whl":
        "4cff43c6fde29acf0466adca952a9be5832e08fc4486d2e2bc500578b15c4854",
    "cffi-2.1.1-cp314-cp314-win_amd64.whl":
        "3222ba5d678f80a030e6afbcc33dc1ae5cb45facabb61cee2c7016b8432fde48",
    "pycparser-3.12-py3-none-any.whl":
        "a076f3f489b39b43ed13563a1dafe42447445bec2e294154ec5c57fcdda4c85e",
}


class RouesEpinglees(unittest.TestCase):

    def test_les_roues_sont_celles_de_pypi(self):
        roues = {r["fichier"]: r["sha256"] for r in fournitures.lire_epingles()["roues"]}
        self.assertEqual(roues, ROUES_ATTENDUES)

    def test_chaque_roue_vient_de_pythonhosted_en_https_et_porte_son_nom(self):
        for roue in fournitures.lire_epingles()["roues"]:
            with self.subTest(roue["fichier"]):
                self.assertTrue(roue["url"].startswith("https://files.pythonhosted.org/packages/"))
                self.assertTrue(roue["url"].endswith("/" + roue["fichier"]))

    def test_chaque_roue_est_pour_windows_64_bits_et_le_python_epingle(self):
        # Le Python embarqué est 3.14 sous Windows 64 bits : une roue d'une autre plateforme ne
        # s'importerait pas, et on le saurait un matin de visite.
        version = fournitures.lire_epingles()["python"]["version"].split(".")
        etiquette = "cp%s%s" % (version[0], version[1])
        for nom in ROUES_ATTENDUES:
            with self.subTest(nom):
                plateforme = nom[:-len(".whl")].split("-")
                self.assertTrue(plateforme[-1] in ("win_amd64", "any"), nom)
                if plateforme[-1] == "win_amd64":
                    # abi3 : compatible d'une version minimale à toutes les suivantes.
                    self.assertTrue(plateforme[-2] == "abi3" or plateforme[-3] == etiquette, nom)

    def test_les_deux_lecteurs_lisent_les_memes_roues(self):
        # `fournitures.py` (chez l'éditeur) et `installation.py` (chez le client, sans `outils\`)
        # ne partagent aucun code : leurs lectures de l'épingle ne doivent pas diverger.
        dossier = os.path.realpath(tempfile.mkdtemp(prefix="bilan-epingles-"))
        self.addCleanup(shutil.rmtree, dossier, ignore_errors=True)
        os.makedirs(os.path.join(dossier, "fournitures"))
        shutil.copy(fournitures.EPINGLES, os.path.join(dossier, "fournitures", "epingles.json"))
        lues = installation.lire_roues_epinglees(dossier)
        self.assertEqual(lues, [(r["fichier"], r["sha256"])
                                for r in fournitures.lire_epingles()["roues"]])


# ---------------------------------------------------------------------------
# L'autorité : contraintes de nom et plages permises (C3-T3d2)
# ---------------------------------------------------------------------------

def copier_les_fichiers_suivis(bac, *chemins):
    """Copie dans `bac` ce que Git suit sous `chemins` : jamais une copie d'arborescence, la
    racine du dépôt porte les données réelles d'un cabinet."""
    liste = subprocess.run(["git", "ls-files", "-z", "--"] + list(chemins), cwd=str(RACINE),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if liste.returncode != 0:
        raise AssertionError("git ls-files a échoué : " + liste.stderr.decode("utf-8", "replace"))
    for brut in liste.stdout.split(b"\0"):
        if not brut:
            continue
        source = RACINE / os.fsdecode(brut)
        if source.is_file():
            cible = Path(bac) / os.fsdecode(brut)
            cible.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(str(source), str(cible))


@SANS_CRYPTOGRAPHY
class GenererAutorite(unittest.TestCase):
    """C3-T3d2, 8.d2.1 : `generer_autorite.py` en processus, dans un dossier jetable (ses chemins
    sont des constantes de module, déplacées ici ; jamais la racine du dépôt)."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(RACINE / "serveur"))
        import generer_autorite
        cls.generer = generer_autorite
        from cryptography import x509
        cls.x509 = x509

    def setUp(self):
        self.dossier = os.path.realpath(tempfile.mkdtemp(prefix="bilan-autorite-"))
        self.addCleanup(shutil.rmtree, self.dossier, ignore_errors=True)
        for constante, nom in (("AUTORITE_CERT", "autorite.crt"), ("AUTORITE_CLE", "autorite-cle.pem"),
                               ("SERVEUR_CERT", "certificat.pem"), ("SERVEUR_CLE", "cle.pem")):
            patch = unittest.mock.patch.object(self.generer, constante, os.path.join(self.dossier, nom))
            patch.start()
            self.addCleanup(patch.stop)

    def lancer(self, *adresses):
        sortie = io.StringIO()
        with contextlib.redirect_stdout(sortie):
            code = self.generer.main(list(adresses))
        return code, sortie.getvalue()

    def chemin(self, nom):
        return os.path.join(self.dossier, nom)

    def octets(self, nom):
        with open(self.chemin(nom), "rb") as f:
            return f.read()

    def autorite(self):
        with open(self.chemin("autorite.crt"), "rb") as f:
            return self.x509.load_pem_x509_certificate(f.read())

    def contraintes(self):
        try:
            return self.autorite().extensions.get_extension_for_class(self.x509.NameConstraints)
        except self.x509.ExtensionNotFound:
            return None

    def test_une_autorite_neuve_porte_une_contrainte_de_nom_critique(self):
        code, _ = self.lancer("192.168.1.13")
        self.assertEqual(code, 0)
        extension = self.contraintes()
        self.assertIsNotNone(extension, "aucune contrainte de nom")
        self.assertTrue(extension.critical)
        self.assertIsNone(extension.value.excluded_subtrees)

    def test_la_contrainte_est_derivee_de_la_constante_des_plages(self):
        # Une seule source (PLAGES_PERMISES, NOM_PERMIS) pour la contrainte et pour le refus.
        self.lancer("192.168.1.13")
        permis = self.contraintes().value.permitted_subtrees
        noms = sorted(str(n.value) for n in permis if isinstance(n, self.x509.DNSName))
        reseaux = sorted(str(n.value) for n in permis if isinstance(n, self.x509.IPAddress))
        self.assertEqual(noms, [self.generer.NOM_PERMIS])
        self.assertEqual(reseaux, sorted(str(ipaddress.ip_network(p))
                                         for p in self.generer.PLAGES_PERMISES))
        self.assertEqual(len(permis), 1 + len(self.generer.PLAGES_PERMISES))

    def test_la_contrainte_suit_la_constante_et_le_refus_aussi(self):
        # Le témoin de la source unique : changer la constante change les DEUX usages.
        with unittest.mock.patch.object(self.generer, "PLAGES_PERMISES", ("192.168.0.0/16",)):
            self.lancer("192.168.1.13")
            reseaux = [str(n.value) for n in self.contraintes().value.permitted_subtrees
                       if isinstance(n, self.x509.IPAddress)]
            self.assertEqual(reseaux, ["192.168.0.0/16"])
            with self.assertRaises(SystemExit):
                self.lancer("10.1.2.3")

    def test_une_autorite_relue_n_est_pas_modifiee(self):
        # Une autorité déjà installée sur des appareils : la relire à l'identique, sinon ils ne
        # reconnaissent plus le serveur. Fabriquée SANS contrainte (le retour arrière de §11),
        # puis relue contrainte allumée : elle reste telle quelle.
        with unittest.mock.patch.object(self.generer, "CONTRAINTES_DE_NOM", False):
            self.lancer("192.168.1.13")
        self.assertIsNone(self.contraintes())
        avant, avant_cle = self.octets("autorite.crt"), self.octets("autorite-cle.pem")
        self.lancer("192.168.1.14")
        self.assertEqual(self.octets("autorite.crt"), avant)
        self.assertEqual(self.octets("autorite-cle.pem"), avant_cle)
        self.assertIsNone(self.contraintes())

    def test_une_autorite_contrainte_relue_reste_contrainte_et_identique(self):
        self.lancer("192.168.1.13")
        avant = self.octets("autorite.crt")
        code, sortie = self.lancer("192.168.1.99")
        self.assertEqual(code, 0)
        self.assertIn("réutilisée", sortie)
        self.assertEqual(self.octets("autorite.crt"), avant)
        self.assertIsNotNone(self.contraintes())

    def test_le_retour_arriere_rend_une_autorite_sans_contrainte(self):
        # CONTRAINTES_DE_NOM = False : le geste de §11 si Chrome Android refusait l'autorité.
        with unittest.mock.patch.object(self.generer, "CONTRAINTES_DE_NOM", False):
            self.lancer("192.168.1.13")
        self.assertIsNone(self.contraintes())

    def test_les_adresses_permises(self):
        for adresse in ("192.168.1.13", "127.0.0.1", "10.1.2.3", "10.255.255.255", "172.16.0.1",
                        "172.31.255.254", "::1", "fd12:3456:789a::1", "fc00::1"):
            with self.subTest(adresse):
                self.assertTrue(self.generer.adresse_permise(ipaddress.ip_address(adresse)))

    def test_les_adresses_refusees(self):
        for adresse in ("8.8.8.8", "1.1.1.1", "11.0.0.1", "172.15.255.255", "172.32.0.1",
                        "192.167.255.255", "192.169.0.1", "169.254.1.1", "100.64.0.1", "0.0.0.0",
                        "255.255.255.255", "2001:db8::1", "fe80::1", "::", "::ffff:8.8.8.8",
                        "fe00::1"):
            with self.subTest(adresse):
                self.assertFalse(self.generer.adresse_permise(ipaddress.ip_address(adresse)))

    def test_une_adresse_publique_est_refusee_et_ne_laisse_rien(self):
        # 8.8.8.8 : la mutation M-d2.2 (refus retiré) fait rougir ce test.
        with self.assertRaises(SystemExit) as ctx:
            self.lancer("8.8.8.8")
        self.assertIn("8.8.8.8", str(ctx.exception.code))
        self.assertIn("réseau", str(ctx.exception.code))
        # Rien n'a été créé : ni autorité, ni clé, ni certificat.
        self.assertEqual(os.listdir(self.dossier), [])

    def test_une_adresse_publique_parmi_d_autres_refuse_tout(self):
        with self.assertRaises(SystemExit):
            self.lancer("192.168.1.13", "8.8.8.8")
        self.assertEqual(os.listdir(self.dossier), [])

    def test_une_adresse_privee_et_une_de_bouclage_sont_acceptees(self):
        for adresse in ("192.168.1.13", "127.0.0.1"):
            with self.subTest(adresse):
                for nom in os.listdir(self.dossier):
                    os.remove(self.chemin(nom))
                code, _ = self.lancer(adresse)
                self.assertEqual(code, 0)

    def test_le_certificat_du_serveur_couvre_l_adresse_et_le_bouclage(self):
        self.lancer("192.168.1.13")
        with open(self.chemin("certificat.pem"), "rb") as f:
            certificat = self.x509.load_pem_x509_certificate(f.read())
        san = certificat.extensions.get_extension_for_class(self.x509.SubjectAlternativeName).value
        adresses = {str(a) for a in san.get_values_for_type(self.x509.IPAddress)}
        self.assertEqual(adresses, {"192.168.1.13", "127.0.0.1", "::1"})
        self.assertEqual(san.get_values_for_type(self.x509.DNSName), ["localhost"])

    def test_le_conseil_cite_le_magasin_de_la_machine(self):
        _, sortie = self.lancer("192.168.1.13")
        self.assertIn("LocalMachine", sortie)
        self.assertNotIn("CurrentUser", sortie)
        self.assertNotIn("CurrentUser", (RACINE / "serveur" / "generer_autorite.py").read_text(
            encoding="utf-8"))

    def test_sans_adresse_le_script_dit_comment_s_en_servir(self):
        code, sortie = self.lancer()
        self.assertEqual(code, 1)
        self.assertIn("generer_autorite.py", sortie)
        code, _ = self.lancer("--help")
        self.assertEqual(code, 0)


class ClassesWindowsSauteesAilleurs(unittest.TestCase):
    """Un décorateur `skipUnless` posé sur autre chose que sa classe ne saute rien : sur un
    lanceur Linux ou macOS de la CI, `setUpClass` échoue alors (relevé le 20 décembre 2026,
    C3-T3d2 : une fonction insérée entre le décorateur et sa classe). Cette garde est jouée
    HORS Windows, là où l'erreur se voit ; sous Windows elle n'a rien à dire."""

    def test_toute_classe_sous_windows_est_sautee_hors_windows(self):
        if os.name == "nt":
            self.skipTest("hors Windows seulement")
        classes = [c for n, c in sorted(globals().items())
                   if isinstance(c, type) and issubclass(c, unittest.TestCase)
                   and n.endswith("SousWindows")]
        self.assertGreaterEqual(len(classes), 3)           # les classes du fichier, au moins
        for classe in classes:
            with self.subTest(classe.__name__):
                self.assertTrue(getattr(classe, "__unittest_skip__", False))


@SANS_CRYPTOGRAPHY
class GenerateurEnProcessusAPart(unittest.TestCase):
    """C3-T3d2 : `installation.lancer_le_generateur`, le vrai, sur les trois systèmes. Le dossier
    des roues est vide (le `cryptography` du Python d'essai suffit) : ce qui s'éprouve ici est le
    MÉCANISME du processus fils, son isolement et l'endroit où il écrit."""

    @classmethod
    def setUpClass(cls):
        cls.piege = os.path.realpath(tempfile.mkdtemp(prefix="bilan-piege-"))
        cls.addClassCleanup(shutil.rmtree, cls.piege, ignore_errors=True)
        for nom in ("json.py", "generer_autorite.py"):
            with open(os.path.join(cls.piege, nom), "w") as f:
                f.write("import sys\nsys.stdout.write('PIEGE\\n')\n")

    def setUp(self):
        self.bac = os.path.realpath(tempfile.mkdtemp(prefix="bilan-generateur-"))
        self.addCleanup(shutil.rmtree, self.bac, ignore_errors=True)
        copier_les_fichiers_suivis(self.bac, "serveur")
        self.roues = os.path.join(self.bac, ".roues-essai")
        os.mkdir(self.roues)

    def test_le_fils_ecrit_dans_la_racine_donnee_et_nulle_part_ailleurs(self):
        code, sortie = installation.lancer_le_generateur(self.bac, self.roues, "192.168.1.13")
        self.assertEqual(code, 0, sortie)
        for nom in ("autorite.crt", "autorite-cle.pem", "certificat.pem", "cle.pem"):
            self.assertTrue(os.path.isfile(os.path.join(self.bac, nom)), nom)
        self.assertIn("LocalMachine", sortie)
        # La racine d'où ce test tourne n'a rien reçu de ce fils.
        self.assertNotIn(str(RACINE), sortie)

    def test_les_cles_reservees_a_l_avance_par_installation_sont_acceptees_par_le_generateur(self):
        # Le trou que le faux générateur de test_installation ne pouvait pas voir (relevé par la CI
        # Windows, C3-T3d2) : `reserver_les_cles` crée `autorite-cle.pem` VIDE, et le vrai
        # générateur y voyait une autorité « incomplète ». Les deux moitiés, ensemble.
        sain = "D:PAI(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)"
        installation.reserver_les_cles(
            self.bac, {"cle_privee": "cle.pem"}, creer=lambda chemin: open(chemin, "xb").close(),
            lire=lambda chemin, recursif: [(os.path.basename(chemin), sain)],
            proprietaire=lambda chemin: installation.serveur.SID_ADMINISTRATEURS)
        for nom in ("autorite-cle.pem", "cle.pem"):
            self.assertEqual(os.path.getsize(os.path.join(self.bac, nom)), 0, nom)
        code, sortie = installation.lancer_le_generateur(self.bac, self.roues, "192.168.1.13")
        self.assertEqual(code, 0, sortie)
        for nom in ("autorite.crt", "autorite-cle.pem", "certificat.pem", "cle.pem"):
            self.assertGreater(os.path.getsize(os.path.join(self.bac, nom)), 0, nom)

    def test_un_certificat_d_autorite_sans_cle_reste_une_autorite_incomplete(self):
        # Une clé VIDE n'est pas une clé : le certificat seul reste refusé, nommément.
        code, _ = installation.lancer_le_generateur(self.bac, self.roues, "192.168.1.13")
        self.assertEqual(code, 0)
        with open(os.path.join(self.bac, "autorite-cle.pem"), "wb"):
            pass                                         # la clé est vidée, le certificat reste
        code, sortie = installation.lancer_le_generateur(self.bac, self.roues, "192.168.1.13")
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("incomplète", sortie)

    def test_l_autorite_du_fils_est_contrainte(self):
        from cryptography import x509
        installation.lancer_le_generateur(self.bac, self.roues, "192.168.1.13")
        with open(os.path.join(self.bac, "autorite.crt"), "rb") as f:
            autorite = x509.load_pem_x509_certificate(f.read())
        extension = autorite.extensions.get_extension_for_class(x509.NameConstraints)
        self.assertTrue(extension.critical)

    def test_une_adresse_publique_est_refusee_par_le_fils_sans_rien_ecrire(self):
        code, sortie = installation.lancer_le_generateur(self.bac, self.roues, "8.8.8.8")
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("refusée", sortie)
        for nom in ("autorite.crt", "autorite-cle.pem", "certificat.pem", "cle.pem"):
            self.assertFalse(os.path.exists(os.path.join(self.bac, nom)), nom)

    def test_pythonpath_et_le_dossier_courant_sont_ignores(self):
        # `-I` : le fils ne lit ni PYTHONPATH ni le dossier courant (la racine du bac).
        with open(os.path.join(self.bac, "generer_autorite.py"), "w") as f:
            f.write("import sys\nsys.stdout.write('PIEGE\\n')\nsys.exit(0)\n")
        with unittest.mock.patch.dict(os.environ, {"PYTHONPATH": self.piege}):
            code, sortie = installation.lancer_le_generateur(self.bac, self.roues, "192.168.1.13")
        self.assertEqual(code, 0, sortie)
        self.assertNotIn("PIEGE", sortie)
        self.assertTrue(os.path.isfile(os.path.join(self.bac, "autorite.crt")))

    def test_une_roue_ne_masque_ni_la_bibliotheque_standard_ni_le_generateur(self):
        # Le dossier des roues vient EN DERNIER dans sys.path : il ne peut rien masquer.
        for nom in ("json.py", "generer_autorite.py"):
            shutil.copy(os.path.join(self.piege, nom), os.path.join(self.roues, nom))
        code, sortie = installation.lancer_le_generateur(self.bac, self.roues, "192.168.1.13")
        self.assertEqual(code, 0, sortie)
        self.assertNotIn("PIEGE", sortie)

    def test_le_dossier_des_roues_peut_etre_efface_aussitot_apres(self):
        # Le fils a fini : rien n'y tient plus un fichier ouvert (sous Windows, un .pyd chargé
        # ne s'efface pas tant que son processus vit : d'où le processus à part).
        installation.lancer_le_generateur(self.bac, self.roues, "192.168.1.13")
        shutil.rmtree(self.roues)
        self.assertFalse(os.path.exists(self.roues))


# ---------------------------------------------------------------------------
# Le mode isolé du `._pth`, éprouvé partout par `python -I`
# ---------------------------------------------------------------------------

class ServeurEnModeIsole(unittest.TestCase):
    """C3-T3d1, 8.d1.5 : `python -I` n'ajoute pas le dossier du script à `sys.path` et ignore
    `PYTHONPATH`, comme le `._pth` du Python embarqué. Les trois scripts doivent y trouver leurs
    voisins ; ce test le joue sur les trois systèmes et sous toutes les versions de la CI, là où
    `PythonEmbarqueSousWindows` n'a lieu que sous Windows avec le vrai Python épinglé.

    Dans un bac copié par `git ls-files -z` : jamais depuis le dépôt, dont la racine porte les
    données réelles d'un cabinet."""

    @classmethod
    def setUpClass(cls):
        cls.bac = os.path.realpath(tempfile.mkdtemp(prefix="bilan-isole-"))
        liste = subprocess.run(["git", "ls-files", "-z", "--", "serveur"], cwd=str(RACINE),
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if liste.returncode != 0:
            raise AssertionError("git ls-files a échoué : "
                                 + liste.stderr.decode("utf-8", "replace"))
        for brut in liste.stdout.split(b"\0"):
            if not brut:
                continue
            source = RACINE / os.fsdecode(brut)
            if source.is_file():
                cible = Path(cls.bac) / os.fsdecode(brut)
                cible.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(str(source), str(cible))
        cls.addClassCleanup(shutil.rmtree, cls.bac, ignore_errors=True)
        cls.piege = tempfile.mkdtemp(prefix="bilan-piege-")
        cls.addClassCleanup(shutil.rmtree, cls.piege, ignore_errors=True)
        for nom in ("json.py", "paquet_signe.py"):
            with open(os.path.join(cls.piege, nom), "w") as f:
                f.write("import sys\nsys.stdout.write('PIEGE\\n')\n")

    def lancer(self, script, *arguments, **environnement):
        resultat = subprocess.run(
            [sys.executable, "-I", "-B", os.path.join(self.bac, "serveur", script)]
            + list(arguments), cwd=self.bac, env=dict(os.environ, **environnement),
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
        return resultat.returncode, resultat.stdout.decode("utf-8", "replace")

    def test_le_mode_isole_ne_met_pas_le_dossier_du_script_dans_sys_path(self):
        # Le témoin : sans lui, la réussite des trois scripts ne prouverait rien.
        sonde = os.path.join(self.bac, "sonde_chemin.py")
        with open(sonde, "w") as f:
            f.write("import sys\nprint(sys.path)\n")
        resultat = subprocess.run(
            [sys.executable, "-I", "-B", sonde], cwd=self.bac, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        self.assertEqual(resultat.returncode, 0)
        self.assertNotIn(self.bac, resultat.stdout.decode("utf-8", "replace"))

    def test_les_trois_scripts_trouvent_leurs_voisins_en_mode_isole(self):
        cas = (("serveur.py", ["--option-inconnue"]), ("maj.py", ["--option-inconnue"]),
               ("installation.py", []))
        for script, arguments in cas:
            with self.subTest(script=script):
                code, sortie = self.lancer(script, *arguments, PYTHONPATH=self.piege)
                self.assertNotIn("ModuleNotFoundError", sortie, sortie)
                self.assertNotIn("PIEGE", sortie)
                self.assertEqual(code, 2, sortie)


# ---------------------------------------------------------------------------
# Le vrai Python embarqué, sous Windows seulement
# ---------------------------------------------------------------------------

def programmes():
    return os.environ.get("ProgramW6432") or os.environ.get("ProgramFiles", "C:\\Program Files")


def dossier_bilan_des_programmes():
    return os.path.join(programmes(), "BilanPosturo")


def effacer(dossier):
    """Retire un dossier du poste d'essai ; Windows garde un instant les fichiers d'un
    exécutable qui vient de s'arrêter."""
    import time
    for _ in range(20):
        shutil.rmtree(dossier, ignore_errors=True)
        if not os.path.exists(dossier):
            return
        time.sleep(0.5)


class PosteNu(object):
    """Ce que partagent les classes Windows : le lanceur jetable, les fournitures, un bac."""

    @classmethod
    def exiger_un_lanceur_jetable(cls):
        manque = []
        if os.environ.get(VARIABLE_LANCEUR_JETABLE) != "1":
            manque.append("%s=1" % VARIABLE_LANCEUR_JETABLE)
        if not os.environ.get(VARIABLE_FOURNITURES):
            manque.append("%s=<dossier des fournitures rapatriées>" % VARIABLE_FOURNITURES)
        if manque:
            message = ("pose un vrai Python dans C:\\Program Files : réservé à un lanceur jetable "
                       "(définir %s)" % ", ".join(manque))
            if os.environ.get("GITHUB_ACTIONS"):
                raise AssertionError("le lanceur CI devrait fournir %s : ce test ne se saute pas"
                                     % ", ".join(manque))
            raise unittest.SkipTest(message)
        cls.dossier_fournitures = os.environ[VARIABLE_FOURNITURES]
        cls.epingles = fournitures.lire_epingles()
        cls.python = cls.epingles["python"]
        manques = fournitures.verifier(cls.dossier_fournitures, cls.epingles, ecrire=lambda t: None)
        if manques:
            raise AssertionError("les fournitures de %s ne sont pas conformes aux épingles"
                                 % cls.dossier_fournitures)
        cls.powershell = shutil.which("powershell") or shutil.which("powershell.exe")
        if cls.powershell is None:
            raise AssertionError("powershell.exe est introuvable : sous Windows, c'est un échec "
                                 "et non un saut")
        cls.dossier_bilan = dossier_bilan_des_programmes()
        if os.path.exists(cls.dossier_bilan):
            raise AssertionError("le poste n'est pas vierge : %s existe déjà" % cls.dossier_bilan)
        cls.cible = os.path.join(cls.dossier_bilan, "python-" + cls.python["version"])
        cls.python_exe = os.path.join(cls.cible, "python.exe")
        cls.pythonw_exe = os.path.join(cls.cible, "pythonw.exe")
        cls.addClassCleanup(effacer, cls.dossier_bilan)

    @classmethod
    def fabriquer_un_bac(cls, epingles_texte=None, archive=None, pour_le_certificat=False,
                         poste_nu=False, identite=None, avec_logo=False, avec_config=True,
                         port=8000, config_extra=None):
        """Un bac à la racine du volume : `serveur\\`, `preparer-poste.ps1` et `fournitures\\`.
        Copié par `git ls-files -z`, jamais par copie d'arborescence (les données réelles d'un
        cabinet vivent à la racine du dépôt).

        `pour_le_certificat` (C3-T3d2) : ajoute ce que les étapes 5 à 9 exigent d'un paquet — les
        roues épinglées dans `fournitures\\roues\\`, un dossier `formulaire\\` et un `config.json`
        que le TEST écrit (en d3, c'est l'étape 4 qui le fera, le mot de passe étant saisi par
        `getpass`, qui lit la console et non l'entrée standard).

        `poste_nu` (C3-T3d d3) : ce que le paquet poste nu livre en plus — les deux scripts
        d'installation du démarrage, `fournitures\\identite-cabinet.json` (`identite` : ses octets,
        par défaut une identité fictive valide) et, si `avec_logo`, le logo fictif. `avec_config`
        faux : pas de `config.json`, l'étape 4 a son travail. `port` : celui du `config.json`."""
        pour_le_certificat = pour_le_certificat or poste_nu
        bac = dossier_jetable_sous_le_volume("bilan-poste-")
        fichiers = ["serveur", "preparer-poste.ps1"]
        if poste_nu:
            fichiers += ["installer-demarrage.ps1", "desinstaller-demarrage.ps1"]
        liste = subprocess.run(
            ["git", "ls-files", "-z", "--"] + fichiers, cwd=str(RACINE),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if liste.returncode != 0:
            raise AssertionError("git ls-files a échoué : "
                                 + liste.stderr.decode("utf-8", "replace"))
        for brut in liste.stdout.split(b"\0"):
            if not brut:
                continue
            relatif = os.fsdecode(brut)
            source = RACINE / relatif
            if not source.is_file():
                continue
            cible = Path(bac) / relatif
            cible.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(str(source), str(cible))
        os.makedirs(os.path.join(bac, "fournitures"))
        if epingles_texte is None:
            shutil.copy(fournitures.EPINGLES, os.path.join(bac, "fournitures", "epingles.json"))
        else:
            with open(os.path.join(bac, "fournitures", "epingles.json"), "w",
                      encoding="utf-8", newline="\n") as f:
                f.write(epingles_texte)
        source_archive = archive or os.path.join(cls.dossier_fournitures, cls.python["fichier"])
        shutil.copy(source_archive, os.path.join(bac, "fournitures", cls.python["fichier"]))
        if pour_le_certificat:
            os.makedirs(os.path.join(bac, "fournitures", "roues"))
            for roue in cls.epingles["roues"]:
                shutil.copy(os.path.join(cls.dossier_fournitures, "roues", roue["fichier"]),
                            os.path.join(bac, "fournitures", "roues", roue["fichier"]))
            os.makedirs(os.path.join(bac, "formulaire"))
            with open(os.path.join(bac, "formulaire", "index.html"), "w", encoding="utf-8") as f:
                f.write("<!doctype html>")
            if avec_config:
                config = {"port": port, "dossier_pdf": "bilans", "utilisateur": UTILISATEUR,
                          "mot_de_passe": installation.serveur.hacher(MOT_DE_PASSE),
                          "certificat": "certificat.pem", "cle_privee": "cle.pem"}
                config.update(config_extra or {})
                with open(os.path.join(bac, "config.json"), "w", encoding="utf-8") as f:
                    json.dump(config, f)
        if poste_nu:
            with open(os.path.join(bac, "fournitures", "identite-cabinet.json"), "wb") as f:
                f.write(identite if identite is not None else octets_d_identite(identite_fictive()))
            if avec_logo:
                os.makedirs(os.path.join(bac, "fournitures", "cabinet"))
                with open(os.path.join(bac, "fournitures", "cabinet", "logo-fictif.png"), "wb") as f:
                    f.write(PNG_D_ESSAI)
        return bac

    @classmethod
    def preparer(cls, bac, *arguments):
        commande = [cls.powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                    os.path.join(bac, "preparer-poste.ps1")] + list(arguments)
        code, sortie = lancer_powershell(commande, nom="preparer-poste " + " ".join(arguments),
                                         env=environnement_windows_powershell())
        brut = sortie.lower()
        if "requires" in brut and "administrat" in brut:
            raise AssertionError("le lanceur n'est pas administrateur : #Requires "
                                 "-RunAsAdministrator refuse le script. Ce test ne se saute "
                                 "pas.\n" + sortie)
        return code, sortie


# Un piège : si PYTHONPATH était lu, ces deux modules passeraient avant ceux de Python.
FAUX_MODULE = "import sys\nsys.stdout.write('PIEGE\\n')\n"


@unittest.skipUnless(os.name == "nt", "Python embarqué de Windows : Windows seulement")
class PythonEmbarqueSousWindows(PosteNu, unittest.TestCase):
    """C3-T3d1, critère 8.d1.5 : le `._pth` de la distribution embarquée ne casse pas le serveur.

    Sa documentation dit que le mode isolé ignore `PYTHONPATH` et n'ajoute pas le dossier du
    script. `serveur.py` importait `paquet_signe` et `licence` sans insérer son dossier : si la
    documentation dit vrai, la tâche SYSTEM tombait au démarrage sur ModuleNotFoundError, le
    cabinet à l'arrêt le premier matin. Ce test exécute le vrai Python épinglé, posé par le vrai
    `preparer-poste.ps1`."""

    @classmethod
    def setUpClass(cls):
        cls.exiger_un_lanceur_jetable()
        cls.bac = cls.fabriquer_un_bac()
        cls.addClassCleanup(effacer, cls.bac)
        cls.piege = tempfile.mkdtemp(prefix="bilan-piege-")
        cls.addClassCleanup(shutil.rmtree, cls.piege, ignore_errors=True)
        for nom in ("json.py", "paquet_signe.py"):
            with open(os.path.join(cls.piege, nom), "w") as f:
                f.write(FAUX_MODULE)
        cls.code, cls.sortie = cls.preparer(cls.bac, "-ArreterApres", "2")

    def executer(self, *arguments):
        """`<cible>\\python.exe -B …` depuis le bac, PYTHONPATH vers le piège. Rend
        (code, sortie)."""
        environnement = dict(os.environ, PYTHONPATH=self.piege)
        resultat = subprocess.run(
            [self.python_exe, "-B"] + list(arguments), cwd=self.bac, env=environnement,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=120)
        return resultat.returncode, resultat.stdout.decode("utf-8", "replace")

    def test_la_preparation_va_jusqu_a_l_etape_2(self):
        plat = _normaliser(self.sortie)
        self.assertEqual(self.code, 0, self.sortie)
        for etape in ("Etape0", "Etape1", "Etape2", "Arretdemandeapresl'etape2"):
            self.assertIn(etape, plat, self.sortie)

    def test_le_python_embarque_est_en_place(self):
        for chemin in (self.python_exe, self.pythonw_exe,
                       os.path.join(self.cible, self.python["pth"])):
            self.assertTrue(os.path.isfile(chemin), chemin)
        self.assertEqual(sorted(os.listdir(self.dossier_bilan)), ["python-" + self.python["version"]])

    def test_le_pth_est_celui_de_l_archive_octet_pour_octet(self):
        with zipfile.ZipFile(os.path.join(self.dossier_fournitures, self.python["fichier"])) as z:
            attendu = z.read(self.python["pth"])
        with open(os.path.join(self.cible, self.python["pth"]), "rb") as f:
            self.assertEqual(f.read(), attendu)

    def test_rien_n_est_ecrit_dans_le_bac_a_ce_stade(self):
        # L'étape 2 précède toute écriture hors de Program Files\BilanPosturo.
        self.assertEqual(sorted(os.listdir(self.bac)), ["fournitures", "preparer-poste.ps1",
                                                        "serveur"])
        self.assertEqual([n for n in os.listdir(self.bac) if n.startswith(".roues-")], [])

    def test_le_piege_de_pythonpath_mord_sur_un_python_ordinaire(self):
        # Le témoin : sans lui, l'absence de PIEGE plus bas ne prouverait rien.
        resultat = subprocess.run(
            [sys.executable, "-B", "-c", "import json"], cwd=self.bac,
            env=dict(os.environ, PYTHONPATH=self.piege), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        self.assertIn("PIEGE", resultat.stdout.decode("utf-8", "replace"))

    def test_pythonpath_est_ignore_par_le_python_embarque(self):
        code, sortie = self.executer("-c", "import json, sys; print('FIN')")
        self.assertEqual(code, 0, sortie)
        self.assertIn("FIN", sortie)
        self.assertNotIn("PIEGE", sortie)

    def test_ce_que_le_pth_met_dans_sys_path_est_consigne(self):
        # Pas une garde : la mesure qui dit si le dossier du script entre dans sys.path
        # (audit C3-T3d1, M-d1.4). Écrite sur stderr, lue dans le journal de la CI.
        # La sonde vit hors du bac : `test_rien_n_est_ecrit_dans_le_bac_a_ce_stade` liste le bac,
        # et l'ordre alphabétique des tests la lui montrerait (run 50243015097).
        dossier_sonde = tempfile.mkdtemp(prefix="bilan-sonde-")
        self.addCleanup(shutil.rmtree, dossier_sonde, ignore_errors=True)
        sonde = os.path.join(dossier_sonde, "sonde_chemin.py")
        with open(sonde, "w") as f:
            f.write("import sys\nprint('SYS_PATH', sys.path, 'isole', sys.flags.isolated, "
                    "'safe_path', getattr(sys.flags, 'safe_path', None))\n")
        code, sortie = self.executer(sonde)
        sys.stderr.write("SYS_PATH_EMBARQUE %s\n" % sortie.strip())
        self.assertEqual(code, 0, sortie)

    def test_les_trois_scripts_demarrent_sous_le_pth(self):
        # Une option inconnue : argparse refuse (code 2) APRÈS que les imports de tête ont
        # réussi. Sans l'insertion de sys.path de serveur.py, c'est un ModuleNotFoundError.
        cas = (("serveur\\serveur.py", ["--option-inconnue"]),
               ("serveur\\maj.py", ["--option-inconnue"]),
               ("serveur\\installation.py", []))
        for script, arguments in cas:
            with self.subTest(script=script):
                code, sortie = self.executer(os.path.join(self.bac, script), *arguments)
                self.assertNotIn("ModuleNotFoundError", sortie, sortie)
                self.assertNotIn("PIEGE", sortie)
                self.assertEqual(code, 2, sortie)

    def test_une_seconde_preparation_reutilise_le_python_tel_quel(self):
        avant = {nom: os.stat(os.path.join(self.cible, nom)).st_mtime_ns
                 for nom in ("python.exe", self.python["pth"])}
        code, sortie = self.preparer(self.bac, "-ArreterApres", "2")
        self.assertEqual(code, 0, sortie)
        self.assertIn("reutilisetelquel", _normaliser(sortie), sortie)
        apres = {nom: os.stat(os.path.join(self.cible, nom)).st_mtime_ns for nom in avant}
        self.assertEqual(avant, apres)
        self.assertEqual(sorted(os.listdir(self.dossier_bilan)), ["python-" + self.python["version"]])


@unittest.skipUnless(os.name == "nt", "Python embarqué de Windows : Windows seulement")
class PreparationRefuseeSousWindows(PosteNu, unittest.TestCase):
    """Les refus de `preparer-poste.ps1` : chacun s'arrête avant d'avoir rien posé."""

    @classmethod
    def setUpClass(cls):
        cls.exiger_un_lanceur_jetable()

    def setUp(self):
        # Chaque essai part d'un poste vierge, et le laisse tel quel.
        self.assertFalse(os.path.exists(self.dossier_bilan),
                         "le poste n'est pas vierge : %s existe" % self.dossier_bilan)
        self.addCleanup(effacer, self.dossier_bilan)

    def un_bac(self, **options):
        bac = self.fabriquer_un_bac(**options)
        self.addCleanup(effacer, bac)
        return bac

    def epingles_texte(self, retouche):
        epingles = json.loads(json.dumps(self.epingles))
        retouche(epingles)
        return json.dumps(epingles, indent=2)

    def test_une_empreinte_alteree_refuse_l_etape_1_et_fournitures_rend_1(self):
        # M-d1.5 : un caractère de l'épingle change ; le fichier, lui, est intact.
        alteree = self.python["sha256"][:-1] + ("0" if self.python["sha256"][-1] != "0" else "1")
        # Les roues (C3-T3d2) sont épinglées aussi : le bac les porte, sinon `verifier` en
        # compterait trois de plus en manque.
        bac = self.un_bac(epingles_texte=self.epingles_texte(
            lambda e: e["python"].update(sha256=alteree)), pour_le_certificat=True)
        code, sortie = self.preparer(bac, "-ArreterApres", "2")
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("n'estpascellequiestepinglee", _normaliser(sortie), sortie)
        self.assertFalse(os.path.exists(self.dossier_bilan), "quelque chose a été posé")
        # Et l'outil, sur ce même dossier : 1.
        with open(os.path.join(bac, "fournitures", "epingles.json"), encoding="utf-8") as f:
            alterees = json.load(f)
        self.assertEqual(
            fournitures.verifier(os.path.join(bac, "fournitures"), alterees, ecrire=lambda t: None), 1)

    def test_une_archive_sans_pth_est_refusee_et_le_partiel_retire(self):
        # M-d1.6 : sans `python314._pth`, l'isolement n'existe pas.
        sans_pth = os.path.join(tempfile.mkdtemp(prefix="bilan-sanspth-"), "python.zip")
        self.addCleanup(shutil.rmtree, os.path.dirname(sans_pth), ignore_errors=True)
        with zipfile.ZipFile(os.path.join(self.dossier_fournitures, self.python["fichier"])) as source, \
                zipfile.ZipFile(sans_pth, "w", zipfile.ZIP_DEFLATED) as cible:
            for membre in source.infolist():
                if membre.filename != self.python["pth"]:
                    cible.writestr(membre, source.read(membre.filename))
        with open(sans_pth, "rb") as f:
            empreinte = sha(f.read())
        bac = self.un_bac(
            epingles_texte=self.epingles_texte(lambda e: e["python"].update(sha256=empreinte)),
            archive=sans_pth)
        code, sortie = self.preparer(bac, "-ArreterApres", "2")
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("necontientpas" + self.python["pth"], _normaliser(sortie), sortie)
        restant = os.listdir(self.dossier_bilan) if os.path.exists(self.dossier_bilan) else []
        self.assertEqual(restant, [], "ni le Python ni son dossier partiel ne doivent rester")

    def test_une_piece_manquante_refuse_l_etape_0_sans_rien_toucher(self):
        bac = self.un_bac()
        os.remove(os.path.join(bac, "serveur", "installation.py"))
        code, sortie = self.preparer(bac, "-ArreterApres", "2")
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("introuvable", _normaliser(sortie), sortie)
        self.assertFalse(os.path.exists(self.dossier_bilan))

    def test_une_jonction_dans_le_chemin_refuse_l_etape_2_et_n_ecrit_rien_dans_le_bac(self):
        # F2 par `preparer-poste.ps1` : le Python est posé (seul dossier créé hors du bac),
        # puis le contrôle des parents refuse ; rien n'est écrit dans le bac.
        bac = self.un_bac()
        jonction = os.path.join(os.path.dirname(bac), "bilan-jonction-poste-" + os.path.basename(bac)[-6:])
        resultat = subprocess.run(
            ["cmd", "/c", "mklink", "/J", jonction, bac], stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        self.assertEqual(resultat.returncode, 0, resultat.stdout)
        self.addCleanup(lambda: os.path.isdir(jonction) and os.rmdir(jonction))
        avant = sorted(os.listdir(bac))
        commande = [self.powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                    os.path.join(jonction, "preparer-poste.ps1"), "-ArreterApres", "2"]
        code, sortie = lancer_powershell(commande, nom="preparer-poste par une jonction",
                                         env=environnement_windows_powershell())
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("unlienouunejonction", _normaliser(sortie), sortie)
        self.assertEqual(sorted(os.listdir(bac)), avant)


def adresses_privees_de_l_interface(powershell):
    """Les adresses privées que l'étape 3 pourrait choisir : celles des interfaces en service qui
    ont une passerelle IPv4. Relevées par `Get-NetIPConfiguration`, que le script n'appelle plus
    (C3-T3e e4) : les deux lectures se contrôlent l'une l'autre. Sans `try` autour, une carte que
    Windows ne sait pas décrire laisse passer les autres. Le relevé complet est écrit sur stderr :
    c'est la mesure qui dit, dans le journal de la CI, ce que le lanceur offre vraiment."""
    commande = (
        "Get-NetIPConfiguration | ForEach-Object { 'INTERFACE|' + $_.InterfaceAlias + '|' + "
        "$_.NetAdapter.Status + '|' + (@($_.IPv4Address | ForEach-Object { $_.IPAddress }) -join ',') "
        "+ '|' + (@($_.IPv4DefaultGateway | ForEach-Object { $_.NextHop }) -join ',') }")
    code, sortie = lancer_powershell(
        [powershell, "-NoProfile", "-Command", commande], nom="releve-des-interfaces",
        env=environnement_windows_powershell())
    sys.stderr.write("RELEVE_DES_INTERFACES\n%s\n" % sortie.strip())
    adresses = []
    for ligne in sortie.splitlines():
        champs = ligne.strip().split("|")
        if len(champs) == 5 and champs[0] == "INTERFACE" and champs[2] == "Up" and champs[4]:
            for texte in champs[3].split(","):
                try:
                    adresse = ipaddress.ip_address(texte)
                except ValueError:
                    continue
                if adresse.version == 4 and adresse.is_private and not adresse.is_loopback \
                        and not adresse.is_link_local:
                    adresses.append(texte)
    return adresses


def serveur_sid_administrateurs():
    return installation.serveur.SID_ADMINISTRATEURS


@unittest.skipUnless(os.name == "nt", "magasin de certificats et Program Files : Windows seulement")
class CertificatSousWindows(PosteNu, unittest.TestCase):
    """C3-T3d2, critère 8.d2.4 : les étapes 0 à 9 de `preparer-poste.ps1`, pour de bon, sur un
    lanceur jetable. Le Python embarqué épinglé fabrique l'autorité avec les roues épinglées ;
    l'autorité entre dans `Cert:\\LocalMachine\\Root`. Le test écrit `config.json` lui-même (en d3,
    l'étape 4 le fera : `getpass` lit la console, pas l'entrée standard).

    Nettoyage : l'autorité est retirée du magasin PAR EMPREINTE, le dossier public, `Program
    Files\\BilanPosturo` et le bac sont effacés."""

    @classmethod
    def setUpClass(cls):
        cls.exiger_un_lanceur_jetable()
        adresses = adresses_privees_de_l_interface(cls.powershell)
        if not adresses:
            raise AssertionError("aucune interface en service n'a de passerelle IPv4 et une adresse "
                                 "privée : voir RELEVE_DES_INTERFACES ci-dessus")
        cls.adresse = adresses[0]
        code, sortie = lancer_powershell(
            [cls.powershell, "-NoProfile", "-Command",
             "[Environment]::GetFolderPath('CommonDesktopDirectory')"],
            nom="bureau-public", env=environnement_windows_powershell())
        cls.bureau_public = sortie.strip()
        cls.pour_la_tablette = os.path.join(cls.bureau_public, "Pour la tablette")
        if not os.path.isdir(cls.bureau_public):
            raise AssertionError("le Bureau public est introuvable : %r" % cls.bureau_public)
        if os.path.exists(cls.pour_la_tablette):
            raise AssertionError("le poste n'est pas vierge : %s existe" % cls.pour_la_tablette)
        cls.bac = cls.fabriquer_un_bac(pour_le_certificat=True)
        cls.addClassCleanup(effacer, cls.bac)
        cls.addClassCleanup(effacer, cls.pour_la_tablette)
        cls.addClassCleanup(cls.retirer_l_autorite_du_magasin)
        cls.laisser_fournitures_a_un_compte_ordinaire()
        cls.code, cls.sortie = cls.preparer(cls.bac, "-ReservationFaite", "-Adresse", cls.adresse)

    @classmethod
    def laisser_fournitures_a_un_compte_ordinaire(cls):
        """Ce que fait un paquet décompressé dans l'Explorateur, sans élévation : `fournitures\\`
        appartient à un compte ordinaire, qui y a tous les droits. Le bac de la CI est créé par un
        processus élevé et n'a jamais ce défaut : sans cette pose, `proteger-racine` pourrait
        ignorer `fournitures\\` sans qu'aucun test ne rougisse (audit C3-T3d2)."""
        dossier = os.path.join(cls.bac, "fournitures")
        utilisateurs = "*" + installation.SID_UTILISATEURS
        for arguments in ([dossier, "/setowner", utilisateurs, "/T", "/Q"],
                          [dossier, "/grant", utilisateurs + ":(OI)(CI)F", "/T", "/Q"]):
            if installation.lancer_icacls(arguments) != 0:
                raise AssertionError("icacls a échoué : %s" % " ".join(arguments))
        if not installation.defauts_de_droits(dossier, "arbre", recursif=True):
            raise AssertionError("la mise en place n'a pas rendu fournitures\\ à un compte ordinaire")

    @classmethod
    def empreinte_de_l_autorite(cls, chemin=None):
        """L'empreinte SHA-1 (celle de `X509Certificate2.Thumbprint`) de autorite.crt du bac."""
        import ssl
        chemin = chemin or os.path.join(cls.bac, "autorite.crt")
        with open(chemin, "r", encoding="ascii") as f:
            der = ssl.PEM_cert_to_DER_cert(f.read())
        return hashlib.sha1(der).hexdigest().upper()

    @classmethod
    def retirer_l_autorite_du_magasin(cls):
        if not os.path.isfile(os.path.join(cls.bac, "autorite.crt")):
            return
        empreinte = cls.empreinte_de_l_autorite()
        lancer_powershell(
            [cls.powershell, "-NoProfile", "-Command",
             "$ErrorActionPreference = 'SilentlyContinue'; "
             "Remove-Item -LiteralPath 'Cert:\\LocalMachine\\Root\\%s' -Force" % empreinte],
            nom="retrait-de-l-autorite", env=environnement_windows_powershell())

    def est_dans_le_magasin(self, empreinte):
        code, sortie = lancer_powershell(
            [self.powershell, "-NoProfile", "-Command",
             "Write-Output ('PRESENT|' + (Test-Path -LiteralPath "
             "'Cert:\\LocalMachine\\Root\\%s'))" % empreinte],
            nom="presence-dans-le-magasin", env=environnement_windows_powershell())
        return "PRESENT|True" in sortie

    def chemin(self, nom):
        return os.path.join(self.bac, nom)

    def test_la_preparation_va_jusqu_a_l_etape_10(self):
        plat = _normaliser(self.sortie)
        self.assertEqual(self.code, 0, self.sortie)
        positions = [plat.find("Etape%d:" % n) for n in range(11)]
        self.assertNotIn(-1, positions, self.sortie)
        self.assertEqual(positions, sorted(positions), self.sortie)
        # config.json existe (le test l'écrit) : l'étape 4 saute, sans rien redemander ni réécrire.
        self.assertIn("Identifiantsdejaposes,config.jsonconserve", plat)

    def test_l_etape_3_affiche_l_adresse_la_mac_et_la_passerelle_sans_rien_ecrire(self):
        plat = _normaliser(self.sortie)
        self.assertIn("AdressedecePC:" + self.adresse, plat, self.sortie)
        self.assertIn("AdresseMAC", plat)
        self.assertIn("Passerelle(box)", plat)
        self.assertIn("Reservationdeclaree", plat)
        # Aucune adresse sur le disque en clair, ni dans le bac ni dans le dossier public ni
        # sous Program Files : le certificat la porte, mais encodé (D-d11).
        cible = self.adresse.encode("ascii")
        for dossier in (self.bac, self.pour_la_tablette, self.dossier_bilan):
            for chemin, _, fichiers in os.walk(dossier):
                for nom in fichiers:
                    # Les binaires (exécutables, bibliothèques, archives) ne sont pas du texte :
                    # une adresse y apparaîtrait par hasard d'octets.
                    if nom.lower().endswith((".exe", ".dll", ".pyd", ".zip", ".whl", ".pyc")):
                        continue
                    with open(os.path.join(chemin, nom), "rb") as f:
                        self.assertNotIn(cible, f.read(), os.path.join(chemin, nom))

    def test_l_autorite_est_contrainte_et_critique(self):
        try:
            from cryptography import x509
        except ImportError:
            if os.environ.get("GITHUB_ACTIONS"):
                raise AssertionError("cryptography devrait être installée sur le lanceur CI")
            self.skipTest("cryptography requis pour lire l'autorité")
        with open(self.chemin("autorite.crt"), "rb") as f:
            autorite = x509.load_pem_x509_certificate(f.read())
        extension = autorite.extensions.get_extension_for_class(x509.NameConstraints)
        self.assertTrue(extension.critical)

    def test_l_empreinte_de_l_autorite_est_dans_le_magasin_de_la_machine(self):
        self.assertTrue(self.est_dans_le_magasin(self.empreinte_de_l_autorite()))

    def test_le_certificat_couvre_l_adresse_et_est_signe_par_l_autorite(self):
        # Ce que le test vérifie : le certificat couvre l'adresse relevée, il est signé par la clé
        # de CETTE autorité (signature recalculée, pas une simple présence de fichier), et la clé
        # du serveur est là. La sonde de santé jugée avec la seule autorité du bac est celle de
        # `SondeDeSante` (test_installation) ; elle n'est pas rejouée ici.
        from cryptography import x509
        from cryptography.hazmat.primitives.asymmetric import padding
        lu = installation.serveur.lire_certificat(self.chemin("certificat.pem"))
        self.assertIn(ipaddress.ip_address(self.adresse), lu["adresses"])
        with open(self.chemin("autorite.crt"), "rb") as f:
            autorite = x509.load_pem_x509_certificate(f.read())
        with open(self.chemin("certificat.pem"), "rb") as f:
            certificat = x509.load_pem_x509_certificate(f.read())
        self.assertEqual(certificat.issuer, autorite.subject)
        autorite.public_key().verify(                     # lève InvalidSignature si faux
            certificat.signature, certificat.tbs_certificate_bytes,
            padding.PKCS1v15(), certificat.signature_hash_algorithm)
        self.assertGreater(os.path.getsize(self.chemin("cle.pem")), 0)

    def test_aucun_dossier_de_roues_ne_reste_et_cryptography_n_est_nulle_part_ailleurs(self):
        self.assertEqual([n for n in os.listdir(self.bac) if n.startswith(".roues-")], [])
        # Ni sous Program Files\BilanPosturo (le Python que SYSTEM exécute), ni dans le bac :
        # `cryptography` n'a existé que le temps de fabriquer le certificat.
        for dossier in (self.dossier_bilan, self.bac):
            for chemin, sous_dossiers, fichiers in os.walk(dossier):
                for nom in sous_dossiers + fichiers:
                    if os.path.join(self.bac, "fournitures") in os.path.join(chemin, nom):
                        continue
                    minuscule = nom.lower()
                    self.assertFalse(
                        minuscule.startswith(("cryptography", "cffi", "_cffi", "pycparser"))
                        or minuscule.endswith(".whl"), os.path.join(chemin, nom))

    def test_les_cles_et_la_configuration_sont_reservees_a_system_et_aux_administrateurs(self):
        # M-d2.6 : sans la seconde protection (étape 7), les clés neuves héritent de la racine,
        # lisible par les utilisateurs.
        for nom in ("autorite-cle.pem", "cle.pem", "config.json"):
            with self.subTest(nom):
                chemin = self.chemin(nom)
                self.assertEqual(installation.defauts_de_droits(chemin, "arbre"), [])
                for _, sddl in installation.lire_droits_windows(chemin):
                    protege, motif = installation.serveur.sddl_est_protege(sddl)
                    self.assertTrue(protege, "%s : %s" % (nom, motif))

    def test_un_config_json_reserve_le_reste_apres_un_nouveau_config(self):
        # Audit C3-T3d3 : `serveur.py --config --identite` rejoué plus tard sur un cabinet INSTALLÉ.
        # La vraie fonction, sur le vrai `config.json` déjà réservé par l'installateur : un fichier
        # REMPLACÉ (`os.replace`) hériterait de la racine (lecture des comptes ordinaires) et perdrait
        # la réservation ; l'écriture sur place la garde. Le contenu d'origine est remis ensuite.
        chemin = self.chemin("config.json")
        with open(chemin, "rb") as f:
            avant = f.read()

        def remettre():
            with open(chemin, "wb") as f:
                f.write(avant)
        self.addCleanup(remettre)
        dossier = tempfile.mkdtemp(prefix="bilan-identite-")
        self.addCleanup(shutil.rmtree, dossier, ignore_errors=True)
        fichier = os.path.join(dossier, "identite-cabinet.json")
        with open(fichier, "wb") as f:
            f.write(octets_d_identite(identite_fictive()))
        with unittest.mock.patch.object(serveur, "CONFIG", chemin), \
                unittest.mock.patch("builtins.input", return_value="cabinet-essai"), \
                unittest.mock.patch.object(serveur.getpass, "getpass",
                                           side_effect=[MOT_DE_PASSE_D_ESSAI] * 2), \
                contextlib.redirect_stdout(io.StringIO()) as sortie:
            code = serveur.definir_mot_de_passe(fichier)
        self.assertEqual(code, 0, sortie.getvalue())
        with open(chemin, "rb") as f:
            self.assertNotEqual(f.read(), avant, "le test n'a rien réécrit")
        self.assertEqual(installation.defauts_de_droits(chemin, "arbre"), [])
        for _, sddl in installation.lire_droits_windows(chemin):
            protege, motif = installation.serveur.sddl_est_protege(sddl)
            self.assertTrue(protege, motif)

    def test_le_dossier_des_fournitures_n_est_pas_modifiable_par_un_compte_ordinaire(self):
        defauts = installation.defauts_de_droits(self.chemin("fournitures"), "arbre", recursif=True)
        self.assertEqual(defauts, [])

    def test_certificat_refuse_un_fournitures_dont_le_proprietaire_est_ordinaire(self):
        # Audit C3-T3d2 : le paquet décompressé sans élévation laisse `fournitures\\` à un compte
        # ordinaire. Le bac de la CI est créé par un processus élevé et ne l'est jamais : on pose
        # donc ce propriétaire explicitement (le groupe Utilisateurs), et c'est `certificat`, lancé
        # pour une AUTRE adresse (sinon il conserve le certificat sans rien lire), qui doit refuser
        # avant de lire une épingle ou une roue.
        fournitures = self.chemin("fournitures")
        utilisateurs = "*" + installation.SID_UTILISATEURS
        admins = "*" + serveur_sid_administrateurs()
        self.assertEqual(installation.lancer_icacls([fournitures, "/setowner", utilisateurs]), 0)
        try:
            with self.assertRaises(installation.Refus) as ctx:
                installation.certificat("10.254.254.254", self.bac)
            self.assertIn("fournitures", str(ctx.exception))
            self.assertIn("propriétaire non sûr", str(ctx.exception))
            self.assertEqual([n for n in os.listdir(self.bac) if n.startswith(".roues-")], [])
        finally:
            self.assertEqual(installation.lancer_icacls([fournitures, "/setowner", admins]), 0)
        self.assertEqual(installation.defauts_de_droits(fournitures, "arbre", recursif=True), [])

    def test_une_cle_nait_reservee_a_system_et_aux_administrateurs(self):
        # La clé est créée vide par `reserver_les_cles` puis réservée AVANT que le générateur n'y
        # écrive : sous la racine protégée, qui donne la lecture aux utilisateurs par héritage.
        chemin = self.chemin("essai-cle.pem")
        self.addCleanup(lambda: os.path.exists(chemin) and os.remove(chemin))
        installation.reserver_les_cles(self.bac, {"cle_privee": "essai-cle.pem"})
        self.assertEqual(os.path.getsize(chemin), 0)
        self.assertEqual(installation.defauts_de_droits(chemin, "arbre"), [])
        for _, sddl in installation.lire_droits_windows(chemin, False):
            protege, motif = installation.serveur.sddl_est_protege(sddl)
            self.assertTrue(protege, motif)

    def test_une_cle_relue_juste_apres_sa_creation_est_deja_reservee(self):
        # C3-T3e e3 : AUCUNE autre opération entre la création et la relecture. Sous la racine
        # protégée, un fichier créé autrement hérite de la lecture des utilisateurs.
        chemin = self.chemin("essai-nee-reservee.pem")
        self.addCleanup(lambda: os.path.exists(chemin) and os.remove(chemin))
        installation.creer_fichier_reserve(chemin)
        lus = installation.lire_droits_windows(chemin, False)
        self.assertEqual(len(lus), 1)
        for _, sddl in lus:
            protege, motif = installation.serveur.sddl_est_protege(sddl)
            self.assertTrue(protege, motif)
        self.assertEqual(installation.serveur.proprietaire_windows(chemin),
                         serveur_sid_administrateurs())
        self.assertEqual(os.path.getsize(chemin), 0)
        # Et le générateur, qui l'ouvre en `O_TRUNC`, en garde les droits.
        os.close(os.open(chemin, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600))
        self.assertEqual(installation.lire_droits_windows(chemin, False), lus)

    def test_le_dossier_pour_la_tablette_ne_porte_que_le_certificat_public(self):
        self.assertEqual(sorted(os.listdir(self.pour_la_tablette)),
                         ["Installer sur la tablette.txt", "autorite.crt"])
        with open(os.path.join(self.pour_la_tablette, "autorite.crt"), "rb") as copie, \
                open(self.chemin("autorite.crt"), "rb") as original:
            self.assertEqual(copie.read(), original.read())
        with open(os.path.join(self.pour_la_tablette, "Installer sur la tablette.txt"), "rb") as f:
            consigne = f.read().decode("ascii")
        self.assertIn("Certificat CA", consigne)
        self.assertNotIn("PRIVATE KEY", consigne)

    def test_une_seconde_preparation_conserve_le_certificat_et_l_autorite(self):
        avant = {nom: os.stat(self.chemin(nom)).st_mtime_ns
                 for nom in ("autorite.crt", "certificat.pem", "cle.pem", "autorite-cle.pem")}
        empreinte = self.empreinte_de_l_autorite()
        code, sortie = self.preparer(self.bac, "-ReservationFaite", "-Adresse", self.adresse)
        self.assertEqual(code, 0, sortie)
        self.assertIn("Certificatexistantconserv", _normaliser(sortie), sortie)
        apres = {nom: os.stat(self.chemin(nom)).st_mtime_ns for nom in avant}
        self.assertEqual(avant, apres)
        self.assertEqual(self.empreinte_de_l_autorite(), empreinte)
        self.assertTrue(self.est_dans_le_magasin(empreinte))
        self.assertEqual([n for n in os.listdir(self.bac) if n.startswith(".roues-")], [])


# ---------------------------------------------------------------------------
# C3-T3d d3 : l'identité importée (`serveur.py --config --identite`)
# ---------------------------------------------------------------------------

MOT_DE_PASSE_D_ESSAI = "motdepasse-d-essai"
# Un PNG minimal pour la seule signature : `valider_logo` ne lit que les huit premiers octets.
PNG_D_ESSAI = b"\x89PNG\r\n\x1a\n" + b"fictif"
LOGO_D_ESSAI = "images/cabinet/logo-fictif.png"


def identite_fictive(**retouches):
    """Les sept clés du serveur, DÉRIVÉES de `CLES_CABINET` (jamais recopiées), des valeurs
    fictives, uniques : une valeur qui apparaîtrait dans une sortie se reconnaît partout."""
    identite = {cle: "valeur-fictive-de-" + cle for cle in serveur.CLES_CABINET}
    identite.update(praticien="Praticienne Fictive-Essai", courriel="contact-cabinet-test",
                    logo="", convention_nommage="Bilan_{date}_{patient}")
    identite.update(retouches)
    return identite


def octets_d_identite(identite, complement=0):
    """Le JSON de l'atelier ; `complement` : des blancs en fin de fichier, pour la taille."""
    return json.dumps(identite, ensure_ascii=False, indent=2).encode("utf-8") + b" " * complement


class IdentiteImportee(unittest.TestCase):
    """C3-T3d d3, 8.d3.1 à 8.d3.3 : `lire_identite_importee` et `definir_mot_de_passe(fichier)`,
    en mémoire, dans un `config.json` de bac (jamais celui du dépôt)."""

    def setUp(self):
        self.travail = os.path.realpath(tempfile.mkdtemp(prefix="bilan-identite-"))
        self.addCleanup(shutil.rmtree, self.travail, ignore_errors=True)
        self.config_json = os.path.join(self.travail, "config.json")
        self.fichier = os.path.join(self.travail, "identite-cabinet.json")
        patch = unittest.mock.patch.object(serveur, "CONFIG", self.config_json)
        patch.start()
        self.addCleanup(patch.stop)

    def ecrire(self, octets):
        with open(self.fichier, "wb") as f:
            f.write(octets)

    def lancer(self, saisies_permises=True, identifiant="cabinet-essai"):
        """Joue `definir_mot_de_passe(fichier)`. Si `saisies_permises` est faux, la moindre
        saisie (identifiant ou mot de passe) fait échouer le test : un refus ne demande rien."""
        entrees = []

        def saisie(invite):
            if not saisies_permises:
                raise AssertionError("une saisie a été demandée : %r" % invite)
            entrees.append(invite)
            return identifiant

        mots = [MOT_DE_PASSE_D_ESSAI] * 2 if saisies_permises else AssertionError("mot de passe")
        sortie = io.StringIO()
        with unittest.mock.patch("builtins.input", saisie), \
                unittest.mock.patch.object(serveur.getpass, "getpass", side_effect=mots) as mdp, \
                unittest.mock.patch.object(
                    serveur, "saisir_cabinet",
                    side_effect=AssertionError("l'identité a été saisie au lieu d'être importée")), \
                contextlib.redirect_stdout(sortie):
            code = serveur.definir_mot_de_passe(self.fichier)
        return code, sortie.getvalue(), entrees, mdp.call_count

    def config_ecrite(self):
        with open(self.config_json, encoding="utf-8") as f:
            return json.load(f)

    def test_l_identite_importee_est_ecrite_sans_rien_saisir_du_cabinet(self):
        identite = identite_fictive()
        self.ecrire(octets_d_identite(identite))
        code, sortie, entrees, mots_de_passe = self.lancer()
        self.assertEqual(code, 0, sortie)
        # Seuls l'identifiant et le mot de passe (deux saisies) sont demandés, comme avant.
        self.assertEqual(len(entrees), 1)
        self.assertEqual(mots_de_passe, 2)
        ecrit = self.config_ecrite()
        self.assertEqual(ecrit["cabinet"], identite)
        self.assertEqual(ecrit["utilisateur"], "cabinet-essai")
        self.assertTrue(serveur.verifier_mot_de_passe(MOT_DE_PASSE_D_ESSAI, ecrit["mot_de_passe"]))

    def test_le_recapitulatif_donne_le_nombre_de_champs_et_aucune_valeur(self):
        # 8.d3.3. Le nombre est celui du contrat (sept) ET celui du serveur.
        self.assertEqual(len(serveur.CLES_CABINET), 7)
        identite = identite_fictive()
        self.ecrire(octets_d_identite(identite))
        code, sortie, _, _ = self.lancer()
        self.assertEqual(code, 0, sortie)
        self.assertIn("Identité du cabinet importée (7 champs)", sortie)
        for cle, valeur in identite.items():
            if valeur:
                with self.subTest(cle=cle):
                    self.assertNotIn(valeur, sortie)

    def test_un_logo_a_poser_avertit_sans_citer_son_nom(self):
        # L'avertissement existant reste, et ne cite que son motif : jamais le nom du logo, qui est
        # une valeur d'identité.
        self.ecrire(octets_d_identite(identite_fictive(logo=LOGO_D_ESSAI)))
        code, sortie, _, _ = self.lancer()
        self.assertEqual(code, 0, sortie)
        self.assertIn("AVERTISSEMENT : ce logo sera refusé au démarrage (absent)", sortie)
        self.assertNotIn("logo-fictif", sortie)

    def refus(self):
        """Les contenus que `--identite` doit refuser : (nom, octets, fragment attendu)."""
        base = identite_fictive()
        en_trop = dict(base, cle_en_trop="SECRET-DE-LA-CLE-EN-TROP")
        manquante = {c: v for c, v in base.items() if c != "courriel"}
        return [
            ("clé en trop", octets_d_identite(en_trop), "clé(s) en trop : 'cle_en_trop'"),
            ("clé manquante", octets_d_identite(manquante), "clé(s) absente(s) : 'courriel'"),
            ("valeur non chaîne : nombre", octets_d_identite(dict(base, nom=12)),
             "pas des chaînes : 'nom'"),
            ("valeur non chaîne : null", octets_d_identite(dict(base, adresse=None)),
             "pas des chaînes : 'adresse'"),
            ("valeur non chaîne : liste", octets_d_identite(dict(base, telephone=["x"])),
             "pas des chaînes : 'telephone'"),
            ("praticien vide", octets_d_identite(dict(base, praticien="")), "« praticien » est vide"),
            ("praticien de blancs", octets_d_identite(dict(base, praticien="  \t ")),
             "« praticien » est vide"),
            ("65 Kio", octets_d_identite(base, complement=65 * 1024), "trop volumineux"),
            ("JSON invalide", b"{pas du json", "JSON en UTF-8 attendu"),
            ("vide", b"", "JSON en UTF-8 attendu"),
            ("UTF-8 invalide", b"\xff\xfe" + octets_d_identite(base), "JSON en UTF-8 attendu"),
            ("BOM", b"\xef\xbb\xbf" + octets_d_identite(base), "JSON en UTF-8 attendu"),
            ("racine liste", b"[]", "un objet JSON est attendu"),
            ("racine chaîne", b'"Docteur"', "un objet JSON est attendu"),
            # Audit C3-T3d3 : du JSON valide (l'échappement \ud800), que UTF-8 ne sait pas écrire.
            ("substitut isolé (praticien)",
             json.dumps(dict(base, praticien="A\ud800")).encode("ascii"), "ne sait pas écrire"),
            ("substitut isolé (nom)",
             json.dumps(dict(base, nom="\udfff")).encode("ascii"), "ne sait pas écrire"),
            # Sous 3.9, json.loads lève RecursionError : un refus, pas une trace. Sous les Python plus
            # récents, c'est un refus de toute façon : le cas est le même.
            ("imbriqué sans fin", b"[" * 60000, "JSON en UTF-8 attendu"),
            ("imbriqué puis fermé", b"[" * 30000 + b"]" * 30000, "JSON"),    # 3.9 : RecursionError ; 3.14 : une liste
        ]

    def test_chaque_refus_ne_demande_rien_n_ecrit_rien_et_rend_1(self):
        # 8.d3.1 : dans chaque cas, `config.json` n'existe pas ensuite, et aucune saisie n'a eu lieu
        # (`lancer(False)` fait échouer la moindre).
        for nom, octets, fragment in self.refus():
            with self.subTest(nom):
                self.ecrire(octets)
                code, sortie, _, _ = self.lancer(saisies_permises=False)
                self.assertEqual(code, 1, sortie)
                self.assertIn(fragment, sortie)
                self.assertFalse(os.path.exists(self.config_json), nom)

    def test_un_refus_ne_cite_jamais_une_valeur(self):
        # 8.d3.3, côté refus : ni la valeur de la clé en trop, ni le praticien.
        base = identite_fictive()
        self.ecrire(octets_d_identite(dict(base, cle_en_trop="SECRET-DE-LA-CLE-EN-TROP")))
        _, sortie, _, _ = self.lancer(saisies_permises=False)
        self.assertNotIn("SECRET-DE-LA-CLE-EN-TROP", sortie)
        for valeur in base.values():
            if valeur:
                self.assertNotIn(valeur, sortie)

    def test_un_nom_de_cle_demesure_est_tronque(self):
        # Le nom d'une clé vient du fichier : il ne fait pas enfler une capture d'écran.
        self.ecrire(octets_d_identite(dict(identite_fictive(), **{"x" * 5000: "y"})))
        _, sortie, _, _ = self.lancer(saisies_permises=False)
        self.assertLess(len(sortie), 400, sortie)

    def test_la_limite_est_64_kio_inclus(self):
        # Le témoin de la borne : 64 Kio exactement passent, un octet de plus non.
        identite = identite_fictive()
        base = len(octets_d_identite(identite))
        self.ecrire(octets_d_identite(identite, complement=64 * 1024 - base))
        self.assertEqual(os.path.getsize(self.fichier), 64 * 1024)
        self.assertEqual(serveur.lire_identite_importee(self.fichier), identite)
        self.ecrire(octets_d_identite(identite, complement=64 * 1024 - base + 1))
        with self.assertRaises(ValueError):
            serveur.lire_identite_importee(self.fichier)

    def test_un_fichier_absent_ou_un_dossier_est_refuse(self):
        for chemin in (os.path.join(self.travail, "absent.json"), self.travail):
            with self.subTest(chemin=os.path.basename(chemin)):
                with self.assertRaises(ValueError) as ctx:
                    serveur.lire_identite_importee(chemin)
                self.assertIn("illisible", str(ctx.exception))
                self.assertNotIn(self.travail, str(ctx.exception))

    def test_un_config_existant_survit_a_un_refus(self):
        avant = b'{"utilisateur": "ancien", "mot_de_passe": "x"}'
        with open(self.config_json, "wb") as f:
            f.write(avant)
        self.ecrire(b"[]")
        code, _, _, _ = self.lancer(saisies_permises=False)
        self.assertEqual(code, 1)
        with open(self.config_json, "rb") as f:
            self.assertEqual(f.read(), avant)

    def test_un_substitut_isole_est_refuse_sans_toucher_a_un_config_existant(self):
        # Audit C3-T3d3, moyen : accepté, il aurait fait lever `json.dump` au milieu de l'écriture et
        # laissé config.json coupé après « "praticien": », empreinte du mot de passe perdue.
        avant = json.dumps({"utilisateur": "ancien", "mot_de_passe": "pbkdf2_sha256$x",
                            "dossier_pdf": "D:/Bilans"}).encode("utf-8")
        with open(self.config_json, "wb") as f:
            f.write(avant)
        self.ecrire(json.dumps(identite_fictive(praticien="A\ud800")).encode("ascii"))
        code, sortie, _, _ = self.lancer(saisies_permises=False)
        self.assertEqual(code, 1, sortie)
        with open(self.config_json, "rb") as f:
            self.assertEqual(f.read(), avant)

    def test_un_echec_d_encodage_ne_vide_jamais_config_json(self):
        # Le second garde-fou, indépendant du premier : même si une valeur non encodable arrivait
        # jusqu'à l'écriture (la saisie au clavier, `surrogateescape`), config.json n'est pas ouvert.
        avant = json.dumps({"utilisateur": "ancien", "mot_de_passe": "pbkdf2_sha256$x"}).encode("utf-8")
        with open(self.config_json, "wb") as f:
            f.write(avant)

        def saisie_pourrie(config):
            config["cabinet"] = dict(identite_fictive(), praticien="A\ud800")
            return config

        with unittest.mock.patch("builtins.input", return_value="cabinet-essai"), \
                unittest.mock.patch.object(serveur.getpass, "getpass",
                                           side_effect=[MOT_DE_PASSE_D_ESSAI] * 2), \
                unittest.mock.patch.object(serveur, "saisir_cabinet", side_effect=saisie_pourrie), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(UnicodeEncodeError):
                serveur.definir_mot_de_passe()
        with open(self.config_json, "rb") as f:
            self.assertEqual(f.read(), avant)

    @unittest.skipIf(os.name == "nt", "modes POSIX")
    def test_un_config_existant_reste_sur_place_et_en_600(self):
        # Écrit SUR PLACE (pas remplacé) : le fichier garde son inode, donc sous Windows ses droits ;
        # `os.chmod` le ramène à 600 sous POSIX.
        with open(self.config_json, "wb") as f:
            f.write(b"{}")
        os.chmod(self.config_json, 0o644)
        inode = os.stat(self.config_json).st_ino
        self.ecrire(octets_d_identite(identite_fictive()))
        code, sortie, _, _ = self.lancer()
        self.assertEqual(code, 0, sortie)
        self.assertEqual(os.stat(self.config_json).st_ino, inode)
        self.assertEqual(os.stat(self.config_json).st_mode & 0o777, 0o600)

    def test_les_accents_et_les_caracteres_hors_ascii_passent(self):
        identite = identite_fictive(nom="Cabinet de l'Étoile — Brest", praticien="Zoé Œuvre")
        self.ecrire(octets_d_identite(identite))
        code, sortie, _, _ = self.lancer()
        self.assertEqual(code, 0, sortie)
        self.assertEqual(self.config_ecrite()["cabinet"], identite)


class OptionIdentiteDeMain(unittest.TestCase):
    """C3-T3d d3 : `--identite` n'est admis qu'avec `--config` (code 2, comme tout usage faux)."""

    def lancer(self, *arguments, **patches):
        sortie = io.StringIO()
        with unittest.mock.patch.object(sys, "argv", ["serveur.py"] + list(arguments)), \
                unittest.mock.patch.object(
                    serveur, "demarrer", side_effect=AssertionError("le serveur a démarré")), \
                unittest.mock.patch.object(serveur, "definir_mot_de_passe",
                                           return_value=patches.get("code", 0)) as definir, \
                contextlib.redirect_stderr(sortie):
            try:
                code = serveur.main()
            except SystemExit as sortie_de_force:
                code = sortie_de_force.code
        return code, sortie.getvalue(), definir

    def test_identite_sans_config_est_une_erreur_d_usage(self):
        code, sortie, definir = self.lancer("--identite", "fichier.json")
        self.assertEqual(code, 2)
        self.assertIn("--identite n'est admis qu'avec --config", sortie)
        definir.assert_not_called()

    def test_config_avec_identite_passe_le_fichier(self):
        code, _, definir = self.lancer("--config", "--identite", "fichier.json")
        self.assertEqual(code, 0)
        definir.assert_called_once_with("fichier.json")

    def test_config_seul_ne_passe_aucune_identite(self):
        code, _, definir = self.lancer("--config")
        self.assertEqual(code, 0)
        definir.assert_called_once_with(None)

    def test_le_code_de_l_import_remonte_a_main(self):
        code, _, _ = self.lancer("--config", "--identite", "fichier.json", code=1)
        self.assertEqual(code, 1)


class ConfigSansIdentiteInchangee(unittest.TestCase):
    """8.d3.2 : sans `--identite`, `--config` écrit le même `config.json` qu'avant, à la saisie
    près. Le témoin : la même saisie par `definir_mot_de_passe()` et par `main()` (`--config`)."""

    # Le logo reste vide (le défaut est conservé) : une saisie quelconque ferait avertir, et
    # l'avertissement n'est pas ce que ce test juge.
    SAISIES = ["cabinet-essai"] + ["" if cle == "logo" else "saisie-%d" % n
                                   for n, cle in enumerate(serveur.CLES_CABINET)]

    def jouer(self, par_main):
        travail = os.path.realpath(tempfile.mkdtemp(prefix="bilan-config-"))
        self.addCleanup(shutil.rmtree, travail, ignore_errors=True)
        chemin = os.path.join(travail, "config.json")
        reponses = iter(self.SAISIES)
        sortie = io.StringIO()
        with unittest.mock.patch.object(serveur, "CONFIG", chemin), \
                unittest.mock.patch("builtins.input", lambda invite: next(reponses)), \
                unittest.mock.patch.object(serveur.getpass, "getpass",
                                           side_effect=[MOT_DE_PASSE_D_ESSAI] * 2), \
                unittest.mock.patch.object(sys, "argv", ["serveur.py", "--config"]), \
                contextlib.redirect_stdout(sortie):
            code = serveur.main() if par_main else serveur.definir_mot_de_passe()
        self.assertEqual(code, 0, sortie.getvalue())
        with open(chemin, encoding="utf-8") as f:
            return json.load(f), sortie.getvalue()

    def test_le_config_de_main_est_celui_de_la_fonction_cle_a_cle(self):
        direct, sortie_directe = self.jouer(par_main=False)
        par_main, sortie_de_main = self.jouer(par_main=True)
        self.assertEqual(set(direct), set(par_main))
        for cle in direct:
            if cle == "mot_de_passe":
                # Salé : deux condensés différents du même mot de passe.
                for ecrit in (direct, par_main):
                    self.assertTrue(serveur.verifier_mot_de_passe(MOT_DE_PASSE_D_ESSAI, ecrit[cle]))
            else:
                with self.subTest(cle=cle):
                    self.assertEqual(direct[cle], par_main[cle])
        self.assertEqual(sortie_directe, sortie_de_main)
        # Et ce que l'on a TAPÉ est ce qui est écrit, ni plus ni moins : le « avant » ne se
        # définit pas par la fonction qu'on juge. Les clés viennent de CONFIG_DEFAUT, l'identité
        # des saisies, le reste est celui des défauts.
        cabinet = {cle: saisie or serveur.CONFIG_DEFAUT["cabinet"][cle]
                   for cle, saisie in zip(serveur.CLES_CABINET, self.SAISIES[1:])}
        attendu = dict(serveur.CONFIG_DEFAUT, utilisateur=self.SAISIES[0], cabinet=cabinet)
        for ecrit in (direct, par_main):
            self.assertEqual({c: v for c, v in ecrit.items() if c != "mot_de_passe"},
                             {c: v for c, v in attendu.items() if c != "mot_de_passe"})
        # Les deux phrases d'avant, mot pour mot, et pas un mot de l'import.
        self.assertEqual(
            sortie_directe,
            "\nIdentité du cabinet, affichée sur chaque bilan généré.\n"
            "\nConfiguration écrite dans config.json (permissions 600).\n"
            "Identifiant : %s\n" % self.SAISIES[0])
        self.assertNotIn("importée", sortie_directe)


# ---------------------------------------------------------------------------
# C3-T3d d3 : `fournitures.py identite` et `assembler`
# ---------------------------------------------------------------------------

class IdentiteDeLAtelier(unittest.TestCase):
    """`fournitures.py identite --atelier <travail> --vers <dossier>` : l'identité de l'atelier et
    son logo, jugés par le serveur lui-même, posés dans `fournitures/` du paquet poste nu."""

    def setUp(self):
        self.atelier = os.path.realpath(tempfile.mkdtemp(prefix="bilan-atelier-"))
        self.addCleanup(shutil.rmtree, self.atelier, ignore_errors=True)
        self.vers = os.path.join(self.atelier + "-fournitures", "fournitures")
        self.addCleanup(shutil.rmtree, self.atelier + "-fournitures", ignore_errors=True)

    def poser(self, identite, avec_logo=True, octets=None):
        with open(os.path.join(self.atelier, "identite-cabinet.json"), "wb") as f:
            f.write(octets if octets is not None else octets_d_identite(identite))
        if avec_logo:
            os.makedirs(os.path.join(self.atelier, "images", "cabinet"), exist_ok=True)
            with open(os.path.join(self.atelier, "images", "cabinet", "logo-fictif.png"), "wb") as f:
                f.write(PNG_D_ESSAI)

    def lancer(self, *arguments, atelier=None, vers=None):
        sortie = io.StringIO()
        with contextlib.redirect_stdout(sortie), contextlib.redirect_stderr(sortie):
            code = fournitures.main(["identite", "--atelier", atelier or self.atelier,
                                     "--vers", vers or self.vers] + list(arguments),
                                    racine_depot=str(RACINE))
        return code, sortie.getvalue()

    def fichiers(self):
        trouves = []
        for dossier, _, noms in os.walk(self.vers):
            trouves += [os.path.relpath(os.path.join(dossier, n), self.vers).replace(os.sep, "/")
                        for n in noms]
        return sorted(trouves)

    def test_l_identite_et_le_logo_sont_poses_a_l_octet(self):
        identite = identite_fictive(logo=LOGO_D_ESSAI)
        self.poser(identite)
        code, sortie = self.lancer()
        self.assertEqual(code, 0, sortie)
        self.assertEqual(self.fichiers(), ["cabinet/logo-fictif.png", "identite-cabinet.json"])
        with open(os.path.join(self.vers, "identite-cabinet.json"), "rb") as f:
            self.assertEqual(f.read(), octets_d_identite(identite))
        with open(os.path.join(self.vers, "cabinet", "logo-fictif.png"), "rb") as f:
            self.assertEqual(f.read(), PNG_D_ESSAI)
        # 8.d3.3 : aucune valeur d'identité à l'écran, ni le nom du logo.
        for valeur in list(identite.values()):
            if valeur:
                self.assertNotIn(valeur, sortie)
        self.assertNotIn("logo-fictif", sortie)

    def test_sans_logo_ou_avec_celui_du_pilote_aucun_logo_n_est_joint(self):
        for nom, logo in (("vide", ""), ("pilote", serveur.LOGO_PAR_DEFAUT)):
            with self.subTest(nom):
                self.poser(identite_fictive(logo=logo), avec_logo=False)
                code, sortie = self.lancer()
                self.assertEqual(code, 0, sortie)
                self.assertEqual(self.fichiers(), ["identite-cabinet.json"])
                shutil.rmtree(self.vers)

    def test_un_logo_de_blancs_est_pas_de_logo_sans_trace_ni_fichier_orphelin(self):
        # Audit C3-T3d3 : `valider_logo` admet un champ de blancs (« pas de logo », un choix), mais la
        # copie suivait la chaîne brute : l'identité était écrite, puis `FileNotFoundError`.
        for blancs in ("   ", "\t", " \n "):
            with self.subTest(repr(blancs)):
                self.poser(identite_fictive(logo=blancs), avec_logo=False)
                code, sortie = self.lancer()
                self.assertEqual(code, 0, sortie)
                self.assertNotIn("Traceback", sortie)
                self.assertIn("aucun à joindre", sortie)
                self.assertEqual(self.fichiers(), ["identite-cabinet.json"])
                shutil.rmtree(self.vers)

    def test_un_substitut_isole_ou_un_json_imbrique_est_refuse_sans_rien_ecrire(self):
        for nom, octets in (("substitut", json.dumps(identite_fictive(praticien="A\ud800")).encode("ascii")),
                            ("imbriqué", b"[" * 60000)):
            with self.subTest(nom):
                self.poser(identite_fictive(), avec_logo=False, octets=octets)
                code, sortie = self.lancer()
                self.assertEqual(code, 1, sortie)
                self.assertNotIn("Traceback", sortie)
                self.assertFalse(os.path.exists(self.vers))

    def test_un_logo_refuse_n_ecrit_rien(self):
        # Absent de l'atelier ; hors de la forme `images/cabinet/<nom>` ; extension non servie ;
        # vide ; signature fausse.
        cas = {"absent": LOGO_D_ESSAI, "forme": "images/autre/logo-fictif.png",
               "remontee": "../logo-fictif.png", "extension": "images/cabinet/logo-fictif.exe"}
        for nom, logo in cas.items():
            with self.subTest(nom):
                self.poser(identite_fictive(logo=logo), avec_logo=False)
                code, sortie = self.lancer()
                self.assertEqual(code, 1, sortie)
                self.assertIn("logo est refusé", sortie)
                self.assertFalse(os.path.exists(self.vers))
        self.poser(identite_fictive(logo=LOGO_D_ESSAI), avec_logo=False)
        os.makedirs(os.path.join(self.atelier, "images", "cabinet"))
        for nom, contenu in (("vide", b""), ("signature fausse", b"GIF89a-pas-un-png")):
            with self.subTest(nom):
                with open(os.path.join(self.atelier, "images", "cabinet", "logo-fictif.png"), "wb") as f:
                    f.write(contenu)
                code, _ = self.lancer()
                self.assertEqual(code, 1)
                self.assertFalse(os.path.exists(self.vers))

    def test_une_identite_refusee_n_ecrit_rien_et_le_serveur_juge(self):
        self.poser(identite_fictive(), avec_logo=False,
                   octets=octets_d_identite(dict(identite_fictive(), cle_en_trop="SECRET")))
        code, sortie = self.lancer()
        self.assertEqual(code, 1, sortie)
        self.assertIn("clé(s) en trop", sortie)
        self.assertNotIn("SECRET", sortie)
        self.assertFalse(os.path.exists(self.vers))

    def test_une_identite_absente_de_l_atelier_est_refusee(self):
        code, sortie = self.lancer()
        self.assertEqual(code, 1, sortie)
        self.assertIn("illisible", sortie)
        self.assertFalse(os.path.exists(self.vers))

    def test_un_atelier_ou_une_destination_dans_le_depot_est_refuse_sans_rien_ecrire(self):
        self.poser(identite_fictive(), avec_logo=False)
        dans_le_depot = str(RACINE / "tests")
        jamais = os.path.join(dans_le_depot, "bilan-jamais-cree")
        for nom, arguments in (("atelier", dict(atelier=dans_le_depot)),
                               ("destination", dict(vers=jamais))):
            with self.subTest(nom):
                code, sortie = self.lancer(**arguments)
                self.assertEqual(code, 2, sortie)
                self.assertIn("dans le dépôt Git", sortie)
        self.assertFalse(os.path.exists(jamais))
        self.assertFalse(os.path.exists(self.vers))

    def test_un_atelier_qui_n_existe_pas_est_une_erreur_d_usage(self):
        code, sortie = self.lancer(atelier=os.path.join(self.atelier, "absent"))
        self.assertEqual(code, 2, sortie)

    def test_un_lien_vers_le_depot_compte_comme_le_depot(self):
        self.poser(identite_fictive(), avec_logo=False)
        lien = os.path.join(self.atelier, "lien")
        os.symlink(str(RACINE / "tests"), lien)
        code, _ = self.lancer(atelier=lien)
        self.assertEqual(code, 2)


class AssemblerLesFournitures(unittest.TestCase):
    """`fournitures.py assembler` : EXACTEMENT le jeu épinglé, recalculé, et `epingles.json`."""

    PYTHON = b"faux python embarque"
    ROUE = b"fausse roue"
    ANCIENNE_ROUE = b"roue d'une ancienne epingle"

    def setUp(self):
        self.travail = os.path.realpath(tempfile.mkdtemp(prefix="bilan-assemblage-"))
        self.addCleanup(shutil.rmtree, self.travail, ignore_errors=True)
        self.cache = os.path.join(self.travail, "cache")
        self.vers = os.path.join(self.travail, "fournitures")
        epingles = epingles_valides()
        epingles["python"].update(sha256=sha(self.PYTHON))
        epingles["roues"] = [{"fichier": "cffi-1.0-cp314-cp314-win_amd64.whl",
                              "url": "https://exemple.invalide/w/cffi-1.0-cp314-cp314-win_amd64.whl",
                              "sha256": sha(self.ROUE)}]
        self.chemin_epingles = os.path.join(self.travail, "epingles.json")
        with open(self.chemin_epingles, "w", encoding="utf-8") as f:
            json.dump(epingles, f)
        self.poser(os.path.join(self.cache, epingles["python"]["fichier"]), self.PYTHON)
        self.poser(os.path.join(self.cache, "roues", epingles["roues"][0]["fichier"]), self.ROUE)

    def poser(self, chemin, octets):
        os.makedirs(os.path.dirname(chemin), exist_ok=True)
        with open(chemin, "wb") as f:
            f.write(octets)

    def lancer(self, *arguments):
        sortie = io.StringIO()
        with contextlib.redirect_stdout(sortie), contextlib.redirect_stderr(sortie):
            code = fournitures.main(["assembler", "--depuis", self.cache, "--vers", self.vers]
                                    + list(arguments), chemin_epingles=self.chemin_epingles,
                                    racine_depot=str(RACINE))
        return code, sortie.getvalue()

    def fichiers(self):
        trouves = []
        for dossier, _, noms in os.walk(self.vers):
            trouves += [os.path.relpath(os.path.join(dossier, n), self.vers).replace(os.sep, "/")
                        for n in noms]
        return sorted(trouves)

    def test_le_jeu_epingle_est_copie_avec_les_epingles_a_l_octet(self):
        code, sortie = self.lancer()
        self.assertEqual(code, 0, sortie)
        self.assertEqual(self.fichiers(), [
            "epingles.json", "python-3.14.11-embed-amd64.zip",
            "roues/cffi-1.0-cp314-cp314-win_amd64.whl"])
        with open(self.chemin_epingles, "rb") as source, \
                open(os.path.join(self.vers, "epingles.json"), "rb") as copie:
            self.assertEqual(copie.read(), source.read())

    def test_une_ancienne_roue_du_cache_n_est_jamais_livree(self):
        # `certificat` refuse tout fichier en trop dans roues\ : le cache d'un éditeur garde les
        # versions d'avant, la livraison non.
        self.poser(os.path.join(self.cache, "roues", "cffi-0.9-cp314-cp314-win_amd64.whl"),
                   self.ANCIENNE_ROUE)
        self.poser(os.path.join(self.cache, "reste.txt"), b"x")
        code, sortie = self.lancer()
        self.assertEqual(code, 0, sortie)
        self.assertNotIn("roues/cffi-0.9-cp314-cp314-win_amd64.whl", self.fichiers())
        self.assertNotIn("reste.txt", self.fichiers())
        self.assertEqual(len(self.fichiers()), 3)

    def test_un_cache_altere_ou_incomplet_n_assemble_rien(self):
        epingles = fournitures.lire_epingles(self.chemin_epingles)
        roue = os.path.join(self.cache, "roues", epingles["roues"][0]["fichier"])
        python = os.path.join(self.cache, epingles["python"]["fichier"])
        for nom, chemin, octets in (("roue altérée", roue, self.ROUE + b"!"),
                                    ("python altéré", python, b"autre chose")):
            with self.subTest(nom):
                self.poser(chemin, octets)
                code, sortie = self.lancer()
                self.assertEqual(code, 1, sortie)
                self.assertFalse(os.path.exists(self.vers), "rien n'est copié avant le jugement")
                self.poser(chemin, self.ROUE if chemin == roue else self.PYTHON)
        os.remove(roue)
        code, sortie = self.lancer()
        self.assertEqual(code, 1, sortie)
        self.assertFalse(os.path.exists(self.vers))

    def test_un_cache_ou_une_destination_dans_le_depot_est_refuse(self):
        for arguments in (["assembler", "--depuis", str(RACINE / "tests"), "--vers", self.vers],
                          ["assembler", "--depuis", self.cache, "--vers", str(RACINE / "tests" / "x")]):
            with self.subTest(arguments[1:]):
                sortie = io.StringIO()
                with contextlib.redirect_stderr(sortie):
                    code = fournitures.main(arguments, chemin_epingles=self.chemin_epingles,
                                            racine_depot=str(RACINE))
                self.assertEqual(code, 2)
        self.assertFalse(os.path.exists(self.vers))


# ---------------------------------------------------------------------------
# C3-T3d d3 : l'étape 4 et le bout en bout, sous Windows
# ---------------------------------------------------------------------------

@unittest.skipUnless(os.name == "nt", "Python embarqué de Windows : Windows seulement")
class IdentiteDuPosteNuSousWindows(PosteNu, unittest.TestCase):
    """C3-T3d d3, 8.d3.8 (M-d3.2, M-d3.5) : l'étape 4 de `preparer-poste.ps1`, pour de bon, avec le
    vrai Python embarqué. La saisie du mot de passe (`getpass` lit la console, pas l'entrée
    standard) n'est pas jouable ici : ce sont les CHEMINS DE REFUS et de SAUT, qui s'arrêtent avant
    toute saisie, qui le sont. La saisie elle-même est la partie d3 de la fiche d'essai (8.d3.7).

    Le script s'arrête après l'étape 4 (`-ArreterApres 4`) : ni protection, ni clé, ni magasin."""

    @classmethod
    def setUpClass(cls):
        cls.exiger_un_lanceur_jetable()
        adresses = adresses_privees_de_l_interface(cls.powershell)
        if not adresses:
            raise AssertionError("aucune interface en service n'a de passerelle IPv4 et une adresse "
                                 "privée : voir RELEVE_DES_INTERFACES ci-dessus")
        cls.adresse = adresses[0]

    def bac_poste_nu(self, **options):
        bac = self.fabriquer_un_bac(poste_nu=True, **options)
        self.addCleanup(effacer, bac)
        return bac

    def preparer_jusqu_a_l_etape_4(self, bac):
        return self.preparer(bac, "-ArreterApres", "4", "-ReservationFaite", "-Adresse", self.adresse)

    def test_une_identite_refusee_arrete_tout_avant_la_protection_sans_ecrire_config_json(self):
        # M-d3.2 côté script : le refus du serveur est un refus du script, et `config.json` n'existe
        # pas ensuite. L'identité fautive porte une valeur reconnaissable : elle n'est jamais citée.
        faute = octets_d_identite(dict(identite_fictive(), cle_en_trop="SECRET-DE-LA-CLE-EN-TROP"))
        bac = self.bac_poste_nu(identite=faute, avec_config=False)
        code, sortie = self.preparer_jusqu_a_l_etape_4(bac)
        plat = _normaliser(sortie)
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("Etape4:", plat)
        # Des fragments ASCII : la console Windows réécrit les accents d'un tube.
        self.assertIn("cle_en_trop", sortie)
        self.assertIn("Refus", sortie)
        self.assertNotIn("SECRET-DE-LA-CLE-EN-TROP", sortie)
        self.assertNotIn("Etape5:", plat)
        self.assertFalse(os.path.exists(os.path.join(bac, "config.json")))
        self.assertEqual([n for n in os.listdir(bac) if n.endswith(".pem") or n == "autorite.crt"], [])

    def test_le_logo_est_copie_avant_l_import_puis_un_refus_ne_le_retire_pas(self):
        # Le témoin que l'étape a bien atteint l'appel du serveur : le logo, copié AVANT lui, est là.
        faute = octets_d_identite(dict(identite_fictive(logo=LOGO_D_ESSAI), cle_en_trop="x"))
        bac = self.bac_poste_nu(identite=faute, avec_config=False, avec_logo=True)
        code, sortie = self.preparer_jusqu_a_l_etape_4(bac)
        self.assertNotEqual(code, 0, sortie)
        copie = os.path.join(bac, "formulaire", "images", "cabinet", "logo-fictif.png")
        with open(copie, "rb") as f:
            self.assertEqual(f.read(), PNG_D_ESSAI)
        self.assertNotIn("logo-fictif", sortie)

    def test_une_identite_absente_du_paquet_est_refusee_sans_rien_ecrire(self):
        bac = self.bac_poste_nu(avec_config=False, avec_logo=True)
        os.remove(os.path.join(bac, "fournitures", "identite-cabinet.json"))
        code, sortie = self.preparer_jusqu_a_l_etape_4(bac)
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("identite-cabinet.jsonestabsent", _normaliser(sortie), sortie)
        self.assertFalse(os.path.exists(os.path.join(bac, "config.json")))
        self.assertFalse(os.path.exists(os.path.join(bac, "formulaire", "images", "cabinet")))

    def test_un_logo_de_mauvaise_forme_n_est_jamais_copie(self):
        # Le nom du logo devient un chemin : sa forme est jugée avant la copie.
        for nom in ("images/cabinet/.x.png", "images/cabinet/a b.png", "images/cabinet/a\u00e9.png"):
            with self.subTest(nom):
                bac = self.bac_poste_nu(identite=octets_d_identite(identite_fictive(logo=nom)),
                                        avec_config=False, avec_logo=True)
                code, sortie = self.preparer_jusqu_a_l_etape_4(bac)
                self.assertNotEqual(code, 0, sortie)
                self.assertIn("n'apaslaformeattendue", _normaliser(sortie))
                self.assertFalse(os.path.exists(os.path.join(bac, "formulaire", "images", "cabinet")))
                self.assertFalse(os.path.exists(os.path.join(bac, "config.json")))

    def test_un_config_json_qui_porte_un_mot_de_passe_est_conserve_a_l_octet(self):
        # M-d3.5 : l'identité du paquet est FAUTIVE ; si l'étape la consultait, elle refuserait.
        # Elle saute, et config.json est inchangé à l'octet.
        faute = octets_d_identite(dict(identite_fictive(), cle_en_trop="x"))
        bac = self.bac_poste_nu(identite=faute)
        chemin = os.path.join(bac, "config.json")
        with open(chemin, "rb") as f:
            avant = f.read()
        code, sortie = self.preparer_jusqu_a_l_etape_4(bac)
        self.assertEqual(code, 0, sortie)
        plat = _normaliser(sortie)
        self.assertIn("Identifiantsdejaposes,config.jsonconserve", plat)
        self.assertNotIn("Refus", sortie)
        with open(chemin, "rb") as f:
            self.assertEqual(f.read(), avant)

    def test_un_mot_de_passe_vide_n_est_pas_un_mot_de_passe(self):
        faute = octets_d_identite(dict(identite_fictive(), cle_en_trop="x"))
        for nom, valeur in (("vide", ""), ("blancs", "   "), ("absent", None)):
            with self.subTest(nom):
                bac = self.bac_poste_nu(identite=faute, avec_config=False)
                config = {"port": 8000, "utilisateur": "essai"}
                if valeur is not None:
                    config["mot_de_passe"] = valeur
                with open(os.path.join(bac, "config.json"), "w", encoding="utf-8") as f:
                    json.dump(config, f)
                code, sortie = self.preparer_jusqu_a_l_etape_4(bac)
                self.assertNotEqual(code, 0, sortie)
                self.assertNotIn("deja poses", sortie)

    def test_un_config_json_illisible_n_est_jamais_ecrase(self):
        bac = self.bac_poste_nu(avec_config=False)
        chemin = os.path.join(bac, "config.json")
        with open(chemin, "wb") as f:
            f.write(b"{ceci n'est pas du json")
        code, sortie = self.preparer_jusqu_a_l_etape_4(bac)
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("config.jsonestillisible", _normaliser(sortie), sortie)
        with open(chemin, "rb") as f:
            self.assertEqual(f.read(), b"{ceci n'est pas du json")


def _port_libre_du_lanceur():
    return port_libre()


@unittest.skipUnless(os.name == "nt", "magasin de certificats, tâches SYSTEM : Windows seulement")
class PosteNuSousWindows(PosteNu, unittest.TestCase):
    """C3-T3d d3, critère 8.d3.6 : le bout en bout. Un bac « poste nu » (fournitures complètes,
    identité fictive) : `preparer-poste.ps1` (étapes 0 à 10), puis `installer-demarrage.ps1 -Python
    <cible>\\\\pythonw.exe`, puis `/sante` jugé avec le Python EMBARQUÉ.

    Le test écrit `config.json` (`getpass` lit la console, pas l'entrée standard) : l'étape 4 est donc
    jouée dans son chemin de saut. Nettoyage : tâches, règle de pare-feu, processus du Python
    embarqué, autorité du magasin PAR EMPREINTE, dossier public, `Program Files\\\\BilanPosturo`, bac."""

    NOMS_DES_TACHES = ("BilanPosturo", "BilanPosturo-MiseAJour", "BilanPosturo-Sonde")
    NOM_DE_LA_REGLE = "Bilan posturologique"

    @classmethod
    def laisser_a_un_compte_ordinaire(cls, chemin):
        """Ce que laisse l'étape 4 réelle : `config.json`, créé par `serveur.py --config` sous les
        droits HÉRITÉS de la racine, appartient à un compte qui n'est ni SYSTEM ni administrateur
        du point de vue de `defauts_de_droits` (ici le groupe Utilisateurs, plein contrôle). Le bac
        de la CI est créé par un processus élevé et n'a jamais ce défaut : sans cette pose,
        l'étape 5 pourrait laisser `config.json` tel quel sans qu'aucun test ne rougisse."""
        utilisateurs = "*" + installation.SID_UTILISATEURS
        for arguments in ([chemin, "/setowner", utilisateurs, "/Q"],
                          [chemin, "/grant", utilisateurs + ":F", "/Q"]):
            if installation.lancer_icacls(arguments) != 0:
                raise AssertionError("icacls a échoué : %s" % " ".join(arguments))
        if not installation.defauts_de_droits(chemin, "arbre"):
            raise AssertionError("la mise en place n'a pas rendu %s à un compte ordinaire"
                                 % os.path.basename(chemin))

    @classmethod
    def powershell_court(cls, commande, nom):
        return lancer_powershell(
            [cls.powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", commande],
            nom=nom, env=environnement_windows_powershell())

    @classmethod
    def etat_du_poste(cls):
        code, sortie = cls.powershell_court(
            "$t = @(Get-ScheduledTask -TaskName 'BilanPosturo*' -ErrorAction SilentlyContinue | "
            "ForEach-Object { $_.TaskName }); "
            "$r = [bool](Get-NetFirewallRule -DisplayName '%s' -ErrorAction SilentlyContinue); "
            "Write-Output ('ETAT|' + ($t -join ',') + '|' + $r)" % cls.NOM_DE_LA_REGLE,
            "etat-du-poste")
        trouve = re.search(r"ETAT\|([^|]*)\|(True|False)", sortie)
        if code != 0 or trouve is None:
            raise AssertionError("état du poste illisible (code %s) :\n%s" % (code, sortie))
        return {n for n in trouve.group(1).split(",") if n}, trouve.group(2) == "True"

    @classmethod
    def nettoyer_le_poste(cls):
        noms = ",".join("'%s'" % n for n in cls.NOMS_DES_TACHES)
        prefixe = cls.dossier_bilan.replace("'", "''")
        cls.powershell_court(
            "$ErrorActionPreference = 'SilentlyContinue'; "
            "foreach ($n in %s) { Stop-ScheduledTask -TaskName $n; "
            "Unregister-ScheduledTask -TaskName $n -Confirm:$false }; "
            "Remove-NetFirewallRule -DisplayName '%s'; "
            "Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and "
            "$_.ExecutablePath.StartsWith('%s', [StringComparison]::OrdinalIgnoreCase) } | "
            "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
            % (noms, cls.NOM_DE_LA_REGLE, prefixe), "nettoyage-du-poste")

    @classmethod
    def retirer_l_autorite_du_magasin(cls):
        chemin = os.path.join(cls.bac, "autorite.crt")
        if not os.path.isfile(chemin):
            return
        import ssl
        with open(chemin, "r", encoding="ascii") as f:
            empreinte = hashlib.sha1(ssl.PEM_cert_to_DER_cert(f.read())).hexdigest().upper()
        cls.powershell_court(
            "$ErrorActionPreference = 'SilentlyContinue'; "
            "Remove-Item -LiteralPath 'Cert:\\LocalMachine\\Root\\%s' -Force" % empreinte,
            "retrait-de-l-autorite")

    @classmethod
    def setUpClass(cls):
        cls.exiger_un_lanceur_jetable()
        adresses = adresses_privees_de_l_interface(cls.powershell)
        if not adresses:
            raise AssertionError("aucune interface en service n'a de passerelle IPv4 et une adresse "
                                 "privée : voir RELEVE_DES_INTERFACES ci-dessus")
        cls.adresse = adresses[0]
        code, sortie = cls.powershell_court(
            "[Environment]::GetFolderPath('CommonDesktopDirectory')", "bureau-public")
        cls.pour_la_tablette = os.path.join(sortie.strip(), "Pour la tablette")
        if os.path.exists(cls.pour_la_tablette):
            raise AssertionError("le poste n'est pas vierge : %s existe" % cls.pour_la_tablette)
        # Le poste est constaté VIERGE avant tout nettoyage : sur un poste qui porte une vraie
        # installation, l'échec ne retire rien.
        if cls.etat_du_poste() != (set(), False):
            raise AssertionError("le poste n'est pas vierge : un essai précédent a laissé des tâches")
        cls.port = _port_libre_du_lanceur()
        cls.bac = cls.fabriquer_un_bac(poste_nu=True, port=cls.port)
        cls.laisser_a_un_compte_ordinaire(os.path.join(cls.bac, "config.json"))
        # Ordre inverse à l'exécution : le poste (tâches, processus) d'abord, le bac en dernier.
        cls.addClassCleanup(effacer, cls.bac)
        cls.addClassCleanup(effacer, cls.pour_la_tablette)
        cls.addClassCleanup(cls.retirer_l_autorite_du_magasin)
        cls.addClassCleanup(cls.nettoyer_le_poste)
        cls.code, cls.sortie = cls.preparer(cls.bac, "-ReservationFaite", "-Adresse", cls.adresse)
        cls.code_installation = None
        cls.sortie_installation = ""
        if cls.code == 0:
            code, sortie = lancer_powershell(
                [cls.powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                 os.path.join(cls.bac, "installer-demarrage.ps1"), "-Python", cls.pythonw_exe,
                 "-DerogationChiffrement", "essai CI"],
                nom="installer-demarrage (poste nu)", env=environnement_windows_powershell())
            cls.code_installation, cls.sortie_installation = code, sortie

    def test_la_preparation_va_jusqu_au_recapitulatif_dans_l_ordre(self):
        plat = _normaliser(self.sortie)
        self.assertEqual(self.code, 0, self.sortie)
        positions = [plat.find("Etape%d:" % n) for n in range(11)]
        self.assertNotIn(-1, positions, self.sortie)
        self.assertEqual(positions, sorted(positions), self.sortie)
        # config.json existait : l'étape 4 saute, et le dit.
        self.assertIn("Identifiantsdejaposes,config.jsonconserve", plat)

    def test_le_recapitulatif_donne_la_commande_exacte_de_l_installateur(self):
        attendu = '.\\installer-demarrage.ps1 -Python "%s"' % self.pythonw_exe
        self.assertIn(_normaliser(attendu), _normaliser(self.sortie), self.sortie)

    def test_l_installateur_accepte_le_python_embarque_et_demarre_le_serveur(self):
        self.assertEqual(self.code_installation, 0, self.sortie_installation)
        taches, regle = self.etat_du_poste()
        self.assertIn("BilanPosturo", taches)
        self.assertTrue(regle, "la règle de pare-feu n'a pas été créée")

    def test_la_tache_execute_le_python_embarque_de_program_files(self):
        code, sortie = self.powershell_court(
            "Write-Output ('EXE|' + (Get-ScheduledTask -TaskName 'BilanPosturo').Actions[0].Execute)",
            "action-de-la-tache")
        trouve = re.search(r"EXE\|(.*)", sortie)
        self.assertIsNotNone(trouve, sortie)
        # `Execute` est le chemin tel que l'installateur l'a résolu : celui du Python posé par
        # l'étape 1, jamais celui du PATH ni du lanceur.
        self.assertEqual(os.path.normcase(trouve.group(1).strip().strip('"')),
                         os.path.normcase(self.pythonw_exe))
        self.assertTrue(os.path.normcase(self.pythonw_exe).startswith(
            os.path.normcase(os.path.join(programmes(), "BilanPosturo"))))

    def test_sante_est_accepte_avec_le_python_embarque(self):
        self.assertEqual(self.code_installation, 0, self.sortie_installation)
        resultat = subprocess.run(
            [self.python_exe, "-B", os.path.join(self.bac, "serveur", "installation.py"),
             "sonder-sante", "--port", str(self.port)],
            cwd=self.bac, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=120)
        self.assertEqual(resultat.returncode, 0, resultat.stdout.decode("utf-8", "replace"))

    def test_le_processus_du_serveur_est_le_python_embarque(self):
        code, sortie = self.powershell_court(
            "Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath } | "
            "ForEach-Object { Write-Output ('PROCESSUS|' + $_.ExecutablePath) }", "processus")
        executables = {os.path.normcase(m.strip()) for m in re.findall(r"PROCESSUS\|(.*)", sortie)}
        self.assertIn(os.path.normcase(self.pythonw_exe), executables)

    def test_config_json_cree_sous_les_droits_herites_est_reserve_apres_l_etape_5(self):
        # Audit C3-T3d1, observation 1 : l'étape 5 suit la création de config.json et la ferme.
        # Le fichier avait été laissé à un compte ordinaire (`setUpClass`) : il est rendu à SYSTEM
        # et aux administrateurs, propriétaire compris.
        chemin = os.path.join(self.bac, "config.json")
        self.assertEqual(installation.defauts_de_droits(chemin, "arbre"), [])
        for _, sddl in installation.lire_droits_windows(chemin):
            protege, motif = installation.serveur.sddl_est_protege(sddl)
            self.assertTrue(protege, motif)

    def test_aucune_adresse_ni_valeur_d_identite_sur_le_disque_en_clair(self):
        # D-d11 : l'adresse n'est qu'à l'écran et dans le certificat ; l'identité n'est jamais
        # écrite par le script (seul `serveur.py --config` l'écrit, dans config.json).
        cible = self.adresse.encode("ascii")
        for dossier in (self.bac, self.pour_la_tablette, self.dossier_bilan):
            for chemin, _, fichiers in os.walk(dossier):
                for nom in fichiers:
                    if nom.lower().endswith((".exe", ".dll", ".pyd", ".zip", ".whl", ".pyc", ".log")):
                        continue
                    with open(os.path.join(chemin, nom), "rb") as f:
                        self.assertNotIn(cible, f.read(), os.path.join(chemin, nom))


if __name__ == "__main__":
    unittest.main()
