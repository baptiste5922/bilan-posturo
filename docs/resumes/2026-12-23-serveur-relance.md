# Session du 23 décembre 2026 — Un serveur tombé repart tout seul

**Durée approximative :** deux heures
**Tâches concernées :** C6-T14, C1-T4b (fiche)
**Branche :** `c6-t14-relance`, base `repetition-ensemble-23`  **Commits :** `85541d9`, `172459f`, `84d05da`

## Ce qui a été fait

**C6-T14, livrée sur branche.** Un serveur qui plante, qui est tué ou qui refuse de démarrer restait arrêté
jusqu'au prochain démarrage du PC, alors que le mode d'emploi promettait le contraire. Sa tâche planifiée
le relance désormais en cinq minutes au plus, sans jamais en lancer un second. Une mise à jour arrête tout
serveur relancé pendant la pose des fichiers, pour ne jamais en laisser tourner un à moitié neuf.

**C1-T4b, la fiche.** Elle promettait que le serveur « se relance seul ». C'est faux pour la version livrée
le 25 : la fiche dit maintenant de redémarrer le PC. Aucun code n'est entré dans `main`.

## Décisions prises

| Décision | Raison | Conséquence |
|---|---|---|
| Relancer aussi un refus de démarrer (par défaut, à confirmer par Baptiste) | Windows ne distingue pas un refus d'un plantage | Une ligne de refus toutes les 5 minutes tant que la cause dure |
| Cinq minutes, par un second déclencheur de la même tâche | Forme déjà employée par la tâche de mise à jour | Un arrêt durable demande de désactiver la tâche, puis de la réactiver |
| C6-T12 reste en réserve | Aucun client n'enregistre sur un partage réseau | Contrat prêt, rien de codé |
| Ne pas toucher à `19ee2fe` | Version répétée ; aucun rendez-vous avant janvier | Le pilote aura la relance en rejouant l'installateur, plus tard |

## État des tests

CI de la branche (run 51449341711, `172459f`) : 11 travaux sur 11, 2 287 tests Python sous Linux et macOS,
recette du parc comprise. Le test qui tue un faux serveur sous SYSTEM est joué, et vert, sous Windows en
Python 3.9 et 3.14. Mutations U1 à U5 rouges, sans et avec `-O`. La CI des quinze lots (run 51359156585) est
verte aussi : le job macOS a enfin tourné. Le dernier commit de la branche ne touche que la documentation.

## Constats de sécurité

Audit **CONFORME SOUS RÉSERVE**, aucun constat critique ni élevé. Réserve levée : la fiche du retour manuel
faisait échouer la reprise, la tâche y restant désactivée. Deux constats faibles corrigés. Pas de second
passage de l'auditeur : corrections courtes, gardées par des tests.

## Ce qui reste en suspens

- La mise à niveau du 25, puis l'étiquette de production.
- La confirmation de la relance d'un refus (D1 du contrat).
- L'essai de la relance après un vrai redémarrage, sur un PC Windows x64.
- À cadrer : `maj.py` devrait refuser une tâche désactivée, et `/etat` la signaler.

## Prochaine étape recommandée

Le jour J (`docs/production/mise-a-niveau-cabinet-01.md`), puis `git merge --no-ff origin/c6-t14-relance`,
qui contient les quinze autres lots.

## À savoir pour la prochaine session

- `-RestartCount` ne couvre que le programme introuvable : code 1, plantage et processus tué ne sont jamais
  relancés (mesuré sur Windows Server 2022, 2025 et Windows 11 ARM64).
- Une copie de mutation doit être un dépôt Git : la fabrique de paquets d'essai lit `git ls-files`. C'est le
  témoin, rouge lui aussi, qui l'a montré.
- La garde de confidentialité se saute dans un worktree, où la fiche du prospect n'existe pas : y poser un
  lien vers elle, sans quoi « vert » ne veut rien dire.
