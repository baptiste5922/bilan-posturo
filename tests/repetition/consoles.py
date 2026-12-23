"""De vraies consoles Windows PowerShell 5.1, pilotées comme à l'écran (C1-T4b).

La fiche du jour J se colle dans une console. Un exécuteur qui passerait les blocs à
`powershell -File` ne prouverait rien de ce qui s'y passe : chaque ligne collée par clic
droit est une saisie à part, un `throw` n'arrête que la sienne, et la console de la
praticienne, sous le contrôle de compte d'utilisateur, n'a PAS les droits d'administrateur.

Ce module ouvre donc deux sortes de consoles :
- « admin » : le jeton complet de l'exécuteur ;
- « ordinaire » : un jeton restreint comme celui que fabrique l'UAC (groupe
  Administrateurs en refus seul, intégrité moyenne), l'exécuteur ayant l'UAC coupé ;
puis y injecte le texte touche par touche (`WriteConsoleInputW`, ce que fait le clic
droit) et relit l'écran (`ReadConsoleOutputCharacterW`).

Bibliothèque standard seule.
"""

import ctypes
import os
import re
import subprocess
import time
from ctypes import wintypes as w

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)
userenv = ctypes.WinDLL("userenv", use_last_error=True)

POWERSHELL = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
SANS_FENETRE = 0x08000000


def verifier(vrai, quoi):
    if not vrai:
        raise OSError("{} : erreur Windows {}".format(quoi, ctypes.get_last_error()))


# --------------------------------------------------------------------------
# Jeton restreint
# --------------------------------------------------------------------------

class SID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Sid", ctypes.c_void_p), ("Attributes", w.DWORD)]


class STARTUPINFOW(ctypes.Structure):
    _fields_ = [("cb", w.DWORD), ("lpReserved", w.LPWSTR), ("lpDesktop", w.LPWSTR),
                ("lpTitle", w.LPWSTR), ("dwX", w.DWORD), ("dwY", w.DWORD),
                ("dwXSize", w.DWORD), ("dwYSize", w.DWORD), ("dwXCountChars", w.DWORD),
                ("dwYCountChars", w.DWORD), ("dwFillAttribute", w.DWORD),
                ("dwFlags", w.DWORD), ("wShowWindow", w.WORD), ("cbReserved2", w.WORD),
                ("lpReserved2", ctypes.c_void_p), ("hStdInput", w.HANDLE),
                ("hStdOutput", w.HANDLE), ("hStdError", w.HANDLE)]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [("hProcess", w.HANDLE), ("hThread", w.HANDLE),
                ("dwProcessId", w.DWORD), ("dwThreadId", w.DWORD)]


kernel32.GetCurrentProcess.restype = w.HANDLE
advapi32.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]
advapi32.CreateRestrictedToken.argtypes = [
    w.HANDLE, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD, ctypes.c_void_p,
    w.DWORD, ctypes.c_void_p, ctypes.POINTER(w.HANDLE)]
advapi32.SetTokenInformation.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
advapi32.GetTokenInformation.argtypes = [
    w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD)]
advapi32.ConvertStringSidToSidW.argtypes = [w.LPCWSTR, ctypes.POINTER(ctypes.c_void_p)]
advapi32.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(w.LPWSTR)]
advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
    w.LPCWSTR, w.DWORD, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p]
advapi32.GetSecurityDescriptorDacl.argtypes = [
    ctypes.c_void_p, ctypes.POINTER(w.BOOL), ctypes.POINTER(ctypes.c_void_p),
    ctypes.POINTER(w.BOOL)]
advapi32.CreateProcessAsUserW.argtypes = [
    w.HANDLE, w.LPCWSTR, w.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, w.BOOL, w.DWORD,
    ctypes.c_void_p, w.LPCWSTR, ctypes.POINTER(STARTUPINFOW),
    ctypes.POINTER(PROCESS_INFORMATION)]
userenv.CreateEnvironmentBlock.argtypes = [ctypes.POINTER(ctypes.c_void_p), w.HANDLE, w.BOOL]


def _jeton_courant():
    jeton = w.HANDLE()
    verifier(advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), 0xF01FF,
                                       ctypes.byref(jeton)), "OpenProcessToken")
    return jeton


def _sid_de_l_utilisateur(jeton):
    taille = w.DWORD()
    advapi32.GetTokenInformation(jeton, 1, None, 0, ctypes.byref(taille))
    tampon = ctypes.create_string_buffer(taille.value)
    verifier(advapi32.GetTokenInformation(jeton, 1, tampon, taille, ctypes.byref(taille)),
             "GetTokenInformation")
    sid = ctypes.cast(tampon, ctypes.POINTER(SID_AND_ATTRIBUTES)).contents.Sid
    texte = w.LPWSTR()
    verifier(advapi32.ConvertSidToStringSidW(sid, ctypes.byref(texte)), "ConvertSidToStringSid")
    return texte.value


def jeton_restreint():
    complet = _jeton_courant()
    restreint = w.HANDLE()
    # LUA_TOKEN : le filtrage même de l'UAC.
    verifier(advapi32.CreateRestrictedToken(complet, 0x4, 0, None, 0, None, 0, None,
                                            ctypes.byref(restreint)), "CreateRestrictedToken")
    moyen = ctypes.c_void_p()
    verifier(advapi32.ConvertStringSidToSidW("S-1-16-8192", ctypes.byref(moyen)), "SID moyen")
    etiquette = SID_AND_ATTRIBUTES(moyen, 0x20)
    verifier(advapi32.SetTokenInformation(restreint, 25, ctypes.byref(etiquette),
                                          ctypes.sizeof(etiquette) + 12), "integrite")
    # Le DACL par défaut d'un jeton élevé ne nomme que les Administrateurs, désormais
    # en refus seul : sans celui-ci, le processus ne rouvre pas ses propres objets.
    utilisateur = _sid_de_l_utilisateur(complet)
    descripteur = ctypes.c_void_p()
    verifier(advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(
        "D:(A;;GA;;;{})(A;;GA;;;SY)".format(utilisateur), 1, ctypes.byref(descripteur), None),
        "descripteur")
    present, defaut, dacl = w.BOOL(), w.BOOL(), ctypes.c_void_p()
    verifier(advapi32.GetSecurityDescriptorDacl(descripteur, ctypes.byref(present),
                                                ctypes.byref(dacl), ctypes.byref(defaut)), "dacl")
    verifier(advapi32.SetTokenInformation(restreint, 6, ctypes.byref(dacl),
                                          ctypes.sizeof(dacl)), "TokenDefaultDacl")
    proprietaire = ctypes.c_void_p()
    verifier(advapi32.ConvertStringSidToSidW(utilisateur, ctypes.byref(proprietaire)), "SID")
    verifier(advapi32.SetTokenInformation(restreint, 4, ctypes.byref(proprietaire),
                                          ctypes.sizeof(proprietaire)), "TokenOwner")
    return restreint


def lancer(commande, admin, dossier):
    """Lance `commande` dans une NOUVELLE console, avec l'environnement que le registre
    donne à cet instant (ce qu'aurait une console ouverte par le menu Démarrer)."""
    jeton = _jeton_courant() if admin else jeton_restreint()
    environnement = ctypes.c_void_p()
    verifier(userenv.CreateEnvironmentBlock(ctypes.byref(environnement), jeton, False),
             "CreateEnvironmentBlock")
    demarrage = STARTUPINFOW()
    demarrage.cb = ctypes.sizeof(demarrage)
    processus = PROCESS_INFORMATION()
    ligne = ctypes.create_unicode_buffer(commande)
    verifier(advapi32.CreateProcessAsUserW(
        jeton, None, ligne, None, None, False, 0x00000010 | 0x00000400, environnement,
        dossier, ctypes.byref(demarrage), ctypes.byref(processus)), "CreateProcessAsUser")
    return processus.dwProcessId, processus.hProcess


# --------------------------------------------------------------------------
# Clavier et écran
# --------------------------------------------------------------------------

class COORD(ctypes.Structure):
    _fields_ = [("X", w.SHORT), ("Y", w.SHORT)]


class SMALL_RECT(ctypes.Structure):
    _fields_ = [("Left", w.SHORT), ("Top", w.SHORT), ("Right", w.SHORT), ("Bottom", w.SHORT)]


class SCREEN_INFO(ctypes.Structure):
    _fields_ = [("dwSize", COORD), ("dwCursorPosition", COORD), ("wAttributes", w.WORD),
                ("srWindow", SMALL_RECT), ("dwMaximumWindowSize", COORD)]


class KEY_EVENT(ctypes.Structure):
    _fields_ = [("bKeyDown", w.BOOL), ("wRepeatCount", w.WORD), ("wVirtualKeyCode", w.WORD),
                ("wVirtualScanCode", w.WORD), ("UnicodeChar", w.WCHAR),
                ("dwControlKeyState", w.DWORD)]


class INPUT_RECORD(ctypes.Structure):
    _fields_ = [("EventType", w.WORD), ("Event", KEY_EVENT)]


kernel32.CreateFileW.restype = w.HANDLE
kernel32.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD,
                                 w.DWORD, w.HANDLE]
kernel32.WriteConsoleInputW.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD,
                                        ctypes.POINTER(w.DWORD)]
kernel32.GetConsoleScreenBufferInfo.argtypes = [w.HANDLE, ctypes.POINTER(SCREEN_INFO)]
kernel32.SetConsoleScreenBufferSize.argtypes = [w.HANDLE, COORD]
kernel32.ReadConsoleOutputCharacterW.argtypes = [w.HANDLE, w.LPWSTR, w.DWORD, COORD,
                                                 ctypes.POINTER(w.DWORD)]
kernel32.CloseHandle.argtypes = [w.HANDLE]
kernel32.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
kernel32.GetConsoleWindow.restype = w.HWND
user32.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
user32.VkKeyScanW.argtypes = [w.WCHAR]
user32.VkKeyScanW.restype = w.SHORT


class Attache(object):
    """Le temps d'une opération, ce processus devient client de la console visée."""

    def __init__(self, pid):
        self.pid = pid

    def __enter__(self):
        kernel32.FreeConsole()
        for essai in range(50):
            if kernel32.AttachConsole(self.pid):
                break
            time.sleep(0.2)
        else:
            raise OSError("AttachConsole({}) : {}".format(self.pid, ctypes.get_last_error()))
        ouvrir = lambda nom: kernel32.CreateFileW(nom, 0xC0000000, 3, None, 3, 0, None)
        self.entree = ouvrir("CONIN$")
        self.sortie = ouvrir("CONOUT$")
        return self

    def __exit__(self, *erreur):
        kernel32.CloseHandle(self.entree)
        kernel32.CloseHandle(self.sortie)
        kernel32.FreeConsole()


class Console(object):
    def __init__(self, nom, admin=False, commande=None, dossier=None):
        self.nom = nom
        self.admin = admin
        self.numero = 0
        profil = os.environ.get("USERPROFILE", "C:\\")
        self.pid, self.processus = lancer(commande or POWERSHELL, admin, dossier or profil)
        time.sleep(1.0)
        with Attache(self.pid) as a:
            kernel32.SetConsoleScreenBufferSize(a.sortie, COORD(220, 9000))
        if commande is None:
            self.attendre(r"^PS [A-Z]:\\.*>", 60)

    def vivante(self):
        return kernel32.WaitForSingleObject(self.processus, 0) == 0x102

    def lignes(self):
        with Attache(self.pid) as a:
            info = SCREEN_INFO()
            verifier(kernel32.GetConsoleScreenBufferInfo(a.sortie, ctypes.byref(info)), "ecran")
            largeur = info.dwSize.X
            tampon = ctypes.create_unicode_buffer(largeur + 1)
            lu = w.DWORD()
            resultat = []
            for y in range(info.dwCursorPosition.Y + 1):
                kernel32.ReadConsoleOutputCharacterW(a.sortie, tampon, largeur, COORD(0, y),
                                                     ctypes.byref(lu))
                resultat.append(tampon[:lu.value].rstrip())
            return resultat

    def taper(self, texte):
        """Comme un collage par clic droit : chaque retour à la ligne est une touche Entrée."""
        texte = texte.replace("\r\n", "\n").replace("\n", "\r")
        evenements = (INPUT_RECORD * (2 * len(texte)))()
        for i, c in enumerate(texte):
            code = 0x0D if c == "\r" else (user32.VkKeyScanW(c) & 0xFFFF)
            majuscule = 0
            if c != "\r":
                if code == 0xFFFF or code >> 8 > 1:
                    code = 0
                else:
                    majuscule = 0x10 if code >> 8 == 1 else 0
                    code &= 0xFF
            for j, appuye in enumerate((True, False)):
                e = evenements[2 * i + j]
                e.EventType = 1
                e.Event.bKeyDown = appuye
                e.Event.wRepeatCount = 1
                e.Event.wVirtualKeyCode = code
                e.Event.UnicodeChar = c
                e.Event.dwControlKeyState = majuscule
        with Attache(self.pid) as a:
            ecrits = w.DWORD()
            verifier(kernel32.WriteConsoleInputW(a.entree, evenements, len(evenements),
                                                 ctypes.byref(ecrits)), "clavier")

    def attendre(self, motif, delai, depuis=0):
        """Attend qu'une ligne à partir de `depuis` corresponde ; rend (indice, lignes)."""
        fin = time.time() + delai
        expression = re.compile(motif)
        while True:
            lignes = self.lignes() if self.vivante() else []
            for i in range(depuis, len(lignes)):
                if expression.search(lignes[i]):
                    return i, lignes
            if time.time() > fin or not self.vivante():
                raise TimeoutError("console « {} » : « {} » attendu {} s\n{}".format(
                    self.nom, motif, delai, "\n".join(lignes[depuis:][-40:])))
            time.sleep(0.5)

    def executer(self, bloc, delai=180, reponses=()):
        """Colle `bloc`, répond aux invites, puis lit ce que la console a affiché.

        Rend (texte de l'écran depuis le collage, $LASTEXITCODE, $?). Le témoin de fin
        est une ligne de plus, tapée après le bloc : sa forme écrite diffère de sa sortie,
        pour que l'écho ne soit pas pris pour elle.
        """
        debut = max(len(self.lignes()) - 1, 0)
        self.numero += 1
        marque = "FIN{}".format(self.numero)
        temoin = "\"#{{0}}#{{1}}#{{2}}#\" -f '{}',$LASTEXITCODE,$?\n".format(marque)
        bloc = bloc.rstrip("\n") + "\n"
        if reponses:
            self.taper(bloc)
            ou = debut
            for motif, reponse in reponses:
                ou, _ = self.attendre(motif, delai, ou)
                time.sleep(0.5)
                self.taper(reponse + "\n")
                ou += 1
            self.taper(temoin)
        else:
            self.taper(bloc + temoin)
        i, lignes = self.attendre(r"^#{}#-?\d*#(True|False)#".format(marque), delai, debut)
        _, _, code, ok, _ = lignes[i].split("#")
        ecran = [l for l in lignes[debut:i] if "#{0}#{1}#{2}#" not in l]
        return "\n".join(ecran), (int(code) if code else None), ok == "True"

    def controle_c(self):
        with Attache(self.pid):
            kernel32.SetConsoleCtrlHandler(None, True)
            kernel32.GenerateConsoleCtrlEvent(0, 0)
            time.sleep(1.0)
        kernel32.SetConsoleCtrlHandler(None, False)

    def fermer(self):
        """La croix de la fenêtre ; à défaut, l'arbre des processus."""
        if not self.vivante():
            return "déjà fermée"
        with Attache(self.pid):
            fenetre = kernel32.GetConsoleWindow()
        # Une fois détaché seulement : la croix d'une console emporte tous ses clients,
        # pilote compris s'il y est encore.
        if fenetre:
            user32.PostMessageW(fenetre, 0x0010, 0, 0)
        if kernel32.WaitForSingleObject(self.processus, 8000) != 0x102:
            return "fermée par sa croix"
        subprocess.run(["taskkill", "/PID", str(self.pid), "/T", "/F"],
                       capture_output=True, stdin=subprocess.DEVNULL, creationflags=SANS_FENETRE)
        return "arbre de processus terminé"
