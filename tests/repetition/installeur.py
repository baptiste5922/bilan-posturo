"""L'installeur graphique de Python, cliqué comme la fiche le dit (§3, étapes 3 à 5).

Un `/quiet InstallAllUsers=1` ne prouverait pas les écrans que Baptiste verra : en
particulier ce que propose l'installeur quand un Python du même numéro mineur est déjà là
pour l'utilisateur seul. Les fenêtres sont lues et cliquées par l'API Win32.
"""

import ctypes
import subprocess
import time
from ctypes import wintypes as w

user32 = ctypes.WinDLL("user32", use_last_error=True)
RAPPEL = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
user32.EnumWindows.argtypes = [RAPPEL, w.LPARAM]
user32.EnumChildWindows.argtypes = [w.HWND, RAPPEL, w.LPARAM]
user32.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
user32.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
user32.IsWindowVisible.argtypes = [w.HWND]
user32.IsWindowEnabled.argtypes = [w.HWND]
user32.SendMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, ctypes.c_void_p]
user32.SendMessageW.restype = ctypes.c_ssize_t
user32.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]


def _texte(hwnd):
    # WM_GETTEXT, et non GetWindowText : ce dernier ne lit pas un champ d'un autre processus.
    tampon = ctypes.create_unicode_buffer(1024)
    user32.SendMessageW(hwnd, 0x000D, 1024, tampon)
    return tampon.value


def _classe(hwnd):
    tampon = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, tampon, 256)
    return tampon.value


def fenetres(titre):
    trouvees = []

    def voir(hwnd, _):
        if user32.IsWindowVisible(hwnd) and titre in _texte(hwnd):
            trouvees.append(hwnd)
        return True

    user32.EnumWindows(RAPPEL(voir), 0)
    return trouvees


def controles(fenetre):
    """Les contrôles visibles : (hwnd, classe, texte sans « & », actif, coché)."""
    vus = []

    def voir(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            classe = _classe(hwnd)
            coche = user32.SendMessageW(hwnd, 0x00F0, 0, None) == 1 if classe == "Button" else False
            vus.append((hwnd, classe, _texte(hwnd).replace("&", ""),
                        bool(user32.IsWindowEnabled(hwnd)), coche))
        return True

    user32.EnumChildWindows(fenetre, RAPPEL(voir), 0)
    return vus


def decrire(fenetre):
    lignes = []
    for _, classe, texte, actif, coche in controles(fenetre):
        if texte.strip() and classe in ("Button", "Static", "Edit"):
            lignes.append("  [{}{}{}] {}".format(
                classe, " grisé" if not actif else "", " coché" if coche else "",
                texte.replace("\r\n", " ")[:160]))
    return "\n".join(lignes)


def _trouver(fenetre, debut, classe="Button", exact=False):
    for hwnd, cl, texte, actif, coche in controles(fenetre):
        t = texte.strip().lower()
        if cl == classe and (t == debut.lower() if exact else t.startswith(debut.lower())):
            return hwnd, texte, actif, coche
    return None


def _cliquer(hwnd):
    user32.PostMessageW(hwnd, 0x00F5, 0, 0)   # BM_CLICK
    time.sleep(1.5)


def _cocher(fenetre, debut, dire):
    trouve = _trouver(fenetre, debut)
    if trouve is None:
        dire("  case « {}… » ABSENTE".format(debut))
        return False
    hwnd, texte, actif, coche = trouve
    if not coche and actif:
        _cliquer(hwnd)
    apres = _trouver(fenetre, debut)
    dire("  case « {} » : {}{}".format(texte, "cochée" if apres[3] else "NON cochée",
                                       "" if actif else " (grisée)"))
    return apres[3]


def _attendre(condition, delai):
    fin = time.time() + delai
    while time.time() < fin:
        valeur = condition()
        if valeur:
            return valeur
        time.sleep(1)
    return None


def suivre_la_fiche(executable, dire, mineur="3.14"):
    """Déroule le §3 ; rend {« ecarts »: [...], « chemin »: ...}."""
    ecarts, resultat = [], {"ecarts": None, "chemin": None, "premier": ""}
    processus = subprocess.Popen([executable], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
    try:
        fenetre = _attendre(lambda: next((f for f in fenetres("Python " + mineur)
                                          if _trouver(f, "Cancel") or _trouver(f, "Close")),
                                         None), 90)
        if fenetre is None:
            resultat["ecarts"] = ["la fenêtre de l'installeur n'est pas apparue"]
            return resultat
        time.sleep(3)
        resultat["premier"] = decrire(fenetre)
        dire("Premier écran de l'installeur :\n" + resultat["premier"])
        if _trouver(fenetre, "Upgrade Now"):
            ecarts.append("§3.3 : l'installeur propose « Upgrade Now » : il voit un Python " + mineur + " déjà là")
        # Lanceur déjà là (celui d'août, « pour tous ») : la case est remplacée par une ligne grisée,
        # ce que la fiche annonce.
        if not _trouver(fenetre, "Python Launcher is already installed") \
                and not _cocher(fenetre, "Use admin privileges when installing py", dire):
            ecarts.append("§3.3 : « Use admin privileges when installing py.exe » absente ou "
                          "non cochable")
        if not _cocher(fenetre, "Add python.exe to PATH", dire):
            ecarts.append("§3.3 : « Add python.exe to PATH » absente ou non cochable")
        suite = _trouver(fenetre, "Customize installation")
        if suite is None:
            ecarts.append("§3.3 : « Customize installation » ABSENTE du premier écran")
            resultat["ecarts"] = ecarts
            return resultat
        _cliquer(suite[0])
        dire("Écran « Optional Features » :\n" + decrire(fenetre))
        for case in ("pip", "py launcher"):
            _cocher(fenetre, case, dire)
        _cliquer(_trouver(fenetre, "Next")[0])
        dire("Écran « Advanced Options », à l'ouverture :\n" + decrire(fenetre))
        if not _cocher(fenetre, "Install Python {} for all users".format(mineur), dire):
            ecarts.append("§3.4 : « Install Python {} for all users » absente ou grisée".format(mineur))
        champ = next((t for _, c, t, _, _ in controles(fenetre) if c == "Edit" and "\\" in t), None)
        resultat["chemin"] = champ
        dire("Chemin affiché par l'installeur : {}".format(champ))
        # « Install » exactement : la case « Install Python … for all users » commence de même.
        _cliquer(_trouver(fenetre, "Install", exact=True)[0])
        fini = _attendre(lambda: _trouver(fenetre, "Close"), 420)
        dire("Écran de fin :\n" + decrire(fenetre))
        if fini is None:
            ecarts.append("§3.5 : pas d'écran de fin en 7 minutes")
        else:
            if "successful" not in decrire(fenetre):
                ecarts.append("§3.5 : « Setup was successful » absent")
            _cliquer(fini[0])
        resultat["ecarts"] = ecarts
        return resultat
    finally:
        try:
            processus.wait(timeout=30)
        except subprocess.TimeoutExpired:
            subprocess.run(["taskkill", "/PID", str(processus.pid), "/T", "/F"],
                           capture_output=True, stdin=subprocess.DEVNULL)
