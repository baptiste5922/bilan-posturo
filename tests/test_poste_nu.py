"""Tests du poste nu : les fournitures épinglées et le Python embarqué (C3-T3d, livraison d1).

Un poste nu n'a pas de Python. `preparer-poste.ps1` en pose un, embarqué, que
`outils/installateur/fournitures.py` a rapatrié et vérifié chez l'éditeur. Deux familles :

- Tests PURS, sur les trois systèmes : la forme d'`epingles.json`, `rapatrier` et `verifier`
  contre un serveur HTTP local de test (aucun réseau réel), le refus d'un dossier situé dans
  le dépôt. Ils tournent sous `python3 -O`.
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
import io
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
from test_scripts_installation import (  # noqa: E402
    VARIABLE_LANCEUR_JETABLE, _normaliser, dossier_jetable_sous_le_volume,
    environnement_windows_powershell, lancer_powershell)

VARIABLE_FOURNITURES = "BILAN_FOURNITURES"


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
        self.assertEqual(
            importes - {"argparse", "hashlib", "json", "os", "re", "ssl", "sys", "tempfile", "urllib"},
            set())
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
    def fabriquer_un_bac(cls, epingles_texte=None, archive=None):
        """Un bac à la racine du volume : `serveur\\`, `preparer-poste.ps1` et `fournitures\\`.
        Copié par `git ls-files -z`, jamais par copie d'arborescence (les données réelles d'un
        cabinet vivent à la racine du dépôt)."""
        bac = dossier_jetable_sous_le_volume("bilan-poste-")
        liste = subprocess.run(
            ["git", "ls-files", "-z", "--", "serveur", "preparer-poste.ps1"], cwd=str(RACINE),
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
        bac = self.un_bac(epingles_texte=self.epingles_texte(
            lambda e: e["python"].update(sha256=alteree)))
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


if __name__ == "__main__":
    unittest.main()
