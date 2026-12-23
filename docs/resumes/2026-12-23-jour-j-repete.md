# Session du 23 décembre 2026 — Le jour J répété, et le bon nom sur chaque bilan

**Durée approximative :** une demi-journée
**Tâches concernées :** C1-T4b, C9-T4, C6-T10, C6-T12
**Branches :** `main` (`19ee2fe`), `fiche-jour-j`, `repetition-jour-j`, `c9-t4-paquet-propre`, `c6-t10-brouillon`, `c6-t12-sans-ecrasement`

## Ce qui a été fait

**C1-T4b, un correctif dans la version à livrer.** L'audit de C6-T10 a montré qu'un bilan pouvait partir
au PC sous le nom d'un autre patient : le nom était lu après la capture, à l'écran, qui avait pu changer.
Baptiste a décidé de corriger la version du 26 malgré le gel. Une ligne déplacée, un test vu rouge avant.
La version à livrer est `19ee2fe`, étiquette neuve `candidat-cabinet-01-b` ; l'ancienne n'a pas bougé.
L'archive est refabriquée (`BilanPosturo-2026-12-23.zip`) : seul `formulaire/script.js` y diffère de
celle du 20 décembre, qui ne doit plus servir.

**C1-T4b, la fiche répétée.** Un pilote a joué la fiche sur des Windows de CI neufs portant la version
d'août : x64 et ARM64, Python d'août en 3.13 et 3.14, variante B, pannes, retour arrière, seconde
tentative. L'ancienne fiche aurait laissé le cabinet sans serveur au retour arrière collé ligne par
ligne, et sa sauvegarde ne copiait rien en console ordinaire. Huit défauts corrigés et rejoués.

**C9-T4, livrée sur branche** (`abb693e`, CI 9/9). Un client ne reçoit plus le formulaire de secours ni
le mode d'emploi du pilote. L'outil refuse un fichier non suivi par Git et une identité sans son schéma.

**C6-T10, écrite sur branche, en correction.** Le brouillon proposé vit à côté de la saisie. Audit NON
CONFORME sur deux points, chacun corrigeable en une ligne ; la revue en ajoute deux importants.

**C6-T12, contrat écrit, pas implémentée.**

## Décisions prises

| Décision | Raison | Conséquence |
|---|---|---|
| Corriger la version du 26 (Baptiste) | Un bilan au nom d'un autre patient | SHA, étiquette et archive neufs, répétition rejouée |
| Étiquette neuve, jamais déplacée | Aucune poussée forcée | La fiche nomme `candidat-cabinet-01-b` |
| C6-T12 en réserve | Écrasement jamais vu en 9 726 essais, seulement par injection | À reprendre si un client enregistre sur un partage réseau |
| Port 8000 déjà tenu : pas de correctif avant le 26 | Une vérification dans la fiche suffit | Correction après le jour J |

## État des tests

CI de `19ee2fe` : 7 jobs sur 7 (run 51311136730). Répétition : run 51311684925, seul échec le port 8000,
défaut connu du code. Preuve d'inertie à 760 px : INERTE, 24 exports
(`docs/references-visuelles/CONSTAT-2026-12-23-C1-T4b-inertie-760.md`).

## Constats de sécurité

C9-T4 : CONFORME SOUS RÉSERVE, corrections relues, sans second audit. C6-T10 : NON CONFORME, corrections en
cours. Répétition : sur Windows 11 ARM, les droits de la sauvegarde laissaient les bilans lisibles à tous
les comptes ; corrigé dans la fiche (§8.4).

## Ce qui reste en suspens

- **Avant le 26 (Baptiste)** : Assistance rapide, tablette et redémarrage réel ; demander à la praticienne
  si elle se sert de Python pour autre chose.
- **Avant tout envoi au prospect** : droit de distribuer le dessin de l'onglet, D-O1, D-O2, essai sur PC x64.
- **Avant la mise à jour qui suivra le jour J** : remettre au cabinet la feuille avec l'adresse, le dossier
  des bilans et le numéro du support.
- **À la fusion de C9-T4 avec `c7-t4-recette-parc`** : `tests/recette/fabriquer.py` doit écrire le
  `schema.json` de l'atelier, sinon la recette rougit (correctif de deux lignes, essayé).

## Prochaine étape recommandée

La séance du 26 décembre, avec `docs/production/mise-a-niveau-cabinet-01.md` telle qu'elle est sur `main`.

## À savoir pour la prochaine session

- Un bloc PowerShell collé ligne par ligne continue après un `throw` : l'entourer de `& { … }`.
- Une console ordinaire ne peut pas créer de fichier à la racine de `C:\` ; `robocopy` rend alors 16.
- `html2canvas` copie la page dès son appel : tout ce qui décrit le bilan se lit avant lui.
- `faire-paquet.sh` prenait tout le dossier de travail, fichiers ignorés compris : fabriquer depuis
  `git archive` ou un clone, toujours.
