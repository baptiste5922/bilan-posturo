# Session du 9 au 14 décembre 2026 — Ce que SYSTEM exécute, et les réserves du certificat levées

**Durée approximative :** cinq jours, menés en autonomie, coupés par plusieurs mises en veille du Mac
**Tâches concernées :** C3-T3 (contrat), C3-T3b, C3-T3c, C7-T7
**Branches :** `c3-t3b-systeme`, `c3-t3c-reserves-certificat`, fusionnées dans `main` par avance rapide
**Commits :** de `24fa767` (contrat C3-T3) à `8dd02f1` (`main`), 25 commits

## Ce qui a été fait

**C3-T3 — le contrat de l'installateur.** La tâche est trop grosse pour un seul passage, et elle est
découpée en tranches C3-T3b à C3-T3f (`docs/contrats/C3-T3.md`). Six décisions D1 à D6 sont posées
pour Baptiste. Elles bloquent C3-T3d et C3-T3e ; D5 décide de C3-T3f. Seule C3-T3b est détaillée,
avec ses décisions techniques D-T1 à D-T7 et ses critères 8.1 à 8.11 (8.11 est l'essai sur VM).

**C3-T3b — ce que SYSTEM exécute.** Avant cette tâche, l'installateur posait une tâche SYSTEM qui
lançait un Python et un dossier que n'importe quel utilisateur pouvait modifier. Le nouveau
`serveur/installation.py` (bibliothèque standard seule) fait quatre choses :

- il contrôle les droits de la racine, de ses parents et du Python. Les comptes sûrs sont SY, BA,
  CO et TrustedInstaller ; les portées vont de l'arbre au volume ; tout doute se ferme en refus ;
- il protège la racine, avec `/setowner BA` sur les secrets ;
- il sonde le dépôt par une tâche jetable `BilanPosturo-Sonde` sous SYSTEM, retirée dans un
  `finally` ;
- il interroge `/sante` avec l'autorité locale.

Ses commandes qui agissent refusent de tourner hors de Windows et dans un dépôt Git. Autour de lui :

- l'installateur prend un paramètre `-Python` ;
- `demarrer-serveur.bat` détecte l'élévation ;
- le paquet convertit `.bat` et `.ps1` en CRLF ;
- une classe de tests `InstallationSousWindows` fait une vraie installation sur le seul
  exécuteur Windows jetable de la CI (`BILAN_CI_WINDOWS_JETABLE=1`).

**C3-T3c — les réserves du certificat.** Les cinq réserves R1 à R5 laissées par C3-T2b sont levées :

- R1 : l'horloge est contrôlée avant la lecture de la clé de l'autorité ;
- R2 : le comportement est décrit et figé par un test, non corrigé (D-C2) ;
- R3 : deux tests ;
- R4 : le certificat posé est retenu (`CERTIFICAT_POSE`) et rechargé à l'étape 1 bis de la
  réémission ;
- R5 : le certificat n'est lu qu'une fois.

`serveur/certificat.py` entre dans les pièces indispensables de `maj.py`, sous une garde dérivée
des imports par l'AST.

**C7-T7 — trois tests de C5-T2 rendus déterministes sous Windows.** Ajoutée en fin de session,
après la clôture, dans la limite d'usage fixée. Chaque course est reproduite à coup sûr avant
d'être corrigée (`docs/audits/C7-T7-mises-en-echec.md`) :

- le battement est écrit par `os.replace` ;
- le dépôt figé reste muet au seul instant où le serveur juge ;
- le faux serveur TLS attend que le client ferme. Sous Python 3.13 Windows, le ClientHello fait
  1 498 octets, au-delà du `recv(1024)`, et la remise à zéro devançait les données.

Le niveau est Allégé, et la revue a été faite dans la foulée (`docs/revues/C7-T7.md`, À LIVRER,
trois mineurs laissés). `serveur/` n'est pas touché. Les trente exécutions de C7-T6 redeviennent
jugeables à partir de la CI de `main` 49350050158.

## Décisions prises

| Décision | Raison | Conséquence |
|---|---|---|
| Découper C3-T3 en cinq tranches | Une tâche, un audit lisible | C3-T3d/e attendent D1, D2, D6 |
| Ne pas réécrire les quatre premiers commits de C3-T3b, aux messages sans accents | Leurs SHA sont cités dans les audits | Écart de forme consigné, non corrigé |
| R2 figée, non corrigée | Contrat C3-T3c D-C2 : la correction toucherait la réémission à chaud | Réouverture possible, décision de Baptiste |
| `installation.py` hors de `PIECES_INDISPENSABLES` | Le serveur ne l'importe pas | À trancher avec C3-T3d/e ou C5-T3 |
| Fusion par avance rapide, sans pull request | Branche à jour de `main`, CI verte lue avant | `main` = `8dd02f1` |

## État des tests

**1 587 → 1 781 tests Python, puis 1 785 avec C7-T7.** `tests.test_reemission` a été rejoué sur le Mac en normal et sous
`-O` : 114 OK. La CI de la branche est verte sur `3ab1cfa` (run 49107072208), sur les cinq
combinaisons, `lint` et `scripts-windows`, après relance du seul job Windows 3.13 tombé sur un
intermittent. La CI de `main` sur `8dd02f1` est le run 49330401710.

## Constats de sécurité

- **C3-T3b.** Audit NON CONFORME au premier passage, CONFORME au réaudit, puis de nouveau CONFORME
  au contrôle qui a suivi la revue. La revue a rendu À LIVRER avec 9 mineurs. Deux faibles sont
  reportés à C3-T3d au plus tard : F1, la détection d'élévation par `net session`, qui dépend du
  service Serveur ; F2, un lien ou une jonction dans le chemin de la racine.
- **C3-T3c.** Audit CONFORME avec 3 observations ; revue À LIVRER avec 5 mineurs, dont 4 repris.
  La mutation X5 survivait : elle est désormais tuée par le test M14.

## Ce qui reste en suspens

- **Décisions de Baptiste.**
  - D1 à D6 de C3-T3 (D3 à confirmer, D5 décide de C3-T3f), avant C3-T3d et C3-T3e.
  - D9, l'hébergeur et la clé de publication.
  - C0-T2.
  - D-O1 et D-O2 pour le prospect.
  - La réouverture éventuelle de R2.
- **Essais sur VM Windows.** Critère 8.11 de C3-T3b et fiche C3-T3a, avant tout envoi du paquet
  au prospect.
- **Les trente exécutions de C7-T6** sont à compter à partir de la fusion de C7-T7, qui a levé
  les trois intermittents de C5-T2.

## Prochaine étape recommandée

Trancher D1, D2 et D6 du contrat `docs/contrats/C3-T3.md`, puis `/lancer-tache C3-T3d`.

## À savoir pour la prochaine session

- **Le Mac se met en veille**, et c'est ce qui a coûté le plus de temps. Les agents meurent
  (« computer went to sleep », ENOTFOUND) et les suites gèlent (une suite de réémission figée six
  heures). `request_keep_awake` n'empêche pas la veille à la fermeture du capot. Au retour :
  1. tuer les processus restés en place ;
  2. vérifier `git diff` vide et l'absence de branche de mutation ;
  3. reprendre l'agent par message.
- **Un agent planificateur interrompu deux fois** : lui faire écrire le contrat tôt, puis le
  compléter.
- **Les messages de commit d'un implémenteur** se surveillent dès le premier commit (accents).
- **Un implémenteur a relancé un intermittent sans garder son journal.** La règle est de capturer
  d'abord le journal dans le scratchpad, puis de relancer ce seul job.
- **Le mode automatique a rendu deux fois « pas de verdict »** sur une commande : on s'arrête, on
  rend compte, on reprend au tour suivant.
- **Les mutations Windows** se jouent sur des branches jetables `c3-t3b-mutation-Mx`, supprimées
  après.
