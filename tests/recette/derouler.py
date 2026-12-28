#!/usr/bin/env python3
"""Recette du parc (C7-T4) : un Windows neuf reçoit les archives d'un client, et l'on juge
les coutures (archive, installateur, tâche SYSTEM, magasin de certificats, `maj.py`,
désinstallateur).

Dans l'ordre : installation et un dépôt ; une mise à jour signée, appliquée par la tâche ;
une signature étrangère, refusée avant que l'archive ne soit demandée ; une mise à jour
défectueuse, défaite par la tâche ; un redémarrage de la tâche ; la désinstallation. La
publication est un hébergement HTTPS local, dont l'autorité d'essai entre dans le magasin
de la machine le temps des mises à jour.

    python tests/recette/derouler.py --paquets <artefact> [--mutation Xn]

RÉSERVÉ À UN LANCEUR JETABLE : enregistre de vraies tâches SYSTEM, une règle de pare-feu,
une autorité de certification dans le magasin de la machine et un Python dans Program Files.
Refuse, avant tout effet, hors d'un lanceur d'intégration continue déclaré jetable,
administrateur et vierge.

CE QUE CETTE RECETTE NE PROUVE JAMAIS (contrat C7-T4, §4), et que les fiches sur machine
virtuelle doivent toujours établir : l'invite d'élévation, le double-clic, SmartScreen,
Smart App Control et la marque « venu d'Internet » ; la saisie du mot de passe au clavier et
la pose du logo (étape 4 sautée) ; BitLocker actif ; Windows 10 ou 11 de bureau (le lanceur
est un Windows Server) ; un PC réellement sans Python (le lanceur en porte) ; un vrai
redémarrage et le Démarrage rapide ; la tablette, son magasin, le Wi-Fi, le pare-feu vu d'un
autre poste ; la racine du véritable hébergeur ; un antivirus tiers. Elle ne coche aucune
fiche.

Le produit tourne sous le Python embarqué ; ce pilote, sous le Python du lanceur, n'exécute
avec le sien aucun code du produit, sauf l'amorce de `config.json` qui précède la pose du
Python embarqué. Rien de ce qui est imprimé ne porte le mot de passe, une adresse ou une
valeur d'identité, et ni `journal.log` ni `config.json` ne sont jamais lus à l'écran.

Le parcours s'arrête au premier constat faux, imprime son identifiant et sort en 1. Avec
`--mutation`, il sort en 0 seulement si ce premier constat faux est celui que la mutation
doit faire rougir.
"""

import argparse
import base64
import collections
import contextlib
import datetime
import hashlib
import http.client
import io
import ipaddress
import json
import os
import platform
import re
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import traceback
import unittest.mock
import zipfile

DOSSIER = os.path.dirname(os.path.abspath(__file__))
DOSSIER_TESTS = os.path.dirname(DOSSIER)
RACINE_DEPOT = os.path.dirname(DOSSIER_TESTS)
for chemin in (DOSSIER, DOSSIER_TESTS, os.path.join(DOSSIER_TESTS, "outils")):
    if chemin not in sys.path:
        sys.path.insert(0, chemin)

import fabriquer  # noqa: E402

PORT = 8000
TACHE_SERVEUR = "BilanPosturo"
TACHE_MAJ = "BilanPosturo-MiseAJour"
TACHES_ATTENDUES = frozenset((TACHE_SERVEUR, TACHE_MAJ))
NOM_DE_LA_REGLE = "Bilan posturologique"
MOTIF_DE_DEROGATION = "recette CI"
# Ce que la recette tient pour les données du cabinet, en plus de tout le dossier bilans.
FICHIERS_DE_DONNEES = ("config.json", "cle.pem", "certificat.pem", "autorite.crt",
                       "autorite-cle.pem")
DELAI_INSTALLATION = 900
DELAI_DESINSTALLATION = 600
DELAI_PASSAGE_DE_MISE_A_JOUR = 600
# calme_minutes vaut 1 au moins : le calme observé, avec sa marge.
CALME_MINUTES = 1
ATTENTE_DU_CALME = 65
CORPS_DE_SANTE = b'{"etat":"ok"}'
NOM_DE_L_AUTORITE_D_ESSAI = "Autorite d'essai de la recette"
CHEMIN_PUBLIE = "/essai/stable.zip"
CHEMINS_DU_CONTROLE = [CHEMIN_PUBLIE + ".manifeste.json", CHEMIN_PUBLIE + ".manifeste.sig"]
CHEMINS_DU_TRIO = CHEMINS_DU_CONTROLE + [CHEMIN_PUBLIE]
# LastTaskResult d'une tâche en cours.
TACHE_EN_COURS = 267009

CONSTATS = collections.OrderedDict((
    ("I1", "l'installateur rend 0"),
    ("I2", "les deux tâches, et elles seules, et la règle de pare-feu"),
    ("I3", "/sante répond, jugé avec la seule autorité du cabinet, nom vérifié"),
    ("I4", "/etat exige des identifiants, dit la version et l'identité ; le schéma est celui "
           "du client"),
    ("I5", "chaque fichier de l'archive est sur le disque, à l'octet"),
    ("D1", "un bilan déposé arrive dans bilans, à l'octet"),
    ("U1", "la tâche applique la mise à jour signée et finit en 0"),
    ("U2", "l'hébergement a reçu le manifeste, la signature puis l'archive, et rien d'autre"),
    ("U3", "la version nouvelle est servie, chaque fichier de son archive à l'octet"),
    ("U4", "les données sont intactes après la mise à jour"),
    ("U5", "un second bilan se dépose"),
    ("S1", "une signature étrangère est refusée"),
    ("S2", "son archive n'est pas demandée, le serveur n'est pas touché"),
    ("R1", "hors de la plage, la version défectueuse attend"),
    ("R2", "la tâche la tente, revient en arrière et l'écarte"),
    ("R3", "le serveur répond dans la version d'avant"),
    ("R4", "chaque fichier de la version d'avant est à l'octet, le fichier nouveau absent"),
    ("R5", "les données sont intactes après le retour"),
    ("B1", "la tâche arrêtée, le serveur se tait ; relancée, il répond dans la même version"),
    ("B2", "les données sont intactes après le redémarrage"),
    ("Z1", "le désinstallateur rend 0"),
    ("Z2", "ni tâche, ni règle, ni autorité au magasin, ni Python embarqué, port fermé"),
    ("Z3", "les données sont intactes après la désinstallation, bilans déposés compris"),
))

# L'amorce de config.json (contrat, D4) : `getpass` lit la console et non l'entrée standard,
# les deux saisies sont donc remplacées. Le mot de passe arrive par l'entrée standard.
AMORCE_DE_LA_CONFIGURATION = (
    "import sys, getpass, builtins\n"
    "sys.path.insert(0, sys.argv[1])\n"
    "import serveur\n"
    "mot_de_passe = sys.stdin.readline().rstrip('\\n')\n"
    "getpass.getpass = lambda *a, **k: mot_de_passe\n"
    "builtins.input = lambda *a: ''\n"
    "sys.exit(serveur.definir_mot_de_passe(sys.argv[2]))\n")


class ConstatFaux(Exception):
    def __init__(self, identifiant, attendu, observe):
        Exception.__init__(self, identifiant)
        self.identifiant = identifiant
        self.attendu = attendu
        self.observe = observe


class FuiteDeSecret(Exception):
    """Un secret allait être imprimé malgré l'expurgation."""


# --------------------------------------------------------------------------
# Ce qui s'imprime : le dépôt est public, son journal d'intégration aussi
# --------------------------------------------------------------------------

_ENTETE = re.compile(r"(?i)authorization\b[^\r\n]*")
_BASIQUE = re.compile(r"\bBasic\s+[A-Za-z0-9+/]{8,}={0,2}")
_EMPREINTE_DE_MOT_DE_PASSE = re.compile(r"pbkdf2_[A-Za-z0-9$_]*")
_MAC = re.compile(
    r"(?<![0-9A-Fa-f])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f])")
# Le produit écrit chaque ligne de journal.log sur la sortie d'erreur AUSSI : la sortie d'une
# commande du produit en porte donc, à retirer avant de l'imprimer.
_LIGNE_DE_JOURNAL = re.compile(r"(?m)^[ \t]*[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:]{8}[^\n]*\n?")
_OCTET = r"(?:25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])"
_IPV4 = re.compile(r"(?<![0-9.])(?:%s\.){3}%s(?![0-9]|\.[0-9])" % (_OCTET, _OCTET))
_IPV6_CANDIDATE = re.compile(
    r"(?<![0-9A-Za-z:.])[0-9A-Fa-f]{0,4}(?::[0-9A-Fa-f]{0,4}){2,7}(?:%[0-9A-Za-z]+)?"
    r"(?![0-9A-Za-z:])")


def _retirer_une_ipv6(trouve):
    texte = trouve.group(0)
    adresse = texte.split("%", 1)[0]
    if not adresse.strip(":"):
        return texte
    try:
        ipaddress.ip_address(adresse)
    except ValueError:
        return texte
    return "<adresse>"


def sans_journal(texte):
    """La sortie console d'une commande du produit, sans ses lignes de journal (datées)."""
    return _LIGNE_DE_JOURNAL.sub("", texte)


def expurger(texte, valeurs=()):
    """`texte` sans les valeurs données (mot de passe, en-tête, identité), sans en-tête
    d'autorisation, sans empreinte de mot de passe, sans adresse IP ni MAC."""
    # Les plus longues d'abord : une valeur contenue dans une autre ne doit pas en laisser
    # un morceau lisible.
    for valeur in sorted((v for v in valeurs if v), key=len, reverse=True):
        texte = texte.replace(valeur, "<retiré>")
    texte = _ENTETE.sub("<en-tête retiré>", texte)
    texte = _BASIQUE.sub("<en-tête retiré>", texte)
    texte = _EMPREINTE_DE_MOT_DE_PASSE.sub("<empreinte retirée>", texte)
    texte = _MAC.sub("<adresse matérielle>", texte)
    texte = _IPV4.sub("<adresse>", texte)
    return _IPV6_CANDIDATE.sub(_retirer_une_ipv6, texte)


class Sortie(object):
    """Le seul chemin vers l'écran."""

    def __init__(self, flux=None):
        self.flux = flux
        self.secrets = []
        self.identite = []

    def dire(self, texte=""):
        propre = expurger(str(texte), self.secrets + self.identite)
        # Vérifié sur ce qui part, et non sur ce que l'on croit avoir retiré.
        for secret in self.secrets:
            if secret and secret in propre:
                raise FuiteDeSecret("un secret restait dans un texte à imprimer")
        flux = self.flux or sys.stdout
        flux.write(propre + "\n")
        flux.flush()


# --------------------------------------------------------------------------
# Refus, verdict, constats : des fonctions pures, éprouvées partout
# --------------------------------------------------------------------------

def refus_de_depart(plateforme, environnement):
    """Le motif de refus avant même de regarder le poste, ou None."""
    if plateforme != "nt":
        return "Windows seulement : cette recette installe un vrai serveur."
    if environnement.get("GITHUB_ACTIONS") != "true":
        return "hors d'un lanceur GitHub Actions (GITHUB_ACTIONS)."
    if environnement.get("BILAN_CI_WINDOWS_JETABLE") != "1":
        return "lanceur non déclaré jetable (BILAN_CI_WINDOWS_JETABLE=1)."
    return None


def refus_du_poste(releve):
    """Les motifs de refus d'un poste relevé. Une clé absente lève : un relevé incomplet ne
    vaut jamais un poste vierge."""
    motifs = []
    if releve["administrateur"] is not True:
        motifs.append("la console n'est pas administrateur")
    if releve["taches"]:
        motifs.append("des tâches planifiées du bilan existent déjà")
    if releve["regle"] is not False:
        motifs.append("la règle de pare-feu existe déjà")
    if releve["tablette"] is not False:
        motifs.append("le dossier « Pour la tablette » existe déjà")
    if releve["programmes"] is not False:
        motifs.append("le dossier du Python embarqué existe déjà sous Program Files")
    if releve["destination"] is not False:
        motifs.append("le dossier d'installation existe déjà")
    if releve["port_libre"] is not True:
        motifs.append("le port %d n'est pas libre" % PORT)
    return motifs


def verdict(mutation, constat_faux, erreur, complet):
    """Le code de sortie. Sans mutation : 0 si tous les constats ont été évalués et sont
    vrais. Avec : 0 seulement si le premier constat faux est celui de la mutation. Une
    erreur imprévue rend toujours 1."""
    if erreur is not None:
        return 1
    if mutation is None:
        return 0 if constat_faux is None and complet is True else 1
    return 0 if constat_faux == fabriquer.MUTATIONS[mutation].constat else 1


class Parcours(object):
    def __init__(self, sortie):
        self.sortie = sortie
        self.evalues = []

    def constater(self, identifiant, vrai, attendu, observe):
        if identifiant not in CONSTATS or identifiant in self.evalues:
            raise RuntimeError("constat inconnu ou évalué deux fois : %s" % identifiant)
        self.evalues.append(identifiant)
        # `is not True` : une liste non vide ou un code de retour ne valent pas un vrai.
        if vrai is not True:
            raise ConstatFaux(identifiant, attendu, observe)
        self.sortie.dire("OK %s : %s" % (identifiant, CONSTATS[identifiant]))

    def complet(self):
        return set(self.evalues) == set(CONSTATS)


def sha256(chemin):
    with open(chemin, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def empreintes(dossier):
    """Les données du cabinet : {nom: SHA-256, ou None pour un fichier absent}. Une absence
    ne lève pas, elle se compare."""
    releve = collections.OrderedDict()
    for nom in FICHIERS_DE_DONNEES:
        chemin = os.path.join(dossier, nom)
        releve[nom] = sha256(chemin) if os.path.isfile(chemin) else None
    bilans = os.path.join(dossier, "bilans")
    for chemin, _, fichiers in sorted(os.walk(bilans)):
        for nom in sorted(fichiers):
            complet = os.path.join(chemin, nom)
            releve[os.path.relpath(complet, dossier).replace(os.sep, "/")] = sha256(complet)
    return releve


def empreintes_de_reference(dossier):
    """Une référence à laquelle il manquerait une pièce rendrait la comparaison vide."""
    releve = empreintes(dossier)
    absents = [n for n in FICHIERS_DE_DONNEES if releve[n] is None]
    if absents or not any(n.startswith("bilans/") for n in releve):
        raise RuntimeError("référence incomplète : %s" % (absents or "aucun bilan"))
    return releve


def differences(reference, releve):
    """Les noms qui ont changé, disparu ou apparu."""
    return sorted(n for n in set(reference) | set(releve)
                  if reference.get(n) != releve.get(n))


def ecarts_a_l_archive(archive, dossier):
    """Les fichiers de l'archive absents du disque ou différents, et le nombre comparé."""
    ecarts, compares = [], 0
    with zipfile.ZipFile(archive) as zf:
        for info in zf.infolist():
            if info.filename.endswith("/"):
                continue
            relatif = info.filename.split("/", 1)[1]
            chemin = os.path.join(dossier, *relatif.split("/"))
            compares += 1
            if not os.path.isfile(chemin):
                ecarts.append("absent : %s" % relatif)
                continue
            with open(chemin, "rb") as f:
                if f.read() != zf.read(info):
                    ecarts.append("différent : %s" % relatif)
    return ecarts, compares


def racine_de_l_archive(archive):
    with zipfile.ZipFile(archive) as zf:
        racines = {n.split("/", 1)[0] for n in zf.namelist()}
    if len(racines) != 1:
        raise RuntimeError("l'archive doit porter un seul dossier racine")
    return racines.pop()


def attendre(condition, delai, pas=0.5):
    """Attend qu'un état soit atteint, au plus `delai` secondes ; rend True ou False."""
    limite = time.monotonic() + delai
    while True:
        if condition():
            return True
        if time.monotonic() >= limite:
            return False
        time.sleep(pas)


def plage(maintenant, debut_heures, fin_heures):
    """La plage `HH:MM-HH:MM` de `maintenant + debut_heures` à `maintenant + fin_heures`."""
    bornes = [maintenant + datetime.timedelta(hours=h) for h in (debut_heures, fin_heures)]
    return "-".join(b.strftime("%H:%M") for b in bornes)


def plage_qui_couvre(maintenant):
    return plage(maintenant, -2, 4)


def plage_qui_exclut(maintenant):
    return plage(maintenant, 3, 5)


def fabriquer_les_certificats_de_l_hebergement(dossier):
    """`autorite.crt`, `certificat.pem` et `cle.pem` d'un hébergement sur 127.0.0.1, sous
    une autorité qui ne porte PAS le nom de celle d'un cabinet. Conformes au contrôle X.509
    strict de Python 3.13 et suivants : la vérification n'est jamais désactivée."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    maintenant = datetime.datetime.now(datetime.timezone.utc)
    debut, fin = maintenant - datetime.timedelta(days=1), maintenant + datetime.timedelta(days=2)

    def nom(texte):
        return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, texte)])

    def usages(**actifs):
        noms = ("digital_signature", "content_commitment", "key_encipherment",
                "data_encipherment", "key_agreement", "key_cert_sign", "crl_sign",
                "encipher_only", "decipher_only")
        return x509.KeyUsage(**{n: actifs.get(n, False) for n in noms})

    def batir(sujet, emetteur, cle_publique):
        return (x509.CertificateBuilder().subject_name(sujet).issuer_name(emetteur)
                .public_key(cle_publique).serial_number(x509.random_serial_number())
                .not_valid_before(debut).not_valid_after(fin))

    cle_autorite = ec.generate_private_key(ec.SECP256R1())
    identifiant = x509.SubjectKeyIdentifier.from_public_key(cle_autorite.public_key())
    autorite = (batir(nom(NOM_DE_L_AUTORITE_D_ESSAI), nom(NOM_DE_L_AUTORITE_D_ESSAI),
                      cle_autorite.public_key())
                .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
                .add_extension(usages(key_cert_sign=True, crl_sign=True), critical=True)
                .add_extension(identifiant, critical=False)
                .sign(cle_autorite, hashes.SHA256()))
    cle = ec.generate_private_key(ec.SECP256R1())
    certificat = (
        batir(nom("127.0.0.1"), autorite.subject, cle.public_key())
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(usages(digital_signature=True), critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),
                       critical=False)
        .add_extension(x509.SubjectAlternativeName(
            [x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(cle.public_key()),
                       critical=False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(
            cle_autorite.public_key()), critical=False)
        .sign(cle_autorite, hashes.SHA256()))
    contenus = {
        "autorite.crt": autorite.public_bytes(serialization.Encoding.PEM),
        "certificat.pem": certificat.public_bytes(serialization.Encoding.PEM),
        "cle.pem": cle.private_bytes(serialization.Encoding.PEM,
                                     serialization.PrivateFormat.PKCS8,
                                     serialization.NoEncryption())}
    for fichier, octets in contenus.items():
        with open(os.path.join(dossier, fichier), "wb") as f:
            f.write(octets)


def ouvrir_l_hebergement(dossier):
    """Le faux hébergement de C5-T2, avec les certificats propres à la recette."""
    import faux_hebergement
    with unittest.mock.patch.object(faux_hebergement.pe, "certificats", lambda: dossier):
        return faux_hebergement.FauxHebergement()


def _cote_a_cote(texte):
    return "'%s'" % texte.replace("'", "''")


# --------------------------------------------------------------------------
# La recette
# --------------------------------------------------------------------------

class Recette(object):
    def __init__(self, paquets, mutation, sortie):
        self.mutation = mutation
        self.sortie = sortie
        self.parcours = Parcours(sortie)
        self.variante = os.path.join(paquets, fabriquer.nom_de_variante(mutation))
        with open(os.path.join(self.variante, fabriquer.NOM_RECETTE), encoding="utf-8") as f:
            self.recette = json.load(f)
        if self.recette["mutation"] != mutation:
            raise RuntimeError("la variante fabriquée n'est pas celle qui est demandée")
        self.poste_nu = os.path.join(self.variante, self.recette["poste_nu"])
        self.version = self.recette["version"]
        self.versions = self.recette["versions"]
        self.hebergement = None
        self.dossier_d_hebergement = None
        self.autorite_d_essai = None
        self.volume = os.environ["SystemDrive"] + "\\"
        self.dossier = os.path.join(self.volume, racine_de_l_archive(self.poste_nu))
        self.programmes = os.path.join(
            os.environ.get("ProgramW6432") or os.environ["ProgramFiles"], "BilanPosturo")
        self.powershell_exe = os.path.join(os.environ["SystemRoot"], "System32",
                                           "WindowsPowerShell", "v1.0", "powershell.exe")
        self.schtasks_exe = os.path.join(os.environ["SystemRoot"], "System32", "schtasks.exe")
        self.adresse = None
        self.python_embarque = None
        self.entete_auth = None
        self.derniere_activite = None
        self.sortie_installateur = ""
        self.sortie_desinstallateur = ""
        self.sortie_verification = ""

    # --- Windows --------------------------------------------------------------

    def script(self, arguments, nom, delai=None):
        """Windows PowerShell 5.1, avec l'environnement d'une console du cabinet."""
        from test_scripts_installation import (environnement_windows_powershell,
                                               lancer_powershell)
        return lancer_powershell(
            [self.powershell_exe, "-NoProfile", "-ExecutionPolicy", "Bypass"] + arguments,
            delai=delai, nom=nom, env=environnement_windows_powershell())

    def commande(self, texte, nom):
        code, sortie = self.script(["-Command", "$ErrorActionPreference = 'Stop'; " + texte],
                                   nom)
        if code != 0:
            raise RuntimeError("%s : PowerShell a rendu %d\n%s" % (nom, code, sortie))
        return sortie

    def valeur(self, texte, nom):
        """La valeur qu'un script écrit après « VALEUR| »."""
        sortie = self.commande("Write-Output ('VALEUR|' + %s)" % texte, nom)
        trouve = re.search(r"^VALEUR\|(.*?)\s*$", sortie, re.MULTILINE)
        if trouve is None:
            raise RuntimeError("%s : réponse illisible\n%s" % (nom, sortie))
        return trouve.group(1)

    def etat_du_poste(self):
        """(noms des tâches du bilan, présence de la règle). Avec le joker, une absence ne
        lève rien ; une lecture en échec, si."""
        sortie = self.commande(
            "$t = @(Get-ScheduledTask -TaskName 'BilanPosturo*' | "
            "ForEach-Object { $_.TaskName }); "
            "$r = @(Get-NetFirewallRule -DisplayName '%s*' | "
            "Where-Object { $_.DisplayName -eq '%s' }).Count -gt 0; "
            "Write-Output ('ETAT|' + ($t -join ',') + '|' + $r)"
            % (NOM_DE_LA_REGLE, NOM_DE_LA_REGLE), "etat-du-poste")
        trouve = re.search(r"ETAT\|([^|]*)\|(True|False)", sortie)
        if trouve is None:
            raise RuntimeError("état du poste illisible\n%s" % sortie)
        return ({n for n in trouve.group(1).split(",") if n}, trouve.group(2) == "True")

    def dans_le_magasin(self, empreinte):
        return self.valeur("(Test-Path -LiteralPath 'Cert:\\LocalMachine\\Root\\%s')"
                           % empreinte, "presence-dans-le-magasin") == "True"

    def etat_de_la_tache(self, nom):
        """(état, dernier code, dernier départ en ticks)."""
        texte = self.valeur(
            "$( $t = Get-ScheduledTask -TaskName '%s'; "
            "$i = Get-ScheduledTaskInfo -TaskName '%s'; "
            "'' + $t.State + '|' + $i.LastTaskResult + '|' + $i.LastRunTime.Ticks )"
            % (nom, nom), "etat-de-la-tache")
        etat, code, depart = texte.split("|")
        return etat, int(code), int(depart or 0)

    def schtasks(self, *arguments):
        resultat = subprocess.run([self.schtasks_exe] + list(arguments),
                                  stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, timeout=60)
        if resultat.returncode != 0:
            raise RuntimeError("schtasks %s a rendu %d"
                               % (" ".join(arguments), resultat.returncode))

    def port_ferme(self):
        for hote in ("127.0.0.1", self.adresse):
            try:
                socket.create_connection((hote, PORT), 2).close()
                return False
            except OSError:
                pass
        return True

    # --- HTTPS ----------------------------------------------------------------

    def requete(self, chemin, methode="GET", authentifie=True, corps=None, entetes=None,
                delai=30):
        """Une requête jugée avec la SEULE autorité du cabinet, nom d'hôte vérifié."""
        contexte = ssl.create_default_context(
            cafile=os.path.join(self.dossier, "autorite.crt"))
        connexion = http.client.HTTPSConnection(self.adresse, PORT, timeout=delai,
                                                context=contexte)
        entetes = dict(entetes or {}, Connection="close")
        if authentifie:
            entetes["Authorization"] = self.entete_auth
        try:
            connexion.request(methode, chemin, body=corps, headers=entetes)
            reponse = connexion.getresponse()
            return reponse.status, reponse.read()
        finally:
            connexion.close()
            # Le serveur compte comme activité toute requête hors /sante et /licence : le
            # calme d'avant une mise à jour se mesure depuis la dernière.
            if chemin != "/sante":
                self.derniere_activite = time.monotonic()

    def sante(self):
        """(statut, corps), ou (None, classe de l'erreur) quand rien ne répond."""
        try:
            return self.requete("/sante", authentifie=False, delai=5)
        except (OSError, http.client.HTTPException) as erreur:
            return None, type(erreur).__name__

    def etat(self):
        """(statut, dictionnaire de /etat ou None)."""
        statut, corps = self.requete("/etat", entetes={"Accept": "application/json"})
        if statut != 200:
            return statut, None
        return statut, json.loads(corps.decode("utf-8"))

    def version_servie(self):
        _, etat = self.etat()
        return None if etat is None else etat.get("version")

    def deposer(self, nom, contenu):
        return self.requete(
            "/depot", methode="POST", corps=contenu,
            entetes={"X-Fichier": base64.b64encode(nom.encode("utf-8")).decode("ascii"),
                     "Content-Type": "application/pdf"})

    # --- Le parcours ----------------------------------------------------------

    def relever_le_poste(self):
        import ctypes
        libre = True
        with contextlib.closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as prise:
            try:
                prise.bind(("0.0.0.0", PORT))
            except OSError:
                libre = False
        administrateur = bool(ctypes.windll.shell32.IsUserAnAdmin())
        taches, regle = self.etat_du_poste()
        bureau = self.valeur("[Environment]::GetFolderPath('CommonDesktopDirectory')",
                             "bureau-public")
        return {"administrateur": administrateur, "taches": sorted(taches), "regle": regle,
                "tablette": os.path.exists(os.path.join(bureau, "Pour la tablette")),
                "programmes": os.path.exists(self.programmes),
                "destination": os.path.exists(self.dossier), "port_libre": libre}

    def extraire_le_poste_nu(self):
        self.commande("Expand-Archive -LiteralPath %s -DestinationPath %s"
                      % (_cote_a_cote(self.poste_nu), _cote_a_cote(self.volume)),
                      "extraction")
        with open(os.path.join(self.dossier, "fournitures", "epingles.json"),
                  encoding="utf-8") as f:
            version = json.load(f)["python"]["version"]
        self.python_embarque = os.path.join(self.programmes, "python-" + version, "python.exe")

    def amorcer_la_configuration(self):
        identite = os.path.join(self.dossier, "fournitures", "identite-cabinet.json")
        with open(identite, encoding="utf-8") as f:
            self.sortie.identite = [v for c, v in json.load(f).items()
                                    if v and c != "convention_nommage"]
        mot_de_passe = secrets.token_urlsafe(24)
        jeton = base64.b64encode(("cabinet:" + mot_de_passe).encode("utf-8")).decode("ascii")
        self.sortie.secrets = [mot_de_passe, jeton]
        self.entete_auth = "Basic " + jeton
        resultat = subprocess.run(
            [sys.executable, "-I", "-B", "-c", AMORCE_DE_LA_CONFIGURATION,
             os.path.join(self.dossier, "serveur"), identite],
            input=(mot_de_passe + "\n").encode("utf-8"), stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, timeout=120)
        if resultat.returncode != 0 \
                or not os.path.isfile(os.path.join(self.dossier, "config.json")):
            raise RuntimeError("l'amorce de config.json a échoué (code %d)\n%s"
                               % (resultat.returncode,
                                  sans_journal(resultat.stdout.decode("utf-8", "replace"))))

    def relever_l_adresse(self):
        from test_poste_nu import adresses_privees_de_l_interface
        # Ce relevé s'écrit sur la sortie d'erreur, adresses comprises : retenu ici.
        with contextlib.redirect_stderr(io.StringIO()):
            adresses = adresses_privees_de_l_interface(self.powershell_exe)
        if not adresses:
            raise RuntimeError("aucune interface en service n'a de passerelle IPv4 et une "
                               "adresse privée")
        self.adresse = adresses[0]

    def installer(self):
        self.extraire_le_poste_nu()
        self.amorcer_la_configuration()
        self.relever_l_adresse()
        code, self.sortie_installateur = self.script(
            ["-File", os.path.join(self.dossier, "installer-poste.ps1"),
             "-Adresse", self.adresse, "-ReservationFaite",
             "-DerogationChiffrement", MOTIF_DE_DEROGATION, "-SansPause"],
            "installer-poste", delai=DELAI_INSTALLATION)
        self.parcours.constater("I1", code == 0, "code 0", "code %d" % code)

        taches, regle = self.etat_du_poste()
        self.parcours.constater(
            "I2", taches == TACHES_ATTENDUES and regle is True,
            "tâches %s et règle présente" % sorted(TACHES_ATTENDUES),
            "tâches %s, règle %s" % (sorted(taches), regle))

        # Un état attendu sous délai : le serveur peut finir de démarrer.
        attendre(lambda: self.sante()[0] is not None, 60)
        statut, corps = self.sante()
        self.parcours.constater(
            "I3", statut == 200 and corps == CORPS_DE_SANTE,
            "200 et %r" % CORPS_DE_SANTE, "%s et %r" % (statut, corps))

        self.constater_l_etat_et_le_schema()

        ecarts, compares = ecarts_a_l_archive(self.poste_nu, self.dossier)
        self.parcours.constater(
            "I5", compares > 0 and not ecarts, "%d fichiers à l'octet" % compares,
            "%d écart(s) : %s" % (len(ecarts), ecarts[:10]))

        self.constater_un_depot()

    def constater_l_etat_et_le_schema(self):
        sans, _ = self.requete("/etat", authentifie=False,
                               entetes={"Accept": "application/json"})
        statut, etat = self.etat()
        etat = etat or {}
        code_schema, schema = self.requete("/schema.json")
        with open(os.path.join(RACINE_DEPOT, "clients", fabriquer.CLIENT, "schema.json"),
                  "rb") as f:
            attendu = f.read()
        self.parcours.constater(
            "I4", (sans == 401 and statut == 200 and etat.get("version") == self.version
                   and etat.get("identite_cabinet") is True
                   and code_schema == 200 and schema == attendu),
            "401 sans identifiants, 200 avec, version %s, identité, schéma du client"
            % self.version,
            "%s sans, %s avec, version %s, identité %s, schéma %s et %s"
            % (sans, statut, etat.get("version"), etat.get("identite_cabinet"), code_schema,
               "identique" if schema == attendu else "différent"))

    def bilan_temoin(self, numero):
        """Un PDF manifestement fictif, différent d'un appel à l'autre."""
        return (b"%PDF-1.4\n% bilan temoin fictif de la recette, numero "
                + str(numero).encode("ascii") + b" " + secrets.token_hex(16).encode("ascii")
                + b"\n%%EOF\n")

    def deposer_un_temoin(self, numero):
        """(statut, bilans apparus, à l'octet) après le dépôt d'un témoin."""
        avant = {n for n in empreintes(self.dossier) if n.startswith("bilans/")}
        contenu = self.bilan_temoin(numero)
        statut, _ = self.deposer("Recette_temoin_fictif_%d.pdf" % numero, contenu)
        apres = empreintes(self.dossier)
        nouveaux = sorted(n for n in apres if n.startswith("bilans/") and n not in avant)
        identiques = (len(nouveaux) == 1
                      and apres[nouveaux[0]] == hashlib.sha256(contenu).hexdigest())
        return statut, len(nouveaux), identiques

    def constater_un_depot(self):
        statut, nombre, identiques = self.deposer_un_temoin(1)
        self.parcours.constater(
            "D1", statut == 200 and nombre == 1 and identiques,
            "200, un seul fichier dans bilans, à l'octet",
            "%s, %d fichier(s), identique : %s" % (statut, nombre, identiques))

    # --- Les mises à jour ------------------------------------------------------

    def chemin_publie(self, nom):
        return os.path.join(self.variante, nom + ".zip")

    def publier(self, nom):
        """Met un paquet en ligne et oublie les requêtes d'avant."""
        self.hebergement.publier(self.chemin_publie(nom), chemin=CHEMIN_PUBLIE)
        with self.hebergement.verrou:
            del self.hebergement.requetes[:]

    def demandes(self):
        with self.hebergement.verrou:
            return [r["chemin"] for r in self.hebergement.requetes]

    def ouvrir_la_publication(self):
        self.dossier_d_hebergement = tempfile.mkdtemp(prefix="bilan-hebergement-")
        fabriquer_les_certificats_de_l_hebergement(self.dossier_d_hebergement)
        self.hebergement = ouvrir_l_hebergement(self.dossier_d_hebergement)
        autorite = os.path.join(self.dossier_d_hebergement, "autorite.crt")
        with open(autorite, encoding="ascii") as f:
            empreinte = hashlib.sha1(ssl.PEM_cert_to_DER_cert(f.read())).hexdigest().upper()
        # Retenue AVANT l'import : une autorité à moitié posée est retirée quand même.
        self.autorite_d_essai = empreinte
        self.commande("Import-Certificate -FilePath %s -CertStoreLocation "
                      "Cert:\\LocalMachine\\Root | Out-Null" % _cote_a_cote(autorite),
                      "autorite-d-essai")
        if not self.dans_le_magasin(empreinte):
            raise RuntimeError("l'autorité d'essai n'est pas entrée dans le magasin")

    def fermer_la_publication(self):
        """Rejouable : l'autorité d'essai sort du magasin, l'hébergement s'arrête."""
        if self.autorite_d_essai is not None:
            self.commande(
                "$c = 'Cert:\\LocalMachine\\Root\\%s'; "
                "if (Test-Path -LiteralPath $c) { Remove-Item -LiteralPath $c -Force }"
                % self.autorite_d_essai, "retrait-de-l-autorite-d-essai")
            if self.dans_le_magasin(self.autorite_d_essai):
                raise RuntimeError("l'autorité d'essai reste dans le magasin")
            self.autorite_d_essai = None
        if self.hebergement is not None:
            self.hebergement.arreter()
            self.hebergement = None
        if self.dossier_d_hebergement is not None:
            shutil.rmtree(self.dossier_d_hebergement, ignore_errors=True)
            self.dossier_d_hebergement = None

    def configurer_la_mise_a_jour(self, heures):
        """Écrit le bloc `mise_a_jour`, sur place : un fichier remplacé perdrait les droits
        posés par l'installateur."""
        chemin = os.path.join(self.dossier, "config.json")
        with open(chemin, "rb") as f:
            config = json.loads(f.read().decode("utf-8"))
        config["mise_a_jour"] = {
            "client": fabriquer.CLIENT, "adresse": self.hebergement.adresse(CHEMIN_PUBLIE),
            "plage": heures, "calme_minutes": CALME_MINUTES, "au_demarrage": False}
        with open(chemin, "wb") as f:
            f.write(json.dumps(config, indent=2, ensure_ascii=False).encode("utf-8"))

    def etat_de_la_mise_a_jour(self):
        chemin = os.path.join(self.dossier, "mise-a-jour", "etat.json")
        try:
            with open(chemin, "rb") as f:
                return json.loads(f.read().decode("utf-8"))
        except (OSError, ValueError):
            return {}

    def attendre_le_calme(self):
        """Le serveur refuse l'arrêt tant qu'une requête est trop récente."""
        if self.derniere_activite is not None:
            reste = self.derniere_activite + ATTENTE_DU_CALME - time.monotonic()
            if reste > 0:
                time.sleep(reste)

    def passage_de_la_tache(self):
        """Lance la tâche de mise à jour et attend sa fin ; rend son code, ou None si elle
        ne finit pas. Pendant le passage, seule la tâche est observée : une requête
        compterait comme une activité."""
        self.attendre_le_repos_de_la_mise_a_jour()
        self.attendre_le_calme()
        depart_avant = self.etat_de_la_tache(TACHE_MAJ)[2]
        self.schtasks("/Run", "/TN", TACHE_MAJ)
        resultat = []

        def fini():
            etat, code, depart = self.etat_de_la_tache(TACHE_MAJ)
            if depart > depart_avant and etat != "Running" and code != TACHE_EN_COURS:
                resultat.append(code)
                return True
            return False

        attendre(fini, DELAI_PASSAGE_DE_MISE_A_JOUR, 3)
        return resultat[0] if resultat else None

    def verifier_a_la_main(self):
        """`maj.py verifier --forcer` par le Python embarqué, depuis le dossier installé :
        le téléchargement seul, hors de la plage."""
        resultat = subprocess.run(
            [self.python_embarque, "-B", os.path.join("serveur", "maj.py"), "verifier",
             "--forcer"], cwd=self.dossier, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
        self.sortie_verification = resultat.stdout.decode("utf-8", "replace")
        return resultat.returncode

    def mettre_a_jour(self):
        attendue = self.versions["bonne"]
        # Un passage parti avec l'installation peut encore être en cours.
        self.attendre_le_repos_de_la_mise_a_jour()
        self.ouvrir_la_publication()
        self.publier("bonne")
        self.configurer_la_mise_a_jour(plage_qui_couvre(datetime.datetime.now()))
        reference = empreintes_de_reference(self.dossier)
        code = self.passage_de_la_tache()
        etat = self.etat_de_la_mise_a_jour()
        self.parcours.constater(
            "U1", code == 0 and etat.get("etape") == "repos"
            and etat.get("resultat") == "appliquee" and etat.get("version") == attendue,
            "code 0, repos, appliquee, version %s" % attendue,
            "code %s, %s, %s, version %s, motif %s"
            % (code, etat.get("etape"), etat.get("resultat"), etat.get("version"),
               etat.get("code")))
        self.parcours.constater("U2", self.demandes() == CHEMINS_DU_TRIO,
                                CHEMINS_DU_TRIO, self.demandes())

        attendre(lambda: self.sante()[0] == 200, 60)
        _, servi = self.etat()
        servi = servi or {}
        ecarts, compares = ecarts_a_l_archive(self.chemin_publie("bonne"), self.dossier)
        self.parcours.constater(
            "U3", servi.get("version") == attendue and servi.get("maj_resultat") == "appliquee"
            and compares > 0 and not ecarts,
            "version %s, appliquee, %d fichiers à l'octet" % (attendue, compares),
            "version %s, %s, écarts %s"
            % (servi.get("version"), servi.get("maj_resultat"), ecarts[:10]))
        changes = differences(reference, empreintes(self.dossier))
        self.parcours.constater("U4", not changes, "données intactes",
                                "changés : %s" % changes)
        statut, nombre, identiques = self.deposer_un_temoin(2)
        self.parcours.constater(
            "U5", statut == 200 and nombre == 1 and identiques,
            "200, un bilan de plus, à l'octet",
            "%s, %d fichier(s), identique : %s" % (statut, nombre, identiques))

    def version_et_demarrage(self):
        _, etat = self.etat()
        etat = etat or {}
        return etat.get("version"), etat.get("demarre_le")

    def refuser_la_signature_etrangere(self):
        self.configurer_la_mise_a_jour(plage_qui_exclut(datetime.datetime.now()))
        self.publier("etrangere")
        avant = self.version_et_demarrage()
        code = self.verifier_a_la_main()
        motif = self.etat_de_la_mise_a_jour().get("code")
        self.parcours.constater(
            "S1", code == 1 and motif == "SIGNATURE_INVALIDE",
            "code 1, SIGNATURE_INVALIDE", "code %s, %s" % (code, motif))
        apres = self.version_et_demarrage()
        demandes = self.demandes()
        self.parcours.constater(
            "S2", demandes == CHEMINS_DU_CONTROLE and None not in avant and apres == avant,
            "%s demandés, version et démarrage inchangés (%s)" % (CHEMINS_DU_CONTROLE, avant),
            "%s demandés, %s" % (demandes, apres))

    def defaire_la_mise_a_jour_defectueuse(self):
        precedente = self.versions["bonne"]
        fautive = self.versions["defectueuse"]
        self.publier("defectueuse")
        code = self.verifier_a_la_main()
        etat = self.etat_de_la_mise_a_jour()
        servie = self.version_servie()
        self.parcours.constater(
            "R1", code == 0 and etat.get("code") == "HORS_PLAGE"
            and etat.get("attente") == fautive and servie == precedente,
            "code 0, HORS_PLAGE, %s en attente, %s servie" % (fautive, precedente),
            "code %s, %s, %s en attente, %s servie"
            % (code, etat.get("code"), etat.get("attente"), servie))

        self.configurer_la_mise_a_jour(plage_qui_couvre(datetime.datetime.now()))
        reference = empreintes_de_reference(self.dossier)
        code = self.passage_de_la_tache()
        etat = self.etat_de_la_mise_a_jour()
        self.parcours.constater(
            "R2", code == 1 and etat.get("etape") == "repos"
            and etat.get("resultat") == "revenue" and etat.get("code") == "SANTE_MUETTE"
            and fautive in etat.get("ecartees", []),
            "code 1, repos, revenue, SANTE_MUETTE, %s écartée" % fautive,
            "code %s, %s, %s, %s, écartées %s"
            % (code, etat.get("etape"), etat.get("resultat"), etat.get("code"),
               etat.get("ecartees")))
        attendre(lambda: self.sante()[0] == 200, 60)
        statut, _ = self.sante()
        servie = self.version_servie() if statut == 200 else None
        self.parcours.constater(
            "R3", statut == 200 and servie == precedente,
            "200 et version %s" % precedente, "%s et version %s" % (statut, servie))
        ecarts, compares = ecarts_a_l_archive(self.chemin_publie("bonne"), self.dossier)
        temoin = os.path.exists(os.path.join(self.dossier,
                                             *fabriquer.FICHIER_TEMOIN.split("/")))
        self.parcours.constater(
            "R4", compares > 0 and not ecarts and not temoin,
            "%d fichiers à l'octet, %s absent" % (compares, fabriquer.FICHIER_TEMOIN),
            "écarts %s, témoin présent : %s" % (ecarts[:10], temoin))
        changes = differences(reference, empreintes(self.dossier))
        self.parcours.constater("R5", not changes, "données intactes",
                                "changés : %s" % changes)

    def redemarrer(self):
        version = self.version_servie()
        reference = empreintes_de_reference(self.dossier)
        self.schtasks("/End", "/TN", TACHE_SERVEUR)
        muet = attendre(lambda: self.sante()[0] is None, 30)
        self.schtasks("/Run", "/TN", TACHE_SERVEUR)
        repond = attendre(lambda: self.sante()[0] == 200, 60)
        revenue = self.version_servie() if repond else None
        self.parcours.constater(
            "B1", muet and repond and version is not None and revenue == version,
            "muet en 30 s, répond en 60 s, version %s" % version,
            "muet : %s, répond : %s, version %s" % (muet, repond, revenue))
        changes = differences(reference, empreintes(self.dossier))
        self.parcours.constater("B2", not changes, "données intactes", "changés : %s" % changes)

    def attendre_le_repos_de_la_mise_a_jour(self):
        """Le désinstallateur refuse pendant un passage de la tâche de mise à jour."""
        if not attendre(lambda: self.etat_de_la_tache(TACHE_MAJ)[0] != "Running", 600, 2):
            raise RuntimeError("la tâche de mise à jour ne finit pas")

    def empreinte_de_l_autorite(self):
        with open(os.path.join(self.dossier, "autorite.crt"), encoding="ascii") as f:
            return hashlib.sha1(ssl.PEM_cert_to_DER_cert(f.read())).hexdigest().upper()

    def desinstaller(self):
        self.attendre_le_repos_de_la_mise_a_jour()
        autorite = self.empreinte_de_l_autorite()
        # Sans ce témoin, « absente du magasin » serait vrai d'une autorité jamais posée.
        if not self.dans_le_magasin(autorite) or not os.path.isdir(self.programmes):
            raise RuntimeError("avant le retrait : autorité ou Python embarqué introuvable")
        reference = empreintes_de_reference(self.dossier)
        code, self.sortie_desinstallateur = self.script(
            ["-File", os.path.join(self.dossier, "desinstaller-poste.ps1"),
             "-Confirme", "-SansPause"], "desinstaller-poste", delai=DELAI_DESINSTALLATION)
        self.parcours.constater("Z1", code == 0, "code 0", "code %d" % code)
        taches, regle = self.etat_du_poste()
        au_magasin = self.dans_le_magasin(autorite)
        python = os.path.exists(self.programmes)
        ferme = attendre(self.port_ferme, 30)
        self.parcours.constater(
            "Z2", not taches and regle is False and au_magasin is False and python is False
            and ferme,
            "ni tâche, ni règle, ni autorité, ni Python embarqué, port fermé",
            "tâches %s, règle %s, autorité %s, Python %s, port fermé %s"
            % (sorted(taches), regle, au_magasin, python, ferme))
        changes = differences(reference, empreintes(self.dossier))
        self.parcours.constater("Z3", not changes, "données intactes",
                                "changés : %s" % changes)

    def parcourir(self):
        for nom, etape in (("installation", self.installer),
                           ("mise à jour", self.mettre_a_jour),
                           ("signature étrangère", self.refuser_la_signature_etrangere),
                           ("mise à jour défectueuse", self.defaire_la_mise_a_jour_defectueuse),
                           # L'autorité d'essai sort du magasin avant la désinstallation.
                           ("retrait de la publication", self.fermer_la_publication),
                           ("redémarrage", self.redemarrer),
                           ("désinstallation", self.desinstaller)):
            debut = time.monotonic()
            try:
                etape()
            finally:
                self.sortie.dire("DUREE %s : %.0f s" % (nom, time.monotonic() - debut))

    def diagnostiquer(self):
        """Ce qui aide à comprendre un échec. Ni journal.log, ni config.json."""
        for nom in ("installation.log", "technique.log"):
            try:
                with open(os.path.join(self.dossier, nom), encoding="utf-8",
                          errors="replace") as f:
                    self.sortie.dire("----- %s -----\n%s" % (nom, f.read()))
            except OSError:
                self.sortie.dire("----- %s : absent -----" % nom)
        maj = os.path.join(self.dossier, "serveur", "maj.py")
        if self.python_embarque and os.path.isfile(self.python_embarque) and os.path.isfile(maj):
            try:
                resultat = subprocess.run(
                    [self.python_embarque, "-B", maj, "etat"], cwd=self.dossier,
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT, timeout=60)
                self.sortie.dire("----- maj.py etat -----\n%s"
                                 % sans_journal(resultat.stdout.decode("utf-8", "replace")))
            except (OSError, subprocess.TimeoutExpired) as erreur:
                self.sortie.dire("maj.py etat : %s" % type(erreur).__name__)
        for titre, texte in (("vérification à la main", self.sortie_verification),
                             ("installateur", self.sortie_installateur),
                             ("désinstallateur", self.sortie_desinstallateur)):
            if texte:
                self.sortie.dire("----- %s -----\n%s" % (titre, sans_journal(texte)))

    def derouler(self):
        constat_faux, erreur = None, None
        debut = time.monotonic()
        try:
            self.parcourir()
        except ConstatFaux as faux:
            constat_faux = faux.identifiant
            self.sortie.dire("CONSTAT FAUX %s : %s" % (faux.identifiant,
                                                       CONSTATS[faux.identifiant]))
            self.sortie.dire("  attendu : %s" % faux.attendu)
            self.sortie.dire("  observé : %s" % faux.observe)
            self.diagnostiquer()
        except Exception as imprevue:
            erreur = imprevue
            self.sortie.dire("ERREUR IMPRÉVUE\n%s" % traceback.format_exc())
            self.diagnostiquer()
        try:
            self.fermer_la_publication()
        except Exception as imprevue:
            erreur = imprevue
            self.sortie.dire("ERREUR AU RETRAIT DE LA PUBLICATION\n%s" % traceback.format_exc())
        code = verdict(self.mutation, constat_faux, erreur, self.parcours.complet())
        attendu = None if self.mutation is None else fabriquer.MUTATIONS[self.mutation].constat
        self.sortie.dire(
            "VERDICT variante %s : %s (constats vrais : %d sur %d ; premier faux : %s ; "
            "attendu faux : %s)"
            % (fabriquer.nom_de_variante(self.mutation), "conforme" if code == 0 else "ÉCHEC",
               len(self.parcours.evalues) - (constat_faux is not None), len(CONSTATS),
               constat_faux or "aucun", attendu or "aucun"))
        self.sortie.dire("DUREE totale : %.0f s" % (time.monotonic() - debut))
        return code


def main(argv=None, plateforme=None, environnement=None):
    analyseur = argparse.ArgumentParser(
        prog="derouler.py", description="Recette du parc (C7-T4), sur un lanceur jetable.")
    analyseur.add_argument("--paquets", required=True, metavar="ARTEFACT")
    analyseur.add_argument("--mutation", default=fabriquer.SANS_MUTATION,
                           choices=[fabriquer.SANS_MUTATION] + list(fabriquer.MUTATIONS))
    arguments = analyseur.parse_args(argv)
    # Avant toute lecture et tout effet.
    refus = refus_de_depart(os.name if plateforme is None else plateforme,
                            os.environ if environnement is None else environnement)
    if refus:
        sys.stderr.write("REFUS : %s\n" % refus)
        return 2
    mutation = None if arguments.mutation == fabriquer.SANS_MUTATION else arguments.mutation
    sortie = Sortie()
    sortie.dire("Windows %s, image %s %s, Python du pilote %s"
                % (platform.version(), os.environ.get("ImageOS", "inconnue"),
                   os.environ.get("ImageVersion", ""), platform.python_version()))
    recette = Recette(arguments.paquets, mutation, sortie)
    motifs = refus_du_poste(recette.relever_le_poste())
    if motifs:
        sortie.dire("REFUS : %s. Rien n'a été touché." % " ; ".join(motifs))
        return 2
    return recette.derouler()


if __name__ == "__main__":
    for flux in (sys.stdout, sys.stderr):
        if hasattr(flux, "reconfigure"):
            flux.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
