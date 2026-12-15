# Session du 15 décembre 2026 — Les modèles juridiques, hors du dépôt public

**Durée approximative :** une heure, bornée par le plafond hebdomadaire (90 %).
**Tâches concernées :** C0-T2 (et C9-T3, écrite dans les CGV)
**Branche :** `main`  **Commits :** `97d8b0a` (CI `49508112382` verte), plus la clôture

## Ce qui a été fait

La session s'est ouverte à 83 % de la limite hebdomadaire, plafond fixé à 90 %.
Les tâches restantes attendaient presque toutes une décision (D1, D2, D6, D9), la
VM Windows ou la visite au cabinet. C0-T2, au niveau Direct (pas de contrat, pas
d'agent), était la seule à tenir dans la marge.

**C0-T2 — modèles rédigés, relecture à faire.** Cinq pièces dans
`docs/juridique/`, que `.gitignore` exclut désormais : la feuille de route les
voulait hors du dépôt public, et le registre de l'éditeur nomme les clients.

- `01-contrat-sous-traitance.md` : contrat art. 28. Il dit ce que le logiciel
  fait et ne fait pas (local-first, aucun accès permanent de l'éditeur, deux
  journaux), décrit le traitement et les accès (visite, séance ouverte par le
  cabinet). Il fixe les obligations, la notification à 48 h, les durées, le sort
  des données et deux annexes (mesures art. 32, sous-traitants ultérieurs).
- `02-registre-sous-traitant.md` : registre art. 30.2, avec un journal des
  interventions et un des violations.
- `03-notice-traitement-cabinet.md` : la fiche pour le registre du cabinet, avec
  la phrase sur le prestataire de maintenance, le texte d'information des
  patients, et ce qui reste à la charge du cabinet.
- `04-conditions-generales.md` : CGV de l'abonnement, dont la révision annuelle
  (C9-T3), le délai de grâce puis l'export refusé (C8-T1), et la BUSL.
- `05-questions-au-conseil.md` : neuf questions pour la relecture, dont l'AIPD
  (point 5 de la tâche).

Les reprises que la feuille de route destinait à C0-T2 y sont. De C4-T2 : six
mois de trente jours moins un jour, serveur en marche, et les limites de la
barrière au rang 1 (et au rang 2). De C5-T2 : « seul flux sortant : du code
public, jamais une donnée de santé ».

**Le critère « un nombre, au même endroit dans le contrat et dans le code »** est
tenu par `tests/test_juridique.py`. Le test vérifie que `docs/juridique/` reste
ignoré et jamais suivi, partout, CI comprise. Là où le dossier existe, il vérifie
aussi que la phrase en gras « Durée de conservation des journaux : N mois. »
figure une fois au contrat et une fois aux CGV, avec N égal à
`CONSERVATION_MOIS_DEFAUT`, lu dans `serveur.py`.

## Décisions prises

| Décision | Raison | Conséquence |
|---|---|---|
| Aucun sous-traitant ultérieur par défaut | Tailscale est sorti de la V2 (décision du 3 novembre) ; la messagerie ne reçoit que `technique.log`, l'hébergement des mises à jour ne reçoit rien | L'annexe 2 ne garde qu'un candidat : l'outil de séance d'assistance, s'il fait transiter l'écran |
| L'éditeur est responsable de traitement pour le service de mise à jour (IP du cabinet), pas sous-traitant | Il ne traite pas cette donnée pour le compte du cabinet | Question 3 posée au conseil |
| La durée des bilans reste au cabinet | Elle relève de ses obligations professionnelles | Question 5 posée au conseil |
| La configuration permet 1 à 120 mois : le contrat le dit | Écrire « le cabinet peut la réduire » aurait été faux | Au-delà de six mois, le cabinet le justifie dans son registre |
| C0-T2 et C9-T3 ne sont pas cochées | Le point 5 (relecture par un conseil) tient lieu de revue | Se cochent après la relecture |
| Plafond hebdomadaire relevé de 85 % à 90 % | Consigne de Baptiste du jour | Mémoire mise à jour |

## État des tests

Avant : 1 785 tests Python. Après : 1 788 (trois de `test_juridique.py`, dont un
sauté là où `docs/juridique/` est absent, donc en CI). Verts sous Python 3.14
et 3.9.6 du Mac, et sous `-O`. CI `49508112382` verte sur les trois systèmes.
Aucun JavaScript touché : `npm test` n'a pas été rejoué.
**Mutations :** durée 7 au contrat, durée 12 aux CGV, phrase doublée, ligne
`.gitignore` retirée. Toutes tuées, témoin vert, restauration identique à
l'octet (copie hors dépôt).

## Constats de sécurité

Pas d'audit : niveau Direct, aucun code de production touché. La garde de
confidentialité du prospect a été jouée avant le commit et passe.

## Ce qui reste en suspens

- **Relecture de C0-T2 par un DPO ou un conseil**, avec les neuf questions de
  `05-questions-au-conseil.md`. Elle coche C0-T2 et C9-T3.
- **Choisir l'outil de séance d'assistance**, qui décide si l'annexe 2 est vide.
- **Sauvegarder `docs/juridique/` hors du dépôt** : ignoré par Git, il n'existe
  que sur ce Mac.
- Le reste est inchangé : mesures C1-T5 et C9-T2, VM Windows, D1-D6, D9,
  génération de la clé, hébergeur.

## Prochaine étape recommandée

Prendre rendez-vous avec un conseil pour la relecture, et lui envoyer les modèles.
Côté code, rien n'est débloqué sans une décision : trancher **D1, D2, D6**, puis
`/lancer-tache C3-T3d`.

## À savoir pour la prochaine session

- Un fichier ignoré par Git ne peut être gardé en CI que par sa **présence
  locale** : la moitié de `test_juridique.py` se saute en CI, par construction.
  L'autre moitié (`git check-ignore --no-index`) joue partout.
- La feuille de route semait des consignes « pour C0-T2 » dans d'autres tâches
  (C4-T2, C5-T2, C9-T3) : chercher l'ID dans tout le document avant d'écrire.
  L'audit de C4-T2 précisait la réserve des barrières.
- Avec moins de 10 points de marge hebdomadaire, une tâche Complet (trois
  agents) ne tient pas : choisir une tâche Direct.

## Complément — le déploiement du pilote, décidé en fin de session

Baptiste veut livrer le cabinet pilote **dans une semaine et demie, à distance**.
L'état des lieux a montré que l'installateur en un geste (C3-T3d/e, D1, D2, D6) ne
bloque pas ce déploiement : le pilote n'est pas un poste nu, c'est une **mise à
niveau** de `d43350a`. Sept décisions, prises sur recommandation, sont consignées
dans C1-T4b (`docs/ROADMAP.md`, D-P1 à D-P7) et dans `docs/production/cabinet-01.md`.
En bref : Assistance rapide de Windows ; Python réinstallé pour tous les utilisateurs ;
BitLocker vérifié ou dérogation ; retour arrière de la tablette par consigne ; mises à
jour automatiques désactivées ; favori posé par la praticienne au téléphone ; un jour
sans consultation le lendemain.

**Prochaine étape, qui remplace celle d'au-dessus :** écrire la fiche de mise à niveau
à distance (`d43350a` → `main`), puis la répéter sur une VM Windows portant la
version d'août. La fiche n'a pas été écrite ce jour : plafond hebdomadaire à 85 %,
et une procédure de production ne s'écrit pas au ras du seuil.
