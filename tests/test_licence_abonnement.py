"""Licence d'abonnement signée (C8-T1a) : format, état, route, traces, gardes.

Le nom `test_licence.py` est pris : il teste la licence BUSL (`LICENSE`). Ce
fichier teste la licence d'ABONNEMENT, `serveur/licence.py`.

Les licences sont signées par le signataire de test en Python pur
(`tests/outils/ed25519_essai.py`) : aucune clé réelle n'existe pour ces tests, ni
dans le dépôt, et aucun test ne signe avec `cryptography` ici (ceux de l'outil de
l'éditeur sont dans `tests/test_signer_paquet.py`). Les dates sont INJECTÉES :
jamais l'horloge réelle, sauf dans les bacs à sable de la fin, où le serveur lit la
date du PC et où les licences sont donc fabriquées relativement à aujourd'hui.

Les tests d'intégration lancent un vrai serveur dans un bac à sable (patron
`demarrer_sandbox_court`) ; ils exigent `cryptography` pour fabriquer le certificat
et sont sautés sous le Python 3.9.6 de macOS, qui ne l'a pas.

    python3 -m unittest tests.test_licence_abonnement
    python3 -O -m unittest tests.test_licence_abonnement
"""

import ast
import base64
import datetime
import functools
import html
import http.client
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock

DOSSIER_TESTS = os.path.dirname(os.path.abspath(__file__))
PROJET = os.path.dirname(DOSSIER_TESTS)
sys.path.insert(0, os.path.join(PROJET, "serveur"))
sys.path.insert(0, DOSSIER_TESTS)
sys.path.insert(0, os.path.join(DOSSIER_TESTS, "outils"))

import ed25519_essai as essai  # noqa: E402
import licence  # noqa: E402
import maj  # noqa: E402
import paquet_signe  # noqa: E402
import serveur  # noqa: E402
from test_integration import (  # noqa: E402
    MOT_DE_PASSE, UTILISATEUR, attendre_lignes_technique, chercher_adresse,
    cryptography_absente, demarrer_sandbox_court)
from test_scripts_installation import lire_motif_des_secrets  # noqa: E402

GRAINE = bytes(range(32))
GRAINE_ETRANGERE = bytes(range(100, 132))
CLE = essai.cle_publique(GRAINE)
CLE_ETRANGERE = essai.cle_publique(GRAINE_ETRANGERE)

FIN = datetime.date(2027, 2, 15)
EMISE_LE = datetime.date(2026, 1, 15)
UN_JOUR = datetime.timedelta(days=1)


# --------------------------------------------------------------------------
# Fabrication de licences
# --------------------------------------------------------------------------

def contenu_de(**remplacements):
    contenu = {"type": licence.TYPE_LICENCE, "format": 1, "produit": "bilan-posturo",
               "client": "cabinet-01", "emise_le": EMISE_LE.isoformat(),
               "fin": FIN.isoformat()}
    contenu.update(remplacements)
    return contenu


def octets_de(contenu):
    return json.dumps(contenu, sort_keys=True, separators=(",", ":")).encode("utf-8")


@functools.lru_cache(maxsize=None)
def _signature(graine, signe):
    # Le signataire en Python pur coûte quelques dizaines de millisecondes : une
    # signature par (graine, octets) suffit à toute la suite.
    return essai.signer(graine, signe)


def enveloppe_de(signe, graine=GRAINE, **remplacements):
    """Les octets d'un fichier de licence portant `signe`, signés par `graine`."""
    corps = {"format": 1, "contenu": base64.b64encode(signe).decode("ascii"),
             "signature": _signature(graine, signe).hex()}
    corps.update(remplacements)
    return json.dumps(corps, indent=2).encode("utf-8")


def licence_de(graine=GRAINE, **remplacements):
    """Un fichier de licence bien formé, signé, au contenu modifiable."""
    return enveloppe_de(octets_de(contenu_de(**remplacements)), graine)


def liste_de_cles(*cles, **noms):
    return json.dumps({"format": 1, "cles": [
        {"nom": "licence-essai-%d" % i, "publique": cle.hex()}
        for i, cle in enumerate(cles)]}).encode("utf-8")


CLES = (CLE,)


class AvecRefus(unittest.TestCase):
    def assertRefus(self, motif, octets, cles=CLES):
        with self.assertRaises(licence.LicenceRefusee) as contexte:
            licence.lire_licence(octets, cles)
        self.assertEqual(contexte.exception.motif, motif)


# --------------------------------------------------------------------------
# U1 à U4, U10, U14 : lecture
# --------------------------------------------------------------------------

class Lecture(AvecRefus):

    def test_u1_licence_bien_formee_lue_a_l_identique(self):
        contenu = contenu_de()
        lu = licence.lire_licence(licence_de(), CLES)
        self.assertEqual(lu, contenu)

    def test_u1_un_fichier_de_licence_est_assez_petit(self):
        self.assertLess(len(licence_de()), licence.TAILLE_MAX_LICENCE // 4)

    def test_u2_enveloppe_cle_en_trop_ou_manquante(self):
        bon = json.loads(licence_de())
        for nom, modifie in (
                ("en trop", dict(bon, extra=1)),
                ("signature manquante", {k: v for k, v in bon.items() if k != "signature"}),
                ("contenu manquant", {k: v for k, v in bon.items() if k != "contenu"}),
                ("format manquant", {k: v for k, v in bon.items() if k != "format"}),
                ("vide", {})):
            with self.subTest(nom):
                self.assertRefus("forme", json.dumps(modifie).encode("utf-8"))

    def test_u2_enveloppe_hors_forme(self):
        for nom, octets in (
                ("pas du JSON", b"ceci n'est pas du JSON"),
                ("tableau", b"[]"),
                ("vide", b""),
                ("BOM", b"\xef\xbb\xbf" + licence_de()),
                ("clé en double", licence_de().replace(
                    b'"format": 1,', b'"format": 1, "format": 1,', 1)),
                ("NaN", b'{"format": NaN, "contenu": "", "signature": ""}')):
            with self.subTest(nom):
                self.assertRefus("forme", octets)
        self.assertRefus("forme", "du texte, pas des octets")

    def test_u2_format_d_enveloppe_inconnu(self):
        bon = json.loads(licence_de())
        for format_ in (2, 0, "1", 1.0, True, None):
            with self.subTest(format_=format_):
                bon["format"] = format_
                self.assertRefus("format", json.dumps(bon).encode("utf-8"))

    def test_u2_base64_non_strict(self):
        bon = json.loads(licence_de())
        canonique = bon["contenu"]
        for nom, contenu in (
                ("retour à la ligne", canonique[:20] + "\n" + canonique[20:]),
                ("espace", canonique[:20] + " " + canonique[20:]),
                ("sans bourrage", canonique.rstrip("=")),
                ("alphabet d'URL", canonique.replace("+", "-").replace("/", "_") + "-"),
                ("accent", canonique[:10] + "é" + canonique[11:]),
                ("vide", ""),
                ("pas du texte", 12)):
            with self.subTest(nom):
                bon["contenu"] = contenu
                self.assertRefus("forme", json.dumps(bon).encode("utf-8"))

    def test_u2_base64_non_canonique(self):
        # Les bits de bourrage non nuls donnent le MÊME contenu décodé : deux
        # fichiers pour une seule licence. Le dernier caractère change, pas le sens.
        signe = b"{}"
        canonique = base64.b64encode(signe).decode("ascii")        # « e30= »
        autre = canonique[:-2] + "1="                              # « e31= » décode aussi en « {} »
        self.assertEqual(base64.b64decode(autre, validate=True), signe)
        bon = json.loads(enveloppe_de(signe))
        bon["contenu"] = autre
        self.assertRefus("forme", json.dumps(bon).encode("utf-8"))

    def test_u2_signature_hors_forme(self):
        bon = json.loads(licence_de())
        valide = bon["signature"]
        for nom, signature in (
                ("majuscules", valide.upper()),
                ("trop courte", valide[:-2]),
                ("trop longue", valide + "00"),
                ("pas de l'hexadécimal", "zz" + valide[2:]),
                ("avec espace", valide[:10] + " " + valide[11:]),
                ("saut de ligne final", valide + "\n"),
                ("vide", ""),
                ("pas du texte", None)):
            with self.subTest(nom):
                bon["signature"] = signature
                self.assertRefus("forme", json.dumps(bon).encode("utf-8"))

    def test_u2_taille_au_dela_de_8_kio(self):
        bon = licence_de()
        trop = bon + b" " * (licence.TAILLE_MAX_LICENCE + 1 - len(bon))
        self.assertEqual(len(trop), licence.TAILLE_MAX_LICENCE + 1)
        self.assertRefus("forme", trop)
        # À la limite exacte, la taille n'est pas ce qui refuse.
        limite = bon + b" " * (licence.TAILLE_MAX_LICENCE - len(bon))
        self.assertEqual(licence.lire_licence(limite, CLES), contenu_de())

    def test_u3_un_octet_change_donne_signature_avant_tout_decodage(self):
        signe = bytearray(octets_de(contenu_de()))
        signature = _signature(GRAINE, bytes(signe)).hex()
        signe[10] ^= 0x01
        bon = {"format": 1, "contenu": base64.b64encode(bytes(signe)).decode("ascii"),
               "signature": signature}
        self.assertRefus("signature", json.dumps(bon).encode("utf-8"))

    def test_u3_un_contenu_non_json_mal_signe_donne_signature_pas_forme(self):
        # L'ordre est la règle : un contenu qui ne se décode pas, mais que personne
        # n'a signé, ne doit pas révéler comment il serait lu.
        for signe in (b"ceci n'est pas du JSON", b"\xff\xfe", b"[]", b'{"a": 1,}'):
            with self.subTest(signe=signe):
                self.assertRefus(
                    "signature", enveloppe_de(signe, graine=GRAINE_ETRANGERE))

    def test_u3_le_meme_contenu_non_json_bien_signe_donne_forme(self):
        # Contre-épreuve : la signature seule ne rend pas le contenu lisible.
        for signe in (b"ceci n'est pas du JSON", b"\xff\xfe", b"[]"):
            with self.subTest(signe=signe):
                self.assertRefus("forme", enveloppe_de(signe))

    def test_u3_une_cle_inconnue_ou_aucune_cle(self):
        octets = licence_de()
        self.assertRefus("signature", octets, cles=(CLE_ETRANGERE,))
        self.assertRefus("signature", octets, cles=())
        self.assertRefus("signature", octets, cles=None)
        # Une clé parmi plusieurs suffit.
        self.assertEqual(licence.lire_licence(octets, (CLE_ETRANGERE, CLE)), contenu_de())

    def test_u4_espaces_non_canoniques_acceptes_et_jamais_resérialises(self):
        # Ce qui est signé est ce qui est lu : un contenu aéré, signé tel quel, est
        # accepté ; le même contenu RESÉRIALISÉ ne porte plus la même signature.
        contenu = contenu_de()
        aere = json.dumps(contenu, indent=4, sort_keys=False).encode("utf-8")
        self.assertNotEqual(aere, octets_de(contenu))
        self.assertEqual(licence.lire_licence(enveloppe_de(aere), CLES), contenu)

        reserialise = octets_de(json.loads(aere))
        faux = {"format": 1, "contenu": base64.b64encode(reserialise).decode("ascii"),
                "signature": _signature(GRAINE, aere).hex()}
        self.assertRefus("signature", json.dumps(faux).encode("utf-8"))

    def test_u10_un_manifeste_de_mise_a_jour_n_est_pas_une_licence(self):
        manifeste = octets_de(contenu_de(type=paquet_signe.TYPE_MANIFESTE))
        self.assertRefus("type", enveloppe_de(manifeste))

    def test_u10_une_licence_n_est_pas_un_manifeste(self):
        # Le sens inverse : la séparation de domaine tient dans les deux sens, même
        # signée par la clé qui signerait aussi un manifeste.
        signe = octets_de(contenu_de())
        signature = _signature(GRAINE, signe)
        with self.assertRaises(paquet_signe.PaquetRefuse) as contexte:
            paquet_signe.lire_manifeste(signe, signature, CLES)
        self.assertEqual(contexte.exception.code, "TYPE_INCONNU")

    def test_contenu_hors_schema(self):
        for nom, motif, remplacements in (
                ("format inconnu", "format", {"format": 2}),
                ("format texte", "format", {"format": "1"}),
                ("format booléen", "format", {"format": True}),
                ("produit autre", "produit", {"produit": "autre-produit"}),
                ("client hors forme", "client", {"client": "Cabinet-01"}),
                ("client vide", "client", {"client": ""}),
                ("client nombre", "client", {"client": 1}),
                ("client avec retour à la ligne", "client", {"client": "cabinet-01\n"})):
            with self.subTest(nom):
                self.assertRefus(motif, licence_de(**remplacements))
        for nom, contenu in (
                ("clé en trop", dict(contenu_de(), extra="x")),
                ("clé manquante", {k: v for k, v in contenu_de().items() if k != "fin"}),
                ("pas un objet", [1, 2])):
            with self.subTest(nom):
                self.assertRefus("forme", enveloppe_de(octets_de(contenu)))

    def test_u14_dates_invalides(self):
        for nom, remplacements in (
                ("fin avant l'émission", {"fin": "2025-12-31"}),
                ("jour impossible", {"fin": "2026-02-30"}),
                ("mois impossible", {"fin": "2026-13-01"}),
                ("sans zéros", {"fin": "2027-2-3"}),
                ("sans tirets", {"fin": "20270215"}),
                ("semaine ISO", {"fin": "2027-W07-1"}),
                ("avec heure", {"fin": "2027-02-15T00:00:00"}),
                ("saut de ligne final", {"fin": "2027-02-15\n"}),
                ("chiffres d'une autre écriture", {"fin": "٢٠٢٧-٠٢-١٥"}),
                ("nombre", {"fin": 20270215}),
                ("nul", {"fin": None}),
                ("émission impossible", {"emise_le": "2026-02-30"}),
                ("année zéro", {"emise_le": "0000-01-01"}),
                ("jour minimal : un jour avant déborde", {"emise_le": "0001-01-01",
                                                          "fin": "0001-01-02"}),
                ("jour maximal : la grâce déborde", {"fin": "9999-12-31"})):
            with self.subTest(nom):
                self.assertRefus("dates", licence_de(**remplacements))

    def test_u14_fin_le_jour_de_l_emission_est_valide(self):
        contenu = licence.lire_licence(
            licence_de(emise_le="2026-06-01", fin="2026-06-01"), CLES)
        self.assertEqual(contenu["fin"], contenu["emise_le"])

    def test_motifs_fermes(self):
        self.assertEqual(set(licence.MOTIFS_INVALIDE), {
            "forme", "signature", "type", "format", "produit", "client", "dates", "cles"})
        with self.assertRaises(ValueError):
            licence.LicenceRefusee("autre")


# --------------------------------------------------------------------------
# U5 à U9 : état
# --------------------------------------------------------------------------

def etat_a(jour, contenu=None, mode="exiger", client="cabinet-01"):
    contenu = contenu_de() if contenu is None else contenu
    return licence.etat_licence(mode, contenu, client, jour)


class Etat(unittest.TestCase):

    def test_u5_bornes_de_la_fin(self):
        self.assertEqual(etat_a(FIN)[0], "valide")
        self.assertEqual(etat_a(FIN - UN_JOUR)[0], "valide")
        self.assertEqual(etat_a(FIN + UN_JOUR)[0], "grace")

    def test_u6_bornes_de_la_grace(self):
        self.assertEqual(licence.JOURS_GRACE, 30)
        trente = FIN + datetime.timedelta(days=30)
        self.assertEqual(etat_a(trente)[0], "grace")
        self.assertEqual(etat_a(trente + UN_JOUR)[0], "expiree")
        self.assertEqual(etat_a(trente + datetime.timedelta(days=400))[0], "expiree")

    def test_u6_limite_export_vaut_fin_plus_trente(self):
        for jour in (FIN - UN_JOUR, FIN, FIN + UN_JOUR, FIN + 31 * UN_JOUR):
            etat, fin, limite, motif = etat_a(jour)
            self.assertEqual(fin, FIN)
            self.assertEqual(limite, FIN + datetime.timedelta(days=30))
            self.assertIsNone(motif)

    def test_u6_la_grace_se_calcule_en_jours_calendaires(self):
        # Une date-heure n'est pas un jour : elle se ramène à sa date.
        tard = datetime.datetime(2027, 3, 17, 23, 59, 59)    # fin + 30
        self.assertEqual(etat_a(tard)[0], "grace")
        self.assertEqual(etat_a(tard + datetime.timedelta(seconds=1))[0], "expiree")

    def test_u7_horloge_anterieure_a_l_emission(self):
        avant = EMISE_LE - 2 * UN_JOUR
        etat, fin, limite, motif = etat_a(avant)
        self.assertEqual(etat, "horloge")
        self.assertEqual((fin, limite, motif), (FIN, FIN + 30 * UN_JOUR, None))
        self.assertEqual(etat_a(EMISE_LE - UN_JOUR)[0], "valide")
        self.assertEqual(etat_a(EMISE_LE)[0], "valide")
        self.assertEqual(etat_a(datetime.date(2000, 1, 1))[0], "horloge")

    def test_u8_licence_absente(self):
        self.assertEqual(
            licence.etat_licence("exiger", None, "cabinet-01", FIN),
            ("absente", None, None, None))
        self.assertEqual(
            licence.etat_licence("avertir", None, "cabinet-01", FIN),
            ("absente", None, None, None))

    def test_u9_autre_client_ou_client_non_configure(self):
        for client in ("cabinet-02", None):
            with self.subTest(client=client):
                self.assertEqual(
                    etat_a(FIN, client=client), ("invalide", None, None, "client"))

    def test_le_refus_d_une_licence_donne_invalide_et_son_motif(self):
        for motif in licence.MOTIFS_INVALIDE:
            with self.subTest(motif=motif):
                self.assertEqual(
                    licence.etat_licence(
                        "exiger", licence.LicenceRefusee(motif), "cabinet-01", FIN),
                    ("invalide", None, None, motif))

    def test_mode_inactif_ne_regarde_rien(self):
        # Même une licence expirée depuis des années : « inactive » l'ignore.
        for contenu in (contenu_de(), None, licence.LicenceRefusee("signature")):
            with self.subTest(contenu=contenu):
                self.assertEqual(
                    licence.etat_licence("inactive", contenu, "cabinet-02",
                                         datetime.date(2099, 1, 1)),
                    ("inactive", None, None, None))

    def test_les_etats_rendus_sont_dans_etats(self):
        for jour in (datetime.date(2000, 1, 1), EMISE_LE, FIN, FIN + UN_JOUR,
                     FIN + 31 * UN_JOUR):
            self.assertIn(etat_a(jour)[0], licence.ETATS)

    def test_u13_normaliser_mode(self):
        for valeur in (None, "", "exige", True, False, "EXIGER", "Exiger", " exiger",
                       "exiger\n", 1, 0, [], {}, "avertir ", b"exiger"):
            with self.subTest(valeur=valeur):
                self.assertEqual(licence.normaliser_mode(valeur), "inactive")
        for valeur in licence.MODES:
            self.assertEqual(licence.normaliser_mode(valeur), valeur)
        self.assertEqual(licence.MODES, ("inactive", "avertir", "exiger"))

    def test_u13_une_sous_classe_de_str_n_est_pas_un_mode(self):
        class Texte(str):
            pass
        self.assertEqual(licence.normaliser_mode(Texte("exiger")), "inactive")


# --------------------------------------------------------------------------
# U8, U11, U12 : les fichiers de la racine
# --------------------------------------------------------------------------

class Fichiers(unittest.TestCase):

    def setUp(self):
        self.racine = tempfile.mkdtemp(prefix="bilan-licence-")
        self.addCleanup(shutil.rmtree, self.racine, ignore_errors=True)
        os.mkdir(os.path.join(self.racine, "serveur"))

    def poser(self, relatif, octets):
        with open(os.path.join(self.racine, *relatif.split("/")), "wb") as f:
            f.write(octets)

    def lire(self):
        return licence.lire_depuis_la_racine(self.racine)

    def poser_tout(self, octets=None, cles=None):
        self.poser(licence.NOM_FICHIER_LICENCE, licence_de() if octets is None else octets)
        self.poser(licence.CHEMIN_CLES_LICENCE, liste_de_cles(CLE) if cles is None else cles)

    def test_u1_lecture_depuis_la_racine(self):
        self.poser_tout()
        self.assertEqual(self.lire(), contenu_de())

    def test_u8_fichier_absent(self):
        self.assertIsNone(self.lire())
        # Les clés seules ne changent rien : sans licence, rien à vérifier.
        self.poser(licence.CHEMIN_CLES_LICENCE, liste_de_cles(CLE))
        self.assertIsNone(self.lire())
        # Sans licence, des clés absentes ou corrompues n'en font pas une licence
        # invalide : c'est « absente » qui se dit.
        os.remove(os.path.join(self.racine, "serveur", "cles_licence.json"))
        self.assertIsNone(self.lire())

    def test_u8_licence_dossier_ou_illisible(self):
        os.mkdir(os.path.join(self.racine, licence.NOM_FICHIER_LICENCE))
        self.poser(licence.CHEMIN_CLES_LICENCE, liste_de_cles(CLE))
        refus = self.lire()
        self.assertIsInstance(refus, licence.LicenceRefusee)
        self.assertEqual(refus.motif, "forme")

    def test_u11_cles_de_licence_absentes(self):
        self.poser(licence.NOM_FICHIER_LICENCE, licence_de())
        refus = self.lire()
        self.assertIsInstance(refus, licence.LicenceRefusee)
        self.assertEqual(refus.motif, "cles")

    def test_u11_cles_de_licence_invalides(self):
        for nom, octets in (
                ("pas du JSON", b"{"),
                ("liste vide", b'{"format": 1, "cles": []}'),
                ("format inconnu", b'{"format": 2, "cles": []}'),
                ("clé trop courte", json.dumps({"format": 1, "cles": [
                    {"nom": "licence-essai", "publique": "ab"}]}).encode()),
                ("clé d'ordre faible", json.dumps({"format": 1, "cles": [
                    {"nom": "licence-essai", "publique": "01" + "00" * 31}]}).encode()),
                ("trop grand", b" " * (paquet_signe.TAILLE_MAX_CLES + 1))):
            with self.subTest(nom):
                self.poser_tout(cles=octets)
                refus = self.lire()
                self.assertIsInstance(refus, licence.LicenceRefusee)
                self.assertEqual(refus.motif, "cles")

    def test_u12_une_cle_dans_les_deux_listes_est_refusee(self):
        self.poser_tout()
        self.poser(licence.CHEMIN_CLES_PUBLICATION, liste_de_cles(CLE))
        refus = self.lire()
        self.assertIsInstance(refus, licence.LicenceRefusee)
        self.assertEqual(refus.motif, "cles")

    def test_u12_une_cle_de_publication_distincte_ne_gene_pas(self):
        self.poser_tout()
        self.poser(licence.CHEMIN_CLES_PUBLICATION, liste_de_cles(CLE_ETRANGERE))
        self.assertEqual(self.lire(), contenu_de())

    def test_u12_une_liste_de_publication_illisible_refuse_par_prudence(self):
        # La séparation des rôles ne se vérifie plus : on refuse. Un état invalide
        # ne refuse jamais d'export, la prudence ne coûte rien.
        self.poser_tout()
        self.poser(licence.CHEMIN_CLES_PUBLICATION, b"pas du JSON")
        refus = self.lire()
        self.assertIsInstance(refus, licence.LicenceRefusee)
        self.assertEqual(refus.motif, "cles")

    def test_u12_charger_cles_licence_directement(self):
        liste = liste_de_cles(CLE, CLE_ETRANGERE)
        self.assertEqual(licence.charger_cles_licence(liste, None), (CLE, CLE_ETRANGERE))
        with self.assertRaises(licence.LicenceRefusee):
            licence.charger_cles_licence(liste, liste_de_cles(CLE_ETRANGERE))

    def test_licence_mal_signee_ou_tronquee(self):
        for nom, octets, motif in (
                ("signée par une autre clé", licence_de(graine=GRAINE_ETRANGERE),
                 "signature"),
                ("tronquée", licence_de()[:60], "forme"),
                ("vide", b"", "forme")):
            with self.subTest(nom):
                self.poser_tout(octets=octets)
                refus = self.lire()
                self.assertIsInstance(refus, licence.LicenceRefusee)
                self.assertEqual(refus.motif, motif)

    def test_lecture_bornee(self):
        self.poser_tout(octets=b" " * (licence.TAILLE_MAX_LICENCE * 4))
        self.assertEqual(self.lire().motif, "forme")

    def test_empreintes_changent_avec_chaque_fichier(self):
        vides = licence.empreintes_des_fichiers(self.racine)
        self.assertEqual(vides, (None, None, None))
        self.poser_tout()
        posees = licence.empreintes_des_fichiers(self.racine)
        self.assertIsNotNone(posees[0])
        self.assertIsNotNone(posees[1])
        self.assertIsNone(posees[2])
        self.poser(licence.CHEMIN_CLES_PUBLICATION, liste_de_cles(CLE_ETRANGERE))
        self.assertNotEqual(licence.empreintes_des_fichiers(self.racine), posees)


# --------------------------------------------------------------------------
# U15 et la veille : état du serveur
# --------------------------------------------------------------------------

class EtatCourant(unittest.TestCase):
    """serveur.etat_licence_courant, son cache et sa veille, sur une racine jetable."""

    def setUp(self):
        self.racine = tempfile.mkdtemp(prefix="bilan-licence-")
        self.addCleanup(shutil.rmtree, self.racine, ignore_errors=True)
        os.mkdir(os.path.join(self.racine, "serveur"))
        for cible in (
                unittest.mock.patch.object(serveur, "RACINE", self.racine),
                unittest.mock.patch.object(serveur, "LICENCE_MODE", "exiger"),
                unittest.mock.patch.object(serveur, "LICENCE_CLIENT", "cabinet-01"),
                unittest.mock.patch.dict(serveur._CACHE_LICENCE,
                                         {"empreintes": None, "contenu": None}),
                unittest.mock.patch.dict(serveur._VEILLE_LICENCE,
                                         {"etat": None, "mono": None})):
            cible.start()
            self.addCleanup(cible.stop)

    def poser(self, relatif, octets, secondes=None):
        chemin = os.path.join(self.racine, *relatif.split("/"))
        with open(chemin, "wb") as f:
            f.write(octets)
        if secondes is not None:
            # Une date de modification imposée : deux écritures rapprochées peuvent
            # sinon porter la même (horloge grossière de certains systèmes de fichiers).
            os.utime(chemin, (secondes, secondes))

    def poser_tout(self, secondes=1_700_000_000, **remplacements):
        self.poser(licence.NOM_FICHIER_LICENCE, licence_de(**remplacements), secondes)
        self.poser(licence.CHEMIN_CLES_LICENCE, liste_de_cles(CLE), secondes)

    def espionner_lectures(self):
        reel = licence.lire_depuis_la_racine
        espion = unittest.mock.Mock(side_effect=reel)
        patch = unittest.mock.patch.object(licence, "lire_depuis_la_racine", espion)
        patch.start()
        self.addCleanup(patch.stop)
        return espion

    def test_etat_courant_selon_la_date_injectee(self):
        self.poser_tout()
        self.assertEqual(serveur.etat_licence_courant(FIN)[0], "valide")
        self.assertEqual(serveur.etat_licence_courant(FIN + UN_JOUR)[0], "grace")
        self.assertEqual(serveur.etat_licence_courant(FIN + 31 * UN_JOUR)[0], "expiree")
        self.assertEqual(serveur.etat_licence_courant(EMISE_LE - 5 * UN_JOUR)[0], "horloge")

    def test_u15_meme_empreinte_pas_de_relecture(self):
        self.poser_tout()
        lectures = self.espionner_lectures()
        for _ in range(5):
            serveur.etat_licence_courant(FIN)
        self.assertEqual(lectures.call_count, 1)

    def test_u15_la_date_se_recalcule_malgre_le_cache(self):
        self.poser_tout()
        lectures = self.espionner_lectures()
        self.assertEqual(serveur.etat_licence_courant(FIN)[0], "valide")
        self.assertEqual(serveur.etat_licence_courant(FIN + UN_JOUR)[0], "grace")
        self.assertEqual(serveur.etat_licence_courant(FIN + 31 * UN_JOUR)[0], "expiree")
        self.assertEqual(lectures.call_count, 1)

    def test_u15_fichier_remplace_nouvel_etat(self):
        self.poser_tout(fin="2026-03-01")
        lectures = self.espionner_lectures()
        jour = datetime.date(2026, 6, 1)
        self.assertEqual(serveur.etat_licence_courant(jour)[0], "expiree")
        # Remplacée par une licence plus longue, de MÊME taille : seule la date de
        # modification la distingue.
        self.poser_tout(secondes=1_700_000_100, fin="2026-12-01")
        etat, fin, _, _ = serveur.etat_licence_courant(jour)
        self.assertEqual((etat, fin), ("valide", datetime.date(2026, 12, 1)))
        self.assertEqual(lectures.call_count, 2)

    def test_u15_fichier_pose_apres_coup(self):
        lectures = self.espionner_lectures()
        self.assertEqual(serveur.etat_licence_courant(FIN)[0], "absente")
        self.assertEqual(serveur.etat_licence_courant(FIN)[0], "absente")
        self.assertEqual(lectures.call_count, 1)
        self.poser_tout()
        self.assertEqual(serveur.etat_licence_courant(FIN)[0], "valide")
        self.assertEqual(lectures.call_count, 2)

    def test_u15_fichier_efface_apres_coup(self):
        self.poser_tout()
        self.assertEqual(serveur.etat_licence_courant(FIN)[0], "valide")
        os.remove(os.path.join(self.racine, licence.NOM_FICHIER_LICENCE))
        self.assertEqual(serveur.etat_licence_courant(FIN)[0], "absente")

    def test_u15_cles_remplacees(self):
        self.poser_tout()
        self.assertEqual(serveur.etat_licence_courant(FIN)[0], "valide")
        self.poser(licence.CHEMIN_CLES_LICENCE, liste_de_cles(CLE_ETRANGERE),
                   1_700_000_200)
        self.assertEqual(serveur.etat_licence_courant(FIN)[:1], ("invalide",))
        self.assertEqual(serveur.etat_licence_courant(FIN)[3], "signature")

    def test_u15_cle_de_publication_posee_apres_coup(self):
        self.poser_tout()
        self.assertEqual(serveur.etat_licence_courant(FIN)[0], "valide")
        self.poser(licence.CHEMIN_CLES_PUBLICATION, liste_de_cles(CLE), 1_700_000_300)
        self.assertEqual(serveur.etat_licence_courant(FIN)[3], "cles")

    def test_mode_inactif_n_ouvre_aucun_fichier(self):
        self.poser_tout()
        lectures = self.espionner_lectures()
        with unittest.mock.patch.object(serveur, "LICENCE_MODE", "inactive"), \
                unittest.mock.patch.object(licence, "empreintes_des_fichiers",
                                           side_effect=OSError("ne doit pas être lu")):
            self.assertEqual(serveur.etat_licence_courant(FIN),
                             ("inactive", None, None, None))
        self.assertEqual(lectures.call_count, 0)

    def test_client_non_configure(self):
        self.poser_tout()
        with unittest.mock.patch.object(serveur, "LICENCE_CLIENT", None):
            self.assertEqual(serveur.etat_licence_courant(FIN),
                             ("invalide", None, None, "client"))

    def test_une_empreinte_inutilisable_ne_se_met_pas_en_cache(self):
        self.poser_tout()
        lectures = self.espionner_lectures()
        with unittest.mock.patch.object(licence, "empreintes_des_fichiers",
                                        return_value=None):
            serveur.etat_licence_courant(FIN)
            serveur.etat_licence_courant(FIN)
        self.assertEqual(lectures.call_count, 2)

    def test_client_attendu_licence_lu_comme_maj(self):
        self.assertEqual(serveur.client_attendu_licence(
            {"mise_a_jour": {"client": "cabinet-07"}}), "cabinet-07")
        for config in ({}, {"mise_a_jour": None}, {"mise_a_jour": "cabinet-01"},
                       {"mise_a_jour": {}}, {"mise_a_jour": {"client": 1}},
                       {"mise_a_jour": {"client": "Cabinet-01"}},
                       {"mise_a_jour": {"client": "cabinet-01\n"}}, None):
            with self.subTest(config=config):
                self.assertIsNone(serveur.client_attendu_licence(config))

    # --- veille ---------------------------------------------------------------

    def veiller(self, jour, instant):
        with unittest.mock.patch.object(serveur, "journaliser_technique") as ecrit:
            serveur.veiller_licence(jour, mono=lambda: instant)
        return [appel.args for appel in ecrit.call_args_list]

    def test_veille_ecrit_au_premier_appel_puis_au_changement(self):
        self.poser_tout()
        self.assertEqual(self.veiller(FIN, 0), [("LICENCE", "mode=exiger etat=valide")])
        self.assertEqual(self.veiller(FIN - 5 * UN_JOUR, 10), [])
        self.assertEqual(self.veiller(FIN + UN_JOUR, 20),
                         [("LICENCE", "mode=exiger etat=grace")])
        self.assertEqual(self.veiller(FIN + 31 * UN_JOUR, 30),
                         [("LICENCE", "mode=exiger etat=expiree")])

    def test_veille_etat_nominal_jamais_repete(self):
        self.poser_tout()
        self.assertEqual(len(self.veiller(FIN, 0)), 1)
        self.assertEqual(self.veiller(FIN, 10 * 24 * 3600), [])

    def test_veille_rappelle_chaque_jour_hors_etat_nominal(self):
        self.poser_tout()
        jour = FIN + 5 * UN_JOUR
        self.assertEqual(len(self.veiller(jour, 1000)), 1)
        self.assertEqual(self.veiller(jour, 1000 + serveur.INTERVALLE_RAPPEL_LICENCE - 1), [])
        self.assertEqual(self.veiller(jour, 1000 + serveur.INTERVALLE_RAPPEL_LICENCE),
                         [("LICENCE", "mode=exiger etat=grace")])

    def test_veille_mode_inactif(self):
        with unittest.mock.patch.object(serveur, "LICENCE_MODE", "inactive"):
            self.assertEqual(self.veiller(FIN, 0),
                             [("LICENCE", "mode=inactive etat=inactive")])
            self.assertEqual(self.veiller(FIN, 10 ** 7), [])

    def test_veille_invalide_donne_son_motif(self):
        self.poser(licence.NOM_FICHIER_LICENCE, licence_de(graine=GRAINE_ETRANGERE))
        self.poser(licence.CHEMIN_CLES_LICENCE, liste_de_cles(CLE))
        self.assertEqual(self.veiller(FIN, 0), [
            ("LICENCE", "mode=exiger etat=invalide motif=signature")])

    def test_veille_licence_absente(self):
        self.assertEqual(self.veiller(FIN, 0), [("LICENCE", "mode=exiger etat=absente")])

    def test_detail_licence_jetons_fermes(self):
        for mode in licence.MODES:
            for etat in licence.ETATS:
                for motif in (None,) + licence.MOTIFS_INVALIDE:
                    detail = serveur.detail_licence(mode, etat, motif)
                    attendu = r"mode=(%s) etat=(%s)( motif=(%s))?" % (
                        "|".join(licence.MODES), "|".join(licence.ETATS),
                        "|".join(licence.MOTIFS_INVALIDE))
                    self.assertRegex(detail, "^" + attendu + "$")
                    # Le motif n'accompagne que « invalide ».
                    self.assertEqual("motif=" in detail, etat == "invalide")
        # Un jeton hors vocabulaire ne passe pas.
        piege = serveur.detail_licence("cabinet-01", "2027-02-15", "/chemin/x")
        self.assertNotIn("cabinet-01", piege)
        self.assertNotIn("2027", piege)
        self.assertNotIn("/", piege)

    def test_licence_dans_le_vocabulaire_technique(self):
        self.assertIn("LICENCE", serveur.EVENEMENTS_TECHNIQUES)
        self.assertIn("licence", serveur.ROUTES_TECHNIQUES)
        self.assertEqual(serveur.classe_route("/licence"), "licence")
        self.assertEqual(serveur.classe_route("/licence/x"), "autre")
        for cle in ("licence_mode", "licence_etat", "licence_fin"):
            self.assertIn(cle, serveur.CLES_ETAT)

    def test_etat_construit(self):
        self.poser_tout()
        with unittest.mock.patch.object(serveur, "etat_licence_courant",
                                        return_value=("grace", FIN, FIN, None)):
            etat = serveur.construire_etat(serveur.CONFIG_DEFAUT, self.racine)
        self.assertEqual((etat["licence_mode"], etat["licence_etat"], etat["licence_fin"]),
                         ("exiger", "grace", FIN.isoformat()))
        self.assertEqual(set(etat), set(serveur.CLES_ETAT))

    def test_page_etat_dit_la_licence_sans_client(self):
        for etat_licence, fin, attendu in (
                ("valide", "2027-02-15", "valide jusqu'au 2027-02-15"),
                ("grace", "2027-02-15", "export possible jusqu'au 2027-03-17"),
                ("expiree", "2027-02-15", "grâce terminée le 2027-03-17"),
                ("absente", None, "aucune licence trouvée"),
                ("invalide", None, "licence illisible ou refusée"),
                ("horloge", "2027-02-15", "horloge de ce PC")):
            with self.subTest(etat_licence):
                with unittest.mock.patch.object(
                        serveur, "etat_licence_courant",
                        return_value=(etat_licence, FIN if fin else None, None, "client")):
                    etat = serveur.construire_etat(serveur.CONFIG_DEFAUT, self.racine)
                texte = serveur._texte_licence(dict(etat, licence_fin=fin))
                self.assertIn(attendu, texte)
                self.assertNotIn("cabinet-", texte)
                self.assertNotIn("client", texte.replace("licence_mode", ""))
                page = serveur.rendre_etat_html(etat)
                self.assertIn("<th>Licence</th>", page)
                self.assertNotIn("cabinet-", page)
        inactif = serveur._texte_licence({
            "licence_mode": "inactive", "licence_etat": "inactive", "licence_fin": None})
        self.assertIn("licence_mode", inactif)


# --------------------------------------------------------------------------
# G1 à G5 : gardes statiques
# --------------------------------------------------------------------------

def lire_texte(chemin):
    with open(chemin, encoding="utf-8") as f:
        return f.read()


def fonction_de_la_classe(arbre, classe, nom):
    trouvees = [n for c in arbre.body
                if isinstance(c, ast.ClassDef) and c.name == classe
                for n in c.body
                if isinstance(n, ast.FunctionDef) and n.name == nom]
    return trouvees


class Gardes(unittest.TestCase):

    def test_g1_la_licence_est_hors_de_portee_d_un_paquet(self):
        self.assertFalse(maj.chemin_admis(licence.NOM_FICHIER_LICENCE))
        # Contre-épreuve : la fonction admet bien un chemin de serveur/.
        self.assertTrue(maj.chemin_admis("serveur/serveur.py"))

    def test_g1_le_module_est_une_piece_indispensable(self):
        self.assertIn("serveur/licence.py", maj.PIECES_INDISPENSABLES)
        self.assertTrue(maj.chemin_admis("serveur/licence.py"))

    def test_g1_la_fabrique_de_paquet_exige_le_module(self):
        texte = lire_texte(os.path.join(PROJET, "outils", "faire-paquet.sh"))
        boucle = re.search(r"for obligatoire in(.*?); do", texte, re.DOTALL)
        # Ancrage : le script est bien lu, et la liste contient ses voisines.
        self.assertIsNotNone(boucle)
        liste = boucle.group(1)
        self.assertIn("$PAQUET/serveur/maj.py", liste)
        self.assertIn("$PAQUET/serveur/paquet_signe.py", liste)
        self.assertIn("$PAQUET/serveur/licence.py", liste)

    def test_g1_les_pieces_obligatoires_de_la_fabrique_couvrent_les_pieces_de_maj(self):
        # Les deux listes se décrivent mutuellement : un module exigé à
        # l'installation doit l'être aussi à la fabrication (sauf la liste de clés,
        # que le dépôt ne porte pas encore).
        texte = lire_texte(os.path.join(PROJET, "outils", "faire-paquet.sh"))
        liste = re.search(r"for obligatoire in(.*?); do", texte, re.DOTALL).group(1)
        for piece in maj.PIECES_INDISPENSABLES:
            # serveur.py n'est pas dans la liste de la fabrique : le script le
            # suppose (sans lui, le paquet n'aurait plus rien à servir).
            if (piece.startswith("serveur/") and piece.endswith(".py")
                    and piece != "serveur/serveur.py"):
                with self.subTest(piece=piece):
                    self.assertIn("$PAQUET/" + piece, liste)

    def test_g2_le_motif_de_la_ci_attrape_la_licence(self):
        motif = lire_motif_des_secrets()
        self.assertRegex(licence.NOM_FICHIER_LICENCE, motif)
        self.assertRegex("sous/dossier/" + licence.NOM_FICHIER_LICENCE, motif)
        # Ancrage : le motif extrait attrape un autre secret connu, et laisse passer
        # un fichier ordinaire.
        self.assertRegex("config.json", motif)
        self.assertNotRegex("serveur/licence.py", motif)

    @unittest.skipUnless(shutil.which("git"), "git requis")
    def test_g2_gitignore_ignore_la_licence(self):
        for chemin in (licence.NOM_FICHIER_LICENCE,):
            resultat = subprocess.run(
                ["git", "check-ignore", "-q", chemin], cwd=PROJET,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.assertEqual(resultat.returncode, 0, resultat.stderr)
        # Contre-épreuve : le module, lui, est suivi, donc pas ignoré.
        resultat = subprocess.run(
            ["git", "check-ignore", "-q", "serveur/licence.py"], cwd=PROJET,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(resultat.returncode, 1)

    def test_g3_le_depot_ne_connait_pas_la_licence(self):
        arbre = ast.parse(lire_texte(serveur.__file__))
        fonctions = []
        for nom in ("traiter_post", "do_POST"):
            trouvees = fonction_de_la_classe(arbre, "Gestionnaire", nom)
            # Ancrage : chaque méthode est trouvée, une seule fois.
            self.assertEqual(len(trouvees), 1, nom)
            fonctions.extend(trouvees)
        # Ancrage : traiter_post est bien la méthode qui écrit le PDF.
        appels = {n.func.id if isinstance(n.func, ast.Name) else getattr(n.func, "attr", "")
                  for n in ast.walk(fonctions[0]) if isinstance(n, ast.Call)}
        self.assertIn("ecrire_atomiquement", appels)

        for fonction in fonctions:
            noms = []
            for noeud in ast.walk(fonction):
                if isinstance(noeud, ast.Name):
                    noms.append(noeud.id)
                elif isinstance(noeud, ast.Attribute):
                    noms.append(noeud.attr)
                elif isinstance(noeud, ast.arg):
                    noms.append(noeud.arg)
                elif isinstance(noeud, ast.Constant) and isinstance(noeud.value, str):
                    noms.append(noeud.value)
                elif isinstance(noeud, ast.FunctionDef):
                    noms.append(noeud.name)
            # Ancrage : la méthode a bien été parcourue, pas une coquille vide.
            self.assertGreater(len(noms), 50 if fonction.name == "traiter_post" else 3)
            self.assertEqual(
                [n for n in noms if "licence" in n.casefold()], [],
                "%s ne doit rien savoir de la licence : un refus du dépôt "
                "effacerait des bilans en file" % fonction.name)

    def test_g4_licence_py_ne_parle_pas_au_reseau_et_n_ecrit_pas(self):
        arbre = ast.parse(lire_texte(licence.__file__))
        interdits = {"socket", "ssl", "http", "urllib", "ftplib", "smtplib", "xmlrpc",
                     "asyncio", "subprocess", "shutil", "tempfile"}
        importes = set()
        for noeud in ast.walk(arbre):
            if isinstance(noeud, ast.Import):
                importes.update(a.name.split(".")[0] for a in noeud.names)
            elif isinstance(noeud, ast.ImportFrom) and noeud.module and noeud.level == 0:
                importes.add(noeud.module.split(".")[0])
        # Ancrage : les imports sont bien lus.
        self.assertIn("base64", importes)
        self.assertIn("paquet_signe", importes)
        self.assertEqual(sorted(importes & interdits), [])

        ouvertures = 0
        for noeud in ast.walk(arbre):
            if not isinstance(noeud, ast.Call):
                continue
            nom = noeud.func.id if isinstance(noeud.func, ast.Name) else getattr(
                noeud.func, "attr", "")
            if nom == "open":
                ouvertures += 1
                modes = [a for a in noeud.args[1:2]] + [
                    k.value for k in noeud.keywords if k.arg == "mode"]
                self.assertEqual(len(modes), 1, "mode explicite attendu")
                self.assertIsInstance(modes[0], ast.Constant)
                self.assertEqual(modes[0].value, "rb")
            # Aucune autre écriture : ni os.*, ni méthode d'écriture d'un fichier.
            self.assertNotIn(nom, (
                "write", "writelines", "write_text", "write_bytes", "replace", "remove",
                "unlink", "rename", "makedirs", "mkdir", "rmdir", "truncate", "utime",
                "chmod", "fdopen", "connect", "urlopen"), nom)
        self.assertGreaterEqual(ouvertures, 1)

    def test_g5_script_ne_connait_pas_la_duree_de_la_grace(self):
        script = lire_texte(os.path.join(PROJET, "formulaire", "script.js"))
        debut = script.index("/* ===================== Licence d'abonnement (C8-T1)")
        fin = script.index("/* ===================== Fin de la licence d'abonnement")
        bloc = script[debut:fin]
        # Ancrage : le bloc extrait est bien celui de la licence.
        self.assertIn("function chargerLicence", bloc)
        self.assertIn("function exportBloque", bloc)
        self.assertNotIn("JOURS_GRACE", script)
        self.assertNotRegex(bloc, r"\b30\b")
        for ligne in script.splitlines():
            if re.search(r"licence|gr[aâ]ce", ligne, re.IGNORECASE):
                self.assertNotRegex(ligne, r"\b30\b", ligne)

    def test_g5_les_vocabulaires_du_navigateur_sont_ceux_du_serveur(self):
        script = lire_texte(os.path.join(PROJET, "formulaire", "script.js"))

        def liste(nom):
            m = re.search(r"const %s = \[(.*?)\];" % nom, script, re.DOTALL)
            self.assertIsNotNone(m, nom)
            return tuple(re.findall(r'"([^"]+)"', m.group(1)))
        self.assertEqual(liste("MODES_LICENCE"), licence.MODES)
        self.assertEqual(liste("ETATS_LICENCE"), licence.ETATS)

    def test_a_la_main_le_nom_du_fichier_est_une_constante_unique(self):
        # La fiche, l'outil et le serveur parlent du même fichier.
        self.assertEqual(licence.NOM_FICHIER_LICENCE, "licence-abonnement.json")
        self.assertEqual(licence.CHEMIN_CLES_LICENCE, "serveur/cles_licence.json")
        # Pas d'assertion d'absence de ce fichier : la fiche (docs/cle-licence.md §4)
        # demande de le versionner, et le premier geste de l'éditeur ne doit pas
        # faire rougir main. Sa séparation d'avec les clés de publication est gardée
        # par SeparationDesClesVersionnees.

    def test_aucun_assert_nu_dans_le_module(self):
        arbre = ast.parse(lire_texte(licence.__file__))
        self.assertEqual([n for n in ast.walk(arbre) if isinstance(n, ast.Assert)], [])


# --------------------------------------------------------------------------
# I1 à I5 : un vrai serveur, dans un bac à sable
# --------------------------------------------------------------------------

def jour_relatif(decalage):
    return (datetime.date.today() + datetime.timedelta(days=decalage)).isoformat()


def verifier_separation_des_cles_versionnees(racine):
    """Les listes de clés VERSIONNÉES de `racine` ne partagent aucune clé (D-L3).

    Les fichiers sont ceux que Git suit (`git ls-files -z`), la vérification est celle du
    serveur (`licence.charger_cles_licence`) : rien n'est recopié. Rend les noms des
    listes examinées ; lève LicenceRefusee si elles se recouvrent ou ne se lisent pas."""
    sortie = subprocess.run(
        ["git", "ls-files", "-z", "--", licence.CHEMIN_CLES_LICENCE,
         licence.CHEMIN_CLES_PUBLICATION],
        cwd=racine, stdout=subprocess.PIPE, check=True).stdout
    suivis = [n.decode("utf-8") for n in sortie.split(b"\0") if n]
    octets = {}
    for nom in suivis:
        with open(os.path.join(racine, *nom.split("/")), "rb") as f:
            octets[nom] = f.read()
    if licence.CHEMIN_CLES_LICENCE in octets:
        licence.charger_cles_licence(octets[licence.CHEMIN_CLES_LICENCE],
                                     octets.get(licence.CHEMIN_CLES_PUBLICATION))
    return sorted(octets)


@unittest.skipUnless(shutil.which("git"), "git requis")
class SeparationDesClesVersionnees(unittest.TestCase):
    """Complète U12 : la séparation des rôles se garde aussi dans le dépôt, avant que
    quelqu'un n'y versionne une clé de licence dans la liste de publication (qui ferait
    accepter par maj.py les paquets qu'elle signe)."""

    def depot_jetable(self, licence_octets, publication_octets, suivre_publication=True):
        racine = tempfile.mkdtemp(prefix="bilan-cles-versionnees-")
        self.addCleanup(shutil.rmtree, racine, ignore_errors=True)
        os.mkdir(os.path.join(racine, "serveur"))
        subprocess.run(["git", "init", "-q"], cwd=racine, check=True)
        a_suivre = []
        for relatif, octets, suivre in (
                (licence.CHEMIN_CLES_LICENCE, licence_octets, True),
                (licence.CHEMIN_CLES_PUBLICATION, publication_octets, suivre_publication)):
            with open(os.path.join(racine, *relatif.split("/")), "wb") as f:
                f.write(octets)
            if suivre:
                a_suivre.append(relatif)
        subprocess.run(["git", "add", "--"] + a_suivre, cwd=racine, check=True)
        return racine

    def test_les_listes_versionnees_du_depot_sont_disjointes(self):
        # Aujourd'hui aucune clé réelle n'est versionnée : la garde mord dès que la
        # première l'est (les trois tests suivants le prouvent sur un dépôt jetable).
        verifier_separation_des_cles_versionnees(PROJET)

    def test_la_garde_mord_quand_les_deux_listes_versionnees_se_recouvrent(self):
        racine = self.depot_jetable(liste_de_cles(CLE), liste_de_cles(CLE_ETRANGERE, CLE))
        with self.assertRaises(licence.LicenceRefusee) as contexte:
            verifier_separation_des_cles_versionnees(racine)
        self.assertEqual(contexte.exception.motif, "cles")

    def test_la_garde_laisse_passer_deux_listes_disjointes(self):
        racine = self.depot_jetable(liste_de_cles(CLE), liste_de_cles(CLE_ETRANGERE))
        self.assertEqual(verifier_separation_des_cles_versionnees(racine),
                         sorted([licence.CHEMIN_CLES_LICENCE, licence.CHEMIN_CLES_PUBLICATION]))

    def test_une_liste_de_licence_versionnee_illisible_est_refusee(self):
        racine = self.depot_jetable(b"{pas du json", liste_de_cles(CLE_ETRANGERE))
        with self.assertRaises(licence.LicenceRefusee):
            verifier_separation_des_cles_versionnees(racine)


class BacDeLicence(object):
    """Un serveur complet, démarré dans son bac à sable, avec ses fichiers de
    licence posés AVANT le démarrage. Le bac est jetable et ne contient aucune
    donnée d'un cabinet."""

    def __init__(self, test, config_extra=None, licence_octets=None, cles=True,
                 publication=None):
        def avant(dossier):
            if licence_octets is not None:
                self.ecrire(dossier, licence.NOM_FICHIER_LICENCE, licence_octets)
            if cles:
                self.ecrire(dossier, licence.CHEMIN_CLES_LICENCE,
                            liste_de_cles(CLE) if cles is True else cles)
            if publication is not None:
                self.ecrire(dossier, licence.CHEMIN_CLES_PUBLICATION, publication)

        config = {"mise_a_jour": {"client": "cabinet-01"}}
        config.update(config_extra or {})
        self.dossier, self.port, self.processus = demarrer_sandbox_court(
            config, attendre_demarrage_technique=True, avant_demarrage=avant)
        test.addCleanup(self.arreter)
        # Le serveur écrit une ligne par requête sur sa sortie : un tube jamais lu
        # finit plein, et sous Windows fige le serveur (sauf /sante).
        self.sortie = []
        self.lecteur = threading.Thread(
            target=lambda: self.sortie.extend(iter(self.processus.stdout.readline, "")),
            daemon=True)
        self.lecteur.start()
        self.contexte = ssl.create_default_context(
            cafile=os.path.join(self.dossier, "autorite.crt"))
        attendre_lignes_technique(self.dossier, "LICENCE", 1)

    @staticmethod
    def ecrire(dossier, relatif, octets):
        chemin = os.path.join(dossier, *relatif.split("/"))
        with open(chemin, "wb") as f:
            f.write(octets)

    def arreter(self):
        if self.processus.poll() is None:
            self.processus.terminate()
            try:
                self.processus.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.processus.kill()
                self.processus.wait(timeout=10)
        # Le lecteur voit la fin du tube quand le processus meurt ; le tube se ferme
        # ensuite (sans quoi Python signale un fichier resté ouvert).
        self.lecteur.join(10)
        self.processus.stdout.close()
        shutil.rmtree(self.dossier, ignore_errors=True)

    def requete(self, methode, chemin, authentifie=True, json_demande=False, corps=None):
        entetes = {}
        if authentifie:
            jeton = base64.b64encode(("%s:%s" % (UTILISATEUR, MOT_DE_PASSE)).encode("utf-8"))
            entetes["Authorization"] = "Basic " + jeton.decode("ascii")
        if json_demande:
            entetes["Accept"] = "application/json"
        connexion = http.client.HTTPSConnection(
            "127.0.0.1", self.port, context=self.contexte, timeout=20)
        try:
            connexion.request(methode, chemin, body=corps, headers=entetes)
            reponse = connexion.getresponse()
            return reponse.status, dict(reponse.getheaders()), reponse.read()
        finally:
            connexion.close()

    def deposer(self, nom, contenu):
        """POST /depot comme la tablette : le nom voyage en base64 dans X-Fichier."""
        jeton = base64.b64encode(("%s:%s" % (UTILISATEUR, MOT_DE_PASSE)).encode("utf-8"))
        connexion = http.client.HTTPSConnection(
            "127.0.0.1", self.port, context=self.contexte, timeout=20)
        try:
            connexion.request("POST", "/depot", body=contenu, headers={
                "Authorization": "Basic " + jeton.decode("ascii"),
                "X-Fichier": base64.b64encode(nom.encode("utf-8")).decode("ascii"),
                "Content-Type": "application/pdf"})
            reponse = connexion.getresponse()
            return reponse.status, json.loads(reponse.read().decode("utf-8"))
        finally:
            connexion.close()

    def licence(self):
        statut, _, corps = self.requete("GET", "/licence")
        if statut != 200:
            raise AssertionError("GET /licence : %s" % statut)
        return json.loads(corps.decode("utf-8"))

    def lignes(self, evenement="LICENCE"):
        chemin = os.path.join(self.dossier, "technique.log")
        with open(chemin, encoding="utf-8") as f:
            return [l for l in f.read().splitlines() if l.split(" ", 2)[1:2] == [evenement]]

    def poser_licence(self, octets, secondes):
        """Remplace la licence du bac PENDANT que le serveur tourne, comme un
        `Copy-Item -Force` en séance, avec une date de modification imposée."""
        chemin = os.path.join(self.dossier, licence.NOM_FICHIER_LICENCE)
        with open(chemin, "wb") as f:
            f.write(octets)
        os.utime(chemin, (secondes, secondes))


def licence_relative(fin, **remplacements):
    """Une licence dont la fin tombe `fin` jours après aujourd'hui (négatif : avant),
    émise un an avant sa fin."""
    return licence_de(emise_le=jour_relatif(fin - 365), fin=jour_relatif(fin),
                      **remplacements)


@unittest.skipIf(cryptography_absente(), "cryptography requis pour fabriquer les certificats")
class IntegrationInactive(unittest.TestCase):

    def test_i1_sans_reglage_la_licence_est_inactive(self):
        bac = BacDeLicence(self)
        self.assertEqual(bac.licence(), {
            "mode": "inactive", "etat": "inactive", "fin": None, "limite_export": None})
        lignes = bac.lignes()
        self.assertEqual(len(lignes), 1)
        self.assertTrue(lignes[0].endswith(" LICENCE mode=inactive etat=inactive"),
                        lignes[0])

    def test_i1_valeur_inconnue_vaut_inactive_meme_avec_une_licence_expiree(self):
        for valeur in ("exige", "EXIGER", True, 1, None):
            with self.subTest(valeur=valeur):
                bac = BacDeLicence(self, {"licence_mode": valeur},
                                   licence_octets=licence_relative(-200))
                self.assertEqual(bac.licence()["mode"], "inactive")
                self.assertEqual(bac.licence()["etat"], "inactive")
                self.assertTrue(bac.lignes()[0].endswith("mode=inactive etat=inactive"))

    def test_i5_etat_porte_trois_cles_licence_en_mode_inactif(self):
        bac = BacDeLicence(self)
        statut, _, corps = bac.requete("GET", "/etat", json_demande=True)
        self.assertEqual(statut, 200)
        etat = json.loads(corps.decode("utf-8"))
        self.assertEqual(set(etat), set(serveur.CLES_ETAT))
        self.assertEqual(
            (etat["licence_mode"], etat["licence_etat"], etat["licence_fin"]),
            ("inactive", "inactive", None))


@unittest.skipIf(cryptography_absente(), "cryptography requis pour fabriquer les certificats")
class IntegrationExiger(unittest.TestCase):
    """Un serveur en mode `exiger`, licence valide jusqu'à dans dix jours."""

    def setUp(self):
        self.bac = BacDeLicence(self, {"licence_mode": "exiger"},
                                licence_octets=licence_relative(10))

    def test_i2_route_authentifiee_aux_quatre_cles(self):
        statut, entetes, corps = self.bac.requete("GET", "/licence")
        self.assertEqual(statut, 200)
        self.assertTrue(entetes["Content-Type"].startswith("application/json"))
        self.assertEqual(entetes["Cache-Control"], "no-store")
        donnees = json.loads(corps.decode("utf-8"))
        self.assertEqual(set(donnees), {"mode", "etat", "fin", "limite_export"})
        self.assertEqual(donnees, {
            "mode": "exiger", "etat": "valide", "fin": jour_relatif(10),
            "limite_export": jour_relatif(40)})
        # Rien d'identifiant dans le corps.
        self.assertNotIn(b"cabinet-", corps)
        self.assertNotIn(b"motif", corps)

    def test_i2_head_sans_corps_et_sans_identifiants_401(self):
        statut, entetes, corps = self.bac.requete("HEAD", "/licence")
        self.assertEqual(statut, 200)
        self.assertEqual(corps, b"")
        self.assertGreater(int(entetes["Content-Length"]), 20)
        for methode in ("GET", "HEAD"):
            statut, _, corps = self.bac.requete(methode, "/licence", authentifie=False)
            self.assertEqual(statut, 401, methode)
            self.assertEqual(corps, b"")

    def test_i2_la_route_est_tracee_sous_sa_classe(self):
        self.bac.requete("GET", "/licence")
        self.bac.requete("GET", "/licence", authentifie=False)
        with open(os.path.join(self.bac.dossier, "technique.log"), encoding="utf-8") as f:
            journal = f.read()
        self.assertIn("REPONSE methode=GET route=licence code=200", journal)
        self.assertIn("AUTH_REFUSEE route=licence", journal)

    def test_i4_ligne_au_demarrage_en_jetons_fermes(self):
        lignes = self.bac.lignes()
        self.assertEqual(len(lignes), 1)
        self.assertTrue(lignes[0].endswith(" LICENCE mode=exiger etat=valide"), lignes[0])
        self.verifier_jetons(lignes)

    def verifier_jetons(self, lignes):
        motif = re.compile(r"mode=(%s) etat=(%s)( motif=(%s))?" % (
            "|".join(licence.MODES), "|".join(licence.ETATS),
            "|".join(licence.MOTIFS_INVALIDE)))
        self.assertGreaterEqual(len(lignes), 1)
        for ligne in lignes:
            horodatage, evenement, detail = ligne.split(" ", 2)
            self.assertEqual(evenement, "LICENCE")
            self.assertRegex(detail, motif.pattern)
            self.assertIsNotNone(motif.fullmatch(detail), detail)
            for interdit in ("cabinet-", "/", "\\", "licence-abonnement"):
                self.assertNotIn(interdit, detail)
            self.assertNotRegex(detail, r"[0-9]")
            self.assertIsNone(chercher_adresse(detail))

    def test_i5_etat_json_et_html(self):
        statut, _, corps = self.bac.requete("GET", "/etat", json_demande=True)
        self.assertEqual(statut, 200)
        texte = corps.decode("utf-8")
        etat = json.loads(texte)
        self.assertEqual(set(etat), set(serveur.CLES_ETAT))
        self.assertEqual(
            (etat["licence_mode"], etat["licence_etat"], etat["licence_fin"]),
            ("exiger", "valide", jour_relatif(10)))
        self.assertNotIn("cabinet-", texte)

        statut, _, corps = self.bac.requete("GET", "/etat")
        self.assertEqual(statut, 200)
        page = html.unescape(corps.decode("utf-8"))
        self.assertIn("<th>Licence</th>", page)
        self.assertIn("valide jusqu'au " + jour_relatif(10), page)
        self.assertNotIn("cabinet-", page)
        self.assertIsNone(chercher_adresse(page, ipv6=False))

    def test_b3_les_lignes_de_requete_ne_nomment_pas_la_licence(self):
        # journal.log, nominatif, ne reçoit que la ligne de requête ordinaire.
        self.bac.requete("GET", "/licence")
        with open(os.path.join(self.bac.dossier, "journal.log"), encoding="utf-8") as f:
            nominatif = f.read()
        self.assertIn('"GET /licence HTTP/1.1" 200', nominatif)
        self.assertNotIn("cabinet-", nominatif)
        self.assertNotIn(jour_relatif(10), nominatif)


@unittest.skipIf(cryptography_absente(), "cryptography requis pour fabriquer les certificats")
class IntegrationRemplacement(unittest.TestCase):

    def test_i3_licence_remplacee_pendant_que_le_serveur_tourne(self):
        bac = BacDeLicence(self, {"licence_mode": "exiger"},
                           licence_octets=licence_relative(-100))
        expiree = bac.licence()
        self.assertEqual(expiree["etat"], "expiree")
        self.assertEqual(expiree["fin"], jour_relatif(-100))
        self.assertEqual(expiree["limite_export"], jour_relatif(-70))

        # Une licence neuve copiée sur l'ancienne, sans relance (retour arrière n°1).
        bac.poser_licence(licence_relative(200), time.time() + 5)
        neuve = bac.licence()
        self.assertEqual(neuve["etat"], "valide")
        self.assertEqual(neuve["fin"], jour_relatif(200))
        self.assertIsNone(bac.processus.poll(), "le serveur n'a pas été relancé")

        # Effacée : « absente », sans erreur.
        os.remove(os.path.join(bac.dossier, licence.NOM_FICHIER_LICENCE))
        self.assertEqual(bac.licence()["etat"], "absente")

        # Corrompue : « invalide », et la route répond toujours 200.
        bac.poser_licence(b"{ceci est tronque", time.time() + 10)
        self.assertEqual(bac.licence()["etat"], "invalide")
        self.assertEqual(bac.licence()["fin"], None)


@unittest.skipIf(cryptography_absente(), "cryptography requis pour fabriquer les certificats")
class IntegrationDepotJamaisRefuse(unittest.TestCase):
    """D-L8 : le serveur écrit le PDF quel que soit l'état de la licence.

    Un refus côté serveur (un 400) ferait RETIRER de la file de la tablette un bilan
    qu'elle croirait refusé : il serait perdu. La garde G3 (AST) ne voit que les noms
    qui contiennent « licence » ; ce test est celle qui voit le COMPORTEMENT, donc aussi
    un refus caché derrière une fonction au nom neutre."""

    PDF = b"%PDF-1.4\n% bilan d'essai\n%%EOF\n"

    def cas(self):
        return (
            ("valide", licence_relative(30), "valide"),
            ("grace", licence_relative(-10), "grace"),
            ("expiree", licence_relative(-100), "expiree"),
            ("absente", None, "absente"),
            ("invalide : mal signée", licence_de(
                graine=GRAINE_ETRANGERE, emise_le=jour_relatif(-300), fin=jour_relatif(10)),
             "invalide"),
            ("invalide : corrompue", b"{ceci est tronque", "invalide"),
        )

    def test_un_bilan_est_ecrit_dans_chaque_etat_en_mode_exiger(self):
        for nom, octets, etat in self.cas():
            with self.subTest(nom):
                bac = BacDeLicence(self, {"licence_mode": "exiger"}, licence_octets=octets)
                # Un seul serveur à la fois : six bacs ouverts ensemble laissaient un
                # port réservé par port_libre() servir de port source à une connexion
                # d'un autre bac (« Address already in use » en suite complète).
                try:
                    # Le test ne vaut que si le bac est bien dans l'état annoncé.
                    self.assertEqual(bac.licence()["etat"], etat)
                    statut, reponse = bac.deposer("Bilan_essai.pdf", self.PDF)
                    self.assertEqual(statut, 200)
                    self.assertTrue(reponse["ok"])
                    ecrit = os.path.join(bac.dossier, "bilans", reponse["fichier"])
                    with open(ecrit, "rb") as f:
                        self.assertEqual(f.read(), self.PDF)
                finally:
                    bac.arreter()

    def test_un_bilan_est_ecrit_en_mode_avertir_expire(self):
        bac = BacDeLicence(self, {"licence_mode": "avertir"},
                           licence_octets=licence_relative(-100))
        self.assertEqual(bac.licence()["etat"], "expiree")
        statut, reponse = bac.deposer("Bilan_essai.pdf", self.PDF)
        self.assertEqual((statut, reponse["ok"]), (200, True))


@unittest.skipIf(cryptography_absente(), "cryptography requis pour fabriquer les certificats")
class IntegrationEtats(unittest.TestCase):
    """Chaque état au démarrage : la route et la ligne du journal technique."""

    def test_i4_i2_chaque_etat_au_demarrage(self):
        cas = (
            ("grace", dict(config={"licence_mode": "exiger"},
                           licence_octets=licence_relative(-5)),
             "grace", "mode=exiger etat=grace"),
            ("expiree", dict(config={"licence_mode": "exiger"},
                             licence_octets=licence_relative(-45)),
             "expiree", "mode=exiger etat=expiree"),
            ("expiree en avertir", dict(config={"licence_mode": "avertir"},
                                        licence_octets=licence_relative(-100)),
             "expiree", "mode=avertir etat=expiree"),
            ("horloge du PC en retard", dict(
                config={"licence_mode": "exiger"},
                licence_octets=licence_de(emise_le=jour_relatif(40), fin=jour_relatif(400))),
             "horloge", "mode=exiger etat=horloge"),
            ("absente", dict(config={"licence_mode": "exiger"}),
             "absente", "mode=exiger etat=absente"),
            ("autre client", dict(config={"licence_mode": "exiger"},
                                  licence_octets=licence_relative(10, client="cabinet-02")),
             "invalide", "mode=exiger etat=invalide motif=client"),
            ("client non configuré", dict(config={"licence_mode": "exiger",
                                                  "mise_a_jour": None},
                                          licence_octets=licence_relative(10)),
             "invalide", "mode=exiger etat=invalide motif=client"),
            ("signature fausse", dict(config={"licence_mode": "exiger"},
                                      licence_octets=licence_de(
                                          graine=GRAINE_ETRANGERE,
                                          emise_le=jour_relatif(-300),
                                          fin=jour_relatif(10))),
             "invalide", "mode=exiger etat=invalide motif=signature"),
            ("clés absentes", dict(config={"licence_mode": "exiger"},
                                   licence_octets=licence_relative(10), cles=False),
             "invalide", "mode=exiger etat=invalide motif=cles"),
            ("clé partagée avec la publication", dict(
                config={"licence_mode": "exiger"}, licence_octets=licence_relative(10),
                publication=liste_de_cles(CLE)),
             "invalide", "mode=exiger etat=invalide motif=cles"),
        )
        for nom, parametres, etat, detail in cas:
            with self.subTest(nom):
                bac = BacDeLicence(
                    self, parametres["config"], parametres.get("licence_octets"),
                    parametres.get("cles", True), parametres.get("publication"))
                donnees = bac.licence()
                self.assertEqual(donnees["etat"], etat)
                self.assertEqual(set(donnees), {"mode", "etat", "fin", "limite_export"})
                if etat in ("invalide", "absente"):
                    self.assertEqual((donnees["fin"], donnees["limite_export"]),
                                     (None, None))
                lignes = bac.lignes()
                self.assertEqual(len(lignes), 1)
                self.assertTrue(lignes[0].endswith(" LICENCE " + detail), lignes[0])
                # Le serveur, lui, ne refuse rien et reste en marche : /sante répond.
                self.assertEqual(bac.requete("GET", "/sante", authentifie=False)[0], 200)
                self.assertIsNone(bac.processus.poll())
                bac.arreter()


if __name__ == "__main__":
    unittest.main()
