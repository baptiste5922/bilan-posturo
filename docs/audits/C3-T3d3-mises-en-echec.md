# C3-T3d3 — mises en échec

**Statut au 21 décembre 2026.** Chaque mutation a été jouée dans **une copie jetable par
`git ls-files -z`** (dépôt Git neuf, sans origine, dans le dossier de travail de l'implémenteur), le
fichier étant **restauré par `git checkout`** après chaque cas, et la copie vérifiée propre
(`git status --short` vide) avant le cas suivant. Chaque cas a un **témoin** (la même épreuve, non
mutée, rendue verte, rejouée avant CHAQUE interpréteur) et se joue sous **quatre interpréteurs** :
Python 3.14 et 3.9.6 (celui du Mac, sans `cryptography`), chacun avec et sans `-O` ; les cas de
`faire-paquet.sh` (qui fabrique des archives, ~13 s l'épreuve) sont joués sous 3.14 et 3.9.6 sans `-O`
(`-O` n'y change rien : le script est du shell, les tests y lancent `sh`). Verdict « rouge » : témoin vert
**et** muté rouge. **Aucune mutation n'est restée verte.**

Un premier balayage a trouvé un défaut de la mise en échec elle-même, corrigé avant d'être consigné :
le test de « `config.json` inchangé sans l'option » (8.d3.2) comparait `definir_mot_de_passe` à
elle-même, donc à ce qu'elle écrit APRÈS le changement ; il rougissait sur la copie « avant » (le code
de d2) pour une autre raison (l'option n'existe pas), et ne prouvait rien sur le comportement. Il juge
désormais ce que l'on a TAPÉ (les valeurs sont celles des saisies, le reste celles de `CONFIG_DEFAUT`) et
les deux phrases imprimées d'avant, mot pour mot ; il passe sur le code de d2 et sur celui de d3.

## Le serveur : `--identite` (8.d3.1, 8.d3.2, 8.d3.3)

Épreuves : `IdentiteImportee`, `OptionIdentiteDeMain`, `ConfigSansIdentiteInchangee` (`tests/test_poste_nu.py`).

| Id | Mutation | Épreuves qui rougissent | 3.14 | 3.14 `-O` | 3.9.6 | 3.9.6 `-O` |
|---|---|---|---|---|---|---|
| M-d3.1a | contrôle des clés **en trop** retiré (`if en_trop:` → `if False:`) | clé en trop (3 épreuves) | rouge | rouge | rouge | rouge |
| M-d3.1b | contrôle des clés **absentes** retiré | clé manquante (1) | rouge | rouge | rouge | rouge |
| M-d3.1c | contrôle « valeur non chaîne » retiré | valeur non chaîne (3) | rouge | rouge | rouge | rouge |
| M-d3.1d | praticien vide admis (`identite_renseignee`) | praticien vide (2) | rouge | rouge | rouge | rouge |
| M-d3.1e | plafond de 64 Kio relevé à 1 Mio | fichier de 65 Kio (2) | rouge | rouge | rouge | rouge |
| M-d3.2a | un refus ne s'arrête pas (la fonction continue avec `identite = None`) | 17 épreuves (la saisie est demandée, `config.json` écrit) | rouge | rouge | rouge | rouge |
| M-d3.2b | `config.json` écrit AVANT le refus | « aucun `config.json` après un refus » (15) | rouge | rouge | rouge | rouge |
| M-d3.3 | le récapitulatif affiche le nom du praticien | sortie capturée sans valeur d'identité (1) | rouge | rouge | rouge | rouge |
| M-d3.3b | le refus d'une clé en trop cite la VALEUR de la clé | refus sans valeur (2) | rouge | rouge | rouge | rouge |
| M-d3.9 | `--identite` admis sans `--config` | `--identite` sans `--config` : code 2 (1) | rouge | rouge | rouge | rouge |
| M-d3.10 | l'identité est SAISIE (`saisir_cabinet`) au lieu d'être importée | import fidèle, saisies jamais demandées (4) | rouge | rouge | rouge | rouge |
| M-d3.11 | le nom d'une clé n'est plus tronqué à 40 caractères dans le refus | nom de clé de 200 caractères (1) | rouge | rouge | rouge | rouge |

## Les fournitures : `assembler` et `identite` (8.d3.4)

Épreuves : `IdentiteDeLAtelier`, `AssemblerLesFournitures`.

| Id | Mutation | Épreuves qui rougissent | 3.14 | 3.14 `-O` | 3.9.6 | 3.9.6 `-O` |
|---|---|---|---|---|---|---|
| M-d3.6 | le logo n'est plus copié | logo livré à `cabinet/<nom>` (1) | rouge | rouge | rouge | rouge |
| M-d3.7 | `assembler` copie tout le cache (`copytree`) | exactement le jeu épinglé (1) | rouge | rouge | rouge | rouge |
| M-d3.8 | l'atelier dans le dépôt n'est plus refusé | code 2 pour atelier et destination dans le dépôt (2) | rouge | rouge | rouge | rouge |
| M-d3.8b | le cache n'est plus vérifié par empreinte avant la copie | cache altéré, absent, fichier en trop (3) | rouge | rouge | rouge | rouge |
| M-d3.8c | le logo n'est plus jugé par `valider_logo` | logo refusé, absent, trop gros, lien (2 échecs, 4 erreurs) | rouge | rouge | rouge | rouge |

## La fabrique : `faire-paquet.sh` (8.d3.4, 8.d3.5)

Épreuves : `PaquetPosteNu` (`tests/test_paquet.py`, 21 épreuves, fausses épingles `exemple.invalid`).
Joué sous 3.14 et 3.9.6 sans `-O`.

| Id | Mutation | Épreuves qui rougissent | 3.14 | 3.9.6 |
|---|---|---|---|---|
| M-d3.4a | `fournitures/` ajouté au paquet **standard**, garde du script EN PLACE | 10 épreuves : le script lui-même refuse et efface (message attendu absent des cas nominaux) | rouge | rouge |
| M-d3.4b | idem, garde du script RETIRÉE : seul le test garde | « le paquet standard ne contient pas `fournitures/` » (2) | rouge | rouge |
| M-d3.4c | `preparer-poste.ps1` absent de l'archive poste nu | 11 épreuves | rouge | rouge |
| M-d3.4d | les fournitures ne sont pas copiées dans l'archive poste nu | 10 épreuves | rouge | rouge |
| M-d3.7b | l'assemblage embarque tout le cache en plus du jeu épinglé | jeu exact de l'archive (1) | rouge | rouge |
| M-d3.12 | un atelier relatif n'est plus résolu depuis le dossier d'appel | atelier relatif (1) | rouge | rouge |
| M-d3.14 | le dossier d'assemblage n'est plus effacé | « aucun dossier d'assemblage ne reste » (1) | rouge | rouge |
| M-d3.15 | l'identité n'est plus jugée avant la fabrication | refus qui ne laissent rien (5 échecs, 1 erreur) | rouge | rouge |
| M-d3.16 | `--poste-nu` et `--atelier` ne vont plus ensemble | combinaisons d'options refusées (5) | rouge | rouge |

## Le poste nu n'est pas une mise à jour (8.d3.5)

Épreuve : `PaquetPosteNu.test_le_poste_nu_n_est_pas_une_mise_a_jour`. La liste blanche de `maj.py` est
la seule barrière (aucune ligne de `maj.py` ne cite `fournitures/` : elles sont refusées parce qu'elles ne
sont pas admises). La mutation consiste donc à les admettre.

| Id | Mutation | 3.14 | 3.14 `-O` | 3.9.6 | 3.9.6 `-O` |
|---|---|---|---|---|---|
| M-d3.13a | `fournitures/` ajouté à `PREFIXES_ADMIS` de `maj.py` | rouge | rouge | rouge | rouge |
| M-d3.13b | `preparer-poste.ps1` ajouté à `FICHIERS_RACINE_ADMIS` | rouge | rouge | rouge | rouge |

## Le script : `preparer-poste.ps1` étapes 4 et 10, garde statique (`PreparationDuPoste`)

Épreuves : la garde dérivée du texte du script, `defauts_de_la_preparation`, jouée par 3 épreuves de
`PreparationDuPoste`, plus la comparaison de la forme du logo avec `serveur.FORME_LOGO_CLIENT`.

| Id | Mutation (sur `preparer-poste.ps1`, fins de ligne CRLF conservées) | 3.14 | 3.14 `-O` | 3.9.6 | 3.9.6 `-O` |
|---|---|---|---|---|---|
| M-d3.5 | étape 4 : le saut est retiré (`if ($identifiantsPoses)` → `if ($false)`) : un `config.json` existant serait réécrit | rouge | rouge | rouge | rouge |
| M-d3.17 | l'import ne passe plus `--identite` (la saisie complète redevient manuelle) | rouge | rouge | rouge | rouge |
| M-d3.18 | le code de sortie de l'import n'est plus jugé | rouge | rouge | rouge | rouge |
| M-d3.19 | le logo est copié hors de `formulaire\images\cabinet` | rouge | rouge | rouge | rouge |
| M-d3.20 | la forme du logo n'est plus jugée (motif `^images/cabinet/` seul) | rouge | rouge | rouge | rouge |
| M-d3.21 | un paramètre `-MotDePasse` apparaît | rouge | rouge | rouge | rouge |
| M-d3.22 | le récapitulatif ne donne plus la commande avec `-Python` | rouge | rouge | rouge | rouge |

## Les lignes Windows (CI)

Les mutations du script qui ne se voient que sous Windows (tout ce que `PosteNuSousWindows` et
`IdentiteDuPosteNuSousWindows` jouent pour de bon) ont été posées ENSEMBLE sur une branche jetable
(`essai-mutation-d3-windows`, poussée, jouée en CI, puis **supprimée** ; jamais fusionnée), à partir du
commit `da050c5`, dont la CI complète est verte (run 50774396528, sept jobs `success`). Run de la
branche mutée : **50774541188**, conclusion `failure` sur les cinq jobs de tests, `lint` et
`scripts-windows` `success`. Lecture sur le job `windows-latest, 3.14` (30 échecs : 25 `FAIL`,
5 `ERROR`), attribution par épreuve :

| Id | Mutation | Épreuves Windows qui rougissent (en plus de la garde statique, rouge sur tous les systèmes) |
|---|---|---|
| W1 (M-d3.5) | le saut de l'étape 4 retiré : `getpass` est lu sans console | `test_un_config_json_qui_porte_un_mot_de_passe_est_conserve_a_l_octet`, et toute la chaîne de `PosteNuSousWindows` (6 épreuves : l'étape 4 ne finit plus) |
| W2 | forme du logo non jugée | `test_un_logo_de_mauvaise_forme_n_est_jamais_copie` (3 formes : `.x.png`, `a b.png`, nom accentué) |
| W3 | `Copy-Item` du logo retiré | `test_le_logo_est_copie_avant_l_import_puis_un_refus_ne_le_retire_pas` (erreur) |
| W4 | le code de sortie de l'import n'est plus jugé | `test_un_mot_de_passe_vide_n_est_pas_un_mot_de_passe` (3 cas : vide, blancs, absent). **Limite relevée** : `test_une_identite_refusee_arrete_tout_avant_la_protection…` ne rougit PAS seule, car `Test-Path config.json` lève ensuite pour la même cause ; la garde de sortie n'est donc prouvée sous Windows que par les mots de passe vides |
| W5 | le récapitulatif sans `-Python "<pythonw>"` | `test_le_recapitulatif_donne_la_commande_exacte_de_l_installateur` |
| W6 | l'étape 5 (`proteger-racine`) neutralisée | `test_config_json_cree_sous_les_droits_herites_est_reserve_apres_l_etape_5` (le nouveau) et `test_les_cles_et_la_configuration_sont_reservees_a_system_et_aux_administrateurs` (3 fichiers) : attribution par l'objet de l'épreuve, voir la réserve ci-dessous |

**Réserve de méthode.** Les six mutations ont été jouées ENSEMBLE (un seul run Windows de ~17 minutes par
interpréteur) : l'attribution ci-dessus se fait par l'objet de chaque épreuve, non par isolement. Les épreuves
de `CertificatSousWindows` (autorité, magasin, dossier `Pour la tablette`, seconde préparation) rougissent
aussi, sans doute par la chaîne cassée de W1 : elles ne sont attribuées à aucune mutation. Chaque mutation a
au moins une épreuve rouge qui la concerne par son objet, sauf la limite de W4 notée ci-dessus.

Sur `ubuntu-24.04, 3.14`, seules les quatre gardes statiques rougissent (4 échecs) : les classes
Windows sont sautées, comme attendu.

**Ce que la CI Windows ne joue pas**, et qu'aucune mutation ne peut donc atteindre : l'appel à
`getpass` avec un praticien devant la console, et la copie du logo par l'étape 4 jusqu'au bout (le bac
du bout en bout a déjà un `config.json` : l'étape 4 y est sautée). Ces deux chemins sont la fiche
`docs/essais/C3-T3d-windows.md` §7 (critère 8.d3.7), à jouer par Baptiste.

## Reprise de l'audit de d3 (21 décembre 2026, constats « moyen » et « faibles »)

Même méthode : copie jetable `git ls-files -z` (dépôt neuf sans origine), témoin vert avant chaque
interpréteur, restauration par `git checkout`, copie propre vérifiée. Épreuves : `IdentiteImportee` et
`IdentiteDeLAtelier` (23), `PaquetPosteNu` (22) pour le nom.

| Id | Mutation | Épreuves qui rougissent | 3.14 | 3.14 `-O` | 3.9.6 | 3.9.6 `-O` |
|---|---|---|---|---|---|---|
| M-a1 | le réencodage de l'identité à la validation retiré (substitut isolé admis) | « substitut isolé » (praticien, nom), refus qui ne demande rien, config existant intact (5) | rouge | rouge | rouge | rouge |
| M-a2 | `config.json` ouvert AVANT l'encodage (retour à `json.dump` sur le fichier) | `test_un_echec_d_encodage_ne_vide_jamais_config_json` (1) | rouge | rouge | rouge | rouge |
| M-a3 | `RecursionError` non interceptée | « imbriqué sans fin », « imbriqué puis fermé », `IdentiteDeLAtelier` (3 erreurs) | **vert** (voir ci-dessous) | **vert** | rouge | rouge |
| M-a4 | la copie du logo suit la chaîne brute | logo de blancs (3 formes, 3 erreurs) | rouge | rouge | rouge | rouge |
| M-a4b | l'identité est copiée AVANT le jugement du logo | refus qui ne laissent rien (6) | rouge | rouge | rouge | rouge |
| M-a5 | le client n'est plus dans le nom du paquet poste nu | `test_le_nom_du_paquet_poste_nu_porte_son_client…` (1) | rouge | — | rouge | — |
| M-a6 | `config.json` REMPLACÉ (`ecrire_atomiquement`) au lieu d'être écrit sur place | `test_un_config_existant_reste_sur_place_et_en_600` (inode, POSIX) (1) ; Windows : voir ci-dessous | rouge | rouge | rouge | rouge |

**M-a3 reste verte sous 3.14, et c'est le fait, pas un oubli :** mesuré, `json.loads` de Python 3.14.3 rend `JSONDecodeError` pour 60 000 `[` et charge sans erreur 30 000
paires `[]`, sans jamais lever `RecursionError` (3.9.6 la lève dans les deux cas) : l'interception n'y est
d'aucun effet. La mutation n'est jouée, et n'a d'effet, que sous 3.9.6 : **c'est le plancher du dépôt**
et la seule version qui montrait l'erreur (audit). Le témoin est vert sous 3.14 et 3.9.6.

**M-a6 sous Windows (ce qui justifie l'écart « écrit sur place »).** Branche jetable
`essai-mutation-d3-reprise` (`ecrire_atomiquement(CONFIG, contenu)` à la place de l'écriture sur place),
poussée, jouée en CI (run 50793035383), puis supprimée. Job `windows-latest, 3.14` : **un seul échec**,
`CertificatSousWindows.test_un_config_json_reserve_le_reste_apres_un_nouveau_config`,
avec le message « droits hérités du dossier parent » : le fichier remplacé n'est plus protégé. Sur
`ubuntu-24.04, 3.14`, le seul échec est `test_un_config_existant_reste_sur_place_et_en_600` (l'inode).
Sur le code corrigé (`4abd722`), le même test Windows est `ok` (run 50793026505).

(Les mutations M-a1 à M-a6 sont celles du correctif ; M-d3.1 à M-d3.22 plus haut restent valables, rejouées
vertes avant ce correctif et après : la suite complète passe.)
