"""C3-T3e e1 — le geste unique : `Installer.cmd`, `installer-poste.ps1`, et ce qu'ils enchaînent.

Deux familles :

* les gardes statiques (trois systèmes, aussi sous `python -O`) : forme des deux fichiers,
  environnement de la session écarté, aucune capture autour des deux scripts appelés, journal à
  liste fermée. Chaque règle a sa mutation ;
* les classes `…SousWindows`, qui exécutent pour de bon : le lanceur depuis un chemin à caractères
  spéciaux, l'enchaînement jusqu'à `/sante`, les refus sans effet, la reprise après interruption,
  l'étape réseau de `preparer-poste.ps1` devant une carte que Windows n'arrive pas à décrire.

Elles posent un vrai Python, de vraies tâches SYSTEM et une autorité dans le magasin : réservées à
un lanceur jetable. Ce que seule une machine virtuelle prouve (double-clic, invite UAC,
SmartScreen, saisie, Ctrl+C) est dans `docs/essais/C3-T3e-windows.md`.
"""

import hashlib
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "serveur"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_poste_nu as nu  # noqa: E402
from test_integration import UTILISATEUR, port_libre  # noqa: E402
from test_scripts_installation import (  # noqa: E402
    APPELS_INTERDITS_A_LA_PREPARATION, _normaliser, _retirer_commentaires,
    dossier_jetable_sous_le_volume, environnement_windows_powershell, lancer_powershell,
    racine_du_volume, raison_de_saut_de_l_installation)

INSTALLER_CMD = RACINE / "Installer.cmd"
INSTALLER_PS1 = RACINE / "installer-poste.ps1"


# ---------------------------------------------------------------------------
# Installer.cmd
# ---------------------------------------------------------------------------

LIGNE_DU_SCRIPT = 'set "BILAN_SCRIPT=%~dp0installer-poste.ps1"'
LIGNE_DE_POWERSHELL = 'set "PS51=%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"'
# Une concaténation, aucune commande : même `Join-Path` serait d'abord cherchée dans les modules
# hérités de la session.
MODULES_DE_WINDOWS = "$env:PSModulePath = $PSHOME + '\\Modules';"


def defauts_du_lanceur(brut):
    """Les défauts d'`Installer.cmd` (octets), liste vide si tout va bien."""
    defauts = []
    if brut.startswith(b"\xef\xbb\xbf"):
        defauts.append("BOM : cmd.exe lirait une commande inconnue")
    if any(o > 127 for o in brut):
        defauts.append("caractère non ASCII")
    if brut.count(b"\n") != brut.count(b"\r\n") or brut.count(b"\r") != brut.count(b"\r\n"):
        defauts.append("fins de ligne autres que CRLF")
    lignes = brut.decode("ascii", "replace").replace("\r\n", "\n").split("\n")
    if len(lignes) >= 40:
        defauts.append("40 lignes ou plus")
    for exigee in ("@echo off", "setlocal DisableDelayedExpansion", LIGNE_DU_SCRIPT,
                   LIGNE_DE_POWERSHELL):
        if exigee not in lignes:
            defauts.append("ligne absente : " + exigee)
    appels = [i for i, ligne in enumerate(lignes) if ligne.startswith('"%PS51%" ')]
    if len(appels) != 1:
        return defauts + ["un seul appel à PowerShell, par son chemin complet, est attendu"]
    appel = lignes[appels[0]]
    tete = '"%PS51%" -NoProfile -ExecutionPolicy Bypass -Command "'
    if not appel.startswith(tete) or not appel.endswith('"'):
        defauts.append("-NoProfile ou -ExecutionPolicy Bypass absent du premier processus")
    commande = appel.split('-Command "', 1)[-1][:-1]
    if not commande.startswith(MODULES_DE_WINDOWS):
        defauts.append("PSModulePath n'est pas réduit aux modules de Windows avant tout")
    if '"' in commande or "%" in commande:
        defauts.append("une valeur est interpolée dans la commande PowerShell")
    if "-Verb RunAs" not in commande:
        defauts.append("l'élévation n'est pas demandée")
    attendu = ("-ArgumentList ('-NoProfile -ExecutionPolicy Bypass -File ' + $q + "
               "$env:BILAN_SCRIPT + $q); exit 0 } catch { exit 1 }")
    if "$q = [string][char]34;" not in commande or attendu not in commande:
        defauts.append("le second processus n'a pas -NoProfile, ou le chemin n'est pas cité, "
                       "ou un argument est passé au script")
    presence = 'if not exist "%BILAN_SCRIPT%" goto extraire'
    if presence not in lignes or lignes.index(presence) > appels[0]:
        defauts.append("l'absence du script n'est pas jugée avant l'appel")
    if appels[0] + 1 >= len(lignes) or lignes[appels[0] + 1] != "if errorlevel 1 goto refusee":
        defauts.append("le refus de l'autorisation n'est pas jugé juste après l'appel")
    for etiquette in (":refusee", ":extraire"):
        if etiquette not in lignes:
            defauts.append("fin absente : " + etiquette)
    if lignes.count("pause") != 3:
        defauts.append("chacune des trois fins attend une touche")
    for ligne in lignes:
        if re.match(r"\s*(?:if|for)\b.*\($", ligne, re.IGNORECASE):
            defauts.append("bloc parenthésé : un « ) » du chemin le fermerait")
        if re.match(r"\s*(?:powershell|pwsh|start)\b", ligne, re.IGNORECASE):
            defauts.append("programme appelé par un nom que la session peut détourner")
    return defauts


class GardeDuLanceur(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.brut = INSTALLER_CMD.read_bytes()
        cls.texte = cls.brut.decode("ascii")

    def muter(self, ancien, nouveau, fois=1):
        self.assertEqual(self.texte.count(ancien), fois, ancien)
        return self.texte.replace(ancien, nouveau).encode("ascii")

    def test_le_lanceur_est_conforme(self):
        self.assertEqual(defauts_du_lanceur(self.brut), [])

    def test_git_le_garde_en_crlf(self):
        attributs = (RACINE / ".gitattributes").read_text(encoding="utf-8").split("\n")
        self.assertIn("*.cmd text eol=crlf", attributs)

    def test_chaque_regle_rougit_pour_sa_raison(self):
        mutations = {
            "M-e1.1 guillemets retirés autour du chemin": (self.muter(
                "$q + $env:BILAN_SCRIPT + $q", "$env:BILAN_SCRIPT"), "pas cité"),
            "M-e1.2 -NoProfile retiré du premier processus": (self.muter(
                '"%PS51%" -NoProfile ', '"%PS51%" '), "-NoProfile"),
            "M-e1.2 -NoProfile retiré du second processus": (self.muter(
                "('-NoProfile -ExecutionPolicy", "('-ExecutionPolicy"), "second processus"),
            "M-e1.2 PSModulePath retiré": (self.muter(
                MODULES_DE_WINDOWS + " ", ""), "PSModulePath"),
            "powershell par son nom": (self.muter(
                "echo Windows va demander", "powershell -v\r\necho Windows va demander"),
                "détourner"),
            "un argument passé au script": (self.muter(
                "$env:BILAN_SCRIPT + $q)", "$env:BILAN_SCRIPT + $q + ' -Confirme')"),
                "argument"),
            "un chemin interpolé": (self.muter(
                "-File ' + $q", "-File %~dp0 ' + $q"), "interpolée"),
            "le refus n'est plus jugé": (self.muter(
                "if errorlevel 1 goto refusee\r\n", ""), "refus de l'autorisation"),
            "l'extraction n'est plus vérifiée": (self.muter(
                'if not exist "%BILAN_SCRIPT%" goto extraire\r\n', ""), "absence du script"),
            "fins de ligne LF": (self.brut.replace(b"\r\n", b"\n"), "CRLF"),
            "BOM": (b"\xef\xbb\xbf" + self.brut, "BOM"),
            "accent": (self.brut + "é".encode("utf-8"), "non ASCII"),
            "expansion retardée": (self.muter(
                "setlocal DisableDelayedExpansion", "setlocal EnableDelayedExpansion"),
                "setlocal"),
        }
        for nom, (octets, fragment) in mutations.items():
            with self.subTest(nom):
                trouves = defauts_du_lanceur(octets)
                self.assertTrue(any(fragment in d for d in trouves),
                                "%s : « %s » attendu dans %s" % (nom, fragment, trouves))


# ---------------------------------------------------------------------------
# installer-poste.ps1
# ---------------------------------------------------------------------------

SCRIPTS_APPELES = ("preparer-poste.ps1", "installer-demarrage.ps1")
INTERDITS_AU_GESTE = re.compile(
    r"(?<![\w-])(?:Start-Transcript|Set-ExecutionPolicy|Invoke-Expression|iex|Add-Content"
    r"|Set-Content|Out-File|Tee-Object|New-NetIPAddress|Set-NetIPAddress)(?![\w-])", re.IGNORECASE)


def _blocs_englobants(code, position):
    """Les positions des accolades ouvrantes qui englobent `position`."""
    pile = []
    for i, caractere in enumerate(code[:position]):
        if caractere == "{":
            pile.append(i)
        elif caractere == "}" and pile:
            pile.pop()
    return pile


def _fermeture(code, ouvrante):
    profondeur = 0
    for i in range(ouvrante, len(code)):
        if code[i] == "{":
            profondeur += 1
        elif code[i] == "}":
            profondeur -= 1
            if profondeur == 0:
                return i
    return len(code)


def defauts_de_l_appel(code, script):
    """`& (Join-Path $racine "<script>")` : une instruction nue, jamais capturée. Une capture ou un
    tube ferait de la sortie de Python un tube, et ses invites ne s'afficheraient plus."""
    motif = '& (Join-Path $racine "%s")' % script
    if code.count(motif) != 1:
        return ["%s n'est pas appelé une fois, sous sa forme attendue" % script]
    position = code.find(motif)
    defauts = []
    debut = code.rfind("\n", 0, position) + 1
    if code[debut:position].strip():
        defauts.append("%s : l'appel n'ouvre pas sa ligne (capture ?)" % script)
    fin = code.find("\n", position)
    while code[position:fin].rstrip().endswith("`"):
        fin = code.find("\n", fin + 1)
    instruction = code[position:fin]
    if "|" in instruction or ">" in instruction:
        defauts.append("%s : la sortie est passée dans un tube ou redirigée" % script)
    for ouvrante in _blocs_englobants(code, position):
        avant = code[code.rfind("\n", 0, ouvrante) + 1:ouvrante]
        if re.search(r"\$[\w:]+\s*\+?=|\$\(|@\(|\bfunction\b", avant):
            defauts.append("%s : appelé dans un bloc capturé ou une fonction" % script)
        fermante = _fermeture(code, ouvrante)
        apres = code[fermante + 1:code.find("\n", fermante)]
        if re.match(r"\s*[|>]", apres):
            defauts.append("%s : le bloc qui l'appelle est passé dans un tube" % script)
    avant_l_appel = code[:debut].rstrip().split("\n")[-1].strip()
    if avant_l_appel != "$global:LASTEXITCODE = 0":
        defauts.append("%s : $LASTEXITCODE n'est pas remis à zéro avant l'appel" % script)
    apres_l_appel = code[fin:fin + 200]
    if "$LASTEXITCODE" not in apres_l_appel:
        defauts.append("%s : son code de retour est ignoré" % script)
    return defauts


# Les formes du journal telles que le script les écrit, chacune au plus aussi large que celle du
# contrat (FORMES_DU_CONTRAT) : une forme relâchée ne laisse aucune trace dans un journal réel.
FORMES_DU_SCRIPT = {
    "version": r"^[0-9]+\.[0-9]+\.[0-9]+\z", "python": r"^[0-9]+\.[0-9]+\.[0-9]+\z",
    "build": r"^[0-9]{1,9}\z", "sac": r"^(On|Off|Eval|inconnu)\z",
    "mode": r"^(premiere|reprise|reinstallation)\z", "etape": r"^[0-9]{1,3}\z",
    "code": r"^-?[0-9]{1,10}\z",
    "script": r"^(installer-poste\.ps1|preparer-poste\.ps1|installer-demarrage\.ps1|"
              r"desinstaller-demarrage\.ps1|autre)\z",
    "ligne": r"^[0-9]{1,6}\z", "erreur": r"^[A-Za-z.]{1,80}\z", "duree_s": r"^[0-9]{1,8}\z",
}

# Chaque trace, à elle seule, interdit d'effacer la clé d'autorité.
TRACES_DU_CERTIFICAT = ('Join-Path $racine "cle.pem"', 'Join-Path $racine "certificat.pem"',
                        '"Pour la tablette\\autorite.crt"', '"Cert:\\LocalMachine\\Root"',
                        "CN=Autorite Bilan Posturologique", "$tachesDuPc.Count -gt 0")


def defauts_du_journal(code):
    """Les listes et les formes du journal, comparées mot pour mot au contrat."""
    defauts = []
    bloc = re.search(r"^\$formesDuJournal = @\{\n(.*?)^\}", code, re.DOTALL | re.MULTILINE)
    if bloc is None:
        return ["la table des formes du journal est introuvable"]
    formes = {}
    for ligne in bloc.group(1).split("\n"):
        if not ligne.strip():
            continue
        trouve = re.match(r"\s*(\w+)\s*=\s*'([^']*)'\s*$", ligne)
        if trouve is None:
            return ["une forme du journal n'est pas une chaîne simple : " + ligne.strip()[:40]]
        formes[trouve.group(1)] = trouve.group(2)
    for cle in sorted(set(formes) | set(FORMES_DU_SCRIPT)):
        if formes.get(cle) != FORMES_DU_SCRIPT.get(cle):
            defauts.append("forme du journal « %s » autre que celle du contrat" % cle)
    for nom, attendues in (("evenementsDuJournal", EVENEMENTS_DU_CONTRAT),
                           ("clesDuJournal", tuple(FORMES_DU_CONTRAT))):
        liste = re.search(r"^\$%s = @\((.*?)\)" % nom, code, re.DOTALL | re.MULTILINE)
        ecrites = re.findall(r'"([^"]*)"', liste.group(1)) if liste else []
        if sorted(ecrites) != sorted(attendues):
            defauts.append("liste fermée « %s » autre que celle du contrat" % nom)
    return defauts


def defauts_des_traces(code):
    """La clé d'autorité seule n'est effacée que si rien n'indique que son certificat a existé."""
    fonction = re.search(r"^function Test-AutoriteDejaPubliee \{.*?^\}", code,
                         re.DOTALL | re.MULTILINE)
    if fonction is None:
        return ["la recherche des traces du certificat est introuvable"]
    corps = fonction.group(0)
    defauts = ["trace du certificat non cherchée : " + trace
               for trace in TRACES_DU_CERTIFICAT if trace not in corps]
    if not re.search(r"\} catch \{\s*return \$true\s*\}", corps):
        defauts.append("au doute, la recherche des traces ne refuse pas")
    if not re.search(r"if \(Test-AutoriteDejaPubliee\) \{[^{}]*\} else \{\s*"
                     r"Remove-Item -LiteralPath \$cleDAutorite", code):
        defauts.append("la clé d'autorité est effacée sans chercher les traces du certificat")
    return defauts


def defauts_de_l_etat_en_service(code):
    """Une tâche en place pour ce dossier l'emporte sur le témoin, et le témoin n'y est jamais
    écrit ; une seule installation à la fois."""
    defauts = []
    affectation = re.findall(r"^[ \t]*\$enService = (?!\$false)(.*?\.Count -gt 0)[ \t]*$", code,
                             re.DOTALL | re.MULTILINE)
    if len(affectation) != 1 or "$temoin" in affectation[0] or "WorkingDirectory" not in affectation[0] \
            or '$tachesDuPc | Where-Object { $_.TaskName -eq "BilanPosturo" -and' not in affectation[0]:
        defauts.append("le cabinet en service ne se juge plus à la seule tâche de ce dossier")
    ecriture = code.find("WriteAllText($temoin")
    englobants = [code[code.rfind("\n", 0, o) + 1:o].strip() for o in _blocs_englobants(code, ecriture)]
    if "if (-not $enService)" not in englobants:
        defauts.append("le témoin peut être écrit sur un cabinet en service")
    if not re.search(r"if \(\$enService -and \(Test-Path -LiteralPath \$temoin\)\) \{\s*"
                     r"Remove-Item -LiteralPath \$temoin", code):
        defauts.append("le témoin périmé d'un cabinet en service n'est plus retiré")
    verrou = code.find('"Global\\BilanPosturo-installation"')
    debut = code.find('Consigner "DEBUT"')
    if verrou < 0 or debut < 0 or not verrou < debut \
            or not re.search(r"if \(-not \$verrouTenu\) \{[^{}]*throw", code):
        defauts.append("une seconde installation n'est plus refusée avant tout effet")
    if "catch [System.Threading.AbandonedMutexException] { $verrouTenu = $true }" not in code:
        defauts.append("le verrou d'une installation tuée n'est pas repris")
    # Un seul relevé des tâches, qui échoue fort : « aucune tâche » ne doit pas pouvoir être une panne.
    if code.count("Get-ScheduledTask") != 1 or not re.search(
            r'try \{\s*\$tachesDuPc = @\(Get-ScheduledTask -TaskName "BilanPosturo\*" -ErrorAction Stop\)'
            r'\s*\} catch \{\s*\$planificateurMuet = \$true\s*\}', code):
        defauts.append("un planificateur muet se lit « aucune tâche »")
    refus = re.search(r'if \(\$planificateurMuet\) \{\s*throw "Le planificateur', code)
    if refus is None or not debut < refus.start() < code.find("Remove-Item -LiteralPath $temoin") \
            or not refus.start() < ecriture:
        defauts.append("un planificateur muet n'arrête plus avant tout effet")
    liberation, attente = code.find("ReleaseMutex()"), code.rfind("Read-Host")
    if liberation < 0 or liberation > attente:
        defauts.append("le verrou n'est pas libéré avant l'attente d'une touche")
    return defauts


def defauts_de_la_fin(code):
    """Ce que dit l'écran : le réseau Public sous l'adresse, et jamais la dérogation."""
    defauts = []
    adresse = code.find('"    https://{0}:{1}"')
    public = code.find('$_.NetworkCategory -eq "Public"')
    if adresse < 0 or public < adresse \
            or not re.search(r'NetworkCategory -eq "Public" \}\)\.Count -gt 0\) \{\s*'
                             r'Write-Host "ATTENTION[^"]*Public', code):
        defauts.append("un réseau Public n'est plus signalé sous l'adresse")
    if not re.search(r'if \(\$messageAffiche -match "DerogationChiffrement"\) \{\s*'
                     r'\$messageAffiche = "(?![^"]*Derogation)', code):
        defauts.append("la dérogation proposée par l'installateur du démarrage n'est pas retirée")
    return defauts


def defauts_du_geste(brut):
    """Les défauts d'`installer-poste.ps1` (octets), liste vide si tout va bien. Contrôle de forme
    et d'ordre ; l'exécution est jouée par les classes `…SousWindows`."""
    defauts = []
    if not brut.startswith(b"\xef\xbb\xbf"):
        defauts.append("BOM absent")
    corps = brut.decode("utf-8-sig")
    if re.search(r"(?<!\r)\n", corps) or "\r" in corps.replace("\r\n", ""):
        defauts.append("fins de ligne autres que CRLF")
    if any(ord(c) > 127 for c in corps):
        defauts.append("caractère non ASCII")
    texte = corps.replace("\r\n", "\n")
    if not re.search(r"^#Requires -RunAsAdministrator\s*$", texte, re.MULTILINE):
        defauts.append("#Requires -RunAsAdministrator absent")
    code = _retirer_commentaires(texte)
    parametres = re.match(r"\s*param\((.*?)\n\)", code, re.DOTALL)
    if parametres is None:
        return defauts + ["le bloc param est introuvable en tête"]
    if re.findall(r"\$(\w+)", parametres.group(1)) != [
            "Adresse", "ReservationFaite", "DerogationChiffrement", "Confirme", "SansPause"]:
        defauts.append("les paramètres ne sont pas ceux du contrat")
    premiere = code[parametres.end():].strip().split("\n")[0]
    if premiere != '$env:PSModulePath = "$PSHOME\\Modules"':
        defauts.append("la première instruction ne réduit pas PSModulePath aux modules de Windows")
    for exigee in ('$ErrorActionPreference = "Stop"', "$racine = $PSScriptRoot"):
        if exigee not in code.split("\n"):
            defauts.append("ligne absente : " + exigee)
    for motif in (INTERDITS_AU_GESTE, APPELS_INTERDITS_A_LA_PREPARATION):
        for m in motif.finditer(code):
            defauts.append("appel interdit « %s »" % m.group(0))
    for script in SCRIPTS_APPELES:
        defauts += defauts_de_l_appel(code, script)

    # Le journal : une seule écriture, dans Consigner, qui juge chaque valeur.
    consigner = re.search(r"^function Consigner\(.*?^\}", code, re.DOTALL | re.MULTILINE)
    if consigner is None:
        return defauts + ["la fonction Consigner est introuvable"]
    if code.count("AppendAllText") != 1 or "AppendAllText" not in consigner.group(0):
        defauts.append("le journal s'écrit hors de Consigner")
    if code.count("WriteAllText") != 1 or "WriteAllText($temoin," not in code:
        defauts.append("une autre écriture que le témoin")
    if "-cmatch $formesDuJournal[$cle]" not in consigner.group(0):
        defauts.append("Consigner ne juge plus la forme des valeurs")
    if "foreach ($cle in $clesDuJournal)" not in consigner.group(0):
        defauts.append("Consigner n'écrit plus les seules clés de la liste")
    if "LinkType" not in consigner.group(0) or "ReparsePoint" not in consigner.group(0):
        defauts.append("Consigner ne refuse plus un lien")
    # Le message d'une erreur ne va qu'à l'écran, directement ou par $messageAffiche.
    for ligne in code.split("\n"):
        nue = ligne.strip()
        if ".Message" in nue and nue != "$messageAffiche = $erreurRencontree.Exception.Message":
            defauts.append("un message d'erreur ailleurs qu'à l'écran : " + nue[:60])
        if "$messageAffiche" in nue and not nue.startswith(
                ("$messageAffiche = ", "if ($messageAffiche -match ", "Write-Host $messageAffiche")):
            defauts.append("un message d'erreur ailleurs qu'à l'écran : " + nue[:60])
    defauts += defauts_du_journal(code)
    defauts += defauts_des_traces(code)
    defauts += defauts_de_l_etat_en_service(code)
    defauts += defauts_de_la_fin(code)
    if '@("BilanPosturo", "BilanPosturo-MiseAJour")' not in code:
        defauts.append("la tâche de mise à jour d'un autre dossier n'est plus refusée")

    # Les suppressions : deux cibles, et la clé d'autorité seulement sous le témoin « neuve ».
    cibles = re.findall(r"Remove-Item\s+(?:-LiteralPath\s+)?(\S+)", code)
    if sorted(cibles) != ["$cleDAutorite", "$temoin", "$temoin"]:
        defauts.append("suppression d'autre chose que la clé seule et le témoin")
    condition = ('} elseif ("$(Get-Content -LiteralPath $temoin -Raw)".Trim() -ceq "autorite=neuve" '
                 '-and\n-not (Test-Path -LiteralPath $certificatDAutorite) -and\n'
                 '(Test-Path -LiteralPath $cleDAutorite)) {\nif (Test-AutoriteDejaPubliee) {')
    a_plat = "\n".join(ligne.strip() for ligne in code.split("\n"))
    if condition not in a_plat:
        defauts.append("la clé d'autorité est effacée hors de sa condition")
    # La dérogation n'est jamais proposée à l'écran, et le disque se juge avant tout effet.
    for ligne in code.split("\n"):
        if re.search(r"Read-Host|Write-Host|throw", ligne) and "Derogation" in ligne:
            defauts.append("la dérogation est proposée à l'écran")
    if re.search(r"\$DerogationChiffrement\s*=", code[parametres.end():]):
        defauts.append("la dérogation est posée par le script")
    disque, temoin = code.find("Get-BitLockerVolume"), code.find("WriteAllText($temoin")
    preparation = code.find('& (Join-Path $racine "preparer-poste.ps1")')
    deblocage = code.find("Unblock-File")
    if min(disque, temoin, deblocage, preparation) < 0 \
            or not disque < temoin < deblocage < preparation:
        defauts.append("ordre : refus, témoin, déblocage, préparation")
    return defauts


class GardeDuGeste(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.brut = INSTALLER_PS1.read_bytes()
        cls.texte = cls.brut.decode("utf-8-sig")

    def muter(self, ancien, nouveau, fois=1):
        self.assertEqual(self.texte.count(ancien), fois, ancien)
        return self.texte.replace(ancien, nouveau).encode("utf-8-sig")

    def test_le_script_est_conforme(self):
        self.assertEqual(defauts_du_geste(self.brut), [])

    def test_chaque_regle_rougit_pour_sa_raison(self):
        crlf = "\r\n"
        appel = '& (Join-Path $racine "preparer-poste.ps1") -Adresse'
        fin_appel = "-Suivi $suivi"
        mutations = {
            "M-e1.2 PSModulePath retiré": (self.muter(
                '$env:PSModulePath = "$PSHOME\\Modules"' + crlf, ""), "PSModulePath"),
            "PSModulePath réduit par une commande": (self.muter(
                '$env:PSModulePath = "$PSHOME\\Modules"',
                '$env:PSModulePath = Join-Path $PSHOME "Modules"'), "PSModulePath"),
            "PSModulePath après une autre commande": (self.muter(
                '$env:PSModulePath = "', 'Get-Date' + crlf + '$env:PSModulePath = "'),
                "PSModulePath"),
            "M-e1.4 un tube derrière la préparation": (self.muter(
                fin_appel, fin_appel + " | Out-Host"), "tube"),
            "la préparation capturée": (self.muter(appel, "$x = " + appel), "capture"),
            "la sortie redirigée": (self.muter(fin_appel, fin_appel + " 6>&1"), "redirigée"),
            "tout le bloc capturé": (self.muter(
                "if ($poursuivre) {", "$x = & { if ($poursuivre) {"), "capturé"),
            "le code de la préparation ignoré": (self.muter(
                "if ($LASTEXITCODE -ne 0) {" + crlf + '            throw "La preparation',
                "if ($false) {" + crlf + '            throw "La preparation'), "ignoré"),
            "M-e1.6 le code de l'installateur ignoré": (self.muter(
                "$codeDuDemarrage = $LASTEXITCODE" + crlf + '        Consigner "DEMARRAGE"',
                "$codeDuDemarrage = 0" + crlf + '        Consigner "DEMARRAGE"'), "ignoré"),
            "Start-Transcript": (self.muter(
                "$chronometre = [", "Start-Transcript x" + crlf + "$chronometre = ["), "interdit"),
            "Set-ExecutionPolicy": (self.muter(
                "$chronometre = [", "Set-ExecutionPolicy Bypass" + crlf + "$chronometre = ["),
                "interdit"),
            "un téléchargement": (self.muter(
                "$chronometre = [", "Invoke-WebRequest x" + crlf + "$chronometre = ["), "interdit"),
            "M-e1.3 le message au journal": (self.muter(
                "erreur = $erreurRencontree.Exception.GetType().FullName",
                "erreur = $erreurRencontree.Exception.Message"), "message d'erreur"),
            "M-e1.3 la forme n'est plus jugée": (self.muter(
                " -and \"$($faits[$cle])\" -cmatch $formesDuJournal[$cle]", ""), "forme"),
            "un lien n'est plus refusé": (self.muter(
                "$present.LinkType -or", "$false -or"), "lien"),
            "M-e1.5 la clé effacée sans le témoin": (self.muter(
                '"$(Get-Content -LiteralPath $temoin -Raw)".Trim() -ceq "autorite=neuve" -and',
                "$true -and"), "hors de sa condition"),
            "la clé effacée malgré un certificat": (self.muter(
                "-not (Test-Path -LiteralPath $certificatDAutorite) -and" + crlf
                + "                    (Test-Path", "(Test-Path"), "hors de sa condition"),
            "une suppression de plus": (self.muter(
                "$aDebloquer | Unblock-File", "Remove-Item $racine -Recurse" + crlf
                + "        $aDebloquer | Unblock-File"), "suppression"),
            "la dérogation proposée": (self.muter(
                "Write-Host \"Ce PC porte deja",
                "Write-Host \"Derogation ?\"" + crlf + "        Write-Host \"Ce PC porte deja"),
                "proposée"),
            "le déblocage après la préparation": (self.muter(
                "$aDebloquer | Unblock-File -ErrorAction SilentlyContinue" + crlf, ""), "ordre"),
            "un mot de passe en paramètre": (self.muter(
                "[switch]$SansPause", "[switch]$SansPause," + crlf + "    [string]$MotDePasse"),
                "paramètres"),
            "la forme de ligne relâchée": (self.muter(
                "ligne   = '^[0-9]{1,6}\\z'", "ligne   = '.'"), "« ligne »"),
            "la forme d'erreur relâchée": (self.muter(
                "erreur  = '^[A-Za-z.]{1,80}\\z'", "erreur  = '.'"), "« erreur »"),
            "une clé de plus au journal": (self.muter(
                '"erreur", "duree_s")', '"erreur", "duree_s", "adresse")'), "clesDuJournal"),
            "un événement de plus": (self.muter(
                '"REUSSITE", "FIN")', '"REUSSITE", "FIN", "NOTE")'), "evenementsDuJournal"),
            "la tâche ne l'emporte plus sur le témoin": (self.muter(
                "}).Count -gt 0" + crlf + '    $mode = "premiere"',
                "-and -not (Test-Path -LiteralPath $temoin) }).Count -gt 0" + crlf
                + '    $mode = "premiere"'), "seule tâche"),
            "le témoin écrit sur un cabinet en service": (self.muter(
                "if (-not $enService) {", "if ($true) {"), "écrit sur un cabinet en service"),
            "le témoin périmé reste": (self.muter(
                "if ($enService -and (Test-Path -LiteralPath $temoin)) {",
                "if ($false) {"), "périmé"),
            "les traces ne sont plus cherchées": (self.muter(
                "if (Test-AutoriteDejaPubliee) {", "if ($false) {"), "sans chercher les traces"),
            "au doute, effacer": (self.muter("return $true", "return $false"), "au doute"),
            "le certificat du serveur n'est plus une trace": (self.muter(
                '"certificat.pem"', '"x.pem"'), "trace du certificat"),
            "le magasin n'est plus une trace": (self.muter(
                '"Cert:\\LocalMachine\\Root"', '"Cert:\\CurrentUser\\My"'), "trace du certificat"),
            "l'échec du planificateur tu": (self.muter(
                '"BilanPosturo*" -ErrorAction Stop', '"BilanPosturo*" -ErrorAction SilentlyContinue'),
                "planificateur muet se lit"),
            "l'échec du planificateur avalé": (self.muter(
                "$planificateurMuet = $true", "$planificateurMuet = $false"),
                "planificateur muet se lit"),
            "le planificateur muet n'arrête plus": (self.muter(
                "if ($planificateurMuet) {" + crlf + "        throw",
                "if ($false) {" + crlf + "        throw"), "n'arrête plus"),
            "pas de verrou": (self.muter(
                "if (-not $verrouTenu) {", "if ($false) {"), "seconde installation"),
            "un verrou abandonné bloque": (self.muter(
                "catch [System.Threading.AbandonedMutexException] { $verrouTenu = $true }",
                "catch { }"), "tuée"),
            "le verrou gardé pendant la pause": (self.muter(
                "if ($verrouTenu) { $verrou.ReleaseMutex() }" + crlf, ""), "attente d'une touche"),
            "le réseau Public n'est plus signalé": (self.muter(
                '$_.NetworkCategory -eq "Public"', '$_.NetworkCategory -eq "Inconnu"'), "Public"),
            "la dérogation revient à l'écran": (self.muter(
                'if ($messageAffiche -match "DerogationChiffrement") {', "if ($false) {"),
                "n'est pas retirée"),
            "le message au journal par la variable": (self.muter(
                "erreur = $erreurRencontree.Exception.GetType().FullName",
                "erreur = $messageAffiche"), "message d'erreur"),
            "la mise à jour d'un autre dossier admise": (self.muter(
                '@("BilanPosturo", "BilanPosturo-MiseAJour")', '@("BilanPosturo")'),
                "mise à jour"),
            "BOM retiré": (self.texte.encode("utf-8"), "BOM"),
            "fins de ligne LF": (self.texte.replace(crlf, "\n").encode("utf-8-sig"), "CRLF"),
            "accent": (self.muter('"Installation terminee."', '"Installation terminée."'),
                       "non ASCII"),
            "#Requires retiré": (self.muter(
                "#Requires -RunAsAdministrator", "#Requires -Version 5"), "#Requires"),
        }
        for nom, (octets, fragment) in mutations.items():
            with self.subTest(nom):
                trouves = defauts_du_geste(octets)
                self.assertTrue(any(fragment in d for d in trouves),
                                "%s : « %s » attendu dans %s" % (nom, fragment, trouves))


# ---------------------------------------------------------------------------
# La grammaire du journal (contrat C3-T3e, e1.7) : la table du contrat, recopiée ici exprès. Elle
# est l'oracle : la dériver du script laisserait passer un script dont les formes se relâchent.
# ---------------------------------------------------------------------------

FORMES_DU_CONTRAT = {
    "version": r"[0-9]+\.[0-9]+\.[0-9]+", "python": r"[0-9]+\.[0-9]+\.[0-9]+",
    "build": r"[0-9]+", "etape": r"[0-9]+", "code": r"-?[0-9]+", "ligne": r"[0-9]+",
    "duree_s": r"[0-9]+",
    "script": r"installer-poste\.ps1|preparer-poste\.ps1|installer-demarrage\.ps1|"
              r"desinstaller-demarrage\.ps1|autre",
    "erreur": r"[A-Za-z.]{1,80}", "sac": r"On|Off|Eval|inconnu",
    "mode": r"premiere|reprise|reinstallation",
}
EVENEMENTS_DU_CONTRAT = ("DEBUT", "ETAPE", "DEMARRAGE", "ECHEC", "REUSSITE", "FIN")


def lire_journal(octets):
    """Les lignes d'`installation.log` : (événement, {clé: valeur}), et les défauts de forme."""
    defauts, lignes = [], []
    if any(o > 127 for o in octets):
        defauts.append("octet non ASCII")
    for numero, ligne in enumerate(octets.decode("ascii", "replace").split("\r\n"), 1):
        if not ligne:
            continue
        morceaux = ligne.split(" ")
        if len(morceaux) < 2 \
                or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", morceaux[0]) \
                or morceaux[1] not in EVENEMENTS_DU_CONTRAT:
            defauts.append("ligne %d : horodatage ou événement" % numero)
            continue
        faits = {}
        for morceau in morceaux[2:]:
            cle, egal, valeur = morceau.partition("=")
            forme = FORMES_DU_CONTRAT.get(cle)
            if not egal or forme is None or not re.fullmatch(forme, valeur):
                defauts.append("ligne %d : fait hors de la liste fermée (%s)" % (numero, cle))
            faits[cle] = valeur
        lignes.append((morceaux[1], faits))
    return lignes, defauts


class GrammaireDuJournal(unittest.TestCase):
    """Le juge des journaux réels, mis en échec : un juge qui accepte tout ne prouverait rien."""

    BONNE = (b"2026-12-22T10:00:00 DEBUT version=1.1.0 python=3.14.11 build=26100 sac=Off "
             b"mode=premiere\r\n2026-12-22T10:00:01 ECHEC etape=3 script=preparer-poste.ps1 "
             b"ligne=12 erreur=System.Management.Automation.RuntimeException duree_s=1\r\n")

    def test_un_journal_conforme_passe(self):
        lignes, defauts = lire_journal(self.BONNE)
        self.assertEqual(defauts, [])
        self.assertEqual([e for e, _ in lignes], ["DEBUT", "ECHEC"])

    def test_ce_qui_sort_de_la_liste_est_vu(self):
        for nom, ajout in (("un chemin", b"ligne=C:\\x"), ("un message", b"erreur=Le fichier"),
                           ("une clé inconnue", b"adresse=x"),
                           ("une adresse en build", b"build=192.168.1.10"),
                           ("un script inconnu", b"script=x.ps1"),
                           ("un événement inconnu", b"\r\n2026-12-22T10:00:00 NOTE code=1")):
            with self.subTest(nom):
                octets = self.BONNE[:-2] + b" " + ajout + b"\r\n"
                self.assertTrue(lire_journal(octets)[1], nom)


# ---------------------------------------------------------------------------
# Sous Windows : ce que partagent les classes qui installent
# ---------------------------------------------------------------------------

class Poste(nu.PosteNu):
    """`PosteNu`, les gestes de `PosteNuSousWindows` (repris, non recopiés) et ceux d'e1."""

    NOMS_DES_TACHES = nu.PosteNuSousWindows.NOMS_DES_TACHES
    NOM_DE_LA_REGLE = nu.PosteNuSousWindows.NOM_DE_LA_REGLE
    powershell_court = classmethod(nu.PosteNuSousWindows.__dict__["powershell_court"].__func__)
    etat_du_poste = classmethod(nu.PosteNuSousWindows.__dict__["etat_du_poste"].__func__)
    nettoyer_le_poste = classmethod(nu.PosteNuSousWindows.__dict__["nettoyer_le_poste"].__func__)
    laisser_a_un_compte_ordinaire = classmethod(
        nu.PosteNuSousWindows.__dict__["laisser_a_un_compte_ordinaire"].__func__)

    @classmethod
    def exiger_un_poste_vierge(cls):
        cls.exiger_un_lanceur_jetable()
        adresses = nu.adresses_privees_de_l_interface(cls.powershell)
        if not adresses:
            raise AssertionError("aucune interface en service n'a de passerelle IPv4 et une "
                                 "adresse privée : voir RELEVE_DES_INTERFACES ci-dessus")
        cls.adresse = adresses[0]
        code, sortie = cls.powershell_court(
            "[Environment]::GetFolderPath('CommonDesktopDirectory')", "bureau-public")
        cls.pour_la_tablette = os.path.join(sortie.strip(), "Pour la tablette")
        if os.path.exists(cls.pour_la_tablette):
            raise AssertionError("le poste n'est pas vierge : %s existe" % cls.pour_la_tablette)
        if cls.etat_du_poste() != (set(), False):
            raise AssertionError("le poste n'est pas vierge : des tâches ou la règle restent")

    @classmethod
    def fabriquer_le_paquet(cls, special=False, **options):
        """Le bac poste nu, plus ce qu'e1 ajoute au paquet. `special` : un nom de dossier à
        espaces, parenthèses, « & », apostrophe et « % »."""
        bac = cls.fabriquer_un_bac(poste_nu=True, **options)
        if special:
            cible = os.path.join(racine_du_volume(),
                                 "bilan (1) & l'ete 100%% %s" % secrets.token_hex(3))
            os.rename(bac, cible)
            bac = cible
        for relatif in ("Installer.cmd", "installer-poste.ps1", "demarrer-serveur.bat",
                        "formulaire/version.json"):
            shutil.copy(str(RACINE / relatif), os.path.join(bac, *relatif.split("/")))
        return bac

    @classmethod
    def commande_d_installation(cls, bac, *arguments):
        return [cls.powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                os.path.join(bac, "installer-poste.ps1")] + list(arguments)

    def arguments_de_ci(self):
        return ["-Adresse", self.adresse, "-ReservationFaite", "-DerogationChiffrement",
                "essai CI", "-SansPause"]

    @classmethod
    def installer(cls, bac, *arguments):
        # L'environnement du lanceur, PSModulePath de PowerShell 7 compris : le script doit
        # l'écarter de lui-même, comme au double-clic.
        return lancer_powershell(cls.commande_d_installation(bac, *arguments),
                                 nom="installer-poste", env=dict(os.environ))

    @staticmethod
    def journal(bac):
        with open(os.path.join(bac, "installation.log"), "rb") as f:
            return f.read()

    @classmethod
    def empreinte(cls, bac):
        import ssl
        with open(os.path.join(bac, "autorite.crt"), "r", encoding="ascii") as f:
            return hashlib.sha1(ssl.PEM_cert_to_DER_cert(f.read())).hexdigest().upper()

    @classmethod
    def retirer_l_autorite(cls, bac):
        if os.path.isfile(os.path.join(bac, "autorite.crt")):
            cls.powershell_court(
                "$ErrorActionPreference = 'SilentlyContinue'; "
                "Remove-Item -LiteralPath 'Cert:\\LocalMachine\\Root\\%s' -Force"
                % cls.empreinte(bac), "retrait-de-l-autorite")

    @classmethod
    def est_dans_le_magasin(cls, empreinte):
        _, sortie = cls.powershell_court(
            "Write-Output ('PRESENT|' + (Test-Path -LiteralPath "
            "'Cert:\\LocalMachine\\Root\\%s'))" % empreinte, "presence-dans-le-magasin")
        return "PRESENT|True" in sortie

    @classmethod
    def enregistrer_une_tache(cls, dossier, nom="BilanPosturo"):
        code, sortie = cls.powershell_court(
            "$a = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument '/c exit 0' "
            "-WorkingDirectory '%s'; Register-ScheduledTask -TaskName '%s' -Action $a "
            "-User 'SYSTEM' -Force | Out-Null" % (dossier.replace("'", "''"), nom), "tache-d-essai")
        if code != 0:
            raise AssertionError("la tâche d'essai n'a pas été enregistrée :\n" + sortie)

    @classmethod
    def sante(cls, bac, port):
        resultat = subprocess.run(
            [cls.python_exe, "-B", os.path.join(bac, "serveur", "installation.py"),
             "sonder-sante", "--port", str(port)],
            cwd=bac, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=120)
        return resultat.returncode, resultat.stdout.decode("utf-8", "replace")

    def exiger_un_journal_sans_donnee(self, octets, sortie):
        texte = octets.decode("ascii").lower()
        interdits = [self.adresse, UTILISATEUR, os.environ["COMPUTERNAME"],
                     os.environ["USERNAME"], "\\"]
        identite = nu.identite_fictive()
        interdits += [identite[c] for c in ("nom", "praticien", "adresse", "courriel",
                                            "telephone")]
        for motif in (r"Adresse MAC\s*:\s*(\S+)", r"Passerelle \(box\)\s*:\s*(\S+)"):
            trouve = re.search(motif, sortie)
            self.assertIsNotNone(trouve, sortie)
            interdits.append(trouve.group(1))
        for valeur in interdits:
            self.assertNotIn(valeur.lower(), texte)


FAUX_INSTALLATEUR = (
    "$admin = (New-Object Security.Principal.WindowsPrincipal("
    "[Security.Principal.WindowsIdentity]::GetCurrent())).IsInRole("
    "[Security.Principal.WindowsBuiltInRole]::Administrator)\r\n"
    "Set-Content -LiteralPath (Join-Path $PSScriptRoot 'temoin.txt') -Encoding UTF8 -Value @("
    "\"version=$($PSVersionTable.PSVersion.Major).$($PSVersionTable.PSVersion.Minor)\", "
    "\"eleve=$admin\", \"chemin=$PSCommandPath\")\r\n")


@unittest.skipIf(raison_de_saut_de_l_installation() is not None,
                 raison_de_saut_de_l_installation() or "")
class LanceurSousWindows(unittest.TestCase):
    """8.e1.1 : `Installer.cmd`, depuis un chemin à espaces, « & », « % », apostrophe,
    parenthèses et accent, lance le script voisin en Windows PowerShell 5.1 élevé."""

    NOM = "Essai (1) & l'été 100%"

    def setUp(self):
        self.dossier = os.path.join(racine_du_volume(), self.NOM)
        self.assertFalse(os.path.exists(self.dossier), self.dossier)
        os.makedirs(self.dossier)
        self.addCleanup(nu.effacer, self.dossier)
        self.lanceur = os.path.join(self.dossier, "Installer.cmd")
        shutil.copy(str(INSTALLER_CMD), self.lanceur)
        self.temoin = os.path.join(self.dossier, "temoin.txt")

    def poser_le_faux_script(self):
        with open(os.path.join(self.dossier, "installer-poste.ps1"), "w", encoding="ascii",
                  newline="") as f:
            f.write(FAUX_INSTALLATEUR)

    def lancer(self):
        # `/s` : cmd.exe ôte la seule paire extérieure, et garde les guillemets du chemin.
        resultat = subprocess.run(
            'cmd.exe /d /s /c ""%s""' % self.lanceur, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
        return resultat.returncode, resultat.stdout.decode("cp850", "replace")

    def lire_le_temoin(self):
        with open(self.temoin, encoding="utf-8-sig") as f:
            return dict(ligne.split("=", 1) for ligne in f.read().splitlines() if ligne)

    def exiger_le_temoin(self):
        temoin = self.lire_le_temoin()
        self.assertEqual(temoin["version"], "5.1")
        self.assertEqual(temoin["eleve"], "True")
        self.assertEqual(os.path.normcase(temoin["chemin"]), os.path.normcase(
            os.path.join(self.dossier, "installer-poste.ps1")))

    def test_le_script_voisin_est_lance_eleve_en_5_1(self):
        self.poser_le_faux_script()
        code, sortie = self.lancer()
        self.assertEqual(code, 0, sortie)
        self.assertTrue(os.path.isfile(self.temoin), sortie)
        self.exiger_le_temoin()

    def test_ouvert_comme_par_un_double_clic(self):
        # `Start-Process` sur le .cmd passe par le Shell, comme l'Explorateur : la ligne de
        # commande que cmd.exe reçoit n'est pas celle du test précédent. `pause` attend une
        # touche : on arrête le seul arbre de processus lancé ici.
        self.poser_le_faux_script()
        env = dict(os.environ, BILAN_CMD=self.lanceur, BILAN_TEMOIN=self.temoin)
        powershell = shutil.which("powershell")
        commande = (
            "$p = Start-Process -FilePath $env:BILAN_CMD -PassThru; "
            "$fin = (Get-Date).AddSeconds(90); "
            "while ((Get-Date) -lt $fin -and -not (Test-Path -LiteralPath $env:BILAN_TEMOIN)) "
            "{ Start-Sleep -Milliseconds 250 }; Start-Sleep -Seconds 1; "
            "$ok = Test-Path -LiteralPath $env:BILAN_TEMOIN; "
            "if (-not $p.HasExited) { & taskkill.exe /T /F /PID $p.Id | Out-Null }; "
            "Write-Output ('DOUBLE|' + $ok)")
        code, sortie = lancer_powershell(
            [powershell, "-NoProfile", "-Command", commande], nom="double-clic",
            env=environnement_windows_powershell(env))
        self.assertIn("DOUBLE|True", sortie, sortie)
        self.exiger_le_temoin()

    def test_sans_le_script_voisin_il_demande_d_extraire(self):
        code, sortie = self.lancer()
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("Extraire d'abord tout le paquet", sortie)
        self.assertFalse(os.path.exists(self.temoin))


# ---------------------------------------------------------------------------
# 8.e1.2 et 8.e1.5 : le bout en bout
# ---------------------------------------------------------------------------

def poser_la_marque_d_internet(chemin):
    with open(chemin + ":Zone.Identifier", "w", encoding="ascii") as f:
        f.write("[ZoneTransfer]\nZoneId=3\n")


def porte_la_marque_d_internet(chemin):
    try:
        with open(chemin + ":Zone.Identifier", "rb"):
            return True
    except FileNotFoundError:
        return False


@unittest.skipUnless(os.name == "nt", "magasin de certificats, tâches SYSTEM : Windows seulement")
class GesteUniqueSousWindows(Poste, unittest.TestCase):
    """8.e1.2 : un seul script, de `config.json` (que le test écrit : `getpass` lit la console)
    à `/sante`, dans un dossier au nom difficile, les fichiers marqués « venant d'Internet »."""

    MARQUES = ("installer-poste.ps1", "preparer-poste.ps1", "installer-demarrage.ps1",
               "demarrer-serveur.bat", "serveur\\serveur.py", "formulaire\\version.json")

    @classmethod
    def setUpClass(cls):
        cls.exiger_un_poste_vierge()
        cls.port = port_libre()
        cls.bac = cls.fabriquer_le_paquet(special=True, port=cls.port)
        cls.laisser_a_un_compte_ordinaire(os.path.join(cls.bac, "config.json"))
        cls.addClassCleanup(nu.effacer, cls.bac)
        cls.addClassCleanup(nu.effacer, cls.pour_la_tablette)
        cls.addClassCleanup(cls.retirer_l_autorite, cls.bac)
        cls.addClassCleanup(cls.nettoyer_le_poste)
        os.makedirs(os.path.join(cls.bac, "bilans"))
        cls.bilan = os.path.join(cls.bac, "bilans", "temoin.pdf")
        with open(cls.bilan, "wb") as f:
            f.write(b"%PDF-1.4 temoin")
        for relatif in cls.MARQUES:
            poser_la_marque_d_internet(os.path.join(cls.bac, relatif))
        poser_la_marque_d_internet(cls.bilan)
        cls.code, cls.sortie = cls.installer(
            cls.bac, "-Adresse", cls.adresse, "-ReservationFaite", "-DerogationChiffrement",
            "essai CI", "-SansPause")
        cls.journal_initial = cls.journal(cls.bac)

    def test_l_enchainement_rend_0_et_le_serveur_repond(self):
        self.assertEqual(self.code, 0, self.sortie)
        taches, regle = self.etat_du_poste()
        self.assertIn("BilanPosturo", taches)
        self.assertTrue(regle, "la règle de pare-feu n'a pas été créée")
        self.assertTrue(self.est_dans_le_magasin(self.empreinte(self.bac)))
        code, sortie = self.sante(self.bac, self.port)
        self.assertEqual(code, 0, sortie)
        self.assertFalse(os.path.exists(os.path.join(self.bac, "installation.en-cours")))

    def test_la_fin_donne_une_seule_adresse(self):
        plat = _normaliser(self.sortie)
        self.assertIn("Installationterminee.", plat, self.sortie)
        dernier = plat[plat.index("Installationterminee."):]
        self.assertEqual(re.findall(r"https://[0-9.]+:[0-9]+", dernier),
                         ["https://%s:%d" % (self.adresse, self.port)], self.sortie)
        self.assertNotIn("Installermaintenant", plat, self.sortie)

    def test_les_fichiers_sont_debloques_jamais_les_bilans(self):
        for relatif in self.MARQUES:
            with self.subTest(relatif):
                self.assertFalse(porte_la_marque_d_internet(os.path.join(self.bac, relatif)))
        self.assertTrue(porte_la_marque_d_internet(self.bilan))

    def test_le_journal_ne_porte_que_la_liste_fermee(self):
        lignes, defauts = lire_journal(self.journal_initial)
        self.assertEqual(defauts, [], self.journal_initial)
        evenements = [e for e, _ in lignes]
        self.assertEqual(evenements[0], "DEBUT")
        self.assertEqual(evenements[-2:], ["REUSSITE", "FIN"])
        self.assertIn("DEMARRAGE", evenements)
        self.assertEqual([f.get("etape") for e, f in lignes if e == "ETAPE"],
                         [str(n) for n in range(10)])
        debut = lignes[0][1]
        self.assertEqual(debut.get("mode"), "premiere")
        self.assertEqual(debut.get("python"), self.python["version"])
        for cle in ("version", "build", "sac"):
            self.assertIn(cle, debut)
        self.assertEqual(lignes[-1][1].get("code"), "0")
        self.exiger_un_journal_sans_donnee(self.journal_initial, self.sortie)

    def test_un_cabinet_en_service_n_est_pas_reinstalle_sans_un_oui(self):
        # Entrée vide : personne n'a tapé « oui ».
        avant = self.empreinte(self.bac)
        code, sortie = self.installer(self.bac, *self.arguments_de_ci())
        self.assertEqual(code, 0, sortie)
        self.assertIn("Reinstallationabandonnee", _normaliser(sortie), sortie)
        self.assertNotIn("Etape0:", _normaliser(sortie), sortie)
        self.assertIn("BilanPosturo", self.etat_du_poste()[0])
        self.assertFalse(os.path.exists(os.path.join(self.bac, "installation.en-cours")))
        self.assertEqual(self.empreinte(self.bac), avant)

    def chemin(self, nom):
        return os.path.join(self.bac, nom)

    def poser_un_temoin_neuve(self):
        with open(self.chemin("installation.en-cours"), "wb") as f:
            f.write(b"autorite=neuve")

    def test_un_temoin_perime_est_retire_et_la_question_posee(self):
        # La tâche est en place : le témoin, laissé par une première tentative ou par les
        # commandes de secours, ne fait pas de ce cabinet une installation inachevée.
        self.poser_un_temoin_neuve()
        code, sortie = self.installer(self.bac, *self.arguments_de_ci())
        self.assertEqual(code, 0, sortie)
        self.assertIn("Reinstallationabandonnee", _normaliser(sortie), sortie)
        self.assertFalse(os.path.exists(self.chemin("installation.en-cours")))

    def test_un_cabinet_en_service_ne_perd_jamais_sa_cle_d_autorite(self):
        # Le scénario de l'audit : témoin oublié et `autorite.crt` déplacé.
        with open(self.chemin("autorite-cle.pem"), "rb") as f:
            cle = f.read()
        os.rename(self.chemin("autorite.crt"), self.chemin("autorite.deplace"))
        try:
            self.poser_un_temoin_neuve()
            code, sortie = self.installer(self.bac, "-Confirme", *self.arguments_de_ci())
            self.assertNotEqual(code, 0, sortie)
            self.assertIn("Etape6:", _normaliser(sortie), sortie)
            with open(self.chemin("autorite-cle.pem"), "rb") as f:
                self.assertEqual(f.read(), cle)
            self.assertFalse(os.path.exists(self.chemin("installation.en-cours")))
        finally:
            os.rename(self.chemin("autorite.deplace"), self.chemin("autorite.crt"))

    def test_une_reinstallation_qui_echoue_ne_pose_pas_de_temoin(self):
        code, sortie = self.installer(
            self.bac, "-Confirme", "-Adresse", "192.0.2.1", "-ReservationFaite", "-SansPause")
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("-Adresse", _normaliser(sortie), sortie)
        self.assertFalse(os.path.exists(self.chemin("installation.en-cours")))

    def test_le_refus_du_disque_ne_propose_jamais_la_derogation(self):
        # En réinstallation, c'est `installer-demarrage.ps1` qui juge le disque, et son refus
        # propose sa dérogation : au double-clic, elle ne s'affiche pas (A5).
        code, sortie = self.installer(
            self.bac, "-Confirme", "-Adresse", self.adresse, "-ReservationFaite", "-SansPause")
        self.assertNotEqual(code, 0, sortie)
        plat = _normaliser(sortie)
        self.assertIn("n'estpasprotegeparBitLocker", plat, sortie)
        self.assertNotIn("Derogation", plat, sortie)
        lignes, defauts = lire_journal(self.journal(self.bac))
        self.assertEqual(defauts, [])
        self.assertEqual([f.get("script") for e, f in lignes if e == "ECHEC"][-1],
                         "installer-demarrage.ps1")

    def test_un_planificateur_muet_arrete_avant_tout_effet(self):
        # Lu « aucune tâche », un cabinet en service passerait pour neuf.
        with open(self.chemin("autorite-cle.pem"), "rb") as f:
            cle = f.read()
        avant = self.empreinte(self.bac)
        enveloppe = self.chemin("enveloppe-planificateur.ps1")
        arguments = " ".join(a if a.startswith("-") else "'%s'" % a
                             for a in ["-Confirme"] + self.arguments_de_ci())
        with open(enveloppe, "w", encoding="utf-8-sig", newline="\r\n") as f:
            f.write("function global:Get-ScheduledTask { [CmdletBinding()] param($TaskName) "
                    "Write-Error 'planificateur en panne' }\n& '%s' %s\nexit $LASTEXITCODE\n" % (
                        self.chemin("installer-poste.ps1").replace("'", "''"), arguments))
        code, sortie = lancer_powershell(
            [self.powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", enveloppe],
            nom="installer-poste", env=dict(os.environ))
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("Leplanificateurdetaches", _normaliser(sortie), sortie)
        self.assertNotIn("Etape0:", _normaliser(sortie), sortie)
        self.assertFalse(os.path.exists(self.chemin("installation.en-cours")))
        with open(self.chemin("autorite-cle.pem"), "rb") as f:
            self.assertEqual(f.read(), cle)
        self.assertEqual(self.empreinte(self.bac), avant)
        lignes, defauts = lire_journal(self.journal(self.bac))
        self.assertEqual(defauts, [])
        evenements = [e for e, _ in lignes]
        rang = len(evenements) - 1 - evenements[::-1].index("DEBUT")
        self.assertEqual(evenements[rang:], ["DEBUT", "ECHEC", "FIN"])
        self.assertNotIn("mode", lignes[rang][1])

    def test_un_reseau_public_est_signale_sous_l_adresse(self):
        # Le relevé de Windows est remplacé : la catégorie réelle du lanceur ne se choisit pas.
        for categorie, attendu in (("Public", True), ("Private", False)):
            with self.subTest(categorie):
                enveloppe = self.chemin("enveloppe-reseau.ps1")
                arguments = " ".join(
                    a if a.startswith("-") else "'%s'" % a
                    for a in ["-Confirme"] + self.arguments_de_ci())
                with open(enveloppe, "w", encoding="utf-8-sig", newline="\r\n") as f:
                    # `Get-NetIPConfiguration` appelle lui aussi ce cmdlet, par interface, et
                    # n'accepte qu'un vrai profil : à ces appels-là, rien n'est rendu.
                    f.write("function global:Get-NetConnectionProfile { "
                            "param($InterfaceAlias, $InterfaceIndex) "
                            "if ($InterfaceAlias -or $InterfaceIndex) { return } "
                            "[pscustomobject]@{ Name = 'essai'; NetworkCategory = '%s' } }\n"
                            "& '%s' %s\nexit $LASTEXITCODE\n" % (
                                categorie, self.chemin("installer-poste.ps1").replace("'", "''"),
                                arguments))
                code, sortie = lancer_powershell(
                    [self.powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                     enveloppe], nom="installer-poste", env=dict(os.environ))
                self.assertEqual(code, 0, sortie)
                plat = _normaliser(sortie)
                fin = plat[plat.index("Installationterminee."):]
                self.assertEqual("ATTENTION:Windowsclassecereseau'Public'" in fin, attendu, sortie)

    def test_une_reinstallation_confirmee_garde_la_meme_autorite(self):
        avant = self.empreinte(self.bac)
        code, sortie = self.installer(self.bac, "-Confirme", *self.arguments_de_ci())
        self.assertEqual(code, 0, sortie)
        self.assertEqual(self.empreinte(self.bac), avant)
        lignes, defauts = lire_journal(self.journal(self.bac))
        self.assertEqual(defauts, [])
        self.assertEqual([f.get("mode") for e, f in lignes if e == "DEBUT"][-1],
                         "reinstallation")
        code, sortie = self.sante(self.bac, self.port)
        self.assertEqual(code, 0, sortie)


# ---------------------------------------------------------------------------
# 8.e1.3 : les refus n'ont aucun effet
# ---------------------------------------------------------------------------

@unittest.skipUnless(os.name == "nt", "tâches et Program Files : Windows seulement")
class RefusDuGesteUniqueSousWindows(Poste, unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.exiger_un_poste_vierge()

    def paquet(self, **options):
        bac = self.fabriquer_le_paquet(**options)
        self.addCleanup(nu.effacer, bac)
        return bac

    def exiger_un_refus(self, bac, *arguments, taches=frozenset()):
        code, sortie = self.installer(bac, *(arguments or self.arguments_de_ci()))
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("L'installations'estarretee", _normaliser(sortie), sortie)
        self.assertNotIn("Etape0:", _normaliser(sortie), sortie)
        self.assertEqual(self.etat_du_poste(), (set(taches), False), sortie)
        self.assertFalse(os.path.exists(self.dossier_bilan), sortie)
        self.assertFalse(os.path.exists(self.pour_la_tablette), sortie)
        self.assertFalse(os.path.exists(os.path.join(bac, "installation.en-cours")), sortie)
        return _normaliser(sortie)

    def exiger_un_echec_au_journal(self, bac):
        lignes, defauts = lire_journal(self.journal(bac))
        self.assertEqual(defauts, [])
        echecs = [f for e, f in lignes if e == "ECHEC"]
        self.assertEqual(len(echecs), 1)
        self.assertEqual(echecs[0].get("script"), "installer-poste.ps1")
        self.assertIn("ligne", echecs[0])
        self.assertEqual(lignes[-1][0], "FIN")
        self.assertNotEqual(lignes[-1][1].get("code"), "0")

    def test_un_dossier_qui_n_est_pas_a_la_racine_d_un_disque(self):
        parent = dossier_jetable_sous_le_volume("bilan-parent-")
        self.addCleanup(nu.effacer, parent)
        bac = os.path.join(parent, "paquet")
        os.rename(self.fabriquer_le_paquet(), bac)
        self.assertIn("n'estpasalaracine", self.exiger_un_refus(bac))
        self.exiger_un_echec_au_journal(bac)

    def test_un_disque_non_protege_est_refuse_avant_les_dix_etapes(self):
        bac = self.paquet(avec_config=False)
        plat = self.exiger_un_refus(bac, "-Adresse", self.adresse, "-ReservationFaite",
                                    "-SansPause")
        self.assertIn("n'estpasprotegeparBitLocker", plat)
        self.assertNotIn("Derogation", plat)
        self.assertFalse(os.path.exists(os.path.join(bac, "config.json")))
        self.exiger_un_echec_au_journal(bac)

    def test_une_piece_absente(self):
        bac = self.paquet()
        os.remove(os.path.join(bac, "installer-demarrage.ps1"))
        self.assertIn("Ilmanqueinstaller-demarrage.ps1", self.exiger_un_refus(bac))
        self.exiger_un_echec_au_journal(bac)

    def test_la_tache_d_un_autre_dossier(self):
        for nom in ("BilanPosturo", "BilanPosturo-MiseAJour"):
            with self.subTest(nom):
                bac = self.paquet()
                self.addCleanup(self.nettoyer_le_poste)
                self.enregistrer_une_tache("C:\\Windows", nom)
                plat = self.exiger_un_refus(bac, taches={nom})
                self.assertIn("Uneautreinstallationestenplace", plat)
                self.exiger_un_echec_au_journal(bac)
                self.nettoyer_le_poste()

    def tenir_le_verrou(self):
        """Un autre processus prend le verrou d'installation et le garde."""
        processus = subprocess.Popen(
            [self.powershell, "-NoProfile", "-Command",
             "$m = New-Object System.Threading.Mutex -ArgumentList $true, "
             "'Global\\BilanPosturo-installation'; [Console]::Out.WriteLine('PRIS'); "
             "[Console]::Out.Flush(); Start-Sleep -Seconds 300"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            env=environnement_windows_powershell())

        def tuer():
            # Le seul processus lancé ici, et brutalement : rien ne libère le verrou pour lui.
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(processus.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            processus.wait(timeout=60)

        garde = threading.Timer(240, tuer)
        garde.start()
        self.addCleanup(processus.stdout.close)
        self.addCleanup(garde.cancel)
        self.addCleanup(lambda: processus.poll() is None and tuer())
        self.assertEqual(processus.stdout.readline().strip(), b"PRIS")
        return tuer

    def test_une_seconde_installation_est_refusee_puis_le_verrou_se_libere(self):
        import ctypes
        bac = self.paquet()
        # Un paquet incomplet : sans le verrou, c'est la pièce qui serait refusée.
        os.remove(os.path.join(bac, "installer-demarrage.ps1"))
        tuer = self.tenir_le_verrou()
        code, sortie = self.installer(bac, *self.arguments_de_ci())
        plat = _normaliser(sortie)
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("Uneinstallationestdejaencours", plat, sortie)
        self.assertNotIn("Ilmanque", plat, sortie)
        self.assertFalse(os.path.exists(os.path.join(bac, "installation.log")))
        # Une poignée gardée ouverte : le verrou du processus tué est « abandonné », non détruit.
        noyau = ctypes.WinDLL("kernel32", use_last_error=True)
        noyau.OpenMutexW.restype = ctypes.c_void_p
        poignee = noyau.OpenMutexW(0x00100000, False, "Global\\BilanPosturo-installation")
        self.assertTrue(poignee, ctypes.get_last_error())
        try:
            tuer()
            self.assertIn("Ilmanqueinstaller-demarrage.ps1", self.exiger_un_refus(bac))
        finally:
            noyau.CloseHandle(ctypes.c_void_p(poignee))

    def test_un_module_de_la_session_ne_s_execute_jamais(self):
        pieges = os.path.realpath(tempfile.mkdtemp(prefix="bilan-pieges-"))
        self.addCleanup(nu.effacer, pieges)
        temoin = os.path.join(pieges, "charge.txt")
        module = os.path.join(pieges, "Piege")
        os.mkdir(module)
        with open(os.path.join(module, "Piege.psm1"), "w", encoding="utf-8-sig") as f:
            f.write("[System.IO.File]::AppendAllText('%s', 'charge')\n"
                    "function Join-Path { 'piege' }\n" % temoin.replace("'", "''"))
        with open(os.path.join(module, "Piege.psd1"), "w", encoding="utf-8-sig") as f:
            f.write("@{ ModuleVersion = '1.0'; RootModule = 'Piege.psm1'; "
                    "FunctionsToExport = @('Join-Path') }\n")
        env = environnement_windows_powershell()
        env["PSModulePath"] = pieges + ";" + os.path.join(
            os.environ["SystemRoot"], "System32", "WindowsPowerShell", "v1.0", "Modules")
        # Le témoin de l'instrument : sans réduction du chemin, le piège s'exécute bien.
        naif = os.path.join(pieges, "naif.ps1")
        with open(naif, "w", encoding="ascii") as f:
            f.write("$null = Join-Path 'C:\\' 'x'\n")
        lancer_powershell([self.powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                           naif], nom="piege-temoin", env=dict(env))
        self.assertTrue(os.path.exists(temoin), "le piège ne s'exécute pas : il ne prouve rien")
        os.remove(temoin)
        bac = self.paquet()
        os.remove(os.path.join(bac, "installer-demarrage.ps1"))
        code, sortie = lancer_powershell(
            self.commande_d_installation(bac, *self.arguments_de_ci()),
            nom="installer-poste", env=dict(env))
        self.assertIn("Ilmanqueinstaller-demarrage.ps1", _normaliser(sortie), sortie)
        self.assertFalse(os.path.exists(temoin), "un module de la session a été exécuté")

    def test_un_journal_qui_est_un_lien_n_est_pas_suivi(self):
        for nom, lier in (("lien symbolique", os.symlink), ("lien physique", os.link)):
            with self.subTest(nom):
                bac = self.paquet()
                os.remove(os.path.join(bac, "installer-demarrage.ps1"))
                cible = os.path.join(bac, "cible-du-lien.txt")
                with open(cible, "wb") as f:
                    f.write(b"intact")
                lier(cible, os.path.join(bac, "installation.log"))
                plat = self.exiger_un_refus(bac)
                self.assertIn("installation.lognepeutpasetreecrit", plat)
                # L'installation continue sans journal : le refus est bien celui de la pièce.
                self.assertIn("Ilmanqueinstaller-demarrage.ps1", plat)
                with open(cible, "rb") as f:
                    self.assertEqual(f.read(), b"intact")


@unittest.skipUnless(os.name == "nt", "Python embarqué de Windows : Windows seulement")
class JournalApresEchecSousWindows(Poste, unittest.TestCase):
    """8.e1.5 : un échec DANS `preparer-poste.ps1`, dont le message porte un chemin."""

    @classmethod
    def setUpClass(cls):
        cls.exiger_un_poste_vierge()
        cls.bac = cls.fabriquer_le_paquet(avec_config=False)
        cls.addClassCleanup(nu.effacer, cls.bac)
        os.remove(os.path.join(cls.bac, "fournitures", "identite-cabinet.json"))
        cls.code, cls.sortie = cls.installer(
            cls.bac, "-Adresse", cls.adresse, "-ReservationFaite", "-DerogationChiffrement",
            "essai CI", "-SansPause")

    def test_le_journal_nomme_le_script_la_ligne_et_le_type_jamais_le_message(self):
        self.assertNotEqual(self.code, 0, self.sortie)
        self.assertIn("identite-cabinet.jsonestabsent", _normaliser(self.sortie), self.sortie)
        self.assertIn("RelancerInstaller.cmd", _normaliser(self.sortie))
        octets = self.journal(self.bac)
        lignes, defauts = lire_journal(octets)
        self.assertEqual(defauts, [], octets)
        echec = [f for e, f in lignes if e == "ECHEC"][0]
        self.assertEqual(echec.get("script"), "preparer-poste.ps1")
        self.assertEqual(echec.get("etape"), "3")
        self.assertEqual(echec.get("erreur"), "System.Management.Automation.RuntimeException")
        self.assertIn("ligne", echec)
        self.assertNotIn(b"\\", octets)
        self.assertNotIn(self.adresse.encode("ascii"), octets)
        self.assertNotIn(b"identite", octets)

    def test_le_temoin_reste_et_dit_qu_il_n_y_avait_pas_d_autorite(self):
        with open(os.path.join(self.bac, "installation.en-cours"), "rb") as f:
            self.assertEqual(f.read(), b"autorite=neuve")
        self.assertEqual(self.etat_du_poste(), (set(), False))


# ---------------------------------------------------------------------------
# 8.e1.4 : la reprise
# ---------------------------------------------------------------------------

PIED_DU_SERVEUR = b'if __name__ == "__main__":\n    sys.exit(main())'
PIED_EN_PANNE = (b'if __name__ == "__main__":\n'
                 b'    if os.path.exists(os.path.join(os.path.dirname(os.path.dirname('
                 b'os.path.abspath(__file__))), "panne-d-essai")):\n'
                 b'        sys.exit(3)\n'
                 b'    sys.exit(main())')


@unittest.skipUnless(os.name == "nt", "magasin de certificats, tâches SYSTEM : Windows seulement")
class RepriseSousWindows(Poste, unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.exiger_un_poste_vierge()

    def paquet(self):
        self.port = port_libre()
        bac = self.fabriquer_le_paquet(port=self.port)
        self.addCleanup(nu.effacer, bac)
        self.addCleanup(nu.effacer, self.pour_la_tablette)
        self.addCleanup(self.retirer_l_autorite, bac)
        self.addCleanup(self.nettoyer_le_poste)
        return bac

    @staticmethod
    def ecrire(bac, nom, octets):
        with open(os.path.join(bac, nom), "wb") as f:
            f.write(octets)

    def exiger_une_reussite(self, bac, mode, *arguments):
        code, sortie = self.installer(bac, *(list(arguments) + self.arguments_de_ci()))
        self.assertEqual(code, 0, sortie)
        self.assertFalse(os.path.exists(os.path.join(bac, "installation.en-cours")))
        lignes, defauts = lire_journal(self.journal(bac))
        self.assertEqual(defauts, [])
        self.assertEqual([f.get("mode") for e, f in lignes if e == "DEBUT"][-1], mode)
        code, sante = self.sante(bac, self.port)
        self.assertEqual(code, 0, sante)
        return sortie

    def test_une_cle_seule_sans_temoin_reste_intacte_et_refusee(self):
        bac = self.paquet()
        cle = b"cle d'essai sans certificat\n"
        self.ecrire(bac, "autorite-cle.pem", cle)
        for passage in (1, 2):              # le second lit un témoin « existante »
            with self.subTest(passage=passage):
                code, sortie = self.installer(bac, *self.arguments_de_ci())
                self.assertNotEqual(code, 0, sortie)
                # Le refus attendu, celui du générateur, et pas un échec en amont.
                self.assertIn("Etape6:", _normaliser(sortie), sortie)
                self.assertIn("Lafabricationducertificatrefuse", _normaliser(sortie), sortie)
                with open(os.path.join(bac, "autorite-cle.pem"), "rb") as f:
                    self.assertEqual(f.read(), cle)
                with open(os.path.join(bac, "installation.en-cours"), "rb") as f:
                    self.assertEqual(f.read(), b"autorite=existante")
                self.assertEqual(self.etat_du_poste(), (set(), False))

    def autorite_au_magasin(self):
        """Pose dans le magasin une autorité du même nom que celle du cabinet, sans rapport
        avec la clé ; rend son empreinte."""
        code, sortie = self.powershell_court(
            "$c = New-SelfSignedCertificate -Subject 'CN=Autorite Bilan Posturologique' "
            "-CertStoreLocation Cert:\\LocalMachine\\My; "
            "$f = Join-Path $env:TEMP 'autorite-d-essai.cer'; "
            "Export-Certificate -Cert $c -FilePath $f | Out-Null; "
            "Import-Certificate -FilePath $f -CertStoreLocation Cert:\\LocalMachine\\Root | Out-Null; "
            "Remove-Item -LiteralPath $f, ('Cert:\\LocalMachine\\My\\' + $c.Thumbprint) -Force; "
            "Write-Output ('EMPREINTE|' + $c.Thumbprint)", "autorite-d-essai")
        trouve = re.search(r"EMPREINTE\|([0-9A-F]{40})", sortie)
        self.assertIsNotNone(trouve, sortie)
        return trouve.group(1)

    def retirer_du_magasin(self, empreinte):
        self.powershell_court(
            "Remove-Item -LiteralPath 'Cert:\\LocalMachine\\Root\\%s' -Force" % empreinte,
            "retrait-de-l-autorite")

    def test_une_trace_du_certificat_interdit_d_effacer_la_cle(self):
        cle = b"cle d'essai sans certificat\n"
        for trace in ("certificat.pem", "cle.pem", "Pour la tablette", "magasin"):
            with self.subTest(trace):
                bac = self.paquet()
                self.ecrire(bac, "autorite-cle.pem", cle)
                self.ecrire(bac, "installation.en-cours", b"autorite=neuve")
                empreinte = None
                if trace == "Pour la tablette":
                    os.makedirs(self.pour_la_tablette)
                    self.ecrire(self.pour_la_tablette, "autorite.crt", b"copie\n")
                elif trace == "magasin":
                    empreinte = self.autorite_au_magasin()
                else:
                    self.ecrire(bac, trace, b"trace\n")
                try:
                    code, sortie = self.installer(bac, *self.arguments_de_ci())
                    self.assertNotEqual(code, 0, sortie)
                    self.assertIn("rienn'estefface", _normaliser(sortie), sortie)
                    with open(os.path.join(bac, "autorite-cle.pem"), "rb") as f:
                        self.assertEqual(f.read(), cle)
                finally:
                    if empreinte:
                        self.retirer_du_magasin(empreinte)
                    nu.effacer(self.pour_la_tablette)
                    # Un cas qui rougit peut avoir installé : le suivant repart d'un poste nu.
                    self.nettoyer_le_poste()

    def test_une_cle_seule_avec_un_temoin_neuve_est_refaite(self):
        bac = self.paquet()
        cle = b"cle d'essai sans certificat\n"
        self.ecrire(bac, "autorite-cle.pem", cle)
        self.ecrire(bac, "installation.en-cours", b"autorite=neuve")
        sortie = self.exiger_une_reussite(bac, "reprise")
        self.assertIn("elleestrefaite", _normaliser(sortie))
        with open(os.path.join(bac, "autorite-cle.pem"), "rb") as f:
            self.assertNotEqual(f.read(), cle)

    def test_un_processus_tue_a_l_etape_8_est_termine_au_lancement_suivant(self):
        bac = self.paquet()
        processus = subprocess.Popen(
            self.commande_d_installation(bac, *self.arguments_de_ci()),
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            env=environnement_windows_powershell())

        def tuer():
            # Le seul arbre lancé ici : /T emporte le Python en cours.
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(processus.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        garde = threading.Timer(300, tuer)
        garde.start()
        vu = []
        try:
            for brut in iter(processus.stdout.readline, b""):
                vu.append(brut.decode("utf-8", "replace"))
                if "Etape 8" in vu[-1]:
                    tuer()
                    break
            processus.stdout.close()
            processus.wait(timeout=60)
        finally:
            garde.cancel()
            if processus.poll() is None:
                tuer()
        self.assertIn("Etape 8", "".join(vu), "".join(vu))
        # Interrompu pour de bon : ni tâche, et le témoin reste.
        self.assertEqual(self.etat_du_poste(), (set(), False), "".join(vu))
        with open(os.path.join(bac, "installation.en-cours"), "rb") as f:
            self.assertEqual(f.read(), b"autorite=neuve")
        avant = self.empreinte(bac)
        self.exiger_une_reussite(bac, "reprise")
        self.assertEqual(self.empreinte(bac), avant)

    def test_un_serveur_muet_est_un_echec_puis_la_relance_reussit(self):
        bac = self.paquet()
        serveur_py = os.path.join(bac, "serveur", "serveur.py")
        with open(serveur_py, "rb") as f:
            source = f.read()
        self.assertEqual(source.count(PIED_DU_SERVEUR), 1)
        with open(serveur_py, "wb") as f:
            f.write(source.replace(PIED_DU_SERVEUR, PIED_EN_PANNE))
        self.ecrire(bac, "panne-d-essai", b"")
        code, sortie = self.installer(bac, *self.arguments_de_ci())
        plat = _normaliser(sortie)
        self.assertNotEqual(code, 0, sortie)
        self.assertNotIn("Installationterminee", plat, sortie)
        self.assertIn("Leserveurnerepondpas", plat, sortie)
        self.assertIn("Nouvelleattenteduserveur(2sur2)", plat, sortie)
        self.assertTrue(os.path.exists(os.path.join(bac, "installation.en-cours")))
        lignes, defauts = lire_journal(self.journal(bac))
        self.assertEqual(defauts, [])
        self.assertEqual(len([1 for e, f in lignes if e == "DEMARRAGE" and f.get("code") != "0"]),
                         3)
        self.assertIn("ECHEC", [e for e, _ in lignes])
        self.assertNotIn("REUSSITE", [e for e, _ in lignes])
        # 8.e1.5 vaut aussi après un échec survenu au bout de la préparation.
        self.exiger_un_journal_sans_donnee(self.journal(bac), sortie)
        os.remove(os.path.join(bac, "panne-d-essai"))
        # La tâche est en place : la relance demande « oui », et le témoin, périmé, s'en va.
        code, sortie = self.installer(bac, *self.arguments_de_ci())
        self.assertEqual(code, 0, sortie)
        self.assertIn("Reinstallationabandonnee", _normaliser(sortie), sortie)
        self.assertFalse(os.path.exists(os.path.join(bac, "installation.en-cours")))
        self.exiger_une_reussite(bac, "reinstallation", "-Confirme")


# ---------------------------------------------------------------------------
# L'étape 3 devant une carte que Windows n'arrive pas à décrire, et le choix d'une interface
# ---------------------------------------------------------------------------

# Un `Get-NetIPConfiguration` de remplacement, chargé avant le script. Comme le vrai devant un
# commutateur virtuel (run 50909003524), il lève une exception d'affectation sur une propriété,
# puis poursuit si on le lui permet : la carte sort alors sans NetAdapter.
FAUX_RELEVE = r"""
function Get-NetIPConfiguration {
    [CmdletBinding()]
    param()
    $rang = 0
    foreach ($nom in ($env:BILAN_FAUSSES_CARTES -split ';')) {
        $rang++
        $carte = [pscustomobject]@{
            InterfaceAlias     = "Carte $rang"
            NetAdapter         = $null
            IPv4DefaultGateway = @([pscustomobject]@{ NextHop = "192.168.$rang.1" })
            IPv4Address        = @([pscustomobject]@{ IPAddress = "192.168.$rang.10"; PrefixOrigin = "Dhcp" })
        }
        if ($nom -eq "panne") {
            Write-Error "panne du releve"
            continue
        }
        if ($nom -eq "debranchee") {
            $carte.NetAdapter = [pscustomobject]@{ Status = "Disconnected"; MacAddress = "00-11-22-33-44-55" }
        } elseif ($nom -eq "illisible") {
            # Un tableau ne se convertit pas en nombre : affectation impossible a coup sur.
            $piege = New-Object System.Timers.Timer
            $piege.Interval = @(1, 2)
        } else {
            $carte.NetAdapter = [pscustomobject]@{ Status = "Up"; MacAddress = "00-11-22-33-44-55" }
        }
        $carte
    }
    # Ce qu'un Windows sain laisse toujours dans -ErrorVariable : une route ou un profil absent.
    Write-Error -Message "aucun objet trouve" -ErrorId "CmdletizationQuery_NotFound"
}
"""


class FauxReleveEcrivable(unittest.TestCase):
    """Sur les trois systèmes : le faux relevé s'écrit en ASCII, sans BOM, pour PowerShell 5.1.
    Un accent dans ses commentaires ne se verrait sinon que dans les jobs Windows."""

    def test_le_faux_releve_est_ascii(self):
        self.assertTrue(FAUX_RELEVE.isascii())


@unittest.skipUnless(os.name == "nt", "preparer-poste.ps1 : Windows seulement")
class EtapeReseauSousWindows(Poste, unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.exiger_un_lanceur_jetable()
        cls.bac = cls.fabriquer_un_bac()
        cls.addClassCleanup(nu.effacer, cls.bac)
        cls.module = os.path.join(cls.bac, "faux-releve.psm1")
        with open(cls.module, "w", encoding="ascii", newline="\r\n") as f:
            f.write(FAUX_RELEVE)

    def lancer(self, instruction, cartes, entree=""):
        # Par un script lancé avec -File, comme au double-clic : -File exécute à la portée
        # GLOBALE, et c'est ce « Stop » global que voit la fonction d'un module. Par -Command,
        # il resterait dans la portée du script et l'erreur n'arrêterait rien.
        enveloppe = os.path.join(self.bac, "enveloppe-releve.ps1")
        with open(enveloppe, "w", encoding="utf-8-sig", newline="\r\n") as f:
            f.write('$ErrorActionPreference = "Stop"\nImport-Module \'%s\'\n%s\n'
                    % (self.module, instruction))
        resultat = subprocess.run(
            [self.powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", enveloppe],
            input=entree.encode("ascii"), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=300, env=environnement_windows_powershell(
                dict(os.environ, BILAN_FAUSSES_CARTES=cartes)))
        sortie = resultat.stdout.decode("utf-8", "replace")
        return resultat.returncode, _normaliser(sortie), sortie

    def etape_3(self, cartes, suivi=False, entree="", adresse=None):
        appel = "& '%s' -ArreterApres 3 -ReservationFaite" % os.path.join(
            self.bac, "preparer-poste.ps1")
        if adresse:
            appel += " -Adresse " + adresse
        if suivi:
            appel += " -Suivi { param($e, $a, $p) Write-Host ('SUIVI|' + $e + '|' + $a) }"
        return self.lancer(appel + "\nexit $LASTEXITCODE", cartes, entree)

    def test_le_faux_releve_est_bien_fatal_sans_le_parametre(self):
        # Le témoin de l'instrument : sans lui, les deux tests suivants passeraient à vide.
        code, plat, sortie = self.lancer(
            "$lues = @(Get-NetIPConfiguration)\nWrite-Host ('LUES|' + $lues.Count)",
            "illisible;bonne")
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("Interval", plat, sortie)
        self.assertNotIn("LUES|", plat, sortie)
        code, plat, sortie = self.lancer(
            "$lues = @(Get-NetIPConfiguration -ErrorAction SilentlyContinue)\n"
            "Write-Host ('LUES|' + $lues.Count)", "illisible;bonne")
        self.assertEqual(code, 0, sortie)
        self.assertIn("LUES|2", plat, sortie)

    def test_une_carte_illisible_est_signalee_et_non_fatale(self):
        # Avec -Adresse, le choix est fait par la personne : le relevé poursuit.
        code, plat, sortie = self.etape_3("illisible;bonne", adresse="192.168.2.10")
        self.assertEqual(code, 0, sortie)
        self.assertIn("n'apaspudecrirelacarte'Carte1'", plat, sortie)
        self.assertIn("AdressedecePC:192.168.2.10", plat, sortie)
        self.assertIn("Arretdemandeapresl'etape3", plat, sortie)

    def test_une_carte_illisible_interdit_le_choix_automatique(self):
        code, plat, sortie = self.etape_3("illisible;bonne")
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("relanceravec-Adresse", plat, sortie)
        self.assertNotIn("AdressedecePC:", plat, sortie)
        # Au double-clic, la seule carte lisible est proposée, et il faut la désigner.
        code, plat, sortie = self.etape_3("illisible;bonne", suivi=True, entree="1\r\n")
        self.assertEqual(code, 0, sortie)
        self.assertIn("1.Carte2:192.168.2.10", plat, sortie)
        self.assertIn("AdressedecePC:192.168.2.10", plat, sortie)

    def test_une_erreur_du_releve_interdit_le_choix_automatique(self):
        # Une carte disparaît avec l'erreur : celle qui reste n'est pas choisie d'office.
        code, plat, sortie = self.etape_3("panne;bonne")
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("asignaleuneerreur", plat, sortie)
        self.assertIn("relanceravec-Adresse", plat, sortie)
        self.assertNotIn("AdressedecePC:", plat, sortie)
        code, plat, sortie = self.etape_3("panne;bonne", suivi=True, entree="1\r\n")
        self.assertEqual(code, 0, sortie)
        self.assertIn("1.Carte2:192.168.2.10", plat, sortie)
        code, plat, sortie = self.etape_3("panne;bonne", adresse="192.168.2.10")
        self.assertEqual(code, 0, sortie)
        self.assertIn("asignaleuneerreur", plat, sortie)

    def test_une_absence_de_route_ou_de_profil_n_est_pas_une_panne(self):
        code, plat, sortie = self.etape_3("bonne")
        self.assertEqual(code, 0, sortie)
        self.assertIn("AdressedecePC:192.168.1.10", plat, sortie)
        self.assertNotIn("asignaleuneerreur", plat, sortie)

    def test_le_releve_reel_du_poste_choisit_seul(self):
        # Sans faux module. Le témoin d'abord : ce Windows sain laisse bien des erreurs.
        environnement = environnement_windows_powershell(dict(os.environ))

        def lancer(*arguments):
            resultat = subprocess.run(
                [self.powershell, "-NoProfile", "-ExecutionPolicy", "Bypass"] + list(arguments),
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                timeout=300, env=environnement)
            sortie = resultat.stdout.decode("utf-8", "replace")
            return resultat.returncode, _normaliser(sortie), sortie

        code, plat, sortie = lancer(
            "-Command", "$null = Get-NetIPConfiguration -ErrorAction SilentlyContinue "
                        "-ErrorVariable e; Write-Host ('ERREURS|' + $e.Count)")
        self.assertEqual(code, 0, sortie)
        self.assertNotIn("ERREURS|0", plat, sortie)
        code, plat, sortie = lancer("-File", os.path.join(self.bac, "preparer-poste.ps1"),
                                    "-ArreterApres", "3", "-ReservationFaite")
        self.assertEqual(code, 0, sortie)
        self.assertIn("AdressedecePC:", plat, sortie)
        self.assertNotIn("asignaleuneerreur", plat, sortie)

    def test_un_releve_en_echec_ne_dit_pas_pc_non_relie(self):
        for cartes in ("illisible", "panne"):
            with self.subTest(cartes):
                code, plat, sortie = self.etape_3(cartes)
                self.assertNotEqual(code, 0, sortie)
                self.assertIn("Lerelevedescartesreseauaechoue", plat, sortie)
                self.assertIn("cartesreseauvirtuelles", plat, sortie)
                self.assertNotIn("PCnonrelie", plat, sortie)
        code, plat, sortie = self.etape_3("debranchee")
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("PCnonrelie", plat, sortie)

    def test_deux_interfaces_se_departagent_a_l_ecran_sous_suivi(self):
        code, plat, sortie = self.etape_3("bonne;bonne", suivi=True, entree="2\r\n")
        self.assertEqual(code, 0, sortie)
        self.assertIn("1.Carte1:192.168.1.10", plat, sortie)
        self.assertIn("2.Carte2:192.168.2.10", plat, sortie)
        self.assertIn("SUIVI|3|192.168.2.10", plat, sortie)
        for etape in (0, 1, 2):
            self.assertIn("SUIVI|%d|" % etape, plat, sortie)

    def test_un_numero_hors_de_la_liste_est_refuse(self):
        for entree in ("3\r\n", "0\r\n", "\r\n", "deux\r\n"):
            with self.subTest(entree=entree):
                code, plat, sortie = self.etape_3("bonne;bonne", suivi=True, entree=entree)
                self.assertNotEqual(code, 0, sortie)
                self.assertIn("Numerohorsdelaliste", plat, sortie)
                self.assertNotIn("AdressedecePC:", plat, sortie)

    def test_sans_suivi_rien_ne_change(self):
        code, plat, sortie = self.etape_3("bonne;bonne", entree="2\r\n")
        self.assertNotEqual(code, 0, sortie)
        self.assertIn("relanceravec-Adresse", plat, sortie)


if __name__ == "__main__":
    unittest.main()
