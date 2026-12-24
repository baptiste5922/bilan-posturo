# Mises en échec C6-T15 — 24 décembre 2026

`tests/test_capture_limite.js` joué contre une copie mutée de `script.js` (`SCRIPT_A_TESTER`). Témoin sans
mutation : 10 cas verts. Vingt-trois mutations, vingt-trois détectées.

| Mutation | Cas rouges |
|---|---|
| capture toujours réputée lisible | A1, D3, A2, A4, A6, D7 |
| capture jamais lisible | A3, A1, D3, A4, A5 |
| un seul coin relu (le premier, puis le dernier) | A2 « à moitié perdue » |
| coin relu hors du canevas | A3, A1, D3, A4, A5 |
| transparence acceptée (`>= 0`) | A1, D3, A2, A4, D7 |
| contexte absent toléré ; canevas vide toléré | A6 |
| borne portée à 17 000 000 ; abaissée à 12 000 000 | A1 |
| pas de palier « un quart de moins » | l'export boucle : coupé après 25 s |
| largeur non entière ; pixel de garde retiré | A1 « nombre entier » |
| plancher à 0,5 | A2 |
| premier essai à 1,9 | A3, A1, A4, D7 |
| refus muet ; refus qui s'efface | A2 |
| nom, puis photo, du premier essai | A4 |
| page convertie non contrôlée | A5 |
| canevas perdu, retenu ou de page non libéré | D7 |

## Dans de vrais moteurs (dimensions d'un iPad Pro 11 pouces)

WebKit 27.2, borne simulée à 16 777 216 pixels, formulaire rempli :

| Essai | Captures | Résultat |
|---|---|---|
| Paysage, avant | 2 232 × 7 872 | trois pages vides, « déposé sur le PC » |
| Paysage, après | la même, puis 2 180 × 7 688 (échelle 1,95) | trois pages complètes |
| Portrait, après | 1 512 × 8 056 | complet au premier essai |
| Fiche de secours, paysage, après | comme le formulaire courant | trois pages complètes |
| Borne à 1 000 000, après | quatre essais, de 2 à 1,10 | refus, aucun PDF |

Chromium, sans borne : les trois images du PDF ont la même empreinte avant et après, pour le formulaire
courant et pour la fiche de secours.
