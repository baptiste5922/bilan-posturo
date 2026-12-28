"""Les gardes de la recette du parc (C7-T4) : ce qui se vérifie sans Windows neuf.

La recette elle-même (`tests/recette/derouler.py`) ne tourne que sur un lanceur jetable.
Ce qui est gardé ici : ses mises en échec restent effectives, chaque constat est évalué,
son verdict mord, rien de secret ne s'imprime ni ne part dans l'artefact, elle refuse tout
poste réel, et son travail d'intégration continue ne devient pas décoratif.

Aucun `assert` nu : la suite se joue aussi sous `python -O`.

    python3 -m unittest tests.test_recette_parc
"""

import ast
import collections
import datetime
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
import urllib.request
import zipfile
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
DOSSIER_RECETTE = RACINE / "tests" / "recette"
sys.path.insert(0, str(DOSSIER_RECETTE))
sys.path.insert(0, str(RACINE / "serveur"))

import derouler  # noqa: E402
import fabriquer  # noqa: E402
import maj  # noqa: E402
import paquet_signe  # noqa: E402

CI = RACINE / ".github" / "workflows" / "tests.yml"
OUTILS_DE_PAQUET = all(shutil.which(n) for n in ("sh", "zip", "unzip", "python3", "git"))
CRYPTOGRAPHY = importlib.util.find_spec("cryptography") is not None
# Une clé privée réelle : l'en-tête PEM suivi de sa première ligne, et non une simple mention.
CLE_PRIVEE = re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----\s*[A-Za-z0-9+/]{40}")


def octets_d_un_zip(entrees):
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as archive:
        for nom, contenu in entrees.items():
            archive.writestr(nom, contenu)
    return tampon.getvalue()


class Mutations(unittest.TestCase):

    def test_chaque_ancre_est_presente_une_fois_dans_le_code_actuel(self):
        self.assertTrue(fabriquer.MUTATIONS)
        for nom, mutation in fabriquer.MUTATIONS.items():
            with self.subTest(nom):
                octets = (RACINE / mutation.fichier).read_bytes()
                mute = fabriquer.muter(octets, mutation)
                self.assertNotEqual(mute, octets)
                self.assertIn(mutation.remplacement, mute)

    def test_une_ancre_absente_ou_double_arrete_la_fabrication(self):
        mutation = fabriquer.Mutation("I1", "essai", b"ancre", b"autre")
        for octets in (b"rien ici", b"ancre et ancre"):
            with self.subTest(octets):
                self.assertRaises(fabriquer.Echec, fabriquer.muter, octets, mutation)

    def test_chaque_mutation_vise_un_constat_du_parcours(self):
        for nom, mutation in fabriquer.MUTATIONS.items():
            with self.subTest(nom):
                self.assertIn(mutation.constat, derouler.CONSTATS)

    def test_chaque_constat_est_evalue_une_fois_par_le_parcours(self):
        arbre = ast.parse((DOSSIER_RECETTE / "derouler.py").read_text(encoding="utf-8"))
        evalues = collections.Counter()
        for noeud in ast.walk(arbre):
            if isinstance(noeud, ast.Call) and isinstance(noeud.func, ast.Attribute) \
                    and noeud.func.attr == "constater":
                premier = noeud.args[0]
                self.assertIsInstance(premier, ast.Constant, ast.dump(noeud))
                evalues[premier.value] += 1
        self.assertEqual(evalues, collections.Counter(list(derouler.CONSTATS)))


class Verdict(unittest.TestCase):
    """8.3 : le harnais lui-même mord."""

    def test_sans_mutation_seul_un_parcours_complet_et_vert_reussit(self):
        self.assertEqual(derouler.verdict(None, None, None, True), 0)
        self.assertEqual(derouler.verdict(None, None, None, False), 1)
        self.assertEqual(derouler.verdict(None, "I1", None, False), 1)
        self.assertEqual(derouler.verdict(None, None, RuntimeError(), True), 1)

    def test_avec_mutation_seul_le_constat_attendu_reussit(self):
        for nom, mutation in fabriquer.MUTATIONS.items():
            autre = next(c for c in derouler.CONSTATS if c != mutation.constat)
            with self.subTest(nom):
                self.assertEqual(derouler.verdict(nom, mutation.constat, None, False), 0)
                self.assertEqual(derouler.verdict(nom, None, None, True), 1)
                self.assertEqual(derouler.verdict(nom, autre, None, False), 1)
                self.assertEqual(
                    derouler.verdict(nom, mutation.constat, RuntimeError(), False), 1)
                self.assertEqual(derouler.verdict(nom, None, RuntimeError(), False), 1)

    def test_un_constat_faux_arrete_et_un_presque_vrai_n_est_pas_vrai(self):
        for presque in (False, None, 1, "oui", ["x"]):
            with self.subTest(presque=presque):
                parcours = derouler.Parcours(derouler.Sortie(io.StringIO()))
                self.assertRaises(derouler.ConstatFaux, parcours.constater,
                                  "I1", presque, "a", "o")

    def test_un_constat_n_est_evalue_qu_une_fois_et_le_parcours_dit_s_il_est_complet(self):
        ecran = io.StringIO()
        parcours = derouler.Parcours(derouler.Sortie(ecran))
        parcours.constater("I1", True, "a", "o")
        self.assertRaises(RuntimeError, parcours.constater, "I1", True, "a", "o")
        self.assertRaises(RuntimeError, parcours.constater, "XX", True, "a", "o")
        self.assertFalse(parcours.complet())
        for identifiant in derouler.CONSTATS:
            if identifiant != "I1":
                parcours.constater(identifiant, True, "a", "o")
        self.assertTrue(parcours.complet())
        self.assertEqual(len(re.findall(r"^OK ", ecran.getvalue(), re.MULTILINE)),
                         len(derouler.CONSTATS))


class Expurgation(unittest.TestCase):
    MOT_DE_PASSE = "Un-mot-De_passe-tire-au-sort"

    def test_le_mot_de_passe_les_en_tetes_et_l_identite_sont_retires(self):
        texte = ("saisie %s\nAuthorization: Basic Y2FiaW5ldDpzZWNyZXQ=\n"
                 "authorization=abc\nenvoye Basic Y2FiaW5ldDpzZWNyZXQ= fin\n"
                 "pbkdf2_sha256$600000$00ff$aa11\nRecette fictive (nom) et Recette fictive\n"
                 % self.MOT_DE_PASSE)
        propre = derouler.expurger(
            texte, [self.MOT_DE_PASSE, "Recette fictive", "Recette fictive (nom)"])
        for interdit in (self.MOT_DE_PASSE, "Y2FiaW5ldDpzZWNyZXQ", "Authorization",
                         "authorization", "pbkdf2_", "00ff", "Recette", "(nom)"):
            with self.subTest(interdit):
                self.assertNotIn(interdit, propre)

    def test_les_adresses_ip_et_mac_sont_retirees(self):
        for adresse in ("10.1.0.4", "192.168.1.254", "127.0.0.1", "fe80::1c2d:3e4f%12",
                        "2001:db8:0:0:0:0:2:1", "::1", "00-15-5D-AB-CD-EF",
                        "00:15:5d:ab:cd:ef"):
            with self.subTest(adresse):
                url = "[%s]" % adresse if ":" in adresse else adresse
                propre = derouler.expurger("Adresse : %s (fin) https://%s:8000." % (adresse, url))
                self.assertNotIn(adresse, propre)

    def test_ce_qui_n_est_pas_une_adresse_reste(self):
        for texte in ("version 1.1.0", "Windows 10.0.26100", "12:34:56",
                      "[System.IO.File]::AppendAllText", "Etape 3 : adresse", "a::b::c::d"):
            with self.subTest(texte):
                self.assertEqual(derouler.expurger(texte), texte)

    def test_la_sortie_retire_puis_verifie_ce_qui_part(self):
        ecran = io.StringIO()
        sortie = derouler.Sortie(ecran)
        sortie.secrets = [self.MOT_DE_PASSE]
        sortie.dire("le mot : " + self.MOT_DE_PASSE)
        self.assertNotIn(self.MOT_DE_PASSE, ecran.getvalue())
        with unittest.mock.patch.object(derouler, "expurger", lambda texte, valeurs=(): texte):
            self.assertRaises(derouler.FuiteDeSecret, sortie.dire, self.MOT_DE_PASSE)
        self.assertNotIn(self.MOT_DE_PASSE, ecran.getvalue())


class Diagnostic(unittest.TestCase):
    """Ce qu'un échec imprime : le dépôt est public, journal.log et config.json n'y vont pas."""

    def test_ni_journal_ni_configuration_meme_repetes_par_une_commande_du_produit(self):
        dossier = tempfile.mkdtemp(prefix="bilan-recette-diagnostic-")
        self.addCleanup(shutil.rmtree, dossier, True)
        for nom, contenu in (("journal.log", "LU_AU_JOURNAL"), ("config.json", "LU_EN_CONFIG"),
                             ("installation.log", "2026-12-30T10:00:00 ETAPE n=3"),
                             ("technique.log", "2026-12-30T10:00:01 DEMARRAGE code=0")):
            with open(os.path.join(dossier, nom), "w", encoding="utf-8") as f:
                f.write(contenu + "\n")
        console = ("2026-12-30T10:00:02 MAJ_REPORTEE code=HORS_PLAGE detail='REPETE_DU_JOURNAL'\r\n"
                   "HORS_PLAGE : hors de la plage\r\n"
                   "  2026-12-30T10:00:03 DEPOT REPETE_DU_JOURNAL.pdf\n")
        flux = io.StringIO()
        recette = derouler.Recette.__new__(derouler.Recette)
        recette.dossier, recette.sortie = dossier, derouler.Sortie(flux)
        recette.python_embarque = None
        recette.sortie_verification = recette.sortie_installateur = console
        recette.sortie_desinstallateur = console
        recette.diagnostiquer()
        imprime = flux.getvalue()
        for interdit in ("REPETE_DU_JOURNAL", "LU_AU_JOURNAL", "LU_EN_CONFIG"):
            self.assertNotIn(interdit, imprime)
        # Ce qui aide à comprendre reste.
        for attendu in ("ETAPE n=3", "DEMARRAGE code=0", "HORS_PLAGE : hors de la plage"):
            self.assertIn(attendu, imprime)
        self.assertEqual(imprime.count("HORS_PLAGE : hors de la plage"), 3)


class Comparaisons(unittest.TestCase):

    def setUp(self):
        self.dossier = tempfile.mkdtemp(prefix="bilan-recette-essai-")
        self.addCleanup(shutil.rmtree, self.dossier, True)

    def ecrire(self, relatif, contenu=b"x"):
        chemin = os.path.join(self.dossier, *relatif.split("/"))
        os.makedirs(os.path.dirname(chemin), exist_ok=True)
        with open(chemin, "wb") as f:
            f.write(contenu)

    def poser_les_donnees(self):
        for nom in derouler.FICHIERS_DE_DONNEES:
            self.ecrire(nom, nom.encode("ascii"))
        self.ecrire("bilans/a.pdf", b"%PDF a")

    def test_un_changement_une_perte_et_un_ajout_se_voient(self):
        self.poser_les_donnees()
        reference = derouler.empreintes_de_reference(self.dossier)
        self.assertEqual(derouler.differences(reference, derouler.empreintes(self.dossier)), [])
        self.ecrire("cle.pem", b"autre")
        os.remove(os.path.join(self.dossier, "config.json"))
        shutil.rmtree(os.path.join(self.dossier, "bilans"))
        self.ecrire("bilans/b.pdf")
        self.assertEqual(derouler.differences(reference, derouler.empreintes(self.dossier)),
                         ["bilans/a.pdf", "bilans/b.pdf", "cle.pem", "config.json"])

    def test_une_reference_incomplete_est_refusee(self):
        self.assertRaises(RuntimeError, derouler.empreintes_de_reference, self.dossier)
        self.poser_les_donnees()
        shutil.rmtree(os.path.join(self.dossier, "bilans"))
        self.assertRaises(RuntimeError, derouler.empreintes_de_reference, self.dossier)

    def test_l_archive_se_compare_a_l_octet(self):
        archive = os.path.join(self.dossier, "a.zip")
        with open(archive, "wb") as f:
            f.write(octets_d_un_zip({"Racine/serveur/a.py": b"a", "Racine/LICENSE": b"l"}))
        self.assertEqual(derouler.racine_de_l_archive(archive), "Racine")
        pose = os.path.join(self.dossier, "pose")
        self.ecrire("pose/serveur/a.py", b"a")
        ecarts, compares = derouler.ecarts_a_l_archive(archive, pose)
        self.assertEqual((ecarts, compares), (["absent : LICENSE"], 2))
        self.ecrire("pose/LICENSE", b"autre")
        self.assertEqual(derouler.ecarts_a_l_archive(archive, pose)[0], ["différent : LICENSE"])


class Inventaire(unittest.TestCase):
    """D10 : une clé ou un fichier en trop est refusé."""

    # En deux morceaux : d'un seul tenant, la date suit « 01 » et se lit comme un numéro de
    # téléphone (test_identite_absente.py).
    NOM = "BilanPosturo-poste-nu-cabinet-01-" + "2026-01-01.zip"

    def setUp(self):
        self.racine = tempfile.mkdtemp(prefix="bilan-recette-inventaire-")
        self.addCleanup(shutil.rmtree, self.racine, True)
        self.variante = os.path.join(self.racine, "aucune")
        os.mkdir(self.variante)
        self.poser(self.NOM, octets_d_un_zip({"P/serveur/serveur.py": b"x"}))
        self.poser(fabriquer.NOM_RECETTE, json.dumps({"poste_nu": self.NOM}).encode("ascii"))
        for nom in fabriquer.PUBLICATIONS:
            self.poser(nom + ".zip", octets_d_un_zip({"P/serveur/serveur.py": b"x"}))
            self.poser(nom + ".zip.manifeste.json", b"{}")
            self.poser(nom + ".zip.manifeste.sig", b"x")

    def poser(self, nom, contenu):
        with open(os.path.join(self.variante, nom), "wb") as f:
            f.write(contenu)

    def test_la_variante_conforme_passe(self):
        self.assertEqual(fabriquer.defauts_d_inventaire(self.variante), [])
        self.assertEqual(fabriquer.defauts_de_l_artefact(self.racine), [])

    def test_un_fichier_en_trop_est_refuse_meme_anodin(self):
        for nom in ("notes.txt", "publication-2026-privee.pem", "config.json", "journal.log"):
            with self.subTest(nom):
                self.poser(nom, b"x")
                self.assertTrue(fabriquer.defauts_d_inventaire(self.variante))
                os.remove(os.path.join(self.variante, nom))

    def test_une_cle_une_configuration_ou_un_journal_dans_une_archive_est_refuse(self):
        for nom in ("P/cle.pem", "P/essai.key", "P/config.json", "P/journal.log",
                    "P/AUTORITE-CLE.PEM"):
            for emboitee in (False, True):
                with self.subTest(nom=nom, emboitee=emboitee):
                    entrees = {nom: b"x"}
                    if emboitee:
                        entrees = {"P/fournitures/roue.whl": octets_d_un_zip(entrees)}
                    self.poser(self.NOM, octets_d_un_zip(entrees))
                    defauts = fabriquer.defauts_d_inventaire(self.variante)
                    self.assertTrue(any("interdit" in d for d in defauts), defauts)

    def test_une_archive_absente_ou_illisible_est_refusee(self):
        self.poser(self.NOM, b"pas un zip")
        self.assertTrue(fabriquer.defauts_d_inventaire(self.variante))
        os.remove(os.path.join(self.variante, self.NOM))
        self.assertTrue(fabriquer.defauts_d_inventaire(self.variante))

    def test_un_paquet_signe_manquant_est_refuse(self):
        for nom in fabriquer.PUBLICATIONS:
            for suffixe in fabriquer.SUFFIXES_D_UN_PAQUET_SIGNE:
                with self.subTest(nom + suffixe):
                    chemin = os.path.join(self.variante, nom + ".zip" + suffixe)
                    with open(chemin, "rb") as f:
                        contenu = f.read()
                    os.remove(chemin)
                    self.assertTrue(fabriquer.defauts_d_inventaire(self.variante))
                    self.poser(nom + ".zip" + suffixe, contenu)

    def test_l_artefact_ne_porte_que_des_variantes(self):
        with open(os.path.join(self.racine, "cle.pem"), "wb") as f:
            f.write(b"x")
        self.assertTrue(fabriquer.defauts_de_l_artefact(self.racine))
        os.remove(os.path.join(self.racine, "cle.pem"))
        os.mkdir(os.path.join(self.racine, "cles"))
        self.assertTrue(fabriquer.defauts_de_l_artefact(self.racine))
        vide = os.path.join(self.racine, "cles")
        self.assertTrue(fabriquer.defauts_de_l_artefact(vide))


class Refus(unittest.TestCase):
    """Un poste réel n'est jamais touché."""

    COMPLET = {"GITHUB_ACTIONS": "true", "BILAN_CI_WINDOWS_JETABLE": "1"}

    def test_hors_windows_et_sans_chacune_des_variables(self):
        self.assertIsNone(derouler.refus_de_depart("nt", self.COMPLET))
        for plateforme in ("posix", "java"):
            self.assertIsNotNone(derouler.refus_de_depart(plateforme, self.COMPLET))
        for nom in self.COMPLET:
            for valeur in (None, "", "0", "false"):
                with self.subTest(nom=nom, valeur=valeur):
                    environnement = dict(self.COMPLET)
                    if valeur is None:
                        del environnement[nom]
                    else:
                        environnement[nom] = valeur
                    self.assertIsNotNone(derouler.refus_de_depart("nt", environnement))

    def test_un_poste_qui_n_est_pas_vierge_ou_pas_administrateur(self):
        vierge = {"administrateur": True, "taches": [], "regle": False, "tablette": False,
                  "programmes": False, "destination": False, "port_libre": True}
        self.assertEqual(derouler.refus_du_poste(vierge), [])
        for cle, valeur in (("administrateur", False), ("taches", ["BilanPosturo"]),
                            ("regle", True), ("tablette", True), ("programmes", True),
                            ("destination", True), ("port_libre", False)):
            with self.subTest(cle):
                self.assertEqual(len(derouler.refus_du_poste(dict(vierge, **{cle: valeur}))), 1)
        self.assertRaises(KeyError, derouler.refus_du_poste, {})

    def test_main_refuse_avant_de_regarder_quoi_que_ce_soit(self):
        def interdit(*arguments, **options):
            raise AssertionError("le refus doit précéder tout effet et toute lecture")

        with unittest.mock.patch.object(derouler, "Recette", interdit), \
                unittest.mock.patch.object(sys, "stderr", io.StringIO()):
            for environnement in ({}, {"GITHUB_ACTIONS": "true"},
                                  {"BILAN_CI_WINDOWS_JETABLE": "1"}):
                self.assertEqual(derouler.main(["--paquets", "nulle-part"], plateforme="nt",
                                               environnement=environnement), 2)
            self.assertEqual(derouler.main(["--paquets", "nulle-part"], plateforme="posix",
                                           environnement=self.COMPLET), 2)

    def test_le_script_lance_sur_un_poste_refuse_sans_rien_ecrire(self):
        # JAMAIS les deux variables à la fois : sur un lanceur Windows jetable, le script
        # les lirait et installerait pour de bon.
        base = {n: v for n, v in os.environ.items()
                if n.upper() not in ("GITHUB_ACTIONS", "BILAN_CI_WINDOWS_JETABLE")}
        for ajout in ({}, {"GITHUB_ACTIONS": "true"}, {"BILAN_CI_WINDOWS_JETABLE": "1"}):
            with self.subTest(ajout=ajout):
                dossier = tempfile.mkdtemp(prefix="bilan-recette-refus-")
                self.addCleanup(shutil.rmtree, dossier, True)
                resultat = subprocess.run(
                    [sys.executable, "-B", str(DOSSIER_RECETTE / "derouler.py"),
                     "--paquets", os.path.join(dossier, "absent")],
                    cwd=dossier, env=dict(base, **ajout), stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
                self.assertEqual(resultat.returncode, 2, resultat.stderr)
                self.assertIn(b"REFUS", resultat.stderr)
                self.assertEqual(os.listdir(dossier), [])


# --------------------------------------------------------------------------
# L'intégration continue
# --------------------------------------------------------------------------

def bloc_du_travail(texte, nom):
    """Les lignes d'un travail de tests.yml, sans son en-tête ni les commentaires."""
    lignes = texte.splitlines()
    debut = lignes.index("  %s:" % nom)
    bloc = []
    for ligne in lignes[debut + 1:]:
        if re.match(r"  [A-Za-z]", ligne) or (ligne and not ligne.startswith((" ", "#"))):
            break
        if not ligne.lstrip().startswith("#"):
            bloc.append(ligne)
    return "\n".join(bloc)


class IntegrationContinue(unittest.TestCase):
    """Le travail ne devient pas décoratif."""

    @classmethod
    def setUpClass(cls):
        cls.texte = CI.read_text(encoding="utf-8")
        cls.fabrication = bloc_du_travail(cls.texte, "paquets-recette")
        cls.recette = bloc_du_travail(cls.texte, "recette-parc")

    def test_ni_condition_ni_echec_tolere(self):
        for nom, bloc in (("paquets-recette", self.fabrication), ("recette-parc", self.recette)):
            with self.subTest(nom):
                self.assertIsNone(re.search(
                    r"^\s*(?:-\s+)?(?:if|continue-on-error)\s*:", bloc, re.MULTILINE))
                self.assertIn("\n    permissions:\n      contents: read\n", "\n" + bloc + "\n")
                self.assertNotIn("secrets.", bloc)

    def test_les_durees_maximales_et_les_systemes(self):
        for bloc, minutes, systeme in ((self.fabrication, 15, "ubuntu-24.04"),
                                       (self.recette, 25, "windows-latest")):
            self.assertEqual(re.findall(r"^    timeout-minutes: (\d+)$", bloc, re.MULTILINE),
                             [str(minutes)])
            self.assertEqual(re.findall(r"^    runs-on: (\S+)$", bloc, re.MULTILINE), [systeme])

    def test_la_recette_n_attend_que_la_fabrication(self):
        self.assertEqual(re.findall(r"^    needs: (.+)$", self.recette, re.MULTILINE),
                         ["paquets-recette"])
        self.assertIsNone(re.search(r"^    needs:", self.fabrication, re.MULTILINE))
        self.assertIn("      fail-fast: false\n", self.recette + "\n")

    def test_les_variantes_sont_celles_des_mutations(self):
        attendues = [fabriquer.SANS_MUTATION] + list(fabriquer.MUTATIONS)
        fabriquees = re.findall(
            r"^\s*VARIANTES: \$\{\{ inputs\.mises_en_echec && '([^']*)' \|\| 'aucune' \}\}$",
            self.fabrication, re.MULTILINE)
        self.assertEqual([v.split() for v in fabriquees], [attendues])
        jouees = re.findall(
            r"^        variante: \$\{\{ fromJSON\(inputs\.mises_en_echec && '(\[[^']*\])' "
            r"\|\| '\[\"aucune\"\]'\) \}\}$", self.recette, re.MULTILINE)
        self.assertEqual([json.loads(v) for v in jouees], [attendues])

    def test_la_recette_joue_la_variante_sur_un_lanceur_declare_jetable(self):
        self.assertIn("BILAN_CI_WINDOWS_JETABLE: '1'", self.recette)
        self.assertRegex(self.recette,
                         r"python -B tests/recette/derouler\.py --paquets \S.* "
                         r"--mutation \$\{\{ matrix\.variante \}\}")

    def test_la_fabrication_juge_l_artefact_avant_de_le_deposer(self):
        self.assertIn("tests/recette/fabriquer.py --inventaire", self.fabrication)
        self.assertLess(self.fabrication.index("fabriquer.py --inventaire"),
                        self.fabrication.index("actions/upload-artifact@v4"))
        self.assertIn("retention-days: 1", self.fabrication)
        self.assertNotIn("upload-artifact", self.recette)

    def test_l_entree_des_mises_en_echec_existe(self):
        self.assertRegex(
            self.texte,
            r"\n  workflow_dispatch:\n    inputs:\n      mises_en_echec:\n"
            r"(?:        .*\n)*?        type: boolean\n        default: false\n")


# --------------------------------------------------------------------------
# La fabrication, avec de fausses fournitures : rien n'est téléchargé
# --------------------------------------------------------------------------

FAUX_PYTHON = octets_d_un_zip({"python314._pth": b"."})
FAUSSE_ROUE = octets_d_un_zip({"rien/__init__.py": b""})


def poser_de_fausses_fournitures(copie, cache):
    python = "python-3.14.11-embed-amd64.zip"
    roue = "rien-1.0-py3-none-any.whl"
    os.makedirs(os.path.join(cache, "roues"), exist_ok=True)
    for relatif, octets in ((python, FAUX_PYTHON), (os.path.join("roues", roue), FAUSSE_ROUE)):
        with open(os.path.join(cache, relatif), "wb") as f:
            f.write(octets)
    epingles = {"version": 1, "python": {
        "version": "3.14.11", "fichier": python, "url": "https://exemple.invalid/" + python,
        "sha256": hashlib.sha256(FAUX_PYTHON).hexdigest(), "pth": "python314._pth"},
        "roues": [{"fichier": roue, "url": "https://exemple.invalid/" + roue,
                   "sha256": hashlib.sha256(FAUSSE_ROUE).hexdigest()}]}
    with open(os.path.join(copie, "outils", "installateur", "epingles.json"), "w",
              encoding="utf-8", newline="\n") as f:
        json.dump(epingles, f)


@unittest.skipUnless(CRYPTOGRAPHY, "cryptography requise : certificats de l'hébergement")
class Hebergement(unittest.TestCase):
    """L'hébergement d'essai, vu par le client de mise à jour du produit."""

    def setUp(self):
        self.dossier = os.path.realpath(tempfile.mkdtemp(prefix="bilan-recette-hebergement-"))
        self.addCleanup(shutil.rmtree, self.dossier, True)
        derouler.fabriquer_les_certificats_de_l_hebergement(self.dossier)
        self.hebergement = derouler.ouvrir_l_hebergement(self.dossier)
        self.addCleanup(self.hebergement.arreter)

    def test_le_trio_se_telecharge_sous_verification_complete(self):
        from cryptography import x509
        with open(os.path.join(self.dossier, "autorite.crt"), "rb") as f:
            autorite = x509.load_pem_x509_certificate(f.read())
        # Jamais le nom de l'autorité d'un cabinet : le désinstallateur la confondrait.
        self.assertNotIn("Bilan Posturologique", autorite.subject.rfc4514_string())
        archive = os.path.join(self.dossier, "paquet.zip")
        for suffixe, octets in (("", b"archive"), (".manifeste.json", b"manifeste"),
                                (".manifeste.sig", b"signature")):
            with open(archive + suffixe, "wb") as f:
                f.write(octets)
        self.hebergement.publier(archive, chemin=derouler.CHEMIN_PUBLIE)
        contexte = ssl.create_default_context(
            cafile=os.path.join(self.dossier, "autorite.crt"))
        # Le contrôle strict de Python 3.13, joué aussi sous les versions d'avant.
        contexte.verify_flags |= getattr(ssl, "VERIFY_X509_STRICT", 0)
        for chemin, attendu in zip(derouler.CHEMINS_DU_TRIO,
                                   (b"manifeste", b"signature", b"archive")):
            adresse = self.hebergement.adresse(chemin)
            with urllib.request.urlopen(adresse, context=contexte, timeout=20) as reponse:
                self.assertEqual(reponse.read(), attendu)
        self.assertEqual([r["chemin"] for r in self.hebergement.requetes],
                         derouler.CHEMINS_DU_TRIO)


class Plages(unittest.TestCase):
    """Les plages écrites dans config.json, jugées par les fonctions du produit."""

    def test_la_plage_qui_couvre_couvre_et_l_autre_exclut(self):
        for heure in range(24):
            for minute in (0, 1, 59):
                maintenant = datetime.datetime(2026, 12, 30, heure, minute, 30)
                with self.subTest(maintenant=maintenant.strftime("%H:%M")):
                    couvre = derouler.plage_qui_couvre(maintenant)
                    exclut = derouler.plage_qui_exclut(maintenant)
                    # La marge d'un passage : dix minutes plus tard, rien n'a changé.
                    for retard in (0, 10, 40):
                        plus_tard = maintenant + datetime.timedelta(minutes=retard)
                        self.assertTrue(maj.dans_la_plage(couvre, plus_tard))
                        self.assertFalse(maj.dans_la_plage(exclut, plus_tard))


@unittest.skipUnless(OUTILS_DE_PAQUET and CRYPTOGRAPHY and os.name != "nt",
                     "sh, zip, unzip, python3, git et cryptography requis pour les paquets")
class Fabrication(unittest.TestCase):

    def setUp(self):
        self.dossier = os.path.realpath(tempfile.mkdtemp(prefix="bilan-recette-fabrication-"))
        self.addCleanup(shutil.rmtree, self.dossier, True)
        self.cache = os.path.join(self.dossier, "cache")
        patch = unittest.mock.patch.dict(os.environ, BILAN_CACHE_FOURNITURES=self.cache)
        patch.start()
        self.addCleanup(patch.stop)

    def fabriquer(self, mutation):
        return fabriquer.fabriquer(
            os.path.join(self.dossier, "sortie"), mutation,
            avant_fabrication=lambda copie: poser_de_fausses_fournitures(copie, self.cache))

    def contenu(self, sortie):
        with open(os.path.join(sortie, fabriquer.NOM_RECETTE), encoding="utf-8") as f:
            recette = json.load(f)
        with zipfile.ZipFile(os.path.join(sortie, recette["poste_nu"])) as archive:
            return recette, {n.split("/", 1)[1]: archive.read(n) for n in archive.namelist()
                             if not n.endswith("/")}

    def test_la_variante_temoin_porte_le_produit_tel_quel_et_une_identite_fictive(self):
        recette, fichiers = self.contenu(self.fabriquer(None))
        self.assertEqual(recette["mutation"], None)
        self.assertEqual(recette["version"], json.loads(
            (RACINE / "formulaire" / "version.json").read_text(encoding="utf-8"))["version"])
        self.assertEqual(fichiers["formulaire/schema.json"],
                         (RACINE / "clients" / "cabinet-01" / "schema.json").read_bytes())
        identite = json.loads(fichiers["fournitures/identite-cabinet.json"].decode("utf-8"))
        self.assertEqual(identite["logo"], "")
        self.assertIn("fictive", identite["praticien"])
        # Rien de la recette ne part chez un client.
        self.assertEqual([n for n in fichiers if "recette" in n or n.startswith("tests/")], [])
        self.assertEqual(fabriquer.defauts_de_l_artefact(
            os.path.join(self.dossier, "sortie")), [])

    def paquet_signe_juge(self, sortie, nom, cles, installee):
        """Le verdict du produit sur un paquet de l'artefact : (manifeste, fichiers)."""
        archive = os.path.join(sortie, nom + ".zip")
        with open(archive + paquet_signe.SUFFIXE_MANIFESTE, "rb") as f:
            octets = f.read()
        with open(archive + paquet_signe.SUFFIXE_SIGNATURE, "rb") as f:
            signature = f.read()
        manifeste = paquet_signe.verifier_entete(octets, signature, cles, installee,
                                                 fabriquer.CLIENT)
        with zipfile.ZipFile(archive) as zf:
            return manifeste, {n.split("/", 1)[1]: zf.read(n) for n in zf.namelist()
                               if not n.endswith("/")}

    def test_les_mises_a_jour_sont_jugees_par_les_cles_du_poste_nu(self):
        sortie = self.fabriquer(None)
        recette, installes = self.contenu(sortie)
        cles = paquet_signe.charger_cles_de_confiance(installes["serveur/cles_publication.json"])
        version, versions = recette["version"], recette["versions"]
        self.assertEqual(list(versions), ["bonne", "etrangere", "defectueuse"])
        self.assertEqual(list(versions.values()),
                         [fabriquer.version_suivante(version, n) for n in (1, 2, 3)])

        manifeste, bonne = self.paquet_signe_juge(sortie, "bonne", cles, version)
        self.assertEqual((manifeste["version"], manifeste["version_minimale"]),
                         (versions["bonne"], version))
        self.assertNotEqual(bonne["docs/Mode_emploi.md"], installes["docs/Mode_emploi.md"])
        self.assertEqual(bonne["serveur/serveur.py"], installes["serveur/serveur.py"])
        self.assertNotIn(fabriquer.FICHIER_TEMOIN, bonne)

        with self.assertRaises(paquet_signe.PaquetRefuse) as refus:
            self.paquet_signe_juge(sortie, "etrangere", cles, versions["bonne"])
        self.assertEqual(refus.exception.code, "SIGNATURE_INVALIDE")

        manifeste, fautive = self.paquet_signe_juge(sortie, "defectueuse", cles,
                                                    versions["bonne"])
        self.assertEqual(manifeste["version"], versions["defectueuse"])
        self.assertEqual(fautive["serveur/serveur.py"], fabriquer.SERVEUR_DEFECTUEUX)
        self.assertIn(fabriquer.FICHIER_TEMOIN, fautive)

        # Aucune clé privée ne part avec l'artefact, archives ouvertes comprises.
        for contenu in (installes, bonne, fautive):
            self.assertEqual([n for n, o in contenu.items() if CLE_PRIVEE.search(o)], [])
        for chemin, _, noms in os.walk(sortie):
            for nom in noms:
                with open(os.path.join(chemin, nom), "rb") as f:
                    self.assertIsNone(CLE_PRIVEE.search(f.read()), nom)

    def test_les_cles_jetables_ne_survivent_pas_a_un_echec(self):
        def echouer(copie):
            raise RuntimeError("interrompu")

        travail = os.path.join(self.dossier, "travail")
        os.mkdir(travail)
        with unittest.mock.patch.object(tempfile, "tempdir", travail):
            self.assertRaisesRegex(RuntimeError, "interrompu", fabriquer.fabriquer,
                                   os.path.join(self.dossier, "sortie"), None, echouer)
        self.assertEqual(os.listdir(travail), [])

    def test_chaque_mutation_est_dans_son_paquet_et_sous_son_nom(self):
        for nom, mutation in fabriquer.MUTATIONS.items():
            with self.subTest(nom):
                sortie = self.fabriquer(nom)
                self.assertEqual(os.path.basename(sortie), "mutation-" + nom)
                recette, fichiers = self.contenu(sortie)
                self.assertEqual((recette["mutation"], recette["constat"]),
                                 (nom, mutation.constat))
                attendu = mutation.remplacement.replace(b"\r\n", b"\n")
                self.assertIn(attendu, fichiers[mutation.fichier].replace(b"\r\n", b"\n"))
                # La mutation n'existe que dans la copie.
                self.assertNotIn(attendu, (RACINE / mutation.fichier).read_bytes()
                                 .replace(b"\r\n", b"\n"))

    def test_le_paquet_standard_ne_porte_rien_de_la_recette(self):
        copie = os.path.join(self.dossier, "copie")
        fabriquer.copier_le_depot(copie)
        self.assertTrue(os.path.isfile(os.path.join(copie, "tests", "recette", "derouler.py")),
                        "sans les fichiers de la recette dans la copie, le test serait vide")
        standard, _ = fabriquer.faire_paquet(copie)
        with zipfile.ZipFile(standard) as archive:
            noms = archive.namelist()
        self.assertGreater(len(noms), 20)
        self.assertEqual([n for n in noms if "recette" in n or "/tests/" in n], [])

    def test_la_sortie_dans_le_depot_ou_deja_la_est_refusee(self):
        # Sur un dépôt jetable : une garde d'écriture ne s'éprouve jamais dans le vrai.
        depot = os.path.join(self.dossier, "depot")
        os.mkdir(depot)
        with unittest.mock.patch.object(fabriquer, "RACINE_DEPOT", depot):
            self.assertRaisesRegex(fabriquer.Echec, "dans le dépôt",
                                   fabriquer.fabriquer, os.path.join(depot, "paquets"))
        self.assertEqual(os.listdir(depot), [])
        os.makedirs(os.path.join(self.dossier, "sortie", "aucune"))
        self.assertRaisesRegex(fabriquer.Echec, "existe déjà", self.fabriquer, None)


if __name__ == "__main__":
    unittest.main()
