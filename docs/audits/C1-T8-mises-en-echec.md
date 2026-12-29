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

## Après l'audit (amendement A1, 29 décembre 2026)

Même méthode, sur `test_moteur.js` et `test_brouillon.js`, dans quatre clones
jetables. Les trois mutations que l'audit laissait vertes (présélection par
`selectedIndex`, libellé non textuel, attribut inconnu d'une entrée) rougissent.

| Mutation | Résultat |
|---|---|
| témoin (aucune mutation) | vert |
| option vide retirée | rouge — test_moteur 5 : B liste : le DOM rendu est exactement l'arbre attendu |
| attribut inconnu d'une entrée tu | rouge — test_moteur 1 : B liste : un attribut inconnu d'une entrée est averti, en nommant l'entrée |
| espace en bord de valeur admise | rouge — test_moteur 2 : C règle 22 : valeur finie par une espace |
| libellé trop large admis | rouge — test_moteur 2 : C règle 22 : libellé trop long |
| largeur du texte relevée | rouge — test_moteur 2 : B liste : la largeur de la règle 22 est celle du menu dans style.css |
| choix disparu compté comme placé | rouge — test_brouillon 1 : B29 un choix disparu du menu : « en partie », original gardé ; seul, rien ne bouge |
| règle 21 : version 2 admise | rouge — test_moteur 1 : C règle 21 : liste dans un document de version 2 |
| libellé interprété en balisage | rouge — test_moteur 8 : B liste : le DOM rendu est exactement l'arbre attendu |
| libellé non textuel admis | rouge — test_moteur 2 : C règle 22 : entrée sans libellé |
| libellé répété admis | rouge — test_moteur 2 : C règle 22 : libellé répété |
| indication trop large admise | rouge — test_moteur 1 : C règle 22 : indication trop longue |
| capitales larges sous-comptées | rouge — test_moteur 1 : C règle 22 : libellé court mais large |
| menu laissé sans option choisie | rouge — test_brouillon 1 : B29 un choix disparu du menu : « en partie », original gardé ; seul, rien ne bouge |
| borne haute relevée | rouge — test_moteur 4 : C règle 22 : sans valeurs |
| présélection par selectedIndex | rouge — test_moteur 8 : B liste : le DOM rendu est exactement l'arbre attendu |
| libellé d'espaces admis | rouge — test_moteur 1 : C règle 22 : libellé d'espaces |
| libellés comparés tels quels | rouge — test_moteur 1 : C règle 22 : libellé répété aux espaces et à l'écriture des accents près |
| indication égale à un libellé admise | rouge — test_moteur 1 : C règle 22 : indication égale à un libellé |
| menu rétréci dans la feuille | rouge — test_moteur 1 : B liste : la largeur de la règle 22 est celle du menu dans style.css |
| tout menu sans place | rouge — test_brouillon 1 : B29 un choix disparu du menu : « en partie », original gardé ; seul, rien ne bouge |
| doublon de valeur admis | rouge — test_moteur 1 : C règle 22 : valeur dupliquée, citée |
| présélection par value | rouge — test_moteur 8 : B liste : le DOM rendu est exactement l'arbre attendu |
| valeur d'espaces admise | rouge — test_moteur 1 : C règle 22 : valeur d'espaces |
| accents non composés | rouge — test_moteur 1 : C règle 22 : libellé répété aux espaces et à l'écriture des accents près |
| indication non textuelle admise | rouge — test_moteur 1 : C règle 22 : indication non textuelle |
| texte du menu grossi | rouge — test_moteur 1 : B liste : la largeur de la règle 22 est celle du menu dans style.css |

**Essais dans de vrais navigateurs.**

- Chrome 159, `serveur.py` en bac à sable, 760 et 1 280 px : un choix disparu
  donne « en partie », l'original reste de côté après une frappe ; seule saisie,
  le brouillon est intact après 16 s. Le libellé le plus large que la règle 22
  accepte (22 capitales « MW ») et un nom suivi d'un titre se lisent en entier
  dans le PDF.
- WebKit du Mac : menus de 351 × 42 px, mêmes libellés entiers dans la capture.
  **Un défaut trouvé là, et là seulement :** la flèche, d'abord une image `data:`,
  faisait échouer la capture (« The operation is insecure ») ; Chrome n'en disait
  rien. C'est un dégradé, et un test refuse toute image dans cette règle.
- PDF du bilan témoin à 1 280 px, formulaire et fiche de secours, `main` contre
  la branche : mêmes empreintes pour les pages 1 et 2 ; la page 3 a deux variantes,
  présentes des deux côtés (l'export n'est pas déterministe, constat C1-T4a).

Reste dû : un iPad réel, et Chrome sur une tablette Android.

## Après la revue (29 décembre 2026)

Largeur comptée au plus : comparée à la chasse réelle de 931 caractères latins et
de ponctuation, en Arial et en Roboto, mesurée dans Chrome : aucun n'est
sous-compté.

| Mutation | Résultat |
|---|---|
| témoin (aucune mutation) | vert |
| poids 0,3 baissé à 0,27 | rouge — test_moteur 1 : B liste : un texte qui déborderait vraiment est refusé, quel que soit son caractèr |
| poids 0,36 baissé à 0,33 | rouge — test_moteur 1 : B liste : un texte qui déborderait vraiment est refusé, quel que soit son caractèr |
| poids 0,58 baissé à 0,55 | rouge — test_moteur 1 : B liste : un texte qui déborderait vraiment est refusé, quel que soit son caractèr |
| poids 0,79 baissé à 0,76 | rouge — test_moteur 1 : B liste : un texte qui déborderait vraiment est refusé, quel que soit son caractèr |
| poids 1,02 baissé à 0,98 | rouge — test_moteur 2 : B liste : un texte qui déborderait vraiment est refusé, quel que soit son caractèr |
| caractère imprévu compté 1,02 | rouge — test_moteur 1 : B liste : un texte qui déborderait vraiment est refusé, quel que soit son caractèr |
| « w » compté comme une minuscule ordinaire | rouge — test_moteur 1 : B liste : un texte qui déborderait vraiment est refusé, quel que soit son caractèr |
| corne et caron ignorés | rouge — test_moteur 1 : B liste : un texte qui déborderait vraiment est refusé, quel que soit son caractèr |
| toutes les espaces réduites à une | rouge — test_moteur 1 : B liste : un texte qui déborderait vraiment est refusé, quel que soit son caractèr |
| `appearance: none` retiré | rouge — test_moteur 1 : B liste : la largeur de la règle 22 est celle du menu dans style.css |
| `-webkit-appearance` retiré | rouge — test_moteur 1 : B liste : la largeur de la règle 22 est celle du menu dans style.css |
| image dans la règle `select` | rouge — test_moteur 1 : B liste : la largeur de la règle 22 est celle du menu dans style.css |
