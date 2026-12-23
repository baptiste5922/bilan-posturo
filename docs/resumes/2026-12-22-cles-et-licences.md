# Session du 21 au 22 décembre 2026 — Une clé ne s'ouvre plus, même un instant

**Durée approximative :** une nuit, en autonomie.
**Tâches concernées :** C3-T3e (contrat ; livraison e3)
**Branches :** `c3-t3e-geste-unique` (contrat), `c3-t3e3-cles-et-licences`, empilées sur d3
**Commits :** `c467479` (contrat), `8118f07` (e3)

## Ce qui a été fait

**C3-T3e est cadrée**, en trois livraisons : e1, `Installer.cmd`, le double-clic qui
installe tout ; e2, `Desinstaller.cmd` et l'annulation d'une première installation
ratée ; e3, les clés et les licences.

**e3 est livrée sur sa branche.** Le contrat a trouvé plus large que le faible connu
de d2 : `proteger-racine` commençait par rendre à chaque secret **existant** les
droits hérités, lisibles des comptes ordinaires le temps de deux commandes. Un test
écrit avant le correctif l'a prouvé en CI Windows. Désormais une clé naît réservée, et
les droits d'un secret existant changent en un seul appel à Windows (`ctypes`).

`TIERS.md` décrit le Python embarqué et les trois roues, lus dans les archives
épinglées ; un test exige chaque nom et chaque version d'`epingles.json`.

## Décisions prises

Prises en l'absence de Baptiste ; toutes se rouvrent sans perte avant la fusion.

| Décision | Raison | Conséquence |
|---|---|---|
| Le gel n'est pas rompu | Faible : il faut un programme hostile déjà actif, et la fenêtre ne joue qu'aux **ré**installations | Le SHA gelé la contient encore ; e3 l'atteindra après le jour J |
| e3 avant e1 | La plus petite, et la seule qui ferme une faiblesse connue | e1 s'empile sur e3 |
| Les questions de licence sortent de `TIERS.md` | Il part dans tous les paquets | Question 10 de `docs/juridique/05-questions-au-conseil.md` |
| Un secret qui porte un second nom (lien dur) est refusé | Il aurait été rouvert après sa réservation | Le message dit comment trouver l'autre nom |
| Un lien échangé entre le contrôle et la pose est accepté | Il ferme un accès, il n'en ouvre aucun | Consigné à la feuille de route |
| Pas de QR code, pas de dérogation BitLocker au double-clic, désinstallation qui garde le dossier | Contrat, A4, A5, A8 | À relire avant e1 et e2 |

## État des tests

Avant : 2 032 tests Python. Après : 2 045, et 19 suites Node. Rouge avant correctif :
run `50909003524`. SHA final : run `50927344899`, 7 jobs sur 7. Huit mutations Windows
et dix-sept hors Windows, toutes rouges, témoins verts.

## Constats de sécurité

Audit **CONFORME** : quatre faibles. Deux corrigés (lien dur, retour arrière documenté
incomplet), un accepté (lien échangé), un versé : un `config.json` supprimé puis recréé
à la main reste lisible des comptes locaux jusqu'au `proteger-racine` suivant. Revue :
code à livrer, documentation corrigée. Les corrections finales ont été relues, sans
second audit. La fiche du jour J a été vérifiée : son retour arrière n'utilise pas la
commande jugée insuffisante.

## Ce qui reste en suspens

- **Trois points reviennent à Baptiste** (contrat, R1 à R3) : payer une signature si
  Windows bloque le paquet, ce que la VM dira ; les conditions de redistribution, avec
  le conseil ; restreindre ou non l'autorité à l'usage serveur, avant la première
  tablette d'un client.
- **Sur VM** : un refus tardif suivi du retour arrière, et un secret sans entrée pour
  les administrateurs.
- **Intermittent capturé, non corrigé** : `test_maj_reseau`,
  `test_des_en_tetes_lents_ne_laissent_aucun_minuteur_ni_fil` (Ubuntu 3.9).

## Prochaine étape recommandée

La répétition sur VM de la mise à niveau du pilote. Côté code, C3-T3e e1.

## À savoir pour la prochaine session

- **Ce qui part dans un paquet se vérifie dans `faire-paquet.sh`** avant d'y écrire
  une note interne.
- **Corriger un ordre d'opérations en crée un autre** : réserver les secrets d'abord
  a rendu dangereux le lien dur, `./cle.pem` et un secret rangé sous `serveur\`.
- **Deux suites jouées en parallèle** rougissaient à tort sur le dossier temporaire
  partagé ; c'est corrigé, chaque test a le sien.
- **Le job macOS est souvent annulé sans une seule étape** : relancer ce seul job.
