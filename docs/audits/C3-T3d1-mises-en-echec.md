# C3-T3d1 — mises en échec

**Statut au 18 décembre 2026 : COMPLÈTE.** Les parties pures (M-d1.1 à M-d1.7) ont été jouées le
17 décembre dans un **clone jetable sans `origin`**, restauré par `git checkout -- .` après chacune,
chaque cas avec un **témoin** (non muté, vert), sous `python3.14` et `python3.14 -O`. Les lignes
**Windows** ont été jouées le 18 décembre par une branche jetable poussée puis supprimée
(`c3-t3d1-mutations-jetables`, commit `5d2eb61`, **jamais fusionnée**) qui porte cinq mutations à
la fois (M-d1.1, M-d1.2, M-d1.4, M-d1.5b, M-d1.6, sur les fichiers où chacune est isolée) :
**run 50243093335**. Le témoin est le même code sans mutation : **run 50245975895 (commit `b100d85`)** (vert).
Chaque test Windows ci-dessous est « ok » au témoin et « FAIL » sous mutation.

Deux découvertes de la CI, consignées parce qu'elles auraient fait mentir un test :

- **`PSModulePath` du pas « Run tests »** (PowerShell 7) : un Windows PowerShell 5.1 qui en hérite
  ne trouve plus `Get-FileHash` (run 50057781939). Le premier rouge « attendu » (`ModuleNotFoundError`)
  n'a donc pas été obtenu à cette date : la préparation échouait avant d'écrire quoi que ce soit.
  Corrigé dans les tests (`environnement_windows_powershell`), le script n'a pas bougé.
- **`net session` après `Stop-Service LanmanServer`** rend 0 : le service « Server » démarre sur
  déclencheur (tube `srvsvc`). Le contrat supposait le contraire ; le test désactive donc le service
  avant de l'arrêter (le cas réel d'un poste durci), et le rétablit.

| Mutation Windows | Test qui rougit (run 50243093335, `windows-latest`, 3.9 et 3.13) |
|---|---|
| M-d1.1 `net session` rétabli | `LanceurManuelSousWindows.test_service_serveur_arrete_la_console_administrateur_est_encore_reconnue` |
| M-d1.2 contrôle des liens retiré | `InstallationSousWindows.test_une_jonction_dans_le_chemin_de_la_racine_est_refusee_meme_en_verifier` ; `PreparationRefuseeSousWindows.test_une_jonction_dans_le_chemin_refuse_l_etape_2_et_n_ecrit_rien_dans_le_bac` |
| M-d1.4 insertion de `sys.path` retirée | `PythonEmbarqueSousWindows.test_les_trois_scripts_demarrent_sous_le_pth` : `ModuleNotFoundError: No module named 'paquet_signe'`, `serveur.py` ligne 101, avec le **vrai** Python embarqué 3.14.11 |
| M-d1.5b empreinte non comparée | `PreparationRefuseeSousWindows.test_une_empreinte_alteree_refuse_l_etape_1_et_fournitures_rend_1` |
| M-d1.6 contrôle du `._pth` retiré | `PreparationRefuseeSousWindows.test_une_archive_sans_pth_est_refusee_et_le_partiel_retire` |

Mesure consignée par `test_ce_que_le_pth_met_dans_sys_path_est_consigne` (CI) : sous le `._pth` de
3.14.11, `sys.path` vaut `['…\\python314.zip', '…\\python-3.14.11']`, `isole 1`, `safe_path True` :
le dossier du script n'y est **pas**, la documentation du `._pth` est exacte et l'insertion de
`serveur.py` est nécessaire (étape 9 du contrat : la mutation rougit).

Sur le même run, `test_rien_n_est_ecrit_dans_le_bac_a_ce_stade` rougit aussi : ce n'est pas une
mutation, c'est un défaut du test (sa sonde écrivait dans le bac), corrigé au commit `b100d85`.

## Parties pures

| Mutation | Test qui rougit (pur, 3.14 et -O) | Test Windows (lien CI) |
|---|---|---|
| M-d1.1 `net session` rétabli | `DroitsDeLInstallateur.test_le_lanceur_manuel_refuse_le_python_du_path_en_console_administrateur` | `LanceurManuelSousWindows.test_service_serveur_arrete_…` : rouge, run 50243093335 |
| M-d1.2 contrôle des liens retiré | `test_un_lien_dans_un_ancetre_de_la_racine_est_refuse`, `test_le_controle_des_liens_precede_toute_lecture_de_droits`, `ControlerLePoste.test_un_lien_…_par_la_vraie_commande` | jonction (`InstallationSousWindows`, `PreparationRefuseeSousWindows`) : rouge, run 50243093335 |
| M-d1.3a `installation.py` retiré de `PIECES_INDISPENSABLES` | trois tests de `-k pieces` | — |
| M-d1.3b `generer_autorite.py` retiré | `test_les_pieces_de_l_installation_a_distance_sont_indispensables` | — |
| M-d1.3c retiré de `obligatoire` de `faire-paquet.sh` | `test_paquet.test_generateur_d_autorite_absent_efface_l_archive` | — |
| M-d1.4 insertion de `sys.path` retirée de `serveur.py` | `ServeurEnModeIsole.test_les_trois_scripts_trouvent_leurs_voisins_en_mode_isole` (ModuleNotFoundError: paquet_signe sous `python -I`, constaté aussi **sur le code de `bc0150d`**) | `PythonEmbarqueSousWindows` : rouge, run 50243093335 |
| M-d1.5a `fournitures.py` : empreinte non jugée | `RapatrierEtVerifier.test_une_empreinte_fausse_…` ; (a') `verifier` : `test_un_fichier_corrompu_…` | — |
| M-d1.5b `preparer-poste.ps1` : empreinte non comparée | `PreparationDuPoste` (2 tests) | `PreparationRefuseeSousWindows.test_une_empreinte_alteree_…` : rouge, run 50243093335 |
| M-d1.6 contrôle du `._pth` retiré | `PreparationDuPoste` (2 tests) | `…test_une_archive_sans_pth_…` : rouge, run 50243093335 |
| M-d1.7 `Set-NetIPAddress` ajouté | `PreparationDuPoste.test_le_script_est_conforme` | — |

## Sortie brute du harnais

```
=== M-d1.1 net session retabli (demarrer-serveur.bat)
  TEMOIN python3.14 : rc=0 ['OK']
  TEMOIN python3.14 -O : rc=0 ['OK']
  MUTE   python3.14 : rc=1 ['FAILED (failures=1)']
     rouge : test_le_lanceur_manuel_refuse_le_python_du_path_en_console_administrateur
  MUTE   python3.14 -O : rc=1 ['FAILED (failures=1)']
     rouge : test_le_lanceur_manuel_refuse_le_python_du_path_en_console_administrateur
  restauré, git status --short : ''
=== M-d1.2 controle des liens retire de controler_parents_de_la_racine
  TEMOIN python3.14 : rc=0 ['OK']
  TEMOIN python3.14 -O : rc=0 ['OK']
  MUTE   python3.14 : rc=1 ['FAILED (failures=3)']
     rouge : test_le_controle_des_liens_precede_toute_lecture_de_droits
     rouge : test_un_lien_dans_le_chemin_de_la_racine_est_refuse_par_la_vraie_commande
     rouge : test_un_lien_dans_un_ancetre_de_la_racine_est_refuse
  MUTE   python3.14 -O : rc=1 ['FAILED (failures=3)']
     rouge : test_le_controle_des_liens_precede_toute_lecture_de_droits
     rouge : test_un_lien_dans_le_chemin_de_la_racine_est_refuse_par_la_vraie_commande
     rouge : test_un_lien_dans_un_ancetre_de_la_racine_est_refuse
  restauré, git status --short : ''
=== M-d1.3a installation.py retire de PIECES_INDISPENSABLES
  TEMOIN python3.14 : rc=0 ['OK']
  TEMOIN python3.14 -O : rc=0 ['OK']
  MUTE   python3.14 : rc=1 ['FAILED (failures=3)']
     rouge : test_les_modules_importes_sont_des_pieces_indispensables
     rouge : test_les_pieces_citees_par_les_scripts_de_la_racine_sont_indispensables
     rouge : test_les_pieces_de_l_installation_a_distance_sont_indispensables
  MUTE   python3.14 -O : rc=1 ['FAILED (failures=3)']
     rouge : test_les_modules_importes_sont_des_pieces_indispensables
     rouge : test_les_pieces_citees_par_les_scripts_de_la_racine_sont_indispensables
     rouge : test_les_pieces_de_l_installation_a_distance_sont_indispensables
  restauré, git status --short : ''
=== M-d1.3b generer_autorite.py retire de PIECES_INDISPENSABLES
  TEMOIN python3.14 : rc=0 ['OK']
  TEMOIN python3.14 -O : rc=0 ['OK']
  MUTE   python3.14 : rc=1 ['FAILED (failures=1)']
     rouge : test_les_pieces_de_l_installation_a_distance_sont_indispensables
  MUTE   python3.14 -O : rc=1 ['FAILED (failures=1)']
     rouge : test_les_pieces_de_l_installation_a_distance_sont_indispensables
  restauré, git status --short : ''
=== M-d1.3c generer_autorite.py retire de la liste obligatoire de faire-paquet.sh
  TEMOIN python3.14 : rc=0 ['OK']
  TEMOIN python3.14 -O : rc=0 ['OK']
  MUTE   python3.14 : rc=1 ['FAILED (failures=1)']
     rouge : test_generateur_d_autorite_absent_efface_l_archive
  MUTE   python3.14 -O : rc=1 ['FAILED (failures=1)']
     rouge : test_generateur_d_autorite_absent_efface_l_archive
  restauré, git status --short : ''
=== M-d1.4 insertion de sys.path retiree de serveur.py
  TEMOIN python3.14 : rc=0 ['OK']
  TEMOIN python3.14 -O : rc=0 ['OK']
  MUTE   python3.14 : rc=1 ['FAILED (failures=1)']
     rouge : test_les_trois_scripts_trouvent_leurs_voisins_en_mode_isole
  MUTE   python3.14 -O : rc=1 ['FAILED (failures=1)']
     rouge : test_les_trois_scripts_trouvent_leurs_voisins_en_mode_isole
  restauré, git status --short : ''
=== M-d1.5a fournitures.py : l'empreinte du telechargement n'est plus jugee
  TEMOIN python3.14 : rc=0 ['OK']
  TEMOIN python3.14 -O : rc=0 ['OK']
  MUTE   python3.14 : rc=1 ['FAILED (failures=1)']
     rouge : test_une_empreinte_fausse_ne_laisse_aucun_fichier_et_rend_1
  MUTE   python3.14 -O : rc=1 ['FAILED (failures=1)']
     rouge : test_une_empreinte_fausse_ne_laisse_aucun_fichier_et_rend_1
  restauré, git status --short : ''
=== M-d1.5a' fournitures.py : verifier ne recalcule plus l'empreinte
  TEMOIN python3.14 : rc=0 ['OK']
  TEMOIN python3.14 -O : rc=0 ['OK']
  MUTE   python3.14 : rc=1 ['FAILED (failures=1)']
     rouge : test_un_fichier_corrompu_est_remplace_par_un_fichier_conforme
  MUTE   python3.14 -O : rc=1 ['FAILED (failures=1)']
     rouge : test_un_fichier_corrompu_est_remplace_par_un_fichier_conforme
  restauré, git status --short : ''
=== M-d1.5b preparer-poste.ps1 : l'empreinte n'est plus comparee
  TEMOIN python3.14 : rc=0 ['OK']
  TEMOIN python3.14 -O : rc=0 ['OK']
  MUTE   python3.14 : rc=1 ['FAILED (failures=2)']
     rouge : test_chaque_regle_rougit_sur_sa_mutation
     rouge : test_le_script_est_conforme
  MUTE   python3.14 -O : rc=1 ['FAILED (failures=2)']
     rouge : test_chaque_regle_rougit_sur_sa_mutation
     rouge : test_le_script_est_conforme
  restauré, git status --short : ''
=== M-d1.6 preparer-poste.ps1 : controle du fichier pth retire
  TEMOIN python3.14 : rc=0 ['OK']
  TEMOIN python3.14 -O : rc=0 ['OK']
  MUTE   python3.14 : rc=1 ['FAILED (failures=2)']
     rouge : test_chaque_regle_rougit_sur_sa_mutation
     rouge : test_le_script_est_conforme
  MUTE   python3.14 -O : rc=1 ['FAILED (failures=2)']
     rouge : test_chaque_regle_rougit_sur_sa_mutation
     rouge : test_le_script_est_conforme
  restauré, git status --short : ''
=== M-d1.7 preparer-poste.ps1 : Set-NetIPAddress ajoute
  TEMOIN python3.14 : rc=0 ['OK']
  TEMOIN python3.14 -O : rc=0 ['OK']
  MUTE   python3.14 : rc=1 ['FAILED (failures=1)']
     rouge : test_le_script_est_conforme
  MUTE   python3.14 -O : rc=1 ['FAILED (failures=1)']
     rouge : test_le_script_est_conforme
  restauré, git status --short : ''
```
