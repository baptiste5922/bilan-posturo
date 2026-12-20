# Constat C1-T4b — la preuve d'inertie de la fiche de secours à 760 px (P13)

**Date :** 20 décembre 2026. **Fiche :** `docs/production/mise-a-niveau-cabinet-01.md`, §0.4
(point P13 de l'annexe A).
**SHA joué :** `25364a6a0c5ef764b765e89654df090cb20822b4`, étiquette `candidat-cabinet-01`
(contrôlée : `git rev-parse candidat-cabinet-01` rend ce SHA), version `1.1.0`.
**Question posée :** à 760 px, le `script.js` du candidat produit-il, sur la fiche de
secours `index-v1.html` comme sur le moteur `index.html`, les mêmes pages de PDF que le
`script.js` de référence de C2-T2 (`715c0b1`), avec la configuration par défaut (logo
`images/favicon.jpeg`) ?

**Verdict : INERTE.** Jour J autorisé sur ce point. Pages 1 à 4 et 6 : une seule
empreinte chacune, la même sur les 24 exports. Page 5 : deux empreintes, l'une et l'autre
présentes des deux côtés, sur les deux pages servies. Aucune autre empreinte.

Aucune image, aucun PDF, aucune coordonnée de cabinet n'entrent dans ce document
(`LISEZMOI.md`, §4). L'identité de l'essai était fictive (« Cabinet Témoin »,
« Praticienne Fictive », adresse et courriel non routables), écrite dans le seul
`config.json` du bac. PDF, captures et bac sont restés dans un dossier de travail de
session, hors du dépôt.

## 1. Montage

| | |
|---|---|
| Machine | macOS 26.7.3 (Darwin 25.6.0) |
| Chrome | 159.0.8154.110, `--headless=new`, piloté par `cdp.js` (port 9222 vérifié libre ; `Network.setCacheDisabled` posé par `produire.js` dès que `ESSAI_IDENTIFIANTS` est fourni) |
| Node / Python | v24.19.0 / 3.14.3 |
| Largeur | 760 px (`ESSAI_LARGEUR=760`, relue à chaque export : « fenêtre : 760 px (demandé : 760) ») |
| Bilan témoin | `docs/references-visuelles/bilan-reference.json`, rejoué par `produire.js moteur` : **6 pages** à cette largeur, comme attendu |

- **Bac à sable.** `git archive candidat-cabinet-01 | tar -x` dans un dossier vide hors du
  dépôt : aucun fichier de l'arbre de travail, donc aucune donnée réelle du cabinet.
  `generer_autorite.py 127.0.0.1` joué **dans le bac** ; `config.json` écrit à la main
  (port libre, utilisateur d'essai, mot de passe aléatoire haché par `serveur.hacher`,
  bloc `cabinet` fictif, sans `logo` ni `convention_nommage` : les défauts). `serveur.py`
  lancé **depuis le bac**, sortie dans un fichier, puis arrêté par son PID.
  *Écart au constat C2-T2* : celui-ci copiait `serveur/` et `formulaire/` par
  `git ls-files -z` ; ici, le bac est l'archive entière de l'étiquette, comme le §0.4 le
  demande.
- **Un seul serveur pour les deux côtés.** « Avant » = `git show 715c0b1:formulaire/script.js`
  (SHA-256 `b85dd419…3f339c`) ; « après » = le `script.js` du candidat (SHA-256
  `50bded55…d249d7`, égal au blob de `25364a6`). Échangés dans le bac avant chaque export ;
  le fichier **servi** est relu par `curl` à chaque échange (empreinte journalisée, 24 fois
  conforme au côté annoncé). Rien d'autre ne diffère entre les côtés.
- **Entrelacement.** Six tours de quatre exports : v1 avant, v1 après, moteur avant,
  moteur après. **24 exports**, 6 par case (page servie × côté), tous aboutis (code 0),
  tous restaurés à l'identique (`{"restaure":"cliqué","nom":"Témoin","mdc":477,
  "tableau":true,"traits":4}`), tous déposés (24 PDF dans `bilans/` du bac).
- **Empreintes.** `empreintes-pages.js`, sans seuil : SHA-256 de chaque flux `/DCTDecode`.
  Comparaison **par ensembles**, page par page (`CLAUDE.md`, « Un export n'est pas
  déterministe sous `serveur.py` »).
- **Journal du serveur.** Des lignes `TLS refusé : … certificate unknown` à chaque
  ouverture de Chrome : le Chrome jetable ne connaît pas l'autorité du bac et rejette la
  première poignée de main avant que `Security.setIgnoreCertificateErrors` ne prenne.
  Sans effet sur les exports, tous aboutis ; propre au montage.

## 2. Empreintes par page et par côté

Empreintes abrégées à dix caractères ; effectif sur six exports par case.

| Page | `index-v1.html` avant | `index-v1.html` après | `index.html` avant | `index.html` après |
|---|---|---|---|---|
| 1 | `faac6e3cbe` × 6 | `faac6e3cbe` × 6 | `faac6e3cbe` × 6 | `faac6e3cbe` × 6 |
| 2 | `40daca65ba` × 6 | `40daca65ba` × 6 | `40daca65ba` × 6 | `40daca65ba` × 6 |
| 3 | `f2a32cacf9` × 6 | `f2a32cacf9` × 6 | `f2a32cacf9` × 6 | `f2a32cacf9` × 6 |
| 4 | `918f570d5e` × 6 | `918f570d5e` × 6 | `918f570d5e` × 6 | `918f570d5e` × 6 |
| 5 | `212bf42f9c` × 4, `24d50fce1b` × 2 | `212bf42f9c` × 4, `24d50fce1b` × 2 | `212bf42f9c` × 3, `24d50fce1b` × 3 | `212bf42f9c` × 3, `24d50fce1b` × 3 |
| 6 | `fe27f3b5f4` × 6 | `fe27f3b5f4` × 6 | `fe27f3b5f4` × 6 | `fe27f3b5f4` × 6 |

Page 5, export par export (tours 1 à 6) — « 21 » pour `212bf42f9c`, « 24 » pour
`24d50fce1b` :

| | avant | après |
|---|---|---|
| `index-v1.html` | 21 24 24 21 21 21 | 24 21 21 24 21 21 |
| `index.html` | 24 24 21 21 21 24 | 24 21 24 21 21 24 |

Les deux variantes tombent indifféremment d'un côté ou de l'autre, d'un tour à l'autre :
rien ne les attache au `script.js` joué.

Empreintes entières, pour une prochaine mesure à cette largeur :

| Page | SHA-256 |
|---|---|
| 1 | `faac6e3cbe05dd099d5b32f88cf3e726c6c30e9120fb2b7a9b598d74d359d884` |
| 2 | `40daca65ba948c9f0bcf7b54cf3a72950bc47a3eb14abcf0d4d481098f7bef5d` |
| 3 | `f2a32cacf924e9f908514801c080c28c6b9570db0dc3ad70575be77fb2308667` |
| 4 | `918f570d5e6a2c3d36334f4786daa114f40c3fa782fd06b9654550b1ec79ba38` |
| 5 | `212bf42f9c2d743f24b576a63fa3f49848a6f1b7895805ed8c84edfd537bc91e` |
| 5 | `24d50fce1b930cda8f2398ff62e6ae5809e8ed1ea5f8a5394faf3e01e52cc9cb` |
| 6 | `fe27f3b5f43bccc1b084a357c4b462e79e52ee6c304c9e600e7774f40406b259` |

## 3. Jugement selon la règle du §0.4

- **Pages 1 à 4 et 6 : une seule empreinte, identique avant et après** — oui, sur les deux
  pages servies. La fiche de secours et le moteur partagent en outre les mêmes empreintes.
- **Page 5 : chaque empreinte est l'une de deux, et les deux côtés en partagent au moins
  une** — oui : exactement deux empreintes, toutes deux présentes des deux côtés, sur les
  deux pages servies. Aucune troisième.
- **Les deux sont-elles « les variantes connues A et B » ?** Le constat C1-T4a n'a pas
  consigné leurs empreintes à 760 px : l'identité **par empreinte** ne peut pas être
  établie. Elle l'est **par signature** : les deux images de la page 5 (1 364 × 2 002 px)
  ne diffèrent que par **83 pixels d'au plus 2 sur 255**, dans une seule bande de 8 lignes
  (y 640 à 647, x 16 à 927) — une rangée de blocs JPEG, même étendue horizontale
  (x 16 à 927) et même ordre de grandeur que la bande décrite par C1-T4a, §3 (73 pixels
  d'au plus 3/255 à 1 280 px). Lequel des deux est « A » n'est pas établi ; ce n'est pas
  requis par la règle.

**Verdict : INERTE.** Aucune tolérance ajoutée, aucun export relancé.

## 4. Ce que ce constat ne couvre pas

- **La tablette réelle** : sa largeur exacte, son navigateur, son stylet. Chrome de
  bureau émulé à 760 px seulement.
- **La cause des deux variantes de la page 5**, toujours non établie (C1-T4a, §3) ; ce
  constat montre seulement qu'elle ne dépend pas du `script.js` joué.
- **Un logo propre au cabinet** : le logo est resté le défaut (P13) ; un autre logo
  demanderait de rejouer cette mesure.
- **Le serveur installé au cabinet** et son Python : la mesure est faite sur le Mac, avec
  Python 3.14.3.
