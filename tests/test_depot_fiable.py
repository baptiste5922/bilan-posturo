"""Le PC répond toujours, et n'écrit qu'une fois un même bilan (C6-T11, e2).

  Un bilan renvoyé   — reconnu à ses octets, jamais écrit deux fois ; dans le
                       doute, un fichier de plus (V1 à V4, V7) ;
  Deux à la fois     — sous le verrou d'écriture, aucun n'écrase l'autre
                       (V5, V6, et la garde AST du verrou) ;
  Corps d'un refus   — lu puis jeté après la réponse, borné en octets et en
                       durée totale, hors du compte des dépôts (V8 à V10) ;
  Transfert rompu    — 408, que la page ancienne garde en file (V11) ;
  Verrou occupé      — attendu un temps borné, puis 500 (V12, V13).

    python3 -m unittest tests.test_depot_fiable
    python3 -O -m unittest tests.test_depot_fiable

Bibliothèque standard seule. Pas d'`assert` nu : il s'évaporerait sous -O.
Le serveur tourne dans le processus du test, sur les certificats d'un bac
jetable, journaux et dossier des bilans compris : rien n'est écrit à la racine
du dépôt. Seul le redémarrage (V1) lance un vrai processus.
"""

import ast
import base64
import http.client
import json
import os
import re
import select
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time
import unittest
import unittest.mock

DOSSIER_TESTS = os.path.dirname(os.path.abspath(__file__))
PROJET = os.path.dirname(DOSSIER_TESTS)
sys.path.insert(0, os.path.join(PROJET, "serveur"))
sys.path.insert(0, DOSSIER_TESTS)

import serveur
from test_integration import (
    MOT_DE_PASSE, SOUS_OPENSSL, UTILISATEUR, chercher_adresse,
    cryptography_absente, demarrer_sandbox_court, lignes_technique,
    preparer_sandbox)

# Peu d'itérations : ces tests ne jugent pas le coût du hachage.
HACHAGE_RAPIDE = serveur.hacher(MOT_DE_PASSE, iterations=1000)

# La dernière page sans file relue ni causes : celle qu'un onglet resté ouvert
# garde pendant que le serveur, lui, est neuf.
PAGE_ANCIENNE = "d730470"

IDENTIFIANTS = "Basic " + base64.b64encode(
    "{}:{}".format(UTILISATEUR, MOT_DE_PASSE).encode("utf-8")).decode("ascii")

NOM = "Bilan_2030-01-15_Essai-Fiable.pdf"


def pdf(suffixe=b"", taille=2000):
    """Un PDF d'essai d'au moins `taille` octets, distinct par son suffixe."""
    debut = b"%PDF-1.4 " + suffixe + b" "
    return debut + b"a" * max(0, taille - len(debut))


def en_tetes(taille, nom=NOM, identifiants=IDENTIFIANTS, chemin="/depot"):
    """L'en-tête brut d'un dépôt de `taille` octets."""
    lignes = ["POST {} HTTP/1.1".format(chemin), "Host: 127.0.0.1",
              "Content-Type: application/pdf",
              "Content-Length: {}".format(taille),
              "X-Fichier: " + base64.b64encode(nom.encode("utf-8")).decode("ascii")]
    if identifiants:
        lignes.append("Authorization: " + identifiants)
    return ("\r\n".join(lignes) + "\r\n\r\n").encode("ascii")


def lire_reponse(lecture):
    """(statut, corps) d'une réponse, lue jusqu'à sa longueur annoncée et pas
    au-delà : la fin de la connexion se juge ensuite."""
    recu = b""
    while b"\r\n\r\n" not in recu:
        bloc = lecture(65536)
        if not bloc:
            raise AssertionError("réponse coupée : " + repr(recu))
        recu += bloc
    tete, _, corps = recu.partition(b"\r\n\r\n")
    statut = int(tete.split(b" ", 2)[1])
    annonce = re.search(rb"(?i)^content-length: *([0-9]+)", tete, re.MULTILINE)
    while len(corps) < int(annonce.group(1)):
        bloc = lecture(65536)
        if not bloc:
            raise AssertionError("corps de réponse coupé : " + repr(recu))
        corps += bloc
    return statut, corps


class ClientMemoire:
    """Un client TLS dont on tient les octets chiffrés : il peut envoyer un
    enregistrement au compte-gouttes, ce qu'une socket TLS ne permet pas."""

    def __init__(self, contexte, port):
        self.brute = socket.create_connection(("127.0.0.1", port), 10)
        self.entrant = ssl.MemoryBIO()
        self.sortant = ssl.MemoryBIO()
        self.tls = contexte.wrap_bio(self.entrant, self.sortant,
                                     server_hostname="127.0.0.1")
        self._jouer(self.tls.do_handshake)

    def _jouer(self, action):
        while True:
            try:
                return action()
            except ssl.SSLWantReadError:
                self.brute.sendall(self.sortant.read())
                bloc = self.brute.recv(65536)
                if not bloc:
                    raise AssertionError("connexion close pendant la lecture")
                self.entrant.write(bloc)

    def envoyer(self, octets):
        self.tls.write(octets)
        self.brute.sendall(self.sortant.read())

    def chiffrer(self, octets):
        """Les octets chiffrés d'un envoi, sans les émettre."""
        self.tls.write(octets)
        return self.sortant.read()

    def recevoir(self, taille):
        return self._jouer(lambda: self.tls.read(taille))

    def close(self):
        self.brute.close()


class ServeurJoint(serveur.ServeurBilan):
    # server_close() attend la fin de chaque fil : aucun ne doit écrire après
    # que les journaux jetables ont rendu leur place aux vrais.
    daemon_threads = False

    def handle_error(self, request, client_address):
        pass                    # un client parti : rien à dire sur la console


@SOUS_OPENSSL
@unittest.skipIf(cryptography_absente(),
                 "cryptography requis pour fabriquer les certificats")
class Banc(unittest.TestCase):
    """Un serveur dans le processus, sur un bac jetable."""

    @classmethod
    def setUpClass(cls):
        cls.dossier, _ = preparer_sandbox({"mot_de_passe": HACHAGE_RAPIDE})
        cls.contexte = ssl.create_default_context(
            cafile=os.path.join(cls.dossier, "autorite.crt"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dossier, ignore_errors=True)

    def setUp(self):
        self.bilans = os.path.join(self.dossier, "bilans-" + self.id().rsplit(".", 1)[1])
        os.makedirs(self.bilans)
        self.addCleanup(shutil.rmtree, self.bilans, ignore_errors=True)
        self.technique = self.bilans + ".technique.log"
        self.journal = self.bilans + ".journal.log"
        # Les retraits se jouent à l'envers : les clients se ferment, le serveur
        # attend ses fils, et seulement ensuite les journaux sont rendus.
        for nom, valeur in (("TECHNIQUE", self.technique), ("JOURNAL", self.journal),
                            ("ecrire_stderr", lambda ligne: None),
                            ("DEPOTS_EN_COURS", 0), ("DERNIERE_ACTIVITE", None),
                            ("DERNIER_DEPOT", None), ("ECHECS_AUTH", 0),
                            ("DERNIER_ECHEC_AUTH", None)):
            patch = unittest.mock.patch.object(serveur, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)

    def demarrer(self, delai_inactivite=None):
        attributs = {"config": {"utilisateur": UTILISATEUR,
                                "mot_de_passe": HACHAGE_RAPIDE},
                     "dossier_pdf": self.bilans}
        if delai_inactivite:
            attributs["timeout"] = delai_inactivite
        classe = type("Banc", (serveur.Gestionnaire,), attributs)
        httpd = ServeurJoint(("127.0.0.1", 0), classe)
        httpd.contexte_tls = serveur.fabriquer_contexte_tls(
            os.path.join(self.dossier, "certificat.pem"),
            os.path.join(self.dossier, "cle.pem"))
        fil = threading.Thread(target=httpd.serve_forever, args=(0.05,))
        fil.start()

        def arreter():
            httpd.shutdown()
            fil.join(10)
            httpd.server_close()

        self.addCleanup(arreter)
        self.port = httpd.server_address[1]

    def connexion(self):
        """Une connexion TLS nue : (socket TLS), fermée en fin de test."""
        prise = self.contexte.wrap_socket(
            socket.create_connection(("127.0.0.1", self.port), 10),
            server_hostname="127.0.0.1")
        self.addCleanup(prise.close)
        return prise

    def deposer(self, corps, nom=NOM):
        """(statut, réponse) d'un dépôt ordinaire."""
        prise = self.connexion()
        prise.sendall(en_tetes(len(corps), nom) + corps)
        statut, recu = lire_reponse(prise.recv)
        return statut, json.loads(recu)

    def fichiers(self):
        """Tout ce que le dossier contient, `.part` compris : nom -> octets."""
        contenu = {}
        for nom in os.listdir(self.bilans):
            chemin = os.path.join(self.bilans, nom)
            if os.path.isfile(chemin):
                with open(chemin, "rb") as f:
                    contenu[nom] = f.read()
        return contenu

    def poser(self, nom, octets):
        with open(os.path.join(self.bilans, nom), "wb") as f:
            f.write(octets)

    def lire(self, chemin):
        try:
            with open(chemin, encoding="utf-8") as f:
                return f.read()
        except OSError:
            return ""


def numero(rang):
    return NOM if rang == 1 else NOM.replace(".pdf", "-{}.pdf".format(rang))


class BilanRenvoye(Banc):

    def test_v1_meme_contenu_meme_nom_un_seul_fichier(self):
        self.demarrer()
        corps = pdf(b"v1")
        statut, premier = self.deposer(corps)
        self.assertEqual((statut, premier),
                         (200, {"ok": True, "fichier": NOM, "octets": len(corps)}))
        statut, second = self.deposer(corps)
        self.assertEqual((statut, second),
                         (200, {"ok": True, "fichier": NOM, "octets": len(corps),
                                "deja_recu": True}))
        self.assertEqual(self.fichiers(), {NOM: corps})

    def test_v2_meme_nom_meme_taille_un_octet_different(self):
        self.demarrer()
        corps = pdf(b"v2")
        autre = corps[:-1] + b"b"
        self.deposer(corps)
        statut, reponse = self.deposer(autre)
        self.assertEqual((statut, reponse["fichier"]), (200, numero(2)))
        self.assertNotIn("deja_recu", reponse)
        self.assertEqual(self.fichiers(), {NOM: corps, numero(2): autre})

    def test_v2_bis_contenu_plus_long_ou_plus_court(self):
        self.demarrer()
        corps = pdf(b"v2bis")
        self.deposer(corps)
        for rang, autre in ((2, corps + b"b"), (3, corps[:-1])):
            with self.subTest(rang=rang):
                self.assertEqual(self.deposer(autre)[1]["fichier"], numero(rang))
        self.assertEqual(len(self.fichiers()), 3)

    def test_v3_contenu_identique_a_un_numero_suivant(self):
        """Deux bilans d'un même patient n'ont pas la même taille : un premier
        nom d'une autre longueur ne doit pas arrêter la recherche."""
        self.demarrer()
        corps = pdf(b"v3")
        for libelle, premier in (("même taille", pdf(b"autre")),
                                 ("autre taille", pdf(b"autre", 3000))):
            with self.subTest(libelle):
                self.poser(NOM, premier)
                self.poser(numero(2), corps)
                statut, reponse = self.deposer(corps)
                self.assertEqual(
                    (statut, reponse["fichier"], reponse.get("deja_recu")),
                    (200, numero(2), True))
                self.assertEqual(len(self.fichiers()), 2)

    def test_v3_bis_la_recherche_s_arrete_au_premier_nom_libre(self):
        """Un « -3 » derrière un « -2 » absent n'est pas parcouru : le bilan va
        au premier nom libre, comme un bilan neuf."""
        self.demarrer()
        corps = pdf(b"v3bis")
        self.poser(NOM, pdf(b"autre"))
        self.poser(numero(3), corps)
        self.assertEqual(self.deposer(corps)[1]["fichier"], numero(2))

    def test_v4_lecture_du_candidat_refusee(self):
        self.demarrer()
        corps = pdf(b"v4")
        self.deposer(corps)
        ouvrir = open
        refus = []

        def ouvrir_ou_refuser(chemin, mode="r", *args, **kwargs):
            if chemin == os.path.join(self.bilans, NOM) and mode == "rb":
                refus.append(chemin)
                raise PermissionError(13, "Permission denied", chemin)
            return ouvrir(chemin, mode, *args, **kwargs)

        with unittest.mock.patch.object(serveur, "open", ouvrir_ou_refuser,
                                        create=True):
            statut, reponse = self.deposer(corps)
        self.assertEqual(len(refus), 1, "le candidat n'a pas été lu")
        self.assertEqual((statut, reponse["fichier"]), (200, numero(2)))
        self.assertEqual(self.fichiers(), {NOM: corps, numero(2): corps})

    def test_v4_candidat_qui_est_un_dossier(self):
        self.demarrer()
        corps = pdf(b"v4dossier")
        os.mkdir(os.path.join(self.bilans, NOM))
        statut, reponse = self.deposer(corps)
        self.assertEqual((statut, reponse["fichier"]), (200, numero(2)))
        self.assertEqual(self.fichiers(), {numero(2): corps})

    def test_v4_candidat_qui_est_un_lien(self):
        """Un lien peut mener hors du dossier, à un fichier que personne ne
        garde : il ne vaut pas « déjà reçu »."""
        self.demarrer()
        corps = pdf(b"v4lien")
        ailleurs = self.bilans + ".ailleurs"
        with open(ailleurs, "wb") as f:
            f.write(corps)
        self.addCleanup(os.unlink, ailleurs)
        try:
            os.symlink(ailleurs, os.path.join(self.bilans, NOM))
        except (OSError, NotImplementedError):
            self.skipTest("ce poste ne permet pas de créer un lien")
        self.assertEqual(self.deposer(corps)[1]["fichier"], numero(2))

    def test_v7_journaux(self):
        self.demarrer()
        corps = pdf(b"v7")
        self.deposer(corps)
        serveur.DERNIER_DEPOT = "2001-01-01T00:00:00"
        self.deposer(corps)
        details = [l.split(" ", 2)[2] for l in
                   lignes_technique_de(self.technique, "DEPOT")]
        self.assertEqual(details, ["ok {} octets".format(len(corps)),
                                   "deja-recu {} octets".format(len(corps))])
        technique = self.lire(self.technique)
        self.assertNotIn("Essai-Fiable", technique)
        self.assertNotIn(os.path.basename(self.bilans), technique)
        self.assertIsNone(chercher_adresse(technique))
        self.assertIn("DEPOT déjà reçu {} ({} octets)".format(NOM, len(corps)),
                      self.lire(self.journal))
        # Rien n'est arrivé de neuf : la page d'état garde l'heure du vrai dépôt.
        self.assertEqual(serveur.DERNIER_DEPOT, "2001-01-01T00:00:00")


def lignes_technique_de(chemin, evenement):
    """Comme lignes_technique, sur un journal désigné par son chemin."""
    with open(chemin, encoding="utf-8") as f:
        return [ligne for ligne in f.read().splitlines()
                if ligne.split(" ", 2)[1:2] == [evenement]]


class DeuxALaFois(Banc):

    def simultanement(self, corps_a, corps_b):
        """Deux dépôts dont le dernier octet part au même instant, et une
        écriture ralentie : sans verrou, les deux choisissent le même nom."""
        ecrire = serveur.ecrire_atomiquement

        def ecrire_lentement(destination, contenu):
            time.sleep(0.02)
            ecrire(destination, contenu)

        with unittest.mock.patch.object(serveur, "ecrire_atomiquement",
                                        ecrire_lentement):
            prises = [self.connexion(), self.connexion()]
            for prise, corps in zip(prises, (corps_a, corps_b)):
                prise.sendall(en_tetes(len(corps)) + corps[:-1])
            for prise, corps in zip(prises, (corps_a, corps_b)):
                prise.sendall(corps[-1:])
            reponses = [lire_reponse(prise.recv) for prise in prises]
        for prise in prises:
            prise.close()
        self.assertEqual([statut for statut, _ in reponses], [200, 200])
        return [json.loads(corps) for _, corps in reponses]

    def vider(self):
        for nom in os.listdir(self.bilans):
            os.unlink(os.path.join(self.bilans, nom))

    def test_v5_deux_bilans_differents_au_meme_nom(self):
        self.demarrer()
        for essai in range(50):
            a = pdf(b"a%d" % essai)
            b = pdf(b"b%d" % essai)
            reponses = self.simultanement(a, b)
            self.assertEqual(sorted(r["fichier"] for r in reponses),
                             sorted([NOM, numero(2)]), "essai {}".format(essai))
            self.assertEqual(self.fichiers(),
                             {reponses[0]["fichier"]: a, reponses[1]["fichier"]: b},
                             "essai {}".format(essai))
            self.vider()

    def test_v6_deux_envois_identiques(self):
        self.demarrer()
        for essai in range(10):
            corps = pdf(b"c%d" % essai)
            reponses = self.simultanement(corps, corps)
            self.assertEqual([r["fichier"] for r in reponses], [NOM, NOM])
            self.assertEqual(sorted(r.get("deja_recu", False) for r in reponses),
                             [False, True], "essai {}".format(essai))
            self.assertEqual(self.fichiers(), {NOM: corps})
            self.vider()


class VerrouOccupe(Banc):

    REFUS = (500, {"erreur": "Écriture impossible sur le PC"})

    def test_v12_le_verrou_n_est_pas_attendu_sans_fin(self):
        self.demarrer()
        corps = pdf(b"v12")
        with unittest.mock.patch.object(serveur, "DELAI_VERROU_DEPOT_SECONDES", 0.3):
            # Tenu comme par un autre dépôt, sur un dossier qui ne répond plus.
            with serveur._verrou_depot:
                debut = time.monotonic()
                reponse = self.deposer(corps)
                duree = time.monotonic() - debut
                # Qui n'a pas pris le verrou ne le rend pas.
                self.assertTrue(serveur._verrou_depot.locked())
        self.assertEqual(reponse, self.REFUS)
        self.assertGreater(duree, 0.25, "le verrou n'a pas été attendu")
        self.assertLess(duree, 5)
        self.assertEqual(self.fichiers(), {})
        self.assertEqual(
            [l.split(" ", 2)[2] for l in
             lignes_technique_de(self.technique, "ECHEC_ECRITURE")],
            ["motif=verrou-occupe"])
        technique = self.lire(self.technique)
        self.assertNotIn("Essai-Fiable", technique)
        self.assertNotIn(os.path.basename(self.bilans), technique)
        self.assertRegex(self.lire(self.journal),
                         "ECHEC ecriture .*{} : verrou de dépôt occupé".format(
                             re.escape(NOM)))
        self.assertEqual(self.deposer(corps)[0], 200)
        self.assertFalse(serveur._verrou_depot.locked())

    def test_v12_bis_le_delai_reste_sous_celui_de_la_tablette(self):
        """Au-delà, la tablette a renoncé avant de lire la réponse."""
        with open(os.path.join(PROJET, "formulaire", "script.js"),
                  encoding="utf-8") as f:
            annonce = re.search(r"^const DELAI_DEPOT = (\d+);", f.read(), re.M)
        self.assertIsNotNone(annonce, "DELAI_DEPOT introuvable dans script.js")
        self.assertLess(serveur.DELAI_VERROU_DEPOT_SECONDES * 1000,
                        int(annonce.group(1)))
        self.assertEqual(serveur.DELAI_VERROU_DEPOT_SECONDES, 10)

    def test_v13_un_echec_avant_le_choix_du_nom(self):
        """Une erreur de la recherche elle-même donne la même 500 journalisée,
        et le verrou est rendu."""
        self.demarrer()
        corps = pdf(b"v13")
        with unittest.mock.patch.object(
                serveur, "bilan_deja_recu",
                side_effect=OSError(5, "Input/output error")):
            self.assertEqual(self.deposer(corps), self.REFUS)
        self.assertEqual(
            [l.split(" ", 2)[2] for l in
             lignes_technique_de(self.technique, "ECHEC_ECRITURE")],
            ["errno=5 Input/output error"])
        self.assertIn("ECHEC ecriture {} :".format(os.path.join(self.bilans, NOM)),
                      self.lire(self.journal))
        self.assertFalse(serveur._verrou_depot.locked())
        self.assertEqual(self.deposer(corps)[0], 200)


# Ce qui peut se faire en tenant le verrou d'écriture, et rien d'autre : ni
# journal (un second verrou), ni sommeil, ni réponse (un client lent le
# garderait).
SOUS_LE_VERROU = {"bilan_deja_recu", "chemin_libre", "ecrire_atomiquement"}


def problemes_verrou_depot(source):
    """Manquements de la garde du verrou d'écriture (vide = vert)."""
    arbre = ast.parse(source)
    blocs = [n for n in ast.walk(arbre) if isinstance(n, ast.With) and any(
        isinstance(i.context_expr, ast.Name) and i.context_expr.id == "_verrou_depot"
        for i in n.items)]
    if len(blocs) != 1:
        return ["ancrage : _verrou_depot pris {} fois".format(len(blocs))]
    appels = set()
    for instruction in blocs[0].body:
        for n in ast.walk(instruction):
            if isinstance(n, ast.Call):
                appels.add(getattr(n.func, "id", None) or getattr(n.func, "attr", "?"))
    problemes = ["sous le verrou : " + nom for nom in sorted(appels - SOUS_LE_VERROU)]
    problemes += ["hors du verrou : " + nom for nom in sorted(SOUS_LE_VERROU - appels)]
    return problemes


class GardeDuVerrou(unittest.TestCase):

    def source(self):
        with open(serveur.__file__, encoding="utf-8") as f:
            return f.read()

    def test_recherche_nom_et_ecriture_sous_le_meme_verrou_et_rien_d_autre(self):
        self.assertEqual(problemes_verrou_depot(self.source()), [])

    def test_la_garde_mord(self):
        source = self.source()
        appel = "ecrire_atomiquement(destination, contenu)\n"
        ligne = next(l for l in source.splitlines(True)
                     if l.strip() + "\n" == appel and l.startswith(" " * 16))
        for ajout in ("time.sleep(1)", "journaliser_technique('DEPOT')",
                      "self.repondre_json(200, {})"):
            with self.subTest(ajout=ajout):
                marge = ligne[:len(ligne) - len(ligne.lstrip())]
                muté = source.replace(ligne, ligne + marge + ajout + "\n")
                self.assertNotEqual(problemes_verrou_depot(muté), [])
        sans = source.replace("with _verrou_depot:", "if True:")
        self.assertNotEqual(problemes_verrou_depot(sans), [])


class CorpsDUnRefus(Banc):

    PREMIER_BLOC = 64 * 1024

    def refuse(self, taille_annoncee, attendu, **entete):
        """Envoie l'en-tête et un premier bloc, lit le refus : la suite du corps
        reste à envoyer."""
        prise = self.connexion()
        prise.sendall(en_tetes(taille_annoncee, **entete)
                      + b"%PDF" + b"a" * (self.PREMIER_BLOC - 4))
        statut, _ = lire_reponse(prise.recv)
        self.assertEqual(statut, attendu)
        return prise

    def finir(self, prise, octets):
        """Envoie le reste en deux fois, puis attend une fin de connexion
        propre. Si le serveur avait fermé sans lire, le second envoi
        rencontrerait la réinitialisation."""
        moitie = octets // 2
        prise.sendall(b"a" * moitie)
        time.sleep(0.3)
        prise.sendall(b"a" * (octets - moitie))
        self.assertEqual(prise.recv(1), b"")

    def test_v8_401_404_413_le_corps_part_en_entier(self):
        self.demarrer()
        cas = (("401 sans identifiants", 401, 1500000, {"identifiants": None}),
               ("404 autre chemin", 404, 1500000, {"chemin": "/ailleurs"}),
               ("413 trop gros", 413, 31 * 1024 * 1024, {}))
        for libelle, attendu, taille, entete in cas:
            with self.subTest(libelle):
                prise = self.refuse(taille, attendu, **entete)
                self.finir(prise, taille - self.PREMIER_BLOC)
        self.assertEqual(self.fichiers(), {})

    def test_v8_bis_un_client_ordinaire_lit_son_refus(self):
        """Le client de la bibliothèque envoie tout avant de lire : sans la
        lecture jetée, l'envoi casse."""
        self.demarrer()
        for attendu, chemin, entetes, taille in (
                (401, "/depot", {}, 1500000),
                (404, "/ailleurs", {"Authorization": IDENTIFIANTS}, 1500000),
                (413, "/depot", {"Authorization": IDENTIFIANTS}, 31 * 1024 * 1024)):
            with self.subTest(attendu):
                client = http.client.HTTPSConnection(
                    "127.0.0.1", self.port, context=self.contexte, timeout=30)
                self.addCleanup(client.close)
                client.request("POST", chemin, body=b"a" * taille, headers=entetes)
                self.assertEqual(client.getresponse().status, attendu)

    def test_v9_la_lecture_jetee_ne_compte_pas_comme_un_depot(self):
        self.demarrer()
        taille = 1500000
        prise = self.refuse(taille, 401, identifiants=None)
        # La réponse part de traiter_post, le compte est rendu juste après.
        limite = time.monotonic() + 5
        while serveur.lire_compteurs()[0] and time.monotonic() < limite:
            time.sleep(0.01)
        en_cours, activite = serveur.lire_compteurs()
        self.assertEqual(en_cours, 0)
        demande = {"jeton": "0" * 32, "calme_secondes": 0, "demarrage": False}
        self.assertEqual(serveur.decider_arret(demande, en_cours, activite, 10,
                                               time.monotonic()),
                         ("accepte", "aucun"))
        # Et le corps se jetait bien pendant ce temps.
        self.finir(prise, taille - self.PREMIER_BLOC)

    def fermee_apres(self, brute, envoyer, limite):
        """Envoie au compte-gouttes, un envoi toutes les 0,2 s ; rend le temps
        au bout duquel le serveur ferme, ou None."""
        debut = time.monotonic()
        while time.monotonic() - debut < limite:
            lisible, _, _ = select.select([brute], [], [], 0.2)
            if lisible:
                return time.monotonic() - debut
            try:
                envoyer()
            except OSError:
                return time.monotonic() - debut
        return None

    def test_v10_le_delai_est_total(self):
        """Chaque envoi arrive bien avant le délai : seul un délai total coupe."""
        with unittest.mock.patch.object(serveur, "DELAI_CORPS_JETE_SECONDES", 1.5):
            self.demarrer()
            prise = self.refuse(10 ** 7, 401, identifiants=None)
            duree = self.fermee_apres(prise, lambda: prise.sendall(b"a"), 8)
        self.assertIsNotNone(duree, "le client lent tient toujours la connexion")
        self.assertGreater(duree, 0.8, "rien n'a été lu")
        self.assertLess(duree, 5)

    def test_v10_le_delai_vaut_aussi_au_milieu_d_un_enregistrement_tls(self):
        """Un enregistrement TLS qui arrive octet par octet ne rallonge pas la
        lecture qui l'attend."""
        with unittest.mock.patch.object(serveur, "DELAI_CORPS_JETE_SECONDES", 1.5):
            self.demarrer()
            client = ClientMemoire(self.contexte, self.port)
            self.addCleanup(client.close)
            client.envoyer(en_tetes(10 ** 7, identifiants=None))
            self.assertEqual(lire_reponse(client.recevoir)[0], 401)
            chiffre = client.chiffrer(b"a" * 4096)
            rang = [0]

            def goutte():
                client.brute.sendall(chiffre[rang[0]:rang[0] + 1])
                rang[0] += 1

            duree = self.fermee_apres(client.brute, goutte, 8)
        self.assertIsNotNone(duree, "le client lent tient toujours la connexion")
        self.assertGreater(duree, 0.8, "rien n'a été lu")
        self.assertLess(duree, 5)

    def test_v10_le_plafond_d_octets(self):
        plafond = 256 * 1024
        with unittest.mock.patch.object(serveur, "TAILLE_MAX_CORPS_JETE", plafond):
            self.demarrer()
            prise = self.refuse(10 ** 7, 401, identifiants=None)
            prise.sendall(b"a" * (plafond // 2 - self.PREMIER_BLOC))
            lisible, _, _ = select.select([prise], [], [], 0.5)
            self.assertEqual(lisible, [], "fermée avant le plafond")
            debut = time.monotonic()
            prise.sendall(b"a" * (plafond - plafond // 2))
            lisible, _, _ = select.select([prise], [], [], 8)
            self.assertNotEqual(lisible, [], "le serveur lit au-delà du plafond")
            self.assertEqual(prise.recv(1), b"")
            self.assertLess(time.monotonic() - debut, 5)

    def fermee_sans_rien_envoyer(self, prise, limite=5):
        """Le temps au bout duquel le serveur ferme, le client se taisant."""
        debut = time.monotonic()
        lisible, _, _ = select.select([prise], [], [], limite)
        self.assertNotEqual(lisible, [], "la connexion reste ouverte")
        self.assertEqual(prise.recv(1), b"")
        return time.monotonic() - debut

    def test_v10_un_client_muet_apres_le_refus(self):
        """Rien n'arrive plus : la lecture en cours s'arrête au délai, pas à
        celui de l'inactivité (120 s)."""
        with unittest.mock.patch.object(serveur, "DELAI_CORPS_JETE_SECONDES", 1.5):
            self.demarrer()
            prise = self.refuse(10 ** 7, 401, identifiants=None)
            duree = self.fermee_sans_rien_envoyer(prise)
        self.assertGreater(duree, 0.8, "rien n'a été attendu")

    def test_un_corps_jete_en_entier_ne_laisse_aucune_ligne(self):
        self.demarrer()
        taille = 1500000
        prise = self.refuse(taille, 401, identifiants=None)
        # Les lignes du refus lui-même d'abord ; puis plus une seule.
        limite = time.monotonic() + 5
        while time.monotonic() < limite and "code=401" not in self.lire(self.technique):
            time.sleep(0.02)
        time.sleep(0.3)
        avant = (self.lire(self.technique), self.lire(self.journal))
        self.assertIn("code=401", avant[0])
        self.finir(prise, taille - self.PREMIER_BLOC)
        self.assertEqual((self.lire(self.technique), self.lire(self.journal)), avant)

    def test_un_depot_accepte_ferme_aussitot(self):
        """Le corps a été lu : rien ne reste à attendre."""
        self.demarrer()
        corps = pdf(b"ferme")
        prise = self.connexion()
        prise.sendall(en_tetes(len(corps)) + corps)
        self.assertEqual(lire_reponse(prise.recv)[0], 200)
        self.fermee_sans_rien_envoyer(prise)

    def test_un_transfert_interrompu_ferme_aussitot(self):
        self.demarrer(delai_inactivite=1)
        prise = self.connexion()
        prise.sendall(en_tetes(5000) + b"%PDF" + b"a" * 100)
        self.assertEqual(lire_reponse(prise.recv)[0], 408)
        self.fermee_sans_rien_envoyer(prise)

    def test_la_fin_du_flux_arrete_la_lecture(self):
        """Un client parti : relire une fin de flux ferait tourner le fil à vide
        jusqu'au délai."""
        class Fini:
            lectures = 0

            def read1(self, n=-1):
                self.lectures += 1
                if self.lectures > 1:
                    raise AssertionError("relecture après la fin du flux")
                return b""

        instance = serveur.Gestionnaire.__new__(serveur.Gestionnaire)
        instance.headers = {"Content-Length": "5000"}
        instance.rfile = Fini()
        instance.connection = unittest.mock.Mock()
        self.assertIsNone(instance.jeter_corps())
        self.assertEqual(instance.rfile.lectures, 1)

    def test_les_bornes(self):
        """Les chiffres du contrat, écrits ici et non dérivés du code."""
        self.assertEqual(serveur.TAILLE_MAX_CORPS_JETE, 60 * 1024 * 1024)
        self.assertEqual(serveur.DELAI_CORPS_JETE_SECONDES, 20)

    def test_un_client_parti_ne_laisse_aucune_ligne(self):
        self.demarrer()
        prise = self.refuse(10 ** 7, 401, identifiants=None)
        prise.close()
        limite = time.monotonic() + 5
        while time.monotonic() < limite and "code=401" not in self.lire(self.technique):
            time.sleep(0.02)
        time.sleep(0.3)
        evenements = [l.split(" ")[1] for l in self.lire(self.technique).splitlines()]
        self.assertEqual(sorted(evenements), ["AUTH_REFUSEE", "REPONSE"])

    def test_longueur_absente_invalide_ou_nulle_rien_n_est_lu(self):
        class Interdit:
            def read1(self, n=-1):
                raise AssertionError("lecture inattendue")

        for entete in (None, "abc", "", "0", "-5"):
            with self.subTest(entete=entete):
                instance = serveur.Gestionnaire.__new__(serveur.Gestionnaire)
                instance.headers = {} if entete is None else {"Content-Length": entete}
                instance.rfile = Interdit()
                instance.connection = unittest.mock.Mock()
                self.assertIsNone(instance.jeter_corps())

    def test_une_lecture_en_erreur_se_tait(self):
        class Rompu:
            def read1(self, n=-1):
                raise ConnectionResetError(104, "rompue")

        instance = serveur.Gestionnaire.__new__(serveur.Gestionnaire)
        instance.headers = {"Content-Length": "5000"}
        instance.rfile = Rompu()
        instance.connection = unittest.mock.Mock()
        self.assertIsNone(instance.jeter_corps())
        self.assertEqual(self.lire(self.technique) + self.lire(self.journal), "")


def node_et_page_ancienne():
    """Vrai si la page d'avant peut être rejouée ici."""
    if not shutil.which("node"):
        return False
    return subprocess.run(["git", "cat-file", "-e", PAGE_ANCIENNE + "^{commit}"],
                          cwd=PROJET, capture_output=True).returncode == 0


# Les deux fonctions de la page d'avant, extraites de son commit et jouées sur
# des doubles : la file d'une entrée, et la réponse reçue du vrai serveur.
REJOUER_LA_PAGE = r"""
const source = require("fs").readFileSync(0, "utf8");
const [statut, corps] = [Number(process.argv[1]), process.argv[2]];
const extraire = (nom) => {
    const bloc = source.match(new RegExp("^async function " + nom + "\\([\\s\\S]*?^}", "m"));
    if (!bloc) throw new Error("introuvable : " + nom);
    return bloc[0];
};
let file = [{ id: 1, nom: "a.pdf", blob: "%PDF" }];
const DELAI_DEPOT = 20000;
const fetch = async () => ({ ok: false, status: statut, json: async () => JSON.parse(corps) });
const listerFile = async () => file;
const retirerDeLaFile = async (id) => { file = file.filter((e) => e.id !== id); };
const majBarreAttente = () => {};
console.error = () => {};
eval(extraire("deposerSurLePC") + "\n" + extraire("ecoulerVraiment")
     + "\necoulerVraiment().then((t) => process.stdout.write("
     + "JSON.stringify([t.refuses, file.length])));");
"""


class TransfertInterrompu(Banc):

    def interrompre(self):
        self.demarrer(delai_inactivite=1)
        prise = self.connexion()
        prise.sendall(en_tetes(5000) + b"%PDF" + b"a" * 100)
        statut, corps = lire_reponse(prise.recv)
        return statut, corps.decode("utf-8")

    def test_v11_408(self):
        statut, corps = self.interrompre()
        self.assertEqual((statut, json.loads(corps)),
                         (408, {"erreur": "Transfert interrompu"}))
        self.assertEqual(
            [l.split(" ", 2)[2] for l in lignes_technique_de(self.technique, "DEPOT")],
            ["refus motif=transfert-interrompu"])
        self.assertEqual(self.fichiers(), {})

    @unittest.skipUnless(node_et_page_ancienne(),
                         "node ou le commit de la page ancienne manquent")
    def test_v11_la_page_ancienne_garde_le_bilan(self):
        statut, corps = self.interrompre()
        source = subprocess.run(
            ["git", "show", PAGE_ANCIENNE + ":formulaire/script.js"], cwd=PROJET,
            capture_output=True, check=True).stdout

        def jouer(code):
            sortie = subprocess.run(
                ["node", "-e", REJOUER_LA_PAGE, str(code), corps],
                input=source, capture_output=True, timeout=60)
            self.assertEqual(sortie.returncode, 0, sortie.stderr.decode("utf-8", "replace"))
            return json.loads(sortie.stdout)

        # Témoin : cette page retire bien de sa file ce qu'elle tient pour refusé.
        self.assertEqual(jouer(400), [1, 0])
        self.assertEqual(jouer(statut), [0, 1])


@SOUS_OPENSSL
@unittest.skipIf(cryptography_absente(),
                 "cryptography requis pour fabriquer les certificats")
class ApresRedemarrage(unittest.TestCase):
    """Rien n'est mémorisé : un vrai processus, arrêté puis relancé."""

    def setUp(self):
        self.dossier, self.port, self.processus = demarrer_sandbox_court(
            {"mot_de_passe": HACHAGE_RAPIDE})
        self.addCleanup(shutil.rmtree, self.dossier, ignore_errors=True)
        self.sorties = []
        self.suivre()
        self.addCleanup(self.arreter)

    def suivre(self):
        # Un tube jamais lu finit plein sous Windows et fige le serveur.
        tube = self.processus.stdout
        self.lecteur = threading.Thread(
            target=lambda: self.sorties.extend(iter(tube.readline, "")), daemon=True)
        self.lecteur.start()

    def arreter(self):
        self.processus.terminate()
        self.processus.wait(timeout=10)
        self.lecteur.join(timeout=5)
        self.processus.stdout.close()

    def relancer(self):
        self.arreter()
        self.processus = subprocess.Popen(
            [sys.executable, "-u", os.path.join("serveur", "serveur.py")],
            cwd=self.dossier, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True)
        self.suivre()
        limite = time.monotonic() + 30
        while time.monotonic() < limite:
            self.assertIsNone(self.processus.poll(), "".join(self.sorties))
            try:
                with socket.create_connection(("127.0.0.1", self.port), 0.2):
                    return
            except OSError:
                time.sleep(0.05)
        self.fail("le serveur n'a pas redémarré : " + "".join(self.sorties))

    def deposer(self, corps):
        contexte = ssl.create_default_context(
            cafile=os.path.join(self.dossier, "autorite.crt"))
        client = http.client.HTTPSConnection("127.0.0.1", self.port,
                                             context=contexte, timeout=30)
        try:
            client.request("POST", "/depot", body=corps, headers={
                "Authorization": IDENTIFIANTS,
                "X-Fichier": base64.b64encode(NOM.encode("utf-8")).decode("ascii")})
            reponse = client.getresponse()
            return reponse.status, json.loads(reponse.read())
        finally:
            client.close()

    def test_v1_reconnu_apres_redemarrage(self):
        corps = pdf(b"redemarrage")
        self.assertEqual(self.deposer(corps)[1]["fichier"], NOM)
        self.relancer()
        statut, reponse = self.deposer(corps)
        self.assertEqual((statut, reponse["fichier"], reponse.get("deja_recu")),
                         (200, NOM, True))
        self.assertEqual(os.listdir(os.path.join(self.dossier, "bilans")), [NOM])
        self.assertEqual(len(lignes_technique(self.dossier, "DEMARRAGE")), 2)


if __name__ == "__main__":
    unittest.main()
