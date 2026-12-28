# C7-T8 — Mises en échec du lecteur PEM strict

**Date :** 20 décembre 2026. **Branche :** `c7-t8-pem-strict`. **Cible :** `_der_du_pem`
et `_der_du_fichier` de `serveur/serveur.py`, et la classe `LecturePemStricte` de
`tests/test_serveur.py`.

## Avant le correctif : les tests sur le code de `main`

Les cinq tests écrits d'abord, `serveur.py` non modifié (3.14) :

| Test | Résultat sur l'ancien lecteur |
|---|---|
| `test_un_pem_double_n_est_jamais_lu` | **rouge** pour les restes 1 et 2 (LF et CRLF), **vert** pour le reste 0 |
| `test_un_certificat_legitime_est_toujours_lu` | vert (garde de non-régression) |
| `test_les_formes_fautives_sont_refusees` | **rouge** : doublé (restes 1, 2), second BEGIN, corps vide, bourrage suivi de données, hors alphabet par quatre |
| `test_le_serveur_lit_ce_que_lit_la_reemission` | en erreur (`_der_du_pem` n'existe pas encore) |
| `test_les_trois_restes_sont_couverts` | vert (garde du corpus) |

Le reste 0 passe sur l'ancien lecteur : c'est ce qui rendait l'intermittent aléatoire
(le numéro de série aléatoire du banc donne le plus souvent un reste 0).

**Constat de revue du corpus.** Un seul caractère hors alphabet inséré (`*`) ne mord pas :
la longueur n'est plus un multiple de quatre, donc le décodeur laxiste lève de lui-même
« Incorrect padding ». Seule une insertion **par quatre** (`****`) est lue comme le DER
d'origine par l'ancien lecteur, et c'est elle qui fait mordre M2. Les deux formes sont dans
le corpus (`hors alphabet`, `hors alphabet, par quatre`).

## Harnais

Une copie jetable par `git ls-files -z` (plus les fichiers non suivis non ignorés) dans le
dossier de travail de la session, jamais dans le dépôt. Le harnais refuse de continuer si
`config.json` y apparaît. Pour chaque mutation : restauration par `cp` depuis des
originaux gardés, application, `python -m unittest tests.test_serveur.LecturePemStricte`,
code retour lu **directement** (fonction `A() { … ; return $?; }`, pas après un `printf`),
restauration. Chaque série commence par le **témoin**, la copie non mutée, et finit par un
témoin : tous verts (`OK`), dans les quatre combinaisons {3.14, 3.9.6} × {sans, avec `-O`}.

## Mutations

Chaque ligne a été jouée en 3.14 et 3.9.6, sans et avec `-O`, au premier plan : **code
retour 1 dans les quatre cas**, mêmes tests rouges aux messages près (le format de sortie
d'`unittest` diffère entre les deux versions).

| Mutation | Test(s) rouge(s) |
|---|---|
| **M1** `_der_du_pem` délègue au décodeur laxiste de `ssl` | `test_un_pem_double_n_est_jamais_lu` rouge aux restes **1 et 2** (LF et CRLF), **vert au reste 0** ; plus `…formes_fautives…` et `…lit_ce_que_lit_la_reemission` (18 sous-cas chacun : doublé, second BEGIN, corps vide, bourrage, hors alphabet par quatre…) |
| **M2** `validate=True` retiré | `…formes_fautives…` et `…accord…`, 9 sous-cas chacun : `hors alphabet, par quatre`, `bourrage suivi de données`, `second BEGIN dans le bloc`, pour les trois restes |
| **M3a** un second BEGIN n'est plus compté (`and etat == 0` retiré) | `second BEGIN dans le bloc`, `doublé`, `doublé en crlf` (fautifs, accord) et `test_un_pem_double_n_est_jamais_lu` au reste 0 |
| **M3b** un second END n'est plus compté (`and etat == 1` retiré) | `END en trop après le bloc`, trois restes (fautifs, accord). *Cette forme a été ajoutée au corpus après un premier passage où M3b survivait.* |
| **M4** le texte hors du bloc est toléré | `texte avant`, `texte après`, `doublé`, `doublé en crlf`, `END en trop` (15 sous-cas) et `test_un_pem_double_n_est_jamais_lu` (6) |
| **M5** ouverture en `newline=""` et retrait de `" \t"` seulement | `crlf` et `crlf sans fin de ligne finale`, trois restes : `test_un_certificat_legitime_est_toujours_lu` (6) et accord (6) |
| **M6** fin de ligne finale exigée | `sans fin de ligne finale` et `crlf sans fin de ligne finale`, trois restes : `…legitime…` (6) et accord (6) |
| **M7** corpus réduit à `remplissage=1` (reste 0) | `test_les_trois_restes_sont_couverts` rouge (le seul) |
| **M7b** M7 + ancrage supprimé + M1 | `test_un_pem_double_n_est_jamais_lu` **reste vert** : sans l'ancrage, le corpus réduit rend ce test aveugle. Les formes fautives, qui ne dépendent pas du reste, restent rouges. C'est ce que l'ancrage garde. |

## Mutation écartée : M3c, équivalente

Retirer le refus d'une ligne `-----…` dans le bloc (le test que fait `der_unique`) ne change
aucun comportement : un tiret n'appartient pas à l'alphabet base64, donc `validate=True`
refuse déjà ce corps. La mutation survivait aux quatre combinaisons parce qu'elle est
**équivalente**, pas parce que le test est faible. La ligne a été supprimée de
`_der_du_pem` plutôt que gardée comme code que rien n'éprouve, et sa raison est dans un
commentaire. L'accord avec `der_unique` reste à l'octet près sur le corpus, qui contient
`second BEGIN dans le bloc` et `autre type`.
