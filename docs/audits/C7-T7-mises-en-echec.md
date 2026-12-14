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

## M2 — `DepotFige` hors fenêtre (`tests/test_maj_bout_en_bout.py`)

**Cause** : le silence du dépôt se comptait depuis son ouverture, trio, contrôle,
extraction et sauvegarde comprises ; au-delà de `INACTIVITE_BAC` (8 s), la
connexion expire, l'arrêt est accepté et `appliquer` rend 0 au lieu de 3.

**Correction** : le dépôt envoie un octet juste avant `maj.demander_arret`
(enveloppe par `unittest.mock.patch.object`), instant où le serveur juge ; le corps
reste incomplet. Le trio est fabriqué avant l'ouverture du dépôt. Message d'échec :
code, sortie, durée.

**Mutation M2a** (copie jetable, `git init` sans `origin`) : le test corrigé privé
du réveil et des octets de préparation, soit le comportement d'avant (le silence
part de l'ouverture), avec l'extraction ralentie de 9 s.

```
python3.14 -m unittest tests.test_maj_bout_en_bout.DepotFige.test_un_depot_fige_refuse_meme_apres_une_preparation_lente \
                       tests.test_maj_bout_en_bout.DepotFige.test_un_depot_fige_ne_bloque_pas_les_mises_a_jour
```

Avant :
```
FAIL: test_un_depot_fige_refuse_meme_apres_une_preparation_lente
AssertionError: 0 != 3 : premier appliquer : code 0, 13.4 s après le dernier octet du dépôt (inactivité de 8 s) ; sortie : ''
Ran 2 tests in 32.807s   FAILED (failures=1)
```
Témoin : `test_un_depot_fige_ne_bloque_pas_les_mises_a_jour` (préparation normale)
passe sous cette même mutation : seule la préparation lente la fait tomber.

**Après** (dépôt réel) : `python3.14 -m unittest tests.test_maj_bout_en_bout.DepotFige -v`,
trois tests `ok`, 55 s.

**Écart au contrat (§6.4-6.5), consigné** : le contrat demandait un `extraire`
ralenti qui *dort* 9 s, avec pour seul réveil l'octet envoyé juste avant la demande
d'arrêt. Éprouvé (mutation M2b : réveil avant la demande seulement, extraction qui
dort 9 s sans rien envoyer) : le test échoue **aussi**, `code 0`, car la connexion a
déjà expiré pendant la préparation et un octet sur une connexion fermée ne la
ressuscite pas. Le dépôt envoie donc, pendant l'extraction ralentie, un octet par
seconde (il reste actif ; seule la préparation est lente), puis l'octet de réveil.
La propriété affirmée est inchangée : muet depuis moins d'une seconde au moment où
le serveur décide, puis expiré après `INACTIVITE_BAC + 2,5` s.
Sortie M2b :
```
AssertionError: 0 != 3 : premier appliquer : code 0, 4.3 s après le dernier octet du dépôt (inactivité de 8 s) ; sortie : ''
```
