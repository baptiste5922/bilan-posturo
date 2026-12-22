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
