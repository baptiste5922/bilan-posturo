"""Réémission du certificat serveur, en bibliothèque standard seule (C3-T2b).

Ce que fait ce module : à partir de l'ancien certificat du serveur et de
l'autorité locale du cabinet, il fabrique un certificat NEUF qui porte la même
clé publique, le même émetteur, le même sujet et les mêmes extensions (donc les
mêmes adresses) ; seuls changent le numéro de série, la validité et la
signature. Il le fait hors ligne, sur le PC du cabinet, sans geste de personne.

Ce qu'il ne fait JAMAIS : générer une clé ou un nombre premier (la création de
l'autorité et de la première clé serveur reste à `generer_autorite.py`), toucher
au subjectAltName (D2 : une réémission ne change jamais une adresse, le
changement d'adresse est un geste de séance), ni écrire un fichier. Les fichiers,
la bascule et la journalisation sont l'affaire de `serveur.py`.

Pourquoi en Python pur : le serveur tourne sous SYSTEM, où `cryptography` est
invisible (elle est installée dans la session du praticien) et où `maj.py` ne
peut pas la corriger (D1 = (a), contrat C3-T2b). La signature RSA y est donc
calculée ici, sur le précédent de `signature_ed25519.py`. Contrairement à
celui-là, ce module MANIPULE UN SECRET (la clé privée de l'autorité), d'où les
contre-mesures nommées ci-dessous.

Ce module n'importe jamais `serveur` : `serveur.py` l'importe, paresseusement,
au moment de réémettre, pour qu'un module absent ou cassé coûte la réémission
(`etape=module`) et jamais le démarrage du cabinet.

Contre-mesures cryptographiques :
  - la clé n'est lue qu'ici (`lire_cle_autorite`), en PKCS#8 clair, RSA, après
    des contrôles de cohérence ; son `repr` est masqué ;
  - la signature est AVEUGLÉE (`signer_pkcs1_sha256`) : l'exponentiation privée
    ne reçoit jamais le message à signer, mais ce message multiplié par une
    puissance d'un nombre aléatoire. `pow` de Python n'est pas à temps constant ;
    quelques signatures en plusieurs années, à base aveuglée, ne donnent rien à
    mesurer ;
  - elle est VÉRIFIÉE avant d'être rendue, avec la clé publique lue dans
    `autorite.crt` et jamais dans le fichier privé : la même opération attrape
    une faute de calcul ET une clé qui n'est pas celle de l'autorité installée
    sur la tablette (pas de CRT, donc pas de cible pour l'attaque de Bellcore) ;
  - le certificat neuf est présenté à OpenSSL (`verifier_par_ssl`) avant toute
    bascule : chaîne vérifiée contre `autorite.crt`, appariement à `cle.pem`,
    ALPN. Limite : c'est le vérificateur d'OpenSSL, pas celui de Chrome.

Résiduel déclaré : Python ne peut pas effacer un entier. Les chiffres de la clé
restent dans le tas jusqu'à réutilisation de la mémoire.

Le lecteur DER d'ici est STRICT et distinct de `_element_der` de `serveur.py` :
celui-là doit être total (afficher « inconnue »), celui-ci doit refuser tout ce
qui n'est pas exact, une chaîne de deux certificats en tête. Les mêler toucherait
du code de C4-T3 et de C3-T2a. La duplication est assumée.

Aucun `assert` : une levée explicite, qui ne s'évapore pas sous `python -O`.
Contrat : docs/contrats/C3-T2b.md.
"""

import base64
import binascii
import collections
import datetime
import hashlib
import secrets
import ssl

# Les étapes d'un refus : la liste fermée de ce qui peut atteindre technique.log
# (`etape=<jeton>`). `serveur.py` en tient une copie, qu'un test confronte à
# celle-ci : il ne peut pas importer ce module au niveau du sien.
ETAPES_REEMISSION = (
    "module", "lecture", "fichier-change", "horloge", "autorite", "cle-autorite",
    "signature", "verification", "ecriture", "rechargement", "inattendue")

# Durée de vie d'un certificat serveur, en jours : celle de JOURS_SERVEUR dans
# generer_autorite.py, qu'on ne peut pas importer sans `cryptography`. Un test la
# lit par l'arbre syntaxique et rougit si l'une des deux change seule.
JOURS_CERTIFICAT_SERVEUR = 825
# Début reculé d'un jour : il tolère un PC ou une tablette en retard de quelques
# heures. generer_autorite.py recule de 5 minutes, ce qui suffit à l'installation,
# en présence de l'installateur, mais pas sans lui.
JOURS_MARGE_DEBUT = 1
# Taille du numéro de série, comme `random_serial_number()` de cryptography. Le
# couple (émetteur, série) doit être unique (RFC 5280 ; Firefox refuse un doublon).
BITS_SERIE = 159
# Poignée de main en mémoire : bien plus que les trois à cinq échanges réels.
ALLERS_RETOURS_MAX = 50
# EM = 00 01 FF…FF 00 ‖ DigestInfo ‖ H : 11 octets de cadrage au moins, et 51
# de DigestInfo SHA-256 (RFC 8017, §9.2).
LONGUEUR_MIN_CLE = 62
BITS_MIN_CLE = 2048
# Essais d'un tirage aléatoire avant d'abandonner : un générateur qui rendrait
# toujours la même valeur ne doit pas faire tourner le fil indéfiniment.
ESSAIS_ALEATOIRE_MAX = 100

OID_RSA = "1.2.840.113549.1.1.1"
OID_SHA256_RSA = "1.2.840.113549.1.1.11"

# Étiquettes DER utilisées ici.
_ENTIER = 0x02
_BITS = 0x03
_OCTETS = 0x04
_NUL = 0x05
_OID = 0x06
_SEQUENCE = 0x30
_UTCTIME = 0x17
_GENERALIZEDTIME = 0x18
_VERSION = 0xA0
_UID_EMETTEUR = 0xA1
_UID_SUJET = 0xA2
_EXTENSIONS = 0xA3

# Préfixe du DigestInfo SHA-256 (RFC 8017, §9.2, note 1) : SEQUENCE { SEQUENCE
# { OID sha256, NULL }, OCTET STRING de 32 octets }, jusqu'à l'empreinte exclue.
# Écrit en dur : c'est une constante normative, et la signature égale à celle de
# `cryptography` (tests) l'éprouve à l'octet.
_PREFIXE_DIGESTINFO_SHA256 = bytes.fromhex(
    "3031300d060960864801650304020105000420")


class ReemissionRefusee(Exception):
    """Une réémission refusée, à une étape nommée.

    `etape` appartient à ETAPES_REEMISSION. Le MESSAGE est un texte fixe, jamais
    une donnée lue : ni chemin, ni adresse, ni contenu de fichier n'y entre, car
    l'appelant pourrait un jour l'afficher.
    """

    def __init__(self, etape):
        if etape not in ETAPES_REEMISSION:
            raise ValueError("étape de réémission inconnue")
        super().__init__("réémission du certificat refusée")
        self.etape = etape


class _ErreurDer(Exception):
    """Défaut de forme d'un DER : l'appelant choisit l'étape à nommer."""


class CleRSA(object):
    """La clé privée de l'autorité : trois entiers, et un `repr` qui n'en dit rien.

    `p` et `q` ne servent qu'aux contrôles de `lire_cle_autorite` et ne sont pas
    gardés. Un `repr` par défaut listerait les champs ; celui-ci ne rend jamais
    un chiffre, ni dans un message, ni dans une trace.
    """

    __slots__ = ("n", "e", "d")

    def __init__(self, n, e, d):
        self.n = n
        self.e = e
        self.d = d

    def __repr__(self):
        return "CleRSA(<masquée>)"


# --------------------------------------------------------------------------
# Lecteur DER strict
# --------------------------------------------------------------------------

# Un élément DER : son étiquette, le début de son TLV, le début et la fin de son
# contenu (la fin du TLV est celle du contenu).
_Element = collections.namedtuple("_Element", "etiquette debut_tlv debut fin")


def _lire_element(octets, position, fin):
    """L'élément DER qui commence à `position` et tient dans [position, fin).

    Refus : étiquette sur plusieurs octets, longueur indéfinie, non minimale ou de
    plus de quatre octets, élément qui dépasse son conteneur."""
    if position >= fin:
        raise _ErreurDer("élément attendu")
    etiquette = octets[position]
    if etiquette & 0x1F == 0x1F:
        raise _ErreurDer("étiquette sur plusieurs octets")
    position_longueur = position + 1
    if position_longueur >= fin:
        raise _ErreurDer("longueur absente")
    premier = octets[position_longueur]
    if premier < 0x80:
        longueur = premier
        debut = position_longueur + 1
    else:
        nombre = premier & 0x7F
        if nombre == 0 or nombre > 4:
            raise _ErreurDer("longueur indéfinie ou trop grande")
        debut = position_longueur + 1 + nombre
        if debut > fin:
            raise _ErreurDer("longueur tronquée")
        brut = octets[position_longueur + 1:debut]
        if brut[0] == 0:
            raise _ErreurDer("longueur non minimale")
        longueur = int.from_bytes(brut, "big")
        if longueur < 0x80:
            raise _ErreurDer("longueur non minimale")
    if debut + longueur > fin:
        raise _ErreurDer("élément plus long que son conteneur")
    return _Element(etiquette, position, debut, debut + longueur)


def _enfants(octets, debut, fin):
    """Les éléments qui remplissent EXACTEMENT [debut, fin)."""
    enfants = []
    position = debut
    while position < fin:
        element = _lire_element(octets, position, fin)
        enfants.append(element)
        position = element.fin
    return enfants


def _racine(octets, etiquette):
    """L'unique élément racine de `octets`, sans un octet de reste."""
    element = _lire_element(octets, 0, len(octets))
    if element.fin != len(octets):
        raise _ErreurDer("octets après l'élément racine")
    if element.etiquette != etiquette:
        raise _ErreurDer("étiquette inattendue")
    return element


def _contenu(octets, element):
    return octets[element.debut:element.fin]


def _entier(octets, element):
    """Un INTEGER strictement positif, en encodage minimal."""
    if element.etiquette != _ENTIER:
        raise _ErreurDer("entier attendu")
    contenu = _contenu(octets, element)
    if not contenu:
        raise _ErreurDer("entier vide")
    if contenu[0] & 0x80:
        raise _ErreurDer("entier négatif")
    if len(contenu) > 1 and contenu[0] == 0 and contenu[1] < 0x80:
        raise _ErreurDer("entier non minimal")
    valeur = int.from_bytes(contenu, "big")
    if valeur == 0 and len(contenu) != 1:
        raise _ErreurDer("entier non minimal")
    return valeur


def der_unique(pem_texte, type_attendu, etape="lecture"):
    """Le DER du SEUL bloc PEM `type_attendu` du texte, ou ReemissionRefusee.

    Exige : une ligne `-----BEGIN <type>-----` et une ligne `-----END <type>-----`,
    exactement, rien d'autre que des espaces hors du bloc, un corps en base64
    strict. Une chaîne de deux certificats est refusée. `serveur._der_du_pem` applique
    les mêmes règles de cadre (C7-T8) : deux définitions, car `serveur.py` ne doit pas
    importer ce module au démarrage, gardées par un test qui compare les deux lecteurs.

    Le DER est ensuite lu jusqu'au bout : un seul élément racine, sans reste.
    `etape` nomme ce que le refus désigne (le certificat, l'autorité, la clé).
    """
    debut = "-----BEGIN {}-----".format(type_attendu)
    fin = "-----END {}-----".format(type_attendu)
    try:
        if not isinstance(pem_texte, str):
            raise _ErreurDer("texte attendu")
        avant, dedans, apres = [], [], []
        etat = 0                      # 0 avant, 1 dans le bloc, 2 après
        nb_debut = nb_fin = 0
        for ligne in pem_texte.split("\n"):
            ligne = ligne.strip(" \t\r")
            if ligne == debut and etat == 0:
                nb_debut += 1
                etat = 1
            elif ligne == fin and etat == 1:
                nb_fin += 1
                etat = 2
            elif etat == 1:
                if ligne.startswith("-----"):
                    raise _ErreurDer("second bloc ou bloc d'un autre type")
                dedans.append(ligne)
            elif ligne:
                # Du texte hors du bloc : y compris un second BEGIN.
                (avant if etat == 0 else apres).append(ligne)
        if nb_debut != 1 or nb_fin != 1 or avant or apres:
            raise _ErreurDer("un seul bloc, rien autour")
        corps = "".join(dedans)
        if not corps:
            raise _ErreurDer("bloc vide")
        try:
            der = base64.b64decode(corps, validate=True)
        except (binascii.Error, ValueError):
            raise _ErreurDer("base64 invalide")
        racine = _lire_element(der, 0, len(der))
        if racine.fin != len(der):
            raise _ErreurDer("octets après l'élément racine")
        return der
    except _ErreurDer:
        raise ReemissionRefusee(etape) from None


def en_pem(der):
    """Le certificat DER en PEM, comme l'écrit generer_autorite.py (64 colonnes)."""
    return ssl.DER_cert_to_PEM_cert(der)


# --------------------------------------------------------------------------
# Encodage DER
# --------------------------------------------------------------------------

def _longueur(valeur):
    if valeur < 0x80:
        return bytes([valeur])
    brut = valeur.to_bytes((valeur.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(brut)]) + brut


def _tlv(etiquette, contenu):
    return bytes([etiquette]) + _longueur(len(contenu)) + contenu


def _contenu_oid(texte):
    """Le contenu DER d'un OID en notation pointée."""
    nombres = [int(n) for n in texte.split(".")]
    valeurs = [40 * nombres[0] + nombres[1]] + nombres[2:]
    octets = bytearray()
    for valeur in valeurs:
        groupe = [valeur & 0x7F]
        valeur >>= 7
        while valeur:
            groupe.append(0x80 | (valeur & 0x7F))
            valeur >>= 7
        octets.extend(reversed(groupe))
    return bytes(octets)


def _algorithme(oid):
    """AlgorithmIdentifier { oid, NULL }."""
    return _tlv(_SEQUENCE, _tlv(_OID, _contenu_oid(oid)) + _tlv(_NUL, b""))


def _encoder_entier(valeur):
    """INTEGER positif en encodage minimal, `00` en tête si le bit de poids fort
    est posé."""
    brut = valeur.to_bytes(max(1, (valeur.bit_length() + 7) // 8), "big")
    if brut[0] & 0x80:
        brut = b"\x00" + brut
    return _tlv(_ENTIER, brut)


def _encoder_temps(instant):
    """UTCTime avant 2050, GeneralizedTime à partir de 2050 (RFC 5280, 4.1.2.5)."""
    if instant.year < 1950:
        raise ReemissionRefusee("horloge")
    if instant.year < 2050:
        texte = "{:02d}{:02d}{:02d}{:02d}{:02d}{:02d}Z".format(
            instant.year % 100, instant.month, instant.day,
            instant.hour, instant.minute, instant.second)
        return _tlv(_UTCTIME, texte.encode("ascii"))
    texte = "{:04d}{:02d}{:02d}{:02d}{:02d}{:02d}Z".format(
        instant.year, instant.month, instant.day,
        instant.hour, instant.minute, instant.second)
    return _tlv(_GENERALIZEDTIME, texte.encode("ascii"))


# --------------------------------------------------------------------------
# Lecture d'un certificat, de l'autorité et de sa clé
# --------------------------------------------------------------------------

_Champs = collections.namedtuple(
    "_Champs", "version serie algorithme emetteur validite sujet cle_publique "
               "identifiants extensions")


def _decouper_certificat(der):
    """Les champs du TBSCertificate de `der`, ou _ErreurDer.

    Forme exigée : SEQUENCE { tbs, algorithme, signature } sans reste, puis dans
    le TBS : [0] version facultative, série, algorithme, émetteur, validité,
    sujet, clé publique, puis [1], [2], [3] facultatifs dans cet ordre et rien
    d'autre."""
    racine = _racine(der, _SEQUENCE)
    morceaux = _enfants(der, racine.debut, racine.fin)
    if len(morceaux) != 3:
        raise _ErreurDer("certificat : trois éléments attendus")
    tbs, algorithme, signature = morceaux
    if (tbs.etiquette != _SEQUENCE or algorithme.etiquette != _SEQUENCE
            or signature.etiquette != _BITS):
        raise _ErreurDer("certificat : étiquettes inattendues")
    champs = _enfants(der, tbs.debut, tbs.fin)
    rang = 0
    version = None
    if champs and champs[0].etiquette == _VERSION:
        version = champs[0]
        rang = 1
    fixes = champs[rang:rang + 6]
    if len(fixes) != 6:
        raise _ErreurDer("TBS : champs obligatoires manquants")
    serie, algo, emetteur, validite, sujet, cle_publique = fixes
    if serie.etiquette != _ENTIER:
        raise _ErreurDer("TBS : série attendue")
    for element in (algo, emetteur, validite, sujet, cle_publique):
        if element.etiquette != _SEQUENCE:
            raise _ErreurDer("TBS : séquence attendue")
    identifiants = []
    extensions = None
    derniere = 0
    for element in champs[rang + 6:]:
        if element.etiquette not in (_UID_EMETTEUR, _UID_SUJET, _EXTENSIONS):
            raise _ErreurDer("TBS : champ inattendu")
        if element.etiquette <= derniere:
            raise _ErreurDer("TBS : champs facultatifs hors d'ordre")
        derniere = element.etiquette
        if element.etiquette == _EXTENSIONS:
            extensions = element
        else:
            identifiants.append(element)
    return _Champs(version, serie, algo, emetteur, validite, sujet,
                   cle_publique, tuple(identifiants), extensions)


def _lire_temps(octets, element):
    """Un UTCTime ou un GeneralizedTime en datetime UTC, ou _ErreurDer. Seule la
    forme canonique (`…Z`, secondes comprises) est admise."""
    if element.etiquette not in (_UTCTIME, _GENERALIZEDTIME):
        raise _ErreurDer("date attendue")
    try:
        texte = _contenu(octets, element).decode("ascii")
        if element.etiquette == _UTCTIME:
            motif = len(texte) == 13
            annee = int(texte[:2])
            annee += 2000 if annee < 50 else 1900
            reste = texte[2:]
        else:
            motif = len(texte) == 15
            annee = int(texte[:4])
            reste = texte[4:]
        if not motif or not texte.endswith("Z") or not texte[:-1].isdigit():
            raise ValueError("forme non canonique")
        mois, jour, heure, minute, seconde = (
            int(reste[i:i + 2]) for i in range(0, 10, 2))
        return datetime.datetime(
            annee, mois, jour, heure, minute, seconde, tzinfo=datetime.timezone.utc)
    except (ValueError, UnicodeError):
        raise _ErreurDer("date illisible")


def _cle_publique_rsa(der, champs):
    """(n, e) de la SubjectPublicKeyInfo RSA de `champs`, ou _ErreurDer."""
    spki = _enfants(der, champs.cle_publique.debut, champs.cle_publique.fin)
    if len(spki) != 2 or spki[0].etiquette != _SEQUENCE or spki[1].etiquette != _BITS:
        raise _ErreurDer("clé publique : forme inattendue")
    if der[spki[0].debut_tlv:spki[0].fin] != _algorithme(OID_RSA):
        raise _ErreurDer("clé publique : RSA attendu")
    bits = _contenu(der, spki[1])
    if not bits or bits[0] != 0:
        raise _ErreurDer("clé publique : bits inutilisés")
    interne = bits[1:]
    racine = _racine(interne, _SEQUENCE)
    entiers = _enfants(interne, racine.debut, racine.fin)
    if len(entiers) != 2:
        raise _ErreurDer("clé publique RSA : deux entiers attendus")
    return _entier(interne, entiers[0]), _entier(interne, entiers[1])


def lire_cle_autorite(chemin):
    """La clé privée de l'autorité : PKCS#8 clair, RSA, contrôlée. Une seule
    fonction l'ouvre, et `serveur.py` ne l'appelle que si la réémission est due.

    Tout écart lève ReemissionRefusee("cle-autorite") : fichier absent, bloc
    chiffré, bloc PKCS#1 (`RSA PRIVATE KEY`), clé qui n'est pas RSA, contrôle de
    cohérence en échec, clé de moins de 2 048 bits. Seul le format qu'écrit
    generer_autorite.py est accepté : la clé de l'autorité n'a pas à être lue
    sous une autre forme, et ce qu'on ne sait pas lire on ne le devine pas.
    """
    try:
        with open(chemin, encoding="ascii") as fichier:
            texte = fichier.read()
    except (OSError, UnicodeError):
        raise ReemissionRefusee("cle-autorite") from None
    der = der_unique(texte, "PRIVATE KEY", etape="cle-autorite")
    try:
        return _cle_depuis_pkcs8(der)
    except _ErreurDer:
        raise ReemissionRefusee("cle-autorite") from None


def _cle_depuis_pkcs8(der):
    """CleRSA lue dans un PrivateKeyInfo, ou _ErreurDer."""
    racine = _racine(der, _SEQUENCE)
    morceaux = _enfants(der, racine.debut, racine.fin)
    if len(morceaux) != 3:
        raise _ErreurDer("PKCS#8 : trois éléments attendus")
    version, algorithme, cle = morceaux
    if _entier_ou_zero(der, version) != 0:
        raise _ErreurDer("PKCS#8 : version 0 attendue")
    if algorithme.etiquette != _SEQUENCE or der[
            algorithme.debut_tlv:algorithme.fin] != _algorithme(OID_RSA):
        raise _ErreurDer("PKCS#8 : RSA attendu")
    if cle.etiquette != _OCTETS:
        raise _ErreurDer("PKCS#8 : clé en OCTET STRING attendue")
    interne = _contenu(der, cle)
    racine = _racine(interne, _SEQUENCE)
    morceaux = _enfants(interne, racine.debut, racine.fin)
    if len(morceaux) != 9:
        raise _ErreurDer("RSAPrivateKey : neuf entiers attendus")
    if _entier_ou_zero(interne, morceaux[0]) != 0:
        raise _ErreurDer("RSAPrivateKey : version 0 attendue")
    n, e, d, p, q, dp, dq, inverse = [
        _entier_ou_zero(interne, element) for element in morceaux[1:]]
    # Contrôles de cohérence : une clé tronquée ou trafiquée ne doit pas
    # atteindre l'exponentiation. Les seuls qui ne coûtent rien.
    if n != p * q or p <= 1 or q <= 1 or p == q:
        raise _ErreurDer("RSAPrivateKey : n != p·q")
    if n.bit_length() < BITS_MIN_CLE:
        raise _ErreurDer("RSAPrivateKey : clé trop courte")
    if e <= 1 or e % 2 == 0 or e >= n:
        raise _ErreurDer("RSAPrivateKey : exposant public invalide")
    if d <= 0 or d >= n or (e * d) % (p - 1) != 1 or (e * d) % (q - 1) != 1:
        raise _ErreurDer("RSAPrivateKey : exposant privé incohérent")
    del dp, dq, inverse, p, q
    return CleRSA(n, e, d)


def _entier_ou_zero(octets, element):
    """Comme `_entier`, mais le zéro est admis (versions)."""
    if element.etiquette != _ENTIER:
        raise _ErreurDer("entier attendu")
    if _contenu(octets, element) == b"\x00":
        return 0
    return _entier(octets, element)


# --------------------------------------------------------------------------
# Signature
# --------------------------------------------------------------------------

def _exponentiation_privee(x, d, n):
    """pow(x, d, n) : le SEUL point où l'exposant privé sert.

    C'est aussi le point d'injection des tests : ils y observent que `x` n'est
    jamais le message cadré (aveuglement), et y injectent une faute."""
    return pow(x, d, n)


def signer_pkcs1_sha256(cle, message, n_publique, e_publique,
                        aleatoire=secrets.randbelow):
    """Signature RSASSA-PKCS1-v1_5 / SHA-256 de `message`, sur autant d'octets
    que le module. Aveuglée, puis vérifiée avant d'être rendue.

    `n_publique` et `e_publique` viennent d'`autorite.crt`, JAMAIS de la clé
    privée : la vérification attrape ainsi une faute de calcul et une clé qui
    n'est pas celle de l'autorité installée sur la tablette. `aleatoire(borne)`
    rend un entier de [0, borne) ; r = 2 + aleatoire(n - 2) est donc dans
    [2, n - 1].
    """
    n, e, d = cle.n, cle.e, cle.d
    k = (n.bit_length() + 7) // 8
    if k < LONGUEUR_MIN_CLE:
        raise ReemissionRefusee("signature")
    t = _PREFIXE_DIGESTINFO_SHA256 + hashlib.sha256(message).digest()
    em = b"\x00\x01" + b"\xff" * (k - len(t) - 3) + b"\x00" + t
    m = int.from_bytes(em, "big")

    # Aveuglement : tirer r inversible, signer m·rᵉ, retirer r.
    for _ in range(ESSAIS_ALEATOIRE_MAX):
        r = 2 + aleatoire(n - 2)
        try:
            r_inverse = pow(r, -1, n)
        except ValueError:
            continue
        break
    else:
        raise ReemissionRefusee("signature")
    x = m * pow(r, e, n) % n
    s = _exponentiation_privee(x, d, n) * r_inverse % n

    # Vérification avant usage, avec la clé publique de l'AUTORITÉ.
    if pow(s, e_publique, n_publique) != m:
        raise ReemissionRefusee("signature")
    return s.to_bytes(k, "big")


# --------------------------------------------------------------------------
# Réémission
# --------------------------------------------------------------------------

def _debut_de_l_autorite(der_autorite, autorite):
    """La date de début de l'autorité, depuis son certificat déjà découpé. Lève
    _ErreurDer si la validité n'a pas exactement deux dates, ou si la première est
    illisible."""
    dates = _enfants(der_autorite, autorite.validite.debut, autorite.validite.fin)
    if len(dates) != 2:
        raise _ErreurDer("validité : deux dates attendues")
    return _lire_temps(der_autorite, dates[0])


def _controler_instant(maintenant, debut_autorite):
    """`maintenant` ramené en UTC à la seconde, ou ReemissionRefusee("horloge") s'il
    est sans fuseau ou antérieur au début de l'autorité. La seule définition de la
    règle : `reemettre` et `controler_horloge` passent par ici.

    Une horloge antérieure à l'autorité qui signe n'est pas une date : revenue à
    1970 ou à 2000 (pile du BIOS), elle donnerait un certificat expiré dès que
    l'heure est corrigée. Refusé, jamais signé. C'est `maintenant` qui est
    comparé, et non le début reculé d'un jour : une autorité toute neuve ne doit
    pas empêcher la première réémission d'un bac."""
    if maintenant.tzinfo is None or maintenant.utcoffset() is None:
        raise ReemissionRefusee("horloge")
    maintenant = maintenant.astimezone(datetime.timezone.utc).replace(microsecond=0)
    if maintenant < debut_autorite:
        raise ReemissionRefusee("horloge")
    return maintenant


def controler_horloge(der_autorite, maintenant):
    """Rend None si l'instant `maintenant` permet de réémettre sous cette autorité ;
    sinon lève ReemissionRefusee : `autorite` si `autorite.crt` ne se découpe pas ou
    n'a pas deux dates, `horloge` si l'instant est sans fuseau ou antérieur au début
    de l'autorité.

    Ne reçoit que le DER PUBLIC de l'autorité : l'appelant peut décider du refus sans
    avoir ouvert sa clé (C3-T3c, R1). Une pile de BIOS morte ne doit pas faire lire
    `autorite-cle.pem` quatre fois par jour pour rien."""
    try:
        debut_autorite = _debut_de_l_autorite(
            der_autorite, _decouper_certificat(der_autorite))
    except _ErreurDer:
        raise ReemissionRefusee("autorite") from None
    _controler_instant(maintenant, debut_autorite)


def reemettre(der_ancien, der_autorite, cle, maintenant, aleatoire=secrets.randbits,
              aveuglement=secrets.randbelow):
    """Le DER du certificat neuf, fabriqué depuis l'ancien.

    Recopiés de l'ancien TBS, PAR TRANCHES D'OCTETS et jamais réencodés :
    version, émetteur, sujet, SubjectPublicKeyInfo, identifiants uniques et
    extensions. D2 tient alors par construction (une réémission ne peut ni
    ajouter ni retirer une adresse), et une extension que ce code ne connaît pas
    passe intacte. Réécrits : le numéro de série, l'algorithme de signature (dans
    le TBS et dans l'enveloppe), la validité.

    Refus : `lecture` (l'ancien n'est pas un certificat exact), `autorite`
    (autorite.crt illisible, ou émetteur de l'ancien ≠ sujet de l'autorité, octet
    pour octet), `cle-autorite` ((n, e) d'autorite.crt ≠ (n, e) de la clé),
    `horloge` (instant sans fuseau, ou antérieur au début de l'autorité), `signature`.
    """
    try:
        ancien = _decouper_certificat(der_ancien)
    except _ErreurDer:
        raise ReemissionRefusee("lecture") from None
    try:
        autorite = _decouper_certificat(der_autorite)
        n_autorite, e_autorite = _cle_publique_rsa(der_autorite, autorite)
        debut_autorite = _debut_de_l_autorite(der_autorite, autorite)
    except _ErreurDer:
        raise ReemissionRefusee("autorite") from None
    if (der_ancien[ancien.emetteur.debut_tlv:ancien.emetteur.fin]
            != der_autorite[autorite.sujet.debut_tlv:autorite.sujet.fin]):
        raise ReemissionRefusee("autorite")
    if (n_autorite, e_autorite) != (cle.n, cle.e):
        raise ReemissionRefusee("cle-autorite")
    try:
        ancienne_serie = _entier(der_ancien, ancien.serie)
    except _ErreurDer:
        raise ReemissionRefusee("lecture") from None

    # Défense en profondeur (C3-T3c, D-C1) : `serveur.py` appelle déjà
    # `controler_horloge` AVANT d'ouvrir la clé de l'autorité ; un autre appelant de
    # `reemettre` reste protégé, et c'est la même règle, définie une seule fois.
    maintenant = _controler_instant(maintenant, debut_autorite)
    debut = maintenant - datetime.timedelta(days=JOURS_MARGE_DEBUT)
    fin = debut + datetime.timedelta(days=JOURS_CERTIFICAT_SERVEUR)

    for _ in range(ESSAIS_ALEATOIRE_MAX):
        serie = aleatoire(BITS_SERIE)
        if serie != 0 and serie != ancienne_serie:
            break
    else:
        raise ReemissionRefusee("inattendue")

    def tranche(element):
        return der_ancien[element.debut_tlv:element.fin]

    algorithme = _algorithme(OID_SHA256_RSA)
    tbs = _tlv(_SEQUENCE, b"".join(
        ([tranche(ancien.version)] if ancien.version is not None else [])
        + [_encoder_entier(serie), algorithme, tranche(ancien.emetteur),
           _tlv(_SEQUENCE, _encoder_temps(debut) + _encoder_temps(fin)),
           tranche(ancien.sujet), tranche(ancien.cle_publique)]
        + [tranche(element) for element in ancien.identifiants]
        + ([tranche(ancien.extensions)] if ancien.extensions is not None else [])))
    signature = signer_pkcs1_sha256(
        cle, tbs, n_autorite, e_autorite, aleatoire=aveuglement)
    return _tlv(_SEQUENCE, tbs + algorithme + _tlv(_BITS, b"\x00" + signature))


# --------------------------------------------------------------------------
# Oracle : le certificat neuf vu par OpenSSL
# --------------------------------------------------------------------------

def _transferer(source, destination):
    donnees = source.read()
    if donnees:
        destination.write(donnees)


def verifier_par_ssl(chemin_certificat, chemin_cle, chemin_autorite, fabrique,
                     der_attendu):
    """Une poignée de main TLS en mémoire, qui présente le certificat neuf à
    OpenSSL avant toute bascule. Rend None, ou lève ReemissionRefusee("verification").

    Le serveur est `fabrique(chemin_certificat, chemin_cle)` : `serveur.py` passe
    sa propre fabrique de contexte, celle du démarrage, de sorte que ce qui est
    éprouvé est ce qui sera servi (TLS 1.2 minimum, ALPN, appariement à la vraie
    `cle.pem`). Le client vérifie la chaîne contre `chemin_autorite`. Exigé : la
    négociation s'achève, ALPN vaut `http/1.1`, et le certificat présenté est
    OCTET POUR OCTET `der_attendu`.

    En mémoire (`MemoryBIO`) plutôt qu'en boucle locale : ni port, ni fil, ni
    socket à fermer. `check_hostname = False` est voulu : la couverture des noms
    est garantie par la recopie à l'octet des extensions, qui sont celles servies
    aujourd'hui. Limite : c'est le vérificateur d'OpenSSL, pas celui de Chrome.
    """
    try:
        contexte_serveur = fabrique(chemin_certificat, chemin_cle)
        contexte_client = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        contexte_client.check_hostname = False
        # verify_mode reste à CERT_REQUIRED, la valeur de PROTOCOL_TLS_CLIENT.
        contexte_client.load_verify_locations(cafile=chemin_autorite)
        contexte_client.set_alpn_protocols(["h2", "http/1.1"])
        client_entree, client_sortie = ssl.MemoryBIO(), ssl.MemoryBIO()
        serveur_entree, serveur_sortie = ssl.MemoryBIO(), ssl.MemoryBIO()
        client = contexte_client.wrap_bio(
            client_entree, client_sortie, server_side=False)
        serveur = contexte_serveur.wrap_bio(
            serveur_entree, serveur_sortie, server_side=True)
        client_fini = serveur_fini = False
        for _ in range(ALLERS_RETOURS_MAX):
            if not client_fini:
                try:
                    client.do_handshake()
                    client_fini = True
                except ssl.SSLWantReadError:
                    pass
            _transferer(client_sortie, serveur_entree)
            if not serveur_fini:
                try:
                    serveur.do_handshake()
                    serveur_fini = True
                except ssl.SSLWantReadError:
                    pass
            _transferer(serveur_sortie, client_entree)
            if client_fini and serveur_fini:
                break
        else:
            raise ReemissionRefusee("verification")
        if client.selected_alpn_protocol() != "http/1.1":
            raise ReemissionRefusee("verification")
        if client.getpeercert(binary_form=True) != der_attendu:
            raise ReemissionRefusee("verification")
    except ReemissionRefusee:
        raise
    except Exception:
        # ssl.SSLError, OSError, ValueError… : le texte n'en est jamais gardé.
        raise ReemissionRefusee("verification") from None
