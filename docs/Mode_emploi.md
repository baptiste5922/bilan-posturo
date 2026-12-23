# Bilan posturologique — mode d'emploi

Système de saisie des bilans sur tablette, avec enregistrement automatique sur
le PC du cabinet.

---

## 1. Chaque matin — rien à faire

Le serveur démarre avec le PC et se relance tout seul s'il s'arrête. Aucune
fenêtre à ouvrir, rien à laisser tourner.

### Vérifier qu'il répond, en cas de doute

Depuis la tablette ou depuis le PC, ouvrir :

```
https://192.168.1.13:8000/sante
```

La réponse `{"etat":"ok"}` signifie que le serveur tourne. C'est la seule
vérification utile : elle répond même sans identifiant.

### Le relancer à la main

Si la tablette n'arrive pas à se connecter, sur le PC, dans PowerShell :

```powershell
Start-ScheduledTask -TaskName BilanPosturo
```

Pour voir un éventuel message d'erreur, double-cliquer plutôt sur
`demarrer-serveur.bat` : le serveur s'exécute alors dans une fenêtre visible.

| Message | Que faire |
|---|---|
| `Port 8000 indisponible` | Le serveur tourne déjà, il n'y a rien à faire. |
| `certificat.pem introuvable` | Voir la section Maintenance. |
| `config.json absent` | Voir la section Maintenance. |
| `Refus de démarrer : le dossier formulaire mène…` | Voir la section Maintenance ; ne pas déplacer ni remplacer le dossier `formulaire` par un raccourci. |
| `Refus de démarrer : le dossier des bilans (dossier_pdf) se trouve dans le dossier formulaire…` | Voir la section Maintenance ; dans `config.json`, remettre `"dossier_pdf": "bilans"`, puis relancer la tâche. |

---

## 2. Pendant la consultation — remplir le bilan

Sur la **tablette**, toucher le raccourci **Bilan posturo** sur l'écran
d'accueil.

Au premier lancement de la journée, la tablette demande un identifiant et un
mot de passe : ce sont ceux du cabinet, à saisir une seule fois par session.

Remplir le formulaire. Les annotations au stylet sur les schémas de squelette
et les empreintes sont enregistrées dans le PDF final.

> **Le brouillon est sauvegardé automatiquement.** Si la tablette s'éteint ou
> que Chrome se ferme, la saisie est proposée en haut de la page au lancement
> suivant. **Restaurer** la remet à l'écran ; ce qui s'y trouvait prend sa place
> en haut. **Ignorer** efface le bilan proposé, et lui seul. On peut commencer
> un autre bilan sans choisir : le bilan proposé est alors gardé 30 jours. S'il
> est parti sur le PC sans que la page de son export ait été fermée, il s'efface
> à la prochaine ouverture.
>
> Un message rouge qui parle du **brouillon** (« Un brouillon illisible a été
> écarté », « Bilan restauré, sauf … », « Ce brouillon ne correspond pas… »,
> « La restauration du brouillon a échoué… ») concerne seulement la saisie
> précédente : le formulaire fonctionne, il n'y a pas lieu de passer au
> formulaire de secours. Vérifier ce qui a été repris, et compléter ou
> ressaisir ce qui manque (par exemple un trait qui n'a pas pu être relu).

> **Si le formulaire ne s'affiche pas, ou qu'un message rouge le dit,**
> toucher le favori **« Formulaire — secours V1 »** — ou, s'il a disparu,
> ajouter `index-v1.html` à la fin de l'adresse habituelle. C'est le même
> formulaire, le même brouillon, le même dépôt ; la saisie en cours est
> reprise.

---

## 3. En fin de consultation — générer le bilan

Toucher le bouton de génération du PDF en bas du formulaire. Deux choses se
produisent :

1. Le PDF part vers le PC et arrive dans `C:\Bilan_entrants`
2. Une copie est téléchargée sur la tablette

Avec un dossier choisi, un second bilan du même patient le même jour s'appelle
« …-2.pdf » : le premier reste.

Un bandeau de couleur dit ensuite où est le bilan :

- **Vert** — le bilan est arrivé sur le PC. « Plus aucun bilan en attente
  d'envoi » dit seulement que rien n'attend : si le bandeau des bilans (plus
  bas) est affiché, il reste un geste à faire.
- **Orange, « Pas encore sur le PC »** — le bilan est gardé dans la tablette et
  **partira tout seul** : laisser la page ouverte. Le message dit pourquoi (le PC
  ne répond pas, la connexion a été coupée, le mot de passe est demandé, le PC
  n'arrive pas à enregistrer…) et, s'il y a quelque chose à faire, quoi. Ne pas
  regénérer le PDF. Quand le bilan part, le message devient vert : « Le bilan en
  attente est maintenant sur le PC ».
- **Orange, « La copie sur la tablette a échoué »** — le bilan est bien sur le
  PC ; seule la copie de la tablette manque.
- **Rouge** — lire le message, il dit quoi faire :
  - « le PC l'a refusé » ou « Le PC a refusé un bilan » : ce bilan n'est pas sur
    le PC et ne partira pas tout seul. Transférer à la main le PDF gardé sur la
    tablette ; s'il n'y est pas, refaire le bilan.
  - « Il n'est pas sur le PC et ne partira pas tout seul » : ne pas fermer la
    page, vérifier que le PDF s'ouvre sur la tablette, puis le transférer à la
    main ; s'il n'y est pas, refaire le bilan.
  - « Il est gardé dans la tablette : fermez complètement le navigateur » : la
    tablette n'arrive plus à relire ses bilans en attente. Fermer Chrome
    entièrement, puis rouvrir le formulaire.
  - « La copie sur la tablette a échoué, et le bilan n'est pas encore sur le
    PC » : laisser la page ouverte.
  - « Le bilan n'est enregistré nulle part » : ne pas fermer la page, la saisie
    est toujours à l'écran ; prévenir le support.
  - « La création du PDF a échoué » : la saisie n'est pas perdue, réessayer.

**Le bandeau des bilans**, en haut de la page, reste affiché tant qu'un bilan
demande quelque chose. Il ne nomme personne.

- « … en attente d'envoi vers le PC » : ils partiront tout seuls. Le bouton
  **Réessayer maintenant** force une tentative sans attendre.
- « … ne partira pas tout seul : transférez le PDF de la tablette à la main » :
  un geste est nécessaire. **Voir lesquels** affiche les noms (après un
  rechargement, seulement la date et l'heure) ; la liste se referme seule au bout
  de 30 secondes, sans rien retirer. Une fois les PDF copiés sur le PC, toucher
  **C'est fait** et confirmer : seuls les bilans affichés sont retirés. Exporter
  de nouveau le même patient ne les retire pas. **Si un PDF n'est pas sur la
  tablette, refaire le bilan.** Si la tablette n'a plus de place (« La
  sauvegarde automatique ne fonctionne pas »), ce rappel disparaît quand la page
  se ferme : noter le nom du patient et prévenir le support avant.
- « … n'est enregistré nulle part » : ni le PC ni la tablette n'ont le PDF.
  Prévenir le support.
- « Ne fermez pas cette page : la saisie y est encore » : la seule trace sûre
  d'un bilan est à l'écran, ou en haut de la page après « Restaurer ». Ne pas
  fermer ni recharger la page. « Nouveau bilan » et « Ignorer » préviennent
  avant d'effacer cette saisie.
- Pour envoyer une capture d'écran au support, **capturer le bandeau des bilans,
  pas la liste** : la liste porte des noms de patients.
- « liste illisible » : fermer entièrement Chrome puis rouvrir le formulaire ;
  si cela revient, prévenir le support.

**Ne jamais effacer les données du navigateur** : les bilans en attente et le
bandeau des bilans à transférer y sont.

> **Ce qui garde les bilans en attente, c'est la page ouverte.** Les bilans
> sont conservés dans la tablette et survivent à une fermeture de Chrome,
> mais l'envoi ne reprend qu'au rechargement du formulaire. En fin de journée,
> laisser la page ouverte jusqu'à disparition du bandeau.
>
> Rechargée pendant que le PC est éteint, la page ne s'affiche pas : le
> navigateur montre une erreur, sans bandeau. Les bilans en attente ne sont pas
> perdus ; ils repartent au prochain chargement réussi, PC allumé.

> **Un cadre « abonnement » en haut de la page** (cabinets abonnés seulement). Il
> n'apparaît que si l'abonnement du cabinet touche à sa fin ou si la licence est à
> vérifier ; il n'est jamais dans le PDF.
>
> - **« L'abonnement de ce poste a pris fin le … L'export des bilans reste possible
>   jusqu'au … (N jours). »** — l'abonnement est terminé, mais rien ne change pendant
>   le délai indiqué : exporter comme d'habitude, et prévenir le support pour le
>   renouveler.
> - **« … L'export des nouveaux bilans est suspendu (dernier jour d'export : …). Vos
>   bilans déjà produits ne sont pas touchés. »** — le délai est passé : la saisie, le brouillon et
>   les bilans déjà produits ou en attente d'envoi ne sont pas touchés, mais un
>   **nouveau** PDF ne peut plus être fabriqué avant le renouvellement. Un message
>   rouge le dit au toucher du bouton, avec « Votre saisie est conservée ». Prévenir le
>   support : une licence neuve se pose en deux minutes, sans rien perdre.
> - **« La licence de ce poste est à vérifier. L'export reste possible. »** — un
>   fichier manque ou ne se lit pas, ou l'heure de la tablette et celle du PC ne
>   s'accordent pas : vérifier l'heure de la tablette, et prévenir le support. Rien
>   n'est refusé.
>
> **Vos bilans ne sont jamais touchés par l'abonnement** : ceux déjà produits sont sur
> le PC et sur la tablette, ceux en attente partent seuls, et la saisie en cours reste
> dans le brouillon.

---

## 4. En fin de journée — classer les bilans

C'est l'étape à ne pas oublier. Elle prend deux minutes.

### Sur le PC

Ouvrir `C:\Bilan_entrants` : les bilans de la journée s'y trouvent, nommés
`Bilan_2026-08-22_Dupont-Lea.pdf`.

Les déplacer vers le dossier de classement définitif (par patient, par année —
selon l'organisation du cabinet). `C:\Bilan_entrants` doit être **vide** en fin
de journée : c'est ce qui permet de voir d'un coup d'œil ce qui reste à
classer.

### Sur la tablette

Les copies téléchargées s'accumulent dans **Téléchargements**. Elles font
double emploi avec celles du PC.

Ouvrir l'application **Fichiers** → **Téléchargements**, sélectionner les PDF
commençant par `Bilan_`, et les supprimer.

> **Pourquoi supprimer ?** Ces copies contiennent des données de santé. Une
> tablette est plus facilement perdue ou volée qu'un PC fixe : moins elle en
> conserve, mieux c'est. La copie de référence est celle du PC.

À faire une fois par semaine au minimum.

---

## 5. Vérification hebdomadaire

Le vendredi, contrôler que le nombre de bilans classés correspond au nombre de
consultations de la semaine.

Ouvrir d'abord le formulaire : cela relance l'envoi des bilans en attente et
montre le bandeau des bilans. Un bilan que le PC n'a pas reçu y est soit « en
attente », soit « à transférer à la main » (refusé par le PC, ou impossible à
garder dans la tablette).

Si un bilan manque malgré tout, la copie locale se trouve dans les
Téléchargements de la tablette et peut être transférée à la main.

---

## Maintenance — pour Baptiste

### Le démarrage automatique

Installé une fois pour toutes, en administrateur :

```powershell
.\installer-demarrage.ps1
```

Il crée **deux** tâches planifiées, toutes deux sous le compte SYSTEM :
`BilanPosturo` (démarrage du PC, relance automatique jusqu'à cinq fois) et
`BilanPosturo-MiseAJour`, le client de mise à jour (`python serveur\maj.py verifier`,
trois minutes après le démarrage puis toutes les heures, une heure d'exécution au plus).
La seconde **ne fait rien tant qu'aucune adresse de mise à jour n'est écrite** dans
`config.json` (aucune connexion : voir `docs/mise-a-jour.md`). L'installateur crée aussi la
règle de pare-feu. Pour revenir au lancement manuel : `.\desinstaller-demarrage.ps1`, qui
retire d'abord la tâche de mise à jour et **refuse** tant qu'elle tourne (réessayer dans
quelques minutes).

**Après une mise à jour, fermer tous les onglets du formulaire sur la tablette avant
d'ouvrir la version neuve.** Un onglet resté sur l'ancienne réécrit son brouillon : à
force de saisir dedans, les bilans s'accumulent en haut de la page.

**Droits (C3-T3b).** La tâche exécute, sous SYSTEM, `pythonw.exe` et `serveur\serveur.py` :
l'installateur refuse donc de l'enregistrer tant qu'un compte ordinaire peut modifier le
Python lancé, ses dossiers parents, le dossier de l'application, `serveur\` ou `formulaire\`.
Python doit être installé **pour tous les utilisateurs** (`C:\Program Files\Python3xx`) ;
sinon l'installateur refuse avec un message qui nomme le geste, et `-Python <chemin de
pythonw.exe>` désigne une installation qui l'est. **Aucune dérogation** : il n'y a pas de motif
d'exécuter sous SYSTEM un code que l'utilisateur peut modifier. L'installateur pose ensuite
lui-même des droits restreints (SYSTEM et administrateurs : contrôle total ; utilisateurs :
lecture ; `config.json`, `cle.pem` et `autorite-cle.pem` : SYSTEM et administrateurs seulement ;
`bilans\` : modification pour les utilisateurs, le praticien garde ses PDF), les relit, puis
vérifie que `dossier_pdf` est inscriptible **par SYSTEM** (une tâche jetable
`BilanPosturo-Sonde`, retirée aussitôt) et, en fin, que `/sante` répond avec un certificat
signé par l'autorité du cabinet. `mise-a-jour\` n'est jamais touché.

**Où placer le dossier.** À la racine d'un disque (`C:\BilanPosturo`), jamais sous
Téléchargements, Documents ou Bureau : l'installateur contrôle aussi les **parents** du dossier de
l'application, et refuse tant qu'un compte ordinaire peut en renommer un (un programme de sa session
poserait alors un autre `BilanPosturo`, exécuté ensuite par SYSTEM). Même contrôle pour les parents
de Python, qui ne doit pas non plus être un environnement virtuel (`pyvenv.cfg`).

**Conséquence au quotidien :** le dossier de l'application n'est plus modifiable par un compte
ordinaire. Les commandes qui y écrivent se lancent dans une **console administrateur**, avec le
**chemin complet du `python.exe` que l'installateur a contrôlé** (à côté du `pythonw.exe` de sa
ligne `Python :`), **jamais** avec `python` seul : le Python du `PATH` n'a pas été contrôlé et un
programme de la session a pu le modifier (`sitecustomize.py`). Par exemple
`& "C:\Program Files\Python313\python.exe" serveur\serveur.py --config` ou
`demarrer-serveur.bat "C:\Program Files\Python313\python.exe"` ; sans ce chemin,
`demarrer-serveur.bat` refuse de démarrer en console administrateur.

**Retour arrière**, seulement si un droit gêne vraiment le praticien : désinstaller d'abord la
tâche (`.\desinstaller-demarrage.ps1`), puis, console administrateur,
`icacls C:\BilanPosturo /inheritance:e` (l'héritage de `C:\` revient ; `mise-a-jour\`, protégé,
n'est pas touché). **Ce geste rouvre la faille que cette tranche ferme** : l'héritage de `C:\`
rend aux utilisateurs authentifiés le droit de modifier `serveur\`, que la tâche SYSTEM exécute,
tant qu'elle est installée. Relancer `.\installer-demarrage.ps1` dès que la cause est levée.

**Ce premier geste ne suffit pas.** L'installateur réserve à SYSTEM et aux administrateurs la
configuration et les clés, qui n'héritent donc de rien : `demarrer-serveur.bat` sans élévation ne
peut plus les lire. Les rouvrir une à une, après le premier geste (noms par défaut, voir
`config.json`) :
`icacls C:\BilanPosturo\config.json /reset`, `icacls C:\BilanPosturo\cle.pem /reset`,
`icacls C:\BilanPosturo\autorite-cle.pem /reset`. **Ce second geste rouvre à tous les comptes du
PC, en lecture et en écriture,** l'empreinte du mot de passe, l'identité du cabinet et les clés
privées. Relancer l'installateur les réserve de nouveau. Un refus de l'installateur qui survient
**après un premier droit posé** le dit et donne ces deux gestes.

Avant une installation à distance, faire passer le contrôle seul : il vérifie
l'emplacement du script, `config.json`, `pythonw.exe` et ses droits, le dossier des bilans
(emplacement, lecteur) et le port, puis s'arrête avant les droits, les tâches planifiées et le
pare-feu, sans rien modifier. La sonde sous SYSTEM est une tâche : elle n'existe donc pas en
`-Verifier`, seulement à l'installation.

```powershell
.\installer-demarrage.ps1 -Verifier   # contrôle seul, ne modifie rien
.\installer-demarrage.ps1 -Python "C:\Program Files\Python313\pythonw.exe"
```

```powershell
Get-ScheduledTask -TaskName BilanPosturo          # état
Get-ScheduledTaskInfo -TaskName BilanPosturo      # dernier résultat, heure
Stop-ScheduledTask  -TaskName BilanPosturo        # arrêt
Start-ScheduledTask -TaskName BilanPosturo        # relance
```

La tâche tourne sous `pythonw.exe`, sans console : tout ce que le serveur a à
dire est dans `journal.log`. Après une modification de `config.json` ou du
certificat, il faut arrêter puis relancer la tâche.

Conséquence du compte SYSTEM : `dossier_pdf` doit être un chemin local absolu
ou un chemin UNC (`\\serveur\partage\...`). Un lecteur réseau mappé sur la
session du praticien n'existe pas pour SYSTEM.

### Le serveur refuse de démarrer

Symptôme : le formulaire ne s'ouvre pas, `Get-ScheduledTaskInfo` montre un
dernier résultat `1`. Sous la tâche planifiée, il n'y a pas de console : le
motif est dans la **dernière ligne de `technique.log`**, qui peut s'envoyer,
de la forme `… DEMARRAGE_REFUSE refus motif=<motif>`. `journal.log`, sur
place, donne en plus les chemins en cause ; `demarrer-serveur.bat` affiche le
même message à l'écran.

| Motif | Cause | Geste |
|---|---|---|
| `racine-cabinet` | le dossier `formulaire` est un raccourci, un lien ou une jonction qui mène au dossier d'installation ou au-dessus : `config.json` et les journaux seraient servis à la tablette | supprimer ce `formulaire`, puis recopier le dossier `formulaire` du paquet conservé : un vrai dossier |
| `dossier-pdf` | `dossier_pdf` désigne un dossier situé dans `formulaire` : les bilans seraient servis à la tablette | dans `config.json`, remettre `"dossier_pdf": "bilans"` (ou un autre chemin hors de `formulaire`) |
| `indetermine` | l'emplacement de `formulaire` n'a pas pu être vérifié | vérifier les droits sur le dossier d'installation ; à défaut, recopier le `serveur/serveur.py` de la version précédente depuis le paquet conservé |

Puis `Start-ScheduledTask -TaskName BilanPosturo`, et vérifier que
`https://<adresse>:8000/sante` répond. Les bilans faits pendant la panne sont
restés dans la file d'attente de la tablette : ils partent seuls au retour du
serveur.

### L'adresse du PC a changé

Symptôme : la tablette affiche `ERR_CONNECTION_TIMED_OUT` ou un avertissement
de sécurité, alors que rien n'a été modifié. Une erreur
`ERR_CONNECTION_REFUSED` désigne au contraire un PC joignable dont le serveur
est arrêté : c'est la tâche planifiée qu'il faut regarder, pas l'adresse.

**1. Confirmer.** Le serveur le note lui-même, au plus six heures après le
changement : la dernière ligne `CERTIFICAT` de `technique.log` porte
`adresse=changee`. Le même verdict se lit sur la page d'état, **sur le PC**, à
`https://localhost:8000/etat` (remplacer `8000` par le port de `config.json`) :
le certificat couvre toujours `localhost`, la
page reste donc ouverte même quand l'adresse du PC a changé. (`changee` peut
aussi vouloir dire qu'une interface est débranchée, Wi-Fi coupé ou câble
arraché : la rebrancher et recharger la page suffit alors.)

**2. Réparation préférée : rétablir l'ancienne adresse.** Dans l'interface de
la box, réserver l'adresse d'origine au PC (DHCP statique : associer l'adresse
MAC du Wi-Fi du PC à `192.168.1.13`), puis redémarrer le PC ou reconnecter son
réseau. **Rien n'est à réémettre ni à réinstaller**, le favori de la tablette
redevient bon, et la file d'attente des bilans et le brouillon en cours sont
préservés : la tablette les range selon l'adresse du favori, et c'est cette
adresse que l'on a retrouvée.

**3. À défaut, réémettre le certificat avec la nouvelle adresse :**

```powershell
ipconfig | findstr IPv4
python serveur/generer_autorite.py <la_nouvelle_IP>
Stop-ScheduledTask  -TaskName BilanPosturo
Start-ScheduledTask -TaskName BilanPosturo
```

L'autorité de certification est réutilisée : **rien à réinstaller sur la
tablette**. Il faut en revanche changer le favori de la tablette pour la
nouvelle adresse, puis vérifier que `https://<la_nouvelle_IP>:8000/sante`
répond.

**Attention : les bilans restés en file d'attente sous l'ancienne adresse ne
partiront pas depuis le nouveau favori.** La tablette garde la file et le
brouillon séparément pour chaque adresse : un favori neuf ouvre une file
vide, et l'ancien favori ne charge plus rien. On ne peut donc pas vérifier, ce
matin-là, s'il reste des bilans en attente : **les tenir pour présents**.
Choisir l'étape 2 chaque fois que l'ancienne adresse peut être rétablie ; elle
les envoie d'elle-même. L'étape 3 ne convient que si la file est vide de façon
certaine, par exemple parce qu'un onglet de l'ancien favori, resté ouvert,
l'affiche vide.

Pour éviter que cela se reproduise, faire la réservation de l'étape 2 dès que
tout fonctionne.

### Changer le mot de passe

```powershell
python serveur/serveur.py --config
```

### Le certificat serveur expire

Validité 825 jours. Le serveur veille lui-même sur la date : la ligne
`CERTIFICAT echeance=<jeton> jours=<n> adresse=<jeton>` de `technique.log`, et
la ligne « Échéance du certificat » de la page d'état, disent où l'on en est.
**Il réémet aussi le certificat tout seul** quand il approche de l'expiration
(réémission automatique, voir plus bas) : dans le cas ordinaire, il n'y a
aucun geste à faire.

| Jeton | Sens | Geste |
|---|---|---|
| `valide` | 30 jours ou plus devant soi | rien |
| `a-renouveler` | moins de 30 jours | rien : le serveur le réémet seul, cinq minutes après son démarrage puis toutes les six heures tant qu'il n'a pas réussi |
| `urgent` | 14 jours ou moins | rien si la ligne « Réémission du certificat » de la page d'état dit `reemis` ; sinon envoyer `technique.log` au support |
| `expire` | la date est passée | la réémission automatique aurait dû avoir lieu : envoyer `technique.log` au support, ou réémettre à la main (plus bas). Le serveur répond encore, mais la tablette affiche un avertissement de sécurité à chaque ouverture |
| `inconnue` | la date n'a pas pu être lue | envoyer `technique.log` au support |

Réglage `"reemission_automatique": false` : aucune réémission ne viendra. La page
d'état le dit (« Réémission du certificat » : `desactivee`), et ses phrases
`a-renouveler`, `urgent` et `expire` renvoient alors au geste à la main (« Réémettre
à la main » plus bas), sans attendre une réémission automatique.

Un certificat expiré **n'arrête pas** le serveur : il démarre et laisse la ligne
`CERTIFICAT echeance=expire`. Au démarrage, en console, un certificat `urgent`
ou `expire` est signalé par `AVERTISSEMENT : certificat …`.

#### La réémission automatique

Dès que le certificat a moins de 30 jours devant lui, le serveur en fabrique un
neuf, depuis l'autorité du cabinet (`autorite.crt` et `autorite-cle.pem`, à la
racine), sans réseau et sans que personne n'ait rien à faire :

- le certificat neuf porte **la même clé, la même autorité et les mêmes
  adresses** que l'ancien ; seuls la date et le numéro de série changent. Une
  réémission automatique ne change donc **jamais** une adresse : si l'adresse du
  PC a changé, suivre « L'adresse du PC a changé » plus haut ;
- avant de s'en servir, le serveur le fait vérifier par TLS contre
  `autorite.crt`, avec la vraie clé du serveur. Un certificat qui ne passerait
  pas cette vérification n'est jamais mis en service ;
- l'ancien est gardé à côté, sous le nom `certificat.precedent.pem` ;
- elle se déclenche aussi quand le certificat servi **ne commence pas encore** à
  l'heure du PC (voir « une horloge du PC en avance » plus bas) ;
- le neuf sert aux connexions suivantes, **sans redémarrage** et sans couper les
  connexions en cours ;
- une ligne de `technique.log` en rend compte : `REEMISSION resultat=reemis`, ou
  `REEMISSION resultat=echec etape=<jeton>`, et la page d'état la reprend
  (« Réémission du certificat » : `aucune`, `reemis`, `echec`, ou `desactivee` si
  le réglage est à `false`, valeur que `technique.log` n'écrit jamais). Aucune adresse
  ni aucun chemin n'y figure.

Un échec est retenté six heures plus tard, et l'ancien certificat reste servi.
L'étape dit où cela s'est arrêté : `module` (le fichier `serveur/certificat.py`
manque ou est cassé), `lecture` (le certificat en place n'est pas lisible tel
quel, par exemple s'il porte deux certificats), `fichier-change` (le fichier a
été remplacé à la main depuis le démarrage : la réémission ne l'écrase jamais),
`horloge` (l'horloge du PC est antérieure à l'installation de l'autorité,
ou à plus d'un an après la date d'expiration du certificat servi. Si l'horloge
du PC est juste, c'est que ce certificat a été fabriqué pendant que l'horloge
retardait de plusieurs années : rendre l'ancien, « Retour arrière »
ci-dessous), `autorite`
(`autorite.crt` illisible ou qui n'est pas l'émetteur du certificat),
`cle-autorite` (`autorite-cle.pem` absente, chiffrée, ou qui n'est pas la clé de
cette autorité), `signature`, `verification` (la vérification TLS a refusé le
certificat neuf), `ecriture` (le fichier n'a pas pu être remplacé, par exemple
tenu par un antivirus), `rechargement` (le fichier neuf est en place ; le
serveur retente de le charger au passage suivant, et le prochain démarrage le
charge de toute façon), `inattendue`. Si un échec dure plus
d'une journée, envoyer `technique.log` au support.

**Une horloge du PC en avance** fait un certificat « pas encore valide » : si
le PC saute en avant (pile du BIOS, mauvais réglage) à un moment où le
certificat est dans la fenêtre de réémission, le serveur en fabrique un neuf qui
commence à cette fausse date, et **la tablette refuse ce certificat, sans
simple avertissement, tant que la vraie date n'a pas rattrapé la fausse**.
L'heure corrigée, le serveur s'en aperçoit tout seul : un certificat servi qui
ne commence pas encore à l'heure du PC est réémis au passage suivant (au plus
six heures plus tard, cinq minutes après un démarrage), avec les mêmes adresses.
Le temps de la panne est donc celui de l'écart : en attendant, corriger la
date du PC, relancer le serveur pour hâter le passage, ou rendre l'ancien
certificat (« Retour arrière » ci-dessous). Une horloge revenue **avant**
l'installation de l'autorité (1970, 2000) est refusée : étape `horloge`, rien
n'est écrit.

**Retour arrière.** Pour que le serveur ne touche plus jamais au certificat (et
n'ouvre plus la clé de l'autorité) : dans `config.json`, mettre
`"reemission_automatique": false`, puis arrêter et relancer la tâche planifiée.
Seul `true` active la réémission ; le certificat en place reste servi, et la veille
continue d'alerter. Si la tablette refuse un certificat réémis (ce que la
vérification doit exclure), rendre l'ancien. **Mettre d'abord
`"reemission_automatique": false` dans `config.json`** : sans cela, l'ancien
certificat est encore dans la fenêtre de réémission, et le serveur le réémet de
nouveau cinq minutes après la relance, ce que la tablette refuse encore. Puis, en
PowerShell administrateur dans le dossier de l'application, rendre l'ancien et
relancer :

```powershell
Copy-Item certificat.precedent.pem certificat.pem -Force
Stop-ScheduledTask  -TaskName BilanPosturo
Start-ScheduledTask -TaskName BilanPosturo
```

`certificat.precedent.pem` garde le certificat d'avant **la dernière** réémission :
une seconde réémission l'écrase. Après une réparation d'horloge (voir plus haut),
c'est donc le certificat « pas encore valide » qui s'y trouve, et il ne sert plus
de retour arrière.

#### Réémettre à la main

À défaut de réémission automatique (réglage à `false`, étape d'échec qui dure,
ou **adresse du PC qui a changé**), réémettre avec l'adresse **actuelle** du PC
(`ipconfig | findstr IPv4`), puis relancer le serveur pour qu'il charge le
certificat neuf :

```powershell
python serveur/generer_autorite.py 192.168.1.13
Stop-ScheduledTask  -TaskName BilanPosturo
Start-ScheduledTask -TaskName BilanPosturo
```

L'autorité, elle, est valable 10 ans. La page d'état rend compte du certificat
**servi** : celui que le serveur a chargé au dernier démarrage, ou que sa
réémission automatique a mis en place depuis. Après une réémission **à la main**,
tant que le serveur n'a pas été relancé, elle affiche encore l'ancienne date.

### Consulter le journal

`C:\BilanPosturo\journal.log` conserve chaque requête et chaque erreur.
Y chercher `TLS refusé` ou `Traceback` en cas de problème inexpliqué.

Il est archivé en `journal.log.1` et un nouveau journal commence dès qu'il
dépasse 5 Mo, **ou** dès que sa première ligne a plus d'un mois (30 jours).
Les archives plus anciennes sont décalées (`.2`, `.3`, …) et **aucune ligne
n'est conservée plus de six mois** : une archive est supprimée dès que sa
première ligne a plus de six mois (180 jours) moins un jour. La vérification
a lieu au démarrage du serveur, à chaque nouvelle archive, à l'écriture du
journal (au plus une fois par jour) et, serveur en marche, toutes les six
heures même si plus rien ne s'écrit. Un serveur arrêté ne purge rien avant son
prochain démarrage. Au plus sept générations d'archives
coexistent en régime normal. La suppression est définitive, et elle se fait
archive par archive : une ligne récente peut donc disparaître jusqu'à un mois
avant ses six mois, si elle partage son archive avec une ligne plus ancienne.
**Exception, la première fois :** au premier démarrage après la mise à jour,
tout l'historique d'avant devient une seule archive, qui part en bloc quand sa
première ligne atteint la limite. Les lignes les plus récentes de cette
archive peuvent alors partir jusqu'à plusieurs mois avant leurs six mois.
Les appels à `/sante`, qui arrivent en continu depuis chaque
tablette allumée, n'y figurent pas.

La durée se règle dans `config.json`, par la ligne
`"conservation_journaux_mois"` (entier de 1 à 120, **6 par défaut**) ; une
valeur invalide est ignorée et remplacée par 6. Elle vaut pour les deux
journaux. Relancer le serveur après modification.

### Quelle version est installée ?

Elle s'affiche en tout petit au bas du formulaire, sur la tablette
(« Bilan posturo — version 1.1.0 »), et sur chaque ligne `DEMARRAGE` de
`technique.log` (`version=1.1.0`). Le numéro vit dans un seul fichier,
`formulaire/version.json` : c'est la première chose que demande l'assistance.

### Le second journal, celui qu'on peut envoyer

Un deuxième fichier, `C:\BilanPosturo\technique.log`, vit à côté du premier.
Il note les démarrages, les arrêts et les incidents techniques (certificat,
authentification, dépôts), mais **jamais une adresse, jamais un nom de
fichier, jamais rien qui tienne de vos patientes et patients**. C'est la
différence entre les deux : `journal.log` ne doit jamais quitter le cabinet ;
`technique.log` le peut, par courriel, à l'assistance, pour un diagnostic à
distance sans qu'aucune donnée de santé ne sorte du PC.

Quand le serveur réémet seul le certificat, il y laisse aussi une ligne
`REEMISSION resultat=reemis` ou `REEMISSION resultat=echec etape=<jeton>` (voir
« Le certificat serveur expire »), sans adresse ni chemin.

Chaque démarrage y laisse une ligne `CERTIFICAT echeance=… jours=… adresse=…` :
l'échéance du certificat (`valide`, `a-renouveler`, `urgent`, `expire`,
`inconnue`), le nombre de jours qui restent, et si le certificat couvre encore
une adresse du PC (`conforme`, `changee`, `indetermine`). Le serveur la
réécrit ensuite quand l'état change, et une fois par jour tant qu'il n'est pas
normal (`valide` et `conforme`) : un état anormal figure donc toujours dans un
extrait récent. Jamais l'adresse elle-même.

Il tourne et se purge exactement comme l'autre journal : archivé au-delà de
5 Mo ou d'un mois, et plus aucune ligne conservée au-delà de six mois
(`"conservation_journaux_mois"`, voir plus haut). Une seule durée vaut pour
les deux fichiers.

Un envoi de bilan qui s'arrête en pleine émission (tablette mise en veille,
Wi-Fi perdu) et reste silencieux plus de deux minutes est abandonné par le
serveur : `technique.log` porte alors la ligne `DEPOT refus
motif=transfert-interrompu`, sans adresse. La tablette garde le bilan et le
renvoie, qu'elle ait reçu ou non la réponse du serveur. Un bilan que le PC a
déjà n'est pas écrit une seconde fois : la ligne est alors `DEPOT deja-recu`. Un
envoi lent mais qui avance n'est jamais coupé, quelle que soit sa durée. Une
connexion que le navigateur ouvre par anticipation et n'utilise pas ne laisse
aucune ligne.

Pour le désactiver (il ne devrait pas y avoir de raison, mais le retour en
arrière existe) : ouvrir `config.json` à la racine, ajouter ou mettre à
`false` la ligne `"journal_technique"`, enregistrer, relancer le serveur. Le
fichier déjà écrit peut rester tel quel ; il n'est simplement plus alimenté.

### La page d'état

Une page de diagnostic, en lecture seule, pour nommer un incident en une
minute pendant une séance d'assistance. Sur le PC du cabinet, dans un
navigateur : `https://localhost:8000/etat` (remplacer `8000` par le port de
`config.json`), avec l'identifiant et le mot de passe habituels. Sans eux, la
page répond « non autorisé » comme tout le reste : seule la sonde de santé
`/sante` est ouverte à tous.

Elle dit, ligne à ligne :

- **Version** — la même que celle du pied de formulaire et de `technique.log` ;
- **Serveur démarré le** — la date du dernier démarrage (la ligne `ARRET` du
  journal n'est presque jamais écrite : cette date la remplace) ;
- **Dernier bilan reçu** — « aucun depuis le démarrage » tant que rien n'est
  arrivé ; la valeur est perdue à chaque redémarrage ;
- **Espace libre** du disque qui porte le dossier des PDF ;
- **Certificat valable jusqu'au** — avec les jours restants, et la mention
  « à renouveler » sous 30 jours (voir « Le certificat serveur expire ») ;
- **Échéance du certificat** — `valide`, `a-renouveler`, `urgent`, `expire` ou
  `inconnue`, avec la phrase qui dit quoi faire (voir « Le certificat serveur
  expire ») ; la même valeur que la ligne `CERTIFICAT` de `technique.log` ;
- **Réémission du certificat** — `aucune` (rien n'a été nécessaire depuis le
  démarrage), `reemis`, `echec` ou `desactivee` (réglage
  `reemission_automatique` à `false` : aucune réémission ne viendra, le geste est
  manuel), avec la phrase qui dit quoi faire (voir « Le certificat serveur
  expire ») ; elle vient de la réémission automatique et se remet à `aucune` (ou à
  `desactivee`) à chaque démarrage du serveur ;
- **Empreinte du certificat** — la même que celle des lignes `DEMARRAGE` de
  `technique.log` ;
- **Adresse du PC et certificat** — `conforme` (le certificat couvre une
  adresse que le PC porte), `adresse changée` (il n'en couvre aucune que le PC
  porte en ce moment : soit l'adresse a changé, et il faut suivre « L'adresse
  du PC a changé » plus haut ; soit une interface réseau est débranchée, Wi-Fi
  coupé ou câble arraché sous Windows, et il suffit de la rebrancher puis de
  recharger la page) ou `indéterminé` (rien à comparer : le certificat ne
  porte que `localhost`, ou il n'a pas pu être lu) ;
- **Identité du cabinet** — « non renseignée » signifie que l'export des
  bilans est refusé : lancer `python serveur/serveur.py --config` ;
- **Licence** — « inactive » pour un cabinet sans abonnement géré (le cas du cabinet
  pilote : rien n'est actif) ; sinon le mode (`avertir` ou `exiger`) puis l'état :
  « valide jusqu'au … », « en grâce » (avec le dernier jour d'export), « expirée »,
  « aucune licence trouvée » ou « licence illisible ou refusée » (le motif, en un mot,
  est dans `technique.log`, ligne `LICENCE`). Dans tous les cas sauf « expirée » en mode
  `exiger`, l'export reste possible. Si le mode affiché est « inactive » alors que le
  cabinet devrait avoir un abonnement géré, vérifier l'orthographe du réglage
  `licence_mode` (`docs/configuration.md`, §9). La fiche de l'éditeur est
  `docs/cle-licence.md` ;
- **Mise à jour** — où en est la dernière mise à jour du serveur
  (`docs/mise-a-jour.md`) : « aucune mise à jour enregistrée » tant que la tâche de
  mise à jour n'a jamais tourné (c'est le cas d'un poste neuf, jusqu'à son premier
  passage, trois minutes après le démarrage) ; ensuite l'étape (`repos` : rien en cours),
  le dernier résultat (`appliquee`, `revenue` : défaite seule, `refusee`, `reportee`), un
  code en majuscules qui dit pourquoi, la version concernée, la date, et « **dernier
  contrôle le …** » : la date du dernier contrôle réussi auprès de l'adresse de
  publication. **`reportee` avec le code `DESACTIVEE` est l'état normal d'un poste dont
  la mise à jour n'est pas activée, ce n'est pas une panne** ; `HORS_PLAGE` dit qu'une
  version attend la nuit. Si la date du dernier contrôle a plus d'une demi-journée alors
  que la mise à jour est activée, regarder la tâche `BilanPosturo-MiseAJour` et le réseau.
  **`echec-retour`** ou **`état illisible`** demandent une intervention : lancer
  `python serveur\maj.py etat` et suivre `docs/mise-a-jour.md` ;
- les **30 dernières lignes de `technique.log`**.

Rien de ce qui s'y lit n'identifie une patiente, un patient, un fichier ou une
adresse : elle peut être photographiée ou copiée dans un courriel, comme
`technique.log`. Elle n'écrit rien et ne déclenche rien.

Pour la lire par un programme, la demander avec l'en-tête
`Accept: application/json`.

Pour la désactiver : dans `config.json`, ajouter ou mettre à `false` la ligne
`"page_etat"`, puis arrêter et relancer la tâche planifiée. `/etat` répond
alors comme avant son existence (« non autorisé » sans identifiants, « type de
fichier non servi » avec).

### Fichiers à ne jamais diffuser

- `autorite-cle.pem` — permet de fabriquer de faux certificats
- `cle.pem` — clé du serveur
- `config.json` — contient l'empreinte du mot de passe
- `licence-abonnement.json` — la licence d'abonnement : elle nomme le cabinet
  (`cabinet-NN`). Pas un secret, mais jamais dans un dépôt. À reprendre, avec
  `config.json`, lors d'un remplacement de PC

À exclure de tout dépôt Git.

---

## Aide-mémoire

| | |
|---|---|
| Adresse tablette | `https://192.168.1.13:8000` |
| Arrivée des bilans | `C:\Bilan_entrants` |
| Dossier du projet | `C:\BilanPosturo` |
| Démarrer | `demarrer-serveur.bat` |
| Arrêter | Fermer la fenêtre noire, ou `Ctrl+C` |
| Secours | favori *Formulaire — secours V1*, ou `index-v1.html` |