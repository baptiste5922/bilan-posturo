# Audit C3-T3b — Ce que SYSTEM exécute

**Date :** 2026-12-11  **Périmètre audité :** `24fa767..5bc8163` (branche `c3-t3b-systeme`) :
`serveur/installation.py` (nouveau), `installer-demarrage.ps1`, `desinstaller-demarrage.ps1`,
`serveur/serveur.py` (extraction `resoudre_dossier_pdf`), `tests/test_installation.py`,
`tests/test_scripts_installation.py`, `.github/workflows/tests.yml`, `outils/faire-paquet.sh`,
fiches `docs/` ; lus dans leur contexte : `serveur.py` (écriture des PDF, du certificat, de la
configuration), `generer_autorite.py`, `demarrer-serveur.bat`, `tests/test_integration.py`.
Contrat : `docs/contrats/C3-T3.md`.
**Verdict :** NON CONFORME

Aucune régression au cabinet (rien n'y part avant C1-T4b) ; la tranche améliore nettement
l'existant. Mais l'objectif du §1 — refuser tant qu'un compte ordinaire peut modifier ce que
SYSTEM exécute — n'est pas tenu dans un placement courant du dossier, et le parcours
d'installation documenté échoue. Correctifs courts, dans la tranche.

## Constats

### Élevée — Les parents du dossier de l'application ne sont jamais contrôlés
**Où :** `serveur/installation.py:567-576` (`controler` : seul le Python a ses parents
contrôlés, l. 560-561) ; `serveur/installation.py:716-721` (relecture : la racine en portée
« arbre », jamais ses parents).
**Scénario :** le paquet est extrait par « Extraire tout » dans
`C:\Users\<praticien>\Downloads\BilanPosturo` (dossier proposé par défaut ; `LISEZMOI.txt:22`
ne dit que « par exemple dans C:\BilanPosturo »), puis installé de là. `controler` et
`proteger-racine` acceptent : la CI le prouve, puisque ses onze installations réelles se font
dans un bac créé sous `%TEMP%` du profil `runneradmin` et sont acceptées
(`test_installation_acceptee_puis_droits_poses`, run 48799684823). Le praticien détient le
contrôle total de `Downloads`, donc `FILE_DELETE_CHILD` : n'importe quel programme de sa session
renomme `BilanPosturo` (les droits de l'enfant n'y changent rien), recrée un `BilanPosturo` avec
son propre `serveur\serveur.py` et son `formulaire\script.js`. Au redémarrage, la tâche exécute
sous SYSTEM le code planté et sert à la tablette un formulaire qui détourne chaque bilan,
données de santé comprises. Vérifié : l'analyseur sait juger ce cas — `droits_en_trop` en
portée « parent » sur le DACL d'un profil (`(A;OICI;FA;;;<SID utilisateur>)`) rend bien
l'entrée — mais il n'est jamais appelé sur les parents de la racine.
**Propriété à rétablir :** la racine, comme le Python, n'est acceptée que si aucun de ses
parents jusqu'à la racine du volume ne permet à un compte non sûr de la déplacer ou de la
reprendre (et propriétaire sûr) ; refus en lecture seule dès `controler`, donc en `-Verifier`.
Un test réel doit l'exiger (le bac de la CI sous `%TEMP%` doit être **refusé**). Dans le
périmètre (§1 : « le dossier de l'application »).

### Moyenne — La portée « parent » de l'analyseur laisse passer deux détournements du Python
**Où :** `serveur/installation.py:139` (`MASQUE_ECRITURE_PARENT`), `:557-561`.
**Scénario :** (a) **renommage d'un ancêtre intermédiaire.** Un Python copié dans
`D:\Outils\Python313`, droits durcis sur `Python313` comme la copie protégée de la CI, sous un
`D:\Outils` créé par un administrateur (il hérite `AU:(OI)(CI)M`, soit `0x1301bf`, qui contient
`DELETE` mais pas `FILE_DELETE_CHILD`). `controler_python` accepte — simulé avec le module :
« ACCEPTE », témoin `AU:FA` refusé. Or `DELETE` sur `D:\Outils` et la création de dossier sur
`D:\` (accordée à `AU` par défaut) suffisent à renommer `D:\Outils` et à recréer
`D:\Outils\Python313\pythonw.exe`. (b) **`pyvenv.cfg` un niveau au-dessus.** Au démarrage,
Python cherche `pyvenv.cfg` à côté de l'exécutable **et dans le dossier parent** ; sa clé
`home` déplace la bibliothèque standard. Un parent où un compte ordinaire peut créer un
fichier (`FILE_ADD_FILE`, `0x2`, absent du masque « parent » ; `D:\Outils` ci-dessus l'accorde)
fait charger sous SYSTEM une bibliothèque standard étrangère. Même remarque pour un
`pythonw.exe` de venv (`Scripts\`) : `Lib\` et l'interpréteur de base sont hors de l'arbre
contrôlé. Le message de refus invite justement à passer `-Python` vers un autre emplacement.
**Propriété à rétablir :** pour chaque ancêtre (hors racine du volume), `DELETE` accordé à un
compte non sûr compte comme un déplacement ; pour le parent immédiat du dossier de
`pythonw.exe`, la création de fichier aussi ; un `pyvenv.cfg` présent est refusé ou son arbre
de base contrôlé. Le masque vient de D-T1 : le contrat est à amender avec. Dans le périmètre.

### Moyenne — Les secrets ne changent pas de propriétaire : le parcours documenté est refusé, et laisse un état à moitié posé
**Où :** `serveur/installation.py:662-665` (secrets : `/reset` puis `/grant:r`, **sans**
`/setowner`, contrairement aux fichiers ordinaires l. 659-661) ; relecture l. 716-718, qui
exige un propriétaire sûr.
**Scénario :** `LISEZMOI.txt` (étapes 4 et 6) fait lancer `serveur.py --config` et
`generer_autorite.py` dans un terminal ordinaire : `config.json`, `cle.pem` et
`autorite-cle.pem` ont pour propriétaire le compte du praticien (un jeton filtré ne peut pas
donner `BA` comme propriétaire). À l'étape 9, `proteger-racine` pose les droits, puis la
relecture refuse : « config.json : propriétaire non sûr … cle.pem … autorite-cle.pem »
(simulé avec le module et un faux icacls qui applique les `/setowner` ; témoin avec
propriétaire `BA` : accepté). La CI ne le voit pas : son bac est fabriqué par un lanceur
élevé, donc possédé par `BA`. Entre-temps la racine a été restreinte et les clés réservées à
SY et BA : un `demarrer-serveur.bat` lancé sans élévation — le mode de fonctionnement de
l'étape 8 — ne lit plus `cle.pem` ni n'écrit `journal.log`. Le message de l'installateur
(`installer-demarrage.ps1:218`) dit « Aucune tache n'a ete enregistree », pas que les droits
ont changé. Le pilote, dont les clés datent d'août, risque le même refus à la visite C1-T4b.
Aucune exposition (échec fermé) : c'est la disponibilité qui est en jeu.
**Propriété à rétablir :** après `proteger-racine`, chaque secret a un propriétaire sûr posé
par l'installateur ; un test d'exécution réelle couvre des secrets créés par un compte non
administrateur ; un refus après effet le dit. Dans le périmètre.

### Moyenne — La consigne « console administrateur » fait exécuter en administrateur le Python du PATH, que rien n'a contrôlé
**Où :** `docs/LISEZMOI.txt:83-87`, `docs/Mode_emploi.md` (section Droits),
`docs/recette-installation.md` étape 5 ; `demarrer-serveur.bat:8` (`python serveur\serveur.py`).
**Scénario :** le cas même que la tranche prévoit — le `pythonw.exe` du PATH est l'installation
« pour l'utilisateur seul », refusée ; la fiche propose `-Python "C:\Program Files\…"` plutôt
que de désinstaller l'autre. Le Python du PATH reste alors celui du profil, modifiable par la
session. Un programme de la session pose un `sitecustomize.py` dans son `site-packages` ; au
prochain `python serveur\serveur.py --config` ou `demarrer-serveur.bat` lancé « en console
administrateur » comme le demandent désormais les fiches, ce code s'exécute avec les droits
d'administrateur. La tranche a fermé la porte SYSTEM et en ouvre une à côté par la consigne.
**Propriété à rétablir :** toute commande que les fiches font lancer élevée utilise un Python
dont les droits ont été jugés (celui de la tâche), jamais celui que le PATH désigne. Dans le
périmètre (fiches modifiées par la tranche).

### Faible — La garde « poste vierge » de `InstallationSousWindows` nettoie quand même un poste qui ne l'est pas
**Où :** `tests/test_scripts_installation.py:1879-1881`.
**Scénario :** `addCleanup(self._nettoyer_le_poste)` est enregistré **avant**
`assertEqual(self.etat_du_poste(), (set(), False))`. Sur un poste qui porte une installation
réelle (VM des fiches A et B, poste de démonstration) et où `BILAN_CI_WINDOWS_JETABLE=1` a été
posée, l'échec de `setUp` déclenche quand même les nettoyages : retrait des tâches
`BilanPosturo` et `BilanPosturo-MiseAJour` et de la règle « Bilan posturologique ». La variable
seule protège, et elle ne peut pas faire enregistrer de tâche par l'installateur (il ne la lit
pas ; `tests/` n'est pas dans le paquet).
**Propriété à rétablir :** un poste non vierge arrête le test sans rien y retirer. Dans le
périmètre.

### Faible — Le chemin `-Python` validé n'est pas celui qui est enregistré
**Où :** `serveur/installation.py:557` (`abspath`, relatif au dossier courant de la console) ;
`installer-demarrage.ps1:84-85, 286` (la chaîne reçue est enregistrée telle quelle).
**Scénario :** `-Python ..\Python313\pythonw.exe` : le contrôle juge un dossier résolu depuis la
console, la tâche reçoit un chemin relatif que le Planificateur résout à sa façon (dossier de
travail `$racine`). Le chemin exécuté sous SYSTEM n'est pas garanti être celui qui a été jugé.
Saisie d'un administrateur, pas d'un attaquant.
**Propriété à rétablir :** un seul chemin absolu, résolu une fois, sert au contrôle et à
l'enregistrement (ou un chemin relatif est refusé). Dans le périmètre.

### Faible — Le retour arrière documenté rouvre l'élévation sans le dire
**Où :** `docs/Mode_emploi.md` (« Retour arrière »), `docs/recette-installation.md` étape 6.
**Scénario :** `icacls C:\BilanPosturo /inheritance:e` fait revenir `AU:(OI)(CI)(IO)M` de `C:\`
sur la racine et sur `serveur\` (qui héritent) : la faille que la tranche ferme est rouverte,
tâche SYSTEM en marche, sans avertissement ni ligne nulle part.
**Propriété à rétablir :** la fiche dit que ce geste rouvre la faille et qu'il faut relancer
l'installateur dès que possible. Dans le périmètre (fiches).

### Observation — Les fichiers recréés par le serveur (question de l'implémenteur)
Pas de constat élevé : **`cle.pem` n'est jamais réécrit par le serveur.** La réémission C3-T2b
n'écrit que le certificat (`serveur.py:2509-2530`, « aucune clé n'est jamais écrite ») et
réutilise la clé ; `generer_autorite.py:70` ouvre une clé existante par `O_TRUNC`, et
`--config` (`serveur.py:1001`) par `open(…, "w")` : dans les deux cas le fichier existant, donc
son DACL restreint, est conservé. Seul un secret **effacé puis recréé** hériterait de `BU`
lecture : à garder en tête pour C3-T3d, où l'installateur lancera `generer_autorite.py` (créer
les clés déjà restreintes, ou reprotéger après). `journal.log`, nominatif, est lisible par tout
compte local (`BU:RX` hérité) : c'est mieux qu'avant (il héritait `AU:M` de `C:\`), sans
aggravation.

## Rubriques sans constat

1. **Données de santé** — `installation.py` n'écrit dans aucun journal ; `import serveur` n'a
   aucun effet de bord (aucun appel au niveau module, seul `if __name__` l. 4216). Les motifs
   ne portent ni adresse IP, ni chemin de `dossier_pdf` (`sonder_depot` ne rend que
   `strerror`), seulement des noms de base et des SID. La sonde écrit `sonde\n` dans un
   `.sonde-<16 hexa>` créé en `O_EXCL`, puis l'efface ; aucune lecture de PDF. L'affichage des
   adresses en fin d'installation est préexistant et ne va qu'à l'écran. Rien dans `formulaire/`.
2. **Surface exposée** — aucune route, aucun port ; règle de pare-feu inchangée (profil
   privé) ; `formulaire/`, `maj.py`, `certificat.py`, `generer_autorite.py` inchangés
   (`git diff --quiet` vérifié) ; `serveur.py` : +11/−3, extraction seule.
3. **Authentification et cryptographie** — `sonder-sante` : `create_default_context(cafile=…)`
   (aucune autorité système chargée), `CERT_REQUIRED`, `check_hostname`, jamais `CERT_NONE` ni
   clair ; un port tenu n'est accepté que sur `/sante` signé par l'autorité du cabinet. Aucun
   secret en argument ni à l'écran. Rôles des clés inchangés.
4. **Écriture de fichiers** — la sonde n'écrase rien ; `icacls` est lancé depuis System32 par
   liste d'arguments, sans shell, comptes en SID (`*S-1-5-…`) ; chemins absolus, aucun nom de
   fichier Windows ne contient `"` : pas d'injection dans `icacls` ni dans `-Argument` des
   tâches. L'écriture des PDF dans `bilans\` (désormais `BU:M`) reste `mkstemp` + `chemin_libre`
   + `os.replace`, inchangée.
5. **Robustesse** — `controler` précède la sortie de `-Verifier` ; `proteger-racine` précède
   toute tâche ; la sonde est retirée en tête et dans un `finally`, le désinstallateur la
   retire ; tous les refus précèdent l'arrêt de la tâche existante (ordre lu,
   `installer-demarrage.ps1:119, 216, 232-268, 276`). L'analyseur échoue fermé (type, drapeau,
   droit inconnus, DACL absente, `NO_ACCESS_CONTROL`, sortie > 16 Mio, élément sans droits) ;
   `OW` explicite n'est pas un compte sûr. Écart (3) : un `\\serveur\partage` « indéterminé »
   passe le contrôle mais la sonde sous SYSTEM en juge ; une lettre réseau de session reste
   refusée, et `\\?\Z:\…` échappe à `controler_lecteur` mais pas à la sonde. Exception : état
   à moitié posé, constat ci-dessus.
6. **Navigateur** — sans objet : `formulaire/` inchangé.
7. **Approvisionnement et mises à jour** — `mise-a-jour\` jamais touché (`/reset` jamais
   récursif sur la racine, test et M8) ; `installation.py` dans la liste `obligatoire` du
   paquet (M12) ; `tests/` hors paquet.
8. **Conformité** — aucun sous-traitant, aucune donnée hors du PC, aucun indice interprété ;
   durées de conservation inchangées.

**CI :** run 48799684823 sur `5bc8163`, sept jobs `success` ; `InstallationSousWindows` :
11 `ok`, 0 sauté, dans **chacun** des deux jobs `windows-latest` (journaux lus).

## Ce que l'auditeur a éprouvé

- `tests.test_installation` sur une copie `git ls-files -z` hors du dépôt, sous `python3` et
  `python3 -O` : 115/116, le seul échec étant `test_le_depot_lui_meme_est_refuse`, attendu dans
  une copie sans `.git` ; la classe rejouée dans le dépôt (pure) : 9/9.
- Mutations dans la copie : `proprietaire_est_sur` → `True` : 4 tests rougissent (sous `-O`
  aussi) ; portée « parent » qui ignore tout : 8 rougissent ; restauration : retour à 1 (le
  témoin). `git diff` du dépôt vide ensuite.
- Simulations avec le module (faux `icacls`, faux propriétaires, chacune avec témoin) : secrets
  possédés par l'utilisateur → refus ; `D:\Outils` hérité `AU:M` → Python accepté ;
  `droits_en_trop` en portée « parent » sur un profil → entrée rendue.
- Aucune exécution Windows locale : **à demander** — une installation réelle depuis un dossier
  du profil (Téléchargements) et avec des secrets créés sans élévation, sur la VM de 8.11 ou
  en CI.

## Points à surveiller plus tard

- **Œuf et poule, côté racine.** Avant `proteger-racine`, l'installateur exécute en
  administrateur `serveur\installation.py` et `serveur.py` (importé) depuis une racine encore
  modifiable par la session, et rien ne vérifie que `serveur\` et `formulaire\` sont ceux du
  paquet. Un programme présent avant l'installation (fichiers modifiés, poignées ouvertes en
  écriture, lien posé entre la recherche des liens l. 699-702 et `icacls`, que la relecture ne
  recherche plus) n'est pas couvert. Une vérification du paquet signé (C5-T1) avant toute
  exécution le fermerait : C3-T3e.
- **`bilans\` en `BU:M`.** Un compte ordinaire peut vider `bilans\` et en faire un point de
  montage : les PDF de SYSTEM partent ailleurs (nom aléatoire pour le `.part`, pas
  d'écrasement grâce à `chemin_libre`), ou, pointé vers `formulaire\`, le serveur refuse de
  démarrer au redémarrage suivant (C6-T7). Moins qu'avant (`AU:M` sur tout), mais à juger
  avec C6-T10.
- Aucune exécution réelle avec des chemins à espaces (`C:\Program Files\…`, racine) : la CI
  utilise `C:\bilan-python-test-…` et `%TEMP%`. À couvrir par 8.11.
- `os.walk` de `proteger_racine` suit les jonctions avant de les refuser : une jonction vers
  `C:\` allonge l'installation sans la faire accepter.
- Sous Python 3.9, un `dossier_pdf` UNC injoignable au démarrage fait refuser le serveur
  (« indéterminé ») : préexistant, à surveiller si un client range ses bilans sur un NAS.

---

## Réaudit — 2026-12-11

**Périmètre :** `5bc8163..957ae96` (branche `c3-t3b-systeme`) : `serveur/installation.py`,
`installer-demarrage.ps1`, `demarrer-serveur.bat`, tests, fiches et contrat (§7 D-T1, §11).
CI : run 48816083043 sur `957ae96`, sept jobs `success` ; journaux lus : dans **chacun** des
deux jobs `windows-latest`, `InstallationSousWindows` 14 `ok` et `LanceurManuelSousWindows`
2 `ok`, aucun saut, aucun échec (dont `test_un_bac_sous_le_profil_est_refuse_meme_en_verifier`
et `test_des_secrets_crees_par_un_autre_compte_sont_acceptes`).
**Verdict :** CONFORME

### Sort des constats du premier tour

| Constat | Sort | Vérification |
|---|---|---|
| Élevée — parents de la racine | **Levé** | `controler_parents_de_la_racine` (`installation.py:606-620`) appelée par `controler` (l. 628, avant la sortie de `-Verifier`) et en tête de `proteger_racine` (l. 740), avant la recherche de liens et le premier `icacls`. Simulation : racine sous un `Downloads` en `FA` pour l'utilisateur → refus ; témoin aux parents sains → accepté. Test réel en CI : bac sous `%TEMP%` refusé, en installation comme en `-Verifier`, aucune tâche ni règle ensuite. |
| Moyenne — portée « parent » | **Levé** | `defauts_des_parents` (l. 367-377) : parents du plus proche au volume ; le dernier en portée « volume » (sans `DELETE`, une racine de volume ne se renomme pas), les autres en « parent » (`DELETE` compté) ; `immediat` seulement au rang 0 et seulement pour le Python. `0x2` et `GENERIC_WRITE` comptent sur le parent immédiat ; `IO` ignoré hors « arbre ». `pyvenv.cfg` refusé à côté de l'exécutable et dans son parent. Simulations reprises : `D:\Outils` hérité `AU:M` → refus ; `D:\Outils` en ajout de fichier seul → refus ; DACL par défaut de `C:\` (`AU:AD` et `AU` `IO` M) en portée « volume » immédiate → rien, donc un `C:\Python313` reste accepté. D-T1 amendé au contrat. |
| Moyenne — propriétaire des secrets | **Levé** | `/setowner BA` entre `/reset` et `/inheritance:r` (l. 721-725). Un refus après le premier effet le dit et donne le retour `/inheritance:e`, en précisant qu'il rouvre la faille. Test réel : secrets possédés par `S-1-5-11`, `S-1-1-0`, `S-1-5-32-545`, installation acceptée puis relue. |
| Moyenne — Python du PATH en console élevée | **Levé, avec une réserve faible** (ci-dessous) | `demarrer-serveur.bat` refuse de démarrer en console élevée sans chemin explicite ; fiches FR/EN, recette, Mode d'emploi et contrat donnent le chemin complet du `python.exe` contrôlé pour `--config` comme pour le lanceur. Test réel `LanceurManuelSousWindows`. |
| Faible — garde « poste vierge » | **Levé** | `tests/test_scripts_installation.py:2020-2022` : le nettoyage n'est enregistré qu'après le constat ; garde statique d'ordre (l. 1459). |
| Faible — `-Python` relatif | **Levé** | Refusé dans le script (`IsPathRooted`, puis `GetFullPath` une seule fois) et dans `controler_python` (`isabs`, puis `normpath`) ; la même chaîne sert au contrôle et aux tâches. |
| Faible — retour arrière | **Levé** | Fiches et contrat §11 : désinstaller d'abord la tâche, le geste rouvre la faille, relancer l'installateur. |

### Constats restants

#### Faible — La détection d'élévation de `demarrer-serveur.bat` dépend du service Serveur
**Où :** `demarrer-serveur.bat:17-18` (`net session`).
**Scénario :** `net session` échoue aussi quand le service Serveur (`LanmanServer`) est arrêté
ou désactivé, ce que font certains guides de durcissement et logiciels « d'optimisation ». Dans
une console élevée, le lanceur conclut alors « non élevé » et exécute `python` du PATH avec les
droits d'administrateur : on retrouve le constat moyen du premier tour, en silence. Un faux
positif, à l'inverse, n'élève rien. Probabilité faible au cabinet, où le service tourne par
défaut.
**Propriété à rétablir :** l'élévation se juge sur le jeton lui-même, sans dépendre d'un
service. Dans le périmètre.

#### Faible — Un lien dans le chemin de la racine n'est pas refusé, et ses parents sont jugés à travers lui
**Où :** `serveur/installation.py:606-620` (`controler_parents_de_la_racine` lit des parents
lexicaux) ; `:745-763` (`proteger_racine` ne cherche les liens que **sous** la racine).
`controler_python` appelle `liens_dans_le_chemin`, pas le contrôle de la racine.
**Scénario :** un administrateur installe par `C:\Lien\BilanPosturo`, où `C:\Lien` est une
jonction créée sous `C:\` vers un dossier sûr. `icacls /save` et `GetNamedSecurityInfoW`
suivent la jonction (`icacls` n'agit sur le lien lui-même qu'avec `/L`) et jugent les droits
de la cible : accepté. Mais l'objet jonction hérite `AU:M` de `C:\` : un compte ordinaire peut
le supprimer (`DELETE`), recréer un vrai dossier `C:\Lien` (`AU:AD` sur `C:\`) et y poser son
`BilanPosturo`, que SYSTEM exécutera au redémarrage. Il faut une installation faite à travers
une jonction : rare, d'où la gravité faible. Non éprouvé sous Windows.
**Propriété à rétablir :** comme pour le Python, le chemin de la racine, ancêtres compris, ne
contient ni lien, ni jonction, ni point de montage, sinon refus. Dans le périmètre.

### Ce que l'auditeur a éprouvé au réaudit

- Copie `git ls-files -z` neuve, hors du dépôt : `tests.test_installation` sous `python3` et
  `python3 -O` → un seul échec, le témoin attendu d'une copie sans `.git`.
- Six mutations, toutes rouges sous `python3` **et** `-O`, le témoin revenant à 1 après
  restauration : tout en portée « volume » (`DELETE` ignoré), `immediat` ignoré, contrôle des
  parents retiré de `proteger_racine`, puis de `controler`, `/setowner` des secrets retiré,
  `pyvenv.cfg` ignoré. `git diff` du dépôt vide ensuite.
- Les simulations du premier tour (faux `icacls`, faux propriétaires) rejouées contre le module
  corrigé, avec témoins.
- Ordre lu dans `proteger_racine` : configuration → parents → `refuser_racine_web` → liens →
  plan `icacls` → relecture ; et dans le script : `controler` → `-Verifier` → `proteger-racine`
  → sonde → tâches.
- Non éprouvé : le comportement de `net session` avec `LanmanServer` arrêté, et une racine
  derrière une jonction. **Exécution Windows à demander** sur la VM de 8.11.

Les deux échecs intermittents Windows 3.13 de C5-T2 signalés par l'implémenteur sont hors
tranche ; non examinés ici.

---

## Contrôle après la revue — 2026-12-12

**Périmètre :** `f3a8395..1c12754` : `serveur/installation.py`, `installer-demarrage.ps1`,
`outils/faire-paquet.sh` et leurs tests. CI : run 48891520225 sur `1c12754`, sept jobs `success`.
**Verdict :** CONFORME

**Vérifié :**
- **(6) `$pythonw`** : aucune occurrence oubliée. `$python` et `$Python` ne font qu'une variable
  en PowerShell ; il ne reste que le paramètre, lu l. 86-93. La tâche du serveur, `maj.py
  proteger`, la tâche de mise à jour, `controler` et le `python.exe` voisin, qui exécute la sonde
  et `sonder-sante`, partent tous du chemin résolu.
- **(5) `copier_en_crlf`** : sortie identique octet pour octet à la conversion de référence
  (fins de ligne seules changées) pour les trois scripts du dépôt. Le BOM est conservé sur les
  `.ps1` et absent du `.bat`. Même résultat sur un fichier piège (BOM, UTF-8 accentué, octets
  invalides `\xff\xfe`, `%`, `%s`, fins mêlées, dernière ligne sans fin), sous la locale du Mac
  et sous `LC_ALL=C`. Seuls ces trois fichiers sont convertis.
- **(3)** : une `OSError` ou une `SubprocessError` levée par `lancer` sort par `Refus` avec le
  message de retour arrière.
- **(2)** : le nom vient de `os.path.basename(serveur.CONFIG)`.
- **(4)** : `_est_un_lien` est le seul prédicat ; `liens_dans_le_chemin` et `_a_un_lien`
  l'appellent.

### Faible — Une expiration pendant la relecture des secrets sort encore par une trace
**Où :** `serveur/installation.py:813` (`except (OSError, ValueError)`, sans `SubprocessError`).
**Scénario :** après tous les effets, la seconde lecture d'un secret par `lire_droits_windows`
dépasse `DELAI_ICACLS` : `TimeoutExpired` n'est pas rattrapée, l'installateur sort par une trace
Python, sans le message de retour arrière. Simulé avec le module : `TimeoutExpired` → exception
non rattrapée ; témoin `OSError` au même endroit → `Refus` qui cite `/inheritance:e`.
Improbable : `icacls` sur un seul fichier, borné à 300 s.
**Propriété à rétablir :** tout échec d'`icacls` après le premier effet sort par le même
refus que le point (3).

### Faible — La fidélité du contenu converti n'est pas gardée, et une source absente donne un script vide sans erreur
**Où :** `outils/faire-paquet.sh:95-99` ; `tests/test_paquet.py`
(`test_les_scripts_windows_partent_en_crlf…`).
**Scénario :**
- **Mutation qui survit :** `tr -d '\r#'` supprime tous les `#` des scripts. Elle survit à tout
  `tests.test_paquet` : le test ne juge que les fins de ligne, le BOM et plus de cinq lignes.
- **Source illisible :** la redirection de `tr` échoue, mais le statut du tube est celui d'`awk`.
  Le `||` ne voit rien et le paquet contient un script vide, code 0 (éprouvé : « No such
  file », puis un fichier de 0 octet). Les trois scripts ne sont pas dans la liste
  `obligatoire`.
- La conversion actuelle est exacte ; c'est la garde qui manque.

**Propriété à rétablir :** le paquet porte exactement la source, fins de ligne mises à part, et
toute lecture qui échoue arrête la fabrication.

### Faible — Deux messages des scripts invitent encore à lancer `python` du PATH en console administrateur
**Où :** `installer-demarrage.ps1:330` (« python serveur\maj.py proteger ») ;
`desinstaller-demarrage.ps1:32` (« python serveur\maj.py etat / reprendre »).
**Scénario :** même chemin que le constat moyen du premier tour, levé dans les fiches mais pas
dans ces messages, qui s'affichent justement dans une console élevée. Textes antérieurs à la
tranche (C5-T2, `b40840b`). Propriété : citer le `python.exe` contrôlé, comme les fiches.

**Éprouvé :**
- Conversion comparée à une référence Python sur les trois vrais scripts et sur un fichier
  piège, sous deux locales.
- Mutation `tr -d '\r#'` dans un clone sans `origin` : survit à `tests.test_paquet` ; témoin
  et restauration verts.
- Simulation `TimeoutExpired` / `OSError` dans la relecture.
- `git diff` du dépôt vide hors ce fichier.
