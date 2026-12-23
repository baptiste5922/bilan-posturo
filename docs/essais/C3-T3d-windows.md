# C3-T3d — fiche d'essai sur Windows (poste nu)

**Statut :** partie d1 écrite le 17 décembre 2026, partie d2 le 20 (reprise le 21), partie d3
(le paquet poste nu de bout en bout, chronométré : §7) le 21 décembre, **toutes à jouer par
Baptiste**.
Cette fiche **ne conditionne pas la fusion** de d1 (la CI joue l'essentiel) ; elle conditionne,
avec 8.11 de C3-T3b (`docs/essais/C3-T3a-windows.md`), **l'envoi d'un paquet au prospect**.

**Poste d'essai :** une machine virtuelle Windows 11 Pro **neuve**, sans aucun Python, jamais
utilisée pour développer. Ne jamais jouer cette fiche sur le PC du cabinet pilote (il se met à
niveau avec un Python « pour tous les utilisateurs », D-P2, et ne lance jamais
`preparer-poste.ps1`).

**Un Windows 11 x64 est exigé**, physique ou virtuel sur un hôte x64. Une machine virtuelle créée
sur un Mac à puce Apple (M1, M2…) est un Windows **ARM64** : `preparer-poste.ps1` la refuse à
l'étape 0, à dessein. **Contrôler en premier**, dans une console PowerShell :
`$env:PROCESSOR_ARCHITECTURE` doit afficher `AMD64`. Sinon, ne pas aller plus loin.

**En tête de chaque console administrateur** de cette fiche, avant tout script (la stratégie
d'exécution d'un Windows neuf refuse sinon « l'exécution de scripts est désactivée ») :

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
```

## 0. Préparer le dossier d'essai (sur le Mac)

Aucun paquet « poste nu » n'existe avant d3 : on en assemble l'équivalent à la main, **par
`git ls-files -z`** (jamais par copie d'arborescence : la racine du dépôt porte les données
réelles d'un cabinet).

```sh
python3 outils/installateur/fournitures.py rapatrier --vers ~/.cache/bilan-posturo/fournitures
python3 outils/installateur/fournitures.py verifier  --dans ~/.cache/bilan-posturo/fournitures
mkdir -p /tmp/essai-poste && git ls-files -z -- serveur preparer-poste.ps1 \
  | rsync -a --from0 --files-from=- ./ /tmp/essai-poste/
mkdir /tmp/essai-poste/fournitures
cp outils/installateur/epingles.json ~/.cache/bilan-posturo/fournitures/python-*-embed-amd64.zip \
   /tmp/essai-poste/fournitures/
```

Copier `/tmp/essai-poste` sur la VM, **à la racine d'un disque** : `C:\BilanPosturo-essai`
(jamais sous Téléchargements : l'installateur le refuse à raison). Si Windows marque les
fichiers « provenant d'Internet », `Unblock-File` sur `preparer-poste.ps1` (l'automatisation
de ce geste est C3-T3e).

## 1. Un poste sans Python

Console PowerShell **ordinaire** : `where.exe python`. Attendu : rien, ou seulement l'alias du
Microsoft Store (`...\WindowsApps\python.exe`). Si un autre Python s'affiche, la VM n'est pas
neuve : en prendre une autre.

## 2. Étapes 0 à 2 (critère 8.d1.5, jeu réel)

Console **Windows PowerShell (5.1)** ouverte en administrateur depuis le menu Démarrer (clic droit,
« Exécuter en tant qu'administrateur »), **pas PowerShell 7** (`pwsh`), ni un `powershell` tapé
depuis lui : un Windows PowerShell 5.1 lancé depuis pwsh 7 hérite du `PSModulePath` de pwsh, ne
charge plus `Microsoft.PowerShell.Utility` et perd `Get-FileHash`. L'étape 1 échoue alors, avant
toute écriture, avec « Get-FileHash : The term 'Get-FileHash' is not recognized » (mesuré en CI,
run 50057781939). Vérifier : `$PSVersionTable.PSVersion` doit afficher la version majeure 5.

Dans `C:\BilanPosturo-essai` :

```powershell
.\preparer-poste.ps1 -ArreterApres 2
```

Attendu, dans l'ordre : `Etape 0`, `Etape 1` (« Python embarque pose »), `Etape 2`, puis
« Arret demande apres l'etape 2 ». Noter la durée. Puis :

- `dir "C:\Program Files\BilanPosturo"` : un seul dossier, `python-3.14.11`, sans `.partiel` ;
- `icacls "C:\Program Files\BilanPosturo\python-3.14.11"` : aucune entrée « Utilisateurs » ou
  « Authenticated Users » avec M, W ou F ; propriétaire Administrateurs ;
- `Get-FileHash "C:\Program Files\BilanPosturo\python-3.14.11\python314._pth"` : même empreinte que
  le `python314._pth` extrait à la main de `fournitures\python-3.14.11-embed-amd64.zip` ;
- relancer la même commande : « Python embarque deja en place, reutilise tel quel », aucun
  fichier réécrit ;
- depuis cette console administrateur, avec `PYTHONPATH` pointant un dossier qui contient un faux
  `json.py` : `"C:\Program Files\BilanPosturo\python-3.14.11\python.exe" -B serveur\serveur.py --option-inconnue`
  rend le code 2 (`echo $LASTEXITCODE`) et **n'affiche pas** `ModuleNotFoundError`.

## 3. F1 : la console administrateur est reconnue sans le service Serveur

**Pourquoi le service est désactivé, et pas seulement arrêté.** Le service « Server »
(`LanmanServer`) démarre sur déclencheur : `net session` le relance, et réussit. Un simple
`Stop-Service` ne reproduit donc pas la panne (mesuré en CI : code 0 après l'arrêt). Le cas réel
est un poste durci où le service est **désactivé**. Seule la désactivation prouve F1 : l'ancienne
détection (`net session`) y refusait la console administrateur, la nouvelle (niveau d'intégrité du
jeton) l'accepte.

Console administrateur. Relever d'abord le type de démarrage d'origine, à noter :

```powershell
$origine = (Get-Service LanmanServer).StartType
$origine                 # normalement Automatic : le noter
```

Puis désactiver, arrêter, et vérifier le **témoin** (l'ancienne détection est aveugle) :

```powershell
Set-Service LanmanServer -StartupType Disabled
Stop-Service LanmanServer -Force
(Get-Service LanmanServer).Status   # Stopped
net session                         # TEMOIN : doit ECHOUER (le service ne peut plus demarrer)
cmd /c demarrer-serveur.bat
```

Si `net session` **réussit**, le service n'est pas inutilisable : l'essai ne prouve rien, ne pas
conclure. Attendu pour le lanceur : « Console administrateur : donner le chemin complet du
python.exe controle », **pas** de démarrage du serveur avec le Python du PATH.

**Restauration, quoi qu'il arrive** (même si une étape a échoué) :

```powershell
Set-Service LanmanServer -StartupType $origine
Start-Service LanmanServer
(Get-Service LanmanServer).StartType, (Get-Service LanmanServer).Status   # d'origine, Running
```

## 4. F2 : une jonction dans le chemin est refusée

Console administrateur :

```powershell
cmd /c mklink /J C:\lien-essai C:\BilanPosturo-essai
cd C:\lien-essai
.\preparer-poste.ps1 -ArreterApres 2
```

Attendu : refus à l'étape 2, « Le dossier de l'application passe par un lien ou une jonction
(lien-essai) : l'installer par son chemin réel ». Aucun autre fichier n'a été écrit dans
`C:\BilanPosturo-essai`. Nettoyage : `cmd /c rmdir C:\lien-essai`.

## 5. Retour à l'état neuf

Console administrateur. **Dans cet ordre** : l'empreinte de l'autorité se lit dans `autorite.crt`,
qu'il faut donc retirer du magasin avant d'effacer le dossier d'essai. Sans `autorite.crt` (les
parties d1 seules ont été jouées), les deux premières lignes ne font rien.

```powershell
$fichier = "C:\BilanPosturo-essai\autorite.crt"
if (Test-Path $fichier) {
    $empreinte = (New-Object System.Security.Cryptography.X509Certificates.X509Certificate2 -ArgumentList $fichier).Thumbprint
    Remove-Item -LiteralPath "Cert:\LocalMachine\Root\$empreinte"
}
Remove-Item -Recurse -Force "$([Environment]::GetFolderPath('CommonDesktopDirectory'))\Pour la tablette" -ErrorAction SilentlyContinue
Remove-NetFirewallRule -DisplayName "Bilan posturologique essai d2" -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force "$env:ProgramFiles\BilanPosturo"
Remove-Item -Recurse -Force C:\BilanPosturo-essai
```

Vérifier : `Get-ChildItem Cert:\LocalMachine\Root | Where-Object { $_.Subject -like "*Cabinet*" }` ne rend rien, et
`dir "$([Environment]::GetFolderPath('CommonDesktopDirectory'))"` ne montre plus « Pour la tablette ».
Un poste qui garde l'autorité ou ce dossier n'est plus « neuf » : `CertificatSousWindows` (la CI) s'y
arrêterait sur « le poste n'est pas vierge », et le rejeu de 6.1 y répondrait « Certificat existant
conservé » au lieu de refaire l'autorité. Sur la tablette, retirer aussi l'autorité installée
(Paramètres, Sécurité, Chiffrement et identifiants, Identifiants de confiance ou Identifiants
utilisateur, onglet Utilisateur, puis la supprimer).

## 6. Partie d2 : l'autorité contrainte, Chrome, Edge et une vraie tablette

**Écrite le 20 décembre 2026, reprise le 21 après la revue, à jouer par Baptiste.** Ne conditionne
pas la fusion de d2 (la CI joue l'essentiel : autorité contrainte, magasin du PC, droits, seconde
exécution) ; l'étape 6.3 conditionne **l'envoi d'un paquet au prospect** (critère 8.d2.8 du contrat).

**Conditions de la VM.**
- Windows 11 Pro neuve (§ « Poste d'essai »), **réseau en accès par pont** (« Bridged » ; une VM en NAT
  n'est pas atteignable par la tablette), sur le même réseau que la tablette. Le réseau de la VM doit
  être de catégorie « Privé » : `Get-NetConnectionProfile`, et si besoin
  `Set-NetConnectionProfile -NetworkCategory Private`.
- Une réservation d'adresse dans la box n'est pas nécessaire pour cet essai : répondre `oui` à la question de
  l'étape 3 (ou passer `-ReservationFaite`) ; l'adresse n'a besoin de rester la même que pendant l'essai.
- Une console **Windows PowerShell 5.1** ouverte en administrateur (voir §2), `cd C:\BilanPosturo-essai`.

**6.0 Préparer le dossier d'essai de d2 (sur le Mac).** Le dossier du §0 n'a ni `formulaire\`, ni
les roues de `cryptography` : sans eux, l'étape 5 (`proteger-racine`) refuse (le dossier `formulaire` est introuvable, `config.json` manque), et
l'étape 6 aussi (« fournitures\roues est absent »). À ajouter, avant
de copier sur la VM :

```sh
git ls-files -z -- formulaire | rsync -a --from0 --files-from=- ./ /tmp/essai-poste/
cp -R ~/.cache/bilan-posturo/fournitures/roues /tmp/essai-poste/fournitures/
ls /tmp/essai-poste/fournitures /tmp/essai-poste/fournitures/roues    # epingles.json, l'archive Python, 3 roues .whl
```

(`rapatrier`, au §0, a déjà téléchargé et vérifié les trois roues dans `.../fournitures/roues`.)
Copier le tout sur la VM, en `C:\BilanPosturo-essai`, comme au §0. **Le §6 pose `config.json` à la main**, une fois, en 6.1 :
l'étape 4 (l'identité et le mot de passe, depuis d3) le respecte et se saute (« Identifiants deja poses »).
C'est le §7 qui joue l'étape 4 pour de bon.

**6.1 Exécution.**

```powershell
# a. Étapes 0 à 2 : pose le Python embarqué (déjà fait si le §2 a été joué, sans effet alors).
.\preparer-poste.ps1 -ArreterApres 2

# b. config.json, avec le Python embarqué qui vient d'être posé : choisir un identifiant et un
#    mot de passe d'essai, sans identité de cabinet (ignorer l'avertissement qui en parle).
& "C:\Program Files\BilanPosturo\python-3.14.11\python.exe" -B serveur\serveur.py --config

# c. Les étapes 0 à 9. Ajouter -Adresse <ip> si le PC a plusieurs interfaces en service.
.\preparer-poste.ps1 -ArreterApres 9
```

Attendu : l'adresse, l'adresse MAC et la passerelle s'affichent ; la confirmation de la réservation dans
la box est demandée (répondre `oui`) ; **« Etape 4 : identite du cabinet et identifiants. » puis « Identifiants
deja poses, config.json conserve… »**, sans aucune saisie ; les étapes 5 à 9 passent ; le dossier `Pour la tablette` du
bureau public contient **deux** fichiers seulement, `autorite.crt` et `Installer sur la tablette.txt`.
Aucun dossier `.roues-*` ne reste à la racine. **Relancer (c)** : « Certificat existant conserve », et
les dates de `autorite.crt` et `certificat.pem` ne changent pas.

**6.2 Chrome ET Edge sur le PC.** Console administrateur : le lanceur refuse le Python du PATH (qui
n'existe d'ailleurs pas sur un poste nu) et veut le chemin complet de celui que l'installateur a posé :

```powershell
.\demarrer-serveur.bat "C:\Program Files\BilanPosturo\python-3.14.11\python.exe"
```

Laisser la fenêtre ouverte. Ouvrir `https://localhost:8000/etat` dans Chrome, puis dans Edge, **sans**
les avoir configurés. Attendu : **aucun avertissement de certificat** dans l'un ni dans l'autre (le
magasin du PC, `LocalMachine\Root`, suffit aux deux), puis une demande d'identifiant et de mot de
passe, ceux de 6.1.b : ce n'est pas un avertissement de certificat, c'est la page qui attend ses
identifiants. À consigner : versions de Chrome et d'Edge.

**6.3 Une vraie tablette Android.** Le serveur de 6.2 tourne toujours.

1. Autoriser le port dans le pare-feu de la VM (la règle du cabinet vient de `installer-demarrage.ps1`,
   que d2 ne lance pas ; le nom est différent pour ne pas se confondre avec elle). À la place, répondre
   « Réseaux privés » à la fenêtre de Windows qui s'ouvre au premier lancement du serveur donne le même
   résultat, mais la règle explicite est reproductible :
   ```powershell
   New-NetFirewallRule -DisplayName "Bilan posturologique essai d2" -Direction Inbound -LocalPort 8000 -Protocol TCP -Action Allow -Profile Private
   ```
   Elle se retire à la fin (§5 le fait) ou tout de suite par
   `Remove-NetFirewallRule -DisplayName "Bilan posturologique essai d2"`. Sans elle, la tablette
   conclurait à un échec de l'autorité alors que c'est le port qui est fermé : le tester d'abord en
   ouvrant `http://<adresse>:8000/` dans le navigateur de la tablette (une page d'erreur de protocole,
   ou un refus de connexion, dit si le port répond).
2. Copier `autorite.crt` (le dossier `Pour la tablette`) sur la tablette, l'installer comme
   « certificat d'autorité » (Paramètres, Sécurité, Chiffrement et identifiants, Installer depuis la
   mémoire, Certificat CA).
3. Dans Chrome sur la tablette, ouvrir `https://<adresse du PC, affichée à l'étape 3>:8000/` : la page
   s'ouvre **sans** avertissement. Consigner la version d'Android et de Chrome.

**Si Chrome ou Android refuse l'autorité contrainte** (contraintes de nom IP) : ne pas contourner.
Retour arrière du contrat §11, dans cet ordre (console administrateur, serveur arrêté par Ctrl+C) :

```powershell
# 1. Retirer l'autorité du magasin du PC, PAR EMPREINTE, avant d'effacer autorite.crt.
$fichier = "C:\BilanPosturo-essai\autorite.crt"
$empreinte = (New-Object System.Security.Cryptography.X509Certificates.X509Certificate2 -ArgumentList $fichier).Thumbprint
Remove-Item -LiteralPath "Cert:\LocalMachine\Root\$empreinte"
# 2. Effacer l'autorité et le certificat (ce sont ces quatre noms-là : sans eux, le rejeu répondrait
#    « Certificat existant conservé » et l'autorité resterait contrainte).
cd C:\BilanPosturo-essai
Remove-Item autorite.crt, autorite-cle.pem, certificat.pem, cle.pem
# 3. Passer CONTRAINTES_DE_NOM à False dans serveur\generer_autorite.py (le Bloc-notes suffit :
#    une seule ligne, « CONTRAINTES_DE_NOM = True »).
notepad serveur\generer_autorite.py
# 4. Rejouer 6.1.c.
.\preparer-poste.ps1 -ArreterApres 9
```

Sur la tablette, retirer l'autorité de la première série (§5, dernière phrase) avant d'installer la
nouvelle. L'état est alors celui d'avant d2 (autorité sans contrainte), à documenter dans le contrat.

## 7. Partie d3 : le paquet poste nu, de l'extraction à `/sante` (critère 8.d3.7)

**Écrite le 21 décembre 2026, à jouer par Baptiste.** Ne conditionne pas la fusion de d3 (la CI joue
le bout en bout, sauf la saisie du mot de passe : `getpass` lit la console) ; **conditionne l'envoi
d'un paquet au prospect**. Objectif : **moins de 20 minutes** du paquet extrait à `/sante` accepté.
Les chemins citent `python-3.14.11`, l'épingle de `outils/installateur/epingles.json` à la date d'écriture ;
s'ils diffèrent, c'est le récapitulatif de l'étape 10 (ou ce fichier) qui fait foi.
Cette partie remplace les §0, §2 et §6.0 : c'est le **vrai** paquet, fabriqué par le vrai script,
qui est joué, plus un dossier assemblé à la main.

**Conditions de la VM.** Windows 11 Pro **neuve**, sans aucun Python (§1), réseau en accès par pont,
catégorie « Privé » (`Get-NetConnectionProfile`). Un **instantané « avant 7.3 »** de la VM est pris
avant de lancer le script : il sert au 7.8. Le disque de la VM n'est pas chiffré par BitLocker :
l'installateur le refusera sans `-DerogationChiffrement`, qu'on passe donc **en connaissance de
cause** (essai, jamais au cabinet).

**7.1 Fabriquer le paquet, sur le Mac.** Un atelier **fictif, hors du dépôt**, et jamais un vrai
cabinet. Les sept clés sont celles de `docs/configuration.md` §3 ; le logo est celui d'un PNG du
dépôt, copié (seule sa forme `images/cabinet/<nom>` compte) :

```sh
mkdir -p ~/essai-atelier/images/cabinet
cp formulaire/images/favicon.jpeg ~/essai-atelier/images/cabinet/logo-essai.jpeg
cat > ~/essai-atelier/identite-cabinet.json <<'FIN'
{"nom": "Cabinet d'essai", "praticien": "Praticienne Fictive",
 "adresse": "1 rue de l'Essai, Ville-Fictive", "courriel": "contact-cabinet-test",
 "telephone": "tel-fictif", "logo": "images/cabinet/logo-essai.jpeg",
 "convention_nommage": "Bilan_{date}_{patient}"}
FIN
PATH=/usr/bin:$PATH sh outils/faire-paquet.sh cabinet-01 --poste-nu --atelier ~/essai-atelier
```

(`PATH=/usr/bin:$PATH` : le Python d'Apple valide les certificats TLS du système, ce que ne fait pas
toujours celui de python.org. Le logo doit peser moins de 512 Kio : `empreintes_pieds.png` est refusé, c'est
le contrôle qui joue.)

Attendu : **deux** archives dans le dépôt, `BilanPosturo-AAAA-MM-JJ.zip` (le paquet standard, **sans**
`fournitures/`) et `BilanPosturo-poste-nu-cabinet-01-AAAA-MM-JJ.zip` (le client est dans le nom : on vérifie
qu'il est bien celui du cabinet à qui l'on envoie). Le Python et les roues se téléchargent une
seule fois dans `~/.cache/bilan-posturo/fournitures` (hors du dépôt), recalculés par empreinte. Si le
téléchargement échoue sur un certificat TLS (Python de python.org sous macOS) : « Install
Certificates.command », ou `/usr/bin/python3`. Les deux archives sont ignorées par Git
(`BilanPosturo-*.zip`) ; **les effacer après l'essai**.

**7.2 Poser le paquet sur la VM.** Copier **seulement** `BilanPosturo-poste-nu-cabinet-01-….zip`. L'extraire
(« Extraire tout » crée DEUX dossiers imbriqués du même nom, celui de l'archive : renommer le dossier
**intérieur**, celui qui contient `preparer-poste.ps1`, en `BilanPosturo`) et le placer à la racine d'un
disque : `C:\BilanPosturo`. Si Windows marque les fichiers « provenant d'Internet », console PowerShell
**administrateur** : `Get-ChildItem C:\BilanPosturo -Recurse | Unblock-File` (l'automatisation de ce
geste est C3-T3e). Vérifier le contenu : `dir C:\BilanPosturo` doit montrer `preparer-poste.ps1`,
`serveur`, `formulaire`, **`fournitures`**, `installer-demarrage.ps1` ; `dir C:\BilanPosturo\fournitures`
et `\roues` : l'archive Python, `epingles.json`, `identite-cabinet.json`, `cabinet\logo-essai.jpeg`
et exactement trois roues `.whl`. Prendre l'instantané. **Démarrer le chronomètre ici.**

**7.3 `preparer-poste.ps1`.** Console **Windows PowerShell 5.1** ouverte en administrateur depuis le
menu Démarrer (§2 : pas PowerShell 7) :

```powershell
cd C:\BilanPosturo
.\preparer-poste.ps1
```

Rien d'autre n'est tapé que les réponses ci-dessous. Attendu, dans l'ordre : `Etape 0` à `Etape 3`
(l'adresse, l'adresse MAC et la passerelle s'affichent ; **répondre `oui`** à la question de la
réservation : pour cet essai, la réservation dans la box n'est pas nécessaire) ; **`Etape 4`** : le
script demande `Identifiant [...]` (taper `praticien-essai`), `Mot de passe :` puis `Confirmation :`
(un mot de passe d'essai de **huit caractères au moins**, saisi sans écho, **jamais un vrai**) ; la
console affiche `Identité du cabinet importée (7 champs)` et **ne montre ni le nom du praticien, ni le
courriel, ni l'adresse du cabinet** ; puis `Etape 5` à `Etape 10`. Le récapitulatif donne la commande
suivante, avec le chemin exact du Python. Noter la durée de l'étape 1 et le total.

Contrôles, console administrateur :

- `icacls C:\BilanPosturo\config.json` : SYSTEM et Administrateurs seulement ;
- `dir C:\BilanPosturo\formulaire\images\cabinet` : `logo-essai.jpeg` ;
- le dossier `Pour la tablette` du Bureau public : deux fichiers, `autorite.crt` et `Installer sur la
  tablette.txt` ;
- aucun mot de passe nulle part : `Get-Content C:\BilanPosturo\config.json` ne montre qu'un
  condensé `pbkdf2_sha256$...` (ne pas copier cette sortie ailleurs : elle porte l'identité d'essai).

**7.4 `installer-demarrage.ps1`.** Recopier la commande du récapitulatif, en ajoutant la dérogation
du disque non chiffré :

```powershell
.\installer-demarrage.ps1 -Python "C:\Program Files\BilanPosturo\python-3.14.11\pythonw.exe" -DerogationChiffrement "essai VM"
```

Attendu : `Dossier des bilans : inscriptible par SYSTEM`, les tâches `BilanPosturo` et
`BilanPosturo-MiseAJour`, la règle de pare-feu `Bilan posturologique`, puis le serveur qui répond ; le
script rend la main **sans** avertissement `/sante`. **Arrêter le chronomètre ici** : durée du 7.2 à
maintenant, à consigner (objectif : moins de 20 minutes).

**7.5 Ce que la tâche exécute vraiment.**

```powershell
(Get-ScheduledTask -TaskName BilanPosturo).Actions[0].Execute
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" | Select-Object ProcessId, ExecutablePath
```

Attendu : le premier est `C:\Program Files\BilanPosturo\python-3.14.11\pythonw.exe`, le second montre
le même chemin (et pas un Python du PATH, qui n'existe pas). Puis, dans Chrome **et** Edge,
`https://localhost:8000/etat` : **aucun avertissement de certificat**, puis la demande d'identifiant
et de mot de passe (ceux du 7.3) ; `https://localhost:8000/cabinet`, une fois connecté, montre les sept
champs de l'identité d'essai. Noter les versions de Chrome et d'Edge.

**7.6 Rejouer le script : rien ne se réécrit.** Noter d'abord
`(Get-Item C:\BilanPosturo\config.json).LastWriteTime`, puis, console administrateur :

```powershell
.\preparer-poste.ps1 -ReservationFaite -Adresse <l'adresse affichée au 7.3>
```

Attendu : `Python embarque deja en place, reutilise tel quel` ; à l'étape 4, **`Identifiants deja poses,
config.json conserve`** et **aucune** saisie demandée ; `Certificat existant conserve` ; même
`LastWriteTime` pour `config.json`. Le serveur continue de répondre (`https://localhost:8000/etat`).

**7.7 Retour à l'état neuf complet (après le 7.4, AVANT toute restauration d'instantané).** C'est le retour
arrière manuel que l'on éprouve : il se joue donc sur l'état réel laissé par le 7.4, et la restauration
de l'instantané (7.8) ne vient qu'après. Console administrateur, **dans cet ordre** (la
suppression de `C:\BilanPosturo` vient en dernier : la tâche exécute le serveur qui y vit, et l'empreinte
de l'autorité se lit dans `autorite.crt`) :

```powershell
cd C:\BilanPosturo
.\desinstaller-demarrage.ps1                                  # tâches BilanPosturo*, serveur arrêté
Remove-NetFirewallRule -DisplayName "Bilan posturologique" -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -like "C:\Program Files\BilanPosturo\*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
$empreinte = (New-Object System.Security.Cryptography.X509Certificates.X509Certificate2 -ArgumentList "C:\BilanPosturo\autorite.crt").Thumbprint
Remove-Item -LiteralPath "Cert:\LocalMachine\Root\$empreinte"
Remove-Item -Recurse -Force "$([Environment]::GetFolderPath('CommonDesktopDirectory'))\Pour la tablette"
cd C:\
Remove-Item -Recurse -Force "C:\Program Files\BilanPosturo"
Remove-Item -Recurse -Force C:\BilanPosturo
```

Vérifier : `Get-ScheduledTask -TaskName 'BilanPosturo*'` ne rend rien ; `Get-NetFirewallRule -DisplayName
'Bilan posturologique'` non plus ; `Get-ChildItem Cert:\LocalMachine\Root | Where-Object { $_.Subject -like
"*Cabinet*" }` non plus ; `dir C:\`, `dir "C:\Program Files"` et le Bureau public ne montrent plus rien du
cabinet. Si `Remove-Item` refuse un fichier du dossier protégé (propriétaire Administrateurs, droits
réservés), relancer la console **en administrateur** et, au besoin, `takeown /F C:\BilanPosturo /R /D O` puis
`icacls C:\BilanPosturo /grant *S-1-5-32-544:(OI)(CI)F /T`. Sur le Mac : effacer `BilanPosturo-*.zip` et
`~/essai-atelier`. Sur la tablette, s'il y a eu un essai de §6.3 : retirer l'autorité installée.

**7.8 Le refus d'une identité absente (dernière étape, depuis l'instantané « avant 7.3 »).** Une fois le
retour du 7.7 constaté, restaurer l'instantané (il rend le paquet extrait, avant tout `config.json`),
puis :

```powershell
cd C:\BilanPosturo
Rename-Item fournitures\identite-cabinet.json identite-cabinet.json.sauve
.\preparer-poste.ps1 -ReservationFaite -Adresse <l'adresse de la VM>
```

Attendu : refus à l'étape 4, « fournitures\identite-cabinet.json est absent », **avant** toute
saisie ; **aucun** `config.json` à la racine, aucune clé ni autorité (`dir C:\BilanPosturo`), aucune
étape 5 dans la sortie. C'est la dernière étape de la fiche : rien n'est rejoué ensuite (sinon, remettre le fichier par
`Rename-Item fournitures\identite-cabinet.json.sauve identite-cabinet.json`).

À consigner : durée de l'étape 1, durée totale du 7.2 au 7.4 (objectif < 20 min), versions de
Windows, de Chrome et d'Edge, écarts. Aucun nom de patient, aucun nom de praticien réel.

## Résultat

À consigner par Baptiste : date, version de Windows, durée de l'étape 1, écarts. Aucune
adresse, aucun nom de patient ni de praticien.
