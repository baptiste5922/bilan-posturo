# C6-T10 : mises en échec

## e1 (brouillon)

**Méthode.** Les mutations passent par `--mutation <nom>` et exigent que leur motif figure
exactement une fois ; `tests/test_brouillon.js` mute la source en mémoire, jamais le dépôt.
Témoin sans mutation vert avant et après. macOS, Node 24.

### 1. Les tests d'abord

La série de cas, jouée sur le script d'avant : `test_brouillon.js` 59 cas, 24 en échec (T7,
T8, T12-0, T12h, T12l, D7 « restaurer », B1 à B8, B9, B10, B11, B12, B13, B15 à B19) ;
`test_file_depots.js`, 1 en échec (Q3c). B12 comptait 1 612 pertes sur 500 scénarios. B9b,
qui garde l'export, était déjà vert : il n'éprouve que les appels ajoutés.

### 2. Mutations (contrat §9)

| Id | Mutation | Attendu | Rougit |
|---|---|---|---|
| témoin avant | aucune | vert | aucun (59 cas) |
| G1 | rien n'est mis de côté | B1, B12 | T7, T12f, B1, B3 à B9, B11, B12, B15, B17 |
| G2 | « Ignorer » efface la clé sans la comparer | B2 | B2, B12 |
| G3 | écran vide : la clé est effacée sans la comparer | B7 | B7, B12 |
| G4 | « Restaurer » ne rend pas la photo de l'écran étrangère | B3 | T7, B3, B8, B11, B12 |
| G5 | une clé commune vide compte comme une place | B4 | B4 |
| G6 | « Nouveau bilan » efface la clé d'office | B6 | T12h, B6, B12 |
| G7 | aucune purge | B10 | B9, B10 |
| G8 | tout bilan est noté sur le PC, déposé ou non | B9 | B9, B12 |
| G9 | l'écran n'est pas vidé avant de restaurer | B13 | T7, B3, B13 |
| témoin après | aucune | vert | aucun (59 cas) |

### 3. Le tirage au hasard (B12)

Gestes tirés : saisies, traits, « Restaurer », « Ignorer », « Nouveau bilan », export PC
allumé ou éteint, rechargement, arrêt brutal, attente, horloge avancée, stockage plein,
brouillon déjà présent, sur jusqu'à trois onglets. Une saisie est perdue si elle a été écrite
dans le stockage et n'y est plus sans geste qui la désigne.

- Forme gardée dans la suite : graine fixe (1), 500 scénarios, 13 654 gestes, 4 129 saisies,
  **0 perte**, environ 13 s.
- Forme longue (`BILAN_TIRAGE=2600 BILAN_GRAINE=100000`) : 70 793 gestes, 21 107 saisies,
  **0 perte**, 61 s.
- Témoin sans mise de côté : 130 pertes sur 60 scénarios.

**Correction d'une affirmation fausse.** La première version de cette note disait que les six
« pertes » de la graine 359 demandaient un stockage plein : c'est faux (audit F1, revue M4). Le
cas demandait deux onglets tenant la même photo. L'écouteur `storage` le ferme, et le tirage
n'attend plus 1,2 s après avoir vidé une fiche.

**Ce qui reste, sur d'autres graines** (`2000` à 1, `1500` à 200000 et 300000, `3000` à 400000 :
quelques pertes pour plus de 200 000 gestes). Deux formes, lues dans les traces :

- tablette pleine : l'onglet qui montre le bilan ne trouve pas la place de le remettre ; l'écran
  le garde et dit que la sauvegarde ne fonctionne pas ;
- tablette non pleine (300883, 401763) : une fiche vidée à la main dont l'écriture d'une seconde
  n'est pas partie, la même photo reprise ailleurs, puis d'autres gestes. Dans le tirage un geste
  ne prend aucun temps : à la tablette, il les faudrait tous dans la seconde.

**Angle mort** (revue M4) : ce qu'un geste « désigne » est lu dans les variables du script
(`propose`, `ecrit`) ; une erreur sur elles serait absoute par l'oracle. Ce que la file envoie au
PC est lu, lui, dans le double du PC.

### 4. Les mutations de C6-T11

Toutes celles de `test_file_depots.js` (J1 à J9, K1 à K11, E2c, E2d, Q1 à Q7 et variantes)
rougissent encore sur le script d'e1. Deux motifs ont changé avec le code : Q3 cite la
nouvelle condition de la phrase « la saisie y est encore », dans les deux suites de la file.

## e2 (restes de la file, dans la page)

### 1. Les tests d'abord

Sur le script d'e1, `test_file_depots.js` rend 8 cas rouges : e2-L1 à e2-L7, et T9 dont le
texte change.

### 2. Mutations (contrat §9)

| Id | Mutation | Attendu | Rougit |
|---|---|---|---|
| témoin avant | aucune | vert | aucun |
| H1 | le refusé quitte la file sans délai | e2-L1 | T2, e2-L1 |
| H2 | après la copie, seul un bilan encore inscrit est réinscrit | e2-L2 | e2-L2 |
| H3 | la liste n'est pas relue après une écriture échouée | e2-L3 | e2-L3 |
| H4 | la cause d'un « toujours en attente » n'est pas comparée | e2-L4 | e2-L4 |
| H5 | le nom n'est pas cherché dans le dossier | e2-L5 | e2-L5, e2-L6, e2-L7 |
| H6 | toute réponse du dossier vaut « libre » | e2-L6 | e2-L5, e2-L6 |
| H7 | c'est le nom de la file qui est cité | e2-L7 | e2-L5, e2-L7 |
| témoin après | aucune | vert | aucun |

### 3. Deux cas devenus aveugles avec le délai

Le délai de 10 s suffit à retenir un refusé dans un cas qui ne fait pas passer le temps. La
mutation Q2s de C6-T11 (le refusé quitte la file sans inscription écrite) restait alors verte
sur Q2b, et aurait laissé N16 aveugle de même. Q2b et N16 font désormais passer le délai :
Q2s les rougit de nouveau.

Cas existants adaptés au délai : T2, Q0, Q2a, Q2b, N16. T9 attend le nouveau texte et son faux
dossier répond comme Chrome.

### 4. Les mutations de C6-T11

Toutes rougissent sur le script d'e2 dans `test_file_depots.js`. Trois motifs ont changé avec
le code : Q2, Q2s (les deux suites) et la condition de Q3.

Dans le vrai Chrome (`test_file_navigateur.js`, 22 cas), témoin vert avant et après :

| Mutation (copie du bac) | Rougit |
|---|---|
| H1 le refusé quitte la file sans délai | N19 |
| Q2 le refusé quitte la file dans la tournée qui l'inscrit | N15, N16, N19 |
| Q2s le refusé quitte la file sans inscription écrite | N16 |
| Q3 la barre tait que la saisie est la seule trace | N10, N11, N13, N17 |

### 5. Un cas étroit, non corrigé

« À identifiant égal, la mémoire » (contrat §6) vaut aussi pour une entrée que la page n'a
fait que relire. Deux onglets, le premier sur un stockage resté plein : si le second inscrit un
bilan sans copie puis le corrige (copie faite), le premier garde « sans copie » et dit « nulle
part » d'un bilan dont la tablette a le PDF. L'erreur va dans le sens de l'alerte.

## Après l'audit et la revue

Cas écrits d'abord, vus rouges sur le script fusionné (`4227b03`) : B8, B11, B20 à B25 et B12
dans `test_brouillon.js`, e2-L8 dans `test_file_depots.js`.

| Id | Mutation | Attendu | Rougit |
|---|---|---|---|
| témoin | aucune | vert | aucun (66 cas) |
| R1 | « Restaurer » reste actif pendant l'export | B20 | B20 |
| R2 | une photo déjà de côté n'est pas marquée au dépôt | B25 | B25 |
| R3 | la barre oublie la marque au second export | B9 | B9 |
| R4 | la purge horaire efface le déposé page ouverte | B9 | B9 |
| R5 | « C'est fait » ne libère pas la saisie de côté | Q3c | Q3c |
| R6 | la file ne libère pas la saisie de côté | Q3c | Q3c |
| R7 | un même contenu s'empile de côté | B21 | B21 |
| R8 | à plein, le déposé ne cède pas sa place | B23 | B23 |
| R9 | la restauration partielle répétée s'empile | B22 | B22 |
| R10 | écran vide : le message demande d'exporter | B8 | B8 |
| R11 | personne n'écoute les autres onglets | B24 | B24, B12 |
| R12 | deux écrans égaux se renvoient la clé | B24b | B24, B24b |
| R13 | le départ par la file n'est pas noté | B25 | B25 |
| R14 | le fichier vide reste sous le nom du bilan | e2-L8 | e2-L8 |
| R15 | le fichier d'un autre est retiré avec | e2-L8 | e2-L8 |

## Après le second audit

Cas vus rouges sur `d0c555a` : B26 (101 écritures sans un geste), B27, B28 (`majBoutons` deux fois).

| Id | Mutation | Attendu | Rougit |
|---|---|---|---|
| témoin | aucune | vert | aucun (69 cas) |
| R16 | la photo restaurée ne compte que par son contenu relu | B26 | B26 |
| R17 | la fonction des boutons du stylet est redéclarée | B27, B28 | B27, B28 |

G1 à G9 et les 46 mutations de `test_file_depots.js` rougissent toutes. Le motif de K11 exige
un seul écouteur écrit de cette façon : celui du brouillon nomme son paramètre `ecriture`.

