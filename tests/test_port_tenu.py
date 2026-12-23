"""Le serveur ne démarre jamais à côté d'un autre (C6-T13).

Sous Windows, un port tenu faisait échouer la double pile, le repli en IPv4
réussissait, et deux serveurs répondaient : l'un à `localhost`, l'autre à la
tablette. Le risque inverse est le plus grave : refuser un cabinet qui démarre
aujourd'hui. La moitié de ce fichier garde donc le démarrage.

Les classes `PortTenuSousWindows` et `DemarrageSousWindows` jugent le vrai
comportement des sockets de Windows et ne tournent que là. `Repli` simule la
liaison et tourne partout. `RefusJournalise` lance le serveur dans un bac à sable.

    python3 -m unittest tests.test_port_tenu
"""

import errno
import http.server
import os
import re
import shutil
import socket
import subprocess
import sys
import types
import unittest
import unittest.mock

PROJET = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PROJET, "serveur"))
sys.path.insert(0, os.path.join(PROJET, "tests"))

import serveur  # noqa: E402
from test_integration import (  # noqa: E402
    chercher_adresse, cryptography_absente, lignes_technique, port_libre,
    preparer_sandbox)

# Un autre programme qui tient le port : famille, adresse d'écoute, port, IPV6_V6ONLY.
# Il répond « tenant » et s'arrête quand son entrée standard se ferme.
TENANT = """
import socket, sys, threading
famille, adresse, port, v6_seul = sys.argv[1:]
prise = socket.socket(socket.AF_INET6 if famille == "6" else socket.AF_INET)
if famille == "6":
    prise.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, int(v6_seul))
prise.bind((adresse, int(port)))
prise.listen(5)
prise.settimeout(0.1)
fini = threading.Event()
threading.Thread(target=lambda: (sys.stdin.read(), fini.set()), daemon=True).start()
print("pret", flush=True)
while not fini.is_set():
    try:
        connexion, _ = prise.accept()
    except socket.timeout:
        continue
    connexion.settimeout(5)
    connexion.sendall(b"tenant")
    connexion.close()
"""

# Un serveur dans un autre processus, tué pendant qu'il sert une connexion.
SERVEUR_A_TUER = """
import http.server, sys, time
sys.path.insert(0, sys.argv[1])
import serveur
ecoute = serveur.ServeurBilan(("", int(sys.argv[2])), http.server.BaseHTTPRequestHandler)
print("pret", flush=True)
connexion, _ = ecoute.socket.accept()
connexion.sendall(b"ancien")
time.sleep(60)
"""


class Muet(http.server.BaseHTTPRequestHandler):
    """Jamais appelé : les essais acceptent eux-mêmes sur la socket d'écoute."""


def adresse_du_pc():
    """L'adresse IPv4 du PC hors boucle locale, celle que la tablette emploie, ou
    None. Un connect() en UDP choisit la route sans rien envoyer."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as prise:
        try:
            prise.connect(("10.255.255.255", 1))
        except OSError:
            return None
        adresse = prise.getsockname()[0]
    return None if adresse.startswith(("127.", "0.")) else adresse


def recevoir(adresse, port):
    with socket.create_connection((adresse, port), 5) as client:
        return client.recv(16)


class Processus(unittest.TestCase):
    """Lance un programme d'essai et attend son « pret »."""

    def lancer(self, programme, *arguments):
        processus = subprocess.Popen(
            [sys.executable, "-c", programme] + [str(a) for a in arguments],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

        def arreter():
            processus.kill()
            processus.wait(timeout=10)
            processus.stdin.close()
            processus.stdout.close()
        self.addCleanup(arreter)
        self.assertEqual(processus.stdout.readline().strip(), "pret")
        return processus

    def ecouter(self, port):
        ecoute = serveur.ServeurBilan(("", port), Muet)
        self.addCleanup(ecoute.server_close)
        ecoute.socket.settimeout(5)
        return ecoute

    def exiger_une_reponse_du_nouveau(self, ecoute, adresse, port):
        with socket.create_connection((adresse, port), 5) as client:
            connexion, _ = ecoute.socket.accept()
            with connexion:
                connexion.sendall(b"nouveau")
            self.assertEqual(client.recv(16), b"nouveau")

    def adresse_du_pc_ou_echec(self):
        adresse = adresse_du_pc()
        if adresse is None:
            # Sur la CI, un prérequis absent est un échec et non un saut.
            if os.environ.get("GITHUB_ACTIONS"):
                self.fail("aucune adresse IPv4 hors boucle locale")
            self.skipTest("aucune adresse IPv4 hors boucle locale")
        return adresse


@unittest.skipUnless(os.name == "nt", "partage de port propre à Windows")
class PortTenuSousWindows(Processus):

    def test_t1_un_serveur_deja_en_place_fait_refuser(self):
        for nom, tenant in (("double pile", ("6", "::", "0")),
                            ("IPv4, toutes adresses", ("4", "0.0.0.0", "0"))):
            with self.subTest(tenant=nom):
                port = port_libre()
                self.lancer(TENANT, tenant[0], tenant[1], port, tenant[2])
                with self.assertRaises(OSError) as refus:
                    serveur.ServeurBilan(("", port), Muet).server_close()
                self.assertEqual(refus.exception.errno, errno.EADDRINUSE)

    def test_t2_un_logiciel_local_n_empeche_pas_le_demarrage(self):
        adresse = self.adresse_du_pc_ou_echec()
        for nom, tenant, boucle in (
                ("127.0.0.1 seul", ("4", "127.0.0.1", "0"), "127.0.0.1"),
                ("::1 seul", ("6", "::1", "1"), "::1"),
                ("[::] sans IPv4", ("6", "::", "1"), "::1")):
            with self.subTest(tenant=nom):
                port = port_libre()
                self.lancer(TENANT, tenant[0], tenant[1], port, tenant[2])
                self.assertEqual(recevoir(boucle, port), b"tenant")  # témoin
                ecoute = self.ecouter(port)
                self.assertEqual(ecoute.address_family, socket.AF_INET6)
                self.exiger_une_reponse_du_nouveau(ecoute, adresse, port)


@unittest.skipUnless(os.name == "nt", "partage de port propre à Windows")
class DemarrageSousWindows(Processus):
    """La relance immédiate, celle de maj.py et de la tâche planifiée : l'essai
    IPv4 ne doit rien trouver à refuser derrière un serveur parti."""

    def test_t5_relance_immediate_apres_une_connexion_servie(self):
        adresse = self.adresse_du_pc_ou_echec()
        for nom, ferme_d_abord in (("connexion fermée par le serveur", True),
                                   ("connexion restée ouverte", False)):
            with self.subTest(nom):
                port = port_libre()
                ancien = self.ecouter(port)
                client = socket.create_connection((adresse, port), 5)
                self.addCleanup(client.close)
                connexion, _ = ancien.socket.accept()
                self.addCleanup(connexion.close)
                connexion.sendall(b"ancien")
                self.assertEqual(client.recv(16), b"ancien")
                if ferme_d_abord:
                    connexion.close()
                    self.assertEqual(client.recv(16), b"")
                ancien.server_close()
                self.exiger_une_reponse_du_nouveau(
                    self.ecouter(port), adresse, port)

    def test_t5_relance_immediate_apres_un_processus_tue(self):
        adresse = self.adresse_du_pc_ou_echec()
        port = port_libre()
        ancien = self.lancer(SERVEUR_A_TUER, os.path.join(PROJET, "serveur"), port)
        with socket.create_connection((adresse, port), 5) as client:
            self.assertEqual(client.recv(16), b"ancien")
            ancien.kill()
            ancien.wait(timeout=10)
            self.exiger_une_reponse_du_nouveau(self.ecouter(port), adresse, port)


class Repli(unittest.TestCase):
    """La liaison est simulée : ces essais valent sur tous les systèmes, en se
    donnant la règle de Windows."""

    def setUp(self):
        patch = unittest.mock.patch.object(
            serveur.ServeurBilan, "refuse_port_tenu", True, create=True)
        patch.start()
        self.addCleanup(patch.stop)

    def construire(self, erreur_en_ipv6=None):
        """Construit un ServeurBilan dont la liaison double pile échoue avec ce
        code ; rend (serveur, familles essayées)."""
        familles = []
        lier_pour_de_bon = serveur.ServeurBilan.server_bind

        def lier(ecoute):
            familles.append(ecoute.address_family)
            if erreur_en_ipv6 and ecoute.address_family == socket.AF_INET6:
                raise OSError(erreur_en_ipv6, "liaison simulée")
            lier_pour_de_bon(ecoute)

        with unittest.mock.patch.object(serveur.ServeurBilan, "server_bind", lier):
            try:
                ecoute = serveur.ServeurBilan(("", 0), Muet)
            except OSError as erreur:
                erreur.familles = familles
                raise
        self.addCleanup(ecoute.server_close)
        return ecoute, familles

    def test_t3_port_tenu_en_ipv6_aucun_repli(self):
        with self.assertRaises(OSError) as refus:
            self.construire(errno.EADDRINUSE)
        self.assertEqual(refus.exception.errno, errno.EADDRINUSE)
        self.assertEqual(refus.exception.familles, [socket.AF_INET6])

    def test_t4_toute_autre_erreur_replie_en_ipv4(self):
        for code in (errno.EAFNOSUPPORT, errno.EACCES, errno.ENOPROTOOPT):
            with self.subTest(errno.errorcode[code]):
                ecoute, familles = self.construire(code)
                self.assertEqual(familles, [socket.AF_INET6, socket.AF_INET])
                self.assertEqual(ecoute.address_family, socket.AF_INET)
                self.assertEqual(ecoute.socket.family, socket.AF_INET)

    def test_t4_un_essai_ipv4_refuse_pour_une_autre_raison_laisse_demarrer(self):
        class Refusee(socket.socket):
            def bind(self, adresse):
                raise OSError(errno.EACCES, "essai simulé")

        # Un module `socket` de rechange pour le seul serveur.py : socketserver,
        # qui ouvre la socket d'écoute, garde le vrai.
        faux = types.ModuleType("socket")
        faux.__dict__.update(socket.__dict__)
        faux.socket = Refusee
        with unittest.mock.patch.object(serveur, "socket", faux):
            ecoute, familles = self.construire()
        self.assertEqual(familles, [socket.AF_INET6])


class Regle(unittest.TestCase):

    def test_le_refus_ne_vaut_que_sous_windows(self):
        # D3 : ailleurs le défaut n'existe pas, et l'essai IPv4 a laissé une fois
        # Linux sans aucun serveur.
        self.assertEqual(serveur.ServeurBilan.refuse_port_tenu, os.name == "nt")


@unittest.skipIf(cryptography_absente(),
                 "cryptography requis pour fabriquer les certificats")
class RefusJournalise(unittest.TestCase):

    def test_t6_le_refus_est_ecrit_dans_les_deux_journaux(self):
        dossier, port = preparer_sandbox()
        self.addCleanup(shutil.rmtree, dossier, ignore_errors=True)
        with socket.create_server(("", port), family=socket.AF_INET6,
                                  dualstack_ipv6=True):
            # subprocess.run lit les tubes jusqu'au bout (C7-T5). Un serveur
            # qui démarrerait ici expire au lieu de refuser.
            processus = subprocess.run(
                [sys.executable, "-u", os.path.join("serveur", "serveur.py")],
                cwd=dossier, capture_output=True, encoding="utf-8", timeout=30,
                env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        sortie = processus.stdout + processus.stderr
        self.assertEqual(processus.returncode, 1, sortie)
        self.assertIn("Port {} indisponible".format(port), processus.stdout)
        self.assertIn("Une autre instance du serveur tourne probablement déjà.",
                      processus.stdout)

        lignes = lignes_technique(dossier, "DEMARRAGE_REFUSE")
        self.assertEqual(len(lignes), 1, lignes)
        self.assertRegex(
            lignes[0], r"^\S+ DEMARRAGE_REFUSE refus motif=port-indisponible$")
        self.assertEqual(lignes_technique(dossier, "DEMARRAGE"), [])
        with open(os.path.join(dossier, "technique.log"), encoding="utf-8") as f:
            self.assertIsNone(chercher_adresse(f.read()))

        with open(os.path.join(dossier, "journal.log"), encoding="utf-8") as f:
            journal = f.read()
        self.assertRegex(journal, re.compile(
            r"^\S+ DEMARRAGE refusé motif=port-indisponible port={} errno={}$"
            .format(port, errno.EADDRINUSE), re.MULTILINE))


if __name__ == "__main__":
    unittest.main()
