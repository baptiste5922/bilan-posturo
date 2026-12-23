# Contrat C3-T3e — Le geste unique

**Chantier :** C3  **Effort estimé :** L au total, **découpé en trois livraisons** : e1 (M), e2 (M), e3 (S)  **Date :** 2026-12-21
**Process :** Complet, pour chacune (écrit sur le poste d'un client)
**Décisions bloquantes :** aucune pour écrire, auditer et relire le code. **Deux bloquent l'envoi au prospect**, et reviennent à Baptiste : R1 et R2 ci-dessous.
**Gel :** rien ne se fusionne dans `main` avant la mise à niveau du pilote (vers le 26 décembre 2026).

> **Découpage.** Références vérifiées sur `169f305` (`c3-t3d3-identite`). Ordre de fusion, après le
> jour J : d2, d3, puis e1, e2. e3 ne dépend que de d2 et d3 : elle peut passer avant e1.
>
> | Livraison | Livre | Effort | La CI Windows prouve | Seule la VM prouve |
> |---|---|---|---|---|
> | **e1 — Un double-clic** | `Installer.cmd`, `installer-poste.ps1`, déblocage, enchaînement, journal, reprise après interruption, adresse affichée | M | L'enchaînement jusqu'à `/sante`, un chemin à caractères spéciaux, le journal sans donnée, la reprise après un processus tué | Le double-clic, l'invite UAC, SmartScreen et Smart App Control, la saisie, Ctrl+C, la durée |
> | **e2 — Le retour** | `Desinstaller.cmd`, `desinstaller-poste.ps1`, annulation d'une première installation qui échoue | M | Le retrait complet, `bilans\` et `dossier_pdf` externe intacts, l'annulation, le cabinet en service jamais défait | Le double-clic, la croix de la fenêtre, la réinstallation avec une vraie tablette |
> | **e3 — Clés et licences** | Fenêtre des clés fermée, `TIERS.md` complet | S | Les droits à la naissance et entre chaque opération | Rien |
>
> **C3-T3e est livrée** quand les trois sont fusionnées. **Aucun paquet ne part au prospect** avant les
> trois, la fiche VM (8.e1.9, 8.e2.7) et les essais déjà dus : 8.11 de C3-T3b, 8.d2.8, 8.d3.7.

## Décisions prises en l'absence de Baptiste (21 décembre 2026)

Chacune est la voie la plus prudente et la plus réversible. Toutes se rouvrent sans perte avant la fusion.

| N° | Décision | Alternatives écartées |
|---|---|---|
| **A1** | **Les reliquats forment une livraison à part (e3).** Elle touche `installation.py`, que le pilote exécute aussi ; e1 et e2 n'y touchent pas. | Les fondre dans e1 : un audit plus large, et un retour arrière qui emporterait le lanceur. |
| **A2** | **Le journal n'écrit que des faits d'une liste fermée** ; il ne copie ni ne filtre la sortie des scripts. | `Start-Transcript` puis filtrage : un motif oublié et l'adresse part au support. |
| **A3** | **« Propre ou reprenable »** : une interruption brutale laisse un état que le lancement suivant **termine**. En e2, une première installation qui **échoue** est annulée (tâches, pare-feu, magasin). Un cabinet déjà en service n'est jamais défait. | « Défaire avant tout » au lancement suivant (`C3-T3.md` §7) : inutile, chaque étape se rejoue sans dommage, et cela ferait retaper ce qui est acquis. |
| **A4** | **La désinstallation conserve tout le dossier de l'application**, clés et autorité comprises, et dit ce qui reste. | Proposer l'effacement : irréversible, et le dossier porte des données de santé. |
| **A5** | **La dérogation BitLocker n'est pas proposée par le double-clic.** Elle garde son paramètre, en console administrateur. | Une question à l'écran : on répondrait « oui » sans lire, et C4-T6 perdrait son sens. |
| **A6** | **Le dossier doit être à la racine d'un disque**, refus avant tout effet. L'opérateur extrait vers `C:\`. | Copier le paquet vers `C:\BilanPosturo` : plus confortable, mais un second emplacement à juger. À rouvrir si la VM montre que l'extraction coince. |
| **A7** | **`installer-poste.ps1`** et non `installer.ps1` (nom de `C3-T3.md` D1). L'Explorateur masque les extensions : `Installer` et `installer` seraient indiscernables. | Garder le nom. |
| **A8** | **Pas de QR code** (§7). | Un encodeur en Python pur. |

**Ce qui doit revenir à Baptiste :**

- **R1 — Si Windows bloque le paquet non signé (coût).** *Smart App Control*, en mode actif, bloque le code
  inconnu et non signé, sauf avis favorable du service de Microsoft
  ([documentation](https://learn.microsoft.com/en-us/windows/apps/develop/smart-app-control/overview)).
  Sont exposés `Installer.cmd`, les `.ps1` et, à vérifier, les modules `.pyd` des roues. La VM le mesure (8.e1.9).
  Si cela bloque : payer une signature de code (D1 (b)), ou demander au client de désactiver cette
  protection. **Ne jamais le lui demander sans décision explicite.**
- **R2 — Conditions de redistribution du Python embarqué (juridique).** e3 recopie dans `TIERS.md` ce que
  disent les licences des archives. La portée de clauses propres aux binaires Windows (bibliothèques
  d'exécution Microsoft) se demande au conseil, avec les questions de `docs/juridique/`.
- **R3 — Usage de l'autorité (irréversible chez un client).** L'autorité n'a pas d'`extendedKeyUsage`
  (observation 2 de l'audit de d2). La restreindre à `serverAuth` se décide après 8.d2.8 et **avant la
  première tablette d'un client** : ensuite, il faudrait y réinstaller l'autorité. Hors de ce contrat.

---

## 1. Objectif

Aujourd'hui, installer un poste nu demande une console administrateur, deux scripts, une commande à
recopier et `Unblock-File` à la main. Après e1, l'opérateur double-clique sur `Installer.cmd`, accepte
l'invite de Windows, répond aux questions et lit l'adresse à ouvrir sur la tablette. Après e2, un second
double-clic retire du PC tout ce que l'installation y a posé, sans toucher à un bilan. Après e3, aucune clé
privée n'est lisible par un compte ordinaire, même un instant.

## 2. Pourquoi

- **Le premier prospect s'installe à distance.** Critères de la feuille de route (C3-T3) : moins de
  20 minutes, aucune ligne de commande, aucune manipulation de certificat, une interruption qui laisse une
  machine propre. Chaque commande dictée au téléphone est une erreur possible.
- **Le support est à distance, sans tunnel.** Il lui faut un fichier que le client peut envoyer sans risque :
  le journal suit la règle de `technique.log`.
- **Un client qui part doit pouvoir retirer le produit.** Une autorité racine oubliée dans le magasin du PC
  est un reproche fondé. Aujourd'hui son retrait est manuel (`docs/essais/C3-T3d-windows.md` §7.7).
- **Le PC du prospect est utilisé avant l'installation** : la condition d'exploitation des clés neuves, un
  programme déjà actif dans une session ordinaire, y est plausible.

## 3. État actuel

- **`preparer-poste.ps1`** : étapes 0 à 10, paramètres l. 69 (`-ArreterApres`, `-Adresse`,
  `-ReservationFaite`). `Arreter-Si` (l. 92) est appelée en fin de chaque étape de 0 à 9 (l. 122 à 368) :
  c'est le point d'accroche du suivi. Il se rejoue sans dommage : Python réutilisé, `config.json` doté d'un
  mot de passe conservé, certificat valide conservé. Il s'arrête sur la commande à recopier (l. 379).
- **Plusieurs interfaces en service** : l'étape 3 refuse et demande `-Adresse` (l. 215-216), donc une ligne
  de commande. Un portable en Wi-Fi et en Ethernet y tombe.
- **`installer-demarrage.ps1`** : contrôles l. 127, refus BitLocker l. 203, droits l. 224, tâche l. 306,
  pare-feu l. 366, `/sante` l. 390. Si `/sante` ne répond pas en 30 s, il rend 1 **en laissant** la tâche et
  la règle (l. 391-395). Il affiche **toutes** les adresses IPv4 du PC (l. 397-403), cartes virtuelles comprises.
- **`desinstaller-demarrage.ps1`** retire les trois tâches, refuse pendant une mise à jour (l. 30-33),
  conserve la règle de pare-feu (l. 56) et ne connaît ni le magasin, ni « Pour la tablette », ni
  `Program Files`. Il est livré au pilote et gardé par `defauts_du_desinstallateur`
  (`tests/test_scripts_installation.py:693`).
- **Une interruption n'est pas toujours reprenable.** `generer_autorite.py` écrit la clé de l'autorité
  (l. 152) puis son certificat (l. 153). Tué entre les deux, il laisse une clé seule, et tout lancement
  suivant refuse : « Autorité incomplète » (l. 179-184).
- **Fenêtre des clés neuves (faible, connu).** `reserver_les_cles` crée le fichier vide sous les droits
  hérités (`serveur/installation.py:1157`), puis lance trois `icacls` (l. 1161).
- **Même fenêtre, plus large, relevée en écrivant ce contrat.** `plan_d_un_secret` (l. 733-741) commence par
  `/reset`. Or `plan_de_protection` l'applique (l. 777) aux secrets **existants**, après avoir donné la
  lecture aux utilisateurs sur la racine (l. 762). Chaque `proteger-racine` (étapes 5 et 7,
  `installer-demarrage.ps1:224`) rend donc `cle.pem`, `autorite-cle.pem` et `config.json`, **déjà remplis**,
  lisibles le temps de deux appels d'`icacls`. Constat tiré de la lecture du code, à confirmer par le test
  rouge de l'étape e3.1. Il touche aussi le pilote à chaque réinstallation. Même condition
  d'exploitation, même niveau (faible) : pas de motif de rompre le gel.
- **`outils/faire-paquet.sh`** ajoute `preparer-poste.ps1` au seul paquet poste nu (l. 252), l'exige
  (l. 345) et l'interdit au paquet standard (l. 333).
- **`TIERS.md`** ne cite ni le Python embarqué ni les roues d'`outils/installateur/epingles.json`.
- **`.gitattributes`** ne connaît pas `*.cmd`. `.gitignore` et la CI ignorent le futur journal.
- **Un test ne verra pas le journal** : `test_aucune_adresse_ni_valeur_d_identite_sur_le_disque_en_clair`
  (`tests/test_poste_nu.py:2352`) saute les fichiers `.log` (l. 2359).

## 4. Périmètre

### Dans le périmètre

- **e1** : `Installer.cmd` ; `installer-poste.ps1` ; dans `preparer-poste.ps1`, le paramètre `-Suivi` et le
  choix d'une interface à l'écran ; `installation.log` ; le témoin d'installation inachevée ; le paquet poste nu ; les fiches.
- **e2** : `Desinstaller.cmd` ; `desinstaller-poste.ps1` ; l'annulation dans `installer-poste.ps1`.
- **e3** : `reserver_les_cles` et `proteger_racine` sans fenêtre ; `TIERS.md` et sa garde.

### Hors périmètre

- `installer-demarrage.ps1`, `desinstaller-demarrage.ps1`, `serveur.py`, `maj.py`, `formulaire/` : aucune ligne.
- Le paquet standard et le cabinet pilote. Seule e3 l'atteindra, par `installation.py`.
- Signature Authenticode, `.exe`, vérification d'un paquet signé avant exécution (§7, E-9).
- Copier ou déplacer le dossier de l'application (A6) ; toute configuration réseau du PC (D3).
- Route `/autorite.crt` (C3-T3f), QR code (A8), `extendedKeyUsage` (R3).
- Effacer clés, configuration, journaux ou bilans ; retirer l'autorité **d'une tablette** (geste manuel, rappelé à l'écran).
- Activer BitLocker ou modifier une protection de Windows.

## 5. Fichiers touchés

| Fichier | Nature | Livraison | Remarque |
|---|---|---|---|
| `Installer.cmd`, `installer-poste.ps1` | nouveaux, racine du dépôt | e1 | CRLF, messages ASCII ; BOM pour le `.ps1` seulement |
| `preparer-poste.ps1` | modifié, ≤ 25 lignes | e1 | `-Suivi`, choix de l'interface |
| `Desinstaller.cmd`, `desinstaller-poste.ps1` | nouveaux | e2 | Même forme |
| `installer-poste.ps1` | modifié | e2 | Annulation |
| `serveur/installation.py` | modifié | e3 | Droits posés en une opération |
| `TIERS.md` | modifié | e3 | |
| `outils/faire-paquet.sh` | modifié | e1, e2 | Paquet poste nu seulement ; interdits au standard |
| `.gitattributes`, `.gitignore`, `.github/workflows/tests.yml` | modifiés | e1 | `*.cmd` en CRLF ; `installation.log` et `installation.en-cours` refusés par la CI |
| `tests/test_geste_unique.py` | **nouveau** | e1, e2 | Gardes statiques et classes Windows |
| `tests/test_scripts_installation.py` | modifié | e1 | Garde des paramètres (l. 1443) |
| `tests/test_paquet.py` | modifié | e1, e2 | Contenu des deux archives |
| `tests/test_installation.py`, `tests/test_poste_nu.py` | modifiés | e3 | Plan de protection (l. 1000-1011, 1949-1950 ; l. 704-707, 1435) |
| `tests/test_licence.py` | modifié | e3 | Garde de `TIERS.md` |
| `docs/LISEZMOI.txt`, `docs/READ-ME-FIRST.txt`, `README.md` | modifiés | e1, e2 | Section « Poste nu » réduite au double-clic |
| `docs/essais/C3-T3e-windows.md` | **nouveau** | e1, e2 | Fiche VM |
| `docs/ROADMAP.md`, `docs/audits/C3-T3e*.md` | modifié, nouveaux | toutes | États, mises en échec |

## 6. Plan d'implémentation

Une branche par livraison, partant de la précédente. Ne jamais lancer un `.cmd`, un `.ps1`, `serveur.py`,
`maj.py` ni `generer_autorite.py` depuis le dépôt : bac copié par `git ls-files -z`, à la racine du volume.
Sauvegarder hors du dépôt avant toute mutation.

### e1 — Un double-clic

**e1.1 — `-Suivi` dans `preparer-poste.ps1`.** Ajouter `[scriptblock]$Suivi` aux paramètres, et initialiser
`$adressePc = ""` avant l'étape 0. En **tête** d'`Arreter-Si` : `if ($Suivi) { & $Suivi $etape $adressePc $pythonw }`.
Si l'étape 3 trouve plusieurs adresses **et** que `$Suivi` est fourni, les lister numérotées à l'écran, avec le
nom de l'interface, et demander le numéro ; une réponse hors liste est un refus. Sans `-Suivi`, rien ne change.
*Bon si* : la garde de `tests/test_scripts_installation.py:1443` est mise à jour, tout le reste passe inchangé.

**e1.2 — `Installer.cmd`.** Moins de 40 lignes, sans argument, sans bloc parenthésé contenant un chemin :

```bat
@echo off
setlocal DisableDelayedExpansion
title Bilan posturologique - installation
set "BILAN_SCRIPT=%~dp0installer-poste.ps1"
set "PS51=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not exist "%BILAN_SCRIPT%" goto extraire
"%PS51%" -NoProfile -ExecutionPolicy Bypass -Command "$env:PSModulePath = Join-Path $PSHOME 'Modules'; $q = [string][char]34; try { Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') -Verb RunAs -Wait -ErrorAction Stop -ArgumentList ('-NoProfile -ExecutionPolicy Bypass -File ' + $q + $env:BILAN_SCRIPT + $q); exit 0 } catch { exit 1 }"
if errorlevel 1 goto refusee
```

Suivent trois fins, chacune avec `pause` : *terminé* (« le resultat est dans l'autre fenetre et dans
installation.log ; si elle s'est fermee sans rien afficher, Windows a bloque le script »), `:refusee`
(« autorisation refusee : rien n'a ete touche ») et `:extraire` (« extraire d'abord tout le paquet » : le
double-clic **dans** le zip n'extrait que le `.cmd`). Le code 0 veut dire « la fenêtre élevée s'est
ouverte », rien de plus : le verdict vient de l'autre fenêtre.
*Bon si* : `LanceurSousWindows` le joue depuis `C:\Essai (1) & l'ete 100%\`, avec un faux
`installer-poste.ps1` qui écrit dans un témoin sa version, son élévation et son chemin.

**e1.3 — `installer-poste.ps1`, le cadre.** `#Requires -RunAsAdministrator`, `Stop`, racine = `$PSScriptRoot`.
Paramètres réservés à la console et aux tests, jamais passés par `Installer.cmd` : `-Adresse`,
`-ReservationFaite`, `-DerogationChiffrement`, `-Confirme`, `-SansPause`.
Première instruction : `$env:PSModulePath = Join-Path $PSHOME "Modules"`. Dans l'ordre, **avant tout effet
hors du journal** :

1. PowerShell 5.1 en 64 bits.
2. Le parent de la racine **est** la racine d'un disque local fixe, sinon refus qui dit d'extraire vers `C:\`.
3. `preparer-poste.ps1`, `installer-demarrage.ps1`, `serveur\installation.py`, `fournitures\epingles.json` présents.
4. Aucune tâche `BilanPosturo` dont le dossier de travail est un **autre** dossier : refus, « desinstaller d'abord l'autre installation ».
5. Si `config.json` n'existe pas : volume protégé, par la même lecture que `installer-demarrage.ps1:170-171`,
   ou `-DerogationChiffrement`. Sinon refus tout de suite, et non après dix étapes. `installer-demarrage.ps1` reste seul juge ensuite.
6. Tâche présente **et** pas de témoin = cabinet en service : demander « Taper oui pour reinstaller »
   (`-Confirme` y répond). Toute autre réponse : code 0, rien n'est touché.

*Bon si* : pour chaque refus, ni tâche, ni règle, ni `Program Files\BilanPosturo`.

**e1.4 — Le témoin `installation.en-cours`.** Créé à la racine quand le cabinet n'est pas en service, retiré
après la réussite. Son contenu, fixé à la création et jamais réécrit : `autorite=neuve` si ni `autorite.crt`
ni `autorite-cle.pem` n'existent, sinon `autorite=existante`. À la reprise, si le témoin dit `neuve`,
qu'`autorite.crt` manque et qu'`autorite-cle.pem` existe : effacer cette clé. Aucun certificat n'en a jamais
été publié, aucune tablette ne peut la connaître. **Sans témoin, ou s'il dit `existante`, ne jamais y toucher.**
*Bon si* : les deux cas sont joués en CI, et la clé reste intacte à l'octet dans le second.

**e1.5 — Le déblocage.** `Unblock-File` sur les fichiers de la racine et de `serveur\`, `formulaire\`, `docs\`
et `fournitures\`, jamais sur `bilans\` ni `mise-a-jour\`.
*Bon si* : un flux `Zone.Identifier` posé par le test a disparu des scripts et de `demarrer-serveur.bat`.

**e1.6 — L'enchaînement.** **Dans le même processus**, par `&`, sans capture :

```powershell
$etatPoste = @{ Etape = -1; Adresse = ""; Pythonw = "" }
$suivi = { param($e, $a, $p) $etatPoste.Etape = $e; $etatPoste.Adresse = $a; $etatPoste.Pythonw = $p; Consigner-Etape $e }
```

- **Ne jamais** écrire `$x = & preparer-poste.ps1`, ni `|`, ni `2>&1`, ni `6>&1` : la sortie de Python
  deviendrait un tube et l'invite `Identifiant [...]` ne s'afficherait plus.
- **Modifier la table, jamais une variable** : dans un bloc appelé depuis un autre script, `$script:`
  désigne la portée de cet autre script.
- `$global:LASTEXITCODE = 0` avant chaque appel ; un `throw` **ou** un code non nul est un échec.
- Puis `installer-demarrage.ps1 -Python $etatPoste.Pythonw`, avec la dérogation si elle est donnée.
- S'il **rend** un code non nul (il ne le fait que pour `/sante`), relancer deux fois `sonder-sante` (30 s
  chacune) avant de conclure : un antivirus peut ralentir le premier démarrage.

*Bon si* : `GesteUniqueSousWindows` va jusqu'à `/sante`.

**e1.7 — Le journal `installation.log`.** À la racine, en ajout, ASCII, une ligne par fait :
`AAAA-MM-JJTHH:MM:SS evenement cle=valeur …`. Une seule fonction y écrit, `Consigner`. Elle refuse toute clé hors de cette liste
et toute valeur qui n'a pas sa forme :

| Clé | Forme |
|---|---|
| `version`, `python` | `n.n.n` (de `formulaire\version.json` et d'`epingles.json`) |
| `build` | entier : numéro de build de Windows, jamais la version à quatre nombres, qui ressemble à une adresse |
| `etape`, `code`, `ligne`, `duree_s` | entier |
| `script` | un des scripts du paquet, sinon `autre` |
| `erreur` | nom de type .NET, `^[A-Za-z.]{1,80}$` |
| `sac` | `On`, `Off`, `Eval` ou `inconnu` : état de Smart App Control par `Get-MpComputerStatus`, s'il est lisible |
| `mode` | `premiere`, `reprise`, `reinstallation` |

Événements : `DEBUT`, `ETAPE`, `DEMARRAGE`, `ECHEC`, `REUSSITE`, `FIN`. En échec : script, ligne et type de
l'erreur, lus dans `$_.InvocationInfo` ; **jamais le message**, qui peut porter un chemin de profil. Avec la
version du paquet, script et ligne désignent le refus exact. Si le journal est un lien, ou s'il ne peut pas
être écrit, l'installation continue sans lui et l'écran le dit.
*Bon si* : 8.e1.5.

**e1.8 — La fin.** En réussite, dernier bloc à l'écran : `https://<adresse>:<port>`, une seule adresse, celle
de l'étape 3 ; puis « installer d'abord l'autorite : dossier Pour la tablette, sur le Bureau ». Le port vient de
`config.json` (8000 par défaut). En échec : le message, « relancer Installer.cmd reprend ou l'installation
s'est arretee », et le fichier à envoyer au support. Un `finally` écrit `FIN` et attend Entrée, sauf
`-SansPause`. Code 0 seulement après `/sante`.

**e1.9 — Paquet et documents.** `faire-paquet.sh` : les deux fichiers rejoignent `copier_en_crlf` (l. 252),
le contrôle de l'archive poste nu (l. 345) et le motif interdit au standard (l. 333). Fiches : extraire
**vers `C:\`**, double-cliquer sur `Installer`, « Oui », répondre. Les commandes de d3 restent, comme secours.

### e2 — Le retour

**e2.1 — `desinstaller-poste.ps1`.** Même cadre que e1.3. Refuse si la tâche désigne un autre dossier. Annonce
ce qui part et ce qui reste, puis demande de taper `desinstaller` (`-Confirme` y répond). Dans l'ordre :

1. `& desinstaller-demarrage.ps1`. Code non nul (mise à jour en cours) : s'arrêter là, rien d'autre n'est touché.
2. Règle « Bilan posturologique ».
3. Autorité de `Cert:\LocalMachine\Root`, **par l'empreinte** de `autorite.crt` de la racine, absence relue.
   Jamais par le sujet, identique chez tous les cabinets. Si `autorite.crt` manque : ne rien retirer et dire
   combien d'autorités du même nom restent.
4. « Pour la tablette » : retirer `autorite.crt` et `Installer sur la tablette.txt`, puis le dossier **s'il est vide**.
5. Attendre 15 s la fin des processus dont l'exécutable est sous `Program Files\BilanPosturo\`, puis arrêter
   ceux-là seuls. Retirer les dossiers `python-<n.n.n>` et `python-<n.n.n>.partiel`, puis `BilanPosturo` s'il est vide.
6. Retirer le témoin.

Chaque absence est un succès : le script se rejoue. À l'écran : le dossier de l'application contient encore
les bilans, la configuration et les clés ; l'autorité reste **sur chaque tablette**, avec le geste pour la
retirer. Il écrit dans `installation.log` par la même liste fermée (événements `RETRAIT`, clé `etape`).
*Bon si* : 8.e2.1 à 8.e2.4.

**e2.2 — L'annulation.** `installer-poste.ps1`, en échec **et** si le témoin est présent, appelle
`& desinstaller-poste.ps1 -Annulation` : points 1 à 4 seulement. Le Python embarqué, inerte et réservé aux
administrateurs, reste pour la reprise ; le témoin aussi. L'appel vit dans le `finally`, pour couvrir
Ctrl+C. Sans témoin (cabinet en service), **aucune annulation**. Si l'annulation échoue, l'écran nomme
`Desinstaller.cmd`, et l'erreur d'origine reste celle qui s'affiche.
*Bon si* : 8.e2.5 et 8.e2.6.

**e2.3 — `Desinstaller.cmd`**, copie d'`Installer.cmd` au nom du script, au titre et aux messages près (un test compare le reste).

### e3 — Clés et licences

**e3.1 — D'abord le test rouge.** Sous Windows, dans un bac protégé contenant des secrets : relire le
SDDL de chaque secret **après chaque opération** de `proteger_racine`, par l'argument `lancer` qui enveloppe
`lancer_icacls`, et exiger `serveur.sddl_est_protege`. Consigner le rouge (numéro d'exécution). S'il ne rougit
pas, le constat du §3 est faux : le dire, et garder le test.

**e3.2 — Des droits posés en une opération.** Dans `installation.py`, par `ctypes` (bibliothèque standard,
déjà employée l. 479), avec un seul SDDL : `O:BAG:BAD:P(A;;FA;;;SY)(A;;FA;;;BA)`.

- `creer_fichier_reserve(chemin)` : `CreateFileW` en `CREATE_NEW`, avec ces droits dans `SECURITY_ATTRIBUTES`.
  Le fichier **naît** réservé. `reserver_les_cles` l'emploie à la place d'`os.open` et des trois `icacls`.
- `reserver_fichier(chemin)` : `SetNamedSecurityInfoW`, propriétaire, liste et protection en **un** appel.
  `proteger_racine` l'emploie pour les secrets, **avant** le plan de la racine.
- `plan_d_un_secret` disparaît, `plan_de_protection` ne traite plus les secrets. Les relectures restent toutes.
  Un échec est un `Refus` qui nomme le fichier, sans chemin.

*Repli autorisé* si la création échoue en CI pour une raison propre à Windows : créer les clés dans un
sous-dossier fermé et relu **avant** toute création de fichier, les y réserver, puis les renommer vers la
racine. Le consigner. Aucun repli vers la situation actuelle.

**e3.3 — `TIERS.md`.** Une section par élément redistribué : le Python embarqué et chaque roue
d'`epingles.json`, avec nom, version, licence, site, et l'endroit de l'archive où vit le texte. Lire les
licences **dans les archives épinglées** (`fournitures.py rapatrier`), y compris les composants que celle de
Python énumère, jamais de mémoire. Dire qu'ils ne partent que dans le paquet poste nu. *Bon si* : un test
dérivé d'`epingles.json` exige chaque nom et chaque version dans `TIERS.md`.

## 7. Décisions de conception

### Tranchées

- **E-1 — Toujours `Start-Process -Verb RunAs`**, même dans une console déjà élevée : un seul chemin à
  éprouver, sans détection d'élévation.
- **E-2 — `-NoProfile` et `PSModulePath` réduit aux modules de Windows.** Le profil PowerShell et
  `Documents\WindowsPowerShell\Modules` appartiennent à la session : un module portant une fonction
  `Get-ScheduledTask` s'exécuterait en administrateur. Cela règle aussi le `PSModulePath` hérité de PowerShell 7.
- **E-3 — `-ExecutionPolicy Bypass` pour ce processus seul**, jamais `Set-ExecutionPolicy`. Une stratégie de
  groupe l'emporte sur ce paramètre : ce cas bloque, et le message de fin de e1.2 le dit.
- **E-4 — L'adresse passe par la mémoire**, jamais par un fichier (D-d11).
- **E-5 — `installer-demarrage.ps1` ne change pas** : c'est le script du pilote. Sa ligne de refus suffit au journal.
- **E-6 — `/sante` muette est un échec** : la feuille de route interdit de se déclarer installé sans elle.
- **E-7 — Une seule écriture du retrait** : l'annulation est un mode de la désinstallation, pas une copie.
- **E-8 — QR code écarté.** Il faudrait un encodeur complet (correction d'erreurs, masques, vecteurs de la
  norme), soit plusieurs centaines de lignes à maintenir, pour une vingtaine de caractères tapés une fois par
  appareil. Il ne servirait qu'**après** l'installation de l'autorité, le geste vraiment long. À rouvrir
  avec C3-T3f, où il pointerait vers le téléchargement de l'autorité.
- **E-9 — Pas de vérification du paquet par lui-même.** L'audit de C3-T3b la suggérait ici. Le vérificateur
  vivrait dans le dossier qu'un programme de la session peut modifier : il n'établirait aucune confiance.
  Seule une signature jugée par Windows la donnerait (R1).

### Laissées à l'implémenteur

- Le texte des messages : une ligne, sans accents, le geste attendu, aucune adresse dans un refus.
- Le partage de `Consigner` entre les deux scripts (fichier commun ou copie comparée par un test).
- Le découpage en fonctions et les noms privés.

## 8. Critères d'acceptation

Toute classe Windows ci-dessous est `ok`, **jamais `skipped`**, dans les deux jobs `windows-latest`.

### e1 — prouvé par la CI

- [ ] **8.e1.1 Lanceur** : `LanceurSousWindows` (`tests/test_geste_unique.py`) : depuis un chemin avec espaces,
      `&`, `%`, apostrophe et parenthèses, le témoin dit version 5.1, élevé, bon dossier ; `installer-poste.ps1`
      absent → message d'extraction et code non nul.
- [ ] **8.e1.2 Bout en bout** : `GesteUniqueSousWindows` : `installer-poste.ps1` (`config.json` écrit par le
      test) rend 0 ; tâche, règle et autorité présentes, `/sante` accepté, témoin absent ; la fin affiche
      **une** ligne `https://<adresse>:<port>`.
- [ ] **8.e1.3 Refus sans effet** : dossier qui n'est pas à la racine d'un disque, volume non protégé sans
      dérogation, pièce absente, tâche d'un autre dossier : code non nul, aucune trace nouvelle.
- [ ] **8.e1.4 Reprise** : processus tué dès que l'étape 8 s'affiche, puis relance : code 0, **même** empreinte
      d'autorité, `mode=reprise` au journal. Clé d'autorité seule : effacée avec un témoin `neuve`,
      intacte à l'octet et refusée sans témoin.
- [ ] **8.e1.5 Journal** : après réussite **et** après échec, chaque ligne d'`installation.log` suit la grammaire de
      e1.7 ; le fichier ne contient ni l'adresse, ni la MAC, ni la passerelle, ni une valeur de l'identité fictive, ni
      l'identifiant, ni le nom du PC, ni celui de la session, ni un `\`.
- [ ] **8.e1.6 Statique, trois systèmes** : `python3 -m unittest tests.test_geste_unique tests.test_scripts_installation`
      et la même commande sous `python3 -O` passent ; aucune capture autour des deux scripts appelés ; aucun
      `Start-Transcript`, `Set-ExecutionPolicy` ni téléchargement.
- [ ] **8.e1.7 Paquets** : `python3 -m unittest tests.test_paquet` passe : les deux fichiers dans l'archive poste nu,
      en CRLF ; aucun dans le standard ; `maj.controler_destinations` les refuse.
- [ ] **8.e1.8 Rien d'autre ne bouge** : `git diff --quiet <base> -- serveur/ formulaire/ installer-demarrage.ps1 desinstaller-demarrage.ps1 demarrer-serveur.bat`
      rend 0, où `<base>` est le commit de départ de la branche. `git diff --numstat <base> -- preparer-poste.ps1` : ≤ 25 ajouts.

### e1 — VM, par Baptiste (conditionne l'envoi, pas la fusion)

- [ ] **8.e1.9** Fiche `docs/essais/C3-T3e-windows.md`, sur un Windows 11 neuf et protégé par BitLocker, paquet
      **téléchargé par le navigateur** : nombre et texte des avertissements ; état de Smart App Control, et
      essai avec cette protection **active** ; invite refusée puis acceptée ; double-clic dans le zip ; saisie du mot de passe
      (l'invite s'affiche) ; Ctrl+C à l'étape 4 ; fenêtre fermée à l'étape 6 puis relance ; PC à deux interfaces ;
      tablette sans avertissement ; durée totale inférieure à 20 minutes.

### e2 — prouvé par la CI

- [ ] **8.e2.1 Symétrie** : `RetourSousWindows` : après installation puis désinstallation, aucune tâche `BilanPosturo*`, aucune
      règle, empreinte absente du magasin, ni « Pour la tablette », ni `Program Files\BilanPosturo`, aucun processus du Python embarqué.
- [ ] **8.e2.2 Données intactes** : empreintes SHA-256 identiques avant et après pour un PDF témoin dans `bilans\`, un autre
      dans un `dossier_pdf` hors de la racine, `config.json`, les deux clés et `autorite.crt`.
- [ ] **8.e2.3 Prudence** : une autre autorité **de même sujet** posée par le test reste au magasin ; un fichier
      ajouté dans « Pour la tablette » survit ; tâche de mise à jour en cours → code non nul, rien n'est retiré ;
      seconde désinstallation → code 0.
- [ ] **8.e2.4 Garde statique** : la cible de chaque `Remove-Item` appartient à une liste fermée ; aucune n'est `$racine`, `bilans` ou `dossier_pdf`.
- [ ] **8.e2.5 Annulation** : première installation dont `/sante` ne répond pas : code non nul, puis aucune tâche,
      règle ni autorité ; `config.json` et clés intacts ; cause levée, la relance réussit.
- [ ] **8.e2.6 Cabinet en service** : une réinstallation qui échoue à l'étape 3 laisse tâche, règle et autorité, et `/sante` répond.

### e2 — VM, par Baptiste

- [ ] **8.e2.7** `Desinstaller.cmd` par double-clic, puis réinstallation : la tablette atteint le formulaire **sans** réinstaller
      l'autorité. Ctrl+C pendant l'étape 8 : l'annulation se joue.

### e3 — prouvé par la CI

- [ ] **8.e3.1** Le test de e3.1 est rouge avant, vert après ; liens des deux exécutions dans l'audit.
- [ ] **8.e3.2** Une clé relue juste après `creer_fichier_reserve`, sans autre opération, satisfait `sddl_est_protege`, propriétaire
      Administrateurs. `CertificatSousWindows`, `PosteNuSousWindows` et `InstallationSousWindows` restent `ok`.
- [ ] **8.e3.3** `grep -c "plan_d_un_secret" serveur/installation.py` rend 0 ; `python3 -m unittest tests.test_installation`
      passe, aussi sous `-O`.
- [ ] **8.e3.4** `python3 -m unittest tests.test_licence` passe, garde de `TIERS.md` comprise.

### Pour chaque livraison

- [ ] **8.x Mises en échec**, consignées dans `docs/audits/C3-T3e{1,2,3}-mises-en-echec.md`, chacune rouge sur le test nommé, avec un
      témoin vert ; les statiques aussi sous `-O` :

| Mutation | Doit rougir |
|---|---|
| M-e1.1 guillemets retirés autour du chemin dans `Installer.cmd` | 8.e1.1 |
| M-e1.2 `-NoProfile` ou `PSModulePath` retiré | garde statique |
| M-e1.3 `$_.Exception.Message` passé à `Consigner`, contrôle de forme retiré | 8.e1.5 |
| M-e1.4 `& preparer-poste.ps1` suivi d'un tube | garde statique |
| M-e1.5 condition sur le témoin retirée avant d'effacer la clé d'autorité | 8.e1.4 |
| M-e1.6 code d'`installer-demarrage.ps1` ignoré | échec `/sante` : code attendu non nul |
| M-e1.7 `installer-poste.ps1` ajouté au paquet standard | 8.e1.7 |
| M-e2.1 autorité retirée par sujet | 8.e2.3 |
| M-e2.2 `Remove-Item $racine -Recurse` ajouté | 8.e2.4, puis 8.e2.2 |
| M-e2.3 annulation sans condition sur le témoin | 8.e2.6 |
| M-e2.4 code de `desinstaller-demarrage.ps1` ignoré | 8.e2.3 |
| M-e3.1 `/reset` rétabli sur un secret | 8.e3.1 |
| M-e3.2 création par `os.open` | 8.e3.2 |
| M-e3.3 version d'une roue changée dans `epingles.json` | 8.e3.4 |

- [ ] **8.y Suites** : `python3 -m unittest discover -s tests` et la même sous `-O`, au premier plan ; `npm test` ; CI verte sur la branche,
      conclusion lue ; `python3 -m unittest tests.test_confidentialite_prospect` sur le poste qui détient la fiche.

## 9. Tests à écrire

| Test | Fichier | Ce qu'il doit échouer à faire passer aujourd'hui |
|---|---|---|
| `LanceurSousWindows` | `tests/test_geste_unique.py` | `Installer.cmd` n'existe pas |
| `GesteUniqueSousWindows` | idem | Rien n'enchaîne les deux scripts |
| `RefusDuGesteUniqueSousWindows` | idem | BitLocker n'est jugé qu'après dix étapes |
| `RepriseSousWindows` | idem | Une clé d'autorité seule bloque pour toujours |
| Grammaire du journal | idem | Aucun journal |
| Gardes statiques des quatre fichiers, avec leurs mutations | idem | Les fichiers n'existent pas |
| Contenu des deux archives | `tests/test_paquet.py` | Lanceur absent |
| `RetourSousWindows`, `AnnulationSousWindows` | `tests/test_geste_unique.py` | Le magasin garde l'autorité |
| Droits des secrets après chaque opération | `tests/test_installation.py` | `/reset` rend la clé lisible (attendu rouge) |
| Clé née réservée | `tests/test_poste_nu.py` | Le fichier naît sous les droits hérités |
| `TIERS.md` dérivé d'`epingles.json` | `tests/test_licence.py` | Python et roues absents |

Les classes Windows reprennent `PosteNu` (`tests/test_poste_nu.py:857`) : lanceur jetable exigé, poste constaté
**vierge avant** d'enregistrer le moindre nettoyage, autorité retirée par empreinte.

## 10. Points de sécurité à l'attention de l'auditeur

- **Élévation depuis un dossier modifiable.** Entre l'extraction et l'étape 5, un programme de la session peut
  remplacer un script que l'administrateur va exécuter. Résidu accepté depuis C3-T3b, non fermé ici (E-9).
- **Environnement de la session** : profil, modules, `PATH`, `SystemRoot`. Vérifier E-2 dans les deux processus
  et qu'aucun exécutable n'est appelé par un nom que la session peut détourner.
- **Citation des chemins** dans `Installer.cmd` : aucune valeur interpolée dans la commande PowerShell, seulement `$env:BILAN_SCRIPT`.
- **Journal qui circule** : liste fermée ; aucun message d'exception, aucun chemin. Il est écrit en
  administrateur dans un dossier encore ouvert : vérifier le refus d'un lien.
- **Mot de passe** : aucun paramètre, aucune redirection autour de l'étape 4.
- **Dérogation BitLocker** : jamais proposée par le double-clic.
- **Suppressions en administrateur** : cibles fermées, empreinte et non sujet, jamais la racine ni les bilans.
- **Effacement de la clé d'autorité** (e1.4) : uniquement avec un témoin `neuve` et sans `autorite.crt`. Le
  témoin peut être forgé avant l'étape 5 : vérifier qu'une autorité **complète** n'est jamais effacée.
- **Interruption entre les étapes 4 et 5** : `config.json` (condensé du mot de passe, identité) garde les droits
  hérités jusqu'à la relance. Résidu connu de d1, à dire dans la fiche.
- **Clés privées (e3)** : appels `ctypes` typés, mémoire libérée, relecture conservée, refus fermé.
- **Surface exposée** : aucune route, aucun port nouveau. **Données de santé** : aucune lue ; `bilans\` jamais parcouru.

## 11. Retour arrière

- **Au cabinet pilote** : e1 et e2 n'y arrivent pas. e3 l'atteint par `installation.py` à la prochaine
  réinstallation : en cas de refus, la tâche existante tourne toujours ; remettre l'`installation.py` précédent et relancer.
- **Chez un client, e1 seule, en moins de cinq minutes** : les commandes de d3 restent valables
  (`preparer-poste.ps1`, puis `installer-demarrage.ps1`) ; pour tout retirer, `docs/essais/C3-T3d-windows.md` §7.7,
  **sans** sa dernière ligne si un bilan a été déposé, car elle efface le dossier de l'application.
- **Avec e2** : `Desinstaller.cmd`. Pour revenir, `Installer.cmd` : même autorité, aucune tablette à refaire.
- **En consultation**, serveur arrêté par erreur : `Start-ScheduledTask BilanPosturo` en console administrateur ;
  la tablette garde ses dépôts en file d'attente entre-temps.
- **Au dépôt** : `git revert` de la livraison. Aucun format de fichier du cabinet ne change.

## 12. Risques

| Risque | Probabilité | Conséquence | Parade |
|---|---|---|---|
| Smart App Control ou SmartScreen bloque le paquet non signé | Moyenne, non mesurée | Installation impossible au téléphone | 8.e1.9 avant tout envoi ; R1 |
| Volume non chiffré chez le prospect | Moyenne | Refus dès le départ | Refus immédiat ; à vérifier avec lui **avant** le rendez-vous |
| L'invite d'identifiant ne s'affiche pas | Faible | Blocage à l'étape 4 | Aucune capture (M-e1.4) ; 8.e1.9 |
| L'extraction vers `C:\` demande une confirmation ou crée deux dossiers | Moyenne | Refus d'emplacement | Message explicite ; mesuré sur VM ; A6 se rouvre |
| `finally` incomplet après Ctrl+C sous PowerShell 5.1 | Moyenne | Annulation partielle | Le témoin reste : relancer, ou `Desinstaller.cmd` |
| `Start-Process -Verb RunAs` se comporte autrement sur le lanceur de CI | Faible | 8.e1.1 injouable | Le consigner, jouer la commande sans le verbe, prouver le verbe sur VM |
| Désinstallation lancée par erreur | Faible | Serveur arrêté en consultation | Mot à taper ; `Installer.cmd` rétablit |
| Un antivirus garde un fichier du Python embarqué | Moyenne | Retrait incomplet | Attente bornée, message, script rejouable |
| `SetNamedSecurityInfoW` refuse un fichier créé par le praticien | Faible | `proteger-racine` refuse | Test sur un secret laissé à un compte ordinaire ; repli de e3.2 |
| La fiche VM n'est jamais jouée | Moyenne | Paquet envoyé sur la foi de la CI | 8.e1.9 et 8.e2.7 conditionnent l'envoi |

## Notes d'implémentation — e3 (21 décembre 2026)

1. **Le constat du §3 est confirmé** : test rouge en CI Windows avant le correctif (exécution
   50909003524). Le repli de e3.2 n'a pas servi.
2. **Deux refus ajoutés, que le nouvel ordre impose.** Les secrets étant réservés avant le plan, un
   secret rangé dans `serveur\`, `formulaire\` ou `fournitures\` serait rouvert par le `/reset /T` de
   ce dossier et plus rien ne le reprendrait : `proteger_racine` le refuse avant tout effet. Un secret
   atteint par un lien dans un sous-dossier non parcouru est refusé de même (`reserver_fichier` suit un
   lien).
3. **Les fichiers ordinaires se comparent aux secrets par `serveur.forme_comparable`** : `./cle.pem` ou
   une autre casse dans `config.json` faisait passer la clé pour un fichier ordinaire.
4. **Le message de retour arrière** dit en plus que la configuration et les clés se rouvrent par
   `icacls <fichier> /reset` : réservées en premier, elles le restent après un refus, et
   `/inheritance:e` sur le dossier ne les concerne pas.
5. **Signatures** : `plan_de_protection` perd `secrets_` ; `proteger_racine` gagne `reserver` ;
   `reserver_les_cles` et `certificat` prennent `creer` à la place de `lancer`.
6. **`CreateFileW` porte `FILE_FLAG_OPEN_REPARSE_POINT`** : un lien au nom de la clé est un échec, sa
   cible n'est pas créée.
7. **Tests** : outre ceux du §9, `DroitsDesSecretsSousWindows` éprouve un secret laissé à un compte
   ordinaire et la création sur un fichier ou un lien déjà là.
8. **Reprise d'audit et de revue (22 décembre).** Un secret qui porte un second nom (lien dur,
   `st_nlink > 1`) est refusé avant tout effet ; le retour arrière n'est plus conseillé quand la
   toute première réservation échoue ; la relecture d'une clé neuve juge aussi la lecture
   (`defauts_de_reservation`, partagée avec `proteger_racine`).

## Notes d'implémentation — e1 (22 décembre 2026)

1. **Empilement.** `c3-t3e1-double-clic` part de `c3-t3e3-cles-et-licences` (`4d2acef`), et non de
   d3 : e3 est elle-même sur d3 puis d2, aucune n'est dans `main`. La tête d'e3 terminée (`8118f07`,
   audit et revue faits) y a été fusionnée ensuite ; e1 ne modifie pas `serveur/installation.py`.
2. **Ajout demandé après le contrat : l'étape 3 devant une carte illisible** (reliquat (1) d'e3).
   `Get-NetIPConfiguration -ErrorAction SilentlyContinue` : la carte sort sans `NetAdapter` et le
   filtre l'écarte. Si elle était la seule reliée à la box, le refus « PC non relié » dit aussi de
   désactiver les cartes virtuelles et de redémarrer. `preparer-poste.ps1` : 21 ajouts en tout.
3. **Une seule copie de `Consigner`** : e2 aura à la partager (fichier commun ou copie comparée).
4. **`DEMARRAGE`** (liste des événements de e1.7) porte le code rendu par
   `installer-demarrage.ps1`, puis par chaque `sonder-sante` relancé.
5. **Une valeur qui n'a pas sa forme est omise**, la ligne reste : un type d'erreur contenant un
   chiffre (`Win32Exception`) ne s'écrit pas ; script et ligne désignent encore le refus.
6. **Un lien physique** au nom du journal est refusé comme un lien symbolique.
7. **La tâche `BilanPosturo-MiseAJour` d'un autre dossier** refuse aussi, pas seulement
   `BilanPosturo`.
8. **Résidu** : une interruption pendant l'écriture même d'`autorite.crt` laisserait un certificat
   tronqué, que la règle de e1.4 (« `autorite.crt` manque ») ne couvre pas. Fenêtre d'une écriture
   de moins de 3 Kio ; non traité.

## Notes d'implémentation — e1, corrections d'audit et de revue (22 décembre 2026)

Constats de `docs/audits/C3-T3e1.md` et `docs/revues/C3-T3e1.md`. Ces notes **priment** sur
e1.3, e1.4, E-2 et 8.e1.8 là où elles les contredisent.

1. **Une tâche `BilanPosturo` en place pour ce dossier l'emporte sur le témoin** : « oui » est
   demandé, le témoin n'est pas écrit et un témoin périmé est retiré. Un premier essai arrêté
   après la création de la tâche se reprend donc en disant « oui » (mode `reinstallation`).
2. **La clé d'autorité seule n'est effacée** qu'avec le témoin `neuve` ET sans aucune trace de son
   certificat : `certificat.pem`, `cle.pem` non vide, copie dans « Pour la tablette », autorité du
   même nom au magasin du PC, tâche `BilanPosturo*`. Au doute, rien n'est effacé. Un PC qui a déjà
   porté une installation demandera donc le support pour une clé seule.
3. **`PSModulePath` se réduit par une simple chaîne**, sans aucune commande.
4. **Une seule installation à la fois** : mutex `Global\BilanPosturo-installation`, repris après un
   arrêt brutal ; la seconde fenêtre n'écrit rien au journal.
5. **Carte illisible** : signalée ; sans `-Adresse`, aucun choix automatique (numéro au
   double-clic, `-Adresse` en console). Un relevé en échec ne dit plus « PC non relié ».
6. **Réseau Public** signalé sous l'adresse finale. **Dérogation BitLocker** : le refus
   d'`installer-demarrage.ps1` qui la propose est remplacé à l'écran, sans toucher ce script.
7. **8.e1.8, borne dépassée** : `preparer-poste.ps1` compte 46 ajouts (et 4 retraits) et non 25
   ajouts au plus. Les points 5 ci-dessus, le mot de passe annoncé, le retour avant les textes de
   l'étape 10 et la suite R-1 et R-2 du réaudit les expliquent ; chacun a son test.

**Résidus acceptés.**

- Le dossier reste modifiable par la session pendant la réservation dans la box et la saisie du mot
  de passe, jusqu'à la protection de l'étape 5 : même résidu qu'avec les commandes de d3 (E-9).
- `config.json` reste lisible et modifiable par la session si l'installation s'arrête ou se refuse
  avant la protection : le `LISEZMOI` demande de terminer avant de quitter le PC.
- `installer-demarrage.ps1` liste toutes les adresses du PC : inchangé, c'est le script du pilote.
- `autorite.crt` tronqué par une coupure : non traité, versé à la feuille de route.
- Un `certificat` ou une `cle_privee` renommés à la main dans `config.json` ne comptent pas comme
  traces ; la tâche, le magasin et « Pour la tablette » restent jugés.


## Notes d'implémentation — e2 (22 décembre 2026)

Ces notes **priment** sur e2.1, e2.2 et sur la ligne M-e2.3 là où elles les complètent ou les
contredisent.

1. **L'annulation a trois conditions**, aucune ne suffisant seule : l'installation n'a pas abouti,
   CETTE exécution a commencé sans cabinet en service (`$enService` faux, planificateur lisible), et
   le témoin est là (exigence issue de l'audit d'e1).
2. **Elle ne retire que ce qui n'existait pas avant elle.** `installer-poste.ps1` relève, avant le
   premier effet, la règle de pare-feu, les empreintes du magasin `LocalMachine\Root` et les deux
   fichiers de « Pour la tablette », et les passe à `desinstaller-poste.ps1 -Annulation -Avant`.
   Une tâche `BilanPosturo` ou `BilanPosturo-MiseAJour` déjà là, ou une lecture en échec, vaut doute :
   rien n'est annulé et l'écran le dit. **Conséquence :** ce qu'une tentative antérieure tuée avait
   posé n'est pas retiré par l'annulation d'une reprise ; `Desinstaller.cmd` le retire.
3. **Verrou partagé.** La désinstallation prend toujours `Global\BilanPosturo-installation`.
   Appelée par l'installation, elle tourne sur le même fil : un mutex de Windows y est repris, puis
   rendu une seule fois. Aucun cas particulier dans le code ; la CI le prouve (annulation réussie
   pendant que l'installation tient le verrou).
4. **Refus ajoutés à la désinstallation** : planificateur muet (même relevé qu'à l'installation),
   `desinstaller-demarrage.ps1` absent, `-Annulation` sans `-Avant`. Les tâches sont relues après
   `desinstaller-demarrage.ps1`, qui tait les erreurs du planificateur.
5. **Python retiré sous le nom `.partiel`** : le dossier est renommé avant d'être effacé, pour
   qu'un retrait interrompu ne laisse jamais un Python incomplet que `preparer-poste.ps1`
   réutiliserait tel quel.
6. **« Pour la tablette » qui est un lien** : rien n'y est retiré. Les dossiers de Windows sont
   demandés à Windows (`GetFolderPath`), pas aux variables d'environnement.
7. **Pièces exigées par l'installation** : `desinstaller-poste.ps1` et `desinstaller-demarrage.ps1`
   s'ajoutent à la liste d'e1.3, point 3.
8. **Réussite** : acquise dès que `/sante` répond, avant le retrait du témoin, pour qu'un témoin qui
   ne s'efface pas ne fasse pas annuler une installation qui marche.
9. **`Consigner` existe en deux copies**, comparées à l'octet par un test. La liste gagne
   l'événement `RETRAIT` et le script `desinstaller-poste.ps1`. Le retrait écrit aussi `ECHEC` et
   `FIN` ; en annulation, `FIN` reste celle de l'installation.
10. **M-e2.3 et M-e2.4 rencontrent une seconde garde.** Retirer la seule condition sur le témoin ne
    rend pas 8.e2.6 rouge (les deux autres tiennent) : la garde statique la voit. Voir
    `docs/audits/C3-T3e2-mises-en-echec.md`.

## Notes d'implémentation — e2, corrections d'audit et de revue (22 décembre 2026)

Ces notes **priment** sur celles qui précèdent quand elles les contredisent
(`docs/audits/C3-T3e2.md`, `docs/revues/C3-T3e2.md`).

1. **L'annulation ne retire que ce que CETTE exécution a pu poser**, d'après les étapes entamées :
   les tâches et la règle seulement si elle a lancé `installer-demarrage.ps1` ; le magasin dès que
   l'étape 7 est finie ; « Pour la tablette » dès que la 8 l'est. Rien d'entamé : rien n'est appelé.
2. **Les tâches sont relues deux fois** : juste avant de lancer `installer-demarrage.ps1`, et juste
   avant d'annuler. Une tâche que cette exécution n'a pas posée est celle d'un cabinet en service :
   rien n'est défait, et l'écran le dit.
3. **Le sujet est exigé en plus de l'empreinte** avant de retirer une racine.
4. **Les autorités du bilan qui restent** sont comptées et annoncées, jamais retirées par leur nom.
   La ligne `RETRAIT etape=3` porte alors `code=<nombre>` : clé et forme déjà dans la liste fermée.
5. **Sans `autorite.crt` du bilan dans le dossier**, « Pour la tablette » est laissée.
6. **Avant tout effet**, un programme du Python embarqué qui n'est pas le serveur de la tâche de ce
   dossier (tâche « en cours », `pythonw.exe`, ligne de commande finissant par le `serveur.py` du
   dossier) arrête le retrait. Un programme apparu ensuite arrête l'étape 5 sans être tué.
   L'annulation n'arrête aucun processus et ne fait pas ce contrôle.
7. **`desinstaller-demarrage.ps1` est appelé avec `6>$null`**, admis pour ce seul appel.
8. **Un seul motif et une seule consigne**, affichés après l'annulation.

**Résidus acceptés, non corrigés :**
- entre la liste des processus et leur arrêt, un numéro réattribué viserait un autre programme ;
- un cabinet sans tâche (démarrage à la main) dont la réinstallation échoue après l'étape 5 garde
  des droits resserrés : `config.json` et les clés ne se lisent plus sans élévation
  (`installer-demarrage.ps1`, depuis C3-T3b) ;
- entre la réponse de `/sante`, **à l'intérieur** d'`installer-demarrage.ps1`, et la réussite notée par
  l'installation, un Ctrl+C ou une erreur annule une première installation qui répond : il n'y a
  pas de ligne à déplacer dans `installer-poste.ps1`, et le script du pilote ne change pas ;
- une installation menée par une autre console **pendant** que celle-ci exécute
  `installer-demarrage.ps1` n'est pas vue ;
- une tâche `BilanPosturo-…` ajoutée à la main bloque le retrait à la relecture, après l'arrêt du
  serveur : à dire au support ;
- la suppression récursive n'efface rien derrière une jonction sous Windows PowerShell
  5.1.26100 (mesuré, run 50981250015) ; **Windows 10 n'est pas mesuré** (fiche §11.5).

## Notes d'implémentation — e4 (22 décembre 2026)

Deux défauts relevés en CI après e2. Branche `c3-t3e4-carte-reseau`, sur `c3-t3e2-retour`.
Ces notes **priment** sur le point 2 des notes d'e1 et le point 5 de ses corrections quant à la
façon de relever les cartes ; les règles de choix qu'ils posent ne changent pas.

1. **Cause prouvée** (run 51144371547, puis essai rouge 51172784766). `Get-NetIPConfiguration` est
   une fonction de Windows qui décrit toutes les cartes dans un même appel. Le journal porte
   `Cannot convert the "System.Object[]" value` sur
   `$IPConfig.NetAdapter = $Adapters | where InterfaceIndex …`, et la carte sort sans état : deux
   adaptateurs au même numéro sont la cause. L'erreur n'arrête que l'instruction. Sans `try`, `-ErrorAction SilentlyContinue` la retient ; sous le `try` d'un appelant, PowerShell
   la lève sans consulter la préférence, et **toutes** les cartes sont perdues.
2. **`preparer-poste.ps1` ne l'appelle plus.** Les routes par défaut IPv4 (`Get-NetRoute`) désignent
   les cartes, lues une à une par `Get-NetAdapter` et `Get-NetIPAddress`, chaque lecture sous son
   propre `try`. Une carte virtuelle sans passerelle, comme celle qui a fait échouer la CI, n'est
   plus lue du tout : elle n'entrait pas dans le choix.
3. **Deux adaptateurs au même numéro** valent « carte illisible » : rien ne dit lequel est le bon.
4. **Le refus total ne recopie plus l'erreur** de Windows à la suite de sa phrase : elle reste dans
   l'avertissement affiché au-dessus.
5. **Les erreurs `CmdletizationQuery_NotFound*`** restent écartées (notes d'e1).
6. **Test intermittent de C5-T2** (`ArretCoteClient`, run 51151598374) : le faux serveur écrivait
   `arret.reponse` en un seul essai, refusé par Windows quand le client le lit. Le vrai serveur
   reprend (`ecrire_atomiquement_patient`, 40 essais à 50 ms) : seul le test change.
   **Portée dans le produit** (lue dans `maj.py`, non mesurée ; précisée par l'audit) : la même
   course existe, absorbée par ces reprises. Si un lecteur tenait le fichier environ 2 s,
   `ecrire_reponse_arret` tairait l'échec :
   - *« accepte » perdu seul* : sans effet si « arrete » arrive dans le délai de réponse, le client
     le lit au même jeton ;
   - *« arrete » perdu* : `ARRET_SANS_REPONSE`, et `appliquer_trio` relance dans le même passage,
     l'acceptation étant connue ;
   - *les deux perdus* : même code, et c'est le drapeau `arret_en_cours` qui fait relancer ;
   - *« refuse » perdu* : le serveur n'a pas quitté, la relance est sans effet.
   Dans les trois derniers cas la mise à jour est remise, et aucun fichier n'est remplacé.
7. **Résidu** : si `Get-NetRoute` lui-même échoue, aucune carte n'est relevée et le refus total
   s'affiche ; aucune lecture de secours.
8. **Carte virtuelle retenue** (audit, F-1). Adaptateur non matériel (`HardwareInterface` faux) ou
   route sans passerelle (`NextHop` 0.0.0.0) : avertissement **avant** la confirmation, que la carte
   soit seule, choisie au menu ou désignée par `-Adresse`. Ni refus ni menu imposé : un commutateur
   Hyper-V externe porte l'adresse du cabinet. Une propriété absente ne déclenche rien.
9. **Menu d'un relevé incomplet** (F-2) : si la carte du cabinet n'y est pas, n'en choisir aucune,
   désactiver les cartes virtuelles inutilisées ou couper le VPN, redémarrer, relancer. Le refus du
   numéro et le refus total le disent aussi ; aucune ligne de commande au double-clic.
10. **Passerelle** (F-3) : celle de la carte retenue, et de sa route de plus faible `RouteMetric`
    (la métrique d'interface est la même pour les routes d'une carte).
