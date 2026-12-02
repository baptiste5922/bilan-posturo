# Session du 1er décembre 2026 (3) — Un brouillon proposé attend qu'on le tranche

**Durée approximative :** l'après-midi du 1er décembre 2026 (contrat à 13 h 37,
livraison à 14 h 43), dans la suite immédiate de la clôture `28537c0` ; une
session menée par agents (planificateur, implémenteur, auditeur, réviseur).
**Tâches concernées :** C6-T9 ; C6-T10 ouverte
**Branche :** `c6-t9-brouillon-propose`, fusionnée dans `main` en avance rapide,
poussée.
**Commits :** six, de `51c365d` à `399b14c` ; plus le commit de cette clôture.

## Ce qui a été fait

**C6-T9 — la sauvegarde automatique n'efface plus un brouillon proposé.** Le
défaut était en production : au chargement, la barre « Restaurer / Ignorer »
propose le brouillon de la consultation précédente, mais la sauvegarde
automatique, voyant un formulaire vide, effaçait ce brouillon du stockage. Si
l'onglet se rechargeait avant le clic — veille, onglet déchargé par le
navigateur —, la consultation était perdue. Le planificateur a mesuré quatre
chemins qui l'effaçaient : le filet de 15 s, un `change` sur formulaire vierge,
une case cochée puis décochée, et un « Restaurer » sans correspondance.

La correction tient en 22 lignes de `formulaire/script.js` : un drapeau de
module `brouillonPropose`, posé quand la barre s'affiche, empêche un formulaire
**vide** d'effacer la clé. Une saisie réelle reste écrite, et lève la
protection après un `setItem` réussi. « Ignorer », « Nouveau bilan » confirmé
et un « Restaurer » qui applique quelque chose la lèvent aussi : il n'existe pas
de brouillon éternel. Rien ne change à l'écran.

Preuves : `tests/test_brouillon.js` passe de 25 à 40 cas, avec une horloge
simulée qui fait réellement tourner le filet ; huit cas rougissent sur la base
`28537c0`. Dix mutations, dont trois de **sévérité excessive** (un brouillon
qu'« Ignorer » ou « Nouveau bilan » n'effaceraient plus). Dans Chrome, 20 s
après un rechargement sans clic, le brouillon est intact sur les deux pages,
contre `null` avant. Preuve au pixel des deux pages sur six tours fixés
d'avance.

Effet au cabinet : **aucun** pour l'instant ; il tourne sur `d43350a`, tout
arrive avec C1-T4b.

**C6-T10 ouverte**, tâche candidate, qui regroupe des défauts antérieurs que
C6-T9 n'a pas aggravés : une saisie faite avant de trancher écrase l'ancien
brouillon ; « Ignorer » après une saisie efface cette saisie ; un « Restaurer »
qui ne retrouve que des clés vides annonce « Bilan restauré. » puis laisse le
filet effacer ; un second onglet ouvert peut effacer le brouillon de l'autre.
Piste : une seconde clé de stockage.

## Décisions prises

| Décision | Raison | Conséquence |
|---|---|---|
| Ne protéger que contre un formulaire **vide** | Brider la saisie réelle mettrait en jeu le bilan en cours | Une saisie accidentelle écrase toujours le brouillon proposé : versé à C6-T10 |
| Lever le drapeau **après** un `setItem` réussi (D4) | Un stockage plein ne doit pas laisser le brouillon sans protection | Cas T12m et mutation M10 ajoutés par l'implémenteur |
| Critère de sortie de « Restaurer » : `appliques > 0` | Écrit par le contrat ; suivi à la lettre | Le constat faible de l'audit (clés vides comptées) est versé à C6-T10, pas corrigé ici |
| Barre et textes inchangés | Un seul utilisateur en production : rien de visible ne doit bouger sans la visite | La seconde clé attend C6-T10 |
| Reprendre de zéro un premier lot au pixel interrompu après trois exports | Défaut de montage visible indépendamment des résultats (logo absent), aucune comparaison faite | Jugée saine par l'audit et la revue ; nombre de tours inchangé |

## État des tests

Avant : 1 180 tests Python et 17 suites Node, dont `test_brouillon.js` à 25 cas.
Après : **1 180 tests Python** (23 sautés sur le Mac) et **17 suites Node**,
`test_brouillon.js` à **40 cas**, tout vert. CI de la branche verte (run
46657269532), puis CI de `main` verte sur les sept travaux (run 46659319140,
job macOS relancé après un « not acquired by Runner »).

## Constats de sécurité

- **C6-T9** : audit CONFORME au premier passage. Un faible (« Restaurer » lève la
  protection quand seules des clés vides correspondent — pas une régression,
  quasi inexistant chez la praticienne pilote, réel avec des schémas propres et
  la révision annuelle) versé à C6-T10. Observations : deux affectations
  équivalentes non gardées par un test, sans conséquence ; le bilan précédent
  reste désormais sur la tablette jusqu'à la consultation suivante, et non plus
  15 s, assumé par le contrat.
- **Revue** : À LIVRER, deux mineurs (« Ignorer » après saisie, seuil de T12k)
  laissés ou versés à C6-T10.

## Ce qui reste en suspens

- **C6-T10** : à cadrer si la visite C1-T4b ou l'usage montrent le défaut ;
  `/lancer-tache C6-T10`.
- **À la visite C1-T4b**, en plus de ce qui était prévu : la veille réelle de la
  tablette et un onglet déchargé par le navigateur, brouillon proposé.
- **Branche distante `c6-t1-politique-contenu`** toujours à supprimer par
  Baptiste : `git push origin --delete c6-t1-politique-contenu`.
- **Inchangé** : fiches VM (C5-T2 A et B, C3-T3a), clé de publication,
  hébergeur, D9, mesures A13 (C1-T5), M-A et M-B (C9-T2), D-O1 et D-O2.

## Prochaine étape recommandée

Le chantier C6 n'a plus que des tâches candidates. Ce qui se fait sans appareil,
sans VM ni conseil juridique : **C7-T2**, tester le moteur de rendu (dépendance
C1-T3 livrée, process Allégé) — `/lancer-tache C7-T2`. Le moteur est ce qui
partira au cabinet avec C1-T4b : son filet compte avant la visite.

## À savoir pour la prochaine session

- **Un test qui n'examine le stockage qu'en fin de course ne mord pas** : T12g
  ne rougissait pas sous M5 tant qu'il ne regardait qu'après 15 s. Une mutation
  qui ne fait rougir aucun cas est un signal sur le test avant d'en être un sur
  le code.
- **Les cas de sévérité valent autant que les cas de correction** : sans eux,
  « ne plus effacer » dérive en « ne jamais effacer ». Écrire les deux dans le
  contrat.
- **Un mutant équivalent n'est pas un trou** : retirer `brouillonPropose = false`
  d'« Ignorer » ne change rien d'observable ; le dire plutôt que d'inventer un
  test qui ne protège rien.
- **Conserver le relevé d'un lot au pixel interrompu** dans le scratchpad et en
  citer l'empreinte : la reprise était saine, mais rien ne permettait à un tiers
  de le vérifier.
- **Le job macOS de la CI peut manquer de machine** (« not acquired by
  Runner ») : relancer ce seul job, déjà noté dans `CLAUDE.md`.
