# C3-T3c — avancement (reprise à froid)

Branche `c3-t3c-reserves-certificat`, partie de `main` (`3b21b2a`, C3-T3b fusionnée). Contrat
`docs/contrats/C3-T3c.md`. Mis à jour à chaque commit.

**Dernière mise à jour :** 13 décembre 2026, code, tests et mises en échec M1 à M13 faits ; CI à lancer.

- **Fait :** R5 (`_der_du_fichier`, une ouverture), R1 (`certificat.controler_horloge`, appelée à
  l'étape 6 avant `lire_cle_autorite`), R4 (`CERTIFICAT_POSE`, `_recharger_contexte`, étape 1 bis),
  R3 (deux tests), R2 (test de caractérisation et deux guides), `serveur/certificat.py` dans
  `PIECES_INDISPENSABLES` et garde dérivée des imports, documents (guides, architecture, feuille de
  route).
- **Dernier run CI lu :** aucun pour l'instant.
- **Mises en échec :** M1 à M13 rejouées en normal et sous `-O`, témoin 0 au début et à la fin
  (`docs/audits/C3-T3c-mises-en-echec.md`).
- **Suites sur le Mac (Python 3.14.3) :** 1 780 tests Python (1 762 avant, 18 nouveaux), seul échec
  en arrière-plan `test_arret_journalise` (piège connu, vert au premier plan) ; `-O` en deux moitiés
  (628 + 1 152) vert ; 19 suites Node vertes.
- **Prochaine étape :** pousser, lancer la CI sur la branche, lire la conclusion des six combinaisons.
- **Écarts au contrat :** voir ci-dessous, complété au fil de l'eau.
  - §8 C9 : `-k pieces` ne sélectionne pas `test_paquet_incomplet` (le sous-test
    `serveur/certificat.py` y est bien, joué par `-k incomplet`) ; les deux commandes sont jouées.
