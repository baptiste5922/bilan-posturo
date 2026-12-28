#!/usr/bin/env python3
"""
Contrôles et pose des droits de l'installateur du démarrage automatique (C3-T3b).

Ce module n'est lancé que par `installer-demarrage.ps1`, jamais par le serveur :

    python serveur\\installation.py controler --python <pythonw.exe>
    python serveur\\installation.py controler-poste --python <pythonw.exe>
    python serveur\\installation.py proteger-racine
    python serveur\\installation.py certificat --adresse <ip>
    python serveur\\installation.py sonder-depot
    python serveur\\installation.py sonder-sante --port <N>

Pourquoi il existe. La tâche planifiée exécute, sous SYSTEM, un `pythonw.exe` et
`serveur\\serveur.py`. Tant qu'un compte ordinaire peut modifier l'un de ces
fichiers, ou le Python lui-même, n'importe quel programme lancé dans la session
du praticien devient SYSTEM au redémarrage suivant, et peut détourner le
formulaire que le serveur sert. Le module juge les droits (analyseur pur), les
pose sur le dossier de l'application, puis les relit.

Six commandes, trois codes de sortie : 0 accepté, 1 refusé (un motif en
français, sur une ligne, jamais d'adresse IP), 2 usage.

- `controler` : LECTURE SEULE. Droits du Python et de ses parents, dossier des
  bilans, lecteur, port.
- `controler-poste` : LECTURE SEULE, sans `config.json` (C3-T3d1). Le Python et les
  parents de la racine, liens compris : l'étape 2 de `preparer-poste.ps1`, sur un
  poste où rien n'est encore configuré.
- `proteger-racine` : EFFET. Pose les droits du dossier de l'application, relit.
- `certificat` : EFFET (C3-T3d2). Fabrique l'autorité et le certificat du serveur par
  `generer_autorite.py`, avec les roues épinglées de `fournitures\\roues\\`, extraites dans
  un dossier de la racine déjà protégée, jamais dans %TEMP%, et effacées ensuite.
- `sonder-depot` : EFFET. Lancée par une tâche jetable, SOUS SYSTEM : seul
  SYSTEM sait ce que voit SYSTEM (un lecteur réseau de la session n'existe pas
  pour lui).
- `sonder-sante` : LECTURE SEULE. `GET /sante` jugé avec l'autorité du cabinet
  seule, nom d'hôte vérifié : prouve à la fois le service et le certificat.

Les commandes à effet (COMMANDES_A_EFFET) refusent hors de Windows et dans un
dépôt Git : on ne les lance jamais depuis le dépôt, dont la racine porte les
données réelles d'un cabinet.

Bibliothèque standard seule. Contrat : docs/contrats/C3-T3.md (tranche C3-T3b).
"""

import datetime
import hashlib
import http.client
import io
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import stat
import subprocess
import sys
import tempfile
import time
import zipfile
import zlib

# Le dossier du script en tête de sys.path, explicitement (comme maj.py) : le
# module voisin se charge d'ici, quel que soit le dossier courant.
DOSSIER_SCRIPT = os.path.dirname(os.path.abspath(__file__))
if not sys.path or sys.path[0] != DOSSIER_SCRIPT:
    sys.path.insert(0, DOSSIER_SCRIPT)

import serveur  # noqa: E402

# Comme serveur.py : la racine est le parent du dossier du script.
RACINE = os.path.dirname(DOSSIER_SCRIPT)

COMMANDES_A_EFFET = ("proteger-racine", "sonder-depot", "certificat")
COMMANDES_EN_LECTURE = ("controler", "controler-poste", "sonder-sante")

# Bornes. 16 Mio : un Python complet pèse ~1,4 Mio de droits (relevé en CI, C3-T3b,
# étape 1) ; au-delà on ne sait plus ce qu'on lit, et on refuse.
LIMITE_SORTIE_ARBRE = 16 * 1024 * 1024
DELAI_ICACLS = 300
DELAI_SANTE = 30
PAUSE_SANTE = 0.5
DELAI_UNE_SONDE_SANTE = 5

DRIVE_NO_ROOT_DIR = 1
DRIVE_REMOTE = 4
ATTRIBUT_POINT_DE_REPRISE = 0x400


class Refus(Exception):
    """Un refus motivé : le message tient sur une ligne et nomme le geste attendu."""


class DroitsIllisibles(ValueError):
    """Un descripteur de droits que l'analyseur ne sait pas juger : on refuse (échoue fermé)."""


def est_windows():
    return os.name == "nt"


# --------------------------------------------------------------------------
# Analyse des droits (pure : aucun appel au système)
# --------------------------------------------------------------------------

# Relevé en CI le 10 décembre 2026 : icacls /save écrit, pour chaque élément, une
# ligne de nom puis une ligne `D:...` (la liste des droits, parfois suivie d'un
# `S:...` qu'on ignore), et la racine d'un volume porte un nom vide.

# Comptes sûrs : ceux qui peuvent déjà tout faire. `CO` (propriétaire créateur) ne
# donne rien à qui ne peut pas déjà créer. TrustedInstaller propriétaire de
# `C:\Program Files`.
SID_TRUSTED_INSTALLER = (
    "S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464")
COMPTES_SURS = frozenset({
    "SY", serveur.SID_SYSTEME,
    "BA", serveur.SID_ADMINISTRATEURS,
    "CO", "S-1-3-0",
    SID_TRUSTED_INSTALLER})
# Un propriétaire réécrit les droits à sa guise : il doit être sûr lui-même. CO
# n'est pas un propriétaire possible.
PROPRIETAIRES_SURS = frozenset({
    serveur.SID_SYSTEME, serveur.SID_ADMINISTRATEURS, SID_TRUSTED_INSTALLER})

# Table du SDDL, lue comme des valeurs numériques de droits sur un FICHIER (DC vaut
# FILE_WRITE_DATA, LC FILE_APPEND_DATA, DT FILE_DELETE_CHILD…) : on juge des droits,
# pas des noms.
DROITS_LETTRES = {
    "GA": 0x10000000, "GR": 0x80000000, "GW": 0x40000000, "GX": 0x20000000,
    "RC": 0x00020000, "SD": 0x00010000, "WD": 0x00040000, "WO": 0x00080000,
    "CC": 0x1, "DC": 0x2, "LC": 0x4, "SW": 0x8, "RP": 0x10, "WP": 0x20,
    "DT": 0x40, "LO": 0x80, "CR": 0x100,
    "FA": 0x001F01FF, "FR": 0x00120089, "FW": 0x00120116, "FX": 0x001200A0,
}
DRAPEAUX_AUTORISES = frozenset({"OI", "CI", "NP", "IO", "ID", "SA", "FA"})

_DELETE = 0x10000
_WRITE_DAC = 0x40000
_WRITE_OWNER = 0x80000
_GENERIC_WRITE = 0x40000000
_GENERIC_ALL = 0x10000000
# Écrire dans un arbre : FILE_WRITE_DATA, FILE_APPEND_DATA, FILE_WRITE_EA,
# FILE_DELETE_CHILD, FILE_WRITE_ATTRIBUTES, DELETE, WRITE_DAC, WRITE_OWNER et les
# deux droits génériques qui les contiennent.
MASQUE_ECRITURE_ARBRE = (0x2 | 0x4 | 0x10 | 0x40 | 0x100 | _DELETE | _WRITE_DAC
                         | _WRITE_OWNER | _GENERIC_WRITE | _GENERIC_ALL)
# Déplacer ou reprendre un dossier dont on n'est pas le contenu : seuls ces droits,
# posés sur son PARENT, le permettent. Créer un dossier sous `C:\` ne permet pas de
# déplacer `C:\BilanPosturo`.
# Le même, pour la racine d'un VOLUME : elle ne se renomme pas.
MASQUE_ECRITURE_VOLUME = (0x40 | _WRITE_DAC | _WRITE_OWNER | _GENERIC_ALL)
# Un ancêtre intermédiaire se renomme aussi par DELETE sur lui-même (C3-T3b, audit :
# un `M` hérité, 0x1301bf, contient DELETE sans FILE_DELETE_CHILD) : qui le renomme
# peut recréer en dessous un dossier qu'il maîtrise.
MASQUE_ECRITURE_PARENT = MASQUE_ECRITURE_VOLUME | _DELETE
# Le parent IMMÉDIAT du dossier de pythonw.exe : Python y lit `pyvenv.cfg`, dont la
# clé `home` déplace la bibliothèque standard. Créer un fichier suffit.
_AJOUT_PARENT_IMMEDIAT = 0x2 | _GENERIC_WRITE

_ACE = re.compile(r"\(([^()]*)\)")
_DACL = re.compile(r"D:([A-Z_]*)((?:\([^()]*\))*)(S:.*)?\Z", re.DOTALL)


def masque_de_droits(texte):
    """La valeur numérique des droits d'une entrée : hexadécimal (`0x1301bf`),
    décimal, ou lettres du SDDL (`FA`, `SDGXGWGR`). DroitsIllisibles sinon."""
    texte = texte.strip()
    if re.fullmatch(r"0[xX][0-9a-fA-F]+", texte):
        return int(texte, 16)
    if re.fullmatch(r"[0-9]+", texte):
        return int(texte, 10)
    if texte and len(texte) % 2 == 0 and re.fullmatch(r"[A-Z]+", texte):
        masque = 0
        for i in range(0, len(texte), 2):
            lettres = texte[i:i + 2]
            if lettres not in DROITS_LETTRES:
                raise DroitsIllisibles("droits inconnus : " + lettres)
            masque |= DROITS_LETTRES[lettres]
        return masque
    raise DroitsIllisibles("droits illisibles : " + texte)


def entrees_de_droits(sddl):
    """Les entrées autorisantes ou refusantes d'un SDDL : liste de
    (type, drapeaux, masque, compte), dans l'ordre. DroitsIllisibles si la forme
    sort de ce que l'analyseur connaît : un type d'entrée inconnu (objet,
    conditionnel), un drapeau inconnu, une liste de droits absente."""
    correspondance = _DACL.match(sddl.strip())
    if correspondance is None:
        raise DroitsIllisibles("pas de liste de droits (DACL) lisible")
    if "NO_ACCESS_CONTROL" in correspondance.group(1):
        raise DroitsIllisibles("liste de droits absente (accès sans contrôle)")
    entrees = []
    for ace in _ACE.findall(correspondance.group(2)):
        champs = ace.split(";")
        if len(champs) != 6:
            raise DroitsIllisibles("entrée de droits inattendue : " + ace)
        type_ace, drapeaux, droits, _, _, compte = champs
        if type_ace not in ("A", "D"):
            raise DroitsIllisibles("type d'entrée inconnu : " + type_ace)
        if len(drapeaux) % 2:
            raise DroitsIllisibles("drapeaux illisibles : " + drapeaux)
        lus = frozenset(drapeaux[i:i + 2] for i in range(0, len(drapeaux), 2))
        if not lus <= DRAPEAUX_AUTORISES:
            raise DroitsIllisibles("drapeaux inconnus : " + drapeaux)
        if not compte:
            raise DroitsIllisibles("entrée sans compte : " + ace)
        entrees.append((type_ace, lus, masque_de_droits(droits), compte))
    return entrees


def compte_est_sur(compte):
    return compte.upper() in COMPTES_SURS


def droits_en_trop(sddl, portee, immediat=False):
    """La liste triée des (compte, droits) qui permettent à un compte NON sûr :
    d'écrire dans l'arbre (`portee="arbre"`), ou de déplacer et reprendre
    l'élément (`portee="parent"`, à appliquer aux parents ; `"volume"` pour la
    racine d'un volume, qui ne se renomme pas). `immediat` ajoute, pour le parent
    direct de pythonw.exe, la création de fichier (`pyvenv.cfg`). `droits` s'écrit
    en hexadécimal, que le SDDL l'ait écrit en nombres ou en lettres.

    Les entrées de refus (`D`) ne sauvent rien et ne bloquent rien : seules les
    autorisations comptent. En portée « parent », les entrées « héritage
    seulement » (`IO`) sont ignorées ; en portée « arbre », elles comptent, car
    elles s'appliqueront à tout ce qui sera créé. Échoue fermé : DroitsIllisibles
    sur tout ce qui n'est pas reconnu."""
    if portee == "arbre":
        masque_critique = MASQUE_ECRITURE_ARBRE
    elif portee == "parent":
        masque_critique = MASQUE_ECRITURE_PARENT
    elif portee == "volume":
        masque_critique = MASQUE_ECRITURE_VOLUME
    else:
        raise ValueError("portée inconnue : " + repr(portee))
    if immediat and portee != "arbre":
        masque_critique |= _AJOUT_PARENT_IMMEDIAT
    trouves = set()
    for type_ace, drapeaux, masque, compte in entrees_de_droits(sddl):
        if type_ace != "A" or compte_est_sur(compte):
            continue
        if portee != "arbre" and "IO" in drapeaux:
            continue
        if masque & masque_critique:
            trouves.add((compte, "0x%x" % masque))
    return sorted(trouves)


def proprietaire_est_sur(sid):
    return sid.upper() in PROPRIETAIRES_SURS


_NOM_ABSENT = object()


def decouper_sortie_icacls(texte):
    """Les couples (nom, SDDL) que `icacls /save` a écrits, dans l'ordre.

    Chaque élément tient sur deux lignes : son nom (relatif au PARENT du dossier
    demandé, vide pour la racine d'un volume), puis `D:...`. Un nom sans droits, ou
    des droits sans nom, est refusé : un élément passé sous silence serait un
    élément jugé sûr sans l'avoir été. DroitsIllisibles sinon."""
    lignes = texte.replace("\r\n", "\n").split("\n")
    while lignes and lignes[-1] == "":
        lignes.pop()
    entrees = []
    nom = _NOM_ABSENT
    for ligne in lignes:
        if ligne.startswith("D:"):
            if nom is _NOM_ABSENT:
                raise DroitsIllisibles("des droits sans nom d'élément")
            entrees.append((nom, ligne))
            nom = _NOM_ABSENT
        else:
            if nom is not _NOM_ABSENT:
                raise DroitsIllisibles("un élément sans droits : " + nom)
            nom = ligne
    if nom is not _NOM_ABSENT:
        raise DroitsIllisibles("un élément sans droits : " + nom)
    if not entrees:
        raise DroitsIllisibles("aucun droit lu")
    return entrees


# --------------------------------------------------------------------------
# Lecture des droits sous Windows
# --------------------------------------------------------------------------

def lancer_icacls(arguments, delai=DELAI_ICACLS):
    """Lance icacls ; rend le code de sortie. Jamais de shell, jamais de nom de
    compte (ils se traduisent) : des SID."""
    resultat = subprocess.run(
        [serveur.chemin_systeme32("icacls.exe")] + list(arguments),
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, timeout=delai,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return resultat.returncode


def lire_droits_windows(chemin, recursif=False):
    """Les couples (nom, SDDL) de `chemin` (et de tout son arbre si `recursif`).
    OSError si icacls échoue ; DroitsIllisibles si sa sortie est démesurée ou
    illisible.

    Le fichier d'enregistrement naît dans un dossier temporaire PRIVÉ : le dossier
    jugé n'est peut-être pas de confiance, rien n'y est écrit ni lu à la place
    d'autre chose."""
    prive = tempfile.mkdtemp(prefix="bilan-droits-")
    try:
        fichier = os.path.join(prive, "droits.txt")
        arguments = [chemin, "/save", fichier]
        if recursif:
            arguments.append("/T")
        code = lancer_icacls(arguments)
        if code != 0:
            raise OSError("icacls /save a échoué (code %d)" % code)
        with open(fichier, "rb") as f:
            brut = f.read(LIMITE_SORTIE_ARBRE + 1)
        if len(brut) > LIMITE_SORTIE_ARBRE:
            raise DroitsIllisibles("sortie d'icacls démesurée")
        return decouper_sortie_icacls(serveur.decoder_sortie_icacls(brut))
    finally:
        shutil.rmtree(prive, ignore_errors=True)


# --------------------------------------------------------------------------
# Pose des droits d'un secret, en une seule opération (C3-T3e e3)
# --------------------------------------------------------------------------

# Propriétaire Administrateurs, liste protégée (aucun héritage), SYSTEM et Administrateurs seuls.
# `icacls` ne sait l'obtenir qu'en trois appels, dont `/reset`, qui rend pour un instant au fichier
# les droits hérités de la racine, lisible des utilisateurs : un secret déjà rempli y devenait
# lisible, et une clé neuve y naissait ouverte.
SDDL_SECRET = "O:BAG:BAD:P(A;;FA;;;SY)(A;;FA;;;BA)"


def _api_des_droits():
    """(ctypes, advapi32, kernel32, SECURITY_ATTRIBUTES), prototypes déclarés. Chargés à l'appel,
    jamais à l'import : le module s'importe aussi sous Linux et macOS."""
    import ctypes
    pointeur, mot, booleen = ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int

    class Attributs(ctypes.Structure):
        _fields_ = [("nLength", mot), ("lpSecurityDescriptor", pointeur),
                    ("bInheritHandle", booleen)]

    avance = ctypes.WinDLL("advapi32", use_last_error=True)
    noyau = ctypes.WinDLL("kernel32", use_last_error=True)
    avance.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
        ctypes.c_wchar_p, mot, ctypes.POINTER(pointeur), ctypes.POINTER(mot)]
    avance.ConvertStringSecurityDescriptorToSecurityDescriptorW.restype = booleen
    avance.GetSecurityDescriptorOwner.argtypes = [
        pointeur, ctypes.POINTER(pointeur), ctypes.POINTER(booleen)]
    avance.GetSecurityDescriptorOwner.restype = booleen
    avance.GetSecurityDescriptorDacl.argtypes = [
        pointeur, ctypes.POINTER(booleen), ctypes.POINTER(pointeur), ctypes.POINTER(booleen)]
    avance.GetSecurityDescriptorDacl.restype = booleen
    avance.SetNamedSecurityInfoW.argtypes = [
        ctypes.c_wchar_p, ctypes.c_int, mot, pointeur, pointeur, pointeur, pointeur]
    avance.SetNamedSecurityInfoW.restype = mot
    noyau.CreateFileW.argtypes = [
        ctypes.c_wchar_p, mot, mot, ctypes.POINTER(Attributs), mot, mot, pointeur]
    noyau.CreateFileW.restype = pointeur
    noyau.CloseHandle.argtypes = [pointeur]
    noyau.CloseHandle.restype = booleen
    noyau.LocalFree.argtypes = [pointeur]
    noyau.LocalFree.restype = pointeur
    return ctypes, avance, noyau, Attributs


def _echec_windows(fonction, code):
    # Le nom de l'appel et le code, jamais de chemin : le message finit dans un refus.
    return OSError("%s a échoué (code %d)" % (fonction, code))


def _descripteur_des_secrets(ctypes, avance):
    """Le descripteur binaire de SDDL_SECRET. Alloué par Windows : à rendre par LocalFree."""
    descripteur = ctypes.c_void_p()
    # SDDL_REVISION_1 = 1
    if not avance.ConvertStringSecurityDescriptorToSecurityDescriptorW(
            SDDL_SECRET, 1, ctypes.byref(descripteur), None):
        raise _echec_windows("ConvertStringSecurityDescriptorToSecurityDescriptorW",
                             ctypes.get_last_error())
    return descripteur


def creer_fichier_reserve(chemin):
    """Crée `chemin` VIDE, SDDL_SECRET posé À LA CRÉATION (`CreateFileW`) : il n'existe à aucun
    instant sous des droits hérités, et aucun programme ne peut l'avoir ouvert avant qu'il soit
    réservé. `CREATE_NEW` : un fichier déjà là est un échec, et un lien aussi, jamais suivi
    (FILE_FLAG_OPEN_REPARSE_POINT). OSError sinon."""
    ctypes, avance, noyau, Attributs = _api_des_droits()
    descripteur = _descripteur_des_secrets(ctypes, avance)
    try:
        attributs = Attributs(ctypes.sizeof(Attributs), descripteur, 0)
        # GENERIC_WRITE, aucun partage, CREATE_NEW = 1, NORMAL | OPEN_REPARSE_POINT.
        poignee = noyau.CreateFileW(chemin, _GENERIC_WRITE, 0, ctypes.byref(attributs), 1,
                                    0x80 | 0x00200000, None)
        # INVALID_HANDLE_VALUE vaut -1 sur la largeur d'un pointeur.
        if poignee is None or poignee == ctypes.c_void_p(-1).value:
            raise _echec_windows("CreateFileW", ctypes.get_last_error())
        noyau.CloseHandle(poignee)
    finally:
        noyau.LocalFree(descripteur)


def reserver_fichier(chemin):
    """Réserve un fichier EXISTANT : propriétaire, liste et protection en UN appel
    (`SetNamedSecurityInfoW`), sans instant où il retrouverait les droits hérités. L'appel suit un
    lien : `proteger_racine` les refuse tous avant. OSError sinon."""
    ctypes, avance, noyau, _ = _api_des_droits()
    descripteur = _descripteur_des_secrets(ctypes, avance)
    try:
        proprietaire, liste = ctypes.c_void_p(), ctypes.c_void_p()
        present, defaut = ctypes.c_int(), ctypes.c_int()
        if not avance.GetSecurityDescriptorOwner(
                descripteur, ctypes.byref(proprietaire), ctypes.byref(defaut)):
            raise _echec_windows("GetSecurityDescriptorOwner", ctypes.get_last_error())
        if not avance.GetSecurityDescriptorDacl(
                descripteur, ctypes.byref(present), ctypes.byref(liste), ctypes.byref(defaut)):
            raise _echec_windows("GetSecurityDescriptorDacl", ctypes.get_last_error())
        # Une liste absente donnerait tout à tous : on ne la pose jamais.
        if not present.value or not liste.value:
            raise _echec_windows("GetSecurityDescriptorDacl", 0)
        # SE_FILE_OBJECT = 1 ; OWNER (0x1), DACL (0x4) et PROTECTED_DACL (0x80000000).
        code = avance.SetNamedSecurityInfoW(
            chemin, 1, 0x1 | 0x4 | 0x80000000, proprietaire, None, liste, None)
        if code != 0:
            raise _echec_windows("SetNamedSecurityInfoW", code)
    finally:
        noyau.LocalFree(descripteur)


def _chemin_de_l_entree(demande, nom):
    """Le chemin complet d'une entrée de `icacls /save` : son nom est relatif au
    parent du dossier demandé ; la racine d'un volume a un nom vide."""
    demande = os.path.normpath(demande)
    if nom == "":
        return demande
    return os.path.join(os.path.dirname(demande), nom)


def defauts_de_droits(chemin, portee, recursif=False,
                      lire=None, proprietaire=None, immediat=False):
    """Les défauts (liste de phrases courtes, vide si tout va bien) des droits de
    `chemin` : un compte non sûr qui peut écrire ou déplacer, un propriétaire qui
    n'est pas sûr, des droits illisibles. Tout échec de lecture est un défaut."""
    lire = lire or lire_droits_windows
    proprietaire = proprietaire or serveur.proprietaire_windows
    defauts = []
    try:
        entrees = lire(chemin, recursif)
    except (OSError, ValueError, subprocess.SubprocessError) as erreur:
        return ["droits illisibles sous %s (%s)" % (os.path.basename(chemin) or chemin, erreur)]
    for nom, sddl in entrees:
        cible = _chemin_de_l_entree(chemin, nom)
        etiquette = os.path.basename(cible) or cible
        try:
            for compte, droits in droits_en_trop(sddl, portee, immediat):
                defauts.append("%s : %s peut écrire (droits %s)" % (etiquette, compte, droits))
        except DroitsIllisibles as erreur:
            defauts.append("%s : %s" % (etiquette, erreur))
        try:
            sid = proprietaire(cible)
        except OSError as erreur:
            defauts.append("%s : propriétaire illisible (%s)" % (etiquette, erreur))
        else:
            if not proprietaire_est_sur(sid):
                defauts.append("%s : propriétaire non sûr (%s)" % (etiquette, sid))
    return defauts


def parents_jusqu_au_volume(chemin):
    """Les parents de `chemin`, du plus proche à la racine du volume incluse."""
    parents = []
    courant = os.path.normpath(chemin)
    while True:
        parent = os.path.dirname(courant)
        if parent == courant or not parent:
            return parents
        parents.append(parent)
        courant = parent


def defauts_des_parents(chemin, immediat=False, lire=None, proprietaire=None):
    """Les défauts des parents de `chemin`, jusqu'à la racine du volume : un compte non
    sûr qui peut le renommer ou le reprendre, puis recréer en dessous ce que SYSTEM
    exécutera. `immediat` : le premier parent est celui de pythonw.exe."""
    defauts = []
    parents = parents_jusqu_au_volume(chemin)
    for rang, parent in enumerate(parents):
        portee = "volume" if rang == len(parents) - 1 else "parent"
        defauts += defauts_de_droits(parent, portee, False, lire, proprietaire,
                                     immediat=immediat and rang == 0)
    return defauts


def _est_un_lien(info):
    """`info` (un `lstat`) est-il un lien symbolique, une jonction ou un point de montage ?
    Le seul prédicat du module : le corriger ici le corrige partout."""
    return bool(stat.S_ISLNK(info.st_mode)
                or getattr(info, "st_file_attributes", 0) & ATTRIBUT_POINT_DE_REPRISE)


def liens_dans_le_chemin(chemin):
    """Les éléments du chemin (lui-même compris) qui sont un lien symbolique, une
    jonction ou un point de montage. Le chemin que SYSTEM suivra doit être celui
    que l'on a jugé : un lien retargetable par un compte ordinaire le détournerait."""
    trouves = []
    courant = os.path.normpath(chemin)
    while True:
        try:
            info = os.lstat(courant)
        except OSError:
            info = None
        if info is not None and _est_un_lien(info):
            trouves.append(courant)
        parent = os.path.dirname(courant)
        if parent == courant:
            return trouves
        courant = parent


# --------------------------------------------------------------------------
# Dossier des bilans, lecteur, port
# --------------------------------------------------------------------------

def nom_de_la_config():
    """Le nom du fichier de configuration, lu dans le serveur (`serveur.CONFIG` est un
    chemin complet) : le recopier ici laisserait un jour le vrai lisible par tous."""
    return os.path.basename(serveur.CONFIG)


def lire_config(racine):
    """config.json de `racine`, complété des défauts du serveur. Refus si absent,
    illisible, ou si une clé dont dépendent les contrôles n'a pas la bonne forme."""
    chemin = os.path.join(racine, nom_de_la_config())
    try:
        with open(chemin, encoding="utf-8") as f:
            brut = json.load(f)
    except (OSError, ValueError):
        raise Refus("config.json est absent ou illisible : définir d'abord le mot de passe "
                    "(python serveur\\serveur.py --config).")
    if not isinstance(brut, dict):
        raise Refus("config.json n'est pas un objet JSON.")
    config = dict(serveur.CONFIG_DEFAUT)
    config.update(brut)
    port = config["port"]
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        raise Refus("Le port de config.json n'est pas un nombre entre 1 et 65535.")
    for cle in ("dossier_pdf", "cle_privee"):
        if not isinstance(config[cle], str) or not config[cle].strip():
            raise Refus("%s de config.json n'est pas un chemin." % cle)
    return config


def refuser_racine_web(racine, config):
    """Refus du serveur lui-même (C6-T7), jugé AVANT toute création : le dossier des
    bilans ne se trouve ni dans le dossier servi à la tablette, ni autour du cabinet."""
    dossier_pdf = serveur.resoudre_dossier_pdf(config, racine)
    motif = serveur.motif_refus_racine_web(
        os.path.join(racine, "formulaire"), racine, dossier_pdf)
    if motif == "dossier-pdf":
        raise Refus("Le dossier des bilans (dossier_pdf) se trouve dans le dossier "
                    "formulaire, servi à la tablette : choisir un dossier_pdf hors de formulaire.")
    if motif == "racine-cabinet":
        raise Refus("Le dossier formulaire englobe le dossier de l'application "
                    "(lien ou jonction) : vérifier l'installation.")
    if motif == "indetermine" and dossier_pdf.replace("/", "\\").startswith("\\\\"):
        # Un partage injoignable de ce poste : `realpath` y échoue sous 3.9. Il ne peut
        # pas être sous formulaire\\ ; la sonde sous SYSTEM en juge l'accès, et le serveur
        # refuserait de démarrer s'il englobait le cabinet (jamais de repli en silence).
        return dossier_pdf
    if motif:
        raise Refus("Impossible de vérifier l'emplacement du dossier formulaire : "
                    "vérifier les droits sur le dossier d'installation.")
    return dossier_pdf


def type_de_lecteur(racine_de_lecteur):
    """Le résultat de GetDriveTypeW : 1 pour une lettre sans volume, 4 pour un lecteur
    réseau. Isolé pour que les tests le simulent."""
    import ctypes
    noyau = ctypes.WinDLL("kernel32", use_last_error=True)
    noyau.GetDriveTypeW.argtypes = [ctypes.c_wchar_p]
    noyau.GetDriveTypeW.restype = ctypes.c_uint
    return noyau.GetDriveTypeW(racine_de_lecteur)


def controler_lecteur(dossier_pdf, lecteur=None):
    """Refuse un dossier des bilans sur une lettre de lecteur inexistante ou
    réseau : le lecteur réseau d'une session n'existe pas pour la tâche SYSTEM. Un
    chemin UNC, lui, est accessible au compte machine : la sonde en juge."""
    lecteur = lecteur or type_de_lecteur
    chemin = os.path.normpath(dossier_pdf)
    if chemin.startswith("\\\\"):
        return
    unite = os.path.splitdrive(chemin)[0]
    if not unite:
        return
    genre = lecteur(unite + "\\")
    if genre in (DRIVE_NO_ROOT_DIR, DRIVE_REMOTE):
        raise Refus("Le dossier des bilans est sur le lecteur %s, qui n'existe pas ou est un "
                    "lecteur réseau : la tâche (SYSTEM) ne le verrait pas. Choisir un chemin "
                    "local ou UNC (\\\\serveur\\partage)." % unite)


def _liaison_possible(famille, port):
    """Une socket de cette famille peut-elle se lier au port, avec les options du
    serveur (pas de SO_REUSEADDR sous Windows, double pile en IPv6) ? Une famille
    absente de la machine n'a rien qui écoute : elle ne refuse rien."""
    try:
        prise = socket.socket(famille, socket.SOCK_STREAM)
    except OSError:
        return True
    try:
        if os.name != "nt":
            prise.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if famille == socket.AF_INET6:
            try:
                prise.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            except OSError:
                pass
        try:
            prise.bind(("", port))
        except OSError:
            return False
        return True
    finally:
        prise.close()


def port_est_libre(port):
    """Le port est-il libre pour le serveur ? On essaie les DEUX familles, sans repli,
    et tout refus de liaison compte : sous Windows, un repli en IPv4 a paru libre un
    port qu'un autre programme tenait déjà (relevé en CI, 10 décembre 2026).

    `ServeurBilan` est moins strict (C6-T13) : sous Windows, il refuse de démarrer sur
    `EADDRINUSE`, à l'essai IPv4 comme à la double pile, et garde le repli en IPv4 pour
    toute autre erreur."""
    return (_liaison_possible(socket.AF_INET6, port)
            and _liaison_possible(socket.AF_INET, port))


def une_sonde_de_sante(port, racine, delai=DELAI_UNE_SONDE_SANTE):
    """Un `GET /sante` jugé avec la seule autorité du cabinet, nom d'hôte vérifié.
    Rend (ok, motif) ; motif : "chaine" (le certificat n'est pas signé par l'autorité
    du cabinet ou ne porte pas ce nom), "silence" (rien n'écoute, ou rien ne répond),
    "reponse" (autre chose qu'un serveur du cabinet), "autorite" (autorite.crt
    absente ou illisible). Jamais de CERT_NONE, jamais de repli en clair."""
    cafile = os.path.join(racine, serveur.NOM_AUTORITE_CERT)
    try:
        contexte = ssl.create_default_context(cafile=cafile)
    except (OSError, ssl.SSLError):
        return False, "autorite"
    contexte.check_hostname = True
    contexte.verify_mode = ssl.CERT_REQUIRED
    connexion = http.client.HTTPSConnection(
        "localhost", port, timeout=delai, context=contexte)
    try:
        connexion.request("GET", "/sante")
        reponse = connexion.getresponse()
        corps = reponse.read(1024)
        if reponse.status != 200:
            return False, "reponse"
        try:
            etat = json.loads(corps.decode("utf-8")).get("etat")
        except (ValueError, AttributeError):
            return False, "reponse"
        return (etat == "ok"), ("" if etat == "ok" else "reponse")
    except ssl.SSLCertVerificationError:
        return False, "chaine"
    except (OSError, http.client.HTTPException):
        return False, "silence"
    finally:
        connexion.close()


def controler_port(port, racine, libre=None, sonde=None):
    """Refuse un port tenu par un autre programme. Tenu par le serveur de cette
    installation (une réinstallation, serveur en marche), il est accepté : preuve
    par le certificat, signé par l'autorité de CE cabinet."""
    libre = libre or port_est_libre
    sonde = sonde or une_sonde_de_sante
    if libre(port):
        return
    ok, _ = sonde(port, racine)
    if not ok:
        raise Refus("Le port %d est tenu par un autre programme : le libérer, ou choisir un "
                    "autre port dans config.json (clé port) et dans le pare-feu." % port)


# --------------------------------------------------------------------------
# Commandes
# --------------------------------------------------------------------------

def controler_python(python, lire=None, proprietaire=None):
    """Le Python que SYSTEM exécutera : le dossier de pythonw.exe en entier, puis ses
    parents jusqu'à la racine du volume. Refus motivé, sinon rien."""
    conseil = ("Réinstaller Python « pour tous les utilisateurs » (installation "
               "personnalisée, case « Install Python for all users »), ou passer -Python "
               "<chemin de pythonw.exe>.")
    if os.path.basename(python).lower() != "pythonw.exe":
        raise Refus("-Python doit désigner pythonw.exe (reçu : %s)." % os.path.basename(python))
    # Un seul chemin, absolu, sert au contrôle ET à la tâche : un chemin relatif serait
    # jugé depuis le dossier de la console et exécuté depuis celui de la tâche.
    if not os.path.isabs(python):
        raise Refus("-Python doit être un chemin absolu (par exemple "
                    "C:\\Program Files\\Python313\\pythonw.exe).")
    python = os.path.normpath(python)
    # Avant toute lecture : l'alias du Store existe sur le disque comme un
    # raccourci, que SYSTEM ne sait pas suivre.
    if "\\windowsapps\\" in os.path.normpath(python).lower().replace("/", "\\") + "\\":
        raise Refus("Ce pythonw.exe est l'alias du Microsoft Store : SYSTEM ne peut pas "
                    "l'exécuter. " + conseil)
    if not os.path.isfile(python):
        raise Refus("pythonw.exe est introuvable à l'emplacement donné. " + conseil)
    liens = liens_dans_le_chemin(python)
    if liens:
        raise Refus("Le chemin de Python passe par un lien ou une jonction (%s) : donner le "
                    "chemin réel. %s" % (os.path.basename(liens[0]) or liens[0], conseil))
    dossier = os.path.dirname(python)
    # Un environnement virtuel déplace la bibliothèque standard et l'interpréteur de
    # base hors de l'arbre contrôlé : `pyvenv.cfg` se lit à côté de l'exécutable et
    # dans son dossier parent.
    for emplacement in (dossier, os.path.dirname(dossier)):
        if os.path.exists(os.path.join(emplacement, "pyvenv.cfg")):
            raise Refus("Ce pythonw.exe appartient à un environnement virtuel (pyvenv.cfg) : "
                        "donner le pythonw.exe de l'installation de base. " + conseil)
    defauts = defauts_de_droits(dossier, "arbre", recursif=True,
                                lire=lire, proprietaire=proprietaire)
    defauts += defauts_des_parents(dossier, True, lire, proprietaire)
    if defauts:
        raise Refus("Un compte ordinaire pourrait modifier ce que la tâche SYSTEM exécute (%s). %s"
                    % (" ; ".join(defauts[:3]) + (" ; …" if len(defauts) > 3 else ""), conseil))


def controler_parents_de_la_racine(racine, lire=None, proprietaire=None):
    """Le dossier de l'application n'est accepté que si aucun de ses parents, jusqu'à la
    racine du volume, ne permet à un compte ordinaire de le renommer ou de le reprendre :
    sinon un programme de sa session en poserait un autre à la place, que SYSTEM
    exécuterait au redémarrage (C3-T3b, audit : un paquet extrait sous Téléchargements)."""
    # C3-T3d1, F2 : les droits ne se jugent que sur le chemin RÉEL. Un lien, une jonction ou un
    # point de montage dans un ancêtre se retarget par un compte ordinaire et détourne ce que
    # SYSTEM exécutera ; avant toute lecture de droits, qui jugeraient la cible et non le lien.
    liens = liens_dans_le_chemin(os.path.abspath(racine))
    if liens:
        raise Refus(
            "Le dossier de l'application passe par un lien ou une jonction (%s) : l'installer "
            "par son chemin réel, à la racine d'un disque, par exemple C:\\BilanPosturo, puis "
            "relancer l'installateur depuis là." % (os.path.basename(liens[0]) or liens[0]))
    defauts = defauts_des_parents(os.path.abspath(racine), False, lire, proprietaire)
    if defauts:
        raise Refus(
            "Le dossier de l'application (%s) est sous un dossier que des comptes ordinaires "
            "peuvent modifier (%s) : un programme de leur session pourrait le renommer et en "
            "poser un autre, que SYSTEM exécuterait. Le placer à la racine d'un disque, par "
            "exemple C:\\BilanPosturo, puis relancer l'installateur depuis là."
            % (os.path.basename(os.path.normpath(racine)),
               " ; ".join(defauts[:3]) + (" ; …" if len(defauts) > 3 else "")))


def controler(python, racine=RACINE):
    """Tous les contrôles préalables, en lecture seule. Lève Refus au premier échec."""
    if not est_windows():
        raise Refus("Ce contrôle ne s'exécute que sous Windows.")
    config = lire_config(racine)
    controler_python(python)
    controler_parents_de_la_racine(racine)
    dossier_pdf = refuser_racine_web(racine, config)
    controler_lecteur(dossier_pdf)
    controler_port(config["port"], racine)
    return config


def controler_poste(python, racine=RACINE):
    """Le contrôle de `preparer-poste.ps1` (étape 2), sur un poste qui n'a encore ni
    `config.json`, ni clés : le Python que SYSTEM exécutera, puis les parents de la racine
    (liens compris, F2). Lecture seule. Lève Refus au premier échec."""
    if not est_windows():
        raise Refus("Ce contrôle ne s'exécute que sous Windows.")
    controler_python(python)
    controler_parents_de_la_racine(racine)


def refuser_hors_cabinet(racine=RACINE):
    """Les commandes à effet ne se lancent ni hors de Windows, ni depuis un dépôt Git :
    la racine d'un dépôt porte les données réelles d'un cabinet."""
    if not est_windows():
        raise Refus("Cette commande ne s'exécute que sous Windows, sur le PC du cabinet.")
    if os.path.lexists(os.path.join(racine, ".git")):
        raise Refus("Cette commande ne se lance jamais depuis un dépôt Git : "
                    "elle modifie les droits du dossier.")


def _a_un_lien(chemin):
    return _est_un_lien(os.lstat(chemin))


def _sid(sid):
    # `*` : icacls lit un SID plutôt qu'un nom, qui se traduit selon la langue.
    return "*" + sid


SID_UTILISATEURS = "S-1-5-32-545"


def dossier_des_bilans_sous_la_racine(racine, dossier_pdf):
    """Le dossier des bilans s'il est STRICTEMENT sous la racine, sinon None. Il ne
    peut être ni la racine, ni sous serveur\\ ou mise-a-jour\\ : y donner la
    modification aux utilisateurs ouvrirait ce que la tâche exécute."""
    racine_n = serveur.forme_comparable(racine)
    bilans_n = serveur.forme_comparable(dossier_pdf)
    if bilans_n == racine_n or not serveur.chemin_contient(racine_n, bilans_n):
        return None
    for interdit in ("serveur", "mise-a-jour"):
        if serveur.chemin_contient(serveur.forme_comparable(os.path.join(racine, interdit)),
                                   bilans_n):
            raise Refus("Le dossier des bilans ne peut pas se trouver dans %s : choisir un "
                        "dossier_pdf ailleurs." % interdit)
    return dossier_pdf


def fichiers_secrets(racine, config):
    """Les fichiers que SYSTEM et les administrateurs seuls peuvent lire : la
    configuration (empreinte du mot de passe), la clé privée du serveur, la clé de
    l'autorité. Les noms viennent du serveur, jamais recopiés ici. Un fichier absent
    n'est pas listé ; une clé privée placée hors de la racine n'est pas de notre ressort."""
    noms = [nom_de_la_config(), config["cle_privee"], serveur.NOM_AUTORITE_CLE]
    racine_n = serveur.forme_comparable(racine)
    retenus = []
    for nom in noms:
        chemin = nom if os.path.isabs(nom) else os.path.join(racine, nom)
        if serveur.chemin_contient(racine_n, serveur.forme_comparable(chemin)) \
                and os.path.lexists(chemin) and chemin not in retenus:
            retenus.append(chemin)
    return retenus


def defauts_de_reservation(fichier, lire=None):
    """Les constats qui disent qu'un secret n'est pas réservé à SYSTEM et aux administrateurs,
    LECTURE comprise : `defauts_de_droits` ne juge que l'écriture et le propriétaire. Échoue
    fermé : des droits illisibles sont un constat."""
    lire = lire or lire_droits_windows
    constats = []
    try:
        for _, sddl in lire(fichier, False):
            protege, motif = serveur.sddl_est_protege(sddl)
            if not protege:
                constats.append("%s : n'est pas réservé à SYSTEM et aux administrateurs (%s)"
                                % (os.path.basename(fichier), motif))
    except (OSError, ValueError, subprocess.SubprocessError) as erreur:
        # Sans chemin : une expiration répète la commande, une erreur système nomme son fichier.
        motif = (erreur.__class__.__name__ if isinstance(erreur, subprocess.SubprocessError)
                 else getattr(erreur, "strerror", None) or erreur)
        constats.append("%s : droits illisibles (%s)" % (os.path.basename(fichier), motif))
    return constats


def plan_de_protection(racine, fichiers_racine, bilans, fournitures=None):
    """Les appels à icacls, dans l'ordre. Pure : rend des listes d'arguments.

    La racine d'abord, JAMAIS en récursif : `mise-a-jour\\` est protégé par maj.py et
    une remise à zéro récursive le rendrait « non de confiance » (maj.py le viderait,
    sauvegarde de retour arrière comprise). Remise à zéro de la racine seule avant la
    coupure de l'héritage : sur un dossier neuf, Windows y a posé une entrée explicite
    pour son CRÉATEUR (`OW`, `LA` ou un SID, avec tous les droits) que `/inheritance:r`
    ne retire pas, et la relecture refuserait (relevé en CI, 10 décembre 2026) ; seul
    `/reset` la fait disparaître. Puis serveur\\ et formulaire\\, remis à zéro (ils
    héritent alors de la racine), les fichiers de la racine un à un, enfin le dossier des
    bilans. `fournitures` (C3-T3d2) : s'il existe, remis à zéro comme `serveur\\` ; `certificat` y
    lit les roues qu'il exécute en administrateur.

    Les secrets n'y sont pas (C3-T3e e3) : `proteger_racine` les réserve AVANT ce plan, en une
    opération (`reserver_fichier`), et `fichiers_racine` ne doit pas les contenir."""
    systeme, admins = _sid(serveur.SID_SYSTEME), _sid(serveur.SID_ADMINISTRATEURS)
    utilisateurs = _sid(SID_UTILISATEURS)
    plan = [
        [racine, "/reset"],
        [racine, "/inheritance:r", "/grant:r",
         systeme + ":(OI)(CI)F", admins + ":(OI)(CI)F", utilisateurs + ":(OI)(CI)RX"],
        [racine, "/setowner", admins],
    ]
    for sous_dossier in ("serveur", "formulaire"):
        chemin = os.path.join(racine, sous_dossier)
        plan.append([chemin, "/reset", "/T", "/Q"])
        plan.append([chemin, "/setowner", admins, "/T", "/Q"])
    if fournitures:
        plan.append([fournitures, "/reset", "/T", "/Q"])
        plan.append([fournitures, "/setowner", admins, "/T", "/Q"])
    for fichier in fichiers_racine:
        plan.append([fichier, "/reset"])
        plan.append([fichier, "/setowner", admins])
    if bilans:
        # Le praticien garde sur ses PDF le geste qu'il a aujourd'hui ; SYSTEM n'y
        # exécute rien.
        plan.append([bilans, "/grant", utilisateurs + ":(OI)(CI)M"])
    return plan


def proteger_racine(racine=RACINE, lancer=None, lire=None, proprietaire=None, reserver=None):
    """Pose les droits du dossier de l'application, puis relit tout : refuse si un
    compte non sûr peut encore écrire. Rend le nombre d'opérations. Lève Refus."""
    refuser_hors_cabinet(racine)
    lancer = lancer or lancer_icacls
    reserver = reserver or reserver_fichier
    config = lire_config(racine)
    # Avant le moindre effet, même si `controler` a déjà passé : la commande se lance seule.
    controler_parents_de_la_racine(racine, lire, proprietaire)
    dossier_pdf = refuser_racine_web(racine, config)
    bilans = dossier_des_bilans_sous_la_racine(racine, dossier_pdf)

    # Un lien posé avant nous ferait suivre icacls ailleurs : refus net.
    parcourus = [racine]
    for sous_dossier in ("serveur", "formulaire"):
        base = os.path.join(racine, sous_dossier)
        if not os.path.isdir(base):
            raise Refus("Le dossier %s est introuvable dans le dossier de l'application."
                        % sous_dossier)
        for dossier, sous_dossiers, fichiers in os.walk(base):
            parcourus.append(dossier)
            parcourus.extend(os.path.join(dossier, nom) for nom in sous_dossiers + fichiers)
    # `fournitures\\` (C3-T3d2) : absent du paquet d'un cabinet déjà installé, présent sur un poste
    # nu, où `certificat` y lit et exécute en administrateur. Un lien de ce nom reste refusé plus
    # bas, comme tout lien de la racine.
    fournitures = os.path.join(racine, DOSSIER_DES_FOURNITURES)
    if os.path.isdir(fournitures) and not _a_un_lien(fournitures):
        for dossier, sous_dossiers, fichiers in os.walk(fournitures):
            parcourus.append(dossier)
            parcourus.extend(os.path.join(dossier, nom) for nom in sous_dossiers + fichiers)
    else:
        fournitures = None
    fichiers_racine = []
    for entree in sorted(os.listdir(racine)):
        chemin = os.path.join(racine, entree)
        if os.path.isdir(chemin) and not _a_un_lien(chemin):
            continue
        fichiers_racine.append(chemin)
    parcourus.extend(fichiers_racine)
    for chemin in parcourus:
        if _a_un_lien(chemin):
            raise Refus("%s est un lien ou une jonction : le retirer avant l'installation."
                        % os.path.relpath(chemin, racine))
    secrets_ = fichiers_secrets(racine, config)
    for fichier in secrets_:
        # `reserver_fichier` suit un lien, et un secret peut vivre dans un sous-dossier que les
        # parcours ci-dessus ne visitent pas.
        if liens_dans_le_chemin(fichier):
            raise Refus("%s passe par un lien ou une jonction : le retirer avant l'installation."
                        % os.path.basename(fichier))
        # Le `/reset /T` de ces dossiers rouvrirait un secret réservé avant lui.
        for sous_dossier in ("serveur", "formulaire", DOSSIER_DES_FOURNITURES):
            if serveur.chemin_contient(
                    serveur.forme_comparable(os.path.join(racine, sous_dossier)),
                    serveur.forme_comparable(fichier)):
                raise Refus("%s est rangé dans %s, dont les droits sont remis à zéro : le placer "
                            "à la racine du dossier de l'application et corriger config.json."
                            % (os.path.basename(fichier), sous_dossier))
        # Un second nom du même fichier (lien dur) n'est ni un lien ni une jonction : le `/reset`
        # posé sur ce nom rendrait au secret, déjà réservé, les droits hérités de la racine.
        try:
            noms = os.stat(fichier).st_nlink
        except OSError:
            raise Refus("%s ne peut pas être examiné : vérifier les droits sur ce fichier."
                        % os.path.basename(fichier))
        if noms > 1:
            raise Refus("%s porte un second nom (lien dur), qui le rouvrirait après sa "
                        "réservation : en console administrateur, fsutil hardlink list <fichier> "
                        "donne ses noms ; supprimer les autres, puis relancer l'installateur."
                        % os.path.basename(fichier))

    if bilans:
        os.makedirs(bilans, exist_ok=True)
    # Sur les formes comparables : un secret désigné autrement dans config.json (`./cle.pem`, une
    # autre casse) passerait pour un fichier ordinaire et serait remis à zéro après sa réservation.
    formes_des_secrets = {serveur.forme_comparable(f) for f in secrets_}
    ordinaires = [f for f in fichiers_racine
                  if serveur.forme_comparable(f) not in formes_des_secrets]
    plan = plan_de_protection(racine, ordinaires, bilans, fournitures)
    # Dès la première commande, un refus laisse des droits à moitié posés : il le dit, et
    # dit comment revenir en arrière (la racine restreinte gêne `demarrer-serveur.bat`).
    retour = (" Les droits du dossier de l'application ont été modifiés avant ce refus. "
              "Pour revenir en arrière : console administrateur, icacls <dossier> "
              "/inheritance:e, puis icacls <fichier> /reset sur config.json et sur les clés, "
              "réservés en premier (cela rouvre la faille tant que l'installation n'a pas "
              "abouti : relancer l'installateur dès que la cause est levée).")
    # Les secrets D'ABORD : réservés et protégés, ils n'héritent plus de ce que la racine va
    # donner aux utilisateurs.
    for rang, fichier in enumerate(secrets_):
        try:
            reserver(fichier)
        except OSError as erreur:
            # Au premier, rien n'a été posé : conseiller un `/reset` rouvrirait des secrets qu'une
            # installation précédente avait réservés.
            suite = retour if rang else (" Rien d'autre n'a été modifié : relancer "
                                         "l'installateur dès que la cause est levée.")
            raise Refus("Les droits de %s n'ont pas pu être posés : %s.%s"
                        % (os.path.basename(fichier), erreur, suite))
    for arguments in plan:
        cible = "la racine" if arguments[0] == racine else os.path.relpath(arguments[0], racine)
        # Une expiration ou un icacls introuvable après le premier effet doit sortir par le
        # même message que le reste, pas par une trace Python sans retour arrière.
        try:
            code = lancer(arguments)
        except (OSError, subprocess.SubprocessError) as erreur:
            raise Refus("icacls n'a pas pu être exécuté sur %s (%s).%s"
                        % (cible, erreur.__class__.__name__, retour))
        if code != 0:
            raise Refus("icacls a échoué (code %d) sur %s.%s" % (code, cible, retour))

    # Relecture : ce que Windows a retenu, pas ce que nous avons demandé.
    constats = defauts_de_droits(racine, "arbre", False, lire, proprietaire)
    for fichier in ordinaires + secrets_:
        constats += defauts_de_droits(fichier, "arbre", False, lire, proprietaire)
    for sous_dossier in ("serveur", "formulaire"):
        constats += defauts_de_droits(os.path.join(racine, sous_dossier), "arbre", True,
                                      lire, proprietaire)
    if fournitures:
        constats += defauts_de_droits(fournitures, "arbre", True, lire, proprietaire)
    for fichier in secrets_:
        constats += defauts_de_reservation(fichier, lire)
    if constats:
        raise Refus("Les droits posés ne sont pas ceux attendus (%s%s).%s"
                    % (" ; ".join(constats[:3]), " ; …" if len(constats) > 3 else "", retour))
    return len(secrets_) + len(plan)


# --------------------------------------------------------------------------
# Le certificat du poste nu (C3-T3d2)
# --------------------------------------------------------------------------

JOURS_DE_CERTIFICAT_CONSERVE = 30
PREFIXE_DES_ROUES = ".roues-"
DOSSIER_DES_FOURNITURES = "fournitures"
DOSSIER_DES_ROUES = "roues"
# Une roue de cryptography pèse ~4 Mio, décompressée ~15 Mio : bien au-delà, on ne sait plus
# ce qu'on lit (archive piégée, ou d'une autre version que celle qui a été éprouvée).
TAILLE_MAXIMALE_D_UNE_ROUE = 64 * 1024 * 1024
TAILLE_MAXIMALE_EXTRAITE = 256 * 1024 * 1024
MEMBRES_MAXIMUM = 5000
DELAI_DU_GENERATEUR = 600
# Windows garde un instant un `.pyd` que son processus vient de quitter, et un antivirus le
# scrute : l'effacement se retente avant de renoncer.
ESSAIS_D_EFFACEMENT = 10
PAUSE_D_EFFACEMENT = 0.5

_NOM_DE_ROUE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]*\.whl")
_EMPREINTE = re.compile(r"[0-9a-f]{64}")
# Dans un membre de roue : un caractère de contrôle, un séparateur de volume ou de flux
# (`C:`, `nom:flux`), un joker, ou un antislash (le zip n'écrit que des `/`).
_MEMBRE_INTERDIT = re.compile(r'[\x00-\x1f:*?"<>|\\]')

# Le programme du processus fils : il importe le générateur du dossier `serveur` de la racine
# (pas celui d'où ce module a été lancé : un bac d'essai ne doit jamais écrire ailleurs que chez
# lui), puis lui laisse la clé et le certificat. Les roues viennent EN DERNIER dans sys.path :
# rien de ce qu'elles contiennent ne peut masquer la bibliothèque standard ni un de nos modules.
CODE_DU_GENERATEUR = (
    "import sys; sys.path.insert(0, sys.argv[1]); sys.path.append(sys.argv[2]); "
    "import generer_autorite; sys.exit(generer_autorite.main([sys.argv[3]]))")


def controler_les_fournitures(racine, lire=None, proprietaire=None):
    """Refuse de lire `fournitures\\` si un compte ordinaire peut y écrire ou l'a pour
    propriétaire : `certificat` y lit les roues qu'il exécute en administrateur, et c'est
    l'empreinte du MÊME dossier qui les garantit, donc quiconque y écrit remplace les deux.

    `proteger-racine` réserve ce dossier aux administrateurs, mais ce contrôle ne s'en remet pas
    à lui : un paquet décompressé sans élévation laisse un propriétaire ordinaire, qui se
    redonne l'écriture entre l'installation et un `certificat --adresse` ultérieur (audit
    C3-T3d2). Il juge aussi la racine et ses parents (renommer `fournitures\\` suffirait), et
    refuse tout lien sur le chemin. Rien n'est lu avant."""
    dossier = os.path.join(racine, DOSSIER_DES_FOURNITURES)
    if not os.path.isdir(dossier):
        raise Refus("fournitures est absent : le paquet est incomplet.")
    liens = liens_dans_le_chemin(os.path.abspath(os.path.join(dossier, DOSSIER_DES_ROUES)))
    if liens:
        raise Refus("fournitures passe par un lien ou une jonction (%s) : le paquet est altéré."
                    % (os.path.basename(liens[0]) or liens[0]))
    controler_parents_de_la_racine(racine, lire, proprietaire)
    defauts = defauts_de_droits(racine, "arbre", False, lire, proprietaire) \
        + defauts_de_droits(dossier, "arbre", True, lire, proprietaire)
    if defauts:
        raise Refus("fournitures n'est pas réservé aux administrateurs (%s) : protéger la racine "
                    "d'abord (proteger-racine)." % " ; ".join(defauts[:3]))


def lire_roues_epinglees(racine):
    """Les roues que `fournitures\\epingles.json` épingle : liste de (nom, SHA-256). Refus si
    le fichier est absent, illisible ou n'a pas la forme exacte attendue : ce que l'on ne sait
    pas lire n'est pas exécuté. Le fichier est l'épingle écrite par l'éditeur ; il n'est pas
    importé de `outils\\`, qui ne part pas chez le client."""
    chemin = os.path.join(racine, DOSSIER_DES_FOURNITURES, "epingles.json")
    illisible = Refus("fournitures\\epingles.json est absent, illisible ou sans roue : le "
                      "paquet est incomplet.")
    try:
        with open(chemin, encoding="utf-8") as f:
            epingles = json.load(f)
    except (OSError, ValueError, RecursionError):
        raise illisible
    roues = epingles.get("roues") if isinstance(epingles, dict) else None
    if not isinstance(roues, list) or not roues:
        raise illisible
    retenues, vues = [], set()
    for roue in roues:
        nom = roue.get("fichier") if isinstance(roue, dict) else None
        empreinte = roue.get("sha256") if isinstance(roue, dict) else None
        if not (isinstance(nom, str) and _NOM_DE_ROUE.fullmatch(nom) and ".." not in nom
                and isinstance(empreinte, str) and _EMPREINTE.fullmatch(empreinte)
                and nom.lower() not in vues):
            raise illisible
        vues.add(nom.lower())
        retenues.append((nom, empreinte))
    return retenues


def lire_les_roues(racine, roues):
    """Les octets de chaque roue épinglée, jugés puis rendus : une liste de (nom, octets).

    `fournitures\\roues\\` doit porter EXACTEMENT les roues épinglées, chacune de l'empreinte
    épinglée, aucun fichier en plus. Chaque roue est lue UNE fois, et ce sont ces octets que
    l'on extrait : l'empreinte jugée est celle de ce qui sera exécuté, sans intervalle où un
    autre fichier prendrait sa place."""
    dossier = os.path.join(racine, DOSSIER_DES_FOURNITURES, DOSSIER_DES_ROUES)
    try:
        presents = sorted(os.listdir(dossier))
    except OSError:
        raise Refus("fournitures\\roues est absent : le paquet est incomplet.")
    attendus = sorted(nom for nom, _ in roues)
    for nom in presents:
        if nom not in attendus:
            raise Refus("fournitures\\roues porte un fichier qui n'est pas épinglé (%s) : le "
                        "paquet est altéré." % nom)
    for nom in attendus:
        if nom not in presents:
            raise Refus("La roue %s manque dans fournitures\\roues : le paquet est incomplet."
                        % nom)
    lues = []
    for nom, empreinte in roues:
        chemin = os.path.join(dossier, nom)
        try:
            info = os.stat(chemin)
            if _a_un_lien(chemin) or not stat.S_ISREG(info.st_mode) \
                    or info.st_size > TAILLE_MAXIMALE_D_UNE_ROUE:
                raise Refus("La roue %s n'est pas un fichier ordinaire de taille raisonnable."
                            % nom)
            with open(chemin, "rb") as f:
                octets = f.read(TAILLE_MAXIMALE_D_UNE_ROUE + 1)
        except OSError:
            raise Refus("La roue %s est illisible." % nom)
        if len(octets) > TAILLE_MAXIMALE_D_UNE_ROUE \
                or hashlib.sha256(octets).hexdigest() != empreinte:
            raise Refus("L'empreinte de la roue %s n'est pas celle qui est épinglée : le paquet "
                        "est corrompu ou altéré." % nom)
        lues.append((nom, octets))
    return lues


def membre_de_roue_sur(nom):
    """Refus d'un nom de membre qui sortirait du dossier d'extraction ou y écrirait autre chose
    qu'un fichier ordinaire : absolu, `..`, volume, flux, antislash, composant vide."""
    morceaux = nom[:-1].split("/") if nom.endswith("/") else nom.split("/")
    if not nom or nom.startswith("/") or _MEMBRE_INTERDIT.search(nom) \
            or any(m in ("", ".", "..") for m in morceaux):
        raise Refus("Une roue porte un chemin interdit : le paquet est altéré.")


def extraire_une_roue(octets, dossier):
    """Extrait une roue (ses octets) dans `dossier`, sans rien écraser. Refus sur un membre
    absolu ou contenant `..`, un lien symbolique, un fichier déjà écrit, une taille démesurée.
    Jamais `extractall` : chaque membre est jugé avant d'être écrit."""
    racine_n = serveur.forme_comparable(dossier)
    total = 0
    try:
        with zipfile.ZipFile(io.BytesIO(octets)) as archive:
            membres = archive.infolist()
            if len(membres) > MEMBRES_MAXIMUM:
                raise Refus("Une roue porte trop de fichiers : le paquet est altéré.")
            for info in membres:
                # `orig_filename`, jamais `filename` : sous Windows, `zipfile` réécrit `\` en `/`
                # dans `filename`, et un antislash passerait pour un séparateur (relevé par la CI,
                # C3-T3d2, run 50662541334).
                membre_de_roue_sur(info.orig_filename)
                if (info.external_attr >> 16) & 0o170000 == 0o120000:
                    raise Refus("Une roue porte un lien symbolique : le paquet est altéré.")
            if sum(info.file_size for info in membres) > TAILLE_MAXIMALE_EXTRAITE:
                raise Refus("Une roue se décompresse en trop de données : le paquet est altéré.")
            for info in membres:
                cible = os.path.join(dossier, *info.orig_filename.rstrip("/").split("/"))
                if not serveur.chemin_contient(racine_n, serveur.forme_comparable(cible)):
                    raise Refus("Une roue porte un chemin interdit : le paquet est altéré.")
                if info.orig_filename.endswith("/"):
                    os.makedirs(cible, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(cible), exist_ok=True)
                # `x` : jamais d'écrasement, deux roues qui écriraient le même fichier échouent.
                with archive.open(info) as source, open(cible, "xb") as sortie:
                    for bloc in iter(lambda: source.read(64 * 1024), b""):
                        total += len(bloc)
                        if total > TAILLE_MAXIMALE_EXTRAITE:
                            raise Refus("Une roue se décompresse en trop de données : le "
                                        "paquet est altéré.")
                        sortie.write(bloc)
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError, zlib.error):
        raise Refus("Une roue n'est pas une archive lisible : le paquet est altéré.")
    except OSError:
        raise Refus("Une roue n'a pas pu être extraite (fichier déjà présent ou disque en "
                    "défaut).")


def effacer_un_dossier(dossier):
    """Efface `dossier` en retentant ; rend vrai s'il n'existe plus."""
    for essai in range(ESSAIS_D_EFFACEMENT):
        shutil.rmtree(dossier, ignore_errors=True)
        if not os.path.lexists(dossier):
            return True
        if essai + 1 < ESSAIS_D_EFFACEMENT:
            time.sleep(PAUSE_D_EFFACEMENT)
    return False


def effacer_les_roues_oubliees(racine):
    """Un `.roues-*` laissé à la racine par une exécution interrompue (le `finally` ne survit
    pas à un arrêt brutal) : effacé avant d'en créer un autre. Un lien de ce nom est un refus :
    on ne suit rien."""
    for nom in sorted(os.listdir(racine)):
        if not nom.startswith(PREFIXE_DES_ROUES):
            continue
        chemin = os.path.join(racine, nom)
        if _a_un_lien(chemin):
            raise Refus("%s est un lien ou une jonction : le retirer avant de recommencer." % nom)
        if os.path.isdir(chemin):
            if not effacer_un_dossier(chemin):
                raise Refus("%s n'a pas pu être effacé : le retirer à la main." % nom)
        else:
            os.remove(chemin)


def lancer_le_generateur(racine, dossier_des_roues, adresse, delai=DELAI_DU_GENERATEUR):
    """Joue `generer_autorite.main([adresse])` dans un processus à part ; rend (code, sortie).

    Un processus à part, et non un `import` ici : sous Windows, un `.pyd` chargé ne s'efface pas
    tant que son processus vit, et le dossier des roues doit disparaître. `-I` : ni `PYTHONPATH`,
    ni dossier courant, ni dossier du script dans `sys.path`. `-X utf8` : la sortie se lit en
    UTF-8 quelle que soit la page de code de la console."""
    resultat = subprocess.run(
        [sys.executable, "-I", "-B", "-X", "utf8", "-c", CODE_DU_GENERATEUR,
         os.path.join(racine, "serveur"), dossier_des_roues, adresse],
        cwd=racine, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, timeout=delai,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return resultat.returncode, resultat.stdout.decode("utf-8", "replace")


def _chemin_de_la_config(racine, nom):
    return nom if os.path.isabs(nom) else os.path.join(racine, nom)


def certificat_deja_en_place(adresse, racine, config, maintenant=None):
    """Autorité, clé de l'autorité, certificat et clé du serveur sont là, et le certificat
    couvre cette adresse pour plus de JOURS_DE_CERTIFICAT_CONSERVE jours : le refaire ne
    changerait rien qu'une tablette ne doive réapprendre. Lecture seule, jamais d'exception."""
    chemins = [os.path.join(racine, serveur.NOM_AUTORITE_CERT),
               os.path.join(racine, serveur.NOM_AUTORITE_CLE),
               _chemin_de_la_config(racine, config["certificat"]),
               _chemin_de_la_config(racine, config["cle_privee"])]
    if not all(os.path.isfile(chemin) for chemin in chemins):
        return False
    lu = serveur.lire_certificat(chemins[2])
    maintenant = maintenant or datetime.datetime.now(datetime.timezone.utc)
    try:
        limite = maintenant + datetime.timedelta(days=JOURS_DE_CERTIFICAT_CONSERVE)
        return (ipaddress.ip_address(adresse) in lu["adresses"]
                and lu["expire_le"] is not None and lu["expire_le"] > limite)
    except (TypeError, ValueError):
        return False


def reserver_les_cles(racine, config, creer=None, lire=None, proprietaire=None):
    """Crée VIDES, et déjà réservées à SYSTEM et aux administrateurs, les deux clés que le
    générateur va écrire, AVANT qu'il n'y mette un octet.

    Après `proteger-racine`, la racine donne la lecture aux utilisateurs par héritage, et le
    `0o600` d'`ecrire_cle` ne veut rien dire sous Windows : une clé écrite d'abord serait
    lisible de tout compte local jusqu'à la seconde protection, et un descripteur ouvert dans
    l'intervalle le resterait. Le fichier naît donc réservé (`creer_fichier_reserve`, C3-T3e e3) :
    le générateur l'ouvre en `O_TRUNC` et en garde les droits. La clé de l'autorité n'est préparée
    que si l'autorité est à créer (ni `autorite.crt` ni sa clé n'existent) : un fichier de clé seul
    ferait refuser le générateur (« autorité incomplète »). Une clé déjà là a été réservée par
    `proteger-racine`. Rend la liste des fichiers créés ici, que `certificat` retire s'ils sont
    encore vides quand le générateur refuse."""
    creer = creer or creer_fichier_reserve
    autorite_cert = os.path.join(racine, serveur.NOM_AUTORITE_CERT)
    autorite_cle = os.path.join(racine, serveur.NOM_AUTORITE_CLE)
    creees = []
    a_creer = [_chemin_de_la_config(racine, config["cle_privee"])]
    if not os.path.lexists(autorite_cert) and not os.path.lexists(autorite_cle):
        a_creer.append(autorite_cle)
    for chemin in a_creer:
        if os.path.lexists(chemin):
            continue
        try:
            creer(chemin)
        except OSError as erreur:
            _retirer_les_cles_vides(creees)
            # Le code de Windows, pas le message d'une autre erreur : il porterait un chemin.
            raise Refus("Une clé n'a pas pu être créée réservée à SYSTEM et aux administrateurs "
                        "(%s, %s) : rien n'a été écrit."
                        % (os.path.basename(chemin), erreur.strerror or erreur))
        creees.append(chemin)
        defauts = defauts_de_droits(chemin, "arbre", False, lire, proprietaire)
        defauts += defauts_de_reservation(chemin, lire)
        if defauts:
            _retirer_les_cles_vides(creees)
            raise Refus("Une clé n'est pas réservée à SYSTEM et aux administrateurs à sa "
                        "création (%s) : rien n'a été écrit." % " ; ".join(defauts[:3]))
    return creees


def _retirer_les_cles_vides(chemins):
    """Les fichiers de clé préparés par `reserver_les_cles` ne restent pas quand l'opération est
    refusée : vides, ils laisseraient une trace d'une installation qui n'a pas eu lieu. Un fichier
    devenu non vide (le générateur a écrit) n'est jamais touché."""
    for chemin in chemins:
        try:
            if os.path.getsize(chemin) == 0:
                os.remove(chemin)
        except OSError:
            pass


def _sans_adresse(texte, adresse):
    """Une ligne, sans l'adresse : le refus d'un fils ne la répète pas."""
    return " ".join(texte.replace(adresse, "<adresse>").split())


def certificat(adresse, racine=RACINE, lire=None, proprietaire=None, generateur=None,
               maintenant=None, creer=None):
    """Fabrique l'autorité et le certificat du serveur (`generer_autorite.py`), avec les roues
    épinglées de `fournitures\\roues\\`. Rend le message de réussite. Lève Refus.

    Les roues sont extraites dans un dossier `.roues-*` de la RACINE, que `proteger-racine` a
    déjà réservée aux administrateurs : jamais dans %TEMP%, inscriptible par la session
    ordinaire, d'où un compte ordinaire pourrait substituer du code exécuté ici. Le dossier est
    jugé avant l'extraction, puis effacé dans un `finally`. `cryptography` ne touche jamais le
    Python que SYSTEM exécute : rien n'est installé, rien ne reste."""
    refuser_hors_cabinet(racine)
    try:
        ipaddress.ip_address(adresse)
    except ValueError:
        raise Refus("--adresse doit être une adresse IP.")
    config = lire_config(racine)
    if certificat_deja_en_place(adresse, racine, config, maintenant):
        return ("Certificat existant conservé : l'autorité et le certificat du serveur sont "
                "déjà en place pour cette adresse.")
    controler_les_fournitures(racine, lire, proprietaire)
    roues = lire_les_roues(racine, lire_roues_epinglees(racine))
    effacer_les_roues_oubliees(racine)
    dossier = os.path.join(racine, PREFIXE_DES_ROUES + secrets.token_hex(8))
    try:
        # Sans `mode` : le dossier hérite des droits de la racine protégée.
        os.mkdir(dossier)
    except OSError:
        raise Refus("Le dossier temporaire des roues n'a pas pu être créé à la racine.")
    creees = []
    try:
        defauts = defauts_de_droits(dossier, "arbre", False, lire, proprietaire)
        if defauts:
            raise Refus("Le dossier temporaire des roues n'est pas réservé aux administrateurs "
                        "(%s) : protéger la racine d'abord (proteger-racine)."
                        % " ; ".join(defauts[:3]))
        for _, octets in roues:
            extraire_une_roue(octets, dossier)
        creees = reserver_les_cles(racine, config, creer, lire, proprietaire)
        code, sortie = (generateur or lancer_le_generateur)(racine, dossier, adresse)
    except subprocess.TimeoutExpired:
        _retirer_les_cles_vides(creees)
        raise Refus("Le générateur de certificats n'a pas abouti (délai dépassé).")
    except (OSError, subprocess.SubprocessError) as erreur:
        # Un antivirus qui bloque python.exe, un exécutable illisible : un refus net, pas une
        # trace Python. Le nom de l'exception seul : le message d'un OSError porte un chemin.
        _retirer_les_cles_vides(creees)
        raise Refus("Le générateur de certificats n'a pas pu être lancé (%s)."
                    % erreur.__class__.__name__)
    finally:
        effacee = effacer_un_dossier(dossier)
    if not effacee:
        raise Refus("Le dossier temporaire des roues n'a pas pu être effacé (%s) : le retirer "
                    "à la main." % os.path.basename(dossier))
    if code != 0:
        # Un refus du générateur (une adresse hors réseaux privés, par exemple) ne laisse pas de
        # clé vide derrière lui.
        _retirer_les_cles_vides(creees)
        if "Module manquant" in sortie:
            raise Refus("Les roues épinglées ne suffisent pas à importer cryptography : "
                        "le paquet est incomplet.")
        derniere = [ligne for ligne in sortie.splitlines() if ligne.strip()][-1:] or ["(aucun message)"]
        raise Refus("Le générateur de certificats a refusé (%s)." % _sans_adresse(derniere[0], adresse))
    for nom in (config["certificat"], config["cle_privee"]):
        chemin = _chemin_de_la_config(racine, nom)
        # Non vide : `reserver_les_cles` a posé la clé vide avant le générateur.
        if not os.path.isfile(chemin) or os.path.getsize(chemin) == 0:
            _retirer_les_cles_vides(creees)
            raise Refus("Le générateur n'a pas produit %s, que config.json désigne."
                        % os.path.basename(nom))
    return sortie.strip()


def sonder_depot(racine=RACINE):
    """Lancée par la tâche de sonde, SOUS SYSTEM : crée le dossier des bilans s'il
    manque (comme le fait demarrer()), y écrit puis efface un fichier. Aucun contenu
    de patient, aucun nom de bilan, aucune lecture d'un PDF existant."""
    refuser_hors_cabinet(racine)
    config = lire_config(racine)
    dossier_pdf = refuser_racine_web(racine, config)
    nom = ".sonde-" + secrets.token_hex(8)
    chemin = os.path.join(dossier_pdf, nom)
    try:
        os.makedirs(dossier_pdf, exist_ok=True)
        descripteur = os.open(chemin, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            os.write(descripteur, b"sonde\n")
        finally:
            os.close(descripteur)
        os.remove(chemin)
    except OSError as erreur:
        raise Refus("Le compte SYSTEM ne peut pas écrire dans le dossier des bilans (%s) : "
                    "choisir un chemin local ou UNC accessible à SYSTEM." % erreur.strerror)


def sonder_sante(port, racine=RACINE, delai=DELAI_SANTE, sonde=None,
                 pause=time.sleep, horloge=time.monotonic):
    """Attend jusqu'à `delai` secondes un `/sante` correct. Une chaîne de certificats
    refusée est un refus immédiat, nommé : aucune attente ne la réparera."""
    sonde = sonde or une_sonde_de_sante
    limite = horloge() + delai
    while True:
        ok, motif = sonde(port, racine)
        if ok:
            return
        if motif == "chaine":
            raise Refus("Le serveur répond, mais son certificat n'est pas signé par l'autorité "
                        "du cabinet (ou ne porte pas le nom localhost) : régénérer le "
                        "certificat, ou vérifier autorite.crt.")
        if motif == "autorite":
            raise Refus("autorite.crt est absente ou illisible : le certificat ne peut pas "
                        "être vérifié.")
        if horloge() >= limite:
            raise Refus("Le serveur ne répond pas à /sante après %d s." % delai)
        pause(PAUSE_SANTE)


# --------------------------------------------------------------------------
# Ligne de commande
# --------------------------------------------------------------------------

USAGE = ("usage : installation.py controler --python <pythonw.exe>\n"
         "        installation.py controler-poste --python <pythonw.exe>\n"
         "        installation.py proteger-racine\n"
         "        installation.py certificat --adresse <ip>\n"
         "        installation.py sonder-depot\n"
         "        installation.py sonder-sante --port <N>")


def _ecrire(texte, flux):
    flux.write(texte + "\n")
    flux.flush()


def main(argv=None, racine=RACINE):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in COMMANDES_A_EFFET + COMMANDES_EN_LECTURE:
        _ecrire(USAGE, sys.stderr)
        return 2
    commande, reste = argv[0], argv[1:]
    try:
        if commande in ("controler", "controler-poste"):
            if len(reste) != 2 or reste[0] != "--python":
                _ecrire(USAGE, sys.stderr)
                return 2
            if commande == "controler":
                controler(reste[1], racine)
                _ecrire("Contrôles préalables : acceptés.", sys.stdout)
            else:
                controler_poste(reste[1], racine)
                _ecrire("Contrôles du poste : acceptés.", sys.stdout)
        elif commande == "sonder-sante":
            if len(reste) != 2 or reste[0] != "--port" or not reste[1].isdigit():
                _ecrire(USAGE, sys.stderr)
                return 2
            sonder_sante(int(reste[1]), racine)
            _ecrire("Le serveur répond à /sante, certificat signé par l'autorité du cabinet.",
                    sys.stdout)
        elif commande == "certificat":
            if len(reste) != 2 or reste[0] != "--adresse":
                _ecrire(USAGE, sys.stderr)
                return 2
            _ecrire(certificat(reste[1], racine), sys.stdout)
        elif reste:
            _ecrire(USAGE, sys.stderr)
            return 2
        elif commande == "proteger-racine":
            nombre = proteger_racine(racine)
            _ecrire("Droits du dossier de l'application posés et relus (%d opérations)." % nombre,
                    sys.stdout)
        else:
            sonder_depot(racine)
            _ecrire("Le dossier des bilans est inscriptible par ce compte.", sys.stdout)
    except Refus as refus:
        _ecrire("REFUS : " + str(refus), sys.stdout)
        return 1
    return 0


if __name__ == "__main__":
    for flux in (sys.stdout, sys.stderr):
        # Une console qui ne sait pas écrire un accent ne doit pas faire planter
        # l'installateur au moment de dire pourquoi il refuse.
        if hasattr(flux, "reconfigure"):
            flux.reconfigure(errors="replace")
    sys.exit(main())
