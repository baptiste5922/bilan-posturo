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

## Corrections d'audit et de revue (22 décembre 2026)

Même méthode : copie jetable sans `origin`, branches supprimées ensuite. La CI Windows des branches
jetables est réduite à `tests.test_geste_unique`. Témoin : la CI de la branche, sept jobs.

| Constat | Mutation | Statique (`python3`, `-O`, 3.9.6) | Windows |
|---|---|---|---|
| Témoin oublié | témoin écrit sur un cabinet en service | rouge | rouge, run 50948587774 |
| Témoin oublié | la tâche ne l'emporte plus sur le témoin | rouge | rouge, run 50948596859 |
| Témoin oublié | traces du certificat non cherchées | rouge | rouge, run 50948587774 (la clé est refaite) |
| Témoin oublié | témoin périmé gardé | rouge | non jouée |
| `PSModulePath` | `Join-Path` avant la réduction (script) | rouge | rouge, run 50948587774 : **le module piégé s'exécute** |
| `PSModulePath` | `Join-Path` avant la réduction (lanceur) | rouge | non jouée (processus non élevé) |
| Une seule installation | refus retiré | rouge | rouge, run 50948587774 |
| Une seule installation | verrou abandonné non repris | rouge | rouge, run 50948596859 |
| Formes du journal | `ligne`, puis `erreur`, relâchées à `.` | rouge | sans objet (garde statique) |
| Réseau Public | avertissement retiré | rouge | rouge, run 50949925234 |
| Carte illisible | choix automatique rétabli | rouge | rouge, run 50948596859 |
| Étape 10 | retour retiré | rouge | rouge, run 50948596859 |
| Dérogation à l'écran | remplacement du message retiré | rouge | rouge, run 50948596859 |

Deux tests neufs étaient faux à leur premier passage, et la CI l'a dit : le faux
`Get-NetConnectionProfile` était aussi appelé par `Get-NetIPConfiguration` (runs 50944534135,
50948587774) ; les sous-cas des traces s'enchaînaient quand le premier rougissait.

## Réaudit : R-1 et R-2 (22 décembre 2026)

Jouées après le réaudit, avec les corrections de `1e6ff10` : branches jetables, supprimées ensuite, CI
réduite à `windows-latest`, Python 3.14. Reportées ici à l'occasion d'e2.

| Constat | Mutation | Rougit | Run |
|---|---|---|---|
| R-1 planificateur muet | relevé des tâches en `-ErrorAction SilentlyContinue` | `test_un_planificateur_muet…` et les deux gardes statiques | 50956504535 |
| R-2 erreur du relevé sans carte rendue | `$releveIncomplet` ne regarde plus les erreurs | `test_une_erreur_du_releve_interdit_le_choix_automatique` | 50956504535 |
| R-2, l'autre sens | le filtre des erreurs bénignes rendu inopérant | `test_le_releve_reel…`, `test_une_absence_de_route…`, `test_un_releve_en_echec…` | 50956513766 |

**Non mesuré.** Aucun essai sur un vrai PC : ni double-clic, ni deux fenêtres à la main, ni carte
Hyper-V réelle, ni réseau réellement classé Public.
