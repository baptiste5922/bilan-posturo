# C7-T7 — Mises en échec

Chaque correction est précédée de sa reproduction : la course est rendue certaine
par un délai ou une coupure injectés, puis supprimée par construction. Les
mutations se jouent dans une copie jetable (`git ls-files -z`), hors du dépôt, avec
un témoin (le test corrigé, inchangé, qui passe). Python 3.14 du Mac.

## M1 — Battement relu vide (`tests/test_maj_windows.py`)

**Mutation** : dans la copie, `SCRIPT_BATTEMENT` est remis à l'ancienne forme
(`open(battement.txt, "w")` puis `f.write`), munie du crochet `pause` placé entre
la troncature et l'écriture, c'est-à-dire au point exact de la fenêtre.

**Commande** : `python3.14 -m unittest tests.test_maj_windows.BattementAtomique.test_le_battement_n_est_jamais_relu_vide`,
cinq fois de suite.

**Avant** (script ancien + crochet) : cinq échecs sur cinq,
`AssertionError: False is not true : battement lu pendant l'écriture : ''`.

**Après** (script corrigé : `battement.tmp` puis `os.replace`) :
`python3.14 -m unittest tests.test_maj_windows.BattementAtomique`, cinq fois de
suite : `OK` (2 tests) cinq fois sur cinq.

**Témoin** : le même test, inchangé, contre le script corrigé : vert. Le second
test (`test_demarre_n_apparait_qu_apres_le_premier_battement`) garde l'ordre
« premier battement puis `demarre.txt` ».
