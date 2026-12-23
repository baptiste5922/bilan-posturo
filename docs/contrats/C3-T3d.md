# Contrat C3-T3d — Préparer un poste nu

**Chantier :** C3  **Effort estimé :** L au total, **découpé en trois livraisons** : d1 (M), d2 (M), d3 (S)  **Date :** 2026-12-17
**Process :** Complet, pour chacune des trois (écrit sur le poste d'un client)
**Décisions bloquantes :** aucune. D1 (a), D2 (iii), D3 (réservation dans la box) et D6
(identité importée) ont été tranchées le 17 décembre 2026 (`docs/contrats/C3-T3.md`,
« Décisions à prendre »). D4 et D5 restent ouvertes et ne touchent pas cette tranche.
**Une règle de calendrier, non bloquante, à faire respecter par Baptiste** (§11) : ne pas
fusionner d1 entre la répétition sur VM de la mise à niveau du pilote (C1-T4b) et cette
mise à niveau elle-même, prévue vers le 26 décembre.

> **Découpage.** La ligne C3-T3d du tableau des tranches de `docs/contrats/C3-T3.md`
> réunit cinq livrables (Python, certificat, magasin, identité, adresse), plus trois
> reliquats de C3-T3b. Ensemble, c'est un L. Les trois livraisons ci-dessous se
> fusionnent **l'une après l'autre, chacune avec son audit et sa revue**, dans cet ordre.
> Toutes sont décrites ici parce qu'elles partagent un même script, des décisions et des
> fichiers ; les critères (§8) et les tests (§9) sont rangés par livraison.
>
> | Livraison | Livre | Effort | Ce que la CI prouve | Ce que seule la VM prouve |
> |---|---|---|---|---|
> | **d1 — Reliquats et Python embarqué** | F1, F2, `installation.py` et `generer_autorite.py` dans `PIECES_INDISPENSABLES` ; épinglage et rapatriement du Python embarqué ; `preparer-poste.ps1` étapes 0 à 2 ; preuve en CI que `serveur.py` démarre sous le `._pth` | M | Tout, sauf F1 sur un vrai poste | F1 avec le service Serveur arrêté (aussi en CI), lancement sur un Windows 11 sans aucun Python |
> | **d2 — Adresse, certificat, magasin** | Adresse, MAC et passerelle affichées, réservation confirmée (D3) ; certificat obtenu sans ligne de commande ; contraintes de nom sur une autorité neuve ; autorité dans `Cert:\LocalMachine\Root` ; dossier « Pour la tablette » (D5 voie (a)) | M | Enchaînement, empreintes des roues, contraintes acceptées par OpenSSL et par la réémission C3-T2b | **Chrome Android sur un appareil réel** accepte l'autorité qui porte les contraintes |
> | **d3 — Identité importée et paquet poste nu** | `serveur.py --config --identite` ; `faire-paquet.sh --poste-nu --atelier` ; bout en bout en CI (préparation, puis `installer-demarrage.ps1`, puis `/sante`) ; fiche d'essai | S | Bout en bout, hors saisie du mot de passe | La saisie par le praticien, le chronométrage, la tablette |
>
> **Empilement (21 décembre 2026).** **d3 est empilée sur d2** : la branche `c3-t3d3-identite` part de
> `c3-t3d2-adresse-certificat` (`560751b`), parce que l'étape 4 de `preparer-poste.ps1`, la fabrication
> du paquet poste nu et le bout en bout s'appuient sur l'étape 3 et les étapes 5 à 9 (adresse, roues,
> certificat, magasin) de d2. **Il faut fusionner d2 avant d3** ; fusionner d3 seule ferait entrer d2
> avec elle.
>
> **C3-T3d est livrée** quand d1, d2 et d3 sont fusionnées. La partie VM (fiche
> `docs/essais/C3-T3d-windows.md`, critère 8.d3.7) **ne conditionne pas la fusion, mais
> l'envoi d'un paquet au prospect**, comme 8.11 de C3-T3b.

## 1. Objectif

Aujourd'hui, installer sur un PC neuf exige qu'un opérateur installe Python pour tous les
utilisateurs, `pip install cryptography`, tape `generer_autorite.py <adresse>`, recopie
sept champs d'identité dans `serveur.py --config` et importe l'autorité à la main. Après
C3-T3d, un script `preparer-poste.ps1`, livré dans un paquet « poste nu », fait tout cela
sur un Windows sans Python, sans réseau et sans ligne de commande tapée : il pose un
Python embarqué épinglé, fait confirmer la réservation DHCP, importe l'identité préparée à
l'atelier, laisse le praticien saisir seul son identifiant et son mot de passe, fabrique
le certificat et pose l'autorité dans le magasin du PC. Il s'arrête juste avant
`installer-demarrage.ps1`, que C3-T3e enchaînera.

## 2. Pourquoi

- **Le premier prospect s'installe à distance.** Chaque commande tapée au téléphone est
  une erreur possible et un quart d'heure de séance ; la feuille de route vise moins de
  20 minutes, sans ligne de commande ni manipulation de certificat
  (`docs/ROADMAP.md`, C3-T3, critères). `docs/projection.md` §2, verrou n°2 : « Il n'y a
  qu'un installateur », qui exige Python, une autorité, un certificat posé à la main et
  une configuration en ligne de commande.
- **D2 = (iii), Python embarqué.** Un Python posé par l'installateur sous
  `C:\Program Files\` est hors de portée d'un compte ordinaire dès son extraction ; il
  supprime le défaut de l'installateur de python.org (« pour l'utilisateur seul »), que
  C3-T3b refuse et qui reste le risque n°1 de son §12. Contrepartie acceptée :
  l'éditeur porte les correctifs de Python, par réinstallation dans un dossier versionné
  neuf, jamais par `maj.py`.
- **Le `._pth` de la distribution embarquée change le chargement des modules.** Il active
  le mode isolé : `PYTHONPATH` est ignoré, `site` n'est pas importé et, à ce que dit la
  documentation, le dossier du script n'entre pas dans `sys.path`. `serveur.py` importe
  `paquet_signe` et `licence` en tête de fichier (`serveur/serveur.py:97`, `:102`) sans
  insérer son dossier, contrairement à `maj.py:117-119` et `installation.py:54-56`. Si la
  documentation dit vrai, la tâche SYSTEM tomberait au démarrage sur `ModuleNotFoundError`
  : le cabinet serait à l'arrêt dès le premier matin. D2 demande de **le prouver en CI**.
- **D6, l'identité vient de l'atelier.** `identite-cabinet.json` sort de l'atelier validé
  (`outils/atelier/LISEZMOI.md:135`) ; le recopier champ par champ au téléphone est la
  source d'erreur d'un bilan mal en-tête. Le mot de passe, lui, n'est jamais connu de
  l'éditeur, même en séance d'assistance.
- **D3, la réservation dans la box.** C'est la faiblesse n°1 de la voie retenue
  (`docs/adressage.md` §3.2, §6) : une adresse qui change rend le favori, la file
  d'attente et le brouillon inatteignables. L'installateur ne touche jamais au réseau ;
  il fait poser la réservation par l'opérateur et le lui fait confirmer.
- **L'autorité dans `LocalMachine\Root`** (`C3-T3.md` §7) : le compte qui installe n'est
  pas forcément celui du praticien, et l'import dans `CurrentUser\Root` ouvre une boîte
  de dialogue. **Les contraintes de nom** (§7 du même contrat) : une autorité installée
  dans le magasin du PC et sur la tablette vaut pour tout site ; limitée au réseau local,
  sa clé volée ne vaut plus rien ailleurs.
- **Les reliquats de C3-T3b** (`docs/audits/C3-T3b.md`, « Constats restants ») : F1 et F2
  sont des faibles à traiter au plus tard ici. `installation.py` absent de
  `PIECES_INDISPENSABLES` (`serveur/maj.py:263-267`) laisserait passer un paquet de mise
  à jour qui ne le porte pas ; d2 y ajoute en plus un import de `generer_autorite.py`.

## 3. État actuel

Vérifié sur `main` à `49f5a00`. Arbre : `docs/ROADMAP.md` et `docs/contrats/C3-T3.md`
modifiés (décisions du 17 décembre, non commitées), trois vidéos non suivies.

- **`installer-demarrage.ps1` (405 l.)** prend `-Python <pythonw.exe>` (l. 41, 86-96),
  sinon `Get-Command pythonw.exe`. Il exige `config.json` (l. 72-74) : il suppose donc
  identité, mot de passe **et** certificat déjà posés. Ordre : `controler` (l. 127) →
  chiffrement → sortie de `-Verifier` (l. 187-195) → `proteger-racine` (l. 224) → sonde
  SYSTEM (l. 240-277) → tâches → pare-feu → `sonder-sante` (l. 390) → affichage des
  adresses IPv4 (l. 397-403). **Il ne change pas dans C3-T3d.**
- **`serveur/installation.py` (922 l.)** : `COMMANDES_A_EFFET = ("proteger-racine",
  "sonder-depot")`, `COMMANDES_EN_LECTURE = ("controler", "sonder-sante")` (l. 63-64).
  `controler_python` (l. 576-614) juge le dossier de `pythonw.exe` en entier, ses
  parents, les liens **de son propre chemin** (`liens_dans_le_chemin`, l. 387-407) et
  `pyvenv.cfg`. `controler_parents_de_la_racine` (l. 617-630) juge les **droits** des
  parents lexicaux de la racine, **pas les liens** : c'est F2. `proteger_racine`
  (l. 742-818) ne cherche les liens que **sous** la racine (l. 750-769). `lire_config`
  (l. 416) refuse sans `config.json`. `refuser_hors_cabinet` (l. 646-653) : Windows
  seulement, jamais dans un dossier qui contient `.git`.
- **`demarrer-serveur.bat` (38 l.)** juge l'élévation par `net session` (l. 17-18) : F1.
  Gardé par `defauts_du_lanceur_manuel` (`tests/test_scripts_installation.py:1230-1245`,
  qui exige la chaîne `net session`), une mutation (l. 1409) et la classe réelle
  `LanceurManuelSousWindows` (l. 1954-1991).
- **`serveur/serveur.py`** : imports locaux en tête sans insertion de chemin (l. 97,
  l. 102) ; `RACINE` l. 105. `CONFIG_DEFAUT` l. 561, `CLES_CABINET` l. 604 (sept clés),
  `charger_config` l. 626, `valider_logo(chemin, racine_web=None)` l. 909,
  `saisir_cabinet` l. 957 (un `input` par clé), `definir_mot_de_passe` l. 982-1013
  (`input` pour l'identifiant, deux `getpass`, `json.dump` non atomique l. 1009),
  `identite_renseignee` l. 1714, `lire_certificat(chemin)` l. 1886 (rend `expire_le` et
  `adresses`, ne lève jamais), `main` l. 4274-4283 (seule option : `--config`).
- **`serveur/maj.py`** : `PIECES_INDISPENSABLES` l. 263-267 sans `installation.py` ni
  `generer_autorite.py`. `controler_destinations` (l. 874-879) refuse en
  `CHEMIN_PROTEGE` tout chemin hors de `PREFIXES_ADMIS` (`serveur/`, `formulaire/`,
  `docs/`) et de `FICHIERS_RACINE_ADMIS` (l. 257-261) : **un paquet de mise à jour qui
  contiendrait `fournitures/` ou `preparer-poste.ps1` serait refusé en entier**. D'où le
  paquet « poste nu » distinct (§7, D-d3).
- **`tests/test_maj.py:525-536`** : la garde dérivée des imports part de
  `["serveur", "maj"]` ; `installation` n'y est pas, donc ce qu'il importe non plus.
- **`serveur/generer_autorite.py` (248 l.)** : `cryptography` importé au niveau du module,
  `sys.exit` sinon (l. 30-36) ; écrit à `RACINE` calculée depuis son emplacement
  (l. 55-59) ; autorité créée seulement si absente (l. 121-142), **sans contraintes de
  nom** (l. 94-114) ; toute adresse IP acceptée (l. 154-161) ; `main()` lit `sys.argv`
  (l. 210-212) ; conseille `Cert:\CurrentUser\Root` (l. 237-238), comme
  `docs/LISEZMOI.txt:55-56`.
- **`serveur/certificat.py`** (réémission C3-T2b) recopie à l'octet les extensions du
  certificat serveur et fait vérifier le neuf par OpenSSL contre `autorite.crt`
  (`verifier_par_ssl`, l. 697) : une autorité contrainte sera donc jugée par OpenSSL à
  chaque réémission.
- **`outils/faire-paquet.sh` (200 l.)** : un argument, le client (l. 50-74) ; scripts
  Windows en CRLF (l. 95-114) ; liste `obligatoire` jugée dans l'archive (l. 169-188),
  qui porte déjà `serveur/installation.py` ; nom `BilanPosturo-AAAA-MM-JJ.zip` (l. 87),
  ignoré par Git (`.gitignore` : `BilanPosturo-*.zip`, `BilanPosturo-*/`).
- **Atelier (C9-T2)** : `identite-cabinet.json` est un objet JSON **plat** aux sept clés
  de `CLES_CABINET`, toutes chaînes (`outils/atelier/atelier.js:426-443`,
  `outils/atelier/lire_serveur.py:39-69`). La convention de nommage est jugée par
  l'atelier seul (`atelier.js:349-366`), pas par le serveur. `.gitignore` et la CI
  refusent `identite-cabinet.json` partout dans le dépôt.
- **CI** (`.github/workflows/tests.yml`) : matrice `ubuntu-24.04`, `windows-latest`,
  `macos-latest` × 3.9, 3.13 (sans macOS 3.9) ; `BILAN_CI_WINDOWS_JETABLE=1` sur
  « Run tests » sous Windows (l. 47-53) ; job `scripts-windows` qui analyse la syntaxe de
  tout `*.ps1` (l. 349-370). **Aucun Python embarqué n'est jamais exécuté.**
- **Python embarqué, relevé le 17 décembre 2026** sur `python.org` : séries 3.13.17
  (21 octobre 2026, dernière publication binaire attendue de la série), 3.14.11 et 3.15.3
  (8 décembre 2026), chacune avec un « Windows embeddable package (64-bit) ». Pour
  3.14.11 : `https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip`,
  12,1 Mo, SHA-256 publié `52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964`,
  signature Sigstore à côté. **Relevé par un outil de lecture de page : l'implémenteur le
  recopie lui-même depuis la page de publication avant de l'épingler** (étape d1.3).

## 4. Périmètre

### Dans le périmètre

**d1**
1. F1 : `demarrer-serveur.bat` juge l'élévation sur le jeton (niveau d'intégrité).
2. F2 : tout lien, jonction ou point de montage dans le chemin de la racine, ancêtres
   compris, est refusé par `controler_parents_de_la_racine`, donc par `controler`
   (et `-Verifier`) et par `proteger_racine`.
3. `serveur/installation.py` et `serveur/generer_autorite.py` dans
   `PIECES_INDISPENSABLES` ; la garde dérivée des imports part aussi d'`installation`.
4. `serveur.py` insère son propre dossier en tête de `sys.path`, comme `maj.py`.
5. Épinglage (`outils/installateur/epingles.json`) et rapatriement vérifié
   (`outils/installateur/fournitures.py`, bibliothèque standard seule, sur le Mac de
   l'éditeur et en CI, **jamais au cabinet**).
6. `preparer-poste.ps1`, étapes 0 à 2 (préalables, pose du Python embarqué, contrôle) et
   la commande `controler-poste` d'`installation.py`.
7. En CI Windows : le Python épinglé exécute `serveur.py`, `maj.py` et `installation.py`
   d'un bac, `PYTHONPATH` ignoré.

**d2**
8. Étape 3 : adresse, MAC, passerelle ; confirmation de la réservation.
9. Commande `certificat --adresse <ip>` d'`installation.py` : roues épinglées extraites
   dans un dossier temporaire protégé, `generer_autorite.py` exécuté, roues effacées.
10. `generer_autorite.py` : `main(argv=None)` ; contraintes de nom sur une autorité
    **neuve** ; refus d'une adresse hors des plages privées et de bouclage ; conseil
    `LocalMachine\Root`.
11. Étapes 5 à 9 de `preparer-poste.ps1` : protection, certificat, protection, magasin,
    « Pour la tablette ».

**d3**
12. `serveur.py --config --identite <fichier>` : identité importée, identifiant et mot de
    passe toujours saisis.
13. Étape 4 de `preparer-poste.ps1` (identité, logo, identifiants) et étape 10
    (récapitulatif, commande suivante).
14. `outils/faire-paquet.sh <client> --poste-nu --atelier <travail>` → archive
    `BilanPosturo-poste-nu-AAAA-MM-JJ.zip`.
15. Bout en bout en CI Windows ; fiche `docs/essais/C3-T3d-windows.md` ; fiches
    d'installation (`docs/LISEZMOI.txt`, `docs/READ-ME-FIRST.txt`).

### Hors périmètre

- **Tout C3-T3e** : `Installer.cmd`, `installer.ps1`, `Unblock-File`, journal
  d'installation, interruption et annulation en ordre inverse, désinstallation
  symétrique (retrait du magasin, du Python embarqué), enchaînement automatique
  `preparer-poste.ps1` → `installer-demarrage.ps1`.
- **C3-T3f** (route `/autorite.crt`) et le QR code (D4).
- Toute modification d'`installer-demarrage.ps1` et de `desinstaller-demarrage.ps1`.
- Mettre à jour le Python embarqué par `maj.py`, ou ajouter `fournitures/` ou
  `preparer-poste.ps1` à `PREFIXES_ADMIS`/`FICHIERS_RACINE_ADMIS`.
- Windows sur ARM64 (le paquet est `amd64` ; Windows 11 ARM l'émule, non mesuré), Windows
  antérieur à 10.
- Toute configuration réseau du PC (D3), toute adresse statique.
- Valider `convention_nommage` côté serveur (l'atelier le fait).
- Changer l'autorité, les clés ou le magasin du **cabinet pilote**, qui se met à niveau
  avec un Python « pour tous les utilisateurs » (D-P2) et ne lance jamais
  `preparer-poste.ps1`.
- La signature Authenticode, un exécutable empaqueté (D1 = (a)).
- Une vérification Sigstore automatisée de l'archive de python.org (l'empreinte publiée,
  recopiée et recoupée, suffit ; §7).

## 5. Fichiers touchés

| Fichier | Nature | Livraison | Remarque |
|---|---|---|---|
| `demarrer-serveur.bat` | modifié, ≤ 4 lignes | d1 | F1 ; CRLF |
| `serveur/installation.py` | modifié | d1, d2 | F2 ; `controler-poste` (d1) ; `certificat` (d2) |
| `serveur/serveur.py` | modifié | d1 (≤ 6 lignes), d3 (≤ 70 lignes) | `sys.path` (d1) ; `--identite` (d3). Rien d'autre |
| `serveur/maj.py` | modifié, ≤ 3 lignes | d1 | `PIECES_INDISPENSABLES` seulement |
| `serveur/generer_autorite.py` | modifié | d2 | `main(argv)`, contraintes, plages, conseil du magasin |
| `outils/installateur/epingles.json` | **nouveau** | d1 (Python), d2 (roues) | Seule source des versions, adresses et empreintes |
| `outils/installateur/fournitures.py` | **nouveau** | d1 | Bibliothèque standard ; `rapatrier`, `verifier` ; d3 : `identite` |
| `preparer-poste.ps1` | **nouveau**, à la racine du dépôt | d1, d2, d3 | UTF-8 avec BOM, CRLF, messages sans accents comme `installer-demarrage.ps1` |
| `outils/faire-paquet.sh` | modifié | d1, d3 | d1 : `generer_autorite.py` dans `obligatoire` ; d3 : `--poste-nu --atelier` |
| `.github/workflows/tests.yml` | modifié | d1 | Pas « Fetch pinned embedded Python » sur Windows, variable `BILAN_FOURNITURES` |
| `tests/test_installation.py` | modifié | d1, d2 | F2 ; `controler-poste` ; `certificat` |
| `tests/test_scripts_installation.py` | modifié | d1, d2, d3 | Garde F1 ; gardes d'ordre de `preparer-poste.ps1` |
| `tests/test_poste_nu.py` | **nouveau** | d1, d2, d3 | Épingles, Python embarqué réel, `generer_autorite`, `--identite`, bout en bout |
| `tests/test_maj.py` | modifié, 1 ligne | d1 | Départ de la fermeture des imports |
| `tests/test_paquet.py` | modifié | d1, d3 | `generer_autorite.py` obligatoire ; paquet poste nu |
| `tests/test_certificat.py` | modifié | d2 | Réémission sous une autorité contrainte |
| `docs/LISEZMOI.txt`, `docs/READ-ME-FIRST.txt` | modifiés | d2, d3 | `LocalMachine\Root` ; section « Poste nu » |
| `docs/essais/C3-T3d-windows.md` | **nouveau** | d1 (F1, F2, poste sans Python), d2 (tablette), d3 (bout en bout) | Par Baptiste, sur VM et appareil réel |
| `docs/architecture-serveur.md` | modifié, 2 lignes | d1 | `sys.path` de `serveur.py` ; `installation.py` dans les pièces |
| `docs/ROADMAP.md` | modifié | d1, d2, d3 | État de chaque livraison sous « ### C3-T3 » |
| `docs/audits/C3-T3d{1,2,3}.md`, `…-mises-en-echec.md` | nouveaux | à l'implémentation | |

## 6. Plan d'implémentation

Une branche par livraison : `c3-t3d1-python-embarque`, `c3-t3d2-certificat`,
`c3-t3d3-identite`. Avant toute mutation, copie des fichiers du §5 hors du dépôt ;
restauration par `cp`. **Ne jamais lancer `serveur.py`, `maj.py`, `generer_autorite.py`
ni un `.ps1`/`.bat` depuis le dépôt** : tout essai se fait dans un bac copié par
`git ls-files -z`, à la racine du volume sous Windows (C3-T3 §13).

### d1 — Reliquats et Python embarqué

1. **F1.** Dans `demarrer-serveur.bat`, remplacer `net session >nul 2>&1` (l. 17) par
   `whoami /groups | findstr /c:"S-1-16-12288" /c:"S-1-16-16384" >nul 2>&1` (niveau
   d'intégrité élevé ou système du jeton ; SID non traduits). Le bloc l. 18-28 ne change
   pas. `defauts_du_lanceur_manuel` exige `S-1-16-12288` et refuse `net session` ; la
   mutation l. 1409 devient « niveau d'intégrité retiré ». Dans
   `LanceurManuelSousWindows`, un test arrête `LanmanServer` (`Stop-Service -Force`,
   seulement si `BILAN_CI_WINDOWS_JETABLE=1`), joue le cas « console administrateur sans
   chemin » et redémarre le service dans un `addCleanup`. *Bon si* : sous la mutation
   « `net session` rétabli », ce test rougit en CI ; sans elle, il passe.

   > **Note du 18 décembre 2026 (C3-T3d1, run 50057781939) : prémisse réfutée.** Arrêter
   > `LanmanServer` ne fait **pas** échouer `net session` : le service démarre sur déclencheur et
   > `net session` le relance (code 0 après `Stop-Service`). Le cas réel est le service
   > **désactivé** : le test `LanceurManuelSousWindows` (et la fiche d'essai
   > `docs/essais/C3-T3d-windows.md` §3) fait `Set-Service -StartupType Disabled` avant
   > `Stop-Service`, lit le type d'origine d'abord, et le rétablit puis redémarre le service.
   > Le texte ci-dessus est conservé tel qu'écrit le 17 décembre.

2. **F2.** En tête de `controler_parents_de_la_racine` (`installation.py:617`), avant
   toute lecture de droits : `liens = liens_dans_le_chemin(os.path.abspath(racine))` ;
   s'il en trouve, `Refus` qui nomme le dernier segment du premier lien (jamais le
   chemin complet) et demande d'installer « par son chemin réel, à la racine d'un
   disque ». *Bon si* : test pur sous `os.path.realpath(tempfile.mkdtemp())` (sous macOS,
   `/var` est lui-même un lien) avec un lien symbolique parent, refusé ; témoin sans lien,
   accepté (faux `lire`/`proprietaire`, comme les tests existants) ; en CI Windows, une
   jonction (`mklink /J`) dans le chemin d'un bac fait refuser `installer-demarrage.ps1
   -Verifier`, sans tâche ni règle ensuite.

3. **Épingles.** `outils/installateur/epingles.json` :
   ```json
   {"version": 1,
    "python": {"version": "3.14.11", "fichier": "python-3.14.11-embed-amd64.zip",
               "url": "https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip",
               "sha256": "<64 hexa>", "pth": "python314._pth"},
    "roues": []}
   ```
   L'empreinte est **recopiée de la page de publication** de python.org, puis recoupée
   par un calcul local sur le fichier téléchargé ; l'URL de la page est notée dans
   l'audit. `outils/installateur/fournitures.py` (bibliothèque standard, `urllib`
   avec vérification TLS par défaut) : `rapatrier --vers <dossier>` télécharge ce qui
   manque **dans un fichier temporaire**, le garde seulement si son SHA-256 est l'épinglé,
   n'écrase jamais un fichier déjà vérifié ; `verifier --dans <dossier>` recalcule tout ;
   codes 0, 1, 2. Refuse un `<dossier>` situé dans le dépôt. *Bon si* : tests purs
   (serveur HTTP local de test, empreinte fausse → fichier absent ensuite et code 1).

4. **`serveur.py` trouve ses voisins sous le `._pth`.** Avant `import paquet_signe`
   (l. 97), insérer son propre dossier en tête de `sys.path`, au motif exact de
   `maj.py:117-119` (nom de constante libre, différent de `RACINE`). *Bon si* :
   `git diff --numstat main -- serveur/serveur.py` ≤ 6 ajouts, la suite existante passe.

5. **Pièces indispensables.** Ajouter `serveur/installation.py` et
   `serveur/generer_autorite.py` à `PIECES_INDISPENSABLES` ; `tests/test_maj.py:528`
   part de `["serveur", "maj", "installation"]` ; `faire-paquet.sh` ajoute
   `serveur/generer_autorite.py` à `obligatoire`. *Bon si* : retirer l'une des deux
   pièces de la liste rougit le test dérivé (après d2, qui crée l'import de
   `generer_autorite` ; en d1, ajouter dès maintenant un test explicite :
   tout `serveur\\<nom>.py` cité par un `.ps1` ou `.bat` de la racine est une pièce
   indispensable, motif lu dans les scripts).

6. **Relevé en CI des droits d'un dossier créé sous `C:\Program Files`.** Pas temporaire
   (comme l'étape 1 de C3-T3b) : créer `C:\Program Files\BilanPosturo\essai`, y extraire
   l'archive, imprimer `icacls /save` et le propriétaire, avant et après
   `icacls <d> /setowner *S-1-5-32-544 /T /C` puis `icacls <d> /reset /T /C`. *Bon si* :
   les SDDL sont recopiés en constantes dans `tests/test_installation.py` avec le numéro
   d'exécution, `droits_en_trop` les juge vides après normalisation, et le pas est retiré.

7. **`controler-poste --python <pythonw.exe>`** dans `installation.py`, ajoutée à
   `COMMANDES_EN_LECTURE` : `controler_python(python)` puis
   `controler_parents_de_la_racine(racine)` (donc F2). Lecture seule, **n'exige pas
   `config.json`**. Refuse hors Windows. *Bon si* : tests purs ; `main` rend 2 sur usage
   incorrect.

8. **`preparer-poste.ps1`, étapes 0 à 2.** `#Requires -RunAsAdministrator`,
   `$ErrorActionPreference = "Stop"`, racine = `$PSScriptRoot` (même règle que
   `installer-demarrage.ps1:56-63`).
   - **Étape 0, préalables** : `serveur\serveur.py`, `serveur\installation.py` et
     `fournitures\epingles.json` présents ; Windows ≥ 10
     (`[Environment]::OSVersion.Version.Major -ge 10`) ; `ucrtbase.dll` dans
     `System32` ; architecture `AMD64`. Sinon refus, rien n'est touché.
   - **Étape 1, Python embarqué** : cible `$env:ProgramFiles\BilanPosturo\python-<version>`.
     Si elle existe, elle est **réutilisée telle quelle** (jamais réécrite : la tâche
     peut l'exécuter). Sinon : `Get-FileHash -Algorithm SHA256` de l'archive de
     `fournitures\` contre l'épingle (refus sinon) ; `python-<version>.partiel` effacé
     s'il traîne ; `Expand-Archive` dedans ; présence du fichier `pth` épinglé (refus
     sinon : sans lui, l'isolement n'existe pas) ; normalisation des droits de
     `BilanPosturo` et du `.partiel` relevée à l'étape 6 ; `Rename-Item` vers le nom
     final. Le `._pth` n'est **jamais** modifié.
   - **Étape 2** : `& "<cible>\python.exe" -B serveur\installation.py controler-poste
     --python "<cible>\pythonw.exe"` ; code ≠ 0 → refus.
   *Bon si* : la garde statique (étape 10) passe ; l'exécution réelle de l'étape 9 passe.

9. **Preuve en CI** (`tests/test_poste_nu.py`, classe `PythonEmbarqueSousWindows`) :
   - pas de workflow Windows « Fetch pinned embedded Python » avant « Run tests » :
     `python outils/installateur/fournitures.py rapatrier --vers $env:RUNNER_TEMP\fournitures`,
     puis `BILAN_FOURNITURES` posée pour « Run tests » ;
   - la classe se saute hors Windows ; sous `GITHUB_ACTIONS`, l'absence de
     `BILAN_FOURNITURES` ou de `BILAN_CI_WINDOWS_JETABLE` est un **échec**, pas un saut ;
   - bac à la racine du volume, copie `git ls-files -z` + `fournitures\` ; jouer
     `preparer-poste.ps1` jusqu'à l'étape 2 (un paramètre `-ArreterApres <n>`, réservé
     aux tests et à C3-T3e, est admis) ;
   - avec `<cible>\python.exe -B` : `serveur\serveur.py --option-inconnue` rend **2**
     sans `ModuleNotFoundError` dans la sortie ; idem `serveur\maj.py --option-inconnue`
     et `serveur\installation.py` sans argument ; avec `PYTHONPATH` vers un dossier qui
     contient un faux `paquet_signe.py` (qui écrit `PIEGE`), `PIEGE` n'apparaît pas ;
   - nettoyage : `C:\Program Files\BilanPosturo` retiré, bac retiré.
   *Bon si* : les deux jobs Windows affichent la classe en `ok`. **Puis la mutation M-d1.4**
   (insertion de l'étape 4 retirée) doit faire rendre 1 avec `ModuleNotFoundError`. Si
   elle ne rougit pas, la documentation du `._pth` est fausse sur ce point : le consigner
   dans l'audit, garder l'insertion (trois lignes, même motif que `maj.py`) et corriger
   §2 de ce contrat.

10. **Garde statique de `preparer-poste.ps1`** (`tests/test_scripts_installation.py`) :
    BOM et CRLF ; `#Requires -RunAsAdministrator` ; l'étape 2 précède la première
    écriture hors de `Program Files\BilanPosturo` ; aucun appel à `pip`, `Invoke-WebRequest`,
    `Start-BitsTransfer`, `curl`, `Set-NetIPAddress`, `New-NetIPAddress`,
    `Set-DnsClientServerAddress`, `netsh`. *Bon si* : chacune rougit sur sa mutation.

11. **Fiche** `docs/essais/C3-T3d-windows.md`, partie d1 : VM Windows 11 Pro neuve, **sans
    aucun Python** (`where python` ne trouve que l'alias du Store ou rien) ; étapes 0 à 2 ;
    F1 avec `Stop-Service LanmanServer` ; F2 avec une jonction.

### d2 — Adresse, certificat, magasin

12. **Étape 3, l'adresse (D3).** Interfaces `Up` qui ont une passerelle IPv4 par défaut
    (`Get-NetIPConfiguration`). Zéro → refus « PC non relié au réseau du cabinet ». Plus
    d'une → refus, sauf `-Adresse <ip>` qui en désigne une. Une adresse hors de
    `10/8`, `172.16/12`, `192.168/16` → refus. Afficher l'adresse, l'adresse MAC de la
    carte, la passerelle et la consigne : « réserver cette adresse pour cette MAC dans la
    box (interface d'administration : http://<passerelle>) ». Si `PrefixOrigin` vaut
    `Manual`, avertir que l'adresse est posée sur le PC, contraire à `docs/adressage.md`.
    Demander de taper `oui` ; le commutateur `-ReservationFaite` remplace la question
    (C3-T3e, CI). Aucune de ces valeurs n'est écrite sur disque par ce script.

13. **`generer_autorite.py`.** `main(argv=None)` (défaut : `sys.argv[1:]`). Une constante
    `PLAGES_PERMISES` (les trois plages privées IPv4, `127.0.0.0/8`, `::1/128`,
    `fc00::/7`) et `NOM_PERMIS = "localhost"`, **seule source** de deux usages :
    `noms_alternatifs` refuse toute adresse hors de ces plages (message qui la cite,
    `sys.exit` comme aujourd'hui) ; `creer_autorite` ajoute `x509.NameConstraints(
    permitted_subtrees=[…], excluded_subtrees=None)`, **critique**, si
    `CONTRAINTES_DE_NOM = True` (constante de retour arrière, §11). Une autorité
    **existante** n'est jamais touchée. Le conseil final cite
    `Cert:\LocalMachine\Root`. *Bon si* : tests avec `cryptography` (sautés proprement
    sans elle, joués en CI) : extension présente et critique sur une autorité neuve,
    absente sur une autorité relue ; `8.8.8.8` refusée, `192.168.1.13` et `127.0.0.1`
    acceptées.

14. **Réémission sous une autorité contrainte** (`tests/test_certificat.py`) : une
    autorité contrainte, un certificat serveur `localhost` + `192.168.1.13`, réémis par
    `certificat.reemettre` puis accepté par `verifier_par_ssl`. *Bon si* : vert ; et
    avec un certificat serveur portant `8.8.8.8` (fabriqué par le test, hors de
    `generer_autorite`), `verifier_par_ssl` refuse.

15. **Commande `certificat --adresse <ip>`** dans `installation.py`, ajoutée à
    `COMMANDES_A_EFFET` (donc `refuser_hors_cabinet`) :
    - **saut** si `autorite.crt`, `autorite-cle.pem` et le certificat de la clé
      `certificat` existent et que `serveur.lire_certificat` y trouve l'adresse et une
      échéance à plus de 30 jours : « certificat existant conservé » ;
    - sinon : lire `fournitures\epingles.json` ; chaque roue de `roues` présente dans
      `fournitures\roues\` avec son SHA-256, **aucun fichier en plus** ; sinon refus ;
    - effacer tout `.roues-*` laissé à la racine ; `tempfile.mkdtemp(prefix=".roues-",
      dir=racine)` ; refus si `defauts_de_droits(dossier, "arbre")` n'est pas vide (la
      racine est déjà protégée, étape 16) ; extraire chaque roue par `zipfile` en
      refusant tout membre absolu ou contenant `..` ;
    - `sys.path.insert(0, dossier)`, import de `generer_autorite` (un `SystemExit` à
      l'import devient `Refus` « roues incomplètes »), `generer_autorite.main([adresse])` ;
      code ≠ 0 → refus ;
    - `shutil.rmtree` du dossier dans un `finally`.
    Les roues épinglées sont `cryptography` (roue `abi3` `win_amd64` compatible 3.14) et
    ses dépendances d'exécution sous Windows (`cffi` en `cp314-win_amd64`,
    `pycparser`), versions exactes au choix de l'implémenteur, ajoutées à
    `epingles.json`. *Bon si* : tests purs du tri des roues et de l'extraction
    (empreinte fausse, fichier en trop, membre `../x`) ; refus hors Windows.

16. **`preparer-poste.ps1`, étapes 5 à 9** (l'étape 4 vient en d3 ; en d2 la CI pose
    `config.json` elle-même) :
    - 5 : `installation.py proteger-racine` (la racine devient non modifiable par un
      compte ordinaire **avant** que des clés y soient écrites) ;
    - 6 : `installation.py certificat --adresse <ip>` ;
    - 7 : `installation.py proteger-racine` de nouveau (les clés neuves deviennent
      réservées à SYSTEM et aux administrateurs) ;
    - 8 : `Import-Certificate -FilePath autorite.crt -CertStoreLocation
      Cert:\LocalMachine\Root`, puis présence vérifiée par l'empreinte
      (`X509Certificate2.Thumbprint`) sous `Cert:\LocalMachine\Root\<empreinte>` ; refus
      sinon. Idempotent ;
    - 9 : `[Environment]::GetFolderPath("CommonDesktopDirectory")\Pour la tablette\` reçoit
      `autorite.crt` et `Installer sur la tablette.txt` (les deux lignes Android de
      `generer_autorite.py:235-236`, en clair). Jamais une clé.
    *Bon si* : la garde statique vérifie l'ordre 5 → 6 → 7 → 8 et l'absence de
    `CurrentUser\Root`.

17. **Exécution réelle** (`tests/test_poste_nu.py`, `CertificatSousWindows`) : bac avec
    un `config.json` écrit par le test (mot de passe haché), étapes 0 à 9 avec
    `-ReservationFaite -Adresse <adresse de l'interface relevée par le test>`. Vérifier :
    autorité contrainte ; empreinte dans `LocalMachine\Root` ; aucun `.roues-*` ; aucune
    trace de `cryptography` sous `C:\Program Files\BilanPosturo` ; `autorite-cle.pem`,
    `cle.pem`, `config.json` réservés à SY et BA ; seconde exécution : « certificat
    existant conservé », même empreinte. Nettoyage : retrait de l'autorité du magasin par
    empreinte, du dossier public, de `Program Files\BilanPosturo`, du bac.

18. **Fiche**, partie d2 : sur VM, Chrome **et** Edge ouvrent
    `https://localhost:<port>/etat` sans avertissement ; sur une **tablette Android
    réelle**, l'autorité contrainte s'installe depuis « Pour la tablette » et Chrome
    ouvre `https://<adresse>:<port>/` sans avertissement. Échec → §11, d2.

> **Notes d'implémentation de d2 (20 décembre 2026) — écarts au texte ci-dessus, consignés au
> lieu d'être absorbés.**
>
> 1. **Étape 15 : le générateur tourne dans un processus fils, pas par un `import` dans le
>    processus d'`installation.py`.** Sous Windows, un `.pyd` chargé (`_rust.pyd` de `cryptography`,
>    `_cffi_backend`) ne s'efface pas tant que son processus vit : le `shutil.rmtree` du `finally`
>    échouerait, et le dossier des roues, du code, resterait à la racine. Le fils
>    (`python -I -B -X utf8 -c …`) importe le `generer_autorite` du dossier `serveur` **de la racine
>    donnée**, jamais celui d'où le module a été lancé, et rend la main avant l'effacement. La garde
>    dérivée des imports (`test_maj.py`) ne voit plus `generer_autorite` dans un `import` de
>    `installation.py` : un test dédié lit les imports du programme du fils (une chaîne, jugée par
>    `ast`) et exige que chacun soit une pièce indispensable.
> 2. **Étape 15 : `sys.path.append`, non `sys.path.insert(0, …)`.** Le dossier des roues vient en
>    dernier : rien de ce qu'il contient ne masque la bibliothèque standard ni un de nos modules.
> 3. **Étape 15 : `os.mkdir` à la place de `tempfile.mkdtemp`.** D'après la documentation d'`os.mkdir`
>    (3.13), un mode `0o700` — celui de `mkdtemp` — pose sous Windows des droits propres au compte
>    courant, non hérités de la racine protégée ; `defauts_de_droits` jugerait ce compte « non sûr ».
>    Sans `mode`, le dossier hérite de la racine, que l'étape 5 a réservée aux administrateurs, et
>    c'est cet héritage que l'on juge.
> 4. **Étape 13 : les adresses se jugent avant toute création.** Telle qu'écrite, `main` créait
>    l'autorité (clé comprise) puis refusait l'adresse : une adresse publique laissait derrière elle
>    une autorité neuve. `noms_alternatifs(adresses)` est appelée d'abord.
> 5. **Étape 13 : l'adresse refusée n'est pas répétée par `installation.py`.** Le message du
>    générateur la cite (contrat) ; le refus de `certificat` la remplace par `<adresse>`
>    (`installation.py` : « jamais d'adresse IP »).
> 6. **Audit de d2 (20 décembre 2026) : deux ajouts au périmètre, tenus par l'audit.**
>    `proteger-racine` protège et relit `fournitures\` quand il existe (le contrat ne le
>    prévoyait pas : un paquet extrait sans élévation le laissait à un compte ordinaire), et
>    `certificat` le juge avant toute lecture (`controler_les_fournitures`). Les deux clés que le
>    générateur écrit sont créées vides puis réservées à SY et BA (`reserver_les_cles`) AVANT son
>    lancement : l'étape 7 reste, pour le reste de la racine, et aucun octet de clé n'est écrit sous
>    un droit plus large. **Réserve** (réaudit, versée à la ROADMAP, « fenêtre du fichier vide ») :
>    le fichier existe vide, aux droits hérités, le temps des trois `icacls` ; un descripteur qu'un
>    programme déjà actif dans une session ordinaire y aurait ouvert dans cet intervalle resterait
>    valable et lirait la clé écrite ensuite. À reprendre avant l'envoi au prospect.
> 7. **M4 de la revue de d1 : cache et trois essais** pour les fournitures de la CI Windows,
>    et `lancer_powershell` retire `PSModulePath` **par défaut**, pour toutes les classes.

### d3 — Identité importée et paquet poste nu

19. **`serveur.py --config --identite <fichier>`.** `argparse` : `--identite` n'est
    admis qu'avec `--config` (sinon erreur d'usage, code 2). Fonction pure
    `lire_identite_importee(chemin)` : fichier ≤ 64 Kio, JSON UTF-8, objet, **clés
    exactement `CLES_CABINET`** (une clé en trop ou manquante est nommée, jamais une
    valeur), toutes chaînes, `identite_renseignee` vraie ; sinon `ValueError` au message
    français, et `definir_mot_de_passe` rend 1 **sans écrire** `config.json`. Avec
    `--identite`, `saisir_cabinet` n'est pas appelée ; l'identifiant (`input`) et le mot de
    passe (deux `getpass`) sont demandés comme aujourd'hui ; l'avertissement de logo
    (l. 1001-1006) reste. Le récapitulatif affiche « Identité du cabinet importée
    (7 champs) » et **aucune valeur d'identité**. Sans `--identite`, comportement
    inchangé : mêmes clés, mêmes valeurs, mêmes phrases ; seuls les sauts de ligne de `config.json`
    sont toujours LF (écriture binaire, voulue : voir la note 6, sous Windows le mode texte donnait CRLF). *Bon si* : `git diff --numstat` ≤ 70 ajouts ; tests purs
    avec `input`/`getpass` simulés, sous `-O` aussi.

20. **Étape 4 de `preparer-poste.ps1`.** Si `config.json` existe avec un `mot_de_passe`
    non vide : étape sautée, « identifiants déjà posés, config.json conservé ». Sinon :
    `fournitures\identite-cabinet.json` absent → refus ; si sa clé `logo` commence par
    `images/cabinet/`, copier `fournitures\cabinet\<nom>` vers
    `formulaire\images\cabinet\<nom>` ; puis `& "<cible>\python.exe" -B
    serveur\serveur.py --config --identite fournitures\identite-cabinet.json` au premier
    plan (le praticien tape). Code ≠ 0 → refus. Étape 10 : récapitulatif (Python, adresse
    réservée, autorité posée, dossier « Pour la tablette ») et la commande exacte
    `.\installer-demarrage.ps1 -Python "<cible>\pythonw.exe"`.

21. **Paquet poste nu.** `faire-paquet.sh <client> --poste-nu --atelier <travail>` (les
    deux options ensemble ou aucune ; `<travail>` hors du dépôt, refus sinon). Fabrique
    l'archive standard **puis** une seconde, `BilanPosturo-poste-nu-AAAA-MM-JJ.zip`, qui
    y ajoute `preparer-poste.ps1` (CRLF), `fournitures/epingles.json`, l'archive Python
    et les roues (par `fournitures.py rapatrier` vers un cache **hors du dépôt**,
    `$BILAN_CACHE_FOURNITURES` ou `~/.cache/bilan-posturo/fournitures`, puis `verifier`),
    `fournitures/identite-cabinet.json` et le logo désigné, par `fournitures.py identite
    --atelier <travail> --vers <dossier>` (mêmes règles qu'à l'étape 19, en important
    `serveur` comme `outils/atelier/lire_serveur.py`). Ajout à `obligatoire` pour cette
    archive. L'archive standard ne change pas. *Bon si* : 8.d3.4.

22. **Bout en bout en CI** (`tests/test_poste_nu.py`, `PosteNuSousWindows`) : bac poste nu
    (`fournitures\` complète, `identite-cabinet.json` fictive, `config.json` écrit par le
    test puisque `getpass` lit la console et non l'entrée standard), étapes 0 à 10, puis
    `installer-demarrage.ps1 -Python "<cible>\pythonw.exe" -DerogationChiffrement "essai CI"`
    → code 0, tâche `BilanPosturo` enregistrée, `sonder-sante` accepté **avec le Python
    embarqué**. Nettoyage comme `InstallationSousWindows`, plus l'étape 17.

23. **Documents** : section « Poste nu » de `docs/LISEZMOI.txt` et `docs/READ-ME-FIRST.txt`
    (paquet poste nu, `preparer-poste.ps1` en console administrateur, puis
    `installer-demarrage.ps1 -Python …`) ; `LocalMachine\Root` à la place de
    `CurrentUser\Root` (l. 55-56) ; fiche, partie d3 : sur VM neuve, chronométrage du
    paquet extrait jusqu'à `/sante`, praticien fictif qui saisit son mot de passe.

> **Notes d'implémentation de d3 (21 décembre 2026) — écarts au texte ci-dessus, consignés au
> lieu d'être absorbés.**
>
> 1. **Étape 19 : le refus précède toute saisie.** `definir_mot_de_passe(fichier)` juge l'identité
>    AVANT de demander l'identifiant, donc avant toute saisie : un fichier refusé ne fait rien taper et
>    n'écrit rien. Le message dit les clés (tronquées à 40 caractères, cinq au plus, échappées par
>    `ascii`), jamais une valeur. `serveur.py` : **+77 lignes pour un plafond de 70** (écart justifié, voir la note 6), `--identite` seulement.
> 2. **Étape 21 : `fournitures.py` gagne DEUX commandes, pas une.** `identite` (contrat) et
>    `assembler`, que le contrat n'avait pas prévue : `rapatrier` vers un cache y laisse les versions
>    d'avant, et `installation.py certificat` **refuse tout fichier en trop** parmi les roues. Copier
>    le cache entier livrerait une roue que le poste nu refuserait au premier lancement. `assembler`
>    recalcule chaque empreinte, copie EXACTEMENT le jeu épinglé et `epingles.json` à l'octet, et rien
>    d'autre.
> 3. **Étape 21 : tout se prépare avant la première copie.** L'identité, le cache et l'assemblage sont
>    jugés AVANT de fabriquer le paquet standard : un refus (atelier dans le dépôt, code 2 ; identité
>    fausse, fournitures non conformes, code 1) ne laisse ni archive ni dossier. Après la fabrication,
>    un contrôle de l'archive efface LES DEUX. Le paquet standard est lui-même jugé (aucun
>    `fournitures/`, aucun `preparer-poste.ps1`) : D-d3 se tient sur l'archive, pas sur l'intention.
>    Le paquet poste nu est la copie du standard avant son archivage, plus ses pièces propres : l'archive
>    standard est identique à l'octet, avec ou sans l'option (test).
> 4. **Étape 20 : trois ajouts de prudence.** Un `config.json` **illisible** est refusé, jamais écrasé
>    (c'est peut-être celui d'un cabinet) ; la forme du logo est jugée par le script (`\z`, car le `$`
>    de .NET accepte un saut de ligne final) avant d'en faire un chemin, et comparée par un test au
>    motif `FORME_LOGO_CLIENT` du serveur ; l'étape s'arrête sur `-ArreterApres 4`, sans effet autrement.
> 5. **Étape 22 : le bout en bout ne joue pas la saisie.** `getpass` lit la console : le test écrit
>    `config.json`, donc l'étape 4 y est jouée dans son chemin de SAUT. Ses chemins de REFUS (identité
>    fautive, absente, logo de mauvaise forme, mot de passe vide, `config.json` illisible) sont joués
>    pour de bon par `IdentiteDuPosteNuSousWindows`, avec le vrai Python embarqué, et s'arrêtent avant
>    toute saisie. **Ce que la CI ne prouve pas** : l'appel à `getpass` sous Windows, donc 8.d3.7 sur
>    VM. Pour qu'un test Windows puisse rougir alors que le bac est créé en administrateur,
>    `config.json` est d'abord laissé à un compte ordinaire (propriétaire Utilisateurs) : c'est ce
>    que laisse l'étape 4 réelle, et l'étape 5 doit le rendre à SYSTEM et aux administrateurs.
> 6. **Reprise de l'audit de sécurité de d3 (21 décembre 2026, CONFORME SOUS RÉSERVE : 1 moyen, 3
>    faibles), tous corrigés :**
>    - **Moyen — `config.json` tronqué.** Un `"praticien": "A\ud800"` est du JSON et de l'UTF-8
>      valides ; `lire_identite_importee` l'acceptait, puis `json.dump` levait au milieu de l'écriture.
>      Corrigé en deux temps : (a) l'identité est **réencodée en UTF-8 dès la validation** (une valeur
>      non encodable est un refus, avant toute saisie) ; (b) `definir_mot_de_passe` **encode tout le
>      contenu avant d'ouvrir `config.json`**. **Écart justifié :** le remplacement par fichier
>      temporaire et `os.replace` (`ecrire_atomiquement`) n'a PAS été retenu. Sous Windows, le fichier
>      remplacé reçoit les droits **hérités de la racine**, qui accorde la lecture aux comptes
>      ordinaires : `config.json`, réservé à SYSTEM et aux administrateurs par l'étape 5, perdrait sa
>      réservation à la première relance de `--config` sur un cabinet installé. L'écriture reste donc
>      sur place (les droits et l'inode sont conservés), et le seul reliquat est une panne d'entrée-sortie
>      pendant l'écriture (disque plein), comme avant d3. **Conséquence connue (revue de d3) :** l'écriture est binaire (octets UTF-8 encodés avant l'ouverture) : sous Windows,
>      `config.json` sort en LF et non plus en CRLF, avec ou sans `--identite`. Aucun lecteur ne s'en soucie (JSON), et le mode texte
>      rouvrirait l'écart d'encodage que ce correctif ferme. Éprouvé : `test_un_config_json_reserve_le_reste…`
>      (Windows, CI) rejoue la vraie fonction sur un `config.json` réservé.
>    - **Plafond des 70 lignes de `serveur.py` : 77 ajouts** (`git diff --numstat` contre d2), soit 7 de
>      plus, tous ceux du correctif ci-dessus et du `RecursionError` ci-dessous ; le contrat dit de
>      signaler plutôt que de tasser.
>    - **Faible — logo de blancs.** `fournitures.py identite` suit désormais le **verdict** de
>      `valider_logo` (chemin servi), non la chaîne brute : un champ de blancs est « pas de logo » (code 0,
>      « aucun à joindre »), comme au démarrage du serveur et dans `preparer-poste.ps1`. Le jugement
>      précède toujours l'écriture.
>    - **Faible — `RecursionError`.** Sous Python 3.9, un JSON imbriqué sous le plafond de 64 Kio levait
>      `RecursionError` : désormais un refus (« JSON en UTF-8 attendu »), sur tous les Python pris en charge.
>    - **Faible — rattacher un paquet poste nu à son client.** Le nom devient
>      `BilanPosturo-poste-nu-<client>-AAAA-MM-JJ.zip` (le client est l'identifiant technique
>      `cabinet-NN`, validé par le script, jamais un nom de personne) : deux cabinets fabriqués le même
>      jour ne s'écrasent plus. **Choisi plutôt qu'un repère affiché à l'étape 4** : il n'ajoute aucune
>      ligne à `serveur.py` (plafond), n'affiche rien d'une identité (8.d3.3) et se compare à l'œil à la
>      fiche du client avant l'envoi ; l'étape 4 ne saurait confirmer l'identité sans la montrer. Le
>      nom du paquet **standard** est inchangé.
> 7. **Le recouvrement de `TIERS.md` n'est pas traité** (relevé par l'audit de d1) : le paquet poste nu
>    redistribue le Python embarqué ; `TIERS.md` ne cite pas encore sa licence. Hors périmètre de d3,
>    versé à la feuille de route.

## 7. Décisions de conception

### Tranchées

- **D-d1 — Python 3.14, dernière publication de la série au moment de l'épinglage**
  (3.14.11 au 17 décembre 2026). Raisons : la série 3.13 n'a plus de binaires (dernière
  publication du 21 octobre 2026), donc plus de correctif de sécurité embarquable ; 3.14
  reçoit des binaires jusqu'à l'automne 2027 ; la suite complète tourne déjà sous le
  3.14 du Mac (`CLAUDE.md`, pièges) ; 3.15 a deux mois et rien ne l'exécute. La CI
  continue de juger 3.9 (plancher) et 3.13 ; le 3.14 embarqué est jugé par ses propres
  classes. Passage à 3.15 en 2027 : nouvelle épingle, réinstallation dans
  `python-3.15.x\`, la tâche bascule (D2 (iii)).
- **D-d2 — Une empreinte recopiée de python.org, recoupée localement, puis gelée dans
  le dépôt.** `epingles.json` est la seule source ; `fournitures.py`, la CI, le paquet et
  le PC la relisent. Au cabinet, la vérification ne protège que de la corruption : la
  confiance vient de la fabrication sur le Mac de l'éditeur.
- **D-d3 — Deux archives, jamais une.** Le paquet standard (mise à jour, pilote) ne porte
  ni `fournitures/` ni `preparer-poste.ps1` : `maj.py` refuserait l'archive entière
  (`controler_destinations`). Le paquet poste nu ne sert qu'à installer ; signé par
  erreur, il serait refusé par construction (test 8.d3.5).
- **D-d4 — `serveur.py` insère son dossier lui-même**, plutôt qu'un chemin absolu écrit
  dans le `._pth` : le Python reste identique à son archive, et `serveur.py` se comporte
  de la même façon sous les trois voies de D2.
- **D-d5 — Le Python embarqué n'est jamais réécrit.** Dossier existant = réutilisé ;
  dossier neuf = extrait sous `.partiel` puis renommé. Le `._pth` n'est jamais modifié :
  il garantit que `PYTHONPATH` et les `site-packages` sont ignorés sous SYSTEM.
- **D-d6 — `cryptography` ne touche jamais le Python de SYSTEM** (`C3-T3.md` §7) : roues
  extraites dans un dossier `.roues-*` de la racine **déjà protégée** et vérifié, jamais
  dans `%TEMP%` (inscriptible par la session) ; effacé dans un `finally`. Les roues
  restent dans `fournitures\roues\` : un changement d'adresse en séance relance
  `installation.py certificat --adresse <nouvelle>` sans réseau.
- **D-d7 — Contraintes de nom sur une autorité neuve seulement**, `dNSName localhost`
  plus plages privées et de bouclage, extension critique (RFC 5280). L'autorité du pilote
  et toute autorité relue ne changent pas.
- **D-d8 — `-ReservationFaite` et `-Adresse`** sont les seules entrées non interactives
  de l'étape 3 ; le mot de passe n'en a aucune (D6). Tout autre paramètre de
  `preparer-poste.ps1` (`-ArreterApres`) est réservé aux tests et à C3-T3e.
- **D-d9 — F1 par `whoami /groups`.** `fltmc` dépend aussi d'un service ; le niveau
  d'intégrité est une propriété du jeton.
- **D-d10 — F2 dans `controler_parents_de_la_racine`**, seul point par lequel passent
  `controler`, `controler-poste` et `proteger_racine` : une seule ligne à garder.
- **D-d11 — Aucune écriture d'adresse, d'identité ni de mot de passe** par
  `preparer-poste.ps1` ailleurs qu'à l'écran, dans `config.json` et dans le certificat.
  Le journal d'installation de C3-T3e en héritera.

### Laissés à l'implémenteur

- Les versions exactes de `cryptography`, `cffi`, `pycparser`, à condition qu'elles
  s'importent sous le 3.14 embarqué (8.d2.4 le prouve).
- Le découpage de `preparer-poste.ps1` en fonctions, la forme des messages (une ligne,
  sans accents, le geste attendu, aucune adresse dans un message de refus).
- La mise en cache des fournitures en CI (`actions/cache` sur l'empreinte
  d'`epingles.json`), ou son absence.
- Le nom de la constante de `serveur.py` (étape 4).

## 8. Critères d'acceptation

### d1

- [ ] **8.d1.1 F1** : `grep -c "net session" demarrer-serveur.bat` rend 0 ;
      `grep -c "S-1-16-12288" demarrer-serveur.bat` rend 1 ; en CI Windows,
      `LanceurManuelSousWindows` passe en entier, dont le test « service Serveur arrêté »,
      **en `ok`, jamais `skipped`**.
- [ ] **8.d1.2 F2** : `python3 -m unittest tests.test_installation -v` et
      `python3 -O -m unittest tests.test_installation -v` passent, avec un test « lien dans
      un ancêtre de la racine → refus » et son témoin ; en CI Windows, le test jonction
      (refus de `-Verifier`, puis aucune tâche `BilanPosturo*` ni règle) est `ok`.
- [ ] **8.d1.3 Pièces** : `python3 -m unittest tests.test_maj -k pieces -v` passe, dont
      le test « pièces citées par les scripts de la racine » ; le départ de la fermeture
      contient `installation` (`grep -c '"serveur", "maj", "installation"' tests/test_maj.py`
      rend 1) ; `sh outils/faire-paquet.sh cabinet-01` réussit et
      `unzip -l BilanPosturo-*.zip | grep -c "serveur/generer_autorite.py"` rend 1
      (archive effacée ensuite).
- [ ] **8.d1.4 Épingles** : `python3 outils/installateur/fournitures.py verifier --dans <cache>`
      rend 0 après `rapatrier` ; l'audit cite la page de python.org d'où vient l'empreinte.
- [ ] **8.d1.5 `._pth` prouvé** : dans les deux jobs Windows, `PythonEmbarqueSousWindows`
      est `ok` (aucun `skipped`) ; lien de l'exécution dans l'audit.
- [ ] **8.d1.6 Rien d'autre ne bouge** : `git diff --quiet main -- formulaire/ installer-demarrage.ps1 desinstaller-demarrage.ps1 serveur/certificat.py serveur/licence.py`
      rend 0 ; `git diff --numstat main -- serveur/serveur.py` ≤ 6 ajouts ;
      `git diff --numstat main -- serveur/maj.py` ≤ 3 ajouts.
- [ ] **8.d1.7 Mises en échec** consignées dans `docs/audits/C3-T3d1-mises-en-echec.md`,
      chacune rouge sur le test nommé (purs : sous `python3` et `python3 -O` ; Windows : lien
      CI) : M-d1.1 `net session` rétabli → test « service arrêté » ; M-d1.2 contrôle des
      liens retiré de `controler_parents_de_la_racine` → test pur F2 et test jonction ;
      M-d1.3 `installation.py` retiré de `PIECES_INDISPENSABLES` → test des pièces ;
      M-d1.4 insertion de `sys.path` retirée de `serveur.py` → `PythonEmbarqueSousWindows`
      (voir étape 9 si elle ne rougit pas) ; M-d1.5 empreinte d'`epingles.json` altérée
      d'un caractère → `fournitures.py` rend 1 et l'étape 1 refuse ; M-d1.6 contrôle du
      fichier `pth` retiré → test d'une archive sans `._pth` ; M-d1.7 `Set-NetIPAddress`
      ajouté au script → garde statique. `git status --short` ne montre ensuite que les
      fichiers du §5.
- [ ] **8.d1.8 Suites complètes** : `python3 -m unittest discover -s tests` et
      `python3 -O -m unittest discover -s tests` au premier plan ; `npm test` ; CI verte
      sur les trois systèmes et deux versions ; `python3 -m unittest
      tests.test_confidentialite_prospect` passe, sortie lue en entier.

### d2

- [ ] **8.d2.1 Plages et contraintes** : les tests de `tests/test_poste_nu.py` sur
      `generer_autorite` passent en CI (jouent avec `cryptography`) ; `8.8.8.8` refusée ;
      autorité neuve contrainte, autorité relue non modifiée (empreinte identique).
- [ ] **8.d2.2 Réémission** : `python3 -m unittest tests.test_certificat -v` passe, dont
      « réémission sous une autorité contrainte » et son témoin `8.8.8.8` refusé par
      `verifier_par_ssl`.
- [ ] **8.d2.3 Roues** : tests purs d'`installation.py certificat` (empreinte fausse,
      fichier en trop, membre `../`) passent sous `python3` et `-O`.
- [ ] **8.d2.4 Exécution réelle** : `CertificatSousWindows` `ok` dans les deux jobs
      Windows, avec les vérifications de l'étape 17.
- [ ] **8.d2.5 Magasin** : `grep -c "CurrentUser" preparer-poste.ps1 serveur/generer_autorite.py docs/LISEZMOI.txt`
      rend 0 pour chacun ; `grep -c "LocalMachine" preparer-poste.ps1` ≥ 1.
- [ ] **8.d2.6 Mises en échec** (`docs/audits/C3-T3d2-mises-en-echec.md`) : M-d2.1
      contraintes retirées de `creer_autorite` → test « autorité neuve contrainte » ;
      M-d2.2 refus des plages retiré → test `8.8.8.8` ; M-d2.3 vérification des empreintes
      des roues retirée → test empreinte fausse ; M-d2.4 extraction dans `%TEMP%` au lieu
      de la racine → test « dossier temporaire jugé » ; M-d2.5 `finally` de nettoyage
      retiré → test « aucun `.roues-*` » ; M-d2.6 étape 7 retirée → test des droits de
      `cle.pem` ; M-d2.7 `CurrentUser\Root` → garde statique.
- [ ] **8.d2.7 Suites complètes** comme 8.d1.8.
- [ ] **8.d2.8 Appareil réel — par Baptiste, conditionne l'envoi au prospect, pas la
      fusion** : partie d2 de la fiche jouée, résultat consigné (Chrome Android, version
      d'Android et de Chrome notées).

### d3

- [ ] **8.d3.1 Import** : tests purs de `--identite` (clé en trop, clé manquante, valeur
      non chaîne, praticien vide, fichier de 65 Kio, `--identite` sans `--config`) passent
      sous `python3` et `-O` ; dans chaque cas de refus, `config.json` du bac n'existe pas
      ensuite.
- [ ] **8.d3.2 Inchangé sans l'option** : un test compare, `input`/`getpass` simulés, le
      `config.json` écrit par `--config` sans `--identite` à celui de `main` (même saisie),
      clé à clé.
- [ ] **8.d3.3 Aucune identité à l'écran** : le test d'import vérifie que ni le nom du
      praticien ni le courriel fictifs n'apparaissent dans la sortie capturée.
- [ ] **8.d3.4 Paquet** : `sh outils/faire-paquet.sh cabinet-01 --poste-nu --atelier <travail fictif>`
      réussit ; `unzip -l BilanPosturo-poste-nu-*.zip` contient
      `preparer-poste.ps1`, `fournitures/epingles.json`, l'archive Python épinglée, chaque
      roue, `fournitures/identite-cabinet.json` ; `unzip -l BilanPosturo-2*.zip | grep -c fournitures`
      rend 0 ; les deux archives effacées ensuite.
- [ ] **8.d3.5 Le poste nu n'est pas une mise à jour** : un test appelle
      `maj.controler_destinations` sur la liste des chemins de l'archive poste nu et
      obtient `CHEMIN_PROTEGE`.
- [ ] **8.d3.6 Bout en bout** : `PosteNuSousWindows` `ok` dans les deux jobs Windows ; la
      tâche `BilanPosturo` exécute `C:\Program Files\BilanPosturo\python-<version>\pythonw.exe`
      (lu par `Get-ScheduledTask`), et `sonder-sante` est accepté.
- [ ] **8.d3.7 VM — par Baptiste, conditionne l'envoi au prospect** : partie d3 de la fiche
      jouée sur une VM Windows neuve sans Python ; durée consignée, objectif < 20 min du
      paquet extrait à `/sante`.
- [ ] **8.d3.8 Mises en échec** (`docs/audits/C3-T3d3-mises-en-echec.md`) : M-d3.1 clés
      non contrôlées → test « clé en trop » ; M-d3.2 `config.json` écrit avant validation
      → test « aucun `config.json` » ; M-d3.3 récapitulatif qui affiche le praticien →
      8.d3.3 ; M-d3.4 `fournitures/` ajouté au paquet standard → 8.d3.4 ; M-d3.5 étape 4
      qui réécrit un `config.json` existant → test de saut.
- [ ] **8.d3.9 Suites complètes** comme 8.d1.8.

## 9. Tests à écrire

| Test | Fichier | Ce qu'il doit échouer à faire passer aujourd'hui |
|---|---|---|
| Garde F1 (`S-1-16-12288`, pas `net session`) | `tests/test_scripts_installation.py` | Le lanceur contient `net session` |
| Lanceur en console élevée, `LanmanServer` arrêté | idem, `LanceurManuelSousWindows` | Lance le faux serveur avec le Python du PATH |
| Lien dans un ancêtre de la racine | `tests/test_installation.py` | Accepté |
| Jonction dans le chemin d'un bac, `-Verifier` | `tests/test_scripts_installation.py` | Accepté |
| Pièces citées par les scripts de la racine | `tests/test_maj.py` | `installation.py` n'est pas une pièce |
| Épingles : forme, empreintes, `rapatrier`/`verifier` | `tests/test_poste_nu.py` | Le module n'existe pas |
| `PythonEmbarqueSousWindows` (`._pth`, `PYTHONPATH`) | idem | **Attendu rouge sur `HEAD`** : `ModuleNotFoundError: paquet_signe` |
| `controler-poste` | `tests/test_installation.py` | La commande n'existe pas |
| Garde statique de `preparer-poste.ps1` | `tests/test_scripts_installation.py` | Le script n'existe pas |
| Plages, contraintes, autorité relue intacte | `tests/test_poste_nu.py` | `8.8.8.8` acceptée ; aucune contrainte |
| Réémission sous autorité contrainte | `tests/test_certificat.py` | Aucune autorité contrainte n'existe à tester |
| Roues : empreinte, fichier en trop, `../` | `tests/test_installation.py` | La commande n'existe pas |
| `CertificatSousWindows` | `tests/test_poste_nu.py` | Rien ne pose l'autorité dans `LocalMachine\Root` |
| `--identite` : refus et succès | `tests/test_poste_nu.py` | L'option n'existe pas |
| `--config` sans `--identite` inchangé | idem | (témoin : vert aujourd'hui, doit le rester) |
| Paquet poste nu ; paquet standard sans `fournitures` | `tests/test_paquet.py` | L'option n'existe pas |
| Poste nu refusé par `controler_destinations` | `tests/test_poste_nu.py` | (verrou d'un comportement existant) |
| `PosteNuSousWindows` | `tests/test_poste_nu.py` | Rien ne prépare un poste sans Python |

## 10. Points de sécurité à l'attention de l'auditeur

- **Code exécuté en administrateur avant protection** : entre l'extraction du paquet et
  l'étape 5, la racine hérite d'`AU:M` de `C:\` ; les étapes 2 à 4 exécutent du code de
  la racine en administrateur. Accepté (même œuf et poule que C3-T3b §10) ; vérifier que
  l'étape 5 suit immédiatement la création de `config.json` et précède toute clé.
- **Python de SYSTEM** : sous `Program Files`, normalisé (propriétaire BA, héritage),
  jugé par `controler-poste` puis par `controler` ; vérifier que rien ne l'écrit après le
  renommage, et que le `._pth` est celui de l'archive.
- **Roues exécutées en administrateur** : empreintes épinglées, liste fermée, dossier
  temporaire jugé avant extraction, membres de zip filtrés, effacement en `finally` ;
  vérifier qu'aucun chemin de `%TEMP%` n'est utilisé.
- **Autorité dans `LocalMachine\Root`** : elle vaut pour tout le PC. Vérifier
  l'extension `nameConstraints` critique, le refus des adresses publiques, et que la clé
  de l'autorité finit réservée à SY et BA (étape 7, relue par 8.d2.4).
- **Mot de passe** : uniquement `getpass`, jamais d'argument, de variable d'environnement
  ni de paramètre PowerShell.
- **Identité du praticien** (donnée personnelle, pas de santé) : voyage dans le paquet
  poste nu ; vérifier `.gitignore` (`BilanPosturo-*.zip`, `identite-cabinet.json`), le refus
  d'un `--atelier` dans le dépôt, et qu'aucune valeur n'est imprimée (8.d3.3).
- **Adresse IP** : à l'écran et dans le certificat seulement ; aucun fichier, aucun journal.
- **Réseau** : aucun téléchargement au cabinet (garde statique) ; `fournitures.py` ne
  s'exécute qu'en fabrication et en CI, TLS vérifié, empreinte avant conservation.
- **Mise à jour** : `fournitures/` et `preparer-poste.ps1` hors de la liste blanche de
  `maj.py` (8.d3.5).
- **Surface exposée** : aucune route, aucun port ; « Pour la tablette » ne contient que
  le certificat public.
- **CI** : nouvelles classes qui écrivent dans `Program Files` et `LocalMachine\Root` du
  lanceur ; vérifier la garde par variable et le nettoyage par empreinte.

## 11. Retour arrière

- **Calendrier du pilote.** d1 change trois comportements que la mise à niveau du pilote
  traverse : `demarrer-serveur.bat` (F1), `installer-demarrage.ps1 -Verifier` (F2, via
  `controler`) et l'en-tête de `serveur.py`. Rien de d2 ni de d3 n'entre dans le paquet
  standard hors `installation.py`, `generer_autorite.py` et `serveur.py --identite`, que
  le pilote n'appelle pas. **Fusionner d1 avant la répétition sur VM, ou après la mise à
  niveau, jamais entre les deux** : la fiche du pilote doit être jouée sur le SHA qui
  part. Règle de gel : §0.1 de `docs/production/mise-a-niveau-cabinet-01.md` (étiquette
  `candidat-cabinet-01`).
- **Gel de d2 et de d3 (étiquette `candidat-cabinet-01`).** L'étiquette fige le code livré au
  pilote vers le 26 décembre 2026. d2 modifie `serveur/installation.py`, `serveur/generer_autorite.py`
  et `docs/LISEZMOI.txt`, qui partent au pilote dans le paquet standard : **la branche
  `c3-t3d2-adresse-certificat` ne se fusionne dans `main` qu'APRÈS la mise à niveau du pilote**,
  jamais avant, et ne se pousse jamais sur `main`. Le pilote n'appelle ni `certificat`, ni
  `preparer-poste.ps1`, et garde son autorité d'aujourd'hui (sans contrainte de nom : une autorité
  relue n'est jamais touchée, D-d7) ; seul `generer_autorite.py`, s'il était relancé pour une
  nouvelle adresse, refuserait désormais une adresse hors des réseaux privés. Même règle pour d3.
- **Au pilote, si F1 gêne** : `demarrer-serveur.bat "<chemin complet de python.exe>"`
  part toujours, quelle que soit la détection. **Si F2 refuse** : le refus arrive avant
  tout effet, la tâche existante tourne ; installer depuis le chemin réel du dossier.
- **Sur le poste du prospect, en moins de cinq minutes** (console administrateur ; aucune
  tâche n'existe tant qu'`installer-demarrage.ps1` n'a pas tourné) :
  `Get-ChildItem Cert:\LocalMachine\Root | Where-Object Subject -like "*Autorite Bilan Posturologique*" | Remove-Item` ;
  `Remove-Item -Recurse "$env:ProgramFiles\BilanPosturo"` ;
  `Remove-Item -Recurse "$([Environment]::GetFolderPath('CommonDesktopDirectory'))\Pour la tablette"` ;
  `icacls C:\<dossier> /inheritance:e`. `config.json`, les clés et l'autorité restent dans
  le dossier : une nouvelle préparation les réutilise.
- **Si Chrome Android refuse l'autorité contrainte (8.d2.8)** : `CONTRAINTES_DE_NOM = False`
  dans `generer_autorite.py`, commit, nouveau paquet ; sur un poste déjà préparé, effacer
  `autorite.crt`, `autorite-cle.pem`, `certificat.pem`, `cle.pem`, retirer l'autorité du
  magasin, relancer `preparer-poste.ps1`. Possible seulement **avant** que la tablette
  n'ait reçu l'autorité.
- **Au dépôt** : `git revert` des commits de la livraison fautive ; aucun format de
  fichier du cabinet ne change (`config.json` gagne seulement des valeurs d'identité).

## 12. Risques

| Risque | Probabilité | Conséquence | Parade |
|---|---|---|---|
| Le `._pth` ajoute en fait le dossier du script | Faible | M-d1.4 ne rougit pas | Étape 9 : consigner, garder l'insertion, corriger §2 |
| Un dossier créé sous `Program Files` garde une entrée de son créateur après normalisation | Moyenne | `controler-poste` refuse | Étape 6 le mesure ; échec fermé ; retrait explicite du SID du créateur |
| Chrome Android refuse une autorité à contraintes de nom | Moyenne | La tablette n'atteint pas le formulaire | 8.d2.8 avant tout envoi ; constante de retour arrière (§11) |
| Une roue de `cffi` pour 3.14 `win_amd64` manque à la version choisie | Faible | Certificat impossible | 8.d2.4 l'attrape en CI ; changer de version |
| Chemin `C:\Program Files\…` avec espaces mal cité dans une tâche | Moyenne | Tâche qui ne part pas | 8.d3.6 l'exécute réellement |
| Marque « provenant d'Internet » sur les fichiers extraits | Moyenne | Avertissement, `.ps1` bloqué | Hors tranche (C3-T3e, `Unblock-File`) ; noté dans la fiche |
| PC à deux interfaces (Wi-Fi et Ethernet) | Moyenne | Refus de l'étape 3 | `-Adresse` ; message qui le dit |
| Box sans réservation DHCP possible | Faible | L'adresse changera un jour | Consigne de `adressage.md` §6 ; la veille C3-T2a le dira |
| d1 fusionnée entre répétition et mise à niveau du pilote | Moyenne | Fiche jouée sur un autre code | Règle du §11 ; rappel en tête du contrat |
| 3.14 cesse de recevoir des binaires (automne 2027) | Certaine, à terme | Correctifs de Python non embarquables | Épingle 3.15 et réinstallation dans un dossier versionné (D-d1) |
| La fiche VM et l'appareil réel ne sont jamais joués | Moyenne | Paquet envoyé sur la foi de la CI | 8.d2.8 et 8.d3.7 conditionnent l'envoi au prospect |
