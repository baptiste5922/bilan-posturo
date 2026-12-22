# C3-T3e e1 — mises en échec (22 décembre 2026)

Chaque mutation est jouée sur une copie jetable : un clone sans `origin`, puis, pour Windows, une
branche poussée et supprimée ensuite. Aucune donnée du cabinet dans ces copies.

## Sur les trois systèmes (gardes statiques et paquet)

Témoin vert avant et après, sous `python3`, `python3 -O` et `/usr/bin/python3` (3.9.6). Chaque
mutation rougit sous les trois.

| Mutation | Rougit |
|---|---|
| M-e1.1 guillemets retirés autour du chemin dans `Installer.cmd` | `GardeDuLanceur` |
| M-e1.2 `-NoProfile` retiré du lanceur | `GardeDuLanceur` |
| M-e1.2 `PSModulePath` retiré du lanceur, puis du script | `GardeDuLanceur`, `GardeDuGeste` |
| M-e1.3 `Exception.Message` passé à `Consigner` | `GardeDuGeste` |
| M-e1.4 tube derrière `preparer-poste.ps1` | `GardeDuGeste` |
| M-e1.5 condition sur le témoin retirée | `GardeDuGeste` |
| M-e1.6 code d'`installer-demarrage.ps1` ignoré | `GardeDuGeste` |
| M-e1.7 `installer-poste.ps1` au paquet standard | `tests.test_paquet` |
| R1 carte illisible redevenue fatale | `PreparationDuPoste` |
| R2 `-Suivi` jamais appelé | `PreparationDuPoste` |
| R3 numéro hors liste admis | `PreparationDuPoste` |

## Sous Windows (lanceur de CI, Python 3.14)

Témoin : la CI de la branche, sept jobs verts.

| Mutation | Rougit | Run |
|---|---|---|
| M-e1.1 | `LanceurSousWindows`, les deux lancements | 50929993942 |
| M-e1.3, contrôle de forme retiré | `JournalApresEchecSousWindows`, quatre refus de `RefusDuGesteUniqueSousWindows` | 50929993942 |
| M-e1.5 | `test_une_cle_seule_sans_temoin…`, au second passage | 50929993942 |
| M-e1.6 | `test_un_serveur_muet…` : code 0 rendu | 50929993942 |
| R1 | `test_une_carte_illisible…` et `test_aucune_carte_lisible…` | 50932017482 |

## Ce que les mises en échec ont trouvé dans les tests

**Le test de la carte illisible ne gardait rien**, et il était vert en CI. Deux causes, trouvées
l'une après l'autre :

1. il lançait le script par `-Command` : le `Stop` du script restait dans sa portée et n'atteignait
   pas la fonction du module (run 50929993942, R1 verte). Il passe par `-File`, comme au
   double-clic ;
2. le faux relevé ne levait aucune erreur : PowerShell convertit `@(1, 2)` en valeur
   d'énumération (run 50931348433, R1 encore verte).

`test_le_faux_releve_est_bien_fatal_sans_le_parametre` est désormais le témoin de l'instrument : si
le faux relevé cesse de lever, il rougit au lieu de laisser les deux autres passer à vide.

## Non mis en échec

`EtapeReseauSousWindows` simule la carte illisible : **aucun PC avec Hyper-V n'a été essayé**. La
forme de l'erreur est celle du run 50909003524.
