# C1-T7 — Mises en échec des gardes nouvelles

Chaque mutation est jouée dans une copie `git ls-files -z` du dépôt, hors
dépôt (`cd … || exit 1` en tête du harnais), sur `formulaire/moteur/rendu.js`
seul ; chacune est suivie de `node tests/test_moteur.js`. Un témoin (M0, aucune
mutation) reste vert : le harnais ne ment pas. Une mutation sans effet sur le
texte est signalée par le harnais, aucune ne l'a été.

| # | Garde éprouvée | Mutation | Cas qui rougissent |
|---|---|---|---|
| M0 | harnais | aucune | 0 échec (témoin) |
| M1 | registre **unique** | les `titre_cle` déclarés dans un registre à part (`new Map()`) | 7 : règle 14 titre/bloc, F3 bloc/titre, titre/titre, titre/champ, titre/option, titre/cellule, titre/grille |
| M2a | paires, genre bloc | la clé de bloc n'est plus déclarée | 10 (règles 4, 14, 18, 8…, F3 de toute paire avec « bloc ») |
| M2b | paires, genre titre | le `titre_cle` n'est plus déclaré | 7 |
| M2c | paires, genre champ | la clé de champ n'est plus déclarée | 10 |
| M2d | paires, genre option | la clé d'option n'est plus déclarée | 7 |
| M2e | paires, genre cellule | la clé de cellule n'est plus déclarée | 7 |
| M2f | paires, genre grille | la clé de grille n'est plus déclarée | 5 |
| M3a | message à deux emplacements | le premier emplacement (« déjà déclarée au … ») retiré | 27 |
| M3b | message à deux emplacements | le second emplacement (entre parenthèses) retiré | 27 |
| M4 | dérivation des sites d'id (F1) | le titre écrit `setAttribute('id', bloc.cle)` (guillemets simples, hors du motif de F1) | 2 : F1 (le site `bloc.titre_cle` a disparu) et F2 |
| M4b | **propriété DOM** (A3), isolée | `setAttribute('id', bloc.cle)` ajouté APRÈS le site légitime : F1 reste vert | 2 : F2 (id en double dans le DOM du pilote) et `B aucun texte du schéma…` |
| M5 | dérivation (F1) | un site d'id nouveau (`bloc.cle + "-extra"`) sans genre | 2 : F1 et `B tableau` |
| M6 | pas de sur-refus (F5) | `titre_cle` déclaré même sans `titre` | 1 : F5 |

Le garde-fou « chaque refus a son cas » (A3 de `test_moteur.js`) ne vise que les
refus « sécurité du moteur » : les messages de collision portent un numéro de
règle (4, 8, 14, 18) et sont gardés par la garde A2 (une règle sans cas rougit),
les cas de `CAS_REGLES` et la table des paires F3.

Limite : la paire cellule/grille ne peut pas être construite (une clé de cellule
contient « __ », une clé de grille jamais, règle 17) ; et deux cellules de même
clé impliquent deux grilles de même clé, dont la collision est aussi rapportée
(règle 8) : le cas cellule/cellule vérifie donc la présence du message de
cellule parmi les refus, pas son exclusivité.
