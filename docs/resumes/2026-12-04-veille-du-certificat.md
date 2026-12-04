# Session du 4 décembre 2026 — Le certificat se surveille, et un changement d'adresse se voit

**Durée approximative :** la journée du 4 décembre 2026, à la suite de la
clôture `6902fa0`. Session menée par agents (planificateur, implémenteur,
auditeur, réviseur).
**Tâches concernées :** C3-T2, découpée en C3-T2a (livrée) et C3-T2b (à cadrer).
**Branche :** `c3-t2a-veille-certificat`, fusionnée dans `main` en avance rapide,
poussée, puis supprimée.
**Commits :** dix, de `93016ec` à `4a5474a`, plus le commit de cette clôture.

## Ce qui a été fait

**C3-T2 — cadrer le renouvellement du certificat.** Le planificateur a constaté
que la tâche dépassait un seul contrat. La réémission hors ligne dépend d'un
choix de signature qui heurte « bibliothèque standard seule ». Sa valeur
pratique dépend aussi de ce qu'on fait quand l'adresse du PC change. Le contrat
`docs/contrats/C3-T2.md` découpe la tâche :
- **C3-T2a, la veille**, est cadrée en entier ;
- **C3-T2b, la réémission**, est esquissée au §7.

Trois décisions bloquaient. Baptiste les a tranchées le jour même, chaque fois
selon la recommandation du contrat :
- **D1 = (a)** : la signature RSA/DER se fera en Python pur, côté serveur ;
- **D2 = (ii)** : un changement d'adresse déclenche une **alerte**, jamais une
  réémission. Réémettre ne répare ni le favori de la tablette, ni sa file
  d'attente ;
- **D3** : avec un certificat expiré, le serveur **démarre et alerte**. C'était
  déjà son comportement ; il est désormais tenu par des tests.

**C3-T2a — veiller le certificat.** Le serveur dit maintenant, sans qu'on lui
demande, où en est son certificat. Il le dit de deux façons :
- **dans `technique.log`**, par une ligne `CERTIFICAT echeance=… jours=… adresse=…` ;
- **sur `/etat`**, par une seizième clé, `certificat_echeance`.

Les valeurs possibles sont fermées :
- échéance : `valide`, `a-renouveler` (30 jours), `urgent` (14 jours), `expire`
  ou `inconnue` ;
- adresse : `conforme`, `changee` ou `indetermine`.

Le serveur écrit cette ligne quand il démarre, puis chaque fois que le verdict
bouge. Si le verdict n'est pas nominal, elle revient une fois par 24 h,
comptées en temps monotone. La veille tourne dans le fil de purge des journaux, qui passe toutes
les six heures, avec un `try` distinct : une panne de l'une ne coupe pas
l'autre. Aucune route n'est ajoutée, ni aucun fil.

L'ordre de travail imposé par le contrat a été suivi : les tests du démarrage
ont été écrits **avant** de toucher au serveur.
- Les refus de démarrage (certificat absent, clé absente ou illisible, clé non
  appariée) passaient déjà sur l'ancien serveur. Ce sont des tests de
  préservation.
- Le démarrage avec un certificat expiré est désormais garanti par un test, et
  aucun `return 1` n'y a été ajouté.

Les deux guides ont une nouvelle section, « L'adresse du PC a changé ». Elle
dit comment confirmer la panne par `technique.log` ou par
`https://localhost:<port>/etat`, page que le certificat continue de couvrir. La
réparation préférée est de rétablir l'ancienne adresse par la réservation DHCP
de la box. Réémettre ne vient qu'à défaut, et seulement si la file de la
tablette est vide de façon certaine.

Effet au cabinet : **aucun pour l'instant**. Le cabinet tourne sur `d43350a`,
et C3-T2a l'atteindra avec la V2.

## Décisions prises

| Décision | Raison | Conséquence |
|---|---|---|
| Découper C3-T2 en T2a et T2b | La réémission attendait D1 et D2 ; la veille n'attendait rien | C3-T2a livrée ; C3-T2 reste ouverte pour T2b |
| D1 = (a), signature en Python pur | Pas de dépendance au chemin d'exécution ; même logique que la vérification Ed25519 de C5-T1 | C3-T2b écrira `serveur/certificat.py` en bibliothèque standard |
| D2 = (ii), alerte seule sur un changement d'adresse | Un certificat neuf ne ramène ni l'ancien favori ni la file IndexedDB de l'ancienne origine | La réparation passe par la box ; les guides le disent |
| D3, démarrer et alerter avec un certificat expiré | Un service en avertissement vaut mieux qu'une consultation sans formulaire | Comportement d'avant, désormais garanti par un test |
| Tenir la file de l'ancienne adresse pour non vide | Constat faible de l'audit : on ne peut pas voir cette file le matin même | Les guides privilégient toujours le rétablissement de l'adresse |
| Corriger trois mineurs de la revue, en laisser deux | Règle de tri : un mineur se corrige s'il tient en une ligne ; le §5 d'`adressage.md` contredisait D2 | Les deux autres sont sans conséquence ou attendent la VM |

## État des tests

Avant : 1 184 tests Python et 18 suites Node. Après : **1 231 tests Python**
(23 sautés sur le Mac) et 18 suites Node. `npm test` est vert.

`tests/test_veille_certificat.py` contient 45 tests :
- l'échéance à chaque seuil ;
- la forme exacte de la ligne écrite ;
- la règle de répétition ;
- un test de concurrence rendu déterministe ;
- la séparation des deux `try` du fil ;
- les démarrages en bac à sable ;
- des gardes dérivées du code par `ast`.

**CI** verte sur les sept travaux, pour la branche (run 47322115272) comme pour
`main` (run 47352915397). Les démarrages en bac, sautés sur le Python 3.9 du
Mac, y ont donc tourné.

**Mutations :**
- 37 jouées par l'implémenteur ;
- 8 rejouées par l'auditeur, normal et sous `-O` ;
- 6 rejouées par le réviseur ;

toutes dans un clone jetable sans `origin`.

## Constats de sécurité

**Audit C3-T2a : CONFORME.** Un constat faible, corrigé dans `ce2f6f7` : les
guides demandaient de regarder la file de la tablette, ce qui est impossible le
matin même. Trois observations, sans correction :
1. La garde du verrou (mutation M5g) repose sur l'ordre « état lu, puis
   horloge » dans `veiller_certificat`. Si une refonte inversait ces deux
   lignes, retirer le verrou ne ferait plus échouer aucun test. Le seul effet
   serait une ligne en double.
2. Le contenu de l'avertissement console n'est gardé par aucun test. La console
   ne circule pas aujourd'hui.
3. Une ligne qui n'a pas pu être écrite compte quand même comme écrite. Le
   rappel de 24 h borne la perte.

La ligne `CERTIFICAT` ne porte que trois jetons fermés : ni adresse, ni chemin,
ni empreinte. C'est vérifié sur la ligne réellement écrite. La veille ne lit
aucune clé privée.

**Revue : À LIVRER.** Aucun bloquant ni important, cinq mineurs.

## Ce qui reste en suspens

- **C3-T2b, la réémission.** Elle se cadre maintenant que D1 et D2 sont
  tranchées. Son contrat devra traiter :
  - un PEM qui contient toute la chaîne de certificats, qui donne aujourd'hui
    une échéance `inconnue` ;
  - l'absence de *Name Constraints* sur l'autorité locale ;
  - les droits Windows de `autorite-cle.pem` ;
  - le rechargement du contexte TLS sans redémarrage.
- **Sur la VM Windows.** Au démarrage du PC (tâche `-AtStartup`), le serveur
  peut lire ses adresses avant d'avoir son bail DHCP. La première ligne dirait
  alors `adresse=changee` à tort, jusqu'au passage suivant du fil, six heures
  plus tard. À mesurer avec les fiches C5-T2 et C3-T3a.
- **Deux mineurs de la revue, laissés de côté.**
  - `README.md` ne cite pas le nouveau champ de `/etat`.
  - Un paramètre `port` est inutilisé dans `TestDemarrage`.
- **Inchangé.** Restent en suspens :
  - C6-T10, toujours candidate ;
  - la collision d'`id` du moteur ;
  - les fiches VM ;
  - la clé de publication, l'hébergeur et D9 ;
  - les mesures A13, M-A et M-B ;
  - D-O1 et D-O2 ;
  - la visite C1-T4b, en janvier.

## Prochaine étape recommandée

**Cadrer C3-T2b**, la réémission du certificat à J-30 en Python pur : c'est ce
qui ferme C3-T2 et lève le dernier risque d'expiration silencieuse. Process
Complet : `/lancer-tache C3-T2b`.

## À savoir pour la prochaine session

- **Figer l'existant avant d'y toucher.** Les tests de préservation du
  démarrage ont été écrits et passés sur l'ancien serveur avant toute
  modification. C'est ce qui permet d'affirmer que D3 n'a rien changé au
  démarrage.
- **Un test de concurrence qui dépend de l'ordonnanceur ne prouve rien.** Le
  premier test laissait survivre le retrait du verrou. Le rendez-vous a été
  placé dans l'horloge injectée. C'est ce qui rend la garde déterministe, mais
  aussi ce qui la lie à l'ordre des lignes. **Rejouer M5g à chaque retouche de
  `veiller_certificat`.**
- **Une consigne de guide s'éprouve dans l'état réel de l'appareil.** Elle
  peut être juste et impossible à exécuter : on ne voit pas la file d'une
  origine qu'on ne peut plus charger. C'est l'auditeur qui l'a vu, pas un test.
- **Une décision tranchée se propage dans tous les documents qui la
  précédaient.** Le §5 d'`adressage.md` décrivait encore la voie écartée par D2.
  Celui qui aurait cadré C3-T2b à partir de ce paragraphe serait reparti sur la
  mauvaise voie. Après une décision, chercher où l'ancienne voie est encore
  écrite.
