<#
    Installe le serveur du bilan posturologique en demarrage automatique.

    Sans cela, le serveur depend d'un double-clic quotidien sur
    demarrer-serveur.bat : une fenetre fermee par megarde, une mise a jour de
    Windows pendant la nuit, et la tablette affiche ERR_CONNECTION_REFUSED au
    premier patient de la journee. La tache planifiee ci-dessous demarre le
    serveur avec le PC, sans session ouverte, et le relance s'il s'arrete.

    A lancer UNE FOIS, en tant qu'administrateur :
        clic droit sur ce fichier > Executer avec PowerShell
    ou, depuis une console PowerShell ouverte en administrateur :
        .\installer-demarrage.ps1

    Option -Verifier : controle seul. Toutes les verifications prealables sont
    faites (serveur, config.json, pythonw.exe), le resultat est affiche, puis
    le script s'arrete avant la tache planifiee et le pare-feu. A utiliser
    avant une installation a distance : il ne modifie rien.

    Chiffrement (C4-T6) : le volume qui porte le dossier des bilans doit etre
    protege par BitLocker (ou le chiffrement de l'appareil de Windows). Sinon
    l'installation s'arrete avant la tache planifiee. Option
    -DerogationChiffrement "<motif>" : la poursuit malgre tout, et consigne la
    date, le volume et le motif dans derogation-chiffrement.txt, a la racine.
    Le script constate, il n'active rien. Voir docs/recette-installation.md.

    demarrer-serveur.bat reste utilisable pour un demarrage manuel ponctuel,
    par exemple pour lire les messages du serveur dans une fenetre.
#>

param([switch]$Verifier, [string]$DerogationChiffrement)

#Requires -RunAsAdministrator

$ErrorActionPreference = "Stop"

$NOM_TACHE = "BilanPosturo"
# Egal a NOM_TACHE_MAJ de serveur\maj.py (un test les compare).
$NOM_TACHE_MAJ = "BilanPosturo-MiseAJour"
$NOM_REGLE = "Bilan posturologique"

# La racine est le dossier qui contient ce script : le paquet le depose a cote
# de serveur\ et formulaire\. Pas de recherche ascendante de serveur\ : un
# script lance du mauvais dossier doit s'arreter, pas aller executer sous
# SYSTEM le serveur d'une autre installation.
$racine = $PSScriptRoot
if (-not $racine) {
    throw "Emplacement du script inconnu. Lancer le fichier lui-meme (clic droit > Executer avec PowerShell), ne pas copier son contenu dans une console."
}
$serveur = Join-Path $racine "serveur\serveur.py"
$config  = Join-Path $racine "config.json"
$maj     = Join-Path $racine "serveur\maj.py"

if (-not (Test-Path $serveur)) {
    throw "serveur\serveur.py introuvable dans $racine. Lancer ce script depuis le dossier de l'application, celui qui contient serveur\ et formulaire\."
}
if (-not (Test-Path $config)) {
    throw "config.json introuvable dans $racine. Definir d'abord le mot de passe : python serveur\serveur.py --config"
}

$configLue = Get-Content $config -Raw | ConvertFrom-Json
$port = $configLue.port
if (-not $port) { $port = 8000 }

# pythonw.exe plutot que python.exe : aucune fenetre de console n'est ouverte,
# ce qui est indispensable pour une tache qui tourne sans session. Le serveur
# ecrit de toute facon tout ce qu'il a a dire dans journal.log.
$python = (Get-Command pythonw.exe -ErrorAction SilentlyContinue).Source
if (-not $python) {
    throw "pythonw.exe introuvable. Installer Python en cochant « Add python.exe to PATH »."
}

Write-Host "Application : $racine"
Write-Host "Python      : $python"
Write-Host "Port        : $port"
# Une simple presence de fichier : la regle de la mise a jour (adresse, plage,
# client) vit dans maj.py, jamais recopiee ici, et aucun processus n'est lance
# avant la sortie de -Verifier.
$presenceMaj = "absent"
if (Test-Path $maj) { $presenceMaj = "present" }
Write-Host "Client de mise a jour : $presenceMaj"

# --- Le chiffrement du volume des bilans ---------------------------------

# Un PC vole dont le disque est en clair, ce sont tous les bilans lisibles. Le
# dossier est celui de serveur.py (cle dossier_pdf, defaut "bilans" relatif a la
# racine : un test compare ce defaut a CONFIG_DEFAUT). Ce bloc ne fait que lire ;
# le refus et la consignation sont plus bas, apres la sortie de -Verifier.
if ($PSBoundParameters.ContainsKey("DerogationChiffrement") -and
    [string]::IsNullOrWhiteSpace($DerogationChiffrement)) {
    throw "-DerogationChiffrement demande un motif : par exemple -DerogationChiffrement ""poste de demonstration, sans bilan reel""."
}
$dossierPdf = "bilans"
if ($configLue.dossier_pdf) { $dossierPdf = [string]$configLue.dossier_pdf }

# Trois issues seulement : chiffre, non chiffre, non verifiable. Un chemin UNC
# (le volume est celui d'un autre PC), un cmdlet absent ou une erreur de lecture
# sont non verifiables, et traites comme non chiffre : on ne devine pas. Un
# dossier (ou l'un de ses parents) qui est une jonction, un lien symbolique ou un
# point de montage l'est aussi : la lettre du chemin n'est pas celle du volume qui
# porte vraiment les fichiers.
$etatChiffrement = "non verifiable"
$volume = "?"
$raison = ""
try {
    if ([System.IO.Path]::IsPathRooted($dossierPdf)) { $cheminPdf = $dossierPdf }
    else { $cheminPdf = Join-Path $racine $dossierPdf }
    $cheminPdf = [System.IO.Path]::GetFullPath($cheminPdf)
    $point = [System.IO.Path]::GetPathRoot($cheminPdf)
    if ($point -and $point.Length -ge 2 -and $point[1] -eq ":") {
        $volume = $point.Substring(0, 2)
        $ici = $cheminPdf
        while ($ici -and -not $raison) {
            if ((Test-Path -LiteralPath $ici) -and
                ((Get-Item -LiteralPath $ici -Force).Attributes -band [System.IO.FileAttributes]::ReparsePoint)) {
                $raison = "le dossier des bilans, ou l'un de ses parents, est une jonction, un lien ou un point de montage : le volume reel n'est pas celui du chemin."
            }
            $ici = Split-Path -Path $ici -Parent
        }
        if (-not $raison) {
            $lu = Get-BitLockerVolume -MountPoint $volume -ErrorAction Stop
            if ("$($lu.ProtectionStatus)" -eq "On") { $etatChiffrement = "chiffre" }
            else { $etatChiffrement = "non chiffre" }
        }
    } elseif ($point) {
        # Seule la lettre d'un volume peut etre consignee, jamais un nom de partage.
        $volume = "UNC"
    }
} catch {
    $etatChiffrement = "non verifiable"
}
$refus = ($etatChiffrement -ne "chiffre") -and -not $DerogationChiffrement

Write-Host "Chiffrement : $etatChiffrement (volume $volume)"
if ($raison) { Write-Host "  $raison" }
Write-Host ""

if ($Verifier) {
    if ($refus) {
        Write-Warning "L'installation serait REFUSEE : volume $volume $etatChiffrement. Activer BitLocker, ou relancer avec -DerogationChiffrement ""<motif>""."
    } elseif ($etatChiffrement -ne "chiffre") {
        Write-Host "L'installation se poursuivrait sous derogation motivee (volume $volume $etatChiffrement)."
    }
    Write-Host "Verification seulement : aucune tache planifiee ni regle de pare-feu n'a ete modifiee."
    exit 0
}

# --- Decision sur le chiffrement -----------------------------------------

# Avant la tache planifiee et le pare-feu : un refus ne laisse rien derriere lui.
# Le controle n'a lieu qu'ici, a l'installation : jamais au demarrage du serveur,
# qu'un PC deja installe doit retrouver quoi qu'il arrive. La cle de recuperation
# reste chez le praticien : le message n'invite a la confier a personne d'autre.
if ($refus) {
    throw ("Le volume $volume qui porte les bilans n'est pas protege (etat : $etatChiffrement). $raison " +
           "Activer BitLocker ou le chiffrement de l'appareil de Windows, puis noter la cle de " +
           "recuperation et la conserver chez le praticien. Si le chiffrement est impossible, " +
           "relancer avec -DerogationChiffrement ""<motif>"" : la derogation sera consignee " +
           "dans derogation-chiffrement.txt. Rien n'a ete installe.")
}
if ($etatChiffrement -ne "chiffre") {
    # Date, volume, motif : rien d'un patient, pas de chemin de bilan.
    $motif = ($DerogationChiffrement -replace "[\r\n]+", " ").Trim()
    $ligne = "{0} | volume {1} | {2} | motif : {3}" -f (Get-Date -Format "yyyy-MM-dd HH:mm"), $volume, $etatChiffrement, $motif
    Add-Content -Path (Join-Path $racine "derogation-chiffrement.txt") -Value $ligne -Encoding UTF8
    Write-Warning "Derogation de chiffrement consignee : $ligne"
}

# --- La tache ------------------------------------------------------------

$action = New-ScheduledTaskAction -Execute $python `
    -Argument ('"' + $serveur + '"') -WorkingDirectory $racine

$declencheur = New-ScheduledTaskTrigger -AtStartup

# SYSTEM : la tache demarre avec le PC, avant et independamment de toute
# ouverture de session. Personne n'a besoin d'etre connecte au cabinet.
$principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" `
    -LogonType ServiceAccount -RunLevel Highest

$reglages = New-ScheduledTaskSettingsSet `
    -MultipleInstances IgnoreNew `
    -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1) `
    -ExecutionTimeLimit (New-TimeSpan -Seconds 0) `
    -StartWhenAvailable `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

Register-ScheduledTask -TaskName $NOM_TACHE -Action $action `
    -Trigger $declencheur -Principal $principal -Settings $reglages `
    -Description "Serveur du bilan posturologique. Demarre avec le PC." `
    -Force | Out-Null

Write-Host "Tache planifiee « $NOM_TACHE » enregistree."

# --- La mise a jour automatique ------------------------------------------

# Seconde tache : elle ne fait que lancer "maj.py verifier" chaque heure. Le client
# decide seul, d'apres config.json, s'il y a quelque chose a faire et s'il est
# l'heure de le faire ; sans adresse configuree il ne se connecte a rien.
# Le serveur, lui, a deja sa tache : un echec ici ne l'empeche pas de tourner.
if (Test-Path $maj) {
    # Le dossier mise-a-jour\ est cree et protege (SYSTEM et administrateurs
    # seulement) par maj.py lui-meme : la regle des droits n'est ecrite qu'une
    # fois, la-bas, et le serveur la relit avant d'obeir a une demande d'arret.
    $protection = Start-Process -FilePath $python `
        -ArgumentList '-B', ('"' + $maj + '"'), 'proteger' `
        -WorkingDirectory $racine -Wait -PassThru -WindowStyle Hidden
    if ($protection.ExitCode -ne 0) {
        Write-Warning ("Le dossier mise-a-jour n'a pas pu etre protege : la mise a jour " +
                       "automatique n'est PAS installee (le serveur, lui, l'est). " +
                       "Pour lire le motif, en console administrateur : " +
                       "python serveur\maj.py proteger")
    } else {
        $actionMaj = New-ScheduledTaskAction -Execute $python `
            -Argument ('-B "' + $maj + '" verifier') -WorkingDirectory $racine

        # Au demarrage, apres trois minutes : le Wi-Fi a le temps de monter.
        $declencheurDemarrage = New-ScheduledTaskTrigger -AtStartup
        $declencheurDemarrage.Delay = "PT3M"
        # Puis toutes les heures. Vingt ans plutot que [TimeSpan]::MaxValue, que
        # les Windows recents refusent ; l'installateur relu les renouvelle.
        $declencheurHoraire = New-ScheduledTaskTrigger -Once -At (Get-Date) `
            -RepetitionInterval (New-TimeSpan -Hours 1) `
            -RepetitionDuration (New-TimeSpan -Days 7300)

        # Aucun -RestartCount : un client qui echoue reessaie a l'heure suivante.
        # Une heure au plus : une tache tuee a l'heure laisse un etat que le
        # passage suivant defait (reprendre).
        $reglagesMaj = New-ScheduledTaskSettingsSet `
            -MultipleInstances IgnoreNew `
            -ExecutionTimeLimit (New-TimeSpan -Hours 1) `
            -StartWhenAvailable `
            -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

        Register-ScheduledTask -TaskName $NOM_TACHE_MAJ -Action $actionMaj `
            -Trigger @($declencheurDemarrage, $declencheurHoraire) `
            -Principal $principal -Settings $reglagesMaj `
            -Description "Mise a jour du bilan posturologique. Verifie chaque heure." `
            -Force | Out-Null

        Write-Host "Tache planifiee « $NOM_TACHE_MAJ » enregistree (inactive tant qu'aucune adresse n'est configuree)."
    }
}

# --- Le pare-feu ---------------------------------------------------------

# Profil prive uniquement : le serveur n'a rien a faire sur un reseau public.
if (-not (Get-NetFirewallRule -DisplayName $NOM_REGLE -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -DisplayName $NOM_REGLE -Direction Inbound `
    -LocalPort $port -Protocol TCP -Action Allow -Profile Private | Out-Null
    Write-Host "Regle de pare-feu creee sur le port $port (reseau prive)."
} else {
    Write-Host "Regle de pare-feu deja presente."
}

$publics = Get-NetConnectionProfile | Where-Object { $_.NetworkCategory -eq "Public" }
if ($publics) {
    Write-Warning ("Le reseau « " + ($publics[0].Name) + " » est classe Public : la " +
                   "tablette ne pourra pas joindre le PC. Le passer en Prive dans " +
                   "Parametres > Reseau et Internet.")
}

# --- Demarrage immediat --------------------------------------------------

Start-ScheduledTask -TaskName $NOM_TACHE
Write-Host ""
Write-Host "Demarrage du serveur..."

$limite = (Get-Date).AddSeconds(30)
$ecoute = $false
while ((Get-Date) -lt $limite -and -not $ecoute) {
    Start-Sleep -Milliseconds 500
    $ecoute = [bool](Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue)
}

if (-not $ecoute) {
    Write-Warning "Le serveur n'ecoute pas encore sur le port $port."
    Write-Warning "Voir journal.log, ou lancer demarrer-serveur.bat pour afficher l'erreur."
    exit 1
}

$adresses = (Get-NetIPAddress -AddressFamily IPv4 |
             Where-Object { $_.IPAddress -notlike "127.*" }).IPAddress

Write-Host ""
Write-Host "Le serveur ecoute sur le port $port et redemarrera avec le PC."
Write-Host "Adresse a utiliser sur la tablette :"
foreach ($adresse in $adresses) { Write-Host "    https://${adresse}:${port}" }
Write-Host ""
Write-Host "Pour revenir au demarrage manuel : .\desinstaller-demarrage.ps1"
