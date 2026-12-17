# Mise à niveau à distance du cabinet pilote — de `d43350a` à `main`

> **Brouillon du 17 décembre 2026 — À CORRIGER** (revue `docs/revues/C1-T4b-fiche.md` :
> 7 majeurs, 9 mineurs). Ne pas jouer avant la version corrigée et gelée sur un SHA.

Fiche d'exécution de **C1-T4b** : faire passer le PC et la tablette du cabinet
pilote de la version installée fin août (`d43350a`, étiquette
`production-cabinet-01`, fiche `docs/production/cabinet-01.md`) à `main`, **à
distance**, selon les décisions D-P1 à D-P7 du 15 décembre 2026
(`docs/ROADMAP.md:466-487`).

**Rédigée le 17 décembre 2026, jamais encore déroulée.** Elle se répète d'abord
en entier sur une VM (§12) ; ce que la répétition contredit se corrige ici avant
le jour J.

**Qui fait quoi.** Baptiste pilote depuis son poste, par *Assistance rapide*
(D-P1). La praticienne ouvre la séance, clique « Oui » aux demandes
d'autorisation de Windows, tape elle-même tout mot de passe, et manipule la
tablette, guidée au téléphone : Assistance rapide ne montre que le PC.

**Conventions.** Les commandes sont pour Windows PowerShell 5.1 (la console
livrée avec Windows), sauf mention « cmd ». « Console » = PowerShell ouverte
normalement ; « console admin » = PowerShell ouverte par clic droit, *Exécuter
en tant qu'administrateur*. Les renvois `fichier:ligne` désignent le code de
`main` au 17 décembre 2026, sauf préfixe `d43350a:`.

---

## Points à confirmer

Ce que le code ne dit pas, ou qui suppose un fait du cabinet que personne n'a
encore constaté. Chacun porte la section qui en dépend.

| # | Point | Dépend | Comment le lever |
|---|---|---|---|
| P1 | **Assistance rapide côté aidant depuis un Mac.** L'application d'aide est à notre connaissance une application Windows, et exige un compte Microsoft côté aidant. Si le Mac ne peut pas aider, l'aidant tourne dans une VM Windows du Mac. | tout | Répétition §12, première ligne du tableau |
| P2 | **Clavier et presse-papiers à travers Assistance rapide.** Les touches d'un clavier Mac pilotant un Windows AZERTY peuvent rendre faux `\`, `|`, `"`, les accents et les guillemets « ». Un copier-coller entre les deux machines n'est pas garanti. Parade proposée : ouvrir **cette fiche sur le PC du cabinet** (page du dépôt public dans son navigateur) et copier-coller les commandes *sur le PC*, sans traverser la liaison. | §1 à §8 | §12 |
| P3 | **Écran de Baptiste pendant une demande d'autorisation (UAC).** Elle s'affiche sur le bureau sécurisé de Windows, que l'aidant ne voit en principe pas : c'est la praticienne qui clique « Oui ». Si son compte n'est pas administrateur, Windows lui demande en plus le mot de passe d'un administrateur : qui le connaît ? | §4, §7.2 | §1.2 ; §12 |
| P4 | **Emplacement de l'installation actuelle.** `d43350a:docs/LISEZMOI.txt:12-13` conseillait `C:\BilanPosturo` ; rien ne prouve que c'est là. Hors de la racine d'un disque (Bureau, Documents, Téléchargements, OneDrive), l'installateur refuse (`serveur/installation.py:617-630`) : variante B du §5. | §2, §5 | §1.3 |
| P5 | **Comment le serveur est lancé aujourd'hui** : console tapée chaque matin (`d43350a:docs/LISEZMOI.txt:53-59`), double-clic sur `demarrer-serveur.bat`, raccourci dans le dossier *Démarrage* ? | §2.1, §7.4, §10b | §1.3 |
| P6 | **Le Python actuel.** `d43350a:docs/LISEZMOI.txt:21` faisait taper `python3`, qui sous Windows est souvent l'alias du Microsoft Store : le serveur tourne peut-être sur un Python du Store, refusé lui aussi sous SYSTEM (`serveur/installation.py:593-594`). | §4, §10b | §1.5 |
| P7 | **Édition de Windows et chiffrement.** Famille ou Pro ; BitLocker ou *Chiffrement de l'appareil* ; et, sur Famille, la présence même de `Get-BitLockerVolume`, que l'installateur appelle (`installer-demarrage.ps1:170`) : absent, il conclut « non verifiable » et refuse sans dérogation (`:178-181`). La décision D-P3 (dérogation ou passage à Pro) et l'**accord écrit** de la praticienne se prennent **avant** le jour J. Activer BitLocker le jour J n'est pas conseillé : à faire dans une séance antérieure, clé de récupération gardée par la praticienne seule (`docs/recette-installation.md:59-64`). Que l'installateur voie « chiffre » pendant un chiffrement en cours n'est pas vérifié. | §1.10, §7 | avant J ; §12 |
| P8 | **La tablette** : modèle, système, navigateur et sa version ; et surtout si « Choisir le dossier… » y fonctionne. Le choix de dossier n'existe que dans un navigateur Chromium **qui offre `showDirectoryPicker`** (`d43350a:formulaire/script.js:770-772`) ; sinon le PDF part dans les téléchargements et la seconde moitié de D-P4 n'a pas d'objet. | §3.1, §10b | §3.1 |
| P9 | **D-P4 tel qu'il est écrit ne suffit pas** si la tablette se sert du choix de dossier. Revenue à `d43350a` sur une base IndexedDB passée en version 2, « Choisir le dossier… » échoue (« Le dossier n'a pas pu être enregistré. », `d43350a:formulaire/script.js:812-833`, `docs/ROADMAP.md:448-457`) : on ne peut pas « choisir de nouveau » sans supprimer la base. Le §10b propose d'**effacer les données du site** dans le navigateur, consigne sans code. **Décision à prendre**, mesure sur la VM ensuite. | §10b | décision de Baptiste ; §12 |
| P10 | **La voie du paquet jusqu'au PC.** Assistance rapide ne transfère pas de fichier. Proposé : un lien de téléchargement (stockage en ligne de Baptiste), envoyé par courriel à la praticienne et ouvert sur le PC ; à défaut, une clé USB postée. L'intégrité se juge par l'empreinte SHA-256 de l'archive (§0.2, §5.1), puisque le paquet n'est pas signé (C5 : clé non générée, D-P5). | §0.2, §5.1 | choix de Baptiste |
| P11 | **Le mot de passe actuel** : la praticienne doit le connaître pour le retaper au §6. Sinon, elle en choisit un nouveau, qu'il faudra ressaisir sur la tablette. | §6 | demander avant J |
| P12 | **`dossier_pdf`** : relatif (`bilans`, sous l'installation) ou absolu ; sur un lecteur réseau (refusé : `serveur/installation.py:472-487`) ou sous `formulaire\` (refusé au démarrage : `serveur/serveur.py:4053-4085`). | §2, §5, §7 | §1.7 |
| P13 | **Le logo.** `d43350a` affiche `images/favicon.jpeg` (`d43350a:formulaire/index.html:61`) : c'est le défaut de `cabinet.logo` (`serveur/serveur.py:596`), aucun fichier à poser. Si la praticienne veut un autre logo, il se prépare à part (`docs/configuration.md:170-187`). Avec le logo par défaut, la « preuve d'inertie de la fiche de secours à 760 px avec le vrai logo » (`docs/production/cabinet-01.md:87-88`) est déjà celle de C2-T2, faite avec le logo par défaut ; avec un autre logo, elle se refait sur le Mac, hors séance. | §0.3, §8.5 | demander avant J |
| P14 | **Le réseau du PC classé « Privé ».** La règle de pare-feu posée par l'installateur ne vaut que pour le profil privé (`installer-demarrage.ps1:366-379`). | §1.9 | §1.9 |
| P15 | **Architecture du PC** (x64 ou ARM64) et **installateur Python** : 3.13 est la version récente testée par la CI (`.github/workflows/tests.yml:20-21`, avec 3.9) ; le paquet d'installation « Windows installer (64-bit) » de la dernière 3.13 est supposé encore proposé par python.org. | §4 | §1.1 ; vérifier sur python.org avant J |
| P16 | **Espace disque nécessaire** : la règle « deux fois le dossier, plus 1 Go » du §1.6 est une estimation, pas une mesure. | §1.6 | §12 |
| P17 | **Contrat de sous-traitance.** Une séance à distance sur un PC qui porte des bilans est un accès de prestataire ; D-P1 prévoit de nommer l'outil à l'annexe 2 du contrat de C0-T2, dont les modèles attendent la relecture d'un conseil. À signer avant J ? | avant J | décision de Baptiste |
| P18 | **La branche `maintenance-cabinet-01`** suit-elle l'étiquette après la semaine de bilans (§11.2) ? C'est la logique de `docs/production/cabinet-01.md:58-66`, mais elle n'est écrite nulle part. | §11 | décision de Baptiste |

---

## Règles de la séance

1. **Aucun mot de passe ne passe par Baptiste.** La praticienne tape le sien
   (§6, fenêtres d'identification du navigateur, §8.6). Baptiste annonce « je
   lâche le clavier » et ne touche plus à rien jusqu'à ce qu'elle ait fini.
2. **Aucune donnée de patient à l'écran.** Ne jamais afficher `config.json` en
   entier (il porte l'empreinte du mot de passe) : seulement les clés nommées
   ci-dessous. Ne jamais ouvrir `journal.log` (nominatif) ni lister le dossier
   des bilans autrement que par le filtre `*Essai*` du §8.5.
3. **Les données du cabinet ne se touchent pas** : `config.json` (sauf par
   `--config`, §6), `cle.pem`, `certificat.pem`, `autorite.crt`,
   `autorite-cle.pem`, `journal.log*`, et le dossier des bilans. Le paquet n'en
   contient aucune (`outils/faire-paquet.sh:2-4`) et la pose ne supprime rien
   (§5).
4. **Chaque nouvelle console** reçoit d'abord le bloc de variables du §1.0.
5. **Toute sortie inattendue arrête la séance** à l'étape en cours. On ne
   répare pas en improvisant : soit le cas est prévu ici, soit on revient en
   arrière (§10) et on comprend sur la VM.

## Déroulé du jour J

| Ordre | Étape | Section | Qui |
|---|---|---|---|
| — | Avant J : paquet, transmission, identité, chiffrement, répétition | §0, §12 | Baptiste |
| 1 | Ouverture de la séance, variables | §1.0 | praticienne, puis Baptiste |
| 2 | Constats, lecture seule | §1 | Baptiste |
| 3 | La tablette avant : rien en cours, rien d'égaré | §3.1 | praticienne, au téléphone |
| 4 | Arrêt de l'ancien serveur, sauvegarde | §2 | Baptiste |
| 5 | Python pour tous les utilisateurs | §4 | Baptiste ; « Oui » de la praticienne |
| 6 | Pose du nouveau code | §5 | Baptiste |
| 7 | Bloc `cabinet` et mot de passe | §6 | la praticienne pour le mot de passe |
| 8 | Un démarrage en console, puis l'installateur | §7 | Baptiste ; « Oui » de la praticienne |
| 9 | Vérifications du PC | §8.1 à §8.3 | Baptiste |
| 10 | **Le favori de secours, posé et ouvert** (D-P6), avant tout bilan réel | §3.2 | praticienne, au téléphone |
| 11 | Le formulaire, deux exports d'essai | §8.4 à §8.6 | praticienne |
| 12 | Ce qui change, la purge des journaux, le retour arrière | §9, §10 | Baptiste |
| 13 | Redémarrage du PC (conseillé) | §8.7 | praticienne |

D-P7 : un jour **sans consultation le lendemain**, pour avoir le temps d'un
retour arrière.

---

## 0. Avant le jour J (Baptiste)

### 0.1 Le commit livré

Sur le Mac, dans le dépôt :

```sh
git switch main && git pull --ff-only
git status --porcelain          # doit être vide
env -u GITHUB_TOKEN gh run list --branch main --limit 1
git rev-parse HEAD              # le SHA livré : le noter
cat formulaire/version.json     # la version livrée : la noter
```

La dernière exécution de CI sur ce SHA doit être `completed success` : lire la
conclusion, pas le code de sortie (`gh run view` rend 0 sur un échec,
CLAUDE.md). Le SHA et la version servent au §5, au §8 et au §11.

### 0.2 Le paquet

Fabriqué dans un bac jetable tiré de Git, jamais depuis l'arbre de travail : la
racine du dépôt porte les données réelles d'un cabinet, et `cp -R formulaire`
emporterait tout fichier non suivi (`outils/faire-paquet.sh:76-85, 115`).

```sh
SHA=$(git rev-parse HEAD)
BAC=$(mktemp -d)
git archive --format=tar "$SHA" | tar -x -C "$BAC"
sh "$BAC/outils/faire-paquet.sh" cabinet-01
ls "$BAC"/BilanPosturo-*.zip
shasum -a 256 "$BAC"/BilanPosturo-*.zip
```

Attendu : « Archive créée : BilanPosturo-AAAA-MM-JJ.zip (client : cabinet-01) »
puis la liste de l'archive (`outils/faire-paquet.sh:199-200`). Le nom porte la
date de fabrication (`:87`) ; l'archive contient un dossier du même nom.

**Ce que le paquet contient** : `demarrer-serveur.bat`,
`installer-demarrage.ps1`, `desinstaller-demarrage.ps1` (convertis en CRLF,
`:95-114`), `formulaire\` et `serveur\` entiers, le schéma du client à la place
de `formulaire\schema.json` (`:115-119`), `LICENSE`, `TIERS.md`,
`LISEZMOI.txt`, `READ-ME-FIRST.txt`, `docs\Mode_emploi.md`,
`docs\USER-GUIDE.md` (`:133-139`). Le script vérifie seize pièces obligatoires,
dont `index-v1.html`, `moteur\rendu.js`, `installation.py` (`:169-188`), et que
le schéma de l'archive est celui du client, à l'octet (`:192-197`).

**Ce qu'il exclut** : `clients\` (seul le schéma de cabinet-01 voyage), tout
logo sous `formulaire\images\cabinet\` (refus, `:81-85`), `.DS_Store`, `._*`,
`__pycache__` (`:142-144`), et toute donnée du cabinet, qui n'est jamais copiée.

Relever aussi les empreintes de quatre fichiers, pour le §5.3 et pour la fiche
de production (§11.3) :

```sh
ZIP=$(ls "$BAC"/BilanPosturo-*.zip); P=$(basename "$ZIP" .zip)
for f in serveur/serveur.py formulaire/index.html formulaire/script.js formulaire/schema.json; do
  printf '%s  %s\n' "$(unzip -p "$ZIP" "$P/$f" | shasum -a 256 | cut -d' ' -f1)" "$f"
done
```

**Transmission (P10, à confirmer).** Déposer l'archive sur un lien de
téléchargement et l'envoyer par courriel à la praticienne, qui l'ouvrira sur le
PC pendant la séance. L'archive ne contient aucune donnée de santé ni secret ;
elle contient le schéma du cabinet, déjà public dans le dépôt. Noter
l'empreinte SHA-256 de l'archive : elle se compare sur le PC (§5.1).

### 0.3 L'identité du cabinet

Les sept champs du bloc `cabinet` sont ceux de `CONFIG_DEFAUT`, dans cet ordre
(`serveur/serveur.py:590-598`, `CLES_CABINET` `:604`) : `nom`, `praticien`,
`adresse`, `courriel`, `telephone`, `logo`, `convention_nommage`. Les valeurs
se relèvent dans le HTML installé : `git show d43350a:formulaire/index.html`,
section `#infos_podo`, quatre `<p>` (`:64-68`).

| Champ | Source | À noter |
|---|---|---|
| `nom` | aucune (usage interne, non affiché, `docs/configuration.md:61`) | le nom du cabinet, ou vide |
| `praticien` | 1er `<p>` | **pivot** : vide, l'export est refusé (`docs/configuration.md:62, 85-90`) |
| `adresse` | 2e `<p>` | |
| `courriel` | 3e `<p>`, **sans** « mail: » | le formulaire remet le préfixe (`formulaire/script.js:1029`) |
| `telephone` | 4e `<p>`, **sans** « tel: » | idem (`:1030`) |
| `logo` | `images/favicon.jpeg` (`d43350a:formulaire/index.html:61`) | garder le défaut (P13) |
| `convention_nommage` | défaut `Bilan_{date}_{patient}` | garder : sortie identique à `d43350a` (`docs/configuration.md:104-107`) |

Les noter **hors du dépôt** : par exemple dans
`outils/atelier/identite-cabinet.json`, ignoré par Git
(`outils/atelier/LISEZMOI.md:39, 163`). Jamais dans cette fiche.

### 0.4 Prévenir la praticienne

Par courriel ou téléphone, quelques jours avant :
- la date, un jour sans consultation le lendemain (D-P7) ;
- avoir le mot de passe du formulaire en tête (P11) ;
- tablette chargée, aucun bilan en cours ce jour-là ;
- si D-P3 conduit à une dérogation : son accord écrit (P7) ;
- l'annonce de la purge des journaux (§9.3), à redire en séance.

### 0.5 La répétition

Toute la fiche, sur une VM portant `d43350a` (§12). Pas de jour J sans elle.

---

## 1. Constats en début de séance (lecture seule)

### 1.0 Ouvrir la séance

La praticienne ouvre *Assistance rapide* (menu Démarrer, taper « Assistance
rapide »), choisit d'obtenir de l'aide, saisit le code donné par Baptiste au
téléphone et accepte le **contrôle total**. Puis elle ouvre, dans le navigateur
du PC, la page de cette fiche sur le dépôt public (P2).

Ouvrir une console (menu Démarrer, taper `PowerShell`), y coller ce bloc, puis
corriger les valeurs entre chevrons au fil des constats :

```powershell
# --- Variables de séance : à recoller dans CHAQUE nouvelle console ---
$racine       = "C:\BilanPosturo"                     # corrigé au 1.3
$port         = 8000                                  # corrigé au 1.7
$paquet       = "BilanPosturo-AAAA-MM-JJ"             # nom de l'archive, sans .zip (§0.2)
$empreinteZip = "<SHA-256 de l'archive, lu sur le Mac>"
$jour         = "AAAAMMJJ"                            # date du jour, écrite à la main
$sauvegarde   = "C:\BilanPosturo-sauvegarde-d43350a-$jour"
$telech       = "C:\Users\<compte>\Downloads"         # téléchargements de la praticienne
$extrait      = "$telech\$paquet-extrait"
$python       = "C:\Program Files\Python313\python.exe"
$pythonw      = "C:\Program Files\Python313\pythonw.exe"
$donnees      = "config.json","cle.pem","certificat.pem","autorite.crt","autorite-cle.pem" |
                ForEach-Object { Join-Path $racine $_ }
```

`$jour` et `$telech` sont écrits à la main, pas calculés : une console admin
ouverte sous un autre compte (P3) n'aurait pas le même profil, et une console
ouverte après minuit pas la même date.

### 1.1 Édition et architecture de Windows

```powershell
Get-CimInstance Win32_OperatingSystem | Format-List Caption, Version, OSArchitecture
$env:PROCESSOR_ARCHITECTURE
```

Attendu : « Microsoft Windows 11 Professionnel » ou « … Famille » ; `AMD64`.
`ARM64` : l'installateur Python du §4 est celui pour ARM64 (P15). L'édition
décide du §1.10 (D-P3).

### 1.2 Le compte de la praticienne

```powershell
whoami /groups | Select-String "S-1-5-32-544"
```

Une ligne : son compte est membre des Administrateurs, elle cliquera « Oui »
aux demandes d'autorisation. Aucune ligne : Windows lui demandera le mot de
passe d'un compte administrateur (P3).

### 1.3 Où est l'installation, comment le serveur est lancé

```powershell
Get-CimInstance Win32_Process -Filter "Name LIKE 'python%'" |
    Format-List ProcessId, ExecutablePath, CommandLine
Get-NetTCPConnection -State Listen -LocalPort 8000 -ErrorAction SilentlyContinue |
    Format-Table LocalAddress, LocalPort, OwningProcess
Get-ChildItem -Path C:\, $env:USERPROFILE -Filter serveur.py -Recurse -Depth 4 -ErrorAction SilentlyContinue |
    Where-Object { $_.Directory.Name -eq "serveur" } | Select-Object FullName
$sh = New-Object -ComObject WScript.Shell
Get-ChildItem ([Environment]::GetFolderPath("Startup")), ([Environment]::GetFolderPath("Desktop")) -Filter *.lnk |
    ForEach-Object { "{0} -> {1} {2}" -f $_.FullName, $sh.CreateShortcut($_.FullName).TargetPath, $sh.CreateShortcut($_.FullName).Arguments }
Get-ScheduledTask | Where-Object TaskName -like "*ilan*"
```

Ce qu'on doit voir :
- un processus `python.exe` dont la ligne de commande contient `serveur.py` :
  noter son `ExecutablePath` (le Python actuel, utile au §10b) ;
- le port 8000 en écoute, tenu par ce processus (sinon le port est autre : §1.7) ;
- un seul dossier `…\serveur\serveur.py` : son parent est la racine. Corriger
  `$racine` ;
- les raccourcis : un lien vers `demarrer-serveur.bat` dans *Démarrage* ou sur
  le Bureau dit comment elle lance le serveur (P5). Noter leurs chemins (§7.4) ;
- **aucune tâche planifiée** : `d43350a` n'en a pas (`git ls-tree -r d43350a
  --name-only` ne liste ni `installer-demarrage.ps1` ni `serveur/installation.py`).
  Une tâche trouvée ici est faite main : la noter, ne pas y toucher, décider.

**Racine à la racine d'un disque** (`C:\BilanPosturo`) : variante A du §5.
**Ailleurs** (Bureau, Documents, Téléchargements, OneDrive) : variante B ;
l'installateur refuserait ce dossier (`serveur/installation.py:617-630`).

### 1.4 La version installée est-elle `d43350a` ?

```powershell
Set-Location $racine
Get-FileHash serveur\serveur.py, formulaire\index.html, formulaire\script.js, formulaire\style.css -Algorithm SHA256 |
    Format-Table Hash, Path -AutoSize
```

Attendu (`docs/production/cabinet-01.md:30-48`, la casse ne compte pas) :

| Fichier | SHA-256 |
|---|---|
| `serveur\serveur.py` | `61c2ffbf2159c88ef5b177ed1de63e46e1f8ac191f98f8a3dfe20d5462422824` |
| `formulaire\index.html` | `9f1d04575394eaa476f3a78a4b51e3320badf65b0fee78bc8f81f0a3e6a461d9` |
| `formulaire\script.js` | `c383037803304134f40ad1c6b3910033b88bd51e8eb4f08376b1cdb980550ca6` |
| `formulaire\style.css` | `0a5e3e9d927bbb174b4a317a45078482e537324cfa58c2004036ea513c6af196` |

Une empreinte différente : autre fichier, ou fins de ligne Windows
(`docs/production/cabinet-01.md:50-56`). **Arrêter et décider** : la suite de
la fiche, et l'analyse du retour arrière de la tablette, supposent `d43350a`.

### 1.5 Les Python présents

```powershell
Get-Command python, python3, py, pythonw -All -ErrorAction SilentlyContinue |
    Format-Table Name, Source -AutoSize
py -0p
```

Lecture des chemins :
- `C:\Users\…\AppData\Local\Programs\Python\Python3xx\` : installé pour
  l'utilisateur seul, **refusé** par l'installateur (D-P2,
  `serveur/installation.py:576-614`) ;
- `…\Microsoft\WindowsApps\…` : l'alias ou le Python du Microsoft Store,
  **refusé** (`:593-594`, P6) ;
- `C:\Program Files\Python3xx\` : déjà installé pour tous ; le §4 peut se
  réduire à la vérification, si `-Verifier` l'accepte (§7.2).

### 1.6 L'espace disque

```powershell
Get-PSDrive C | Format-Table Name, @{n="Libre (Go)"; e={[math]::Round($_.Free/1GB,1)}}
"{0:N0} Mo" -f ((Get-ChildItem $racine -Recurse -File -Force | Measure-Object Length -Sum).Sum / 1MB)
```

Il faut de quoi copier le dossier entier (§2.3), plus Python et le paquet :
compter deux fois la taille du dossier, plus 1 Go (P16). Sinon, arrêter.

### 1.7 La configuration, sans l'empreinte du mot de passe

```powershell
$cfg = Get-Content "$racine\config.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$cfg.PSObject.Properties.Name
"port = {0} ; dossier_pdf = {1}" -f $cfg.port, $cfg.dossier_pdf
```

**Jamais `$cfg` seul, jamais `Get-Content config.json`** : le fichier porte
`mot_de_passe`.

Attendu : les six clés de `d43350a` (`port`, `dossier_pdf`, `utilisateur`,
`mot_de_passe`, `certificat`, `cle_privee` ; `d43350a:serveur/serveur.py:57-64`),
**pas** de `cabinet`. Port vide : 8000. Corriger `$port` s'il diffère.

`dossier_pdf` (P12) :
- `bilans` ou autre chemin relatif : sous `$racine`, il est copié au §2 ;
- chemin absolu local : hors de l'installation, la mise à niveau n'y touche pas ;
- une lettre de lecteur réseau (`Z:\…`) : l'installateur refusera
  (`serveur/installation.py:472-487`) ; il faudra un chemin UNC, à décider ;
- sous `formulaire\` : le nouveau serveur refuserait de démarrer
  (`serveur/serveur.py:4053-4085`) ; à déplacer, à décider.

### 1.8 Les fichiers du certificat

```powershell
Test-Path "$racine\certificat.pem", "$racine\cle.pem", "$racine\autorite.crt", "$racine\autorite-cle.pem"
```

Attendu : quatre `True`. Sans `autorite.crt`, l'installateur ne peut pas juger
`/sante` (`serveur/installation.py:530-533, 857-859`). Sans `autorite-cle.pem`,
le serveur démarre mais ne réémettra pas seul son certificat (C3-T2b) : le
noter.

### 1.9 Le réseau

```powershell
Get-NetConnectionProfile | Format-Table Name, NetworkCategory
Get-NetFirewallRule -DisplayName "Bilan posturologique" -ErrorAction SilentlyContinue |
    Format-Table DisplayName, Enabled, Profile
Get-NetFirewallApplicationFilter | Where-Object Program -like "*python*" | Select-Object Program
ipconfig | Select-String "IPv4"
```

Attendu : réseau `Private` (P14). `Public` : le passer en privé
(Paramètres > Réseau et Internet), avec l'accord de la praticienne, sans quoi
la règle de l'installateur ne servira pas (`installer-demarrage.ps1:366-379`).
Les règles « python » existantes sont celles de l'ancien Python : on n'y
touche pas. L'adresse IPv4 doit être celle que la tablette ouvre (§3.1) ; ne
l'écrire nulle part.

### 1.10 Le chiffrement (console admin)

```powershell
manage-bde -status C:
```

(et le volume de `dossier_pdf` s'il n'est pas sur `C:`). Attendu : protection
activée, volume entièrement chiffré. Sinon, D-P3 : la décision prise avant J
(P7) s'applique au §7.3. Le constat qui fait foi est la ligne `Chiffrement :`
de `-Verifier` (§7.2).

---

## 2. Sauvegarde de l'existant, avant toute modification

### 2.1 Arrêter l'ancien serveur

La praticienne ferme la fenêtre du serveur (titre « Bilan posturologique -
serveur », `d43350a:demarrer-serveur.bat:6`), ou y tape Ctrl+C. Puis :

```powershell
Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue
```

Attendu : rien. Sinon, `Stop-Process -Id <OwningProcess>`, seulement si c'est
le processus relevé au §1.3. **À partir d'ici, la tablette ne dépose plus rien
jusqu'au §7** : aucun bilan.

### 2.2 Les empreintes des données

```powershell
$avant = Get-FileHash $donnees
$avant | Format-Table Hash, Path -AutoSize
```

Une empreinte ne révèle rien du fichier. Elles prouveront au §5.3 que la pose
du code n'a touché à aucune donnée.

### 2.3 La copie

```powershell
robocopy $racine $sauvegarde /E /COPY:DAT /DCOPY:DAT /R:1 /W:1 /NP /NFL /NDL
$LASTEXITCODE
```

Attendu : code de 0 à 7 (1 = fichiers copiés), colonne « Échecs » à 0. Code 8
ou plus : arrêter, rien n'a encore changé.

La copie emporte **tout** : code, `config.json`, clés, `autorite.crt`,
journaux, et `bilans\` si `dossier_pdf` est relatif. Elle reste sur le même
disque du PC, avec les mêmes droits que le dossier d'origine (tous deux
héritent de `C:\`), et **ne quitte jamais le PC** : ni clé USB, ni envoi. On
ne l'ouvre pas.

### 2.4 Vérifier la copie

```powershell
(Get-ChildItem $racine -Recurse -File -Force).Count
(Get-ChildItem $sauvegarde -Recurse -File -Force).Count
Compare-Object $avant.Hash (Get-FileHash ($donnees | ForEach-Object { $_.Replace($racine, $sauvegarde) })).Hash
```

Attendu : deux nombres égaux, et `Compare-Object` muet. Le retour depuis cette
copie est le niveau 2 du §10.

---

## 3. La tablette

### 3.1 Avant la mise à niveau (au téléphone, au début de la séance)

1. **Aucun bilan en cours** : terminer, ou « Nouveau bilan ». Un brouillon de
   `d43350a` se rouvrirait sur le nouveau formulaire sans rien perdre (mesuré :
   `docs/references-visuelles/CONSTAT-2026-11-06-C1-T4a.md:88-92`), mais rien
   ne justifie de le faire traverser la mise à niveau.
2. **La file d'attente.** `d43350a` n'en a pas (`docs/production/cabinet-01.md:24`) :
   un dépôt échoué y est annoncé « Dépôt sur le PC impossible (…) » et le PDF
   ne reste que sur la tablette (`d43350a:formulaire/script.js:207-219`). Il
   n'y a donc **rien à écouler**. Demander seulement : « Avez-vous eu ce
   message ces derniers jours ? » Si oui, ces bilans manquent au PC : les y
   reporter comme elle le fait d'habitude, **avant** la suite.
3. **Relever** (P8) : modèle, navigateur et version, l'adresse qu'elle ouvre
   (favori ou icône), et ce qu'affiche le bouton « Choisir le dossier… » : un
   nom de dossier (`d43350a:formulaire/script.js:875`) ou « Ce navigateur ne
   permet pas de choisir le dossier » (`:814`).

### 3.2 Le favori de secours (D-P6), entre le §7 et le premier bilan réel

**Pourquoi pas avant la mise à niveau du PC.** La fiche de secours
`index-v1.html` n'existe pas dans `d43350a` : `git ls-tree -r d43350a
--name-only formulaire` ne liste que `index.html`. Le serveur d'août
répondrait 404, et D-P6 demande un favori **posé et ouvert**. Le favori se pose
donc une fois le nouveau serveur en marche (§7), et **avant** que la
praticienne ouvre le nouveau formulaire pour un vrai bilan : c'est cela, « avant
la bascule ».

Au téléphone, sur la tablette :
1. ouvrir `https://<adresse habituelle>:<port>/index-v1.html` ; s'identifier si
   le navigateur le demande ;
2. attendu : l'ancien formulaire, en-tête du cabinet rempli (la fiche de
   secours lit l'identité sur le PC comme le nouveau, `formulaire/index-v1.html:383`
   charge le même `script.js`) ;
3. l'ajouter aux favoris (Chrome : menu ⋮, étoile, puis « Modifier ») sous le
   nom **« Formulaire — secours V1 »** (le tiret long est facultatif) ;
4. fermer l'onglet, rouvrir par le favori : la même page s'affiche ;
5. l'export d'essai depuis cette page est au §8.5.

Ce que ce favori protège, et ce qu'il ne protège pas : §10a.

---

## 4. Python pour tous les utilisateurs (D-P2)

La tâche du serveur tournera sous SYSTEM (`installer-demarrage.ps1:229-232`) ;
l'installateur refuse tout Python qu'un compte ordinaire peut modifier
(`serveur/installation.py:576-614`). **Version** : 3.13, la plus récente que la
CI teste (`.github/workflows/tests.yml:20-21`), au-dessus du plancher 3.9.

1. Dans le navigateur du PC : python.org, *Downloads*, *Windows*, la dernière
   3.13, « Windows installer (64-bit) » (ARM64 selon le §1.1). La praticienne
   valide le téléchargement.
2. Lancer l'installateur. **Premier écran** : cocher « Use admin privileges
   when installing py.exe » et « Add python.exe to PATH », puis **« Customize
   installation »** (pas « Install Now », qui installe pour l'utilisateur seul).
3. *Optional Features* : laisser cochés `pip` et `py launcher` ; *Next*.
4. *Advanced Options* : cocher **« Install Python 3.13 for all users »** ; le
   chemin devient `C:\Program Files\Python313`. Vérifier qu'il l'est. *Install*.
5. Demande d'autorisation : la praticienne clique « Oui » (P3).
6. « Setup was successful » ; *Close*.

Vérifier dans une **nouvelle** console admin (le `PATH` d'une console se fige à
son ouverture), après y avoir collé les variables :

```powershell
& $python --version
Test-Path $pythonw
```

Attendu : `Python 3.13.x` et `True`. Sinon : le chemin réel s'affiche dans
`Get-Command python -All` ; corriger `$python` et `$pythonw`, et vérifier qu'il
est sous `C:\Program Files`.

**Ne pas désinstaller l'ancien Python** : le retour arrière (§10b) et les
autres usages du PC peuvent en dépendre ; il ne gêne pas la tâche, qui lance
`$pythonw` par son chemin complet. **Pas de `pip install cryptography`** : le
certificat existant est conservé, et sa réémission est en Python pur
(`serveur/certificat.py`).

---

## 5. Pose du nouveau code

### 5.1 L'archive

La praticienne ouvre le courriel du §0.2 et télécharge l'archive dans
`$telech`. Puis, en console :

```powershell
(Get-FileHash "$telech\$paquet.zip").Hash -eq $empreinteZip
```

Attendu : `True`. `False` : retélécharger ; ne **jamais** installer une
archive dont l'empreinte diffère.

### 5.2 L'extraire

```powershell
Unblock-File "$telech\$paquet.zip"
Expand-Archive "$telech\$paquet.zip" -DestinationPath $extrait
Get-ChildItem "$extrait\$paquet" | Select-Object Name
Get-ChildItem "$extrait\$paquet" -Recurse -Force -Include config.json, *.pem, autorite.crt, "journal.log*", "technique.log*" |
    Select-Object FullName
```

`Unblock-File` retire la marque « provenant d'Internet » avant l'extraction,
qui sinon se propagerait à chaque fichier. Attendu : `docs`, `formulaire`,
`serveur`, `demarrer-serveur.bat`, `desinstaller-demarrage.ps1`,
`installer-demarrage.ps1`, `LICENSE`, `LISEZMOI.txt`, `READ-ME-FIRST.txt`,
`TIERS.md` ; la seconde commande **muette** (aucune donnée dans le paquet).

### 5.3 Variante A — l'installation est à la racine d'un disque (cas attendu)

On recopie le paquet **par-dessus** l'installation. `robocopy` sans `/MIR` ni
`/PURGE` ne supprime rien ; les données du cabinet n'étant pas dans le paquet,
elles ne sont ni remplacées ni effacées. Tout ce que `d43350a` avait sous
`formulaire\` et `serveur\` a son homologue dans le paquet : rien d'ancien ne
reste servi.

```powershell
robocopy "$extrait\$paquet" $racine /E /R:1 /W:1 /NP /NFL /NDL
$LASTEXITCODE
```

Attendu : code de 0 à 7. Puis :

```powershell
Get-Content "$racine\formulaire\version.json"
Test-Path "$racine\formulaire\index-v1.html", "$racine\formulaire\moteur\rendu.js",
          "$racine\formulaire\schema.json", "$racine\serveur\installation.py",
          "$racine\installer-demarrage.ps1"
Get-FileHash "$racine\serveur\serveur.py", "$racine\formulaire\index.html",
             "$racine\formulaire\script.js", "$racine\formulaire\schema.json" | Format-Table Hash, Path -AutoSize
Compare-Object $avant.Hash (Get-FileHash $donnees).Hash
```

Attendu : la version notée au §0.1 ; cinq `True` ; les empreintes du §0.2 ;
`Compare-Object` **muet** (aucune donnée touchée). Sinon : arrêter, §10b.

L'identité écrite dans l'ancien `index.html` disparaît avec lui : le nouveau
`index.html` est une coquille, l'identité vient de `config.json` (§6).

### 5.3 bis Variante B — l'installation est sous le profil de la praticienne

On construit `C:\BilanPosturo` à neuf, et l'ancien dossier reste **intact**.

```powershell
$ancienne = "<racine relevée au 1.3>"
$racine   = "C:\BilanPosturo"
Test-Path $racine                    # doit rendre False
robocopy "$extrait\$paquet" $racine /E /R:1 /W:1 /NP /NFL /NDL
robocopy $ancienne $racine config.json cle.pem certificat.pem autorite.crt autorite-cle.pem "journal.log*" /COPY:DAT /R:1 /W:1 /NP
# seulement si dossier_pdf est relatif (1.7) :
robocopy "$ancienne\bilans" "$racine\bilans" /E /COPY:DAT /R:1 /W:1 /NP /NFL /NDL
$donnees = "config.json","cle.pem","certificat.pem","autorite.crt","autorite-cle.pem" | ForEach-Object { Join-Path $racine $_ }
Compare-Object $avant.Hash (Get-FileHash $donnees).Hash
```

Puis les mêmes vérifications que la variante A. **Corriger `$racine` dans le
bloc de variables** de toute console ouverte ensuite. La tablette garde son
adresse : le certificat est lié à l'IP, pas au dossier. Les raccourcis vers
l'ancien `demarrer-serveur.bat` se neutralisent au §7.4.

---

## 6. Configuration : le bloc `cabinet`

Sans lui, le serveur démarre mais **refuse l'export** (`serveur/serveur.py:4110-4114,
4183-4185` ; `docs/configuration.md:21-31`). Il se saisit **avant**
l'installateur : après lui, `config.json` n'est plus lisible que par SYSTEM et
les administrateurs (`serveur/installation.py:684-698`, `:727-734`).

En console (pas admin) :

```powershell
Set-Location $racine
& $python serveur\serveur.py --config
```

La commande demande l'identifiant, **toujours** le mot de passe, puis les sept
champs (`serveur/serveur.py:982-1013`, `:957-980`) :

| Invite | Qui tape | Réponse |
|---|---|---|
| `Identifiant [cabinet] :` (l'actuel entre crochets) | Baptiste | Entrée : le conserve |
| `Mot de passe :` | **la praticienne** | son mot de passe actuel ; rien ne s'affiche |
| `Confirmation :` | **la praticienne** | le même |
| `nom [] :` | Baptiste | §0.3 |
| `praticien [] :` | Baptiste | §0.3 |
| `adresse [] :` | Baptiste | §0.3 |
| `courriel [] :` | Baptiste | §0.3, sans « mail: » |
| `telephone [] :` | Baptiste | §0.3, sans « tel: » |
| `logo [images/favicon.jpeg] :` | Baptiste | Entrée |
| `convention_nommage [Bilan_{date}_{patient}] :` | Baptiste | Entrée |

Avant `Mot de passe :`, Baptiste dit « je lâche le clavier » ; il ne le
reprend qu'à `nom [] :`. **Retaper le mot de passe actuel** : en choisir un
autre couperait la tablette jusqu'à ce qu'il y soit ressaisi
(`docs/configuration.md:47-51`, P11). Si les accents passent mal au clavier
(P2), c'est la praticienne qui tape aussi les champs d'identité.

Attendu : « Configuration écrite dans config.json (permissions 600). » puis
« Identifiant : … » (`serveur/serveur.py:1012-1013`).
- « Refusé : 8 caractères minimum. » ou « Refusé : les deux saisies
  diffèrent. » (`:991, 994`) : rien n'est écrit ; relancer.
- « AVERTISSEMENT : ce logo sera refusé au démarrage (…) » (`:999-1003`) : le
  champ `logo` a été modifié ; relancer et remettre `images/favicon.jpeg`.
- Ctrl+C à n'importe quelle invite : rien n'est écrit (l'écriture est la
  dernière action, `:1008-1010`).

**Ce que `--config` écrit en plus.** Il réécrit le fichier depuis la
configuration complétée des défauts (`serveur/serveur.py:626-634`, `:1009`) :
`journal_technique: true`, `page_etat: true`, `reemission_automatique: true`,
`conservation_journaux_mois: 6` (`:561-588`) y apparaissent, avec le bloc
`cabinet`. Il n'écrit **ni** `licence_mode` (absent = inactive,
`:574-578`, `docs/configuration.md:270-276`), **ni** `mise_a_jour` (sans
adresse, le client de mise à jour est désactivé : `serveur/maj.py:2492`,
`docs/configuration.md:245-247`). Ces valeurs sont celles qu'il faut au pilote
(D-P5 ; licence inactive) : **rien d'autre n'est à écrire à la main.**

Vérifier, toujours sans l'empreinte :

```powershell
$cfg = Get-Content "$racine\config.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$cfg.PSObject.Properties.Name
$cfg.cabinet | Format-List
"port={0} dossier_pdf={1} journal_technique={2} page_etat={3} reemission={4} conservation={5} licence_mode=[{6}] mise_a_jour=[{7}]" -f `
    $cfg.port, $cfg.dossier_pdf, $cfg.journal_technique, $cfg.page_etat, $cfg.reemission_automatique,
    $cfg.conservation_journaux_mois, $cfg.licence_mode, $cfg.mise_a_jour
```

Attendu : port et `dossier_pdf` inchangés ; `True True True 6` ; `[]` et `[]`.

---

## 7. Démarrage automatique

### 7.1 Un démarrage en console, pour lire la sortie

En console (pas admin) :

```powershell
Set-Location $racine
.\demarrer-serveur.bat $python
```

Le chemin complet est passé exprès : c'est le Python contrôlé, pas celui du
`PATH` (`demarrer-serveur.bat:5-15`). Attendu (`serveur/serveur.py:4175-4190`) :

```
Bilan posturologique — serveur démarré
  sur ce PC     : https://localhost:8000
  tablette      : https://<ip-du-pc>:8000
  version       : 1.1.0
  identifiant   : …
  dépôt des PDF : …
  journal       : …
Ctrl+C pour arrêter.
```

**Aucune** ligne « AVERTISSEMENT : identité du cabinet non configurée »
(`:4183`) ni « AVERTISSEMENT : logo refusé » (`:4187`). Un avertissement sur
l'échéance du certificat est possible : le noter. Les accents peuvent sortir
déformés dans `cmd` : sans conséquence.

Dans Edge, sur le PC : `https://localhost:8000/sante` → `{"etat":"ok"}`
(`:3830`).

Si la sortie est autre :

| Message | Cause | Geste |
|---|---|---|
| « Refus de démarrer : le dossier des bilans (dossier_pdf) se trouve dans le dossier formulaire » (`:4075-4079`) | P12 | arrêter ; déplacer `dossier_pdf`, décision |
| « Refus de démarrer : certificat.pem et cle.pem introuvable. » (`:4147`) | les données ne sont pas dans `$racine` (variante B incomplète) | reprendre le §5.3 bis |
| « Port 8000 indisponible » (`:4162-4164`) | l'ancien serveur tourne encore | §2.1 |
| « Aucun mot de passe défini. » (`:4099`) | `config.json` absent | mauvaise `$racine` |
| une trace Python | défaut | relever la dernière ligne ; §10b |

Puis Ctrl+C : « Arrêt du serveur. » (`:4249`), une touche pour fermer.

### 7.2 Console admin, contrôle à sec

Menu Démarrer, taper `PowerShell`, clic droit, *Exécuter en tant
qu'administrateur* ; la praticienne clique « Oui ». Coller les variables, puis :

```powershell
Set-Location $racine
powershell -NoProfile -ExecutionPolicy Bypass -File .\installer-demarrage.ps1 -Python $pythonw -Verifier
$LASTEXITCODE
```

`-ExecutionPolicy Bypass` ne vaut que pour ce processus : la stratégie par
défaut de Windows interdit les scripts. C'est l'appel même des tests
(`tests/test_scripts_installation.py:2105`). `-Python` désigne le Python
contrôlé plutôt que le premier du `PATH` (`installer-demarrage.ps1:86-99`).
Ne **jamais** passer par « clic droit > Exécuter avec PowerShell » : il
n'élève pas, et la fenêtre se referme sur le message d'erreur
(`docs/essais/C3-T3a-windows.md:67-71`).

Attendu, code `0` (`installer-demarrage.ps1:104-113, 127-131, 183-194`) :

```
Application : C:\BilanPosturo
Python      : C:\Program Files\Python313\pythonw.exe
Port        : 8000
Client de mise a jour : present

Contrôles préalables : acceptés.
Chiffrement : chiffre (volume C:)

Verification seulement : aucune tache planifiee ni regle de pare-feu n'a ete modifiee.
```

Les refus (« REFUS : … », `serveur/installation.py:911`), et leur geste :

| Début du motif | Source | Geste |
|---|---|---|
| « Un compte ordinaire pourrait modifier ce que la tâche SYSTEM exécute » | `installation.py:612-614` | Python de profil : §4 |
| « Ce pythonw.exe est l'alias du Microsoft Store » | `:593-594` | `$pythonw` faux : §4 |
| « pythonw.exe est introuvable à l'emplacement donné » | `:595-596` | corriger `$pythonw` |
| « Le dossier de l'application (…) est sous un dossier que des comptes ordinaires peuvent modifier » | `:617-630` | variante B du §5 |
| « Le dossier des bilans (dossier_pdf) se trouve dans le dossier formulaire » | `:445-447` | P12 |
| « Le dossier des bilans est sur le lecteur … lecteur réseau » | `:484-487` | P12 : chemin UNC |
| « Le port 8000 est tenu par un autre programme » | `:568-570` | l'ancien serveur tourne (`d43350a` n'a pas `/sante`, il ne peut pas se faire reconnaître) : §2.1 |
| « config.json est absent ou illisible » | `:424-425` | mauvaise `$racine` |
| AVERTISSEMENT « L'installation serait REFUSEE : volume C: non chiffre » | `installer-demarrage.ps1:188-189` | D-P3 : §7.3 avec dérogation, ou arrêter |

Aucun refus ne modifie quoi que ce soit (`installer-demarrage.ps1:115-130`).

### 7.3 L'installation

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\installer-demarrage.ps1 -Python $pythonw
$LASTEXITCODE
```

Sous dérogation (D-P3, accord écrit obtenu) :

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\installer-demarrage.ps1 -Python $pythonw -DerogationChiffrement "<motif>"
```

Le motif est une phrase sans rien d'un patient, par exemple « Windows Famille,
accord écrit de la praticienne du AAAA-MM-JJ ». Il est consigné avec la date et
le volume dans `derogation-chiffrement.txt`, à la racine (`:210-216`). Un motif
vide est refusé (`:138-141`).

Attendu, dans l'ordre :

| Ligne | Source |
|---|---|
| « Contrôles préalables : acceptés. », « Chiffrement : … » | `:127-131, 183` |
| « Droits du dossier de l'application posés et relus (N opérations). » | `:224-227` ; `serveur/installation.py:904-906` |
| « Dossier des bilans : inscriptible par SYSTEM. » | `:277` |
| « Tache planifiee « BilanPosturo » enregistree. » | `:311` |
| « Tache planifiee « BilanPosturo-MiseAJour » enregistree (inactive tant qu'aucune adresse n'est configuree). » | `:359` |
| « Regle de pare-feu creee sur le port 8000 (reseau prive). » ou « … deja presente. » | `:366-372` |
| « Demarrage du serveur... » | `:385` |
| « Le serveur répond à /sante, certificat signé par l'autorité du cabinet. » | `:390` ; `serveur/installation.py:897-898` |
| « Le serveur ecoute sur le port 8000 et redemarrera avec le PC. » puis « Adresse a utiliser sur la tablette : https://…:8000 » | `:400-403` |

**L'adresse affichée doit être celle que la tablette ouvre déjà** (§3.1).
Sinon, arrêter : le certificat est lié à l'adresse.

**La tâche de mise à jour** est créée parce que `serveur\maj.py` est dans le
paquet (`:319-361`). Sans adresse de publication, chaque passage s'arrête sur
`DESACTIVEE` et ne se connecte à rien (`serveur/maj.py:2492`) : c'est D-P5,
mises à jour laissées désactivées. Un avertissement « Le dossier mise-a-jour
n'a pas pu etre protege » (`:326-330`) ne bloque pas le serveur : le noter pour
la VM.

En cas d'échec :

| Message | Source | Geste |
|---|---|---|
| « Les droits du dossier de l'application n'ont pas pu etre poses ou relus » | `:225-227` | le motif au-dessus donne, s'il y a lieu, le retour en arrière des droits ; aucune tâche n'est enregistrée |
| « La sonde du dossier des bilans n'a pas rendu de verdict en 30 secondes » | `:269-271` | relancer une fois ; sinon arrêter |
| « Le compte SYSTEM ne peut pas ecrire dans le dossier des bilans » | `:272-276` | P12 |
| AVERTISSEMENT « Le reseau … est classe Public » | `:374-379` | §1.9 |
| AVERTISSEMENT « Le serveur ne repond pas correctement a /sante » | `:391-395` | §7.5 |

### 7.4 Constater, et retirer l'ancien démarrage (console admin)

```powershell
Get-ScheduledTask -TaskName "BilanPosturo*" | Format-Table TaskName, State
(Get-ScheduledTask -TaskName BilanPosturo).Actions | Format-List Execute, Arguments, WorkingDirectory
icacls $racine
icacls "$racine\config.json"
```

Attendu :
- `BilanPosturo` en `Running`, `BilanPosturo-MiseAJour` en `Ready`, **pas** de
  `BilanPosturo-Sonde` ;
- `Execute` = `$pythonw`, `Arguments` = le chemin de `serveur\serveur.py`
  entre guillemets, `WorkingDirectory` = `$racine` (`installer-demarrage.ps1:294-295`) ;
- `icacls $racine` : SYSTEM et Administrateurs en `(F)`, Utilisateurs en
  `(RX)`, ni « Utilisateurs authentifiés » ni « Utilisateurs » avec autre chose ;
  `config.json` : SYSTEM et Administrateurs seulement
  (`docs/recette-installation.md:28-31`).

**L'ancien démarrage** (§1.3, P5) : déplacer dans la sauvegarde, sans le
supprimer, tout raccourci qui lançait `demarrer-serveur.bat` à l'ouverture de
session ou depuis le Bureau :

```powershell
Move-Item "<chemin du raccourci relevé au 1.3>" $sauvegarde
```

Laissé en place, il relancerait chaque matin un second serveur qui
s'arrêterait sur « Port 8000 indisponible » (`serveur/serveur.py:4162-4164`).

### 7.5 Si `/sante` ne répond pas après l'installation

```powershell
Get-Content "$racine\technique.log" -Tail 15 -Encoding UTF8
Stop-ScheduledTask -TaskName BilanPosturo
.\demarrer-serveur.bat $python
```

En console admin, `demarrer-serveur.bat` exige le chemin du Python
(`demarrer-serveur.bat:17-28`). Lire l'erreur, Ctrl+C, puis
`Start-ScheduledTask -TaskName BilanPosturo`. Si la cause n'est pas dans ce
document : §10b.

---

## 8. Vérifications après

### 8.1 `/sante`

Edge sur le PC : `https://localhost:8000/sante` ; la tablette :
`https://<adresse>:8000/sante`. Attendu : `{"etat":"ok"}`, **sans**
identification (la seule route ouverte, CLAUDE.md).

### 8.2 `/etat`

Edge sur le PC : `https://localhost:8000/etat`. Le navigateur demande
l'identifiant et le mot de passe : **la praticienne** les tape. La page porte
(`serveur/serveur.py:2188-2223`) :
- la version (`1.1.0`, ou celle du §0.1) et l'heure de démarrage ;
- l'identité du cabinet renseignée ;
- le certificat : échéance, adresse « conforme » (si « adresse changée », lire
  l'explication de la page, `:2233-2240` : une interface débranchée, ou une
  adresse qui a changé, et alors arrêter) ;
- la licence en mode `inactive` ;
- la mise à jour : « aucune mise à jour enregistrée », puis, après le premier
  passage de la tâche (trois minutes après un démarrage, ou à l'heure),
  « reportee — code : DESACTIVEE », **qui n'est pas une panne**
  (`docs/mise-a-jour.md:255-262`) ;
- les dernières lignes de `technique.log`.

**Contrôle :** aucune adresse IP ni aucun nom de fichier sur la page. S'il en
paraît un, le noter : c'est un défaut à corriger, pas un blocage.

### 8.3 `technique.log`

```powershell
Test-Path "$racine\technique.log"
Get-Content "$racine\technique.log" -Tail 10 -Encoding UTF8
Select-String -Path "$racine\technique.log" -Pattern "DEMARRAGE_REFUSE|LOGO|TLS_REFUSE" | Select-Object -Last 5
```

Attendu : `True` ; une ligne `DEMARRAGE version=1.1.0 port=8000 certificat=…`
(`serveur/serveur.py:4212-4213`) ; la seconde commande muette. Ce fichier ne
contient ni adresse ni nom de patient : il peut circuler.

### 8.4 Le formulaire, sur la tablette

D'abord le favori de secours (§3.2). Puis l'adresse habituelle :
- le message « Chargement du formulaire… » disparaît (`formulaire/index.html:105-107`) ;
  s'il reste : niveau 1, §10a ;
- l'en-tête porte le nom, l'adresse, « mail: … », « tel: … » ;
- le pied de page porte « Bilan posturo — version 1.1.0 »
  (`formulaire/script.js:1369`).

### 8.5 Deux exports d'essai

Patient fictif, « Essai Moteur » depuis le formulaire, « Essai Secours » depuis
le favori. C'est la mesure de C6-T1 dans le navigateur réel du cabinet
(`docs/ROADMAP.md:1437-1441`). Pour chacun :
- message « Bilan … et déposé sur le PC : … » (`formulaire/script.js:455`) ;
- sur la tablette, la première page du PDF : l'en-tête du cabinet et le **même
  logo qu'avant** (`docs/production/cabinet-01.md:84-86`) ;
- sur le PC :

```powershell
$bilans = if ([IO.Path]::IsPathRooted($cfg.dossier_pdf)) { $cfg.dossier_pdf } else { Join-Path $racine $cfg.dossier_pdf }
Get-ChildItem $bilans -Filter "*Essai*" | Format-Table Name, Length, LastWriteTime
```

Le filtre ne montre que les deux fichiers fictifs. La praticienne les supprime
ensuite, ou les garde : ils ne portent aucune donnée réelle.

Si l'en-tête est vide et l'export refusé (« L'identité du cabinet n'est pas
configurée sur le PC », `formulaire/script.js:320`) : §6. Si le logo manque :
ligne `LOGO` de `technique.log` (§8.3) et `docs/configuration.md:189-202`.

### 8.6 Les fichiers servis, à l'octet (A5 de C6-T5)

À jouer sur les fichiers réels avant de clore (`docs/contrats/C6-T5.md:449-453,
590`). En console :

```powershell
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$id = Get-Credential        # la praticienne saisit identifiant et mot de passe
$tmp = Join-Path $env:TEMP "a5.bin"
foreach ($f in "index.html","index-v1.html","style.css","script.js","schema.json","version.json","images/favicon.jpeg") {
    Invoke-WebRequest -UseBasicParsing -Credential $id -Uri "https://localhost:$port/$f" -OutFile $tmp
    $verdict = if ((Get-FileHash $tmp).Hash -eq (Get-FileHash (Join-Path "$racine\formulaire" $f)).Hash) { "identique" } else { "DIFFERENT" }
    "{0,-22} {1}" -f $f, $verdict
}
Invoke-WebRequest -UseBasicParsing -Credential $id -Uri "https://localhost:$port/" -OutFile $tmp
"/                      " + $(if ((Get-FileHash $tmp).Hash -eq (Get-FileHash "$racine\formulaire\index.html").Hash) { "identique" } else { "DIFFERENT" })
Remove-Item $tmp; Remove-Variable id
```

Attendu : huit « identique ». Une erreur de certificat : l'autorité n'est pas
dans le magasin de ce compte (elle y avait été importée à l'installation
d'août) ; sauter ce contrôle et le noter, il n'est pas bloquant.

### 8.7 Redémarrage (conseillé, en fin de séance)

La praticienne choisit **Redémarrer** (pas « Arrêter » : le Démarrage rapide de
Windows peut ne pas tout relancer, `docs/configuration.md:238`). La séance
d'assistance se ferme. **Avant** d'ouvrir sa session, sur la tablette :
`https://<adresse>:8000/sante` → `{"etat":"ok"}` : le serveur part avec le PC,
sans session (`installer-demarrage.ps1:297`). Si elle rouvre une séance :
`technique.log` porte une nouvelle ligne `DEMARRAGE` ; noter une éventuelle
`adresse=changee` passagère (mesure attendue de C3-T2a, CLAUDE.md).

---

## 9. Ce que la praticienne verra changer

### 9.1 Sur la tablette

D'après `docs/references-visuelles/CONSTAT-2026-11-06-C1-T4a.md:186-195` :

| | Ce qu'elle verra |
|---|---|
| E1 | Un pied de page « Bilan posturo — version 1.1.0 » en bas du formulaire ; jamais dans le PDF. |
| E2 | Si un envoi au PC échoue, un bandeau « bilans en attente » et un bouton « Réessayer maintenant ». |
| E3 | L'en-tête du cabinet est lu sur le PC : si le PC ne répond pas, en-tête vide, avertissement, et **export refusé** — la saisie n'est pas perdue. |
| E4 | Si le formulaire ne se charge pas, un message qui renvoie au favori « Formulaire — secours V1 ». |
| E5 | Après un export dont l'envoi échoue : « Envoi au PC différé : … Il partira automatiquement », au lieu de « Dépôt sur le PC impossible ». Le bilan part seul dès que le PC répond. |
| E6 | Un second appui sur « Générer le PDF » pendant un export est ignoré : plus de bilan en double « -2.pdf ». |
| E7 | **Inchangé** : le nom du fichier PDF. |
| N1 | Invisible : la mémoire du navigateur change de format (base en version 2, avec la file d'attente). C'est ce qui rend le retour arrière de la tablette délicat (§10b). |

Le PDF lui-même ne change pas : la mesure n'a trouvé aucun écart dû à la
version (même document, sections 2 à 4).

### 9.2 Sur le PC

- **Plus de fenêtre à laisser ouverte** : le serveur démarre avec le PC, sans
  session, et se relance seul (`docs/LISEZMOI.txt:102-110`). Si la tablette
  affiche « ERR_CONNECTION_REFUSED » : `docs/LISEZMOI.txt:146-157`.
- Le dossier de l'application n'est plus modifiable par son compte (lisible
  toujours) ; le dossier des bilans le reste (`serveur/installation.py:735-738`).
- Un nouveau fichier, `technique.log`, sans aucun nom de patient, qu'elle peut
  envoyer au support.
- Une page `/etat` pour vérifier que tout va bien.
- Le mot de passe ne change pas.

### 9.3 L'annonce de la purge des journaux (D-P7)

À dire en séance : « Le journal des envois est désormais archivé chaque mois
(ou à 5 Mo), et aucune ligne n'est gardée plus de six mois
(`docs/LISEZMOI.txt:175-180`). L'historique depuis août, aujourd'hui dans un
seul fichier, partira **en bloc vers février 2027**. Si vous voulez garder une
trace plus longue des envois, dites-le-moi avant. » Les bilans eux-mêmes ne
sont jamais touchés par cette purge.

---

## 10. Retour arrière

### 10a. Niveau 1 — le favori de secours, sans toucher au PC

**Quand** : le nouveau formulaire ne s'affiche pas (« Chargement du
formulaire… » qui reste), s'affiche mal, ou ne permet pas un geste habituel.

**Geste** (la praticienne, seule) : ouvrir le favori « Formulaire — secours V1 »
et poursuivre. Un bilan commencé sur le nouveau formulaire s'y reprend par
« Restaurer » (`docs/contrats/C1-T6.md:840-843`) : même clé de brouillon, mêmes
`id`. Puis prévenir Baptiste.

**Ce qu'il ne couvre pas** : la fiche de secours est servie par le même serveur
et charge le même `script.js` (`formulaire/index-v1.html:383`). PC éteint,
serveur arrêté, défaut de `script.js` : niveau 2.

### 10b. Niveau 2 — le PC revient à `d43350a`

Décidé par Baptiste, en séance d'assistance, un jour sans consultation si
possible.

**D'abord la tablette (D-P4).** Avant de toucher au PC, serveur nouveau encore
en marche :
1. **écouler la file** : plus aucun bandeau « bilans en attente »
   (`formulaire/script.js:727-728`). S'il est présent, laisser la page ouverte,
   ou toucher « Réessayer maintenant », jusqu'à « Tout est déposé sur le PC. »
   (`:742`). Raison : `d43350a` ouvre la base en version 1 et échoue sur une
   base passée en version 2 ; les bilans en file **ne partiraient plus**
   (`docs/references-visuelles/CONSTAT-2026-11-06-C1-T4a.md:200-208`) ;
2. **aucun bilan en cours** : terminer, ou « Nouveau bilan ».

Si le serveur nouveau ne répond plus du tout, la file ne peut pas s'écouler :
**ne pas revenir à `d43350a`** tant qu'elle n'est pas vide ; réparer le serveur
nouveau d'abord (§7.5), ou poursuivre sur la fiche de secours.

**Puis le PC, en console admin** (variables collées) :

```powershell
Set-Location C:\
powershell -NoProfile -ExecutionPolicy Bypass -File "$racine\desinstaller-demarrage.ps1"
Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue
Rename-Item -Path $racine -NewName "BilanPosturo-main-retire-$jour"
robocopy $sauvegarde $racine /E /COPY:DAT /DCOPY:DAT /R:1 /W:1 /NP /NFL /NDL
$LASTEXITCODE
```

1. Attendu de la désinstallation : « Mise a jour automatique retiree. »,
   « Demarrage automatique retire. » (`desinstaller-demarrage.ps1:35-36, 50-54`).
   « Une mise a jour est en cours » (`:30-33`) ne peut pas survenir sans adresse
   de publication ; si c'est le cas, attendre et relancer. La règle de pare-feu
   « Bilan posturologique » **est conservée** (`:56-57`) : elle ouvre le port
   quel que soit le programme, l'ancien serveur en profitera.
2. Le port est libre (deuxième commande muette).
3. `Rename-Item` échoue si une fenêtre (Explorateur, console) est ouverte dans
   le dossier : la fermer.
4. `robocopy` **copie** la sauvegarde, qui reste intacte pour une seconde
   tentative ; code de 0 à 7. Le dossier restauré hérite des droits de `C:\`,
   comme en août.

**Les bilans reçus depuis la mise à niveau**, si `dossier_pdf` est relatif :

```powershell
robocopy "C:\BilanPosturo-main-retire-$jour\bilans" "$racine\bilans" /E /XC /XN /XO /COPY:DAT /R:1 /W:1 /NP
```

`/XC /XN /XO` ne copient que les fichiers absents de la destination : ceux de
l'après. Si `dossier_pdf` est absolu, rien à faire. Le `journal.log` de la
période reste dans le dossier retiré, sur le PC. `config.json` revient à celui
d'août : même mot de passe si elle l'a retapé au §6 (sinon, ancien mot de passe
sur la tablette).

**Vérifier, puis relancer comme en août** :

```powershell
Set-Location $racine
Get-FileHash serveur\serveur.py, formulaire\index.html, formulaire\script.js, formulaire\style.css |
    Format-Table Hash, Path -AutoSize
```

Les empreintes du §1.4. Remettre à sa place le raccourci déplacé au §7.4
(`Move-Item` en sens inverse). Le serveur se relance par le geste d'août (P5) ;
`d43350a:demarrer-serveur.bat:8` appelle `python`, qui désigne désormais le
Python « pour tous » (en tête du `PATH` système) : `d43350a` n'utilise que la
bibliothèque standard et sa CI jouait 3.13 (`d43350a:.github/workflows/tests.yml:18`).
Pour reprendre exactement l'ancien, `& "<ExecutablePath du 1.3>" serveur\serveur.py`.

**La tablette, ensuite.** Le formulaire d'août s'affiche, l'en-tête écrit dans
son HTML. Un export d'essai doit annoncer « … et déposé sur le PC ».

**Le dossier d'enregistrement (seconde moitié de D-P4, P8, P9).** Si la
tablette se servait de « Choisir le dossier… », `d43350a` ne peut plus ni lire
le dossier mémorisé, ni en enregistrer un autre : le bouton affiche « Le dossier
n'a pas pu être enregistré. » (`d43350a:formulaire/script.js:812-833`,
`docs/ROADMAP.md:448-457`). Le PDF n'est pas bloqué : il tombe dans les
téléchargements. Pour retrouver le choix de dossier, **consigne proposée, à
décider et à mesurer (P9)** : file écoulée et aucun bilan en cours (ci-dessus),
effacer les données de ce site dans le navigateur de la tablette (Chrome :
Paramètres > Paramètres des sites > Toutes les données des sites, l'adresse du
PC, Effacer), puis « Choisir le dossier… ». L'effacement supprime la base
(file comprise, vide), le brouillon local et le dossier mémorisé ; la base se
recrée en version 1 au rechargement. Si le navigateur n'offre pas le choix de
dossier (§3.1), cette étape n'a pas d'objet.

**Après un niveau 2** : `docs/production/cabinet-01.md` ne bouge pas
(`d43350a` reste la production) ; consigner l'événement et sa cause dans le
résumé de session. Une nouvelle tentative repart du §1, sur une nouvelle
sauvegarde.

---

## 11. Après le jour J

### 11.1 La semaine de bilans réels

Critère de C1-T4b : une semaine de bilans sans régression signalée
(`docs/ROADMAP.md:510`). Pendant cette semaine :
- **rien d'autre ne change** au cabinet : ni mise à jour automatique (D-P5,
  D-M3 : `docs/mise-a-jour.md:21-26`), ni licence ;
- `maintenance-cabinet-01` et l'étiquette restent sur `d43350a` : c'est la
  cible du retour arrière ;
- la sauvegarde du §2 reste sur le PC ;
- à demander à la praticienne : le favori a-t-il servi ? un bandeau « en
  attente » ? un brouillon proposé sans raison après une veille de la tablette
  (à rejouer à la visite, C6-T9 : `docs/ROADMAP.md:1780-1782`) ?
- en fin de semaine, lire `technique.log` (envoyé par elle, ou en séance) :
  **aucune** ligne `TLS_REFUSE raison=delai-depasse` en usage normal (C6-T8,
  `docs/ROADMAP.md:1736-1739`) ; sinon, tâche de suivi.

### 11.2 Déplacer l'étiquette (et la branche, P18)

Sur le Mac, `<SHA>` étant celui du §0.1 :

```sh
git tag -f -a production-cabinet-01 <SHA> -m "Version installée au cabinet pilote le AAAA-MM-JJ (C1-T4b)"
git push --force origin refs/tags/production-cabinet-01
git branch -f maintenance-cabinet-01 <SHA>
git push origin maintenance-cabinet-01
```

L'étiquette est annotée (`git cat-file -t production-cabinet-01` rend `tag`) :
garder un message neutre, que la garde de confidentialité ne lit pas
(CLAUDE.md). `d43350a` étant un ancêtre de `main`, la branche avance sans
forcer.

### 11.3 Mettre à jour `docs/production/cabinet-01.md`

À la main, comme la fiche le demande (`:3-5`) :
- **La version installée** : commit `<SHA>` et sa date, version, « installée
  le … à distance (Assistance rapide), fiche `mise-a-niveau-cabinet-01.md` »,
  constaté le … ; ajouter le Python (`C:\Program Files\Python313`) et l'état du
  chiffrement (ou la dérogation et sa date) ;
- **Ce qu'elle contient / ne contient pas** : réécrire ; restent absentes la
  mise à jour automatique active (D-P5) et la licence active ; elle est sous
  BUSL 1.1 ;
- **Vérifier que c'est bien elle** : les empreintes du §0.2 (et le calcul :
  `git show <SHA>:<chemin> | shasum -a 256` ; pour `formulaire/schema.json`, le
  fichier livré est `clients/cabinet-01/schema.json`) ; garder celles de
  `d43350a` dans une sous-section « version précédente », pour un retour
  arrière ;
- **La prochaine livraison** : vider, ou y reporter ce qui reste (D-M3, clé de
  publication, etc.).

Puis `/cloture-projet` met à jour `CLAUDE.md` et `docs/ROADMAP.md`.

### 11.4 La seconde référence de brouillon (G4)

`tests/test_schema_client.js` lit le brouillon de production par le SHA complet
de `d43350a` (`:57`). La version livrée **s'ajoute** comme seconde référence ;
elle ne remplace pas la première, et **G4 ne s'assouplit pas**
(`docs/ROADMAP.md:458-464`). La seconde référence n'est pas un HTML écrit à la
main mais le moteur et le schéma au SHA livré : le cas est à cadrer par
`/lancer-tache`, pas à improviser.

### 11.5 Le ménage

Avec la praticienne, après la semaine : supprimer `$extrait` et l'archive de
`$telech` (aucune donnée) ; la sauvegarde du §2 et, en variante B, l'ancien
dossier, qui **dupliquent des données de santé** — suppression définitive, à
sa décision, une fois l'étiquette déplacée. L'ancien Python peut alors être
désinstallé (facultatif). Restent ensuite au chantier C1-T4 : retirer le HTML
écrit à la main (`docs/ROADMAP.md:505-508`).

---

## 12. Répétition sur VM

Objectif : dérouler **toute** la fiche, §1 à §10b compris, depuis le poste de
Baptiste par Assistance rapide, sur un Windows qui ressemble au PC du cabinet
d'août. On mesure aussi ce que la fiche ne sait pas (P1 à P3, P7 à P9, P16).

### 12.1 Préparer la VM « cabinet d'août »

1. **Windows 11**, de préférence Pro (BitLocker possible) ; si possible une
   seconde passe en Famille, pour P7. Sur un Mac Apple Silicon, la VM est
   ARM64 : Python ARM64, et l'écart avec le PC réel est à garder en tête.
   Prendre un **instantané** à chaque étape ci-dessous.
2. **Python « pour l'utilisateur seul »**, le cas probable du cabinet :
   installateur python.org, « Install Now » (il se place sous
   `%LOCALAPPDATA%\Programs\Python`), « Add python.exe to PATH » coché. Puis
   `python -m pip install cryptography`, que `d43350a` exige pour son
   certificat (`d43350a:docs/LISEZMOI.txt:19-21` ; écrire `python`, pas
   `python3`, qui ouvrirait le Microsoft Store).
3. **Le paquet d'août**, sur le Mac, depuis `d43350a` (même commit que
   `maintenance-cabinet-01`) :

   ```sh
   BAC0=$(mktemp -d)
   git archive --format=tar d43350a | tar -x -C "$BAC0"
   sh "$BAC0/outils/faire-paquet.sh"
   ls "$BAC0"/BilanPosturo-*.zip
   ```

   Le script de `d43350a` ne prend pas d'argument (`d43350a:outils/faire-paquet.sh:10-17`).
   Son `index.html` porte l'identité réelle du cabinet, déjà publique dans
   l'historique : rien de la VM (capture, note) ne la reproduit.
4. **Installer comme en août** : `d43350a:docs/LISEZMOI.txt`, étapes 1 à 8,
   dans `C:\BilanPosturo` (mot de passe d'essai, adresse de la VM pour
   `generer_autorite.py`, `Import-Certificate` dans `Cert:\CurrentUser\Root`).
   Lancer le serveur par double-clic sur `demarrer-serveur.bat`.
5. **La tablette simulée** : Edge dans la VM, à 760 px de large, à
   `https://<ip de la VM>:8000`. Edge offre `showDirectoryPicker` : choisir un
   dossier par « Choisir le dossier… », pour pouvoir mesurer P9. Une tablette
   Android d'essai, si elle existe, en plus.
6. Trois bilans fictifs exportés : le dossier des bilans et `journal.log` ne
   sont pas vides.
7. **Instantané « août »**. Variante facultative : une seconde installation
   sous le Bureau, pour éprouver la variante B (§5.3 bis).

### 12.2 Préparer le poste d'aide

Assistance rapide côté aidant depuis le Mac (P1) ; à défaut, une seconde VM
Windows sur le Mac, connectée à un compte Microsoft. La fiche s'ouvre dans le
navigateur de la VM « cabinet » (P2).

### 12.3 Dérouler

Fabriquer le paquet de `main` (§0.2), le transmettre par la voie retenue (P10),
puis la fiche dans l'ordre du « Déroulé du jour J », en chronométrant. Ensuite :
le niveau 1 (§10a), puis le niveau 2 complet (§10b), consigne D-P4 comprise ;
revenir à `main` depuis l'instantané pour vérifier le §8.7. Avant le §4,
jouer une fois `-Verifier` avec le Python de profil : il **doit** refuser.

### 12.4 Résultats

Fiche à remplir pendant la répétition. Aucune adresse du cabinet, aucun nom de
patient, aucune donnée de `journal.log`.

| Date | Windows (`winver`, édition) | Python d'août / nouveau | Archive (nom, SHA-256) | Opérateur |
|---|---|---|---|---|
| | | | | |

| # | Étape | Attendu | Observé | OK | Durée |
|---|---|---|---|---|---|
| 1 | Assistance rapide depuis le Mac (P1) | contrôle total obtenu | | ☐ | |
| 2 | Clavier : `\`, `|`, `"`, `é`, `«` tapés à distance (P2) | caractères justes, ou copier-coller depuis la fiche sur le PC | | ☐ | |
| 3 | Demande d'autorisation vue de l'aidant (P3) | écran figé, « Oui » côté PC | | ☐ | |
| 4 | §1.3 : racine, processus, raccourcis trouvés | `C:\BilanPosturo`, `python.exe … serveur.py` | | ☐ | |
| 5 | §1.4 : empreintes `d43350a` | quatre égales | | ☐ | |
| 6 | §1.5 : Python de profil reconnu | chemin sous `AppData\Local\Programs` | | ☐ | |
| 7 | §2.3-2.4 : sauvegarde | code ≤ 7, comptes égaux, `Compare-Object` muet | | ☐ | |
| 8 | `-Verifier` avec le Python de profil | REFUS « Un compte ordinaire pourrait modifier… » | | ☐ | |
| 9 | §4 : Python pour tous | `C:\Program Files\Python313`, `True` | | ☐ | |
| 10 | §5.1-5.2 : empreinte, extraction | `True`, seconde liste muette | | ☐ | |
| 11 | §5.3 : pose | code ≤ 7, version, cinq `True`, `Compare-Object` muet | | ☐ | |
| 12 | §6 : `--config` | « Configuration écrite… », clés attendues | | ☐ | |
| 13 | §7.1 : console | sortie sans avertissement, `/sante` ok | | ☐ | |
| 14 | §7.2 : `-Verifier` | code 0, `Chiffrement :` relevé | | ☐ | |
| 15 | §7.3 : installation (ou dérogation) | « Le serveur ecoute sur le port 8000… » | | ☐ | |
| 16 | P7 : `Get-BitLockerVolume` sur Famille | présent ou absent ; ligne `Chiffrement :` | | ☐ | |
| 17 | §7.4 : tâches, droits | `Running` / `Ready`, pas de sonde, `icacls` conforme | | ☐ | |
| 18 | §8.2 : `/etat` | version, identité, `DESACTIVEE`, ni adresse ni nom de fichier | | ☐ | |
| 19 | §3.2 et §8.4-8.5 : favori, deux exports | deux « déposé sur le PC », logo par défaut | | ☐ | |
| 20 | §8.6 : A5 | huit « identique » | | ☐ | |
| 21 | §8.7 : redémarrage sans session | `/sante` ok avant ouverture de session ; `adresse=changee` ? | | ☐ | |
| 22 | §10a : niveau 1 | bilan repris sur la fiche de secours | | ☐ | |
| 23 | §10b : file écoulée puis désinstallation, restauration | messages attendus, empreintes `d43350a` | | ☐ | |
| 24 | §10b : « Choisir le dossier… » sous `d43350a` (P9) | « Le dossier n'a pas pu être enregistré. » | | ☐ | |
| 25 | §10b : après effacement des données du site (P9) | dossier choisi, export enregistré dedans | | ☐ | |
| 26 | Retour sur `main` : le dossier mémorisé est-il retrouvé ? | non vérifié à ce jour (`CONSTAT-2026-11-06-C1-T4a.md:214-215`) | | ☐ | |
| 27 | Espace disque consommé (P16) | | | ☐ | |
| 28 | **Durée totale**, du §1.0 au §9 | à reporter dans le §0.4 | | ☐ | |

Toute ligne qui contredit la fiche la corrige **avant** le jour J.
