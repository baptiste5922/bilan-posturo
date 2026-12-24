# Mise à niveau à distance du cabinet pilote — de `d43350a` à `candidat-cabinet-01-b`

> **Version du 23 décembre 2026.** Déroulée et corrigée sur un Windows d'intégration continue
> (`docs/essais/C1-T4b-repetition-ci.md`), puis **sur une VM le soir du 23 décembre** (annexe B.4) :
> Assistance rapide éprouvée vers un second PC, §1 à §8 joués sur la VM. Le 24 décembre, **la
> tablette du cabinet** a exporté depuis les deux formulaires, puis rechargé le nouveau après un redémarrage.
> Le retour arrière du §12.3 (variante A) a été joué sur la VM le même jour. **Restent dus** : le
> stylet (§10.5, au jour J), et `/sante` session Windows fermée (§10.7).
> Version du 18 décembre : corrige le brouillon du 17 décembre
> d'après sa revue (`docs/revues/C1-T4b-fiche.md` : M1 à M7, m1 à m9) et la livraison d1
> de C3-T3d, fusionnée le 18 décembre (`docs/revues/C3-T3d1.md`, dernière section).
> Seconde revue (`docs/revues/C1-T4b-fiche-2.md`) : M1 et m1 à m9 repris.

| Ce qu'on livre | Valeur |
|---|---|
| SHA livré | `19ee2fe94a24192a367e90617e2fd7e0899575cd` |
| Étiquette | `candidat-cabinet-01-b` |
| Archive | `BilanPosturo-2026-12-23.zip`, fabriquée le 23 décembre ; son SHA-256 est écrit **à un seul endroit** : `$empreinteZip`, §1.2. Celle du 20 décembre ne sert plus |

Le même SHA à la répétition et au jour J (§0.1). Les blocs `sh` le lisent dans ce tableau.

Fiche d'exécution de **C1-T4b** : faire passer le PC et la tablette du cabinet pilote de
la version installée fin août (`d43350a`, étiquette `production-cabinet-01`, fiche
`docs/production/cabinet-01.md`) au commit étiqueté **`candidat-cabinet-01-b`** (§0.1), à
distance, selon les décisions D-P1 à D-P7 (`docs/ROADMAP.md`, bloc C1-T4b, décisions du
15 décembre et précisions du 17 décembre).

**Qui fait quoi.** Baptiste pilote depuis une **VM Windows** de son Mac, par *Assistance
rapide* (D-P1 : l'aidant ne peut pas être sur Mac). La praticienne ouvre la séance,
clique « Oui » aux demandes d'autorisation de Windows, tape **elle-même** tout mot de
passe, et manipule la tablette, guidée au téléphone : Assistance rapide ne montre que le PC.

**Conventions.**
- Toute console est **Windows PowerShell 5.1** : menu Démarrer, taper « Windows
  PowerShell ». Jamais PowerShell 7 (`pwsh`), ni un `powershell` tapé depuis lui : il
  hériterait du `PSModulePath` de `pwsh` et perdrait `Get-FileHash`
  (`docs/essais/C3-T3d-windows.md`, §2). Le bloc de variables (§1.2) le vérifie.
- « Console » = ouverte normalement ; « console admin » = clic droit, *Exécuter en tant
  qu'administrateur*, puis « Oui » de la praticienne.
- Les renvois au code citent une **fonction, une constante ou un message**, jamais un
  numéro de ligne (ils se périment à chaque livraison) ; seuls les renvois préfixés
  `d43350a:` portent un numéro, puisque ce commit ne bouge plus.
- **Dire :** marque la phrase exacte à dire à la praticienne.

---

## Déroulé du jour J

Un jour sans consultation **ce jour-là ni le lendemain** (D-P7). Chaque étape a son
critère d'arrêt : s'il est atteint, on s'arrête là (règle 5) et, si le PC a déjà été
modifié, on revient en arrière (§12).

| # | Étape | § | Qui | Arrêt si |
|---|---|---|---|---|
| 0 | Gel vérifié, archive prête, preuve 760 px faite, répétition passée | §0, annexes | Baptiste | SHA ≠ celui de la répétition ; un point « Bloque J » ouvert (annexe A) |
| 1 | Logiciels fermés, notifications coupées, séance ouverte, variables | §1.1-1.2 | praticienne, puis Baptiste | autre console que PowerShell 5.1 |
| 2 | Constats, lecture seule | §1.3-1.11 | Baptiste | empreintes ≠ `d43350a` ; `dossier_pdf` sur lecteur réseau ou sous `formulaire\` |
| 3 | La tablette avant : rien en cours, rien d'égaré | §2 | praticienne, au téléphone | un bilan non reporté au PC |
| 4 | Python 3.14.11 pour tous (serveur d'août encore en marche, sauf 3.14 de profil, §3) | §3 | Baptiste ; « Oui » | signature ≠ Python Software Foundation ; chemin hors `C:\Program Files` |
| 5 | Archive : téléchargement, empreinte, extraction | §4 | praticienne, puis Baptiste | empreinte ≠ §0.2 ; une donnée dans le paquet |
| 6 | **Arrêt** de l'ancien serveur, sauvegarde | §5 | praticienne, puis Baptiste | code `robocopy` ≥ 8 ; comptes ou empreintes différents |
| 7 | Pose du nouveau code (variante A ou B) | §6 | Baptiste | code ≥ 8 ; `Compare-Object` non muet |
| 8 | Bloc `cabinet` et mot de passe | §7 | la praticienne pour le mot de passe | « Refusé : … » deux fois |
| 9 | Démarrage en console, `-Verifier`, installation | §8 | Baptiste ; « Oui » | sortie absente des tableaux du §8 |
| 10 | **Favori de secours, posé et ouvert** (D-P6), avant tout bilan réel | §9 | praticienne, au téléphone | `index-v1.html` ne s'ouvre pas |
| 11 | Vérifications, deux exports d'essai, A5 | §10.1-10.6 | Baptiste, praticienne | un export refusé ; un « DIFFERENT » |
| 12 | Ce qui change, purge des journaux, retour arrière expliqué | §11, §12.1 | Baptiste | — |
| 13 | **Redémarrage exigé**, `/sante` depuis la tablette avant la session | §10.7 | praticienne | `/sante` muet après redémarrage |

Le cabinet ne peut produire aucun bilan de l'étape 6 à la fin de l'étape 9 : c'est la
seule fenêtre sans serveur, réduite en jouant §3 et §4 avant l'arrêt.

---

## Règles de la séance

1. **Aucun mot de passe ne passe par Baptiste.** La praticienne tape le sien (§7, fenêtres
   d'identification du navigateur, §10.6) et, si Windows le demande, celui d'un compte
   administrateur, qu'**elle seule** connaît. Baptiste dit « je lâche le clavier » et ne
   touche plus à rien jusqu'à ce qu'elle ait fini.
2. **Rien d'un patient à l'écran.** Assistance rapide montre **tout le bureau** : messagerie,
   dossier patient et agenda fermés, notifications coupées (§1.1). Ne jamais afficher
   `config.json` en entier (il porte l'empreinte du mot de passe), seulement les clés
   nommées ici. Ne jamais ouvrir `journal.log` (nominatif). Le dossier des bilans ne se
   liste que par le filtre `*Essai*` (§10.5). `robocopy` écrit dans `$journalCopie`, jamais
   à l'écran : un échec y nommerait le fichier en cause, donc un patient. On n'ouvre pas
   ce journal en séance. **Ni capture d'écran ni enregistrement de la séance** côté aidant,
   pas même pour la répétition d'un cas.
3. **Les données du cabinet ne se touchent pas** : `config.json` (sauf par `--config`, §7),
   `cle.pem`, `certificat.pem`, `autorite.crt`, `autorite-cle.pem`, `journal.log*`, le
   dossier des bilans. Le paquet n'en contient aucune et la pose ne supprime rien.
4. **Chaque nouvelle console** reçoit d'abord le bloc de variables du §1.2, tel que
   corrigé au fil des constats. Aucun contrôle ne dépend d'une variable calculée dans une
   autre console.
5. **Toute sortie inattendue arrête la séance** à l'étape en cours. On ne répare pas en
   improvisant : soit le cas est prévu ici, soit on revient en arrière (§12) et on
   comprend sur la VM.
6. **Si la liaison tombe**, la commande lancée continue sur le PC. Au retour (nouveau code
   d'Assistance rapide) : nouvelle console, bloc de variables, puis relire l'état sans
   rien relancer à l'aveugle :
   ```powershell
   Get-ScheduledTask -TaskName "BilanPosturo*" -ErrorAction SilentlyContinue | Format-Table TaskName, State
   Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue
   if (Test-Path "$racine\technique.log") { Get-Content "$racine\technique.log" -Tail 5 -Encoding UTF8 }
   ```
   `$LASTEXITCODE` est perdu : `robocopy` (sans `/MIR` ni `/PURGE`) et
   `installer-demarrage.ps1` se rejouent sans dommage, l'installateur acceptant sur le port
   le serveur de cette même installation (`controler_port`, preuve par le certificat).
   `--config` interrompu n'écrit rien (l'écriture est sa dernière action) ; un
   `config.json` illisible après coupure se restaure depuis la sauvegarde (§7).
7. **Le code joué est celui de l'étiquette** `candidat-cabinet-01-b`, le même qu'à la
   répétition (§0.1).

---

## 0. Avant le jour J (Baptiste)

### 0.1 Le gel : ce qu'on déploie

**Règle.** La répétition sur VM et le jour J se jouent sur **le même SHA**, celui de
l'étiquette légère `candidat-cabinet-01-b`, posée sur le SHA livré du tableau de tête.
C'est une étiquette **neuve** : `candidat-cabinet-01` (`25364a6`) ne bouge pas, et ne se
livre plus. Dans le paquet, le SHA livré n'en diffère que par `formulaire/script.js` : le
nom du PDF est lu avant la capture, et non après. C3-T3d d1 y est déjà (fusionnée le 18
décembre). **Rien ne se fusionne entre la répétition et le jour J** ; d2 et d3 se
fusionnent après le jour J. Entre les deux, `main` n'admet que des commits de documentation
(cette fiche, le SHA reporté, ce que la répétition corrige dans le texte). Une correction
de **code** imposée par la répétition appelle une étiquette neuve (aucune ne se déplace) et
oblige à **répéter de nouveau**.

**Étiquetage**, une fois, quand le SHA livré est sur `main`, CI verte (commandes lancées à
la racine du dépôt) :

```sh
git switch main && git fetch origin --tags && git pull --ff-only
test "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" && echo "main local = origin/main"
SHA=$(sed -n 's/^| SHA livré | `\([0-9a-f]\{40\}\)`.*/\1/p' docs/production/mise-a-niveau-cabinet-01.md)
git merge-base --is-ancestor "$SHA" origin/main && echo "le SHA livré est sur main"
git tag candidat-cabinet-01-b "$SHA"
git push origin candidat-cabinet-01-b
git rev-parse candidat-cabinet-01-b
```

Étiquette **légère**, sans message : `git rev-parse` rend directement le SHA du commit, et
aucun message d'étiquette n'échappe à la garde de confidentialité (CLAUDE.md).

**Contrôle, avant la répétition et de nouveau le matin du jour J** (`SHA` lu dans le
tableau de tête) :

```sh
SHA=$(sed -n 's/^| SHA livré | `\([0-9a-f]\{40\}\)`.*/\1/p' docs/production/mise-a-niveau-cabinet-01.md)
git fetch origin --tags
test "$(git rev-parse candidat-cabinet-01-b)" = "$SHA" && echo "étiquette conforme"
git diff --stat "$SHA" origin/main -- . ':(exclude)docs' ':(exclude)CLAUDE.md' ':(exclude)README.md'   # doit être vide
git show "$SHA":formulaire/version.json                             # la version livrée
env -u GITHUB_TOKEN gh run list --workflow tests.yml --branch main --limit 10 --json headSha,status,conclusion
```

Attendu : « étiquette conforme » (sinon l'étiquette a bougé : arrêter) ; un `git diff`
**vide** (aucun code n'a bougé sur `main` depuis l'étiquette ; la documentation, dont
`CLAUDE.md` et `README.md`, peut bouger) ; dans la liste JSON, l'entrée dont `headSha` est le SHA candidat porte
`"status":"completed"` et `"conclusion":"success"`. Lire la conclusion, pas le code de
sortie (`gh run view` rend 0 sur un échec, CLAUDE.md). Le `git status` de l'arbre de
travail est sans objet : le paquet est tiré du SHA par `git archive`.

### 0.2 Le paquet : fabriqué une fois, joué deux fois

Fabriqué dans un bac jetable tiré du SHA noté (pas du nom de l'étiquette), jamais depuis l'arbre de travail (la
racine du dépôt porte les données réelles d'un cabinet). **Une seule fabrication** :
l'archive porte des dates de fichiers, deux fabrications n'ont pas la même empreinte. La
même archive sert à la répétition et au jour J ; la garder hors du dépôt.

```sh
SHA=$(sed -n 's/^| SHA livré | `\([0-9a-f]\{40\}\)`.*/\1/p' docs/production/mise-a-niveau-cabinet-01.md)
test "$(git rev-parse candidat-cabinet-01-b)" = "$SHA" || echo "ÉTIQUETTE DÉPLACÉE : ARRÊTER"
BAC=$(mktemp -d)
git archive --format=tar "$SHA" | tar -x -C "$BAC"
sh "$BAC/outils/faire-paquet.sh" cabinet-01
ZIP=$(ls "$BAC"/BilanPosturo-*.zip); P=$(basename "$ZIP" .zip)
shasum -a 256 "$ZIP"
for f in serveur/serveur.py formulaire/index.html formulaire/script.js formulaire/schema.json; do
  printf '%s  %s\n' "$(unzip -p "$ZIP" "$P/$f" | shasum -a 256 | cut -d' ' -f1)" "$f"
done
```

Attendu : « Archive créée : BilanPosturo-AAAA-MM-JJ.zip (client : cabinet-01) », puis la
liste de l'archive. Le script refuse et **efface** l'archive s'il manque l'une des
**dix-sept** pièces obligatoires de sa boucle `obligatoire` (dont `index-v1.html`,
`moteur/rendu.js`, `schema.json`, `version.json`, `installation.py` et, depuis d1,
`generer_autorite.py`), ou si le schéma de l'archive n'est pas, à l'octet, celui de
`clients/cabinet-01/schema.json`. Le paquet ne contient ni `clients/`, ni logo de
`formulaire/images/cabinet/` (refus avant copie), ni aucune donnée du cabinet.

Noter : le nom de l'archive, son SHA-256 (`$empreinteZip`, §1.2) et les quatre empreintes
de fichiers (§6, et `docs/production/cabinet-01.md` au §13.3).

**Transmission (P10).** Déposer l'archive sur un lien de téléchargement court. Le jour J,
Baptiste **lit le lien au téléphone** et la praticienne le tape dans une fenêtre InPrivate
(§4) : pas de courriel, sa messagerie reste fermée. L'archive ne contient ni donnée de
santé ni secret ; le schéma du cabinet est déjà public dans le dépôt.

### 0.3 L'identité du cabinet

Les sept champs du bloc `cabinet` sont ceux de `CONFIG_DEFAUT`, dans l'ordre de
`CLES_CABINET` (`serveur/serveur.py`) : `nom`, `praticien`, `adresse`, `courriel`,
`telephone`, `logo`, `convention_nommage`. Les valeurs se relèvent dans le HTML installé :
`git show d43350a:formulaire/index.html`, section `#infos_podo`, quatre `<p>`
(`d43350a:formulaire/index.html:64-68`).

| Champ | Source | À noter |
|---|---|---|
| `nom` | aucune (usage interne, non affiché) | le nom du cabinet, ou vide |
| `praticien` | 1er `<p>` | **pivot** : vide, l'export est refusé |
| `adresse` | 2e `<p>` | |
| `courriel` | 3e `<p>`, **sans** « mail: » | le formulaire remet le préfixe |
| `telephone` | 4e `<p>`, **sans** « tel: » | idem |
| `logo` | `images/favicon.jpeg` (`d43350a:formulaire/index.html:61`) | garder le défaut (P13) |
| `convention_nommage` | défaut `Bilan_{date}_{patient}` | garder : nom de fichier identique à `d43350a` |

Les noter **hors du dépôt** (`outils/atelier/identite-cabinet.json`, ignoré par Git),
jamais dans cette fiche.

### 0.4 La preuve d'inertie à 760 px (P13)

Le constat de C2-T2 ne l'a faite qu'à 1 280 px ; à 760 px, « l'inertie n'y a pas été
rejouée » (`CONSTAT-2026-11-06-C2-T2.md`, §5), et `docs/production/cabinet-01.md` demande
de la refaire à cette livraison. Le logo restant le défaut, elle ne dépend de rien du
cabinet : elle se fait **sur le Mac, avant la répétition**.

Méthode du constat C2-T2 (§1 et §2), au SHA candidat, avec `ESSAI_LARGEUR=760` :
- bac à sable tiré de l'étiquette (`git archive candidat-cabinet-01-b`), identité fictive,
  `generer_autorite.py 127.0.0.1` et `serveur.py` lancés **dans le bac**, jamais depuis le
  dépôt ;
- « avant » = `git show 715c0b1:formulaire/script.js` (la référence de C2-T2), « après » =
  le `script.js` du candidat, échangés dans le bac entre deux exports ;
- `outils/reference-visuelle/produire.js moteur`, `ESSAI_PAGE=index-v1.html` puis
  `index.html`, **au moins six exports** entrelacés de chaque côté ;
  `outils/reference-visuelle/empreintes-pages.js`, comparaison **par ensembles** par page.

Vers 760 px, le bilan témoin fait six pages (pièges « Piloter Chrome » de CLAUDE.md), et
la page 5 (le haut de la planche des empreintes plantaires) a **deux variantes connues**,
A et B, de cause non établie, présentes sur `d43350a` lui-même
(`CONSTAT-2026-11-06-C1-T4a.md`, §3). D'où la règle, par page et pour chaque page servie :
- pages 1 à 4 et 6 : **une seule empreinte**, la même avant et après ;
- page 5 : chaque empreinte observée, avant comme après, est **l'une de deux**, et les deux
  côtés ont au moins une empreinte commune ; que A ou B manque d'un côté n'est pas un écart.

Tout autre écart (une troisième empreinte en page 5, une deuxième ailleurs, une empreinte
propre à un seul côté hors page 5) arrête : **pas de jour J** avant d'en connaître la
cause. Résultat consigné dans un constat daté sous `docs/references-visuelles/`.

### 0.5 Prévenir la praticienne

Par téléphone, quelques jours avant :
- la date : aucune consultation **ce jour-là ni le lendemain** (D-P7) ;
- la taille du dossier des bilans : **Dire :** « Clic droit sur le dossier *bilans*,
  Propriétés : quelle taille ? » (rien d'autre ne s'affiche qu'un total) ;
- la durée à bloquer : **B-30 + 2 × (taille des bilans ÷ débit de copie relevé en B-29)
  + une heure** ; la copie du §5.2, et celle d'un retour arrière, dépendent de cette
  taille, que la VM et ses trois bilans fictifs ne reproduisent pas ;
- avoir le mot de passe du formulaire en tête (P11) ; si son compte Windows n'est pas
  administrateur, celui d'un compte administrateur aussi, qu'elle seule tapera ;
- tablette chargée, aucun bilan en cours, **stylet sous la main et chargé** (§10.5) ;
- si D-P3 conduit à une dérogation : son accord écrit (P7) ;
- l'annonce de la purge des journaux (§11.3), à redire en séance.

### 0.6 La répétition

Toute la fiche, sur une VM portant `d43350a`, avec **l'archive du §0.2** (annexe B). Pas de
jour J sans elle, ni avec un SHA autre que le sien.

---

## 1. Ouverture et constats (lecture seule)

### 1.1 Avant d'ouvrir la séance

**Dire :** « Avant que je voie votre écran : fermez tous vos logiciels, le dossier patient,
l'agenda, la messagerie et le navigateur. Puis Paramètres, Système, Notifications, et
activez *Ne pas déranger*. Enfin, clic droit sur le Bureau, Affichage, et décochez
*Afficher les icônes du Bureau*. »

Puis elle ouvre *Assistance rapide* **en administrateur** (menu Démarrer, taper « Assistance
rapide », clic droit, *Exécuter en tant qu'administrateur*, « Oui ») : c'est ainsi que l'aidant a
pu écrire dans une console admin le 23 décembre ; un lancement ordinaire n'est pas éprouvé jusqu'au
bout. Elle choisit d'obtenir de l'aide, saisit le code que Baptiste lui lit et **accepte le contrôle total**.
Elle ouvre enfin Edge en **fenêtre InPrivate** (Ctrl+Maj+N : ni historique ni saisie
mémorisée à l'écran) sur la page de cette fiche, dans le dépôt public, branche `main` :
les commandes se copient-collent **sur le PC**, sans traverser la liaison (P2) : icône de copie
du bloc sur la page, puis clic droit dans la console. Depuis un Mac, les caractères qui demandent
Cmd, Option ou Ctrl (`\`, `|`, `"`…) **ne passent pas**, et un texte copié sur le Mac non plus.

**Si l'aidant ne peut pas taper dans une console admin** (P3, B-3) : fermer la séance, vérifier
qu'*Assistance rapide* a bien été lancée en administrateur sur le PC, refaire l'essai. S'il échoue encore : pas de mise à niveau à distance,
on s'arrête avant toute modification.

### 1.2 Le bloc de variables

Ouvrir une console. Relever d'abord le dossier des téléchargements de la praticienne :

```powershell
(New-Object -ComObject Shell.Application).NameSpace('shell:Downloads').Self.Path
```

Puis coller ce bloc, en reportant **à la main** les valeurs entre chevrons au fil des
constats (`$telech` et `$jour` sont écrits, pas calculés : une console admin ouverte sous
un autre compte n'aurait pas le même profil, une console ouverte après minuit pas la
même date) :

```powershell
# --- Variables de séance : à recoller dans CHAQUE nouvelle console ---
if ($PSVersionTable.PSVersion.Major -ne 5) { Write-Warning "Pas Windows PowerShell 5.1 : fermer cette console." }
$racine       = "C:\BilanPosturo"                    # 1.4 ; variante B : C:\BilanPosturo dès le 6.2
$ancienne     = ""                                   # variante B : la racine relevée au 1.4
$ancienPython = "<ExecutablePath relevé au 1.4>"     # le Python du serveur d'août
$port         = 8000                                 # 1.8
$dossierPdf   = "bilans"                             # dossier_pdf, relevé au 1.8
$paquet       = "BilanPosturo-2026-12-23"            # nom de l'archive, sans .zip (0.2)
$empreinteZip = "e6a21cf47ee8fcb545a38889075f0ebe001ea646b4beee523c0df5486bdd58c1"
$jour         = "AAAAMMJJ"
$telech       = "<dossier relevé ci-dessus>"
$extrait      = "$telech\$paquet-extrait"
$sauvegarde   = "C:\BilanPosturo-sauvegarde-d43350a-$jour"
$journalCopie = "$telech\BilanPosturo-copie-$jour.log" # sorties de robocopy : jamais affichées
$python       = "C:\Program Files\Python314\python.exe"
$pythonw      = "C:\Program Files\Python314\pythonw.exe"
$noms         = "config.json","cle.pem","certificat.pem","autorite.crt","autorite-cle.pem"   # 1.9
$donnees      = $noms | ForEach-Object { Join-Path $racine $_ }
$copies       = $noms | ForEach-Object { Join-Path $sauvegarde $_ }
$bilans       = if ([IO.Path]::IsPathRooted($dossierPdf)) { $dossierPdf } else { Join-Path $racine $dossierPdf }
```

Attendu : aucun avertissement. Sinon, fermer la console et ouvrir « Windows PowerShell ».
**Remplir le bloc dans le Bloc-notes, puis le coller**, et le recoller dans chaque console, admin
comprise. Collé tel quel, il ne signale rien et l'échec vient plus loin (répétition du 23 décembre).
Contrôle, une fois `$ancienPython` relevé : `Test-Path $ancienPython` rend `True`, et `$jour`,
`$telech` affichent leurs vraies valeurs.
`$journalCopie` reste dans `$telech` : une console ordinaire **ne peut pas** créer un fichier à la
racine de `C:\`, et `robocopy` s'arrête alors sur le code 16 sans rien copier.

### 1.3 Windows, l'architecture, le compte

```powershell
Get-CimInstance Win32_OperatingSystem | Format-List Caption, Version, OSArchitecture
$env:PROCESSOR_ARCHITECTURE
whoami /groups | Select-String "S-1-5-32-544"
```

Attendu : « Microsoft Windows 11 Professionnel » ou « … Famille » (décide de D-P3) ;
`AMD64` (`ARM64` : l'installeur reste celui d'amd64, que Windows 11 exécute par
émulation ; même dossier `Python314`). Une ligne au `whoami` : son compte est
administrateur, elle cliquera « Oui ». Aucune : Windows lui demandera en plus le mot de
passe d'un administrateur, qu'elle tape seule (règle 1).

### 1.4 Où est l'installation, comment le serveur est lancé

```powershell
Get-CimInstance Win32_Process -Filter "Name LIKE 'python%'" | Format-List ProcessId, ExecutablePath, CommandLine
Get-NetTCPConnection -State Listen -LocalPort 8000 -ErrorAction SilentlyContinue | Format-Table LocalAddress, LocalPort, OwningProcess
Get-ChildItem -Path C:\ -Filter serveur.py -Recurse -Depth 2 -ErrorAction SilentlyContinue | Select-Object FullName
Get-ChildItem -Path $env:USERPROFILE -Filter serveur.py -Recurse -Depth 4 -ErrorAction SilentlyContinue | Select-Object FullName
$sh = New-Object -ComObject WScript.Shell
"Startup","CommonStartup","Desktop","CommonDesktopDirectory" | ForEach-Object { [Environment]::GetFolderPath($_) } |
    Get-ChildItem -Filter *.lnk -ErrorAction SilentlyContinue | ForEach-Object {
        $l = $sh.CreateShortcut($_.FullName)
        if ("$($l.TargetPath) $($l.Arguments)" -match 'demarrer-serveur|serveur\.py') { "{0} -> {1} {2}" -f $_.FullName, $l.TargetPath, $l.Arguments } }
Get-ScheduledTask | Where-Object TaskName -like "*ilan*"
```

Ce qu'on doit voir, et reporter dans le bloc :
- un `python.exe` dont la ligne de commande contient `serveur.py` : son `ExecutablePath`
  va dans `$ancienPython` ;
- le port 8000 tenu par ce processus (sinon le port est autre : §1.8) ;
- un seul `…\serveur\serveur.py` : son parent est la racine, à reporter dans `$racine` ;
- les raccourcis vers `demarrer-serveur.bat` ou `serveur.py` (*Démarrage* ou Bureau),
  seuls affichés : aucun autre raccourci, donc aucun nom de patient, ne sort à l'écran.
  Comment elle lance le serveur (P5) ; noter leurs chemins (§8.4) ;
- **aucune tâche planifiée** : `d43350a` n'en crée pas. Une tâche trouvée ici est faite
  main : la noter, ne pas y toucher, décider.

**Racine à la racine d'un disque** (`C:\BilanPosturo`) : variante A du §6. **Ailleurs**
(Bureau, Documents, Téléchargements, OneDrive) : variante B. L'installateur refuserait ce
dossier, par « … est sous un dossier que des comptes ordinaires peuvent modifier » ou,
depuis d1, par « … passe par un lien ou une jonction » (P4) ; la conclusion est la même.

### 1.5 La version installée est-elle `d43350a` ?

```powershell
Set-Location $racine
Get-FileHash serveur\serveur.py, formulaire\index.html, formulaire\script.js, formulaire\style.css | Format-Table Hash, Path -AutoSize
```

Attendu (`docs/production/cabinet-01.md`, la casse ne compte pas) :

| Fichier | SHA-256 |
|---|---|
| `serveur\serveur.py` | `61c2ffbf2159c88ef5b177ed1de63e46e1f8ac191f98f8a3dfe20d5462422824` |
| `formulaire\index.html` | `9f1d04575394eaa476f3a78a4b51e3320badf65b0fee78bc8f81f0a3e6a461d9` |
| `formulaire\script.js` | `c383037803304134f40ad1c6b3910033b88bd51e8eb4f08376b1cdb980550ca6` |
| `formulaire\style.css` | `0a5e3e9d927bbb174b4a317a45078482e537324cfa58c2004036ea513c6af196` |

Une empreinte différente (autre fichier, ou fins de ligne Windows) : **arrêter et
décider** ; la suite et le retour arrière de la tablette supposent `d43350a`.

### 1.6 Les Python présents

```powershell
Get-Command python, python3, py, pythonw -All -ErrorAction SilentlyContinue | Format-Table Name, Source -AutoSize
Get-ChildItem "C:\Program Files\Python3*" -Directory -ErrorAction SilentlyContinue | Select-Object FullName
```

- `…\AppData\Local\Programs\Python\Python3xx\` : pour l'utilisateur seul, **refusé** par
  l'installateur (`controler_python`, D-P2) ;
- **un 3.14 pour l'utilisateur seul** (`…\Python\Python314\`) : l'installeur du §3 ne saurait que
  le mettre à niveau sur place ; le §3 le désinstalle d'abord (étape 3) ;
- `…\Microsoft\WindowsApps\…` : alias ou Python du Microsoft Store, **refusé** (P6) ;
- `C:\Program Files\Python314\` : déjà installé pour tous ; le §3 se saute, le §8.2
  jugera, et un refus y ramène au §3. Une autre version sous `C:\Program Files` : le §3
  installe la 3.14.11 à côté (D-P2), sans y toucher.

### 1.7 L'espace disque

```powershell
Get-PSDrive C | Format-Table Name, @{n="Libre (Go)"; e={[math]::Round($_.Free/1GB,1)}}
"{0:N0} Mo" -f ((Get-ChildItem $racine -Recurse -File -Force | Measure-Object Length -Sum).Sum / 1MB)
```

Il faut deux fois la taille du dossier, plus 1 Go (P16). Sinon, arrêter.

### 1.8 La configuration, sans l'empreinte du mot de passe

```powershell
$cfg = Get-Content "$racine\config.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$cfg.PSObject.Properties.Name
"port = {0} ; dossier_pdf = {1}" -f $cfg.port, $cfg.dossier_pdf
```

**Jamais `$cfg` seul, jamais `Get-Content config.json`** : le fichier porte `mot_de_passe`.
`$cfg` ne sert qu'ici ; la suite lit `$port` et `$dossierPdf` dans le bloc.

Attendu : les six clés de `d43350a` (`port`, `dossier_pdf`, `utilisateur`, `mot_de_passe`,
`certificat`, `cle_privee`), **pas** de `cabinet`. Port vide : 8000. Reporter `$port` et
`$dossierPdf` dans le bloc, puis le recoller. `dossier_pdf` (P12) :
- relatif (`bilans`) : sous `$racine`, copié au §5 ;
- absolu local : hors de l'installation, la mise à niveau n'y touche pas ;
- lettre de lecteur réseau (`Z:\…`) : l'installateur refusera (`controler_lecteur`) ;
  **arrêter**, un chemin UNC est à décider ;
- sous `formulaire\` : le nouveau serveur refuserait de démarrer ; **arrêter**, décider.

### 1.9 Les fichiers du certificat

```powershell
Test-Path $donnees
```

Attendu : cinq `True`. Sans `autorite.crt`, l'installateur ne peut pas juger `/sante` :
arrêter. Sans `autorite-cle.pem`, le serveur démarre mais ne réémettra pas seul son
certificat : le noter, et **retirer ce nom de `$noms`** dans le bloc (sinon les
comparaisons des §5 et §6 échouent sur un fichier absent).

### 1.10 Le réseau

```powershell
Get-NetConnectionProfile | Format-Table Name, NetworkCategory
Get-NetFirewallRule -DisplayName "Bilan posturologique" -ErrorAction SilentlyContinue | Format-Table DisplayName, Enabled, Profile
ipconfig | Select-String "IPv4"
```

Attendu : réseau `Private` (P14) ; la règle que posera l'installateur ne vaut que pour le
profil privé. `Public` : le passer en privé (Paramètres > Réseau et Internet), avec son
accord, **mais seulement après le §2** : le pare-feu peut n'avoir autorisé le Python d'août que sur
un réseau public, et la tablette perd alors le PC jusqu'à la fin du §8.3, dont la règle rétablit
l'accès (constaté le 23 décembre ; cette règle sert aussi après un retour arrière). L'adresse IPv4 doit être celle que la tablette ouvre (§2) ; ne l'écrire nulle part.

### 1.11 Le chiffrement (console admin)

```powershell
manage-bde -status C:
```

(et le volume de `dossier_pdf` s'il n'est pas sur `C:`). Attendu : protection activée,
volume entièrement chiffré. Sinon, la décision D-P3 prise avant J (P7) s'applique au §8.3.
Le constat qui fait foi est la ligne `Chiffrement :` de `-Verifier` (§8.2).

---

## 2. La tablette avant (au téléphone)

1. **Aucun bilan en cours** : terminer, ou « Nouveau bilan ».
2. **Rien d'égaré.** `d43350a` n'a pas de file d'attente : un dépôt échoué y est annoncé
   « Dépôt sur le PC impossible (…) » et le PDF ne reste que sur la tablette.
   **Dire :** « Avez-vous eu ce message ces derniers jours ? » Si oui, ces bilans manquent
   au PC : elle les y reporte comme d'habitude, **avant** la suite.
3. **Relever** (P8) : modèle, navigateur et version, l'adresse qu'elle ouvre, et ce
   qu'affiche « Choisir le dossier… » : un nom de dossier, ou « Ce navigateur ne permet
   pas de choisir le dossier » (`d43350a:formulaire/script.js:814`).
4. **Fermer tous les onglets du formulaire**, une fois les points 1 à 3 faits, et ne le
   rouvrir qu'au §9 : une page restée ouverte garde l'ancien code et réécrit son brouillon
   par-dessus celui de la nouvelle.

---

## 3. Python 3.14.11 pour tous les utilisateurs (D-P2)

Joué **avant** l'arrêt du serveur d'août : l'installation de Python ne touche pas un
processus déjà lancé. La tâche du serveur tournera sous SYSTEM, et l'installateur refuse
tout Python qu'un compte ordinaire peut modifier (`controler_python`). La 3.14 est la
version que la CI juge sous Windows depuis le 18 décembre (3.9 et 3.14).

1. Dans la fenêtre InPrivate, ouvrir
   [la page de Python 3.14.11](https://www.python.org/downloads/release/python-31411/) ;
   télécharger **« Windows installer (64-bit) »**, `python-3.14.11-amd64.exe`, **sur tout
   PC, ARM64 compris** : l'installeur ARM64 est « Experimental » et pose un autre dossier.
   **Pas** le « Python install manager », qui installe pour l'utilisateur seul (P15).
2. Authentifier l'installeur, en console :
   ```powershell
   $installeur = "$telech\python-3.14.11-amd64.exe"
   Get-AuthenticodeSignature $installeur | Format-List Status, @{n="Signataire"; e={$_.SignerCertificate.Subject}}
   (Get-FileHash $installeur).Hash
   ```
   Attendu : `Valid`, un signataire « Python Software Foundation » ; l'empreinte égale à
   celle de la page de la version, lue par Baptiste. Sinon : supprimer le fichier, arrêter.
3. **Seulement si le §1.6 a montré un Python 3.14 pour l'utilisateur seul** (dossier
   `…\AppData\Local\Programs\Python\Python314\`) ; sinon, passer à l'étape 4. Devant lui,
   l'installeur n'offre que « Upgrade to Python 3.14.11 », « Install Python 3.14 for all
   users » y est **grisée**, et `/passive InstallAllUsers=1` met lui aussi à niveau le seul
   profil (répétition du 23 décembre). On le désinstalle donc, l'installeur de l'étape 2 déjà
   sur le PC :
   - **Dire :** « Fermez la fenêtre noire du serveur. Pas de bilan sur la tablette jusqu'à ce
     que je vous le dise. » (C'est le §5.1, avancé ; il se rejoue ensuite et reste muet.)
   - Paramètres, Applications, Applications installées : « Python 3.14.x (64-bit) », les trois
     points, **Désinstaller**. Rien d'autre ne se désinstalle.
   - Vérifier, en console :
     ```powershell
     Test-Path $ancienPython
     ```
     Attendu : `False`. Au retour arrière, le geste d'août trouvera le 3.14.11 « pour tous »
     (§12.3), éprouvé avec `d43350a` à la répétition.
4. Lancer l'installeur. Premier écran : cocher « Use admin privileges when installing
   py.exe » et « Add python.exe to PATH », puis **« Customize installation »** (pas
   « Install Now »). Si un lanceur est déjà là, la première case est remplacée par « Python
   Launcher is already installed », grisée : ce n'est pas un écart. *Optional Features* :
   laisser `pip` et `py launcher` ; *Next*.
5. *Advanced Options* : cocher **« Install Python 3.14 for all users »** ; le chemin
   devient `C:\Program Files\Python314`. Le vérifier. *Install*. Demande d'autorisation :
   **Dire :** « Une fenêtre va vous demander l'autorisation : cliquez Oui. »
6. « Setup was successful » ; *Close*. Puis :
   ```powershell
   & $python --version
   Test-Path $pythonw
   ```
   Attendu : `Python 3.14.11` et `True` (les chemins sont complets : le `PATH` de la
   console n'y joue pas). Si l'installeur s'ouvre sur « Modify / Repair / Uninstall », ou si le
   chemin est sous `AppData`, « Install Now » a été choisi : **Uninstall**, puis reprendre à
   l'étape 4 (sans toucher à un autre Python). Sinon : `Get-ChildItem "C:\Program Files\Python3*"` ; si Python
   n'est pas sous `C:\Program Files`, arrêter.

Hors le cas de l'étape 3, **ne pas désinstaller l'ancien Python** : le retour arrière peut en
dépendre (§12.3).
**Pas de `pip install cryptography`** : le certificat existant est conservé, et sa
réémission est en Python pur (`serveur/certificat.py`).

---

## 4. L'archive, avant l'arrêt

Baptiste lit le lien du §0.2 au téléphone ; la praticienne le tape dans la fenêtre
InPrivate et enregistre l'archive dans `$telech`. Puis, en console :

```powershell
if ((Get-FileHash "$telech\$paquet.zip").Hash -eq $empreinteZip) {
    $true
    if (Test-Path $extrait) { Remove-Item $extrait -Recurse -Force }
    Unblock-File "$telech\$paquet.zip"
    Expand-Archive "$telech\$paquet.zip" -DestinationPath $extrait
    Get-ChildItem "$extrait\$paquet" | Select-Object -ExpandProperty Name
    Get-ChildItem "$extrait\$paquet" -Recurse -Force -Include config.json, *.pem, autorite.crt, "journal.log*", "technique.log*" | Select-Object FullName
} else { $false }
```

Attendu : `True`, puis `docs`, `formulaire`, `serveur`, `demarrer-serveur.bat`,
`desinstaller-demarrage.ps1`, `installer-demarrage.ps1`, `LICENSE`, `LISEZMOI.txt`,
`READ-ME-FIRST.txt`, `TIERS.md`, et aucune ligne `FullName`. `False` : rien n'a été extrait ;
**supprimer** l'archive de `$telech` (sinon le navigateur enregistre la suivante sous « (1) »),
la retélécharger, recoller le bloc. Ne **jamais** installer une archive dont l'empreinte diffère.
`Unblock-File` retire la marque « provenant d'Internet » avant l'extraction, qui sinon la
propagerait.

---

## 5. Arrêt de l'ancien serveur et sauvegarde

### 5.1 Arrêter

**Dire :** « Fermez la fenêtre noire du serveur, celle qui s'appelle *Bilan
posturologique - serveur*. À partir de maintenant, pas de bilan sur la tablette jusqu'à
ce que je vous le dise. » Puis :

```powershell
Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue
```

Attendu : rien. Sinon, `Stop-Process -Id <OwningProcess>`, seulement si c'est le processus
relevé au §1.4, puis rejouer la commande. **Tant qu'une ligne s'affiche, ne pas passer au §5.2** :
un bilan déposé après la copie manquerait à la sauvegarde. Copie déjà faite serveur en marche :
l'arrêter, puis rejouer les §5.2 et §5.3.

### 5.2 Copier

```powershell
robocopy $racine $sauvegarde /E /COPY:DAT /DCOPY:DAT /R:1 /W:1 /NP /NFL /NDL "/LOG+:$journalCopie"
$LASTEXITCODE
```

Attendu : un code de 0 à 7 (aucun échec). 8 ou plus : arrêter, relancer le serveur d'août
par le geste habituel ; rien n'a changé. Le journal n'est pas ouvert en séance (règle 2).

La copie emporte **tout** (code, `config.json`, clés, journaux, et `bilans\` si
`dossier_pdf` est relatif), garde les droits hérités de `C:\`, et **ne quitte jamais le
PC**. On ne l'ouvre pas.

### 5.3 Vérifier la copie

```powershell
(Get-ChildItem $racine -Recurse -File -Force).Count
(Get-ChildItem $sauvegarde -Recurse -File -Force).Count
Compare-Object (Get-FileHash $copies).Hash (Get-FileHash $donnees).Hash
@(Get-ChildItem $racine -Recurse -File -Force | Where-Object { (Get-FileHash -LiteralPath $_.FullName).Hash -ne (Get-FileHash -LiteralPath ($sauvegarde + $_.FullName.Substring($racine.Length)) -ErrorAction SilentlyContinue).Hash }).Count
```

Attendu : deux nombres égaux, `Compare-Object` **muet**, puis **0** : chaque fichier, bilans
compris, a son jumeau à l'octet dans la copie. La copie vérifiée devient la
référence des données : le §6 compare à elle, dans n'importe quelle console.

---

## 6. Pose du nouveau code

### 6.1 Variante A — l'installation est à la racine d'un disque (cas attendu)

On recopie le paquet **par-dessus** l'installation : `robocopy` sans `/MIR` ni `/PURGE` ne
supprime rien, et les données du cabinet, absentes du paquet, ne sont ni remplacées ni
effacées. Tout fichier de `d43350a` sous `formulaire\` et `serveur\` a son homologue dans
le paquet : rien d'ancien ne reste servi.

```powershell
robocopy "$extrait\$paquet" $racine /E /R:1 /W:1 /NP /NFL /NDL "/LOG+:$journalCopie"
$LASTEXITCODE
```

Attendu : code de 0 à 7. Puis le contrôle de pose, **commun aux deux variantes** :

```powershell
Get-Content "$racine\formulaire\version.json"
Test-Path "$racine\formulaire\index-v1.html", "$racine\formulaire\moteur\rendu.js", "$racine\formulaire\schema.json",
          "$racine\serveur\installation.py", "$racine\serveur\generer_autorite.py", "$racine\installer-demarrage.ps1"
Get-FileHash "$racine\serveur\serveur.py", "$racine\formulaire\index.html",
             "$racine\formulaire\script.js", "$racine\formulaire\schema.json" | Format-Table Hash, Path -AutoSize
Compare-Object (Get-FileHash $copies).Hash (Get-FileHash $donnees).Hash
$base = (Get-Item "$extrait\$paquet").FullName.Length + 1
Get-ChildItem "$extrait\$paquet" -Recurse -File -Force | Where-Object {
    (Get-FileHash $_.FullName).Hash -ne (Get-FileHash (Join-Path $racine $_.FullName.Substring($base)) -ErrorAction SilentlyContinue).Hash
} | ForEach-Object { "MANQUE ou DIFFERE : " + $_.FullName.Substring($base) }
```

Attendu : la version du §0.1 ; six `True` ; les empreintes du §0.2 ; `Compare-Object`
**muet** (aucune donnée touchée) ; **aucune** ligne « MANQUE ou DIFFERE » (la dernière
commande compare chaque fichier du paquet : une pose coupée en route passait les contrôles
précédents). Une telle ligne : rejouer le `robocopy`, puis ce contrôle. Sinon : arrêter, §12.

L'identité écrite dans l'ancien `index.html` disparaît avec lui : le nouveau est une
coquille, l'identité viendra de `config.json` (§7).

### 6.2 Variante B — l'installation est sous le profil de la praticienne

On construit `C:\BilanPosturo` à neuf ; l'ancien dossier reste **intact** (c'est lui que
le retour arrière relance, §12.4). Dans le bloc, reporter `$ancienne` = la racine relevée
au §1.4 et `$racine = "C:\BilanPosturo"`, puis **recoller le bloc** (il recalcule
`$donnees` et `$bilans`) :

```powershell
& {
$ErrorActionPreference = "Stop"
if (Test-Path $racine) { throw "$racine existe déjà : arrêter, rien n'a été copié." }
if (-not $ancienne -or -not (Test-Path (Join-Path $ancienne "serveur\serveur.py"))) { throw "`$ancienne n'est pas l'installation relevée au 1.4 : arrêter." }
robocopy "$extrait\$paquet" $racine /E /R:1 /W:1 /NP /NFL /NDL "/LOG+:$journalCopie"
if ($LASTEXITCODE -ge 8) { throw "Copie du paquet en échec (code $LASTEXITCODE) : arrêter." }
robocopy $ancienne $racine $noms "journal.log*" /COPY:DAT /R:1 /W:1 /NP /NFL /NDL "/LOG+:$journalCopie"
if ($LASTEXITCODE -ge 8) { throw "Copie des données en échec (code $LASTEXITCODE) : arrêter." }
if (-not [IO.Path]::IsPathRooted($dossierPdf)) {
    robocopy (Join-Path $ancienne $dossierPdf) $bilans /E /COPY:DAT /R:1 /W:1 /NP /NFL /NDL "/LOG+:$journalCopie"
    if ($LASTEXITCODE -ge 8) { throw "Copie des bilans en échec (code $LASTEXITCODE) : arrêter." }
}
"Variante B : copies terminées."
}
```

`& { … }` fait du bloc **une seule commande**, même collé ligne à ligne par un clic droit :
`throw`, et toute erreur sous `Stop`, l'arrêtent entier. Sans ces accolades, les lignes
suivantes s'exécutaient malgré l'arrêt (répétition du 23 décembre) : **ne pas les omettre**.
`robocopy` ne lève rien, d'où les `throw` sur son code. Attendu : « Variante
B : copies terminées. », puis le contrôle de pose du §6.1 (les données de la
nouvelle racine se comparent à la sauvegarde, copie de l'ancienne). La tablette garde son
adresse : le certificat est lié à l'IP, pas au dossier. Les raccourcis vers l'ancien
`demarrer-serveur.bat` se neutralisent au §8.4.

---

## 7. Configuration : le bloc `cabinet`

Sans lui, le serveur démarre mais **refuse l'export** (`docs/configuration.md`). Il se
saisit **avant** l'installateur : après lui, `config.json` n'est plus lisible que par
SYSTEM et les administrateurs (`proteger_racine`).

En console (pas admin) :

```powershell
Set-Location $racine
& $python serveur\serveur.py --config
```

La commande (`definir_mot_de_passe`, puis `saisir_cabinet`) demande l'identifiant,
**toujours** le mot de passe, puis les sept champs :

| Invite | Qui tape | Réponse |
|---|---|---|
| `Identifiant [<actuel>] :` | Baptiste | Entrée : le conserve |
| `Mot de passe :` | **la praticienne** | son mot de passe actuel ; rien ne s'affiche |
| `Confirmation :` | **la praticienne** | le même |
| `nom [] :` à `telephone [] :` | Baptiste | §0.3 (`courriel` sans « mail: », `telephone` sans « tel: ») |
| `logo [images/favicon.jpeg] :` | Baptiste | Entrée |
| `convention_nommage [Bilan_{date}_{patient}] :` | Baptiste | Entrée |

Avant `Mot de passe :`, Baptiste dit « je lâche le clavier » ; il ne le reprend qu'à
`nom [] :`. **Dire :** « Tapez votre mot de passe habituel du formulaire, rien ne
s'affiche, puis Entrée ; et une seconde fois. » **Le mot de passe actuel** : un autre
couperait la tablette jusqu'à ce qu'il y soit ressaisi (P11). Si les accents passent mal
(P2), elle tape aussi les champs d'identité.

Attendu : « Configuration écrite dans config.json (permissions 600). » puis
« Identifiant : … ».
- « Refusé : 8 caractères minimum. » ou « Refusé : les deux saisies diffèrent. » : rien
  n'est écrit ; relancer.
- « AVERTISSEMENT : ce logo sera refusé au démarrage (…) » : le champ `logo` a été
  modifié ; relancer et remettre `images/favicon.jpeg`.
- Ctrl+C à n'importe quelle invite : rien n'est écrit.
- `config.json` illisible après une coupure pendant l'écriture :
  `Copy-Item (Join-Path $sauvegarde "config.json") $racine -Force`, puis relancer.

**Ce que `--config` écrit en plus.** Il réécrit le fichier complété des défauts de
`CONFIG_DEFAUT` : `journal_technique`, `page_etat`, `reemission_automatique` à `true`,
`conservation_journaux_mois` à 6, et le bloc `cabinet`. Il n'écrit **ni** `licence_mode`
(absent = inactive), **ni** `mise_a_jour` (sans adresse, le client s'arrête sur
`DESACTIVEE`) : c'est ce qu'il faut au pilote (D-P5). **Rien n'est à écrire à la main.**

Vérifier **dans la même console**, sans l'empreinte :

```powershell
$cfg = Get-Content "$racine\config.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$cfg.cabinet | Format-List
"port={0} dossier_pdf={1} journal_technique={2} page_etat={3} reemission={4} conservation={5} licence_mode=[{6}] mise_a_jour=[{7}]" -f `
    $cfg.port, $cfg.dossier_pdf, $cfg.journal_technique, $cfg.page_etat, $cfg.reemission_automatique,
    $cfg.conservation_journaux_mois, $cfg.licence_mode, $cfg.mise_a_jour
```

Attendu : l'identité du §0.3 ; port et `dossier_pdf` inchangés ; `True True True 6` ;
`[]` et `[]`.

---

## 8. Démarrage automatique

### 8.1 Un démarrage en console, pour lire la sortie

En console (pas admin) :

```powershell
Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue   # muet !
Set-Location $racine
.\demarrer-serveur.bat $python
```

**La première commande doit être muette.** Sinon, un serveur tient encore le port : Ctrl+C, §5.1.
Ce nouveau serveur, lui, démarrerait quand même à côté (en IPv4 seul), sans rien signaler.

Le chemin complet désigne le Python contrôlé, pas celui du `PATH`. Le lanceur juge
l'élévation par le **niveau d'intégrité** du jeton (`whoami /groups`, depuis d1) : en
console ordinaire il démarre ; en console admin, il exige ce chemin et refuse sans lui.
Attendu (`demarrer` dans `serveur/serveur.py`) :

```
Bilan posturologique — serveur démarré
  sur ce PC     : https://localhost:8000
  tablette      : https://<ip-du-pc>:8000
  version       : <version du §0.1>
  identifiant   : …
  dépôt des PDF : …
  journal       : …

Ctrl+C pour arrêter.
```

**Aucune** ligne « AVERTISSEMENT : identité du cabinet non configurée » ni
« AVERTISSEMENT : logo refusé ». Un avertissement d'échéance du certificat est possible :
le noter. Les accents peuvent sortir déformés : sans conséquence. Dans Edge InPrivate :
`https://localhost:8000/sante` → `{"etat":"ok"}`.

| Message | Cause | Geste |
|---|---|---|
| « Refus de démarrer : le dossier des bilans (dossier_pdf) se trouve dans le dossier formulaire » | P12 | arrêter ; décision |
| « Refus de démarrer : certificat.pem et cle.pem introuvable. » (ou un seul des deux noms) | données absentes de `$racine` (variante B incomplète) | reprendre le §6.2 |
| « Certificat inutilisable : … » | certificat ou clé abîmés | §12 |
| « Port 8000 indisponible : … » | un autre programme tient le port (l'ancien serveur, lui, ne provoque **pas** ce message : voir la première commande) | §5.1 |
| « Aucun mot de passe défini. » | `config.json` absent | mauvaise `$racine` |
| une trace Python | défaut | relever la dernière ligne ; §12 |

Puis Ctrl+C : « Arrêt du serveur. », puis la question de Windows « Terminate batch job
(Y/N)? » (en français « Terminer le programme de commandes (O/N) ? ») : répondre `N`, puis une
touche pour fermer. Répondre Oui est sans conséquence.

### 8.2 Console admin, contrôle à sec

Le serveur du §8.1 est arrêté (Ctrl+C) : la première commande du §8.1 est de nouveau muette.
**Dire :** « Une fenêtre d'autorisation va s'afficher : cliquez Oui. » Coller les
variables (sans elles : « l'argument «path» est Null »), puis :

```powershell
Set-Location $racine
powershell -NoProfile -ExecutionPolicy Bypass -File .\installer-demarrage.ps1 -Python $pythonw -Verifier
$LASTEXITCODE
```

`-ExecutionPolicy Bypass` ne vaut que pour ce processus (la stratégie par défaut de
Windows interdit les scripts) ; `-Python` désigne le Python contrôlé. Ne **jamais** passer
par « clic droit > Exécuter avec PowerShell » : il n'élève pas, et la fenêtre se referme
sur le message d'erreur. Attendu, code `0` :

```
Application : C:\BilanPosturo
Python      : C:\Program Files\Python314\pythonw.exe
Port        : 8000
Client de mise a jour : present

Contrôles préalables : acceptés.
Chiffrement : chiffre (volume C:)

Verification seulement : aucune tache planifiee ni regle de pare-feu n'a ete modifiee.
```

Sous dérogation prévue (D-P3), `-Verifier -DerogationChiffrement "<motif>"` affiche
« L'installation se poursuivrait sous derogation motivee (…) » et n'écrit rien.

**Les refus**, et leur geste. Rien n'est modifié par un refus : les contrôles précèdent
la sortie de `-Verifier`. Ceux de `installer-demarrage.ps1` s'affichent en erreur
PowerShell ; ceux de `serveur/installation.py` commencent par « REFUS : » (fonction
`controler`, dans l'ordre où elle les juge).

| Début du message | Juge | Geste |
|---|---|---|
| « config.json introuvable dans … » | script | mauvaise `$racine`, ou §7 non fait |
| « serveur\installation.py introuvable dans … » | script | paquet mal posé : §6 |
| « python.exe introuvable a cote de pythonw.exe » / « -Python doit etre un chemin absolu » | script | corriger `$pythonw` |
| « REFUS : config.json est absent ou illisible » ; « Le port de config.json n'est pas un nombre… » ; « dossier_pdf de config.json n'est pas un chemin. » | `lire_config` | §7 ; P12 |
| « REFUS : Ce pythonw.exe est l'alias du Microsoft Store » | `controler_python` | `$pythonw` faux : §3 |
| « REFUS : pythonw.exe est introuvable à l'emplacement donné » | `controler_python` | corriger `$pythonw` ; §3 |
| « REFUS : Le chemin de Python passe par un lien ou une jonction (…) » | `controler_python` | donner le chemin réel |
| « REFUS : Ce pythonw.exe appartient à un environnement virtuel » | `controler_python` | §3 |
| « REFUS : Un compte ordinaire pourrait modifier ce que la tâche SYSTEM exécute » | `controler_python` | Python de profil : §3 |
| « REFUS : Le dossier de l'application passe par un lien ou une jonction (<dernier segment>) » (**d1, F2**, jugé avant toute lecture de droits) | `controler_parents_de_la_racine` | variante B du §6 : installer par le chemin réel, `C:\BilanPosturo` |
| « REFUS : Le dossier de l'application (…) est sous un dossier que des comptes ordinaires peuvent modifier » | `controler_parents_de_la_racine` | variante B du §6 |
| « REFUS : Le dossier des bilans (dossier_pdf) se trouve dans le dossier formulaire » ; « Le dossier formulaire englobe le dossier de l'application » ; « Impossible de vérifier l'emplacement du dossier formulaire » | `refuser_racine_web` | P12 ; arrêter |
| « REFUS : Le dossier des bilans est sur le lecteur …, qui n'existe pas ou est un lecteur réseau » | `controler_lecteur` | P12 : chemin UNC, décision |
| « REFUS : Le port 8000 est tenu par un autre programme » | `controler_port` | l'ancien serveur tourne (`d43350a` n'a pas `/sante`, il ne peut pas se faire reconnaître) : §5.1 |
| AVERTISSEMENT « L'installation serait REFUSEE : volume C: non chiffre » (ou « non verifiable ») | script | D-P3 : §8.3 avec dérogation, ou arrêter |

### 8.3 L'installation

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\installer-demarrage.ps1 -Python $pythonw
$LASTEXITCODE
```

Sous dérogation (D-P3, accord écrit obtenu) :

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\installer-demarrage.ps1 -Python $pythonw -DerogationChiffrement "<motif>"
```

Le motif est une phrase sans rien d'un patient, par exemple « Windows Famille, accord
écrit de la praticienne du AAAA-MM-JJ » ; il est consigné avec la date et le volume dans
`derogation-chiffrement.txt`, à la racine. Un motif vide est refusé.

Attendu, dans l'ordre, puis le code `0` :
- « Contrôles préalables : acceptés. », « Chiffrement : … » ;
- « Droits du dossier de l'application posés et relus (N opérations). » ;
- « Dossier des bilans : inscriptible par SYSTEM. » ;
- « Tache planifiee « BilanPosturo » enregistree. » ;
- « Tache planifiee « BilanPosturo-MiseAJour » enregistree (inactive tant qu'aucune
  adresse n'est configuree). » ;
- « Regle de pare-feu creee sur le port 8000 (reseau prive). » ou « Regle de pare-feu
  deja presente. » ;
- « Demarrage du serveur... » puis « Le serveur répond à /sante, certificat signé par
  l'autorité du cabinet. » ;
- « Le serveur ecoute sur le port 8000 et redemarrera avec le PC. » et l'adresse à
  utiliser sur la tablette.

**L'adresse affichée doit être celle que la tablette ouvre déjà** (§2). Sinon, arrêter :
le certificat est lié à l'adresse.

La tâche de mise à jour est créée parce que `serveur\maj.py` est dans le paquet ; sans
adresse de publication, chaque passage s'arrête sur `DESACTIVEE` sans se connecter à rien
(D-P5). Un avertissement « Le dossier mise-a-jour n'a pas pu etre protege » ne bloque pas
le serveur : le noter pour la VM.

| En cas d'échec | Geste |
|---|---|
| « Les droits du dossier de l'application n'ont pas pu etre poses ou relus » | le motif au-dessus donne, s'il y a lieu, le retour en arrière des droits ; aucune tâche n'est enregistrée ; §12 |
| « La sonde du dossier des bilans n'a pas rendu de verdict en 30 secondes » | relancer une fois ; sinon arrêter |
| « Le compte SYSTEM ne peut pas ecrire dans le dossier des bilans » | P12 ; arrêter |
| AVERTISSEMENT « Le reseau … est classe Public » | §1.10 |
| AVERTISSEMENT « Le serveur ne repond pas correctement a /sante » (code 1) | §8.5 |

### 8.4 Constater, et retirer l'ancien démarrage (console admin)

```powershell
Get-ScheduledTask -TaskName "BilanPosturo*" | Format-Table TaskName, State
(Get-ScheduledTask -TaskName BilanPosturo).Actions | Format-List Execute, Arguments, WorkingDirectory
icacls $racine
icacls "$racine\config.json"
```

Attendu : `BilanPosturo` en `Running`, `BilanPosturo-MiseAJour` en `Ready`, **pas** de
`BilanPosturo-Sonde` ; `Execute` = `$pythonw`, `Arguments` = le chemin de
`serveur\serveur.py` entre guillemets, `WorkingDirectory` = `$racine` ; `icacls $racine` :
SYSTEM et Administrateurs en `(F)`, Utilisateurs en `(RX)`, rien d'autre pour les comptes
ordinaires ; `config.json` : SYSTEM et Administrateurs seulement
(`docs/recette-installation.md`).

**L'ancien démarrage** (§1.4, P5) : tout raccourci qui lançait `demarrer-serveur.bat` à
l'ouverture de session ou depuis le Bureau est **déplacé** dans la sauvegarde, pas
supprimé ; laissé en place, il ouvrirait chaque matin une fenêtre arrêtée sur une erreur
(« Permission denied … config.json » en variante A), qu'elle prendrait pour une panne :

```powershell
Move-Item "<chemin du raccourci relevé au 1.4>" $sauvegarde -Force
```

**Fermer la sauvegarde.** Elle porte `config.json`, les clés, les journaux et les bilans
avec les droits hérités de `C:\` : l'installateur vient de fermer `$racine`, la copie
resterait ouverte à tout compte local pendant la semaine d'observation. Toujours en
console admin :

```powershell
icacls $sauvegarde /setowner "*S-1-5-32-544" /T /C /Q
icacls $sauvegarde /inheritance:r /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F"
icacls $sauvegarde /remove:g "*S-1-5-11" "*S-1-5-32-545"
icacls "$sauvegarde\*" /reset /T /C /Q
icacls $journalCopie /setowner "*S-1-5-32-544"
icacls $journalCopie /inheritance:r /grant:r "*S-1-5-18:F" "*S-1-5-32-544:F"
icacls $sauvegarde
icacls (Join-Path $sauvegarde "config.json")
```

Attendu : les **deux** dernières commandes ne montrent que `AUTORITE NT\Système` et
`BUILTIN\Administrateurs`, en `(F)` : aucun « Utilisateurs », authentifiés ou non. Les lignes
`/remove:g` et `/reset` ne sont pas de trop : sur certains Windows, les droits d'un dossier créé
à la racine de `C:` ne sont pas marqués hérités, et `/inheritance:r` seul les laisse en place. La sauvegarde ne se lit plus qu'en
console admin, ce que font déjà §12.3 et §12.4. Le dossier restauré par §12.3 ne reprend
pas ces droits (`robocopy /COPY:DAT` ne copie pas les ACL) : il hérite de `C:\`, comme en
août.

### 8.5 Si `/sante` ne répond pas après l'installation

```powershell
Set-Location $racine
Get-Content "$racine\technique.log" -Tail 15 -Encoding UTF8
Stop-ScheduledTask -TaskName BilanPosturo
.\demarrer-serveur.bat $python
```

`technique.log` ne porte ni adresse ni nom de patient. Lire l'erreur du lanceur, Ctrl+C,
puis `Start-ScheduledTask -TaskName BilanPosturo`. Si la cause n'est pas dans ce
document : §12.

---

## 9. Le favori de secours (D-P6), avant tout bilan réel

**Pourquoi pas avant la mise à niveau du PC.** `index-v1.html` n'existe pas dans `d43350a`
(`git ls-tree -r d43350a --name-only formulaire` ne liste que `index.html`) : le serveur
d'août répondrait 404, et D-P6 demande un favori **posé et ouvert**. Il se pose donc une
fois le nouveau serveur en marche, et avant le premier bilan réel sur le nouveau
formulaire : c'est cela, « avant la bascule ».

Au téléphone, sur la tablette :
1. ouvrir `https://<adresse du PC>:<port>/index-v1.html` (Baptiste dicte la fin du
   lien) ; elle s'identifie si le navigateur le demande ;
2. attendu : l'ancien formulaire, en-tête du cabinet rempli (la fiche de secours lit
   l'identité sur le PC comme le nouveau, par le même `script.js`) ;
3. **Dire :** « Menu ⋮, l'étoile, puis Modifier : nommez-le *Formulaire — secours V1*. » ;
4. fermer l'onglet, rouvrir par le favori : la même page s'affiche ;
5. l'export d'essai depuis cette page est au §10.5.

---

## 10. Vérifications après

### 10.1 `/sante`

Edge InPrivate sur le PC : `https://localhost:8000/sante` ; la tablette :
`https://<adresse>:8000/sante`. Attendu : `{"etat":"ok"}`, **sans** identification (la
seule route ouverte).

### 10.2 `/etat`

Edge InPrivate : `https://localhost:8000/etat`. **La praticienne** tape l'identifiant et
le mot de passe. La page (`construire_etat`) porte :
- la version du §0.1 et l'heure de démarrage ; l'identité du cabinet renseignée ;
- le certificat : échéance, adresse « conforme » (« adresse changée » : lire l'explication
  de la page ; une adresse qui a vraiment changé arrête la séance) ;
- la licence en mode `inactive` ;
- la mise à jour : « aucune mise à jour enregistrée », puis, après le premier passage de
  la tâche, `reportee` avec le code `DESACTIVEE`, **qui n'est pas une panne**
  (`docs/mise-a-jour.md`) ;
- les dernières lignes de `technique.log`.

**Contrôle :** aucune adresse IP ni nom de fichier sur la page. S'il en paraît un : le
noter, c'est un défaut à corriger, pas un blocage.

### 10.3 `technique.log`

```powershell
Get-Content "$racine\technique.log" -Tail 10 -Encoding UTF8
Select-String -Path "$racine\technique.log" -Pattern "DEMARRAGE_REFUSE|LOGO|TLS_REFUSE" | Select-Object -Last 5
```

Attendu : une ligne `DEMARRAGE version=<version> port=8000 certificat=…` ; la seconde
commande muette.

### 10.4 Le formulaire, sur la tablette

D'abord le favori (§9), puis l'adresse habituelle :
- « Chargement du formulaire… » disparaît (s'il reste : niveau 1, §12.1) ;
- l'en-tête porte le nom, l'adresse, « mail: … », « tel: … » ;
- le pied de page porte « Bilan posturo — version <version> ».

### 10.5 Deux exports d'essai

**D'abord le stylet, avant tout bilan réel** : jamais essayé avec cette version. **Dire :** « Posez
la paume et tracez un trait sur chaque schéma. » Seul le stylet doit marquer ; le doigt est ignoré
exprès, comme en août. Rien ne s'inscrit : l'essayer dans une autre application, puis sur le favori de secours ; s'il écrit ailleurs mais pas ici, §12.2.
Le trait doit se retrouver dans le PDF des deux exports.

Patient fictif, « Essai Moteur » depuis le formulaire, « Essai Secours » depuis le favori
(la mesure de C6-T1 dans le navigateur réel du cabinet). Pour chacun : le message « Bilan
… et déposé sur le PC : … » ; sur la tablette, la première page du PDF porte l'en-tête et
le **même logo qu'avant** ; sur le PC :

```powershell
Get-ChildItem $bilans -Filter "*Essai*" | Format-Table Name, Length, LastWriteTime
```

Le filtre ne montre que les deux fichiers fictifs ; elle les supprime ensuite, ou les
garde. Export refusé avec « L'identité du cabinet n'est pas configurée sur le PC » : §7.
Logo absent : ligne `LOGO` de `technique.log` (§10.3) et `docs/configuration.md`, §7.

### 10.6 Les fichiers servis, à l'octet (A5 de C6-T5)

En console :

```powershell
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$id = Get-Credential        # la praticienne saisit identifiant et mot de passe
$tmp = Join-Path $env:TEMP "a5.bin"
foreach ($f in "index.html","index-v1.html","style.css","script.js","schema.json","version.json","images/favicon.jpeg") {
    Invoke-WebRequest -UseBasicParsing -Credential $id -Uri "https://localhost:$port/$f" -OutFile $tmp
    $verdict = if ((Get-FileHash $tmp).Hash -eq (Get-FileHash (Join-Path "$racine\formulaire" $f)).Hash) { "identique" } else { "DIFFERENT" }
    "{0,-22} {1}" -f $f, $verdict
}
Invoke-WebRequest -UseBasicParsing -Credential $id -Uri "https://localhost:$port/" -OutFile $tmp
"/                      " + $(if ((Get-FileHash $tmp).Hash -eq (Get-FileHash "$racine\formulaire\index.html").Hash) { "identique" } else { "DIFFERENT" })
Remove-Item $tmp; Remove-Variable id
```

Attendu : huit « identique ». Une erreur de certificat : l'autorité n'est pas dans le
magasin de ce compte ; sauter ce contrôle et le noter, il n'est pas bloquant.

### 10.7 Redémarrage, exigé avant de quitter

Seul un redémarrage prouve que le serveur part avec le PC, sans session. **Dire :**
« Menu Démarrer, Marche/Arrêt, **Redémarrer**, pas Arrêter. Ne rouvrez pas votre session
tout de suite. » (Le Démarrage rapide de Windows peut ne pas tout relancer sur
« Arrêter ».) La séance d'assistance se ferme. Session **fermée**, sur la tablette :
`https://<adresse>:8000/sante` → `{"etat":"ok"}`. Sinon : elle ouvre sa session, nouvelle
séance, §8.5.

Facultatif, si elle rouvre une séance : `technique.log` porte une nouvelle ligne
`DEMARRAGE` ; noter une éventuelle `adresse=changee` passagère (mesure attendue de C3-T2a).
**Dire, en fin de séance :** « Vous pouvez réactiver vos notifications et réafficher les icônes du Bureau. »

---

## 11. Ce que la praticienne verra changer

### 11.1 Sur la tablette

D'après `docs/references-visuelles/CONSTAT-2026-11-06-C1-T4a.md` (E1 à E7, N1) :
- un pied de page « Bilan posturo — version … », jamais dans le PDF ;
- si un envoi au PC échoue : « Envoi au PC différé : … Il partira automatiquement », un
  bandeau « bilans en attente » et un bouton « Réessayer maintenant » ; le bilan part
  seul dès que le PC répond ;
- l'en-tête du cabinet est lu sur le PC : PC muet, en-tête vide et **export refusé**, la
  saisie n'est pas perdue ;
- si le formulaire ne se charge pas, un message renvoie au favori « Formulaire — secours V1 » ;
- un second appui sur « Générer le PDF » pendant un export est ignoré ;
- **Dire :** « Après « Générer le PDF », ne touchez plus l'écran **et ne tournez pas la
  tablette** jusqu'au message de fin. » « Restaurer » et « Nouveau bilan » restent actifs
  pendant l'export ; tablette tournée, la fin du bilan peut manquer au PDF, annoncé
  réussi quand même. Le défaut existe déjà dans la version d'août ; corrigé par C6-T15 ;
- **inchangés** : le nom du fichier PDF, et le PDF lui-même.

**Défauts connus de cet affichage**, corrigés dans une version suivante (C6-T11). Chaque
export enregistre aussi une copie sur la tablette. **Lui dire :** « En cas de doute, c'est
le dossier du PC qui fait foi, pas le message. »
- « Envoi au PC différé » peut rester affiché alors que le bilan est arrivé ;
- « le PC refuse le dépôt (cause inconnue) » peut paraître si l'on exporte pendant un autre
  envoi : le bilan part à la reprise suivante ;
- après une coupure, ou avec deux onglets ouverts, un bilan peut arriver **deux fois** : le
  second porte `-2`. Comparer les deux avant d'en effacer un, car deux vrais bilans du même
  patient, le même jour, portent les mêmes noms. Garder **un seul onglet** ouvert ;
- rarement, « Tout est déposé sur le PC » ou « déposé sur le PC : null » s'affiche à tort.

### 11.2 Sur le PC

- **Plus de fenêtre à laisser ouverte** : le serveur démarre avec le PC, sans session, et
  repart à chaque **redémarrage** du PC. Dans cette version, il ne se relance **pas** seul s'il
  tombe en cours de journée (mesuré, C6-T14). Si la tablette affiche « ERR_CONNECTION_REFUSED » :
  « Redémarrer » le PC (pas « Arrêter »), puis `LISEZMOI.txt`. Les bilans en attente restent sur
  la tablette.
- Le dossier de l'application n'est plus modifiable par son compte (lisible toujours) ;
  le dossier des bilans le reste.
- Toute commande qui écrit dans le dossier se lance désormais en **console admin**, avec
  le chemin complet du Python contrôlé (`LISEZMOI.txt`, étape 9). Mot de passe oublié :
  `& "C:\Program Files\Python314\python.exe" serveur\serveur.py --config`, en console
  admin, depuis `C:\BilanPosturo`.
- Un nouveau fichier, `technique.log`, sans aucun nom de patient, qu'elle peut envoyer
  au support ; une page `/etat`.
- Le mot de passe ne change pas.

### 11.3 L'annonce de la purge des journaux (D-P7)

**Dire :** « Le journal des envois est désormais archivé chaque mois, et aucune ligne
n'est gardée plus de six mois. L'historique depuis août, aujourd'hui dans un seul
fichier, partira en bloc vers février 2027. Si vous voulez garder une trace plus longue,
dites-le-moi avant. Les bilans eux-mêmes ne sont jamais touchés. »

---

## 12. Retour arrière — page à imprimer

Se lit seule, dans le stress. Le bloc de variables du §1.2 (tel que corrigé en séance)
suffit : aucune variable d'une autre console n'est nécessaire.

**Avant tout niveau 2 : fermer toutes les autres consoles** PowerShell et les fenêtres de
l'Explorateur. Celles des §7 et §8 sont restées dans `$racine`, et le renommage échouerait.

### 12.1 Niveau 1 — le favori de secours, sans toucher au PC

**Quand** : le nouveau formulaire ne s'affiche pas (« Chargement du formulaire… » qui
reste), s'affiche mal, ou ne permet pas un geste habituel.
**Geste** (la praticienne, seule) : ouvrir le favori « Formulaire — secours V1 » et
poursuivre. Un bilan commencé sur le nouveau formulaire s'y reprend par « Restaurer »
(mêmes `id`, même clé de brouillon). Puis prévenir Baptiste.
**Ce qu'il ne couvre pas** : la fiche de secours est servie par le même serveur et charge
le même `script.js`. PC éteint, serveur arrêté, défaut de `script.js` : niveau 2.

### 12.2 Niveau 2 — d'abord la tablette (D-P4)

Décidé par Baptiste, en séance d'assistance, un jour sans consultation si possible.
Avant de toucher au PC, serveur nouveau **encore en marche** :
1. **écouler la file** : plus aucun bandeau « bilans en attente ». S'il est présent,
   laisser la page ouverte ou toucher « Réessayer maintenant », jusqu'à « Tout est déposé
   sur le PC. » Raison : `d43350a` ouvre la base du navigateur en version 1 et échoue sur
   une base passée en version 2 ; les bilans en file ne partiraient plus ;
   **Vérifier ensuite dans le dossier des bilans** que ceux du jour y sont : ce message
   peut être faux (§11.1).
2. **aucun bilan en cours** : terminer, ou « Nouveau bilan ».

Si le serveur nouveau ne répond plus, la file ne peut pas s'écouler : **ne pas revenir à
`d43350a`** tant qu'elle n'est pas vide ; réparer le serveur nouveau (§8.5), ou poursuivre
sur la fiche de secours.

### 12.3 Niveau 2, variante A — le PC revient à `d43350a` depuis la sauvegarde

**Fermer toutes les autres consoles** d'abord. Console admin, variables collées. **Deux
paquets, collés séparément, accolades comprises** : le second ne se
colle que si le premier a affiché « Paquet 1 terminé ». Ainsi `robocopy` ne peut jamais
écrire dans une installation encore en place (il y écraserait `config.json` et
`journal.log` de la période).

**Paquet 1 — retirer l'installation neuve :**

```powershell
& {
$ErrorActionPreference = "Stop"
Set-Location C:\
$retire = Join-Path (Split-Path $racine -Parent) "BilanPosturo-main-retire-$jour"
if (Test-Path $retire) { throw "$retire existe déjà : arrêter." }
powershell -NoProfile -ExecutionPolicy Bypass -File "$racine\desinstaller-demarrage.ps1"
if ($LASTEXITCODE -ne 0) { throw "Désinstallation non aboutie (message ci-dessus) : arrêter." }
$limite = (Get-Date).AddSeconds(15)   # l'arrêt de la tâche met quelques instants à libérer le port
while ((Get-Date) -lt $limite -and (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue)) { Start-Sleep -Milliseconds 250 }
if (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) { throw "Le port $port est encore tenu : arrêter." }
Rename-Item -Path $racine -NewName (Split-Path $retire -Leaf)
if (Test-Path $racine) { throw "$racine existe encore : arrêter." }
"Paquet 1 terminé : $racine retiré."
}
```

- Désinstallation : « Mise a jour automatique retiree. », « Demarrage automatique
  retire. ». « Une mise a jour est en cours » ne peut pas survenir sans adresse de
  publication ; sinon, attendre et rejouer le paquet 1. La règle de pare-feu « Bilan
  posturologique » **est conservée** : l'ancien serveur en profitera.
- `Rename-Item` échoue si une fenêtre (Explorateur, console) est ouverte dans le dossier :
  le bloc s'arrête là ; fermer la fenêtre et rejouer le paquet 1.

**Paquet 2 — restaurer août, puis les bilans de l'après :**

```powershell
& {
$ErrorActionPreference = "Stop"
$retire = Join-Path (Split-Path $racine -Parent) "BilanPosturo-main-retire-$jour"
if (Test-Path $racine) { throw "$racine existe : le paquet 1 n'a pas abouti. Arrêter." }
if (-not (Test-Path $retire)) { throw "$retire introuvable : arrêter." }
robocopy $sauvegarde $racine /E /COPY:DAT /DCOPY:DAT /R:1 /W:1 /NP /NFL /NDL "/LOG+:$journalCopie"
if ($LASTEXITCODE -ge 8) { throw "Restauration en échec (code $LASTEXITCODE) : arrêter." }
if (-not [IO.Path]::IsPathRooted($dossierPdf)) {
    robocopy (Join-Path $retire $dossierPdf) $bilans /E /XC /XN /XO /COPY:DAT /R:1 /W:1 /NP /NFL /NDL "/LOG+:$journalCopie"
    if ($LASTEXITCODE -ge 8) { throw "Copie des bilans de l'après en échec (code $LASTEXITCODE) : arrêter." }
}
"Paquet 2 terminé."
}
```

`robocopy` **copie** la sauvegarde, qui reste intacte ; le dossier restauré hérite des
droits de `C:\`, comme en août. `/XC /XN /XO` ne copient que les fichiers absents de la
destination : les bilans de l'après. Si `dossier_pdf` est absolu, rien à faire. Le `journal.log` de la période reste dans le
dossier retiré, sur le PC. `config.json` revient à celui d'août : même mot de passe si
elle l'a retapé au §7.

**Vérifier, puis relancer comme en août** (`explorer $racine` ouvre le bon dossier : trois portent
un nom voisin). `d43350a` n'a **pas** de page `/sante` : contrôler par le formulaire. Il ne démarre
plus avec le PC : la fenêtre noire se rouvre chaque matin.

```powershell
Set-Location $racine
Get-FileHash serveur\serveur.py, formulaire\index.html, formulaire\script.js, formulaire\style.css | Format-Table Hash, Path -AutoSize
```

Les empreintes du §1.5. Remettre le raccourci déplacé au §8.4 **par copie**
(`Copy-Item "$sauvegarde\<nom du raccourci>.lnk" "<son chemin d'origine>"`) : un
`Move-Item` garderait les droits fermés de la sauvegarde, et le raccourci deviendrait
illisible pour son compte. Le geste d'août (`d43350a:demarrer-serveur.bat:8` appelle
`python`) trouve désormais en tête du `PATH` le Python 3.14.11 « pour tous » ; que
`d43350a` y tourne est mesuré à la répétition (P19). En cas de doute, relancer par l'ancien
Python, s'il n'a pas été désinstallé au §3, en console ordinaire :
`Set-Location $racine; & $ancienPython serveur\serveur.py`.

### 12.4 Niveau 2, variante B — l'ancien dossier, intact, reprend du service

La sauvegarde n'a pas lieu d'être restaurée : `$ancienne` n'a jamais été touchée. **Fermer
toutes les autres consoles** ; console admin, variables collées (`$racine` = `C:\BilanPosturo`, `$ancienne` renseignée) :

```powershell
& {
$ErrorActionPreference = "Stop"
Set-Location C:\
if (-not $ancienne -or -not (Test-Path (Join-Path $ancienne "serveur\serveur.py"))) { throw "`$ancienne n'est pas l'ancienne installation : arrêter." }
powershell -NoProfile -ExecutionPolicy Bypass -File "$racine\desinstaller-demarrage.ps1"
if ($LASTEXITCODE -ne 0) { throw "Désinstallation non aboutie (message ci-dessus) : arrêter." }
$limite = (Get-Date).AddSeconds(15)
while ((Get-Date) -lt $limite -and (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue)) { Start-Sleep -Milliseconds 250 }
if (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) { throw "Le port $port est encore tenu : arrêter." }
if (-not [IO.Path]::IsPathRooted($dossierPdf)) {   # les bilans de l'après, vers l'ancien dossier
    robocopy $bilans (Join-Path $ancienne $dossierPdf) /E /XC /XN /XO /COPY:DAT /R:1 /W:1 /NP /NFL /NDL "/LOG+:$journalCopie"
    if ($LASTEXITCODE -ge 8) { throw "Copie des bilans de l'après en échec (code $LASTEXITCODE) : arrêter." }
}
Rename-Item -Path $racine -NewName "BilanPosturo-main-retire-$jour"
Set-Location $ancienne
Get-FileHash serveur\serveur.py, formulaire\index.html, formulaire\script.js, formulaire\style.css | Format-Table Hash, Path -AutoSize
}
```

Attendu : les messages de désinstallation du §12.3, aucune erreur, les empreintes du
§1.5. Un `Rename-Item` raté arrête le bloc sans dommage (les bilans copiés vers l'ancien
dossier n'y écrasent rien, `/XC /XN /XO`) : fermer la fenêtre ouverte dans le dossier,
rejouer. Remettre le raccourci du §8.4 par copie, comme au §12.3 : il pointe vers l'ancien
dossier. Relancer par le geste d'août (même réserve sur le `PATH`, P19).

### 12.5 La tablette, ensuite

Le formulaire d'août s'affiche, l'en-tête écrit dans son HTML. Un export d'essai doit
annoncer « … et déposé sur le PC ».

**Le dossier d'enregistrement (D-P4, P8, P9).** Si la tablette se servait de « Choisir le
dossier… », `d43350a` ne peut plus ni lire le dossier mémorisé, ni en enregistrer un
autre : le bouton affiche « Le dossier n'a pas pu être enregistré. »
(`d43350a:formulaire/script.js:812-833`). Le PDF n'est pas bloqué : il tombe dans les
téléchargements. Pour retrouver le choix de dossier (précision du 17 décembre, à mesurer à
la répétition) : file écoulée et aucun bilan en cours (§12.2), puis **Dire :**
« Chrome, Paramètres, Paramètres des sites, Toutes les données des sites, l'adresse du PC,
Effacer. Puis Choisir le dossier. » L'effacement supprime la base (file comprise, vide),
le brouillon local et le dossier mémorisé ; la base se recrée en version 1 au
rechargement. Sans choix de dossier sur ce navigateur (§2), cette étape n'a pas d'objet.

### 12.6 Après un niveau 2

`docs/production/cabinet-01.md` ne bouge pas (`d43350a` reste la production) ; consigner
l'événement et sa cause dans le résumé de session. Une nouvelle tentative repart du §1,
sur une nouvelle sauvegarde, et d'une étiquette répétée. **Ajouter une lettre à `$jour`**
dans le bloc du §1.2 (`AAAAMMJJb`) : la sauvegarde et le journal de la première tentative,
fermés aux comptes ordinaires depuis le §8.4, feraient sinon échouer le §5.2.

---

## 13. Après le jour J

### 13.1 La semaine de bilans réels

Critère de C1-T4b : une semaine de bilans sans régression signalée. Pendant cette semaine :
- **rien d'autre ne change** au cabinet : ni mise à jour automatique (D-P5, D-M3), ni
  licence ; d2 et d3 de C3-T3d peuvent se fusionner dans `main`, rien n'en part au cabinet ;
- `maintenance-cabinet-01` et `production-cabinet-01` restent sur `d43350a` : la cible du
  retour arrière ; la sauvegarde du §5 reste sur le PC ;
- **un correctif d'urgence part de `candidat-cabinet-01-b`**, sur une branche jetable,
  jamais de `maintenance-cabinet-01` (quatre mois en arrière) ni de `main` (d2 et d3) ;
  nouvelle étiquette, nouvelle répétition, nouveau SHA joué ;
- à demander : le favori a-t-il servi ? un bandeau « en attente » ? un brouillon proposé
  sans raison après une veille de la tablette (C6-T9) ?
- en fin de semaine, lire `technique.log` (envoyé par elle, ou en séance) : **aucune**
  ligne `TLS_REFUSE raison=delai-depasse` en usage normal (C6-T8) ; sinon, tâche de suivi.

### 13.2 Déplacer l'étiquette de production (et la branche, P18)

Sur le Mac, `<SHA>` étant le SHA candidat du §0.1 :

```sh
git tag -f -a production-cabinet-01 <SHA> -m "Version installée au cabinet pilote le AAAA-MM-JJ (C1-T4b)"
git push --force origin refs/tags/production-cabinet-01
git branch -f maintenance-cabinet-01 <SHA>
git push origin maintenance-cabinet-01
```

`production-cabinet-01` est annotée : message neutre, que la garde de confidentialité ne
lit pas. `d43350a` étant un ancêtre du candidat, la branche avance sans forcer.

### 13.3 Mettre à jour `docs/production/cabinet-01.md`

À la main : commit `<SHA>`, sa date et sa version, « installée le … à distance
(Assistance rapide), fiche `mise-a-niveau-cabinet-01.md` » ; le Python
(`C:\Program Files\Python314`, 3.14.11) et l'état du chiffrement (ou la dérogation et sa
date) ; ce qu'elle contient et ne contient pas (mise à jour automatique et licence
inactives ; BUSL 1.1) ; les empreintes du §0.2, celles de `d43350a` gardées en sous-section
« version précédente » ; la prochaine livraison. Puis `/cloture-projet`.

### 13.4 La seconde référence de brouillon (G4)

`tests/test_schema_client.js` lit le brouillon de production par le SHA complet de
`d43350a`. La version livrée **s'ajoute** comme seconde référence, sans remplacer la
première, et **G4 ne s'assouplit pas** (`docs/ROADMAP.md`, bloc C1-T4b). À cadrer par
`/lancer-tache`.

### 13.5 Le ménage

Avec la praticienne, après la semaine : supprimer `$extrait`, l'archive et l'installeur de
Python de `$telech` (aucune donnée). La sauvegarde du §5 et `$journalCopie` (fermés aux comptes ordinaires depuis le §8.4), le dossier
`…-main-retire-…` s'il existe et, en variante B, l'ancien dossier **dupliquent des données
de santé** : suppression définitive, à sa décision, une fois l'étiquette déplacée. L'ancien
Python peut alors être désinstallé (facultatif). Reste au chantier C1-T4 : retirer le HTML
écrit à la main.

---

## Annexe A — Points à confirmer

« Bloque J » : sans réponse, pas de jour J. « Séance » : se lève par le constat indiqué.

| # | Point | Bloque J | Comment le lever |
|---|---|---|---|
| P1 | Assistance rapide depuis un Mac : **impossible** (Microsoft Learn). Levé par D-P1 : VM Windows, compte Microsoft. | levé | B-1 |
| P2 | Clavier et presse-papiers à travers la liaison : depuis un Mac, les combinaisons Cmd, Option et Ctrl ne passent pas ; parade éprouvée le 23 décembre : la fiche ouverte sur le PC, copier-coller sur place. | levé | B-2 |
| P3 | Demande d'autorisation : la praticienne clique « Oui » ; si son compte n'est pas administrateur, **elle seule** tape le mot de passe administrateur. L'aidant **peut taper dans une console élevée** quand Assistance rapide est lancée en administrateur sur le PC (essai du 23 décembre, second PC). Échec le jour J : pas de mise à niveau à distance (§1.1). | levé | B-3 |
| P4 | Emplacement de l'installation actuelle (variante A ou B). Un dossier sous OneDrive peut porter un point de reprise : refus F2 (d1) plutôt que refus des droits ; même geste. | séance | §1.4 ; B-34 |
| P5 | Comment le serveur est lancé aujourd'hui (console, double-clic, raccourci). | séance | §1.4 |
| P6 | Le Python actuel (de profil, ou du Microsoft Store). | séance | §1.6 |
| P7 | Édition de Windows et chiffrement ; sur Famille, `Get-BitLockerVolume` absent rend « non verifiable », refusé sans dérogation. Décision D-P3 et **accord écrit** avant J ; BitLocker jamais activé le jour J (clé de récupération chez la praticienne seule, `docs/recette-installation.md`). Un chiffrement en cours vu par l'installateur : non vérifié. | **oui** | avant J ; B-17 |
| P8 | La tablette : modèle, navigateur, et si « Choisir le dossier… » y fonctionne (Chrome Android n'offre probablement pas `showDirectoryPicker` : alors D-P4 seconde moitié sans objet). | séance | §2 |
| P9 | Consigne D-P4 « effacer les données du site » : décidée le 17 décembre, **à mesurer**. | **oui** | B-26, B-27 |
| P10 | Voie du paquet : lien court lu au téléphone, tapé par elle (§0.2) ; à défaut, clé USB postée. | **oui** | choix de Baptiste |
| P11 | Le mot de passe actuel du formulaire, qu'elle doit retaper au §7. | **oui** | demander avant J |
| P12 | `dossier_pdf` : relatif, absolu, lecteur réseau (refusé), sous `formulaire\` (refusé). | séance | §1.8 |
| P13 | Le logo reste le défaut `images/favicon.jpeg`, aucun fichier à poser. La preuve d'inertie de la fiche de secours **n'a jamais été faite à 760 px** (C2-T2 : 1 280 px seulement) : elle se fait au §0.4. Un autre logo se prépare à part (`docs/configuration.md`, §7). | levé | §0.4 : **INERTE** le 20 décembre à `25364a6`, 24 exports (`CONSTAT-2026-12-20-C1-T4b-inertie-760.md`) ; rejouée le 23 décembre à `19ee2fe` : **INERTE**, 24 exports (`CONSTAT-2026-12-23-C1-T4b-inertie-760.md`) |
| P14 | Le réseau du PC classé « Privé ». | séance | §1.10 |
| P15 | L'installeur « Windows installer (64-bit) » (amd64, sur tout PC) de **3.14.11** est-il proposé sur la page de la version, à côté du « Python install manager » ? Son empreinte y est-elle publiée ? | levé | **oui** aux deux (SHA-256), 23 décembre, `docs/essais/C1-T4b-repetition-ci.md` |
| P16 | Espace disque : « deux fois le dossier, plus 1 Go » est une estimation. | non | B-29 |
| P17 | Contrat de sous-traitance : la séance est un accès de prestataire ; outil à nommer à l'annexe 2 du contrat de C0-T2, en attente de relecture. | **oui** | décision de Baptiste |
| P18 | `maintenance-cabinet-01` suit-elle l'étiquette après la semaine (§13.2) ? | non | décision de Baptiste |
| P19 | `d43350a` tourne-t-il sous Python 3.14.11 (le `python` du `PATH` après le §3) ? Seul le retour arrière en dépend, avec `$ancienPython` en repli. | levé | **oui**, relancé par son double-clic après le §12.3, le 23 décembre (intégration continue) |

---

## Annexe B — Répétition sur VM

Objectif : dérouler **toute** la fiche, §1 à §12, avec **l'archive du §0.2** et le SHA
candidat, depuis la VM Windows d'aide par Assistance rapide, sur un Windows qui ressemble
au PC du cabinet d'août ; mesurer ce que la fiche ne sait pas (annexe A).

### B.1 Préparer la VM « cabinet d'août »

1. **Windows 11**, de préférence Pro (BitLocker possible) ; si possible une seconde passe
   en Famille (P7). Sur un Mac Apple Silicon, la VM est ARM64 : le Python d'août comme le
   3.14.11 s'y installent par leur installeur **amd64** (émulé), pour garder les chemins
   du PC réel. Un **instantané** à chaque étape.
2. **Python « pour l'utilisateur seul »**, le cas probable du cabinet : installeur
   python.org, « Install Now », « Add python.exe to PATH » coché ; puis
   `python -m pip install cryptography`, que `d43350a` exige pour son certificat (écrire
   `python`, pas `python3`, qui ouvrirait le Microsoft Store).
3. **Le paquet d'août**, sur le Mac, depuis `d43350a` (le script de ce commit ne prend
   pas d'argument) :
   ```sh
   BAC0=$(mktemp -d)
   git archive --format=tar d43350a | tar -x -C "$BAC0"
   sh "$BAC0/outils/faire-paquet.sh"
   ls "$BAC0"/BilanPosturo-*.zip
   ```
   Son `index.html` porte l'identité réelle du cabinet, déjà publique dans l'historique :
   rien de la VM (capture, note) ne la reproduit.
4. **Installer comme en août** : `d43350a:docs/LISEZMOI.txt`, étapes 1 à 8, dans
   `C:\BilanPosturo` (mot de passe d'essai, adresse de la VM pour `generer_autorite.py`,
   `Import-Certificate` dans `Cert:\CurrentUser\Root`). Lancer le serveur par double-clic
   sur `demarrer-serveur.bat`.
5. **La tablette simulée** : Edge dans la VM, à 760 px de large, à
   `https://<ip de la VM>:8000` ; choisir un dossier par « Choisir le dossier… » (Edge
   offre `showDirectoryPicker`), pour mesurer P9. Une tablette Android d'essai en plus,
   si elle existe.
6. Trois bilans fictifs exportés : le dossier des bilans et `journal.log` ne sont pas vides.
7. **Instantané « août »**. Facultatif : une seconde installation sous le Bureau, ou sous
   un dossier OneDrive, pour la variante B (§6.2, §12.4) et P4.

### B.2 Le poste d'aide

Une VM Windows sur le Mac, avec un compte Microsoft (D-P1). La fiche s'ouvre dans le
navigateur de la VM « cabinet » (P2), depuis le dépôt public.

### B.3 Dérouler

Vérifier le gel (§0.1) ; transmettre l'archive par la voie retenue (P10) ; dérouler dans
l'ordre du « Déroulé du jour J », en chronométrant. **Après le §8.2** (`config.json` et
`serveur\installation.py` sont alors en place), jouer une fois, en console admin :

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\installer-demarrage.ps1 -Python "<pythonw.exe de profil relevé au 1.6>" -Verifier
```

Il **doit** refuser par « Un compte ordinaire pourrait modifier ce que la tâche SYSTEM
exécute ». Ensuite : le niveau 1 (§12.1), le niveau 2 complet (§12.2, §12.3, §12.5), la
variante B si elle est installée ; revenir au candidat depuis l'instantané pour le §10.7.
Si le §3 (étape 3) a désinstallé ce Python, il refuse par « python.exe introuvable a cote de
pythonw.exe » :
l'autre refus se joue alors avec un Python de profil 3.13.

### B.4 Résultats

Aucune adresse du cabinet, aucun nom de patient, aucune donnée de `journal.log`.

| Date | SHA joué (`git rev-parse candidat-cabinet-01-b`) | Archive (nom, SHA-256) | Windows (`winver`, édition) | Python d'août / nouveau | Opérateur |
|---|---|---|---|---|---|
| 2026-12-23 | `19ee2fe` | `BilanPosturo-2026-12-23.zip`, `$empreinteZip` du §1.2 | Windows 11 Professionnel, ARM64, 10.0.26300 | 3.13.11 de profil / 3.14.11 pour tous | Baptiste, sorties relues par Claude ; machine locale, sauf 1 à 3 par Assistance rapide vers un PC portable |

| # | Étape | Attendu | Observé | OK | Durée |
|---|---|---|---|---|---|
| 1 | Assistance rapide depuis la VM d'aide (P1) | contrôle total obtenu | contrôle obtenu, Assistance rapide lancée en administrateur | ☑ | |
| 2 | Clavier : `\`, `\|`, `"`, `é`, `«` tapés à distance (P2) | justes, ou copier-coller depuis la fiche sur le PC | caractères spéciaux perdus ; copier-coller sur le PC aidé : juste | ☑ | |
| 3 | Demande d'autorisation vue de l'aidant, **puis une commande tapée par l'aidant dans la console admin** (P3) ; en cas d'échec, Assistance rapide relancée en administrateur (§1.1) | écran figé, « Oui » côté PC ; la commande s'exécute | commande exécutée en console admin | ☑ | |
| 4 | §1.1 : Ne pas déranger, InPrivate | aucune notification pendant la séance | | ☐ | |
| 5 | §1.2 : bloc dans « Windows PowerShell » ; puis dans PowerShell 7 si présent | muet ; avertissement « Pas Windows PowerShell 5.1 » | | ☐ | |
| 6 | §1.4 : racine, processus, raccourcis | `C:\BilanPosturo`, `python.exe … serveur.py` | conforme, aucun raccourci | ☑ | |
| 7 | §1.5 : empreintes `d43350a` | quatre égales | quatre égales | ☑ | |
| 8 | §1.6 : Python de profil reconnu | chemin sous `AppData\Local\Programs` | `Python313` de profil | ☑ | |
| 9 | §3 : page de 3.14.11, installeur 64-bit (P15) | présent, empreinte publiée | | ☐ | |
| 10 | §3 : signature et empreinte de l'installeur | `Valid`, Python Software Foundation, empreinte égale | `Valid` ; empreinte égale à la page | ☑ | |
| 11 | §3 : Python pour tous | `Python 3.14.11`, `True`, `C:\Program Files\Python314` | conforme, après un premier « Install Now » désinstallé | ☑ | |
| 12 | §4 : empreinte, extraction | `True`, dernière commande muette | conforme | ☑ | |
| 13 | §5 : arrêt, sauvegarde | code ≤ 7, rien à l'écran, comptes égaux, `Compare-Object` muet | codes 1 puis 0 ; première copie faite serveur en marche, rejouée après arrêt | ☑ | |
| 14 | §6.1 : pose | code ≤ 7, version, six `True`, `Compare-Object` muet | code 3, conforme | ☑ | |
| 15 | §7 : `--config` | « Configuration écrite… », clés attendues | conforme, au second passage (logo mal saisi au premier) | ☑ | |
| 16 | §8.1 : console | sortie sans avertissement, `/sante` ok ; en console admin sans chemin : refus du lanceur | | ☐ | |
| 17 | §8.2 : `-Verifier` ; P7 : `Get-BitLockerVolume` sur Famille | code 0, ligne `Chiffrement :` relevée | code 0 ; « non chiffre (volume C:) » | ☑ | |
| 18 | `-Verifier` avec le Python de profil (B.3) | « REFUS : Un compte ordinaire pourrait modifier… » | | ☐ | |
| 19 | §8.3 : installation (ou dérogation) | « Le serveur ecoute sur le port 8000… » | sous dérogation, code 0 | ☑ | |
| 20 | §8.4 : tâches, droits | `Running` / `Ready`, pas de sonde, `icacls` conforme | conforme | ☑ | |
| 21 | §10.2 : `/etat` | version, identité, `DESACTIVEE`, ni adresse ni nom de fichier | | ☐ | |
| 22 | §9, §10.4-10.5 : favori, deux exports | deux « déposé sur le PC », logo par défaut | 24 décembre, tablette du cabinet : deux PDF déposés, deux pages complètes, logo présent ; certificat d'essai non installé, avertissement accepté ; **stylet non essayé** | ☑ | |
| 23 | §10.6 : A5 | huit « identique » | | ☐ | |
| 24 | §10.7 : redémarrage, session fermée | `/sante` ok avant ouverture de session ; `adresse=changee` ? | serveur reparti seul (session 0, avant le bureau), `adresse=conforme`, formulaire rechargé par la tablette ; mais session ouverte dans la foulée : `/sante` session fermée non vu | ☐ | |
| 25 | §12.1 puis §12.3 : niveau 1, puis niveau 2 A ; `d43350a` relancé par le geste d'août sous 3.14.11 (P19) | bilan repris sur la secours ; messages attendus ; empreintes `d43350a` ; serveur d'août démarré | 24 décembre, §12.3 seul : deux paquets sans erreur, quatre empreintes égales, sept bilans conservés, `demarrer-serveur.bat` sous 3.14.11 (P19), export « Essai Retour » déposé depuis Edge ; **niveau 1 (« Restaurer » sur la secours) non joué** | ☐ | |
| 26 | §12.5 : « Choisir le dossier… » sous `d43350a` (P9) | « Le dossier n'a pas pu être enregistré. » | | ☐ | |
| 27 | §12.5 : après effacement des données du site (P9) | dossier choisi, export enregistré dedans | | ☐ | |
| 28 | Retour au candidat : le dossier mémorisé est-il retrouvé ? | non vérifié à ce jour | | ☐ | |
| 29 | Espace disque consommé (P16) ; **débit de copie** du §5.2 (Mo/s, d'après le temps et la taille) | | | ☐ | |
| 30 | **Durée totale**, du §1.1 au §10.7 | à reporter au §0.5 | | ☐ | |
| 31 | Coupure volontaire de la liaison en plein §5.2 (règle 6) | commande achevée sur le PC ; état relu au retour | | ☐ | |
| 32 | §12.4 : niveau 2 B (si installée) | ancien dossier relancé, bilans de l'après copiés | | ☐ | |
| 33 | `$journalCopie` après la séance (lu hors séance) | aucun échec ; il reste sur le PC | | ☐ | |
| 34 | Installation sous OneDrive (facultatif, P4) | refus F2 ou refus des droits, motif relevé | | ☐ | |
| 35 | §8.4 : droits de la sauvegarde ; `Get-ChildItem $sauvegarde` en console ordinaire | Système et Administrateurs seuls ; accès refusé en console ordinaire | | ☐ | |
| 36 | §12.3 paquet 1 avec une fenêtre ouverte dans `$racine` | arrêt sur `Rename-Item`, rien de copié ; paquet 2 refuse tant que `$racine` existe | | ☐ | |

Toute ligne qui contredit la fiche la corrige **avant** le jour J ; une correction de code
déplace l'étiquette et oblige à répéter (§0.1).
