"""Le port d'un serveur d'essai, choisi une seule fois pour toutes les suites.

`bind(0)` rend un port de la plage éphémère, celle où le système puise le port source de
chaque connexion SORTANTE. Entre le choix et l'ouverture par le serveur du bac, n'importe
quelle connexion de la machine peut donc le prendre : « Address already in use », vu en
suite complète et sur le lanceur macOS de la CI (run 51174969819). On tire ici sous cette
plage : elle commence à 32768 sous Linux, à 49152 sous Windows et macOS.
"""

import random
import socket

PREMIER_PORT = 20000
DERNIER_PORT = 32000
# Le hasard du système : une graine posée par un essai donnerait à tous les mêmes ports.
_HASARD = random.SystemRandom()


def port_libre(tirer=None):
    """Un port que ni l'IPv4 ni l'IPv6 locales n'occupent. `tirer` : pour l'essai."""
    tirer = tirer or (lambda: _HASARD.randint(PREMIER_PORT, DERNIER_PORT))
    for _ in range(200):
        port = tirer()
        if _se_lie(socket.AF_INET, "127.0.0.1", port) \
                and (not socket.has_ipv6 or _se_lie(socket.AF_INET6, "::1", port)):
            return port
    raise RuntimeError("aucun port libre trouvé en 200 tirages")


def _se_lie(famille, adresse, port):
    try:
        prise = socket.socket(famille, socket.SOCK_STREAM)
    except OSError:
        return famille == socket.AF_INET6       # une machine sans IPv6
    with prise:
        try:
            prise.bind((adresse, port))
        except OSError as erreur:
            # IPv6 présent mais ::1 absente (conteneur) : rien n'y occupe le port.
            return famille == socket.AF_INET6 and erreur.errno in _ADRESSE_ABSENTE
    return True


_ADRESSE_ABSENTE = (49, 99, 10049)      # EADDRNOTAVAIL : macOS, Linux, Windows
