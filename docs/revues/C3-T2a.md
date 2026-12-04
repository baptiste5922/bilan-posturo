# Revue C3-T2a — Veille du certificat et réparation d'un changement d'adresse

**Date :** 2026-12-04  **Verdict :** À LIVRER
**Tests :** `npm test`, exécuté par moi (Python 3.14.3 avec `cryptography`, macOS) :
1 231 tests Python OK, 23 sautés, 470 s ; toutes les suites Node vertes (code de
sortie 0). `python3 -m pyflakes serveur/ tests/` : rien. Les tests de démarrage en
bac étaient donc **joués** ici (45 tests de `test_veille_certificat`, aucun sauté).
Le 3.9 et Windows restent jugés par la CI, que je n'ai pas pu exécuter.

Plage relue : `main..c3-t2a-veille-certificat` (sept commits, `a2719ba` à `ce2f6f7`).
Fichiers ouverts en entier : `tests/test_veille_certificat.py`, les passages touchés
de `serveur/serveur.py` dans leur contexte (fil de purge, vocabulaires, veille,
`construire_etat`, `rendre_etat_html`, `demarrer`), le diff des tests existants, des
deux guides, d'`adressage.md`, d'`architecture-serveur.md` et de la ROADMAP.

## Critères d'acceptation

| Critère | Vérifié par | Résultat |
|---|---|---|
| `echeance_certificat` : J+31, J+30, J+29, J+15, J+14, J+1, J+0 (12 h), J-1, `None` ; pas de levée sur date naïve | `TestEcheance` lu et joué ; mutation `<=` devenu `<` : 3 rouges | Conforme |
| `"CERTIFICAT"` dans `EVENEMENTS_TECHNIQUES`, `test_tous_les_evenements_couverts` et l'anti-préfixe sans retouche | Diff de `test_serveur.py` (aucun de ces deux tests touché) ; suite complète verte | Conforme |
| Détail `^echeance=… jours=… adresse=…$` pour toutes les combinaisons, sans adresse (`chercher_adresse`) | `TestDetail` (20 combinaisons, `est_portee` injecté) ; `test_aucune_adresse_ne_filtre` | Conforme |
| Répétition : nominal muet sur quatre passages, `conforme` vers `changee` écrit, non nominal à 24 h exactement et pas avant, `CERTIFICAT_CHARGE` à `None` muet | `TestRepetition` (horloge monotone injectée) ; mutations `>=` devenu `>`, retrait du rappel nominal, retrait de `etat != dernier` : 3, 2 et 2 rouges | Conforme |
| Deux `try` indépendants dans le fil | `TestFil` ; mutation « un seul `try` » : 3 rouges | Conforme |
| Bac : certificat absent, clé non appariée : code 1, port jamais ouvert, avant comme après | `test_certificat_absent`, `test_cle_non_appariee` (+ clé absente seule, certificat illisible) ; rejoués contre le `serveur.py` de `main` dans un clone : verts | Conforme |
| Bac : certificat expiré démarre, `/sante` ok, exactement une ligne `CERTIFICAT echeance=expire`, `AVERTISSEMENT` ; J+10 donne `urgent` | `test_expire_demarre`, `test_urgent_signale` ; le premier **échoue** contre le `serveur.py` de `main` ; mutation « `return 1` si expiré » : 2 rouges | Conforme |
| `/etat` : 16 clés, `list(etat) == list(CLES_ETAT)`, `certificat_echeance` dans le vocabulaire, ligne HTML « Échéance du certificat », anti-adresse sans tolérance | `test_integration.py` (`15` devenu `16`, ordre exact), `test_seize_cles…`, `test_html_dit_chaque_echeance`, `test_etat_porte_l_echeance…` | Conforme |
| Deux gardes de module par `raise AssertionError`, aucun `assert` nu ajouté | Lu dans le diff (`serveur.py:260-266`, `2065-2068`) ; `grep '^+\s*assert '` vide ; `TestGardes` relit les gardes par `ast`, avec témoin | Conforme |
| Aucune route nouvelle, `/sante` seule non authentifiée | Diff : aucun `do_GET` touché ; gardes AST vertes dans la suite complète | Conforme |
| Bibliothèque standard seule dans `serveur.py` | `grep '^+\s*(import\|from) '` du diff : rien | Conforme |
| Mutations consignées, aussi sous `-O` | `docs/audits/C3-T2a.md` et `-mises-en-echec.md` ; j'en ai rejoué six moi-même (ci-dessus), toutes rouges | Conforme |
| Suites vertes en local ; CI sur trois OS et deux Python | Local : oui, je l'ai exécuté. CI : non vérifiable ici | Local conforme, CI à constater |
| Guides : réparation préférée et avertissement sur la file ; plus de `python serveur/serveur.py` dans « L'adresse du PC a changé » | Section relue dans les deux langues ; `grep` : les deux occurrences restantes sont `--config`, ailleurs | Conforme |

Périmètre : aucun fichier sous `formulaire/`, ni `maj.py`, ni `generer_autorite.py`,
ni `installer-demarrage.ps1` n'est touché. Aucune étape du plan sautée. Trois
fonctions internes ajoutées hors contrat (`etat_certificat`,
`formater_detail_certificat`, `avertissement_certificat`) : elles servent la
lisibilité et l'audit les a déjà jugées acceptables.

## Remarques

Aucune remarque Bloquante ni Importante.

### Mineur — `adressage.md` §5 dit encore « deux déclencheurs » de réémission
**Où :** `docs/adressage.md:219-226`.
**Problème :** la puce C3-T2 du §5 écrit « Deux déclencheurs, et le second est le
vrai sujet : l'approche de l'expiration, et le changement d'adresse IP du PC »,
et garde le critère « renouvelé sans intervention ». Le §6, réécrit par cette
tâche, dit l'inverse : D2 = (ii), un changement d'adresse déclenche l'alerte,
jamais une réémission. Le diff a touché une autre puce du §5 (C4-T3 et C4-T5) mais
pas celle-ci. Celui qui cadre C3-T2b en lisant le §5 retrouve la décision écartée.
**Attendu :** une phrase dans cette puce qui renvoie à D2 (« le second déclencheur
devient une alerte, voir §6 »).

### Mineur — Le §1 du mode d'emploi fige le port 8000
**Où :** `docs/Mode_emploi.md:220`, miroir `docs/USER-GUIDE.md` (« Confirm »).
**Problème :** « `https://localhost:8000/etat` » est écrit sans réserve, alors que
la section « La page d'état », plus bas, dit « remplacer `8000` par le port de
`config.json` ». Un cabinet qui a changé de port tape une adresse qui ne répond
pas, le jour d'un incident où l'on veut gagner une minute.
**Attendu :** reprendre la précision de la page d'état, ou renvoyer à cette section.

### Mineur — Un `changee` écrit au démarrage du PC peut être passager, et le guide ne le dit pas
**Où :** `docs/Mode_emploi.md:217-223` (étape 1) ; `docs/audits/C3-T2a.md`,
« Points à surveiller plus tard ».
**Problème :** la tâche part `-AtStartup` sans délai. Si le bail DHCP n'est pas
encore obtenu, la ligne de démarrage dit `adresse=changee`, corrigée au plus tard
six heures après. Le guide ne cite que le cas d'une interface débranchée. Le
support qui lit la **première** ligne d'un matin conclut à tort à un changement
d'adresse. Le guide dit bien « la dernière ligne », ce qui protège, mais ne
l'explique pas. Non mesuré : l'audit le range à vérifier sur VM.
**Attendu :** après l'essai Windows (C3-T3a ou C1-T4b), ajouter une phrase si le
cas est confirmé. Rien à faire avant.

### Mineur — `README.md` ne cite pas la nouvelle ligne de la page d'état
**Où :** `README.md:167` (clé `page_etat`).
**Problème :** la liste de ce que la page montre dit « certificate validity ».
Elle reste vraie, mais ne dit pas qu'un jeton d'échéance et la ligne `CERTIFICAT`
du journal technique existent désormais. Un intégrateur qui lit le README pour
savoir ce que `/etat` rend en JSON ne voit pas la 16ᵉ clé. Pas de faute.
**Attendu :** si l'on y touche un jour, ajouter « certificate expiry status ».

### Mineur — Bruit dans `test_veille_certificat.py`
**Où :** `tests/test_veille_certificat.py:759-761` (trois lignes vides avant
`TestDemarrage`) ; `:768` (`lancer(self, dossier, port)` n'emploie pas `port`).
**Problème :** aucune conséquence à l'exécution.
**Attendu :** à corriger si le fichier est rouvert pour C3-T2b, pas avant.

## Ce qui est bien fait

- **Le démarrage est figé avant d'y toucher.** Les tests de refus (absent, clé
  seule absente, illisible, non apparié) passent à l'identique sur le `serveur.py`
  de `main` : je l'ai rejoué. `test_expire_demarre`, lui, échoue sur `main`. C'est
  la distinction attendue entre test de préservation et test de comportement
  neuf, et elle est écrite dans le docstring.
- **D3 est tenu, pas seulement affirmé.** Un certificat expiré démarre, `/sante`
  répond, la ligne est écrite une fois, et la mutation « `return 1` si expiré »
  fait tomber deux tests.
- **`veiller_certificat` suit la règle D6 à la lettre**, avec la décision prise sous
  un verrou propre et l'écriture hors de tout verrou. Le commentaire explique le
  pourquoi (`_verrou_journal` non réentrant). Le test d'espion
  (`test_la_ligne_ne_se_fait_pas_sous_le_verrou_des_journaux`) le garde. L'ordre
  « état lu, puis horloge » est celui sur lequel repose
  `test_des_appels_simultanes_ne_doublent_pas_la_premiere_ligne` : le rendez-vous
  est déterministe, sans compter sur l'ordonnanceur.
- **Gardes dérivées du code, jamais transcrites.** `garde_de_module` retrouve le `if`
  de module dans l'arbre syntaxique, le rejoue avec un témoin sain puis avec une
  table amputée ou gonflée. Les seuils sont lus dans les constantes
  (`test_les_seuils_sont_les_constantes`), pas écrits « 14 » et « 30 ». Les six
  mutations que j'ai rejouées mordent toutes.
- **La ligne ne peut pas porter d'adresse par construction** : trois jetons fermés,
  `jours` entier, pas de `.` ni de `:`. Le test le vérifie par `chercher_adresse`,
  y compris sur la ligne réellement écrite dans un `technique.log` jetable
  (`TestEcritureReelle`).
- **Les guides disent la vérité du terrain.** La consigne « regarder si la tablette
  a des bilans en attente », impossible à exécuter selon l'audit, est devenue
  « les tenir pour présents », avec le renvoi à l'étape 2. Le français et l'anglais
  portent le même contenu, jusqu'au libellé « Échéance du certificat » gardé tel
  que la page l'affiche. Plus aucun `python serveur/serveur.py` dans la section.
- **Un fil de moins à porter** : la veille se greffe sur le fil de purge, dans un
  `try` séparé, avec la docstring de la boucle corrigée (elle disait « rien n'est
  journalisé »).

## Documentation à mettre à jour

- **À faire dans cette tâche, optionnel :** la puce C3-T2 d'`docs/adressage.md` §5
  (Mineur ci-dessus), la précision du port au §1 du mode d'emploi (les deux langues).
- **Fait et conforme :** `docs/Mode_emploi.md` et `docs/USER-GUIDE.md` (page d'état,
  second journal, certificat, adresse), `docs/adressage.md` §6,
  `docs/architecture-serveur.md` (vocabulaires, fil, état global, table des gardes
  de tests), encadré de découpage de la ROADMAP.
- **`LISEZMOI.txt` et `READ-ME-FIRST.txt` : rien à changer.** Ils ne décrivent que
  le rôle des deux journaux, pas leurs événements ni les clés de `/etat`.
- **`docs/ROADMAP.md` : ne pas cocher C3-T2.** C3-T2b porte encore le critère
  « renouvelé sans intervention ». C3-T2a se consigne à la clôture.
- **`CLAUDE.md`** : le compte (1 184 Python) et la ligne C3 sont à la charge de
  `/cloture-projet` (1 231 Python, C3-T2a livrée).
