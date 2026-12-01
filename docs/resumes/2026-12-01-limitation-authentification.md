# Session du 1er décembre 2026 — Un mot de passe faux coûte du temps, jamais un bilan

**Durée approximative :** du 26 novembre au 1er décembre 2026 ; une session,
menée par agents (implémenteur, auditeur, réviseur), sans interruption.
**Tâches concernées :** C6-T2 ; et la mise au dépôt de l'index des sections
**Branche :** `c6-t2-limitation-auth`, fusionnée dans `main` en avance rapide,
poussée (branche et `main`)
**Commits :** `612c65e` (index), puis neuf commits C6-T2 de `918f2f7` à
`cd88478` ; plus le commit de cette clôture.

## Ce qui a été fait

**Avant de commencer : un arbre de travail à remettre d'aplomb.** L'arbre
portait l'index de sections des docstrings de `serveur/serveur.py` et
`serveur/maj.py` et la carte `docs/architecture-serveur.md`, laissés par une
session antérieure — et, mêlé à eux, un changement que personne n'avait
demandé : `ITERATIONS = 300000` au lieu de `240_000`, sans soulignés, le
commentaire désaligné, dans aucun contrat. Baptiste l'a confirmé non voulu ; la
ligne est restaurée. L'index et la carte sont entrés dans `main` par un commit
séparé (`612c65e`), pour que la branche de C6-T2 ne les emporte pas.

**C6-T2 — limitation des tentatives d'authentification.** Au-delà de dix
identifiants **présentés et refusés**, chaque refus suivant attend 0,5 s, puis
1, 2, plafonné à 3 s. Un identifiant valide est vérifié d'abord et n'attend
jamais, même pendant qu'un autre client accumule les échecs ; il remet le
compteur à zéro. Une requête sans en-tête `Authorization` (le premier accès de
tout navigateur) n'est pas comptée. Le compteur s'oublie après cinq minutes
sans nouvel échec ; il vit en mémoire seulement, global au processus, sous son
propre verrou `_verrou_auth`, et un redémarrage l'efface. `/sante` reste hors
du mécanisme. `AUTH_REFUSEE`, événement existant, porte désormais
`route= identifiants=absents|refuses echecs= attente=` : aucun nouvel
événement, aucune adresse. Le seul site de sommeil est `attendre()`, et deux
gardes structurelles l'exigent (G1 : le sommeil est circonscrit ; G2 : rien ne
dort sous un verrou). Le README décrit le mécanisme et ce qu'il ne fait pas.

Effet au cabinet : **aucun**. Il tourne sur `d43350a` ; C6-T2 n'y arrivera
qu'avec C1-T4b.

## Décisions prises

| Décision | Raison | Conséquence |
|---|---|---|
| `ITERATIONS` restauré à `240_000` | Changement non voulu, découvert dans l'arbre, confirmé par Baptiste | Les hachages existants n'étaient pas touchés (le nombre d'itérations est stocké dans l'empreinte) ; rien à migrer |
| Index et carte commités sur `main` **avant** la branche | Ne pas mêler deux chantiers dans les commits de C6-T2 | `docs/architecture-serveur.md` est au dépôt ; C6-T2 y a ajouté ses deux globales |
| Exposant d'`attente_apres_echec` plafonné à 32 | La formule du contrat levait `OverflowError` à 10**6 : `min` n'empêche pas l'évaluation du grand entier | Aucune valeur observable ne change ; `min(MAX, …)` reste la borne, la mutation M6 la mord |
| Constat faible n° 1 : corriger **le texte**, pas la fenêtre | La fenêtre glissante est D4 du contrat, décision tranchée | Commentaire et contrat rectifiés ; test qui fige le vrai comportement à la cadence de `RELANCE_FILE` |
| Constats faibles n° 2 et n° 3 **sans correction de code** | Conséquences directes de D1, D2 et D5 | Versés dans le bloc C6-T2 de `docs/ROADMAP.md` |
| Pas de nouvel audit après la revue | Corrections de documentation et un commentaire recollé, aucune ligne de code | — |
| Ajouts au §5 de `docs/architecture-serveur.md` laissés | Remarque mineure hors contrat | Le §2 et le décompte de lignes sont rectifiés, le §5 ne cite pas encore G1/G2 |

## État des tests

Avant : 1 130 tests Python (23 sautés sur le Mac) et 16 suites Node. Après :
**1 153 tests Python** (23 sautés) et 16 suites Node, verts, aussi sous
`python3 -O` ; `npm test` vert sur l'arbre fusionné. CI verte deux fois sur les
sept travaux : run `45860882477` sur la branche, run `46402291809` sur `main`.

Nouveau : `tests/test_limitation_auth.py`, 23 tests — unitaires sans horloge
(horloge injectée, `attendre` remplacé par un espion), deux gardes AST ancrées
avec leur témoin, quatre essais en bac à sable avec fil lecteur de `stdout`
(dont E4, au-delà du contrat : un dépôt légitime aboutit pendant que quinze
refus dorment). Mises en échec M1 à M10 consignées
(`docs/audits/C6-T2-mises-en-echec.md`), et cinq de plus au réaudit sur le test
ajouté après audit.

## Constats de sécurité

- **C6-T2** : CONFORME SOUS RÉSERVE au premier passage, CONFORME au réaudit.
  0 critique, 0 élevé, 0 moyen, 3 faibles.
- **Corrigé** : n° 1 — un commentaire affirmait qu'une tablette au mot de passe
  périmé ne franchit jamais seule le seuil ; elle le franchit vers dix minutes
  (relance toutes les 60 s, fenêtre glissante de 300 s), sans perte de bilan.
- **Reportés** (bloc C6-T2 de la feuille de route) : n° 2 — la temporisation
  retarde chaque refus mais **ne borne pas la cadence** (connexions parallèles,
  remise à zéro à chaque succès) ; la vraie borne reste PBKDF2. n° 3 — un
  adversaire sans identifiants peut observer quand la tablette s'authentifie.

## Ce qui reste en suspens

- **Inchangé depuis le 25 novembre** : fiches C5-T2 A et B et C3-T3a sur VM
  Windows ; activation du client au cabinet (D-M3) après C1-T4b ; clé de
  publication, hébergeur, D9 ; mesures A13 (C1-T5), M-A et M-B (C9-T2) ; D-O1 et
  D-O2 avant le premier client hors pilote.
- **À verser dans la ROADMAP (C7)**, toujours pas fait : l'échec intermittent
  `TimeoutExpired` de `test_lance_d_un_sous_dossier_s_arrete` sous Windows, et
  l'unification du comptage des lignes de `technique.log`.
- **§5 et §5.3 de `docs/architecture-serveur.md`** ne citent pas encore
  `test_limitation_auth.py` ni ses gardes G1 et G2.

## Prochaine étape recommandée

Dérouler les fiches d'essai C5-T2 A et B sur une VM Windows propre : c'est le
geste qui coche C5-T2 et lève une précondition de l'activation. Côté code, il
reste en C6 deux tâches prêtes à cadrer : `/lancer-tache C6-T3` (validation du
brouillon relu, petite) ou `/lancer-tache C6-T1` (politique de sécurité de
contenu).

## À savoir pour la prochaine session

- **Vérifier l'arbre avant de lancer un agent.** Un changement de valeur de
  sécurité (`ITERATIONS`) dormait parmi des modifications de documentation
  légitimes ; un `git diff` complet, pas seulement `--stat`, l'a fait voir.
- **Une formule de contrat se joue avant d'être codée.** `min(MAX, BASE * 2 ** n)`
  semblait borné ; il lève `OverflowError` dès n ≈ 1 024. L'implémenteur l'a
  vu parce que le critère A2 éprouvait 10**6.
- **Une affirmation de commentaire est un garde-fou comme un autre.** « Ne
  dépasse jamais le seuil toute seule » était fausse, et c'est l'auditeur qui
  l'a démontrée par simulation à la cadence réelle de la tablette. Le bon
  remède a été un test qui lit `RELANCE_FILE` et `DELAI_DEPOT` dans
  `script.js`, et qui rougit si l'un d'eux change.
- **`test_arret_journalise` a encore piégé deux agents** lancés par `(… &)` :
  rejoué au premier plan, il passe. Ce n'est pas une régression.
- **Trois `BilanPosturo_video*.mp4` non suivis** dorment toujours à la racine :
  ajouter les fichiers par leur nom, jamais `git add -A`.
