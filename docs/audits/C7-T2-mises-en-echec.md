# C7-T2 — journal des mises en échec

**Date :** 2 décembre 2026
**Branche :** `c7-t2-moteur`, depuis `0dae23d` (contrat commité) ; mutations jouées
sur `f2e0352` (suite et branchement commités)
**Règle :** un garde-fou non mis en échec ne garde rien (`CLAUDE.md`). Chaque
mutation a son **témoin** (la même commande sur l'arbre sain) et le **code de
retour du test lui-même**, lu à la sortie de la commande jouée seule : aucun tube,
aucun `$?` lu après autre chose.

## Méthode

- Chaque mutation se joue dans un **clone jetable sans `origin`** :
  `git clone --no-local <dépôt> <tmp>` puis `git -C <tmp> remote remove origin`
  (`git remote -v` y rend zéro ligne). Le clone ne porte que ce qui est commité :
  ni `config.json`, ni clé, ni journal, ni dossier des bilans. Aucune mutation n'a
  touché l'arbre de travail réel.
- Le harnais (`lot.py`) est **hors dépôt**, dans le dossier de session. Avant et
  après chaque mutation il remet le clone à l'état commité (`git checkout -- .`) ;
  il **refuse une mutation sans effet** (l'ancien texte doit figurer exactement
  une fois) et affiche la ligne de `git diff --stat` de la mutation jouée.
- Témoins sains joués avant et après : `node tests/test_moteur.js` rend 0
  (« 159 cas joués, 0 en échec. Tout est vert. »), `python3 -m unittest
  tests.test_suites_node` rend 0, `python3 -O -m unittest tests.test_suites_node`
  rend 0. Les trois rendent encore 0 à la toute fin de la séquence, et
  `git status --short` du clone est vide.
- Les premières exécutions, avant tout commit, ont aussi montré le **rouge de
  départ** de la garde de branchement (voir « Branchement » plus bas).

## Mutations demandées par le contrat (§9)

« Code du test » : celui de la commande jouée (`node tests/test_moteur.js` sauf
M13). Partout 1 ; témoin 0.

| N° | Garde visée | Mutation (clone jetable) | Cas qui rougissent | Remarque |
|---|---|---|---|---|
| M1 | A1 | `"liste"` ajouté à `TYPES_RETENUS` | **A1** (nomme `liste`) ; C règle 7 « type inconnu » | le second cas rougit parce que son exemple de type écarté EST `liste`, nom que la spécification donne en §4.2 |
| M2 | A1, B `date` | `"date"` retiré de `TYPES_RETENUS` | **A1** (nomme `date`), **B `date`**, onze cas en tout (croix `date`, D `date`) | |
| M3 | B `date`, D | `champ.type === "date" ? "date" : "text"` remplacé par `"text"` (`rendu.js:1082`) | **B `date`**, **D** `date` en `empilee`, `en-ligne-bas`, `atcd`, et en bloc encadré | exactement les cinq cas qui voient un `date` |
| M4 | B | corps de `separer()` remplacé par `return;` | **B0**, **B** `texte`, `zone-texte`, `date`, `indication`, … (5 cas) | le défaut du 19 octobre, invisible à toutes les autres suites |
| M5 | C, E | `rendre()` : les blocs sont insérés un à un dans `conteneur`, sans fragment | **C sécurité « construction interrompue »**, **E** | seul le cas C qui provoque une panne en cours de construction le voit : les refus de validation précèdent la construction |
| M6 | C | `erreurs.length > 0` devient `> 99` dans `rendre()` | **C**, 98 cas | la validation n'arrête plus rien : tous les cas de refus rougissent |
| M7 | C règle 5 | contrôle de la règle 5 neutralisé (`if (false)`) | **C règle 5**, 2 cas | seuls ces deux cas |
| M8 | C règle 9 | `« règle 9 »` renuméroté `« règle 7 »` dans le message de `valeurs` | **C règle 9** « une seule option », « sans valeurs » | l'autre message de la règle 9 (option incomplète) n'a pas été muté |
| M9 | C sécurité | contrôle `texte_alternatif` neutralisé (`if (false)`) | **C sécurité** « sans texte alternatif », « texte alternatif vide » | A3 reste vert : le site existe encore dans le source |
| M9b | A3 | bloc de contrôle `texte_alternatif` supprimé, message compris | **A3** (le fragment n'est plus dans le source) ; les deux cas C ci-dessus | le site qui disparaît est vu par la garde dérivée |
| M10 | D | `"radio"` ajouté à `TYPES_COMPATIBLES_PAR_DISPOSITION.atcd` | **D** `radio` en `atcd`, seul | le groupe D juge la signature du contrôle (`input[type=radio]#option`), pas la table |
| M11 | B | `label.textContent` devient `label.innerHTML` dans `rendreChampEmpile` | **B** `texte`, `zone-texte`, `date`, et le cas « aucun texte interprété comme balisage » | |
| M12 | A2 | bloc `5: [...]` supprimé de `tests/test_moteur.js` | **A2**, la sortie nomme `5` | |
| M13 | branchement | étape `node tests/test_moteur.js` retirée de `tests.yml` | `test_chaque_suite_est_dans_la_ci`, seul | rejouée sous `python3 -O` (M13O) : même échec |

## Mutations ajoutées

| N° | Garde visée | Mutation (clone jetable) | Cas qui rougissent |
|---|---|---|---|
| M13b | branchement | étape `node tests/test_logo.js` retirée de `tests.yml` | `test_chaque_suite_est_dans_la_ci` |
| M13c | branchement | `node tests/test_moteur.js` retiré du script `test` de `package.json` | `test_chaque_suite_est_dans_npm_test` |
| M14 | A3 | le message de la règle 15 devient un refus « sécurité du moteur » (site neuf sans cas) | **A3** ; C règle 15 |
| M15 | A4 | `"marge"` ajoutée à `DISPOSITIONS_FERMEES`, sans entrée dans la table | **A4** ; D, six cas `* en « marge »` |
| M16 | A2 | règle `20.` renumérotée `21.` dans la spécification (clone) | **A2** |
| M17 | B `tableau` | un `id` ajouté aux boutons radio d'un tableau (interdit, règle 10) | **B tableau** seul |
| M18 | B `image-annotable` | attribut `alt` retiré de l'image | **B** image, B image encadrée, D image, D bloc encadré (3) |
| M19 | A1 | `grille` renommé `tuile` dans la liste de §4.1 de la spécification (clone) | **A1** |
| M20 | C règle 11 | `radio` ajouté à `TYPES_AVEC_DEFAUT_AUTORISE` | **C règle 11** `radio : defaut`, seul |
| M21 | C règle 11 | `date` ajouté à `TYPES_AVEC_INDICATION_AUTORISEE` | **C règle 11** `date : indication`, seul |
| M22 | C règle 12 | `tableau` retiré de `TYPES_AVEC_LIBELLE_OBLIGATOIRE` | **C règle 12** `tableau : libelle`, seul |
| M23 | C sécurité | contrôle des collisions de noms de radio neutralisé (`const collisions = []`) | **C sécurité** « nom de radio synthétisé… », seul |
| M24 | D bloc encadré | `date` retiré des types admis à côté d'une image encadrée | **D bloc encadré** `date`, seul |
| M25 | C règle 8 | `date` retiré de `TYPES_AVEC_CLE_OBLIGATOIRE` | **C règle 8** `date : cle`, seul |

## Limite connue, jouée et consignée (M26)

| N° | Mutation | Code des suites jouées | Lecture |
|---|---|---|---|
| M26 | `date` retiré de `TYPES_COMPATIBLES_PAR_DISPOSITION.atcd` (la table **se restreint**) | `test_moteur.js` + `test_comparaison_dom.js` + `test_grille.js` : **0** | **Aucune suite ne rougit.** Le groupe D juge le rendu des couples que la table admet et le refus de ceux qu'elle écarte ; une table qui écarte davantage reste cohérente avec elle-même. C'est le prix de ne pas recopier la table dans le test (contrat §7, §12) : la table n'est gardée que dans le sens qui rendrait un contrôle faux (M10). La dérive inverse échoue **sûre** : un schéma est refusé, jamais mal rendu. |

## Branchement : le rouge de départ

Avant d'ajouter quoi que ce soit à `tests.yml` ou à `package.json`, `python3 -m
unittest tests.test_suites_node` rendait 1 :

- sans `tests/test_moteur.js` : `test_chaque_suite_est_dans_la_ci` :
  `Lists differ: ['test_logo.js'] != []` — **la suite que la CI n'a jamais
  lancée depuis le 6 novembre** ;
- avec `tests/test_moteur.js` ajouté, sans branchement : `['test_logo.js',
  'test_moteur.js']` pour la CI et `['test_moteur.js']` pour `npm test`.

Après l'ajout des deux étapes et de la commande : 0, et 0 sous `-O`.

## Constats de la séquence

- **Aucun `assert` nu** dans `tests/test_suites_node.py` (`self.assertEqual`,
  `assertIn`, `assertGreater`) : M13O prouve qu'il mord sous `-O`.
- **Les arbres attendus ne sont pas copiés du moteur.** Écrits en littéral depuis
  l'en-tête de `rendu.js` et §5.4 ; M3, M4, M11, M17 et M18 rougissent chacun sur
  un détail qu'un arbre copié de la sortie aurait reproduit.
- **Un écart de lettre du contrat, relevé en jouant les cas.** Le contrat (§6
  étape 4) range la « clé d'option dupliquée » sous la règle 9 ; le moteur la
  refuse sous la règle **8** (« la même règle d'unicité globale qu'au point 8 »,
  spécification §7). Le cas est écrit pour la règle 8 et rangé dans la liste de
  la règle 9 : la règle 9 garde ses trois autres cas.
- **Même chose pour la règle 8 sur deux blocs** : le message nomme l'emplacement
  du **second** champ (« bloc 1, champ 0 »), jamais le premier. Le test
  n'affirme que cela (écart consigné dans `docs/ROADMAP.md`).
- **Rien dans le dépôt réel** : après la séquence, `git status --short` du dépôt
  ne montre que les trois vidéos non suivies déjà présentes, et `git diff --stat
  main -- formulaire/ tests/outils/ tests/donnees/` est vide.
