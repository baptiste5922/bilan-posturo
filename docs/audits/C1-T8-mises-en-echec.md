# C1-T8 — Mises en échec

Chaque ligne : une mutation de `formulaire/moteur/rendu.js`, jouée dans une copie
jetable (`git ls-files -z`), puis `node tests/test_moteur.js`. Le témoin, sans
mutation, est vert. « Vert » sous mutation serait un trou.

| Mutation | Suite (cas en échec) | Premier cas en échec |
|---|---|---|
| témoin (aucune mutation) | vert (0) |  |
| règle 21 retirée | rouge (2) | C règle 21 : liste dans un document de version 1 |
| règle 21 : version 2 admise | rouge (1) | C règle 21 : liste dans un document de version 2 |
| borne haute relevée | rouge (4) | C règle 22 : sans valeurs |
| borne haute abaissée | rouge (5) | B liste : « indication » est le texte de l'option vide ; la borne de trente entr |
| borne basse abaissée | rouge (4) | C règle 22 : sans valeurs |
| valeur vide admise | rouge (1) | C règle 22 : valeur vide, réservée à « rien de choisi » |
| doublon de valeur admis | rouge (1) | C règle 22 : valeur dupliquée, citée |
| validerListe jamais appelée | rouge (10) | C règle 22 : sans valeurs |
| option vide retirée | rouge (5) | B liste : le DOM rendu est exactement l'arbre attendu |
| indication ignorée | rouge (1) | B liste : « indication » est le texte de l'option vide ; la borne de trente entr |
| id du menu absent | rouge (4) | B liste : le DOM rendu est exactement l'arbre attendu |
| libellé interprété en balisage | rouge (2) | B liste : le DOM rendu est exactement l'arbre attendu |
| clé de liste non déclarée | rouge (1) | C règle 8 : liste : « cle » refusé (règle 8) |
| defaut admis | rouge (1) | C règle 11 : liste : « defaut » refusé (règle 11) |
| liste admise en chaussures | rouge (1) | D liste : admise en empilee, en-ligne-bas et atcd, nulle part ailleurs (contrat  |
| liste admise en bloc encadré | rouge (1) | D bloc encadré : « liste » est refusé |

**Un trou trouvé et fermé :** « liste admise en chaussures » laissait d'abord la
suite verte, parce que le croisement type × disposition se lit dans la table du
moteur. Un cas en littéral le garde désormais.
