"""La réémission automatique du certificat serveur (C3-T2b, lot B).

Le serveur réémet lui-même un certificat qui entre dans la fenêtre « à
renouveler » (moins de 30 jours), depuis l'autorité locale du cabinet, sans geste
de personne : même clé, mêmes adresses, nouvelles dates, vérifié par OpenSSL avant
d'être servi, puis échangé sans redémarrage et sans couper les connexions en
cours. La cryptographie est dans `serveur/certificat.py` (tests/test_certificat.py) ;
ce fichier éprouve la décision, la bascule et la trace.

  TestVocabulaire   — les tables fermées, leurs gardes de module, la copie des
                      étapes, la vue d'ensemble statique de `serveur.py` ;
  TestOrchestration — `reemettre_si_due` : déclencheurs, indépendance de
                      l'adresse, chaque étape d'échec, ordre disque puis mémoire,
                      détail fermé et sans adresse ;
  TestFil           — quatre `try` indépendants, premier délai ;
  TestAvertissementConsole — la phrase de la console, réémission active ou non ;
  TestInterrupteur  — `reemission_automatique` : seul `true` active ;
  TestEtat          — `/etat` : la clé, la ligne, les phrases ;
  TestBacASable     — un vrai serveur, sans aucune requête ni signal : un
                      certificat à J+7 est renouvelé et servi (critère de la
                      feuille de route), J+31 n'est pas touché, une connexion
                      d'avant la bascule est servie, un module absent ne coûte
                      que la réémission.

    python3 -m unittest tests.test_reemission
    python3 -O -m unittest tests.test_reemission

Les tests qui fabriquent un certificat en ont besoin de `cryptography` : sans lui
ils sont sautés, et la CI (Python 3.9 et 3.14) juge. Le serveur, lui, n'en a jamais
besoin. Pas d'`assert` nu : il s'évaporerait sous -O. Aucun fichier réel du
cabinet n'est lu : tout naît dans un dossier jetable.
"""

import ast
import builtins
import copy
import datetime
import gc
import html
import inspect
import json
import ntpath
import os
import re
import shutil
import socket
import ssl
import sys
import textwrap
import threading
import time
import unittest
import unittest.mock
import weakref

DOSSIER_TESTS = os.path.dirname(os.path.abspath(__file__))
PROJET = os.path.dirname(DOSSIER_TESTS)
sys.path.insert(0, os.path.join(PROJET, "serveur"))
sys.path.insert(0, DOSSIER_TESTS)

import certificat
import serveur
import test_certificat as banc_certificat
from test_integration import (
    attendre_lignes_technique, chercher_adresse, cryptography_absente,
    demarrer_sandbox_court)
from test_veille_certificat import (
    ArretSimule, etat_sans_verification, garde_de_module, lignes_technique,
    poser_certificat, sante_sans_verification)

UTC = datetime.timezone.utc
JOUR = datetime.timedelta(days=1)
MAINTENANT = datetime.datetime.now(UTC)
ANCRE_PREMIER_PASSAGE = b"PREMIER_PASSAGE_SECONDES = 300\n"
SANS_CRYPTOGRAPHY = unittest.skipIf(
    cryptography_absente(), "cryptography requis pour fabriquer les certificats")


def source_de(fonction):
    return textwrap.dedent(inspect.getsource(fonction))


def arbre_du_serveur():
    with open(serveur.__file__, encoding="utf-8") as f:
        return ast.parse(f.read())


def fonction_du_serveur(nom):
    return next(n for n in ast.walk(arbre_du_serveur())
                if isinstance(n, ast.FunctionDef) and n.name == nom)


def motif_du_detail():
    """Le motif d'un détail de REEMISSION, DÉRIVÉ des deux vocabulaires : jamais
    transcrit (§8 du contrat)."""
    # « aucune » et « desactivee » sont des valeurs de /etat : le journal n'écrit
    # jamais ni l'une ni l'autre.
    resultats = [r for r in serveur.RESULTATS_REEMISSION
                 if r not in ("aucune", "desactivee")]
    etapes = "|".join(certificat.ETAPES_REEMISSION)
    return re.compile(r"^resultat=({}|echec etape=({}))$".format(
        "|".join(r for r in resultats if r != "echec"), etapes))


# --------------------------------------------------------------------------
# Vocabulaire et vue d'ensemble statique
# --------------------------------------------------------------------------

class TestVocabulaire(unittest.TestCase):

    def test_les_vocabulaires_sont_fermes_et_ascii(self):
        self.assertEqual(serveur.RESULTATS_REEMISSION,
                         ("aucune", "reemis", "echec", "desactivee"))
        self.assertIn("REEMISSION", serveur.EVENEMENTS_TECHNIQUES)
        for jeton in serveur.RESULTATS_REEMISSION + serveur.ETAPES_REEMISSION:
            self.assertTrue(jeton.isascii(), jeton)
            self.assertRegex(jeton, r"^[a-z]+(-[a-z]+)?$")
        self.assertEqual(serveur.RESULTAT_REEMISSION, "aucune")
        self.assertIsNone(serveur.REEMISSION)

    def test_la_copie_des_etapes_est_celle_de_certificat(self):
        # serveur.py ne peut pas importer certificat.py au niveau du sien : il en
        # tient une copie, que ce test confronte à l'original.
        self.assertEqual(serveur.ETAPES_REEMISSION, certificat.ETAPES_REEMISSION)

    def test_aucun_jeton_d_evenement_n_est_prefixe_de_reemission(self):
        for autre in serveur.EVENEMENTS_TECHNIQUES - {"REEMISSION"}:
            self.assertFalse(autre.startswith("REEMISSION"), autre)
            self.assertFalse("REEMISSION".startswith(autre), autre)

    def test_les_echeances_a_reemettre_sont_celles_de_la_fenetre(self):
        self.assertEqual(serveur.ECHEANCES_A_REEMETTRE,
                         {"a-renouveler", "urgent", "expire"})
        self.assertTrue(serveur.ECHEANCES_A_REEMETTRE
                        <= set(serveur.ECHEANCES_CERTIFICAT))
        self.assertNotIn("valide", serveur.ECHEANCES_A_REEMETTRE)
        self.assertNotIn("inconnue", serveur.ECHEANCES_A_REEMETTRE)

    def test_les_constantes_du_contrat(self):
        self.assertEqual(serveur.JOURS_HORLOGE_INVRAISEMBLABLE, 365)
        self.assertEqual(serveur.PREMIER_PASSAGE_SECONDES, 300)
        self.assertLess(serveur.PREMIER_PASSAGE_SECONDES,
                        serveur.PURGE_PERIODIQUE_SECONDES)
        self.assertEqual(serveur.NOM_AUTORITE_CERT, "autorite.crt")
        self.assertEqual(serveur.NOM_AUTORITE_CLE, "autorite-cle.pem")
        # Le premier passage tient dans l'ancre que les bacs réécrivent.
        with open(serveur.__file__, "rb") as f:
            self.assertEqual(f.read().count(ANCRE_PREMIER_PASSAGE), 1)

    def jouer_la_garde(self, nom, **remplacements):
        garde = garde_de_module(nom)
        self.assertIsNotNone(
            garde, "aucune garde de module (if … raise AssertionError) "
            "ne cite {}".format(nom))
        module = ast.Module(body=[garde], type_ignores=[])
        ast.fix_missing_locations(module)
        espace = dict(vars(serveur))
        espace.update(remplacements)
        exec(compile(module, "serveur.py", "exec"), espace)

    def test_les_explications_de_reemission_sont_gardees(self):
        self.jouer_la_garde("EXPLICATIONS_REEMISSION")
        with self.assertRaises(AssertionError):
            self.jouer_la_garde(
                "EXPLICATIONS_REEMISSION",
                EXPLICATIONS_REEMISSION=dict(
                    serveur.EXPLICATIONS_REEMISSION, nouveau="x"))
        retiree = dict(serveur.EXPLICATIONS_REEMISSION)
        retiree.pop("echec")
        with self.assertRaises(AssertionError):
            self.jouer_la_garde("EXPLICATIONS_REEMISSION",
                                EXPLICATIONS_REEMISSION=retiree)
        garde = garde_de_module("EXPLICATIONS_REEMISSION")
        self.assertFalse(any(isinstance(n, ast.Assert) for n in ast.walk(garde)))

    def test_les_explications_manuelles_sont_gardees(self):
        # Une phrase manuelle par échéance que la réémission aurait traitée, ni
        # plus ni moins.
        self.jouer_la_garde("EXPLICATIONS_ECHEANCE_MANUELLE")
        with self.assertRaises(AssertionError):
            self.jouer_la_garde(
                "EXPLICATIONS_ECHEANCE_MANUELLE",
                EXPLICATIONS_ECHEANCE_MANUELLE=dict(
                    serveur.EXPLICATIONS_ECHEANCE_MANUELLE, valide="x"))
        retiree = dict(serveur.EXPLICATIONS_ECHEANCE_MANUELLE)
        retiree.pop("urgent")
        with self.assertRaises(AssertionError):
            self.jouer_la_garde("EXPLICATIONS_ECHEANCE_MANUELLE",
                                EXPLICATIONS_ECHEANCE_MANUELLE=retiree)
        garde = garde_de_module("EXPLICATIONS_ECHEANCE_MANUELLE")
        self.assertFalse(any(isinstance(n, ast.Assert) for n in ast.walk(garde)))

    def test_les_echeances_a_reemettre_sont_gardees(self):
        self.jouer_la_garde("ECHEANCES_A_REEMETTRE")
        with self.assertRaises(AssertionError):
            self.jouer_la_garde(
                "ECHEANCES_A_REEMETTRE",
                ECHEANCES_A_REEMETTRE=frozenset({"a-renouveler", "inventee"}))
        garde = garde_de_module("ECHEANCES_A_REEMETTRE")
        self.assertFalse(any(isinstance(n, ast.Assert) for n in ast.walk(garde)))

    def test_aucun_import_de_certificat_au_niveau_du_module(self):
        # MB12 : l'import est paresseux. Un module absent ou cassé coûte la
        # réémission (etape=module), jamais le démarrage du cabinet.
        def importes_hors_fonction(noeuds):
            for noeud in noeuds:
                if isinstance(noeud, (ast.FunctionDef, ast.AsyncFunctionDef,
                                      ast.ClassDef)):
                    continue
                if isinstance(noeud, ast.Import):
                    yield from (a.name.split(".")[0] for a in noeud.names)
                elif isinstance(noeud, ast.ImportFrom):
                    yield (noeud.module or "").split(".")[0]
                else:
                    yield from importes_hors_fonction(ast.iter_child_nodes(noeud))

        modules = set(importes_hors_fonction(arbre_du_serveur().body))
        self.assertNotIn("certificat", modules)
        # Ancrage : la garde voit bien les imports du niveau du module.
        self.assertIn("paquet_signe", modules)
        # Et l'import existe, dans la fonction qui s'en sert.
        dans_la_fonction = {
            a.name for n in ast.walk(fonction_du_serveur("_reemettre_certificat"))
            if isinstance(n, ast.Import) for a in n.names}
        self.assertEqual(dans_la_fonction, {"certificat"})

    def test_la_decision_ne_consulte_jamais_l_adresse(self):
        # D2 (point hérité n°5) : l'échéance seule décide. Aucun appel à
        # verdict_adresse, adresse_portee ni etat_certificat dans la réémission,
        # ni dans ce qu'elle appelle dans la même section.
        interdits = {"verdict_adresse", "adresse_portee", "etat_certificat",
                     "detail_certificat", "veiller_certificat"}
        for nom in ("reemettre_si_due", "_reemettre_certificat", "_lire_pem",
                    "_ecrire_certificat_neuf", "_remplacer_patient",
                    "fabriquer_contexte_tls", "_etape_de"):
            noeuds = fonction_du_serveur(nom)
            noms = {n.id for n in ast.walk(noeuds) if isinstance(n, ast.Name)}
            noms |= {n.attr for n in ast.walk(noeuds) if isinstance(n, ast.Attribute)}
            with self.subTest(fonction=nom):
                self.assertEqual(noms & interdits, set())

    def test_cle_pem_n_est_jamais_lue_en_python(self):
        # Seul OpenSSL l'ouvre (load_cert_chain), comme au démarrage : la
        # réémission passe son chemin à la fabrique et à l'oracle, jamais à open.
        noeud = fonction_du_serveur("_reemettre_certificat")
        for appel in ast.walk(noeud):
            if (isinstance(appel, ast.Call) and isinstance(appel.func, ast.Name)
                    and appel.func.id == "open" and appel.args):
                premier = appel.args[0]
                self.assertFalse(
                    isinstance(premier, ast.Name) and premier.id == "cle",
                    "open(cle) : cle.pem ne se lit pas en Python")
        # Le chemin de la clé du serveur n'est jamais passé à lire_cle_autorite.
        for appel in ast.walk(noeud):
            if (isinstance(appel, ast.Call)
                    and getattr(appel.func, "attr", "") == "lire_cle_autorite"):
                self.assertEqual(
                    [ast.dump(a) for a in appel.args],
                    [ast.dump(ast.parse('reemission["autorite_cle"]').body[0].value)])

    def test_aucun_assert_nu_dans_serveur(self):
        nus = [n.lineno for n in ast.walk(arbre_du_serveur())
               if isinstance(n, ast.Assert)]
        self.assertEqual(nus, [])

    def test_sans_reemission_ou_sans_certificat_charge_rien_n_est_ecrit(self):
        # Sans REEMISSION, ou sans certificat chargé : ne rien faire, rien écrire.
        ecrites = []
        with unittest.mock.patch.object(
                serveur, "journaliser_technique",
                lambda e, d="": ecrites.append((e, d))), \
                unittest.mock.patch.object(serveur, "REEMISSION", None), \
                unittest.mock.patch.object(serveur, "CERTIFICAT_CHARGE",
                                           {"expire_le": MAINTENANT}):
            serveur.reemettre_si_due()
        with unittest.mock.patch.object(
                serveur, "journaliser_technique",
                lambda e, d="": ecrites.append((e, d))), \
                unittest.mock.patch.object(serveur, "REEMISSION", {"x": 1}), \
                unittest.mock.patch.object(serveur, "CERTIFICAT_CHARGE", None):
            serveur.reemettre_si_due()
        self.assertEqual(ecrites, [])


# --------------------------------------------------------------------------
# Orchestration : un bac de fichiers, une autorité d'essai, le vrai serveur.py
# en mémoire (jamais lancé)
# --------------------------------------------------------------------------

class FauxServeur:
    """Le serveur dont le contexte TLS s'échange : seul l'attribut compte."""

    def __init__(self):
        self.contexte_tls = object()


class TestOrchestration(banc_certificat.Banc):
    """Un dossier jetable à la forme du cabinet, REEMISSION et CERTIFICAT_CHARGE
    posés comme demarrer() les pose, et un journal technique capturé."""

    def setUp(self):
        super().setUp()
        self.faux = FauxServeur()
        self.ancien_contexte = self.faux.contexte_tls
        self.lignes = []
        self.reemission = {
            "certificat": self.chemin_certificat, "cle": self.chemin_cle,
            "autorite_cert": self.chemin_autorite,
            "autorite_cle": self.chemin_cle_autorite, "serveur": self.faux}
        self.charge = self.charger()
        for patch in (
                unittest.mock.patch.object(serveur, "REEMISSION", self.reemission),
                unittest.mock.patch.object(serveur, "CERTIFICAT_CHARGE", self.charge),
                unittest.mock.patch.object(serveur, "CERTIFICAT_POSE", None),
                unittest.mock.patch.object(serveur, "RESULTAT_REEMISSION", "aucune"),
                unittest.mock.patch.object(
                    serveur, "journaliser_technique",
                    lambda evenement, detail="": self.lignes.append(
                        (evenement, detail)))):
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(self.verifier_details_fermes)

    # --- outillage ---------------------------------------------------------

    def charger(self):
        return serveur.charger_certificat(self.chemin_certificat)

    def poser(self, jours_restants):
        """Remplace le certificat du bac par un certificat de la même autorité et
        de la même clé qui expire dans `jours_restants` jours, et recharge ce que
        le serveur croit avoir chargé."""
        self.ancien = banc_certificat.ancien_certificat(
            self.cle_ca, self.cert_ca, self.cle, jours_restants=jours_restants)
        self.der_ancien = banc_certificat.der_de(self.ancien)
        self.ecrire("certificat.pem", self.ancien.public_bytes(
            banc_certificat.serialization.Encoding.PEM))
        self.recharger()

    def recharger(self):
        self.charge = self.charger()
        serveur.CERTIFICAT_CHARGE = self.charge

    def octets(self, nom="certificat.pem"):
        with open(os.path.join(self.dossier, nom), "rb") as f:
            return f.read()

    def fichiers(self):
        return sorted(os.listdir(self.dossier))

    def passer(self, maintenant=None):
        serveur.reemettre_si_due(MAINTENANT if maintenant is None else maintenant)

    def detail(self):
        self.assertEqual(len(self.lignes), 1, self.lignes)
        evenement, detail = self.lignes[0]
        self.assertEqual(evenement, "REEMISSION")
        return detail

    def verifier_details_fermes(self):
        """À la fin de CHAQUE test : tout ce qui a été écrit est un détail fermé,
        sans adresse, sans chemin, sans texte d'exception."""
        motif = motif_du_detail()
        for evenement, detail in self.lignes:
            self.assertEqual(evenement, "REEMISSION")
            self.assertRegex(detail, motif)
            self.assertIsNone(chercher_adresse("2026-12-05T12:00:00 REEMISSION " + detail))
            self.assertNotIn(self.dossier, detail)
            self.assertNotIn("/", detail)

    def assertRien_ecrit_et_rien_echange(self, octets_avant):
        self.assertEqual(self.octets(), octets_avant)
        self.assertIs(self.faux.contexte_tls, self.ancien_contexte)
        self.assertIs(serveur.CERTIFICAT_CHARGE, self.charge)
        self.assertNotIn("certificat.neuf.pem", self.fichiers())
        self.assertNotIn("certificat.precedent.pem", self.fichiers())

    def assertEchec(self, etape, octets_avant, precedent_attendu=False):
        self.assertEqual(self.detail(), "resultat=echec etape=" + etape)
        self.assertEqual(serveur.RESULTAT_REEMISSION, "echec")
        self.assertEqual(self.octets(), octets_avant)
        self.assertIs(self.faux.contexte_tls, self.ancien_contexte)
        self.assertIs(serveur.CERTIFICAT_CHARGE, self.charge)
        self.assertNotIn("certificat.neuf.pem", self.fichiers())
        if not precedent_attendu:
            self.assertNotIn("certificat.precedent.pem", self.fichiers())

    # --- déclencheurs ------------------------------------------------------

    def test_reussite_a_sept_jours(self):
        avant = self.octets()
        instantane = dict(self.charge)
        self.passer()
        self.assertEqual(self.detail(), "resultat=reemis")
        self.assertEqual(serveur.RESULTAT_REEMISSION, "reemis")
        # Le disque : le neuf en place, l'ancien gardé octet pour octet.
        self.assertNotEqual(self.octets(), avant)
        self.assertEqual(self.octets("certificat.precedent.pem"), avant)
        self.assertNotIn("certificat.neuf.pem", self.fichiers())
        self.assertEqual(
            self.fichiers(),
            sorted(["certificat.pem", "certificat.precedent.pem", "cle.pem",
                    "autorite.crt", "autorite-cle.pem"]))
        # Aucun fichier écrit par la réémission ne contient une clé.
        for nom in ("certificat.pem", "certificat.precedent.pem"):
            self.assertNotIn(b"PRIVATE KEY", self.octets(nom))
        # La mémoire : un contexte neuf, et un état chargé réaffecté, jamais muté.
        self.assertIsNot(self.faux.contexte_tls, self.ancien_contexte)
        self.assertIsInstance(self.faux.contexte_tls, ssl.SSLContext)
        self.assertIsNot(serveur.CERTIFICAT_CHARGE, self.charge)
        self.assertEqual(serveur.CERTIFICAT_CHARGE["empreinte"],
                         serveur.empreinte_certificat(self.chemin_certificat))
        self.assertNotEqual(serveur.CERTIFICAT_CHARGE["empreinte"],
                            self.charge["empreinte"])
        self.assertGreater(serveur.CERTIFICAT_CHARGE["expire_le"],
                           self.charge["expire_le"] + 700 * JOUR)
        # L'ancien dictionnaire n'a pas été touché (MB11) : réaffecté, jamais muté.
        self.assertEqual(self.charge, instantane)

    def test_le_neuf_est_servi_avec_les_adresses_de_l_ancien(self):
        avant = serveur.lire_certificat(self.chemin_certificat)
        self.passer()
        apres = serveur.lire_certificat(self.chemin_certificat)
        self.assertEqual(apres["adresses"], avant["adresses"])
        self.assertEqual(serveur.CERTIFICAT_CHARGE["adresses"], avant["adresses"])

    def test_le_neuf_est_apparie_a_la_cle_et_signe_par_l_autorite(self):
        self.passer()
        x509 = banc_certificat.x509
        neuf = x509.load_pem_x509_certificate(self.octets())
        neuf.verify_directly_issued_by(self.cert_ca)
        self.assertEqual(neuf.public_key().public_numbers(),
                         self.cle.public_key().public_numbers())
        # Un contexte neuf a bien chargé ce couple (sinon l'échange aurait levé).
        self.assertIsInstance(self.faux.contexte_tls, ssl.SSLContext)

    @unittest.skipIf(os.name == "nt", "les modes POSIX n'existent pas sous Windows")
    def test_le_mode_du_fichier_est_celui_de_l_ancien(self):
        os.chmod(self.chemin_certificat, 0o640)
        self.passer()
        self.assertEqual(self.detail(), "resultat=reemis")
        self.assertEqual(os.stat(self.chemin_certificat).st_mode & 0o777, 0o640)

    def test_declencheurs_selon_l_echeance(self):
        # Les jours se comptent par le plancher, comme la page d'état : 31 jours
        # posés donnent 30 « valide », 29 posés donnent 28 « à renouveler ».
        cas = [(31, False, "valide"), (29, True, "a-renouveler"),
               (14, True, "urgent"), (1, True, "urgent"), (-3, True, "expire")]
        for jours, reemis, echeance in cas:
            with self.subTest(jours=jours, echeance=echeance):
                self.lignes.clear()
                self.poser(jours)
                avant = self.octets()
                for nom in ("certificat.precedent.pem", "certificat.neuf.pem"):
                    chemin = os.path.join(self.dossier, nom)
                    if os.path.exists(chemin):
                        os.unlink(chemin)
                self.faux.contexte_tls = self.ancien_contexte
                serveur.RESULTAT_REEMISSION = "aucune"
                self.passer(datetime.datetime.now(UTC))
                if reemis:
                    self.assertEqual(self.detail(), "resultat=reemis")
                    self.assertEqual(self.octets("certificat.precedent.pem"), avant)
                else:
                    # Rien à faire : rien d'écrit, rien d'échangé, rien d'ouvert.
                    self.assertEqual(self.lignes, [])
                    self.assertEqual(serveur.RESULTAT_REEMISSION, "aucune")
                    self.assertRien_ecrit_et_rien_echange(avant)

    def test_une_echeance_inconnue_ne_declenche_rien(self):
        serveur.CERTIFICAT_CHARGE = dict(self.charge, expire_le=None)
        charge = serveur.CERTIFICAT_CHARGE
        avant = self.octets()
        with unittest.mock.patch.object(
                certificat, "lire_cle_autorite",
                side_effect=RuntimeError("ne devait pas être appelée")):
            self.passer()
        self.assertEqual(self.lignes, [])
        self.assertEqual(self.octets(), avant)
        self.assertIs(serveur.CERTIFICAT_CHARGE, charge)
        self.assertIs(self.faux.contexte_tls, self.ancien_contexte)

    def test_une_echeance_lointaine_n_ouvre_pas_la_cle_de_l_autorite(self):
        self.poser(31)
        ouverts = []
        reel = builtins.open

        def espion(chemin, *args, **kwargs):
            ouverts.append(os.fspath(chemin) if isinstance(chemin, (str, bytes, os.PathLike)) else chemin)
            return reel(chemin, *args, **kwargs)

        with unittest.mock.patch.object(builtins, "open", espion):
            self.passer(datetime.datetime.now(UTC))
        self.assertNotIn(self.chemin_cle_autorite, ouverts)
        self.assertEqual(ouverts, [])

    def test_la_cle_de_l_autorite_est_ouverte_une_fois_et_cle_pem_jamais(self):
        ouverts = []
        reel = builtins.open

        def espion(chemin, *args, **kwargs):
            if isinstance(chemin, (str, bytes, os.PathLike)):
                ouverts.append(os.fspath(chemin))
            return reel(chemin, *args, **kwargs)

        with unittest.mock.patch.object(builtins, "open", espion):
            self.passer()
        self.assertEqual(self.detail(), "resultat=reemis")
        self.assertEqual(ouverts.count(self.chemin_cle_autorite), 1)
        self.assertNotIn(self.chemin_cle, ouverts)

    # --- l'adresse ne décide rien (D2) --------------------------------------

    def test_adresse_changee_et_echeance_valide_aucune_tentative(self):
        self.poser(31)
        avant = self.octets()
        with unittest.mock.patch.object(
                serveur, "verdict_adresse", return_value="adresse changée"), \
                unittest.mock.patch.object(serveur, "adresse_portee", return_value=False), \
                unittest.mock.patch.object(
                    certificat, "lire_cle_autorite",
                    side_effect=RuntimeError("ne devait pas être appelée")):
            self.passer(datetime.datetime.now(UTC))
        self.assertEqual(self.lignes, [])
        self.assertEqual(self.octets(), avant)
        self.assertIs(self.faux.contexte_tls, self.ancien_contexte)

    def test_adresse_changee_et_a_renouveler_tentative_au_san_inchange(self):
        self.poser(20)
        avant = serveur.lire_certificat(self.chemin_certificat)
        for nom in ("verdict_adresse", "adresse_portee"):
            self.assertTrue(callable(getattr(serveur, nom)))
        with unittest.mock.patch.object(
                serveur, "verdict_adresse", return_value="adresse changée"), \
                unittest.mock.patch.object(serveur, "adresse_portee", return_value=False):
            self.passer(datetime.datetime.now(UTC))
        self.assertEqual(self.detail(), "resultat=reemis")
        self.assertEqual(serveur.lire_certificat(self.chemin_certificat)["adresses"],
                         avant["adresses"])

    def test_la_decision_ne_touche_pas_a_l_adresse_meme_si_elle_leve(self):
        def piege(*args, **kwargs):
            raise RuntimeError("l'adresse ne doit pas être consultée")

        with unittest.mock.patch.object(serveur, "verdict_adresse", piege), \
                unittest.mock.patch.object(serveur, "adresse_portee", piege), \
                unittest.mock.patch.object(serveur, "etat_certificat", piege):
            self.passer()
        self.assertEqual(self.detail(), "resultat=reemis")

    # --- les étapes d'échec -------------------------------------------------

    def test_fichier_change_en_entree(self):
        # Régénéré à la main depuis le démarrage : un autre certificat valide.
        autre = banc_certificat.ancien_certificat(
            self.cle_ca, self.cert_ca, self.cle, jours_restants=9)
        self.ecrire("certificat.pem", autre.public_bytes(
            banc_certificat.serialization.Encoding.PEM))
        avant = self.octets()
        with unittest.mock.patch.object(
                certificat, "lire_cle_autorite",
                side_effect=RuntimeError("la clé ne doit pas être lue")):
            self.passer()
        self.assertEchec("fichier-change", avant)

    def test_fichier_change_entre_l_oracle_et_la_bascule(self):
        autre = banc_certificat.ancien_certificat(
            self.cle_ca, self.cert_ca, self.cle, jours_restants=9)
        autre_pem = autre.public_bytes(banc_certificat.serialization.Encoding.PEM)
        reel = certificat.verifier_par_ssl

        def oracle_puis_regeneration(*args, **kwargs):
            reel(*args, **kwargs)
            # generer_autorite.py lancé à la main pendant la réémission.
            with open(self.chemin_certificat, "wb") as f:
                f.write(autre_pem)

        with unittest.mock.patch.object(
                certificat, "verifier_par_ssl", oracle_puis_regeneration):
            self.passer()
        # Rien n'est écrasé : le fichier est celui que la main a posé.
        self.assertEchec("fichier-change", autre_pem)

    def test_horloge_invraisemblable(self):
        expire_le = self.charge["expire_le"]
        # Au-delà d'un an après l'expiration : refus.
        self.passer(expire_le + (serveur.JOURS_HORLOGE_INVRAISEMBLABLE + 1) * JOUR)
        self.assertEchec("horloge", self.octets_initiaux)
        # En deçà de la limite, la réémission a lieu. L'oracle, qui juge sur
        # l'heure réelle du PC, ne verrait pas ce certificat « du futur » : on
        # l'écarte, c'est la décision que ce test éprouve.
        self.lignes.clear()
        with unittest.mock.patch.object(certificat, "verifier_par_ssl"):
            self.passer(expire_le + (serveur.JOURS_HORLOGE_INVRAISEMBLABLE - 1) * JOUR)
        self.assertEqual(self.detail(), "resultat=reemis")

    def test_module_absent(self):
        with unittest.mock.patch.dict(sys.modules, {"certificat": None}):
            self.passer()
        self.assertEchec("module", self.octets_initiaux)

    def test_module_casse_a_l_import(self):
        # Un module qui lève autre chose qu'ImportError à l'import (une erreur de
        # syntaxe) : même étape. Il vit dans un dossier jetable, en tête du chemin.
        casse = os.path.join(self.dossier, "module-casse")
        os.mkdir(casse)
        with open(os.path.join(casse, "certificat.py"), "w") as f:
            f.write("def (:\n")
        with unittest.mock.patch.dict(sys.modules), \
                unittest.mock.patch.object(sys, "path", [casse] + sys.path):
            sys.modules.pop("certificat", None)
            self.passer()
        self.assertIs(sys.modules["certificat"], certificat)
        self.assertEchec("module", self.octets_initiaux)

    def test_lecture_d_une_chaine_de_deux_certificats(self):
        deux = self.octets() * 2
        self.ecrire("certificat.pem", deux)
        # Ce que le serveur avait chargé : le certificat seul, avec l'empreinte
        # du fichier tel qu'il est maintenant (la chaîne), pour passer l'étape 5.
        self.charge = dict(self.charge, empreinte=serveur.empreinte_certificat(
            self.chemin_certificat))
        serveur.CERTIFICAT_CHARGE = self.charge
        self.passer()
        self.assertEchec("lecture", deux)

    def test_autorite_illisible(self):
        os.unlink(self.chemin_autorite)
        self.passer()
        self.assertEchec("autorite", self.octets_initiaux)

    def test_autorite_dont_le_nom_n_est_pas_celui_de_l_emetteur(self):
        _, autre = banc_certificat.autorite("Autre autorité")
        self.ecrire("autorite.crt", autre.public_bytes(
            banc_certificat.serialization.Encoding.PEM))
        self.passer()
        self.assertEchec("autorite", self.octets_initiaux)

    def test_cle_de_l_autorite_absente_ou_etrangere(self):
        os.unlink(self.chemin_cle_autorite)
        self.passer()
        self.assertEchec("cle-autorite", self.octets_initiaux)
        self.lignes.clear()
        autre_cle, _ = banc_certificat.autorite("Autre autorité")
        self.ecrire("autorite-cle.pem", banc_certificat.pem_de_cle(autre_cle))
        self.passer()
        self.assertEchec("cle-autorite", self.octets_initiaux)

    def test_signature_refusee(self):
        reel = certificat._exponentiation_privee
        with unittest.mock.patch.object(
                certificat, "_exponentiation_privee",
                lambda x, d, n: reel(x, d, n) + 1):
            self.passer()
        self.assertEchec("signature", self.octets_initiaux)

    def test_oracle_en_echec(self):
        for erreur in (certificat.ReemissionRefusee("verification"),
                       RuntimeError("n'importe quelle faute de l'oracle")):
            with self.subTest(erreur=type(erreur).__name__):
                self.lignes.clear()
                with unittest.mock.patch.object(
                        certificat, "verifier_par_ssl", side_effect=erreur):
                    self.passer()
                self.assertEchec("verification", self.octets_initiaux)

    def test_l_oracle_est_appele_avec_la_vraie_cle_la_fabrique_unique_et_le_der(self):
        appels = []
        reel = certificat.verifier_par_ssl

        def espion(chemin_certificat, chemin_cle, chemin_autorite, fabrique, der):
            appels.append((chemin_certificat, chemin_cle, chemin_autorite,
                           fabrique, der))
            return reel(chemin_certificat, chemin_cle, chemin_autorite, fabrique, der)

        with unittest.mock.patch.object(certificat, "verifier_par_ssl", espion):
            self.passer()
        self.assertEqual(self.detail(), "resultat=reemis")
        self.assertEqual(len(appels), 1)
        neuf, cle, autorite, fabrique, der = appels[0]
        self.assertEqual(neuf, os.path.join(self.dossier, "certificat.neuf.pem"))
        self.assertEqual(cle, self.chemin_cle)
        self.assertEqual(autorite, self.chemin_autorite)
        self.assertIs(fabrique, serveur.fabriquer_contexte_tls)
        self.assertEqual(ssl.DER_cert_to_PEM_cert(der).encode("ascii"),
                         self.octets())

    def test_ecriture_du_remplacement_refusee(self):
        reel = os.replace

        def refuse_le_certificat(source, destination):
            if os.path.abspath(destination) == os.path.abspath(self.chemin_certificat):
                raise OSError("remplacement refusé : /chemin/secret 192.0.2.5")
            return reel(source, destination)

        with unittest.mock.patch.object(serveur.os, "replace", refuse_le_certificat):
            self.passer()
        self.assertEchec("ecriture", self.octets_initiaux, precedent_attendu=True)
        # Le texte de l'erreur n'est nulle part dans ce qui est écrit.
        self.assertNotIn("secret", self.lignes[0][1])

    def test_ecriture_de_la_copie_precedente_refusee(self):
        with unittest.mock.patch.object(
                serveur, "ecrire_atomiquement_patient",
                side_effect=OSError("disque plein")):
            self.passer()
        self.assertEchec("ecriture", self.octets_initiaux)

    def test_ecriture_du_fichier_neuf_refusee(self):
        with unittest.mock.patch.object(
                serveur, "_ecrire_certificat_neuf",
                side_effect=OSError("accès refusé")):
            self.passer()
        self.assertEchec("ecriture", self.octets_initiaux)

    def test_un_remplacement_refuse_puis_accepte_est_repris(self):
        reel = os.replace
        refus = []

        def deux_refus(source, destination):
            if (os.path.abspath(destination) == os.path.abspath(self.chemin_certificat)
                    and len(refus) < 2):
                refus.append(destination)
                raise PermissionError("tenu par un antivirus")
            return reel(source, destination)

        with unittest.mock.patch.object(serveur.os, "replace", deux_refus), \
                unittest.mock.patch.object(serveur.time, "sleep"):
            self.passer()
        self.assertEqual(len(refus), 2)
        self.assertEqual(self.detail(), "resultat=reemis")

    def test_rechargement_refuse_apres_la_bascule_disque(self):
        # Le disque d'abord : le neuf est en place, la mémoire garde l'ancien, et le
        # prochain démarrage charge le fichier neuf (le repli).
        reel = serveur.fabriquer_contexte_tls
        appels = []

        def refuse_au_rechargement(certificat_pem, cle):
            appels.append(certificat_pem)
            if os.path.abspath(certificat_pem) == os.path.abspath(self.chemin_certificat):
                raise ssl.SSLError("rechargement refusé : /chemin/secret")
            return reel(certificat_pem, cle)

        with unittest.mock.patch.object(
                serveur, "fabriquer_contexte_tls", refuse_au_rechargement):
            self.passer()
        self.assertEqual(self.detail(), "resultat=echec etape=rechargement")
        self.assertEqual(serveur.RESULTAT_REEMISSION, "echec")
        self.assertNotEqual(self.octets(), self.octets_initiaux)
        self.assertEqual(self.octets("certificat.precedent.pem"), self.octets_initiaux)
        self.assertIs(self.faux.contexte_tls, self.ancien_contexte)
        self.assertIs(serveur.CERTIFICAT_CHARGE, self.charge)
        self.assertNotIn("certificat.neuf.pem", self.fichiers())
        # Le fichier posé sur le disque est, lui, un certificat que le serveur peut
        # charger au prochain démarrage.
        reel(self.chemin_certificat, self.chemin_cle)

    # --- R4 (C3-T3c) : un fichier posé par nous et non rechargé est rechargé ----

    def refuser_le_rechargement(self):
        """Une fabrique de contexte qui refuse le certificat DU SERVEUR (l'oracle,
        qui charge le neuf à son propre nom, passe)."""
        reel = serveur.fabriquer_contexte_tls

        def refuse(certificat_pem, cle):
            if os.path.abspath(certificat_pem) == os.path.abspath(self.chemin_certificat):
                raise ssl.SSLError("rechargement refusé : /chemin/secret")
            return reel(certificat_pem, cle)

        return unittest.mock.patch.object(serveur, "fabriquer_contexte_tls", refuse)

    def interdire_signature(self):
        """Ni signature ni ouverture de la clé de l'autorité : le rechargement n'en
        a pas besoin."""
        return (unittest.mock.patch.object(
                    certificat, "reemettre", side_effect=RuntimeError("signé")),
                unittest.mock.patch.object(
                    certificat, "lire_cle_autorite",
                    side_effect=RuntimeError("la clé ne doit pas être lue")))

    def test_apres_un_echec_de_rechargement_le_passage_suivant_recharge(self):
        with self.refuser_le_rechargement():
            self.passer()
        self.assertEqual(self.detail(), "resultat=echec etape=rechargement")
        neuf = self.octets()
        self.assertNotEqual(neuf, self.octets_initiaux)
        self.assertIs(serveur.CERTIFICAT_CHARGE, self.charge)
        # Le passage suivant, fabrique réelle : rien n'est signé, la clé n'est pas
        # ouverte, le fichier posé est rechargé.
        signature, cle = self.interdire_signature()
        with signature as signature, cle as cle:
            self.passer()
        signature.assert_not_called()
        cle.assert_not_called()
        self.assertEqual([d for _, d in self.lignes],
                         ["resultat=echec etape=rechargement", "resultat=reemis"])
        self.assertEqual(serveur.RESULTAT_REEMISSION, "reemis")
        self.assertIsNot(self.faux.contexte_tls, self.ancien_contexte)
        self.assertIsInstance(self.faux.contexte_tls, ssl.SSLContext)
        self.assertIsNot(serveur.CERTIFICAT_CHARGE, self.charge)
        self.assertEqual(serveur.CERTIFICAT_CHARGE["empreinte"],
                         serveur.empreinte_certificat(self.chemin_certificat))
        self.assertGreater(serveur.CERTIFICAT_CHARGE["expire_le"],
                           self.charge["expire_le"] + 700 * JOUR)
        # Le disque n'a pas bougé : le neuf, et l'original octet pour octet.
        self.assertEqual(self.octets(), neuf)
        self.assertEqual(self.octets("certificat.precedent.pem"), self.octets_initiaux)
        # Et c'est fini : le passage d'après n'a plus rien à faire.
        self.passer()
        self.assertEqual(len(self.lignes), 2)

    def test_un_rechargement_qui_echoue_encore_dit_rechargement(self):
        with self.refuser_le_rechargement():
            self.passer()
            neuf = self.octets()
            self.passer()
            self.passer()
        self.assertEqual([d for _, d in self.lignes],
                         ["resultat=echec etape=rechargement"] * 3)
        self.assertEqual(serveur.RESULTAT_REEMISSION, "echec")
        self.assertEqual(self.octets(), neuf)
        self.assertEqual(self.octets("certificat.precedent.pem"), self.octets_initiaux)
        self.assertIs(self.faux.contexte_tls, self.ancien_contexte)
        self.assertIs(serveur.CERTIFICAT_CHARGE, self.charge)

    def test_apres_un_echec_de_rechargement_un_fichier_remplace_dit_fichier_change(self):
        # La frontière de R4 : seul le fichier que CE processus a posé est rechargé.
        # Régénéré à la main depuis, c'est un autre fichier, jamais chargé sans
        # examen : le chemin ordinaire le refuse, et n'y touche pas.
        with self.refuser_le_rechargement():
            self.passer()
        self.assertEqual(self.detail(), "resultat=echec etape=rechargement")
        autre = banc_certificat.ancien_certificat(
            self.cle_ca, self.cert_ca, self.cle, jours_restants=9)
        autre_pem = autre.public_bytes(banc_certificat.serialization.Encoding.PEM)
        self.ecrire("certificat.pem", autre_pem)
        precedent = self.octets("certificat.precedent.pem")
        self.lignes.clear()
        signature, cle = self.interdire_signature()
        with signature, cle:
            self.passer()
        self.assertEqual(self.detail(), "resultat=echec etape=fichier-change")
        self.assertEqual(self.octets(), autre_pem)
        self.assertEqual(self.octets("certificat.precedent.pem"), precedent)
        self.assertIs(self.faux.contexte_tls, self.ancien_contexte)
        self.assertIs(serveur.CERTIFICAT_CHARGE, self.charge)

    def test_un_fichier_pose_par_un_tiers_apres_la_bascule_n_est_jamais_recharge(self):
        # D-C3 : CERTIFICAT_POSE est l'empreinte de ce que CE processus a fabriqué
        # (`der_neuf`), jamais celle du disque relue après la bascule. Un autre
        # certificat posé dans la fenêtre entre `os.replace` et la fin du passage ne
        # doit pas être reconnu comme « le nôtre » : il suit le chemin ordinaire.
        autre = banc_certificat.ancien_certificat(
            self.cle_ca, self.cert_ca, self.cle, jours_restants=9)
        autre_pem = autre.public_bytes(banc_certificat.serialization.Encoding.PEM)
        reel = serveur._remplacer_patient

        def remplacer_puis_ecraser(source, destination):
            reel(source, destination)
            with open(self.chemin_certificat, "wb") as f:
                f.write(autre_pem)

        with unittest.mock.patch.object(
                serveur, "_remplacer_patient", remplacer_puis_ecraser), \
                self.refuser_le_rechargement():
            self.passer()
        self.assertEqual(self.detail(), "resultat=echec etape=rechargement")
        self.lignes.clear()
        signature, cle = self.interdire_signature()
        with signature, cle:
            self.passer()
        self.assertEqual(self.detail(), "resultat=echec etape=fichier-change")
        self.assertEqual(self.octets(), autre_pem)
        self.assertIs(self.faux.contexte_tls, self.ancien_contexte)
        self.assertIs(serveur.CERTIFICAT_CHARGE, self.charge)

    def test_le_rechargement_est_retente_meme_si_l_echeance_est_devenue_valide(self):
        # « Pas encore valide » : le premier passage réémet, le rechargement échoue.
        # Quand l'horloge a rejoint le début du certificat SERVI (l'ancien), le
        # second déclencheur est faux et l'échéance dit « valide » : sans le
        # rechargement placé AVANT la décision, il ne serait plus jamais retenté.
        self.poser_pas_encore_valide(debut_jours=400, jours_restants=1200)
        reelle = datetime.datetime.now(UTC)
        with self.refuser_le_rechargement():
            self.passer(reelle)
        self.assertEqual(self.detail(), "resultat=echec etape=rechargement")
        plus_tard = reelle + 401 * JOUR
        self.assertEqual(serveur.echeance_certificat(
            self.charge["expire_le"], plus_tard)[0], "valide")
        self.assertLessEqual(self.charge["valide_depuis"], plus_tard)
        signature, cle = self.interdire_signature()
        with signature, cle:
            self.passer(plus_tard)
        self.assertEqual([d for _, d in self.lignes],
                         ["resultat=echec etape=rechargement", "resultat=reemis"])
        self.assertIsNot(self.faux.contexte_tls, self.ancien_contexte)
        self.assertEqual(serveur.CERTIFICAT_CHARGE["empreinte"],
                         serveur.empreinte_certificat(self.chemin_certificat))

    def test_sans_reemission_le_rechargement_n_est_pas_retente(self):
        # Interrupteur à `false` : REEMISSION vaut None, rien n'est retenté, quoi
        # que CERTIFICAT_POSE contienne (retour arrière n°1 du contrat §11).
        with self.refuser_le_rechargement():
            self.passer()
        self.lignes.clear()
        self.assertIsNotNone(serveur.CERTIFICAT_POSE)
        with unittest.mock.patch.object(serveur, "REEMISSION", None):
            self.passer()
        self.assertEqual(self.lignes, [])
        self.assertIs(self.faux.contexte_tls, self.ancien_contexte)
        self.assertIs(serveur.CERTIFICAT_CHARGE, self.charge)

    def test_exception_imprevue_devient_inattendue_sans_son_texte(self):
        with unittest.mock.patch.object(
                certificat, "reemettre",
                side_effect=RuntimeError("secret /chemin/privé 192.0.2.99 patient")):
            self.passer()
        self.assertEchec("inattendue", self.octets_initiaux)
        self.assertNotIn("secret", self.lignes[0][1])
        self.assertNotIn("192.0.2.99", self.lignes[0][1])

    def test_une_exception_hors_des_etapes_nommees_devient_inattendue(self):
        # Les `except` des étapes ne voient pas tout : une faute dans la décision,
        # la lecture de l'empreinte ou un OSError de lecture, ou une exception qui
        # n'est ni OSError ni ValueError à l'écriture, remonte jusqu'au dernier
        # filet de reemettre_si_due. Il ne doit laisser passer que le jeton fermé,
        # jamais le texte de l'exception (MB9).
        texte = "secret /chemin/privé 192.0.2.99 patient"
        sources = [
            (serveur, "empreinte_certificat"), (serveur, "echeance_certificat"),
            (serveur, "_ecrire_certificat_neuf")]
        for module, nom in sources:
            with self.subTest(source=nom):
                self.lignes.clear()
                serveur.RESULTAT_REEMISSION = "aucune"
                with unittest.mock.patch.object(
                        module, nom, side_effect=RuntimeError(texte)):
                    self.passer()
                self.assertEqual(self.detail(), "resultat=echec etape=inattendue")
                self.assertEqual(serveur.RESULTAT_REEMISSION, "echec")
                self.assertNotIn("secret", self.lignes[0][1])
                self.assertNotIn("192.0.2.99", self.lignes[0][1])
                self.assertEqual(self.octets(), self.octets_initiaux)
                self.assertIs(self.faux.contexte_tls, self.ancien_contexte)
                self.assertNotIn("certificat.neuf.pem", self.fichiers())

    def test_une_etape_hors_vocabulaire_devient_inattendue(self):
        class Refus(Exception):
            etape = "n'importe-quoi : /chemin/secret"

        with unittest.mock.patch.object(
                certificat, "reemettre", side_effect=Refus()):
            self.passer()
        self.assertEchec("inattendue", self.octets_initiaux)

    def test_reemettre_si_due_ne_leve_jamais(self):
        for faute in (RuntimeError, OSError, ValueError, KeyError, MemoryError):
            with self.subTest(faute=faute.__name__):
                self.lignes.clear()
                with unittest.mock.patch.object(
                        certificat, "lire_cle_autorite", side_effect=faute("x")):
                    self.passer()
                self.assertEqual(self.detail(), "resultat=echec etape=inattendue")

    # --- ordre et références ------------------------------------------------

    def test_le_disque_d_abord_la_memoire_ensuite(self):
        evenements = []
        reel_replace = os.replace
        reel_fabrique = serveur.fabriquer_contexte_tls

        def replace(source, destination):
            if os.path.abspath(destination) == os.path.abspath(self.chemin_certificat):
                evenements.append(("replace", self.faux.contexte_tls is
                                   self.ancien_contexte))
            return reel_replace(source, destination)

        def fabrique(certificat_pem, cle):
            if os.path.abspath(certificat_pem) == os.path.abspath(self.chemin_certificat):
                # La fabrique du rechargement lit le fichier : il doit déjà être
                # le neuf, donc différent de l'ancien.
                evenements.append(("fabrique", self.octets() != self.octets_initiaux))
            return reel_fabrique(certificat_pem, cle)

        with unittest.mock.patch.object(serveur.os, "replace", replace), \
                unittest.mock.patch.object(serveur, "fabriquer_contexte_tls", fabrique):
            self.passer()
        self.assertEqual(self.detail(), "resultat=reemis")
        # Au moment du remplacement, la mémoire est encore l'ancienne ; au
        # rechargement, le disque est déjà le neuf.
        self.assertEqual(evenements, [("replace", True), ("fabrique", True)])

    def test_la_cle_de_l_autorite_n_est_plus_referencee_apres_l_appel(self):
        suivies = []

        class CleSuivie(certificat.CleRSA):
            """Une sous-classe sans __slots__ : elle accepte une référence faible."""

        reel = certificat.lire_cle_autorite

        def lire_suivie(chemin):
            cle = reel(chemin)
            suivie = CleSuivie(cle.n, cle.e, cle.d)
            suivies.append(weakref.ref(suivie))
            return suivie

        # Le moment qui compte n'est pas le retour de la fonction (où tout local
        # disparaît de toute façon) mais ce qui suit la signature : l'oracle, les
        # écritures, le rechargement durent des secondes. À l'appel de l'oracle, la
        # clé doit déjà être libérée.
        vivante_pendant_l_oracle = []
        oracle = certificat.verifier_par_ssl

        def oracle_espion(*args, **kwargs):
            gc.collect()
            vivante_pendant_l_oracle.append(suivies[0]() is not None)
            return oracle(*args, **kwargs)

        with unittest.mock.patch.object(certificat, "lire_cle_autorite", lire_suivie), \
                unittest.mock.patch.object(certificat, "verifier_par_ssl", oracle_espion):
            self.passer()
            self.assertEqual(self.detail(), "resultat=reemis")
            self.assertEqual(vivante_pendant_l_oracle, [False])
            gc.collect()
            self.assertEqual(len(suivies), 1)
            self.assertIsNone(suivies[0]())

            # Même quand la signature échoue : la référence est supprimée. Une
            # fonction et non un Mock, qui garderait ses arguments, clé comprise.
            def echoue(*args, **kwargs):
                raise RuntimeError("x")

            self.lignes.clear()
            self.poser(7)
            with unittest.mock.patch.object(certificat, "reemettre", echoue):
                self.passer(datetime.datetime.now(UTC))
            gc.collect()
            self.assertEqual(len(suivies), 2)
            self.assertIsNone(suivies[1]())

    def test_aucune_cle_n_est_ecrite(self):
        self.passer()
        for racine, _, fichiers in os.walk(self.dossier):
            for nom in fichiers:
                if nom in ("cle.pem", "autorite-cle.pem"):
                    continue
                with open(os.path.join(racine, nom), "rb") as f:
                    self.assertNotIn(b"PRIVATE KEY", f.read(), nom)

    def test_le_neuf_est_efface_dans_tous_les_echecs(self):
        # Le fichier .neuf.pem existe pendant l'oracle, puis disparaît quoi qu'il
        # arrive : réussite, oracle refusé, remplacement refusé.
        vu_pendant_l_oracle = []

        def oracle(chemin, *args, **kwargs):
            vu_pendant_l_oracle.append(os.path.exists(chemin))
            raise certificat.ReemissionRefusee("verification")

        with unittest.mock.patch.object(certificat, "verifier_par_ssl", oracle):
            self.passer()
        self.assertEqual(vu_pendant_l_oracle, [True])
        self.assertNotIn("certificat.neuf.pem", self.fichiers())

    # --- horloge corrigée : « pas encore valide » (audit C3-T2b) -------------

    def poser_pas_encore_valide(self, debut_jours=400, jours_restants=1200):
        """Un certificat de la même autorité et de la même clé qui ne commence que
        dans `debut_jours` jours : ce que laisse une réémission faite pendant que
        l'horloge du PC avançait, une fois l'heure corrigée."""
        self.ancien = banc_certificat.ancien_certificat(
            self.cle_ca, self.cert_ca, self.cle, jours_restants=jours_restants,
            debut_jours=debut_jours)
        self.der_ancien = banc_certificat.der_de(self.ancien)
        self.ecrire("certificat.pem", self.ancien.public_bytes(
            banc_certificat.serialization.Encoding.PEM))
        self.recharger()

    def test_un_certificat_pas_encore_valide_est_reemis_une_fois_l_heure_corrigee(self):
        self.poser_pas_encore_valide()
        # L'échéance, elle, dit « valide » : seul le début déclenche.
        self.assertEqual(serveur.echeance_certificat(
            self.charge["expire_le"], datetime.datetime.now(UTC))[0], "valide")
        self.assertGreater(self.charge["valide_depuis"],
                           datetime.datetime.now(UTC) + 300 * JOUR)
        avant = self.octets()
        adresses = serveur.lire_certificat(self.chemin_certificat)["adresses"]
        self.passer(datetime.datetime.now(UTC))
        self.assertEqual(self.detail(), "resultat=reemis")
        self.assertEqual(self.octets("certificat.precedent.pem"), avant)
        self.assertIsNot(self.faux.contexte_tls, self.ancien_contexte)
        # SAN inchangé, et le certificat servi commence maintenant, plus aujourd'hui
        # dans quatorze mois.
        apres = serveur.lire_certificat(self.chemin_certificat)
        self.assertEqual(apres["adresses"], adresses)
        x509 = banc_certificat.x509
        neuf = x509.load_pem_x509_certificate(self.octets())
        self.assertLess(neuf.not_valid_before_utc, datetime.datetime.now(UTC))
        self.assertEqual(serveur.CERTIFICAT_CHARGE["valide_depuis"],
                         neuf.not_valid_before_utc)
        self.assertLess(serveur.CERTIFICAT_CHARGE["valide_depuis"],
                        datetime.datetime.now(UTC))

    def test_la_reemission_pour_pas_encore_valide_ne_se_repete_pas(self):
        # Sans la relecture du début après la réémission, le dictionnaire chargé
        # garderait l'ancienne date future et chaque passage réémettrait.
        self.poser_pas_encore_valide()
        self.passer(datetime.datetime.now(UTC))
        self.assertEqual(self.detail(), "resultat=reemis")
        octets = self.octets()
        self.passer(datetime.datetime.now(UTC))
        self.assertEqual(len(self.lignes), 1)
        self.assertEqual(self.octets(), octets)

    def test_un_certificat_deja_commence_et_valide_ne_declenche_rien(self):
        # Témoin des deux tests ci-dessus : même certificat, début dans le passé.
        self.poser_pas_encore_valide(debut_jours=-30)
        self.assertLess(self.charge["valide_depuis"], datetime.datetime.now(UTC))
        avant = self.octets()
        with unittest.mock.patch.object(
                certificat, "lire_cle_autorite",
                side_effect=RuntimeError("ne devait pas être appelée")):
            self.passer(datetime.datetime.now(UTC))
        self.assertEqual(self.lignes, [])
        self.assertRien_ecrit_et_rien_echange(avant)

    def test_le_debut_absent_ne_declenche_rien(self):
        # Un état chargé sans « valide_depuis » (illisible, ou posé par un autre
        # code) : l'échéance seule décide, comme avant.
        self.poser_pas_encore_valide()
        serveur.CERTIFICAT_CHARGE = dict(self.charge, valide_depuis=None)
        self.charge = serveur.CERTIFICAT_CHARGE
        avant = self.octets()
        self.passer(datetime.datetime.now(UTC))
        self.assertEqual(self.lignes, [])
        self.assertRien_ecrit_et_rien_echange(avant)

    def test_une_echeance_inconnue_ne_declenche_pas_meme_pas_encore_valide(self):
        self.poser_pas_encore_valide()
        serveur.CERTIFICAT_CHARGE = dict(self.charge, expire_le=None)
        self.charge = serveur.CERTIFICAT_CHARGE
        avant = self.octets()
        self.passer(datetime.datetime.now(UTC))
        self.assertEqual(self.lignes, [])
        self.assertRien_ecrit_et_rien_echange(avant)

    def test_une_horloge_revenue_avant_l_autorite_ne_fait_rien_d_irreparable(self):
        # La pile du BIOS a rendu l'horloge à 2019 : le certificat, lui, commence
        # « dans le futur » de ce PC. Le réémettre à cette heure produirait un
        # certificat de 2019 à 2021, expiré dès que l'heure est corrigée : refusé.
        avant = self.octets()
        self.passer(datetime.datetime(2019, 6, 1, 12, tzinfo=UTC))
        self.assertEchec("horloge", avant)

    def test_une_horloge_revenue_avant_l_autorite_n_ouvre_pas_la_cle(self):
        # R1 (C3-T3c) : le refus se décide sur autorite.crt seul. La clé de
        # l'autorité signe la confiance de la tablette : une pile de BIOS morte ne
        # doit pas la faire ouvrir quatre fois par jour pour rien.
        ouverts = []
        reel = builtins.open

        def espion(chemin, *args, **kwargs):
            if isinstance(chemin, (str, bytes, os.PathLike)):
                ouverts.append(os.fspath(chemin))
            return reel(chemin, *args, **kwargs)

        avant = self.octets()
        with unittest.mock.patch.object(builtins, "open", espion), \
                unittest.mock.patch.object(
                    certificat, "lire_cle_autorite",
                    side_effect=RuntimeError("la clé ne doit pas être ouverte")):
            self.passer(datetime.datetime(2019, 6, 1, 12, tzinfo=UTC))
        self.assertEchec("horloge", avant)
        self.assertNotIn(self.chemin_cle_autorite, ouverts)
        # Témoin : l'autorité, elle, a bien été lue (la décision vient d'elle).
        self.assertIn(self.chemin_autorite, ouverts)

    def test_un_recul_de_plus_de_trois_ans_fabrique_un_certificat_que_la_garde_refuse(self):
        # R2 (C3-T3c), caractérisation : le résiduel ASSUMÉ, décrit au guide
        # (`horloge`) et au contrat §7 D-C2. Un certificat servi commencé il y a 100
        # jours, un passage à une horloge reculée de 1 300 jours : « pas encore
        # valide », donc réémis, pour 825 jours à partir de CETTE date-là. Revenue à
        # l'heure juste, le certificat neuf a expiré depuis 476 jours, plus que
        # la limite de la garde : `horloge` à chaque passage. Ce test rougit si la
        # garde, son seuil ou le déclencheur changent sans que le guide suive.
        self.poser_pas_encore_valide(debut_jours=-100, jours_restants=725)
        reelle = datetime.datetime.now(UTC)
        avant = self.octets()
        # L'oracle juge sur l'heure réelle du PC : il refuserait ce certificat « du
        # passé ». C'est la décision que ce test éprouve, pas l'oracle.
        with unittest.mock.patch.object(certificat, "verifier_par_ssl"):
            self.passer(reelle - 1300 * JOUR)
        self.assertEqual(self.detail(), "resultat=reemis")
        neuf = self.octets()
        self.assertNotEqual(neuf, avant)
        self.assertLess(serveur.CERTIFICAT_CHARGE["expire_le"], reelle - 365 * JOUR)
        # L'heure juste : refus, disque intact, mémoire intacte.
        self.lignes.clear()
        contexte = self.faux.contexte_tls
        charge = serveur.CERTIFICAT_CHARGE
        self.passer(reelle)
        self.assertEqual(self.detail(), "resultat=echec etape=horloge")
        self.assertEqual(self.octets(), neuf)
        self.assertEqual(self.octets("certificat.precedent.pem"), avant)
        self.assertIs(self.faux.contexte_tls, contexte)
        self.assertIs(serveur.CERTIFICAT_CHARGE, charge)
        self.assertNotIn("certificat.neuf.pem", self.fichiers())

    def test_lire_debut_certificat_est_total_et_exact(self):
        self.assertEqual(
            serveur.lire_debut_certificat(self.chemin_certificat),
            self.ancien.not_valid_before_utc.replace(microsecond=0))
        for contenu in ("", "pas un certificat\n", self.octets().decode() * 2):
            chemin = self.ecrire("autre.pem", contenu)
            with self.subTest(contenu=contenu[:20]):
                self.assertIsNone(serveur.lire_debut_certificat(chemin))
        self.assertIsNone(serveur.lire_debut_certificat(
            os.path.join(self.dossier, "absent.pem")))

    def test_le_chargeur_unique_porte_les_quatre_informations(self):
        charge = serveur.charger_certificat(self.chemin_certificat)
        self.assertEqual(set(charge), {"expire_le", "adresses", "valide_depuis",
                                       "empreinte"})
        vide = serveur.charger_certificat(os.path.join(self.dossier, "absent.pem"))
        self.assertIsNone(vide["expire_le"])
        self.assertIsNone(vide["valide_depuis"])
        self.assertEqual(vide["empreinte"], "indisponible")

    def corpus_de_certificats(self):
        """Les fichiers que `charger_certificat` doit lire comme les trois lecteurs :
        un certificat valide, et tout ce qui peut le remplacer sur un disque."""
        valide = self.octets().decode("ascii")
        entete = "-----BEGIN CERTIFICATE-----\n"
        pied = "-----END CERTIFICATE-----\n"
        return [
            ("valide", self.chemin_certificat),
            ("absent", os.path.join(self.dossier, "absent.pem")),
            ("vide", self.ecrire("vide.pem", "")),
            ("non-ascii", self.ecrire("accents.pem", "certificat é à ü\n")),
            ("der-hostile", self.ecrire(
                "hostile.pem", entete + "AAAAAAAAAAAAAAAA\n" + pied)),
            ("der-tronque", self.ecrire(
                "tronque.pem", entete + "MAMCAQE=\n" + pied)),
            ("deux-certificats", self.ecrire("deux.pem", valide * 2)),
            ("pas-un-pem", self.ecrire("texte.pem", "pas un certificat\n")),
        ]

    def test_charger_certificat_ouvre_le_fichier_une_fois(self):
        # R5 (C3-T3c) : trois ouvertures du même fichier pouvaient, en théorie,
        # donner un état chargé hybride (un remplacement entre deux lectures).
        ouverts = []
        reel = builtins.open

        def espion(chemin, *args, **kwargs):
            if isinstance(chemin, (str, bytes, os.PathLike)):
                ouverts.append(os.fspath(chemin))
            return reel(chemin, *args, **kwargs)

        for nom, chemin in self.corpus_de_certificats():
            with self.subTest(cas=nom):
                del ouverts[:]
                with unittest.mock.patch.object(builtins, "open", espion):
                    serveur.charger_certificat(chemin)
                self.assertEqual(ouverts.count(chemin), 1, ouverts)

    def test_charger_certificat_equivaut_aux_trois_lecteurs(self):
        corpus = self.corpus_de_certificats()
        self.assertGreaterEqual(len(corpus), 6)
        for nom, chemin in corpus:
            with self.subTest(cas=nom):
                attendu = dict(
                    serveur.lire_certificat(chemin),
                    valide_depuis=serveur.lire_debut_certificat(chemin),
                    empreinte=serveur.empreinte_certificat(chemin))
                self.assertEqual(serveur.charger_certificat(chemin), attendu)
        # Ancrage : le corpus contient bien les trois sortes de retour, sans quoi
        # l'égalité ne prouverait rien (valide, vide + « indisponible », et un DER
        # hostile dont seule l'empreinte est lisible).
        charges = {nom: serveur.charger_certificat(chemin) for nom, chemin in corpus}
        self.assertIsNotNone(charges["valide"]["expire_le"])
        self.assertEqual(charges["absent"]["empreinte"], "indisponible")
        self.assertIsNone(charges["der-hostile"]["expire_le"])
        self.assertNotEqual(charges["der-hostile"]["empreinte"], "indisponible")

    # --- le temporaire n'est jamais ouvert à travers un lien -----------------

    def lier(self, nom, cible):
        try:
            os.symlink(cible, os.path.join(self.dossier, nom))
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("liens symboliques indisponibles sur ce poste")

    def test_un_lien_preexistant_vers_la_cle_n_ecrase_pas_la_cle(self):
        cle_avant = self.octets("cle.pem")
        self.lier("certificat.neuf.pem", self.chemin_cle)
        self.passer()
        self.assertEqual(self.detail(), "resultat=reemis")
        self.assertEqual(self.octets("cle.pem"), cle_avant)
        self.assertNotIn("certificat.neuf.pem", self.fichiers())
        self.assertNotIn(b"PRIVATE KEY", self.octets())

    def test_un_lien_vers_un_fichier_temoin_laisse_le_temoin_intact(self):
        temoin = self.ecrire("temoin.txt", "contenu à ne jamais toucher\n")
        self.lier("certificat.neuf.pem", temoin)
        mode = os.stat(temoin).st_mode
        self.passer()
        self.assertEqual(self.detail(), "resultat=reemis")
        with open(temoin, encoding="utf-8") as f:
            self.assertEqual(f.read(), "contenu à ne jamais toucher\n")
        self.assertEqual(os.stat(temoin).st_mode, mode)

    def test_un_lien_pendant_est_remplace_sans_creer_sa_cible(self):
        cible = os.path.join(self.dossier, "cible-absente.txt")
        self.lier("certificat.neuf.pem", cible)
        self.passer()
        self.assertEqual(self.detail(), "resultat=reemis")
        self.assertFalse(os.path.exists(cible))

    def test_un_repertoire_a_la_place_du_temporaire_est_une_erreur_d_ecriture(self):
        os.mkdir(os.path.join(self.dossier, "certificat.neuf.pem"))
        avant = self.octets()
        self.passer()
        self.assertEqual(self.detail(), "resultat=echec etape=ecriture")
        self.assertEqual(self.octets(), avant)
        self.assertIs(self.faux.contexte_tls, self.ancien_contexte)
        self.assertIs(serveur.CERTIFICAT_CHARGE, self.charge)
        self.assertNotIn("certificat.precedent.pem", self.fichiers())
        # Le répertoire n'est pas le nôtre : il reste, intact.
        self.assertTrue(os.path.isdir(os.path.join(self.dossier, "certificat.neuf.pem")))

    def test_l_ecriture_du_neuf_est_exclusive(self):
        arbre = ast.parse(source_de(serveur._ecrire_certificat_neuf))
        indicateurs = {n.attr for n in ast.walk(arbre) if isinstance(n, ast.Attribute)}
        self.assertIn("O_EXCL", indicateurs)
        self.assertNotIn("O_TRUNC", indicateurs)

    # --- les noms dérivés ne coïncident avec aucune clé ----------------------

    def test_un_nom_derive_egal_a_la_cle_est_refuse_avant_toute_lecture(self):
        for suffixe in ("certificat.neuf.pem", "certificat.precedent.pem"):
            with self.subTest(nom=suffixe):
                self.lignes.clear()
                chemin = self.ecrire(suffixe, "CLE PRIVEE FICTIVE\n")
                self.reemission["cle"] = chemin
                avant = self.octets()
                with unittest.mock.patch.object(
                        certificat, "lire_cle_autorite",
                        side_effect=RuntimeError("la clé ne doit pas être lue")):
                    self.passer()
                # Ni écrit, ni échangé : le « fichier de clé » est intact, le
                # certificat aussi. (assertEchec exige l'absence du neuf, qui est
                # ici la clé : on contrôle le reste à la main.)
                self.assertEqual(self.detail(), "resultat=echec etape=ecriture")
                self.assertEqual(self.octets(suffixe), b"CLE PRIVEE FICTIVE\n")
                self.assertEqual(self.octets(), avant)
                self.assertIs(self.faux.contexte_tls, self.ancien_contexte)
                self.assertIs(serveur.CERTIFICAT_CHARGE, self.charge)
                os.unlink(chemin)

    def test_un_nom_derive_egal_a_un_fichier_de_l_autorite_est_refuse(self):
        for cle in ("autorite_cert", "autorite_cle"):
            with self.subTest(fichier=cle):
                self.lignes.clear()
                self.reemission[cle] = os.path.join(self.dossier, "certificat.neuf.pem")
                self.passer()
                self.assertEqual(self.detail(), "resultat=echec etape=ecriture")
                self.reemission["autorite_cert"] = self.chemin_autorite
                self.reemission["autorite_cle"] = self.chemin_cle_autorite

    def test_un_nom_derive_qui_ne_differe_que_par_la_casse_est_refuse(self):
        # R3 (C3-T3c) : sous Windows, `Certificat.precedent.pem` et
        # `certificat.precedent.pem` sont le même fichier. Le `normcase` de
        # Windows est simulé partout : le test mord aussi sous Linux et macOS.
        for casse in ("Certificat.precedent.pem", "CERTIFICAT.NEUF.PEM"):
            with self.subTest(nom=casse):
                self.lignes.clear()
                chemin = self.ecrire(casse, "CLE PRIVEE FICTIVE\n")
                self.reemission["cle"] = chemin
                avant = self.octets()
                with unittest.mock.patch.object(os.path, "normcase", ntpath.normcase), \
                        unittest.mock.patch.object(
                            certificat, "lire_cle_autorite",
                            side_effect=RuntimeError("la clé ne doit pas être lue")):
                    self.passer()
                self.assertEqual(self.detail(), "resultat=echec etape=ecriture")
                self.assertEqual(self.octets(casse), b"CLE PRIVEE FICTIVE\n")
                self.assertEqual(self.octets(), avant)
                self.assertIs(self.faux.contexte_tls, self.ancien_contexte)
                os.unlink(chemin)

    def test_un_nom_derive_atteint_par_un_segment_point_point_est_refuse(self):
        # R3 : `<dossier>/sous/../certificat.precedent.pem` désigne le nom dérivé.
        os.mkdir(os.path.join(self.dossier, "sous"))
        detour = os.path.join(self.dossier, "sous", "..", "certificat.precedent.pem")
        chemin = self.ecrire("certificat.precedent.pem", "CLE PRIVEE FICTIVE\n")
        self.reemission["cle"] = detour
        avant = self.octets()
        with unittest.mock.patch.object(
                certificat, "lire_cle_autorite",
                side_effect=RuntimeError("la clé ne doit pas être lue")):
            self.passer()
        self.assertEqual(self.detail(), "resultat=echec etape=ecriture")
        self.assertEqual(self.octets("certificat.precedent.pem"),
                         b"CLE PRIVEE FICTIVE\n")
        self.assertEqual(self.octets(), avant)
        self.assertIs(self.faux.contexte_tls, self.ancien_contexte)
        os.unlink(chemin)

    def test_un_certificat_sans_extension_pem_reste_a_cote_du_certificat(self):
        # `certificat.crt` : les noms dérivés sont `certificat.neuf.pem` et
        # `certificat.precedent.pem`, dans le même dossier, couverts par `*.pem`.
        crt = os.path.join(self.dossier, "certificat.crt")
        os.rename(self.chemin_certificat, crt)
        self.reemission["certificat"] = crt
        self.charge = serveur.CERTIFICAT_CHARGE = serveur.charger_certificat(crt)
        self.passer()
        self.assertEqual(self.detail(), "resultat=reemis")
        self.assertIn("certificat.precedent.pem", self.fichiers())
        self.assertNotIn("certificat.neuf.pem", self.fichiers())

    def test_un_neuf_laisse_par_une_tentative_precedente_est_ecrase(self):
        self.ecrire("certificat.neuf.pem", "reste d'une tentative interrompue\n")
        self.passer()
        self.assertEqual(self.detail(), "resultat=reemis")
        self.assertNotIn("certificat.neuf.pem", self.fichiers())

    def test_deux_passages_la_seconde_n_a_plus_rien_a_faire(self):
        self.passer()
        self.assertEqual(self.detail(), "resultat=reemis")
        octets = self.octets()
        precedent = self.octets("certificat.precedent.pem")
        # Le certificat chargé est le neuf : valable 825 jours, hors fenêtre.
        self.passer()
        self.assertEqual(len(self.lignes), 1)
        self.assertEqual(self.octets(), octets)
        self.assertEqual(self.octets("certificat.precedent.pem"), precedent)

    def test_un_echec_est_retente_au_passage_suivant(self):
        with unittest.mock.patch.object(
                certificat, "verifier_par_ssl",
                side_effect=certificat.ReemissionRefusee("verification")):
            self.passer()
        self.assertEqual(serveur.RESULTAT_REEMISSION, "echec")
        self.passer()
        self.assertEqual([d for _, d in self.lignes],
                         ["resultat=echec etape=verification", "resultat=reemis"])
        self.assertEqual(serveur.RESULTAT_REEMISSION, "reemis")

    def test_le_journal_technique_reel_ne_recoit_que_le_detail_ferme(self):
        technique = os.path.join(self.dossier, "technique.log")
        with unittest.mock.patch.object(serveur, "TECHNIQUE", technique), \
                unittest.mock.patch.object(serveur, "JOURNAL_TECHNIQUE_ACTIF", True), \
                unittest.mock.patch.object(
                    serveur, "journaliser_technique", REEL_JOURNALISER_TECHNIQUE):
            self.passer()
        with open(technique, encoding="utf-8") as f:
            lignes = f.read().splitlines()
        self.assertEqual(len(lignes), 1)
        self.assertRegex(lignes[0], r"^\S+ REEMISSION resultat=reemis$")
        self.assertIsNone(chercher_adresse(lignes[0]))

    # Les octets du certificat posé par setUp, pour les comparer à l'après.
    @property
    def octets_initiaux(self):
        return self.ancien.public_bytes(banc_certificat.serialization.Encoding.PEM)


# Le vrai journaliser_technique, capturé AVANT que setUp ne le remplace.
REEL_JOURNALISER_TECHNIQUE = serveur.journaliser_technique


# --------------------------------------------------------------------------
# Le fil périodique
# --------------------------------------------------------------------------

class TestFil(unittest.TestCase):

    def jouer(self, tours, entretien, reemission, veille, **kwargs):
        with unittest.mock.patch.object(serveur, "entretenir_journaux", entretien), \
                unittest.mock.patch.object(serveur, "reemettre_si_due", reemission), \
                unittest.mock.patch.object(serveur, "veiller_certificat", veille), \
                unittest.mock.patch.object(serveur, "veiller_licence"):
            # Non doublée, la veille de la licence écrit dans le technique.log
            # du dépôt.
            arret = ArretSimule(tours)
            serveur.boucle_purge_periodique(arret, attente=1, **kwargs)
        return arret

    def test_trois_appels_dans_l_ordre_entretien_reemission_veille(self):
        ordre = []
        self.jouer(2, lambda *a: ordre.append("entretien"),
                   lambda *a, **k: ordre.append("reemission"),
                   lambda *a, **k: ordre.append("veille"))
        self.assertEqual(ordre, ["entretien", "reemission", "veille"] * 2)

    def test_chacun_des_trois_peut_lever_sans_empecher_les_deux_autres(self):
        for fautif in ("entretien", "reemission", "veille"):
            with self.subTest(fautif=fautif):
                appels = {"entretien": 0, "reemission": 0, "veille": 0}

                def fabriquer(nom):
                    def appel(*args, **kwargs):
                        appels[nom] += 1
                        if nom == fautif:
                            raise RuntimeError(nom)
                    return appel

                self.jouer(3, fabriquer("entretien"), fabriquer("reemission"),
                           fabriquer("veille"))
                self.assertEqual(appels, {"entretien": 3, "reemission": 3, "veille": 3})

    def test_quatre_try_independants_dans_le_source(self):
        # MB8 : le `try` de la réémission n'est pas fusionné avec celui de la veille.
        # C8-T1a : la veille de la licence a le sien, après celle du certificat.
        noeud = fonction_du_serveur("boucle_purge_periodique")
        essais = sorted((n for n in ast.walk(noeud) if isinstance(n, ast.Try)),
                        key=lambda n: n.lineno)
        self.assertEqual(len(essais), 4)

        def appels(essai):
            return [c.func.id for stmt in essai.body for c in ast.walk(stmt)
                    if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)]

        self.assertIn("entretenir_journaux", appels(essais[0]))
        self.assertEqual(appels(essais[1]), ["reemettre_si_due"])
        self.assertEqual(appels(essais[2]), ["veiller_certificat"])
        self.assertEqual(appels(essais[3]), ["veiller_licence"])
        for essai in essais:
            self.assertEqual(len(essai.handlers), 1)
            self.assertEqual(essai.handlers[0].type.id, "Exception")

    def test_premier_delai_puis_l_attente_ordinaire(self):
        arret = self.jouer(3, lambda *a: None, lambda *a, **k: None,
                           lambda *a, **k: None, premier_delai=7)
        self.assertEqual(arret.attentes, [7, 1, 1, 1])

    def test_sans_premier_delai_toutes_les_attentes_sont_ordinaires(self):
        arret = self.jouer(3, lambda *a: None, lambda *a, **k: None,
                           lambda *a, **k: None)
        self.assertEqual(arret.attentes, [1, 1, 1, 1])

    def test_le_demarrage_du_fil_passe_le_premier_passage(self):
        recus = []

        def boucle(arret, *args, **kwargs):
            recus.append((args, kwargs))
            arret.wait()

        with unittest.mock.patch.object(serveur, "boucle_purge_periodique", boucle):
            fil, arret = serveur.demarrer_purge_periodique()
        self.addCleanup(arret.set)
        arret.set()
        fil.join(10)
        # L'événement d'arrêt est le premier argument (hors de `recus`), le
        # premier délai un argument nommé.
        self.assertEqual(recus, [((), {
            "premier_delai": serveur.PREMIER_PASSAGE_SECONDES})])

    def test_la_valeur_par_defaut_de_l_attente_reste_six_heures(self):
        defauts = inspect.signature(serveur.boucle_purge_periodique).parameters
        self.assertEqual(defauts["attente"].default, serveur.PURGE_PERIODIQUE_SECONDES)
        self.assertIsNone(defauts["premier_delai"].default)


class TestFilEtVeille(banc_certificat.Banc):
    """La veille du MÊME passage voit le certificat neuf (B5)."""

    def test_la_veille_ecrit_valide_apres_la_reemission(self):
        faux = FauxServeur()
        reemission = {
            "certificat": self.chemin_certificat, "cle": self.chemin_cle,
            "autorite_cert": self.chemin_autorite,
            "autorite_cle": self.chemin_cle_autorite, "serveur": faux}
        charge = serveur.charger_certificat(self.chemin_certificat)
        ecrites = []
        for patch in (
                unittest.mock.patch.object(serveur, "REEMISSION", reemission),
                unittest.mock.patch.object(serveur, "CERTIFICAT_CHARGE", charge),
                unittest.mock.patch.object(serveur, "RESULTAT_REEMISSION", "aucune"),
                unittest.mock.patch.dict(
                    serveur._VEILLE_CERTIFICAT, {"etat": None, "mono": None}),
                unittest.mock.patch.object(serveur, "entretenir_journaux"),
                # Elle n'écrit qu'au premier passage du processus : non doublée, le
                # compte ci-dessous dépendrait de l'ordre des tests.
                unittest.mock.patch.object(serveur, "veiller_licence"),
                unittest.mock.patch.object(
                    serveur, "journaliser_technique",
                    lambda e, d="": ecrites.append((e, d)))):
            patch.start()
            self.addCleanup(patch.stop)
        serveur.boucle_purge_periodique(ArretSimule(1), attente=1)
        self.assertEqual(ecrites[0], ("REEMISSION", "resultat=reemis"))
        self.assertEqual(len(ecrites), 2, ecrites)
        evenement, detail = ecrites[1]
        self.assertEqual(evenement, "CERTIFICAT")
        self.assertTrue(detail.startswith("echeance=valide jours="), detail)


# --------------------------------------------------------------------------
# L'interrupteur
# --------------------------------------------------------------------------

def condition_d_activation():
    """L'expression qui, dans demarrer(), garde l'affectation de REEMISSION :
    lue dans l'arbre syntaxique, jamais recopiée."""
    for noeud in ast.walk(fonction_du_serveur("demarrer")):
        if not isinstance(noeud, ast.If):
            continue
        for sous in ast.walk(ast.Module(body=noeud.body, type_ignores=[])):
            if (isinstance(sous, ast.Assign)
                    and any(isinstance(t, ast.Name) and t.id == "REEMISSION"
                            for t in sous.targets)):
                return noeud.test
    return None


class TestInterrupteur(unittest.TestCase):

    def active(self, valeur):
        test = condition_d_activation()
        self.assertIsNotNone(test, "aucune condition ne garde REEMISSION dans demarrer")
        expression = ast.Expression(body=test)
        ast.fix_missing_locations(expression)
        config = {} if valeur is ABSENTE else {"reemission_automatique": valeur}
        return eval(compile(expression, "serveur.py", "eval"), {"config": config})

    def test_le_reglage_a_false_pose_le_jeton_desactivee(self):
        # La branche « sinon » de la condition qui pose REEMISSION doit affecter
        # RESULTAT_REEMISSION d'un jeton du vocabulaire : lu dans l'arbre, jamais
        # recopié. Sans elle /etat dirait « aucune » pour une réémission qui ne
        # viendra pas.
        noeud = next(
            (n for n in ast.walk(fonction_du_serveur("demarrer"))
             if isinstance(n, ast.If) and any(
                 isinstance(s, ast.Assign) and any(
                     isinstance(t, ast.Name) and t.id == "REEMISSION"
                     for t in s.targets) for s in n.body)), None)
        self.assertIsNotNone(noeud)
        valeurs = [
            sous.value.value
            for sous in ast.walk(ast.Module(body=noeud.orelse, type_ignores=[]))
            if isinstance(sous, ast.Assign) and isinstance(sous.value, ast.Constant)
            and any(isinstance(t, ast.Name) and t.id == "RESULTAT_REEMISSION"
                    for t in sous.targets)]
        self.assertEqual(valeurs, ["desactivee"])
        self.assertIn("desactivee", serveur.RESULTATS_REEMISSION)

    def test_defaut_actif(self):
        self.assertIs(serveur.CONFIG_DEFAUT["reemission_automatique"], True)
        self.assertTrue(self.active(True))

    def test_seul_true_active(self):
        for valeur in (False, "true", "True", 1, 1.0, None, "", [], {}, "oui"):
            with self.subTest(valeur=repr(valeur)):
                self.assertFalse(self.active(valeur))
        # Une clé absente n'active pas non plus (charger_config met le défaut :
        # c'est lui qui rend l'activation « par défaut »).
        self.assertFalse(self.active(ABSENTE))

    def test_charger_config_laisse_le_defaut_a_true(self):
        dossier = banc_certificat.tempfile.mkdtemp(prefix="bilan-test-cfg-")
        self.addCleanup(shutil.rmtree, dossier, ignore_errors=True)
        chemin = os.path.join(dossier, "config.json")
        for contenu, attendu in (({"mot_de_passe": "x"}, True),
                                 ({"reemission_automatique": False}, False),
                                 ({"reemission_automatique": "true"}, "true")):
            with self.subTest(contenu=contenu):
                with open(chemin, "w", encoding="utf-8") as f:
                    json.dump(contenu, f)
                with unittest.mock.patch.object(serveur, "CONFIG", chemin):
                    self.assertEqual(
                        serveur.charger_config()["reemission_automatique"], attendu)

    def test_sans_reemission_un_passage_ne_fait_rien_et_n_ouvre_rien(self):
        ouverts = []
        reel = builtins.open

        def espion(chemin, *args, **kwargs):
            if isinstance(chemin, (str, bytes, os.PathLike)):
                ouverts.append(os.fspath(chemin))
            return reel(chemin, *args, **kwargs)

        charge = {"expire_le": datetime.datetime.now(UTC) + 3 * JOUR,
                  "adresses": (), "empreinte": "0123456789abcdef"}
        ecrites = []
        with unittest.mock.patch.object(serveur, "REEMISSION", None), \
                unittest.mock.patch.object(serveur, "CERTIFICAT_CHARGE", charge), \
                unittest.mock.patch.object(
                    serveur, "journaliser_technique",
                    lambda e, d="": ecrites.append((e, d))), \
                unittest.mock.patch.object(builtins, "open", espion):
            serveur.reemettre_si_due()
        self.assertEqual(ecrites, [])
        self.assertEqual([o for o in ouverts if "autorite-cle" in o], [])
        self.assertEqual(ouverts, [])
        self.assertEqual(serveur.RESULTAT_REEMISSION, "aucune")

    def test_demarrer_pose_reemission_avant_le_fil(self):
        # Le fil lit REEMISSION : elle doit être posée avant son démarrage.
        lignes = {}
        for noeud in ast.walk(fonction_du_serveur("demarrer")):
            if (isinstance(noeud, ast.Assign) and any(
                    isinstance(t, ast.Name) and t.id == "REEMISSION"
                    for t in noeud.targets)):
                lignes.setdefault("REEMISSION", noeud.lineno)
            if (isinstance(noeud, ast.Call)
                    and getattr(noeud.func, "id", "") == "demarrer_purge_periodique"):
                lignes.setdefault("fil", noeud.lineno)
        self.assertIn("REEMISSION", lignes)
        self.assertLess(lignes["REEMISSION"], lignes["fil"])


ABSENTE = object()


# --------------------------------------------------------------------------
# /etat
# --------------------------------------------------------------------------

class TestAvertissementConsole(unittest.TestCase):
    """La phrase de la console au démarrage : fausse dès que la réémission est
    automatique si elle dit « le réémettre sans attendre »."""

    def test_aucun_avertissement_hors_urgent_et_expire(self):
        for echeance in ("valide", "a-renouveler", "inconnue"):
            for active in (True, False):
                self.assertIsNone(serveur.avertissement_certificat(
                    echeance, 20, reemission_active=active))

    def test_reemission_active_la_phrase_dit_que_le_serveur_reemet_seul(self):
        for echeance, jours in (("urgent", 9), ("urgent", 0), ("urgent", 1),
                                ("expire", -3)):
            with self.subTest(echeance=echeance, jours=jours):
                phrase = serveur.avertissement_certificat(echeance, jours)
                self.assertTrue(phrase.startswith("AVERTISSEMENT : certificat"))
                self.assertIn("réémet seul", phrase)
                self.assertIn("REEMISSION", phrase)
                self.assertIn("technique.log", phrase)
                self.assertIn("mode d'emploi", phrase)
                self.assertNotIn("sans attendre", phrase)
                self.assertIsNone(chercher_adresse(phrase))

    def test_reemission_desactivee_la_phrase_demande_le_geste_a_la_main(self):
        for echeance, jours in (("urgent", 9), ("expire", -3)):
            phrase = serveur.avertissement_certificat(
                echeance, jours, reemission_active=False)
            with self.subTest(echeance=echeance):
                self.assertIn("désactivée", phrase)
                self.assertIn("à la main", phrase)
                self.assertIn("mode d'emploi", phrase)
                self.assertNotIn("réémet seul", phrase)

    def test_le_nombre_de_jours_est_dit(self):
        self.assertIn("moins d'un jour",
                      serveur.avertissement_certificat("urgent", 0))
        self.assertIn("1 jour ", serveur.avertissement_certificat("urgent", 1))
        self.assertIn("9 jours", serveur.avertissement_certificat("urgent", 9))

    def test_demarrer_passe_l_etat_de_la_reemission_a_l_avertissement(self):
        # Le réglage `false` laisse REEMISSION à None : la phrase doit alors dire
        # que le geste reste manuel. Dérivé du source de demarrer().
        noeud = fonction_du_serveur("demarrer")
        appel = next(n for n in ast.walk(noeud) if isinstance(n, ast.Call)
                     and getattr(n.func, "id", "") == "avertissement_certificat")
        mots = {k.arg: ast.dump(k.value) for k in appel.keywords}
        self.assertIn("reemission_active", mots)
        self.assertIn("REEMISSION", mots["reemission_active"])


class TestEtat(unittest.TestCase):

    def setUp(self):
        # Aucun fichier réel : ni le technique.log de la racine, ni l'état de mise
        # à jour. Tout est lu dans un dossier jetable.
        self.dossier = banc_certificat.tempfile.mkdtemp(prefix="bilan-test-etat-")
        self.addCleanup(shutil.rmtree, self.dossier, ignore_errors=True)
        for patch in (
                unittest.mock.patch.object(
                    serveur, "TECHNIQUE", os.path.join(self.dossier, "technique.log")),
                unittest.mock.patch.object(
                    serveur, "DOSSIER_MAJ", os.path.join(self.dossier, "maj"))):
            patch.start()
            self.addCleanup(patch.stop)

    def config(self):
        return copy.deepcopy(serveur.CONFIG_DEFAUT)

    def test_la_cle_suit_le_jeton_de_reemission(self):
        for jeton in serveur.RESULTATS_REEMISSION:
            with self.subTest(jeton=jeton), \
                    unittest.mock.patch.object(serveur, "RESULTAT_REEMISSION", jeton):
                etat = serveur.construire_etat(self.config(), self.dossier)
                self.assertEqual(etat["certificat_reemission"], jeton)
                self.assertEqual(list(etat), list(serveur.CLES_ETAT))
                self.assertEqual(len(etat), 20)

    def test_la_page_porte_la_ligne_et_sa_phrase(self):
        dossier = self.dossier
        for jeton in serveur.RESULTATS_REEMISSION:
            with self.subTest(jeton=jeton), \
                    unittest.mock.patch.object(serveur, "RESULTAT_REEMISSION", jeton):
                etat = serveur.construire_etat(self.config(), dossier)
                page = serveur.rendre_etat_html(etat)
                self.assertIn("Réémission du certificat", page)
                self.assertIn(
                    serveur.EXPLICATIONS_REEMISSION[jeton].replace("'", "&#x27;"), page)
                self.assertIsNone(chercher_adresse(page, ipv6=False))
                self.assertLess(page.index("Échéance du certificat"),
                                page.index("Réémission du certificat"))

    def test_les_phrases_ne_portent_ni_adresse_ni_chemin(self):
        for jeton, phrase in serveur.EXPLICATIONS_REEMISSION.items():
            with self.subTest(jeton=jeton):
                self.assertTrue(phrase.strip())
                self.assertIsNone(chercher_adresse(phrase))
        for jeton, phrase in serveur.EXPLICATIONS_ECHEANCE_MANUELLE.items():
            with self.subTest(manuelle=jeton):
                self.assertTrue(phrase.strip())
                self.assertIsNone(chercher_adresse(phrase))

    def page_pour(self, reemission, echeance):
        """La page d'état d'un serveur dont la réémission vaut `reemission` et
        dont l'échéance servie est `echeance` (jeton posé sur l'état construit :
        le calcul de l'échéance a ses propres tests)."""
        with unittest.mock.patch.object(serveur, "RESULTAT_REEMISSION", reemission):
            etat = serveur.construire_etat(self.config(), self.dossier)
        etat["certificat_echeance"] = echeance
        return serveur.rendre_etat_html(etat)

    def test_reemission_desactivee_la_page_renvoie_au_geste_manuel(self):
        # L'interrupteur à `false` : aucune réémission ne viendra. La page ne doit
        # ni promettre une réémission automatique, ni dire qu'elle n'a pas été
        # nécessaire (revue C3-T2b).
        for echeance in ("a-renouveler", "urgent", "expire"):
            with self.subTest(echeance=echeance):
                page = self.page_pour("desactivee", echeance)
                manuelle = serveur.EXPLICATIONS_ECHEANCE_MANUELLE[echeance]
                self.assertIn(html.escape(manuelle), page)
                self.assertNotIn(
                    html.escape(serveur.EXPLICATIONS_ECHEANCE[echeance]), page)
                self.assertIn("à la main", manuelle)
                self.assertIn("mode d'emploi", manuelle)
                self.assertNotIn("doit l&#x27;avoir réémis seul", page)
                self.assertNotIn("le serveur le réémet seul", page)
                self.assertNotIn("aurait dû avoir lieu", page)
                # La ligne « Réémission du certificat » le dit aussi.
                self.assertIn("desactivee — {}".format(
                    html.escape(serveur.EXPLICATIONS_REEMISSION["desactivee"])), page)
                self.assertNotIn("aucune réémission n&#x27;a été nécessaire", page)
                self.assertIsNone(chercher_adresse(page, ipv6=False))

    def test_reemission_desactivee_les_autres_echeances_ne_changent_pas(self):
        for echeance in ("valide", "inconnue"):
            with self.subTest(echeance=echeance):
                page = self.page_pour("desactivee", echeance)
                self.assertIn(
                    html.escape(serveur.EXPLICATIONS_ECHEANCE[echeance]), page)

    def test_reemission_active_la_page_ne_change_pas(self):
        # Témoin : réglage à `true`, quel que soit le résultat, la phrase est celle
        # de la réémission automatique, jamais celle du geste manuel.
        for reemission in ("aucune", "reemis", "echec"):
            for echeance in ("a-renouveler", "urgent", "expire"):
                with self.subTest(reemission=reemission, echeance=echeance):
                    page = self.page_pour(reemission, echeance)
                    self.assertIn(
                        html.escape(serveur.EXPLICATIONS_ECHEANCE[echeance]), page)
                    self.assertNotIn(html.escape(
                        serveur.EXPLICATIONS_ECHEANCE_MANUELLE[echeance]), page)
                    self.assertNotIn("est désactivée", page)

    def test_les_phrases_d_echeance_disent_automatique_et_renvoient_a_la_ligne(self):
        for jeton in ("a-renouveler", "urgent", "expire"):
            phrase = serveur.EXPLICATIONS_ECHEANCE[jeton]
            with self.subTest(jeton=jeton):
                self.assertIn("mode d'emploi", phrase)
                self.assertIn("Réémission du certificat", phrase)
                self.assertIn("technique.log", phrase)
                self.assertIsNone(chercher_adresse(phrase))
        self.assertIn("réémission automatique",
                      serveur.EXPLICATIONS_ECHEANCE["a-renouveler"])
        # Plus aucune phrase ne demande une réémission manuelle à l'échéance.
        for jeton in ("a-renouveler", "urgent", "expire"):
            self.assertNotIn("prévoir sa réémission",
                             serveur.EXPLICATIONS_ECHEANCE[jeton])
            self.assertNotIn("à la prochaine séance",
                             serveur.EXPLICATIONS_ECHEANCE[jeton])


# --------------------------------------------------------------------------
# Un vrai serveur, sans aucune requête ni signal
# --------------------------------------------------------------------------

def poser_certificat_pas_encore_valide(dossier, debut_jours=400, jours_restants=1200):
    """Comme `poser_certificat` de test_veille_certificat, mais le certificat ne
    COMMENCE que dans `debut_jours` jours : ce que laisse une réémission faite
    pendant que l'horloge du PC avançait, une fois l'heure corrigée. Signé par
    l'autorité DU BAC, avec la clé du bac ; jamais une clé de cabinet."""
    cx = banc_certificat
    with open(os.path.join(dossier, "autorite-cle.pem"), "rb") as f:
        cle_autorite = cx.serialization.load_pem_private_key(f.read(), password=None)
    with open(os.path.join(dossier, "autorite.crt"), "rb") as f:
        autorite = cx.x509.load_pem_x509_certificate(f.read())
    with open(os.path.join(dossier, "cle.pem"), "rb") as f:
        cle = cx.serialization.load_pem_private_key(f.read(), password=None)
    maintenant = datetime.datetime.now(UTC)
    certificat_pas_encore = (
        cx.x509.CertificateBuilder()
        .subject_name(cx.nom_de("Bilan Posturologique"))
        .issuer_name(autorite.subject)
        .public_key(cle.public_key())
        .serial_number(cx.x509.random_serial_number())
        .not_valid_before(maintenant + debut_jours * JOUR)
        .not_valid_after(maintenant + jours_restants * JOUR)
        .add_extension(cx.x509.SubjectAlternativeName([
            cx.x509.DNSName("localhost"),
            cx.x509.IPAddress(cx.ipaddress.ip_address("127.0.0.1"))]),
            critical=False)
        .sign(cle_autorite, cx.hashes.SHA256()))
    with open(os.path.join(dossier, "certificat.pem"), "wb") as f:
        f.write(certificat_pas_encore.public_bytes(cx.serialization.Encoding.PEM))


def regler_premier_passage(dossier, secondes):
    """Réécrit l'ancre du premier passage dans le serveur.py du bac. Levée si
    l'ancre n'est pas trouvée exactement une fois : un réglage perdu ferait
    attendre cinq minutes, ou ferait passer un test à vide."""
    chemin = os.path.join(dossier, "serveur", "serveur.py")
    with open(chemin, "rb") as f:
        source = f.read()
    if source.count(ANCRE_PREMIER_PASSAGE) != 1:
        raise AssertionError("ancre du premier passage trouvée {} fois".format(
            source.count(ANCRE_PREMIER_PASSAGE)))
    with open(chemin, "wb") as f:
        f.write(source.replace(
            ANCRE_PREMIER_PASSAGE,
            "PREMIER_PASSAGE_SECONDES = {}\n".format(secondes).encode("ascii")))


@SANS_CRYPTOGRAPHY
class TestBacASable(unittest.TestCase):

    def demarrer(self, jours_restants, premier=1, config_extra=None,
                 sans_module=False, pas_encore_valide=False):
        """Un vrai serveur dont le certificat expire dans `jours_restants` jours et
        dont le premier passage du fil a lieu `premier` secondes après le départ."""
        def avant(dossier):
            if pas_encore_valide:
                poser_certificat_pas_encore_valide(dossier)
            else:
                poser_certificat(dossier, jours_restants)
            regler_premier_passage(dossier, premier)
            if sans_module:
                os.unlink(os.path.join(dossier, "serveur", "certificat.py"))
            with open(os.path.join(dossier, "certificat.pem"), "rb") as f:
                self.octets_initiaux = f.read()

        dossier, port, processus = demarrer_sandbox_court(
            config_extra=config_extra, attendre_demarrage_technique=True,
            avant_demarrage=avant)
        self.dossier, self.port, self.processus = dossier, port, processus
        # Le tube est vidé en continu : sous Windows un tube jamais lu fige le
        # serveur à la première ligne de console qui le remplit (C7-T5).
        self.sortie = []
        self.lecteur = threading.Thread(
            target=lambda: self.sortie.extend(iter(processus.stdout.readline, "")),
            daemon=True)
        self.lecteur.start()
        self.addCleanup(self.arreter)
        return dossier, port

    def arreter(self):
        if self.processus.poll() is None:
            self.processus.terminate()
        self.processus.wait(timeout=10)
        self.lecteur.join(timeout=5)
        self.processus.stdout.close()
        shutil.rmtree(self.dossier, ignore_errors=True)

    def octets(self, nom="certificat.pem"):
        with open(os.path.join(self.dossier, nom), "rb") as f:
            return f.read()

    def lignes(self, evenement):
        return lignes_technique(self.dossier, evenement)

    def contexte_client(self):
        """Un client qui vérifie la chaîne contre l'autorité du bac et le nom
        (127.0.0.1), avec ALPN. Contexte ordinaire et non create_default_context :
        le certificat posé par poser_certificat n'a pas d'AKI, que le mode strict
        de Python 3.13 exige."""
        contexte = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        contexte.load_verify_locations(
            cafile=os.path.join(self.dossier, "autorite.crt"))
        contexte.set_alpn_protocols(["http/1.1"])
        return contexte

    def certificat_presente(self):
        """(DER présenté, ALPN) d'une connexion NOUVELLE, chaîne vérifiée."""
        with socket.create_connection(("127.0.0.1", self.port), 10) as brute:
            with self.contexte_client().wrap_socket(
                    brute, server_hostname="127.0.0.1") as tls:
                return tls.getpeercert(binary_form=True), tls.selected_alpn_protocol()

    def attendre_reemission(self, limite=60):
        attendre_lignes_technique(self.dossier, "REEMISSION", 1, limite=limite)

    # --- le critère de la feuille de route ----------------------------------

    def test_un_certificat_a_sept_jours_est_renouvele_sans_intervention(self):
        self.demarrer(jours_restants=7)
        # Aucune requête, aucun signal : on ne regarde que le journal.
        self.attendre_reemission()
        lignes = self.lignes("REEMISSION")
        self.assertEqual(len(lignes), 1, lignes)
        self.assertTrue(lignes[0].endswith(" REEMISSION resultat=reemis"), lignes[0])
        # Puis, au MÊME passage, la veille voit le certificat neuf.
        attendre_lignes_technique(self.dossier, "CERTIFICAT", 2, limite=30)
        with open(os.path.join(self.dossier, "technique.log"),
                  encoding="utf-8") as f:
            evenements = [ligne.split(" ", 2)[1:] for ligne in f.read().splitlines()]
        noms = [e[0] for e in evenements if e]
        self.assertLess(noms.index("REEMISSION"),
                        max(i for i, n in enumerate(noms) if n == "CERTIFICAT"))
        derniere = [e for e in evenements if e and e[0] == "CERTIFICAT"][-1]
        self.assertTrue(derniere[1].startswith("echeance=valide "), derniere)
        self.assertIsNone(chercher_adresse(" ".join(derniere)))

        # Une connexion NOUVELLE reçoit le certificat du disque, vérifié contre
        # l'autorité du bac, avec ALPN http/1.1.
        presente, alpn = self.certificat_presente()
        with open(os.path.join(self.dossier, "certificat.pem"), encoding="ascii") as f:
            sur_disque = ssl.PEM_cert_to_DER_cert(f.read())
        self.assertEqual(presente, sur_disque)
        self.assertEqual(alpn, "http/1.1")
        self.assertNotEqual(self.octets(), self.octets_initiaux)

        # L'ancien est gardé ; aucun fichier neuf ne reste ; aucune clé écrite.
        self.assertEqual(self.octets("certificat.precedent.pem"), self.octets_initiaux)
        self.assertNotIn("certificat.neuf.pem", os.listdir(self.dossier))
        for nom in ("certificat.pem", "certificat.precedent.pem"):
            self.assertNotIn(b"PRIVATE KEY", self.octets(nom))

        # /etat dit ce qui s'est passé.
        statut, corps = etat_sans_verification(self.port)
        self.assertEqual(statut, 200)
        etat = json.loads(corps)
        self.assertEqual(list(etat), list(serveur.CLES_ETAT))
        self.assertEqual(etat["certificat_reemission"], "reemis")
        self.assertEqual(etat["certificat_echeance"], "valide")
        statut, page = etat_sans_verification(self.port, json_demande=False)
        self.assertIn("Réémission du certificat", page)
        self.assertIsNone(chercher_adresse(page, ipv6=False))

    def test_sans_coupure_une_connexion_d_avant_la_bascule_est_servie(self):
        # Premier passage à 6 s : le temps d'ouvrir une connexion et de négocier.
        self.demarrer(jours_restants=7, premier=6)
        contexte = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        contexte.check_hostname = False
        contexte.verify_mode = ssl.CERT_NONE
        brute = socket.create_connection(("127.0.0.1", self.port), 10)
        self.addCleanup(brute.close)
        tls = contexte.wrap_socket(brute)
        self.addCleanup(tls.close)
        presente_avant = tls.getpeercert(binary_form=True)
        self.assertEqual(self.lignes("REEMISSION"), [],
                         "la connexion est arrivée après la bascule : essai invalide")

        # /sante répond tout au long de la bascule.
        statuts = []
        fin = time.monotonic() + 90
        while not self.lignes("REEMISSION") and time.monotonic() < fin:
            statuts.append(sante_sans_verification(self.port)[0])
            time.sleep(0.05)
        self.attendre_reemission(limite=10)
        statuts.append(sante_sans_verification(self.port)[0])
        self.assertGreaterEqual(len(statuts), 2)
        self.assertEqual(set(statuts), {200})

        # La connexion négociée AVANT la bascule est interrogée APRÈS : réponse.
        tls.settimeout(30)
        tls.sendall(b"GET /sante HTTP/1.1\r\nHost: cabinet\r\nConnection: close\r\n\r\n")
        recu = b""
        while True:
            morceau = tls.recv(4096)
            if not morceau:
                break
            recu += morceau
        self.assertTrue(recu.startswith(b"HTTP/1.0 200") or recu.startswith(b"HTTP/1.1 200"),
                        recu[:60])
        self.assertIn(b'"etat"', recu)

        # Et une connexion nouvelle reçoit un certificat DIFFÉRENT de la première.
        nouvelle, _ = self.certificat_presente()
        self.assertNotEqual(nouvelle, presente_avant)

    def test_un_certificat_a_trente_et_un_jours_n_est_pas_touche(self):
        self.demarrer(jours_restants=31)
        # Le premier passage a lieu 1 s après le départ : on lui laisse le temps,
        # et on s'assure qu'il a bien tourné en attendant un second signe de vie
        # du fil (la veille ne réécrit rien : elle est nominale).
        time.sleep(4)
        self.assertEqual(self.lignes("REEMISSION"), [])
        self.assertEqual(self.octets(), self.octets_initiaux)
        self.assertNotIn("certificat.precedent.pem", os.listdir(self.dossier))
        self.assertNotIn("certificat.neuf.pem", os.listdir(self.dossier))
        statut, corps = etat_sans_verification(self.port)
        self.assertEqual(json.loads(corps)["certificat_reemission"], "aucune")

    def test_un_certificat_pas_encore_valide_est_repare_seul(self):
        # L'horloge a été corrigée après une réémission faite à l'heure fausse : le
        # certificat servi ne commence que dans quatre cent jours, l'échéance dit
        # « valide ». Rien d'autre ne le signale que le début : le serveur le
        # réémet seul. Témoin : test_un_certificat_a_trente_et_un_jours_n_est_pas_touche
        # (début passé, aucune réémission).
        self.demarrer(jours_restants=None, pas_encore_valide=True)
        self.attendre_reemission()
        lignes = self.lignes("REEMISSION")
        self.assertEqual(len(lignes), 1, lignes)
        self.assertTrue(lignes[0].endswith(" REEMISSION resultat=reemis"), lignes[0])
        # Le certificat servi est maintenant valide, chaîne vérifiée contre
        # l'autorité du bac (OpenSSL juge les dates à l'heure du PC).
        presente, alpn = self.certificat_presente()
        with open(os.path.join(self.dossier, "certificat.pem"), encoding="ascii") as f:
            self.assertEqual(presente, ssl.PEM_cert_to_DER_cert(f.read()))
        self.assertEqual(alpn, "http/1.1")
        self.assertEqual(self.octets("certificat.precedent.pem"), self.octets_initiaux)
        # Réparé une fois pour toutes : aucune seconde réémission au même passage.
        statut, corps = etat_sans_verification(self.port)
        self.assertEqual(json.loads(corps)["certificat_reemission"], "reemis")
        self.assertEqual(len(self.lignes("REEMISSION")), 1)

    def test_module_absent_le_serveur_demarre_et_la_ligne_dit_module(self):
        self.demarrer(jours_restants=7, sans_module=True)
        self.assertFalse(os.path.exists(
            os.path.join(self.dossier, "serveur", "certificat.py")))
        self.attendre_reemission()
        lignes = self.lignes("REEMISSION")
        self.assertEqual(len(lignes), 1, lignes)
        self.assertTrue(lignes[0].endswith(" REEMISSION resultat=echec etape=module"),
                        lignes[0])
        self.assertEqual(sante_sans_verification(self.port)[0], 200)
        self.assertEqual(self.octets(), self.octets_initiaux)
        statut, corps = etat_sans_verification(self.port)
        self.assertEqual(json.loads(corps)["certificat_reemission"], "echec")

    def test_interrupteur_a_false_aucune_reemission(self):
        self.demarrer(jours_restants=7, config_extra={"reemission_automatique": False})
        time.sleep(4)
        self.assertEqual(self.lignes("REEMISSION"), [])
        self.assertEqual(self.octets(), self.octets_initiaux)
        self.assertNotIn("certificat.precedent.pem", os.listdir(self.dossier))
        self.assertEqual(sante_sans_verification(self.port)[0], 200)
        statut, corps = etat_sans_verification(self.port)
        # « desactivee » et non « aucune » : aucune réémission ne viendra, et
        # /etat ne doit pas laisser croire qu'elle n'a pas été nécessaire. Jeton
        # d'état seulement : le journal ne l'écrit jamais.
        etat = json.loads(corps)
        self.assertEqual(etat["certificat_reemission"], "desactivee")
        self.assertEqual(list(etat), list(serveur.CLES_ETAT))
        statut, page = etat_sans_verification(self.port, json_demande=False)
        self.assertIn("désactivée", page)
        self.assertIn("à la main", page)
        self.assertNotIn("le serveur le réémet seul", page)
        self.assertNotIn("aucune réémission n&#x27;a été nécessaire", page)
        self.assertIsNone(chercher_adresse(page, ipv6=False))
        with open(os.path.join(self.dossier, "technique.log"), encoding="utf-8") as f:
            self.assertNotIn("desactivee", f.read())

    def test_le_bac_a_bien_regle_le_premier_passage(self):
        # Sans ce réglage, tous les tests ci-dessus attendraient cinq minutes, ou
        # passeraient à vide : l'ancre est lue exactement une fois.
        dossier = banc_certificat.tempfile.mkdtemp(prefix="bilan-test-ancre-")
        self.addCleanup(shutil.rmtree, dossier, ignore_errors=True)
        os.mkdir(os.path.join(dossier, "serveur"))
        shutil.copy(serveur.__file__, os.path.join(dossier, "serveur", "serveur.py"))
        regler_premier_passage(dossier, 1)
        with open(os.path.join(dossier, "serveur", "serveur.py"), "rb") as f:
            self.assertIn(b"PREMIER_PASSAGE_SECONDES = 1\n", f.read())
        with self.assertRaises(AssertionError):
            regler_premier_passage(dossier, 1)


if __name__ == "__main__":
    unittest.main()
