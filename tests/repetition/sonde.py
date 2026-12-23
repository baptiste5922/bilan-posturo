"""Ce qu'est l'exécuteur avant qu'on y touche (C1-T4b) : à comparer au PC du cabinet."""

import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import consoles  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def ps(commande):
    r = subprocess.run([consoles.POWERSHELL, "-NoProfile", "-Command", commande],
                       capture_output=True, text=True, errors="replace",
                       creationflags=consoles.SANS_FENETRE)
    print("### " + commande)
    print(r.stdout.rstrip())
    if r.stderr.strip():
        print("[stderr] " + r.stderr.strip()[:600])


for commande in (
    "Get-CimInstance Win32_OperatingSystem | Format-List Caption, Version, OSArchitecture",
    "icacls C:\\",
    "(Get-ItemProperty HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Policies\\System).EnableLUA",
    "Get-ExecutionPolicy -List | Format-Table -AutoSize",
    "Get-ItemProperty HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*,HKLM:\\SOFTWARE\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\* | Where-Object DisplayName -match '^Python' | Select-Object DisplayName, @{n='Bundle';e={[bool]$_.BundleCachePath}} | Sort-Object DisplayName | Format-Table -AutoSize",
    "Get-Module -ListAvailable PSReadLine | Format-Table Version, ModuleBase -AutoSize",
    "Get-Command Get-BitLockerVolume -ErrorAction SilentlyContinue | Format-Table Name, Source",
    "try { Get-BitLockerVolume -MountPoint C: -ErrorAction Stop | Format-List ProtectionStatus, VolumeStatus } catch { 'illisible : ' + $_.Exception.Message }",
    "Get-NetConnectionProfile | Format-Table NetworkCategory",
    "Get-NetFirewallProfile | Format-Table Name, Enabled",
    "Get-Command python, py, pythonw -All -ErrorAction SilentlyContinue | Format-Table Name, Source -AutoSize",
):
    ps(commande)

print("### consoles")
for admin in (False, True):
    nom = "admin" if admin else "ordinaire"
    c = consoles.Console(nom, admin=admin)
    for bloc in (
        "whoami /groups | Select-String 'S-1-16-|S-1-5-32-544'",
        "(Get-Module PSReadLine).Version.ToString(); $PSVersionTable.PSVersion.ToString(); $env:USERNAME; $env:USERPROFILE",
        "Set-Content C:\\sonde-{0}.log 'x'; Test-Path C:\\sonde-{0}.log".format(nom),
        "robocopy C:\\Windows\\Web\\Screen C:\\sonde-copie-{0} /E /R:1 /W:1 /NP /NFL /NDL \"/LOG+:C:\\sonde-journal-{0}.log\"\n$LASTEXITCODE".format(nom),
        # La question de toute la fiche : un throw collé arrête-t-il les lignes suivantes ?
        "$ErrorActionPreference = \"Stop\"\nif ($true) { throw \"arrêt voulu\" }\n\"LIGNE SUIVANTE EXECUTEE\"",
        "& {\n  $ErrorActionPreference = \"Stop\"\n  if ($true) { throw \"arrêt voulu\" }\n  \"LIGNE SUIVANTE EXECUTEE\"\n}",
    ):
        texte, code, ok = c.executer(bloc, delai=90)
        print("--- {} (code {}, ok {})".format(nom, code, ok))
        print(texte)
    print(nom, c.fermer())
