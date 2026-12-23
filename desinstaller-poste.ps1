<#
    Retire d'un PC ce que l'installation d'un poste nu y a pose (C3-T3e e2). Lance par
    Desinstaller.cmd, au double-clic : celui-ci demande l'autorisation d'administrateur, puis
    execute ce script. installer-poste.ps1 l'appelle aussi, avec -Annulation, quand une premiere
    installation echoue.

    Dans l'ordre : les taches planifiees (desinstaller-demarrage.ps1), la regle de pare-feu,
    l'autorite du magasin du PC (par son empreinte, jamais par son nom), les deux fichiers de
    "Pour la tablette", le Python embarque, le temoin d'installation inachevee. Chaque absence est
    un succes : le script se rejoue sans dommage.

    Ce qu'il ne touche JAMAIS : le dossier de l'application, ou restent les bilans, la
    configuration, les cles et l'autorite ; un dossier des bilans range ailleurs ; les tablettes,
    d'ou l'autorite se retire a la main.

    Avant tout effet, il refuse : une installation ou une desinstallation en cours, un
    planificateur de taches muet, une installation en service dans un autre dossier, un programme
    du Python embarque qui tourne et qui n'est pas le serveur de la tache de ce dossier.

    -Annulation -Avant <etat> : reserve a installer-poste.ps1. Les quatre premiers retraits
    seulement, seulement ceux que cette installation a pu poser, et seulement de ce que le PC ne
    portait pas avant elle. Le Python et le temoin restent pour la reprise.

    -Confirme (repond a la question) et -SansPause : reserves a la console et aux tests, jamais
    passes par Desinstaller.cmd.
#>

param(
    [switch]$Confirme,
    [switch]$SansPause,
    [switch]$Annulation,
    [hashtable]$Avant
)

#Requires -RunAsAdministrator

# AVANT toute commande, comme installer-poste.ps1 : un module du profil de la session
# s'executerait sinon en administrateur.
$env:PSModulePath = "$PSHOME\Modules"
$ErrorActionPreference = "Stop"

$racine = $PSScriptRoot
if (-not $racine) {
    throw "Emplacement du script inconnu : lancer Desinstaller.cmd depuis le dossier de l'installation."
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

# --- Les cibles ------------------------------------------------------------
#
# La liste est fermee : rien d'autre n'est efface. Les dossiers de Windows sont demandes a
# Windows, pas aux variables d'environnement, que la session peut changer.

$nomDeLaRegle = "Bilan posturologique"
$magasin = "Cert:\LocalMachine\Root"
$temoin = Join-Path $racine "installation.en-cours"
$dossierBilan = Join-Path ([Environment]::GetFolderPath("ProgramFiles")) "BilanPosturo"
$pourLaTablette = Join-Path ([Environment]::GetFolderPath("CommonDesktopDirectory")) "Pour la tablette"
# Le sujet de toute autorite du bilan, le meme chez tous les cabinets : il ne suffit jamais a
# retirer une racine, mais il est exige en plus de l'empreinte.
$sujetDeLAutorite = "*CN=Autorite Bilan Posturologique*"
# La fin de la ligne de commande du serveur que la tache de ce dossier lance.
$serveurAttendu = '"' + (Join-Path $racine "serveur\serveur.py") + '"'

# Les processus dont l'executable est sous le dossier du Python embarque, et eux seuls.
function Lire-ProcessusDuPython {
    $prefixe = $dossierBilan + "\"
    Get-CimInstance -ClassName Win32_Process -ErrorAction Stop | Where-Object {
        "$($_.ExecutablePath)".StartsWith($prefixe, [System.StringComparison]::OrdinalIgnoreCase) }
}

$etapeDuRetrait = 0
$codeFinal = 1
$autoritesRestantes = 0
$verrou = $null
$verrouTenu = $false

try {
    # Sans l'etat d'avant, rien ne dirait ce qu'il faut garder.
    if ($Annulation -and ($null -eq $Avant -or -not $Avant.ContainsKey("Regle") -or
            -not $Avant.ContainsKey("Empreintes") -or -not $Avant.ContainsKey("Tablette") -or
            -not $Avant.ContainsKey("Pose"))) {
        throw "-Annulation est reserve a installer-poste.ps1. Rien n'a ete touche."
    }

    # Le verrou d'installer-poste.ps1. Appele par lui, ce script tourne sur le meme fil : Windows
    # lui accorde une seconde prise du verrou deja tenu, rendue ci-dessous une seule fois. Lance
    # seul pendant une installation, il est refuse.
    $verrou = New-Object System.Threading.Mutex -ArgumentList $false, "Global\BilanPosturo-installation"
    try { $verrouTenu = $verrou.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $verrouTenu = $true }
    if (-not $verrouTenu) {
        $etatDuJournal.Actif = $false
        throw "Une installation ou une desinstallation est deja en cours sur ce PC, dans une autre fenetre : la terminer ou la fermer avant de relancer. Rien n'a ete touche."
    }

    if ($PSVersionTable.PSVersion.Major -ne 5 -or $PSVersionTable.PSVersion.Minor -ne 1 -or
            -not [Environment]::Is64BitProcess) {
        throw "Windows PowerShell 5.1 en 64 bits est requis : lancer Desinstaller.cmd au double-clic. Rien n'a ete touche."
    }

    # Une panne n'est pas une absence : lu "aucune tache", un planificateur muet ferait retirer
    # l'autorite et la regle d'un cabinet dont le serveur tourne encore.
    try {
        $tachesDuPc = @(Get-ScheduledTask -TaskName "BilanPosturo*" -ErrorAction Stop)
    } catch {
        throw "Le planificateur de taches de Windows ne repond pas : redemarrer le PC, puis relancer. Rien n'a ete touche."
    }
    foreach ($tache in @($tachesDuPc | Where-Object { @("BilanPosturo", "BilanPosturo-MiseAJour") -contains $_.TaskName })) {
        $dossierDeLaTache = "$($tache.Actions[0].WorkingDirectory)".Trim('"').TrimEnd('\')
        if ($dossierDeLaTache -ne $racine.TrimEnd('\')) {
            throw "Une autre installation est en place sur ce PC (tache planifiee $($tache.TaskName)) : lancer Desinstaller depuis son dossier ; s'il n'y en a pas, appeler le support. Rien n'a ete touche."
        }
    }
    if (-not (Test-Path -LiteralPath (Join-Path $racine "desinstaller-demarrage.ps1"))) {
        throw "Il manque desinstaller-demarrage.ps1 : extraire de nouveau tout le paquet. Rien n'a ete touche."
    }

    $poursuivre = $true
    if ($Annulation) {
        Write-Host "Annulation : seul ce que cette installation a pose est retire."
    } else {
        Write-Host "Desinstallation du bilan posturologique de ce PC."
        Write-Host ""
        Write-Host "Seront retires : le demarrage automatique du serveur, la regle de pare-feu, l'autorite"
        Write-Host "du cabinet dans le magasin de ce PC, les fichiers de 'Pour la tablette' et le Python"
        Write-Host "embarque."
        Write-Host "Resteront : ce dossier, avec les bilans, la configuration et les cles ; un dossier des"
        Write-Host "bilans range ailleurs ; l'autorite installee sur chaque tablette."
        Write-Host ""
        Write-Host "Le serveur ne repondra plus : ne pas le faire pendant une consultation."
        Write-Host "Verifier d'abord sur la tablette qu'aucun bilan n'attend l'envoi."
        if (-not $Confirme) {
            # "desinstaller" avec son accent est accepte aussi.
            $reponse = "$(Read-Host 'Taper desinstaller pour continuer')".Trim().ToLowerInvariant().Replace([string][char]0xE9, 'e')
            if ($reponse -ne "desinstaller") {
                Write-Host "Desinstallation abandonnee : rien n'a ete touche."
                $poursuivre = $false
                $codeFinal = 0
            }
        }
    }

    if ($poursuivre) {
        # --- Avant tout effet : rien d'autre que le serveur ne tourne ---------
        #
        # La tache de CE dossier va arreter son serveur : lui seul peut vivre encore. Une mise a
        # jour, une reprise ou un serveur lance a la main, d'ici ou d'un autre dossier : on refuse,
        # on ne les tue pas. L'annulation, elle, n'arrete aucun processus.
        $duServeur = @()
        if (-not $Annulation) {
            $tacheEnMarche = @(Get-ScheduledTask -TaskName "BilanPosturo*" -ErrorAction Stop | Where-Object {
                    $_.TaskName -eq "BilanPosturo" -and "$($_.State)" -eq "Running" -and
                    "$($_.Actions[0].WorkingDirectory)".Trim('"').TrimEnd('\') -eq $racine.TrimEnd('\') }).Count -gt 0
            $processusVus = @(Lire-ProcessusDuPython)
            $duServeur = @($processusVus | Where-Object { $tacheEnMarche -and $_.Name -eq "pythonw.exe" -and
                    "$($_.CommandLine)".TrimEnd().EndsWith($serveurAttendu, [System.StringComparison]::OrdinalIgnoreCase) } |
                ForEach-Object { $_.ProcessId })
            if (@($processusVus | Where-Object { $duServeur -notcontains $_.ProcessId }).Count -gt 0) {
                throw "Un programme du bilan tourne encore sur ce PC (mise a jour, reprise, ou serveur lance a la main) : le laisser finir ou fermer sa fenetre (a defaut, redemarrer le PC), puis relancer. Rien n'a ete touche."
            }
        }

        # --- 1. Les taches planifiees ----------------------------------------
        $etapeDuRetrait = 1
        if (-not $Annulation -or $Avant.Pose.Demarrage) {
            $global:LASTEXITCODE = 0
            # 6>$null : ses Write-Host parlent d'un PC qui garde son Python (demarrage manuel,
            # regle a retirer a la main). Avertissements et erreurs restent a l'ecran.
            & (Join-Path $racine "desinstaller-demarrage.ps1") 6>$null
            if ($LASTEXITCODE -ne 0) {
                throw "Le demarrage automatique n'a pas ete retire (motif ci-dessus) : rien d'autre n'a ete touche."
            }
            # desinstaller-demarrage.ps1 tait les erreurs du planificateur : l'absence est relue.
            if (@(Get-ScheduledTask -TaskName "BilanPosturo*" -ErrorAction Stop).Count -gt 0) {
                throw "Une tache planifiee du bilan est encore en place (le serveur a pu etre arrete) : rien d'autre n'a ete touche."
            }
            Write-Host "Demarrage automatique retire."
        }
        Write-Host "(La suite se fait d'elle-meme : ne rien taper.)"
        Consigner "RETRAIT" @{ etape = 1 }

        # --- 2. La regle de pare-feu -----------------------------------------
        $etapeDuRetrait = 2
        if (-not $Annulation -or ($Avant.Pose.Demarrage -and -not $Avant.Regle)) {
            # Avec le joker, une absence ne leve rien ; une lecture en echec, si.
            $regles = @(Get-NetFirewallRule -DisplayName "$nomDeLaRegle*" -ErrorAction Stop |
                Where-Object { $_.DisplayName -eq $nomDeLaRegle })
            if ($regles.Count -gt 0) {
                $regles | Remove-NetFirewallRule -ErrorAction Stop
                Write-Host "Regle de pare-feu retiree."
            }
        }
        Consigner "RETRAIT" @{ etape = 2 }

        # --- 3. L'autorite dans le magasin du PC ------------------------------
        #
        # Par l'empreinte d'autorite.crt, jamais par le sujet : il est le meme chez tous les
        # cabinets. Le sujet est exige EN PLUS : un autorite.crt remplace par le certificat d'une
        # autre racine ne doit pas la faire retirer.
        $etapeDuRetrait = 3
        $empreinte = ""
        $sujet = ""
        try {
            $certificat = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2 -ArgumentList (Join-Path $racine "autorite.crt")
            $empreinte = $certificat.Thumbprint
            $sujet = $certificat.Subject
        } catch {
            $empreinte = ""
            $sujet = ""
        }
        $autoriteReconnue = $empreinte -and $sujet -like $sujetDeLAutorite
        if (-not $autoriteReconnue) {
            if ($empreinte -and -not $Annulation) {
                Write-Warning "autorite.crt n'est pas l'autorite du bilan : le certificat qu'il designe n'est pas retire du magasin de ce PC."
            }
        } elseif (-not $Annulation -or ($Avant.Pose.Magasin -and @($Avant.Empreintes) -notcontains $empreinte)) {
            $autoriteDuMagasin = Join-Path $magasin $empreinte
            if (Test-Path -LiteralPath $autoriteDuMagasin) {
                Remove-Item -LiteralPath $autoriteDuMagasin -Force
                Write-Host "Autorite du cabinet retiree du magasin de ce PC."
            }
            # Relue : c'est la presence qui compte, pas le silence de la suppression.
            if (Test-Path -LiteralPath $autoriteDuMagasin) {
                throw "L'autorite du cabinet est encore dans le magasin de ce PC."
            }
        }
        # Une autorite refaite, un autre dossier, un autorite.crt disparu : celles qui restent sont
        # comptees et annoncees, jamais retirees par leur nom. Au journal, code = leur nombre.
        $faitsDeLAutorite = @{ etape = 3 }
        if (-not $Annulation) {
            $autoritesRestantes = @(Get-ChildItem -Path $magasin | Where-Object { $_.Subject -like $sujetDeLAutorite }).Count
            if ($autoritesRestantes -gt 0) {
                $faitsDeLAutorite.code = $autoritesRestantes
                Write-Warning "Il reste $autoritesRestantes autorite(s) du bilan dans le magasin de ce PC : appeler le support."
            }
        }
        Consigner "RETRAIT" $faitsDeLAutorite

        # --- 4. "Pour la tablette" --------------------------------------------
        $etapeDuRetrait = 4
        if ((-not $Annulation -or $Avant.Pose.Tablette) -and (Test-Path -LiteralPath $pourLaTablette)) {
            if ((Get-Item -LiteralPath $pourLaTablette -Force).Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
                # Un lien a cet endroit ferait effacer ailleurs, jusque dans ce dossier-ci.
                Write-Warning "'Pour la tablette' est un lien : rien n'y est retire."
            } elseif (-not $autoriteReconnue) {
                # Sans autorite.crt du bilan dans ce dossier, la copie est peut-etre le dernier
                # exemplaire, celui qu'il faudra remettre.
                Write-Warning "'Pour la tablette' est conservee : sa copie d'autorite.crt est peut-etre la derniere."
            } else {
                foreach ($nom in @("autorite.crt", "Installer sur la tablette.txt")) {
                    $fichierDeLaTablette = Join-Path $pourLaTablette $nom
                    if (-not ($Annulation -and @($Avant.Tablette) -contains $nom) -and
                            (Test-Path -LiteralPath $fichierDeLaTablette -PathType Leaf)) {
                        Remove-Item -LiteralPath $fichierDeLaTablette -Force
                    }
                }
                # Le dossier seulement s'il est vide : un fichier ajoute par quelqu'un y reste.
                if (-not ($Annulation -and @($Avant.Tablette) -contains ".") -and
                        @(Get-ChildItem -LiteralPath $pourLaTablette -Force).Count -eq 0) {
                    Remove-Item -LiteralPath $pourLaTablette -Force
                }
            }
        }
        Consigner "RETRAIT" @{ etape = 4 }

        if (-not $Annulation) {
            # --- 5. Le Python embarque ----------------------------------------
            $etapeDuRetrait = 5
            # La tache arretee, son processus met un instant a finir : on lui laisse 15 secondes.
            $limite = (Get-Date).AddSeconds(15)
            while ((Get-Date) -lt $limite -and @(Lire-ProcessusDuPython).Count -gt 0) {
                Start-Sleep -Milliseconds 500
            }
            $restants = @(Lire-ProcessusDuPython)
            # Apparu depuis le controle : une mise a jour ou une reprise, qu'on ne coupe pas.
            if (@($restants | Where-Object { $duServeur -notcontains $_.ProcessId }).Count -gt 0) {
                throw "Un programme du bilan s'est lance pendant le retrait : il n'est pas arrete. Le laisser finir, puis relancer Desinstaller."
            }
            foreach ($processus in $restants) {
                Stop-Process -Id $processus.ProcessId -Force -ErrorAction SilentlyContinue
            }
            if (Test-Path -LiteralPath $dossierBilan) {
                # Les restes ".partiel" d'abord.
                $nomsDuPython = @(Get-ChildItem -LiteralPath $dossierBilan -Directory -Force | Where-Object {
                        $_.Name -cmatch '^python-[0-9]+\.[0-9]+\.[0-9]+(\.partiel)?\z' -and
                        -not ($_.Attributes -band [System.IO.FileAttributes]::ReparsePoint) } |
                    Sort-Object { -not $_.Name.EndsWith(".partiel") } | ForEach-Object { $_.Name })
                foreach ($nomDuPython in $nomsDuPython) {
                    # Sous le nom ".partiel" d'abord : une suppression interrompue ne laisse jamais
                    # un Python incomplet sous son vrai nom, que preparer-poste.ps1 reutiliserait.
                    $sousSonNom = Join-Path $dossierBilan $nomDuPython
                    $dossierPartiel = $sousSonNom
                    if (-not $nomDuPython.EndsWith(".partiel")) { $dossierPartiel = $sousSonNom + ".partiel" }
                    # Vingt essais : un antivirus garde un instant un fichier qu'il vient de lire.
                    for ($essai = 1; $essai -le 20; $essai++) {
                        try {
                            if ($sousSonNom -ne $dossierPartiel -and (Test-Path -LiteralPath $sousSonNom)) {
                                Rename-Item -LiteralPath $sousSonNom -NewName ($nomDuPython + ".partiel")
                            }
                            if (Test-Path -LiteralPath $dossierPartiel) {
                                Remove-Item -LiteralPath $dossierPartiel -Recurse -Force
                            }
                            break
                        } catch {
                            if ($essai -eq 20) {
                                throw "Un fichier du Python embarque est encore tenu (antivirus ?) : redemarrer le PC, puis relancer Desinstaller."
                            }
                            Start-Sleep -Milliseconds 500
                        }
                    }
                }
                if (@(Get-ChildItem -LiteralPath $dossierBilan -Force).Count -eq 0) {
                    Remove-Item -LiteralPath $dossierBilan -Force
                } else {
                    Write-Warning "$dossierBilan contient autre chose que le Python embarque : il est conserve."
                }
            }
            Consigner "RETRAIT" @{ etape = 5 }

            # --- 6. Le temoin d'installation inachevee ------------------------
            $etapeDuRetrait = 6
            if (Test-Path -LiteralPath $temoin) { Remove-Item -LiteralPath $temoin -Force }
            Consigner "RETRAIT" @{ etape = 6 }

            Write-Host ""
            Write-Host "=================================================================="
            Write-Host "Desinstallation terminee."
            Write-Host "Ce dossier est conserve : il contient encore les bilans, la configuration et les cles."
            Write-Host "Ne pas le supprimer sans avoir mis les bilans a l'abri."
            Write-Host "L'autorite du cabinet reste sur CHAQUE tablette. Pour l'en retirer : Reglages, Securite,"
            Write-Host "Chiffrement et identifiants, Identifiants de confiance, onglet Utilisateur."
            Write-Host "Pour reinstaller : double-cliquer sur Installer. L'autorite reste la meme."
            if ($autoritesRestantes -gt 0) {
                Write-Host "ATTENTION : il reste $autoritesRestantes autorite(s) du bilan dans le magasin de ce PC : appeler le support."
            }
        }
        $codeFinal = 0
    }
} catch {
    $erreurRencontree = $_
    $scriptFautif = "autre"
    if ($erreurRencontree.InvocationInfo.ScriptName) {
        $scriptFautif = [System.IO.Path]::GetFileName($erreurRencontree.InvocationInfo.ScriptName)
    }
    if ($scriptFautif -cnotmatch $formesDuJournal.script) { $scriptFautif = "autre" }
    Consigner "ECHEC" @{
        etape  = $etapeDuRetrait
        script = $scriptFautif
        ligne  = $erreurRencontree.InvocationInfo.ScriptLineNumber
        erreur = $erreurRencontree.Exception.GetType().FullName
        duree_s = [int]$chronometre.Elapsed.TotalSeconds
    }
    # A l'ecran seulement : le message peut nommer un chemin.
    $messageAffiche = $erreurRencontree.Exception.Message
    Write-Host ""
    Write-Host "=================================================================="
    Write-Host "Le retrait s'est arrete :"
    Write-Host $messageAffiche
    Write-Host ""
    if (-not $Annulation) {
        # Un refus porte deja sa consigne.
        if ($etapeDuRetrait -gt 0) { Write-Host "Relancer Desinstaller reprend la ou il s'est arrete." }
        Write-Host "Si l'arret se repete, envoyer au support ce fichier : $cheminDuJournal"
    }
} finally {
    # En annulation, l'installation ecrit sa propre fin et attend sa propre touche.
    if (-not $Annulation) {
        Consigner "FIN" @{ code = $codeFinal; duree_s = [int]$chronometre.Elapsed.TotalSeconds }
    }
    if ($verrouTenu) { $verrou.ReleaseMutex() }
    if (-not $SansPause -and -not $Annulation) {
        Read-Host "Appuyer sur Entree pour fermer cette fenetre" | Out-Null
    }
}
exit $codeFinal
