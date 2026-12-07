# La clé de licence : émettre et poser l'abonnement d'un cabinet

**Contrat :** `docs/contrats/C8-T1.md` (tranche a)
**Outil :** `outils/signer-paquet.py` (`generer-cle`, `emettre-licence`, `verifier-licence`)
**Date :** 7 décembre 2026

Cette fiche décrit le geste de l'éditeur qui rend visible la fin d'un abonnement :
fabriquer et garder la clé qui signe les licences, en émettre une par cabinet, la
poser sur son PC en séance d'assistance, et savoir revenir en arrière.
**Aucun agent ne génère, ne lit ni ne manipule cette clé.** Tant que le geste n'a
pas été fait, le dépôt ne porte aucune clé publique de licence
(`serveur/cles_licence.json` n'existe pas) et aucune licence ne peut être émise.

Toutes les commandes se lancent depuis la racine du dépôt, sur le **poste de
l'éditeur**, jamais sur un PC de cabinet ni en intégration continue.

## 1. À quoi sert la clé, et ce que le mécanisme n'est pas

Une licence est un fichier signé, `licence-abonnement.json`, posé à la **racine du
cabinet**. Il dit : *ce cabinet (`cabinet-NN`) est abonné jusqu'à telle date*. Le
serveur le lit, en déduit un état (valide, en grâce, expirée), et le sert à la
tablette (`GET /licence`). **Trente jours après la date de fin**, la tablette refuse
l'export d'un **nouveau** bilan, avec un message ; avant, elle n'affiche qu'un bandeau.

Ce que ça ne fait **jamais** : arrêter le serveur, refuser un dépôt, toucher à un
bilan déjà produit ou en file d'attente, effacer un brouillon, bloquer les mises à
jour. La saisie, le brouillon et la file continuent quoi qu'il arrive. Bloquer
l'accès à des données de santé pour un impayé est une faute.

**Ce n'est pas une protection anti-fraude.** Le code est public et s'exécute sur une
machine que le client administre : quiconque sait éditer `config.json` ou un fichier
Python le contourne. Le mécanisme rend la fin d'un abonnement visible et effective
pour un client honnête qui ne touche à rien ; la fraude délibérée relève du contrat et
de la licence BUSL. De là une règle qui arbitre tout : **entre un contrôle plus dur et
un export refusé à tort, on choisit le second moindre.** Seule une licence
**authentique** et **expirée depuis plus de trente jours**, constatée à la fois par le
PC et par la tablette, refuse un export. Un fichier absent, illisible, destiné à un
autre cabinet, ou une horloge douteuse laisse exporter.

La clé de licence est **distincte de la clé de publication** (`docs/cle-publication.md`).
La seconde exécute du code sous SYSTEM sur tout le parc et reste rare et hors ligne ;
la première sert à chaque renouvellement. Une fuite de la clé de licence permet de
forger des licences (un manque à gagner) ; elle ne permet pas de faire exécuter du
code. Quatre refus mécaniques empêchent de les confondre : `emettre-licence` n'accepte
qu'une clé `licence-…` ; `signer` (les paquets) refuse une clé `licence-…`, **et** toute
clé dont la publique figure dans `serveur/cles_licence.json` (celui du paquet, celui du
dépôt de l'éditeur), quel que soit le nom de son fichier ; le serveur refuse (`invalide`,
motif `cles`) une clé présente dans les deux listes ; enfin un test du dépôt vérifie que
les listes versionnées `cles_licence.json` et `cles_publication.json` sont disjointes.

## 2. Générer la clé

Sur le poste de l'éditeur, dans un dossier **hors du dépôt** (l'outil refuse tout
dossier sous la racine du dépôt, liens compris, et ne remplace jamais une clé
existante). Pas sous `~/Documents` ni `~/Desktop` quand iCloud Drive les synchronise.
Le dossier `~/cles-editeur` convient (un dossier de ce nom serait de toute façon ignoré par Git et refusé par la CI s'il se retrouvait dans le dépôt) :

```bash
mkdir -p ~/cles-editeur
python3 outils/signer-paquet.py generer-cle --dossier ~/cles-editeur --nom licence-2026
```

L'outil demande deux fois une **phrase de passe d'au moins 20 caractères**, puis écrit
`~/cles-editeur/licence-2026-privee.pem` (chiffré, droits `0600`). Le nom suit le motif
`licence-AAAA`, éventuellement suivi de `[a-z0-9-]`. Le module `cryptography` est
requis pour cette commande (`python3 -m pip install cryptography`).

Le chiffrement du fichier n'utilise que 2 048 tours de PBKDF2 : la phrase doit être
**longue** (plusieurs mots). La **sortie standard** ne contient que l'objet JSON de la
clé publique, à copier tel quel à la section 4 ; la clé privée et la phrase n'y
apparaissent jamais. La sortie d'erreur rappelle le fichier cible.

## 3. Sauvegarder

Comme pour la clé de publication, **tout de suite**, avant la première licence :

1. **Deux copies** du fichier chiffré `licence-2026-privee.pem`, sur deux supports hors
   ligne, rangés dans deux lieux différents.
2. La **phrase de passe** dans le gestionnaire de mots de passe, séparément du fichier.
3. Jamais dans un courriel, jamais dans un nuage synchronisé, jamais dans le dépôt. Le
   nom `*-privee.pem` est de toute façon refusé par le contrôle « aucun secret
   versionné » de la CI.

Sans la clé ni la phrase, plus aucune licence ne peut être émise (section 8). Ne **jamais**
ranger la clé de licence avec celle de publication.

## 4. Publier la clé publique

La clé publique est embarquée avec le serveur : c'est elle que le PC du cabinet utilise
pour vérifier une licence. Ce n'est pas un secret.

1. Créez `serveur/cles_licence.json` avec la sortie de `generer-cle` :

   ```json
   {
     "format": 1,
     "cles": [
       {"nom": "licence-2026", "publique": "<64 chiffres hexadécimaux minuscules>"}
     ]
   }
   ```

   Même format que `cles_publication.json`, au plus **quatre clés**. **Ne recopiez pas
   cette clé dans `cles_publication.json`** : un cabinet dont les deux listes
   partageraient une clé refuse toute licence (état `invalide`, motif `cles`).

2. Un **commit dédié**, qui ne contient que ce fichier. Relisez la clé publique dans le
   diff : c'est la valeur qui sera de confiance pour toutes les licences.
3. Le fichier part ensuite avec `serveur/` dans le paquet (`faire-paquet.sh` copie tout
   ce dossier), donc chez les cabinets par une mise à jour signée ou, tant qu'elle
   n'est pas active, en séance.

## 5. Émettre une licence

Une licence par cabinet, avec **sa date de fin** en argument : aucune durée n'est
fixée par défaut (c'est une décision commerciale). La date de fin est le **dernier jour
de l'abonnement, inclus**.

```bash
python3 outils/signer-paquet.py emettre-licence --cle ~/cles-editeur/licence-2026-privee.pem --cles serveur/cles_licence.json --client cabinet-01 --fin 2027-12-31 --sortie ~/licences/cabinet-01-licence-abonnement.json
```

- `--emise-le AAAA-MM-JJ` fixe le jour d'émission ; absent, c'est aujourd'hui. Ne la
  postdatez pas : un PC dont l'horloge retarde de plus d'un jour sur cette date voit
  l'état `horloge` (ni bandeau ni refus, signalé sur `/etat`).
- L'outil refuse : une clé qui ne s'appelle pas `licence-…`, une clé absente de
  `--cles`, une clé partagée avec `cles_publication.json` posé à côté de `--cles`, une
  sortie **sous la racine du dépôt** (le fichier nomme un client), un fichier déjà
  existant (jamais d'écrasement).
- Il **relit** le fichier produit avec le code qui tournera au cabinet avant de rendre
  la main, et imprime les dates, dont le dernier jour d'export (fin + 30 jours).
- Le fichier est ignoré par Git (`licence-abonnement.json`) et refusé par la CI s'il
  entrait dans l'index : rangez-le **hors du dépôt**, par exemple dans `~/licences/`.

Pour contrôler une licence comme le fera le cabinet, sans clé privée ni `cryptography` :

```bash
python3 outils/signer-paquet.py verifier-licence --cles serveur/cles_licence.json --client cabinet-01 ~/licences/cabinet-01-licence-abonnement.json
```

Sortie attendue : `LICENCE AUTHENTIQUE client cabinet-01, émise le …, fin le …`, puis
l'état d'aujourd'hui. `--jour AAAA-MM-JJ` juge à une autre date (« que se passe-t-il le
1er mars ? »). Sinon : `LICENCE REFUSÉE <motif>`.

Durées (décision commerciale, non tranchée) : avec le renouvellement par séance, une
licence d'environ treize mois renouvelée chaque année est le repli prévu.

## 6. Poser la licence en séance, et activer le mécanisme

**La pose.** Sur le PC du cabinet, dans la racine de l'installation (celle où se
trouvent `config.json` et `journal.log`) :

```powershell
Copy-Item .\licence-abonnement.json C:\BilanPosturo\licence-abonnement.json -Force
```

Aucun redémarrage : le serveur voit le fichier à la requête suivante. La tablette relit
la licence **avant chaque export** et chaque heure pour le bandeau ; recharger la page
suffit.

**L'activation** est un geste distinct, chez un client seulement. Dans `config.json` :

```json
"licence_mode": "avertir"
```

- `inactive` (ou clé absente, ou valeur inconnue : `"exige"`, `true`…) : rien n'est
  actif, la page est celle d'avant. **C'est le cas du cabinet pilote.**
- `avertir` : les bandeaux s'affichent, aucun export n'est jamais refusé. La voie de
  déploiement prudente, et le premier retour arrière.
- `exiger` : comme `avertir`, et l'export d'un **nouveau** bilan est refusé trente jours
  après la date de fin.

Un changement de `licence_mode` demande de relancer la tâche
(`Stop-ScheduledTask -TaskName BilanPosturo` puis `Start-ScheduledTask -TaskName
BilanPosturo`). Le cabinet doit aussi avoir `mise_a_jour.client` dans `config.json`
(`cabinet-NN`) : c'est l'identifiant que la licence nomme, et un client non configuré ne
valide aucune licence.

**Vérifier après la pose**, sur `https://<adresse-du-pc>:<port>/etat` :
`licence_mode` doit valoir ce qu'on a écrit (une faute de frappe donne `inactive`),
`licence_etat` doit valoir `valide`, `licence_fin` la date de fin. `technique.log` porte
une ligne `LICENCE mode=… etat=…` au démarrage puis à chaque changement d'état ; pour un
état `invalide`, un jeton `motif=` (`forme`, `signature`, `type`, `format`, `produit`,
`client`, `dates`, `cles`) dit pourquoi.

**À reprendre lors d'un remplacement de PC ou d'une restauration de disque** : le
fichier `licence-abonnement.json`, avec `config.json`. Sans lui, le cabinet voit le
bandeau « licence à vérifier » ; l'export reste possible.

## 7. Retour arrière

À aucun moment un bilan n'est à récupérer : ceux déjà produits sont sur le PC et la
tablette, ceux en file partent seuls, la saisie en cours est dans le brouillon.

1. **Export refusé à tort, licence à renouveler (moins de 2 minutes, sans relance).**
   Émettre une licence neuve (section 5), la poser (section 6), puis recharger la page de
   la tablette ou simplement réessayer l'export.
   **Le geste le plus rapide, quand aucune licence neuve n'est prête (moins d'une minute,
   sans relance) :** effacer ou renommer `licence-abonnement.json` sur le PC du cabinet
   (par exemple en `licence-abonnement.json.ancienne`). Le serveur relit le dossier à la
   requête suivante : l'état devient `absente`, l'export n'est plus refusé (une licence
   absente ou invalide ne refuse jamais rien, elle affiche le bandeau « à vérifier »), et
   `/etat` le montre. Remettre le fichier à son nom rétablit l'état d'avant.
2. **Mécanisme suspect, sans licence prête (moins de 3 minutes).** Dans `config.json`,
   remplacer `"licence_mode": "exiger"` par `"avertir"` (ou supprimer la clé), relancer la
   tâche, recharger la page. Les bandeaux restent visibles en `avertir`, aucun export
   n'est plus refusé ; `/etat` doit montrer `licence_mode=avertir`.
3. **Défaut du code lui-même** (le serveur ne démarre plus, la page ne se charge plus) :
   retour arrière de version par `maj.py revenir` si le client de mise à jour est actif,
   sinon remise de la version précédente selon la fiche de production du cabinet ; dans
   le dépôt, `git revert` des commits `C8-T1a`. La fiche de secours V1 charge le même
   `script.js` : elle n'est **pas** un retour arrière pour ce mécanisme.

## 8. Perte, rotation et compromission

- **Rotation.** Générer une nouvelle clé (section 2, un autre `--nom`), l'**ajouter** à
  `serveur/cles_licence.json` (au plus quatre clés), publier cette liste, puis émettre les
  licences suivantes avec la nouvelle clé. Les licences déjà posées, signées par
  l'ancienne, restent valides tant que l'ancienne est dans la liste ; on la retire une
  fois toutes les licences renouvelées.
- **Perte** de la clé et de ses sauvegardes : plus aucune licence ne peut être émise par
  cette clé. Générer une nouvelle clé, publier une liste qui la porte, puis **réémettre
  toutes les licences** (une séance par cabinet, ou le renouvellement automatique de la
  tranche b). Entre-temps, les licences existantes continuent de valoir tant que leur clé
  est dans la liste installée.
- **Compromission.** Il n'y a **pas de révocation** : une licence se périme à sa date de
  fin. Retirer la clé compromise de la liste et la remplacer par une nouvelle, puis
  réémettre toutes les licences. Conséquence assumée : un tiers qui détient la clé peut
  prolonger un abonnement qui n'est pas le sien ; c'est un manque à gagner, pas un
  incident de sécurité (la clé de licence n'exécute rien), et le contrat commercial
  reste le recours.
- **Effacer le fichier de licence au cabinet** lève le refus d'un export en mode
  `exiger` (licence absente = export autorisé, avec bandeau) : c'est voulu, car les
  causes honnêtes d'un fichier manquant sont plus probables qu'une fraude.
