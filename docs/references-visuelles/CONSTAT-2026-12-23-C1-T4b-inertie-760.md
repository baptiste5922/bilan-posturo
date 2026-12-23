# Constat C1-T4b — la preuve d'inertie à 760 px, rejouée pour `candidat-cabinet-01-b`

**Date :** 23 décembre 2026. **Fiche :** `docs/production/mise-a-niveau-cabinet-01.md`, §0.4 (point P13).
**SHA joué :** `19ee2fe94a24192a367e90617e2fd7e0899575cd`. **Référence :** `script.js` de `715c0b1`.
**Pourquoi la rejouer :** `script.js` a changé depuis le constat du 20 décembre (nom du PDF lu avant la capture).

**Verdict : INERTE.** Même méthode et même règle que `CONSTAT-2026-12-20-C1-T4b-inertie-760.md` : bac tiré
par `git archive`, vrai `serveur.py`, identité fictive, 760 px, six tours de quatre exports entrelacés, le
`script.js` servi relu avant chacun. 24 exports aboutis, 24 PDF déposés, six pages chacun.

| Page | `index-v1.html` avant | `index-v1.html` après | `index.html` avant | `index.html` après |
|---|---|---|---|---|
| 1 | `6868d18f19` × 6 | `6868d18f19` × 6 | `6868d18f19` × 6 | `6868d18f19` × 6 |
| 2 | `40daca65ba` × 6 | `40daca65ba` × 6 | `40daca65ba` × 6 | `40daca65ba` × 6 |
| 3 | `f2a32cacf9` × 6 | `f2a32cacf9` × 6 | `f2a32cacf9` × 6 | `f2a32cacf9` × 6 |
| 4 | `918f570d5e` × 6 | `918f570d5e` × 6 | `918f570d5e` × 6 | `918f570d5e` × 6 |
| 5 | `212bf42f9c` × 5, `24d50fce1b` × 1 | `212bf42f9c` × 4, `24d50fce1b` × 2 | `212bf42f9c` × 2, `24d50fce1b` × 4 | `212bf42f9c` × 4, `24d50fce1b` × 2 |
| 6 | `fe27f3b5f4` × 6 | `fe27f3b5f4` × 6 | `fe27f3b5f4` × 6 | `fe27f3b5f4` × 6 |

Les pages 2 à 6 portent les empreintes du 20 décembre, les deux variantes de la page 5 comprises. La page 1
diffère de celle du 20 parce que l'identité fictive de l'essai n'est pas la même ; elle est identique avant et
après, ce que la règle demande.

**Non couvert :** la tablette réelle, et un logo propre au cabinet.
