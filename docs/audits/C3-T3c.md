# Audit C3-T3c — Réserves du certificat

**Date :** 2026-12-13  **Périmètre audité :** `git diff a9eec48..d86438f` (branche
`c3-t3c-reserves-certificat`) : `serveur/certificat.py`, `serveur/serveur.py`
(réémission, rechargement, lecteurs du certificat), `serveur/maj.py`
(`PIECES_INDISPENSABLES`), `tests/test_reemission.py`, `tests/test_certificat.py`,
`tests/test_maj.py`, guides FR/EN, `docs/architecture-serveur.md` ; lus dans leur
contexte (`_reemettre_certificat`, `reemettre_si_due`, `demarrer`, `appliquer` de `maj.py`).
**Verdict :** CONFORME

## Constats

Aucun constat Critique, Élevé, Moyen ni Faible.

### Observation — l'empreinte posée n'est gardée que par la lecture du code
**Où :** `serveur/serveur.py:2729`
**Scénario :** `CERTIFICAT_POSE` est tiré de `der_neuf` (ce que le processus a signé
et fait vérifier par l'oracle), et non du fichier relu après `os.replace`. C'est la
bonne propriété. Mais une mutation qui la remplace par
`empreinte_certificat(chemin)` (relecture du disque) **survit** aux suites, en normal
et sous `-O` (mutation X5 ci-dessous) : les deux ne diffèrent que si un tiers écrit
`certificat.pem` entre `os.replace` et la relecture, ce qu'aucun test ne simule. Et ce
tiers a de toute façon les droits d'écriture sur la racine du cabinet : il ferait
charger n'importe quel certificat au prochain démarrage. Pas de chemin d'exploitation
supplémentaire.
**Propriété à conserver :** l'empreinte posée vient des octets signés, jamais du
disque relu. À épingler par un test si cette ligne est retouchée.

### Observation — fenêtre de lecture entre le contrôle d'empreinte et OpenSSL (étape 1 bis)
**Où :** `serveur/serveur.py:2630-2633`, puis `2609` et `2615`
**Scénario :** l'empreinte du fichier est comparée, puis `load_cert_chain` et
`charger_certificat` relisent le fichier. Un remplacement dans cet intervalle ferait
charger un autre fichier, qui doit de surcroît correspondre à `cle.pem`. La même fenêtre
existait déjà entre l'étape 10 et l'étape 11 (C3-T2b). Elle n'est ouverte ici qu'après
un échec `rechargement`, et seulement par un acteur qui a déjà les droits d'écriture
sur la racine. La tâche n'aggrave pas le point.

### Observation — le résiduel R2 est plus étroit que ce que décrit le contrat
**Où :** `serveur/certificat.py:586-600`, `tests/test_reemission.py` (`…recul_de_plus_de_trois_ans…`)
**Constat :** pour fabriquer le certificat « du passé » que décrit D-C2, l'horloge
reculée doit rester **postérieure au début de l'autorité**, sinon `controler_horloge`
refuse avant tout. Le test pose une autorité de 2020. Au cabinet, l'autorité date d'août
2026 : un recul de plus de trois ans y est refusé `horloge`. Le résiduel ne concerne qu'une
autorité de plus de trois ans. Le guide (Copy-Item du `.precedent.pem` puis redémarrage,
`Mode_emploi.md:426-428`) le couvre.

## Rubriques sans constat

1. **Données de santé** : aucun nom de patient ni de fichier de bilan ne passe par le
   code touché. `technique.log` ne reçoit aucun jeton nouveau : `controler_horloge` ne
   lève que `horloge` ou `autorite`, filtrés par `_etape_de`. L'étape 1 bis réutilise
   `reemis` et `rechargement`, et `reemettre_si_due` n'écrit jamais le texte d'une
   exception. Le test R4 injecte `ssl.SSLError("… /chemin/secret")` et vérifie que la
   ligne vaut exactement `resultat=echec etape=rechargement`. Rien n'est écrit sous
   `formulaire/`.
2. **Surface exposée** : aucune route, aucun en-tête, `/etat` inchangé
   (`RESULTAT_REEMISSION` garde son vocabulaire). Le diff ne touche ni la racine web ni
   `EXTENSIONS_SERVIES`.
3. **Authentification et cryptographie** : l'authentification n'est pas touchée.
   **Clé de l'autorité** : `lire_cle_autorite` n'a toujours qu'un appelant
   (`serveur.py:2690`). Il passe désormais après `controler_horloge` (`2685-2688`) et
   l'ordre « décider, ouvrir, `del` » tient : M1/M2 de l'implémenteur, plus le test qui
   espionne `open` et vérifie que la clé n'est pas ouverte sous une horloge de 2019.
   `controler_horloge` ne reçoit que le DER public. La règle n'a qu'une définition
   (`_controler_instant`), que `reemettre` garde en défense en profondeur. L'étape 1 bis
   n'importe pas `certificat`, ne lit pas la clé de l'autorité et ne signe rien (test
   avec `reemettre` et `lire_cle_autorite` piégés). Elle ne charge que `cle.pem` par
   OpenSSL, comme au démarrage. Aucun repli en clair : en cas d'échec, l'ancien contexte
   TLS reste.
4. **Écriture de fichiers** : R4 n'écrit rien. La garde des noms dérivés (`2674-2677`)
   n'a pas bougé. R3 l'éprouve par la casse et par `..` (M5-M7). Le patch global de
   `os.path.normcase` par `ntpath.normcase` reste confiné : il est posé en contexte
   (`with`), sur un seul `passer()` dont le chemin s'arrête à la garde, avant tout autre
   appel de `normcase` (`est_fiche_de_secours`, `confiner_sous_racine`, `forme_comparable`
   et `forme_non_resolue` ne sont pas sur ce chemin). Aucun fil d'un autre test ne tourne
   à ce moment : `TestFil` joint ses fils, `TestBacASable` est un autre processus.
   Remarque déjà connue, hors périmètre : sous macOS (APFS insensible à la casse) le
   `normcase` réel est l'identité, mais la production est Windows.
5. **Robustesse de service** : `_der_du_fichier` rattrape `OSError`, `ValueError` et
   `ssl.SSLError` (sous-classe d'`OSError`). `_lire_certificat_der` et `_lire_debut_der`
   ne rattrapent plus qu'`ValueError` et `IndexError`, ce qui suffit : le parseur DER est
   en Python pur et n'ouvre aucun fichier, une `SSLError` ne peut donc plus y naître. Fuzz
   de 200 000 DER mutés (octets changés, supprimés, insérés) : aucune exception ne
   s'échappe ; fichiers hostiles (non-ASCII, base64 invalide, dossier) → réponse vide.
   Le fil de veille ne peut de toute façon pas tomber : `reemettre_si_due` rattrape
   `Exception`. **Étape 1 bis** : `REEMISSION` à `None` la court-circuite
   (`reemettre_si_due` rend la main avant, et un test le vérifie). Après un rechargement
   réussi, la condition devient fausse d'elle-même. Un échec durable dit `rechargement` à
   chaque passage, jamais `fichier-change`. Un fichier régénéré à la main n'est jamais
   rechargé ni écrasé (`fichier-change`, disque et `.precedent.pem` intacts). Un échec à
   l'étape 11 laisse l'état chargé ancien, d'où le retentatif (mutation X3bis rouge).
6. **Côté navigateur** : sans objet, aucun fichier de `formulaire/` touché.
7. **Chaîne d'approvisionnement** : `serveur/certificat.py` entre dans
   `PIECES_INDISPENSABLES`, contrôlé sur le manifeste du paquet **entrant** (`maj.py:1188`),
   après la vérification de signature. `outils/faire-paquet.sh:176` exige cette pièce
   depuis C3-T2b, donc tout paquet fabriqué par l'outil la porte. Aucun paquet n'a été
   publié (clé de publication non générée, client désactivé), et le cabinet tourne sur
   `d43350a`, sans `maj.py` : aucune mise à jour légitime ne peut être refusée, aucun
   cabinet bloqué. La garde est dérivée des imports par `ast.walk`, paresseux et
   transitifs compris (M13). Le motif de refus ne porte qu'un nom de pièce du paquet.
8. **Conformité** : rien ne quitte le PC, aucun sous-traitant, aucune aide à la décision,
   les durées de conservation ne sont pas touchées.

## Ce que l'auditeur a éprouvé lui-même

Clone jetable sans `origin` (`git remote` vide, contrôlé par le harnais, qui s'arrête
aussi sur un `cd` raté), Python 3.14.3 du Mac, `serveur.py` restauré par `cp` après
chaque mutation. À la fin, `git status` du clone est vide, et `git diff` du dépôt aussi.

- Témoin `tests.test_reemission tests.test_certificat` : 0 en normal et sous `-O`.
  `tests.test_maj` (168 tests) vert, `PiecesIndispensablesDerivees` vert sous `-O`.
- X1 : retirer `IndexError` de `_lire_certificat_der` → les deux suites restent vertes,
  mais `tests.test_serveur.LecteurCertificat` rougit (2 erreurs). La garde existe, dans
  une autre suite.
- X2 : retirer `pose != empreinte chargée` (rechargement à chaque passage) → rouge,
  normal et `-O`.
- X3 (dans l'ordre fabrique puis état) : équivalente. X3bis : état chargé mis à jour
  **avant** la fabrique → 6 tests rouges.
- X4 : ne jamais poser `CERTIFICAT_POSE` → rouge, normal et `-O`.
- X5 : poser l'empreinte relue du disque au lieu de `der_neuf` → **survit** (voir la
  première observation).
- Fuzz des lecteurs : 200 000 cas, aucune exception échappée.
- CI : run 49103695710 sur `05029ea`, conclusion `success` sur les sept jobs
  (Linux, macOS et Windows en 3.9/3.13, scripts Windows, lint). `d86438f` ne touche que
  `docs/essais/C3-T3c-avancement.md`.

## Points à surveiller plus tard

- `serveur/installation.py` (C3-T3b) n'est pas dans `PIECES_INDISPENSABLES`. Ni
  `serveur.py` ni `maj.py` ne l'importent, la garde dérivée ne le voit donc pas. À
  trancher avec C3-T3 : une mise à jour doit-elle le porter ?
- Le jour où un second appelant de `reemettre` apparaît, il hérite de la garde
  d'horloge, mais pas de l'ordre « décider avant d'ouvrir » : à vérifier à ce moment-là.
- Épingler par un test l'origine de `CERTIFICAT_POSE` (octets signés), si `_reemettre_certificat`
  est retouchée.
