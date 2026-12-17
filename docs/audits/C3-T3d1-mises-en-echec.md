# C3-T3d1 — mises en échec (partielle : parties pures)

**Statut au 17 décembre 2026 : INCOMPLÈTE.** Les mutations M-d1.1 à M-d1.7 ont été jouées dans un
**clone jetable sans `origin`** (`git clone -b c3-t3d1-reliquats-python-embarque`), restauré par
`git checkout -- .` après chacune (`git status --short` vide, consigné ci-dessous). Chaque cas est
joué avec un **témoin** (non muté, vert) puis muté, sous `python3.14` et `python3.14 -O`.

**Reste à faire (non joué, budget de session) :** les lignes « Windows » du tableau — il faut une
branche jetable portant les mutations, poussée, puis un run de CI par mutation ou groupé ; lien à
consigner ici. Le run de CI de base (`50057781939`, commit `4951e05`, sans l'insertion de
`sys.path`) devait fournir le rouge attendu de `PythonEmbarqueSousWindows` : **à lire** (il était
encore en cours à l'arrêt), puis un run sur le dernier commit pour le vert.

| Mutation | Test qui rougit (pur, 3.14 et -O) | Test Windows (lien CI) |
|---|---|---|
| M-d1.1 `net session` rétabli | `DroitsDeLInstallateur.test_le_lanceur_manuel_refuse_le_python_du_path_en_console_administrateur` | `LanceurManuelSousWindows.test_service_serveur_arrete_…` : **non joué** |
| M-d1.2 contrôle des liens retiré | `test_un_lien_dans_un_ancetre_de_la_racine_est_refuse`, `test_le_controle_des_liens_precede_toute_lecture_de_droits`, `ControlerLePoste.test_un_lien_…_par_la_vraie_commande` | jonction (`InstallationSousWindows`, `PreparationRefuseeSousWindows`) : **non joué** |
| M-d1.3a `installation.py` retiré de `PIECES_INDISPENSABLES` | trois tests de `-k pieces` | — |
| M-d1.3b `generer_autorite.py` retiré | `test_les_pieces_de_l_installation_a_distance_sont_indispensables` | — |
| M-d1.3c retiré de `obligatoire` de `faire-paquet.sh` | `test_paquet.test_generateur_d_autorite_absent_efface_l_archive` | — |
| M-d1.4 insertion de `sys.path` retirée de `serveur.py` | `ServeurEnModeIsole.test_les_trois_scripts_trouvent_leurs_voisins_en_mode_isole` (ModuleNotFoundError: paquet_signe sous `python -I`, constaté aussi **sur le code de `bc0150d`**) | `PythonEmbarqueSousWindows` : run de base **à lire** |
| M-d1.5a `fournitures.py` : empreinte non jugée | `RapatrierEtVerifier.test_une_empreinte_fausse_…` ; (a') `verifier` : `test_un_fichier_corrompu_…` | — |
| M-d1.5b `preparer-poste.ps1` : empreinte non comparée | `PreparationDuPoste` (2 tests) | `PreparationRefuseeSousWindows.test_une_empreinte_alteree_…` : non joué |
| M-d1.6 contrôle du `._pth` retiré | `PreparationDuPoste` (2 tests) | `…test_une_archive_sans_pth_…` : non joué |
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
