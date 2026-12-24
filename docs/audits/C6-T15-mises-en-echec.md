# Mises en échec C6-T15 — 24 décembre 2026

`tests/test_capture_limite.js` joué contre une copie mutée de `script.js` (`SCRIPT_A_TESTER`), après les
corrections de l'audit et de la revue. Témoin sans mutation : 18 cas verts. 43 mutations, 43 détectées.
Une première version laissait passer « borne sous le plancher suivie » : le cas F2 a été resserré.

| Mutation | Cas rouges |
|---|---|
| toujours lisible | A1 ; D3 ; A2 ; A4 ; F2 ; D7 |
| jamais lisible | A3 ; A1 ; D3 ; A4 ; A5 ; F2 ; É1 ; M1 |
| un seul coin (début) | A2 |
| un seul coin (fin) | A2 |
| coin hors canevas | A3 ; A1 ; D3 ; A4 ; A5 ; F2 ; É1 ; M1 |
| alpha >= 0 | A1 ; D3 ; A2 ; A4 ; F2 ; M1 ; D7 |
| contexte nul toléré | A6 |
| canevas vide toléré | A6 |
| borne trop haute | A1 ; A4 |
| borne trop basse | A1 |
| pas de second palier | D3 ; A2 ; F2 |
| borne sous le plancher suivie | F2 |
| plancher jamais atteint : NaN | A2 |
| largeur non entière | A1 |
| sans pixel retiré | A1 |
| sans plafond | A1 |
| plancher 0,5 | A2 ; F2 |
| échelle 1,9 d'emblée | A3 ; A1 ; A4 ; F2 ; É1 ; D7 |
| dimensions permutées | A1 |
| refus muet | A2 ; A6 |
| refus fugace | A2 |
| nom du premier essai | A4 ; É1 |
| photo du premier essai | A4 |
| page non contrôlée | A5 |
| rotation ignorée | É1 ; O1 |
| rotation : mise en page du premier essai | É1 |
| rotation : sans limite | É1 |
| rotation : refus muet | É1 |
| dessins non retracés | É1 |
| largeur non comparée | É1 ; O1 |
| hauteur non comparée | É1 |
| nombre de blocs non comparé | É1 |
| haut non comparé | É1 |
| bas non comparé | É1 |
| tolérance nulle | É1 |
| tolérance de 5 px | É1 |
| grille non rejugée | O1 |
| capture non relue après la découpe | M1 |
| capture vidée avant la découpe | A3 ; A1 ; D3 ; A4 ; F2 ; É1 ; M1 |
| échec : capture retenue | F1 |
| échec : page retenue | F1 |
| essai perdu retenu | D7 |
| essai déplacé retenu | É1 |

## Dans de vrais moteurs (dimensions d'un iPad Pro 11 pouces)

Formulaire rempli, dessins compris. La borne est **simulée** à 16 777 216 pixels quand elle est citée.

| Essai | Captures | Résultat |
|---|---|---|
| WebKit, paysage, borne, avant | 2 232 × 7 872 | trois pages vides, « déposé sur le PC » |
| WebKit, paysage, borne, après | la même, puis 2 180 × 7 688 (échelle 1,95) | trois pages complètes |
| WebKit, borne à 1 000 000, après | cinq essais, de 2 à 1 | refus, aucun PDF |
| WebKit et Chromium, portrait tourné en paysage, avant | une | fin du bilan absente, « déposé sur le PC » |
| WebKit et Chromium, portrait tourné en paysage, après | deux | images identiques à l'octet à un export en paysage |
| WebKit, borne, paysage tourné en portrait, après | deux | quatre pages complètes, dessins en place |

Chromium, sans borne ni rotation : les trois images du PDF ont la même empreinte avant et après la tâche, pour
le formulaire courant et pour la fiche de secours.
