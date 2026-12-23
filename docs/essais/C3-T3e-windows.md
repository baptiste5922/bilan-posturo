# C3-T3e — fiche d'essai sur Windows (le geste unique)

**Statut :** parties e1 et e2 écrites le 22 décembre 2026, **à jouer par Baptiste** (critères 8.e1.9
et 8.e2.7).

Elle **ne conditionne pas la fusion** d'e1 et d'e2 (la CI joue l'enchaînement, les refus, la reprise,
le journal, le retrait et l'annulation) ; elle conditionne, avec 8.11 de C3-T3b et 8.d3.7, **l'envoi
d'un paquet au prospect**. Seule une machine virtuelle prouve ce qui suit : le double-clic, l'invite
d'autorisation, SmartScreen et Smart App Control, la saisie au clavier, Ctrl+C, une fenêtre fermée,
la réinstallation avec une vraie tablette, la durée.

**Ne jamais jouer cette fiche sur le PC du cabinet pilote**, ni avec l'identité d'un vrai cabinet.

## 0. La machine virtuelle

**Un Windows 11 x64 est exigé**, physique ou virtuel sur un hôte x64. Une machine virtuelle créée
sur un Mac à puce Apple (M1, M2…) est un Windows **ARM64** : l'installation la refuse à l'étape 0,
à dessein. **Contrôler en premier**, dans une console PowerShell :
`$env:PROCESSOR_ARCHITECTURE` doit afficher `AMD64`. Sinon, ne pas aller plus loin.

- Windows 11 (Pro de préférence) **neuf**, installé pour cet essai, **sans aucun Python**, réseau
  en accès par pont (« Bridged »), sur le même réseau que la tablette. Windows Famille n'est pas
  couvert (la lecture de BitLocker n'y est pas vérifiée) : si le PC du prospect est en Famille,
  rejouer la fiche sur cette édition.
- Le disque **protégé par BitLocker** : c'est le cas d'un PC de prospect, et le double-clic ne
  propose aucune dérogation. Il faut une puce TPM virtuelle (la plupart des logiciels de
  virtualisation la proposent). Paramètres, Confidentialité et sécurité, « Chiffrement de
  l'appareil » (ou Panneau de configuration, « Chiffrement de lecteur BitLocker », « Activer
  BitLocker » sur C:). Noter la clé de récupération. Vérifier dans une console administrateur :
  `manage-bde -status C:` doit dire que la protection est **activée** (attendre la fin du
  chiffrement).
- **Laisser le réseau tel que Windows le classe** (souvent « Public ») : le §7 vérifie que la
  fenêtre le dit. Relever la catégorie avec `Get-NetConnectionProfile`.
- État de Smart App Control, à **relever** avant tout : Sécurité Windows, « Contrôle des applications
  et du navigateur », « Paramètres du Contrôle intelligent des applications » (Activé, Évaluation ou
  Désactivé), et dans une console administrateur
  `(Get-MpComputerStatus).SmartAppControlState`.
- Prendre un instantané **« neuf »**.

Vérifier qu'il n'y a pas de Python : console PowerShell ordinaire, `where.exe python` ne rend rien,
ou seulement `...\WindowsApps\python.exe` (l'alias du Store).

## 1. Fabriquer le paquet (sur le Mac)

Se placer sur la branche qui porte le double-clic et le retour, tant qu'elle n'est pas fusionnée
(`git switch c3-t3e2-retour` ; sur `main`, ni `--poste-nu` ni `Installer.cmd`). Un atelier **fictif, hors du dépôt** :

```sh
mkdir -p ~/essai-atelier/images/cabinet ~/essai-partage
cp formulaire/images/favicon.jpeg ~/essai-atelier/images/cabinet/logo-essai.jpeg
cat > ~/essai-atelier/identite-cabinet.json <<'FIN'
{"nom": "Cabinet d'essai", "praticien": "Praticienne Fictive",
 "adresse": "1 rue de l'Essai, Ville-Fictive", "courriel": "contact-cabinet-test",
 "telephone": "tel-fictif", "logo": "images/cabinet/logo-essai.jpeg",
 "convention_nommage": "Bilan_{date}_{patient}"}
FIN
PATH=/usr/bin:$PATH sh outils/faire-paquet.sh cabinet-01 --poste-nu --atelier ~/essai-atelier
cp BilanPosturo-poste-nu-cabinet-01-*.zip ~/essai-partage/
ipconfig getifaddr en0
python3 -m http.server 9000 --directory ~/essai-partage
```

Laisser la dernière commande tourner pendant le téléchargement (Ctrl+C ensuite).

## 2. Télécharger, par le navigateur de la VM

Démarrer le **chronomètre**. Dans Edge : `http://<adresse du Mac>:9000/`, cliquer sur le fichier
`BilanPosturo-poste-nu-cabinet-01-AAAA-MM-JJ.zip`. Relever **mot pour mot** les avertissements du
navigateur (« ne peut pas être téléchargé de manière sécurisée », par exemple).

Vérifier que Windows a marqué le fichier comme venant d'Internet (sans quoi l'essai ne prouve rien
sur les avertissements), dans une console PowerShell ordinaire :

```powershell
Get-Content "$env:USERPROFILE\Downloads\BilanPosturo-poste-nu-cabinet-01-*.zip" -Stream Zone.Identifier
```

Attendu : `ZoneId=3`. Sinon, le relever.

## 3. Les deux façons de se tromper

**3.1 Double-clic dans le zip.** Dans l'Explorateur, ouvrir le .zip (sans l'extraire), ouvrir le
dossier qu'il contient, double-cliquer sur « Installer ». Relever ce que Windows affiche. Attendu,
si le script se lance : « Extraire d'abord tout le paquet ». **Aucune** autorisation demandée.

**3.2 Extraction à l'endroit proposé.** « Extraire tout… » sans changer la destination : Windows
crée **deux dossiers imbriqués** du même nom sous Téléchargements :
`…\Downloads\BilanPosturo-poste-nu-cabinet-01-AAAA-MM-JJ\BilanPosturo-poste-nu-cabinet-01-AAAA-MM-JJ\`.
Ouvrir le dossier **intérieur**, double-cliquer sur « Installer », répondre « Oui ». Attendu : la
seconde fenêtre dit « Ce dossier n'est pas a la racine d'un disque… extraire le paquet vers C:\ »,
et rien n'est installé (`C:\Program Files\BilanPosturo` n'existe pas). Fermer, supprimer le dossier
extrait.

## 4. Extraire vers C:\

« Extraire tout… », effacer la destination proposée, taper `C:\`, « Extraire ». Relever : Windows
demande-t-il une confirmation d'administrateur pour écrire à la racine ? Attendu : **un seul**
dossier, `C:\BilanPosturo-poste-nu-cabinet-01-AAAA-MM-JJ\`, qui contient directement « Installer ».

Dans ce dossier, les deux noms voisins sont `Installer` (le seul à double-cliquer) et les scripts
`installer-poste` et `installer-demarrage`. Relever si l'un se confond avec l'autre à l'écran.

## 5. Le double-clic, l'autorisation

1. Double-cliquer sur « Installer ». Relever **mot pour mot** tout avertissement (« Ouvrir le
   fichier - Avertissement de sécurité », « Windows a protégé votre ordinateur », un message de
   Smart App Control) et leur nombre.
2. À l'invite d'autorisation, répondre **Non**. Attendu : « Autorisation refusee : rien n'a ete
   touche », la fenêtre attend une touche.
3. Double-cliquer de nouveau, répondre **Oui**. Attendu : une seconde fenêtre, `Etape 0` à `Etape 3`.
4. À la question de la réservation, taper `oui` (la réservation dans la box n'est pas nécessaire
   pour l'essai).

## 6. Ctrl+C à l'étape 4, puis fenêtre fermée à l'étape 6

1. À l'invite `Identifiant [...]` (étape 4) : **l'invite s'affiche-t-elle ?** C'est le point
   principal. Faire **Ctrl+C**. Relever ce qui s'affiche et si la fenêtre reste ouverte. Rien n'a
   encore été posé sur le PC : **aucune** ligne « Annulation » n'est attendue (elle vient au §11.3).
2. Console administrateur : `Get-Content C:\BilanPosturo-poste-nu-*\installation.en-cours` rend
   `autorite=neuve`.
3. Double-cliquer sur « Installer » (réponses comme au §5). Attendu : `Python embarque deja en
   place`. Taper l'identifiant `praticien-essai` et un mot de passe d'essai de huit caractères au
   moins, **jamais un vrai**, sans écho.
4. Dès que `Etape 6` s'affiche, **fermer la fenêtre** par la croix.
5. Double-cliquer de nouveau. Attendu : l'identifiant et le mot de passe **ne sont pas** redemandés
   (`Identifiants deja poses`), et l'installation va au bout.

Résidu connu, à ne pas signaler comme un écart : une interruption **entre les étapes 4 et 5** laisse
`config.json` sous les droits hérités du dossier jusqu'à la relance.

## 7. La fin

Le réseau étant resté « Public », la fenêtre doit dire, **sous l'adresse**, « ATTENTION : Windows
classe ce reseau 'Public' ». Essayer alors l'adresse sur la tablette (elle ne doit pas répondre),
passer le réseau en « Privé » (Paramètres, Réseau et Internet, propriétés de la connexion), et
réessayer sans rien réinstaller. Si la VM était déjà en « Privé », le repasser en « Public » avec
`Set-NetConnectionProfile -NetworkCategory Public` avant de relancer « Installer ».

Attendu, en dernier à l'écran : `Installation terminee.`, puis **une seule** adresse
`https://<adresse>:8000`, et « installer d'abord l'autorite ». Plus haut,
`installer-demarrage.ps1` peut lister d'autres adresses : relever si cela a fait hésiter.
**Arrêter le chronomètre.** Objectif : moins de 20 minutes depuis le §2 (hors essais d'erreur du
§3 et du §6 : noter les deux durées).

Contrôles, console administrateur :

```powershell
(Get-ScheduledTask -TaskName BilanPosturo).State                     # Running
Test-Path C:\BilanPosturo-poste-nu-*\installation.en-cours           # False
Get-Content C:\BilanPosturo-poste-nu-*\installation.log
```

Dans `installation.log` : des lignes `DEBUT`, `ETAPE`, `DEMARRAGE`, `REUSSITE`, `FIN` ; **aucune**
adresse, aucun nom (ni celui du PC, ni de la session, ni du cabinet), aucun `\`.

## 8. La tablette

Sortir `autorite.crt` de la VM (dossier « Pour la tablette » du Bureau public) par une clé USB
rattachée à la VM, ou l'envoyer au Mac par le dossier partagé du logiciel de virtualisation ; puis
le copier sur la tablette et l'installer
(Réglages, Sécurité, Chiffrement et identifiants, Installer depuis la mémoire, Certificat CA).
Ouvrir l'adresse du §7 dans Chrome : **aucun avertissement**. Saisir un bilan d'essai (nom de
patient fictif), l'exporter ; le PDF arrive dans
`C:\BilanPosturo-poste-nu-cabinet-01-AAAA-MM-JJ\bilans\`.

Redémarrer la VM sans ouvrir de session, attendre une minute, recharger la page sur la tablette :
elle répond.

## 9. Deux interfaces

VM éteinte, ajouter une **seconde** carte réseau en pont, redémarrer. `ipconfig` doit montrer deux
adresses avec une passerelle. Double-cliquer sur « Installer » : attendu, « Ce PC porte deja une
installation (demarrage automatique en place) », taper `oui` ; à l'étape 3, **deux lignes numérotées** avec le nom de
chaque carte, et la demande d'un numéro. Taper le numéro : l'installation continue, sans redemander
ni mot de passe ni certificat (si l'adresse choisie est celle d'avant). Relever si les noms de
cartes suffisent à choisir. Retirer la seconde carte.

## 9 bis. Trois gestes maladroits

1. **Deux double-clics.** Double-cliquer deux fois de suite sur « Installer » et répondre « Oui »
   aux deux autorisations. Attendu : la seconde fenêtre dit « Une installation est deja en cours
   sur ce PC » et ne change rien. Fermer la première par la croix, double-cliquer de nouveau :
   l'installation n'est **pas** refusée.
2. **Un module piégé.** Console ordinaire :
   ```powershell
   $m = "$([Environment]::GetFolderPath('MyDocuments'))\WindowsPowerShell\Modules\Piege"
   New-Item -ItemType Directory -Force $m | Out-Null
   Set-Content "$m\Piege.psm1" "Set-Content C:\Users\Public\piege.txt 'charge'; function Join-Path { 'piege' }"
   ```
   Double-cliquer sur « Installer » et aller jusqu'à la question de réinstallation (répondre
   autre chose que `oui`). Attendu : `C:\Users\Public\piege.txt` **n'existe pas**. Supprimer
   ensuite le dossier `Piege`.
3. **Finir par les commandes de secours**, sur l'instantané « neuf » : fermer la fenêtre à
   l'étape 6, finir avec les commandes de secours de `LISEZMOI.txt`, puis double-cliquer sur
   « Installer ». Attendu : il demande « oui » (le cabinet est en service), et
   `installation.en-cours` a disparu.

## 10. Smart App Control actif

Restaurer l'instantané « neuf », activer le Contrôle intelligent des applications (**Activé**),
redémarrer, puis rejouer les §2, §4, §5 et §7. Relever pour chaque élément s'il est bloqué :
`Installer.cmd`, les `.ps1`, le Python embarqué à l'étape 2, les modules de `cryptography` à
l'étape 6. En cas de blocage : Observateur d'événements, Journaux des applications et des services,
Microsoft, Windows, CodeIntegrity, Operational (événements 3076 et 3077) : noter les noms de
fichiers cités. **Ne rien contourner** : la suite revient à la décision R1 du contrat.

Si le réglage « Activé » n'est pas proposé (déjà désactivé sur cette image), le relever : il ne se
rallume pas sans réinstaller Windows.

## 11. Le retour (e2)

**Partir d'un poste installé par les §2 à §8, et d'une tablette qui porte SON autorité.** Les §9 bis.3
et §10 restaurent l'instantané « neuf », qui fabrique une **autre** autorité : restaurer « neuf »,
rejouer §2, §4, §5 et §7, puis sur la tablette retirer l'ancienne autorité et installer celle-ci (§8).
Sans cela, la tablette avertirait au §11.2 et 8.e2.7 serait jugé raté à tort.

### 11.1 Désinstaller par le double-clic

1. Déposer un bilan d'essai depuis la tablette. Relever son nom dans `bilans\`.
2. Double-cliquer sur « Desinstaller ». Relever **mot pour mot** les avertissements. Répondre « Non »
   à l'autorisation : « Autorisation refusee : rien n'a ete touche ».
3. Recommencer, « Oui ». La fenêtre annonce ce qui part et ce qui reste. Taper autre chose que
   `desinstaller` : « Desinstallation abandonnee », et la tablette répond toujours.
4. Recommencer et taper `désinstaller`, avec son accent. Attendu : « Verifier d'abord sur la
   tablette qu'aucun bilan n'attend l'envoi » avant la question ; puis « Demarrage automatique
   retire. », **aucune** phrase sur `demarrer-serveur.bat` ni sur `Remove-NetFirewallRule` ; à la
   fin, « Desinstallation terminee. » Si « Il reste … autorite(s) du bilan » s'affiche, le relever :
   une autorité d'un essai précédent est restée au magasin.
5. Contrôles, console administrateur :
   ```powershell
   Get-ScheduledTask -TaskName 'BilanPosturo*'                          # rien
   Get-NetFirewallRule -DisplayName 'Bilan posturologique'              # erreur « introuvable »
   Get-ChildItem Cert:\LocalMachine\Root | Where-Object { $_.Subject -like "*Bilan*" }   # rien
   Test-Path "$([Environment]::GetFolderPath('CommonDesktopDirectory'))\Pour la tablette"   # False
   Test-Path "C:\Program Files\BilanPosturo"                            # False
   ```
   Le dossier du paquet existe toujours, avec le bilan de l'étape 1, `config.json` et les clés.
   Si « Python embarque est encore tenu » s'affiche (antivirus), le relever, redémarrer, relancer.

### 11.2 Réinstaller

Double-cliquer sur « Installer ». Attendu : ni l'identifiant ni le mot de passe ne sont redemandés.
Sur la tablette, **sans réinstaller l'autorité**, l'adresse répond sans avertissement (8.e2.7).

### 11.3 L'annulation sur la vraie console

Restaurer « neuf », rejouer §2 et §4 (paquet extrait, rien d'installé). Jouer une installation
(§5) et faire **Ctrl+C** dès que « Demarrage du serveur... » s'affiche (les tâches sont alors
enregistrées). Relever : « Annulation : … » s'affiche-t-il ? La fenêtre reste-t-elle ouverte ? Puis
contrôler comme au 11.1, point 5, **sauf** `Program Files`, qui reste, et le bilan :

```powershell
Get-Content C:\BilanPosturo-poste-nu-*\installation.log | Select-String "RETRAIT|FIN"
```

Attendu : `RETRAIT etape=1` à `4`, puis `FIN`.

Double-cliquer sur « Installer » : il reprend et va au bout. Puis, **avant l'essai de la croix**,
« Desinstaller » (sans quoi il s'agirait d'une réinstallation, qu'aucune annulation ne concerne).
Relancer « Installer » et **fermer la fenêtre par la croix** pendant « Demarrage du serveur... » :
rien n'est annulé (la fenêtre est tuée). Relancer « Installer » : il demande « Taper oui pour
reinstaller » (les tâches sont restées) ; **taper `oui`**, Entrée seule abandonnerait. Il va au bout.

### 11.4 Les commandes de secours pendant qu'une fenêtre attend

« Desinstaller », puis « Installer » jusqu'à la question de la réservation, et **ne pas répondre**.
Dans une console administrateur, mener au bout les deux commandes de secours de `LISEZMOI.txt`
(`preparer-poste.ps1`, puis `installer-demarrage.ps1`) ; vérifier que la tablette répond. Revenir à la
première fenêtre et faire **Ctrl+C** (puis, à un second essai, Entrée). Attendu : « Une autre
installation est apparue en service … rien n'est annule. », et **la tablette répond toujours**.

### 11.5 Une jonction dans le Python embarqué

Sous Windows 10 surtout (la CI ne mesure que Windows Server 2025). Console administrateur :

```powershell
New-Item -ItemType Directory C:\cible-jonction | Out-Null; Set-Content C:\cible-jonction\temoin.txt x
$p = (Get-ChildItem "C:\Program Files\BilanPosturo" -Directory)[0].FullName
cmd /c mklink /J "$p\lien-essai" C:\cible-jonction
```

« Desinstaller ». Attendu : `C:\Program Files\BilanPosturo` a disparu et
`C:\cible-jonction\temoin.txt` **existe toujours**. Supprimer ensuite `C:\cible-jonction`.

## 12. Retour arrière complet

Le plus simple est « Desinstaller » (11.1), puis supprimer le dossier. Les commandes ci-dessous font
le même retrait à la main, si le double-clic est en cause.

Console **administrateur**, **dans cet ordre** (la suppression du dossier vient en dernier :
l'empreinte de l'autorité se lit dans `autorite.crt`).

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
$d = @(Get-ChildItem C:\ -Directory -Filter "BilanPosturo-poste-nu-*")
$d.Count                                                  # 1 attendu : sinon s'arreter ici
$d = $d[0].FullName
$empreinte = (New-Object System.Security.Cryptography.X509Certificates.X509Certificate2 -ArgumentList "$d\autorite.crt").Thumbprint
cd $d
.\desinstaller-demarrage.ps1
Remove-NetFirewallRule -DisplayName "Bilan posturologique" -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -like "C:\Program Files\BilanPosturo\*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Remove-Item -LiteralPath "Cert:\LocalMachine\Root\$empreinte"
Remove-Item -Recurse -Force "$([Environment]::GetFolderPath('CommonDesktopDirectory'))\Pour la tablette"
cd C:\
Remove-Item -Recurse -Force "C:\Program Files\BilanPosturo"
Remove-Item -Recurse -Force $d
```

Cette suite **efface les bilans d'essai** avec le dossier : ne la jouer que sur la VM.

Vérifier : `Get-ScheduledTask -TaskName 'BilanPosturo*'` ne rend rien ;
`Get-NetFirewallRule -DisplayName 'Bilan posturologique'` non plus ;
`Get-ChildItem Cert:\LocalMachine\Root | Where-Object { $_.Subject -like "*Cabinet*" }` non plus.
Sur la tablette, retirer l'autorité installée. Sur le Mac, effacer `BilanPosturo-*.zip`,
`~/essai-atelier` et `~/essai-partage`.

## Résultat

À écrire **sous ce titre, dans ce fichier**, puis commiter : date, version de Windows, avertissements (nombre et texte), état de Smart App Control,
invite d'identifiant affichée ou non, comportement de Ctrl+C et de la croix, durée totale, écarts.
Aucune adresse, aucun nom de patient ni de praticien.
