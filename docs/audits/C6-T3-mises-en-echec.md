# C6-T3 — journal des mises en échec

**Date :** 1er décembre 2026
**Branche :** `c6-t3-brouillon-relu`, depuis `e1f1576` (contrat commité en `9e5b4aa`, après rebasage sur
`14db92c`, la correction de `main` qui date les journaux du paquet d'essai).
**Règle :** un garde-fou non mis en échec ne garde rien (`CLAUDE.md`). Chaque
résultat est lu sur le code de sortie de `node tests/test_brouillon.js` (`0` vert,
`1` rouge) et sur sa dernière ligne (`N cas, M en échec`), les cas rouges étant
nommés un par un par la suite elle-même.

## Méthode

- **Clone jetable hors du dépôt, sans `origin`** (`git clone --no-hardlinks`, puis
  `git remote remove origin` : `git remote | wc -l` rend `0`). Il contient le
  commit de la production `d43350a` (`git cat-file -e` : présent), dont T2 a
  besoin, et ne contient ni `config.json`, ni clé, ni journal, ni bilan. Le dépôt
  réel n'a reçu **aucune** mutation.
- `formulaire/script.js` final est **sauvegardé hors du clone**
  (`script.final.js`) ; chaque mutation le réécrit depuis la sauvegarde dans un
  `finally`. Le script de la série **refuse une mutation sans effet** : chaque
  motif remplacé doit se trouver **exactement une fois** (sinon code 3, rien
  n'est joué). Le script est resté hors du dépôt (scratchpad de la session).
- Un **témoin** encadre la série : avant, `24 cas, 0 en échec` (code 0) ; après,
  `24 cas, 0 en échec` (code 0), et `cmp` entre le `script.js` du clone et celui
  du dépôt : identiques.

## Avant le code (A2)

`tests/test_brouillon.js` joué contre `formulaire/script.js` de `e1f1576`
(SHA-256 `e6a79710…2806074`, vérifié identique à `git show e1f1576:…`), dans un
clone sans `origin` : code **1**, `24 cas, 20 en échec`.

Cas rouges : T1, T2, T3, T4, T5, T5b, T5c, T5d, T6, T6b, T7, T7b, T8, T9,
« D7 brouillon valide mais vide », « D7 restaurer qui lève malgré tout »,
« D7 proposerBrouillon ne laisse échapper aucune exception imprévue »,
« restaurerBilan : une clé héritée de Object.prototype »,
« restaurerBilan : compte les champs et les zones appliqués »,
« la console ne reçoit jamais une valeur du brouillon ».

Cas verts sur la base, comme le contrat l'exigeait pour la non-régression :
**T10** (nominal), **T10b** (« Ignorer »), **T11** (`getItem` qui lève), et
« D7 un brouillon vide ou absent ne fait rien ».

Sonde de départ reconfirmée par T6 : sur la base, `initSauvegarde()` avec un
brouillon `"null"` lève `Cannot read properties of null (reading 'date')`.

## Mutations

| N° | Garde visée | Mutation | Code | Cas qui rougissent |
|---|---|---|---|---|
| M1 | Racine : objet ordinaire | ligne `if (!estObjetOrdinaire(racine)) return … "racine"` supprimée | 1 | T4 (`42`, `[]` sortent en « version » ; `null` en « json »), T6 (le motif en console devient « json ») |
| M2 | `version === 1` strict | ligne `if (racine.version !== 1) return … "version"` supprimée | 1 | T4, T6b |
| M3 | Valeurs : chaînes seulement | `valeurs` accepte tout type (`section === "valeurs" \|\| …`) | 1 | T5, T5b, T7, T7b, D7 vide |
| M4 | Coches : booléens seulement | `coches` accepte tout type | 1 | T5, T7 |
| M5 | Points finis | `estNombreFini` réduit à `typeof valeur === "number"` | 1 | T5 (`x = 1e400`) |
| M6 | **Sévérité** : coordonnée dans [0, 1] | `point.x < 0 \|\| point.x > 1` ajouté au rejet d'un point | 1 | T2, T3 (trait sortant du calque `x = -0.04`) |
| M7 | **Sévérité** : trait d'un seul point | `trait.points.length === 0` devient `< 2` | 1 | T2, T3, T5 |
| M8 | **Sévérité** : couleur en minuscules | motif `/^#[0-9A-F]{6}$/` | 1 | T2, T3 (`#1f5c8b`) |
| M9 | Plus aucune propriété du JSON brut | `proposerBrouillon` relit `JSON.parse(brut).date` après `relireBrouillon` | 1 | T6, T6b |
| M10 | Écarts comptés | `ecartes += 1` retiré pour un trait écarté | 1 | T5, T7 |
| M11 | Message « ne correspond pas » | branche `appliques === 0` rendue inatteignable (`false`) | 1 | T8 |
| M12 | `hasOwnProperty` et tables sans prototype | `in` rétabli **et** tables construites par `{}` | 1 | T5b (`__proto__` perdu), « restaurerBilan : une clé héritée » |
| M13 | Console sans donnée (A15) | `console.error("Brouillon écarté :", brut)` | 1 | T6, D7 vide, « la console ne reçoit jamais une valeur du brouillon » |
| M14 | Brouillon vide effacé | `!bilanNonVide(relu.bilan)` retiré de la condition | 1 | D7 vide |
| M15 | Seconde barrière de la restauration | le `catch` de « Restaurer » remplacé par un `finally` | 1 | D7 « restaurer qui lève » |
| M16 | Un brouillon proposé reste dans le stockage (constat d'audit) | `localStorage.removeItem(CLE_BROUILLON)` ajouté juste après `relireBrouillon` dans `proposerBrouillon` | 1 | T10c (seul cas rouge) |

M1 à M12 sont les douze mutations du contrat (§9) ; M13 à M15 sont ajoutées par
l'implémenteur (garde de la console, brouillon vide, seconde barrière).

**M16 et T10c, ajoutés après l'audit.** L'auditeur avait inséré ce `removeItem`
et la suite était restée verte (24 cas sur 24) : aucun cas ne vérifiait qu'un
brouillon valide survit pendant qu'il est proposé. T10c l'affirme (après
`initSauvegarde()` sur la référence, sans clic ni minuterie avancée, `getItem`
rend la chaîne d'origine, zéro `removeItem`, zéro écriture). M16 a été jouée dans
le clone jetable sans `origin` (`git remote | wc -l` : `0`), avec la même méthode
que M1 à M15 : témoin avant `25 cas, 0 en échec` (code 0) ; M16 `25 cas, 1 en
échec`, code lu **1**, seul T10c rouge ; témoin après `25 cas, 0 en échec`
(code 0), `cmp` clone / dépôt identiques. M1 à M15 ont été jouées avec les 24 cas
d'origine ; T10c n'ajoute qu'un cas et ne modifie aucun autre.

**Une correction faite en cours de route, à dire.** Dans sa première version, T6
ne contrôlait que le message affiché, le stockage vidé et les écouteurs : or le
message est le même pour tout rejet, quel que soit le motif. Sans le contrôle de
racine, `null.version` lève, le `catch` de `relireBrouillon` rend « json », le
message reste identique, et T6 serait restée verte alors que le contrat annonce
« M1 : T4, T6 » (raisonné sur le code, non rejoué sur l'ancienne version du test).
T6 contrôle désormais que la console reçoit exactement `Brouillon écarté : racine` ;
M1 rougit alors T4 **et** T6.

**M12.** Elle rougit bien : `T5b` (clé `__proto__` : sur `{}`, l'affectation d'une
chaîne à `__proto__` est ignorée, la valeur est perdue) et le cas
« restaurerBilan : une clé héritée de Object.prototype » (`"constructor" in {}`
vaut vrai : une fonction serait posée dans un champ). Ce n'est donc pas une garde
sans test.

## Après restauration

- Témoin final : `24 cas, 0 en échec`, code 0 ; `cmp` clone / dépôt : identiques.
- Dépôt réel : aucune mutation n'y a été jouée. Le relevé de `git status --short`
  figure dans le compte rendu de la tâche.
