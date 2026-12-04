# C3-T2a — journal des mises en échec

**Date :** 4 décembre 2026
**Branche :** `c3-t2a-veille-certificat`, depuis `a2719ba` (contrat commité)
**Règle :** un garde-fou non mis en échec ne garde rien (`CLAUDE.md`). Chaque
mutation a son **témoin** (la même commande sur l'arbre sain, avant et après) et le
**code de retour du test lui-même**, lu à la sortie de la commande jouée seule :
aucun tube, aucun `$?` lu après autre chose.

> **Écart au contrat.** Le critère du §8 demande de consigner ces mutations dans
> `docs/audits/C3-T2a.md`. Ce fichier-là est celui de l'auditeur de sécurité, qui
> l'écrira ; le journal des mises en échec vit donc ici, comme pour C7-T2 et C9-T2
> (`docs/audits/C7-T2-mises-en-echec.md`).

## Méthode

- Chaque mutation se joue dans un **clone jetable sans `origin`** :
  `git clone --no-local <dépôt> <tmp>` puis `git -C <tmp> remote remove origin`
  (`git remote -v` y rend zéro ligne). Le clone ne porte que ce qui est commité :
  ni `config.json`, ni clé, ni journal, ni dossier des bilans. Aucune mutation n'a
  touché l'arbre de travail réel ; `git diff` du dépôt était vide après chaque série.
- Le harnais (`lot.py`, `mutations.py`) est **hors dépôt**, dans le dossier de
  session. Avant et après chaque mutation il remet le clone à l'état commité
  (`git checkout -- .`) ; il **refuse une mutation sans effet** (l'ancien texte doit
  figurer exactement une fois : deux ancres ont ainsi été corrigées avant la série)
  et affiche la ligne de `git diff --stat` de la mutation jouée. Une exécution de
  mise au point à vide (tests remplacés par un code fixe) a d'abord confirmé que
  les 37 ancres existent.
- **Deux séries.** La série complète (37 mutations) a été jouée sur `0f6cf15`. Elle a
  fait apparaître une survivante (M5g) ; le correctif (un test déterministe, puis
  l'inversion de deux lignes de `veiller_certificat` pour que son point de rendez-vous
  tombe entre la lecture et l'écriture) est le commit `a926756`, sur lequel M5g et M5h
  ont été rejouées.
- Commande de chaque mutation : `python3 -m unittest tests.test_veille_certificat`
  (plus `tests.test_serveur` pour celles qui touchent `/etat`, le vocabulaire ou une
  garde), puis la **même sous `python3 -O`**. Délai de 90 s par commande : un
  blocage compte comme rouge et est signalé.
- **Témoins sains**, joués avant et après chaque série, sur
  `tests.test_veille_certificat` + `tests.test_serveur` : code **0**, normal
  et sous `-O` (quatre témoins par série). `git status --short` du clone est vide à
  la fin.
- Python 3.14.3, `cryptography` 49.0.0 : les tests en bac à sable (certificat
  fabriqué) sont **joués**, pas sautés.

## Les gardes demandées par le §6, étape 8

« Code » : celui de la commande jouée, normal puis `-O`. Partout **1** (rouge) sauf
mention ; témoin 0.

| N° | Garde visée | Mutation (clone jetable) | Ce qui rougit | Code, normal / `-O` |
|---|---|---|---|---|
| M1 | levée de module `JETONS_ADRESSE` | `if set(JETONS_ADRESSE) != VERDICTS_ADRESSE:` devient `if False:` | `test_la_table_d_adresse_est_gardee`, `test_aucun_assert_nu_dans_les_gardes` | 1 / 1 |
| M1b | idem | la levée remplacée par `pass` | les deux mêmes | 1 / 1 |
| M1c | idem, version « assert nu » | `assert set(JETONS_ADRESSE) == VERDICTS_ADRESSE` posé, la levée rendue morte (`if False:`) | les deux mêmes **et** `test_aucun_assert_nu_ajoute_par_la_tache` | 1 / 1 |
| M2 | levée de module `EXPLICATIONS_ECHEANCE` | `if False:` | `test_les_explications_d_echeance_sont_gardees`, `test_aucun_assert_nu_dans_les_gardes` | 1 / 1 |
| M2b | idem | la levée remplacée par `pass` | les deux mêmes | 1 / 1 |
| M2c | idem, version « assert nu » | assert posé, levée morte | les deux mêmes **et** `test_aucun_assert_nu_ajoute_par_la_tache` | 1 / 1 |
| M3 | seuil d'urgence `<=` | `jours <= JOURS_CERTIFICAT_URGENT` devient `<` | `test_bornes_du_contrat`, `test_les_jours_sont_ceux_de_la_borne`, `test_les_seuils_sont_les_constantes` | 1 / 1 |
| M4 | absence de répétition en nominal | la condition « non nominal » du rappel toujours vraie | `test_etat_nominal_quatre_passages_aucune_ligne_apres_le_demarrage`, `test_etat_nominal_reste_muet_meme_apres_des_jours` | 1 / 1 |
| M5 | répétition à 24 h (borne) | `>= INTERVALLE_RAPPEL_CERTIFICAT` devient `>` | `test_non_nominal_inchange_rien_avant_24_heures_puis_une_ligne`, `test_adresse_changee_est_non_nominale…`, `test_adresse_indeterminee_est_non_nominale` | 1 / 1 |
| M5b | répétition à 24 h (valeur) | l'intervalle passe à 12 h | `test_non_nominal_inchange…`, `test_le_nombre_de_jours_n_entre_pas_dans_la_comparaison` | 1 / 1 |
| M5c | idem | l'intervalle passe à 48 h | les trois de M5 | 1 / 1 |
| M5d | idem | plus aucune répétition hors changement d'état | les trois de M5 | 1 / 1 |
| M6 | séparation des deux `try` du fil (purge d'abord) | un seul `try`, purge puis veille | `test_une_purge_qui_leve_n_empeche_pas_la_veille`, `test_les_deux_levent_et_la_boucle_continue`, `test_une_horloge_defaillante_n_empeche_pas_la_veille` | 1 / 1 |
| M6b | idem (veille d'abord) | un seul `try`, veille puis purge | `test_une_veille_qui_leve_n_empeche_pas_la_purge`, `test_les_deux_levent…`, `test_la_veille_suit_l_entretien_au_meme_passage` | 1 / 1 |
| M7 | absence d'adresse dans la ligne | `etat_certificat` rend la première adresse du certificat à la place du jeton | **41 tests** : `TestDetail` (forme et absence d'adresse, toutes les combinaisons), `test_valide_ecrit_une_ligne…`, `test_etat_porte_l_echeance…` | 1 / 1 |
| M7b | idem (ASCII du jeton) | `"adresse changée": "changee"` devient `"changée"` | 10 tests dont `test_forme_exacte_pour_toutes_les_combinaisons` | 1 / 1 |
| M7c | idem (ni `.` ni `:`) | le détail gagne un deux-points | 51 tests, dont les quatre tests de démarrage en bac | 1 / 1 |

## Mutations ajoutées

| N° | Garde visée | Mutation | Ce qui rougit | Code, normal / `-O` |
|---|---|---|---|---|
| M3b | seuil « à renouveler » | `jours < JOURS_CERTIFICAT_A_RENOUVELER` devient `<=` | `test_bornes_du_contrat`, `test_les_seuils_sont_les_constantes` | 1 / 1 |
| M3c | seuil d'expiration | `jours < 0` devient `<= 0` | `test_bornes_du_contrat`, `test_les_jours_sont_ceux_de_la_borne` | 1 / 1 |
| M3d | fonction totale | `except (TypeError, ValueError, …)` rétréci à `ValueError` : la date naïve lève | 12 erreurs, dont sept sous-cas de `test_jamais_de_levee` | 1 / 1 |
| M4b | polarité du rappel | `!=` devient `==` : nominal répété, anormal muet | cinq tests de `TestRepetition` | 1 / 1 |
| M5e | le délai repart de la dernière écriture | `mono` n'est posé qu'à la première écriture | `test_non_nominal_inchange…` seul | 1 / 1 |
| M5f | un changement d'état est écrit | la clause `etat != dernier` retirée | `test_changement_d_echeance_ecrit`, `test_passage_de_conforme_a_changee…` | 1 / 1 |
| **M5g** | verrou propre de la veille | `with _verrou_veille:` devient `if True:` | **Série 1 sur `0f6cf15` : SURVIVANTE** (code 0, normal et `-O`) : le test de concurrence comptait sur l'ordonnanceur. **Série 2 sur `a926756` :** `test_des_appels_simultanes_ne_doublent_pas_la_premiere_ligne` | série 2 : 1 / 1 |
| M5h | écriture hors `_verrou_journal` | `journaliser_technique` appelé sous `with _verrou_journal:` | série 1 : le fichier entier se **fige** (interblocage réel, le verrou n'est pas réentrant), tué à 90 s : code 124 / 124 ; série 2, ciblée sur l'espion : `test_la_ligne_ne_se_fait_pas_sous_le_verrou_des_journaux` | 1 / 1 |
| M5i | veille totale sans certificat chargé | la sortie anticipée `if charge is None: return` retirée | `test_certificat_charge_absent_ne_ecrit_rien_et_ne_leve_pas` | 1 / 1 |
| M6c | le fil appelle la veille | l'appel retiré | six tests de `TestFil`, dont la garde par l'arbre (`test_la_boucle_appelle_la_veille_par_son_nom_de_module`) | 1 / 1 |
| M6d | la veille est protégée par un `try` | l'appel nu, sans `try` | `test_une_veille_qui_leve_n_empeche_pas_la_purge`, `test_les_deux_levent…` | 1 / 1 |
| M8 | la clé est dans `CLES_ETAT` | `certificat_echeance` retirée | 22 tests (`/etat`, HTML, ordre, bac à sable) | 1 / 1 |
| M8b | sa position | placée après l'empreinte | `test_seize_cles_horodatage_inclus`, `test_cles_exactes`, `test_construire_etat_porte_les_six_cles_dans_l_ordre`, le bac | 1 / 1 |
| M8c | `/etat` recalcule la valeur | `construire_etat` rend toujours `"valide"` | `test_echeance_calculee_sur_le_certificat_charge` (quatre sous-cas), `test_etat_porte_l_echeance…` | 1 / 1 |
| M8d | la page HTML a sa ligne | la ligne « Échéance du certificat » retirée | `test_html_dit_chaque_echeance` (cinq sous-cas), le bac | 1 / 1 |
| M9 | démarrage écrit la ligne | l'appel à `veiller_certificat()` retiré de `demarrer()` | `test_expire_demarre`, `test_urgent_signale`, `test_valide_ecrit_une_ligne…`, `test_a_renouveler…`, `test_etat_porte…` | 1 / 1 |
| M9b | avertissement console | `if avertissement:` devient `if False:` | `test_expire_demarre`, `test_urgent_signale` | 1 / 1 |
| M9c | D3 : jamais de refus pour expiration | un certificat expiré fait `return 1` | `test_expire_demarre`, `test_etat_porte_l_echeance…` | 1 / 1 |
| M10 | vocabulaire fermé | `CERTIFICAT` retiré de `EVENEMENTS_TECHNIQUES` | sept tests dont `test_vocabulaire_derive_du_source` et `test_la_ligne_est_dans_technique_log` | 1 / 1 |
| M11 | renvoi au mode d'emploi | la phrase « urgent » n'y renvoie plus | `test_les_explications_renvoient_au_mode_d_emploi_sans_adresse` | 1 / 1 |

## Ce qui n'est pas gardé, et pourquoi

- **`dernier is None` dans `veiller_certificat`** est redondant : un état (tuple)
  est toujours `!=` à `None`, donc `etat != dernier` suffit à écrire la première
  ligne. Le retirer ne change aucun comportement (mutant équivalent, non joué). Il
  est gardé parce qu'il dit l'intention : « toujours au démarrage » (D6).
- **Le refus de démarrer pour un certificat expiré** n'a pas de garde par
  l'arbre, seulement des tests de comportement en bac (M9c). Ils exigent
  `cryptography` : **sautés sur le Mac avec Python 3.9.6**, la CI 3.9 et 3.13 juge.
- **Les gardes de module** sont éprouvées par une exécution du nœud `if` isolé,
  avec une table corrompue (ajout, retrait) : elles mordent sous `-O`, parce que la
  levée est explicite. Un `assert` nu à leur place est attrapé par l'arbre
  (M1c, M2c), non par le comportement : c'est voulu, c'est le piège que le dépôt
  a déjà payé quatre fois.

## Exécutions au premier plan, sous `-O`

Jouées au premier plan, après les deux séries, sur `a926756` (code lu à la
sortie de la commande seule, sortie dans un fichier) :

| Commande | Code | Résultat |
|---|---|---|
| `python3 -O -m unittest tests.test_veille_certificat tests.test_serveur tests.test_integration tests.test_conservation` (3.14.3, `cryptography` présent) | 0 | 356 tests, aucun saut |
| `python3 -m unittest tests.test_veille_certificat tests.test_serveur tests.test_conservation` (3.9.6 système, sans `cryptography`) | 0 | 292 tests, 11 sautés |
| `python3 -O -m unittest tests.test_veille_certificat` (3.9.6) | 0 | 45 tests, 6 sautés : ceux qui fabriquent un certificat |

Les tests de démarrage « expiré » et « urgent » ne sont donc **pas** jugés sous
3.9 sur le Mac : c'est la CI 3.9 et 3.13 qui les juge.
