# Session du 22 décembre 2026 — Un double-clic installe tout

**Durée approximative :** une nuit, en autonomie, à la suite d'e3.
**Tâches concernées :** C3-T3e, livraison e1
**Branche :** `c3-t3e1-double-clic`, empilée sur e3
**Commits :** `24b4d9b` (livraison), `aa41b50` et `1e6ff10` (corrections)

## Ce qui a été fait

Sur un PC sans Python, l'installation du paquet « poste nu » se lance en
double-cliquant sur `Installer` dans le dossier extrait. `installer-poste.ps1` vérifie
le poste, enchaîne les deux scripts existants et finit sur une seule adresse, celle à
taper sur la tablette. Une installation interrompue se reprend. `installation.log` ne
note que des faits d'une liste fermée : il peut aller au support.

L'audit et la revue ont corrigé le script sur quatre points qui comptent :

- la clé de l'autorité n'est plus effacée dès qu'un indice montre que son certificat a
  servi ; la tâche planifiée l'emporte sur le témoin d'installation inachevée ;
- un module PowerShell piégé dans le profil ne s'exécute plus en administrateur (la CI
  l'a montré s'exécuter avec l'ancienne forme) ;
- une seule installation à la fois, et un planificateur muet arrête tout au lieu de
  valoir « rien n'est installé ici » ;
- un réseau classé « Public » est signalé sous l'adresse finale.

## Décisions prises

Prises en l'absence de Baptiste ; toutes se rouvrent sans perte avant la fusion.

| Décision | Raison | Conséquence |
|---|---|---|
| Windows ARM64 reste refusé par le paquet poste nu | Aucun essai n'y a été fait | Les fiches VM d3 et e exigent un Windows x64 : **pas de VM sur le Mac M2** |
| R-1 et R-2 corrigés avant la clôture | Le premier serait devenu grave avec e2 | Relus par la session principale, sans troisième audit |
| Le dossier reste modifiable pendant la réservation et la saisie | Même résidu qu'avec d3 | Consigné au contrat |
| `installer-demarrage.ps1` liste toujours toutes les adresses | C'est le script du pilote | Le bloc final dit laquelle suivre |

## État des tests

Avant : 2 045 tests Python. Après : 2 093, et 19 suites Node. SHA final `1e6ff10` : run
`50956455174`, 7 jobs sur 7. Les mutations rougissent, témoins verts ; certaines ne sont
prouvées que par des gardes statiques, pas sous Windows. Celles de R-1 et R-2 (runs
`50956504535` et `50956513766`) manquent encore à `C3-T3e1-mises-en-echec.md`.

## Constats de sécurité

Audit CONFORME SOUS RÉSERVE (deux moyens, quatre faibles), puis **CONFORME** au réaudit
(trois faibles : deux corrigés, un accepté). Revue : À CORRIGER (trois majeurs, huit
mineurs), corrigée.

## Ce qui reste en suspens

- **La fiche `docs/essais/C3-T3e-windows.md` n'est pas jouée** : aucun vrai PC n'a vu le
  double-clic, un réseau Public ni une carte Hyper-V. Il faut un PC Windows x64, ou une
  VM sur un tel PC.
- **Consigné à la feuille de route** : `autorite.crt` tronqué par une coupure (geste du
  support), et trois observations du réaudit.
- **Au contrat** : `preparer-poste.ps1` compte 46 ajouts contre 25 prévus ; la note 7 dit
  encore 39.

## Prochaine étape recommandée

La répétition sur VM de la mise à niveau du pilote, possible sur le Mac. Côté code,
C3-T3e e2 (`Desinstaller.cmd`) : elle partage le verrou
`Global\BilanPosturo-installation` et n'annule jamais sur la foi du seul témoin.

## À savoir pour la prochaine session

- **Un faux relevé trop propre valide un correctif faux.** `Get-NetIPConfiguration`
  laisse quatre erreurs « introuvable » sur un Windows sain. Le correctif jugé conforme
  aurait dit « relevé échoué » à un PC débranché ; seul le relevé réel l'a montré.
- **`-ErrorAction SilentlyContinue` change une panne en absence.** Avec un joker,
  `Get-ScheduledTask` ne lève rien quand la tâche manque : `Stop` suffit alors.
- **`Join-Path` est une commande de module** : aucune commande avant d'avoir réduit
  `PSModulePath`.
- **Le scratchpad est commun aux agents** : l'un a écrasé puis lancé le script d'un
  autre. Un sous-dossier chacun.
