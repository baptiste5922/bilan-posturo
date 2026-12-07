# Session du 5 décembre 2026 — Le certificat se réémet seul, sans coupure

**Durée approximative :** la journée du 5 décembre 2026, de 12 h 40 à 23 h 15,
à la suite de la clôture `a94cf24`. Session menée par agents (planificateur,
implémenteur, auditeur, réviseur). Clôture rédigée le 7 décembre, dans une
session suivante : aucune clôture n'avait été faite le 5.
**Tâches concernées :** C3-T2b (livrée), donc C3-T2 (livrée).
**Branche :** `c3-t2b-reemission`, fusionnée dans `main`, poussée.
**Commits :** quinze, de `0b5a1b6` (contrat) à `e936db1` (tâche marquée
livrée), plus le commit de cette clôture.

## Ce qui a été fait

**C3-T2b — réémettre le certificat serveur sans geste de personne.** Jusqu'ici,
C3-T2a rendait l'échéance visible ; il fallait encore une séance de support
pour réémettre. Maintenant, un certificat qui entre dans la fenêtre « à
renouveler » (moins de 30 jours) est réémis par le serveur lui-même, depuis
l'autorité locale déjà présente sur le PC. Le certificat neuf porte la même
clé, la même autorité et les mêmes extensions, recopiées à l'octet. Seuls
changent les dates (825 jours, début reculé d'un jour) et le numéro de série.

Le travail s'est fait en deux lots sur une branche, comme le contrat le
prévoyait :

- **Lot A, `serveur/certificat.py`** (~720 lignes, bibliothèque standard
  seule). Un lecteur DER strict, la lecture de la clé RSA de l'autorité, et une
  signature RSA PKCS#1 v1.5 en Python pur. La signature est **aveuglée** et
  **vérifiée avant usage** avec la clé publique lue dans `autorite.crt`. Le
  point d'injection `_exponentiation_privee` rend l'aveuglement observable par
  un test, alors que la signature, déterministe, ne le montre pas en sortie.
  La clé n'apparaît ni dans `repr` ni dans `str`, et `p`, `q` ne sont jamais
  gardés.
- **Lot B, le branchement dans `serveur.py`.** La réémission passe dans le fil
  périodique, avec son propre `try`, entre l'entretien des journaux et la
  veille. L'ordre de la bascule est fixe :
  1. le neuf est écrit dans un temporaire (`unlink` puis `O_EXCL`) ;
  2. un oracle `ssl` le charge avec la clé et `autorite.crt` ;
  3. l'empreinte du fichier en place est contrôlée une seconde fois ;
  4. l'ancien est gardé sous `certificat.precedent.pem` ;
  5. `os.replace`, puis rechargement du contexte TLS à chaud.

  Le rechargement passe par `get_request` : le contexte est relu après chaque
  `accept()`, sans aucune négociation sur le fil d'acceptation (C6-T8 tient).
  Une connexion ouverte avant la bascule est servie jusqu'au bout. Un
  interrupteur `reemission_automatique` dans `config.json` coupe tout, et la
  clé de l'autorité n'est alors jamais ouverte. Chaque passage laisse une
  ligne `REEMISSION resultat=… etape=…` aux jetons fermés dans
  `technique.log`, et un dix-septième champ sur `/etat`.

L'audit a ajouté un **second déclencheur** : un certificat servi qui ne
commence pas encore à l'heure du PC est réémis seul. Il répare le cas d'une
horloge partie en avant puis corrigée.

Les guides FR et EN décrivent la réémission, le fichier `.precedent.pem` et le
retour arrière. Le README cite la clé `reemission_automatique`.

Effet au cabinet : **aucun pour l'instant**. Le cabinet tourne sur `d43350a`,
et son certificat n'entre pas dans la fenêtre avant fin octobre 2028.

## Décisions prises

| Décision | Raison | Conséquence |
|---|---|---|
| E1 : le serveur lit `autorite-cle.pem` lui-même, au moment de signer | Conséquence de D1 = (a) ; pas d'autre processus à installer | Résidu de la clé en mémoire, jugé acceptable à l'audit |
| E2 : rechargement à chaud par `get_request`, sans relance | Une relance coupe une consultation ; `get_request` garde C6-T8 intacte | Garde `ast` et bac « connexion muette » |
| Second déclencheur « pas encore valide » | Constat moyen de l'audit : une horloge en avance produisait un certificat inutilisable, sans aucun signal | La panne dure le temps de l'écart, plus six heures au plus |
| Temporaire en `unlink` + `O_EXCL` | Constat faible de l'audit : un lien préexistant sur `.neuf.pem` faisait écrire à travers lui, en SYSTEM | Rien n'est écrit à travers un lien, lien pendant compris |
| `/etat` dit `desactivee` quand l'interrupteur est à `false` | Revue : la page affirmait que le serveur réémettait seul | Le support voit qu'il faut le geste manuel |
| Retour arrière n°2 : l'interrupteur d'abord, puis `Copy-Item` | Revue : sans l'interrupteur, l'ancien certificat était réémis cinq minutes plus tard | Ordre écrit dans les deux guides |
| Ne pas protéger un `.precedent.pem` encore valide ; le dire dans le guide | Mineur de la revue, conséquence limitée | Le guide précise que la copie est celle d'avant **la dernière** réémission |
| Verser R1 à R5 plutôt que les corriger | Faibles et mineurs sans effet avant le premier renouvellement réel | À traiter au plus tard avec C3-T3 (voir ROADMAP) |

## État des tests

Avant : 1 231 tests Python et 18 suites Node. Après : **1 428 tests Python**
(23 sautés sur le Mac) et 18 suites Node, `npm test` vert, rejoué le
7 décembre pour cette clôture.

Deux nouvelles suites : `tests/test_certificat.py` (85 tests : lecteur DER,
clé, signature comparée à `cryptography` en 2 048 et 4 096 bits, refus) et
`tests/test_reemission.py` (102 tests : orchestration, interrupteur, fil, bacs
à sable J+7 et J+31, sans coupure). `test_negociation_tls.py` gagne les gardes
de `get_request`.

**CI** : la première série a échoué sous Windows sur une aide de test (texte
écrit en cp1252 avec `\r\n`, corrigé par `4b2e62f`). Verte ensuite sur les
sept travaux : run 47574711554 pour la branche, 47644706729 pour `main`.

**Mutations :** 55 consignées par l'implémenteur (lots A, B et corrections
d'audit), 14 rejouées par l'auditeur, 3 par le réviseur, toutes normal et sous
`-O`, dans un clone sans `origin`. Une survivante en première série, **MB9**
(`str(erreur)` ajouté au détail journalisé), fermée par un test.

## Constats de sécurité

**Audit C3-T2b : CONFORME SOUS RÉSERVE, puis CONFORME au réaudit.**
- **Moyen, levé** : horloge en avance → certificat « pas encore valide » qui
  survivait à la correction de l'heure, invisible sur `/etat` comme dans
  `technique.log`. Corrigé par le second déclencheur et par `valide_depuis`
  dans `CERTIFICAT_CHARGE`.
- **Faible, levé** : `.neuf.pem` ouvert à travers un lien, en troncature.
- **Trois faibles versés au réaudit** (R1 à R3 dans la ROADMAP) : la clé de
  l'autorité lue à chaque passage quand l'horloge est revenue avant le début
  de l'autorité ; un recul de plus de 825 jours qui réémet un certificat déjà
  expiré, que la garde `horloge` empêche ensuite de réparer ; la
  normalisation de la garde des noms dérivés, non éprouvée (mutation Z8
  survivante).

**Revue : À LIVRER.** Deux importants corrigés (`da0581e`, `35c765d`) et
réaudités. Trois mineurs : la copie `.precedent.pem`, documentée ; R4 et R5,
versés.

Aucune donnée nouvelle dans `technique.log` hormis des jetons fermés, aucune
route nouvelle, `/sante` inchangée.

## Ce qui reste en suspens

- **R1 à R5**, avant le premier renouvellement réel (fin octobre 2028 au
  pilote), au plus tard avec C3-T3. Plus, hors périmètre :
  `PIECES_INDISPENSABLES` de `maj.py` ne liste pas `serveur/certificat.py`, à
  ajouter avec la prochaine tâche sur `maj.py`.
- **La propriété « `desactivee` jamais journalisée »** n'est jugée que par la
  CI : son unique garde est en bac, sautée sur le 3.9.6 du Mac.
- **Sur la VM Windows**, rien de neuf à mesurer pour C3-T2b, mais les chemins
  `O_EXCL`, `copymode` et `os.replace` n'ont tourné que sous Windows de CI,
  jamais sur un PC réel avec un antivirus.
- **Inchangé.** C6-T10 candidate ; la collision d'`id` du moteur ; les fiches
  VM (C3-T3a, C5-T2) et l'`adresse=changee` passager ; la clé de publication,
  l'hébergeur et D9 ; les mesures A13, M-A et M-B ; D-O1 et D-O2 ; la visite
  C1-T4b, en janvier.

## Prochaine étape recommandée

**Cadrer C8-T1**, la licence d'abonnement. C'est le seul chantier qui bloque
la vente et avance sans VM ni geste de Baptiste. La fiche contient une
contradiction à faire trancher : « arrêt des mises à jour » à l'expiration,
contre la décision du 3 novembre (trente jours de bandeau, puis export
refusé). Process Complet : `/lancer-tache C8-T1`.

## À savoir pour la prochaine session

- **Une propriété invisible en sortie demande un point d'injection.** La
  signature RSA est déterministe : sans `_exponentiation_privee`, retirer
  l'aveuglement ne faisait échouer aucun test. Penser au point d'injection
  dès le contrat, pas après l'audit.
- **L'horloge du PC est une entrée comme une autre.** Le constat moyen venait
  d'un cas que personne n'avait déroulé jusqu'au bout : une réparation qui
  dépend de l'heure doit être rejouée **après** la correction de l'heure. Les
  restes R1 et R2 sont de la même famille.
- **Un retour arrière s'écrit dans l'ordre où on le tape.** Deux gestes
  justes, donnés dans le mauvais ordre, rendaient la panne cinq minutes après
  l'avoir réparée. C'est la revue qui l'a vu, pas un test.
- **Écrire le texte des tests en UTF-8 avec `newline=""`.** Le mode texte par
  défaut de Windows a fait échouer la CI sur une aide de test, pas sur le
  serveur.
- **Ne pas déclarer vert sur le 3.9.6 du Mac** : la moitié des tests de
  réémission y sont sautés faute de `cryptography`. Jouer le 3.14 du Mac, puis
  lire la CI.
- **Clôturer le jour même.** La session s'est terminée sans `/cloture-projet` :
  pendant deux jours, `CLAUDE.md` annonçait C3-T2b « à cadrer ».
