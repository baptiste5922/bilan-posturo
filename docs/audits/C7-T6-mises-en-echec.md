# C7-T6 — mises en échec

Copie `git ls-files -z` hors dépôt ; témoin vert avant chaque mutation.

- Sortie partielle retirée du message d'expiration : `LanceurPowershell` rouge (1 échec).
- Écriture de `DUREE_POWERSHELL` supprimée : `LanceurPowershell` rouge (1 échec).
- Comptage par sous-chaîne dans `lignes_technique` : `ComptageDesLignesTechniques` rouge
  (1 échec) ; `test_negociation_tls` et `test_veille_certificat` l'importent, donc la
  mutation les atteint aussi.

Non jugé ici : les appels réels (`ExecutionReelleSousWindows`, `ChiffrementSousWindows`)
ne tournent que sous Windows ; leur câblage sur `lancer_powershell` ne sera jugé que
par la CI Windows.
