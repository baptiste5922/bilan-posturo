<#
    Prepare un poste nu : un PC Windows sans Python, sans reseau, sans ligne de commande tapee.

    Livraison d1 de C3-T3d (reliquats et Python embarque) : ce script fait pour
    l'instant les etapes 0 a 2. Les etapes suivantes (adresse, certificat, magasin, identite)
    arrivent avec les livraisons d2 et d3 ; il s'arrete juste avant installer-demarrage.ps1,
    que C3-T3e enchainera.

      Etape 0 : prealables. Les pieces du paquet sont la, Windows 10 ou plus recent,
                64 bits, la bibliotheque C de Windows (ucrtbase.dll) est presente. Sinon
                refus, rien n'est touche.
      Etape 1 : pose le Python embarque epingle sous C:\Program Files\BilanPosturo,
                un dossier que seuls les administrateurs modifient. Son archive vient de
                fournitures\ (rapatriee et verifiee chez l'editeur, jamais ici) ; son
                empreinte est recalculee avant l'extraction. Un dossier deja en place est
                reutilise TEL QUEL : la tache planifiee peut l'executer, on ne le reecrit
                jamais. Le fichier de chemins (._pth) n'est jamais modifie : il isole
                l'interpreteur de PYTHONPATH et des modules de la session.
      Etape 2 : fait juger ce Python, et les parents du dossier de l'application, par
                serveur\installation.py controler-poste (lecture seule).

    A lancer UNE FOIS, depuis une console WINDOWS PowerShell (5.1) ouverte en administrateur
    depuis le menu Demarrer, PAS depuis PowerShell 7 (pwsh) :
        .\preparer-poste.ps1

    Pourquoi : un Windows PowerShell 5.1 lance depuis pwsh 7 herite du PSModulePath de ce
    dernier, ne charge plus Microsoft.PowerShell.Utility et perd Get-FileHash ; l'etape 1
    echoue alors, avant toute ecriture (mesure de la CI, run 50057781939).

    Ce script ne telecharge rien, ne touche ni a l'adresse reseau du PC ni a la box, et ne
    demande ni mot de passe ni identifiant.

    -ArreterApres <n> : s'arrete une fois l'etape n terminee. Reserve aux tests et a
    C3-T3e, qui enchaine les etapes.
#>

param([int]$ArreterApres = 0)

#Requires -RunAsAdministrator

$ErrorActionPreference = "Stop"

# La racine est le dossier qui contient ce script : le paquet le depose a cote de
# serveur\ et de fournitures\. Meme regle que installer-demarrage.ps1 : pas de recherche
# ascendante, un script lance du mauvais dossier doit s'arreter.
$racine = $PSScriptRoot
if (-not $racine) {
    throw "Emplacement du script inconnu. Lancer le fichier lui-meme depuis une console administrateur (.\preparer-poste.ps1), ne pas copier son contenu dans la console."
}

# icacls rend 0 quand tout est pose. Un code autre est un refus : on ne poursuit pas avec des
# droits a moitie poses, ceux d'un dossier que SYSTEM va executer.
function Poser-Droits([string]$dossier, [string[]]$arguments) {
    & icacls.exe $dossier @arguments | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw "icacls a echoue (code $LASTEXITCODE) sur un dossier de $dossierBilan. Rien n'a ete installe."
    }
}

function Arreter-Si([int]$etape) {
    if ($ArreterApres -eq $etape) {
        Write-Host "Arret demande apres l'etape $etape."
        exit 0
    }
}

# --- Etape 0 : les prealables ---------------------------------------------

Write-Host "Etape 0 : prealables."
$serveurPy = Join-Path $racine "serveur\serveur.py"
$installationPy = Join-Path $racine "serveur\installation.py"
$fichierEpingles = Join-Path $racine "fournitures\epingles.json"
foreach ($piece in @($serveurPy, $installationPy, $fichierEpingles)) {
    if (-not (Test-Path -LiteralPath $piece)) {
        throw "$piece introuvable. Le paquet est incomplet ou ce script n'est pas dans son dossier : rien n'a ete touche."
    }
}
if ([Environment]::OSVersion.Version.Major -lt 10) {
    throw "Windows 10 ou plus recent est requis. Rien n'a ete touche."
}
if (-not (Test-Path -LiteralPath (Join-Path ([Environment]::SystemDirectory) "ucrtbase.dll"))) {
    throw "ucrtbase.dll est absente de System32 : installer la mise a jour Windows 'Universal C Runtime', puis relancer. Rien n'a ete touche."
}
# Un PowerShell 32 bits sur un Windows 64 bits annonce x86 : l'architecture du systeme, pas du processus.
$architecture = $env:PROCESSOR_ARCHITECTURE
if ($env:PROCESSOR_ARCHITEW6432) { $architecture = $env:PROCESSOR_ARCHITEW6432 }
if ($architecture -ne "AMD64") {
    throw "Ce paquet est prevu pour Windows 64 bits (AMD64) ; ce PC est en $architecture. Rien n'a ete touche."
}
Arreter-Si 0

# --- Etape 1 : le Python embarque -----------------------------------------

Write-Host "Etape 1 : Python embarque."
$epingles = Get-Content -LiteralPath $fichierEpingles -Raw -Encoding UTF8 | ConvertFrom-Json
$python = $epingles.python
if (-not $python -or -not $python.version -or -not $python.fichier -or -not $python.sha256 -or -not $python.pth) {
    throw "fournitures\epingles.json est illisible ou incomplet. Rien n'a ete touche."
}
# Ces valeurs deviennent des noms de dossier et de fichier : leur forme est jugee ici.
if ($python.version -notmatch '^[0-9]+\.[0-9]+\.[0-9]+$' -or
    $python.fichier -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]*$' -or $python.fichier.Contains("..") -or
    $python.pth -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]*$' -or $python.pth.Contains("..") -or
    $python.sha256 -notmatch '^[0-9a-f]{64}$') {
    throw "fournitures\epingles.json n'a pas la forme attendue. Rien n'a ete touche."
}

$programmes = $env:ProgramW6432
if (-not $programmes) { $programmes = $env:ProgramFiles }
$dossierBilan = Join-Path $programmes "BilanPosturo"
$cible = Join-Path $dossierBilan ("python-" + $python.version)
$pythonConsole = Join-Path $cible "python.exe"
$pythonw = Join-Path $cible "pythonw.exe"
$administrateurs = "*S-1-5-32-544"

if (Test-Path -LiteralPath $cible) {
    # Jamais reecrit : la tache SYSTEM peut etre en train de l'executer.
    Write-Host "Python embarque deja en place, reutilise tel quel : $cible"
} else {
    $archive = Join-Path $racine ("fournitures\" + $python.fichier)
    if (-not (Test-Path -LiteralPath $archive)) {
        throw "L'archive du Python embarque est absente de fournitures\ ($($python.fichier)). Rien n'a ete installe."
    }
    $empreinte = (Get-FileHash -Algorithm SHA256 -LiteralPath $archive).Hash.ToLowerInvariant()
    if ($empreinte -ne $python.sha256) {
        throw "L'empreinte de l'archive du Python embarque n'est pas celle qui est epinglee : le paquet est corrompu ou altere. Rien n'a ete installe."
    }

    $partiel = $cible + ".partiel"
    if (Test-Path -LiteralPath $partiel) {
        Remove-Item -LiteralPath $partiel -Recurse -Force
    }
    if (-not (Test-Path -LiteralPath $dossierBilan)) {
        New-Item -ItemType Directory -Path $dossierBilan | Out-Null
        # Ni propriete d'un compte ordinaire, ni droit en trop : ceux du dossier parent, rien d'autre.
        Poser-Droits $dossierBilan @("/setowner", $administrateurs, "/C", "/Q")
        Poser-Droits $dossierBilan @("/reset", "/C", "/Q")
    }
    Expand-Archive -LiteralPath $archive -DestinationPath $partiel
    # Sans son fichier de chemins, l'isolement n'existe pas : un Python de SYSTEM qui lirait
    # PYTHONPATH ou les modules de la session. Refus, et le dossier partiel est retire.
    if (-not (Test-Path -LiteralPath (Join-Path $partiel $python.pth))) {
        Remove-Item -LiteralPath $partiel -Recurse -Force
        throw "L'archive du Python embarque ne contient pas $($python.pth) : sans lui, l'interpreteur ne serait pas isole. Rien n'a ete installe."
    }
    Poser-Droits $partiel @("/setowner", $administrateurs, "/T", "/C", "/Q")
    Poser-Droits $partiel @("/reset", "/T", "/C", "/Q")
    Rename-Item -LiteralPath $partiel -NewName ("python-" + $python.version)
    Write-Host "Python embarque pose : $cible"
}
Arreter-Si 1

# --- Etape 2 : le controle du poste ---------------------------------------

Write-Host "Etape 2 : controle du Python et du dossier de l'application."
& $pythonConsole -B $installationPy controler-poste --python $pythonw
if ($LASTEXITCODE -ne 0) {
    throw "Le controle du poste refuse (motif ci-dessus). Rien d'autre n'a ete ecrit hors de $dossierBilan."
}
Arreter-Si 2

Write-Host ""
Write-Host "Etapes 0 a 2 terminees : le Python embarque est en place et juge."
Write-Host "Python : $pythonw"
Write-Host "Les etapes suivantes (adresse, certificat, identite) arrivent avec C3-T3d2 et C3-T3d3."
