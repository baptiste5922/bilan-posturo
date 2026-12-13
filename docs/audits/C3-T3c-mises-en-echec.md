# C3-T3c — mises en échec

Rejouées le 13 décembre 2026, Python 3.14.3 du Mac, sur un **clone jetable sans `origin`**
(`git clone --no-hardlinks`, puis `git remote remove origin` : les tests de `paquet_essai.py` lisent
`git ls-files`, une copie par `tar` n'est pas un dépôt), jamais dans le dépôt de travail. Les trois
fichiers mutés (`serveur/serveur.py`, `serveur/certificat.py`, `serveur/maj.py`) sont sauvegardés hors
de la copie et restaurés par `cp` après chaque mutation ; `git status` de la copie est vide à la fin et
`git diff` du dépôt de travail l'est aussi. Chaque mutation est jouée **en normal et sous `python3 -O`**
(les deux rendent 1), avec le jeu `tests.test_reemission tests.test_certificat tests.test_maj`
(371 tests). Un harnais peut mentir : le **témoin** (suite intacte) rend 0 au début (normal et `-O`) et
à la fin (normal). Le harnais s'arrête si le clonage ou un `cd` échoue ; il avertit si une mutation
n'a rien changé (jamais le cas).

| # | Mutation | Code (normal / `-O`) | Test qui mord (extrait) |
|---|---|---|---|
| M1 | Retirer l'appel à `controler_horloge` de l'étape 6 | 1 / 1 | `test_une_horloge_revenue_avant_l_autorite_n_ouvre_pas_la_cle` |
| M2 | Appel déplacé **après** `lire_cle_autorite` | 1 / 1 | `test_une_horloge_revenue_avant_l_autorite_n_ouvre_pas_la_cle` |
| M3 | `<` devient `<=` dans la règle partagée `_controler_instant` | 1 / 1 | `test_controler_horloge_la_borne_est_le_debut_de_l_autorite`, `test_controler_horloge_compare_en_utc_quel_que_soit_le_fuseau` (ERROR : la borne exacte lève), `test_la_borne_est_le_debut_de_l_autorite` (ancien, aussi rouge : une seule définition de la règle) |
| M4 | `JOURS_HORLOGE_INVRAISEMBLABLE = 2000` | 1 / 1 | `test_un_recul_de_plus_de_trois_ans_fabrique_un_certificat_que_la_garde_refuse`, `test_les_constantes_du_contrat` |
| M5 | Garde des noms dérivés sans `abspath` ni `normcase` (Z8) | 1 / 1 | `…ne_differe_que_par_la_casse…` (les deux sous-cas) **et** `…segment_point_point…` |
| M6 | Sans `normcase` seul | 1 / 1 | `…ne_differe_que_par_la_casse…` (les deux sous-cas) |
| M7 | Sans `abspath` seul | 1 / 1 | `…segment_point_point…` |
| M8 | Supprimer le bloc « rechargement retenté » (étape 1 bis) | 1 / 1 | `test_apres_un_echec_de_rechargement_le_passage_suivant_recharge`, `test_un_rechargement_qui_echoue_encore_dit_rechargement`, `test_le_rechargement_est_retente_meme_si_l_echeance_est_devenue_valide` |
| M9 | Bloc placé **après** l'étape 2 | 1 / 1 | `test_le_rechargement_est_retente_meme_si_l_echeance_est_devenue_valide` (seul) |
| M10 | Retirer la comparaison à `empreinte_certificat(chemin)` du bloc | 1 / 1 | `test_apres_un_echec_de_rechargement_un_fichier_remplace_dit_fichier_change` ; au passage `test_declencheurs_selon_l_echeance` et `test_la_cle_de_l_autorite_n_est_plus_referencee_apres_l_appel` rougissent, parce que le bloc se déclenche sur un passage ordinaire dès que `CERTIFICAT_POSE` diffère de l'empreinte chargée |
| M11 | `charger_certificat` revient aux trois appels | 1 / 1 | `test_charger_certificat_ouvre_le_fichier_une_fois` (les huit cas du corpus) |
| M12 | L'empreinte n'est calculée que si l'analyse DER réussit | 1 / 1 | `test_charger_certificat_equivaut_aux_trois_lecteurs` (`der-hostile`, `der-tronque`) |
| M13 | Retirer `"serveur/certificat.py"` de `PIECES_INDISPENSABLES` | 1 / 1 | `test_les_modules_importes_sont_des_pieces_indispensables` (sous-test `certificat`) |
| M14 | `CERTIFICAT_POSE = empreinte_certificat(chemin)` (le disque relu après la bascule) au lieu de `_empreinte_der(der_neuf)` (mutation X5 de l'audit, survivante jusqu'à la revue) | 1 / 1 | `test_un_fichier_pose_par_un_tiers_apres_la_bascule_n_est_jamais_recharge` (seul) |

M14 a été ajoutée après la revue (13 décembre 2026), sur un clone jetable sans `origin`, avec le jeu
`tests.test_reemission` seul (le test et la ligne mutée sont là) : témoin 0 en normal et sous `-O` au
début, 0 à la fin. Le test enveloppe `_remplacer_patient`, qui réécrit `certificat.pem` avec un autre
certificat juste après la bascule : sur le code livré le passage suivant dit `fichier-change` ; sous M14
l'empreinte « posée » est celle de l'intrus, qui est alors rechargé (`reemis`).

## Ce que les sorties montrent, et ne montrent pas

- **M5, M6, M7 : chacune des deux normalisations a son test.** M6 ne rougit pas le cas `..`, M7 ne
  rougit pas le cas de casse : les deux tests ne se couvrent pas l'un l'autre. Z8 (C3-T2b), survivante
  jusqu'ici, est tuée. Le `normcase` de Windows est simulé par `ntpath.normcase` (patch de
  `os.path.normcase`), donc le test mord aussi sous Linux et macOS ; la CI Windows le joue avec le
  vrai.
- **M9 ne rougit qu'un test**, celui du cas « pas encore valide » devenu « valide », comme le contrat
  le prévoit : placé après l'étape 2, le bloc n'est plus atteint.
- **M3** : le changement d'une seule ligne dans la règle partagée fait rougir à la fois les tests de
  `controler_horloge` et celui de `reemettre` (`test_la_borne_est_le_debut_de_l_autorite`) : la règle
  n'a bien qu'une définition.
- **M13** passe aussi par `test_paquet_incomplet` quand on y ajoute le sous-test
  `serveur/certificat.py` : le sous-test existe parce que la boucle porte sur
  `maj.PIECES_INDISPENSABLES` ; il n'est pas rouge en M13 puisque la pièce n'est plus dans la liste.
  C'est la garde dérivée des imports qui mord, et c'est elle seule qui garde contre l'oubli.
