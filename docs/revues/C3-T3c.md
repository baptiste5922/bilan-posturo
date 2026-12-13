# Revue C3-T3c — Réserves du certificat

**Date :** 2026-12-13  **Verdict :** À LIVRER
**Tests :** `python3 -m unittest tests.test_reemission tests.test_certificat tests.test_maj tests.test_serveur` (Python 3.14.3) : 540 tests, OK, RC=0 ; idem sous `python3 -O` : 540 tests, OK, RC=0. `python3 -m pyflakes serveur/ tests/` : rien. CI, run 49103695710 (`05029ea`) lu par `gh run view --json conclusion,jobs` : `success`, sept jobs verts (`test` Linux 3.9/3.13, Windows 3.9/3.13, macOS 3.13, `lint`, `scripts-windows`). Les commits suivants ne touchent que `docs/` (vérifié au `git diff --stat`). Je n'ai pas rejoué la suite complète ni `npm test` (le coordinateur l'a fait sur `d86438f` : 1 780 tests OK ; aucun fichier de `formulaire/` ni de `.js` n'est touché).

## Critères d'acceptation

| Critère | Vérifié par | Résultat |
|---|---|---|
| C1 (R1) clé non ouverte sous horloge 2019 | Lu `serveur.py:2680-2690` (`controler_horloge` avant `lire_cle_autorite`) ; test `…n_ouvre_pas_la_cle` (espion sur `builtins.open` + témoin : l'autorité, elle, est ouverte) ; suite jouée | OK |
| C2 (R1) `controler_horloge` | 5 tests dans `TestHorloge` (borne exacte, 1 s avant, UTC/fuseau, sans fuseau, autorité altérée/vide/tronquée) ; une seule règle (`_controler_instant`), partagée avec `reemettre` au même rang | OK |
| C3 (R2) scénario figé | `…recul_de_plus_de_trois_ans…` : `reemis`, puis `echec etape=horloge`, disque et mémoire intacts | OK |
| C4 (R2) guides | `grep -c "plusieurs années"` = 1, `grep -c "several years"` = 1 ; texte conforme à D-C2, traduction fidèle | OK |
| C5 (R3) casse et `..` | 2 tests ; `ntpath.normcase` simulé ; M5/M6/M7 rejouées par l'implémenteur, chaque normalisation a son test | OK |
| C6 (R4) rechargement retenté | `…le_passage_suivant_recharge` : `reemis`, `reemettre` et `lire_cle_autorite` piégés, `.precedent.pem` octet pour octet | OK |
| C7 (R4) | 3 tests (échoue encore → `rechargement` ; fichier remplacé → `fichier-change`, disque intact ; « pas encore valide » devenu valide) + interrupteur à `false` | OK |
| C8 (R5) une ouverture | espion `open` sur 8 cas ; équivalence aux trois lecteurs sur 8 cas, avec ancrage des trois sortes de retour | OK |
| C9 `certificat.py` pièce indispensable | `maj.py:266` ; garde dérivée par `ast.walk`, fermeture transitive, témoin d'ancrage (`licence`, `certificat`) | OK, mais la commande du contrat est fausse (voir Mineur 1) |
| C10 `ETAPES_REEMISSION` inchangée | `git diff main -- serveur/serveur.py serveur/certificat.py \| grep -c ETAPES_REEMISSION` = 0 | OK |
| C11 M1-M13 | Tableau relu ; cohérent avec le code (M3 : la règle partagée fait rougir aussi l'ancien test de `reemettre`, preuve d'une seule définition) | OK |
| C12 suites et CI | Voir en tête ; cinq combinaisons `test`, non six (macOS 3.9 exclu par `tests.yml`) | OK, contrat inexact (Mineur 1) |
| C13 pas de fichier hors §5 | Seuls `docs/contrats/C3-T3c.md`, `docs/audits/C3-T3c*.md` et `docs/essais/C3-T3c-avancement.md` dépassent le tableau ; aucun `.ps1`, pas de `faire-paquet.sh` | OK |

Rien d'autre ne dépasse le périmètre : pas de code hors sujet, pas d'étape du plan sautée.

## Remarques

### Mineur — L'empreinte `CERTIFICAT_POSE` (X5) mérite son test : une quinzaine de lignes, pas deux
**Où :** `serveur/serveur.py:2729` (`CERTIFICAT_POSE = _empreinte_der(der_neuf)`), test absent.
**Problème :** la mutation X5 (relire le disque, `empreinte_certificat(chemin)`, au lieu d'utiliser `der_neuf`) survit. L'auditeur la dit non exploitable, et je suis d'accord : le tiers qui aurait la fenêtre a de toute façon les droits d'écriture sur la racine. Mais c'est la propriété qu'énonce D-C3 (« ne recharge que ce que ce processus a signé »), et seule la lecture du code la garde : le piège n°1 du dépôt. Ce n'est pas un test d'une ou deux lignes ; c'est un test d'une quinzaine de lignes, qui réutilise les aides existantes (`refuser_le_rechargement`, `banc_certificat.ancien_certificat`).
**Attendu :** je l'ai vérifié dans un clone jetable sans `origin` (`/private/tmp/claude-501/s/230818534120/scratchpad/clone`, rien dans le dépôt) : un test qui enveloppe `serveur._remplacer_patient` (appelle le vrai, puis réécrit `certificat.pem` avec un autre certificat), sous `refuser_le_rechargement`, joue un premier passage (`etape=rechargement`) puis un second qui doit dire `etape=fichier-change` et laisser `CERTIFICAT_CHARGE` intact. Il **passe** sur le code livré et **échoue** sous X5. À ajouter à `TestOrchestration`, près de `…un_fichier_remplace_dit_fichier_change`, maintenant plutôt que « si la ligne est retouchée » : la ligne a justement un commentaire qui promet cette propriété.

### Mineur — Le contrat nomme deux commandes et un nombre qui ne correspondent pas à la réalité
**Où :** `docs/contrats/C3-T3c.md:344` (C9, `-k pieces`) et `:353` (C12, « six combinaisons »).
**Problème :** `-k pieces` ne sélectionne pas `test_paquet_incomplet` (le mot est « incomplet ») ; la CI compte cinq combinaisons `test` (macOS 3.9 exclu), pas six. Ces deux écarts sont déclarés dans `docs/essais/C3-T3c-avancement.md`, mais le contrat, lui, reste faux : un lecteur à froid rejouera `-k pieces`, verra un test de moins qu'annoncé et se demandera où est le sous-test `serveur/certificat.py`.
**Attendu :** corriger le texte du contrat en deux endroits (`-k "pieces or incomplet"` ; « cinq combinaisons `test`, plus `lint` et `scripts-windows` »), avec la mention « corrigé à la revue ». Ce sont des erreurs de rédaction, pas des écarts de réalisation ; l'implémenteur a bien fait de les consigner plutôt que de bricomer les tests. Même sort pour l'écart « `ssl.SSLError` non rattrapé par les deux lecteurs DER » : il est correct (le parseur est en Python pur ; `_der_du_fichier` garde `ssl.SSLError` pour `PEM_cert_to_DER_cert`, et le test `LecteurCertificat` de `test_serveur` mord si `IndexError` disparaît, X1) ; le contrat (§6 étape 3) décrivait seulement `_der_du_fichier`, aucune correction nécessaire. Le fait d'avoir muté dans un clone sans `origin` plutôt que dans « une copie » est conforme aux pièges du dépôt (`git ls-files`, jamais `cp -r`) : le contrat étape 9 dit déjà « copie `git ls-files -z` » ; une mention du clone suffit.

### Mineur — La feuille de route dit encore « audit et revue à faire »
**Où :** `docs/ROADMAP.md` (puce C3-T3c, vers la ligne 884) : « implémentée le 13 décembre 2026 … ; audit et revue à faire ».
**Problème :** l'audit est CONFORME, la revue vient d'être faite ; l'entrée vieillit dès aujourd'hui. Sans conséquence sur le code.
**Attendu :** « Audit `docs/audits/C3-T3c.md` : CONFORME ; revue `docs/revues/C3-T3c.md` : À LIVRER ; CI verte 49103695710 ; 1 780 tests », comme les puces voisines. À faire à la clôture, pas avant.

### Mineur — `serveur/installation.py` hors de `PIECES_INDISPENSABLES` : à verser à la feuille de route
**Où :** `docs/audits/C3-T3c.md` (« Points à surveiller »), contrat §4 (« affaire de C3-T3d/e »).
**Problème :** exact que ni `serveur.py` ni `maj.py` ne l'importent, donc la garde dérivée ne le voit pas, et c'est voulu. Mais la décision (« une mise à jour doit-elle porter ce module, ou l'installateur seul le pose ? ») n'est consignée qu'au contrat et à l'audit, deux documents que personne ne relit quand C3-T3d arrive. Conséquence si on l'oublie : un cabinet mis à jour garde un `installation.py` ancien, appelé par l'installateur seul, jusqu'au prochain geste manuel.
**Attendu :** une ligne dans `docs/ROADMAP.md`, sous C3-T3d/e (ou C5-T3) : « trancher si `serveur/installation.py` entre dans `PIECES_INDISPENSABLES` ; la garde dérivée ne le verra jamais ». Je recommande de la verser ; je ne la tranche pas ici.

### Mineur — Mise en page du guide
**Où :** `docs/Mode_emploi.md:382-392` (et `docs/USER-GUIDE.md:377-387`).
**Problème :** la liste d'étapes est un paragraphe continu ; la nouvelle description de `horloge` s'y insère sur cinq lignes avec une virgule orpheline (`ci-dessous), \`autorite\``). Lisible, mais c'est la phrase la plus utile au support et elle est noyée. Aucune conséquence fonctionnelle.
**Attendu :** si une prochaine tâche touche ce paragraphe, le passer en liste à puces. Pas de reformatage maintenant.

## Ce qui est bien fait

- **Éloge — Une seule définition de chaque règle.** `_controler_instant` est partagé par `controler_horloge` et `reemettre`, au même rang qu'avant : M3 (`<` → `<=`) fait rougir les tests des deux, ce qui prouve qu'il n'y a pas deux copies. Même esprit pour `_empreinte_der` : l'empreinte comparée par la réémission est celle que le journal écrit.
- **Éloge — R5 est une vraie refonte à comportement constant.** Les trois lecteurs publics gardent leurs noms et leurs retours ; `_der_du_fichier` est le seul qui ouvre le fichier ; l'empreinte survit à un DER illisible comme avant (corpus avec `der-hostile`, `der-tronque`, et l'ancrage qui s'assure que l'égalité prouve quelque chose).
- **Éloge — Les tests R4 tiennent le comportement, pas l'implémentation.** Ils piègent `reemettre` et `lire_cle_autorite`, comparent le disque octet pour octet, vérifient que le texte d'une `SSLError` (`/chemin/secret`) n'atteint pas `technique.log`, et couvrent la frontière (fichier régénéré à la main) et l'interrupteur à `false`. M9, M10 et X2 les éprouvent chacun.
- **Éloge — Garde dérivée de l'AST** (`test_les_modules_importes_sont_des_pieces_indispensables`) : `ast.walk` voit l'import paresseux, la fermeture est transitive, un témoin d'ancrage et un test de la fermeture elle-même. C'est exactement le patron de « dériver du code, jamais transcrire ».
- **Éloge — `serveur.py` reste lisible.** L'étape 1 bis est numérotée, commentée par le *pourquoi* (avant l'étape 2, parce qu'un certificat « pas encore valide » peut devenir valide entre deux passages), `_recharger_contexte` est l'ancienne étape 11 extraite sans changer d'ordre (état chargé après le contexte, X3bis le garde), et les enveloppes des lecteurs tiennent chacune en une ligne avec leur docstring d'origine.
- **Éloge — La carte `docs/architecture-serveur.md` est juste.** Dix-sept globales (seize + `CERTIFICAT_POSE`), dix posées au démarrage et sept pendant le service (`CERTIFICAT_POSE` est écrite par la réémission), « quatorze lues par plusieurs sections, les trois dernières dans leur section » : 14 + 3 = 17. Le tableau et la phrase « sept des dix-sept relient Démarrage et Page d'état » sont mis à jour ensemble. Pas de nouvelle clé de configuration, de route ni de jeton de journal : `README.md` n'a rien à recevoir (ni `ETAPES_REEMISSION`, inchangée).
- **Éloge — R2 est traitée avec honnêteté.** « Décrire et figer » plutôt que bricoler une règle qui en rouvrirait une autre, un test de caractérisation qui rougit si la garde, son seuil ou le déclencheur bougent, et l'auditeur a de plus affiné le résiduel (une autorité de plus de trois ans, donc pas avant 2030 au pilote).

## Documentation à mettre à jour

- `docs/Mode_emploi.md` et `docs/USER-GUIDE.md` : faits, fidèles l'un à l'autre (`horloge` à trois cas, `rechargement` retenté).
- `docs/architecture-serveur.md` : fait et juste.
- `docs/ROADMAP.md` : actualiser la puce C3-T3c à la clôture (audit, revue, CI) ; verser la question `installation.py` ; **ne pas cocher C3-T3** (T3d, T3e restent).
- `docs/contrats/C3-T3c.md` : corriger C9 et C12 (Mineur 2).
- `README.md` : rien (ni route, ni clé, ni événement).
