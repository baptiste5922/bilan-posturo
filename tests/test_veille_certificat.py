"""La veille du certificat : échéance et adresse, visibles à distance (C3-T2a).

Le serveur sait dire, dans `technique.log` et sur `/etat`, que le certificat
approche de l'expiration ou ne couvre plus l'adresse du PC. Il ne répare rien
(la réémission est C3-T2b) et n'arrête jamais rien (D3) : ce fichier fige aussi
le démarrage tel qu'il est.

  TestEcheance   — `echeance_certificat` : les bornes, et jamais une levée ;
  TestDetail     — `detail_certificat` : la forme exacte, sans adresse ;
  TestRepetition — `veiller_certificat` : quand la ligne est écrite (D6) ;
  TestFil        — la veille et la purge ne s'empêchent pas l'une l'autre ;
  TestGardes     — les deux tables de module couvrent leur vocabulaire ;
  TestDemarrage  — un vrai serveur en bac à sable : refus sans certificat, sans
                   clé appariée ; démarrage avec un certificat expiré, qui
                   laisse une ligne `CERTIFICAT` et un avertissement.

    python3 -m unittest tests.test_veille_certificat
    python3 -O -m unittest tests.test_veille_certificat

Les tests qui fabriquent un certificat ont besoin de `cryptography` : sans lui
ils sont sautés, et la CI (Python 3.9 et 3.13) juge. Le serveur, lui, n'en a
jamais besoin.

Bibliothèque standard seule, hors ce point. Pas d'`assert` nu : il s'évaporerait
sous -O. Aucun test ne lit un fichier réel du cabinet : tout tourne dans un bac
à sable jetable.
"""

import ast
import base64
import datetime
import http.client
import inspect
import ipaddress
import json
import os
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import textwrap
import threading
import unittest
import unittest.mock

DOSSIER_TESTS = os.path.dirname(os.path.abspath(__file__))
PROJET = os.path.dirname(DOSSIER_TESTS)
sys.path.insert(0, os.path.join(PROJET, "serveur"))
sys.path.insert(0, DOSSIER_TESTS)

import serveur
from test_integration import (
    MODULES_VOISINS, MOT_DE_PASSE, UTILISATEUR, attendre_lignes_technique,
    chercher_adresse, compter_lignes_technique, cryptography_absente,
    demarrer_sandbox_court, port_libre, preparer_sandbox)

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


def etat_sans_verification(port, json_demande=True):
    """GET /etat authentifié, sans vérifier le certificat (celui du bac peut
    être expiré) : (statut, corps décodé en texte)."""
    contexte = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    contexte.check_hostname = False
    contexte.verify_mode = ssl.CERT_NONE
    jeton = base64.b64encode("{}:{}".format(
        UTILISATEUR, MOT_DE_PASSE).encode("utf-8")).decode("ascii")
    connexion = http.client.HTTPSConnection(
        "127.0.0.1", port, context=contexte, timeout=10)
    try:
        entetes = {"Authorization": "Basic " + jeton}
        if json_demande:
            entetes["Accept"] = "application/json"
        connexion.request("GET", "/etat", headers=entetes)
        reponse = connexion.getresponse()
        return reponse.status, reponse.read().decode("utf-8")
    finally:
        connexion.close()


MAINTENANT = datetime.datetime(2026, 12, 4, 12, 0, 0, tzinfo=datetime.timezone.utc)
JOUR = datetime.timedelta(days=1)
# Adresses de documentation (RFC 5737), jamais portées par un PC : un détail
# qui les laisserait filtrer serait attrapé par chercher_adresse.
UNE_ADRESSE = ipaddress.ip_address("192.0.2.17")
UNE_AUTRE = ipaddress.ip_address("2001:db8::17")
BOUCLE = ipaddress.ip_address("127.0.0.1")


class TestEcheance(unittest.TestCase):

    def jeton(self, ecart):
        return serveur.echeance_certificat(MAINTENANT + ecart, MAINTENANT)

    def test_bornes_du_contrat(self):
        demi_jour = datetime.timedelta(hours=12)
        cas = [
            (31 * JOUR, "valide"), (30 * JOUR, "valide"),
            (29 * JOUR, "a-renouveler"), (15 * JOUR, "a-renouveler"),
            (14 * JOUR, "urgent"), (1 * JOUR, "urgent"),
            (demi_jour, "urgent"), (-1 * JOUR, "expire")]
        for ecart, attendu in cas:
            with self.subTest(ecart=str(ecart)):
                self.assertEqual(self.jeton(ecart)[0], attendu)
        self.assertEqual(
            serveur.echeance_certificat(None, MAINTENANT)[0], "inconnue")

    def test_les_jours_sont_ceux_de_la_borne(self):
        self.assertEqual(self.jeton(31 * JOUR), ("valide", 31))
        self.assertEqual(self.jeton(14 * JOUR), ("urgent", 14))
        self.assertEqual(self.jeton(datetime.timedelta(hours=12)), ("urgent", 0))
        # Quelques heures de retard : « -1 jour », comme `_texte_certificat`
        # (même plancher), et déjà expiré.
        self.assertEqual(self.jeton(-datetime.timedelta(hours=1)), ("expire", -1))
        self.assertEqual(self.jeton(-3 * JOUR), ("expire", -3))

    def test_les_seuils_sont_les_constantes(self):
        # Dérivé des constantes, jamais « 14 » ni « 30 » transcrits : changer
        # une constante déplace la borne, et le jeton suit.
        urgent = serveur.JOURS_CERTIFICAT_URGENT
        a_renouveler = serveur.JOURS_CERTIFICAT_A_RENOUVELER
        self.assertLess(urgent, a_renouveler)
        self.assertEqual(self.jeton(urgent * JOUR)[0], "urgent")
        self.assertEqual(self.jeton((urgent + 1) * JOUR)[0], "a-renouveler")
        self.assertEqual(self.jeton((a_renouveler - 1) * JOUR)[0], "a-renouveler")
        self.assertEqual(self.jeton(a_renouveler * JOUR)[0], "valide")

    def test_jamais_de_levee(self):
        naive = datetime.datetime(2027, 1, 1)
        for expire_le, maintenant in (
                (None, MAINTENANT), (naive, MAINTENANT),
                (MAINTENANT, naive), ("2027-01-01", MAINTENANT),
                (12345, MAINTENANT), (MAINTENANT, None),
                (datetime.datetime.max.replace(
                    tzinfo=datetime.timezone.utc), MAINTENANT)):
            with self.subTest(expire_le=repr(expire_le), maintenant=repr(maintenant)):
                jeton, jours = serveur.echeance_certificat(expire_le, maintenant)
                self.assertIn(jeton, serveur.ECHEANCES_CERTIFICAT)
        # Date naïve ou illisible : « inconnue », sans nombre de jours.
        self.assertEqual(
            serveur.echeance_certificat(naive, MAINTENANT), ("inconnue", None))
        self.assertEqual(
            serveur.echeance_certificat(None, MAINTENANT), ("inconnue", None))

    def test_le_vocabulaire_est_ferme_et_ascii(self):
        self.assertEqual(
            serveur.ECHEANCES_CERTIFICAT,
            ("valide", "a-renouveler", "urgent", "expire", "inconnue"))
        for jeton in serveur.ECHEANCES_CERTIFICAT:
            self.assertTrue(jeton.isascii(), jeton)


class TestDetail(unittest.TestCase):

    FORME = (r"^echeance=(valide|a-renouveler|urgent|expire|inconnue) "
             r"jours=(-?[0-9]+|inconnu) adresse=(conforme|changee|indetermine)$")

    def detail(self, expire_le, adresses, portee):
        return serveur.detail_certificat(
            expire_le, adresses, MAINTENANT, est_portee=lambda a: portee)

    def combinaisons(self):
        """Toutes les échéances (par une date qui la produit) croisées avec
        les trois verdicts d'adresse (par des adresses et un `est_portee`)."""
        dates = [MAINTENANT + 400 * JOUR, MAINTENANT + 20 * JOUR,
                 MAINTENANT + 5 * JOUR, MAINTENANT - 2 * JOUR, None]
        adresses = [((UNE_ADRESSE, UNE_AUTRE), True),     # conforme
                    ((UNE_ADRESSE,), False),              # adresse changée
                    ((BOUCLE,), False),                   # indéterminé
                    ((), False)]                          # indéterminé
        return [(d, a, p) for d in dates for a, p in adresses]

    def test_forme_exacte_pour_toutes_les_combinaisons(self):
        vus = set()
        for expire_le, adresses, portee in self.combinaisons():
            detail = self.detail(expire_le, adresses, portee)
            with self.subTest(detail=detail):
                self.assertRegex(detail, self.FORME)
                vus.add(detail.split(" ")[0] + " " + detail.split(" ")[2])
        # Chaque échéance et chaque jeton d'adresse a bien été produit.
        self.assertEqual(
            {v.split(" ")[0].split("=")[1] for v in vus},
            set(serveur.ECHEANCES_CERTIFICAT))
        self.assertEqual(
            {v.split(" ")[1].split("=")[1] for v in vus},
            set(serveur.JETONS_ADRESSE.values()))

    def test_les_jetons_sont_derives_des_vocabulaires(self):
        for echeance in serveur.ECHEANCES_CERTIFICAT:
            self.assertRegex(
                "echeance={} jours=3 adresse=conforme".format(echeance), self.FORME)
        self.assertEqual(
            set(serveur.JETONS_ADRESSE), set(serveur.VERDICTS_ADRESSE))
        self.assertEqual(
            sorted(serveur.JETONS_ADRESSE.values()),
            ["changee", "conforme", "indetermine"])
        for jeton in serveur.JETONS_ADRESSE.values():
            self.assertTrue(jeton.isascii(), jeton)

    def test_valeurs_attendues(self):
        self.assertEqual(
            self.detail(MAINTENANT + 10 * JOUR, (UNE_ADRESSE,), True),
            "echeance=urgent jours=10 adresse=conforme")
        self.assertEqual(
            self.detail(MAINTENANT - 2 * JOUR, (UNE_ADRESSE,), False),
            "echeance=expire jours=-2 adresse=changee")
        self.assertEqual(
            self.detail(None, (BOUCLE,), False),
            "echeance=inconnue jours=inconnu adresse=indetermine")

    def test_aucune_adresse_ne_filtre(self):
        for expire_le, adresses, portee in self.combinaisons():
            detail = self.detail(expire_le, adresses, portee)
            with self.subTest(detail=detail):
                self.assertIsNone(chercher_adresse(
                    "2026-12-04T12:00:00 CERTIFICAT " + detail))
                self.assertNotIn(".", detail)
                self.assertNotIn(":", detail)
                for adresse in adresses:
                    self.assertNotIn(str(adresse), detail)

    def test_est_portee_est_bien_celui_qui_decide(self):
        self.assertTrue(self.detail(
            MAINTENANT, (UNE_ADRESSE,), True).endswith("adresse=conforme"))
        self.assertTrue(self.detail(
            MAINTENANT, (UNE_ADRESSE,), False).endswith("adresse=changee"))

    def test_l_adresse_de_boucle_ne_compte_pas(self):
        # Même si le PC « porte » la boucle, elle ne dit rien d'un changement de
        # box : indéterminé, comme verdict_adresse.
        self.assertTrue(self.detail(
            MAINTENANT, (BOUCLE,), True).endswith("adresse=indetermine"))


class FausseHorloge:
    """Horloge monotone injectée : le test avance l'heure, jamais ne dort."""

    def __init__(self, debut=1000.0):
        self.valeur = debut

    def __call__(self):
        return self.valeur

    def avancer(self, secondes):
        self.valeur += secondes


class TestRepetition(unittest.TestCase):
    """D6 : toujours au démarrage ; puis seulement si l'état change, ou, hors
    état nominal, toutes les 24 h."""

    SIX_HEURES = 6 * 3600
    VINGT_QUATRE_HEURES = 24 * 3600

    def setUp(self):
        self.ecrites = []
        self.mono = FausseHorloge()
        self.verdict = "conforme"
        for patch in (
                unittest.mock.patch.object(
                    serveur, "journaliser_technique",
                    lambda evenement, detail="": self.ecrites.append(
                        (evenement, detail))),
                unittest.mock.patch.object(
                    serveur, "verdict_adresse",
                    lambda adresses, est_portee=None: self.verdict),
                unittest.mock.patch.dict(
                    serveur._VEILLE_CERTIFICAT, {"etat": None, "mono": None}),
                unittest.mock.patch.object(serveur, "CERTIFICAT_CHARGE", None)):
            patch.start()
            self.addCleanup(patch.stop)

    def charger(self, jours_restants, adresses=(UNE_ADRESSE,)):
        serveur.CERTIFICAT_CHARGE = {
            "expire_le": MAINTENANT + jours_restants * JOUR,
            "adresses": adresses, "empreinte": "0123456789abcdef"}

    def passer(self, jours_ecoules=0):
        serveur.veiller_certificat(
            maintenant=MAINTENANT + jours_ecoules * JOUR, mono=self.mono)

    def test_etat_nominal_quatre_passages_aucune_ligne_apres_le_demarrage(self):
        self.charger(400)
        self.passer()                       # le démarrage : toujours écrite
        self.assertEqual(len(self.ecrites), 1)
        for _ in range(4):
            self.mono.avancer(self.SIX_HEURES)
            self.passer()
        self.assertEqual(len(self.ecrites), 1)
        evenement, detail = self.ecrites[0]
        self.assertEqual(evenement, "CERTIFICAT")
        self.assertEqual(detail, "echeance=valide jours=400 adresse=conforme")

    def test_etat_nominal_reste_muet_meme_apres_des_jours(self):
        self.charger(400)
        self.passer()
        for _ in range(20):
            self.mono.avancer(self.VINGT_QUATRE_HEURES)
            self.passer()
        self.assertEqual(len(self.ecrites), 1)

    def test_passage_de_conforme_a_changee_ecrit_au_passage_suivant(self):
        self.charger(400)
        self.passer()
        self.mono.avancer(self.SIX_HEURES)
        self.passer()
        self.assertEqual(len(self.ecrites), 1)
        self.verdict = "adresse changée"
        self.mono.avancer(self.SIX_HEURES)
        self.passer()
        self.assertEqual(len(self.ecrites), 2)
        self.assertTrue(self.ecrites[1][1].endswith("adresse=changee"))
        # Le retour à l'état nominal s'écrit aussi : le support voit la guérison.
        self.verdict = "conforme"
        self.mono.avancer(self.SIX_HEURES)
        self.passer()
        self.assertEqual(len(self.ecrites), 3)
        self.assertTrue(self.ecrites[2][1].endswith("adresse=conforme"))

    def test_changement_d_echeance_ecrit(self):
        self.charger(31)
        self.passer()
        self.mono.avancer(self.SIX_HEURES)
        self.charger(29)                    # la même cible un peu plus tard
        self.passer()
        self.assertEqual(len(self.ecrites), 2)
        self.assertIn("echeance=a-renouveler", self.ecrites[1][1])

    def test_non_nominal_inchange_rien_avant_24_heures_puis_une_ligne(self):
        self.charger(5)                     # urgent
        self.passer()
        self.assertEqual(len(self.ecrites), 1)
        for _ in range(3):                  # 6 h, 12 h, 18 h
            self.mono.avancer(self.SIX_HEURES)
            self.passer()
        self.assertEqual(len(self.ecrites), 1)
        self.mono.avancer(self.SIX_HEURES - 1)     # 24 h moins une seconde
        self.passer()
        self.assertEqual(len(self.ecrites), 1)
        self.mono.avancer(1)                       # 24 h exactement
        self.passer()
        self.assertEqual(len(self.ecrites), 2)
        # Le délai repart de la dernière écriture, pas du démarrage.
        self.mono.avancer(self.SIX_HEURES)
        self.passer()
        self.assertEqual(len(self.ecrites), 2)
        self.mono.avancer(self.VINGT_QUATRE_HEURES - self.SIX_HEURES)
        self.passer()
        self.assertEqual(len(self.ecrites), 3)

    def test_le_nombre_de_jours_n_entre_pas_dans_la_comparaison(self):
        # Sans quoi chaque cabinet écrirait une ligne par jour.
        self.charger(20)                    # a-renouveler
        self.passer(0)
        # Trois passages seulement : le quatrième tomberait à 24 h, où le rappel
        # d'un état non nominal est dû (testé plus haut).
        for jour in range(1, 4):
            self.mono.avancer(self.SIX_HEURES)
            self.passer(jour)
        self.assertEqual(len(self.ecrites), 1)

    def test_adresse_changee_est_non_nominale_meme_avec_une_echeance_valide(self):
        self.verdict = "adresse changée"
        self.charger(400)
        self.passer()
        self.mono.avancer(self.VINGT_QUATRE_HEURES)
        self.passer()
        self.assertEqual(len(self.ecrites), 2)

    def test_adresse_indeterminee_est_non_nominale(self):
        self.verdict = "indéterminé"
        self.charger(400)
        self.passer()
        self.mono.avancer(self.VINGT_QUATRE_HEURES)
        self.passer()
        self.assertEqual(len(self.ecrites), 2)

    def test_certificat_charge_absent_ne_ecrit_rien_et_ne_leve_pas(self):
        serveur.CERTIFICAT_CHARGE = None
        for _ in range(3):
            self.mono.avancer(self.VINGT_QUATRE_HEURES)
            self.passer()
        self.assertEqual(self.ecrites, [])
        # Un dictionnaire vide (rien n'a pu être lu) ne lève pas non plus.
        serveur.CERTIFICAT_CHARGE = {}
        self.passer()
        self.assertEqual(len(self.ecrites), 1)
        self.assertIn("echeance=inconnue jours=inconnu", self.ecrites[0][1])

    def test_aucune_adresse_dans_la_ligne_ecrite(self):
        self.verdict = "adresse changée"
        self.charger(5, adresses=(UNE_ADRESSE, UNE_AUTRE))
        self.passer()
        for evenement, detail in self.ecrites:
            self.assertIsNone(chercher_adresse(
                "2026-12-04T12:00:00 {} {}".format(evenement, detail)))
            self.assertNotIn("192.0.2", detail)
            self.assertNotIn("2001", detail)

    def test_des_appels_simultanes_ne_doublent_pas_la_premiere_ligne(self):
        # Déterministe, sans compter sur la chance de l'ordonnanceur : l'horloge
        # monotone injectée est lue À L'INTÉRIEUR de la section critique, entre
        # la lecture du dernier état et son écriture, et chaque fil y attend
        # l'autre au plus un instant. Sous le verrou, le second fil ne peut pas
        # y entrer : la barrière lâche au délai, le premier écrit, le second voit
        # l'état posé. Sans verrou, les deux fils s'y retrouvent, ont lu tous
        # deux « rien d'écrit » et écrivent chacun.
        self.charger(400)
        barriere = threading.Barrier(2, timeout=0.5)

        def mono_en_rendez_vous():
            try:
                barriere.wait()
            except threading.BrokenBarrierError:
                pass
            return self.mono()

        erreurs = []

        def appel():
            try:
                serveur.veiller_certificat(
                    maintenant=MAINTENANT, mono=mono_en_rendez_vous)
            except Exception as erreur:                # pragma: no cover
                erreurs.append(erreur)

        fils = [threading.Thread(target=appel) for _ in range(2)]
        for fil in fils:
            fil.start()
        for fil in fils:
            fil.join(10)
        self.assertEqual(erreurs, [])
        self.assertEqual(len(self.ecrites), 1)

    def test_la_ligne_ne_se_fait_pas_sous_le_verrou_des_journaux(self):
        # journaliser_technique prend _verrou_journal, qui n'est pas réentrant :
        # la veille ne doit jamais l'appeler en le tenant. Un appel qui tiendrait
        # le verrou verrait ici acquire(False) échouer.
        etat_du_verrou = []

        def espion(evenement, detail=""):
            libre = serveur._verrou_journal.acquire(False)
            if libre:
                serveur._verrou_journal.release()
            etat_du_verrou.append(libre)

        self.charger(400)
        with unittest.mock.patch.object(serveur, "journaliser_technique", espion):
            self.passer()
        self.assertEqual(etat_du_verrou, [True])


class TestEcritureReelle(unittest.TestCase):
    """Le vrai `journaliser_technique`, dans un journal jetable."""

    def test_la_ligne_est_dans_technique_log(self):
        dossier = tempfile.mkdtemp(prefix="bilan-test-veille-")
        self.addCleanup(shutil.rmtree, dossier, ignore_errors=True)
        technique = os.path.join(dossier, "technique.log")
        charge = {"expire_le": MAINTENANT + 5 * JOUR, "adresses": (BOUCLE,)}
        with unittest.mock.patch.object(serveur, "TECHNIQUE", technique), \
                unittest.mock.patch.object(serveur, "JOURNAL_TECHNIQUE_ACTIF", True), \
                unittest.mock.patch.object(serveur, "CERTIFICAT_CHARGE", charge), \
                unittest.mock.patch.dict(
                    serveur._VEILLE_CERTIFICAT, {"etat": None, "mono": None}):
            serveur.veiller_certificat(maintenant=MAINTENANT, mono=FausseHorloge())
        lignes = lignes_technique(dossier, "CERTIFICAT")
        self.assertEqual(len(lignes), 1)
        self.assertTrue(lignes[0].endswith(
            " CERTIFICAT echeance=urgent jours=5 adresse=indetermine"), lignes[0])
        self.assertIsNone(chercher_adresse(lignes[0]))


class ArretSimule:
    """Un événement d'arrêt qui laisse passer `tours` tours puis s'arrête."""

    def __init__(self, tours):
        self.tours = tours
        self.attentes = []

    def wait(self, delai=None):
        self.attentes.append(delai)
        return len(self.attentes) > self.tours


class TestFil(unittest.TestCase):
    """Deux `try` indépendants dans `boucle_purge_periodique` : une veille qui
    échoue n'empêche pas la purge, et l'inverse non plus."""

    def jouer(self, tours, entretien, veille):
        with unittest.mock.patch.object(
                serveur, "entretenir_journaux", entretien), \
                unittest.mock.patch.object(
                    serveur, "veiller_certificat", veille):
            serveur.boucle_purge_periodique(ArretSimule(tours), attente=1)

    def test_une_veille_qui_leve_n_empeche_pas_la_purge(self):
        entretien = unittest.mock.Mock()
        veille = unittest.mock.Mock(side_effect=RuntimeError("veille"))
        self.jouer(3, entretien, veille)
        self.assertEqual(entretien.call_count, 3)
        self.assertEqual(veille.call_count, 3)

    def test_une_purge_qui_leve_n_empeche_pas_la_veille(self):
        entretien = unittest.mock.Mock(side_effect=OSError("disque"))
        veille = unittest.mock.Mock()
        self.jouer(3, entretien, veille)
        self.assertEqual(entretien.call_count, 3)
        self.assertEqual(veille.call_count, 3)

    def test_la_veille_suit_l_entretien_au_meme_passage(self):
        ordre = []
        self.jouer(2, lambda *a: ordre.append("entretien"),
                   lambda *a, **k: ordre.append("veille"))
        self.assertEqual(
            ordre, ["entretien", "veille", "entretien", "veille"])

    def test_les_deux_levent_et_la_boucle_continue(self):
        entretien = unittest.mock.Mock(side_effect=OSError("disque"))
        veille = unittest.mock.Mock(side_effect=ValueError("veille"))
        self.jouer(4, entretien, veille)
        self.assertEqual(entretien.call_count, 4)
        self.assertEqual(veille.call_count, 4)

    def test_une_horloge_defaillante_n_empeche_pas_la_veille(self):
        veille = unittest.mock.Mock()

        def horloge():
            raise RuntimeError("horloge")
        with unittest.mock.patch.object(
                serveur, "entretenir_journaux"), \
                unittest.mock.patch.object(serveur, "veiller_certificat", veille):
            serveur.boucle_purge_periodique(
                ArretSimule(2), attente=1, horloge=horloge)
        self.assertEqual(veille.call_count, 2)

    def test_la_boucle_appelle_la_veille_par_son_nom_de_module(self):
        # Le remplacement par une doublure ci-dessus ne prouve rien si la
        # boucle appelait une copie liée plus tôt : elle doit relire le nom.
        arbre = ast.parse(inspect_source(serveur.boucle_purge_periodique))
        appels = {noeud.func.id for noeud in ast.walk(arbre)
                  if isinstance(noeud, ast.Call)
                  and isinstance(noeud.func, ast.Name)}
        self.assertIn("veiller_certificat", appels)
        self.assertIn("entretenir_journaux", appels)


def inspect_source(fonction):
    return textwrap.dedent(inspect.getsource(fonction))


def garde_de_module(nom):
    """Le `if` de module qui garde la table `nom` : trouvé dans l'arbre
    syntaxique, jamais transcrit. Rend le nœud, ou None."""
    chemin = os.path.join(PROJET, "serveur", "serveur.py")
    with open(chemin, encoding="utf-8") as f:
        arbre = ast.parse(f.read())
    for noeud in arbre.body:
        if not isinstance(noeud, ast.If):
            continue
        noms = {n.id for n in ast.walk(noeud.test) if isinstance(n, ast.Name)}
        leve = any(
            isinstance(instruction, ast.Raise)
            and isinstance(instruction.exc, ast.Call)
            and getattr(instruction.exc.func, "id", None) == "AssertionError"
            for instruction in noeud.body)
        if nom in noms and leve:
            return noeud
    return None


class TestGardes(unittest.TestCase):
    """Les deux tables de module couvrent exactement leur vocabulaire, et
    quelque chose le vérifie à l'import : une levée explicite, jamais `assert`
    (qui s'évaporerait sous -O)."""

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

    def test_la_table_d_adresse_est_gardee(self):
        # Témoin : sur les vraies tables, la garde ne lève pas.
        self.jouer_la_garde("JETONS_ADRESSE")
        with self.assertRaises(AssertionError):
            self.jouer_la_garde(
                "JETONS_ADRESSE",
                JETONS_ADRESSE=dict(serveur.JETONS_ADRESSE, **{"nouveau": "x"}))
        retiree = dict(serveur.JETONS_ADRESSE)
        retiree.pop(sorted(retiree)[0])
        with self.assertRaises(AssertionError):
            self.jouer_la_garde("JETONS_ADRESSE", JETONS_ADRESSE=retiree)

    def test_les_explications_d_echeance_sont_gardees(self):
        self.jouer_la_garde("EXPLICATIONS_ECHEANCE")
        with self.assertRaises(AssertionError):
            self.jouer_la_garde(
                "EXPLICATIONS_ECHEANCE",
                EXPLICATIONS_ECHEANCE=dict(
                    serveur.EXPLICATIONS_ECHEANCE, **{"nouveau": "x"}))
        retiree = dict(serveur.EXPLICATIONS_ECHEANCE)
        retiree.pop("expire")
        with self.assertRaises(AssertionError):
            self.jouer_la_garde(
                "EXPLICATIONS_ECHEANCE", EXPLICATIONS_ECHEANCE=retiree)

    def test_aucun_assert_nu_dans_les_gardes(self):
        for nom in ("JETONS_ADRESSE", "EXPLICATIONS_ECHEANCE"):
            garde = garde_de_module(nom)
            self.assertIsNotNone(garde)
            self.assertFalse(
                any(isinstance(n, ast.Assert) for n in ast.walk(garde)), nom)

    def test_les_tables_couvrent_leur_vocabulaire(self):
        self.assertEqual(
            set(serveur.JETONS_ADRESSE), set(serveur.VERDICTS_ADRESSE))
        self.assertEqual(
            set(serveur.EXPLICATIONS_ECHEANCE), set(serveur.ECHEANCES_CERTIFICAT))

    def test_les_explications_renvoient_au_mode_d_emploi_sans_adresse(self):
        for jeton, phrase in serveur.EXPLICATIONS_ECHEANCE.items():
            with self.subTest(jeton=jeton):
                self.assertTrue(phrase.strip())
                self.assertIsNone(chercher_adresse(phrase))
        for jeton in ("a-renouveler", "urgent", "expire"):
            self.assertIn("mode d'emploi", serveur.EXPLICATIONS_ECHEANCE[jeton])

    def test_aucun_assert_nu_ajoute_par_la_tache(self):
        # Garde large : aucune instruction `assert` dans le source du serveur.
        chemin = os.path.join(PROJET, "serveur", "serveur.py")
        with open(chemin, encoding="utf-8") as f:
            arbre = ast.parse(f.read())
        nus = [n.lineno for n in ast.walk(arbre) if isinstance(n, ast.Assert)]
        self.assertEqual(nus, [], "assert nus (ligne) : {}".format(nus))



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

    def demarrer(self, jours_restants=None):
        """Un vrai serveur dont le certificat expire dans `jours_restants`
        jours (le certificat du bac si None). Rend (dossier, port)."""
        dossier, port, processus = demarrer_sandbox_court(
            attendre_demarrage_technique=True,
            avant_demarrage=None if jours_restants is None
            else lambda d: poser_certificat(d, jours_restants))
        self.dossier, self.port, self.processus = dossier, port, processus
        self.addCleanup(shutil.rmtree, dossier, ignore_errors=True)
        self.addCleanup(self.arreter)
        return dossier, port

    def arreter(self):
        if self.processus.poll() is None:
            self.processus.terminate()
        # communicate vide le tube et attend la fin ; appelé une seule fois.
        if not hasattr(self, "sortie"):
            self.sortie, _ = self.processus.communicate(timeout=10)

    @unittest.skipIf(cryptography_absente(),
                     "cryptography requis pour fabriquer les certificats")
    def test_expire_demarre(self):
        # D3 : un certificat expiré, présent et apparié, ne fait pas refuser
        # le démarrage. Un serveur arrêté ne laisse même plus charger le
        # formulaire ; le navigateur, lui, offre un avertissement franchissable.
        dossier, port = self.demarrer(jours_restants=-2)
        self.assertIsNone(self.processus.poll())
        statut, corps = sante_sans_verification(port)
        self.assertEqual(statut, 200)
        self.assertEqual(json.loads(corps), {"etat": "ok"})
        # La veille s'écrit avant serve_forever() : la réponse de /sante l'a
        # déjà vue passer, mais l'attente reste bornée plutôt que supposée.
        attendre_lignes_technique(dossier, "CERTIFICAT", 1)
        lignes = lignes_technique(dossier, "CERTIFICAT")
        self.assertEqual(len(lignes), 1, lignes)
        self.assertIn("echeance=expire", lignes[0])
        self.arreter()
        self.assertIn("AVERTISSEMENT", self.sortie)
        self.assertIn("AVERTISSEMENT : certificat", self.sortie)

    @unittest.skipIf(cryptography_absente(),
                     "cryptography requis pour fabriquer les certificats")
    def test_urgent_signale(self):
        dossier, port = self.demarrer(jours_restants=10)
        attendre_lignes_technique(dossier, "CERTIFICAT", 1)
        lignes = lignes_technique(dossier, "CERTIFICAT")
        self.assertEqual(len(lignes), 1, lignes)
        self.assertIn("echeance=urgent", lignes[0])
        self.assertEqual(sante_sans_verification(port)[0], 200)
        self.arreter()
        self.assertIn("AVERTISSEMENT : certificat", self.sortie)

    @unittest.skipIf(cryptography_absente(),
                     "cryptography requis pour fabriquer les certificats")
    def test_a_renouveler_ligne_sans_avertissement_console(self):
        # À J+20 la ligne existe pour le support, mais la console ne crie pas :
        # l'avertissement est réservé à « urgent » et « expire » (§6, étape 5).
        dossier, _ = self.demarrer(jours_restants=20)
        attendre_lignes_technique(dossier, "CERTIFICAT", 1)
        self.assertIn("echeance=a-renouveler",
                      lignes_technique(dossier, "CERTIFICAT")[0])
        self.arreter()
        self.assertNotIn("AVERTISSEMENT : certificat", self.sortie)

    @unittest.skipIf(cryptography_absente(),
                     "cryptography requis pour fabriquer les certificats")
    def test_valide_ecrit_une_ligne_et_ne_signale_pas(self):
        dossier, port = self.demarrer()          # le certificat du bac : 825 jours
        attendre_lignes_technique(dossier, "CERTIFICAT", 1)
        lignes = lignes_technique(dossier, "CERTIFICAT")
        self.assertEqual(len(lignes), 1, lignes)
        self.assertIn("echeance=valide", lignes[0])
        self.assertIsNone(chercher_adresse(lignes[0]))
        self.arreter()
        self.assertNotIn("AVERTISSEMENT : certificat", self.sortie)

    @unittest.skipIf(cryptography_absente(),
                     "cryptography requis pour fabriquer les certificats")
    def test_etat_porte_l_echeance_du_certificat_charge(self):
        dossier, port = self.demarrer(jours_restants=-2)
        statut, corps = etat_sans_verification(port)
        self.assertEqual(statut, 200)
        etat = json.loads(corps)
        self.assertEqual(list(etat), list(serveur.CLES_ETAT))
        self.assertEqual(etat["certificat_echeance"], "expire")
        # La ligne du journal est aussi dans les 30 dernières lignes de /etat.
        self.assertTrue(any(
            " CERTIFICAT echeance=expire" in ligne
            for ligne in etat["journal_technique"]))
        statut, page = etat_sans_verification(port, json_demande=False)
        self.assertEqual(statut, 200)
        self.assertIn("Échéance du certificat", page)
        self.assertIsNone(chercher_adresse(page, ipv6=False))


if __name__ == "__main__":
    unittest.main()
