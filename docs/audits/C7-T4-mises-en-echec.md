# C7-T4 — Mises en échec de la recette du parc

Relevées le 22 décembre 2026. Chaque mutation n'existe que dans la copie dont le paquet est fabriqué :
rien de `serveur/`, `formulaire/`, `outils/` ni des scripts d'installation n'a changé dans le dépôt
(`git diff 417927a` vide sur ces chemins).

## La recette, sur un Windows neuf

Exécution `workflow_dispatch` avec `mises_en_echec=true`, commit `4509985`, lanceurs
`win25-vs2026 20261213.340.1` :
<https://github.com/baptiste5922/bilan-posturo/actions/runs/51151116391>

Les seize travaux sont verts. Le travail `test (macos-latest, 3.14)`, annulé sans aucune étape faute de
lanceur, a été relancé seul.

| Variante | Mutation du produit | Constat attendu | Premier constat faux | Observé |
|---|---|---|---|---|
| `aucune` | aucune (témoin) | aucun | aucun, 23 sur 23 | verte, 249 s |
| X1 | `installer-demarrage.ps1` : `throw` avant le démarrage immédiat | I1 | I1 | code 1 au lieu de 0 |
| X2 | `installer-demarrage.ps1` : tâche de mise à jour sous un autre nom | I2 | I2 | `BilanPosturo-MiseAJour-X2` |
| X3 | `paquet_signe.py` : le refus de signature ne se déclenche plus | S1 | S1 | `HORS_PLAGE` au lieu de `SIGNATURE_INVALIDE` |
| X4 | `maj.py`, `_restaurer` : les fichiers d'avant ne sont plus reposés | R2 | R2 | `echec-retour` au lieu de `revenue` |
| X5 | `maj.py`, `basculer` : `bilans` effacé avant la vérification | U4 | U4 | un bilan disparu |
| X6 | `desinstaller-poste.ps1` : `bilans` effacé avant la fin | Z3 | Z3 | deux bilans disparus |
| X7 | `maj.py`, `verifier` : une version en attente n'est jamais appliquée | U1 | U1 | `repos`, aucune version |

La livraison a avait été jouée seule auparavant (commit `3e8cf68`, onze constats, X1, X2 et X6 rougissant
chacune le sien) :
<https://github.com/baptiste5922/bilan-posturo/actions/runs/51144371547>

Dans cette exécution, `test (windows-latest, 3.9)` a d'abord rougi sur un défaut étranger à la recette
(contrat, « Défauts découverts ») ; relancé seul après capture, il est vert.

## Les gardes sans Windows (`tests/test_recette_parc.py`)

Harnais sur une copie par `git ls-files -z`, témoin vert au début et à la fin, ancre exigée unique, joué
normalement puis sous `python -O` : **trente-deux mutations, trente-deux rouges**, dans les deux modes
pour trente d'entre elles (la clé sous un nom anodin et le paquet étranger signé par la clé de confiance
n'ont été joués que normalement).

Refus de départ sans l'une ou l'autre variable, sans droits d'administrateur, ou refus non suivi d'effet ;
verdict qui accepte n'importe quel constat faux, ignore une erreur ou un parcours incomplet ; constat
« presque vrai » ; mot de passe ou IPv4 non retirés, contrôle de fuite absent ; liste d'artefact ouverte,
`config.json` admis, fichier manquant tu ; ancre double admise ; travail d'intégration sous condition, à
échec toléré, à variante retirée, à rétention longue ou sans inventaire ; constat plus évalué ; clé privée
emportée (sous un nom interdit, puis sous un nom anodin) ; clés non effacées après un échec ; paquet
étranger signé par la clé de confiance ; plage qui n'exclut plus l'instant ; autorité d'essai non conforme
au contrôle strict ou nommée comme celle d'un cabinet ; paquet « bonne » identique à la version installée ;
lignes de journal répétées par la console imprimées, ou `journal.log` lu par le diagnostic.

**Une faute corrigée après l'exécution 51151116391.** Le produit écrit chaque ligne de `journal.log` sur la
sortie d'erreur aussi : en cas d'échec, la sortie de `maj.py verifier` imprimée par le pilote en portait
(lignes `MAJ_…`, sans nom ni adresse ; visibles dans les journaux des mises en échec de cette exécution).
Ces lignes sont désormais retirées de toute sortie console avant impression. Rejouée sur le code corrigé
(commit `c1e4d28`), la même matrice rend les mêmes sept constats, témoin vert, et les seize travaux sont
verts : <https://github.com/baptiste5922/bilan-posturo/actions/runs/51163435088>
