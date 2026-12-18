# Revue C1-T4b (2) — Fiche de mise à niveau à distance du cabinet pilote, version corrigée

**Date :** 2026-12-18  **Verdict :** JOUABLE EN RÉPÉTITION (un majeur à corriger avant le jour J)
**Objet :** `docs/production/mise-a-niveau-cabinet-01.md` (1 305 lignes, version du 18 décembre, non commitée), contre `main` = `4b3adf1` (CI verte, vérifiée par `gh run list` : conclusion `success`, matrice 3.9 + 3.14), `d43350a`, et les revues `docs/revues/C1-T4b-fiche.md` et `docs/revues/C3-T3d1.md` (dernière section).
**Tests :** document, sans suite à jouer. `python3 -m unittest tests.test_confidentialite_prospect` : **22 tests, OK**. Aucun `.ps1`, `.bat`, `serveur.py`, `maj.py`, `generer_autorite.py` ni `faire-paquet.sh` lancé ; aucun fichier de données réelles lu. Les recoupements se sont faits par lecture du code, `git show d43350a:…`, `shasum` sur les blobs, et la page de la version sur python.org.

## Réponse à la question

**Sur la VM de répétition : oui, telle quelle.** Rien dans la fiche ne peut perdre une donnée sur une VM, et la répétition est précisément le moment où les cas à mesurer (annexe A, « Bloque J ») se lèvent.
**Le jour J : pas encore.** Les 7 majeurs et 9 mineurs de la première revue sont réellement traités (tableau ci-dessous), les écarts de d1 le sont aussi, et chaque commande, paramètre et message recoupés avec le code sont exacts. Il reste **un majeur** qui touche la sécurité des données au moment du retour arrière (§12.3 : un bloc collé d'un trait continue après une erreur et copie la sauvegarde *par-dessus* l'installation neuve) et neuf mineurs. Aucun bloquant.

## 1. Les 7 majeurs et 9 mineurs de la première revue, lus dans le texte

| Remarque | Traitement dans le texte | Résultat |
|---|---|---|
| M1 version de Python | §3 : « Python 3.14.11 pour tous », adresse de la page, installeur `python-3.14.11-amd64.exe`, signature Authenticode et SHA-256 comparé à la page ; la CI joue 3.9 + 3.14 (`tests.yml:24`, `d13280e`). Page python.org lue : l'installeur 64 bits y est « Recommended », la colonne s'appelle **« SHA-256 checksum »** (pas de MD5 : `Get-FileHash` par défaut convient), ARM64 « Experimental ». P15 est « Bloque J » et se lève au B-9. | Traité |
| M2 variables d'état | `$avant` supprimée ; §5.3 compare à la **sauvegarde** (`$copies`) ; `$bilans` et `$retire` sont dans le bloc ; `$cfg` ne vit plus que dans la console où il est lu (§1.8, §7) ; règle 4 : « Aucun contrôle ne dépend d'une variable calculée dans une autre console ». `grep` : plus aucun `$avant`. Un `$racine` périmé se voit : `Test-Path $donnees` (§1.9) rend `False`. | Traité |
| M3 P13 | P13 corrigée (« n'a jamais été faite à 760 px ») ; §0.4 la fait **sur le Mac avant la répétition**, « Bloque J ». | Traité (voir le jugement §4, et m5) |
| M4 vie privée | §1.1 : logiciels fermés, *Ne pas déranger*, InPrivate ; lien lu au téléphone au lieu du courriel ; `robocopy` écrit dans `$journalCopie`, jamais à l'écran (règle 2). Vérifié : avec `/LOG+` et sans `/TEE`, rien ne sort sur la console. | Traité (reste m2) |
| M5 variante B | §12.4 réécrit : désinstaller, copier les bilans de l'après vers `$ancienne\<bilans>` avec `/XC /XN /XO`, renommer la racine neuve, relancer l'ancien dossier, **sans restaurer la sauvegarde**. Logique relue : juste. | Traité |
| M6 ligne 8 et §1.5 | Le `-Verifier` avec le Python de profil passe **après le §8.2** (B.3, B-18) ; §1.5/§1.6 : « le §3 se saute, le §8.2 jugera, et un refus y ramène au §3 ». | Traité |
| M7 gel | §0.1 : même SHA, étiquette légère, `git diff --stat candidat-cabinet-01 origin/main -- . ':(exclude)docs'` vide, CI lue par `headSha` ; B.4 a la colonne « SHA joué ». | Traité |
| m1 à m9 | m1 (contrôles §0.1) ✓ ; m2 (durée §0.5, colonne « Bloque J ») ✓ ; m3 (authenticité de l'installeur) ✓ ; m4 (P1 tranché, B-3 tape dans la console admin, règle 1) ✓ ; m5 (redémarrage « exigé », §10.7) ✓ ; m6 (règle 6, B-31) ✓ ; m7 (§3 et §4 avant l'arrêt) ✓ ; m8 (`-Depth 2` sur `C:\`, `shell:Downloads`, « ou un seul des deux noms », restauration de `config.json`, console admin au §11.2) ✓ ; m9 (lisibilité) : partiel, le fond est mieux (Déroulé en tête, « Dire : », page 12 « à imprimer », renvois par nom de fonction), la répétition reste dans le même fichier (annexe B). | Traités |

## 2. Les écarts dus à d1

| Écart | Dans la fiche | Résultat |
|---|---|---|
| 17 pièces | §0.2 : « dix-sept pièces obligatoires », `generer_autorite.py` nommé. Je compte 17 entrées dans `obligatoire` de `faire-paquet.sh`. | Exact |
| Refus F2 | §8.2, table : ligne « Le dossier de l'application passe par un lien ou une jonction (<dernier segment>) », juge `controler_parents_de_la_racine`, geste « variante B ». Texte identique à `installation.py` (`raise Refus("Le dossier de l'application passe par un lien…`), ordre de la table identique à celui de `controler` (config, Python, parents, racine web, lecteur, port). §1.4 et P4 le citent aussi. | Exact |
| Mécanique de F1 | §8.1 : « niveau d'intégrité du jeton (`whoami /groups`, depuis d1) » ; `demarrer-serveur.bat` cherche bien `S-1-16-12288`/`16384`. Plus aucun `net session` dans la fiche. | Exact |
| Python 3.14.11 | §1.2 (`Python314`), §3, §11.2, §13.3 ; plus aucune « 3.13 » dans la fiche. | Exact (sauf ARM64, m4) |
| Windows PowerShell 5.1 | Conventions + garde `$PSVersionTable.PSVersion.Major -ne 5` dans le bloc (B-5 la rejoue sous 7). | Exact |
| Renvois par numéro de ligne | Supprimés (sauf `d43350a:`, qui ne bouge plus). `grep` : un seul restant, `d43350a:demarrer-serveur.bat:8`, ligne exacte. | Exact |

## 3. Recoupement avec le code

Exacts, vérifiés à la source : les quatre empreintes de `d43350a` (recalculées par `git show … | shasum`) ; la sortie de `-Verifier` (« Application / Python / Port / Client de mise a jour », « Contrôles préalables : acceptés. », « Chiffrement : … (volume C:) », « Verification seulement… ») ; les 13 refus de `installation.py` et les 6 messages de `installer-demarrage.ps1` cités ; les messages d'installation (« Droits du dossier de l'application posés et relus (N opérations). », sonde, deux tâches, pare-feu, « Le serveur répond à /sante… », « Le serveur ecoute sur le port… ») ; les messages de `desinstaller-demarrage.ps1` (« Mise a jour automatique retiree. », « Demarrage automatique retire. », pare-feu conservé) ; les sept invites de `--config` et ses refus (`serveur.py`, `definir_mot_de_passe`/`saisir_cabinet`) ; `charger_config` conserve les clés inconnues et complète des défauts ; `licence_mode` et `mise_a_jour` absents des défauts (vérifié) ; la sortie de `demarrer` ; les refus de démarrage ; « Refus de démarrer : {} introuvable. » avec « et » ; les paramètres `-Python`, `-Verifier`, `-DerogationChiffrement` ; le contenu du paquet (liste du §4 = ce que copie `faire-paquet.sh`, aucun nom de fichier non ASCII, aucun `export-ignore`) ; SAN `localhost` du certificat (`generer_autorite.py:151`) ; `d43350a` n'importe que la bibliothèque standard (donc P19 est un risque faible, avec repli `$ancienPython`) ; les 34 lignes de B.4 et leurs renvois B-n depuis l'annexe A ; tous les `§x.y` cités existent.
Syntaxe PowerShell relue ligne à ligne (interpolations `"$telech\$paquet-extrait"`, `"/LOG+:$journalCopie"`, tableaux passés à `robocopy`, `Compare-Object` sur `.Hash`) : pas d'erreur trouvée.

## 4. Les trois choix du rédacteur

- **Référence « avant » = `script.js` de `715c0b1`. Acceptable.** `715c0b1` est le parent immédiat de C2-T2 (`075d754`) : c'est la référence même que le constat C2-T2 avait prise, et ce `script.js` contient `demarrerApplication` et `btn-reessayer`, donc il tourne avec la coquille et le moteur du candidat. Ce n'est pas `d43350a`, mais la chaîne tient : C1-T4a a mesuré `d43350a` ↔ moteur **à 760 px** (toutes les pages identiques sauf la planche des empreintes, variante non élucidée), et §0.4 mesure ce moteur ↔ candidat à 760 px. Réserve : la comparaison par ensembles à trois exports peut échouer sans cause (la page 5 à 760 px a deux variantes connues, A et B) : voir m5.
- **Étiquette légère `candidat-cabinet-01`. Le bon choix.** `git rev-parse` rend directement le SHA du commit, et la garde de confidentialité ne lit pas les messages d'étiquettes annotées, donc l'absence de message est un avantage, non un défaut. Une étiquette légère se déplace sans trace ; la parade existe : le SHA est reporté dans la fiche et dans B.4, et le contrôle du matin du jour J compare `git rev-parse` à ce SHA.
- **Archive fabriquée une seule fois. Le bon choix.** Elle fait de la répétition un essai du fichier exact du jour J, et son SHA-256 est contrôlé à l'arrivée (§4, `-eq $empreinteZip`). Elle a pour limite que la répétition ne teste pas un second téléchargement depuis un autre réseau ; c'est inévitable et sans conséquence tant que l'empreinte est comparée.

## 5. Ce qui pourrait faire perdre des données : l'ordre

- **Sauvegarde avant toute modification : oui.** §2 (tablette) → §3-§4 (aucun effet sur le cabinet) → §5.1 arrêt → §5.2 copie → §5.3 comptes et empreintes → seulement ensuite §6. Les 5 fichiers de données sont comparés à la copie après la pose (§6.1) ; `robocopy` sans `/MIR` ni `/PURGE` ne supprime rien ; `--config` précède l'installateur.
- **Retour arrière, niveau 2, variante A** : restauration par `robocopy` de la sauvegarde vers un dossier neuf, bilans de l'après copiés avec `/XC /XN /XO`. Juste, **sauf** l'enchaînement non gardé de M1 ci-dessous. **Variante B** : l'ancien dossier n'a jamais été touché ; correct.
- **Retour arrière, tablette** : file écoulée avant de revenir (IndexedDB v2 → `d43350a` en v1), effacement des données du site mesuré en répétition (B-26, B-27) ; sans conséquence sur les bilans (le PDF tombe dans les téléchargements si le dossier ne s'enregistre plus).
- **Vie privée** : bien traitée (règle 2, §1.1, `$journalCopie`, `Remove-Variable id`, `PSObject.Properties.Name` au lieu d'afficher `config.json`) ; deux trous résiduels en m2.

## 6. Constats

### Bloquant

Aucun.

### Majeur

**M1. §12.3 : un bloc collé d'un trait continue après une erreur et copie la sauvegarde par-dessus l'installation neuve.**
**Où :** §12.3, bloc `Set-Location C:\ … Rename-Item -Path $racine -NewName … robocopy $sauvegarde $racine /E …`, puis la note « `Rename-Item` échoue si une fenêtre (Explorateur, console) est ouverte dans le dossier : la fermer ».
**Problème :** dans Windows PowerShell 5.1, `Rename-Item` sur un dossier tenu ouvert signale une erreur **non terminante** : la ligne suivante s'exécute. Le bloc est présenté d'un seul tenant et se colle d'un seul tenant (règle 4 : on colle des blocs). `robocopy $sauvegarde $racine /E` copie alors la sauvegarde **dans l'installation neuve**, encore en place : `config.json` d'août écrase le nouveau (le bloc `cabinet` saisi au §7 est perdu), `journal.log` d'août (plus ancien, `robocopy` copie aussi les plus anciens, sans `/XO`) écrase celui de la période, `serveur.py` d'août se mêle aux modules neufs. Le `robocopy` suivant (`$retire`) échoue faute de dossier. Le message qui explique l'échec du `Rename-Item` est lu **après** ce dégât. Même défaut, de moindre portée, à deux endroits : §6.2 (`Test-Path $racine # doit rendre False`, simple commentaire, puis `robocopy` quoi qu'il rende) et §12.4 (`desinstaller-demarrage.ps1` sans contrôle de son code avant de copier et de renommer).
**Attendu :** poser `$ErrorActionPreference = "Stop"` en tête des blocs de retour arrière (§12.3, §12.4) et du §6.2, **et** scinder §12.3 en deux paquets : (1) désinstaller, port libre, `Rename-Item` ; « s'arrêter ici si `Rename-Item` a rendu une erreur » ; (2) `robocopy`. Pour §6.2, remplacer le commentaire par `if (Test-Path $racine) { throw "C:\BilanPosturo existe déjà : arrêter." }`. La règle 5 (« toute sortie inattendue arrête la séance ») ne protège pas ici : le bloc a fini de s'exécuter avant qu'on puisse la lire.

### Mineur

**m1. §8.5 n'est pas jouable depuis une console neuve.**
**Où :** §8.5, bloc `Get-Content … Stop-ScheduledTask … .\demarrer-serveur.bat $python`, et §10.7 (« Sinon : elle ouvre sa session, nouvelle séance, §8.5 »).
**Problème :** une console admin neuve s'ouvre dans `C:\Windows\system32` ; le bloc de variables ne fait pas de `Set-Location`. `.\demarrer-serveur.bat` échoue (« n'est pas reconnu »), au pire moment (le serveur ne répond pas).
**Attendu :** `Set-Location $racine` en première ligne du bloc, comme au §8.1 et au §8.2.

**m2. Vie privée : deux trous restent dans une séance qui montre tout le bureau.**
**Où :** §1.4 (`Get-ChildItem ([Environment]::GetFolderPath("Startup")), ([Environment]::GetFolderPath("Desktop")) -Filter *.lnk`), §1.1, règle 2.
**Problème :** la commande liste **tous** les raccourcis du Bureau et leur cible : un raccourci vers un dossier ou un PDF de patient s'affiche à l'écran de l'aidant. Et rien ne demande de masquer les icônes du Bureau ni d'interdire à Baptiste toute capture ou enregistrement de la séance (la règle 2 interdit l'affichage de données par la fiche, pas la capture de ce que montre le bureau).
**Attendu :** filtrer la sortie (`Where-Object { $_.Arguments -match 'demarrer-serveur' -or $cible -match 'demarrer-serveur' }`) ou ne lister que `Startup` plus `*serveur*.lnk` du Bureau ; au §1.1, « clic droit sur le Bureau, Affichage, décocher *Afficher les icônes du Bureau* » ; ajouter à la règle 2 : « ni capture ni enregistrement de la séance, côté aidant ».

**m3. B-3 est bloquant sans plan B.**
**Où :** annexe A, P3 (« Que l'aidant puisse taper dans une console élevée n'est dit nulle part », « Bloque J : oui »), B.4 ligne 3, §1.1.
**Problème :** tout le §1.11, §8.2 à §8.5 et §12 se tapent dans une console administrateur. Si l'aidant ne peut pas frapper dans une fenêtre de niveau d'intégrité supérieur à celui d'Assistance rapide, la procédure entière tombe, et la fiche ne dit ni quoi essayer (la praticienne lance *Assistance rapide* elle-même en administrateur), ni quoi décider si cela échoue (pas de jour J à distance).
**Attendu :** une ligne dans P3 et au §1.1 : « si la commande tapée par l'aidant ne s'exécute pas dans la console admin : fermer la séance, relancer *Assistance rapide* en *Exécuter en tant qu'administrateur*, refaire B-3 ; sinon pas de jour J à distance ».

**m4. ARM64 : le chemin de Python n'est probablement pas `Python314`.**
**Où :** §1.2 (`$python`, `$pythonw`), §3 point 4, B.1 point 1 (« Sur un Mac Apple Silicon, la VM est ARM64 »).
**Problème :** l'installeur ARM64 de python.org (« Experimental » sur la page de la 3.14.11) pose en général `…\Python314-arm64`. La répétition se jouera sur une VM ARM64 : `& $python --version` échoue, et la consigne « si Python n'est pas sous `C:\Program Files`, arrêter » ne s'applique pas (il y est), si bien que l'opérateur ne sait pas s'il doit s'arrêter.
**Attendu :** soit prescrire l'installeur **amd64** sur la VM ARM64 (Windows 11 ARM l'exécute, le chemin reste `Python314`, et c'est ce que le PC du cabinet aura), soit écrire « ARM64 : adapter `$python` et `$pythonw` au dossier relevé par `Get-ChildItem "C:\Program Files\Python3*"` puis recoller le bloc ».

**m5. §0.4 : le critère d'arrêt peut échouer sans cause, et ne dit pas combien d'exports.**
**Où :** §0.4, « trois exports entrelacés de chaque côté » et « Ensembles différents : pas de jour J avant d'en connaître la cause ».
**Problème :** la page 5 à 760 px a deux variantes connues (A et B) dont la cause n'est pas élucidée (C1-T4a ; C2-T2 §5). Avec trois exports par côté, une variante peut manquer d'un côté et pas de l'autre : l'opérateur verra des ensembles « différents », sans que ce soit un écart de `script.js`, et sera bloqué un jour J.
**Attendu :** au moins six exports par côté, et une règle écrite : les ensembles sont égaux si, par page, chaque empreinte observée appartient à `{A, B}` connues, **et** les pages 1 et 2 n'en ont qu'une chacune. Tout autre écart est le seul qui arrête.

**m6. La sauvegarde reste lisible de tout compte local pendant qu'on durcit l'installation.**
**Où :** §5.2 (« garde les droits hérités de `C:\` »), §8.3, §13.5.
**Problème :** `C:\BilanPosturo-sauvegarde-d43350a-<jour>` contient `config.json`, `cle.pem`, `autorite-cle.pem`, journaux et PDF, avec les droits de `C:\`. L'installateur ferme `C:\BilanPosturo` et laisse cette copie ouverte pendant la semaine d'observation : l'exposition du poste d'août revient, sans que la fiche le dise (elle dit seulement qu'elle « ne quitte jamais le PC »). Disque chiffré : le risque est celui d'un compte local ordinaire, pas d'un vol.
**Attendu :** après le §5.3, `icacls $sauvegarde /inheritance:r /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F"` (SYSTEM et Administrateurs, lisibles par la console admin qui restaure), ou à défaut écrire le constat dans le §13.5 et en tenir compte dans la décision de suppression.

**m7. §13.1 : le correctif d'urgence de la semaine part de la mauvaise base.**
**Où :** §13.1 (« `maintenance-cabinet-01` et `production-cabinet-01` restent sur `d43350a` »), et `CLAUDE.md` (« un correctif d'urgence part de `maintenance-cabinet-01`, jamais de `main` »).
**Problème :** pendant la semaine, c'est le candidat qui tourne au cabinet. Un défaut du candidat corrigé depuis `maintenance-cabinet-01` (= `d43350a`) produirait un paquet qui revient en arrière de quatre mois, et corrigé depuis `main` embarquerait d2 et d3 que la fiche autorise justement à fusionner.
**Attendu :** une ligne au §13.1 : « pendant la semaine, un correctif part de `candidat-cabinet-01`, sur une branche jetable ; la répétition et le SHA joué sont à refaire ».

**m8. La durée annoncée à la praticienne sera trop courte si ses bilans sont nombreux.**
**Où :** §0.5 (« durée mesurée à la répétition, ligne B-30 plus une heure »), B.1 point 6 (« trois bilans fictifs »).
**Problème :** la copie du §5.2 et la copie éventuelle du §12.3 dépendent de la taille réelle de `bilans\` (un bilan par patient depuis août). La VM en contient trois : B-30 mesure un `robocopy` de quelques secondes.
**Attendu :** relever la taille de `bilans\` avant le jour J (la praticienne la lit dans Propriétés, ou le §1.7 la donne) et la reporter en B-29/B-30 ; ajouter le temps de copie extrapolé à la durée annoncée.

**m9. Gel : le SHA n'est pas « en tête » et la garde fait du bruit sur `CLAUDE.md`.**
**Où :** en-tête de la fiche, §0.1.
**Problème :** la ROADMAP (précisions du 17 décembre) dit « le SHA, nommé **en tête de la fiche** » ; il n'est qu'au §0.1. Ensuite `git diff --stat candidat-cabinet-01 origin/main -- . ':(exclude)docs'` rend aussi `CLAUDE.md` et `README.md` (documentation, hors `docs/`) : le matin du jour J, une clôture de session qui a retouché `CLAUDE.md` produit un faux « code a bougé ». Enfin le paquet se fabrique depuis le **nom** de l'étiquette (§0.2) : une étiquette déplacée en silence entre deux fabrications donnerait une autre archive ; l'empreinte du zip la détecterait, pas la commande.
**Attendu :** répéter le SHA candidat dans l'en-tête ; exclure `CLAUDE.md` et `README.md` de la garde (ou écrire qu'un écart sur ces deux fichiers est admis) ; dans §0.2, `git archive --format=tar "$(git rev-parse candidat-cabinet-01)"` après avoir comparé au SHA noté.

## 7. Ce qui est bien fait

- **Le texte est exact.** Même après la réécriture complète, chaque message cité existe dans le code à la lettre : c'est ce qui rend la fiche jouable par téléphone.
- **Les variables sans état et les contrôles à la source** (§5.3 compare à la sauvegarde, §1.9 qui fait échouer un `$racine` périmé de lui-même) corrigent le défaut le plus insidieux de la première version.
- **`$journalCopie`** : le seul moyen pour qu'un échec de `robocopy` n'écrive pas le nom d'un patient à l'écran de l'aidant ; et la fiche l'applique aussi à la sauvegarde et au retour arrière.
- **L'archive unique, l'étiquette légère, la colonne « SHA joué »** : le gel de M7 est mécanique, avec des commandes et un critère lu dans une sortie JSON, pas dans un code de retour.
- **Annexe A avec « Bloque J »**, B.4 numéroté et renvoyé depuis A (B-9, B-17, B-26…) : on sait quels points arrêtent le jour J et par quelle ligne on les lève.
- **Le §12 « page à imprimer »** et la règle 6 (si la liaison tombe) : la conduite à tenir est écrite pour le moment où on ne lit plus.
- **La vérification de P15 contre la page réelle** (SHA-256 publié, ARM64 expérimental) : ce que la première revue n'avait pu établir est devenu un fait.
- **Les honnêtetés** : « non vérifié à ce jour » (B-28), « Jamais encore déroulée », P3 qui dit ce qu'on ne sait pas.

## 8. Documentation à mettre à jour

- **La fiche** : M1 et m1 avant le jour J ; m2, m3, m4 avant la répétition (ils changent ce qu'on y mesure) ; le reste peut attendre ses résultats.
- **`docs/ROADMAP.md`, bloc C1-T4b** : noter l'étiquette `candidat-cabinet-01` et la règle de gel déjà écrite dans la fiche ; que D-P6 se lit comme la fiche le dit (favori posé **après** le nouveau serveur, avant le premier bilan réel, parce que `index-v1.html` n'existe pas dans `d43350a`) ; que P13 est devenue une preuve à faire (§0.4).
- **`docs/production/cabinet-01.md:84-88`** demande la preuve d'inertie à 760 px « à cette occasion » : renvoyer au §0.4 et au constat qui la consignera.
- **`docs/contrats/C3-T3d.md` §11** : y renvoyer la règle de gel du §0.1 (déjà notée par la revue de d1).
- Avant de **commiter** la fiche : `tests.test_confidentialite_prospect` est vert (22 tests) ; le rejouer sur le contenu final, avant tout commit (`CLAUDE.md`).

---

**Verdict : JOUABLE EN RÉPÉTITION.** Bloquant 0, Majeur 1, Mineur 9, Éloge 8.

La plus importante : **M1** — le bloc de retour arrière du §12.3 ne s'arrête pas sur l'échec de `Rename-Item` et, collé d'un trait, copie la sauvegarde d'août par-dessus l'installation neuve (`config.json` et `journal.log` de la période écrasés) ; une ligne `$ErrorActionPreference = "Stop"` et deux paquets distincts suffisent, mais c'est à corriger avant le jour J.
