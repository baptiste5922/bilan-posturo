# Bilan posturologique — mode d'emploi

L'adresse du formulaire, le dossier des bilans et le numéro du support sont notés
sur la feuille de votre cabinet, à garder près du PC. Vous ne l'avez pas :
demandez-la au support.

## 1. Chaque matin — rien à faire

Le serveur démarre avec le PC et se relance tout seul s'il s'arrête. Aucune
fenêtre à ouvrir, rien à laisser tourner.

Ne double-cliquez pas sur `demarrer-serveur.bat` : ce fichier est réservé au
support.

### Vérifier qu'il répond, en cas de doute

Sur la tablette, ouvrez l'adresse du formulaire suivie de `/sante`.

La réponse `{"etat":"ok"}` signifie que le serveur tourne. C'est la seule
vérification utile : elle répond même sans identifiant.

### Si la tablette ne trouve plus le PC

1. Vérifiez que le PC est allumé.
2. Sur le PC : menu Démarrer, **Redémarrer** (pas « Arrêter »).
3. Sur la tablette, ouvrez l'adresse du formulaire suivie de `/sante`.
4. Toujours rien : voyez « L'adresse du PC a changé », plus bas, ou appelez le
   support.

## 2. Pendant la consultation — remplir le bilan

Sur la **tablette**, toucher le raccourci **Bilan posturo** sur l'écran
d'accueil.

Au premier lancement de la journée, la tablette demande un identifiant et un
mot de passe : ce sont ceux du cabinet, à saisir une seule fois par session.

Entre deux patients, touchez **Nouveau bilan**. Recharger la page ne suffit pas.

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
> précédente : le formulaire fonctionne, il n'y a pas lieu de passer à la
> page de secours. Vérifier ce qui a été repris, et compléter ou
> ressaisir ce qui manque (par exemple un trait qui n'a pas pu être relu).

> **Si le formulaire ne s'affiche pas, ou qu'un message rouge le dit :**
> rechargez la page.
> Sinon, touchez le favori **« Formulaire — secours V1 »**, ou ajoutez
> `index-v1.html` à la fin de l'adresse habituelle.
> Si c'est un formulaire qui s'ouvre, continuez le bilan dessus (touchez
> « Restaurer » si on vous le propose). Sinon, suivez ce que dit la page.
> La saisie en cours est gardée dans la tablette.

## 3. En fin de consultation — générer le bilan

Toucher le bouton de génération du PDF en bas du formulaire. Deux choses se
produisent :

1. Le PDF part vers le PC et arrive dans le dossier des bilans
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
  - « La page a changé pendant la fabrication du PDF » : réessayer sans tourner la
    tablette ni toucher l'écran avant le message final.
  - « La tablette n'a pas réussi à fabriquer le PDF » : la saisie n'est pas perdue.
    Fermer les autres onglets, tenir la tablette en hauteur et réessayer ; si le
    message revient, prévenir le support.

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

> **Un cadre « abonnement » en haut de la page** (cabinets abonnés seulement) paraît
> quand l'abonnement touche à sa fin ou que la licence est à vérifier. Il n'est
> jamais dans le PDF.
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

## 4. En fin de journée — classer les bilans

C'est l'étape à ne pas oublier. Elle prend deux minutes.

### Sur le PC

Ouvrir le dossier des bilans : les bilans de la journée s'y trouvent, nommés
`Bilan_2026-08-22_Dupont-Lea.pdf`.

Les déplacer vers le dossier de classement définitif (par patient, par année —
selon l'organisation du cabinet). Le dossier des bilans doit être **vide** en fin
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

## 5. Vérification hebdomadaire

Le vendredi, contrôler que le nombre de bilans classés correspond au nombre de
consultations de la semaine.

Ouvrir d'abord le formulaire : cela relance l'envoi des bilans en attente et
montre le bandeau des bilans. Un bilan que le PC n'a pas reçu y est soit « en
attente », soit annoncé « … ne partira pas tout seul » (refusé par le PC, ou
impossible à garder dans la tablette).

Si un bilan manque malgré tout, la copie locale se trouve dans les
Téléchargements de la tablette et peut être transférée à la main.

## Quand quelque chose ne va pas

### L'adresse du PC a changé

Signe : le PC est allumé, mais la tablette ne le trouve plus, ou elle affiche un
avertissement de sécurité.

**Le meilleur geste : rendre au PC son ancienne adresse.**

1. Dans la box, réservez de nouveau l'ancienne adresse pour le PC.
2. Redémarrez le PC.

Les bilans en attente et la saisie en cours sont alors gardés.

« adresse changée » sur la page d'état ? Vérifiez d'abord le Wi-Fi et le câble.

**Si l'ancienne adresse ne peut pas revenir.** Avec une adresse neuve, la tablette
ne montre plus les bilans en attente, ni la saisie en cours, ni les bilans gardés en
haut de la page. N'effacez rien. S'il
manque un bilan du jour dans le dossier des bilans, appelez d'abord le support.
Sinon, ouvrez le dossier de l'application.

S'il contient « Installer » (type « Script de commande Windows ») :

1. Double-cliquez sur « Installer », puis répondez « Oui » à Windows.
2. La fenêtre parle de chiffrement ou de `derogation` : fermez-la et appelez le
   support.
3. Tapez `oui` pour réinstaller.
4. Elle demande un numéro : tapez celui du réseau de la box.
5. Réservez dans la box l'adresse affichée, puis tapez `oui`. Vous ne savez pas
   faire : fermez la fenêtre et appelez le support.
6. Sur la tablette, ouvrez l'adresse affichée à la fin, puis refaites le raccourci
   « Bilan posturo » et le favori « Formulaire — secours V1 ». Corrigez l'adresse
   sur votre feuille.

S'il ne le contient pas : appelez le support.

### Le certificat serveur expire

Le PC le renouvelle tout seul. Envoyez `technique.log` au support si la page
d'état parle de le réémettre à la main, ou si la réémission reste en échec plus
d'une journée. S'il vous le demande, relancez « Installer », comme ci-dessus.

### Mot de passe oublié

Appelez le support.

### Le second journal, celui qu'on peut envoyer

`technique.log` est dans le dossier de l'application, sur le PC : à la racine du
disque C:, son nom commence par « BilanPosturo ».
Il ne contient ni adresse, ni nom de fichier, ni rien de vos patientes et
patients.
Vous pouvez l'envoyer par courriel au support.

### Consulter le journal

`journal.log`, dans le même dossier, note chaque demande et chaque erreur.
Il nomme les fichiers des bilans : **ne l'envoyez à personne.**
Aucune ligne n'y est gardée plus de six mois, tant que le PC tourne.

### La page d'état

Sur le PC, ouvrez `https://localhost:8000/etat`.
Tapez l'identifiant et le mot de passe du cabinet.
La page dit en clair ce qui va et ce qui ne va pas.
Elle ne montre aucun nom de patient ni aucune adresse.
Une capture d'écran peut être envoyée au support.

### Fichiers à ne jamais diffuser

- `journal.log` — il nomme les bilans des patients
- `config.json` — il contient l'empreinte du mot de passe
- `cle.pem` et `autorite-cle.pem` — les clés du cabinet
- `licence-abonnement.json` — il nomme le cabinet
- le dossier des bilans — des données de santé
