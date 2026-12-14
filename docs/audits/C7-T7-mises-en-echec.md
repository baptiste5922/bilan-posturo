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

## M3 — `RESEAU_INJOIGNABLE` au lieu de `TLS_INVALIDE` (`tests/test_maj_reseau.py`)

**Cause établie par la sonde de CI** (run 49339889027, commit `da497d6`, sonde
`SONDE_C7T7` jetable, retirée ensuite : `git grep SONDE_C7T7` vide). Cinquante essais
chacun, Windows :

| Faux serveur | Windows 3.9 (OpenSSL 1.1.1n) | Windows 3.13 (OpenSSL 3.5.9) | Mac 3.14 (OpenSSL 3.0.18) |
|---|---|---|---|
| ClientHello, 1er `recv(1024)` / enregistrement | 517 / 517 | **1024 / 1498** | 517 / 517 |
| données puis `SO_LINGER (1,0)` + `close()` (la mutation) | 43 `RESEAU_INJOIGNABLE` + 7 `TLS_INVALIDE` | 24 `RESEAU_INJOIGNABLE` + 26 `TLS_INVALIDE` | 50 `TLS_INVALIDE` |
| RST sans donnée | 50 `RESEAU_INJOIGNABLE` (`ConnectionResetError` 10054) | 50 `RESEAU_INJOIGNABLE` | 50 `RESEAU_INJOIGNABLE` (errno 54) |
| données puis `close()` seul (**l'ancien faux serveur**) | 0 sur 50 | **5 `RESEAU_INJOIGNABLE` sur 50** | 0 sur 50 |
| données puis `shutdown(SHUT_WR)`, lecture jusqu'à la fermeture du client, puis `close()` (**le correctif**) | 50 `TLS_INVALIDE` | 50 `TLS_INVALIDE` | 50 `TLS_INVALIDE` |

La cause de §3.3 est donc **établie** : sous Windows avec Python 3.13, le
ClientHello fait 1 498 octets, au-delà du `recv(1024)` du faux serveur ; les octets
non lus font que `close()` envoie une remise à zéro (`ConnectionResetError`,
errno 10054), que Windows livre avant les données reçues ; le client lit alors une
erreur de connexion, classée `RESEAU_INJOIGNABLE`. Le Mac, qui livre les données
d'abord, ne la voit jamais (mutation M3 jouée sur le Mac, cinq fois : verte). Seul
Windows la montre, d'où la sonde.

**Correction** : le faux serveur fait `shutdown(SHUT_WR)` après sa réponse puis lit
jusqu'à la fermeture du client, et ne ferme qu'ensuite ; le message de l'assertion
cite `exception.detail`. Le correctif tient 50 sur 50 sur les trois systèmes.

**Test permanent** : `test_une_remise_a_zero_pendant_la_poignee_de_main` fixe le
classement d'une remise à zéro sans donnée (`RESEAU_INJOIGNABLE`), vérifié sur les
trois systèmes (50 sur 50 ci-dessus).

## Constat de CI sur la première exécution de la branche

Le run 49339889027 a aussi montré un défaut de **mon** test (corrigé, commit
suivant) : `open(script, "w")` écrit en cp1252 sous Windows, et les accents des
commentaires du script rendaient son source illisible (`SyntaxError: Non-UTF-8
code`). Le script est désormais écrit en UTF-8. Les deux autres jobs (Linux, macOS)
et le lint étaient verts ; Windows 3.9 et 3.13 n'échouaient que sur les trois tests
du battement, pour cette seule raison. Journaux gardés hors dépôt.
