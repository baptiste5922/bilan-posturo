# C3-T3e e2 — mises en échec (22 décembre 2026)

Chaque mutation est jouée sur une copie jetable : un clone sans `origin`, puis, pour Windows, une
branche `jetable-c3t3e2-*` poussée et supprimée ensuite, CI réduite à `windows-latest`, Python 3.14,
`tests.test_geste_unique`. Aucune donnée du cabinet dans ces copies.

## Sur les trois systèmes (gardes statiques et paquet)

Témoin vert avant et après, sous `python3` (3.14), `python3 -O` et `/usr/bin/python3` (3.9.6).

| Mutation | Rougit |
|---|---|
| M-e2.1 retrait du magasin par sujet | `GardeDuRetour` |
| M-e2.2 suppression récursive du dossier de l'application | `GardeDuRetour` |
| M-e2.3 condition « témoin présent » retirée de l'annulation | `GardeDuGeste` |
| M-e2.3b annulation à la seule condition d'un code non nul, relevé toujours fait | `GardeDuGeste` |
| M-e2.4 code de `desinstaller-demarrage.ps1` ignoré | `GardeDuRetour` |
| Ce qui existait avant l'installation n'est plus gardé | `GardeDuRetour` |
| Relevé d'avant en échec tenu pour « le PC ne portait rien » | `GardeDuGeste` |
| Appel de l'annulation retiré | `GardeDuGeste` |
| Python effacé sans renommage en `.partiel` | `GardeDuRetour` |
| « Pour la tablette » qui est un lien, suivi | `GardeDuRetour` (voir plus bas) |
| Retrait sans le verrou | `GardeDuRetour` |
| Planificateur muet lu « aucune tâche » | `GardeDuRetour` |
| `PSModulePath` non réduit | `GardeDuRetour` |
| Guillemets retirés autour du chemin dans `Desinstaller.cmd` | `GardeDuLanceurDuRetour` |
| `desinstaller-poste.ps1` au paquet standard | `tests.test_paquet` |

## Sous Windows (lanceur de CI, Python 3.14)

Témoin : run 50963338920 (`e608ae0`), sept jobs verts ; les 83 tests du module réussis, aucun saut,
en 3.9 comme en 3.14. CI des branches jetables réduite au seul job `windows-latest` 3.14 et à
`tests.test_geste_unique`. « Statique » : la garde qui rougit aussi sur ce run.

| Mutation | Tests Windows rouges | Statique | Run |
|---|---|---|---|
| M-e2.1 retrait du magasin par sujet | `test_une_autre_autorite_de_meme_sujet_reste` (8.e2.3), `test_sans_autorite_crt…`, `test_ce_qui_etait_la…` | oui | 50968292221 |
| M-e2.2 suppression récursive du dossier | `test_les_donnees_sont_intactes` (8.e2.2) | oui (8.e2.4) | 50971293913 (voir 2) |
| M-e2.3 condition « témoin » retirée | **aucun** | oui | 50968318627 |
| M-e2.3b annulation au seul code non nul, relevé toujours fait | `test_une_reinstallation_qui_echoue_a_l_etape_3…` (8.e2.6), `…_apres_les_taches…`, deux tests d'e1 | oui | 50968331417 |
| M-e2.4 code de `desinstaller-demarrage.ps1` ignoré | `test_une_mise_a_jour_en_cours_arrete_tout` (8.e2.3) | oui | 50968344503 |
| Ce qui existait avant n'est plus gardé | `test_ce_qui_etait_la_avant…` | oui | 50968361277 |
| Relevé d'avant en échec tenu pour « rien » | `test_dans_le_doute_rien_n_est_defait` | oui | 50968361277 |
| Lien « Pour la tablette » suivi | `test_un_pour_la_tablette_qui_est_un_lien…` | oui | 50968361277 |
| Appel de l'annulation retiré | les quatre tests d'annulation (8.e2.5) | oui | 50968377457 |
| Planificateur muet lu « aucune tâche » | `test_un_planificateur_muet…` | oui | 50968391018 |
| `PSModulePath` non réduit | `test_un_module_de_la_session…` (le module piège s'exécute), et tout ce qui lit `Cert:` | oui | 50968391018 |
| Guillemets retirés dans `Desinstaller.cmd` | les deux tests de `LanceurDuRetourSousWindows` | oui | 50968391018 |
| Retrait sans le verrou | `test_le_verrou_d_une_installation…` (les suivants de la classe tombent en cascade) | oui | 50968404618 |
| Python effacé sans renommage | `test_un_fichier_tenu…` | oui | 50971309987 (voir 1) |

## Ce que les mises en échec ont trouvé

1. **Le test du fichier tenu ne gardait rien** (run 50968361277 : renommage retiré, test vert).
   PowerShell descend dans les sous-dossiers d'abord et butait sur le fichier tenu avant d'avoir rien
   effacé. Des fichiers effaçables encadrent désormais le fichier tenu.
2. **Un retrait destructeur faisait tomber la préparation de la classe** (run 50968305400) : la garde
   statique rougissait, mais 8.e2.2 n'était jamais jugé. La préparation s'arrête maintenant sur des
   données atteintes et laisse le test le dire.
3. **La garde statique ne voyait pas le refus d'un lien** (première passe locale : mutation verte).
4. **M-e2.3 telle que le contrat l'écrit ne rend pas 8.e2.6 rouge** : l'annulation a deux autres
   conditions (cabinet pas en service au départ, relevé d'avant), et elle ne retire que ce qui
   n'existait pas. Seule la garde statique la voit. M-e2.3b retire les trois : 8.e2.6 rougit.
5. **M-e2.4 rencontre une seconde garde** : la relecture des tâches arrête aussi le retrait. Le test
   rougit parce qu'il exige le message du premier arrêt.

## Non mesuré

Aucun double-clic réel avec l'invite d'autorisation, aucun vrai Ctrl+C (la CI lève un
`PipelineStoppedException`), aucune fenêtre fermée par sa croix, aucune tablette, aucun PC avec un
antivirus tiers. Ces points sont dans la fiche `docs/essais/C3-T3e-windows.md`, §11.
