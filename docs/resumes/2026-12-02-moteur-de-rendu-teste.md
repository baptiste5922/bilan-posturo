# Session du 2 décembre 2026 — Le moteur de rendu a son filet

**Durée approximative :** la journée du 2 décembre 2026, dans la suite de la
clôture `86f719d` ; fusion et CI de `main` le 3 décembre. Session menée par
agents (planificateur, implémenteur, auditeur, réviseur).
**Tâches concernées :** C7-T2 ; un ménage de branche distante
**Branche :** `c7-t2-moteur`, fusionnée dans `main` en avance rapide, poussée.
**Commits :** sept, de `0dae23d` à `9e72317` ; plus le commit de cette clôture.

## Ce qui a été fait

**Ménage.** La branche distante `c6-t1-politique-contenu`, qui portait le commit
d'audit refusé par la garde de confidentialité (`abcc204`), est supprimée. Avant
de la supprimer, vérification faite qu'elle ne contenait que ce commit, dont la
version reformulée est dans `main`. Une suppression simple passe là où la
poussée forcée avait été refusée par le mode automatique.

**C7-T2 — tester le moteur de rendu.** Le planificateur a d'abord mesuré ce qui
existait : environ deux tiers de la tâche étaient déjà couverts, indirectement,
par l'instantané du schéma du pilote, la comparaison avec la V1 et les tests de
la grille. Ce qui manquait : le type `date`, que le pilote n'emploie pas et que
rien ne rendait ni ne validait ; neuf règles sur vingt sans refus nommé ; quatre
refus « sécurité du moteur » sans cas ; `separer()`, invisible à toutes les
suites parce que le faux DOM n'expose pas les nœuds texte ; et aucune garde de
couverture. Il a aussi vérifié qu'un schéma invalide ne laisse jamais de rendu
partiel (60 000 schémas mutés au hasard, une panne simulée à chacun des appels
de construction) : la propriété était vraie, le process n'a pas eu à monter.

`tests/test_moteur.js` (159 cas) fige désormais, en cinq groupes :
- quatre gardes **dérivées** du code et de la spécification — types, règles,
  refus de sécurité, dispositions — qui font échouer la suite si l'un d'eux
  apparaît sans son cas ;
- l'arbre DOM des huit types, **écrit en littéral** depuis l'en-tête de
  `rendu.js` et la spécification, jamais copié d'une sortie du moteur ;
- au moins un refus par règle et par refus de sécurité, chacun vérifiant que le
  conteneur n'a pas bougé, plus la croix des règles 11, 12, 13 et 19 sur les
  huit types ;
- trente couples type × disposition jugés par la signature du contrôle rendu,
  pas par une recopie de la table ;
- une panne à chaque appel de construction, le nombre d'appels compté et non
  écrit en dur.

**Un trou de CI trouvé en passant.** `tests/test_logo.js` était dans `npm test`
mais absent de `tests.yml` depuis sa création le 6 novembre : il ne tournait
jamais en CI. `tests/test_suites_node.py` exige maintenant chaque
`tests/test_*.js` aux deux endroits ; il a d'abord rougi sur `test_logo.js`.
Première exécution en CI : vert sur les trois systèmes, Windows compris.

Aucun fichier de `formulaire/` n'a bougé. Quatre écarts entre le moteur et la
spécification sont **consignés dans la feuille de route, non corrigés** : la
règle 8 ne nomme qu'un des deux emplacements ; `defaut` est accepté mais jamais
rendu ; une `cle` de bloc ou un `titre_cle` égal à la `cle` d'un champ produit
deux éléments de même `id` ; un commentaire parle de « 14 règles ». Plus la
limite M26 : une table de compatibilité qui se restreint ne fait rougir aucune
suite (elle échoue sûre : schéma refusé, jamais mal rendu).

Effet au cabinet : **aucun**, ni maintenant ni à C1-T4b : `tests/` n'entre pas
dans le paquet.

## Décisions prises

| Décision | Raison | Conséquence |
|---|---|---|
| Ne pas toucher au moteur, même pour un commentaire | Process Allégé ; corriger les écarts serait une autre tâche | Quatre constats versés à la feuille de route |
| Ne rien affirmer là où le moteur diverge de la spécification | Figer un écart l'entérinerait | La règle 8 n'attend que le second emplacement ; `defaut` n'est pas testé au rendu |
| `childNodes` ajouté localement dans le test, pas dans `dom-minimal.js` | L'enrichir changerait la sérialisation et invaliderait l'instantané du pilote | `separer()` gardée sans toucher aux autres suites |
| Brancher `test_logo.js` et ajouter la garde de branchement dans la tâche | Extension minime, découverte par le planificateur | `test_suites_node.py`, 4 tests, en CI sur les trois systèmes |
| Accepter la limite M26 | La voir exigerait de recopier la table, ce que le contrat interdit | Consignée ; échoue sûre |
| Corriger le seul mineur d'une ligne de la revue | Règle de tri : un mineur se corrige s'il tient en une ligne | `schema-formulaire.md` au présent ; les deux autres laissés |

## État des tests

Avant : 1 180 tests Python et 17 suites Node, dont une qui ne tournait pas en
CI. Après : **1 184 tests Python** (23 sautés sur le Mac) et **18 suites
Node**, toutes en CI ; `npm test` vert. CI de la branche (run 46926540159) et de
`main` (run 47210111379) vertes sur les sept travaux. Mutations : 25 jouées par
l'implémenteur (M1 à M26), treize rejouées par l'auditeur dont cinq sur des
barrières de sécurité, cinq nouvelles par le réviseur ; toutes dans un clone
jetable sans `origin`.

## Constats de sécurité

- **C7-T2** : audit CONFORME, aucun constat. Deux observations :
  - dans le contrôle du chemin d'image (`rendu.js:723-731`), les couches `..` et
    « schéma d'URL » ne sont pas éprouvées une à une : l'expression finale
    ancrée suffit seule aujourd'hui, mais elles deviendraient porteuses si
    l'expression s'élargissait (sous-dossiers d'`images/`) ;
  - la garde A3 ne vérifie pas que chaque fragment de message est unique dans le
    source (il l'est aujourd'hui, compté).
- **Revue** : À LIVRER, trois mineurs, six éloges.

## Ce qui reste en suspens

- **La collision d'`id` bloc/champ** : à fermer avant le premier client hors
  pilote, dont le schéma ne sera pas celui qu'on connaît par cœur. Avec elle,
  trancher `defaut` (le rendre ou le refuser) et le message de la règle 8 :
  une petite tâche sur le moteur, à ouvrir.
- **Si le contrôle du chemin d'image s'élargit un jour**, éprouver alors chaque
  couche une à une.
- **Inchangé** : C6-T10 candidate ; fiches VM (C5-T2 A et B, C3-T3a), clé de
  publication, hébergeur, D9, mesures A13 (C1-T5), M-A et M-B (C9-T2), D-O1 et
  D-O2 ; visite C1-T4b en janvier.

## Prochaine étape recommandée

**C3-T2**, le renouvellement du certificat, avec son vrai sujet : le changement
d'adresse IP du PC du cabinet, qui casserait le service un matin sans geste de
personne. C'est le plus gros risque restant qui se travaille sans appareil ;
process Complet — `/lancer-tache C3-T2`. Si une tâche courte est préférée :
C7-T6 (l'appel PowerShell qui expire sur un exécuteur lent).

## À savoir pour la prochaine session

- **Une suite Node s'ajoute à deux endroits** : `package.json` et `tests.yml`.
  L'oubli de l'un ne se voyait pas pendant quatre semaines ; il se voit
  maintenant, par `test_suites_node.py`.
- **Mesurer l'existant avant de cadrer un filet de tests** : deux tiers de C7-T2
  étaient déjà faits, et le tiers restant n'était pas celui qu'on aurait deviné
  (`date`, `separer()`).
- **Le faux DOM des tests n'a pas de `childNodes`** : tout ce qui se joue entre
  éléments (espaces, nœuds texte) y est invisible. L'accesseur local de
  `test_moteur.js` est le patron à reprendre.
- **Un test qui juge une signature plutôt qu'une table** ne voit pas une table
  qui se restreint : c'est le prix d'une garde qui ne recopie rien. Le dire, et
  vérifier que la dérive échoue sûre.
- **Une suppression de branche distante n'est pas une poussée forcée** : le
  mode automatique la laisse passer, après vérification de son contenu.
