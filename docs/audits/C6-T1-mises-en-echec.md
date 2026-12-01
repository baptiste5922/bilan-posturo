# C6-T1 — journal des mises en échec

**Date :** 1er décembre 2026. **Contrat :** `docs/contrats/C6-T1.md`, étape 6 et §9.
**Objet :** chaque garde de la tâche a été éprouvée par une mutation volontaire
du code qu'elle garde. Un test qui reste vert quand on casse ce qu'il garde ne
garde rien.

## Méthode

- **Clone jetable sans `origin`** (`git clone --no-hardlinks`, puis
  `git remote remove origin`) du commit de la tâche. Aucun fichier du cabinet
  n'y entre : seuls les fichiers suivis sont clonés. Le dépôt de travail n'a
  été touché par aucune de ces mutations.
- **Un harnais** (`mutations.py`, hors dépôt) applique chaque remplacement avec
  une garde : le motif doit apparaître **exactement une fois**, sinon la
  mutation est signalée et non jouée (la première version de M9 avait un motif
  faux, `return` au lieu de `return False` : le harnais l'a dit, rien n'a été
  joué à blanc). Après chaque mutation, `git checkout -- .` restaure le clone.
- **Témoin vert avant** : la suite `tests.test_politique_contenu` (27 tests) et
  `tests.test_integration -k test_etat_html` rendent 0 sur le clone intact,
  avant la première mutation. Un témoin non nul arrête le harnais et imprime sa
  sortie.
- **État final** : `git status --short` du clone est vide après les treize
  mutations jouées (M1 à M11, M7 en deux parties, plus M2bis) ; `git status --short` du dépôt n'affiche que les
  fichiers de la tâche.

Un témoin rouge (une erreur) a été vu à la **toute première** exécution du
harnais, concurremment à une suite complète lancée en arrière-plan sur la même
machine ; sa sortie n'avait pas été conservée. Elle ne s'est pas reproduite sur
huit exécutions consécutives, trois exécutions à froid (`__pycache__` effacés)
et deux exécutions complètes du harnais. **Cause non établie** (le soupçon
porte sur la charge : le bac à sable démarre un vrai serveur TLS sous un délai
de dix secondes) ; le harnais imprime désormais la sortie complète de tout
témoin non nul.

## Résultats

Tous les codes de retour sont ceux de `python3 -m unittest …` : **1 pour chaque
mutation**, 0 pour les témoins.

| # | Mutation volontaire | Tests qui rougissent | Code |
|---|---|---|---|
| M1 | retirer le `send_header` de la politique dans `end_headers` | `test_p1`, `test_p1b`, `test_p3`, `test_p3b`, `test_p5` (39 requêtes) | 1 |
| M2 | valeur par défaut de classe = FORMULAIRE | `test_p1`, `test_p2b` | 1 |
| M2bis | M2 **et** retrait de la remise à zéro de `handle_one_request` | `test_p1`, `test_p2`, `test_p2b`, `test_p3c`, `test_p5` (13 requêtes, dont 401 et `/sante`) | 1 |
| M3 | retirer la remise à zéro de `handle_one_request` | `test_p2`, `test_p3c` | 1 |
| M4 | rétablir dans `repondre_etat` son `send_header` propre, sans retirer celui de `end_headers` | `test_p3`, `test_p3b`, `test_p5` (`GET` et `HEAD /etat`), `test_etat_html` (`tests/test_integration.py`) | 1 |
| M5 | décider la fiche de secours sur `self.path == "/index-v1.html"` | `test_p5` (5 requêtes : `/./index-v1.html`, `?x=1`, `%2e`, `sous/..`, `#x`) | 1 |
| M6 | ajouter `'unsafe-inline'` à `style-src` de FORMULAIRE | `test_p7`, `test_p8` | 1 |
| M7a | changer un caractère du hachage dans `serveur.py` | `test_p8` | 1 |
| M7b | changer un caractère de `xn` dans une copie de `html2canvas.min.js` | `test_p8` | 1 |
| M8 | ajouter `script-src 'self'` à SECOURS | `test_p9` | 1 |
| M9 | poser la politique dans `autorise_lecture` **avant** l'authentification | `test_p5` (4 requêtes : les 401 sur `/index-v1.html`, `/`, `/index.html`, `/./index-v1.html`) | 1 |
| M10 | écrire la politique en littéral dans `autorise_lecture` | `test_p3c`, `test_p5` (7 requêtes) | 1 |
| M11 | retirer la remise à fermée de `send_error` (ajout de la tâche, voir ci-dessous) | `test_p5` (3 requêtes : `/absent.html` en `GET` et `HEAD`, `/images/absent-v1.html`) | 1 |

Sortie brute du harnais, telle qu'elle a été produite :

```
témoin avant : code=0 OK
témoin avant (test_etat_html) : code=0 OK
M1 code=1 {'test_p1_end_headers_ecrit_une_seule_ligne': 1, 'test_p1b_end_headers_suit_l_attribut': 1, 'test_p3_un_seul_send_header_de_la_politique_dans_end_headers': 1, 'test_p3b_aucune_autre_occurrence_du_nom_de_l_en_tete': 1, 'test_p5_une_seule_politique_par_reponse_et_la_bonne': 39}
M2 code=1 {'test_p1_end_headers_ecrit_une_seule_ligne': 1, 'test_p2b_valeur_par_defaut_de_classe_fermee': 1}
M2bis code=1 {'test_p1_end_headers_ecrit_une_seule_ligne': 1, 'test_p2_handle_one_request_remet_la_valeur_fermee': 1, 'test_p2b_valeur_par_defaut_de_classe_fermee': 1, 'test_p3c_les_affectations_n_ont_que_des_constantes_pour_valeur': 1, 'test_p5_une_seule_politique_par_reponse_et_la_bonne': 13}
M3 code=1 {'test_p2_handle_one_request_remet_la_valeur_fermee': 1, 'test_p3c_les_affectations_n_ont_que_des_constantes_pour_valeur': 1}
M4 code=1 {'test_p3_un_seul_send_header_de_la_politique_dans_end_headers': 1, 'test_p3b_aucune_autre_occurrence_du_nom_de_l_en_tete': 1, 'test_p5_une_seule_politique_par_reponse_et_la_bonne': 2, 'test_etat_html': 1}
M5 code=1 {'test_p5_une_seule_politique_par_reponse_et_la_bonne': 5}
M6 code=1 {'test_p7_directives_du_formulaire': 1, 'test_p8_le_hachage_est_derive_de_html2canvas': 1}
M7a code=1 {'test_p8_le_hachage_est_derive_de_html2canvas': 1}
M7b code=1 {'test_p8_le_hachage_est_derive_de_html2canvas': 1}
M8 code=1 {'test_p9_la_politique_de_secours_ne_charge_rien': 1}
M9 code=1 {'test_p5_une_seule_politique_par_reponse_et_la_bonne': 4}
M10 code=1 {'test_p3c_les_affectations_n_ont_que_des_constantes_pour_valeur': 1, 'test_p5_une_seule_politique_par_reponse_et_la_bonne': 7}
M11 code=1 {'test_p5_une_seule_politique_par_reponse_et_la_bonne': 3}
git status après toutes : ''
```

## Ce que ce journal dit de plus que le contrat

**M2 ne fait pas rougir P5, contrairement au contrat (§9).** Le contrat attendait
« P1, P5 (401, `/sante`) ». Or `handle_one_request` remet la valeur fermée à
chaque requête : la valeur par défaut de **classe** est masquée sur tout chemin
qui passe par une vraie requête. Seul un gestionnaire nu (P1) la voit. Pour que
P5 voie la valeur par défaut, il faut aussi retirer la remise : c'est **M2bis**,
où P5 rougit sur 13 requêtes dont les 401 et `/sante`. Les deux gardes se
couvrent donc l'une l'autre, aucune ne suffit seule, et c'est pourquoi M2bis est
consignée. Rien dans le code n'a changé pour cela.

**M3 fait aussi rougir P3c.** La garde d'arbre syntaxique exige une affectation
dans `handle_one_request` : retirer la remise la lui fait manquer. C'est voulu
(témoin de vacuité de la garde), et le contrat ne l'avait pas prévu.

**M11 est une mutation en plus des dix.** Elle éprouve `Gestionnaire.send_error`,
que le contrat n'avait pas prévu (écart signalé au constat
`docs/references-visuelles/CONSTAT-2026-12-01-C6-T1.md` et au compte rendu de
l'implémentation) : sans lui, un fichier **absent** recevait la politique du formulaire,
parce que l'absence n'est constatée qu'à l'ouverture, dans `send_head`, après
que `autorise_lecture` a choisi.

**M6 fait rougir P8 en plus de P7.** P8 exige que `style-src` soit exactement
`{'self', hachage dérivé}` : toute source de plus la fait rougir.

**P3 sur le code d'origine.** La garde `test_p3b` (un seul littéral
`Content-Security-Policy` dans le module) passe sur `08c2be5`, où l'unique
littéral est celui de `repondre_etat`. C'est `test_p3` (le littéral est dans
`end_headers`) qui rougit alors. Les deux sont gardées.

## Sous `python3 -O`

Les gardes de ce fichier sont des `self.assert…`, jamais des `assert` nus. La
suite de la tâche est jouée une fois sous `python3 -O` au premier plan : 27
tests, code 0 (voir le compte rendu).
