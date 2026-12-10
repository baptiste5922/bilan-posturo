# C3-T3b — avancement (reprise à froid)

Branche `c3-t3b-systeme`. Mis à jour à chaque commit.

**Dernière mise à jour :** 10 décembre 2026, après la CI verte et les mises en échec.

- **Fait :** relevés des SDDL en CI (étape 1) ; `serveur/installation.py` et
  `tests/test_installation.py` ; `installer-demarrage.ps1` et le désinstallateur ;
  gardes statiques et `InstallationSousWindows` ; `tests.yml` ; paquet ; documents
  du §5 ; mises en échec M1 à M12 (pures sur copie hors dépôt, Windows sur
  branches jetables supprimées).
- **Dernier run CI lu :** 48552310905 (sur 369230d), vert sur les sept jobs ;
  `InstallationSousWindows` : 11 tests `ok` dans chacun des deux jobs Windows.
- **En cours :** suite Python complète sur le Mac, en arrière-plan.
- **Prochaine étape :** audits `docs/audits/C3-T3b.md` et
  `docs/audits/C3-T3b-mises-en-echec.md`, suite complète `-O`, `npm test`, CI finale.
- **Écarts au contrat relevés :** `/reset` non récursif de la racine et de chaque
  secret avant la coupure de l'héritage (l'entrée du créateur survit sinon, relevé
  en CI) ; `port_est_libre` essaie les deux familles sans le repli IPv4 du serveur ;
  un partage UNC injoignable n'est pas « indéterminé » sous 3.9 ; refus des liens
  et jonctions dans l'arbre.
