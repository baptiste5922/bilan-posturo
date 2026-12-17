# Revue C1-T4b — Fiche de mise à niveau à distance du cabinet pilote

**Date :** 2026-12-17  **Verdict :** À CORRIGER
**Objet :** `docs/production/mise-a-niveau-cabinet-01.md` (1 309 lignes, non commitée), contre `main` = `bc0150d` et `d43350a`.
**Tests :** sans objet (document). Le §0.2 a été rejoué dans un bac jetable (`git archive` puis `sh outils/faire-paquet.sh cabinet-01`) : « Archive créée : BilanPosturo-2026-12-17.zip (client : cabinet-01) », les quatre empreintes de la boucle sortent, aucune donnée dans l'archive. Aucun `.ps1`, `.bat`, `serveur.py`, `maj.py` ni `generer_autorite.py` lancé ; aucun fichier de données réelles lu.

Les numéros « L. » sont ceux de la fiche.

## Synthèse

Les commandes, les noms de fichiers, les messages attendus et les renvois de code sont d'une exactitude remarquable : j'ai recoupé environ cent renvois `fichier:ligne` et chaque message cité, et je n'ai trouvé **aucune commande fausse en elle-même**. Les défauts sont ailleurs : deux variables d'état qui ne survivent pas à un changement de console, une affirmation fausse (P13), un retour arrière de niveau 2 qui ne vaut pas pour la variante B, une version de Python à préciser, la vie privée de la séance, et une répétition dont une étape ne peut pas se jouer dans l'ordre écrit. Aucun bloquant, sept majeurs.

## Vérification des renvois et des commandes

| Famille | Résultat |
|---|---|
| `installer-demarrage.ps1` (86-99, 104-131, 138-141, 170, 178-189, 210-216, 224-227, 229-232, 269-277, 294-297, 311, 319-361, 359, 366-379, 385-403) | Tous exacts. Le bloc « Attendu » du `-Verifier` (L. 753-763) est le texte réel. |
| `desinstaller-demarrage.ps1` (30-36, 50-57) | Exacts. |
| `demarrer-serveur.bat` (5-15, 17-28) et `d43350a:demarrer-serveur.bat:6, 8` | Exacts. |
| `serveur/installation.py` (424-425, 445-447, 472-487, 530-533, 568-570, 576-630, 684-698, 727-738, 857-859, 897-911) | Exacts. |
| `serveur/serveur.py` (561-604, 626-634, 957-1014, 3830, 4053-4085, 4099, 4110-4114, 4147, 4162-4164, 4175-4190, 4212-4213, 4249, 2188-2240) | Exacts. L'ordre et le texte des sept invites de `--config` sont ceux du code. |
| `outils/faire-paquet.sh` (2-4, 76-85, 87, 95-119, 133-144, 169-200) | Exacts ; seize pièces, comptées. |
| `d43350a` (`LISEZMOI.txt` 12-13, 19-21, 53-59 ; `index.html` 61, 64-68 ; `serveur.py` 57-64 ; `script.js` 207-219, 770-772, 812-833) et les quatre empreintes | Exacts, empreintes recalculées par `git show d43350a:… | shasum`. |
| `CONSTAT-…-C1-T4a.md` (88-92, 186-195, 200-215), `docs/configuration.md`, `docs/recette-installation.md`, `docs/LISEZMOI.txt`, `docs/mise-a-jour.md`, `docs/essais/C3-T3a-windows.md:67-71`, `tests/test_scripts_installation.py:2105`, `tests/test_schema_client.js:57` | Exacts. |
| Décalages | `d43350a:formulaire/script.js:875` → l'étiquette est à **878** (L. 466) ; `docs/ROADMAP.md:1437-1441` → **1439-1442** (L. 931) ; `:458-464` → 459-464 (L. 1196). Sans conséquence, mais ce sont des numéros qui pourrissent (voir « Passages que d1 rendra faux »). |

## Remarques

### Majeur — M1. La version de Python est ambiguë, et la décision est cachée dans P15
**Où :** L. 47, L. 498-503.
**Problème :** la fiche prescrit « la dernière 3.13, *Windows installer (64-bit)* ». Relevé sur python.org le 17 décembre (outil de lecture de page, à recouper à l'œil) : la **dernière 3.13 est la 3.13.18 (25 octobre 2026), sans installeur Windows** (absente de la page *Windows*, présente dans la table des publications, série marquée « security ») ; la **dernière 3.13 avec installeur est la 3.13.17** (21 octobre), ce que dit aussi `docs/contrats/C3-T3d.md:142-143`. L'opérateur qui part de la page *Downloads > Windows* tombera sur la 3.13.17 ; celui qui part de « la dernière 3.13 » tombera sur une page de sources. Plus gênant : la 3.13.17 est un Python **figé**, qui servira de moteur à une tâche **SYSTEM** exposée sur le réseau du cabinet, alors que le contrat C3-T3d (D-d1) a précisément écarté la 3.13 pour cette raison et retient la 3.14.11. La CI, elle, juge 3.9 et 3.13 sur Windows (`.github/workflows/tests.yml:20-21`) et **jamais la 3.14** : c'est la seule raison de rester en 3.13, et la fiche ne la donne pas.
**Attendu :** nommer la version exacte et son adresse (`python.org/downloads/release/python-31317/`), écrire le compromis (3.13.17 : jugée par la CI Windows, plus de correctif binaire ; 3.14.11 : alignée sur C3-T3d D-d1, jamais exécutée sous Windows en CI), et faire de P15 une **décision de Baptiste avant J**, pas un « vérifier avant J ». Si 3.14, ajouter 3.14 à la matrice Windows avant la répétition. Le dossier devient `Python314` : le bloc de variables (L. 222-223) et le §4 changent.

### Majeur — M2. Deux variables d'état ne survivent pas à un changement de console
**Où :** L. 414 et 585 (`$avant`), L. 675 et 938 (`$cfg`), règle 4 (L. 68) et L. 513.
**Problème :** la règle 4 dit de recoller le bloc de variables dans chaque nouvelle console, mais `$avant` (créée au §2.2) et `$cfg` (créée au §1.7 puis §6) n'y sont pas.
- Le §4 demande explicitement une **nouvelle console admin** (le `PATH` se fige). Si le §5 se poursuit dans cette console, `Compare-Object $avant.Hash …` (L. 585) reçoit `$null` : erreur « Cannot bind argument… » au lieu du silence attendu. Le contrôle « aucune donnée du cabinet touchée », celui qui justifie « Sinon : arrêter, §10b », ne s'exécute pas, ou déclenche une fausse alerte.
- Au §8.5, `$cfg.dossier_pdf` (L. 938) est nul dans toute console ouverte depuis le §6 : `Join-Path $racine $null` échoue. Et on ne peut pas relire `config.json` pour la recréer depuis une console ordinaire : après l'installateur, il n'est plus lisible que par SYSTEM et les administrateurs (le §6 le dit lui-même, L. 620-621).
**Attendu :** rendre ces contrôles sans état. Pour le §5.3, comparer à la **sauvegarde** : `Compare-Object (Get-FileHash ($donnees | % { $_.Replace($racine,$sauvegarde) })).Hash (Get-FileHash $donnees).Hash` (les empreintes de la copie vérifiée au §2.4 sont celles de l'original). Pour le §8.5, poser `$bilans` dans le bloc de variables (relevé au §1.7 / §6, qui lit `$cfg` quand il est encore lisible) ou dire de lancer le §8.5 depuis la console du §6. Le §5.3 bis recalcule `$donnees` (L. 606) mais pas `$avant` : même défaut.

### Majeur — M3. P13 affirme une preuve que le constat de C2-T2 dit ne pas avoir faite
**Où :** L. 45 (P13), L. 927-947 (§8.5).
**Problème :** P13 écrit que, avec le logo par défaut, « la preuve d'inertie de la fiche de secours à 760 px […] est déjà celle de C2-T2 ». `docs/references-visuelles/CONSTAT-2026-11-06-C2-T2.md:97-98` dit le contraire : « **Une autre largeur** (760 px) : l'inertie n'y a pas été rejouée », et la mesure est à 1 280 px seulement (`:94-95`). `docs/production/cabinet-01.md:87-88` demande de la refaire « à cette occasion ». Le §8.5 ne la refait pas : deux exports d'essai sur la tablette ne sont pas une comparaison au pixel contre une référence.
**Attendu :** retirer l'affirmation de P13 ; soit prévoir la preuve à 760 px sur le Mac avant J (le logo par défaut est dans le dépôt, rien ne dépend du cabinet), soit écrire dans P13 qu'elle reste à faire et pourquoi on l'accepte (l'export réel sur la tablette fait foi, à l'œil).

### Majeur — M4. La séance expose l'écran de la praticienne : rien ne le prépare
**Où :** L. 56-62 (règle 2), L. 157-161 et 537 (le courriel), L. 204-207 (§1.0), L. 424 et 1069 (robocopy).
**Problème :** la règle 2 interdit que des données de patient passent à l'écran *de la fiche*, mais le contrôle total d'Assistance rapide montre **tout le bureau**. Trois entrées concrètes : (1) le §0.2 et le §5.1 font ouvrir **sa messagerie** pour télécharger l'archive, sous les yeux de l'aidant ; (2) rien n'invite à fermer ses autres logiciels (dossier patient, agenda, messagerie) ni à couper les notifications avant d'ouvrir la séance ; (3) `robocopy … /NFL /NDL` masque les listes mais **un échec imprimera le chemin du fichier en cause**, c'est-à-dire le nom d'un PDF `Bilan_…_<patient>` quand la copie de `bilans\` bute sur un fichier verrouillé (L. 424, 605, 1069, 1089).
**Attendu :** ajouter un bloc « Avant d'ouvrir la séance » : fermer toute application, désactiver les notifications (Ne pas déranger), fenêtre de navigation privée ou nouveau profil pour la fiche et le téléchargement ; livrer l'archive par un lien court **lu au téléphone** et saisi par elle, pas par courriel. Pour robocopy, `/LOG:` vers un fichier hors de `bilans\` et n'afficher que `$LASTEXITCODE`, ou dire à l'aidant de détourner le regard et à la praticienne de ne rien commenter.

### Majeur — M5. Le retour arrière de niveau 2 est faux pour la variante B
**Où :** L. 594-613 (§5.3 bis), L. 1062-1111 (§10b).
**Problème :** en variante B, `$racine` est repointé sur le dossier neuf `C:\BilanPosturo` et l'ancien dossier reste **intact**. Le §10b joue ensuite `Rename-Item $racine` (retire le *nouveau*) puis `robocopy $sauvegarde $racine` (recrée une **seconde copie** de l'ancien état dans `C:\BilanPosturo`, où le serveur d'août n'a jamais tourné). Le raccourci remis en place (L. 1106) pointe, lui, vers l'ancien dossier : deux dossiers d'installation, deux `bilans\`, et les bilans reçus pendant la période sont copiés dans celui que personne ne lance.
**Attendu :** un paragraphe « variante B » au §10b : désinstaller, vérifier le port, remettre le raccourci, relancer l'ancien dossier tel quel (il est intact), puis copier `C:\BilanPosturo\bilans` (les fichiers absents, avec `/XC /XN /XO`) vers `$ancienne\bilans`. La restauration depuis `$sauvegarde` n'a pas lieu d'être. Ou bien retirer la variante B de la fiche et la traiter comme un arrêt (« refus de la mise à niveau, on déménage l'installation un autre jour »).

### Majeur — M6. Une étape de la répétition (et un raccourci du §1.5) ne se jouent pas dans l'ordre écrit
**Où :** L. 1266-1267 (§12.3), L. 1287 (ligne 8 du tableau), L. 319-320 (§1.5).
**Problème :** « Avant le §4, jouer une fois `-Verifier` avec le Python de profil : il **doit** refuser ». Avant le §4 (et le §5), l'installation de la VM est celle de `d43350a` : ni `installer-demarrage.ps1`, ni `serveur\installation.py` (la fiche le constate elle-même, L. 276-277). Lancé depuis `$extrait`, le script s'arrête sur « config.json introuvable » (`installer-demarrage.ps1:72-74`), avant tout contrôle de Python. La ligne 8 est donc injouable ; il en va de même du §1.5, « le §4 peut se réduire à la vérification, si `-Verifier` l'accepte » : on ne peut pas le savoir avant le §5 et le §6.
**Attendu :** déplacer la ligne 8 après le §6 (`-Python "$env:LOCALAPPDATA\Programs\Python\Python3xx\pythonw.exe"`, que `-Python` accepte tel quel), et au §1.5 : « un Python sous `C:\Program Files` : le §4 se saute, le §7.2 jugera ; un refus ramène au §4 ».

### Majeur — M7. Rien n'empêche la fiche d'être jouée sur un autre code que celui répété
**Où :** L. 99-113 (§0.1), L. 1263 (§12.3) ; contrat `docs/contrats/C3-T3d.md:701-706, 738`.
**Problème :** le contrat C3-T3d écrit que d1 change `demarrer-serveur.bat`, `controler` et l'en-tête de `serveur.py`, qui sont tous traversés par la mise à niveau, et pose la règle « fusionner d1 avant la répétition, ou après la mise à niveau, jamais entre ». La fiche demande de noter « le SHA livré » au §0.1 mais n'a aucune règle de gel : le paquet du jour J est fabriqué depuis `main` du jour J (L. 1263), pas depuis le SHA répété.
**Attendu :** au §0.1, une ligne de gel : « le SHA répété sur la VM est le SHA livré ; entre les deux, seuls des commits sous `docs/production/` sont admis » et, avant le jour J, `git diff <SHA répété> HEAD --stat -- . ':!docs/production'` doit être vide. Le §12.4 gagne une colonne « SHA joué ».

### Mineur — m1. §0.1 : deux contrôles ne prouvent pas ce qu'ils annoncent
**Où :** L. 105-111.
`git status --porcelain # doit être vide` sera faux tant que `BilanPosturo_video*.mp4` traînent dans l'arbre, et n'a aucun effet sur le paquet (fabriqué par `git archive`). Ce qui compte : `git fetch && test "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)"`. Et `gh run list --branch main --limit 1` montre la dernière exécution de la branche, pas celle de `$SHA` : ajouter `--json headSha,status,conclusion` et comparer la tête au SHA.

### Mineur — m2. La séance n'a ni durée annoncée ni prérequis bloquants
**Où :** L. 192, L. 1307 (ligne 28), L. 26-50.
La ligne 28 dit « à reporter dans le §0.4 » ; le §0.4 n'a aucun emplacement de durée. La praticienne ne saura pas combien de temps bloquer. De plus, le tableau P1-P18 ne dit pas lesquels **bloquent** le jour J. Ajouter une colonne « Bloque J ? » (P7, P9, P10, P11, P15, P17 : oui ; P5, P6, P12 : se lèvent en séance).

### Mineur — m3. L'installeur de Python n'est pas authentifié
**Où :** L. 501-503.
Il s'exécute en administrateur et fournit l'interpréteur de SYSTEM. Demander d'ouvrir *Propriétés > Signatures numériques* (éditeur « Python Software Foundation ») ou de comparer le SHA-256 publié sur la page de la version, lu à l'écran par Baptiste.

### Mineur — m4. Assistance rapide : ce que la page de Microsoft permet de trancher
**Où :** L. 33-35, L. 1280-1282.
**P1 est tranché par Microsoft Learn** (`learn.microsoft.com/…/client-tools/quick-assist`, mise à jour 30 septembre 2025) : Assistance rapide est une application Windows ; la version macOS n'existe que « pour les échanges avec le support Microsoft » et « n'est pas disponible en dehors » ; l'aidant doit avoir un compte Microsoft (ou Entra ID). **Un Mac ne peut donc pas aider** ; la VM Windows du §12.2 n'est pas un repli mais la voie. La même page dit que, si les agencements de clavier diffèrent, « ceux du *sharer* sont utilisés » : l'AZERTY du PC fait foi, ce qui rend P2 plausible et justifie la parade (commandes collées depuis la fiche ouverte sur le PC). Elle dit aussi que l'aidant a « les mêmes permissions » que la praticienne et qu'elle doit répondre aux demandes UAC ; elle **ne dit pas** que l'aidant peut *taper dans une fenêtre élevée* (la console admin des §7.2 à §7.5 et §10b). La ligne 3 du §12.4 ne teste que l'écran figé de l'UAC : lui faire aussi taper une commande dans la console admin. P3 laisse en suspens « qui connaît le mot de passe administrateur » ; écrire que **elle seule** le tape (règle 1).

### Mineur — m5. Le redémarrage est « conseillé », il devrait être exigé
**Où :** L. 972-980, L. 90.
Une partie de ce que la fiche promet (« démarre avec le PC, sans session », L. 1006-1007) n'est prouvé que par un redémarrage. D-P7 réserve justement le lendemain. Écrire « exigé avant de quitter », la session fermée, `/sante` vérifié depuis la tablette.

### Mineur — m6. Pas de conduite si la liaison tombe
**Où :** règle 5 (L. 69-71).
Une coupure en plein §5.3, §7.3 ou §10b est réaliste. Écrire : une commande lancée continue sur le PC ; au retour, relire l'état (`Get-ScheduledTask`, dernières lignes de `technique.log`, `$LASTEXITCODE` perdu : relancer `robocopy` et l'installateur, qui sont rejouables, `installer-demarrage.ps1` acceptant son propre serveur sur le port, `serveur/installation.py:558-569`).

### Mineur — m7. Ordre : la fenêtre sans serveur est plus longue que nécessaire
**Où :** L. 73-90.
Le §2.1 coupe le serveur, puis viennent §4 (installation de Python), §5.1-5.2 (téléchargement, empreinte, extraction), qui ne touchent à rien du cabinet. Les jouer **avant** le §2 réduit l'arrêt à §2.3 à §7.3 et fait remonter un problème d'architecture ou d'installeur serveur encore en marche. (Le §4 modifie le `PATH` système, sans effet sur un processus déjà lancé.)

### Mineur — m8. Détails de commandes
- **L. 260** : `Get-ChildItem C:\, $env:USERPROFILE -Recurse -Depth 4` parcourt `C:\Windows` et `C:\Program Files` : plusieurs minutes, séance figée. Cibler `C:\` à profondeur 2, plus le profil.
- **L. 220-221** : `Downloads` du profil est redirigé sous OneDrive si la sauvegarde des dossiers connus est active. Remplacer par `(New-Object -ComObject Shell.Application).NameSpace('shell:Downloads').Self.Path`.
- **L. 725** : le message « certificat.pem et cle.pem introuvable » n'a cette forme que si *les deux* manquent (`serveur.py:4144-4148`).
- **§6** : si `--config` écrit un fichier corrompu (coupure), dire de restaurer `config.json` depuis `$sauvegarde`.
- **§9.2** : ajouter que toute commande qui écrit dans le dossier se lance désormais en console admin avec le chemin complet du Python (`docs/LISEZMOI.txt`, étape 9), ce qui change le geste « mot de passe oublié ».

### Mineur — m9. Lisibilité d'une fiche de 1 309 lignes
**Où :** ensemble.
Au téléphone, l'opérateur cherche *la prochaine commande* et *ce qu'il doit voir*. Il traverse à chaque pas des renvois de code, des justifications et des cas de repli. À condenser sans rien perdre : (1) sortir la table P1-P18 et les renvois `fichier:ligne` dans une annexe, la fiche gardant « Dire / Taper / Attendu / Sinon » ; (2) sortir le §12 (répétition) dans `docs/essais/` : c'est un autre document, qui n'est pas lu le jour J ; (3) sortir §11 (après J) ; (4) mettre le niveau 2 sur une page imprimable à part (il se lit dans le stress) ; (5) les cases « Dire à la praticienne » sont absentes : ajouter les phrases exactes pour les gestes qu'elle fait seule. Ce qui est *déjà* excellent : le tableau « Déroulé du jour J » (L. 75-90) devrait ouvrir la fiche.

## Points à confirmer P1-P18 : ceux que le code tranche ou contredit

| # | État | Preuve |
|---|---|---|
| P1 | **Tranché : non**, un Mac ne peut pas aider | Microsoft Learn, voir m4. Un Windows 11 (ARM) en VM sur le Mac, avec compte Microsoft. |
| P2 | Plausible, parade bonne | « les agencements du *sharer* sont utilisés » (même page). |
| P3 | À compléter | m4 : taper dans la console élevée n'est testé nulle part. |
| P4, P5, P6, P7, P8, P10, P11, P12, P16, P17, P18 | Faits du cabinet ou décisions : le code n'en juge pas. Les renvois qui les entourent sont justes. | |
| P9 | **Prémisse confirmée par le code** ; remède à mesurer | `d43350a:script.js:775-783` : `indexedDB.open("bilan-posturo", 1)` ; `main` : `VERSION_BASE = 2` (`formulaire/script.js:1967, 1980`) → `VersionError`, l'écriture du réglage échoue et affiche le message de `:829`. Le §10b a raison de ne pas se contenter de D-P4. Chrome Android n'offre à ma connaissance pas `showDirectoryPicker` : à relever sur la tablette (P8) avant d'investir dans la consigne. |
| P13 | **Faux** | M3. |
| P14 | Exact | `installer-demarrage.ps1:366-368` (`-Profile Private`). |
| P15 | À trancher | M1. Cohérent avec la CI (3.13), mais « la dernière 3.13 » n'a pas d'installeur. |

## Ce que l'ordre garantit (critère 2)

- **Sauvegarde avant toute modification : oui.** §2 précède §4 à §7 ; §1 est en lecture seule ; l'arrêt du serveur (§2.1) précède la copie et les empreintes (§2.2), donc les empreintes sont celles d'un état stable.
- **Aucune donnée écrasée : oui.** Le paquet ne contient ni `config.json`, ni `*.pem`, ni `autorite.crt`, ni journal (vérifié : 0 occurrence dans la liste de l'archive) ; `robocopy` sans `/MIR` ni `/PURGE` ne supprime rien ; tout fichier de `d43350a` sous `formulaire\` et `serveur\` a son homologue dans `main` (vérifié par `git cat-file -e`, aucun orphelin). `--config` conserve les clés inconnues (`charger_config` fusionne) et n'écrit rien en cas de Ctrl+C.
- **Mot de passe : jamais par l'éditeur.** `getpass` ne renvoie rien, `Get-Credential` masque, `config.json` n'est jamais affiché, les empreintes de fichiers ne révèlent rien. Seule faille : le mot de passe administrateur de P3 (m4).
- **Retour arrière jouable : niveau 1 oui ; niveau 2 oui en variante A** (M5 pour la B). `Rename-Item` puis `robocopy $sauvegarde` remet un dossier qui hérite de `C:\` comme en août ; la désinstallation retire bien les trois tâches (`desinstaller-demarrage.ps1:28-53`) et conserve la règle de pare-feu ; `/XC /XN /XO` ne ramène que les bilans de l'après (je l'ai relu : seuls les fichiers absents de la destination sont copiés). La consigne « ne pas revenir tant que la file n'est pas vide » est juste.
- **Cabinet sans moyen de produire un bilan :** il l'est de §2.1 à §7.3 (m7 pour réduire). La fiche l'écrit et pose la condition « aucun bilan en cours ce jour-là ». À condition que la praticienne ne reçoive personne ce jour-là : ce n'est dit qu'implicitement (L. 190) ; l'écrire.

## Passages que la livraison d1 de C3-T3d rendra faux ou à revérifier

D'après `docs/contrats/C3-T3d.md:154-161, 245-300, 701-706`. Aucun ne casse le fond ; tous trompent l'opérateur ou le relecteur.

| Où dans la fiche | Ce qui change | Effet |
|---|---|---|
| L. 139-141 (§0.2) | `serveur/generer_autorite.py` entre dans `obligatoire` de `faire-paquet.sh` | « seize pièces obligatoires » devient **dix-sept** ; `:169-188` bouge. |
| L. 765-777 (§7.2, tableau des refus) | F2 : un lien ou une jonction dans le chemin de la racine, ancêtres compris, est refusé par `controler_parents_de_la_racine`, donc par `-Verifier` et `proteger-racine` | **Ligne manquante** dans la table (motif : « chemin de Python / de l'application passe par un lien… », nomme le dernier segment du premier lien) ; la fiche présente la table comme exhaustive. Le geste : installer par le chemin réel, à la racine d'un disque. L. 772 (`installation.py:617-630`) bouge. |
| L. 698-699, 871-872 | `demarrer-serveur.bat` juge l'élévation par `whoami /groups` (niveau d'intégrité, `S-1-16-12288`) | Le comportement décrit reste vrai (console ordinaire : démarre ; console admin : exige le chemin complet). **Les renvois `:5-15` et `:17-28` sont à relire** ; la précision L. 871-872 est inchangée. Le texte du bat ne dit plus `net session`. |
| tous les `serveur/serveur.py:NNNN` (L. 165-166, 619-621, 653-670, 699, 712, 724-727, 730, 890-894, 914-915, …) | `serveur.py` insère son dossier en tête de `sys.path` (≤ 6 lignes) avant l'import à la l. 97 ; d3 y ajoutera `--identite` (≤ 70 lignes) | **Tous les numéros de ligne de `serveur.py` décalent** (≥ 6, puis ≥ 76). Les messages restent identiques. |
| tous les `serveur/installation.py:NNN` après 617 (L. 621-622, 804, 810, 1010, 362, 765) | F2 s'insère au début de la fonction de la l. 617 ; d1 ajoute `controler-poste` | Décalage ; les renvois en amont (424-613) sont sûrs. |
| `serveur/maj.py:2492` (L. 668, 818) | `PIECES_INDISPENSABLES` (l. 263-267) gagne deux entrées (≤ 3 lignes) | Décalage de quelques lignes ; aucun effet : les mises à jour restent désactivées (D-P5). |
| L. 99-113, L. 1263 | Le SHA bouge | M7. |
| L. 125 (`sh "$BAC/outils/faire-paquet.sh" cabinet-01`) | d3 touche l'analyse des arguments (`--poste-nu --atelier`) | À rejouer tel quel sur le SHA livré ; le contrat n'annonce pas de rupture, mais la commande de la fiche est la seule garde. |

Recommandation : remplacer dans la fiche les renvois à un numéro de ligne par le nom de la fonction ou la constante (`controler_parents_de_la_racine`, `CONFIG_DEFAUT`, `signaler_refus_racine_web`), qui résistent à d1, d2 et d3, et ne garder le numéro que dans l'annexe revérifiée au gel.

## Ce qui est bien fait

- **Exactitude des citations.** Un opérateur peut s'appuyer sur chaque message, chaque code et chaque « Attendu » : la fiche a été écrite contre le code, pas contre le souvenir. C'est le défaut le plus grave de ce genre de document, et il est absent.
- **La découverte de P9.** Le retour arrière de la tablette ne tient pas avec D-P4 seule ; la fiche ne l'enterre pas, la nomme, cite les lignes de `d43350a`, et refuse de revenir si la file n'est pas vide. C'est le piège IndexedDB que la ROADMAP avait laissé « à évaluer », et il est correctement analysé.
- **L'argument de D-P6** (le favori ne peut pas être posé avant la mise à niveau du PC puisque `index-v1.html` n'existe pas dans `d43350a`) est juste, vérifié par `git ls-tree`, et réinterprète la décision sans la trahir.
- **L'ordre des garde-fous** : variables en bloc, empreintes avant/après des cinq fichiers de données, copie vérifiée (comptage et empreintes), `-Verifier` avant l'installation, `--config` avant l'installateur pour ne pas se heurter aux droits, anciens raccourcis déplacés et non supprimés, sauvegarde qui ne quitte jamais le PC.
- **Le parti de la lecture seule** : `PSObject.Properties.Name` plutôt que d'afficher `config.json`, `Remove-Variable id`, filtre `*Essai*`, `/NFL /NDL`.
- **La règle 5** (toute sortie inattendue arrête la séance) et le tableau « Déroulé du jour J ».
- **Les honnêtetés** : « jamais encore déroulée », P7 qui dit que « chiffre pendant un chiffrement en cours » n'est pas vérifié, la ligne 26 qui annonce « non vérifié à ce jour ».

## Documentation à mettre à jour

- La fiche ne doit pas être commitée tant que M1 à M7 ne sont pas traités ; **elle doit l'être** (et poussée) avant J : la parade de P2 consiste à l'ouvrir « sur le dépôt public » depuis le PC du cabinet (L. 207), ce qui n'est écrit nulle part comme étape. Je n'y ai trouvé aucun terme confidentiel (nom, ville, adresse, courriel du cabinet ou du prospect) ; relancer `tests/test_confidentialite_prospect.py` avant de la commiter, comme l'exige `CLAUDE.md`.
- `docs/ROADMAP.md`, bloc C1-T4b : noter que P9 (consigne de la tablette) a été reformulée en « effacer les données du site » et attend la mesure ; que P13 était fausse.
- `docs/contrats/C3-T3d.md` §11 : y renvoyer la règle de gel de M7.
- `docs/production/cabinet-01.md:84-88` : demande une preuve à 760 px que la fiche n'a pas reprise (M3).

---

**Verdict : À CORRIGER.** Bloquant 0, Majeur 7, Mineur 9 (m1 à m9), Éloge 6.

Les trois plus importantes : **M1** (la version de Python n'est pas nommée et « la dernière 3.13 » n'a plus d'installeur ; décision à prendre avant J), **M2** (`$avant` et `$cfg` se perdent au changement de console : le contrôle « aucune donnée touchée » du §5.3 ne s'exécute pas tel quel) et **M7** (aucune règle de gel du SHA, alors que d1 modifie justement ce que la mise à niveau traverse).
