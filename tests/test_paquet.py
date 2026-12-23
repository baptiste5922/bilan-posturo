"""Test du script de fabrication du paquet (outils/faire-paquet.sh).

Depuis la bascule (C1-T3b), `formulaire/index.html` — le formulaire de
production — EST le moteur : une coquille qui rend son corps au chargement
depuis `formulaire/schema.json` par `formulaire/moteur/rendu.js`. Ce test
vérifie donc l'inverse de ce qu'il vérifiait avant la bascule : que le
moteur et le schéma partent bel et bien dans l'archive livrée au cabinet
(un paquet qui en manquerait livrerait un formulaire VIDE), et que
`formulaire/index-v1.html` — la fiche de secours gelée — y est aussi.

Depuis C1-T4a, le script exige le client en argument (`cabinet-01`) et prend
le schéma dans `clients/<client>/schema.json` : les cas de refus (sans argument,
chemin, client inconnu) et la fidélité du schéma livré s'éprouvent chacun dans
leur propre copie.

Exécuté sur une copie du dépôt dans un dossier temporaire : le script
travaille à la racine du projet et laisserait un `.zip` dans l'arbre réel
sinon. Sauté si `sh`/`zip`/`unzip` ne sont pas disponibles : ce script ne
tourne que sur le poste de développement, jamais sur la tablette ni sur le
PC du cabinet (`outils/faire-paquet.sh`).

    python3 -m unittest tests.test_paquet
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "serveur"))

import maj  # noqa: E402


def _outil_disponible(nom):
    return shutil.which(nom) is not None


OUTILS_DISPONIBLES = all(_outil_disponible(n) for n in ("sh", "zip", "unzip"))


def _copier_le_depot():
    """Copie temporaire du strict nécessaire au script ; l'appelant la supprime."""
    dossier = tempfile.mkdtemp(prefix="bilan-paquet-")
    for nom in ("formulaire", "serveur", "outils", "docs", "clients", "blocs", "templates"):
        shutil.copytree(
            RACINE / nom, Path(dossier) / nom,
            ignore=shutil.ignore_patterns(".DS_Store", "__pycache__"),
        )
    for nom in ("demarrer-serveur.bat", "installer-demarrage.ps1",
                "desinstaller-demarrage.ps1", "preparer-poste.ps1", "installer-poste.ps1",
                "Installer.cmd", "desinstaller-poste.ps1", "Desinstaller.cmd", "LICENSE",
                "TIERS.md"):
        shutil.copy(RACINE / nom, Path(dossier) / nom)
    return dossier


@unittest.skipUnless(OUTILS_DISPONIBLES, "sh/zip/unzip requis pour fabriquer le paquet")
class FabricationDuPaquet(unittest.TestCase):
    """`outils/faire-paquet.sh`, rejoué sur une copie pour ne rien laisser dans le dépôt réel."""

    @classmethod
    def setUpClass(cls):
        cls.dossier = _copier_le_depot()
        cls.resultat = subprocess.run(
            ["sh", "outils/faire-paquet.sh", "cabinet-01"],
            cwd=cls.dossier, capture_output=True, text=True,
        )
        cls.zips = list(Path(cls.dossier).glob("BilanPosturo-*.zip"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dossier, ignore_errors=True)

    def _noms_dans_le_paquet(self):
        with zipfile.ZipFile(self.zips[0]) as archive:
            return archive.namelist()

    def test_le_script_reussit(self):
        self.assertEqual(self.resultat.returncode, 0, self.resultat.stderr)
        self.assertEqual(len(self.zips), 1, self.resultat.stdout)

    def test_moteur_present_dans_le_paquet(self):
        noms = self._noms_dans_le_paquet()
        self.assertTrue(
            any(n.endswith("formulaire/moteur/rendu.js") for n in noms),
            "le moteur de rendu manque dans le paquet : " + ", ".join(noms),
        )
        self.assertTrue(
            any(n.endswith("formulaire/schema.json") for n in noms),
            "le schéma du formulaire manque dans le paquet : " + ", ".join(noms),
        )

    def test_formulaire_de_production_present(self):
        noms = self._noms_dans_le_paquet()
        self.assertTrue(any(n.endswith("formulaire/index.html") for n in noms))
        self.assertTrue(any(n.endswith("formulaire/index-v1.html") for n in noms))
        self.assertTrue(any(n.endswith("formulaire/script.js") for n in noms))
        self.assertTrue(any(n.endswith("LICENSE") for n in noms))
        self.assertTrue(any(n.endswith("TIERS.md") for n in noms))

    def test_le_verificateur_de_signature_part_dans_le_paquet(self):
        # C5-T1 : sans ces deux modules, le PC du cabinet ne pourrait pas vérifier
        # la première mise à jour signée.
        noms = self._noms_dans_le_paquet()
        for module in ("serveur/signature_ed25519.py", "serveur/paquet_signe.py"):
            self.assertTrue(any(n.endswith("/" + module) for n in noms),
                            module + " manque dans le paquet : " + ", ".join(noms))

    def test_le_client_de_mise_a_jour_part_dans_le_paquet(self):
        # C5-T2a : sans serveur/maj.py, aucune mise à jour ne s'applique au cabinet.
        noms = self._noms_dans_le_paquet()
        self.assertTrue(any(n.endswith("/serveur/maj.py") for n in noms),
                        "serveur/maj.py manque dans le paquet : " + ", ".join(noms))

    def test_la_bibliotheque_de_reemission_part_dans_le_paquet(self):
        # C3-T2b : sans serveur/certificat.py, le serveur démarre mais ne renouvelle
        # plus son certificat (etape=module) : le cabinet retrouverait la séance de
        # réémission tous les 27 mois.
        noms = self._noms_dans_le_paquet()
        self.assertTrue(any(n.endswith("/serveur/certificat.py") for n in noms),
                        "serveur/certificat.py manque dans le paquet : " + ", ".join(noms))

    def test_le_module_d_installation_part_dans_le_paquet(self):
        # C3-T3b : installer-demarrage.ps1 le lance avant tout et refuse d'installer
        # sans lui ; il ne vit pas dans le dépôt de l'atelier seul.
        noms = self._noms_dans_le_paquet()
        self.assertTrue(any(n.endswith("/serveur/installation.py") for n in noms),
                        "serveur/installation.py manque dans le paquet : " + ", ".join(noms))

    def test_le_generateur_d_autorite_part_dans_le_paquet(self):
        # C3-T3d1 : le poste nu (C3-T3d2) le fait lancer par installation.py, et la mise à jour
        # l'exige parmi ses pièces indispensables.
        noms = self._noms_dans_le_paquet()
        self.assertTrue(any(n.endswith("/serveur/generer_autorite.py") for n in noms),
                        "serveur/generer_autorite.py manque dans le paquet : " + ", ".join(noms))

    def test_le_script_ne_signe_pas_et_n_exige_aucune_cle(self):
        # D11 : la CI fabrique l'archive sans détenir la clé de publication, et
        # l'archive reste seule : manifeste et signature viennent après.
        restes = sorted(p.name for p in Path(self.dossier).glob("BilanPosturo-*"))
        self.assertEqual(len(restes), 1, restes)
        self.assertTrue(restes[0].endswith(".zip"), restes)
        self.assertFalse(
            any(n.endswith("cles_publication.json") for n in self._noms_dans_le_paquet()),
            "aucune clé publique n'est versionnée tant que le geste de l'éditeur n'est pas fait")


@unittest.skipUnless(OUTILS_DISPONIBLES, "sh/zip/unzip requis pour fabriquer le paquet")
class ClientDuPaquet(unittest.TestCase):
    """Le client est un argument obligatoire, et son schéma est celui du paquet (C1-T4a)."""

    def setUp(self):
        self.dossier = _copier_le_depot()
        self.addCleanup(shutil.rmtree, self.dossier, ignore_errors=True)

    def _lancer(self, *arguments):
        return subprocess.run(
            ["sh", "outils/faire-paquet.sh"] + list(arguments),
            cwd=self.dossier, capture_output=True, text=True,
        )

    def _aucune_archive(self):
        self.assertEqual(list(Path(self.dossier).glob("BilanPosturo-*")), [],
                         "un refus ne doit laisser ni archive ni dossier de paquet")

    def test_sans_argument_refuse_et_liste_les_clients(self):
        # Aujourd'hui (avant C1-T4a) le script réussit sans argument.
        resultat = self._lancer()
        self.assertNotEqual(resultat.returncode, 0, resultat.stdout)
        self.assertIn("cabinet-01", resultat.stderr,
                      "le refus doit lister les clients disponibles")
        self._aucune_archive()

    def test_nom_de_client_hors_motif_refuse(self):
        # Le client entre dans un chemin : ni remontée, ni séparateur, ni saut de ligne.
        for mauvais in ("../formulaire", "cabinet-01/..", "cabinet-1",
                        "ville-fictive", "cabinet-01\n../x"):
            with self.subTest(client=mauvais):
                resultat = self._lancer(mauvais)
                self.assertNotEqual(resultat.returncode, 0, resultat.stdout)
                self._aucune_archive()

    def test_piece_absente_de_l_archive_efface_l_archive(self):
        # Pièce obligatoire retirée de la source : `cp -R formulaire` ne la livre
        # pas, le script zippe puis constate l'absence dans l'archive. Il sort en
        # erreur ET efface l'archive : un paquet incomplet ne doit pas rester sur
        # le disque sous un nom de paquet valide.
        (Path(self.dossier) / "formulaire" / "version.json").unlink()
        resultat = self._lancer("cabinet-01")
        self.assertNotEqual(resultat.returncode, 0, resultat.stdout)
        self.assertIn("version.json", resultat.stderr)
        self._aucune_archive()

    def _piece_de_serveur_absente_efface_l_archive(self, nom):
        (Path(self.dossier) / "serveur" / nom).unlink()
        resultat = self._lancer("cabinet-01")
        self.assertNotEqual(resultat.returncode, 0, resultat.stdout)
        self.assertIn(nom, resultat.stderr)
        self._aucune_archive()

    def test_module_de_signature_absent_efface_l_archive(self):
        self._piece_de_serveur_absente_efface_l_archive("signature_ed25519.py")

    def test_module_de_paquet_signe_absent_efface_l_archive(self):
        self._piece_de_serveur_absente_efface_l_archive("paquet_signe.py")

    def test_client_de_mise_a_jour_absent_efface_l_archive(self):
        self._piece_de_serveur_absente_efface_l_archive("maj.py")

    def test_bibliotheque_de_reemission_absente_efface_l_archive(self):
        self._piece_de_serveur_absente_efface_l_archive("certificat.py")

    def test_module_d_installation_absent_efface_l_archive(self):
        self._piece_de_serveur_absente_efface_l_archive("installation.py")

    def test_generateur_d_autorite_absent_efface_l_archive(self):
        self._piece_de_serveur_absente_efface_l_archive("generer_autorite.py")

    def test_client_inexistant_refuse(self):
        resultat = self._lancer("cabinet-99")
        self.assertNotEqual(resultat.returncode, 0, resultat.stdout)
        self.assertIn("cabinet-99", resultat.stderr)
        self._aucune_archive()

    def test_le_schema_du_paquet_est_celui_du_client_et_aucune_entree_clients(self):
        # Dans cette copie, le schéma du client DIFFÈRE de son miroir de
        # formulaire/ : sans cela, un script qui oublierait de copier le schéma
        # du client livrerait celui de formulaire/ sans que rien ne rougisse.
        schema_client = Path(self.dossier) / "clients" / "cabinet-01" / "schema.json"
        octets_client = schema_client.read_bytes() + b"\n"
        schema_client.write_bytes(octets_client)
        miroir = (Path(self.dossier) / "formulaire" / "schema.json").read_bytes()
        self.assertNotEqual(octets_client, miroir, "le préalable du test n'est pas posé")

        resultat = self._lancer("cabinet-01")
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        archives = list(Path(self.dossier).glob("BilanPosturo-*.zip"))
        self.assertEqual(len(archives), 1, resultat.stdout)
        with zipfile.ZipFile(archives[0]) as archive:
            livres = [n for n in archive.namelist() if n.endswith("/formulaire/schema.json")]
            self.assertEqual(len(livres), 1, livres)
            self.assertEqual(archive.read(livres[0]), octets_client)
            self.assertEqual([n for n in archive.namelist() if "/clients/" in n], [],
                             "le dossier clients/ ne doit jamais voyager")

    def test_ni_blocs_ni_templates_dans_l_archive(self):
        # La bibliothèque est un outil d'atelier (C1-T5) : la copie du dépôt la
        # contient désormais, et l'archive, qui ne copie qu'une liste fermée, ne
        # doit en porter aucune entrée. Préalable : sans lui, le test serait vert
        # à vide sur une copie qui ne contiendrait pas les dossiers.
        for nom in ("blocs", "templates"):
            contenu = [p for p in (Path(self.dossier) / nom).rglob("*") if p.is_file()]
            self.assertTrue(contenu, "la copie du dépôt ne contient pas " + nom + "/ : test vert à vide")

        resultat = self._lancer("cabinet-01")
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        archives = list(Path(self.dossier).glob("BilanPosturo-*.zip"))
        self.assertEqual(len(archives), 1, resultat.stdout)
        with zipfile.ZipFile(archives[0]) as archive:
            noms = archive.namelist()
        self.assertGreater(len(noms), 0, "archive vide")
        for dossier in ("blocs", "templates"):
            self.assertEqual([n for n in noms if "/" + dossier + "/" in n], [],
                             "le dossier " + dossier + "/ ne doit jamais voyager")

    def test_un_logo_client_dans_l_atelier_est_refuse(self):
        # C2-T2 : formulaire/images/cabinet/ est l'emplacement d'un logo client,
        # donnée identifiante qui ne part jamais dans un paquet. `cp -R
        # formulaire` l'emporterait chez tous les clients suivants.
        logo = Path(self.dossier) / "formulaire" / "images" / "cabinet" / "x.png"
        logo.parent.mkdir(parents=True)
        logo.write_bytes(b"\x89PNG\r\n\x1a\n")

        resultat = self._lancer("cabinet-01")
        self.assertNotEqual(resultat.returncode, 0, resultat.stdout)
        self.assertIn("formulaire/images/cabinet", resultat.stderr)
        self.assertIn("jamais dans le paquet", resultat.stderr)
        self._aucune_archive()

    def _scripts_windows_du_paquet(self):
        zips = list(Path(self.dossier).glob("BilanPosturo-*.zip"))
        self.assertEqual(len(zips), 1)
        with zipfile.ZipFile(zips[0]) as archive:
            return {n.split("/")[-1]: archive.read(n) for n in archive.namelist()
                    if n.endswith((".bat", ".ps1"))}

    def test_les_scripts_windows_partent_en_crlf_quel_que_soit_l_arbre_de_travail(self):
        # Revue C3-T3b : un outil qui réécrit `demarrer-serveur.bat` sur le Mac le laisse en
        # LF malgré `.gitattributes`, et le paquet copiait l'arbre tel quel. Le test juge
        # l'ARCHIVE produite, depuis des sources en LF, en CRLF, et mêlées.
        noms = ("demarrer-serveur.bat", "installer-demarrage.ps1", "desinstaller-demarrage.ps1")
        # Ce que la source dit, fins de ligne mises à part, BOM compris : le paquet doit le
        # porter à l'octet près (une conversion qui mangerait un `#` passait jusque-là).
        references = {nom: (Path(self.dossier) / nom).read_bytes().replace(b"\r\n", b"\n")
                      for nom in noms}
        for forme in ("lf", "crlf", "melee"):
            for nom in noms:
                chemin = Path(self.dossier) / nom
                contenu = references[nom]
                if forme == "crlf":
                    contenu = contenu.replace(b"\n", b"\r\n")
                elif forme == "melee":
                    contenu = contenu.replace(b"\n", b"\r\n", 1)
                chemin.write_bytes(contenu)
            with self.subTest(forme=forme):
                resultat = self._lancer("cabinet-01")
                self.assertEqual(resultat.returncode, 0, resultat.stderr)
                scripts = self._scripts_windows_du_paquet()
                self.assertEqual(sorted(scripts), sorted(noms))
                for nom, octets in scripts.items():
                    with self.subTest(forme=forme, fichier=nom):
                        self.assertGreater(octets.count(b"\n"), 5)
                        self.assertEqual(octets.count(b"\n"), octets.count(b"\r\n"), nom)
                        self.assertEqual(octets.count(b"\r"), octets.count(b"\r\n"), nom)
                        self.assertEqual(octets.startswith(b"\xef\xbb\xbf"), nom.endswith(".ps1"))
                        self.assertEqual(octets.replace(b"\r\n", b"\n"), references[nom], nom)

    def test_une_source_vide_arrete_la_fabrication_et_ne_laisse_aucune_archive(self):
        # Contrôle de l'auditeur : une source illisible donnait un script vide avec le code 0.
        for nom in ("demarrer-serveur.bat", "installer-demarrage.ps1", "desinstaller-demarrage.ps1"):
            with self.subTest(nom):
                (Path(self.dossier) / nom).write_bytes(b"")
                resultat = self._lancer("cabinet-01")
                self.assertNotEqual(resultat.returncode, 0, resultat.stdout)
                self.assertIn("conversion en CRLF", resultat.stderr)
                self.assertIn(nom, resultat.stderr)
                self._aucune_archive()
                shutil.copy(RACINE / nom, Path(self.dossier) / nom)
        self.assertEqual(self._lancer("cabinet-01").returncode, 0)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root lit tout")
    @unittest.skipIf(os.name == "nt", "chmod POSIX")
    def test_une_source_illisible_arrete_la_fabrication(self):
        source = Path(self.dossier) / "installer-demarrage.ps1"
        os.chmod(source, 0)
        self.addCleanup(os.chmod, source, 0o644)
        resultat = self._lancer("cabinet-01")
        self.assertNotEqual(resultat.returncode, 0, resultat.stdout)
        self.assertIn("conversion en CRLF", resultat.stderr)
        self._aucune_archive()

    def test_un_script_windows_absent_de_l_archive_efface_l_archive(self):
        # La liste `obligatoire` juge l'archive, non la copie qui l'a fabriquée : un `zip` qui
        # omettrait un script (ici un faux `zip` placé en tête du PATH) ne doit rien livrer.
        reel = shutil.which("zip")
        atelier = tempfile.mkdtemp(prefix="bilan-fauxzip-")
        self.addCleanup(shutil.rmtree, atelier, ignore_errors=True)
        faux = Path(atelier) / "zip"
        faux.write_text('#!/bin/sh\nexec "%s" "$@" -x "*.bat"\n' % reel)
        os.chmod(faux, 0o755)
        env = dict(os.environ, PATH=atelier + os.pathsep + os.environ["PATH"])
        resultat = subprocess.run(["sh", "outils/faire-paquet.sh", "cabinet-01"],
                                  cwd=self.dossier, capture_output=True, text=True, env=env)
        self.assertNotEqual(resultat.returncode, 0, resultat.stdout)
        self.assertIn("demarrer-serveur.bat", resultat.stderr)
        self._aucune_archive()

    def test_une_source_absente_arrete_la_fabrication(self):
        (Path(self.dossier) / "desinstaller-demarrage.ps1").unlink()
        resultat = self._lancer("cabinet-01")
        self.assertNotEqual(resultat.returncode, 0, resultat.stdout)
        self._aucune_archive()

    def test_sans_logo_client_le_paquet_se_fabrique(self):
        # Témoin du test précédent : le refus ne tient qu'au dossier.
        self.assertFalse(
            (Path(self.dossier) / "formulaire" / "images" / "cabinet").exists())
        resultat = self._lancer("cabinet-01")
        self.assertEqual(resultat.returncode, 0, resultat.stderr)


OUTILS_DU_POSTE_NU = OUTILS_DISPONIBLES and shutil.which("python3") is not None
PYTHON_FICTIF = b"faux python embarque"
ROUE_FICTIVE = b"fausse roue, pour la forme"
LOGO_FICTIF = b"\x89PNG\r\n\x1a\nfictif"


def _sha(octets):
    return hashlib.sha256(octets).hexdigest()


@unittest.skipUnless(OUTILS_DU_POSTE_NU, "sh/zip/unzip et python3 requis pour fabriquer le paquet")
class PaquetPosteNu(unittest.TestCase):
    """C3-T3d d3 : `sh outils/faire-paquet.sh <client> --poste-nu --atelier <travail>`.

    Hors réseau et hors de gros fichiers : dans la COPIE du dépôt, `epingles.json` désigne de
    faux fichiers, dont le cache (`BILAN_CACHE_FOURNITURES`) porte déjà les octets, aux
    empreintes exactes. `rapatrier` les trouve « déjà vérifiés » et ne télécharge rien ; tout le
    reste (assemblage, archives, contrôles) est le vrai."""

    def setUp(self):
        self.dossier = _copier_le_depot()
        self.addCleanup(shutil.rmtree, self.dossier, ignore_errors=True)
        # Atelier et cache vivent HORS de la copie du dépôt, comme l'exige le script.
        self.exterieur = os.path.realpath(tempfile.mkdtemp(prefix="bilan-poste-nu-"))
        self.addCleanup(shutil.rmtree, self.exterieur, ignore_errors=True)
        self.atelier = os.path.join(self.exterieur, "travail")
        self.cache = os.path.join(self.exterieur, "cache")
        os.makedirs(os.path.join(self.atelier, "images", "cabinet"))
        self.identite = {cle: "valeur-fictive-de-" + cle for cle in self._cles()}
        self.identite.update(praticien="Praticienne Fictive-Essai", courriel="contact-cabinet-test",
                             logo="images/cabinet/logo-fictif.png")
        self.octets_identite = json.dumps(self.identite, ensure_ascii=False, indent=2).encode("utf-8")
        with open(os.path.join(self.atelier, "identite-cabinet.json"), "wb") as f:
            f.write(self.octets_identite)
        with open(os.path.join(self.atelier, "images", "cabinet", "logo-fictif.png"), "wb") as f:
            f.write(LOGO_FICTIF)
        # Le schéma composé dans l'atelier, exigé depuis C9-T4 : celui du client demandé.
        shutil.copy(os.path.join(self.dossier, "clients", "cabinet-01", "schema.json"),
                    os.path.join(self.atelier, "schema.json"))
        self.epingles = self._poser_de_fausses_epingles()

    def _cles(self):
        return maj.serveur.CLES_CABINET

    def _poser_de_fausses_epingles(self):
        chemin = Path(self.dossier) / "outils" / "installateur" / "epingles.json"
        epingles = json.loads(chemin.read_text(encoding="utf-8"))
        epingles["python"]["sha256"] = _sha(PYTHON_FICTIF)
        # Aucune adresse réelle : un fichier du cache qui ne conviendrait plus ne serait PAS
        # retéléchargé depuis python.org ou PyPI par un test (`.invalid` : réservé, jamais résolu).
        epingles["python"]["url"] = "https://exemple.invalid/" + epingles["python"]["fichier"]
        os.makedirs(os.path.join(self.cache, "roues"))
        with open(os.path.join(self.cache, epingles["python"]["fichier"]), "wb") as f:
            f.write(PYTHON_FICTIF)
        for rang, roue in enumerate(epingles["roues"]):
            octets = ROUE_FICTIVE + bytes([rang])
            roue["sha256"] = _sha(octets)
            roue["url"] = "https://exemple.invalid/" + roue["fichier"]
            with open(os.path.join(self.cache, "roues", roue["fichier"]), "wb") as f:
                f.write(octets)
        # Une ancienne roue que le cache a gardée : elle ne doit jamais partir au cabinet.
        with open(os.path.join(self.cache, "roues", "cffi-0.1-cp314-cp314-win_amd64.whl"), "wb") as f:
            f.write(b"ancienne roue")
        chemin.write_text(json.dumps(epingles, indent=2), encoding="utf-8")
        return epingles

    def lancer(self, *arguments, cache=None, delai=180):
        env = dict(os.environ, BILAN_CACHE_FOURNITURES=cache or self.cache)
        return subprocess.run(["sh", "outils/faire-paquet.sh"] + list(arguments),
                              cwd=self.dossier, capture_output=True, text=True, env=env,
                              timeout=delai)

    def lancer_poste_nu(self, atelier=None, **options):
        return self.lancer("cabinet-01", "--poste-nu", "--atelier", atelier or self.atelier,
                           **options)

    def archives(self):
        standard = sorted(p for p in Path(self.dossier).glob("BilanPosturo-2*.zip"))
        poste_nu = sorted(Path(self.dossier).glob("BilanPosturo-poste-nu-*.zip"))
        return standard, poste_nu

    def exiger_la_paire(self, resultat):
        self.assertEqual(resultat.returncode, 0, resultat.stderr + resultat.stdout)
        standard, poste_nu = self.archives()
        self.assertEqual((len(standard), len(poste_nu)), (1, 1), resultat.stdout)
        return standard[0], poste_nu[0]

    def exiger_aucune_archive(self, resultat, code):
        self.assertEqual(resultat.returncode, code, resultat.stderr + resultat.stdout)
        self.assertEqual(list(Path(self.dossier).glob("BilanPosturo-*")), [],
                         "un refus ne doit laisser ni archive ni dossier de paquet")

    def noms(self, archive):
        with zipfile.ZipFile(archive) as z:
            return z.namelist()

    # --- 8.d3.4 -------------------------------------------------------------------------------

    def test_la_paire_est_fabriquee_et_le_poste_nu_porte_toutes_ses_fournitures(self):
        standard, poste_nu = self.exiger_la_paire(
            self.lancer_poste_nu())
        racine = poste_nu.stem + "/"
        noms = self.noms(poste_nu)
        attendus = ["preparer-poste.ps1", "installer-poste.ps1", "Installer.cmd",
                    "desinstaller-poste.ps1", "Desinstaller.cmd", "fournitures/epingles.json",
                    "fournitures/" + self.epingles["python"]["fichier"],
                    "fournitures/identite-cabinet.json", "fournitures/cabinet/logo-fictif.png"]
        attendus += ["fournitures/roues/" + r["fichier"] for r in self.epingles["roues"]]
        for nom in attendus:
            with self.subTest(nom):
                self.assertIn(racine + nom, noms)
        # Et RIEN d'autre sous fournitures/ : ni l'ancienne roue du cache, ni un temporaire.
        livres = sorted(n for n in noms if n.startswith(racine + "fournitures/") and not n.endswith("/"))
        self.assertEqual(livres, sorted(racine + n for n in attendus if n.startswith("fournitures/")))
        # Le paquet standard est complet, et seul.
        self.assertTrue(standard.name.startswith("BilanPosturo-2"))
        self.assertIn(standard.stem + "/serveur/installation.py", self.noms(standard))

    def test_le_nom_du_paquet_poste_nu_porte_son_client_et_deux_clients_ne_s_ecrasent_pas(self):
        # Audit C3-T3d3 : le paquet porte une identité nominative ; deux cabinets fabriqués le même
        # jour ne doivent pas pouvoir se remplacer, et le paquet se rattache à son client sans être
        # ouvert. Le client est l'identifiant technique `cabinet-NN`, jamais un nom de personne.
        _, premier = self.exiger_la_paire(self.lancer_poste_nu())
        self.assertRegex(premier.name, r"^BilanPosturo-poste-nu-cabinet-01-\d{4}-\d{2}-\d{2}\.zip$")
        self.assertEqual(self.noms(premier)[0].split("/")[0], premier.stem)
        shutil.copytree(os.path.join(self.dossier, "clients", "cabinet-01"),
                        os.path.join(self.dossier, "clients", "cabinet-02"))
        second_atelier = os.path.join(self.exterieur, "travail-02")
        shutil.copytree(self.atelier, second_atelier)
        autre = dict(self.identite, praticien="Autre Praticienne Fictive")
        with open(os.path.join(second_atelier, "identite-cabinet.json"), "w", encoding="utf-8") as f:
            json.dump(autre, f, ensure_ascii=False)
        resultat = self.lancer("cabinet-02", "--poste-nu", "--atelier", second_atelier)
        self.assertEqual(resultat.returncode, 0, resultat.stderr + resultat.stdout)
        _, nus = self.archives()
        self.assertEqual(sorted(p.name.split("-")[3] + "-" + p.name.split("-")[4] for p in nus),
                         ["cabinet-01", "cabinet-02"])
        # Chacun garde SON identité : le premier n'a pas été remplacé par celle de l'autre.
        for archive, praticien in ((nus[0], self.identite["praticien"]), (nus[1], "Autre Praticienne Fictive")):
            with zipfile.ZipFile(archive) as z:
                lu = json.loads(z.read(archive.stem + "/fournitures/identite-cabinet.json"))
            self.assertEqual(lu["praticien"], praticien, archive.name)

    def test_le_paquet_standard_ne_porte_ni_fournitures_ni_preparer_poste(self):
        # C3-T3e : ni le double-clic ni ce qu'il enchaîne, à l'aller (e1) comme au retour (e2).
        standard, _ = self.exiger_la_paire(self.lancer_poste_nu())
        noms = self.noms(standard)
        self.assertEqual([n for n in noms if "fournitures" in n], [])
        self.assertEqual([n for n in noms if n.endswith(
            ("preparer-poste.ps1", "installer-poste.ps1", "Installer.cmd",
             "desinstaller-poste.ps1", "Desinstaller.cmd"))], [])
        # Même sans l'option : le contrôle est de l'archive, pas de l'option.
        for archive in Path(self.dossier).glob("BilanPosturo-*.zip"):
            archive.unlink()
        resultat = self.lancer("cabinet-01")
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        standard_seul, poste_nu = self.archives()
        self.assertEqual(poste_nu, [])
        self.assertEqual([n for n in self.noms(standard_seul[0]) if "fournitures" in n], [])

    def test_le_paquet_standard_est_le_meme_avec_ou_sans_l_option(self):
        # « L'archive standard ne change pas » : les mêmes membres, les mêmes octets.
        def contenu(archive):
            with zipfile.ZipFile(archive) as z:
                return {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
        resultat = self.lancer("cabinet-01")
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        seul = contenu(self.archives()[0][0])
        for archive in Path(self.dossier).glob("BilanPosturo-*.zip"):
            archive.unlink()
        standard, _ = self.exiger_la_paire(self.lancer_poste_nu())
        self.assertEqual(contenu(standard), seul)

    def test_les_scripts_du_poste_nu_partent_en_crlf_avec_leur_bom(self):
        _, poste_nu = self.exiger_la_paire(self.lancer_poste_nu())
        # Le .cmd n'a pas de BOM : cmd.exe lirait une commande inconnue.
        for nom, bom in (("preparer-poste.ps1", True), ("installer-poste.ps1", True),
                         ("Installer.cmd", False), ("desinstaller-poste.ps1", True),
                         ("Desinstaller.cmd", False)):
            with self.subTest(nom):
                with zipfile.ZipFile(poste_nu) as z:
                    octets = z.read(poste_nu.stem + "/" + nom)
                source = (RACINE / nom).read_bytes().replace(b"\r\n", b"\n")
                self.assertEqual(octets.startswith(b"\xef\xbb\xbf"), bom)
                self.assertEqual(octets.count(b"\n"), octets.count(b"\r\n"))
                self.assertEqual(octets.replace(b"\r\n", b"\n"), source)

    def test_l_identite_et_le_logo_sont_ceux_de_l_atelier_a_l_octet(self):
        _, poste_nu = self.exiger_la_paire(self.lancer_poste_nu())
        with zipfile.ZipFile(poste_nu) as z:
            self.assertEqual(z.read(poste_nu.stem + "/fournitures/identite-cabinet.json"),
                             self.octets_identite)
            self.assertEqual(z.read(poste_nu.stem + "/fournitures/cabinet/logo-fictif.png"),
                             LOGO_FICTIF)

    def test_les_fournitures_livrees_ont_les_empreintes_epinglees(self):
        _, poste_nu = self.exiger_la_paire(self.lancer_poste_nu())
        with zipfile.ZipFile(poste_nu) as z:
            racine = poste_nu.stem + "/fournitures/"
            self.assertEqual(_sha(z.read(racine + self.epingles["python"]["fichier"])),
                             self.epingles["python"]["sha256"])
            for roue in self.epingles["roues"]:
                self.assertEqual(_sha(z.read(racine + "roues/" + roue["fichier"])), roue["sha256"])

    def test_sans_logo_dans_l_identite_aucun_dossier_cabinet_ne_part(self):
        self.identite["logo"] = ""
        with open(os.path.join(self.atelier, "identite-cabinet.json"), "w", encoding="utf-8") as f:
            json.dump(self.identite, f)
        _, poste_nu = self.exiger_la_paire(self.lancer_poste_nu())
        self.assertEqual([n for n in self.noms(poste_nu) if "/fournitures/cabinet/" in n], [])

    def test_aucun_fichier_d_identite_ne_reste_dans_la_copie_du_depot(self):
        self.exiger_la_paire(self.lancer_poste_nu())
        restes = [str(p.relative_to(self.dossier)) for p in Path(self.dossier).rglob("*")
                  if p.name == "identite-cabinet.json" or p.name == "logo-fictif.png"
                  or p.name.startswith("bilan-poste-nu")]
        self.assertEqual(restes, [])

    # --- 8.d3.5 -------------------------------------------------------------------------------

    def test_le_poste_nu_n_est_pas_une_mise_a_jour(self):
        # D-d3 : `maj.py` refuserait le paquet poste nu EN ENTIER (CHEMIN_PROTEGE), et c'est
        # `fournitures/` et `preparer-poste.ps1` qui en sont la cause : sans eux, le même paquet
        # est une mise à jour acceptable (le témoin).
        standard, poste_nu = self.exiger_la_paire(self.lancer_poste_nu())
        relatifs = sorted(n[len(poste_nu.stem) + 1:] for n in self.noms(poste_nu)
                          if not n.endswith("/"))
        racine = tempfile.mkdtemp(prefix="bilan-maj-")
        self.addCleanup(shutil.rmtree, racine, ignore_errors=True)
        with self.assertRaises(maj.Refus) as ctx:
            maj.controler_destinations(racine, relatifs, os.path.join(racine, "bilans"))
        self.assertEqual(ctx.exception.code, "CHEMIN_PROTEGE")
        propres = ("preparer-poste.ps1", "installer-poste.ps1", "Installer.cmd",
                   "desinstaller-poste.ps1", "Desinstaller.cmd")
        sans = [r for r in relatifs if not r.startswith("fournitures/") and r not in propres]
        self.assertTrue(sans)
        maj.controler_destinations(racine, sans, os.path.join(racine, "bilans"))
        # Chacune des deux causes suffit à elle seule.
        for cause in propres + ("fournitures/epingles.json",):
            with self.subTest(cause):
                with self.assertRaises(maj.Refus) as ctx:
                    maj.controler_destinations(racine, sans + [cause],
                                               os.path.join(racine, "bilans"))
                self.assertEqual(ctx.exception.code, "CHEMIN_PROTEGE")

    # --- les refus ne laissent RIEN -----------------------------------------------------------

    def test_un_atelier_dans_le_depot_est_refuse_sans_rien_fabriquer(self):
        dedans = Path(self.dossier) / "travail-dans-le-depot"
        shutil.copytree(self.atelier, dedans)
        resultat = self.lancer_poste_nu(atelier=str(dedans))
        self.exiger_aucune_archive(resultat, 2)
        self.assertIn("dépôt", resultat.stderr + resultat.stdout)

    def test_un_atelier_relatif_se_lit_depuis_le_dossier_d_appel(self):
        # Le script change de dossier : un chemin relatif se résout d'abord, depuis l'appelant.
        autre = os.path.join(self.exterieur, "appel")
        os.makedirs(autre)
        os.symlink(self.atelier, os.path.join(autre, "atelier-lie"))
        env = dict(os.environ, BILAN_CACHE_FOURNITURES=self.cache)
        resultat = subprocess.run(
            ["sh", os.path.join(self.dossier, "outils", "faire-paquet.sh"), "cabinet-01",
             "--poste-nu", "--atelier", "atelier-lie"],
            cwd=autre, capture_output=True, text=True, env=env, timeout=180)
        self.assertEqual(resultat.returncode, 0, resultat.stderr + resultat.stdout)

    def test_un_atelier_inexistant_est_une_erreur_d_usage(self):
        self.exiger_aucune_archive(self.lancer_poste_nu(atelier=os.path.join(self.exterieur, "non")), 2)

    def test_une_identite_refusee_ne_fabrique_aucune_archive(self):
        faute = dict(self.identite, cle_en_trop="SECRET-DE-LA-CLE-EN-TROP")
        with open(os.path.join(self.atelier, "identite-cabinet.json"), "w", encoding="utf-8") as f:
            json.dump(faute, f)
        resultat = self.lancer_poste_nu()
        self.exiger_aucune_archive(resultat, 1)
        self.assertIn("clé(s) en trop", resultat.stderr + resultat.stdout)
        self.assertNotIn("SECRET-DE-LA-CLE-EN-TROP", resultat.stderr + resultat.stdout)

    def test_un_logo_absent_de_l_atelier_ne_fabrique_aucune_archive(self):
        os.remove(os.path.join(self.atelier, "images", "cabinet", "logo-fictif.png"))
        self.exiger_aucune_archive(self.lancer_poste_nu(), 1)

    def test_les_deux_options_vont_ensemble(self):
        for arguments in (("cabinet-01", "--poste-nu"), ("cabinet-01", "--atelier", self.atelier),
                          ("cabinet-01", "--atelier"), ("cabinet-01", "--inconnue"),
                          ("cabinet-01", "--poste-nu", "--atelier", self.atelier, "en-trop")):
            with self.subTest(arguments=arguments[1:]):
                resultat = self.lancer(*arguments)
                self.exiger_aucune_archive(resultat, 2)
                self.assertIn("cabinet-01", resultat.stderr)

    def test_une_fourniture_alteree_dans_le_cache_n_est_jamais_livree(self):
        # L'empreinte est recalculée : une roue altérée est écartée, puis `rapatrier` tente de la
        # retélécharger (adresse invalide : l'échec est immédiat) — jamais elle n'est livrée.
        roue = self.epingles["roues"][0]["fichier"]
        with open(os.path.join(self.cache, "roues", roue), "ab") as f:
            f.write(b"!")
        resultat = self.lancer_poste_nu(delai=120)
        self.exiger_aucune_archive(resultat, 1)

    def test_un_cache_dans_le_depot_est_refuse(self):
        dedans = Path(self.dossier) / "cache-dans-le-depot"
        shutil.copytree(self.cache, dedans)
        self.exiger_aucune_archive(self.lancer_poste_nu(cache=str(dedans)), 2)

    def test_une_piece_obligatoire_absente_efface_les_deux_archives(self):
        (Path(self.dossier) / "serveur" / "generer_autorite.py").unlink()
        resultat = self.lancer_poste_nu()
        self.exiger_aucune_archive(resultat, 1)
        self.assertIn("generer_autorite.py", resultat.stderr)

    def test_un_preparer_poste_absent_arrete_la_fabrication(self):
        (Path(self.dossier) / "preparer-poste.ps1").unlink()
        self.exiger_aucune_archive(self.lancer_poste_nu(), 1)

    def test_un_preparer_poste_vide_arrete_la_fabrication(self):
        (Path(self.dossier) / "preparer-poste.ps1").write_bytes(b"")
        resultat = self.lancer_poste_nu()
        self.exiger_aucune_archive(resultat, 1)
        self.assertIn("conversion en CRLF", resultat.stderr)

    def test_un_script_du_double_clic_absent_ou_vide_arrete_la_fabrication(self):
        for nom in ("installer-poste.ps1", "Installer.cmd", "desinstaller-poste.ps1",
                    "Desinstaller.cmd"):
            chemin = Path(self.dossier) / nom
            octets = chemin.read_bytes()
            for cas, contenu in (("absent", None), ("vide", b"")):
                with self.subTest(nom=nom, cas=cas):
                    chemin.unlink() if contenu is None else chemin.write_bytes(contenu)
                    self.exiger_aucune_archive(self.lancer_poste_nu(), 1)
                    chemin.write_bytes(octets)

    def test_le_dossier_d_assemblage_ne_reste_pas(self):
        # Le temporaire (identité, fournitures) vit hors du dépôt et s'efface, succès comme refus.
        tmp = tempfile.mkdtemp(prefix="bilan-tmpdir-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        env = dict(os.environ, BILAN_CACHE_FOURNITURES=self.cache, TMPDIR=tmp)
        for arguments in (("cabinet-01", "--poste-nu", "--atelier", self.atelier),
                          ("cabinet-01", "--poste-nu", "--atelier", os.path.join(tmp, "non"))):
            subprocess.run(["sh", "outils/faire-paquet.sh"] + list(arguments), cwd=self.dossier,
                           capture_output=True, text=True, env=env, timeout=180)
            self.assertEqual(os.listdir(tmp), [])


if __name__ == "__main__":
    sys.exit(unittest.main())
