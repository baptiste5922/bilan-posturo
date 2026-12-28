# bilan-posturo — état du projet

Application de bilan posturologique sur tablette : le praticien remplit le
formulaire et annote les schémas au stylet, le PDF est fabriqué dans le
navigateur et déposé sur le PC du cabinet. Utilisée quotidiennement depuis
août 2026 par une pédicure-podologue à Morlaix, pour la totalité de ses bilans.

**Dernière mise à jour :** 24 décembre 2026, par `/cloture-projet`. **Version :** V1 au cabinet ; `main` porte la 1.1.0 (`formulaire/version.json`), sous **BUSL 1.1**
**Jalon en cours :** V2 — rien n'en est au cabinet, qui tourne sur **`d43350a` (26 août)**, étiquette
`production-cabinet-01`, fiche `docs/production/cabinet-01.md`. **GEL : aucun code dans `main` avant le jour J**
(le 25 décembre) ; SHA livré = étiquette `candidat-cabinet-01-b` (`19ee2fe`, l'ancienne ne se livre plus). Attendent sur leur branche,
relus et verts, dix-sept lots déjà réunis, conflits résolus, dans **`c6-t15-capture-limite`** (`c6-t14-relance` plus C6-T15) : c'est elle qu'on fusionne **ensuite**. Dans l'ordre : `c7-t8-pem-strict`, `c3-t3d2-adresse-certificat`, `c3-t3d3-identite`, `c3-t3e3-cles-et-licences`, `c3-t3e1-double-clic`, `c3-t3e2-retour`, `c3-t3e4-carte-reseau`, `c7-t4-recette-parc`, `c7-t3-file-navigateur`, `c6-t11-e1-navigateur`, `c6-t11-e2-serveur`, `c3-t4-recette`, `c9-t4-paquet-propre`, `c6-t10-brouillon`, `c6-t13-port-tenu`, `c6-t14-relance`, `c6-t15-capture-limite`.
**Premier prospect hors pilote :** un formateur en posturologie (fiche hors dépôt).

## Architecture en bref

```
    Tablette                        PC du cabinet
┌──────────────┐                 ┌──────────────────┐
│  formulaire  │                 │    serveur.py    │
│  + stylet    │ ──── HTTPS ───► │ (stdlib seule)   │
│  → jsPDF     │   POST /depot   │        ↓         │
│  → file      │ ◄─── GET ────── │ dossier des PDF  │
│  (IndexedDB) │     /sante      │ (tâche planifiée)│
└──────────────┘                 └──────────────────┘
```

| Composant | Rôle |
|---|---|
| `serveur/serveur.py` (~4 000 l.) | HTTPS, dépôt, authentification (refus temporisés, C6-T2), `/sante`, `/cabinet`, `/etat`, `/licence`, deux journaux purgés à six mois, veille (C3-T2a) et réémission à chaud (C3-T2b) du certificat, arrêt concerté |
| `serveur/certificat.py` | Réémission du certificat en Python pur : lecteur DER strict, signature RSA aveuglée et vérifiée ; interrupteur `reemission_automatique` |
| `serveur/licence.py` | Licence d'abonnement signée (C8-T1a) : lecture seule, aucun réseau ; `licence_mode` inactif par défaut ; le refus d'export vit dans le navigateur, jamais sur `/depot` |
| `serveur/maj.py` (~2 550 l.) | Client de mise à jour (C5-T2) : télécharge, vérifie, applique la nuit, revient en arrière ; tâche `BilanPosturo-MiseAJour` ; **désactivé** sans adresse de publication |
| `serveur/generer_autorite.py` | Autorité de certification locale + certificat serveur |
| `formulaire/script.js` | PDF, stylet, brouillon, dépôt, file d'attente, tokens de couleur |
| `formulaire/index.html` | Coquille de 118 l. que le moteur remplit ; V1 gelée dans `index-v1.html` |
| `formulaire/moteur/rendu.js` | Valide un schéma et construit le DOM du formulaire |
| `formulaire/schema.json` | Les 28 blocs du corps du bilan, en données |
| `formulaire/style.css` | La palette du cabinet : cinq tokens sur `:root`, **source unique** |
| `formulaire/version.json` | Numéro de version, **source unique** (serveur, pied de page, `technique.log`) |
| `installer-demarrage.ps1` | Tâche planifiée SYSTEM + pare-feu, après `serveur/installation.py` (C3-T3b : droits de la racine et du Python, sonde sous SYSTEM) ; refuse un `dossier_pdf` non chiffré par BitLocker sauf `-DerogationChiffrement` (C4-T6) ; `-Verifier` contrôle sans rien modifier |
| `clients/cabinet-01/schema.json` | Schéma du client, **fait foi** ; `formulaire/schema.json` en est le miroir gardé à l'octet |
| `outils/faire-paquet.sh <client>` | Paquet d'un client, argument obligatoire ; le serveur ne voit jamais `clients/` |
| `serveur/paquet_signe.py`, `signature_ed25519.py`, `outils/signer-paquet.py` | Paquet signé (C5-T1) : vérification Ed25519 en Python pur au cabinet, signature par `cryptography` chez l'éditeur ; fiche `docs/cle-publication.md` |
| `blocs/`, `templates/`, `outils/composer-schema.js` | Neuf fragments du pilote, recettes de départ, composition validée par le moteur (atelier, hors paquet) |
| `outils/atelier/` | Fabrication d'un client hors de tout dépôt Git ; règles lues dans `serveur.py` et `script.js`, jamais recopiées ; `identite-cabinet.json` et `apercu-atelier.html` ignorés par Git |
| `docs/architecture-serveur.md` | Carte de `serveur.py` et `maj.py` : sections, état global, gardes de tests |
| `tests/` | Tests Python + 20 suites Node (`test_moteur.js` : le moteur, type par type, règle par règle) |

Le PDF est produit **côté navigateur** : le serveur ne reçoit qu'un fichier déjà
assemblé, et n'a aucune dépendance Python.

**Deux journaux à la racine du cabinet.** `journal.log` est nominatif — noms de
fichiers et adresses — et **ne quitte jamais le cabinet**. `technique.log` ne
contient ni adresse, ni nom de fichier, ni rien d'un patient : c'est le fichier
conçu pour **circuler**, celui que le support peut lire. L'interrupteur
`journal_technique` du `config.json` le désactive sans rien casser (C4-T1).
**Aucune ligne n'est conservée plus de six mois**, serveur en marche (C4-T2 :
rotation mensuelle, purge à l'écriture et toutes les 6 h, clé
`conservation_journaux_mois`). L'identité du cabinet vit dans `config.json`,
jamais dans le dépôt, servie par `GET /cabinet` ; sans elle, l'export est refusé.
Son logo, seule exception, vit dans `formulaire/images/cabinet/`, hors dépôt et
hors paquet, validé au démarrage (C2-T2, `docs/configuration.md` §7).

## Contraintes non négociables

- **Local-first.** Aucune donnée de santé ne quitte le PC du cabinet. C'est
  l'argument commercial principal *et* ce qui écarte l'obligation HDS.
- **Le serveur n'utilise que la bibliothèque standard Python.** `cryptography`
  ne sert qu'à fabriquer les certificats, hors du chemin d'exécution.
- **Python 3.9 est le plancher** (CI : 3.9 et 3.14 × Linux, Windows, macOS).
- **TLS obligatoire**, jamais de repli en clair.
- **La racine web est `formulaire/`** et ne contient que le formulaire. Clés,
  configuration, journaux et code Python vivent un niveau au-dessus. Le filtre
  d'extensions et le refus de tout lien sous la racine (C6-T6, 404 identique à
  un absent) sont les deux autres barrières : les trois se conservent. Le
  serveur **refuse de démarrer** si la racine web résolue contient le cabinet
  ou `dossier_pdf` (C6-T7, événement `DEMARRAGE_REFUSE`).
- **`/sante` est la seule route non authentifiée** (garde dérivée de l'AST
  depuis C4-T3). Elle ne divulgue que l'existence du port, muette dans les
  **deux** journaux ; l'en-tête `Server` ne porte aucune version (C6-T5). **`/etat` ne montre aucune adresse ni nom de fichier** :
  la page circule en capture, comme `technique.log`.
- **Code, commentaires et messages en français**, accents compris.
- **Un seul utilisateur en production** : toute modification du formulaire peut
  casser une consultation le lendemain matin. Prévoir le retour arrière.

## Avancement V2

| Chantier | Intitulé | État |
|---|---|---|
| C0 | Cadre juridique et licence | T1 **livré** ; **T2 rédigée** (modèles dans `docs/juridique/`, ignoré par Git), relecture d'un conseil à faire |
| C1 | Moteur de formulaire à schéma | T1, T2, T3, T3b, T4a, T6, T6b, **T7 (un seul espace d'`id`) livrés** ; **T5 fusionnée**, mesure A13 à faire ; T4b à la visite |
| C2 | Identité du cabinet en configuration | T1, **T2 (logo) livrés** |
| C3 | Adressage, certificat et installateur | T1, **T2 (T2a, T2b)**, T3a, **T3b, T3c, T3d1 (Python embarqué) livrés** ; **T3d2, T3d3 (poste nu), T3e3 (clés), T3e1 (`Installer.cmd`), T3e2 (`Desinstaller.cmd`), T3e4 (cartes réseau) sur branche** ; VM à faire ; **T4 (recette) écrite, à éprouver** ; T3f |
| C4 | Observabilité et support | T1, T2, **T3 (`/etat`)**, T4, **T6 (chiffrement)** **livrés** ; T5 **sortie de la V2** |
| C5 | Mises à jour signées | **T1, T2a, T2b livrés** (T2 cochée après les fiches A et B sur VM ; clé réelle à générer ; D9 avant T3) ; T3 |
| C6 | Durcissement de sécurité | **T1 (CSP), T2, T3, T4 à T8, T9 (brouillon proposé) livrés** ; **T11 (file d'attente : e1 écran, e2 serveur) sur branche** ; **T10 (brouillon), T13 (port déjà tenu), T14 (serveur tombé relancé en 5 min) et T15 (ni PDF vide, ni tronqué) sur branche, auditées** ; T12 (aucun bilan écrasé) : contrat prêt, en réserve |
| C7 | Filet de tests | **T1, T2 (moteur), T5, T6, T7 livrés** (T7 : intermittents C5-T2 ; T6 : trente CI Windows à observer) ; **T8, T4 (le vrai paquet installé et mis à jour en CI), T3a (file dans un vrai Chrome) sur branche** ; T3 : essai sur la tablette dû |
| C8 | Mécanisme de licence d'abonnement | **T1a livrée** (licence signée, grâce de 30 j puis export refusé dans le navigateur) ; T1b après C5-T3, D9, D-M3 |
| C9 | Atelier de fabrication d'un client | **T1 livré** ; **T2 fusionnée**, mesures M-A et M-B à faire ; T3 décidé (révision annuelle) ; **T4 (paquet propre à chaque client) sur branche** |

**Décisions métier du 3 novembre**, en tête de `docs/ROADMAP.md` : pas de tunnel de support, mises à jour
tirées et signées, grâce puis export bloqué, révision annuelle incluse, journaux conservés six mois.

Détail par tâche, critères et ordre d'exécution : `docs/ROADMAP.md`. Analyse produit, prix et cadre
juridique : `docs/projection.md` (document interne, ne pas diffuser).

## Trois décisions à ne pas rouvrir

**Licence.** Les développements depuis le commit `9339ee9` (étiqueté
`frontiere-mit`) sont sous **BUSL 1.1** : lecture, fork et modification libres,
usage en production réservé à un cabinet pour ses propres patients, bascule en
MIT au bout de quatre ans. L'historique antérieur reste MIT à jamais. Explication : `docs/licence.md` ; seul `LICENSE` fait foi.

**Vocabulaire du schéma**, fixé par C1-T1 : `docs/schema-formulaire.md` est la
source de vérité du format — types fermés (huit depuis la version 2 et C1-T6),
clés reprises à l'identique des `id` du formulaire, version en première clé.

**Adressage**, tranché par C3-T1 le 19 octobre : **IP privée fixe + autorité
locale**, l'existant, conservé délibérément (0 €/cabinet/an, aucun geste du
praticien). « Sous-domaine public + Let's Encrypt » est écarté (panne chez
Free, dépendance à Internet, cabinets publiés dans *Certificate Transparency*) : `docs/adressage.md`.

## L'état réel du moteur, et le geste qui manque

`formulaire/index.html` est une coquille que le moteur remplit depuis
`formulaire/schema.json`. La V1, conservée octet pour octet dans
`formulaire/index-v1.html` et servie, est le **retour arrière de niveau 1** (favori
« Formulaire — secours V1 ») et le témoin des clés de brouillon dans les tests.
**Mais elle n'est pas la production** (`d43350a`) : C1-T4a a mesuré le moteur
contre celle-ci et listé ce que la praticienne verra changer
(`docs/references-visuelles/CONSTAT-2026-11-06-C1-T4a.md`).

**Livrer au cabinet, c'est C1-T4b**, par Assistance rapide, le 25 décembre, puis une semaine de
bilans réels : `docs/production/mise-a-niveau-cabinet-01.md`. **Répétée le 23 décembre sur Windows de CI** (branche
`repetition-jour-j`) **et sur VM, Assistance rapide comprise** ; restent tablette, redémarrage et retour arrière (annexe B, Baptiste). Une correction de code impose une étiquette neuve et une nouvelle répétition. D'ici là, un correctif d'urgence part de `maintenance-cabinet-01`, jamais de `main`.

**Tests :** 2 287 Python sur les dix-sept lots réunis (sautés sur le Mac : bacs Windows) et 21 suites Node, verts
au 24 décembre 2026 (modules touchés aussi sous `python3 -O`), et en CI sur Linux (épinglé
`ubuntu-24.04`), Windows et macOS, Python 3.9 et 3.14. La suite Python prend
~7 min, `npm test` davantage : en arrière-plan, sortie dans un fichier. Une
suite Node s'inscrit dans `package.json` **et** `tests.yml` (`test_suites_node.py`).

**Mises à jour (C5-T2)** : paquets par client sur un hébergement statique (D-M1),
adresse imprévisible gardée hors du dépôt. **Ne pas activer le client au cabinet
(D-M3) avant** C6-T8 installée (visite C1-T4b) **et** la mesure du Démarrage
rapide (B-5 variante 4). Fiches A et B (`docs/essais/C5-T2-windows.md`) : VM.

**Mesures de Baptiste en attente** : C1-T5 (`docs/essais/C1-T5-client-fictif.md`),
C9-T2 (`docs/essais/C9-T2-fabrication.md`) et, sur VM, un `adresse=changee` passager
au démarrage du PC (C3-T2a). Avant le premier client hors pilote, trancher D-O1
(son schéma) et D-O2 (sa palette) ; la collision d'`id` est fermée (C1-T7).
**Et des gestes** : faire relire `docs/juridique/` par un conseil (questions prêtes, coche C0-T2 et C9-T3) et le sauvegarder hors dépôt ; générer la clé (`docs/cle-publication.md`), choisir l'hébergeur, trancher D9 avant C5-T3.

**Une grille n'entre dans un schéma client** qu'aux trois conditions de
`docs/schema-formulaire.md`, dont un export d'essai **sur sa tablette** : refusé
au-delà de 1 192 px ; sous ~735 px, une grille de 20 lignes se coupe en deux pages.

**Avant d'envoyer le paquet au prospect** : fusionner **C9-T4**, trancher le droit de distribuer le dessin de l'onglet, fiches `docs/essais/C3-T3a-windows.md`, `C3-T3d-windows.md`
(§6 tablette réelle, §7 VM neuve) et `C3-T3e-windows.md` — **Windows x64 exigé, pas de VM sur le Mac M2**, et R1 à R3 du contrat C3-T3e (Baptiste). Et annoncer à la praticienne
pilote que l'historique de `journal.log` partira en bloc vers février 2027.
À la visite, lancer une fois `demarrer-serveur.bat` et lire la sortie : un
`dossier_pdf` sous `formulaire` ferait refuser le démarrage. Rejouer A5 de
C6-T5 sur ses fichiers réels, et un brouillon proposé à travers la veille (C6-T9).

## Dernières sessions

- [2026-12-24 — Ni PDF vide, ni bilan tronqué](docs/resumes/2026-12-24-ni-vide-ni-tronque.md) :
  C6-T15 livrée sur branche ; essai sur un vrai iPad dû ; le jour J, ne pas tourner la tablette pendant l'export.
- [2026-12-23 — Un serveur tombé repart tout seul](docs/resumes/2026-12-23-serveur-relance.md) :
  C6-T14 livrée sur branche, CI 11/11 ; la version du jour J, elle, ne se relance pas seule.
- [2026-12-23 — Quinze lots réunis, le brouillon et le port](docs/resumes/2026-12-23-quinze-lots-reunis.md) :
  C6-T10 et C6-T13 livrées sur branche ; `repetition-ensemble-23` prête à fusionner après le jour J.
- [2026-12-23 — Le jour J répété, et le bon nom sur chaque bilan](docs/resumes/2026-12-23-jour-j-repete.md) :
  `candidat-cabinet-01-b`, fiche corrigée et rejouée sur trois Windows ; C9-T4 livrée sur branche ; C6-T10 en correction.
- [2026-12-23 — Le PC répond toujours, et n'écrit qu'une fois](docs/resumes/2026-12-23-pc-repond-toujours.md) :
  C6-T11 e2 livrée sur branche ; onze branches réunies, CI 11/11 ; recette C3-T4 écrite, C9-T4 ouverte.

## Comment on travaille ici

| Étape | Commande | Produit |
|---|---|---|
| 1. Contrat | `/lancer-tache <ID>` | `docs/contrats/<ID>.md` |
| 2. Implémentation + audit | `/implementer-tache <ID>` | code, tests, `docs/audits/<ID>.md` |
| 3. Revue | `/revue-code <ID>` | `docs/revues/<ID>.md` |
| 4. Clôture | `/cloture-projet` | ce fichier, et `docs/resumes/<date>.md` |

On n'implémente jamais sans contrat, et le contrat se relit à froid. Les agents
vivent dans `.claude/agents/`. Chaque tâche porte un **niveau de process**
(Direct, Allégé, Allégé + audit, Complet) fixé dans `docs/ROADMAP.md` : il se
monte en cours de route, jamais ne se descend.

**Ce fichier est maintenu exclusivement par `/cloture-projet`**, et doit rester
sous 300 lignes. Il oriente ; il ne recopie pas `docs/ROADMAP.md`.

## Pièges connus

- **Pas de `npm test` depuis le dépôt principal** avant la fusion de `c7-t3-file-navigateur` : des tests de
  `main` écrivent dans les journaux réels de la racine.
- **Un garde-fou non mis en échec ne garde rien.** Le piège le plus coûteux du
  dépôt, quatre fois sur la seule C4-T1 : test qui ne mordait pas, détection non
  ancrée, **`assert` nus qui s'évaporent sous `python -O`**, liste de noms tenue
  à la main. **Dériver du code, jamais transcrire ; éprouver chaque garde par
  une mutation volontaire ; la jouer sous `-O`.** Une tolérance ajoutée pendant
  l'implémentation fait taire un comparateur.
- **Le rendu réel voit ce qu'aucun test ne voit.** Le 19 octobre, cinq écarts
  de rendu sous 115 tests verts ; le 4 novembre, une grille rognée sans un mot
  dans le PDF. **Le moteur n'invente ni ponctuation ni structure** : le schéma
  porte le texte exact qui s'affiche.
- **Ne jamais lancer `serveur.py`, `maj.py` (pas même `--help`) ni
  `generer_autorite.py` depuis le dépôt.**
  Ils calculent leur racine depuis leur emplacement et **écraseraient** les
  fichiers réels du cabinet. Tout essai se fait en bac à sable — patron
  `demarrer_sandbox_court` dans `tests/test_integration.py`.
- **Une copie de bac à sable par `tar` ou `cp -r` emporte les données réelles du
  cabinet** (clés, `config.json`, journal, un bilan réel : arrivé le 20 octobre).
  Aucun garde-fou mécanique ne l'empêche : copier par `git ls-files -z`, toujours.
- **Un agent interrompu laisse son chantier ouvert** : une fois, une **fuite
  d'adresse IP est restée active dans le code**. Sauvegarder hors du dépôt avant
  toute mutation, restaurer par `cp` ; au retour d'un agent interrompu, vérifier
  l'absence de mutation résiduelle **avant** toute autre question.
- **Serveur** — sans `set_alpn_protocols`, Chrome ferme sans un octet ; la
  négociation TLS vit dans `ServeurBilan.finish_request`, bornée à 10 s
  (C6-T8) : une ligne `TLS_REFUSE` est écrite **par le fil de la connexion**,
  après le retour du client — compter, puis attendre une ligne de plus ;
  `SO_REUSEADDR` conditionné à `os.name` (Windows) ; `compare_digest` sur des
  octets (accents) ; double pile IPv6 avec `IPV6_V6ONLY` désactivé.
- **Deux serveurs sur le port 8000** : sous Windows, le second démarre en IPv4 sans rien dire ; corrigé par C6-T13, sur branche. **`-RestartCount` ne relance rien d'un programme qui a démarré** (C6-T14).
- **Palette** — cinq couleurs sur `:root` ; le PDF les lit par
  `getComputedStyle` **dans** la génération, jamais au niveau module.
- **Une garde d'écriture s'éprouve dans une racine jetable**, jamais dans le
  dépôt : un `finally` ne protège pas d'une interruption (C1-T5).
- **Les clés de brouillon sont gelées.** Les `id` du formulaire *sont* les clés
  du brouillon `localStorage` (`cleChamp()`). Les renommer — même pour corriger
  `familliaux`, `spécialistes`, `symétrique`, `pédieux` — perd le bilan d'une
  consultation en cours. La tentation de « nettoyer » est le risque de C1-T4.
- **`initDessin()` exige les quatre images dans le DOM** : `demarrerApplication()`
  est appelée **par le moteur, après rendu**, jamais sur `DOMContentLoaded`.
- **`dossier_pdf` et le compte SYSTEM** — un lecteur réseau de la session du
  praticien n'existe pas pour la tâche planifiée : chemin local ou UNC. Et
  `TerminateProcess` saute le `finally` : pas de ligne `ARRET` au cabinet.
- **`actions/checkout` clone à la profondeur 1** (sauf le job `test`) : un test
  qui a besoin d'un autre commit vérifie **l'objet** (`git cat-file -e`).
- **`git ls-files` sans `-z`** échappe les chemins accentués ; `xargs -0 grep`
  rend 123 pour « rien » comme pour une erreur. Un contrôle qui lit l'index Git
  s'éprouve sur des fichiers **indexés**.
- **Un tube `stdout=PIPE` jamais lu fige le serveur de test sous Windows** :
  seule `/sante` répond. Fil lecteur dans `ServeurEnMarche` et `LiensServis`,
  **pas** dans `demarrer_sandbox_court`. Attendre `DEMARRAGE` ne garantit pas
  que le `try:` est franchi. Ne jamais relancer un échec intermittent : le capturer.
- **La CI ne part que sur `main`, une pull request ou à la main.** Une branche
  poussée ne lance rien : `env -u GITHUB_TOKEN gh workflow run tests.yml --ref
  <branche>`. Un `GITHUB_TOKEN` invalide dans l'environnement masque le
  trousseau de `gh`. Ne pas laisser `main` local longtemps sans CI. Un job « not acquired
  by Runner » ou annulé sans étape : relancer ce seul job. **`gh run view` rend 0 sur un
  échec** : lire la conclusion avant de fusionner, jamais `&&` (fusion ratée du 9 décembre).
- **Un harnais de mutation peut mentir** (`$?` après un `printf` ; commande en variable sous zsh,
  rendue 127 : écrire `A() { … "$@"; }`) : toujours un témoin ; un `cd` raté l'arrête (C8-T1a).
  Muter une copie `git ls-files -z`, ou un clone jetable **sans `origin`**.
- **Piloter Chrome** : défiler avant `Input.dispatchMouseEvent` ; sans `Network.setCacheDisabled`,
  un PDF régénéré ressort identique ; pages selon la fenêtre (3 à 1 280 px, 6 vers 760 px). **Safari perd un canevas trop grand sans erreur** : relire un pixel (C6-T15).
- **Simuler Windows dans un test** : `lstat` aussi doit ignorer la casse, et
  `realpath` être isolé du faux `lstat` sous 3.9 ; un texte de test s'écrit en UTF-8
  avec `newline=""` (C3-T2b). Le 3.9.6 du Mac n'a pas `cryptography` et saute les
  bacs : jouer le Python 3.14 du Mac, puis lire la CI, qui juge.
- **Droits Windows en CI** : tout y est créé en administrateur ; rendre d'abord le dossier à un compte
  ordinaire, sinon le test passe à vide. Une classe insérée sous un décorateur le vole à la suivante (C3-T3d2).
- **Chemins comparés** : en CI Windows, le dossier temporaire passe par un nom
  court 8.3 (`RUNNER~1`) — partir de `realpath(tmp)`, ne pas sauter le test ;
  sous macOS, un chemin a deux écritures Unicode — comparer en NFC (C6-T7).
- **Paquet signé** — sous Windows `zipfile` réécrit `\` en `/` : juger
  `orig_filename` ; une garde du zip ne s'éprouve que sous manifeste **re-signé**.
- **Un lecteur de journal cherche un jeton exact**, jamais une sous-chaîne :
  `DEMARRAGE` est un préfixe de `DEMARRAGE_REFUSE` (`verdict_certificat`).
- **`python3` lancé par `(… &)` d'un shell non interactif ignore SIGINT** :
  `test_arret_journalise` y échoue toujours. Jouer `-O` au premier plan.
- **La fiche de secours charge `script.js`** : y toucher impose son PDF identique au
  pixel. Sa CSP est de navigation seule tant que son `onclick` vit (C6-T1, D1).
- **Un export n'est pas déterministe sous `serveur.py`** : comparer des
  ensembles d'exports, jamais un contre un. **G4 lit le SHA `d43350a`**, pas
  l'étiquette `production-cabinet-01`, qui bouge à chaque installation.
- **Le dépôt est public, la fiche du prospect ne l'est pas.** Ignorée par Git,
  elle est gardée par `tests/test_confidentialite_prospect.py` : fichiers,
  messages de commit, noms de référence et **tout blob de la plage** — sur le
  seul poste qui détient la fiche. Restent hors garde : messages d'étiquettes
  annotées, image commitée en binaire. Elle mord sur du vocabulaire ordinaire,
  statistique compris : la jouer **avant** de commiter, jamais derrière `| tail`.

## Fichiers à ne jamais toucher

Ce sont les données réelles d'un cabinet en exercice, présentes à la racine et
exclues du suivi Git : la configuration (empreinte du mot de passe), les clés
privées du serveur et de l'autorité, le certificat de l'autorité, les deux
journaux et leurs archives, et le dossier des bilans produits.

Ne jamais les lire, les modifier ni les versionner — ni les emporter dans une
copie de travail. Le contrôle « aucun secret versionné » de
`.github/workflows/tests.yml` fait échouer la CI si l'un d'eux entre dans le
dépôt.
