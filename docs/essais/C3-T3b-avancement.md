# C3-T3b — avancement (reprise à froid)

Branche `c3-t3b-systeme`. Mis à jour à chaque commit.

**Dernière mise à jour :** 11 décembre 2026, corrections de l'audit (NON CONFORME : 1 élevé,
3 moyens, 3 faibles) **livrées**.

- **Livré avant l'audit :** tout le périmètre du §5, CI verte sur `5bc8163` (run 48799684823),
  mises en échec M1 à M12.
- **Corrections de l'audit :** parents de la racine contrôlés (élevé) ; portée « parent » complétée
  (`DELETE`, création de fichier au parent immédiat, `pyvenv.cfg`) ; propriétaire BA posé sur les
  secrets, et refus après effet qui le dit avec le retour arrière ; `python.exe` contrôlé pour toute
  commande élevée (fiches FR et EN, `demarrer-serveur.bat`) ; poste vierge constaté avant
  d'enregistrer le nettoyage ; `-Python` résolu en chemin absolu ; retour arrière qui dit qu'il
  rouvre la faille. Contrat D-T1 (§7) et §11 amendés. Mises en échec M13 à M23 consignées.
- **CI :** run 48809610672 sur `966af3f`, vert après relance du seul job `windows-latest, 3.13`,
  tombé une première fois sur `test_maj_bout_en_bout.DepotFige` (19,1 s pour une fenêtre de 8 s,
  charge du runner ; sans rapport avec cette tranche). Le run précédent avait de même fait tomber
  `test_maj_windows.WindowsReel.test_pilote_de_tache_planifiee_sur_une_tache_jetable` (lecture d'un
  fichier de battement vide) : deux intermittents de C5-T2, à verser à la feuille de route.
- **Revue du 11 décembre (À LIVRER, 9 mineurs) :** les huit premiers sont corrigés (le neuvième,
  les accents des quatre premiers commits, est repris à la fusion) : `port_est_libre` éprouvé par
  une fausse `socket` (M24), nom de la config lu dans `serveur.CONFIG` (M25, M26), tout échec
  d'`icacls` après le premier effet passe par le message du retour arrière (M27), un seul prédicat de
  lien (M28), scripts Windows du paquet convertis en CRLF à la copie et jugés sur l'archive (M29, M30),
  `$pythonw` distinct de `$Python` (M31), contrat §13 « Écarts constatés à l'implémentation »,
  `README.md` et `docs/architecture-serveur.md`. Mises en échec M24 à M31 consignées.
- **Contrôle de l'auditeur après la revue (CONFORME, trois faibles) :** corrigés. La relecture des
  secrets rattrape `SubprocessError` (M32) ; la conversion CRLF du paquet est jugée à l'octet, échoue
  sur une source vide, illisible ou absente, et les trois scripts rejoignent `obligatoire`
  (M33 à M36) ; plus aucun script ne fait lancer le `python` du PATH en console administrateur,
  messages de l'installateur et du désinstallateur compris (M37 à M39).
- **Suites sur le Mac :** `python3` 615 + 1 131 tests, `python3 -O` idem, `npm test` 1 746 tests, 0 échec.
- **À faire par Baptiste :** critère 8.11 (VM), à compléter par : une installation depuis
  `Téléchargements` (refusée), avec des secrets créés sans élévation (acceptée), un chemin avec espaces.
