# C3-T3b — avancement (reprise à froid)

Branche `c3-t3b-systeme`. Mis à jour à chaque commit.

**Dernière mise à jour :** 10 décembre 2026, fin de l'implémentation.

- **Fait :** relevés des SDDL en CI (étape 1) ; `serveur/installation.py` et
  `tests/test_installation.py` ; `installer-demarrage.ps1` et le désinstallateur ;
  gardes statiques et `InstallationSousWindows` ; `tests.yml` ; paquet ; documents
  du §5 ; mises en échec M1 à M12 consignées dans
  `docs/audits/C3-T3b-mises-en-echec.md` (branches jetables supprimées) ; suite
  Python complète : 1725 tests, seul `test_arret_journalise` rouge en arrière-plan
  (piège connu du SIGINT, identique à la base) ; sous `python3 -O` : 1725 tests verts.
- **Dernier run CI vert lu :** 48552310905 (sur 369230d), sept jobs verts ;
  `InstallationSousWindows` : 11 tests `ok` dans chacun des deux jobs Windows.
  Run final sur le dernier commit : voir le compte rendu.
- **Reste :** `npm test` (sortie dans le scratchpad), CI finale, compte rendu.
  `docs/audits/C3-T3b.md` est celui de l'auditeur de sécurité, pas de l'implémenteur.
- **À faire par Baptiste :** critère 8.11, l'essai sur VM Windows propre.
- **Écarts au contrat relevés :** `/reset` non récursif de la racine et de chaque
  secret avant la coupure de l'héritage (l'entrée du créateur survit sinon, relevé
  en CI) ; `port_est_libre` essaie les deux familles sans le repli IPv4 du serveur ;
  un partage UNC injoignable n'est pas « indéterminé » sous 3.9 ; refus des liens
  et jonctions dans l'arbre.
