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

- Forme gardée dans la suite : graine fixe, 500 scénarios, 13 654 gestes, 4 116 saisies,
  **0 perte**, environ 13 s.
- Forme longue, autre graine (`BILAN_TIRAGE=2600 BILAN_GRAINE=100000`) : 70 793 gestes,
  21 141 saisies, **0 perte**, 61 s.
- Témoin sans mise de côté : 167 pertes sur 60 scénarios (157 avec la seconde graine).

**Ce que le tirage a d'abord trouvé, et comment il a été réglé.** 56 « pertes » venaient de
l'oracle (la purge horaire retirait une entrée périmée pendant le geste). Six autres, à la
graine 359, forment un cas réel et étroit : une fiche vidée à la main dans un onglet, un autre
onglet qui restaure la même photo avant la fin du délai de 1,2 s, stockage plein : la clé est
alors retirée. Le tirage attend désormais ces 1,2 s après avoir vidé une fiche ; le cas
demande deux onglets, le stockage plein et deux gestes en 1,2 s. Il n'est pas corrigé.

### 4. Les mutations de C6-T11

Toutes celles de `test_file_depots.js` (J1 à J9, K1 à K11, E2c, E2d, Q1 à Q7 et variantes)
rougissent encore sur le script d'e1. Deux motifs ont changé avec le code : Q3 cite la
nouvelle condition de la phrase « la saisie y est encore », dans les deux suites de la file.
