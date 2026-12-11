# C3-T3b — Mises en échec (M1 à M39)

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

## Corrections de l'audit du 11 décembre (M13 à M23)

Même méthode : copie par `git ls-files -z` hors du dépôt, une mutation à la fois, `python3` et
`python3 -O`, témoin vert avant et après. Résultat : chaque mutation fait rougir au moins le test
prévu, dans les deux modes ; le témoin est vert (`OK (skipped=33)` sur le Mac). Les mutations qui
ne mordent que sous Windows (M15a, M16, M18) ont de plus été jouées sur des **branches jetables**
(`c3-t3b-mutation-M15a`, `-M16`, `-M18`, workflow réduit à `InstallationSousWindows` et
`LanceurManuelSousWindows`), supprimées en local et sur `origin` après lecture des journaux.

| Id | Constat | Mutation | Rouge sous `python3` et `-O` | Rouge en CI Windows |
|---|---|---|---|---|
| M13 | moyen, `DELETE` | `MASQUE_ECRITURE_PARENT` perd `DELETE` | 3 : `AnalyseDesDroits.test_portee_parent_ne_compte_que_cinq_droits`, `test_un_ancetre_intermediaire_modifiable_est_deplacable_par_delete`, `ControlesEnLectureSeule.test_un_ancetre_renommable_par_delete_est_refuse` | (pur) |
| M14 | moyen, parent immédiat | le parent immédiat n'est plus jugé avec la création de fichier (`immediat=False`) | 1 : `ControlesEnLectureSeule.test_un_parent_immediat_ou_l_on_cree_un_fichier_est_refuse` | (pur) |
| M15a | élevé, parents de la racine | `controler` n'appelle plus `controler_parents_de_la_racine` | 1 : `test_controler_enchaine_les_cinq_controles_dans_l_ordre` | 2 : `test_un_bac_sous_le_profil_est_refuse_meme_en_verifier` (un `-Verifier` depuis `%TEMP%` passait) et le test des secrets (non concluant ce jour-là, voir M16) ; run 48807918244 |
| M15b | élevé | `proteger_racine` ne juge plus les parents avant ses effets | 1 : `ProtegerRacine.test_des_parents_reprenables_refusent_avant_tout_effet` | (pur) |
| M16 | moyen, secrets | les secrets ne reçoivent plus `/setowner BA` | 1 : `PlanDeProtection.test_chaque_secret_change_de_proprietaire_avant_d_etre_reserve` | 1 exactement : `test_des_secrets_crees_par_un_autre_compte_sont_acceptes`, run 48812849466 |
| M17 | moyen, refus après effet | le message de refus ne dit plus que les droits ont changé ni comment revenir | 1 : `ProtegerRacine.test_un_refus_apres_effet_le_dit_et_dit_comment_revenir_en_arriere` | (pur) |
| M18 | moyen, console élevée | `demarrer-serveur.bat` ne détecte plus l'élévation (`net session` devient `net view`) | 1 : `DroitsDeLInstallateur.test_le_lanceur_manuel_refuse_le_python_du_path_en_console_administrateur` | 1 : `LanceurManuelSousWindows.test_en_console_administrateur_sans_chemin_le_serveur_ne_part_pas` (run 48807945152) |
| M19 | faible, poste vierge | le nettoyage du poste est enregistré avant le constat du poste vierge | 1 : `DroitsDeLInstallateur.test_le_nettoyage_du_poste_n_est_enregistre_qu_apres_le_constat_du_poste_vierge` | (garde statique) |
| M20 | faible, `-Python` | `controler_python` accepte un chemin relatif | 1 : `ControlesEnLectureSeule.test_un_chemin_relatif_est_refuse` | (pur) |
| M21 | faible, retour arrière | la fiche ne dit plus que le geste rouvre la faille | 1 : `DroitsDeLInstallateur.test_le_retour_arriere_dit_qu_il_rouvre_la_faille` | (documentaire) |
| M22 | moyen, `pyvenv.cfg` | un `pyvenv.cfg` n'est plus refusé | 1 : `ControlesEnLectureSeule.test_un_environnement_virtuel_est_refuse` (2 assertions rouges) | (pur) |
| M23 | moyen, console élevée | la fiche de recette fait de nouveau lancer `python serveur\serveur.py --config` | 1 : `DroitsDeLInstallateur.test_les_fiches_donnent_un_python_controle_pour_toute_commande_elevee` | (documentaire) |

**Constats pris sur le vif**

- Dès que les parents de la racine sont jugés, **tout essai réel lancé depuis `%TEMP%` est
  refusé** : le premier run (48806150069) en a fait rougir dix-huit sur les deux Python
  (`ChiffrementSousWindows`, `ExecutionReelleSousWindows`). C'est la preuve en CI du constat
  élevé : le bac de test, qui reproduisait l'emplacement d'un paquet extrait par le praticien,
  était sous un parent que son compte peut renommer. Les dossiers d'essai vivent désormais à
  la racine du volume, et un test réel garantit qu'un bac sous le profil est refusé, `-Verifier`
  compris.
- Créer un compte local jetable pour le test des secrets échoue en CI (« mot de passe de plus
  de 14 caractères », mesuré par un diagnostic jetable) ; `icacls /setowner` accepte en
  revanche trois SID existants non sûrs (`S-1-5-11`, `S-1-1-0`, `S-1-5-32-545`), utilisés à la
  place : les secrets appartiennent bien à un compte autre que `BA` avant l'installation.
- Le test d'enchaînement de M9 (`..._les_quatre_controles_...`) s'appelle désormais
  `..._les_cinq_controles_...` : l'appel des parents de la racine s'y ajoute, et c'est lui que M15a fait
  rougir.

## Remarques de la revue du 11 décembre (M24 à M31)

Même méthode que ci-dessus (copie `git ls-files -z` hors dépôt, `python3` et `python3 -O`, témoin
vert : `OK (skipped=33)`), sur `tests.test_installation`, `tests.test_scripts_installation`,
`tests.test_paquet` et `tests.test_serveur.PortabiliteWindows`. Toutes rouges dans les deux modes.

| Id | Remarque | Mutation | Rouge |
|---|---|---|---|
| M24 | mineur 1, la survivante | `port_est_libre` ne juge plus que l'IPv4 | 1 : `ControlesEnLectureSeule.test_le_port_est_juge_dans_les_deux_familles` (fausse `socket` : le refus de l'IPv6 seule, que le Mac ne voyait pas) |
| M25 | mineur 2 | `lire_config` relit `"config.json"` recopié | 1 : `PlanDeProtection.test_le_nom_de_la_config_vient_du_serveur` |
| M26 | mineur 2 | `fichiers_secrets` liste `"config.json"` recopié | le même test |
| M27 | mineur 3 | l'enveloppe de l'appel d'`icacls` n'attrape plus `OSError` ni `SubprocessError` | 1 (3 sous-cas : `TimeoutExpired`, `FileNotFoundError`, `PermissionError`) : `ProtegerRacine.test_un_icacls_qui_expire_ou_disparait_apres_le_premier_effet_donne_le_retour_arriere` |
| M28 | mineur 4 | le prédicat de lien est recopié dans `_a_un_lien` | 1 : `GardesDuModule.test_un_seul_predicat_de_lien` |
| M29 | mineur 5 | `faire-paquet.sh` copie de nouveau `demarrer-serveur.bat` tel quel | 1 : `ClientDuPaquet.test_les_scripts_windows_partent_en_crlf_quel_que_soit_l_arbre_de_travail` (l'archive produite, depuis des sources en LF et mêlées) |
| M30 | mineur 5 | `demarrer-serveur.bat` repasse en LF dans l'arbre | 1 : `PortabiliteWindows.test_lanceur_batch_en_crlf_et_sans_bom` |
| M31 | mineur 6 | le chemin résolu reprend le nom du paramètre (`$python = …GetFullPath($Python)`) | 3 : `DroitsDeLInstallateur.test_aucune_variable_ne_porte_le_nom_d_un_parametre_a_la_casse_pres`, `test_le_script_est_conforme`, `test_la_garde_des_droits_mord` |

**M24, une mutation qui survivait.** Rejouée par le réviseur : sur le Mac, l'IPv4 se lie par-dessus
une double pile grâce à `SO_REUSEADDR`, si bien que le test à vraie socket ne la voyait pas ; seule
la CI Windows (`test_un_port_tenu_par_un_autre_programme_est_refuse`) la voyait. Une fausse socket
rend le mordant indépendant du système.

**Constat pris sur le vif (M29).** Le `.bat` de l'arbre du Mac était en LF (`git ls-files --eol` :
`i/lf w/lf attr/text eol=crlf`) : un outil l'avait réécrit, et le paquet l'aurait embarqué tel quel.
Le test juge donc l'archive, non l'arbre, depuis trois formes de source.

## Contrôle de l'auditeur après la revue (M32 à M39)

Même méthode (copie hors dépôt, `python3` et `-O`, témoin vert `OK (skipped=33)`), mêmes quatre
modules de tests. Toutes rouges dans les deux modes.

| Id | Constat | Mutation | Rouge |
|---|---|---|---|
| M32 | faible 1 | la relecture des secrets ne rattrape plus `subprocess.SubprocessError` | 1 : `ProtegerRacine.test_une_relecture_des_secrets_qui_expire_donne_le_retour_arriere` (`TimeoutExpired`, `OSError`, `ValueError`) |
| M33 | faible 2a | `tr -d '\r#'` (la conversion mange les `#`) | `ClientDuPaquet.test_les_scripts_windows_partent_en_crlf_quel_que_soit_l_arbre_de_travail` (le contenu est jugé à l'octet, fins de ligne mises à part) ; la garde de racine des scripts rougit aussi |
| M34 | faible 2b | le contrôle « script converti non vide » est retiré | 1 : `test_une_source_vide_arrete_la_fabrication_et_ne_laisse_aucune_archive` (3 scripts) |
| M35 | faible 2b | la conversion revient à un tube, sans contrôle du statut ni de la taille (le défaut décrit) | 3 : source vide, source illisible (`chmod 0`), source absente |
| M36 | faible 2b | les trois scripts quittent la liste `obligatoire` | 1 : `test_un_script_windows_absent_de_l_archive_efface_l_archive` (un faux `zip` en tête du PATH omet les `.bat`) |
| M37 | faible 3 | l'installateur redonne `python serveur\maj.py proteger` | 1 : `DroitsDeLInstallateur.test_aucun_script_ne_fait_lancer_un_python_nu_en_console_administrateur` |
| M38 | faible 3 | le désinstallateur redonne `python serveur\maj.py etat` | le même test |
| M39 | faible 3 (trouvé en l'étendant) | le message « config.json introuvable » de l'installateur redonne `python serveur\serveur.py --config` | le même test |

**Deux constats pris sur le vif.**

- Pour M35, la première mutation écrite (retirer seulement le contrôle de statut) **ne rougissait
  pas** : dans la conversion en deux étapes, une source illisible fait échouer la redirection de
  `tr`, donc le fichier intermédiaire n'existe pas, donc l'`awk` échoue à son tour. Les trois contrôles
  (statuts, taille, liste `obligatoire`) se recouvrent donc en partie ; M35 rejoue le défaut tel que
  l'auditeur l'a décrit, le tube, et c'est lui qui rougit.
- En étendant le test aux scripts, un troisième `python serveur\serveur.py --config` nu est apparu
  dans `installer-demarrage.ps1` (le message de `config.json` absent) : corrigé de même (M39).

