"""Le choix du port des serveurs d'essai (tests/outils/port_essai.py)."""

import os
import socket
import sys
import unittest

DOSSIER_TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, DOSSIER_TESTS)
sys.path.insert(0, os.path.join(DOSSIER_TESTS, "outils"))

import paquet_essai  # noqa: E402
import port_essai  # noqa: E402
import test_integration  # noqa: E402


class PortDEssai(unittest.TestCase):
    def test_hors_de_la_plage_des_connexions_sortantes(self):
        for choisir in (test_integration.port_libre, paquet_essai.port_libre):
            for _ in range(50):
                port = choisir()
                self.assertGreaterEqual(port, 1024)
                self.assertLess(port, 32768)

    def test_un_port_tenu_est_ecarte(self):
        libre = port_essai.port_libre()
        with socket.socket() as tenue:
            tenue.bind(("127.0.0.1", 0))
            tenue.listen(1)
            tirages = iter([tenue.getsockname()[1], libre])
            self.assertEqual(port_essai.port_libre(lambda: next(tirages)), libre)

    def test_aucun_port_libre_se_dit(self):
        with socket.socket() as tenue:
            tenue.bind(("127.0.0.1", 0))
            tenue.listen(1)
            with self.assertRaises(RuntimeError):
                port_essai.port_libre(lambda: tenue.getsockname()[1])


if __name__ == "__main__":
    unittest.main()
