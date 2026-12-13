# C3-T3c — avancement (reprise à froid)

Branche `c3-t3c-reserves-certificat`, partie de `main` (`3b21b2a`, C3-T3b fusionnée). Contrat
`docs/contrats/C3-T3c.md`. Mis à jour à chaque commit.

**Dernière mise à jour :** 13 décembre 2026, code, tests et mises en échec M1 à M13 faits ; CI verte.

- **Fait :** R5 (`_der_du_fichier`, une ouverture), R1 (`certificat.controler_horloge`, appelée à
  l'étape 6 avant `lire_cle_autorite`), R4 (`CERTIFICAT_POSE`, `_recharger_contexte`, étape 1 bis),
  R3 (deux tests), R2 (test de caractérisation et deux guides), `serveur/certificat.py` dans
  `PIECES_INDISPENSABLES` et garde dérivée des imports, documents (guides, architecture, feuille de
  route).
- **Dernier run CI lu :** run 49103695710 sur `05029ea`, conclusion `success` (lue par `gh run view`) :
  `test` Linux, Windows 3.9 et 3.13, macOS 3.13, plus `lint` et `scripts-windows`. Aucun intermittent
  constaté, aucune relance.
- **Mises en échec :** M1 à M13 rejouées en normal et sous `-O`, témoin 0 au début et à la fin
  (`docs/audits/C3-T3c-mises-en-echec.md`).
- **Suites sur le Mac (Python 3.14.3) :** 1 780 tests Python (1 762 avant, 18 nouveaux), seul échec
  en arrière-plan `test_arret_journalise` (piège connu, vert au premier plan) ; `-O` en deux moitiés
  (628 + 1 152) vert ; 19 suites Node vertes.
- **Prochaine étape :** audit (`docs/audits/C3-T3c.md`, par l'auditeur), puis revue.
- **Écarts au contrat :** voir ci-dessous, complété au fil de l'eau.
  - §8 C9 : `-k pieces` ne sélectionne pas `test_paquet_incomplet` (le sous-test
    `serveur/certificat.py` y est bien, joué par `-k incomplet`) ; les deux commandes sont jouées.
  - §8 C12 : la matrice de la CI compte **cinq** combinaisons `test` (macOS 3.9 est exclu par
    `tests.yml`), pas six ; les cinq sont vertes.
  - §8 C13 : `docs/contrats/C3-T3c.md` (le contrat, commité avant) et
  `docs/essais/C3-T3c-avancement.md` (demandé) figurent au `git diff main --stat` hors du §5.

## Après la revue (13 décembre 2026)

Audit CONFORME (`d8f49c1`), revue À LIVRER, 5 mineurs. Repris : test de la propriété de D-C3
(`CERTIFICAT_POSE` vient de `der_neuf`, jamais du disque relu) et mutation X5 consignée M14 ;
contrat corrigé en C9 et C12 ; feuille de route (puce C3-T3c, ligne `installation.py`). Le mineur 5
(mise en liste du paragraphe `horloge`) est laissé à la prochaine tâche qui touche ce paragraphe.

**CI sur `3ab1cfa` :** run 49107072208, conclusion `success` après relance du seul job
`windows-latest, 3.13`, tombé une première fois sur l'intermittent connu de C5-T2
`test_maj_windows.WindowsReel.test_pilote_de_tache_planifiee_sur_une_tache_jetable` (« la tâche ne
bat plus », sans rapport avec cette tranche) ; journal capturé avant la relance.
