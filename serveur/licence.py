"""Licence d'abonnement signée : format, lecture et état (C8-T1a).

Une licence est un fichier unique, `licence-abonnement.json`, posé à la racine du
cabinet par l'éditeur (en séance d'assistance) :

    {"format": 1,
     "contenu": "<base64 des octets signés>",
     "signature": "<128 chiffres hexadécimaux minuscules>"}

Les octets signés sont un JSON `{"type": "licence-abonnement", "format": 1,
"produit": "bilan-posturo", "client": "cabinet-NN", "emise_le": "AAAA-MM-JJ",
"fin": "AAAA-MM-JJ"}`. Aucune donnée personnelle, aucun nom de cabinet.

Ce que ce module est, et n'est pas. Il décide d'un ÉTAT (valide, en grâce,
expirée) à partir d'une date qu'on lui donne ; il ne refuse rien lui-même, ne
modifie aucun fichier, n'ouvre aucune connexion. Et il n'a rien d'une protection
anti-fraude : le code est public et s'exécute sur une machine que le client
administre. Il rend visible et effective la fin d'un abonnement pour un client
honnête qui ne touche à rien. Cette phrase arbitre chaque détail : entre un
contrôle plus dur et un export bloqué à tort, on choisit toujours le second
moindre. Seule une licence AUTHENTIQUE et expirée depuis plus de trente jours
peut conduire un navigateur à refuser un export ; un fichier absent, illisible ou
destiné à un autre client ne refuse jamais rien (D-L5).

Aucune date n'est mémorisée : une horloge avancée par accident ne doit pas
bloquer un export après correction de l'heure (D-L6). L'état se recalcule à
chaque appel, à partir de la date injectée.

Bibliothèque standard seule, plus les deux modules voisins de C5-T1. Aucune
requête réseau (garde de tests) : le renouvellement automatique est la tranche b.
Documentation : docs/contrats/C8-T1.md et docs/cle-licence.md.
"""

import base64
import binascii
import datetime
import os
import re
import stat

import paquet_signe
import signature_ed25519

# Le fichier posé à la racine du cabinet. Il n'est PAS dans la liste blanche de
# maj.py : aucun paquet de mise à jour ne peut l'écraser ni l'effacer.
NOM_FICHIER_LICENCE = "licence-abonnement.json"
# Chemins relatifs à la racine, séparateur « / » : la même écriture que dans les
# manifestes et dans la documentation.
CHEMIN_CLES_LICENCE = "serveur/cles_licence.json"
CHEMIN_CLES_PUBLICATION = "serveur/cles_publication.json"

TYPE_LICENCE = "licence-abonnement"
FORMAT_LICENCE = 1
# Décision du 3 novembre 2026 : trente jours après la date de fin, la saisie reste
# possible mais l'export est refusé. La seule définition du nombre : la tablette
# reçoit `limite_export` et n'en connaît pas la durée (garde de tests).
JOURS_GRACE = 30
# Une licence en fait quelques centaines d'octets : au-delà, ce n'est pas elle.
TAILLE_MAX_LICENCE = 8 * 1024

MODES = ("inactive", "avertir", "exiger")
ETATS = ("inactive", "valide", "grace", "expiree", "absente", "invalide", "horloge")
# Pourquoi une licence est « invalide » : jetons fermés, ASCII, sans nom de client
# ni chemin ni date, les seuls qui puissent entrer dans technique.log.
MOTIFS_INVALIDE = ("forme", "signature", "type", "format", "produit", "client",
                   "dates", "cles")

_CLES_ENVELOPPE = frozenset(("format", "contenu", "signature"))
_CLES_CONTENU = frozenset(("type", "format", "produit", "client", "emise_le", "fin"))
# `re.fullmatch` et des classes ASCII : `$` accepterait un saut de ligne final et
# `\d` des chiffres d'autres écritures (et `date.fromisoformat` accepte, dès Python
# 3.11, des formes que nous ne voulons pas : `20261207`, `2026-W50-1`).
_SIGNATURE_HEXA = re.compile(r"[0-9a-f]{128}")
_JOUR = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_UN_JOUR = datetime.timedelta(days=1)
_GRACE = datetime.timedelta(days=JOURS_GRACE)


class LicenceRefusee(Exception):
    """Une licence que l'on ne peut pas croire. `motif` est l'un de MOTIFS_INVALIDE."""

    def __init__(self, motif):
        if motif not in MOTIFS_INVALIDE:
            raise ValueError("motif de refus inconnu : %r" % (motif,))
        Exception.__init__(self, motif)
        self.motif = motif


# --------------------------------------------------------------------------
# Mode
# --------------------------------------------------------------------------

def normaliser_mode(valeur):
    """Le mode demandé par `licence_mode`, ou « inactive » pour tout le reste.

    Une des trois chaînes EXACTES : « EXIGER », « exige », `true` ou une valeur
    absente valent « inactive ». Une fonction facultative échoue fermée : une
    faute de frappe ne doit jamais faire refuser un export, et se voit sur /etat.
    `type() is str` : une sous-classe de `str` n'a rien à faire dans une
    configuration lue en JSON.
    """
    if type(valeur) is str and valeur in MODES:
        return valeur
    return "inactive"


# --------------------------------------------------------------------------
# Lecture et vérification
# --------------------------------------------------------------------------

def _jour(texte):
    """La `datetime.date` d'un texte `AAAA-MM-JJ` strict, ou LicenceRefusee."""
    if not isinstance(texte, str) or _JOUR.fullmatch(texte) is None:
        raise LicenceRefusee("dates")
    try:
        return datetime.date.fromisoformat(texte)
    except ValueError:
        raise LicenceRefusee("dates")


def lire_licence(octets, cles):
    """Le contenu (dict) d'une licence signée par l'une des `cles`, ou LicenceRefusee.

    L'ORDRE est la règle, celui de paquet_signe.lire_manifeste : taille, enveloppe,
    signature sur les octets décodés EXACTS, et seulement alors décodage du contenu
    et schéma. Un contenu qui n'est pas du JSON mais mal signé donne donc
    « signature », jamais un motif qui révèle comment il est lu. Le contenu n'est
    jamais resérialisé : ce qui a été signé est ce qui a été lu.
    """
    if type(octets) is not bytes or len(octets) > TAILLE_MAX_LICENCE:
        raise LicenceRefusee("forme")
    try:
        enveloppe = paquet_signe.lire_json_strict(octets, "MANIFESTE_MALFORME")
    except paquet_signe.PaquetRefuse:
        raise LicenceRefusee("forme")
    if not isinstance(enveloppe, dict) or set(enveloppe) != _CLES_ENVELOPPE:
        raise LicenceRefusee("forme")
    if type(enveloppe["format"]) is not int or enveloppe["format"] != FORMAT_LICENCE:
        raise LicenceRefusee("format")

    texte, texte_signature = enveloppe["contenu"], enveloppe["signature"]
    if not isinstance(texte, str) or not isinstance(texte_signature, str):
        raise LicenceRefusee("forme")
    try:
        signe = base64.b64decode(texte.encode("ascii"), validate=True)
    except (ValueError, binascii.Error):
        raise LicenceRefusee("forme")
    # Une seule écriture par contenu : un base64 « presque pareil » (bits de
    # bourrage non nuls) ferait deux fichiers pour une même licence.
    if not signe or base64.b64encode(signe).decode("ascii") != texte:
        raise LicenceRefusee("forme")
    if _SIGNATURE_HEXA.fullmatch(texte_signature) is None:
        raise LicenceRefusee("forme")
    signature = bytes.fromhex(texte_signature)

    try:
        cles = tuple(cles)
    except TypeError:
        cles = ()
    # Aucune clé : aucune signature ne peut être valide (any() de rien est faux).
    if not any(signature_ed25519.verifier(cle, signe, signature) for cle in cles):
        raise LicenceRefusee("signature")

    try:
        contenu = paquet_signe.lire_json_strict(signe, "MANIFESTE_MALFORME")
    except paquet_signe.PaquetRefuse:
        raise LicenceRefusee("forme")
    if not isinstance(contenu, dict):
        raise LicenceRefusee("forme")
    # Type et format d'abord : un manifeste de mise à jour, signé par la même clé,
    # doit être nommé « type » et non « forme » ; un format futur, « format ».
    if "type" in contenu and contenu["type"] != TYPE_LICENCE:
        raise LicenceRefusee("type")
    if "format" in contenu and (type(contenu["format"]) is not int
                                or contenu["format"] != FORMAT_LICENCE):
        raise LicenceRefusee("format")
    if set(contenu) != _CLES_CONTENU:
        raise LicenceRefusee("forme")
    if contenu["produit"] != paquet_signe.PRODUIT:
        raise LicenceRefusee("produit")
    client = contenu["client"]
    if not isinstance(client, str) or paquet_signe._CLIENT.fullmatch(client) is None:
        raise LicenceRefusee("client")

    emise_le, fin = _jour(contenu["emise_le"]), _jour(contenu["fin"])
    if fin < emise_le:
        raise LicenceRefusee("dates")
    # Les deux calculs de etat_licence() doivent tenir dans l'intervalle des dates
    # de Python : 9999-12-31 + 30 jours lèverait OverflowError au premier appel.
    try:
        emise_le - _UN_JOUR
        fin + _GRACE
    except OverflowError:
        raise LicenceRefusee("dates")
    return contenu


def charger_cles_licence(octets_licence, octets_publication):
    """Les clés de `cles_licence.json` (tuple de 32 octets), ou LicenceRefusee("cles").

    Le format est celui de cles_publication.json, chargé par le même code. Une clé
    de licence ne doit JAMAIS figurer aussi parmi les clés de publication : la
    première sert tous les mois, la seconde exécute du code sous SYSTEM sur tout le
    parc (D-L3). `octets_publication` est le contenu de cles_publication.json, ou
    None s'il n'existe pas. S'il existe sans pouvoir se lire, la séparation ne
    peut pas se vérifier : la licence est refusée, ce qui ne coûte aucun export
    (un état « invalide » n'en refuse jamais).
    """
    try:
        cles = paquet_signe.charger_cles_de_confiance(octets_licence)
        if octets_publication is not None:
            publiques = paquet_signe.charger_cles_de_confiance(octets_publication)
            if set(cles) & set(publiques):
                raise LicenceRefusee("cles")
    except paquet_signe.PaquetRefuse:
        raise LicenceRefusee("cles")
    return cles


# --------------------------------------------------------------------------
# Lecture des fichiers (lecture seule)
# --------------------------------------------------------------------------

def _chemin(racine, relatif):
    return os.path.join(racine, *relatif.split("/"))


def lire_fichier_borne(chemin, limite):
    """Les octets d'un fichier ordinaire, au plus `limite` + 1 : le dépassement se
    constate sans charger davantage. Lève OSError (FileNotFoundError si absent)."""
    with open(chemin, "rb") as fichier:
        if not stat.S_ISREG(os.fstat(fichier.fileno()).st_mode):
            raise OSError("pas un fichier ordinaire")
        return fichier.read(limite + 1)


def _empreinte(chemin):
    """(date de modification en ns, taille) du fichier, None s'il est absent.

    OSError pour toute autre cause : l'appelant ne met alors rien en cache, une
    erreur passagère ne doit pas se figer.
    """
    try:
        etat = os.stat(chemin)
    except FileNotFoundError:
        return None
    return (etat.st_mtime_ns, etat.st_size)


def empreintes_des_fichiers(racine):
    """Les empreintes des trois fichiers dont dépend l'état, ou None si l'un d'eux
    n'est pas lisible : une valeur de cache doit changer dès qu'un fichier change."""
    try:
        return tuple(_empreinte(_chemin(racine, relatif)) for relatif in (
            NOM_FICHIER_LICENCE, CHEMIN_CLES_LICENCE, CHEMIN_CLES_PUBLICATION))
    except OSError:
        return None


def lire_depuis_la_racine(racine):
    """Ce que disent les fichiers de la racine : le contenu de la licence (dict),
    une LicenceRefusee (rendue, non levée), ou None si la licence est absente.

    Ne lève jamais pour une faute de fichier. Le fichier de licence est regardé en
    premier : sans licence il n'y a rien à vérifier, quel que soit l'état des clés.
    """
    try:
        octets = lire_fichier_borne(_chemin(racine, NOM_FICHIER_LICENCE),
                                    TAILLE_MAX_LICENCE)
    except FileNotFoundError:
        return None
    except OSError:
        return LicenceRefusee("forme")
    try:
        octets_cles = lire_fichier_borne(_chemin(racine, CHEMIN_CLES_LICENCE),
                                         paquet_signe.TAILLE_MAX_CLES)
    except OSError:
        return LicenceRefusee("cles")
    try:
        octets_publication = lire_fichier_borne(
            _chemin(racine, CHEMIN_CLES_PUBLICATION), paquet_signe.TAILLE_MAX_CLES)
    except FileNotFoundError:
        octets_publication = None
    except OSError:
        return LicenceRefusee("cles")
    try:
        cles = charger_cles_licence(octets_cles, octets_publication)
        return lire_licence(octets, cles)
    except LicenceRefusee as refus:
        return refus


# --------------------------------------------------------------------------
# État
# --------------------------------------------------------------------------

def etat_licence(mode, contenu_ou_refus, client_attendu, jour):
    """(état, fin, limite_export, motif) de la licence, à la date `jour`.

    `contenu_ou_refus` : le dict de lire_licence, une LicenceRefusee, ou None pour
    une licence absente. `jour` est une `datetime.date` INJECTÉE (date locale du
    PC) : ce module ne lit jamais l'horloge, pour que chaque borne se teste sans
    attendre. `fin` et `limite_export` sont des `datetime.date` ou None ; `motif`
    n'est un jeton que pour « invalide ».

    `fin` est le dernier jour valide, INCLUS ; la grâce court jusqu'à fin + 30,
    inclus aussi (jours calendaires locaux, une heure d'écart ne change rien).
    Avant `emise_le` - 1 jour, l'horloge du PC est fausse (pile du BIOS) : état
    « horloge », qui ne fait ni bandeau ni refus.
    """
    if normaliser_mode(mode) == "inactive":
        return ("inactive", None, None, None)
    if contenu_ou_refus is None:
        return ("absente", None, None, None)
    if isinstance(contenu_ou_refus, LicenceRefusee):
        return ("invalide", None, None, contenu_ou_refus.motif)
    contenu = contenu_ou_refus
    # Un client qui n'est pas configuré n'est celui de personne : la licence d'un
    # autre cabinet, posée par erreur, ne vaut pas pour celui-ci.
    if client_attendu is None or contenu["client"] != client_attendu:
        return ("invalide", None, None, "client")
    if isinstance(jour, datetime.datetime):
        jour = jour.date()
    emise_le = datetime.date.fromisoformat(contenu["emise_le"])
    fin = datetime.date.fromisoformat(contenu["fin"])
    limite_export = fin + _GRACE
    if jour < emise_le - _UN_JOUR:
        return ("horloge", fin, limite_export, None)
    if jour <= fin:
        return ("valide", fin, limite_export, None)
    if jour <= limite_export:
        return ("grace", fin, limite_export, None)
    return ("expiree", fin, limite_export, None)
