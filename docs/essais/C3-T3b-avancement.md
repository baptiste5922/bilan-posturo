# C3-T3b — avancement (reprise à froid)

Branche `c3-t3b-systeme`. Mis à jour à chaque commit.

**Dernière mise à jour :** 11 décembre 2026, corrections de l'audit (NON CONFORME : 1 élevé,
3 moyens, 3 faibles) en cours.

- **Livré avant l'audit :** tout le périmètre du §5, CI verte sur `5bc8163` (run 48799684823),
  mises en échec M1 à M12 (`docs/audits/C3-T3b-mises-en-echec.md`).
- **Corrections faites, poussées avec ce commit (CI à lire) :** parents de la racine contrôlés
  (élevé) ; portée « parent » complétée (`DELETE`, création de fichier au parent immédiat,
  `pyvenv.cfg`) ; propriétaire BA posé sur les secrets et refus après effet qui le dit et donne le
  retour arrière ; `python.exe` contrôlé pour toute commande élevée (fiches FR et EN,
  `demarrer-serveur.bat`) ; poste vierge constaté avant d'enregistrer le nettoyage ; `-Python`
  résolu en chemin absolu ; retour arrière qui dit qu'il rouvre la faille.
- **Reste :** run CI lu, mises en échec M13 à M20 sur copie et sur branches jetables, suites
  `python3`, `-O` et `npm test`, compte rendu.
- **À faire par Baptiste :** critère 8.11 (VM), à compléter par : une installation depuis
  `Téléchargements` (refusée), avec des secrets créés sans élévation (acceptée), un chemin avec
  espaces.
- **Écarts au contrat :** voir la liste du compte rendu précédent, plus l'amendement de D-T1 (§7) et
  du §11 faits à la demande de l'audit.
