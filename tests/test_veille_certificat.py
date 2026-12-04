"""La veille du certificat : échéance et adresse, visibles à distance (C3-T2a).

Le serveur sait dire, dans `technique.log` et sur `/etat`, que le certificat
approche de l'expiration ou ne couvre plus l'adresse du PC. Il ne répare rien
(la réémission est C3-T2b) et n'arrête jamais rien (D3) : ce fichier fige aussi
le démarrage tel qu'il est.

  TestDemarrage — un vrai serveur en bac à sable : refus sans certificat, sans
                  clé appariée ; démarrage avec un certificat expiré, qui
                  laisse une ligne `CERTIFICAT` et un avertissement ;
  (suite)       — l'échéance, le détail, la répétition, le fil, les gardes.

    python3 -m unittest tests.test_veille_certificat
    python3 -O -m unittest tests.test_veille_certificat

Les tests qui fabriquent un certificat ont besoin de `cryptography` : sans lui
ils sont sautés, et la CI (Python 3.9 et 3.13) juge. Le serveur, lui, n'en a
jamais besoin.

Bibliothèque standard seule, hors ce point. Pas d'`assert` nu : il s'évaporerait
sous -O. Aucun test ne lit un fichier réel du cabinet : tout tourne dans un bac
à sable jetable.
"""

import datetime
import http.client
import ipaddress
import json
import os
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import unittest

DOSSIER_TESTS = os.path.dirname(os.path.abspath(__file__))
PROJET = os.path.dirname(DOSSIER_TESTS)
sys.path.insert(0, os.path.join(PROJET, "serveur"))
sys.path.insert(0, DOSSIER_TESTS)

import serveur
from test_integration import (
    MODULES_VOISINS, MOT_DE_PASSE, UTILISATEUR, attendre_lignes_technique,
    compter_lignes_technique, cryptography_absente, demarrer_sandbox_court,
    port_libre, preparer_sandbox)

if not cryptography_absente():
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa


def lire(dossier, nom):
    chemin = os.path.join(dossier, nom)
    if not os.path.exists(chemin):
        return ""
    with open(chemin, encoding="utf-8") as f:
        return f.read()


def lignes_technique(dossier, evenement):
    """Les lignes de technique.log dont le SECOND mot est exactement
    `evenement` : jamais une sous-chaîne (DEMARRAGE préfixe DEMARRAGE_REFUSE)."""
    return [ligne for ligne in lire(dossier, "technique.log").splitlines()
            if ligne.split(" ", 2)[1:2] == [evenement]]


def port_ferme(port):
    """Vrai si rien n'écoute sur ce port de la boucle locale."""
    try:
        with socket.create_connection(("127.0.0.1", port), 1):
            return False
    except OSError:
        return True


def lancer_et_attendre(dossier):
    """Lance le serveur du bac et attend sa fin : pour un démarrage refusé."""
    return subprocess.run(
        [sys.executable, "-u", os.path.join("serveur", "serveur.py")],
        cwd=dossier, capture_output=True, text=True, timeout=30)


def bac_sans_infrastructure(config_extra=None):
    """Un bac sans autorité ni certificat, qui n'a pas besoin de cryptography :
    le serveur, ses deux modules voisins, et un config.json. Rend (dossier,
    port) ; le nettoyage est confié à l'appelant."""
    dossier = tempfile.mkdtemp(prefix="bilan-test-veille-")
    os.mkdir(os.path.join(dossier, "serveur"))
    for nom in ("serveur/serveur.py",) + MODULES_VOISINS:
        shutil.copy(os.path.join(PROJET, nom), os.path.join(dossier, nom))
    port = port_libre()
    config = {"port": port, "dossier_pdf": "bilans",
              "utilisateur": UTILISATEUR,
              "mot_de_passe": serveur.hacher(MOT_DE_PASSE),
              "certificat": "certificat.pem", "cle_privee": "cle.pem"}
    config.update(config_extra or {})
    with open(os.path.join(dossier, "config.json"), "w") as f:
        json.dump(config, f)
    return dossier, port


def poser_certificat(dossier, jours_restants):
    """Remplace le certificat du bac par un certificat qui expire dans
    `jours_restants` jours (négatif : déjà expiré), signé par l'autorité DU BAC
    et portant la clé du bac : il reste apparié, seule sa date change.

    Les clés lues sont celles du bac à sable jetable, jamais celles d'un
    cabinet."""
    with open(os.path.join(dossier, "autorite-cle.pem"), "rb") as f:
        cle_autorite = serialization.load_pem_private_key(f.read(), password=None)
    with open(os.path.join(dossier, "autorite.crt"), "rb") as f:
        autorite = x509.load_pem_x509_certificate(f.read())
    with open(os.path.join(dossier, "cle.pem"), "rb") as f:
        cle = serialization.load_pem_private_key(f.read(), password=None)

    maintenant = datetime.datetime.now(datetime.timezone.utc)
    fin = maintenant + datetime.timedelta(days=jours_restants)
    # Un début antérieur à la fin, quel que soit le signe de jours_restants.
    debut = min(maintenant, fin) - datetime.timedelta(days=30)
    certificat = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(
            x509.oid.NameOID.COMMON_NAME, "Bilan Posturologique")]))
        .issuer_name(autorite.subject)
        .public_key(cle.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(debut)
        .not_valid_after(fin)
        .add_extension(x509.SubjectAlternativeName([
            x509.DNSName("localhost"),
            x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),
            critical=False)
        .sign(cle_autorite, hashes.SHA256()))
    with open(os.path.join(dossier, "certificat.pem"), "wb") as f:
        f.write(certificat.public_bytes(serialization.Encoding.PEM))


def poser_cle_etrangere(dossier):
    """Remplace cle.pem du bac par une autre clé : le certificat ne lui
    correspond plus."""
    cle = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with open(os.path.join(dossier, "cle.pem"), "wb") as f:
        f.write(cle.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption()))


def sante_sans_verification(port):
    """GET /sante sans vérifier le certificat : celui du bac peut être expiré,
    et l'on veut seulement savoir si le serveur répond."""
    contexte = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    contexte.check_hostname = False
    contexte.verify_mode = ssl.CERT_NONE
    connexion = http.client.HTTPSConnection(
        "127.0.0.1", port, context=contexte, timeout=10)
    try:
        connexion.request("GET", "/sante")
        reponse = connexion.getresponse()
        return reponse.status, reponse.read()
    finally:
        connexion.close()


class TestDemarrage(unittest.TestCase):
    """Le démarrage tel qu'il est, figé avant d'y toucher (§6, étape 1).

    Les trois premiers sont des tests de préservation : ils passent sur le
    serveur d'avant C3-T2a comme sur celui d'après. C'est voulu."""

    def lancer(self, dossier, port):
        self.addCleanup(shutil.rmtree, dossier, ignore_errors=True)
        return lancer_et_attendre(dossier)

    def test_certificat_absent(self):
        dossier, port = bac_sans_infrastructure()
        sortie = self.lancer(dossier, port)
        self.assertEqual(sortie.returncode, 1)
        self.assertIn("Refus de démarrer", sortie.stdout)
        self.assertIn("certificat.pem", sortie.stdout)
        self.assertTrue(port_ferme(port), "le port a été ouvert malgré le refus")
        self.assertEqual(compter_lignes_technique(dossier, "DEMARRAGE"), 0)

    def test_cle_absente_seule(self):
        # Le certificat est là, la clé non : même refus, et la clé est nommée.
        dossier, port = bac_sans_infrastructure()
        with open(os.path.join(dossier, "certificat.pem"), "w") as f:
            f.write("pas un certificat\n")
        sortie = self.lancer(dossier, port)
        self.assertEqual(sortie.returncode, 1)
        self.assertIn("Refus de démarrer", sortie.stdout)
        self.assertIn("cle.pem", sortie.stdout)
        self.assertNotIn("certificat.pem introuvable", sortie.stdout)
        self.assertTrue(port_ferme(port))

    def test_certificat_illisible(self):
        dossier, port = bac_sans_infrastructure()
        for nom in ("certificat.pem", "cle.pem"):
            with open(os.path.join(dossier, nom), "w") as f:
                f.write("pas un fichier PEM\n")
        sortie = self.lancer(dossier, port)
        self.assertEqual(sortie.returncode, 1)
        self.assertIn("Certificat inutilisable", sortie.stdout)
        self.assertTrue(port_ferme(port))
        self.assertEqual(compter_lignes_technique(dossier, "DEMARRAGE"), 0)

    @unittest.skipIf(cryptography_absente(),
                     "cryptography requis pour fabriquer les certificats")
    def test_cle_non_appariee(self):
        dossier, port = preparer_sandbox(avant_demarrage=poser_cle_etrangere)
        sortie = self.lancer(dossier, port)
        self.assertEqual(sortie.returncode, 1)
        self.assertIn("Certificat inutilisable", sortie.stdout)
        self.assertTrue(port_ferme(port))
        self.assertEqual(compter_lignes_technique(dossier, "DEMARRAGE"), 0)

    @unittest.skipIf(cryptography_absente(),
                     "cryptography requis pour fabriquer les certificats")
    def test_expire_demarre(self):
        # D3 : un certificat expiré, présent et apparié, ne fait pas refuser
        # le démarrage. Un serveur arrêté ne laisse même plus charger le
        # formulaire ; le navigateur, lui, offre un avertissement franchissable.
        dossier, port, processus = demarrer_sandbox_court(
            attendre_demarrage_technique=True,
            avant_demarrage=lambda d: poser_certificat(d, -2))
        self.addCleanup(shutil.rmtree, dossier, ignore_errors=True)
        self.addCleanup(processus.communicate)
        self.addCleanup(processus.terminate)
        self.assertIsNone(processus.poll())
        statut, corps = sante_sans_verification(port)
        self.assertEqual(statut, 200)
        self.assertEqual(json.loads(corps.decode("utf-8")), {"etat": "ok"})


if __name__ == "__main__":
    unittest.main()
