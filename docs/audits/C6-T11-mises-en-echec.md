# C6-T11 : mises en échec

## e1 (navigateur)

**Méthode.** Les mutations passent par `--mutation <nom>` et exigent que leur motif figure
exactement une fois. `tests/test_file_depots.js` mute la source en mémoire ;
`tests/test_file_navigateur.js` mute la **copie du bac**. Jamais le dépôt. Jouées sur des
clones sans `origin`, témoin sans mutation avant et après. macOS 26.7, Chrome 159, Node 24,
Python 3.14.

### 1. Les tests d'abord

Au commit `f70be51`, avant tout changement du produit : 13 cas rouges dans
`test_file_depots.js`, 8 dans `test_file_navigateur.js`. Ce que le code d'avant disait :
« déposé sur le PC : null » PC éteint (P7, P5), « La création du PDF a échoué. Rien n'a été
enregistré » après un dépôt réussi (P14), « déposé sur le PC : undefined » sur un 200 sans
nom de fichier.

Les cinq suites Node partagent désormais `tests/outils/faux_indexeddb.js`. Elles étaient
vertes avec lui sur le code d'avant.

### 2. Mutations jouées sur les doubles

| Id | Mutation | Attendu | Rougit |
|---|---|---|---|
| témoin avant | aucune | vert | aucun |
| J1 | la file conclut au succès de la requête | T1 | T1 |
| J2 | une file illisible passe pour vide | T2 | T2, T9 |
| J3 | « Réessayer » ignore les refus | T3 | T3 |
| J4 | la file n'est lue qu'une fois par tournée | T5 | T5 |
| J5 | le second appel de l'export est retiré | T5 | T5 |
| J6 | l'export lit le `fichier` de la tournée | T4 | T4, T5 |
| J7 | la minuterie n'est annulée que pour un message passager | T8 | T3, T8 |
| J8 | le message orange n'est pas remplacé | F1 | T4, F1 |
| J9 | `/sante` n'est pas interrogée | T10 | T4, T10 |
| témoin après | aucune | vert | aucun |

### 3. Mutations jouées dans un vrai Chrome

| Id | Mutation (copie du bac) | Attendu | Rougit |
|---|---|---|---|
| témoin avant | aucune | vert | aucun (13 cas) |
| M1 | `retirerDeLaFile` avant l'envoi | N2, N5 | N2, N3, N4, N5, N6, N7, P5 |
| M2 | garde `ecoulementEnCours` retirée | N6 | N6 |
| M3 | bilan non retiré après un dépôt réussi | N1 | N1 à N7 |
| M4 | valeurs non restaurées | N8 | N8 |
| M5 | traits non restaurés | N8 | N8 |
| M6 | 401 classé `definitif` | N7 | N7 |
| M7 | dernier octet du PDF perdu à l'écriture | N1 | N1 à N7, P5 |
| J1 | la file conclut au succès de la requête | N10 | N10 |
| J2 | une file illisible passe pour vide | P5 | P5 |
| J4 | la file n'est lue qu'une fois par tournée | N6 | N6 |
| J8 | le message orange n'est pas remplacé | N3 | N3 |
| J9 | `/sante` n'est pas interrogée | N5 | N5 |
| témoin après | aucune | vert | aucun (13 cas) |

Les motifs de M1 à M7 n'ont pas eu à changer.

### 4. Deux pièges rencontrés

- **Le double lisait dans le futur.** Sa première version jouait une lecture un tour après la
  demande : elle voyait une écriture demandée ensuite, ce qu'IndexedDB ne fait jamais. Un
  cas écrit pour le produit a échoué pour cette raison ; le double a été corrigé, pas le
  produit.
- **J4 rougissait trop tôt.** Sa première forme faussait aussi le décompte `restants` et
  faisait tomber le cas 4 avant T5. Elle ne défait plus que la relecture avant chaque envoi.

## e1, après l'audit et la revue (23 décembre 2026)

Même méthode. Au commit `4c35d54`, avant le code : 19 cas rouges sur les doubles, 8 dans Chrome.
Les tableaux des sections 2 et 3 disent l'état du 22 ; voici celui du code livré. J3 a changé
d'objet (la composition qu'il visait n'existe plus).

### Doubles (`test_file_depots.js`)

| Id | Mutation | Attendu | Rougit |
|---|---|---|---|
| témoin avant et après | aucune | vert | aucun |
| J1 | la file conclut au succès de la requête | T1 | T1, A1, A3c, A4 |
| J2 | une file illisible passe pour vide | T2 | T2, T9, A3c, N6, N4 |
| J3 | « Réessayer » remplace le R3 de sa tournée | R1r | T3, R1r |
| J4, J5 | une seule lecture par tournée ; pas de second appel | T5 | T5 |
| J6 | l'export lit le `fichier` de la tournée | T4 | T4, T5 |
| J7 | la minuterie n'est annulée que pour un message passager | T8 | T3, T8, A4, A8 |
| J8 | le message d'attente n'est pas remplacé | F1 | T4, F1, A2c, R1r, N6 |
| J9 | `/sante` n'est pas interrogée | T10 | T4, T10, R1r |
| K1 (N1) | la liste ne survit pas à la page | A2b | T3, A2a, A2b, A2c, A3c, A4, A8, L1, L2, L3 |
| K2 (N2) | la barre ignore la liste | A1 | T3, T4, B1, A1 à A3c, A7, R1r, L1 à L3 |
| K3 (N3) | « C'est fait » vide toute la liste | L1 | L1 |
| K4 (N4) | F2 sans que chaque bilan visé soit parti | A2c | F1, A2c |
| K5 (N5) | R3 recouvre E4, E5, E7, E8 | A3c | A3c |
| K6 (N6) | E5 et E7 ne sont pas remplacés | N6 | N6 |
| K7 (N7) | un refusé bloqué est compté en attente | A7 | A7 |
| K8 | une file illisible passe pour vide en fin de tournée | N4 | N4 |
| K9 | une entrée refusée et bloquée est renvoyée | A7 | A7 |
| K10 | le nom est écrit dans `localStorage` | L2 | L2 |
| K11 | la liste d'un autre onglet est ignorée | A2a | A2a, A2c, L1 |

### Vrai Chrome (copie du bac)

| Id | Rougit |
|---|---|
| témoin avant et après | aucun (16 cas) |
| M1 | N2 à N7, N11, N12, P5 |
| M2, M3 | N6 ; N1 à N7 |
| M4, M5, M6, M7 | N8 ; N8 ; N7 ; N1 à N7 et P5 |
| J1, J2, J4, J8, J9 | N10, N11, N13 ; P5 ; N6 ; N3, N12 ; N5 |
| K1, K5, K11 | N11, N12, N13 ; N13 ; N12 |

## Après le réaudit (23 décembre 2026)

Au commit `5986b5f`, avant le code : 33 cas rouges sur les doubles, 8 dans Chrome (la plupart des
anciens cas pour le seul changement de texte). Les mutations ci-dessous sont celles qui prouvent le
comportement.

### Doubles

| Id | Mutation | Attendu | Rougit |
|---|---|---|---|
| témoin avant et après | aucune | vert | aucun |
| Q1 | « C'est fait » acquitte sans demander | Q1 | Q0, Q1, Q3d, Q6 |
| Q2 | le refusé quitte la file dans la tournée qui l'inscrit | Q2a | T3, Q0, Q2a, Q2b |
| Q2s | il la quitte sans inscription écrite | Q2b | Q2b |
| Q2r | une inscription n'est pas reconnue après rechargement | Q0, Q2c | T2, A2a, A2c, Q0, Q2c |
| Q2d | le dépôt direct retire un refusé aussitôt | T2 | T2 |
| Q3 | la barre tait que la saisie est la seule trace | Q3a | T4, B1, A1, A3c, A4, Q2d, Q3a à Q3d, Q4a |
| Q3c | les confirmations n'avertissent plus | Q3b, Q3c | Q3b, Q3c |
| Q3e | E7 n'est pas couvert | Q3a | A3c, A4, Q2d, Q3a, Q3d |
| Q4 | pas d'inscription avant la copie | Q4a | T2, B1, A1, A3c, A4, L2, Q1, Q4a |
| Q4b | un refus essuyé pendant la copie la croit faite | Q4b | A4, Q2d, Q4b |
| Q5 | le PDF absent de la tablette n'est pas envisagé | Q5 | presque tous (textes entiers), Q5 compris |
| Q6 | la liste reste à l'écran | Q6 | Q6 |
| Q7 | l'identifiant ne porte pas la date | Q7 | Q7 |

J1 à J9 et K1 à K11 rejouées : toutes rouges. K7 et K9 rougissent désormais dès le cas 4, hors
`cas()`, qui arrête la suite ; les cas 1 à 7 ôtés d'une copie, elles rougissent bien A7.

### Vrai Chrome (copie du bac)

| Id | Rougit |
|---|---|
| témoin | aucun (20 cas) |
| Q1 ; Q2 ; Q2s | N11, N14 ; N15, N16 ; N16 |
| Q3 ; Q3c | N10, N11, N13, N17 ; N17 |
| M1 | N2 à N7, N11, N12, N15, N16, P5 |
| M2, M3 ; M4 à M7 | N6 ; N1 à N7 ; N8 ; N8 ; N7 ; N1 à N7 et P5 |
| J1, J2, J4, J8, J9 | N10, N11, N13 ; P5 ; N6 ; N3, N12 ; N5 |
| K1, K5, K11 | N11 à N16 ; N13 ; N12 |


## e2 (serveur)

**Méthode.** S1 à S10 mutent `serveur.py` dans un clone sans `origin`, motif présent exactement
une fois, `tests/test_depot_fiable.py` entier rejoué à chaque fois, témoin avant et après. Joué
sans et avec `-O`, mêmes résultats. macOS 26.7, Python 3.14, Chrome 159, Node 24.

### 1. Les cas d'abord

Sur `serveur.py` d'e1 : 10 échecs et 18 erreurs sur 26 cas. Rouges : V1, V3, V4 (lecture
refusée), V5 à V11, la garde du verrou. Verts, parce qu'ils gardent un comportement déjà
présent : V2, V4 (dossier, lien), l'arrêt au premier nom libre.

### 2. Mutations du serveur

| Id | Mutation | Attendu | Rougit (sans et avec `-O`) |
|---|---|---|---|
| témoin avant | aucune | vert | aucun (26 cas) |
| S1 | `jeter_corps` ne fait rien | V8 ; P10 sous Windows | V8, V8 bis, V9, les trois V10 ; P10 sous Windows (19 refus perdus sur 20) |
| S2 | délai total retiré, délai par lecture seul | V10 | V10, délai total |
| S3 | plafond d'octets retiré | V10 | V10, plafond |
| S4 | `jeter_corps` appelée avant `sortir_depot` | V9 | V9 |
| S5 | comparaison de la taille seule | V2 | V2, V3 (deux cas), V5 |
| S6 | `_verrou_depot` retiré | V5 | V5, V6, la garde du verrou |
| S7 | lecture impossible tenue pour « identique » | V4 | V4, lecture refusée |
| S8 | 400 rétabli pour le transfert interrompu | V11 | V11 (les deux cas) |
| S9 | seul le premier nom est comparé | V3 | V3 |
| S10 | nom du fichier dans le détail technique | V7 | V7 |
| témoin après | aucune | vert | aucun |

S2 ne fait pas rougir le cas « au milieu d'un enregistrement TLS » : CPython borne déjà chaque
lecture TLS entière, et non chaque octet reçu. Ce cas garde ce comportement de la bibliothèque.

### 3. Vrai Chrome, sur le code d'e2

Témoin avant et après : 20 cas, aucun échec.

| Id | Rougit |
|---|---|
| M1 | N2 à N7, N11, N12, N15, N16, P5 |
| M2 ; M3 | N6 ; N1 à N7 |
| M4, M5 ; M6 ; M7 | N8 ; N7 ; N1 à N7 et P5 |
| J1, J2, J4, J8, J9 | N10, N11, N13 ; P5 ; N6 ; N3, N12 ; N5 |
| K1, K5, K11 | N11 à N16 ; N13 ; N12 |
| Q1 ; Q2 ; Q2s | N11, N14 ; N15, N16 ; N16 |
| Q3 ; Q3c | N10, N11, N13, N17 ; N17 |
| S1 | rien sur le Mac, où la perte est rare ; P10 sous Windows |

### 4. Constat 5 de l'audit d'e1

Cas E2c de `tests/test_file_depots.js` (E2, E5 et E7 redits avec la cause du dernier essai),
rouge avant la correction ; la mutation `E2c` le rougit seul. J1 à J9, K1 à K11 et Q1 à Q7
rejouées sur les doubles : toutes rouges (K7 et K9 toujours dès les sept premiers cas, comme
sur e1).

### 5. Passe de corrections après l'audit et la revue d'e2

**Cas d'abord.** V12, V12 bis et V13 rouges sur `f5406b5` (deux attributs absents, une réponse
vide) ; E2d rouge avant la correction. Le V3 renforcé et les cas de la lecture jetée gardent
des comportements déjà là : ils sont éprouvés par les mutations.

**Mutations du serveur**, S1 à S21 rejouées, `test_depot_fiable` entier (34 cas), sans et avec
`-O`, témoin vert avant et après dans les deux modes. S1 à S10 rougissent comme au §2.

| Id | Mutation | Rougit |
|---|---|---|
| S11 | un candidat d'une autre taille arrête la recherche | V3 |
| S12 | le verrou est attendu sans délai | V12 |
| S13 | le verrou est rendu sans avoir été pris | V12 |
| S14 | délai porté à 30 s, au-delà de la tablette | V12 bis |
| S15 | pas de détail propre au verrou occupé | V12 |
| S16 | `destination` non posée avant le `try` | V12, V13 |
| S17 | le verrou n'est rendu que sans erreur | V13 |
| S18 | une fin de flux est relue | fin de flux |
| S19 | une ligne de journal après un corps jeté | corps jeté en entier |
| S20 | `corps_a_jeter` non baissé avant la lecture | fermeture après un dépôt |
| S21 | `settimeout` retiré | client muet, enregistrement TLS |

**Page.** `E2d` rougit le seul cas E2d ; les mutations J, K, Q et `E2c` des doubles sont toutes
rouges. Vrai Chrome : témoin de 20 cas vert ; les 21 motifs de mutation s'appliquent toujours,
sans avoir été rejoués.

**413 de P10.** Message d'échec vérifié dans un clone où le serveur répond un autre texte :
« 413 de 31 Mo : « autre texte » après 723 ms ; le PC a reçu la requête », puis les dernières
lignes `DEPOT`.
