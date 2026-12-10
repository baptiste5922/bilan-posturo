# C3-T3b — Mises en échec (M1 à M12)

**Méthode.** Les mutations « pures » sont jouées dans une copie `git ls-files -z` du dépôt,
posée **hors du dépôt** (`scratchpad/mut/copie`), initialisée en dépôt Git neuf **sans
`origin`** (les tests du paquet ont besoin d'un `git archive`). Pour chaque mutation : le
fichier d'origine est sauvegardé hors de la copie, le texte à muter doit apparaître
**exactement une fois** (sinon le harnais s'arrête), les tests
`tests.test_installation`, `tests.test_scripts_installation` et `tests.test_paquet` sont
joués sous `python3` puis `python3 -O`, le fichier est restauré par `cp`, et un **témoin**
sans mutation est rejoué (il doit être vert). Interpréteur : Python 3.14.3 avec
`cryptography` 49.0.0 (macOS) ; 28 tests Windows y sont sautés, c'est dit à chaque ligne.
Aucune mutation n'a jamais été appliquée dans le dépôt : `git diff` est vide après la passe.

Les mutations qui ne mordent que sous Windows (M1, M2, M6, M7, M8, M9) sont aussi jouées sur
une **branche jetable** `c3-t3b-mutation-Mx` poussée depuis `c3-t3b-systeme` (dernier
commit : `369230d`), avec un workflow réduit à
`tests.test_scripts_installation.InstallationSousWindows` sous `windows-latest`, Python
3.13, `BILAN_CI_WINDOWS_JETABLE=1`. Les six branches ont été supprimées, en local et sur
`origin`, après lecture des journaux ; aucun commit de mutation n'est entré dans
`c3-t3b-systeme` ni dans `main`.

| Id | Mutation | Rouge sous `python3` et `python3 -O` (Mac) | Rouge en CI Windows | Témoin |
|---|---|---|---|---|
| M1 | pose des droits retirée (`for arguments in plan` devient `for arguments in []`) | `ProtegerRacine.test_accepte_quand_la_relecture_est_saine`, `ProtegerRacine.test_un_echec_d_icacls_arrete_tout` (2/2 modes) | 5 rouges, dont `test_installation_acceptee_puis_droits_poses` (8.3 b) : [48554470928](https://github.com/baptiste5922/bilan-posturo/actions/runs/48554470928) | vert |
| M2 | `controler_python` accepte tout (`if defauts:` devient `if False:`) | 4 rouges : `ControlesEnLectureSeule.test_python_inscriptible_refuse_avec_le_geste_attendu`, `test_parent_reprenable_refuse`, `test_proprietaire_du_python_non_sur_refuse`, `test_droits_illisibles_refuses` | 2 rouges : `test_un_python_modifiable_par_les_utilisateurs_est_refuse` (8.4, cas Python) et `test_le_python_protege_est_accepte_et_celui_du_lanceur_ne_l_est_pas` : [48554485173](https://github.com/baptiste5922/bilan-posturo/actions/runs/48554485173) | vert |
| M3 | masques hexadécimaux ignorés (`masque_de_droits` rend 0) | 3 rouges : `AnalyseDesDroits.test_masques_en_hexadecimal_et_en_lettres_sont_la_meme_chose`, `AnalyseDesDroits.test_dossier_neuf_sous_c_est_inscriptible_par_au`, `DefautsDeDroits.test_droits_en_trop_cites` | (pur) | vert |
| M4 | entrées `IO` ignorées aussi en portée « arbre » | 3 rouges : `AnalyseDesDroits.test_heritage_seulement_compte_en_arbre_pas_en_parent`, `test_dossier_neuf_sous_c_est_inscriptible_par_au`, `DefautsDeDroits.test_droits_en_trop_cites` | (pur) | vert |
| M5 | propriétaire non contrôlé (`if not proprietaire_est_sur(sid)` devient `if False`) | 3 rouges : `DefautsDeDroits.test_proprietaire_non_sur`, `ControlesEnLectureSeule.test_proprietaire_du_python_non_sur_refuse`, `ProtegerRacine.test_la_relecture_refuse_un_proprietaire_non_sur` | (pur) | vert |
| M6 | sonde non retirée sur refus (le `finally` est vidé de son `Unregister-ScheduledTask`) | garde statique : `DroitsDeLInstallateur.test_le_script_est_conforme`, `test_la_garde_des_droits_mord` | 5 rouges, dont `test_un_dossier_des_bilans_ferme_a_system_est_refuse_et_la_sonde_retiree` (8.4, cas SYSTEM) : [48554498484](https://github.com/baptiste5922/bilan-posturo/actions/runs/48554498484) | vert |
| M7 | verdict de la sonde ignoré (`if ($resultatSonde -ne 0)` devient `if ($false)`) | garde statique : mêmes deux tests | 1 rouge exactement : `test_un_dossier_des_bilans_ferme_a_system_est_refuse_et_la_sonde_retiree` : [48554510893](https://github.com/baptiste5922/bilan-posturo/actions/runs/48554510893) | vert |
| M8 | `/reset /T` sur la racine (le `/reset` de la racine devient récursif) | `PlanDeProtection.test_la_racine_d_abord_jamais_en_recursif`, `test_remise_a_zero_recursive_sur_serveur_et_formulaire_seulement` | 2 rouges : `test_un_dossier_mise_a_jour_protege_garde_ses_droits_et_son_temoin` (8.3 c) et `test_un_dossier_des_bilans_ferme_a_system_…` : [48554523909](https://github.com/baptiste5922/bilan-posturo/actions/runs/48554523909) | vert |
| M9 | contrôle du port retiré de `controler` | **d'abord aucun rouge** (voir ci-dessous) ; après correction : `ControlesEnLectureSeule.test_controler_enchaine_les_quatre_controles_dans_l_ordre` | 1 rouge : `test_un_port_tenu_par_un_autre_programme_est_refuse` (8.4, cas port) : [48554534823](https://github.com/baptiste5922/bilan-posturo/actions/runs/48554534823) | vert |
| M10 | `sonder-sante` sans `cafile` ni vérification (`CERT_NONE`, `check_hostname = False`) | 5 rouges : `SondeDeSante.test_le_port_du_serveur_d_un_autre_cabinet_est_refuse_au_controle` (autorité étrangère), `test_la_chaine_refusee_ne_fait_pas_attendre`, `test_la_commande`, `GardesDuModule.test_la_sonde_ne_desactive_jamais_la_verification`, … | (pur) | vert |
| M11 | appel `proteger-racine` déplacé avant la sortie de `-Verifier` | garde statique : 6 rouges, dont `RacineDesScriptsDansLePaquet.test_verifier_precede_les_effets_de_bord` et `ChiffrementDuVolume.test_l_ordre_des_effets_reste_garde` | (statique) | vert |
| M12 | `serveur/installation.py` retiré de la liste `obligatoire` de `faire-paquet.sh` | `ClientDuPaquet.test_module_d_installation_absent_efface_l_archive` | (pur) | vert |

**M9, une mutation qui a survécu.** Première passe : zéro test rouge, `python3` comme `-O`.
Chaque contrôle avait son test, mais aucun ne vérifiait que `controler()` les **appelle**.
Cause trouvée par la mise en échec elle-même ; correction : deux tests
(`test_controler_enchaine_les_quatre_controles_dans_l_ordre`, qui fixe l'ordre et les
arguments des quatre appels, et `test_controler_s_arrete_au_premier_refus`). Seconde passe :
rouge, en normal et sous `-O`.

**Constats annexes, pris sur le vif**

- M6 fait rougir **cinq** tests Windows et non un : une sonde oubliée reste visible dans
  `Get-ScheduledTask` et fait échouer l'assertion « seule `BilanPosturo` existe » de chaque
  installation réussie ; la garde est donc plus large que la mutation.
- M8 fait aussi rougir le test du dossier des bilans fermé à SYSTEM : la remise à zéro
  récursive efface l'entrée de refus posée par le test, et la sonde réussit à tort.
- Un essai de CI antérieur aux correctifs (exécutions 48549351965, 48550390723,
  48551641864, sur une branche d'essai supprimée) a montré cinq défauts réels, tous
  corrigés avant la mutation : voir `docs/audits/C3-T3b.md`.
