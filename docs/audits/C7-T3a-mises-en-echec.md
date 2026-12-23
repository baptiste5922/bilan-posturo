# C7-T3a — Mises en échec

**Méthode.** Les sept mutations du contrat passent par `--mutation <nom>` : la suite modifie la
**copie du bac**, jamais le dépôt, et exige que le motif à remplacer figure exactement une fois.
Passe finale sur un clone sans `origin` du commit `03d34c6`, témoin sans mutation avant et après,
`git status` vide à la fin. macOS 25.6, Chrome 159, Node 24, Python 3.14 avec `cryptography`.

## 1. Les sept mutations

| Id | Mutation (copie du bac) | Attendu | Rougit | Ce que dit l'échec |
|---|---|---|---|---|
| témoin avant | aucune | vert | aucun | 12 cas, 0 en échec (121 s) |
| M1 | `retirerDeLaFile` avant `deposerSurLePC` | N2, N5 | N2, N3, N4, N5, N6, N7, P5 | le bilan n'est plus en file |
| M2 | garde `ecoulementEnCours` retirée | N6 | N6 | « nombre de dépôts demandés » |
| M3 | bilan non retiré après un dépôt réussi | N1 | N1, N2, N3, N4, N5, N6, N7 | « jamais « la file est vide » », entrée restante affichée |
| M4 | valeurs non restaurées | N8 | N8 | valeur comparée différente |
| M5 | traits non restaurés | N8 | N8 | traits comparés différents |
| M6 | 401 classé `definitif` | N7 | N7 | « jamais « le bilan est annoncé en attente » » : la file l'a jeté |
| M7 | dernier octet du PDF perdu à l'écriture | N1 | N1, N2, N3, N4, N5, N6, N7 | empreintes différentes |
| témoin après | aucune | vert | aucun | 12 cas, 0 en échec (106 s) |

Le douzième cas, CONSTAT P10, n'est pas jugé sous macOS.

M1, M3 et M7 rougissent plus de cas que ceux que le contrat nomme.

## 2. Le test des fils (`tests/test_maj_reseau.py`)

Joué sous `python3` et `python3 -O`, dans un clone.

| Situation | Ancien test | Nouveau test |
|---|---|---|
| Témoin | vert | vert |
| Gestionnaire du faux hébergement ralenti de 0,3 s | **rouge** (« 7 not less than or equal to 2 ») | vert |
| `Timer.cancel` neutralisé | rouge (« 12 not less than or equal to 7 ») | **rouge** (fils `Timer` restants listés, 5,1 s) |
| Témoin | vert | vert |

L'ancien test échouait donc sur un faux hébergement lent, sans aucun défaut du client.

## 3. Deux échecs intermittents capturés

**PDF téléchargé vide.** Pendant la première passe, N1 a échoué sous M5 : `'' !== '%PDF'`.
Chrome réserve le nom final d'un téléchargement par un fichier **vide** avant d'y renommer le
`.crdownload`. Quarante exports observés : toujours « absent », puis « vide », puis « entier ».
La suite attend désormais l'en-tête `%PDF` et la fin `%%EOF` (`26b1545`). Deux courses voisines
fermées au même commit : le relais ne lit plus le dossier des bilans pendant l'écriture, et la
page n'est dite prête que toutes ses images chargées.

**N7 rouge sous Linux** (CI, run 51151598374, `26b1545`, dix autres cas verts) : « jamais « Tout
est déposé sur le PC. » », dernier état « le PC refuse le dépôt (serveur injoignable) ». Non
relancé. Cause : le serveur répond 401 **sans lire le corps** puis ferme ; la réinitialisation
qui suit peut détruire la réponse avant que le navigateur la lise. C'est un défaut du produit,
P10. Windows était vert parce que le relais absorbait la réinitialisation.

N7 porte depuis `57bc1cf` ses refus sur un PDF de quelques octets, dont la réponse arrive sur les
trois systèmes ; aucun nouvel essai, aucune tolérance. P10 a son propre cas, en direct.

## 4. P10, mesures

Sondes jetables (branche `c7t3a-sonde-401`, supprimée ; runs 51156091116 et 51158329012). Dépôt
refusé de 1 500 000 octets, Chrome sans relais, résultat vu par la page :

| Système | Refus lus « code 401 » | Refus lus « serveur injoignable » |
|---|---|---|
| Windows (CI) | 1 | 154 |
| Linux (CI et conteneur) | variable d'une passe à l'autre | de 0 à 80 % selon la passe |
| macOS | presque tous | 2 sur 120 |

- Dépôt de 200 octets : 401 reçu à chaque fois, sur les trois systèmes.
- Au-delà de dix refus (le serveur fait attendre) : 401 reçu, gros dépôt compris.
- À travers le relais de la suite, Windows reçoit tous les 401 : le relais masque le défaut.
- Un 413 ou un 400 d'en-tête suivent le même chemin : **non mesurés**.

## 5. Sondes hors suite

- **P7.** Transaction d'ajout avortée après `onsuccess` (quota simulé) : l'export annonce en vert
  « Bilan téléchargé sur la tablette et déposé sur le PC : null » ; rien sur le PC, rien en file.
- **P5, export.** File illisible (`getAll` qui lève) : même texte, PC éteint compris. Dans la suite.
- **P9.** `annoncer` isolée dans `vm` : un succès, puis une erreur persistante une seconde après ;
  5 s plus tard l'erreur est masquée.

## 6. Saut, interruption, nettoyage

- `GITHUB_ACTIONS=true BILAN_CHROME=/inexistant` : sortie 1 ; sans `GITHUB_ACTIONS` : 1 aussi (D2).
- Chrome introuvable (emplacements usuels remplacés dans une copie) : `SAUTÉ`, 0 en local, 1 en CI.
- Node sans `WebSocket` (`--no-experimental-websocket`) : 0 en local, 1 en CI. Python sans
  `cryptography` : `SAUTÉ`, 0. Mutation inconnue : usage, 2. Node 20 réel : non essayé.
- `SIGINT` au seul processus `node` puis au groupe, à quatre moments (fabrication du bac,
  lancement de Chrome, N3, N6) : sortie 130, aucun processus ni serveur restant, dossier effacé.

## 7. Répétition

| Où | Passes | Résultat |
|---|---|---|
| macOS, Chrome 159, `03d34c6` | 10 de suite | 10 vertes, 103 à 121 s |
| Linux (conteneur Debian, Chromium 156), `03d34c6` | 6 de suite | 6 vertes, 102 à 108 s |
| CI, run 51160844292 | Linux 122 s, Windows 225 s | vertes, sans « SAUTÉ » |

## Relecture : cinq tests Python écrivaient dans les journaux du dépôt

Trouvé en jouant la suite module par module et en relevant, après chaque test, tout
fichier laissé à la racine :

- `test_maj` : `test_assurer_serveur_attend_la_fermeture_du_port` et
  `test_assurer_serveur_ne_leve_jamais` ajoutaient une ligne à `journal.log`, faute de
  `maj.contexte_serveur` ;
- `test_reemission` et `test_veille_certificat` (`TestFil`) : trois tests ajoutaient une
  ligne `LICENCE` à `technique.log`, faute de doubler `veiller_licence`.

Lancés depuis un dossier qui porte un vrai cabinet, ils écrivaient dans SES journaux.
Corrigé, et gardé en CI par un pas qui échoue si un `*.log*` paraît à la racine (éprouvé :
rouge avant la correction de `test_maj`, vert après).

**Un sixième test ne passait que grâce à cette fuite** :
`test_la_veille_ecrit_valide_apres_la_reemission` comptait les lignes écrites, et la
licence n'écrit qu'au premier passage du processus. Il est autonome désormais.
