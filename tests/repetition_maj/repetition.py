"""Répétition des mises à jour à distance, sur un PC d'essai (jamais au cabinet).

Lancé par Repetition.cmd, en administrateur. Un menu :
  1  installer la version du cabinet pilote
  2  activer les mises à jour (clé d'essai et adresse)
  3  chercher une mise à jour et l'appliquer, par la vraie tâche Windows
  4  relevé (fichier à renvoyer : ni adresse, ni mot de passe, ni nom de fichier)
  5  préparer l'essai « arrêter le PC puis le rallumer »
  6  tout retirer

Rien ne se fait sur une installation que cet outil n'a pas posée : il la reconnaît à son
fichier témoin, et refuse sinon.
"""

import contextlib
import datetime
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import zipfile

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = r"C:\BilanPosturo"
TEMOIN = os.path.join(RACINE, "REPETITION.txt")
PYTHON = sys.executable
PYTHONW = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
MAJ = os.path.join(RACINE, "serveur", "maj.py")
CONFIG = os.path.join(RACINE, "config.json")
TACHE_SERVEUR = "BilanPosturo"
TACHE_MAJ = "BilanPosturo-MiseAJour"
REGLE = "Bilan posturologique"
CLIENT = "cabinet-01"
PLAGE_OUVERTE = "00:00-23:59"
AVANT_ARRET = os.path.join(ICI, "avant-arret.json")
POWERSHELL = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32",
                          "WindowsPowerShell", "v1.0", "powershell.exe")


class Arret(Exception):
    """Un motif à lire, sans trace de pile."""


def dire(texte=""):
    print(texte, flush=True)


def powershell(script):
    resultat = subprocess.run(
        [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
         "[Console]::OutputEncoding = [Text.Encoding]::UTF8; $ErrorActionPreference = 'Stop'; "
         + script], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return resultat.returncode, resultat.stdout.decode("utf-8", "replace").strip()


def valeur(script):
    code, texte = powershell(script)
    return texte if code == 0 else "illisible"


def client_maj(*arguments):
    """Une commande du client installé ; rend (code, sortie sans les lignes de journal)."""
    resultat = subprocess.run([PYTHON, "-B", MAJ] + list(arguments), cwd=RACINE,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT,
                              env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    texte = resultat.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
    return resultat.returncode, re.sub(r"(?m)^\d{4}-\d\d-\d\dT[^\n]*\n?", "", texte).strip()


def exiger_l_essai():
    if not os.path.isfile(TEMOIN):
        raise Arret("Pas d'installation d'essai dans %s : commencer par le choix 1." % RACINE)


def exiger_l_activation():
    exiger_l_essai()
    if not (lire_config().get("mise_a_jour") or {}).get("adresse"):
        raise Arret("Mises à jour pas encore activées : faire d'abord le choix 2.")


def lire_config():
    with open(CONFIG, encoding="utf-8") as f:
        return json.load(f)


def regler(**champs):
    """Change le bloc mise_a_jour de config.json. Écrit en place : ses droits restent."""
    config = lire_config()
    config["mise_a_jour"] = dict(config.get("mise_a_jour") or {}, client=CLIENT, **champs)
    texte = json.dumps(config, indent=2, ensure_ascii=False)
    with open(CONFIG, "w", encoding="utf-8") as f:
        f.write(texte)


def version_installee():
    with open(os.path.join(RACINE, "formulaire", "version.json"), encoding="utf-8") as f:
        return json.load(f)["version"]


def etat_maj():
    try:
        with open(os.path.join(RACINE, "mise-a-jour", "etat.json"), encoding="utf-8") as f:
            return json.load(f)
    except OSError:
        return {}


def donnees():
    """Empreintes de ce qu'une mise à jour ne doit jamais toucher."""
    chemins = [os.path.join(RACINE, n) for n in
               ("config.json", "cle.pem", "certificat.pem", "autorite.crt", "autorite-cle.pem")]
    for dossier, _, noms in os.walk(os.path.join(RACINE, "bilans")):
        chemins += [os.path.join(dossier, n) for n in noms]
    releve = {}
    for chemin in chemins:
        with open(chemin, "rb") as f:
            releve[chemin] = hashlib.sha256(f.read()).hexdigest()
    return releve


def serveur_repond():
    resultat = subprocess.run(
        [PYTHON, "-B", os.path.join(RACINE, "serveur", "installation.py"), "sonder-sante",
         "--port", str(lire_config().get("port") or 8000)], cwd=RACINE,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return resultat.returncode == 0


def allume_depuis():
    import ctypes
    horloge = ctypes.windll.kernel32.GetTickCount64
    horloge.restype = ctypes.c_uint64
    return int(horloge() / 1000)


def serveur_demarre_le():
    return valeur("(Get-CimInstance Win32_Process -Filter \"Name LIKE 'python%'\" | "
                  "Where-Object CommandLine -match 'serveur\\\\serveur\\.py' | "
                  "Select-Object -First 1 | ForEach-Object { '{0} (processus {1})' -f "
                  "$_.CreationDate.ToString('yyyy-MM-dd HH:mm:ss'), $_.ProcessId })")


# --- 1. Installer -----------------------------------------------------------

def adresse_du_pc():
    prise = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        prise.connect(("192.0.2.1", 9))      # aucun paquet ne part : choisit l'interface
        return prise.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        prise.close()


def saisir_la_configuration():
    dire("\nLe serveur va demander un identifiant, un mot de passe D'ESSAI (8 caractères au "
         "moins), puis l'identité du cabinet : mettre du fictif, et Entrée pour le logo.\n")
    subprocess.run([PYTHON, "-B", os.path.join(RACINE, "serveur", "serveur.py"), "--config"],
                   cwd=RACINE)


def installer():
    if os.path.lexists(RACINE) and not os.path.isfile(TEMOIN):
        raise Arret("%s existe déjà et ne vient pas de cet outil : je n'y touche pas." % RACINE)
    if not os.path.lexists(RACINE):
        presentes = valeur("(Get-ScheduledTask -TaskName 'BilanPosturo*').Count")
        if presentes != "0":
            raise Arret("Des tâches BilanPosturo existent déjà sur ce PC (ou n'ont pas pu être "
                        "lues : %s). Je ne les remplace pas." % presentes)
        travail = tempfile.mkdtemp(prefix="bilan-repetition-")
        try:
            with zipfile.ZipFile(os.path.join(ICI, "version-du-pilote.zip")) as zf:
                zf.extractall(travail)
            dossier, = os.listdir(travail)
            os.mkdir(RACINE)
            with open(TEMOIN, "w", encoding="utf-8") as f:
                f.write("Installation d'essai, sans aucun bilan réel. À retirer par le choix 6.\n")
            shutil.copytree(os.path.join(travail, dossier), RACINE, dirs_exist_ok=True)
        finally:
            shutil.rmtree(travail, ignore_errors=True)
    if not os.path.isfile(CONFIG):
        saisir_la_configuration()
        if not os.path.isfile(CONFIG):
            raise Arret("Configuration non enregistrée : refaire le choix 1.")
    if not os.path.isfile(os.path.join(RACINE, "certificat.pem")):
        dire("Fabrication du certificat (télécharge un module Python, une minute)...")
        module = tempfile.mkdtemp(prefix="bilan-module-")
        try:
            subprocess.run([PYTHON, "-m", "pip", "install", "--quiet",
                            "--disable-pip-version-check", "--target", module, "cryptography"],
                           check=True)
            subprocess.run([PYTHON, "-B", os.path.join(RACINE, "serveur", "generer_autorite.py"),
                            adresse_du_pc()], cwd=RACINE, check=True, stdout=subprocess.DEVNULL,
                           env=dict(os.environ, PYTHONPATH=module, PYTHONIOENCODING="utf-8"))
        except subprocess.CalledProcessError:
            raise Arret("Certificat non fabriqué : vérifier la connexion Internet, puis refaire "
                        "le choix 1.")
        finally:
            shutil.rmtree(module, ignore_errors=True)
    bilans = os.path.join(RACINE, "bilans")
    os.makedirs(bilans, exist_ok=True)
    with open(os.path.join(bilans, "Bilan_essai_Patient-Fictif.pdf"), "wb") as f:
        f.write(b"%PDF-1.4\n% fichier d'essai, aucun patient\n")
    resultat = subprocess.run(
        [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
         os.path.join(RACINE, "installer-demarrage.ps1"), "-Python", PYTHONW,
         "-DerogationChiffrement", "PC d'essai, aucun bilan reel"], cwd=RACINE)
    if resultat.returncode != 0:
        raise Arret("L'installation a échoué : photographier le message ci-dessus.")
    dire("\nRÉUSSI : version %s installée, le serveur répond : %s."
         % (version_installee(), "oui" if serveur_repond() else "NON"))
    dire("Formulaire : https://localhost:8000 (l'avertissement du navigateur est normal ici).")


# --- 2. Activer -------------------------------------------------------------

def adresse_admise(adresse):
    """Jugée par le client installé lui-même, sans jamais réafficher l'adresse."""
    script = ("import sys; sys.path.insert(0, sys.argv[1]); import maj\n"
              "try: maj.analyser_adresse(sys.stdin.readline().strip())\n"
              "except ValueError as e: print(e); sys.exit(1)")
    resultat = subprocess.run([PYTHON, "-B", "-c", script, os.path.join(RACINE, "serveur")],
                              input=(adresse + "\n").encode("utf-8"), stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL,
                              env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    return resultat.returncode == 0, resultat.stdout.decode("utf-8", "replace").strip()


def activer(adresse=None):
    exiger_l_essai()
    if adresse is None:
        adresse = input("Coller l'adresse complète (https://… jusqu'à stable.zip) : ").strip()
    admise, motif = adresse_admise(adresse)
    if not admise:
        raise Arret("Adresse refusée (%s). Elle commence par https:// et finit par .zip."
                    % (motif or "forme"))
    shutil.copyfile(os.path.join(ICI, "cles_publication.json"),
                    os.path.join(RACINE, "serveur", "cles_publication.json"))
    # Plage fermée par défaut : rien ne s'installe avant le choix 3.
    regler(adresse=adresse, plage=plage_fermee(), calme_minutes=1, au_demarrage=False)
    dire("RÉUSSI : clé d'essai posée, adresse enregistrée. Passer au choix 3.")


def plage_fermee():
    """Une minute, à douze heures d'ici : jamais maintenant."""
    loin = datetime.datetime.now() + datetime.timedelta(hours=12)
    return "%s-%s" % (loin.strftime("%H:%M"),
                      (loin + datetime.timedelta(minutes=1)).strftime("%H:%M"))


# --- 3. Chercher et appliquer -----------------------------------------------

def recevoir():
    """Contrôle réseau, sans rien appliquer. Rend la version reçue, ou None."""
    regler(plage=plage_fermee(), au_demarrage=False)
    code, sortie = client_maj("verifier", "--forcer")
    etat = etat_maj()
    if etat.get("attente"):
        return etat["attente"]
    if code != 0:
        raise Arret("La recherche a échoué. Code : %s. Voir le tableau du guide.\n%s"
                    % (etat.get("code") or "inconnu", sortie))
    return None


def attendre_la_tache(delai=900):
    limite = time.monotonic() + delai
    time.sleep(3)
    while time.monotonic() < limite:
        if valeur("(Get-ScheduledTask -TaskName '%s').State.ToString()" % TACHE_MAJ) != "Running":
            return True
        time.sleep(5)
    return False


def appliquer_maintenant(calme=65):
    exiger_l_activation()
    avant = version_installee()
    dire("Version installée : %s. Recherche en ligne..." % avant)
    recue = recevoir()
    if recue is None:
        dire("Rien de neuf à cette adresse : c'est normal si cette version est déjà installée, "
             "ou si elle a été écartée.")
        return None
    dire("Version %s téléchargée, signature vérifiée." % recue)
    dire("Fermer le formulaire s'il est ouvert. Une minute de calme, puis la tâche Windows "
         "travaille seule...")
    regler(plage=PLAGE_OUVERTE)
    reference = donnees()
    try:
        time.sleep(calme)
        debut = time.monotonic()
        subprocess.run(["schtasks", "/Run", "/TN", TACHE_MAJ], check=True,
                       stdout=subprocess.DEVNULL)
        if not attendre_la_tache():
            raise Arret("La tâche tourne encore après 15 minutes. Faire le choix 4.")
        duree = time.monotonic() - debut
        intactes = donnees() == reference
    finally:
        regler(plage=plage_fermee())
    etat, apres = etat_maj(), version_installee()
    resultat = etat.get("resultat")
    if resultat == "appliquee" and apres == recue:
        dire("\nMISE À JOUR RÉUSSIE : %s -> %s, en %d s." % (avant, apres, duree))
    elif resultat == "revenue" and apres == avant:
        dire("\nVERSION %s DÉFECTUEUSE : le PC est revenu seul en %s, en %d s."
             % (recue, apres, duree))
    else:
        dire("\nPAS APPLIQUÉE : résultat %s, code %s, version %s."
             % (resultat, etat.get("code"), apres))
    dire("Le serveur répond : %s. Bilans, certificat et configuration intacts : %s."
         % ("oui" if serveur_repond() else "NON", "oui" if intactes else "NON"))
    return resultat


# --- 4. Relevé --------------------------------------------------------------

def lignes_techniques(nombre=60):
    try:
        with open(os.path.join(RACINE, "technique.log"), encoding="utf-8",
                  errors="replace") as f:
            return "".join(f.readlines()[-nombre:])
    except OSError:
        return "technique.log illisible\n"


def conclure(prepare_le, depart_du_compteur, appliquee):
    """Ce que prouve l'essai du choix 5. Seul un compteur reparti APRÈS la préparation montre
    que Windows a vu un démarrage : sans cela, une version appliquée l'a été avant l'arrêt."""
    if depart_du_compteur > prepare_le:
        if appliquee:
            return "la mise à jour s'est faite au rallumage."
        return ("pas appliquée, alors que le compteur est reparti de zéro. Attendre dix minutes "
                "après le rallumage, puis refaire ce relevé.")
    if appliquee:
        return ("ne prouve rien : la version s'est installée sans que Windows ait vu un "
                "démarrage.")
    return ("pas appliquée, et le compteur ne s'est pas remis à zéro (PC pas encore arrêté, ou "
            "effet du Démarrage rapide).")


def relever():
    exiger_l_essai()
    maintenant = datetime.datetime.now()
    allume = allume_depuis()
    lignes = [
        ("Relevé du", maintenant.strftime("%Y-%m-%d %H:%M:%S")),
        ("Windows", valeur("$w = Get-CimInstance Win32_OperatingSystem; "
                           "$w.Caption + ' ' + $w.Version + ' ' + $w.OSArchitecture")),
        ("Version installée", version_installee()),
        ("Le serveur répond", "oui" if serveur_repond() else "NON"),
        ("Compteur de démarrage", "%d min, soit depuis %s" % (
            allume // 60,
            (maintenant - datetime.timedelta(seconds=allume)).strftime("%Y-%m-%d %H:%M:%S"))),
        ("Dernier démarrage selon Windows", valeur(
            "(Get-CimInstance Win32_OperatingSystem).LastBootUpTime"
            ".ToString('yyyy-MM-dd HH:mm:ss')")),
        ("Serveur démarré le", serveur_demarre_le()),
        ("Tâche de mise à jour, dernier passage", valeur(
            "$i = Get-ScheduledTaskInfo -TaskName '%s'; "
            "$i.LastRunTime.ToString('yyyy-MM-dd HH:mm:ss') + ' code ' + $i.LastTaskResult"
            % TACHE_MAJ)),
        ("Démarrage rapide (1 = actif)", valeur(
            "(Get-ItemProperty 'HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Session "
            "Manager\\Power').HiberbootEnabled")),
        ("Nombre de bilans", str(sum(len(n) for _, _, n in
                                     os.walk(os.path.join(RACINE, "bilans"))))),
    ]
    texte = "".join("%s : %s\n" % ligne for ligne in lignes)
    texte += "\n" + client_maj("etat")[1] + "\n"
    if os.path.isfile(AVANT_ARRET):
        with open(AVANT_ARRET, encoding="utf-8") as f:
            avant = json.load(f)
        texte += "\nESSAI ARRÊTER PUIS RALLUMER\nAvant : %s\n" % json.dumps(
            avant, ensure_ascii=False)
        texte += "Conclusion : %s\n" % conclure(
            datetime.datetime.strptime(avant["le"], "%Y-%m-%d %H:%M:%S"),
            maintenant - datetime.timedelta(seconds=allume),
            version_installee() == avant["attendue"])
    texte += "\n--- technique.log (fin) ---\n" + lignes_techniques()
    adresse = (lire_config().get("mise_a_jour") or {}).get("adresse")
    if adresse and adresse in texte:
        raise Arret("L'adresse figurait dans le relevé : rien n'a été écrit.")
    dossier = os.path.join(ICI, "releves")
    os.makedirs(dossier, exist_ok=True)
    chemin = os.path.join(dossier, maintenant.strftime("releve-%Y-%m-%d-%H%M%S.txt"))
    with open(chemin, "w", encoding="utf-8") as f:
        f.write(texte)
    dire(texte)
    dire("Écrit dans %s" % chemin)
    return texte


# --- 5. Arrêter puis rallumer -----------------------------------------------

def preparer_l_arret():
    exiger_l_activation()
    if allume_depuis() <= 1200:
        raise Arret("PC allumé depuis moins de vingt minutes : la mise à jour pourrait partir "
                    "avant l'arrêt et fausser l'essai. Attendre un peu, puis refaire le choix 5.")
    recue = recevoir()
    if recue is None:
        raise Arret("Aucune version nouvelle à cette adresse : publier d'abord 3-demarrage.")
    regler(plage=plage_fermee(), au_demarrage=True)
    with open(AVANT_ARRET, "w", encoding="utf-8") as f:
        json.dump({"attendue": recue, "installee": version_installee(),
                   "compteur_s": allume_depuis(), "serveur": serveur_demarre_le(),
                   "le": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}, f)
    dire("PRÊT : la version %s attend le prochain démarrage." % recue)
    dire("Maintenant : menu Démarrer, Marche/Arrêt, ARRÊTER (pas Redémarrer). Rallumer une "
         "minute après, attendre dix minutes SANS ouvrir le formulaire, puis choix 4.")


# --- 6. Retirer -------------------------------------------------------------

def retirer(confirme=False):
    exiger_l_essai()
    if not confirme and input("Effacer l'installation d'essai et ses bilans fictifs ? "
                              "Taper OUI : ").strip() != "OUI":
        raise Arret("Rien n'a été retiré.")
    resultat = subprocess.run([POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                               os.path.join(RACINE, "desinstaller-demarrage.ps1")], cwd=ICI)
    if resultat.returncode != 0:
        raise Arret("Une mise à jour est en cours : recommencer dans quelques minutes.")
    powershell("Get-NetFirewallRule -DisplayName '%s' | Remove-NetFirewallRule" % REGLE)
    for _ in range(10):
        shutil.rmtree(RACINE, ignore_errors=True)
        if not os.path.lexists(RACINE):
            break
        time.sleep(2)
    if os.path.lexists(RACINE):
        raise Arret("%s n'a pas pu être effacé en entier : redémarrer, puis supprimer ce "
                    "dossier à la main." % RACINE)
    with contextlib.suppress(FileNotFoundError):
        os.remove(AVANT_ARRET)
    dire("RÉUSSI : tâches, règle de pare-feu et dossier d'essai retirés. Python reste installé.")


CHOIX = (("1", "Installer la version du cabinet pilote", installer),
         ("2", "Activer les mises à jour (clé d'essai et adresse)", activer),
         ("3", "Chercher une mise à jour et l'appliquer", appliquer_maintenant),
         ("4", "Relevé", relever),
         ("5", "Préparer l'essai « arrêter puis rallumer »", preparer_l_arret),
         ("6", "Tout retirer", retirer))


def menu():
    actions = {numero: action for numero, _, action in CHOIX}
    while True:
        dire("\n=== Répétition des mises à jour ===")
        for numero, titre, _ in CHOIX:
            dire("  %s  %s" % (numero, titre))
        dire("  0  Quitter")
        choix = input("Choix : ").strip()
        if choix == "0":
            return
        if choix not in actions:
            continue
        try:
            actions[choix]()
        except Arret as motif:
            dire("\nARRÊT : %s" % motif)
        except Exception as erreur:      # le menu reste ouvert, le message aussi
            dire("\nERREUR : %s : %s" % (type(erreur).__name__, erreur))


if __name__ == "__main__":
    for flux in (sys.stdout, sys.stderr):
        flux.reconfigure(errors="replace")
    if os.name != "nt":
        sys.exit("Windows seulement.")
    menu()
