"""La bibliothèque de réémission du certificat serveur (C3-T2b, lot A).

`serveur/certificat.py` fabrique, en bibliothèque standard seule, un certificat
neuf à partir de l'ancien et de l'autorité locale : même clé, même émetteur,
mêmes extensions (donc mêmes adresses, D2), nouvelle série, nouvelle validité,
nouvelle signature. Rien d'ici n'est appelé par le serveur : c'est le lot A.

  TestModule      — vocabulaire des étapes, exception à message fixe, aucun
                    import de `serveur`, aucun `assert` ;
  TestLecteur     — `der_unique` : un seul bloc PEM, un DER exact ;
  TestCle         — `lire_cle_autorite` : PKCS#8 clair RSA, contrôles, `repr`
                    masqué ;
  TestSignature   — aveuglement, vérification avant usage, égalité à
                    `cryptography` ;
  TestReemission  — ce qui est recopié, ce qui est réécrit ;
  TestRelecture   — `cryptography` et `serveur.lire_certificat` relisent le
                    certificat neuf ;
  TestRefus       — chaque refus, avec son étape ;
  TestHorloge     — aucune réémission avant le début de l'autorité ;
  TestTemps       — `_lire_temps`, la date de début de l'autorité ;
  TestOracle      — `verifier_par_ssl` ;
  TestAutoriteContrainte — réémission sous une autorité à contraintes de nom (C3-T3d2) ;
  TestDuree       — JOURS_CERTIFICAT_SERVEUR suit generer_autorite.py.

    python3 -m unittest tests.test_certificat
    python3 -O -m unittest tests.test_certificat

Les tests qui fabriquent un certificat, ou qui comparent à `cryptography`, en ont
besoin : sans lui ils sont sautés, et la CI (Python 3.9 et 3.14) juge. Le reste
(lecteur, clé, signature, vocabulaire) n'en a pas besoin : il tourne sur une clé
bâtie sur deux nombres premiers de Mersenne, publics, qui ne servent qu'ici.

Pas d'`assert` nu : il s'évaporerait sous -O. Aucune clé réelle n'est lue : tout
naît dans un dossier jetable.
"""

import ast
import base64
import datetime
import functools
import hashlib
import importlib.util
import ipaddress
import math
import os
import shutil
import ssl
import sys
import tempfile
import unittest
import unittest.mock

DOSSIER_TESTS = os.path.dirname(os.path.abspath(__file__))
PROJET = os.path.dirname(DOSSIER_TESTS)
sys.path.insert(0, os.path.join(PROJET, "serveur"))

import certificat

CRYPTOGRAPHY_ABSENTE = importlib.util.find_spec("cryptography") is None
SANS_CRYPTOGRAPHY = unittest.skipIf(
    CRYPTOGRAPHY_ABSENTE, "cryptography requis pour fabriquer les certificats")

if not CRYPTOGRAPHY_ABSENTE:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

# Le LibreSSL 2.8.3 du Python d'Apple (/usr/bin/python3 du Mac) refuse toute chaîne dont l'autorité
# porte une contrainte de noms IP, même la plus simple (relevé le 20 décembre 2026, C3-T3d2) : ce
# qu'il rend ne dit rien de la contrainte. Les tests qui la jugent n'ont de sens que sous OpenSSL,
# celui de la CI (trois systèmes) et du cabinet (le Python de python.org l'embarque).
SOUS_OPENSSL = unittest.skipIf(
    ssl.OPENSSL_VERSION.startswith("LibreSSL"),
    "LibreSSL ne juge pas les contraintes de noms IP : la CI (OpenSSL) les juge")

UTC = datetime.timezone.utc
JOUR = datetime.timedelta(days=1)
MAINTENANT = datetime.datetime(2026, 12, 5, 12, 0, 0, 987654, tzinfo=UTC)
MESSAGE = "un message à signer, accentué : é".encode("utf-8")


# --------------------------------------------------------------------------
# Une clé sans cryptography : deux nombres premiers de Mersenne
# --------------------------------------------------------------------------

def mersenne(exposant):
    return 2 ** exposant - 1


def entiers_de_cle(exposant_p, exposant_q, e=65537):
    """(n, e, d, p, q) pour deux nombres premiers de Mersenne : des premiers
    publics, donc une clé sans aucune valeur, mais un vrai RSA. Levée explicite
    si `e` n'est pas inversible (jamais d'`assert`)."""
    p, q = mersenne(exposant_p), mersenne(exposant_q)
    if math.gcd(e, math.lcm(p - 1, q - 1)) != 1:
        raise ValueError("exposant public non inversible")
    return p * q, e, pow(e, -1, math.lcm(p - 1, q - 1)), p, q


# 3 482 bits : au-dessus des 2 048 exigés, et ~0,15 s par exponentiation.
N, E, D, P, Q = entiers_de_cle(1279, 2203)
# Une autre clé, pour « n'est pas celle de l'autorité ».
N_AUTRE, E_AUTRE, D_AUTRE, _, _ = entiers_de_cle(1279, 3217)
# 1 128 bits : sous le plancher des 2 048 bits.
N_COURT, E_COURT, D_COURT, P_COURT, Q_COURT = entiers_de_cle(521, 607)
# 216 bits : 27 octets, sous les 62 qu'exige le cadrage PKCS#1 v1.5 + SHA-256.
N_MINUSCULE, E_MINUSCULE, D_MINUSCULE, _, _ = entiers_de_cle(89, 127)


def cle_de_test():
    return certificat.CleRSA(N, E, D)


# --------------------------------------------------------------------------
# Un encodeur DER écrit pour les tests, indépendant du module éprouvé
# --------------------------------------------------------------------------

def longueur_der(valeur):
    if valeur < 0x80:
        return bytes([valeur])
    brut = valeur.to_bytes((valeur.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(brut)]) + brut


def tlv(etiquette, contenu):
    return bytes([etiquette]) + longueur_der(len(contenu)) + contenu


def sequence(*morceaux):
    return tlv(0x30, b"".join(morceaux))


def entier(valeur):
    brut = valeur.to_bytes(max(1, (valeur.bit_length() + 7) // 8), "big")
    if brut[0] & 0x80:
        brut = b"\x00" + brut
    return tlv(0x02, brut)


OID_RSA = tlv(0x06, bytes.fromhex("2a864886f70d010101"))
NUL = b"\x05\x00"


def pkcs1(n, e, d, p, q):
    return sequence(entier(0), entier(n), entier(e), entier(d), entier(p), entier(q),
                    entier(d % (p - 1)), entier(d % (q - 1)), entier(pow(q, -1, p)))


def pkcs8(n, e, d, p, q):
    return sequence(entier(0), sequence(OID_RSA, NUL), tlv(0x04, pkcs1(n, e, d, p, q)))


def pem(type_bloc, der):
    corps = base64.b64encode(der).decode("ascii")
    lignes = [corps[i:i + 64] for i in range(0, len(corps), 64)]
    return "-----BEGIN {0}-----\n{1}\n-----END {0}-----\n".format(
        type_bloc, "\n".join(lignes))


class AvecDossier(unittest.TestCase):
    """Un dossier jetable, supprimé à la fin de chaque test."""

    def setUp(self):
        self.dossier = tempfile.mkdtemp(prefix="bilan-test-certificat-")
        self.addCleanup(shutil.rmtree, self.dossier, ignore_errors=True)

    def ecrire(self, nom, contenu):
        chemin = os.path.join(self.dossier, nom)
        # Texte écrit en UTF-8 et sans traduction des fins de ligne : sous
        # Windows, le mode texte par défaut écrirait cp1252 et « \r\n », et un
        # test qui relit les octets ne lirait plus ce qu'il a posé.
        if isinstance(contenu, bytes):
            with open(chemin, "wb") as f:
                f.write(contenu)
        else:
            with open(chemin, "w", encoding="utf-8", newline="") as f:
                f.write(contenu)
        return chemin


class Refus(unittest.TestCase):
    """Un assertRaises qui exige aussi l'étape."""

    def assertRefus(self, attendue, fonction, *args, **kwargs):
        with self.assertRaises(certificat.ReemissionRefusee) as contexte:
            fonction(*args, **kwargs)
        self.assertEqual(contexte.exception.etape, attendue)
        return contexte.exception


# --------------------------------------------------------------------------
# Vocabulaire, exception, hygiène du module
# --------------------------------------------------------------------------

class TestModule(Refus):

    def test_le_vocabulaire_des_etapes_est_ferme_et_ascii(self):
        self.assertEqual(certificat.ETAPES_REEMISSION, (
            "module", "lecture", "fichier-change", "horloge", "autorite",
            "cle-autorite", "signature", "verification", "ecriture",
            "rechargement", "inattendue"))
        self.assertEqual(len(set(certificat.ETAPES_REEMISSION)),
                         len(certificat.ETAPES_REEMISSION))
        for etape in certificat.ETAPES_REEMISSION:
            self.assertRegex(etape, r"^[a-z]+(-[a-z]+)?$")

    def test_chaque_etape_fait_une_exception_a_message_fixe(self):
        messages = set()
        for etape in certificat.ETAPES_REEMISSION:
            erreur = certificat.ReemissionRefusee(etape)
            self.assertEqual(erreur.etape, etape)
            messages.add(str(erreur))
        # Le même texte pour toutes : rien de lu ni de variable n'y entre.
        self.assertEqual(len(messages), 1)

    def test_une_etape_inconnue_est_refusee(self):
        with self.assertRaises(ValueError):
            certificat.ReemissionRefusee("n'importe-quoi")

    def test_aucun_import_de_serveur_ni_assert_nu(self):
        with open(certificat.__file__, encoding="utf-8") as f:
            arbre = ast.parse(f.read())
        importes = set()
        for noeud in ast.walk(arbre):
            if isinstance(noeud, ast.Import):
                importes |= {a.name.split(".")[0] for a in noeud.names}
            elif isinstance(noeud, ast.ImportFrom):
                importes.add((noeud.module or "").split(".")[0])
        self.assertNotIn("serveur", importes)
        self.assertNotIn("cryptography", importes)
        self.assertEqual(
            [n.lineno for n in ast.walk(arbre) if isinstance(n, ast.Assert)], [])

    def test_en_pem_est_relu_par_le_lecteur_strict(self):
        der = sequence(entier(1), entier(2))
        texte = certificat.en_pem(der)
        self.assertTrue(texte.startswith("-----BEGIN CERTIFICATE-----\n"))
        self.assertEqual(certificat.der_unique(texte, "CERTIFICATE"), der)
        self.assertEqual(ssl.PEM_cert_to_DER_cert(texte), der)


# --------------------------------------------------------------------------
# Lecteur strict
# --------------------------------------------------------------------------

class TestLecteur(Refus):

    DER = sequence(entier(42), tlv(0x04, b"contenu"))

    def lire(self, texte, type_bloc="CERTIFICATE"):
        return certificat.der_unique(texte, type_bloc)

    def test_un_bloc_unique_est_lu(self):
        self.assertEqual(self.lire(pem("CERTIFICATE", self.DER)), self.DER)

    def test_des_espaces_autour_du_bloc_sont_tolerees(self):
        texte = "\n  \n" + pem("CERTIFICATE", self.DER).replace("\n", "\r\n") + "\n \t\n"
        self.assertEqual(self.lire(texte), self.DER)

    def test_une_chaine_de_deux_certificats_est_refusee(self):
        bloc = pem("CERTIFICATE", self.DER)
        self.assertRefus("lecture", self.lire, bloc + bloc)
        self.assertRefus("lecture", self.lire,
                         bloc + pem("CERTIFICATE", sequence(entier(7))))

    def test_un_second_bloc_d_un_autre_type_est_refuse(self):
        self.assertRefus("lecture", self.lire,
                         pem("CERTIFICATE", self.DER) + pem("PRIVATE KEY", self.DER))
        self.assertRefus("lecture", self.lire,
                         pem("PRIVATE KEY", self.DER) + pem("CERTIFICATE", self.DER))

    def test_le_type_doit_etre_celui_attendu(self):
        # Une clé PKCS#1 lue comme du PKCS#8, et inversement.
        self.assertRefus("lecture", self.lire, pem("RSA PRIVATE KEY", self.DER),
                         "PRIVATE KEY")
        self.assertRefus("lecture", self.lire, pem("ENCRYPTED PRIVATE KEY", self.DER),
                         "PRIVATE KEY")
        self.assertRefus("lecture", self.lire, pem("CERTIFICATE", self.DER),
                         "PRIVATE KEY")

    def test_du_texte_hors_du_bloc_est_refuse(self):
        bloc = pem("CERTIFICATE", self.DER)
        self.assertRefus("lecture", self.lire, "Certificat :\n" + bloc)
        self.assertRefus("lecture", self.lire, bloc + "reste\n")

    def test_un_bloc_incomplet_ou_vide_est_refuse(self):
        self.assertRefus("lecture", self.lire, "")
        self.assertRefus("lecture", self.lire,
                         "-----BEGIN CERTIFICATE-----\nAAAA\n")
        self.assertRefus("lecture", self.lire,
                         "AAAA\n-----END CERTIFICATE-----\n")
        self.assertRefus("lecture", self.lire,
                         "-----BEGIN CERTIFICATE-----\n-----END CERTIFICATE-----\n")
        self.assertRefus("lecture", self.lire, None)
        self.assertRefus("lecture", self.lire, self.DER)

    def test_un_corps_hors_base64_est_refuse(self):
        self.assertRefus(
            "lecture", self.lire,
            "-----BEGIN CERTIFICATE-----\nMA==!\n-----END CERTIFICATE-----\n")
        # Un en-tête PEM (Proc-Type) n'est pas du base64 : refusé aussi.
        self.assertRefus(
            "lecture", self.lire,
            "-----BEGIN CERTIFICATE-----\nProc-Type: 4,ENCRYPTED\n"
            "MA==\n-----END CERTIFICATE-----\n")

    def pem_de(self, octets):
        return pem("CERTIFICATE", octets)

    def test_un_octet_apres_le_der_est_refuse(self):
        self.assertRefus("lecture", self.lire, self.pem_de(self.DER + b"\x00"))
        self.assertRefus("lecture", self.lire, self.pem_de(self.DER + self.DER))

    def test_une_longueur_non_minimale_est_refusee(self):
        # 0x81 0x05 pour une longueur qui tient en un octet.
        self.assertRefus("lecture", self.lire,
                         self.pem_de(b"\x30\x81\x05" + b"\x04\x03abc"))
        # 0x82 0x00 0x05 : zéro en tête.
        self.assertRefus("lecture", self.lire,
                         self.pem_de(b"\x30\x82\x00\x05" + b"\x04\x03abc"))
        # 0x82 0x00 0x7f : tient en forme courte.
        contenu = b"\x04\x7d" + b"a" * 0x7d
        self.assertRefus("lecture", self.lire,
                         self.pem_de(b"\x30\x82\x00\x7f" + contenu))
        # Témoin : la forme minimale de la même longueur passe.
        self.assertEqual(
            self.lire(self.pem_de(b"\x30\x7f" + contenu)), b"\x30\x7f" + contenu)

    def test_une_longueur_indefinie_ou_trop_grande_est_refusee(self):
        self.assertRefus("lecture", self.lire,
                         self.pem_de(b"\x30\x80\x04\x03abc\x00\x00"))
        self.assertRefus("lecture", self.lire,
                         self.pem_de(b"\x30\x85\x00\x00\x00\x00\x05" + b"\x04\x03abc"))

    def test_un_element_plus_long_que_son_conteneur_est_refuse(self):
        self.assertRefus("lecture", self.lire, self.pem_de(b"\x30\x06\x04\x03abc"))
        self.assertRefus("lecture", self.lire, self.pem_de(b"\x30\x10\x04\x03abc"))
        # Dedans : l'enfant dépasse la séquence, qui elle tient.
        self.assertRefus("lecture", self.enfants_de, b"\x30\x03\x04\x05abcde")

    def enfants_de(self, octets):
        try:
            racine = certificat._racine(octets, 0x30)
            certificat._enfants(octets, racine.debut, racine.fin)
        except certificat._ErreurDer:
            raise certificat.ReemissionRefusee("lecture")

    def test_une_etiquette_sur_plusieurs_octets_est_refusee(self):
        self.assertRefus("lecture", self.lire,
                         self.pem_de(b"\x1f\x81\x01\x01\x00"))
        # L'étiquette longue d'un enfant aussi.
        self.assertRefus("lecture", self.enfants_de, b"\x30\x03\x1f\x01\x00")

    def test_la_forme_longue_de_plusieurs_octets_est_lue(self):
        # Témoin des refus ci-dessus : une longueur sur deux octets, minimale.
        contenu = b"\x04\x82\x01\x00" + b"x" * 256
        der = b"\x30\x82\x01\x04" + contenu
        self.assertEqual(self.lire(self.pem_de(der)), der)

    def test_la_lecture_d_un_fichier_nomme_l_etape_demandee(self):
        self.assertRefus("autorite", certificat.der_unique, "", "CERTIFICATE",
                         etape="autorite")
        with self.assertRaises(ValueError):
            certificat.der_unique("", "CERTIFICATE", etape="nimporte")


# --------------------------------------------------------------------------
# Clé de l'autorité
# --------------------------------------------------------------------------

class TestCle(AvecDossier, Refus):

    def lire_pkcs8(self, der, type_bloc="PRIVATE KEY"):
        return certificat.lire_cle_autorite(
            self.ecrire("autorite-cle.pem", pem(type_bloc, der)))

    def test_un_pkcs8_rsa_est_lu(self):
        cle = self.lire_pkcs8(pkcs8(N, E, D, P, Q))
        self.assertEqual((cle.n, cle.e, cle.d), (N, E, D))

    def test_le_repr_et_le_str_ne_montrent_aucun_chiffre_de_la_cle(self):
        cle = self.lire_pkcs8(pkcs8(N, E, D, P, Q))
        for texte in (repr(cle), str(cle), "{!r}".format(cle), "%s" % (cle,)):
            self.assertEqual(texte, "CleRSA(<masquée>)")
            for secret in (D, P, Q):
                for forme in (str(secret), hex(secret), "%x" % secret):
                    # Une fenêtre de 20 chiffres suffit : le secret entier n'a
                    # pas à fuir pour que la fuite compte.
                    self.assertNotIn(forme[:20], texte)

    def test_la_cle_n_a_ni_dict_ni_champ_de_p_et_q(self):
        cle = self.lire_pkcs8(pkcs8(N, E, D, P, Q))
        self.assertFalse(hasattr(cle, "__dict__"))
        self.assertEqual(certificat.CleRSA.__slots__, ("n", "e", "d"))
        self.assertFalse(hasattr(cle, "p"))
        self.assertFalse(hasattr(cle, "q"))

    def test_les_formats_hors_pkcs8_clair_rsa_sont_refuses(self):
        pkcs1_der = pkcs1(N, E, D, P, Q)
        # Un PKCS#1 sous son propre en-tête, puis sous celui d'un PKCS#8.
        self.assertRefus("cle-autorite", self.lire_pkcs8, pkcs1_der,
                         "RSA PRIVATE KEY")
        self.assertRefus("cle-autorite", self.lire_pkcs8, pkcs1_der)
        # Un bloc chiffré : l'en-tête suffit à le refuser.
        self.assertRefus("cle-autorite", self.lire_pkcs8, pkcs8(N, E, D, P, Q),
                         "ENCRYPTED PRIVATE KEY")
        # Une clé qui n'est pas RSA : un autre OID dans l'AlgorithmIdentifier.
        courbe = tlv(0x06, bytes.fromhex("2a8648ce3d0201"))
        ec_der = sequence(entier(0), sequence(courbe, NUL),
                          tlv(0x04, pkcs1(N, E, D, P, Q)))
        self.assertRefus("cle-autorite", self.lire_pkcs8, ec_der)

    def test_un_fichier_absent_ou_illisible_est_refuse(self):
        self.assertRefus("cle-autorite", certificat.lire_cle_autorite,
                         os.path.join(self.dossier, "absent.pem"))
        chemin = self.ecrire("binaire.pem", b"\xff\xfe\x00-----BEGIN")
        self.assertRefus("cle-autorite", certificat.lire_cle_autorite, chemin)

    def test_une_chaine_de_deux_cles_est_refusee(self):
        bloc = pem("PRIVATE KEY", pkcs8(N, E, D, P, Q))
        chemin = self.ecrire("deux.pem", bloc + bloc)
        self.assertRefus("cle-autorite", certificat.lire_cle_autorite, chemin)

    def test_les_controles_de_coherence_refusent(self):
        # n différent de p·q.
        self.assertRefus("cle-autorite", self.lire_pkcs8,
                         pkcs8(N + 2, E, D, P, Q))
        # Moins de 2 048 bits, par ailleurs cohérente.
        self.assertRefus("cle-autorite", self.lire_pkcs8,
                         pkcs8(N_COURT, E_COURT, D_COURT, P_COURT, Q_COURT))
        # Exposant public pair, égal à 1.
        self.assertRefus("cle-autorite", self.lire_pkcs8, pkcs8(N, 2, D, P, Q))
        self.assertRefus("cle-autorite", self.lire_pkcs8, pkcs8(N, 1, D, P, Q))
        # Exposant privé qui ne correspond pas à l'exposant public.
        self.assertRefus("cle-autorite", self.lire_pkcs8, pkcs8(N, E, D + 2, P, Q))
        # p et q égaux, ou triviaux.
        carre = sequence(entier(0), entier(P * P), entier(E), entier(D), entier(P),
                         entier(P), entier(1), entier(1), entier(1))
        self.assertRefus(
            "cle-autorite", self.lire_pkcs8,
            sequence(entier(0), sequence(OID_RSA, NUL), tlv(0x04, carre)))

    def test_un_pkcs8_a_reste_ou_a_version_inattendue_est_refuse(self):
        valide = pkcs8(N, E, D, P, Q)
        self.assertRefus("cle-autorite", self.lire_pkcs8, valide + b"\x00")
        faux = sequence(entier(1), sequence(OID_RSA, NUL),
                        tlv(0x04, pkcs1(N, E, D, P, Q)))
        self.assertRefus("cle-autorite", self.lire_pkcs8, faux)
        # Algorithme sans NULL.
        faux = sequence(entier(0), sequence(OID_RSA),
                        tlv(0x04, pkcs1(N, E, D, P, Q)))
        self.assertRefus("cle-autorite", self.lire_pkcs8, faux)

    @SANS_CRYPTOGRAPHY
    def test_un_pkcs8_de_cryptography_est_lu_a_l_identique(self):
        cle = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        chemin = self.ecrire("autorite-cle.pem", cle.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption()))
        lue = certificat.lire_cle_autorite(chemin)
        nombres = cle.private_numbers()
        self.assertEqual(lue.n, nombres.public_numbers.n)
        self.assertEqual(lue.e, nombres.public_numbers.e)
        self.assertEqual(lue.d, nombres.d)

    @SANS_CRYPTOGRAPHY
    def test_les_autres_formes_de_cryptography_sont_refusees(self):
        cle = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        formes = {
            "pkcs1": cle.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.TraditionalOpenSSL,
                serialization.NoEncryption()),
            "chiffree": cle.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                serialization.BestAvailableEncryption(b"mot de passe")),
            "ec": ec.generate_private_key(ec.SECP256R1()).private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption()),
            "court": rsa.generate_private_key(
                public_exponent=65537, key_size=1024).private_bytes(
                    serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                    serialization.NoEncryption()),
        }
        for nom, contenu in formes.items():
            with self.subTest(forme=nom):
                self.assertRefus("cle-autorite", certificat.lire_cle_autorite,
                                 self.ecrire(nom + ".pem", contenu))


# --------------------------------------------------------------------------
# Signature
# --------------------------------------------------------------------------

class TestSignature(Refus):

    def signer(self, **kwargs):
        return certificat.signer_pkcs1_sha256(
            cle_de_test(), MESSAGE, N, E, **kwargs)

    def test_la_signature_se_verifie_et_a_la_longueur_du_module(self):
        signature = self.signer()
        k = (N.bit_length() + 7) // 8
        self.assertEqual(len(signature), k)
        cadre = pow(int.from_bytes(signature, "big"), E, N).to_bytes(k, "big")
        # 00 01 FF…FF 00 ‖ DigestInfo ‖ H : relu octet par octet, sans le code.
        self.assertEqual(cadre[:2], b"\x00\x01")
        reste = cadre[2:].lstrip(b"\xff")
        self.assertEqual(reste[:1], b"\x00")
        self.assertEqual(
            reste[1:],
            bytes.fromhex("3031300d060960864801650304020105000420")
            + hashlib.sha256(MESSAGE).digest())
        self.assertGreaterEqual(len(cadre) - len(reste) - 2, 8)

    def test_la_signature_est_deterministe_malgre_l_aveuglement(self):
        self.assertEqual(self.signer(), self.signer())

    def test_l_exponentiation_privee_ne_recoit_jamais_le_message(self):
        # r injecté : r = 2 + aleatoire(n - 2). x doit valoir m·rᵉ mod n, et ne
        # jamais être m. m se déduit de la signature par la clé publique.
        m = pow(int.from_bytes(self.signer(), "big"), E, N)
        r = 987654321987654321
        recu = []
        reelle = certificat._exponentiation_privee

        def espion(x, d, n):
            recu.append((x, d, n))
            return reelle(x, d, n)

        with unittest.mock.patch.object(
                certificat, "_exponentiation_privee", espion):
            signature = self.signer(aleatoire=lambda borne: r - 2)
        self.assertEqual(len(recu), 1)
        x, d, n = recu[0]
        self.assertEqual((d, n), (D, N))
        self.assertEqual(x, m * pow(r, E, N) % N)
        self.assertNotEqual(x, m)
        self.assertEqual(pow(int.from_bytes(signature, "big"), E, N), m)

    def test_le_tirage_de_r_est_dans_l_intervalle_2_a_n_moins_1(self):
        bornes = []

        def aleatoire(borne):
            bornes.append(borne)
            return borne - 1

        self.signer(aleatoire=aleatoire)
        self.assertEqual(bornes, [N - 2])

    def test_un_r_non_inversible_est_retire(self):
        # r = p n'est pas inversible modulo n = p·q : un second tirage a lieu.
        tirages = iter([P - 2, 12345 - 2])
        recu = []
        reelle = certificat._exponentiation_privee

        def espion(x, d, n):
            recu.append(x)
            return reelle(x, d, n)

        with unittest.mock.patch.object(
                certificat, "_exponentiation_privee", espion):
            signature = self.signer(aleatoire=lambda borne: next(tirages))
        self.assertEqual(signature, self.signer())
        m = pow(int.from_bytes(signature, "big"), E, N)
        self.assertEqual(recu, [m * pow(12345, E, N) % N])

    def test_un_generateur_defaillant_ne_fait_pas_tourner_sans_fin(self):
        self.assertRefus("signature", self.signer, aleatoire=lambda borne: P - 2)

    def test_une_faute_de_calcul_est_refusee_et_rien_n_est_rendu(self):
        reelle = certificat._exponentiation_privee
        with unittest.mock.patch.object(
                certificat, "_exponentiation_privee",
                lambda x, d, n: reelle(x, d, n) + 1):
            self.assertRefus("signature", self.signer)
        # Un seul bit retourné dans le résultat est refusé de même.
        with unittest.mock.patch.object(
                certificat, "_exponentiation_privee",
                lambda x, d, n: reelle(x, d, n) ^ 1):
            self.assertRefus("signature", self.signer)

    def test_la_verification_se_fait_avec_la_cle_publique_donnee(self):
        # La clé privée est la bonne, mais la clé publique d'« autorite.crt » ne
        # l'est pas : la signature est refusée. Avec la clé privée pour seule
        # vérification, rien n'attraperait une autorité qui n'est pas celle
        # installée sur la tablette.
        self.assertRefus("signature", certificat.signer_pkcs1_sha256,
                         cle_de_test(), MESSAGE, N_AUTRE, E_AUTRE)
        self.assertRefus("signature", certificat.signer_pkcs1_sha256,
                         cle_de_test(), MESSAGE, N, E + 2)

    def test_un_module_trop_court_est_refuse(self):
        cle = certificat.CleRSA(N_MINUSCULE, E_MINUSCULE, D_MINUSCULE)
        self.assertLess((N_MINUSCULE.bit_length() + 7) // 8,
                        certificat.LONGUEUR_MIN_CLE)
        self.assertRefus("signature", certificat.signer_pkcs1_sha256,
                         cle, MESSAGE, N_MINUSCULE, E_MINUSCULE)

    @SANS_CRYPTOGRAPHY
    def test_la_signature_est_celle_de_cryptography_en_2048_et_4096(self):
        for bits in (2048, 4096):
            with self.subTest(bits=bits):
                cle = rsa.generate_private_key(public_exponent=65537, key_size=bits)
                nombres = cle.private_numbers()
                n, e = nombres.public_numbers.n, nombres.public_numbers.e
                attendue = cle.sign(MESSAGE, padding.PKCS1v15(), hashes.SHA256())
                obtenue = certificat.signer_pkcs1_sha256(
                    certificat.CleRSA(n, e, nombres.d), MESSAGE, n, e)
                self.assertEqual(obtenue, attendue)

    def test_la_duree_d_une_signature_de_4096_bits_reste_raisonnable(self):
        # Garde de l'hypothèse de D1 : pas de CRT, une exponentiation directe.
        # Mesurée à ~0,23 s ; un test ne mesure pas, il borne large.
        import time
        debut = time.monotonic()
        self.signer()
        self.assertLess(time.monotonic() - debut, 30)


# --------------------------------------------------------------------------
# Fixtures avec cryptography
# --------------------------------------------------------------------------

if not CRYPTOGRAPHY_ABSENTE:

    def nom_de(cn):
        return x509.Name([
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Cabinet d'essai"),
            x509.NameAttribute(NameOID.COMMON_NAME, cn)])

    @functools.lru_cache(maxsize=None)
    def autorite(cn, bits=2048):
        """(clé, certificat) d'une autorité d'essai. Mise en cache : générer une
        clé coûte plus que tout le reste d'un test."""
        cle = rsa.generate_private_key(public_exponent=65537, key_size=bits)
        maintenant = datetime.datetime.now(UTC)
        certificat_ca = (
            x509.CertificateBuilder()
            .subject_name(nom_de(cn)).issuer_name(nom_de(cn))
            .public_key(cle.public_key())
            .serial_number(x509.random_serial_number())
            # Un début fixe et ancien : les tests réémettent à des instants
            # injectés (2026, 2049…), jamais avant l'autorité (voir TestHorloge).
            .not_valid_before(datetime.datetime(2020, 1, 1, tzinfo=UTC))
            .not_valid_after(maintenant + 3650 * JOUR)
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(x509.KeyUsage(
                digital_signature=True, content_commitment=False,
                key_encipherment=False, data_encipherment=False,
                key_agreement=False, key_cert_sign=True, crl_sign=True,
                encipher_only=False, decipher_only=False), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(
                cle.public_key()), critical=False)
            .sign(cle, hashes.SHA256()))
        return cle, certificat_ca

    @functools.lru_cache(maxsize=None)
    def autorite_contrainte(cn, bits=2048):
        """(clé, certificat) d'une autorité à contraintes de nom, ÉCRITE COMME CELLE DU CABINET :
        l'extension vient de `generer_autorite.contraintes_de_nom()`, jamais recopiée ici."""
        import generer_autorite
        cle = rsa.generate_private_key(public_exponent=65537, key_size=bits)
        certificat_ca = (
            x509.CertificateBuilder()
            .subject_name(nom_de(cn)).issuer_name(nom_de(cn))
            .public_key(cle.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(datetime.datetime(2020, 1, 1, tzinfo=UTC))
            .not_valid_after(datetime.datetime.now(UTC) + 3650 * JOUR)
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(x509.KeyUsage(
                digital_signature=True, content_commitment=False,
                key_encipherment=False, data_encipherment=False,
                key_agreement=False, key_cert_sign=True, crl_sign=True,
                encipher_only=False, decipher_only=False), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(
                cle.public_key()), critical=False)
            .add_extension(generer_autorite.contraintes_de_nom(), critical=True)
            .sign(cle, hashes.SHA256()))
        return cle, certificat_ca

    @functools.lru_cache(maxsize=None)
    def cle_serveur(numero=0):
        return rsa.generate_private_key(public_exponent=65537, key_size=2048)

    ADRESSES = ("192.0.2.17", "127.0.0.1", "::1")

    def ancien_certificat(cle_ca, cert_ca, cle, jours_restants=7, debut_jours=None,
                          adresses=ADRESSES):
        """Un certificat serveur d'avant la réémission, avec les extensions de
        generer_autorite.py : SAN, BasicConstraints, KeyUsage, EKU, AKI.

        `debut_jours` fixe le début de validité, en jours à partir de maintenant
        (positif : un certificat « pas encore valide ») ; par défaut 825 jours
        avant l'expiration."""
        maintenant = datetime.datetime.now(UTC)
        debut = (maintenant + jours_restants * JOUR - 825 * JOUR
                 if debut_jours is None else maintenant + debut_jours * JOUR)
        return (
            x509.CertificateBuilder()
            .subject_name(nom_de("Bilan Posturologique"))
            .issuer_name(cert_ca.subject)
            .public_key(cle.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(debut)
            .not_valid_after(maintenant + jours_restants * JOUR)
            .add_extension(x509.SubjectAlternativeName(
                [x509.DNSName("localhost")]
                + [x509.IPAddress(ipaddress.ip_address(a)) for a in adresses]),
                critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None),
                           critical=True)
            .add_extension(x509.KeyUsage(
                digital_signature=True, content_commitment=False,
                key_encipherment=True, data_encipherment=False,
                key_agreement=False, key_cert_sign=False, crl_sign=False,
                encipher_only=False, decipher_only=False), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),
                           critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(
                cert_ca.public_key()), critical=False)
            .sign(cle_ca, hashes.SHA256()))

    def der_de(cert):
        return cert.public_bytes(serialization.Encoding.DER)

    def pem_de_cle(cle):
        return cle.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption())

    def cle_rsa_de(cle):
        nombres = cle.private_numbers()
        return certificat.CleRSA(
            nombres.public_numbers.n, nombres.public_numbers.e, nombres.d)


@SANS_CRYPTOGRAPHY
class Banc(AvecDossier, Refus):
    """Une autorité, un serveur et un ancien certificat, dans un dossier jetable,
    avec les noms de fichiers du cabinet."""

    def setUp(self):
        super().setUp()
        self.cle_ca, self.cert_ca = autorite("Autorité d'essai")
        self.cle = cle_serveur()
        self.ancien = ancien_certificat(self.cle_ca, self.cert_ca, self.cle)
        self.der_ancien = der_de(self.ancien)
        self.der_autorite = der_de(self.cert_ca)
        self.cle_autorite = cle_rsa_de(self.cle_ca)
        self.chemin_certificat = self.ecrire(
            "certificat.pem", self.ancien.public_bytes(serialization.Encoding.PEM))
        self.chemin_cle = self.ecrire("cle.pem", pem_de_cle(self.cle))
        self.chemin_autorite = self.ecrire(
            "autorite.crt", self.cert_ca.public_bytes(serialization.Encoding.PEM))
        self.chemin_cle_autorite = self.ecrire(
            "autorite-cle.pem", pem_de_cle(self.cle_ca))

    def reemettre(self, **kwargs):
        return certificat.reemettre(
            self.der_ancien, self.der_autorite, self.cle_autorite, MAINTENANT,
            **kwargs)

    def ecrire_neuf(self, der, nom="neuf.pem"):
        return self.ecrire(nom, certificat.en_pem(der))


def champs_de(der):
    """Les champs du TBS, relus par le code éprouvé (pour comparer des tranches)."""
    return certificat._decouper_certificat(der)


def tranche(der, element):
    return None if element is None else der[element.debut_tlv:element.fin]


class TestReemission(Banc):

    def test_les_champs_recopies_le_sont_a_l_octet(self):
        neuf = self.reemettre()
        avant, apres = champs_de(self.der_ancien), champs_de(neuf)
        for nom in ("version", "emetteur", "sujet", "cle_publique", "extensions"):
            with self.subTest(champ=nom):
                self.assertIsNotNone(getattr(avant, nom))
                self.assertEqual(tranche(self.der_ancien, getattr(avant, nom)),
                                 tranche(neuf, getattr(apres, nom)))
        self.assertEqual(
            [tranche(self.der_ancien, e) for e in avant.identifiants],
            [tranche(neuf, e) for e in apres.identifiants])

    def test_la_serie_est_neuve_non_nulle_et_differente(self):
        neuf = self.reemettre()
        relu = x509.load_der_x509_certificate(neuf)
        self.assertNotEqual(relu.serial_number, self.ancien.serial_number)
        self.assertGreater(relu.serial_number, 0)
        self.assertLess(relu.serial_number.bit_length(), 160)

    def test_une_serie_nulle_ou_egale_a_l_ancienne_est_retiree(self):
        ancienne = self.ancien.serial_number
        tirages = iter([0, ancienne, 0xABCDEF])
        demandes = []

        def aleatoire(bits):
            demandes.append(bits)
            return next(tirages)

        neuf = x509.load_der_x509_certificate(self.reemettre(aleatoire=aleatoire))
        self.assertEqual(neuf.serial_number, 0xABCDEF)
        self.assertEqual(demandes, [159, 159, 159])

    def test_une_serie_au_bit_de_poids_fort_pose_garde_un_entier_positif(self):
        # 159 bits ne le posent jamais ; l'encodeur doit pourtant rester juste.
        valeur = 1 << 63
        neuf = x509.load_der_x509_certificate(
            self.reemettre(aleatoire=lambda bits: valeur))
        self.assertEqual(neuf.serial_number, valeur)

    def test_un_generateur_defaillant_est_refuse_sans_boucle_infinie(self):
        self.assertRefus("inattendue", self.reemettre, aleatoire=lambda bits: 0)

    def validite(self, der):
        champs = champs_de(der)
        dates = certificat._enfants(
            der, champs.validite.debut, champs.validite.fin)
        return [(d.etiquette, der[d.debut:d.fin].decode("ascii")) for d in dates]

    def test_les_dates_sont_maintenant_moins_un_jour_puis_825_jours(self):
        neuf = self.reemettre()
        relu = x509.load_der_x509_certificate(neuf)
        debut = datetime.datetime(2026, 12, 4, 12, 0, 0, tzinfo=UTC)
        self.assertEqual(relu.not_valid_before_utc, debut)
        self.assertEqual(relu.not_valid_after_utc, debut + 825 * JOUR)
        # Les microsecondes de l'horloge ne passent pas dans le certificat.
        self.assertEqual(self.validite(neuf), [
            (0x17, "261204120000Z"), (0x17, "290308120000Z")])
        self.assertEqual(certificat.JOURS_CERTIFICAT_SERVEUR, 825)
        self.assertEqual(certificat.JOURS_MARGE_DEBUT, 1)

    def test_utctime_avant_2050_generalizedtime_a_partir_de_2050(self):
        cas = [
            # (maintenant, étiquettes attendues pour (début, fin))
            (datetime.datetime(2047, 1, 1, tzinfo=UTC), (0x17, 0x17)),
            (datetime.datetime(2049, 6, 1, tzinfo=UTC), (0x17, 0x18)),
            (datetime.datetime(2050, 1, 1, 12, tzinfo=UTC), (0x17, 0x18)),
            (datetime.datetime(2050, 6, 1, tzinfo=UTC), (0x18, 0x18)),
        ]
        for maintenant, attendues in cas:
            with self.subTest(maintenant=maintenant.isoformat()):
                neuf = certificat.reemettre(
                    self.der_ancien, self.der_autorite, self.cle_autorite,
                    maintenant)
                dates = self.validite(neuf)
                self.assertEqual(tuple(e for e, _ in dates), attendues)
                relu = x509.load_der_x509_certificate(neuf)
                debut = maintenant - JOUR
                self.assertEqual(relu.not_valid_before_utc, debut)
                self.assertEqual(relu.not_valid_after_utc, debut + 825 * JOUR)

    def test_un_instant_avec_fuseau_est_ramene_en_utc(self):
        paris = datetime.timezone(datetime.timedelta(hours=1))
        neuf = x509.load_der_x509_certificate(certificat.reemettre(
            self.der_ancien, self.der_autorite, self.cle_autorite,
            datetime.datetime(2026, 12, 5, 13, 0, 0, tzinfo=paris)))
        self.assertEqual(neuf.not_valid_before_utc,
                         datetime.datetime(2026, 12, 4, 12, 0, 0, tzinfo=UTC))

    def test_un_instant_sans_fuseau_est_refuse(self):
        self.assertRefus(
            "horloge", certificat.reemettre, self.der_ancien, self.der_autorite,
            self.cle_autorite, datetime.datetime(2026, 12, 5, 12, 0, 0))

    def test_l_algorithme_est_le_meme_dans_le_tbs_et_l_enveloppe(self):
        neuf = self.reemettre()
        champs = champs_de(neuf)
        algo_tbs = tranche(neuf, champs.algorithme)
        racine = certificat._racine(neuf, 0x30)
        morceaux = certificat._enfants(neuf, racine.debut, racine.fin)
        self.assertEqual(algo_tbs, tranche(neuf, morceaux[1]))
        # Le même que celui que cryptography a écrit dans l'ancien certificat.
        self.assertEqual(algo_tbs, tranche(
            self.der_ancien, champs_de(self.der_ancien).algorithme))
        self.assertEqual(algo_tbs, bytes.fromhex("300d06092a864886f70d01010b0500"))

    def test_l_ancien_certificat_n_est_pas_modifie(self):
        copie = bytes(self.der_ancien)
        self.reemettre()
        self.assertEqual(self.der_ancien, copie)

    def test_une_extension_inconnue_passe_intacte(self):
        # Une extension que ce code ne connaît pas (OID privé, critique) doit
        # passer intacte : c'est la raison de la copie par tranches.
        maintenant = datetime.datetime.now(UTC)
        ancien = (
            x509.CertificateBuilder()
            .subject_name(nom_de("Bilan Posturologique"))
            .issuer_name(self.cert_ca.subject)
            .public_key(self.cle.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(maintenant - 800 * JOUR)
            .not_valid_after(maintenant + 5 * JOUR)
            .add_extension(x509.SubjectAlternativeName(
                [x509.DNSName("localhost")]), critical=False)
            .add_extension(x509.UnrecognizedExtension(
                x509.ObjectIdentifier("1.3.6.1.4.1.99999.1"), b"\x04\x03abc"),
                critical=False)
            .sign(self.cle_ca, hashes.SHA256()))
        der = der_de(ancien)
        neuf = certificat.reemettre(
            der, self.der_autorite, self.cle_autorite, MAINTENANT)
        self.assertEqual(tranche(der, champs_de(der).extensions),
                         tranche(neuf, champs_de(neuf).extensions))
        relu = x509.load_der_x509_certificate(neuf)
        self.assertEqual(len(list(relu.extensions)), 2)


class TestRelecture(Banc):

    def test_cryptography_relit_le_certificat_neuf(self):
        neuf_der = self.reemettre()
        neuf = x509.load_der_x509_certificate(neuf_der)
        # Mêmes adresses, même émetteur, même sujet, même clé publique.
        self.assertEqual(
            neuf.extensions.get_extension_for_class(
                x509.SubjectAlternativeName).value.get_values_for_type(x509.IPAddress),
            self.ancien.extensions.get_extension_for_class(
                x509.SubjectAlternativeName).value.get_values_for_type(x509.IPAddress))
        self.assertEqual(neuf.issuer, self.ancien.issuer)
        self.assertEqual(neuf.subject, self.ancien.subject)
        self.assertEqual(neuf.public_key().public_numbers(),
                         self.ancien.public_key().public_numbers())
        # Mêmes extensions, dans le même ordre, chacune égale.
        self.assertEqual(list(neuf.extensions), list(self.ancien.extensions))
        # Série différente, durée de 825 jours, algorithme SHA-256 avec RSA.
        self.assertNotEqual(neuf.serial_number, self.ancien.serial_number)
        self.assertEqual(neuf.not_valid_after_utc - neuf.not_valid_before_utc,
                         825 * JOUR)
        self.assertEqual(neuf.signature_hash_algorithm.name, "sha256")

    def test_la_signature_est_verifiee_par_la_cle_publique_de_l_autorite(self):
        neuf = x509.load_der_x509_certificate(self.reemettre())
        self.cle_ca.public_key().verify(
            neuf.signature, neuf.tbs_certificate_bytes,
            padding.PKCS1v15(), hashes.SHA256())
        neuf.verify_directly_issued_by(self.cert_ca)
        # Témoin : la clé d'une autre autorité ne la vérifie pas.
        autre_cle, _ = autorite("Autre autorité")
        with self.assertRaises(Exception):
            autre_cle.public_key().verify(
                neuf.signature, neuf.tbs_certificate_bytes,
                padding.PKCS1v15(), hashes.SHA256())

    def test_le_lecteur_du_serveur_relit_adresses_et_expiration(self):
        import serveur
        neuf_der = self.reemettre()
        chemin = self.ecrire_neuf(neuf_der)
        ancien = serveur.lire_certificat(self.chemin_certificat)
        lu = serveur.lire_certificat(chemin)
        self.assertEqual(lu["adresses"], ancien["adresses"])
        self.assertEqual(
            tuple(map(str, lu["adresses"])), ("192.0.2.17", "127.0.0.1", "::1"))
        fin = datetime.datetime(2026, 12, 4, 12, 0, 0, tzinfo=UTC) + 825 * JOUR
        self.assertEqual(lu["expire_le"], fin)
        self.assertNotEqual(lu["expire_le"], ancien["expire_le"])

    def test_le_lecteur_strict_relit_le_certificat_neuf(self):
        neuf = self.reemettre()
        self.assertEqual(
            certificat.der_unique(certificat.en_pem(neuf), "CERTIFICATE"), neuf)
        # Et la réémission est elle-même rééémettable : le neuf sert d'ancien.
        deuxieme = certificat.reemettre(
            neuf, self.der_autorite, self.cle_autorite,
            MAINTENANT + 800 * JOUR)
        self.assertNotEqual(deuxieme, neuf)
        x509.load_der_x509_certificate(deuxieme).verify_directly_issued_by(
            self.cert_ca)


class TestRefus(Banc):

    def test_lecture_octet_apres_le_der_de_l_ancien(self):
        self.assertRefus("lecture", certificat.reemettre,
                         self.der_ancien + b"\x00", self.der_autorite,
                         self.cle_autorite, MAINTENANT)

    def test_lecture_chaine_de_deux_certificats_et_longueur_non_minimale(self):
        bloc = self.ancien.public_bytes(serialization.Encoding.PEM).decode("ascii")
        self.assertRefus("lecture", certificat.der_unique, bloc + bloc,
                         "CERTIFICATE")
        # Longueur de l'enveloppe réécrite sur trois octets dont un zéro en tête.
        der = self.der_ancien
        if der[1] != 0x82:
            raise ValueError("le certificat d'essai tient sur 0x82 octets de longueur")
        faux = b"\x30\x83\x00" + der[2:]
        self.assertRefus("lecture", certificat.reemettre, faux,
                         self.der_autorite, self.cle_autorite, MAINTENANT)
        # Témoin : l'original passe.
        self.assertIsInstance(
            certificat.reemettre(der, self.der_autorite, self.cle_autorite,
                                 MAINTENANT), bytes)

    def test_lecture_certificat_qui_n_en_est_pas_un(self):
        for der in (b"", b"\x30\x00", sequence(entier(1), entier(2), entier(3)),
                    sequence(sequence(entier(1)), sequence(), tlv(0x03, b"\x00"))):
            with self.subTest(der=der.hex()):
                self.assertRefus("lecture", certificat.reemettre, der,
                                 self.der_autorite, self.cle_autorite, MAINTENANT)

    def test_cle_autorite_d_une_autre_autorite(self):
        autre_cle, _ = autorite("Autre autorité")
        self.assertRefus(
            "cle-autorite", certificat.reemettre, self.der_ancien,
            self.der_autorite, cle_rsa_de(autre_cle), MAINTENANT)
        # La clé n'est jamais utilisée : refus avant toute signature.
        with unittest.mock.patch.object(
                certificat, "_exponentiation_privee",
                side_effect=RuntimeError("appelée")):
            self.assertRefus(
                "cle-autorite", certificat.reemettre, self.der_ancien,
                self.der_autorite, cle_rsa_de(autre_cle), MAINTENANT)

    def test_cle_autorite_d_un_exposant_different(self):
        cle = certificat.CleRSA(self.cle_autorite.n, self.cle_autorite.e + 2,
                                self.cle_autorite.d)
        self.assertRefus("cle-autorite", certificat.reemettre, self.der_ancien,
                         self.der_autorite, cle, MAINTENANT)

    def test_autorite_emetteur_different_du_sujet(self):
        # Un ancien certificat émis par une autre autorité, d'un autre nom.
        autre_cle, autre_cert = autorite("Autre autorité")
        etranger = der_de(ancien_certificat(
            autre_cle, autre_cert, self.cle))
        self.assertRefus("autorite", certificat.reemettre, etranger,
                         self.der_autorite, self.cle_autorite, MAINTENANT)

    def test_autorite_illisible(self):
        for der in (b"", self.der_autorite + b"\x00", self.der_ancien[:-1],
                    sequence(entier(1))):
            with self.subTest(der=der[:8].hex()):
                self.assertRefus("autorite", certificat.reemettre, self.der_ancien,
                                 der, self.cle_autorite, MAINTENANT)

    def test_autorite_dont_la_cle_n_est_pas_rsa(self):
        cle_ec = ec.generate_private_key(ec.SECP256R1())
        nom = nom_de("Autorité en courbe")
        maintenant = datetime.datetime.now(UTC)
        courbe = (
            x509.CertificateBuilder().subject_name(nom).issuer_name(nom)
            .public_key(cle_ec.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(maintenant - JOUR).not_valid_after(maintenant + JOUR)
            .sign(cle_ec, hashes.SHA256()))
        self.assertRefus("autorite", certificat.reemettre, self.der_ancien,
                         der_de(courbe), self.cle_autorite, MAINTENANT)

    def test_un_refus_ne_signe_rien(self):
        with unittest.mock.patch.object(
                certificat, "_exponentiation_privee",
                side_effect=RuntimeError("appelée")):
            for der_ancien, der_autorite in (
                    (self.der_ancien + b"\x00", self.der_autorite),
                    (self.der_ancien, b"")):
                with self.assertRaises(certificat.ReemissionRefusee):
                    certificat.reemettre(
                        der_ancien, der_autorite, self.cle_autorite, MAINTENANT)


class TestHorloge(Banc):
    """Aucune réémission à une heure antérieure au début de l'autorité qui signe :
    une horloge revenue à 1970 ou 2000 donnerait un certificat expiré dès que
    l'heure est corrigée. L'autorité du banc commence le 1er janvier 2020."""

    def reemettre_a(self, maintenant):
        return certificat.reemettre(
            self.der_ancien, self.der_autorite, self.cle_autorite, maintenant)

    def test_une_horloge_anterieure_a_l_autorite_est_refusee(self):
        for annee in (1970, 2000, 2019):
            with self.subTest(annee=annee):
                with unittest.mock.patch.object(
                        certificat, "_exponentiation_privee",
                        side_effect=RuntimeError("rien ne doit être signé")):
                    self.assertRefus(
                        "horloge", self.reemettre_a,
                        datetime.datetime(annee, 6, 1, 12, tzinfo=UTC))

    def test_la_borne_est_le_debut_de_l_autorite(self):
        # Témoin : à l'instant exact du début de l'autorité, c'est accepté ; une
        # seconde avant, refusé.
        juste = datetime.datetime(2020, 1, 1, 0, 0, 0, tzinfo=UTC)
        self.assertIsInstance(self.reemettre_a(juste), bytes)
        self.assertRefus("horloge", self.reemettre_a, juste - datetime.timedelta(seconds=1))

    def test_une_autorite_au_debut_illisible_est_refusee(self):
        # Une date de début mal formée : ce n'est pas une autorité lisible.
        # L'octet du mois passe de « 01 » à « 1x ».
        der = bytearray(self.der_autorite)
        position = bytes(der).index(b"200101000000Z")
        der[position + 2:position + 4] = b"1x"
        self.assertRefus("autorite", certificat.reemettre, self.der_ancien,
                         bytes(der), self.cle_autorite, MAINTENANT)


    # --- controler_horloge (C3-T3c, R1) : la décision sur autorite.crt seul ------

    DEBUT_AUTORITE = datetime.datetime(2020, 1, 1, 0, 0, 0, tzinfo=UTC)

    def test_controler_horloge_la_borne_est_le_debut_de_l_autorite(self):
        self.assertIsNone(
            certificat.controler_horloge(self.der_autorite, self.DEBUT_AUTORITE))
        self.assertIsNone(certificat.controler_horloge(
            self.der_autorite, self.DEBUT_AUTORITE + datetime.timedelta(seconds=1)))
        self.assertIsNone(certificat.controler_horloge(self.der_autorite, MAINTENANT))
        self.assertRefus(
            "horloge", certificat.controler_horloge, self.der_autorite,
            self.DEBUT_AUTORITE - datetime.timedelta(seconds=1))
        for annee in (1970, 2000, 2019):
            with self.subTest(annee=annee):
                self.assertRefus(
                    "horloge", certificat.controler_horloge, self.der_autorite,
                    datetime.datetime(annee, 6, 1, 12, tzinfo=UTC))

    def test_controler_horloge_compare_en_utc_quel_que_soit_le_fuseau(self):
        # 2020-01-01 00:00 UTC est le 31 décembre 2019, 19 h, à UTC-5.
        ouest = datetime.timezone(datetime.timedelta(hours=-5))
        self.assertIsNone(certificat.controler_horloge(
            self.der_autorite, datetime.datetime(2019, 12, 31, 19, 0, tzinfo=ouest)))
        self.assertRefus(
            "horloge", certificat.controler_horloge, self.der_autorite,
            datetime.datetime(2019, 12, 31, 18, 59, 59, tzinfo=ouest))

    def test_controler_horloge_refuse_un_instant_sans_fuseau(self):
        self.assertRefus(
            "horloge", certificat.controler_horloge, self.der_autorite,
            datetime.datetime(2026, 12, 11, 12, 0, 0))

    def test_controler_horloge_refuse_une_autorite_illisible(self):
        der = bytearray(self.der_autorite)
        position = bytes(der).index(b"200101000000Z")
        der[position + 2:position + 4] = b"1x"
        for nom, illisible in (
                ("date-alteree", bytes(der)), ("vide", b""),
                ("octet-en-trop", self.der_autorite + b"\x00"),
                ("tronquee", self.der_autorite[:-1]),
                ("pas-un-certificat", sequence(entier(1)))):
            with self.subTest(cas=nom):
                self.assertRefus("autorite", certificat.controler_horloge,
                                 illisible, MAINTENANT)

    def test_controler_horloge_ne_signe_rien_et_ne_lit_aucune_cle(self):
        # La fonction ne reçoit que le DER de l'autorité : c'est tout l'objet de R1.
        with unittest.mock.patch.object(
                certificat, "_exponentiation_privee",
                side_effect=RuntimeError("rien ne doit être signé")), \
                unittest.mock.patch.object(
                    certificat, "lire_cle_autorite",
                    side_effect=RuntimeError("aucune clé ne doit être lue")):
            self.assertIsNone(
                certificat.controler_horloge(self.der_autorite, MAINTENANT))
            self.assertRefus("horloge", certificat.controler_horloge,
                             self.der_autorite,
                             datetime.datetime(2019, 6, 1, tzinfo=UTC))


class TestTemps(unittest.TestCase):
    """`_lire_temps`, sans cryptography : la date de début de l'autorité."""

    def lire(self, etiquette, texte):
        der = tlv(etiquette, texte)
        return certificat._lire_temps(der, certificat._lire_element(der, 0, len(der)))

    def test_utctime_et_generalizedtime(self):
        self.assertEqual(self.lire(0x17, b"201231235959Z"),
                         datetime.datetime(2020, 12, 31, 23, 59, 59, tzinfo=UTC))
        self.assertEqual(self.lire(0x17, b"490101000000Z").year, 2049)
        self.assertEqual(self.lire(0x17, b"500101000000Z").year, 1950)
        self.assertEqual(self.lire(0x18, b"20500101000000Z"),
                         datetime.datetime(2050, 1, 1, tzinfo=UTC))

    def test_les_formes_non_canoniques_sont_refusees(self):
        for etiquette, texte in (
                (0x17, b"2012312359Z"), (0x17, b"201231235959+0100"),
                (0x17, b"201231235959"), (0x17, b"20123123595ZZ"),
                (0x17, b"201331235959Z"), (0x18, b"2050010100000Z"),
                (0x18, b"20500101000000"), (0x17, "20123123595é".encode("utf-8")),
                (0x04, b"201231235959Z")):
            with self.subTest(texte=texte):
                with self.assertRaises(certificat._ErreurDer):
                    self.lire(etiquette, texte)


class TestOracle(Banc):

    @staticmethod
    def fabrique(chemin_certificat, chemin_cle, alpn=("http/1.1",)):
        """Une fabrique équivalente à celle du serveur (B1 du contrat)."""
        contexte = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        contexte.minimum_version = ssl.TLSVersion.TLSv1_2
        if alpn:
            contexte.set_alpn_protocols(list(alpn))
        contexte.load_cert_chain(chemin_certificat, chemin_cle)
        return contexte

    def preparer(self):
        der = self.reemettre()
        return der, self.ecrire_neuf(der)

    def verifier(self, chemin, der, **kwargs):
        autorite_chemin = kwargs.pop("autorite", self.chemin_autorite)
        cle = kwargs.pop("cle", self.chemin_cle)
        fabrique = kwargs.pop("fabrique", self.fabrique)
        certificat.verifier_par_ssl(chemin, cle, autorite_chemin, fabrique, der)

    def test_le_certificat_neuf_est_accepte(self):
        der, chemin = self.preparer()
        self.assertIsNone(self.verifier(chemin, der))

    def test_l_ancien_certificat_est_accepte_aussi_et_sert_de_temoin(self):
        # Sans quoi tous les refus ci-dessous pourraient venir de l'oracle.
        self.assertIsNone(
            self.verifier(self.chemin_certificat, self.der_ancien))

    def test_une_cle_etrangere_est_refusee(self):
        der, chemin = self.preparer()
        autre = self.ecrire("etrangere.pem", pem_de_cle(cle_serveur(1)))
        self.assertRefus("verification", self.verifier, chemin, der, cle=autre)

    def test_une_autre_autorite_est_refusee(self):
        der, chemin = self.preparer()
        _, autre = autorite("Autre autorité")
        autre_chemin = self.ecrire(
            "autre.crt", autre.public_bytes(serialization.Encoding.PEM))
        self.assertRefus("verification", self.verifier, chemin, der,
                         autorite=autre_chemin)

    def test_une_signature_alteree_est_refusee(self):
        der, _ = self.preparer()
        altere = bytearray(der)
        altere[-1] ^= 0x01
        chemin = self.ecrire_neuf(bytes(altere), "altere.pem")
        self.assertRefus("verification", self.verifier, chemin, bytes(altere))

    def test_une_fabrique_sans_alpn_est_refusee(self):
        der, chemin = self.preparer()
        sans_alpn = lambda c, k: self.fabrique(c, k, alpn=())
        self.assertRefus("verification", self.verifier, chemin, der,
                         fabrique=sans_alpn)

    def test_un_autre_alpn_est_refuse(self):
        der, chemin = self.preparer()
        h2 = lambda c, k: self.fabrique(c, k, alpn=("h2",))
        self.assertRefus("verification", self.verifier, chemin, der, fabrique=h2)

    def test_un_der_attendu_different_est_refuse(self):
        der, chemin = self.preparer()
        self.assertRefus("verification", self.verifier, chemin, self.der_ancien)
        self.assertRefus("verification", self.verifier, chemin, der + b"\x00")

    def test_une_fabrique_qui_leve_est_une_verification_refusee(self):
        der, chemin = self.preparer()

        def fabrique(c, k):
            raise ssl.SSLError("texte qui ne doit pas sortir : /chemin/secret")

        erreur = self.assertRefus("verification", self.verifier, chemin, der,
                                  fabrique=fabrique)
        self.assertNotIn("secret", str(erreur))

    def test_un_fichier_absent_est_une_verification_refusee(self):
        der, _ = self.preparer()
        self.assertRefus("verification", self.verifier,
                         os.path.join(self.dossier, "absent.pem"), der)

    def test_un_certificat_expire_est_refuse(self):
        # Le client vérifie les dates : l'oracle voit ce que verrait la tablette.
        expire = ancien_certificat(
            self.cle_ca, self.cert_ca, self.cle, jours_restants=-3)
        chemin = self.ecrire(
            "expire.pem", expire.public_bytes(serialization.Encoding.PEM))
        self.assertRefus("verification", self.verifier, chemin, der_de(expire))

    def test_aucune_socket_n_est_ouverte(self):
        der, chemin = self.preparer()
        import socket
        with unittest.mock.patch.object(
                socket.socket, "connect", side_effect=RuntimeError("réseau")), \
                unittest.mock.patch.object(
                    socket.socket, "bind", side_effect=RuntimeError("réseau")):
            self.assertIsNone(self.verifier(chemin, der))


@SANS_CRYPTOGRAPHY
class TestAutoriteContrainte(AvecDossier, Refus):
    """C3-T3d2, 8.d2.2 : une autorité neuve du cabinet porte une contrainte de noms (critique) ;
    la réémission de C3-T3b recopie les extensions du certificat serveur à l'octet, puis fait
    juger le neuf par OpenSSL contre cette autorité. Le certificat doit y passer ; un certificat
    qui porterait une adresse publique (fabriqué ici, jamais par `generer_autorite`) doit être
    refusé par l'oracle, et le même certificat sous une autorité SANS contrainte, accepté : le
    refus vient bien de la contrainte et d'elle seule."""

    ADRESSES_DU_CABINET = ("192.168.1.13", "127.0.0.1", "::1")

    def setUp(self):
        super().setUp()
        self.cle_ca, self.cert_ca = autorite_contrainte("Autorité contrainte d'essai")
        self.cle = cle_serveur()
        self.chemin_autorite = self.ecrire(
            "autorite.crt", self.cert_ca.public_bytes(serialization.Encoding.PEM))
        self.chemin_cle = self.ecrire("cle.pem", pem_de_cle(self.cle))
        self.cle_autorite = cle_rsa_de(self.cle_ca)

    def reemettre(self, ancien, cert_ca=None, cle_ca=None):
        """(DER neuf, chemin du PEM) de la réémission de `ancien` sous l'autorité donnée."""
        der = certificat.reemettre(
            der_de(ancien), der_de(cert_ca or self.cert_ca),
            cle_rsa_de(cle_ca or self.cle_ca), MAINTENANT)
        return der, self.ecrire("neuf-%d.pem" % len(os.listdir(self.dossier)),
                                certificat.en_pem(der))

    def verifier(self, chemin, der, autorite_chemin=None):
        certificat.verifier_par_ssl(
            chemin, self.chemin_cle, autorite_chemin or self.chemin_autorite,
            TestOracle.fabrique, der)

    def test_l_autorite_porte_une_contrainte_critique(self):
        extension = self.cert_ca.extensions.get_extension_for_class(x509.NameConstraints)
        self.assertTrue(extension.critical)

    @SOUS_OPENSSL
    def test_la_reemission_sous_une_autorite_contrainte_est_acceptee(self):
        ancien = ancien_certificat(self.cle_ca, self.cert_ca, self.cle,
                                   adresses=self.ADRESSES_DU_CABINET)
        der, chemin = self.reemettre(ancien)
        self.assertIsNone(self.verifier(chemin, der))

    @SOUS_OPENSSL
    def test_un_certificat_a_adresse_publique_est_refuse_par_l_oracle(self):
        # Hors de `generer_autorite`, qui le refuserait : l'oracle est la seconde ligne.
        public = ancien_certificat(self.cle_ca, self.cert_ca, self.cle,
                                   adresses=("8.8.8.8", "127.0.0.1"))
        chemin = self.ecrire("public.pem", public.public_bytes(serialization.Encoding.PEM))
        self.assertRefus("verification", self.verifier, chemin, der_de(public))
        # Sa réémission hérite du défaut : les extensions sont recopiées à l'octet.
        der, neuf = self.reemettre(public)
        self.assertRefus("verification", self.verifier, neuf, der)

    def test_le_meme_certificat_est_accepte_sous_une_autorite_sans_contrainte(self):
        # Le témoin : sans lui, le refus ci-dessus pourrait venir de n'importe quoi.
        cle_ca, cert_ca = autorite("Autorité sans contrainte")
        autorite_chemin = self.ecrire(
            "libre.crt", cert_ca.public_bytes(serialization.Encoding.PEM))
        public = ancien_certificat(cle_ca, cert_ca, self.cle, adresses=("8.8.8.8", "127.0.0.1"))
        chemin = self.ecrire("public-libre.pem", public.public_bytes(serialization.Encoding.PEM))
        self.assertIsNone(self.verifier(chemin, der_de(public), autorite_chemin))

    @SOUS_OPENSSL
    def test_un_nom_de_domaine_hors_du_nom_permis_est_refuse(self):
        # La contrainte vaut aussi pour les noms : seul `localhost` est permis.
        etranger = (
            x509.CertificateBuilder()
            .subject_name(nom_de("Bilan Posturologique")).issuer_name(self.cert_ca.subject)
            .public_key(self.cle.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(datetime.datetime.now(UTC) - JOUR)
            .not_valid_after(datetime.datetime.now(UTC) + 30 * JOUR)
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("exemple.org")]),
                           critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),
                           critical=False)
            .sign(self.cle_ca, hashes.SHA256()))
        chemin = self.ecrire("etranger.pem", etranger.public_bytes(serialization.Encoding.PEM))
        self.assertRefus("verification", self.verifier, chemin, der_de(etranger))


# --------------------------------------------------------------------------
# Durée de vie
# --------------------------------------------------------------------------

def lire_constante_entiere(source, nom):
    """La valeur entière littérale de `nom = <entier>` au niveau d'un module,
    lue dans l'arbre syntaxique : jamais importée, jamais transcrite."""
    for noeud in ast.parse(source).body:
        if (isinstance(noeud, ast.Assign) and len(noeud.targets) == 1
                and isinstance(noeud.targets[0], ast.Name)
                and noeud.targets[0].id == nom
                and isinstance(noeud.value, ast.Constant)
                and isinstance(noeud.value.value, int)):
            return noeud.value.value
    raise LookupError(nom)


class TestDuree(unittest.TestCase):

    def test_la_duree_est_celle_de_generer_autorite(self):
        # generer_autorite.py n'est pas importable sans `cryptography` : on le lit.
        with open(os.path.join(PROJET, "serveur", "generer_autorite.py"),
                  encoding="utf-8") as f:
            source = f.read()
        self.assertEqual(lire_constante_entiere(source, "JOURS_SERVEUR"),
                         certificat.JOURS_CERTIFICAT_SERVEUR)

    def test_le_lecteur_de_constante_mord(self):
        # Le test ci-dessus rougirait si l'un des deux changeait seul : la preuve.
        source = "JOURS_SERVEUR = 825        # commentaire\nAUTRE = 3\n"
        self.assertEqual(lire_constante_entiere(source, "JOURS_SERVEUR"), 825)
        self.assertNotEqual(
            lire_constante_entiere(source.replace("825", "398"), "JOURS_SERVEUR"),
            certificat.JOURS_CERTIFICAT_SERVEUR)
        with self.assertRaises(LookupError):
            lire_constante_entiere("AUTRE = 3\n", "JOURS_SERVEUR")


if __name__ == "__main__":
    unittest.main()
