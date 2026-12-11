# Revue C3-T3b — Ce que SYSTEM exécute

**Date :** 2026-12-11  **Verdict :** À LIVRER
**Tests :** exécutés par moi, Python 3.14.3 (Mac) :
- `python3 -m unittest discover -s tests` (arrière-plan) : 1 746 tests, 54 sautés, **1 échec :
  `test_integration.ServeurArret.test_arret_journalise`**, le piège connu (SIGINT ignoré lancé en
  arrière-plan) ; la même suite passe dans `npm test` (voir ci-dessous).
- `npm test` (arrière-plan) : 1 746 tests Python `OK (skipped=54)` puis les 19 suites Node, « Tout est vert ».
- `python3 -O`, moitié `test_[a-l]*` : 615 tests, `OK (skipped=4)`. Moitié `test_[m-z]*` : 1 131 tests, `OK (skipped=50)`
  (soit 1 746 au total, tous verts sous `-O`).
- `python3 -m unittest tests.test_confidentialite_prospect` : 22 tests, `OK`.
- `python3 -m pyflakes serveur tests` : rien. Syntaxe des fichiers touchés relue avec `feature_version=(3, 9)` : OK.
- CI : run 48816083043, sept jobs `success`, sur `957ae96` ; le commit suivant (`f3a8395`)
  ne touche que `docs/` : le code de `HEAD` est celui qui a passé la CI.
  `InstallationSousWindows` : 14 `ok`, `LanceurManuelSousWindows` : 2 `ok` dans chacun des deux jobs
  Windows (lu dans l'audit, vérifié par le statut des jobs).

## Critères d'acceptation

| Critère | Vérifié par | Résultat |
|---|---|---|
| 8.1 Analyseur pur, partout, sans test sauté | `tests.test_installation` joué sur copie `git ls-files -z` : 128 tests, 1 échec attendu (`test_le_depot_lui_meme_est_refuse`, copie sans `.git`) ; sous `-O` idem | OK |
| 8.2 Vecteurs réels | `grep -c icacls tests/test_installation.py` = 30 ; `test_les_vecteurs_viennent_d_un_releve_ci` exige « Exécution 485… » sur chaque vecteur | OK |
| 8.3 Exécution réelle en CI (a à d) | journaux de la CI lus par l'auditeur ; statut des sept jobs relu par moi ; tests présents (l. 2105-2190 de `test_scripts_installation.py`) | OK |
| 8.4 Refus sans trace (5 cas) | tests l. 2262-2319, `exiger_un_refus_sans_trace` (code ≠ 0, fragment, aucune tâche ni règle) | OK |
| 8.5 Mises en échec M1-M12 (+ M13-M23) | `docs/audits/C3-T3b-mises-en-echec.md` ; j'en ai rejoué sept moi-même (voir plus bas) | OK, une survie signalée |
| 8.6 `-Verifier` ne modifie rien | `test_verifier_ne_modifie_rien` compare le SDDL de la racine avant/après | OK |
| 8.7 Plus de clic droit | `grep -ci "clic droit"` = 0 sur `installer-demarrage.ps1` et `LISEZMOI.txt` ; `right-click` = 0 ; « pour tous les utilisateurs » = 2 ; « for all users » = 1 | OK |
| 8.8 Le paquet porte le module | `test_le_module_d_installation_part_dans_le_paquet` + `test_module_d_installation_absent_efface_l_archive` (dans la suite, verts) ; `faire-paquet.sh` l. 145-154 | OK (archive non fabriquée par moi, le test le fait) |
| 8.9 Rien d'autre ne bouge | `git diff --quiet main -- formulaire/ serveur/maj.py serveur/certificat.py serveur/generer_autorite.py` → 0 ; `git diff --numstat main -- serveur/serveur.py` → 11 ajouts, 3 retraits ; `PortabiliteWindows` dans la suite complète, verte | OK |
| 8.10 Suites complètes | voir « Tests » ; CI verte sur trois systèmes et deux Python ; `test_confidentialite_prospect` joué après l'écriture (voir fin de rapport) | OK |
| 8.11 Essai sur VM | à faire par Baptiste, ne conditionne pas la fusion | **Non fait**, conditionne l'envoi au prospect |

## Remarques

### Mineur — Le mordant « IPv6 puis IPv4 » de `port_est_libre` n'existe que sous Windows
**Où :** `serveur/installation.py:504-510` ; `tests/test_installation.py:664-670`.
**Problème :** j'ai remplacé `_liaison_possible(AF_INET6) and _liaison_possible(AF_INET)` par la seule
famille IPv4 dans une copie jetable : **la mutation survit** sur le Mac, sous `python3` comme sous `-O`
(le test ouvre une socket double pile, et l'IPv4 seul se lie quand même grâce à `SO_REUSEADDR`). Seul
`test_un_port_tenu_par_un_autre_programme_est_refuse` (CI Windows) peut la voir, et la mutation M9 du
dossier de mises en échec retire tout le contrôle, pas cette nuance. Le raisonnement du commentaire
(« relevé en CI le 10 décembre ») est bon, mais son garde n'est pas éprouvé par une mutation.
**Attendu :** un test pur qui remplace `socket.socket` par une fausse classe et vérifie que les deux
familles sont essayées, et qu'un refus d'une seule suffit ; ou une ligne dans les mises en échec disant
que cette nuance est jugée par la CI Windows seule, avec le lien.

### Mineur — Le nom `config.json` est recopié dans `installation.py`
**Où :** `serveur/installation.py:408` et `:680`.
**Problème :** le contrat (D-T2, §10) exige que les noms des secrets soient « lus dans `serveur.py`,
jamais recopiés ». `NOM_AUTORITE_CLE` et `cle_privee` le sont, et un test le garde ; `"config.json"`
est écrit deux fois en dur (`serveur.CONFIG` existe, ligne 106 de `serveur.py`, c'est un chemin complet :
`os.path.basename(serveur.CONFIG)` suffirait). Conséquence concrète : aucune aujourd'hui ; si le nom
changeait côté serveur, l'installateur protégerait un fichier qui n'existe plus et laisserait le vrai
(empreinte du mot de passe) lisible par les utilisateurs, sans qu'aucune garde ne rougisse, alors que
`test_les_noms_des_secrets_viennent_du_serveur` donne à croire que tout est dérivé.
**Attendu :** dériver le nom de `serveur.CONFIG`, et ajouter `config.json` au test de dérivation.

### Mineur — Un `icacls` qui expire ou disparaît après le premier effet ne donne pas le retour arrière
**Où :** `serveur/installation.py:777-781` (`lancer(arguments)` non protégé) ; `main`, l. 895-897
(seul `Refus` est attrapé).
**Problème :** `lancer_icacls` peut lever `subprocess.TimeoutExpired` (300 s) ou `FileNotFoundError` ;
dans `proteger_racine` c'est après la première pose de droits. Le module sort alors sur une trace
Python et le script PowerShell affiche « motif ci-dessus » sans le message « les droits ont été modifiés,
voici comment revenir » que les autres refus après effet portent (audit, correction du constat moyen). Cas
rare, mais c'est exactement celui que le message devait couvrir.
**Attendu :** envelopper l'appel du plan : `except (OSError, subprocess.SubprocessError)` → `Refus` avec `retour`.

### Mineur — Le prédicat « lien, jonction ou point de montage » est écrit deux fois
**Où :** `serveur/installation.py:391-393` (`liens_dans_le_chemin`) et `:645-648` (`_a_un_lien`).
**Problème :** deux copies de `stat.S_ISLNK(...) or st_file_attributes & ATTRIBUT_POINT_DE_REPRISE`. Le
dépôt a déjà un cas d'école de ce genre de doublure (la palette) ; l'audit a justement versé un faible sur
la détection de liens (F2 de la feuille de route), qu'il faudra corriger aux deux endroits.
**Attendu :** une seule fonction `_est_un_lien(info)`.

### Mineur — `demarrer-serveur.bat` est fabriqué en LF par le paquet depuis le Mac
**Où :** `demarrer-serveur.bat` (`git ls-files --eol` : `i/lf w/lf attr/text eol=crlf`) ;
`outils/faire-paquet.sh:91` (`cp demarrer-serveur.bat`).
**Problème :** `.gitattributes` veut du CRLF, mais l'arbre de travail du Mac est en LF (le fichier a été
réécrit par un outil) et `faire-paquet.sh` copie l'arbre de travail : le paquet embarquerait ce `.bat` en
LF. Jusqu'ici ce n'était pas grave (une ligne, un petit bloc) ; la tranche y ajoute un `if … ( … )` sur
plusieurs lignes et une pause, et `cmd.exe` n'est pas fiable sur des fins de ligne LF (étiquettes, blocs).
La CI Windows ne le voit pas : elle extrait en CRLF. Le contrôle `PortabiliteWindows` ne regarde que les `.ps1`.
**Attendu :** un test qui lit le `.bat` du paquet fabriqué et exige CRLF (ou une conversion dans
`faire-paquet.sh`), et à mesurer sur la VM de 8.11.

### Mineur — Variable `$python` et paramètre `$Python` confondus en PowerShell
**Où :** `installer-demarrage.ps1:41, 84-94`.
**Problème :** PowerShell ne distingue pas la casse : `$Python` (paramètre) et `$python` (chemin résolu)
sont la même variable. Cela fonctionne (la CI le prouve) parce que l'affectation vient après la lecture,
mais la garde statique et les mutations s'appuient sur cette lecture de travers (`$python = … GetFullPath($Python)`).
Le prochain qui insère un usage entre les deux lignes aura un comportement incompréhensible.
**Attendu :** un commentaire qui le dit, ou un nom de variable distinct (`$cheminPython`) — non urgent.

### Mineur — Écarts au contrat non reportés dans le contrat
**Où :** `docs/contrats/C3-T3.md` §7 D-T2, §4 étape 4.
**Problème :** quatre des écarts déclarés sont justifiés et expliqués dans le code, mais pas dans le
contrat qui fait foi : (1) la remise à zéro **non récursive** de la racine avant `/inheritance:r` (D-T2
dit seulement « jamais sur la racine en récursif ») ; (2) le port jugé en IPv6 puis IPv4 (`controler`) ;
(3) le refus de tout lien dans l'arbre (`proteger_racine`) ; (4) un partage UNC « indéterminé » sous 3.9,
confié à la sonde (`refuser_racine_web`, l. 440-444). Les mises en échec et l'avancement les mentionnent
en partie. Conséquence : le lecteur à froid de C3-T3d lit un contrat qui ne décrit plus le code.
**Attendu :** une phrase par écart dans D-T2 / §4 (comme D-T1, amendé).

### Mineur — README.md et architecture-serveur.md non mis à jour
**Où :** `README.md:133-160` et l. 324-343 (arbre) ; `docs/architecture-serveur.md:175-178`.
**Problème :** l'étape 5 du README (« Install the automatic start ») ne dit rien de ce qui est devenu
bloquant : Python « pour tous les utilisateurs », `-Python`, dossier à la racine d'un disque, droits posés
par l'installateur, commandes à lancer en administrateur avec le `python.exe` contrôlé. Le message de refus
nomme le geste, donc personne n'est bloqué, mais le README est la porte d'entrée publique. L'arbre du README
ne cite pas `installation.py` (il ne cite déjà ni `certificat.py` ni `licence.py` : retard préexistant).
`architecture-serveur.md` dit que le bloc des droits Windows est « partagé avec `maj.py` » ; il l'est
maintenant aussi avec `installation.py`, qui importe aussi `resoudre_dossier_pdf`, `motif_refus_racine_web`,
`forme_comparable`, `chemin_contient`. Le contrat ne listait pas ces fichiers au §5 : c'est donc un oubli du
contrat autant que de l'implémentation.
**Attendu :** un paragraphe dans l'étape 5 du README ; une ligne dans `architecture-serveur.md`.

### Mineur — Quatre messages de commit sans accents
**Où :** `fa03674`, `459a84e`, `5bb4e9c`, `369230d`.
**Problème :** « Pose les droits de ce que SYSTEM execute… », « Remet a zero… », « enchainement »,
« controles ». Contre la règle du dépôt (messages en français, accents compris). Pas bloquant, à reprendre
à la fusion comme prévu.
**Attendu :** reformuler à la fusion (squash ou réécriture avant `main`).

## Jugement des points demandés

- **Remise à zéro non récursive de la racine avant `/inheritance:r`** : justifiée (relevé CI : l'entrée du
  créateur survit à `/inheritance:r`, la relecture refuserait), compatible avec l'esprit de D-T2 (jamais
  récursive), gardée par deux tests purs et par le test 8.3 (c) en CI Windows. Consignée dans la docstring
  de `plan_de_protection` et dans M8 ; pas dans le contrat (voir la remarque).
- **Port libre IPv6 puis IPv4** : justifié par un relevé réel. Voir la remarque sur le test.
- **UNC « indéterminé » sous 3.9** : le compromis est honnête (la sonde sous SYSTEM juge l'accès, le serveur
  refuserait de démarrer si le dossier englobait le cabinet) ; `\\?\Z:\…` y passe aussi, déjà signalé par l'audit.
- **Refus des liens dans l'arbre**, **`OW` non sûr** (cohérent avec la liste fermée de D-T1) : justifiés.
- **Bacs de test à la racine du volume** : conséquence directe du constat élevé, consignée (mises en échec,
  avancement), et un test réel prouve qu'un bac sous le profil est refusé.
- **`demarrer-serveur.bat` qui détecte l'élévation** : prévu par le contrat amendé (§11) ; le faible restant
  (`net session`) est versé à la feuille de route.
- **Extraction `resoudre_dossier_pdf`** : +11 −3, comportement identique, `demarrer()` et l'installateur
  appellent la même fonction, et un test AST le garde. Conforme.
- **Gardes statiques dérivées** : `COMMANDES_A_EFFET` est lue dans le module pour construire `EFFETS_DE_BORD` ;
  un test ajoute une commande fictive pour le prouver. Les noms de secrets sont lus dans `serveur.py`
  (sauf `config.json`, voir plus haut).
- **Critère 8.9** : tenu, vérifié par `git diff`.

## Ce qui est bien fait

- **Le dossier de mises en échec.** Vingt-trois mutations, chacune avec son test nommé, sous `-O`, avec
  témoin, et la survivante M9 reconnue et corrigée au lieu d'être passée sous silence. J'en ai rejoué sept
  (lecteur réseau accepté, chaîne de certificat ignorée, `BU` en contrôle total sur `bilans\`, `cle_privee`
  non lue, `bilans\` sous `serveur\` admis, `DELETE` sur la racine du volume, port IPv4 seul) : six rougissent
  dans les deux modes, le témoin revient à un seul échec attendu. Un exemple à imiter.
- **L'analyseur pur** (`droits_en_trop`, `decouper_sortie_icacls`) : échoue fermé, juge des masques et non des
  noms, testé sur des descripteurs réels dont chacun porte son numéro d'exécution CI, et un test vérifie ce
  commentaire lui-même.
- **L'ordre des effets** est gardé par une garde statique qui mord sur 26 mutations du script (`test_la_garde_des_droits_mord`), et les refus
  précèdent l'arrêt de la tâche en service : le retour arrière du §11 tient.
- **Les exécutions réelles** : classe `InstallationSousWindows` sautée avec un motif qui nomme la variable,
  poste vierge constaté avant d'enregistrer le nettoyage, bac réel fabriqué par `preparer_sandbox`.
- **Les fiches** : FR et EN rédigées ensemble et alignées paragraphe pour paragraphe, avec un test qui interdit
  qu'une fiche fasse lancer un `python` nu en console administrateur.

## Documentation à mettre à jour

- `README.md` : étape 5 (voir la remarque), arbre du dépôt (`installation.py`).
- `docs/architecture-serveur.md` : le bloc des droits Windows et les fonctions importées par `installation.py`.
- `docs/contrats/C3-T3.md` : D-T2 et §4 (les quatre écarts).
- Guides praticien (`LISEZMOI.txt`, `READ-ME-FIRST.txt`, `Mode_emploi.md`, `USER-GUIDE.md`,
  `recette-installation.md`) : à jour et alignés FR/EN. Rien à ajouter.
- `docs/ROADMAP.md` : C3-T3b déjà annoncée « livrée au dépôt » avec ses deux faibles ; la case de C3-T3 reste
  ouverte à bon droit (tranches c à e).
