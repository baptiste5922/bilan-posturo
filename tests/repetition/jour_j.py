"""Répétition du jour J du cabinet pilote sur un Windows d'intégration continue (C1-T4b).

    pilote.exe jour_j.py --python-aout 3.14.7

Ordre : poste d'août (d43350a), fiche §1 à §10 (variante A), retour arrière §12.3, puis une
nouvelle mise à niveau. Les blocs PowerShell viennent de la fiche elle-même (`fiche.py`),
collés dans de vraies consoles (`consoles.py`). Chaque adaptation est consignée.

JAMAIS sur un poste réel : le script désinstalle les Python, écrit dans C:\\ et le registre.

Confidentialité : le dépôt et les journaux sont publics, et le paquet d'août porte une
identité réelle dans son HTML. Rien de ce HTML n'est affiché ; par ceinture, toute ligne
écrite passe par `dire`, qui efface les mots de son en-tête.
"""

import argparse
import base64
import datetime
import hashlib
import http.client
import io
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tarfile
import time
import traceback
import urllib.request
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import consoles  # noqa: E402
import fiche  # noqa: E402
import installeur  # noqa: E402

AOUT = "d43350a"
CANDIDAT = os.environ["SHA_LIVRE"]       # posé par le workflow, seul réglage
REP = r"C:\rep"
RACINE = r"C:\BilanPosturo"
GIT = r"C:\Program Files\Git\bin\git.exe"
SH = r"C:\Program Files\Git\bin\bash.exe"
PROFIL = os.environ["USERPROFILE"]
TELECH = os.path.join(PROFIL, "Downloads")
UTILISATEUR = "cabinet"
MOT_DE_PASSE = "Essai-2026-fictif"
IDENTITE = [("nom", "Cabinet d'Essai Fictif"), ("praticien", "Praticien Témoin, spécialité inventée"),
            ("adresse", "1 allée de l'Épreuve, 00000 Nulle-Part"),
            # Composés à l'exécution : la garde du dépôt refuse toute coordonnée écrite en clair.
            ("courriel", "essai" + "@" + "exemple.invalid"), ("telephone", " ".join(["00"] * 5))]
SECRETS_CABINET = ("config.json", "cle.pem", "certificat.pem", "autorite.crt", "autorite-cle.pem")
RACCOURCI = "Serveur bilan.lnk"

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


# --------------------------------------------------------------------------
# Sortie expurgée
# --------------------------------------------------------------------------

_A_TAIRE = []


def apprendre_ce_qu_il_faut_taire():
    """Les mots de l'en-tête écrit dans le HTML d'août. Jamais affichés."""
    html = subprocess.run([GIT, "show", AOUT + ":formulaire/index.html"], capture_output=True,
                          check=True, stdin=subprocess.DEVNULL).stdout.decode("utf-8", "replace")
    bloc = re.search(r'id="infos_podo"(.*?)</section>', html, re.S).group(1)
    morceaux = re.findall(r"<p[^>]*>(.*?)</p>", bloc, re.S)
    morceaux += re.findall(r'<meta name="author" content="([^"]*)"', html)
    mots = set()
    communs = {"mail", "podologue", "pédicure", "pedicure", "posturologue", "cabinet", "podologie"}
    for morceau in morceaux:
        brut = re.sub(r"<[^>]+>", " ", morceau).strip()
        for mot in re.split(r"[\s,;:]+", brut):
            if len(mot) >= 5 and mot.lower() not in communs:
                mots.add(mot.lower())
    if not mots:
        raise SystemExit("En-tête d'août illisible : la garde d'expurgation serait vide.")
    _A_TAIRE.extend(sorted(mots, key=len, reverse=True))


def expurger(texte):
    for mot in _A_TAIRE:
        texte = re.sub(re.escape(mot), "[tu]", texte, flags=re.I)
    return texte


def dire(*morceaux):
    print(expurger(" ".join(str(m) for m in morceaux)), flush=True)


# --------------------------------------------------------------------------
# Relevé
# --------------------------------------------------------------------------

class Releve(object):
    def __init__(self):
        self.lignes, self.adaptations, self.notes = [], [], []

    def juger(self, section, quoi, attendu, vu, ok, duree=None):
        verdict = {True: "OK", False: "ÉCHEC", None: "noté"}[ok]
        self.lignes.append((section, quoi, attendu, vu, verdict, duree))
        dire("== [{}] §{} {} | attendu : {} | vu : {}{}".format(
            verdict, section, quoi, attendu, vu,
            "" if duree is None else " | {:.1f} s".format(duree)))

    def adapter(self, texte):
        if texte not in self.adaptations:
            self.adaptations.append(texte)

    def noter(self, texte):
        self.notes.append(texte)
        dire("NOTE :", texte)

    def bilan(self):
        net = lambda v: str(v).replace("|", "/").replace("\n", " ")
        sortie = ["| Verdict | § | Commande | Attendu | Vu | Durée machine |",
                  "|---|---|---|---|---|---|"]
        for section, quoi, attendu, vu, verdict, duree in self.lignes:
            sortie.append("| {} | {} | {} | {} | {} | {} |".format(
                verdict, section, net(quoi), net(attendu), net(vu),
                "" if duree is None else "{:.1f} s".format(duree)))
        sortie += ["", "Adaptations :"] + ["- " + a for a in self.adaptations]
        sortie += ["", "Notes :"] + ["- " + n for n in self.notes]
        texte = expurger("\n".join(sortie))
        print(texte, flush=True)
        resume = os.environ.get("GITHUB_STEP_SUMMARY")
        if resume:
            with io.open(resume, "a", encoding="utf-8") as f:
                f.write(texte + "\n")
        echecs = [ligne for ligne in self.lignes if ligne[4] == "ÉCHEC"]
        dire("{} constats, {} échecs".format(len(self.lignes), len(echecs)))
        return 1 if echecs else 0


R = Releve()


# --------------------------------------------------------------------------
# Outils du pilote (hors fiche)
# --------------------------------------------------------------------------

def environnement_propre():
    # Sous Windows, les clés de os.environ sont en majuscules.
    return {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}


def ps(script, delai=600):
    """PowerShell du PILOTE (jamais la fiche)."""
    r = subprocess.run([consoles.POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass",
                        "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + script],
                       capture_output=True, stdin=subprocess.DEVNULL, env=environnement_propre(),
                       timeout=delai, creationflags=consoles.SANS_FENETRE)
    return (r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")).strip()


def sha256(chemin):
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


def empreintes(dossier):
    return {os.path.relpath(os.path.join(d, n), dossier): sha256(os.path.join(d, n))
            for d, _, noms in os.walk(dossier) for n in noms}


def telecharger(url, destination):
    requete = urllib.request.Request(url, headers={"User-Agent": "repetition-ci"})
    with urllib.request.urlopen(requete, timeout=120) as r, open(destination, "wb") as f:
        shutil.copyfileobj(r, f)


# L'autorité d'août, là où elle a été créée (variante B : hors de la racine finale).
AUTORITE = [os.path.join(RACINE, "autorite.crt")]


def requete(chemin, hote="localhost", auth=True, methode="GET", corps=None, entetes=None,
            delai=15):
    """Une requête HTTPS jugée avec la seule autorité créée en août."""
    contexte = ssl.create_default_context(cafile=AUTORITE[0])
    # Un navigateur n'applique pas le mode strict que Python 3.13 ajoute par défaut.
    contexte.verify_flags &= ~getattr(ssl, "VERIFY_X509_STRICT", 0)
    liaison = http.client.HTTPSConnection(hote, 8000, context=contexte, timeout=delai)
    entetes = dict(entetes or {})
    if auth:
        paire = "{}:{}".format(UTILISATEUR, MOT_DE_PASSE).encode("utf-8")
        entetes["Authorization"] = "Basic " + base64.b64encode(paire).decode("ascii")
    try:
        liaison.request(methode, chemin, body=corps, headers=entetes)
        reponse = liaison.getresponse()
        return reponse.status, reponse.read()
    finally:
        liaison.close()


def joindre(chemin="/sante", delai=60, **options):
    fin, erreur = time.time() + delai, None
    while time.time() < fin:
        try:
            return requete(chemin, **options)
        except (OSError, http.client.HTTPException) as e:
            erreur = e
            time.sleep(1)
    return None, str(erreur).encode("utf-8")


def deposer(patient):
    nom = "Bilan_{}_{}.pdf".format(datetime.date.today().isoformat(), patient)
    contenu = b"%PDF-1.4\n% " + patient.encode("ascii") + b"\n" + os.urandom(2048)
    statut, corps = requete("/depot", methode="POST", corps=contenu, entetes={
        "Content-Type": "application/pdf",
        "X-Fichier": base64.b64encode(nom.encode("utf-8")).decode("ascii")})
    return statut == 200, nom


def port_ecoute():
    return "True" in ps("[bool](Get-NetTCPConnection -State Listen -LocalPort 8000 "
                        "-ErrorAction SilentlyContinue)")


def processus_serveur():
    return ps("Get-CimInstance Win32_Process -Filter \"Name LIKE 'python%'\" | "
              "Where-Object CommandLine -match 'serveur\\.py' | ForEach-Object { "
              "$_.ExecutablePath + ' ; ' + (Invoke-CimMethod -InputObject $_ -MethodName GetOwner).User }")


# --------------------------------------------------------------------------
# Préparation : l'exécuteur devient un poste de cabinet
# --------------------------------------------------------------------------

def preparer_le_poste():
    debut = time.time()
    dire(ps(r"""
$cles = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*',
        'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*'
foreach ($passe in 1..5) {
    # Dans l'ordre des dépendances : les actions de désinstallation lancent python.exe.
    $ordre = 'pip', 'Test Suite', 'Utility', 'Documentation', 'Tcl', 'Standard Library', 'Development', 'Executables', 'Core', 'Launcher'
    $produits = Get-ItemProperty $cles | Where-Object { $_.DisplayName -match '^Python' } |
        Sort-Object { $n = $_.DisplayName; $i = 0; foreach ($m in $ordre) { if ($n -match $m) { break }; $i++ }; $i }
    foreach ($p in $produits) {
        if ($p.PSChildName -like '{*}') {
            $r = Start-Process msiexec -ArgumentList '/x', $p.PSChildName, '/qn', '/norestart' -Wait -PassThru
            if ($r.ExitCode -ne 0) { "msiexec {0} : {1}" -f $p.DisplayName, $r.ExitCode }
        }
    }
    Start-Sleep -Seconds 5
}
Remove-Item HKLM:\SOFTWARE\Python, HKLM:\SOFTWARE\WOW6432Node\Python, HKCU:\SOFTWARE\Python -Recurse -Force -ErrorAction SilentlyContinue
foreach ($portee in 'Machine', 'User') {
    $chemins = [Environment]::GetEnvironmentVariable('Path', $portee) -split ';' |
        Where-Object { $_ -and $_ -notmatch 'python' }
    [Environment]::SetEnvironmentVariable('Path', ($chemins -join ';'), $portee)
}
Set-ExecutionPolicy Restricted -Scope LocalMachine -Force -ErrorAction SilentlyContinue
""", delai=1800))
    reste = ps("(Get-ItemProperty HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\* "
               "| Where-Object DisplayName -match '^Python').DisplayName")
    R.adapter("Poste : les Python préinstallés de l'exécuteur sont désinstallés et retirés du "
              "PATH ; stratégie d'exécution remise à « Restricted » (défaut d'un Windows client).")
    R.juger("prép", "retrait des Python de l'exécuteur", "aucun Python installé",
            reste or "aucun", not reste, time.time() - debut)
    dire(ps("Get-CimInstance Win32_OperatingSystem | Format-List Caption, Version, OSArchitecture"))
    dire("Stratégie :", ps("Get-ExecutionPolicy -List | Out-String"))


ZIPPER = """import os, sys, zipfile
mode, args = sys.argv[1], sys.argv[2:]
if mode == "creer":                       # zip -r -q -X sortie dossier
    sortie, dossier = args[-2], args[-1]
    with zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED) as z:
        for d, _, noms in os.walk(dossier):
            z.write(d, d.replace(os.sep, "/") + "/")
            for n in noms:
                z.write(os.path.join(d, n), os.path.join(d, n).replace(os.sep, "/"))
else:                                     # unzip -l|-p archive [membre]
    action, archive, membres = args[0], args[1], args[2:]
    with zipfile.ZipFile(archive) as z:
        if membres and membres[0] not in z.namelist():
            sys.exit(11)
        if action == "-p":
            sys.stdout.buffer.write(z.read(membres[0]))
        else:
            for n in membres or z.namelist():
                print(n)
"""


def controler_le_sha_de_la_fiche():
    """La commande `SHA=$(sed …)` de la fiche, jouée telle quelle : elle doit rendre le SHA joué."""
    texte = io.open(fiche.CHEMIN, encoding="utf-8").read()
    commandes = set(re.findall(r"^SHA=\$\(sed .*\)$", texte, re.M))
    lus = []
    for commande in commandes:
        r = subprocess.run([SH, "-c", commande + '; printf %s "$SHA"'], capture_output=True,
                           stdin=subprocess.DEVNULL,
                           cwd=os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")),
                           env=dict(os.environ, PATH=r"C:\Program Files\Git\usr\bin"))
        lus.append(r.stdout.decode("utf-8", "replace"))
    R.juger("0.1", "le SHA que la fiche donne à ses commandes sh", CANDIDAT[:7],
            ", ".join(l[:7] or "rien" for l in lus) or "aucune commande", lus == [CANDIDAT])


def construire_les_paquets():
    """Sur ce poste, sans artefact : le paquet d'août porte une identité réelle."""
    outils = os.path.join(REP, "outils")
    os.makedirs(outils, exist_ok=True)
    # Git pour Windows n'a ici ni « zip » ni « unzip » : faire-paquet.sh les appelle.
    with io.open(os.path.join(outils, "zipper.py"), "w", encoding="utf-8") as f:
        f.write(ZIPPER)
    for nom, mode in (("zip", "creer"), ("unzip", "lire")):
        with io.open(os.path.join(outils, nom), "w", encoding="ascii", newline="\n") as f:
            f.write("#!/bin/sh\nexec /c/rep/py/pilote.exe 'C:\\rep\\outils\\zipper.py' %s \"$@\"\n" % mode)
    env = dict(os.environ)
    env["PATH"] = ";".join([outils, r"C:\Program Files\Git\usr\bin", r"C:\Windows\System32"])
    resultat = {}
    for nom, commit, arguments in (("aout", AOUT, []), ("candidat", CANDIDAT, ["cabinet-01"])):
        bac = os.path.join(REP, "bac-" + nom)
        archive = bac + ".tar"
        subprocess.run([GIT, "-c", "core.autocrlf=false", "-c", "core.eol=lf", "archive",
                        "--format=tar", "-o", archive, commit], check=True,
                       stdin=subprocess.DEVNULL)
        with tarfile.open(archive) as t:
            t.extractall(bac, filter="data")
        r = subprocess.run([SH, "outils/faire-paquet.sh"] + arguments, cwd=bac, env=env,
                           capture_output=True, stdin=subprocess.DEVNULL)
        sortie = r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")
        zips = [n for n in os.listdir(bac) if n.startswith("BilanPosturo-") and n.endswith(".zip")]
        R.juger("0.2", "faire-paquet.sh ({})".format(commit[:7]), "Archive créée",
                zips[0] if zips else sortie[-600:], r.returncode == 0 and len(zips) == 1)
        if not zips:
            dire(sortie)
            d = subprocess.run([SH, "-c", "command -v zip unzip find awk"],
                               cwd=bac, env=env, capture_output=True, stdin=subprocess.DEVNULL)
            dire(d.stdout.decode("utf-8", "replace") + d.stderr.decode("utf-8", "replace"))
            raise RuntimeError("paquet non construit")
        resultat[nom] = os.path.join(bac, zips[0])
    R.adapter("§0.2 : paquets fabriqués sur l'exécuteur (et non sur le Mac), « zip » remplacé par "
              "un équivalent Python ; l'empreinte de l'archive n'est donc pas celle du jour J.")
    return resultat


def installer_aout(paquet, version_python, racine=RACINE):
    debut = time.time()
    installe = os.path.join(REP, "python-aout.exe")
    telecharger("https://www.python.org/ftp/python/{0}/python-{0}-amd64.exe".format(version_python),
                installe)
    # Élevé : l'installeur lancé avec le jeton restreint de l'exécuteur s'arrête aussitôt. La
    # portée « utilisateur seul » est la même (même compte, même profil).
    code = subprocess.run([installe, "/quiet", "InstallAllUsers=0", "PrependPath=1",
                           "Include_test=0", "InstallLauncherAllUsers=1"],
                          capture_output=True, stdin=subprocess.DEVNULL, timeout=600).returncode
    dire("installeur d'août, code", code)
    R.adapter("Annexe B.1 : Python d'août installé par « /quiet InstallAllUsers=0 » lancé élevé "
              "(mêmes options que « Install Now » avec « Add python.exe to PATH », lanceur pour tous comme coché par défaut).")
    mineur = "".join(version_python.split(".")[:2])
    ancien = os.path.join(os.environ["LOCALAPPDATA"], "Programs", "Python", "Python" + mineur)
    R.juger("B.1", "Python {} pour l'utilisateur seul".format(version_python), "sous AppData",
            ancien, os.path.exists(os.path.join(ancien, "python.exe")), time.time() - debut)

    adresse = ps("(Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notmatch "
                 "'^(127|169)\\.' } | Select-Object -First 1).IPAddress")
    shutil.copy(paquet, TELECH)
    nom = os.path.basename(paquet)
    c = consoles.Console("installation d'août", admin=False)
    etapes = [
        ('Expand-Archive "{0}\\{1}" "{0}\\aout"\nCopy-Item "{0}\\aout\\{2}" "{3}" -Recurse\n'
         'Remove-Item "{0}\\aout", "{0}\\{1}" -Recurse -Force'.format(TELECH, nom, nom[:-4], racine), ()),
        ("cd '{}'\npython --version\npython -m pip install --quiet cryptography".format(racine), ()),
        ("python serveur/serveur.py --config", [(r"Identifiant \[", ""), (r"Mot de passe", MOT_DE_PASSE),
                                                (r"Confirmation", MOT_DE_PASSE)]),
        ("python serveur/generer_autorite.py " + adresse, ()),
        ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath("
         "'Desktop') + '\\{}')\n$s.TargetPath = '{}\\demarrer-serveur.bat'\n$s.WorkingDirectory = "
         "'{}'\n$s.Save()".format(RACCOURCI, racine, racine), ()),
    ]
    for bloc, reponses in etapes:
        texte, code, _ = c.executer(bloc, delai=420, reponses=reponses)
        dire(texte)
    c.fermer()
    ps("Import-Certificate -FilePath '{}\\autorite.crt' -CertStoreLocation "
       "Cert:\\LocalMachine\\Root | Out-Null".format(racine))
    R.adapter("Annexe B.1 : autorité importée dans Cert:\\LocalMachine\\Root (l'import dans "
              "CurrentUser ouvre une fenêtre de confirmation).")
    serveur = lancer_serveur_d_aout(racine)
    bilans = []
    for i in range(1, 4):
        ok, depose = deposer("Fictif-Aout-{}".format(i))
        bilans.append(ok)
    R.juger("B.1", "trois bilans fictifs déposés sur le serveur d'août", "3 réponses 200",
            "{} sur 3".format(sum(bilans)), all(bilans), time.time() - debut)
    return serveur, ancien, adresse


def arreter_en_console(c, depart, vu):
    """Ctrl+C, puis ce que cmd et le lanceur demandent. Rend ce qui s'est affiché ensuite."""
    c.controle_c()
    time.sleep(2)
    apres = "\n".join(c.lignes()[depart:])[len(vu):]
    if re.search(r"\(Y/N\)\?|\(O/N\)", apres):
        c.taper("N\n")
        time.sleep(2)
    c.taper("\n")
    time.sleep(2)
    apres = "\n".join(c.lignes()[depart:])[len(vu):]
    c.executer("")
    return apres


def qui_repond(hote):
    """Le serveur d'août n'a pas de /sante (il demande un mot de passe) ; le candidat, si."""
    statut, _ = joindre("/sante", delai=15, auth=False, hote=hote)
    return {200: "candidat", 401: "août", None: "personne"}.get(statut, statut)


def ecouteurs():
    return ps("Get-NetTCPConnection -State Listen -LocalPort 8000 -ErrorAction SilentlyContinue | "
              "ForEach-Object { $_.LocalAddress }").split()


def lancer_serveur_d_aout(racine=RACINE):
    """Le double-clic sur demarrer-serveur.bat : console ordinaire neuve."""
    c = consoles.Console("serveur d'août", admin=False,
                         commande='cmd.exe /c ""{}\\demarrer-serveur.bat""'.format(racine),
                         dossier=racine)
    AUTORITE[0] = os.path.join(racine, "autorite.crt")
    statut, _ = joindre("/index.html", delai=60)
    if statut != 200:
        dire("\n".join(c.lignes()[-30:]))
    return c


# --------------------------------------------------------------------------
# Jouer la fiche
# --------------------------------------------------------------------------

class Seance(object):
    def __init__(self, blocs, paquet, ancien_python, adresse, ancienne=None):
        self.ancienne = ancienne
        self.racine_du_bloc = None
        self.blocs = blocs
        self.paquet = paquet
        self.nom_paquet = os.path.basename(paquet)[:-4]
        self.empreinte_zip = sha256(paquet)
        self.ancien_python = os.path.join(ancien_python, "python.exe")
        self.adresse = adresse
        self.jour = datetime.date.today().strftime("%Y%m%d")
        self.ordinaire = self.admin = None

    def bloc(self, section, i=0):
        return self.blocs[section][i]

    def variables(self):
        b = self.bloc("1.2", 1)
        for avant, apres in (("<ExecutablePath relevé au 1.4>", self.ancien_python),
                             ("BilanPosturo-AAAA-MM-JJ", self.nom_paquet),
                             ("<SHA-256 de l'archive (0.2)>", self.empreinte_zip),
                             ("AAAAMMJJ\"", self.jour + "\""),
                             ("<dossier relevé ci-dessus>", TELECH)):
            b = fiche.adapter(b, avant, apres)
        if self.ancienne:
            b = fiche.adapter(b, '$ancienne     = ""', '$ancienne     = "{}"'.format(self.ancienne))
        if self.racine_du_bloc:
            b = fiche.adapter(b, '"C:\\BilanPosturo"                    #',
                              '"{}"  #'.format(self.racine_du_bloc))
        return b

    def jouer(self, section, console, texte, delai=180, reponses=(), montrer=True):
        debut = time.time()
        ecran, code, ok = console.executer(texte, delai=delai, reponses=reponses)
        duree = time.time() - debut
        dire("\n--- §{} dans la console « {} » (code {}, {:.1f} s)".format(
            section, console.nom, code, duree))
        if montrer:
            dire(ecran)
        return ecran, code, ok, duree

    def console(self, admin):
        nom = "admin" if admin else "ordinaire"
        c = consoles.Console(nom, admin=admin)
        ecran, _, _, duree = self.jouer("1.2", c, self.variables(), montrer=False)
        avertie = bool(re.search(r"^(WARNING|AVERTISSEMENT)", ecran, re.M))
        R.juger("1.2", "bloc de variables, console {}".format(nom), "aucun avertissement",
                "avertissement" if avertie or "CategoryInfo" in ecran else "muet",
                not avertie and "CategoryInfo" not in ecran, duree)
        if admin:
            self.admin = c
        else:
            self.ordinaire = c
        return c

    # --- §1 ----------------------------------------------------------------

    def constats(self):
        c = consoles.Console("ordinaire", admin=False)
        ecran, _, _, d = self.jouer("1.2", c, self.bloc("1.2", 0))
        R.juger("1.2", "dossier des téléchargements", TELECH, "affiché" if TELECH in ecran else "autre",
                TELECH in ecran, d)
        c.fermer()
        c = self.console(False)

        e, _, _, d = self.jouer("1.3", c, self.bloc("1.3"))
        R.juger("1.3", "édition, architecture, compte", "Windows 11, architecture, une ligne whoami",
                "ligne S-1-5-32-544 : {}".format("oui" if "S-1-5-32-544 " in e.split("Select-String")[-1] else "non"),
                "S-1-5-32-544" in e.split("Select-String", 1)[-1].split("\n", 1)[-1], d)

        e, _, _, d = self.jouer("1.4", c, self.bloc("1.4"))
        vus = {"processus serveur.py": "serveur.py" in e.split("Win32_Process", 1)[-1].split("Get-NetTCP")[0],
               "port 8000": bool(re.search(r"^\S+\s+8000\s+\d+", e, re.M)),
               "racine": RACINE + r"\serveur\serveur.py" in e,
               "raccourci": "-> " + RACINE in e}
        R.juger("1.4", "racine, processus, raccourcis", "tous vus", vus, all(vus.values()), d)

        annoncees = fiche.empreintes_annoncees()
        e, _, _, d = self.jouer("1.5", c, self.bloc("1.5"))
        egales = sum(v.lower() in e.lower() for v in annoncees.values())
        R.juger("1.5", "empreintes de l'installation d'août", "4 égales à la table",
                "{} sur {}".format(egales, len(annoncees)), egales == 4, d)

        e, _, _, d = self.jouer("1.6", c, self.bloc("1.6"))
        R.juger("1.6", "Python présents", "Python de profil reconnu",
                "AppData" if r"AppData\Local\Programs\Python" in e else "non vu",
                r"AppData\Local\Programs\Python" in e, d)
        for section, attendu, motif in (("1.7", "espace libre et taille", r"\d+ Mo"),
                                        ("1.8", "six clés, pas de cabinet, port 8000, bilans",
                                         r"port = 8000 ; dossier_pdf = bilans"),
                                        ("1.9", "cinq True", r"(?:^True\s*$\n){4}^True"),
                                        ("1.10", "profil et IPv4", r"IPv4")):
            e, _, _, d = self.jouer(section, c, self.bloc(section))
            ok = bool(re.search(motif, e, re.M)) and "CategoryInfo" not in e
            if section == "1.8":
                ok = ok and not re.search(r"^cabinet\s*$", e, re.M)
            R.juger(section, "constat", attendu, "conforme" if ok else "voir l'écran", ok, d)
            if section == "1.10" and "Public" in e:
                R.noter("§1.10 : réseau Public sur l'exécuteur.")
                ps("Get-NetConnectionProfile | Set-NetConnectionProfile -NetworkCategory Private")
                R.adapter("§1.10 : profil réseau passé en « Private » par commande (la fiche passe "
                          "par les Paramètres).")
        a = self.console(True)
        e, code, _, d = self.jouer("1.11", a, self.bloc("1.11"))
        R.juger("1.11", "manage-bde -status C:", "protection activée (sinon D-P3)",
                "protection désactivée" if re.search(r"Protection Off", e) else "voir l'écran", None, d)

    # --- §3 ----------------------------------------------------------------

    def python_pour_tous(self):
        destination = os.path.join(TELECH, "python-3.14.11-amd64.exe")
        debut = time.time()
        page = os.path.join(REP, "page.html")
        telecharger("https://www.python.org/downloads/release/python-31411/", page)
        html = io.open(page, encoding="utf-8", errors="replace").read()
        rang = next((r for r in html.split("<tr") if "python-3.14.11-amd64.exe" in r), "")
        texte_rang = re.sub(r"<[^>]+>|\s|&#8203;|<wbr>", "", rang)
        publiee = re.search(r"[0-9a-f]{64}", texte_rang)
        R.juger("A/P15", "page de la version 3.14.11", "« Windows installer (64-bit) » et empreinte",
                "les deux" if publiee and "Windows installer (64-bit)" in html else "manquant",
                bool(publiee) and "Windows installer (64-bit)" in html)
        telecharger("https://www.python.org/ftp/python/3.14.11/python-3.14.11-amd64.exe", destination)
        R.adapter("§3.1 : installeur téléchargé par le pilote (et non par Edge InPrivate) ; "
                  "empreinte comparée à celle lue dans la page par le pilote.")
        e, _, _, d = self.jouer("3.2", self.ordinaire, self.bloc("3", 0))
        egale = bool(publiee) and publiee.group(0).upper() in e.upper()
        R.juger("3.2", "signature et empreinte de l'installeur", "Valid, PSF, empreinte publiée",
                "Valid={} PSF={} empreinte={}".format("Valid" in e, "Python Software Foundation" in e, egale),
                "Valid" in e and "Python Software Foundation" in e and egale, d)
        if len(self.blocs["3"]) == 3 and r"Python\Python314" in self.ancien_python:
            self.desinstaller_le_python_d_aout()
        debut = time.time()
        vu = installeur.suivre_la_fiche(destination, dire)
        python = r"C:\Program Files\Python314\python.exe"
        R.juger("3.3-3.5", "écrans de l'installeur, cases de la fiche", "cases présentes, succès",
                "; ".join(vu["ecarts"]) if vu["ecarts"] else "conforme, chemin {}".format(vu["chemin"]),
                not vu["ecarts"] and os.path.exists(python), time.time() - debut)
        if not os.path.exists(python):
            R.noter("Contournement du pilote : installation silencieuse InstallAllUsers=1.")
            subprocess.run([destination, "/quiet", "InstallAllUsers=1", "PrependPath=1",
                            "Include_test=0"], capture_output=True, stdin=subprocess.DEVNULL,
                           timeout=600)
        e, _, _, d = self.jouer("3.5", self.ordinaire, self.bloc("3", -1))
        ok = "Python 3.14.11" in e and re.search(r"^True", e, re.M) is not None
        R.juger("3.5", "version et pythonw.exe", "Python 3.14.11, True", "conforme" if ok else "non", ok, d)

    def desinstaller_le_python_d_aout(self):
        """§3, étape 3 : serveur d'août fermé, puis « Désinstaller » dans les Paramètres."""
        debut = time.time()
        comment = self.serveur_d_aout.fermer()
        commande = ps("(Get-ItemProperty HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\"
                      "Uninstall\\* | Where-Object { $_.DisplayName -match "
                      "'^Python 3\\.14\\.\\d+ \\(64-bit\\)$' }).QuietUninstallString")
        r = subprocess.run(commande, capture_output=True, stdin=subprocess.DEVNULL, timeout=600)
        R.adapter("§3, étape 3 : fenêtre du serveur d'août fermée par le pilote ({}), puis "
                  "désinstallation silencieuse (celle que lance « Désinstaller » des Paramètres, "
                  "sans sa fenêtre).".format(comment))
        e, _, _, d = self.jouer("3.3", self.ordinaire, self.bloc("3", 1))
        ok = re.search(r"^False\s*$", e, re.M) is not None
        R.juger("3.3", "désinstallation du Python 3.14 de profil", "False",
                "code {}, {}".format(r.returncode, "False" if ok else "encore là"), ok,
                time.time() - debut)

    # --- §4 ----------------------------------------------------------------

    def poser_l_archive(self):
        cible = os.path.join(TELECH, self.nom_paquet + ".zip")
        shutil.copy(self.paquet, cible)
        with open(cible + ":Zone.Identifier", "w") as f:
            f.write("[ZoneTransfer]\nZoneId=3\n")
        R.adapter("§4 : archive copiée dans Téléchargements par le pilote, marquée « Internet ».")

    def archive(self):
        self.poser_l_archive()
        e, _, _, d = self.jouer("4", self.ordinaire, self.bloc("4"))
        interdits = re.search(r"^FullName", e, re.M)
        ok = (re.search(r"^True\s*$", e, re.M) is not None and "installer-demarrage.ps1" in e
              and "TIERS.md" in e and not interdits and "CategoryInfo" not in e)
        R.juger("4", "empreinte, extraction, contenu", "True, liste attendue, rien d'interdit",
                "conforme" if ok else "voir l'écran", ok, d)

    # --- §5 et §6 ------------------------------------------------------------

    def copie(self, section, texte, quoi):
        """Une commande robocopy de la fiche, dans la console où la fiche la met : ordinaire.
        Si elle échoue, le constat est fait, puis la console admin prend le relais."""
        e, code, _, d = self.jouer(section, self.ordinaire, texte)
        ok = code is not None and code < 8
        cause = ""
        if "Opening Log File" in e:
            cause = " (robocopy ne peut pas ouvrir son journal à la racine de C:)"
        elif re.search(r"ERROR 5|Access is denied", e):
            cause = " (accès refusé)"
        R.juger(section, quoi, "code 0 à 7", "code {}{}".format(code, cause), ok, d)
        if not ok:
            R.noter("§{} : contournement du pilote, même bloc en console admin.".format(section))
            if self.admin is None:
                self.console(True)
            e, code, _, d = self.jouer(section, self.admin, texte)
            R.juger(section, quoi + " (contournement : console admin)", "code 0 à 7",
                    "code {}".format(code), code is not None and code < 8, d)

    def arret_et_sauvegarde(self, serveur_d_aout):
        debut = time.time()
        comment = serveur_d_aout.fermer()
        R.adapter("§5.1 : la fenêtre noire du serveur d'août est fermée par le pilote ({}).".format(comment))
        e, _, _, d = self.jouer("5.1", self.ordinaire, self.bloc("5.1"))
        libre = not re.search(r"^(?!PS ).*\bListen\b", e, re.M)
        R.juger("5.1", "port libéré après fermeture de la fenêtre", "rien", "rien" if libre else "tenu",
                libre, time.time() - debut)
        self.copie("5.2", self.bloc("5.2"), "sauvegarde robocopy")
        console = self.ordinaire
        e, _, _, d = self.jouer("5.3", console, self.bloc("5.3"))
        nombres = re.findall(r"^(\d+)\s*$", e, re.M)
        ok = len(nombres) == 3 and nombres[0] == nombres[1] and nombres[2] == "0" \
            and "SideIndicator" not in e and "CategoryInfo" not in e
        R.juger("5.3", "comptes et empreintes de la sauvegarde", "deux nombres égaux, Compare muet, 0",
                "{} ; {}".format(nombres, "muet" if "SideIndicator" not in e else "écarts"), ok, d)

    def pose(self):
        self.copie("6.1", self.bloc("6.1", 0), "pose par-dessus (variante A)")
        self.controle_de_pose()

    def controle_de_pose(self):
        e, _, _, d = self.jouer("6.1", self.ordinaire, self.bloc("6.1", 1))
        with zipfile.ZipFile(self.paquet) as z:
            attendues = [hashlib.sha256(z.read(self.nom_paquet + "/" + f)).hexdigest()
                         for f in ("serveur/serveur.py", "formulaire/index.html",
                                   "formulaire/script.js", "formulaire/schema.json")]
        vraies = len(re.findall(r"^True\s*$", e, re.M))
        egales = sum(h.upper() in e.upper() for h in attendues)
        ok = vraies == 6 and egales == 4 and "SideIndicator" not in e and "1.1.0" in e \
            and "CategoryInfo" not in e and not re.search(r"^MANQUE", e, re.M)
        R.juger("6.1", "contrôle de pose", "version, six True, 4 empreintes, Compare muet",
                "True x{}, empreintes {}/4, {}".format(vraies, egales,
                                                       "muet" if "SideIndicator" not in e else "écarts"), ok, d)

    # --- §7 ----------------------------------------------------------------

    def configuration(self):
        reponses = [(r"Identifiant \[", ""), (r"Mot de passe", MOT_DE_PASSE),
                    (r"Confirmation", MOT_DE_PASSE)]
        reponses += [(r"^\s*{} \[".format(cle), valeur) for cle, valeur in IDENTITE]
        reponses += [(r"^\s*logo \[", ""), (r"^\s*convention_nommage \[", "")]
        e, code, _, d = self.jouer("7", self.ordinaire, self.bloc("7", 0), reponses=reponses)
        ok = "Configuration" in e
        R.juger("7", "--config (mot de passe et identité)", "Configuration écrite dans config.json",
                "code {}".format(code), ok and code == 0, d)
        with io.open(os.path.join(RACINE, "config.json"), encoding="utf-8") as f:
            cabinet = json.load(f).get("cabinet", {})
        fideles = [cle for cle, valeur in IDENTITE if cabinet.get(cle) == valeur]
        R.juger("7/P2", "identité accentuée tapée au clavier, relue dans config.json",
                "cinq champs à l'identique", "{} sur 5".format(len(fideles)), len(fideles) == 5)
        e, _, _, d = self.jouer("7", self.ordinaire, self.bloc("7", 1))
        ok = re.search(r"journal_technique=True page_etat=True reemission=True\s+conservation=6 "
                       r"licence_mode=\[\] mise_a_jour=\[\]", e.replace("\n", ""))
        R.juger("7", "relecture sans l'empreinte", "True True True 6, [] et []",
                "conforme" if ok else "voir l'écran", bool(ok), d)

    # --- §8 ----------------------------------------------------------------

    def demarrage_en_console(self):
        c = self.ordinaire
        debut = time.time()
        depart = len(c.lignes()) - 1
        c.taper(self.bloc("8.1") + "\n")
        try:
            c.attendre(r"Ctrl\+C pour arr|Appuyez sur une touche", 60, depart)
        except TimeoutError as erreur:
            R.juger("8.1", "démarrage en console", "serveur démarré", str(erreur)[-400:], False)
        ecran = "\n".join(c.lignes()[depart:])
        dire("\n--- §8.1\n" + ecran)
        statut, corps = joindre("/sante", delai=20, auth=False)
        avertissements = [l for l in ecran.split("\n") if "AVERTISSEMENT" in l]
        ok = "serveur démarré" in ecran.replace("Ã©", "é") or "version" in ecran
        R.juger("8.1", "démarrage en console ordinaire", "démarré, sans avertissement d'identité ni "
                "de logo, /sante ok", "avertissements : {} ; /sante {}".format(avertissements or "aucun", statut),
                ok and statut == 200 and not any("identit" in a or "logo" in a for a in avertissements),
                time.time() - debut)
        apres = arreter_en_console(c, depart, ecran)
        dire(apres)
        if re.search(r"\(Y/N\)\?|\(O/N\)", apres):
            annonce = "Terminate batch job" in io.open(fiche.CHEMIN, encoding="utf-8").read()
            R.juger("8.1", "Ctrl+C", "ce que dit la fiche",
                    "« Arrêt du serveur. » puis « Terminate batch job (Y/N)? »{}".format(
                        ", annoncé" if annonce else ", NON annoncé"),
                    annonce and "Arrêt du serveur" in apres)
        R.juger("8.1", "serveur arrêté", "port libre", "libre" if not port_ecoute() else "tenu",
                not port_ecoute())

    def controle_a_sec(self):
        a = self.admin
        e, code, _, d = self.jouer("8.2", a, self.bloc("8.2"), delai=240)
        ok = code == 0 and "acceptés" in e
        chiffrement = re.search(r"Chiffrement : (.*)", e)
        R.juger("8.2", "installer-demarrage.ps1 -Verifier", "code 0, contrôles acceptés",
                "code {}, chiffrement : {}".format(code, chiffrement.group(1) if chiffrement else "?"), ok, d)
        profil = os.path.join(os.path.dirname(self.ancien_python), "pythonw.exe")
        b = fiche.adapter(self.bloc("B.3"), "<pythonw.exe de profil relevé au 1.6>", profil)
        e, code, _, d = self.jouer("B.3", a, b, delai=240)
        if os.path.exists(profil):
            attendu = "Un compte ordinaire pourrait modifier"
        else:       # désinstallé au §3 : il n'y a plus de Python de profil à refuser
            attendu = "python.exe introuvable a cote de pythonw.exe"
        R.juger("B.3", "-Verifier avec le Python de profil", "refus « {} »".format(attendu),
                "refus attendu" if attendu in e else "code {}".format(code), attendu in e, d)

    def installation(self):
        a = self.admin
        e, code, _, d = self.jouer("8.3", a, self.bloc("8.3", 0), delai=420)
        refus_chiffrement = "n'est pas protege" in e.replace("\n", "")
        R.juger("8.3", "installation sans dérogation (volume non chiffré sur l'exécuteur)",
                "refus BitLocker (D-P3)", "refusée" if refus_chiffrement else "code {}".format(code),
                None if refus_chiffrement else code == 0, d)
        if refus_chiffrement:
            b = fiche.adapter(self.bloc("8.3", 1), "<motif>",
                              "Poste d'essai, repetition sans bilan reel")
            e, code, _, d = self.jouer("8.3", a, b, delai=420)
            R.adapter("§8.3 : dérogation jouée (BitLocker inactif sur l'exécuteur), motif d'essai.")
        attendus = ["Contrôles préalables : acceptés", "Droits du dossier de l'application posés",
                    "inscriptible par SYSTEM", "BilanPosturo » enregistree", "MiseAJour » enregistree",
                    "Regle de pare-feu", "certificat signé par", "redemarrera avec le PC"]
        plat = e.replace("\n", "")
        manquants = [m for m in attendus if m not in plat and m.replace("»", '"') not in plat]
        R.juger("8.3", "installation", "les huit messages, code 0",
                "code {} ; absents : {}".format(code, manquants or "aucun"),
                code == 0 and not manquants, d)
        R.juger("8.3", "adresse affichée pour la tablette", "celle d'août",
                "présente" if "https://{}:8000".format(self.adresse) in e else "absente",
                "https://{}:8000".format(self.adresse) in e)
        if code != 0:
            journal = os.path.join(RACINE, "technique.log")
            if os.path.exists(journal):
                dire("technique.log :\n" + "\n".join(
                    io.open(journal, encoding="utf-8").read().split("\n")[-15:]))

    def apres_installation(self):
        a = self.admin
        e, _, _, d = self.jouer("8.4", a, self.bloc("8.4", 0))
        ok = bool(re.search(r"BilanPosturo\s+Running", e)) and bool(
            re.search(r"BilanPosturo-MiseAJour\s+Ready", e)) and "BilanPosturo-Sonde" not in e
        R.juger("8.4", "tâches et droits", "Running, Ready, pas de sonde", "conforme" if ok else
                "voir l'écran", ok, d)
        bureau = ps("[Environment]::GetFolderPath('Desktop')")
        raccourci = os.path.join(bureau, RACCOURCI)
        b = fiche.adapter(self.bloc("8.4", 1), "<chemin du raccourci relevé au 1.4>", raccourci)
        e, _, _, d = self.jouer("8.4", a, b)
        R.juger("8.4", "ancien raccourci déplacé", "déplacé", "déplacé" if not os.path.exists(raccourci)
                else "toujours là", not os.path.exists(raccourci) and "CategoryInfo" not in e, d)
        e, _, _, d = self.jouer("8.4", a, self.bloc("8.4", 2))
        fin = e.split('*S-1-5-32-544:F"')[-1]     # les deux icacls de vérification
        ok = "CategoryInfo" not in e and "Access is denied" not in e and "BUILTIN\\Users" not in fin \
            and "Authenticated Users" not in fin
        R.juger("8.4", "sauvegarde fermée aux comptes ordinaires", "Système et Administrateurs seuls",
                "conforme" if ok else "voir l'écran", ok, d)
        e, _, _, d = self.jouer("8.4", self.ordinaire, "Get-ChildItem $sauvegarde")
        refus = "denied" in e.lower() or "PermissionDenied" in e
        R.juger("B.35", "lire la sauvegarde en console ordinaire", "accès refusé",
                "refusé" if refus else "lisible", refus, d)

    def geste_d_aout_oublie(self):
        """Un double-clic sur l'ancien demarrer-serveur.bat, la tâche SYSTEM en marche."""
        c = consoles.Console("double-clic oublié", admin=False,
                             commande='cmd.exe /c ""{}\\demarrer-serveur.bat""'.format(RACINE),
                             dossier=RACINE)
        try:
            c.attendre(r"Appuyez sur une touche|Ctrl\+C pour arr", 60)
        except TimeoutError:
            pass
        ecran = "\n".join(c.lignes())
        dire("--- double-clic oublié\n" + ecran[-900:])
        demarre = "Ctrl+C pour arr" in ecran
        vus = (qui_repond("localhost"), qui_repond(self.adresse), ecouteurs())
        R.juger("8.4", "ancien raccourci double-cliqué après l'installation", "aucun second serveur",
                "second serveur démarré : {} ; localhost, adresse, écoutes : {}".format(demarre, vus),
                not demarre and vus[:2] == ("candidat", "candidat"))
        c.fermer()

    # --- §10 ---------------------------------------------------------------

    def exporter(self, page, patient):
        env = dict(os.environ, BILAN_UTILISATEUR=UTILISATEUR, BILAN_MOT_DE_PASSE=MOT_DE_PASSE)
        debut = time.time()
        r = subprocess.run([shutil.which("node"), os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "exporter.js"), "https://localhost:8000/" + page, patient],
                           capture_output=True, env=env, stdin=subprocess.DEVNULL, timeout=300)
        try:
            vu = json.loads(r.stdout.decode("utf-8").strip().split("\n")[-1])
        except (ValueError, IndexError):
            vu = {"erreur": "sortie illisible"}
        return vu, time.time() - debut

    def verifications(self):
        statuts = [joindre("/sante", delai=30, auth=False, hote=h) for h in ("localhost", self.adresse)]
        R.juger("10.1", "/sante sans identification, par localhost et par l'adresse",
                "200 {\"etat\":\"ok\"}", [s[0] for s in statuts],
                all(s[0] == 200 and b'"ok"' in s[1] for s in statuts))
        statut, corps = requete("/etat")
        page = corps.decode("utf-8", "replace")
        visible = re.sub(r"<[^>]+>", " ", page)
        ips = re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", visible)
        vus = {"version": "1.1.0" in page, "inactive": "inactive" in page,
               "identité": "renseignée" in page and "non renseignée" not in page, "aucune IP": not ips, "aucun .pdf": ".pdf" not in page}
        R.juger("10.2", "/etat", "version, identité, licence inactive, ni adresse ni nom de fichier",
                "{} {}".format(statut, {k for k, v in vus.items() if not v} or "conforme"),
                statut == 200 and all(vus.values()))
        R.adapter("§10.1, §10.2 : pages demandées par le pilote en HTTPS, pas par Edge InPrivate.")
        e, _, _, d = self.jouer("10.3", self.ordinaire, self.bloc("10.3"))
        ok = re.search(r"DEMARRAGE version=1\.1\.0", e) is not None and \
            not re.search(r"(DEMARRAGE_REFUSE|TLS_REFUSE) ", e.split("Select-Object -Last 5")[-1])
        R.juger("10.3", "technique.log", "DEMARRAGE version=1.1.0, seconde commande muette",
                "conforme" if ok else "voir l'écran", ok, d)
        statut, _ = requete("/index-v1.html")
        R.juger("9", "favori de secours index-v1.html", "200", statut, statut == 200)
        for page, patient in (("index-v1.html", "Essai Secours"), ("", "Essai Moteur")):
            vu, d = self.exporter(page, patient)
            message = vu.get("message", vu.get("erreur", ""))
            R.juger("10.5", "export d'essai dans Chrome depuis /{}".format(page),
                    "« … et déposé sur le PC : … »", "{} {}".format(message, vu.get("version", "")),
                    "déposé sur le PC : Bilan_" in message, d)
        R.adapter("§9, §10.4, §10.5 : formulaire joué dans le Chrome de l'exécuteur à 760 px "
                  "(identification fournie par le protocole), pas sur une tablette.")
        e, _, _, d = self.jouer("10.5", self.ordinaire, self.bloc("10.5"))
        R.juger("10.5", "liste filtrée des deux essais", "deux fichiers",
                len(re.findall(r"Essai.*\.pdf", e)), len(re.findall(r"Essai[^\n]*\.pdf", e)) == 2, d)
        ligne = next(l for l in self.bloc("10.6").split("\n") if "Get-Credential" in l)
        b = fiche.adapter(self.bloc("10.6"), ligne,
                          "$id = New-Object PSCredential('{}', (ConvertTo-SecureString '{}' "
                          "-AsPlainText -Force))".format(UTILISATEUR, MOT_DE_PASSE))
        R.adapter("§10.6 : la fenêtre Get-Credential est remplacée par un identifiant fictif.")
        e, _, _, d = self.jouer("10.6", self.ordinaire, b, delai=240)
        identiques = len(re.findall(r"identique\s*$", e, re.M))
        R.juger("10.6", "fichiers servis à l'octet", "huit « identique »",
                "{} identiques{}".format(identiques, ", DIFFERENT" if re.search(r"DIFFERENT\s*$", e, re.M) else ""),
                identiques == 8, d)

    def redemarrage(self):
        debut = time.time()
        ps("Get-CimInstance Win32_Process -Filter \"Name LIKE 'python%'\" | ForEach-Object { "
           "Stop-Process -Id $_.ProcessId -Force }")
        time.sleep(3)
        libre = not port_ecoute()
        ps("Start-ScheduledTask -TaskName BilanPosturo")
        statut, _ = joindre("/sante", delai=60, auth=False, hote=self.adresse)
        qui = processus_serveur()
        R.juger("10.7", "processus tués puis tâche planifiée relancée (PAS un redémarrage)",
                "/sante ok, serveur sous SYSTEM",
                "port libre avant : {} ; /sante {} ; {}".format(libre, statut, qui),
                libre and statut == 200 and "SYSTEM" in qui.upper(), time.time() - debut)
        R.adapter("§10.7 : aucun redémarrage possible ; processus tués puis Start-ScheduledTask.")

    # --- §12 ----------------------------------------------------------------

    def paquet_1(self, a, essai=""):
        e, _, _, d = self.jouer("12.3", a, self.bloc("12.3", 0), delai=300)
        annonce = re.search(r"^Paquet 1 terminé", e, re.M) is not None
        ok = annonce and "CategoryInfo" not in e and not os.path.exists(RACINE)
        R.juger("12.3", "paquet 1 : retirer l'installation neuve" + essai, "« Paquet 1 terminé », "
                "sans erreur, dossier retiré", "annonce={} erreurs={} dossier encore là={}".format(
                    annonce, "CategoryInfo" in e, os.path.exists(RACINE)), ok, d)
        return ok, annonce

    def retour_arriere(self, avant):
        # La console de la séance (ordinaire, restée dans C:\BilanPosturo depuis le §8.1) est
        # encore ouverte, sauf si la fiche demande de la fermer.
        partie = io.open(fiche.CHEMIN, encoding="utf-8").read().split("### 12.3", 1)[1]
        if "fermer toutes les autres" in partie.split("### 12.4", 1)[0].lower():
            self.ordinaire.fermer()
        a = self.admin or self.console(True)
        a.executer(self.variables())
        ok, annonce = self.paquet_1(a)
        if not ok:
            if not annonce:
                R.noter("§12.3 : le paquet 1 s'est arrêté ; comme le dit la fiche, fermer et rejouer.")
                self.ordinaire.fermer()
                time.sleep(3)
                ok, annonce = self.paquet_1(a, " (rejoué, consoles fermées)")
        config = os.path.join(RACINE, "config.json")
        en_place = sha256(config) if os.path.exists(config) else None
        e, _, _, d = self.jouer("12.3", a, self.bloc("12.3", 1), delai=300)
        if en_place is not None:
            ecrase = sha256(config) != en_place
            R.juger("12.3", "paquet 2 collé après un paquet 1 en échec : il n'écrit rien",
                    "config.json inchangé", "ÉCRASÉ par la sauvegarde" if ecrase else "inchangé",
                    not ecrase, d)
            R.noter("§12.3 : contournement du pilote, fermer les consoles et rejouer les deux paquets.")
            self.ordinaire.fermer()
            time.sleep(3)
            self.paquet_1(a, " (contournement)")
            e, _, _, d = self.jouer("12.3", a, self.bloc("12.3", 1), delai=300)
        ok = re.search(r"^Paquet 2 terminé", e, re.M) is not None and "CategoryInfo" not in e
        R.juger("12.3", "paquet 2 : restaurer août et les bilans de l'après", "« Paquet 2 terminé »",
                "conforme" if ok else "voir l'écran", ok, d)
        e, _, _, d = self.jouer("12.3", a, self.bloc("12.3", 2))
        annoncees = fiche.empreintes_annoncees()
        egales = sum(v.lower() in e.lower() for v in annoncees.values())
        R.juger("12.3", "empreintes après retour", "celles du §1.5", "{} sur 4".format(egales),
                egales == 4, d)
        bureau = ps("[Environment]::GetFolderPath('Desktop')")
        e, _, _, d = self.jouer("12.3", a, 'Copy-Item "$sauvegarde\\{}" "{}\\{}"'.format(
            RACCOURCI, bureau, RACCOURCI))
        R.juger("12.3", "raccourci remis par copie", "présent", "présent" if os.path.exists(
            os.path.join(bureau, RACCOURCI)) else "absent",
            os.path.exists(os.path.join(bureau, RACCOURCI)), d)

        debut = time.time()
        serveur = lancer_serveur_d_aout()
        statut, _ = joindre("/index.html", delai=30)
        qui = processus_serveur()
        R.juger("12.3/P19", "serveur d'août relancé par le double-clic d'août",
                "200 avec le mot de passe d'août", "{} ; {}".format(statut, qui), statut == 200,
                time.time() - debut)
        if statut != 200:
            R.noter("§12.3 : le serveur d'août ne repart pas ; la répétition du retour s'arrête là.")
            return serveur
        ok, _ = deposer("Fictif-Retour")
        R.juger("12.5", "dépôt sur le serveur d'août revenu", "200", ok, ok)
        maintenant = empreintes(os.path.join(RACINE, "bilans"))
        perdus = [n for n, h in avant.items() if maintenant.get(n) != h]
        R.juger("12.3", "bilans d'août et d'après la mise à niveau", "tous présents, à l'octet",
                "{} attendus, {} manquants ou modifiés".format(len(avant), len(perdus)), not perdus)
        return serveur

    # --- La séance ------------------------------------------------------------

    def mise_a_niveau(self, serveur_d_aout):
        self.archive()
        self.arret_et_sauvegarde(serveur_d_aout)
        self.pose()
        self.configuration()
        self.demarrage_en_console()
        if self.admin is None:
            self.console(True)
        self.controle_a_sec()
        self.installation()
        self.apres_installation()
        self.geste_d_aout_oublie()


def donnees_du_cabinet():
    return {n: sha256(os.path.join(RACINE, n)) for n in SECRETS_CABINET[1:]}


def seconde_mise_a_niveau(seance, serveur):
    """§12.6 : « une nouvelle tentative repart du §1, sur une nouvelle sauvegarde »."""
    texte = io.open(fiche.CHEMIN, encoding="utf-8").read()
    consigne = texte.split("### 12.6", 1)[1].split("\n## ", 1)[0]
    serveur.fermer()
    suit_la_consigne = "$jour" in consigne
    if suit_la_consigne:
        seance.jour += "b"
    seance.ordinaire.fermer()
    seance.admin.fermer()
    seance.admin = None
    time.sleep(3)
    c = seance.console(False)
    seance.poser_l_archive()
    if suit_la_consigne and "$extrait" in consigne:
        seance.jouer("12.6", c, "Remove-Item $extrait -Recurse -Force")
    e, _, _, d = seance.jouer("4 (2e)", c, seance.bloc("4"))
    ok = "CategoryInfo" not in e
    R.juger("12.6", "§4 rejoué à la seconde tentative", "aucune erreur",
            "conforme" if ok else "erreurs (extraction précédente encore là)", ok, d)
    if not ok:
        shutil.rmtree(os.path.join(TELECH, seance.nom_paquet + "-extrait"), ignore_errors=True)
        seance.jouer("4 (2e)", c, seance.bloc("4"))
    e, code, _, d = seance.jouer("5.2 (2e)", c, seance.bloc("5.2"))
    R.juger("12.6", "§5.2 rejoué le même jour", "code 0 à 7", "code {}".format(code),
            code is not None and code < 8, d)
    if code is None or code >= 8:
        seance.jour += "b"
        c.fermer()
        c = seance.console(False)
        R.noter("§12.6 : contournement du pilote, suffixe « b » sur $jour.")
    e, _, _, _ = seance.jouer("5.1 (2e)", c, seance.bloc("5.1"))
    seance.copie("5.2", seance.bloc("5.2"), "sauvegarde, seconde tentative")
    e, _, _, d = seance.jouer("5.3", c, seance.bloc("5.3"))
    nombres = re.findall(r"^(\d+)\s*$", e, re.M)
    ok = len(nombres) == 3 and nombres[0] == nombres[1] and nombres[2] == "0" and "SideIndicator" not in e
    R.juger("12.6", "§5.3, seconde tentative", "comptes égaux, Compare muet", nombres, ok, d)
    seance.pose()
    seance.configuration()
    seance.demarrage_en_console()
    if seance.admin is None:
        seance.console(True)
    seance.controle_a_sec()
    seance.installation()
    seance.apres_installation()
    seance.redemarrage()


def principal():
    analyseur = argparse.ArgumentParser()
    analyseur.add_argument("--python-aout", default="3.14.7")
    options = analyseur.parse_args()
    if os.environ.get("GITHUB_ACTIONS") != "true" or os.path.exists(RACINE):
        raise SystemExit("Uniquement sur un exécuteur neuf.")
    apprendre_ce_qu_il_faut_taire()
    blocs = fiche.lire()
    fiche.controler(blocs)
    preparer_le_poste()
    controler_le_sha_de_la_fiche()
    paquets = construire_les_paquets()
    serveur, ancien, adresse = installer_aout(paquets["aout"], options.python_aout)
    bilans = os.path.join(RACINE, "bilans")
    bilans_aout = empreintes(bilans)
    donnees = donnees_du_cabinet()

    seance = Seance(blocs, paquets["candidat"], ancien, adresse)
    seance.serveur_d_aout = serveur
    try:
        seance.constats()
        seance.python_pour_tous()
        seance.mise_a_niveau(serveur)
        seance.verifications()
        seance.redemarrage()

        maintenant = empreintes(bilans)
        intacts = all(maintenant.get(n) == h for n, h in bilans_aout.items())
        R.juger("données", "bilans d'août après mise à niveau", "à l'octet",
                "intacts" if intacts else "modifiés", intacts)
        change = [n for n, h in donnees_du_cabinet().items() if donnees[n] != h]
        R.juger("données", "clés, certificat, autorité", "à l'octet", change or "intacts", not change)
        with io.open(os.path.join(RACINE, "config.json"), encoding="utf-8") as f:
            config = json.load(f)
        R.juger("données", "configuration d'août (port, dossier, identifiant)", "inchangée",
                (config["port"], config["dossier_pdf"], config["utilisateur"]),
                (config["port"], config["dossier_pdf"], config["utilisateur"]) == (8000, "bilans", UTILISATEUR))
        ok, _ = deposer("Fictif-Apres")
        R.juger("données", "dépôt avec le mot de passe et l'autorité d'août", "200", ok, ok)

        serveur = seance.retour_arriere(empreintes(bilans))
        seconde_mise_a_niveau(seance, serveur)
        statut, _ = joindre("/index.html", delai=30)
        R.juger("12.6", "après la seconde mise à niveau", "200", statut, statut == 200)
    except Exception:
        R.juger("pilote", "déroulement", "jusqu'au bout", traceback.format_exc()[-1500:], False)
    return R.bilan()


if __name__ == "__main__":
    try:
        sys.exit(principal())
    except SystemExit:
        raise
    except BaseException:
        dire(traceback.format_exc())
        sys.exit(2)
