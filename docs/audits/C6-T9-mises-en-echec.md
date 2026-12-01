# C6-T9 — journal des mises en échec

**Date :** 1er décembre 2026
**Branche :** `c6-t9-brouillon-propose`, depuis `28537c0` (contrat commité en `51c365d`).
**Règle :** un garde-fou non mis en échec ne garde rien (`CLAUDE.md`). Chaque
résultat est lu sur le code de sortie de `node tests/test_brouillon.js` (`0` vert,
`1` rouge), jamais derrière un tube, et sur sa dernière ligne (`N cas, M en
échec`), les cas rouges étant nommés un par un par la suite elle-même.

## Méthode

- **Clone jetable hors du dépôt, sans `origin`** (`git clone --no-hardlinks`, puis
  `git remote remove origin` : `git remote | wc -l` rend `0`). Il contient le
  commit de la production `d43350a` (`git cat-file -e` : présent), dont T2 a
  besoin, et ne contient ni `config.json`, ni clé, ni journal, ni bilan. Le dépôt
  réel n'a reçu **aucune** mutation.
- `formulaire/script.js` final est **sauvegardé hors du clone** (`script.final.js`) ;
  le script de mutation le réécrit depuis la sauvegarde dans un `finally`. Il
  **refuse une mutation sans effet** : chaque motif remplacé doit se trouver
  **exactement une fois** (sinon la mutation n'est pas jouée et le dit). Il est
  resté hors du dépôt (scratchpad de la session).
- Un **témoin** encadre la série : avant et après, `40 cas, 0 en échec` (code 0) ;
  après la série, `cmp` entre le `script.js` du clone et celui du dépôt :
  identiques.

## Avant le code (A2)

`tests/test_brouillon.js` (40 cas) joué contre `formulaire/script.js` de `28537c0`
(SHA-256 `81c5f42f…`, vérifié identique à `git show 28537c0:formulaire/script.js`),
dans le clone sans `origin` : code **1**, `40 cas, 8 en échec`.

Cas rouges, exactement ceux que le contrat (§9) annonce, plus T12m (voir plus bas) :
**T12a**, **T12b**, **T12c**, **T12d**, **T12e**, **T12h2** (« Nouveau bilan »
annulé, la moitié « faux » du T12h du contrat), **T12j**, **T12m**.

Cas verts sur la base, comme annoncé : **T12-0** (le témoin : l'horloge simulée
déclenche bien le filet, `PERIODE_FILET === 15000`), **T12f** (une saisie réelle
reste écrite, et revenue au vide elle efface), **T12g** (« Ignorer »), **T12h**
(« Nouveau bilan » confirmé), **T12i** (« Restaurer » puis vidage), **T12l**
(sans barre) et **T12k** (la console), plus les 25 cas d'avant.

**T12l n'a de sens que pour D5.** Il est vert sur la base comme sur le code final,
et ne mord que sous M3 : c'est son seul rôle (un brouillon sans barre ne doit pas
devenir éternel).

## Mutations

Chacune appliquée seule au `script.js` final.

| N° | Garde visée | Mutation | Code | Cas qui rougissent |
|---|---|---|---|---|
| M1 | La garde de `sauvegarder` | ligne `if (brouillonPropose) return;` retirée de la branche du bilan vide | 1 | T12a, T12b, T12c, T12d, T12e, T12h2, T12j, T12m |
| M2 | Le drapeau est posé | `brouillonPropose = true;` retiré de `proposerBrouillon` | 1 | T12a, T12b, T12c, T12d, T12e, T12h2, T12j, T12m |
| M3 | D5 : pas de drapeau sans barre | `brouillonPropose = true;` posé en tête du `try` de `proposerBrouillon`, avant la garde `!barre \|\| !texte` | 1 | T12l (seul rouge) |
| M4 | **Sévérité** : la saisie réelle est écrite | `if (brouillonPropose) return;` en tête de `sauvegarder` | 1 | T12f (seul rouge) |
| M5 | **Sévérité** : « Ignorer » efface | `localStorage.removeItem` retiré du rappel d'« Ignorer » | 1 | T10b, T12g |
| M6 | **Sévérité** : « Nouveau bilan » efface | `removeItem` d'`effacerBilan` conditionné à `!brouillonPropose` | 1 | T12h (seul rouge) |
| M7 | D3 : une écriture lève la protection | `brouillonPropose = false;` retiré après le `setItem` | 1 | T12f (seul rouge) |
| M8 | « Restaurer » réussi lève la protection | `brouillonPropose = false;` retiré du rappel de « Restaurer » | 1 | T12i (seul rouge) |
| M9 | « Restaurer » sans correspondance ne la lève pas | condition `!interrompue && appliques > 0` réduite à `!interrompue` | 1 | T12j (seul rouge) |
| M10 | D4 : un `setItem` qui lève laisse la protection | `brouillonPropose = false;` placé **avant** le `setItem` | 1 | T12m (seul rouge) |

M1 à M9 sont les neuf mutations du contrat (§9 bis) ; **M10 est ajoutée par
l'implémentateur** avec le cas T12m, pour D4.

**M1 et M2 rougissent aussi T12h2 et T12m** : le contrat disait « au moins » ces
cas, T12a à T12e et T12j. Rien de contraire.

**Une correction faite en cours de route, à dire.** Dans sa première version, T12g
n'examinait le stockage qu'après 15 s d'horloge. Sous M5 (« Ignorer » n'efface
plus), le clic lève tout de même la protection, donc le filet efface à son tour :
T12g restait vert et seul T10b rougissait, alors que le contrat annonce « T10b,
T12g ». T12g contrôle désormais que le stockage est `null` **tout de suite** après
le clic, avant de faire avancer l'horloge ; M5 rougit alors T10b **et** T12g.

**T12m et M10, ajoutés.** D4 (« le drapeau est levé après un `setItem` réussi »)
est une décision de conception du contrat sans cas ni mutation dans la liste du §9.
T12m l'éprouve : `setItem` lève, une saisie réelle est tentée puis effacée, le
brouillon proposé doit rester intact. Il est rouge sur `28537c0` (le filet puis
la saisie vide l'effaçaient) et sous M10.

**Une précision sur la barre cachée.** T12g, T12h et leurs rechargements lisent la
barre par `barreVisible()` : quand il n'y a rien à proposer, `proposerBrouillon`
sort avant `getElementById("barre-brouillon")`, l'élément n'existe donc même pas
dans le double. « Barre cachée » vaut « absente ou `hidden` ».

## Après restauration

- Témoin final : `40 cas, 0 en échec`, code 0 ; `cmp` clone / dépôt : identiques.
- Dépôt réel : aucune mutation n'y a été jouée.
