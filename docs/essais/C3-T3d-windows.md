# C3-T3d — fiche d'essai sur Windows (poste nu)

**Statut :** partie d1 écrite le 17 décembre 2026, **à jouer par Baptiste**. Les parties d2
(tablette Android réelle) et d3 (bout en bout, chronométrage) s'ajoutent avec leurs livraisons.
Cette fiche **ne conditionne pas la fusion** de d1 (la CI joue l'essentiel) ; elle conditionne,
avec 8.11 de C3-T3b (`docs/essais/C3-T3a-windows.md`), **l'envoi d'un paquet au prospect**.

**Poste d'essai :** une machine virtuelle Windows 11 Pro **neuve**, sans aucun Python, jamais
utilisée pour développer. Ne jamais jouer cette fiche sur le PC du cabinet pilote (il se met à
niveau avec un Python « pour tous les utilisateurs », D-P2, et ne lance jamais
`preparer-poste.ps1`).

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

```powershell
Remove-Item -Recurse "$env:ProgramFiles\BilanPosturo"
Remove-Item -Recurse C:\BilanPosturo-essai
```

## 6. Partie d2 : l'autorité contrainte, Chrome, Edge et une vraie tablette

**Écrite le 20 décembre 2026, à jouer par Baptiste.** Ne conditionne pas la fusion de d2 (la CI
joue l'essentiel : autorité contrainte, magasin du PC, droits, seconde exécution) ; l'étape 6.3
conditionne **l'envoi d'un paquet au prospect** (critère 8.d2.8 du contrat).

Dossier d'essai : celui du §0, **plus** les roues (`rapatrier` les a téléchargées dans
`fournitures\roues`, `epingles.json` en porte les empreintes) et `formulaire\index.html`.

**6.1 Exécution.** Console administrateur, `cd C:\BilanPosturo-essai` :

```powershell
.\preparer-poste.ps1 -ArreterApres 9
```

Attendu : l'adresse, l'adresse MAC et la passerelle s'affichent ; la confirmation de la
réservation dans la box est demandée (répondre `oui` après l'avoir faite) ; les étapes 5 à 9
passent ; le dossier `Pour la tablette` du bureau public contient **deux** fichiers seulement,
`autorite.crt` et `Installer sur la tablette.txt`. Aucun dossier `.roues-*` ne reste à la racine.
Relancer : « Certificat existant conserve ».

**6.2 Chrome ET Edge sur le PC.** Lancer le serveur (`demarrer-serveur.bat`), puis ouvrir
`https://localhost:<port>/etat` dans Chrome, puis dans Edge, **sans** les avoir configurés : aucun
avertissement dans l'un ni dans l'autre (le magasin du PC, `LocalMachine\Root`, suffit aux deux).
À consigner : versions de Chrome et d'Edge.

**6.3 Une vraie tablette Android.** Copier `autorite.crt` (le dossier `Pour la tablette`) sur la
tablette, l'installer comme « certificat d'autorité » (Paramètres, Sécurité, Chiffrement et
identifiants, Installer depuis la mémoire), ouvrir dans Chrome `https://<adresse du PC>:<port>/` :
la page s'ouvre **sans** avertissement. Consigner la version d'Android et de Chrome.

**Si Chrome ou Android refuse l'autorité contrainte** (contraintes de nom IP) : ne pas contourner.
Retour arrière du contrat §11 : passer `CONTRAINTES_DE_NOM` à `False` dans
`serveur/generer_autorite.py`, effacer `autorite.crt`, `autorite.key`, `cert.pem` et `key.pem` du
poste d'essai, rejouer 6.1. L'état est alors celui d'avant d2 (autorité sans contrainte), à
documenter dans le contrat.

## Résultat

À consigner par Baptiste : date, version de Windows, durée de l'étape 1, écarts. Aucune
adresse, aucun nom de patient ni de praticien.
