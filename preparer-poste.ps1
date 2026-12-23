<#
    Prepare un poste nu : un PC Windows sans Python, sans reseau, sans ligne de commande tapee.

    Livraisons d1 a d3 de C3-T3d : les etapes 0 a 10. Il s'arrete juste avant
    installer-demarrage.ps1, que C3-T3e enchainera.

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
      Etape 3 : l'adresse du PC. Une seule interface en service avec une passerelle IPv4
                (sinon -Adresse designe laquelle), une adresse de reseau prive. Affiche
                l'adresse, l'adresse MAC et la passerelle, et fait CONFIRMER que la
                reservation DHCP est faite dans la box (D3) : ce script ne touche jamais au
                reseau, il ne ferait que le rendre fragile. Rien n'est ecrit sur le disque.
      Etape 4 : l'identite du cabinet et les identifiants. Si config.json porte deja un mot de
                passe, l'etape est sautee et config.json n'est pas touche. Sinon,
                fournitures\identite-cabinet.json (preparee a l'atelier, jamais saisie ici) est
                importee par serveur.py --config --identite, et le logo qu'elle designe est
                copie sous formulaire\images\cabinet\. L'identifiant et le mot de passe sont
                saisis PAR LE PRATICIEN, au clavier, sans echo : ils n'existent dans aucun
                parametre de ce script, aucune variable d'environnement, aucun fichier du paquet.
      Etape 5 : protege le dossier de l'application (proteger-racine) AVANT qu'une cle n'y
                soit ecrite : la racine d'un paquet extrait sous C:\ herite du droit de
                modification des comptes ordinaires. config.json doit exister.
      Etape 6 : fabrique l'autorite et le certificat du serveur (certificat --adresse), avec
                les roues epinglees de fournitures\roues\, extraites dans un dossier de la
                racine deja protegee, puis effacees.
      Etape 7 : protege de nouveau le dossier : les cles neuves deviennent reservees a
                SYSTEM et aux administrateurs.
      Etape 8 : pose l'autorite dans le magasin des autorites racine du PC (machine entiere,
                sans boite de dialogue), puis verifie sa presence par son empreinte.
      Etape 9 : le dossier "Pour la tablette" du Bureau public recoit autorite.crt, le
                certificat PUBLIC de l'autorite, et la consigne d'installation Android.
                Jamais une cle.
      Etape 10 : recapitulatif, et la commande exacte d'installer-demarrage.ps1 a lancer ensuite.

    A lancer UNE FOIS, depuis une console WINDOWS PowerShell (5.1) ouverte en administrateur
    depuis le menu Demarrer, PAS depuis PowerShell 7 (pwsh) :
        .\preparer-poste.ps1

    Pourquoi : un Windows PowerShell 5.1 lance depuis pwsh 7 herite du PSModulePath de ce
    dernier, ne charge plus Microsoft.PowerShell.Utility et perd Get-FileHash ; l'etape 1
    echoue alors, avant toute ecriture (mesure de la CI, run 50057781939).

    Ce script ne telecharge rien et ne touche ni a l'adresse reseau du PC ni a la box. Il ne
    prend ni mot de passe ni identifiant en parametre : ils sont saisis a l'etape 4, par
    serveur.py, dans cette console.

    -ArreterApres <n> : s'arrete une fois l'etape n terminee. Reserve aux tests et a
    C3-T3e, qui enchaine les etapes. Sans lui (-1), toutes les etapes se jouent : un defaut
    egal a un numero d'etape arreterait le script avant la premiere.
    -Adresse <ip> : l'adresse de l'interface du reseau du cabinet, quand le PC en a plusieurs.
    -ReservationFaite : declare la reservation faite et remplace la question de l'etape 3.
    Reserve aux tests et a C3-T3e ; le mot de passe, lui, n'a aucune entree non interactive.
    -Suivi <bloc> : reserve a installer-poste.ps1 ; appele a la fin des etapes 0 a 9 avec l'etape,
    l'adresse et pythonw.exe. Avec lui, plusieurs interfaces se departagent a l'ecran.

    Relancer ce script est sans danger : un Python deja pose est reutilise, config.json est
    conserve des qu'il porte un mot de passe, un certificat existant est conserve.
#>

param([int]$ArreterApres = -1, [string]$Adresse = "", [switch]$ReservationFaite, [scriptblock]$Suivi)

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
    if ($Suivi) { & $Suivi $etape $adressePc $pythonw }
    if ($ArreterApres -eq $etape) {
        Write-Host "Arret demande apres l'etape $etape."
        exit 0
    }
}

# --- Etape 0 : les prealables ---------------------------------------------

$adressePc = ""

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

# --- Etape 3 : l'adresse du PC --------------------------------------------

Write-Host "Etape 3 : adresse du PC."
# Les interfaces en service qui ont une passerelle IPv4 par defaut : celles par lesquelles le PC
# joint la box. Une carte virtuelle ou un VPN sans passerelle n'entre pas dans le choix.
# Jamais Get-NetIPConfiguration : cette fonction de Windows decrit toutes les cartes d'un coup, et
# une carte virtuelle qu'elle ne sait pas decrire y leve une erreur. Sous le try
# d'installer-poste.ps1, cette erreur est attrapee malgre -ErrorAction SilentlyContinue et emporte
# toutes les cartes, la bonne comprise. Les cartes se lisent donc une a une, chaque lecture sous
# son propre try : meme effet que l'appelant attrape les erreurs ou non. Une erreur n'arrete
# rien, mais la carte perdue peut etre celle du cabinet : elle est signalee, et rien n'est alors
# choisi a la place de la personne.
$erreursDuReleve = @()
$routes = @()
try {
    $routes = @(Get-NetRoute -AddressFamily IPv4 -DestinationPrefix "0.0.0.0/0" -ErrorAction SilentlyContinue -ErrorVariable +erreursDuReleve)
} catch { $erreursDuReleve += $_ }
$releve = @(foreach ($index in @($routes | ForEach-Object { $_.InterfaceIndex } | Sort-Object -Unique)) {
    # La premiere est celle qu'on affiche : la route de plus faible metrique.
    $passerelles = @($routes | Where-Object { $_.InterfaceIndex -eq $index } | Sort-Object -Property RouteMetric)
    $adaptateurs = @()
    $adresses = @()
    try {
        $adaptateurs = @(Get-NetAdapter -InterfaceIndex $index -ErrorAction SilentlyContinue -ErrorVariable +erreursDuReleve)
    } catch { $erreursDuReleve += $_ }
    try {
        $adresses = @(Get-NetIPAddress -InterfaceIndex $index -AddressFamily IPv4 -ErrorAction SilentlyContinue -ErrorVariable +erreursDuReleve)
    } catch { $erreursDuReleve += $_ }
    # Deux adaptateurs pour un meme numero : rien ne dit lequel est le bon, la carte est illisible.
    $adaptateur = $null
    if ($adaptateurs.Count -eq 1) { $adaptateur = $adaptateurs[0] }
    [pscustomobject]@{
        InterfaceAlias     = $passerelles[0].InterfaceAlias
        NetAdapter         = $adaptateur
        IPv4Address        = $adresses
        IPv4DefaultGateway = $passerelles
    }
})
# Un Windows sain en laisse parfois : une route, une carte ou une adresse qui n'existe pas.
$pannesDuReleve = @($erreursDuReleve | Where-Object {
    "$($_.FullyQualifiedErrorId)" -notlike "CmdletizationQuery_NotFound*" })
$illisibles = @($releve | Where-Object { -not $_.NetAdapter })
foreach ($carte in $illisibles) {
    Write-Warning ("Windows n'a pas pu decrire la carte '" + $carte.InterfaceAlias + "' : elle est ecartee. Verifier que l'adresse retenue est bien celle du reseau du cabinet.")
}
if ($pannesDuReleve.Count -gt 0) {
    Write-Warning ("Le releve des cartes reseau a signale une erreur, une carte peut manquer : " + $pannesDuReleve[0])
}
$interfaces = @($releve | Where-Object {
    $_.NetAdapter.Status -eq "Up" -and $_.IPv4DefaultGateway -and $_.IPv4Address })
if ($interfaces.Count -eq 0 -and ($illisibles.Count -gt 0 -or $pannesDuReleve.Count -gt 0)) {
    throw "Le releve des cartes reseau a echoue ou est incomplet : desactiver les cartes reseau virtuelles inutilisees (Hyper-V) ou couper le VPN, redemarrer le PC, puis relancer. Aucune adresse n'a ete touchee."
}
if ($interfaces.Count -eq 0) {
    throw "PC non relie au reseau du cabinet : aucune interface en service n'a de passerelle IPv4. Brancher le cable ou rejoindre le Wi-Fi du cabinet, puis relancer. Aucune adresse n'a ete touchee."
}
$choix = @()
foreach ($interface in $interfaces) {
    foreach ($candidate in @($interface.IPv4Address)) {
        if (-not $Adresse -or $candidate.IPAddress -eq $Adresse) {
            $choix += [pscustomobject]@{ Interface = $interface; Adresse = $candidate }
        }
    }
}
if ($choix.Count -eq 0) {
    throw "L'adresse designee par -Adresse n'est portee par aucune interface en service ayant une passerelle. Aucune adresse n'a ete touchee."
}
# Sous installer-poste.ps1 (-Suivi), le choix se fait a l'ecran : -Adresse serait une ligne de commande.
$releveIncomplet = ($illisibles.Count -gt 0 -or $pannesDuReleve.Count -gt 0) -and -not $Adresse
if (($choix.Count -gt 1 -or $releveIncomplet) -and $Suivi) {
    for ($i = 0; $i -lt $choix.Count; $i++) {
        Write-Host ("  {0}. {1} : {2}" -f ($i + 1), $choix[$i].Interface.InterfaceAlias, $choix[$i].Adresse.IPAddress)
    }
    # Releve incomplet : la carte du cabinet peut manquer a la liste, et l'invite, seule, pousserait
    # a en prendre une autre.
    $refusDuNumero = "Numero hors de la liste : relancer et taper l'un des numeros affiches."
    if ($releveIncomplet) {
        $sortie = "desactiver les cartes reseau virtuelles inutilisees (Hyper-V) ou couper le VPN, redemarrer le PC, puis relancer."
        Write-Host "Si la carte du cabinet n'est pas dans la liste, n'en choisir aucune (appuyer sur Entree) : $sortie"
        $refusDuNumero = "Numero hors de la liste : aucune carte choisie. Si la carte du cabinet n'y etait pas : $sortie"
    }
    $numero = "$(Read-Host 'Numero de la ligne du reseau du cabinet')".Trim()
    if ($numero -notmatch '^[1-9][0-9]?\z' -or [int]$numero -gt $choix.Count) {
        throw "$refusDuNumero Aucune adresse n'a ete touchee."
    }
    $choix = @($choix[[int]$numero - 1])
    $releveIncomplet = $false
}
if ($releveIncomplet) {
    throw "Le releve des cartes reseau est incomplet : verifier l'adresse du reseau du cabinet, puis relancer avec -Adresse <cette adresse>. Aucune adresse n'a ete touchee."
}
if ($choix.Count -gt 1) {
    throw "Ce PC a plusieurs interfaces ou adresses en service (Wi-Fi et Ethernet, par exemple) : relancer avec -Adresse <adresse du reseau du cabinet>. Aucune adresse n'a ete touchee."
}
$adressePc = $choix[0].Adresse.IPAddress
$octets = ([System.Net.IPAddress]::Parse($adressePc)).GetAddressBytes()
$privee = ($octets[0] -eq 10) -or
    ($octets[0] -eq 172 -and $octets[1] -ge 16 -and $octets[1] -le 31) -or
    ($octets[0] -eq 192 -and $octets[1] -eq 168)
if (-not $privee) {
    throw "L'adresse de ce PC n'est pas une adresse de reseau prive (10.x, 172.16 a 172.31, 192.168.x) : le certificat du cabinet ne vaut que pour le reseau local. Aucune adresse n'a ete touchee."
}
$mac = $choix[0].Interface.NetAdapter.MacAddress
$passerelle = @($choix[0].Interface.IPv4DefaultGateway)[0].NextHop
Write-Host "Adresse de ce PC : $adressePc"
Write-Host "Adresse MAC      : $mac"
Write-Host "Passerelle (box) : $passerelle"
Write-Host "Reserver cette adresse pour cette adresse MAC dans la box (interface d'administration : http://$passerelle), puis revenir ici."
if ($choix[0].Adresse.PrefixOrigin -eq "Manual") {
    Write-Warning "Cette adresse est posee a la main sur le PC : ce n'est pas la voie retenue (reservation dans la box, docs/adressage.md). Elle fonctionne, mais la box peut la reattribuer."
}
# Un VPN peut remplacer la route de la box : seul releve, il serait retenu sans un mot. Ni refus ni
# choix impose, car un commutateur Hyper-V externe porte bien l'adresse du cabinet. Une propriete
# absente ne declenche rien.
if ($choix[0].Interface.NetAdapter.HardwareInterface -eq $false -or $passerelle -eq "0.0.0.0") {
    Write-Warning "Cette carte est virtuelle (VPN ou Hyper-V). Si un VPN est actif : repondre non, le couper, puis relancer."
}
if ($ReservationFaite) {
    Write-Host "Reservation declaree faite (-ReservationFaite)."
} else {
    $reponse = Read-Host "Taper oui quand la reservation est faite dans la box"
    if (-not $reponse -or $reponse.Trim().ToLowerInvariant() -ne "oui") {
        throw "Reservation non confirmee : la faire dans la box, puis relancer. Une adresse qui change rend le favori, la file d'attente et le brouillon de la tablette inatteignables. Aucune adresse n'a ete touchee."
    }
}
Arreter-Si 3

# --- Etape 4 : l'identite et les identifiants ------------------------------
#
# L'etape 5 doit suivre cette etape IMMEDIATEMENT, sans rien entre les deux : config.json vient
# de naitre sous les droits herites de la racine, et c'est la protection qui ferme la fenetre ou
# un compte ordinaire pourrait le lire ou le remplacer (audit C3-T3d1, observation 1).

Write-Host "Etape 4 : identite du cabinet et identifiants."
$fichierConfig = Join-Path $racine "config.json"
$identifiantsPoses = $false
if (Test-Path -LiteralPath $fichierConfig) {
    # Un config.json illisible n'est jamais ecrase en silence : c'est peut-etre celui d'un cabinet.
    try {
        $configLue = Get-Content -LiteralPath $fichierConfig -Raw -Encoding UTF8 | ConvertFrom-Json
    } catch {
        throw "config.json est illisible : le corriger ou le retirer, puis relancer. Rien n'a ete modifie."
    }
    if ($configLue -and ($configLue.mot_de_passe -is [string]) -and $configLue.mot_de_passe.Trim()) {
        $identifiantsPoses = $true
    }
}
if ($identifiantsPoses) {
    Write-Host "Identifiants deja poses, config.json conserve : l'identite et le mot de passe ne sont pas redemandes."
} else {
    $fichierIdentite = Join-Path $racine "fournitures\identite-cabinet.json"
    if (-not (Test-Path -LiteralPath $fichierIdentite)) {
        throw "fournitures\identite-cabinet.json est absent : le paquet poste nu est incomplet, il se fabrique avec --poste-nu --atelier. Rien n'a ete ecrit."
    }
    try {
        $identite = Get-Content -LiteralPath $fichierIdentite -Raw -Encoding UTF8 | ConvertFrom-Json
    } catch {
        throw "fournitures\identite-cabinet.json est illisible. Rien n'a ete ecrit."
    }
    # Le logo vient du paquet, jamais du reseau. Sa forme est jugee ici (le serveur la rejuge au
    # demarrage) : le nom devient un chemin, il ne sort jamais de formulaire\images\cabinet.
    $logo = $identite.logo
    if (($logo -is [string]) -and $logo.StartsWith("images/cabinet/")) {
        if ($logo -notmatch '^images/cabinet/[A-Za-z0-9_-][A-Za-z0-9._-]*\z') {
            throw "Le logo de l'identite n'a pas la forme attendue. Rien n'a ete ecrit."
        }
        $nomLogo = $logo.Substring("images/cabinet/".Length)
        $sourceLogo = Join-Path $racine ("fournitures\cabinet\" + $nomLogo)
        if (-not (Test-Path -LiteralPath $sourceLogo)) {
            throw "Le logo designe par l'identite est absent de fournitures\cabinet\. Rien n'a ete ecrit."
        }
        $dossierLogo = Join-Path $racine "formulaire\images\cabinet"
        New-Item -ItemType Directory -Force -Path $dossierLogo | Out-Null
        Copy-Item -LiteralPath $sourceLogo -Destination (Join-Path $dossierLogo $nomLogo) -Force
    }
    # Au premier plan : c'est le praticien qui tape son identifiant et son mot de passe.
    Write-Host "Mot de passe : 8 caracteres au moins, a taper deux fois ; rien ne s'affiche en le tapant."
    & $pythonConsole -B $serveurPy --config --identite $fichierIdentite
    if ($LASTEXITCODE -ne 0) {
        throw "La saisie des identifiants ou l'import de l'identite est refuse (motif ci-dessus). Relancer."
    }
    if (-not (Test-Path -LiteralPath $fichierConfig)) {
        throw "config.json n'a pas ete ecrit. Relancer."
    }
}
Arreter-Si 4

# --- Etape 5 : la protection du dossier de l'application ------------------

Write-Host "Etape 5 : protection du dossier de l'application."
& $pythonConsole -B $installationPy proteger-racine
if ($LASTEXITCODE -ne 0) {
    throw "La protection du dossier de l'application refuse (motif ci-dessus) : aucune cle n'a ete ecrite."
}
Arreter-Si 5

# --- Etape 6 : l'autorite et le certificat --------------------------------

Write-Host "Etape 6 : autorite et certificat du serveur."
& $pythonConsole -B $installationPy certificat --adresse $adressePc
if ($LASTEXITCODE -ne 0) {
    throw "La fabrication du certificat refuse (motif ci-dessus)."
}
Arreter-Si 6

# --- Etape 7 : les cles neuves ---------------------------------------------

Write-Host "Etape 7 : protection des cles."
& $pythonConsole -B $installationPy proteger-racine
if ($LASTEXITCODE -ne 0) {
    throw "La protection des cles refuse (motif ci-dessus) : retirer les cles neuves du dossier de l'application avant de poursuivre."
}
Arreter-Si 7

# --- Etape 8 : l'autorite dans le magasin du PC ---------------------------

Write-Host "Etape 8 : autorite dans le magasin du PC."
$fichierAutorite = Join-Path $racine "autorite.crt"
if (-not (Test-Path -LiteralPath $fichierAutorite)) {
    throw "autorite.crt est absent du dossier de l'application : le certificat n'a pas ete fabrique."
}
# Le magasin de la MACHINE : le compte qui installe n'est pas forcement celui du praticien, et
# l'import dans le magasin d'un utilisateur ouvre une boite de dialogue qu'on ne peut pas
# repondre a distance.
$magasin = "Cert:\LocalMachine\Root"
$empreinteAutorite = (New-Object System.Security.Cryptography.X509Certificates.X509Certificate2 -ArgumentList $fichierAutorite).Thumbprint
if (Test-Path -LiteralPath (Join-Path $magasin $empreinteAutorite)) {
    Write-Host "Autorite deja dans le magasin du PC."
} else {
    Import-Certificate -FilePath $fichierAutorite -CertStoreLocation $magasin | Out-Null
}
# Ce qui compte est la presence, relue par l'empreinte : pas le code de retour de l'import.
if (-not (Test-Path -LiteralPath (Join-Path $magasin $empreinteAutorite))) {
    throw "L'autorite n'est pas dans le magasin du PC apres l'import : refus."
}
Arreter-Si 8

# --- Etape 9 : le dossier "Pour la tablette" -------------------------------

Write-Host "Etape 9 : dossier Pour la tablette."
$pourLaTablette = Join-Path ([Environment]::GetFolderPath("CommonDesktopDirectory")) "Pour la tablette"
New-Item -ItemType Directory -Force -Path $pourLaTablette | Out-Null
# Le certificat PUBLIC de l'autorite, jamais une cle : ce dossier se copie sur une cle USB.
Copy-Item -LiteralPath $fichierAutorite -Destination (Join-Path $pourLaTablette "autorite.crt") -Force
$consigne = @(
    "Installer l'autorite du cabinet sur la tablette (une fois pour toutes) :",
    "  Android - Reglages, Securite, Chiffrement et identifiants,",
    "            Installer depuis la memoire, Certificat CA",
    "Choisir le fichier autorite.crt de ce dossier."
)
Set-Content -LiteralPath (Join-Path $pourLaTablette "Installer sur la tablette.txt") -Value $consigne -Encoding ASCII
Arreter-Si 9

# --- Etape 10 : le recapitulatif -------------------------------------------

Write-Host ""
Write-Host "Etape 10 : recapitulatif."
Write-Host "Python embarque          : $pythonw"
Write-Host "Adresse reservee du PC   : $adressePc (a laisser reservee dans la box)"
Write-Host "Autorite du cabinet      : posee dans le magasin du PC"
Write-Host "Dossier pour la tablette : $pourLaTablette"
Write-Host ""
# Sous installer-poste.ps1, la suite est automatique : ne pas demander de la taper.
if ($Suivi) { return }
Write-Host "Preparation terminee. Installer maintenant le demarrage automatique, dans cette console :"
Write-Host ""
Write-Host "    .\installer-demarrage.ps1 -Python `"$pythonw`""
