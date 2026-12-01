# Session du 1er décembre 2026 (2) — Un brouillon relu ne casse plus rien, et chaque réponse porte sa politique

**Durée approximative :** la journée du 1er décembre 2026, dans la suite
immédiate de la clôture de C6-T2 ; une session menée par agents (planificateur,
implémenteur, auditeur, réviseur), à la demande « enchaîne avec le reste ».
**Tâches concernées :** C6-T3, C6-T1 ; un correctif de test hors tâche ; C6-T9
ouverte
**Branches :** `c6-t3-brouillon-relu`, `c6-t1-csp` (fusionnées dans `main` en
avance rapide, poussées). Voir « À savoir » pour `c6-t1-politique-contenu`.
**Commits :** 15 depuis la clôture `e1f1576`, de `14db92c` à `c2851e8` ; plus
le commit de cette clôture.

## Ce qui a été fait

**Un correctif que la date a rendu nécessaire.** Le 1er décembre, trois tests
de `test_maj_bout_en_bout` sont devenus rouges sur `main` comme sur toute
branche : le gabarit `tests/outils/paquet_essai.py` datait ses lignes de journal
du 1er novembre en dur, et le serveur archive un journal dont la première ligne
a plus d'un mois. Elles sont désormais datées d'une heure avant le lancement
(`14db92c`, poussé sur `main` avant la suite). C'est l'implémenteur de C6-T3
qui l'a vu, en constatant les mêmes échecs avant et après son travail.

**C6-T3 — un brouillon relu ne casse plus le formulaire.** Le planificateur a
mesuré le vrai défaut : un brouillon `null` dans `localStorage` faisait lever
`initSauvegarde()`, donc `demarrerApplication()` ; plus de sauvegarde, ni
« Nouveau bilan », ni file de dépôts, et **la fiche de secours tombait de la même
façon**, puisqu'elle charge le même `script.js`. Le brouillon ne contient aucune
image (des coordonnées) : la surface était la robustesse, pas l'exécution. Tout
ce qui sort de la clé du brouillon passe maintenant par `relireBrouillon()`,
fonction pure : rejet entier sur trois motifs seulement (`json`, `racine`,
`version`), le reste élément par élément, sans borner les coordonnées ni exiger
deux points par trait — deux formes légitimes qu'une validation naïve aurait
jetées. Un brouillon fabriqué par le `collecterBilan` de `d43350a` est relu sans
un écart. Messages fixés pour chaque cas ; les deux guides de la praticienne
disent qu'un message rouge sur le brouillon ne concerne que la saisie
précédente. Preuve au pixel des deux pages par le chemin « Restaurer ».

**C6-T1 — politique de sécurité de contenu.** Chaque réponse porte une CSP, émise
par `end_headers` seul, fermée par défaut. Le formulaire reçoit
`default-src 'self'` sans `unsafe-inline`, avec deux exceptions prouvées par
mutation dans Chrome : le hachage du seul `<style>` que html2canvas insère
(recalculé depuis la bibliothèque par un test) et `data:` en `img-src` (un SVG
de détection et sept GIF de mesure des polices). **La fiche de secours, dont
l'`onclick` gelé demeure, reçoit une politique de navigation seule**, pour
qu'une politique fautive du formulaire ne la désactive jamais : elle reste un
retour arrière valable contre la tâche elle-même. `/etat` garde son style
inline sous `default-src 'none'`. Chrome 158 : zéro violation sur les deux
pages, deux PDF déposés ; preuve au pixel des deux pages. Le README décrit les
quatre politiques.

Effet au cabinet : **aucun**. Il tourne sur `d43350a` ; tout arrive avec C1-T4b.

## Décisions prises

| Décision | Raison | Conséquence |
|---|---|---|
| Enchaîner contrat et implémentation sans relecture de Baptiste entre les deux | Demande explicite (« enchaîne », « continue sans me demander ») | Contrats relus à froid par l'orchestrateur, avec vérification dans le code des points porteurs (type de `couleur` et d'`epaisseur` pour C6-T3) |
| Gabarit de journal daté relativement à maintenant, sur `main`, hors tâche | Panne de toute la CI à partir du 1er décembre, indépendante de C6-T3 | Commit séparé `14db92c`, C6-T3 rebasée dessus |
| C6-T3 : rejet entier limité à `json`, `racine`, `version` | Chaque rejet entier est une consultation perdue | Contrainte pour toute future migration de format (voir suspens) |
| C6-T3 : constat faible de l'audit corrigé par un test (T10c, M16) | Aucun test ne gardait le brouillon proposé dans le stockage | La garde existera le jour où C6-T9 corrigera la sauvegarde automatique |
| C6-T1 : politique de navigation seule pour `index-v1.html` (D1) | Le `'unsafe-hashes'` ou la modification de la fiche lieraient les deux pages à la même panne | Fiche sans `script-src` ; à retirer quand l'`onclick` disparaîtra (P12 le signalera) |
| C6-T1 : surcharge `send_error` qui referme la politique | Un 404 « absent » se décidait après le choix de la politique | Écart au contrat, jugé juste par l'audit et la revue |
| Ne pas recoller une ligne vide dans `serveur.py` après la revue | Le constat Chrome atteste que le fichier mesuré (`d34e3ecb`) est le fichier livré | Mineur de forme laissé |
| Ne pas purger le commit orphelin de C6-T1 | Un push n'envoie que les objets atteignables ; la purge effacerait tous les points de reprise | Aucun |

## État des tests

Avant : 1 153 tests Python et 16 suites Node — dont trois rouges depuis le
1er décembre. Après : **1 180 tests Python** (23 sautés sur le Mac) et
**17 suites Node**, verts ; `npm test` vert après chaque tâche. CI de `main`
verte sur les sept travaux après chaque fusion (runs 46626535343 et
46639899221).

Nouveau : `tests/test_brouillon.js` (25 cas, dont l'oracle sur le
`collecterBilan` de `d43350a`), `tests/test_politique_contenu.py` (27 tests, dont
deux gardes AST et la dérivation du hachage), `outils/reference-visuelle/essai-csp.js`
(sonde de violations par le protocole de débogage, témoin compris). Mutations :
M1 à M16 (C6-T3), M1 à M11 avec M2bis et M7 en deux parties (C6-T1), MC1 à MC3
dans Chrome.

## Constats de sécurité

- **C6-T3** : CONFORME. Un faible corrigé (T10c, M16). Versé : la contrainte de
  migration du format, et C6-T9.
- **C6-T1** : CONFORME SOUS RÉSERVE de la CI, levée par le run 46638087741 (Windows
  3.9 et 3.13 jugent `normcase`). Aucun constat, huit observations ; versé :
  retirer l'exception de la fiche de secours après C1-T4b.

## Ce qui reste en suspens

- **C6-T9** (nouvelle) : la sauvegarde automatique efface un brouillon proposé et
  non encore restauré ; perdu si l'onglet se recharge. Défaut présent en
  production. Prête à cadrer : `/lancer-tache C6-T9`.
- **Branche distante `c6-t1-politique-contenu`** à supprimer par Baptiste
  (`git push origin --delete c6-t1-politique-contenu`) : elle porte le commit
  d'audit refusé par la garde de confidentialité (voir ci-dessous). La poussée
  forcée a été refusée par le mode automatique, à bon droit.
- **À la visite C1-T4b**, en plus de ce qui était prévu : un export depuis
  `index.html` et un depuis le favori de secours, sur la tablette, avec le
  nouveau serveur (C6-T1) ; et vérifier qu'un brouillon réel de la tablette se
  restaure sans message.
- **Migration future du format de brouillon** : livrer d'abord une version qui
  tolère `version: 2` sans l'effacer (bloc C6-T3 de la feuille de route).
- **Inchangé** : fiches VM (C5-T2 A et B, C3-T3a), clé de publication,
  hébergeur, D9, mesures A13 (C1-T5), M-A et M-B (C9-T2), D-O1 et D-O2.

## Prochaine étape recommandée

`/lancer-tache C6-T9` : c'est un chemin réel de perte d'une consultation en
cours, présent en production, petit, et tout le filet est déjà en place
(`tests/test_brouillon.js`, T10c, montage de la preuve au pixel).

## À savoir pour la prochaine session

- **La garde de confidentialité se joue seule, et son code se lit directement.**
  `python3 -m unittest tests.test_confidentialite_prospect … | tail -1 && git commit`
  commite **même quand elle échoue** : le code est celui de `tail`. C'est ainsi
  qu'un audit contenant un terme de statistique ordinaire, refusé par la garde, a été poussé sur
  `c6-t1-politique-contenu`. Rien de la fiche n'est sorti, mais il a fallu
  réécrire le commit et pousser sous un autre nom. Écrire
  `… > fichier; c=$?` et tester `$c`.
- **Un test daté en dur finit par casser** : le 1er du mois suivant, ici. Tout
  gabarit de journal ou d'archive se date par rapport à maintenant.
- **Fixer le nombre de tours de la preuve au pixel avant le premier lot.**
  C6-T3 en a ajouté trois après lecture ; C6-T1 a fixé six d'avance.
- **Une CSP n'agit sur le rendu qu'en refusant** : zéro violation sur le
  parcours implique le même chemin de rendu. Le témoin d'`essai-csp.js` prouve que
  la sonde voit, y compris dans l'iframe de clonage de html2canvas.
- **Les mutations dans un clone jetable sans `origin`** ont tenu toute la
  session : le dépôt n'a jamais été muté.
- **Trois `BilanPosturo_video*.mp4` non suivis** dorment toujours à la racine.
