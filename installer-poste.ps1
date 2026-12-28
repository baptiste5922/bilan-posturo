<#
    Installe un poste nu d'un seul geste (C3-T3e e1). Lance par Installer.cmd, au double-clic :
    celui-ci demande l'autorisation d'administrateur, puis execute ce script.

    Il enchaine preparer-poste.ps1 (etapes 0 a 10) puis installer-demarrage.ps1, dans le meme
    processus, et s'arrete a la premiere erreur. Relancer Installer.cmd reprend : chaque etape se
    rejoue sans dommage, et ce qui est acquis (mot de passe, certificat) n'est pas redemande.

    Avant tout effet, il refuse : une seconde installation en meme temps, un dossier qui n'est pas a la racine d'un disque local, un paquet
    incomplet, une installation en service dans un autre dossier, et, sur un PC pas encore
    configure, un disque non protege.

    Une premiere installation qui echoue est annulee (C3-T3e e2) : desinstaller-poste.ps1 retire
    ce que CETTE execution a pu poser (taches, pare-feu, magasin, "Pour la tablette"), d'apres les
    etapes qu'elle a entamees. La configuration, les cles et le Python restent pour la reprise. Un
    cabinet deja en service, ou apparu pendant l'installation, n'est jamais defait, et au moindre
    doute rien ne l'est.

    Sur un disque non protege, une derogation deja consignee dans derogation-chiffrement.txt se
    reconduit au double-clic (C9-T4), sur le mot "derogation" tape a chaque fois, et seulement
    sur un PC deja configure (config.json present). La premiere se donne en console : elle n'est
    jamais proposee ici.

    Deux fichiers a la racine du paquet :
      installation.log      les faits d'une liste fermee (version, etape, ligne et type d'une erreur).
                            Ni adresse, ni nom, ni chemin, ni secret : il peut etre envoye au support.
      installation.en-cours present tant qu'une premiere installation n'est pas terminee.

    Parametres reserves a la console et aux tests, jamais passes par Installer.cmd :
    -Adresse et -ReservationFaite (voir preparer-poste.ps1), -DerogationChiffrement <motif> (voir
    installer-demarrage.ps1), -Confirme (repond a la question de la reinstallation), -SansPause.
#>

param(
    [string]$Adresse = "",
    [switch]$ReservationFaite,
    [string]$DerogationChiffrement = "",
    [switch]$Confirme,
    [switch]$SansPause
)

#Requires -RunAsAdministrator

# AVANT toute commande : un module du profil de la session s'executerait sinon en administrateur.
# Une chaine et rien d'autre : meme 'Join-Path' serait d'abord cherchee dans les modules de la
# session. Cela ecarte aussi le PSModulePath herite de PowerShell 7.
$env:PSModulePath = "$PSHOME\Modules"
$ErrorActionPreference = "Stop"

$racine = $PSScriptRoot
if (-not $racine) {
    throw "Emplacement du script inconnu : lancer Installer.cmd depuis le dossier du paquet."
}

# --- Le journal ------------------------------------------------------------
#
# Il circule : il n'ecrit que des faits d'une liste fermee, chacun a sa forme. Il ne copie ni ne
# filtre la sortie des scripts, et jamais le message d'une erreur, qui peut porter un chemin de
# profil. Ces noms ne doivent pas etre ceux de variables de preparer-poste.ps1 : la fonction est
# appelee depuis sa portee. Ce bloc est le meme dans installer-poste.ps1 et dans
# desinstaller-poste.ps1 : un test les compare.

$cheminDuJournal = Join-Path $racine "installation.log"
$etatDuJournal = @{ Actif = $true }
$evenementsDuJournal = @("DEBUT", "ETAPE", "DEMARRAGE", "ECHEC", "RETRAIT", "REUSSITE", "FIN")
$clesDuJournal = @("version", "python", "build", "sac", "mode", "etape", "code", "script", "ligne",
    "erreur", "duree_s")
$formesDuJournal = @{
    version = '^[0-9]+\.[0-9]+\.[0-9]+\z'
    python  = '^[0-9]+\.[0-9]+\.[0-9]+\z'
    build   = '^[0-9]{1,9}\z'
    sac     = '^(On|Off|Eval|inconnu)\z'
    mode    = '^(premiere|reprise|reinstallation)\z'
    etape   = '^[0-9]{1,3}\z'
    code    = '^-?[0-9]{1,10}\z'
    script  = '^(installer-poste\.ps1|preparer-poste\.ps1|installer-demarrage\.ps1|desinstaller-poste\.ps1|desinstaller-demarrage\.ps1|autre)\z'
    ligne   = '^[0-9]{1,6}\z'
    erreur  = '^[A-Za-z.]{1,80}\z'
    duree_s = '^[0-9]{1,8}\z'
}
$chronometre = [System.Diagnostics.Stopwatch]::StartNew()

function Consigner([string]$evenement, [hashtable]$faits) {
    if (-not $etatDuJournal.Actif -or $evenementsDuJournal -cnotcontains $evenement) { return }
    $horodatage = [DateTime]::Now.ToString("yyyy-MM-dd'T'HH':'mm':'ss",
        [System.Globalization.CultureInfo]::InvariantCulture)
    $enregistrement = "$horodatage $evenement"
    foreach ($cle in $clesDuJournal) {
        if ($faits.ContainsKey($cle) -and "$($faits[$cle])" -cmatch $formesDuJournal[$cle]) {
            $enregistrement += " $cle=$($faits[$cle])"
        }
    }
    try {
        # Ecrit en administrateur dans un dossier encore ouvert : un lien a cet endroit ferait
        # ecrire ailleurs.
        $present = Get-Item -LiteralPath $cheminDuJournal -Force -ErrorAction SilentlyContinue
        if ($present -and ($present.PSIsContainer -or $present.LinkType -or
                ($present.Attributes -band [System.IO.FileAttributes]::ReparsePoint))) {
            throw "installation.log n'est pas un fichier ordinaire."
        }
        [System.IO.File]::AppendAllText($cheminDuJournal, $enregistrement + "`r`n",
            [System.Text.Encoding]::ASCII)
    } catch {
        $etatDuJournal.Actif = $false
        Write-Warning "installation.log ne peut pas etre ecrit : la suite continue sans lui."
    }
}

function Consigner-Etape([int]$numeroDEtape) {
    Consigner "ETAPE" @{ etape = $numeroDEtape; duree_s = [int]$chronometre.Elapsed.TotalSeconds }
}

# Un fait qui ne se lit pas est absent du journal : il ne doit jamais arreter l'installation.
function Lire-Fait([scriptblock]$lecture) {
    try { & $lecture } catch { $null }
}

# Ce qui montre que le certificat de l'autorite a existe : une tablette peut alors le connaitre,
# et sa cle ne doit plus etre effacee. Au moindre doute, la reponse est oui.
function Test-AutoriteDejaPubliee {
    try {
        $cleDuServeur = Join-Path $racine "cle.pem"
        $copie = Join-Path ([Environment]::GetFolderPath("CommonDesktopDirectory")) "Pour la tablette\autorite.crt"
        return (Test-Path -LiteralPath (Join-Path $racine "certificat.pem")) -or
            ((Test-Path -LiteralPath $cleDuServeur) -and (Get-Item -LiteralPath $cleDuServeur -Force).Length -gt 0) -or
            (Test-Path -LiteralPath $copie) -or
            (@(Get-ChildItem -Path "Cert:\LocalMachine\Root" | Where-Object { $_.Subject -like "*CN=Autorite Bilan Posturologique*" }).Count -gt 0) -or
            ($tachesDuPc.Count -gt 0)
    } catch {
        return $true
    }
}

# --- L'etat du poste -------------------------------------------------------

$temoin = Join-Path $racine "installation.en-cours"
$enService = $false
$tachesDuPc = @()
$codeFinal = 1
$debutSansCabinet = $false
$avant = $null
# Ce que cette execution a entame, et une installation faite par quelqu'un d'autre pendant elle.
$demarrageLance = $false
$apparue = $false
$messageAffiche = ""
$etatPoste = @{ Etape = -1; Adresse = ""; Pythonw = "" }
$verrou = $null
$verrouTenu = $false

try {
    # Une seule installation a la fois sur ce PC : deux fenetres ecriraient l'une sur le mot de
    # passe et la cle de l'autorite de l'autre. Windows libere le verrou meme si le processus est tue.
    $verrou = New-Object System.Threading.Mutex -ArgumentList $false, "Global\BilanPosturo-installation"
    try { $verrouTenu = $verrou.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $verrouTenu = $true }
    if (-not $verrouTenu) {
        # Le journal appartient a l'installation en cours.
        $etatDuJournal.Actif = $false
        throw "Une installation est deja en cours sur ce PC, dans une autre fenetre : la terminer ou la fermer avant de relancer. Rien n'a ete touche."
    }

    # Un seul releve des taches, pour ses trois usages. Avec le joker, une absence ne leve rien ;
    # un planificateur qui ne repond pas doit, lui, arreter : il ne vaut pas "aucune tache".
    $planificateurMuet = $false
    try {
        $tachesDuPc = @(Get-ScheduledTask -TaskName "BilanPosturo*" -ErrorAction Stop)
    } catch {
        $planificateurMuet = $true
    }
    # Une tache en place pour CE dossier : l'installation est allee au moins jusque-la, par ce
    # script ou a la main. Le cabinet est tenu pour en service, quoi que dise le temoin.
    $enService = @($tachesDuPc | Where-Object { $_.TaskName -eq "BilanPosturo" -and
        "$($_.Actions[0].WorkingDirectory)".Trim('"').TrimEnd('\') -eq $racine.TrimEnd('\') }).Count -gt 0
    $mode = "premiere"
    if ($enService) { $mode = "reinstallation" } elseif (Test-Path -LiteralPath $temoin) { $mode = "reprise" }
    # Sans releve, le mode est inconnu : la ligne DEBUT n'en dit rien.
    if ($planificateurMuet) { $mode = "" }
    $sac = Lire-Fait { "$((Get-MpComputerStatus -ErrorAction Stop).SmartAppControlState)" }
    if (@("On", "Off", "Eval") -cnotcontains "$sac") { $sac = "inconnu" }
    Consigner "DEBUT" @{
        version = Lire-Fait { (Get-Content -LiteralPath (Join-Path $racine "formulaire\version.json") -Raw -Encoding UTF8 | ConvertFrom-Json).version }
        python  = Lire-Fait { (Get-Content -LiteralPath (Join-Path $racine "fournitures\epingles.json") -Raw -Encoding UTF8 | ConvertFrom-Json).python.version }
        build   = Lire-Fait { [Environment]::OSVersion.Version.Build }
        sac     = $sac
        mode    = $mode
    }

    # --- Les refus, avant tout effet hors du journal -----------------------

    if ($PSVersionTable.PSVersion.Major -ne 5 -or $PSVersionTable.PSVersion.Minor -ne 1 -or
            -not [Environment]::Is64BitProcess) {
        throw "Windows PowerShell 5.1 en 64 bits est requis : lancer Installer.cmd au double-clic. Rien n'a ete touche."
    }

    if ($planificateurMuet) {
        throw "Le planificateur de taches de Windows ne repond pas : redemarrer le PC, puis relancer. Rien n'a ete touche."
    }

    $parent = [System.IO.Path]::GetDirectoryName($racine)
    $aLaRacine = $false
    if ($parent -and $parent -match '^[A-Za-z]:\\\z') {
        $aLaRacine = ((New-Object System.IO.DriveInfo -ArgumentList $parent).DriveType -eq "Fixed")
    }
    if (-not $aLaRacine) {
        throw "Ce dossier n'est pas a la racine d'un disque de ce PC : extraire le paquet vers C:\ (Extraire tout, puis remplacer la destination par C:\), et relancer Installer.cmd depuis le dossier obtenu. Rien n'a ete touche."
    }

    foreach ($piece in @("preparer-poste.ps1", "installer-demarrage.ps1", "desinstaller-poste.ps1",
            "desinstaller-demarrage.ps1", "serveur\installation.py", "fournitures\epingles.json")) {
        if (-not (Test-Path -LiteralPath (Join-Path $racine $piece))) {
            throw "Il manque $piece : extraire de nouveau tout le paquet. Rien n'a ete touche."
        }
    }

    # Une seconde installation a cote de la premiere remplacerait sa tache et laisserait ses
    # bilans derriere elle.
    foreach ($tache in @($tachesDuPc | Where-Object { @("BilanPosturo", "BilanPosturo-MiseAJour") -contains $_.TaskName })) {
        $dossierDeLaTache = "$($tache.Actions[0].WorkingDirectory)".Trim('"').TrimEnd('\')
        if ($dossierDeLaTache -ne $racine.TrimEnd('\')) {
            throw "Une autre installation est en place sur ce PC (tache planifiee $($tache.TaskName)) : double-cliquer sur Desinstaller dans le dossier de cette installation, puis relancer ; s'il n'y en a pas, appeler le support. Rien n'a ete touche."
        }
    }

    # La meme lecture que installer-demarrage.ps1, qui reste seul juge ensuite : ici, on evite
    # seulement de ne l'apprendre qu'apres dix etapes et la saisie du mot de passe. La PREMIERE
    # derogation n'est jamais proposee a l'ecran. Une derogation deja consignee sur ce PC se
    # reconduit (C9-T4) : relancer Installer.cmd est aussi la reparation d'une adresse changee.
    # Jamais en silence : la ligne est reaffichee, le mot est tape a chaque fois (-Confirme ne le
    # remplace pas), et installer-demarrage.ps1 consigne une ligne de plus.
    $motifReconduit = ""
    if ([string]::IsNullOrWhiteSpace($DerogationChiffrement)) {
        $disqueProtege = $false
        try {
            $disqueProtege = "$((Get-BitLockerVolume -MountPoint $racine.Substring(0, 2) -ErrorAction Stop).ProtectionStatus)" -eq "On"
        } catch {
            $disqueProtege = $false
        }
        if (-not $disqueProtege) {
            $refusDuDisque = "Le disque de ce PC n'est pas protege par BitLocker (ou par le chiffrement de l'appareil) : l'activer dans les Parametres de Windows, noter la cle de recuperation et la garder au cabinet, puis relancer."
            # Sans config.json, c'est une premiere installation : le registre n'est pas lu, une
            # ligne venue d'ailleurs n'y ouvre rien.
            if (-not (Test-Path -LiteralPath (Join-Path $racine "config.json"))) {
                throw "$refusDuDisque Rien n'a ete installe."
            }
            # La derniere ligne non blanche seulement, et sous la seule forme
            # qu'installer-demarrage.ps1 ecrit, avec un motif de 200 caracteres au plus et sans
            # caractere de controle : ce qui est reaffiche est ce qui est consigne. Le contenu
            # est affiche puis passe en parametre : jamais evalue.
            $ligneConsignee = ""
            $motifConsigne = ""
            $registre = Join-Path $racine "derogation-chiffrement.txt"
            if (Test-Path -LiteralPath $registre -PathType Leaf) {
                $ligneConsignee = "$(@(Get-Content -LiteralPath $registre -Encoding UTF8 | Where-Object { $_.Trim() })[-1])"
            }
            if ($ligneConsignee -match '^[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2} \| volume ([A-Za-z]:|UNC|\?) \| (non chiffre|non verifiable) \| motif : (reconduite : )*(?<motif>(?!reconduite :)[^\s\p{C}][^\p{C}]{0,199})$') {
                $motifConsigne = $Matches["motif"]
            }
            if ($motifConsigne) {
                Write-Host "Une derogation de chiffrement est consignee sur ce PC :"
                Write-Host $ligneConsignee
                $motTape = "$(Read-Host 'Taper derogation pour la reconduire, ou Entree pour arreter')".Trim().ToLowerInvariant()
                if ($motTape -cne "derogation") {
                    throw "$refusDuDisque Rien n'a ete touche."
                }
                $motifReconduit = "reconduite : $motifConsigne"
            }
        }
    }

    # Le temoin d'un cabinet en service est perime : laisse la, il le ferait plus tard passer pour
    # une installation inachevee.
    if ($enService -and (Test-Path -LiteralPath $temoin)) {
        Remove-Item -LiteralPath $temoin -Force
    }

    $poursuivre = $true
    if ($enService -and -not $Confirme) {
        Write-Host "Ce PC porte deja une installation (demarrage automatique en place)."
        $reponse = "$(Read-Host 'Taper oui pour reinstaller')".Trim().ToLowerInvariant()
        if ($reponse -ne "oui") {
            Write-Host "Reinstallation abandonnee : rien n'a ete touche."
            $poursuivre = $false
            $codeFinal = 0
        }
    }

    if ($poursuivre) {
        # --- Le temoin d'installation inachevee ----------------------------
        #
        # Son contenu est fixe a la creation et jamais reecrit. Une interruption entre la cle de
        # l'autorite et son certificat laisse une cle seule, que le generateur refuse ensuite pour
        # toujours. Elle n'est effacee que si le temoin dit qu'il n'y avait AUCUNE autorite avant
        # cette installation ET que rien n'indique que son certificat a existe depuis.
        $certificatDAutorite = Join-Path $racine "autorite.crt"
        $cleDAutorite = Join-Path $racine "autorite-cle.pem"
        if (-not $enService) {
            if (-not (Test-Path -LiteralPath $temoin)) {
                $contenu = "autorite=existante"
                if (-not (Test-Path -LiteralPath $certificatDAutorite) -and
                        -not (Test-Path -LiteralPath $cleDAutorite)) {
                    $contenu = "autorite=neuve"
                }
                [System.IO.File]::WriteAllText($temoin, $contenu, [System.Text.Encoding]::ASCII)
            } elseif ("$(Get-Content -LiteralPath $temoin -Raw)".Trim() -ceq "autorite=neuve" -and
                    -not (Test-Path -LiteralPath $certificatDAutorite) -and
                    (Test-Path -LiteralPath $cleDAutorite)) {
                if (Test-AutoriteDejaPubliee) {
                    Write-Host "La cle de l'autorite est seule, mais son certificat a deja servi : rien n'est efface. Remettre autorite.crt a sa place (copie dans 'Pour la tablette'), ou appeler le support."
                } else {
                    Remove-Item -LiteralPath $cleDAutorite -Force
                    Write-Host "Une installation interrompue avait laisse une cle d'autorite sans certificat : elle est refaite."
                }
            }

            # --- Ce que le PC portait avant cette execution ----------------
            #
            # En cas d'echec, seul ce qu'elle a pose sera retire. Une tache du serveur ou de la
            # mise a jour deja la, ou un element qui ne se lit pas, c'est le doute : $avant reste
            # vide et rien n'est annule. Le temoin ne suffit jamais : il peut survivre a un
            # cabinet en service.
            $debutSansCabinet = $true
            if (@($tachesDuPc | Where-Object { @("BilanPosturo", "BilanPosturo-MiseAJour") -contains $_.TaskName }).Count -eq 0) {
                try {
                    $tablette = Join-Path ([Environment]::GetFolderPath("CommonDesktopDirectory")) "Pour la tablette"
                    $avant = @{
                        # Avec le joker, une absence ne leve rien ; une lecture en echec, si.
                        Regle      = @(Get-NetFirewallRule -DisplayName "Bilan posturologique*" -ErrorAction Stop |
                            Where-Object { $_.DisplayName -eq "Bilan posturologique" }).Count -gt 0
                        Empreintes = @(Get-ChildItem -Path "Cert:\LocalMachine\Root" -ErrorAction Stop |
                            ForEach-Object { $_.Thumbprint })
                        Tablette   = @(@(".", "autorite.crt", "Installer sur la tablette.txt") |
                            Where-Object { Test-Path -LiteralPath (Join-Path $tablette $_) })
                    }
                } catch {
                    $avant = $null
                }
            }
        }

        # --- Le deblocage ---------------------------------------------------

        # Jamais bilans\ ni mise-a-jour\.
        $aDebloquer = @(Get-ChildItem -LiteralPath $racine -File -Force)
        foreach ($nomDeDossier in @("serveur", "formulaire", "docs", "fournitures")) {
            $sousDossier = Join-Path $racine $nomDeDossier
            if (Test-Path -LiteralPath $sousDossier) {
                $aDebloquer += @(Get-ChildItem -LiteralPath $sousDossier -File -Recurse -Force)
            }
        }
        $aDebloquer | Unblock-File -ErrorAction SilentlyContinue

        # --- L'enchainement --------------------------------------------------
        #
        # Les deux scripts sont appeles dans ce processus, SANS capture ni tube : la sortie de
        # Python deviendrait un tube, et ses invites 'Identifiant' ne s'afficheraient plus. Le
        # bloc modifie une table, jamais une variable : appele depuis un autre script, sa portee
        # 'script' est celle de cet autre script.
        $suivi = { param($e, $a, $p) $etatPoste.Etape = $e; $etatPoste.Adresse = $a; $etatPoste.Pythonw = $p; Consigner-Etape $e }

        $global:LASTEXITCODE = 0
        & (Join-Path $racine "preparer-poste.ps1") -Adresse $Adresse -ReservationFaite:$ReservationFaite -Suivi $suivi
        if ($LASTEXITCODE -ne 0) {
            throw "La preparation du poste a echoue (motif ci-dessus)."
        }

        Write-Host ""
        Write-Host "Ne rien taper : l'installation continue (demarrage automatique)."
        $argumentsDuDemarrage = @{ Python = $etatPoste.Pythonw }
        if (-not [string]::IsNullOrWhiteSpace($DerogationChiffrement)) {
            $argumentsDuDemarrage.DerogationChiffrement = $DerogationChiffrement
        }
        if ($motifReconduit) {
            $argumentsDuDemarrage.DerogationChiffrement = $motifReconduit
        }
        $port = 8000
        $portLu = (Get-Content -LiteralPath (Join-Path $racine "config.json") -Raw -Encoding UTF8 | ConvertFrom-Json).port
        if ($portLu) { $port = [int]$portLu }

        # Relu juste avant de lancer : une tache apparue depuis le debut (une autre console, les
        # commandes de secours) est celle d'un cabinet en service, qu'aucun echec ne doit defaire.
        if ($debutSansCabinet) {
            try {
                if (@(Get-ScheduledTask -TaskName "BilanPosturo*" -ErrorAction Stop | Where-Object { @("BilanPosturo", "BilanPosturo-MiseAJour") -contains $_.TaskName }).Count -gt 0) {
                    $apparue = $true
                }
            } catch {
                $avant = $null
            }
        }

        $demarrageLance = $true
        $global:LASTEXITCODE = 0
        & (Join-Path $racine "installer-demarrage.ps1") @argumentsDuDemarrage
        $codeDuDemarrage = $LASTEXITCODE
        Consigner "DEMARRAGE" @{ code = $codeDuDemarrage; duree_s = [int]$chronometre.Elapsed.TotalSeconds }

        # installer-demarrage.ps1 ne REND un code que si /sante reste muette : un antivirus peut
        # ralentir le premier demarrage. Deux attentes de plus, puis c'est un echec.
        $pythonDeConsole = Join-Path (Split-Path -Parent $etatPoste.Pythonw) "python.exe"
        for ($essai = 1; $essai -le 2 -and $codeDuDemarrage -ne 0; $essai++) {
            Write-Host "Nouvelle attente du serveur ($essai sur 2)..."
            & $pythonDeConsole -B (Join-Path $racine "serveur\installation.py") sonder-sante --port $port
            $codeDuDemarrage = $LASTEXITCODE
            Consigner "DEMARRAGE" @{ code = $codeDuDemarrage; duree_s = [int]$chronometre.Elapsed.TotalSeconds }
        }
        if ($codeDuDemarrage -ne 0) {
            throw "Le serveur ne repond pas : l'installation n'est pas terminee."
        }

        # Reussie des que le serveur repond : un temoin qui ne s'efface pas ne doit pas faire
        # annuler une installation qui marche. Le lancement suivant le retire.
        $codeFinal = 0
        if (Test-Path -LiteralPath $temoin) { Remove-Item -LiteralPath $temoin -Force -ErrorAction SilentlyContinue }
        Consigner "REUSSITE" @{ duree_s = [int]$chronometre.Elapsed.TotalSeconds }

        Write-Host ""
        Write-Host "=================================================================="
        Write-Host "Installation terminee."
        Write-Host "Sur la tablette, installer d'abord l'autorite : dossier 'Pour la tablette', sur le Bureau."
        Write-Host "Puis ouvrir cette adresse (la seule a utiliser, meme si d'autres sont listees plus haut) :"
        Write-Host ""
        Write-Host ("    https://{0}:{1}" -f $etatPoste.Adresse, $port)
        Write-Host ""
        # La sonde passe par localhost : elle reussit meme quand le pare-feu ferme le reseau a la
        # tablette (la regle ne vaut que pour un reseau prive).
        if (@(Get-NetConnectionProfile -ErrorAction SilentlyContinue | Where-Object { $_.NetworkCategory -eq "Public" }).Count -gt 0) {
            Write-Host "ATTENTION : Windows classe ce reseau 'Public' : la tablette ne joindra pas le PC."
            Write-Host "Le passer en 'Prive' (Parametres, Reseau et Internet, proprietes de la connexion) : rien a reinstaller."
            Write-Host ""
        }
    }
} catch {
    $erreurRencontree = $_
    $scriptFautif = "autre"
    if ($erreurRencontree.InvocationInfo.ScriptName) {
        $scriptFautif = [System.IO.Path]::GetFileName($erreurRencontree.InvocationInfo.ScriptName)
    }
    if ($scriptFautif -cnotmatch $formesDuJournal.script) { $scriptFautif = "autre" }
    Consigner "ECHEC" @{
        etape  = $etatPoste.Etape
        script = $scriptFautif
        ligne  = $erreurRencontree.InvocationInfo.ScriptLineNumber
        erreur = $erreurRencontree.Exception.GetType().FullName
        duree_s = [int]$chronometre.Elapsed.TotalSeconds
    }
    # A l'ecran seulement : le message peut nommer un chemin.
    $messageAffiche = $erreurRencontree.Exception.Message
    # installer-demarrage.ps1 propose sa derogation dans son refus : au double-clic, elle n'est
    # jamais proposee.
    if ($messageAffiche -match "DerogationChiffrement") {
        $messageAffiche = "Le disque qui porte les bilans n'est pas protege par BitLocker (ou par le chiffrement de l'appareil) : l'activer dans les Parametres de Windows, noter la cle de recuperation et la garder au cabinet, puis relancer."
    }
} finally {
    # Un seul motif et une seule consigne, affiches apres l'annulation.
    $consigneFinale = "Relancer Installer.cmd reprend ou l'installation s'est arretee."

    # --- L'annulation d'une premiere installation --------------------------
    #
    # Dans le finally : elle se joue aussi sur Ctrl+C. Trois conditions, aucune ne suffit seule :
    # l'installation n'a pas abouti, CETTE execution a commence sans cabinet en service, et le
    # temoin est la. Elle se joue avant de rendre le verrou.
    if ($codeFinal -ne 0 -and $debutSansCabinet -and (Test-Path -LiteralPath $temoin)) {
        # Ce que CETTE execution a pu poser, d'apres les etapes reellement entamees. Le suivi est
        # appele a la FIN d'une etape : la 8 (magasin) a pu commencer des que la 7 est finie, la 9
        # (tablette) des que la 8 l'est.
        $pose = @{ Demarrage = $demarrageLance; Magasin = ($etatPoste.Etape -ge 7); Tablette = ($etatPoste.Etape -ge 8) }
        # Relu juste avant de defaire : une tache que cette execution n'a pas lancee est celle
        # d'un cabinet en service.
        $tacheEnPlace = $false
        try {
            $tacheEnPlace = @(Get-ScheduledTask -TaskName "BilanPosturo*" -ErrorAction Stop | Where-Object { @("BilanPosturo", "BilanPosturo-MiseAJour") -contains $_.TaskName }).Count -gt 0
        } catch {
            $avant = $null
        }
        if ($apparue -or ($tacheEnPlace -and -not $demarrageLance)) {
            $consigneFinale = "Une autre installation est apparue en service sur ce PC pendant celle-ci : rien n'est annule."
        } elseif ($pose.Demarrage -or $pose.Magasin) {
            Write-Host ""
            if ($null -eq $avant) {
                $consigneFinale = "Ce que ce PC portait avant cette installation n'a pas pu etre etabli : rien n'est annule. Pour tout retirer, double-cliquer sur Desinstaller, dans ce dossier."
            } else {
                $avant.Pose = $pose
                $annulationFaite = $false
                try {
                    $global:LASTEXITCODE = 0
                    & (Join-Path $racine "desinstaller-poste.ps1") -Annulation -Avant $avant
                    $annulationFaite = ($LASTEXITCODE -eq 0)
                } catch {
                    $annulationFaite = $false
                }
                if ($annulationFaite) {
                    Write-Host "Ce qui avait ete pose est retire. La configuration et les cles restent pour la reprise."
                } else {
                    $consigneFinale = "L'annulation n'est pas complete : double-cliquer sur Desinstaller, dans ce dossier."
                }
            }
        }
    }
    if ($codeFinal -ne 0) {
        Write-Host ""
        Write-Host "=================================================================="
        if ($messageAffiche -match ".") {
            Write-Host "L'installation s'est arretee :"
            Write-Host $messageAffiche
            Write-Host ""
        }
        Write-Host $consigneFinale
        Write-Host "Si l'arret se repete, envoyer au support ce fichier : $cheminDuJournal"
    }
    Consigner "FIN" @{ code = $codeFinal; duree_s = [int]$chronometre.Elapsed.TotalSeconds }
    # Avant l'attente d'une touche : une fenetre restee ouverte ne doit pas empecher de relancer.
    if ($verrouTenu) { $verrou.ReleaseMutex() }
    if (-not $SansPause) {
        Read-Host "Appuyer sur Entree pour fermer cette fenetre" | Out-Null
    }
}
exit $codeFinal
