# Recette d'installation d'un cabinet

Liste de contrôle de l'installation sur le PC du cabinet. Elle est amorcée par
C4-T6 (chiffrement) ; C3-T4 l'étendra aux autres étapes.

## Étape : droits de ce que SYSTEM exécute (bloquante, C3-T3b)

La tâche du serveur s'exécute sous SYSTEM. Tant qu'un compte ordinaire peut modifier ce
qu'elle exécute, un programme lancé dans la session du praticien devient SYSTEM au
redémarrage suivant, et peut détourner chaque bilan saisi sur la tablette.

1. **Python pour tous les utilisateurs** : installer Python (python.org) avec
   « Customize installation » puis « Install Python for all users » ; il se place sous
   `C:\Program Files`. Un Python installé pour l'utilisateur seul (le défaut de
   l'installateur de python.org) est refusé.
2. **Vérifier sans rien modifier** : `.\installer-demarrage.ps1 -Verifier`. Le contrôle
   refuse, en une ligne, un Python modifiable par un compte ordinaire (lui, ou l'un de ses
   dossiers parents), l'alias du Microsoft Store, un `dossier_pdf` sous `formulaire\` ou sur
   un lecteur réseau, un port tenu par un autre programme. S'il refuse un Python, soit le
   réinstaller « pour tous », soit donner le chemin d'une installation qui l'est :
   `.\installer-demarrage.ps1 -Python "C:\Program Files\Python313\pythonw.exe"`.
   **Aucune dérogation.**
3. **Installer** : l'installateur pose les droits du dossier de l'application, les relit
   (refus si un compte non sûr peut encore écrire), puis fait vérifier le dossier des bilans
   par SYSTEM lui-même (tâche jetable `BilanPosturo-Sonde`, retirée aussitôt), et ne
   déclare l'installation finie que quand `/sante` répond avec un certificat signé par
   l'autorité du cabinet. Un refus a lieu **avant** l'arrêt de la tâche existante.
4. **Constater** (console administrateur) : `icacls C:\BilanPosturo` ne montre ni
   « Utilisateurs authentifiés » ni « Utilisateurs » avec autre chose que `(RX)` ;
   `icacls C:\BilanPosturo\config.json` ne montre que SYSTEM et Administrateurs ;
   `Get-ScheduledTask -TaskName "BilanPosturo*"` ne montre **pas** `BilanPosturo-Sonde`.
5. **Au quotidien** : les commandes qui écrivent dans le dossier se lancent en console
   administrateur **avec le chemin complet du `python.exe` contrôlé** (à côté du `pythonw.exe` de la
   ligne `Python :`), jamais le Python du `PATH`, que rien n'a contrôlé :
   `demarrer-serveur.bat "C:\Program Files\Python313\python.exe"` ou
   `& "C:\Program Files\Python313\python.exe" serveur\serveur.py --config`.
   Le dossier de l'application est à la **racine d'un disque** (`C:\BilanPosturo`), jamais sous
   Téléchargements ou Documents : l'installateur refuse un dossier dont un parent est renommable.
6. **Si un droit gêne** (le praticien ne peut plus ouvrir un fichier du dossier) : désinstaller
   d'abord la tâche (`.\desinstaller-demarrage.ps1`), puis, console administrateur,
   `icacls C:\BilanPosturo /inheritance:e` ; `mise-a-jour\` n'est pas touché. **Ce geste rouvre la
   faille** : l'héritage de `C:\` rend `serveur\` modifiable par les utilisateurs authentifiés.
   Ce geste ne touche pas la configuration ni les clés, réservées par l'installateur. Pour les
   rouvrir, ensuite : `icacls C:\BilanPosturo\config.json /reset`, puis de même sur `cle.pem` et
   `autorite-cle.pem`. **Cela rouvre à tous les comptes du PC, en lecture et en écriture,**
   l'empreinte du mot de passe, l'identité du cabinet et les clés privées.
   Relancer l'installateur dès que la cause est levée.

## Étape : chiffrement du disque (bloquante)

Les bilans sont des données de santé. Un PC volé dont le disque est en clair,
c'est tous les bilans du cabinet lisibles : `installer-demarrage.ps1` refuse donc
de s'achever si le volume qui porte `dossier_pdf` (clé du `config.json`, défaut
`bilans` à la racine de l'application) n'est pas protégé.

1. **Vérifier sans rien modifier**, console PowerShell administrateur, dans le
   dossier de l'application :
   `.\installer-demarrage.ps1 -Verifier`
   La ligne `Chiffrement :` dit `chiffre`, `non chiffre` ou `non verifiable`, et
   un avertissement signale si l'installation serait refusée. Un dossier sur un
   chemin réseau (UNC) ou sur un lecteur réseau est « non vérifiable » : le
   volume est celui d'un autre PC, et on ne devine pas.
2. **Activer le chiffrement** si besoin : BitLocker (Windows Pro) ou
   « Chiffrement de l'appareil » (Paramètres > Confidentialité et sécurité).
   Le script constate, il n'active rien.
3. **Sauvegarder la clé de récupération chez le praticien** (impression rangée
   avec ses documents, ou son compte Microsoft à lui). **Jamais chez l'éditeur** :
   avec cette clé, le disque entier se lit.
4. Relancer l'installation, puis `-Verifier` : `Chiffrement : chiffre`.

### Dérogation

Si le chiffrement est réellement impossible (poste de démonstration, édition de
Windows sans chiffrement, accord écrit du praticien) :

`.\installer-demarrage.ps1 -DerogationChiffrement "motif précis"`

Le motif ne peut pas être vide. La dérogation est consignée, une ligne par
installation, dans `derogation-chiffrement.txt` à la racine de l'application :
date, volume (une lettre), état constaté, motif. Rien d'un patient, aucun chemin
de bilan. Ce fichier n'est pas versionné et reste sur le PC.

### À savoir

- Le contrôle n'a lieu qu'**à l'installation**. Un PC déjà installé, qui
  redémarre ou dont le serveur redémarre, n'est jamais rendu injoignable par lui.
- Au cabinet pilote, rien ne change tant qu'on ne relance pas l'installation. À la
  visite C1-T4b, si le PC n'est pas chiffré : activer BitLocker, ou relancer avec
  la dérogation motivée.
