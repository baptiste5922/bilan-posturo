# C3-T3d1 — avancement

Branche `c3-t3d1-reliquats-python-embarque` (depuis `bc0150d`). **Livraison d1 terminée le
18 décembre 2026**, non fusionnée : à fusionner après la mise à niveau du pilote, jamais entre la
répétition sur VM et la mise à niveau (contrat §11).

## Ce qui a changé depuis l'arrêt du 17 décembre

- Run `50057781939` (sans l'insertion de `sys.path`) : pas le rouge attendu. `preparer-poste.ps1`
  échouait à l'étape 1, `Get-FileHash` « not recognized » : le pas « Run tests » tourne sous
  PowerShell 7, dont `PSModulePath` empêche le Windows PowerShell 5.1 lancé par les tests de charger
  `Microsoft.PowerShell.Utility`. Le script n'est pas en cause (un 5.1 de console administrateur n'a
  pas cette variable) : `environnement_windows_powershell()` la retire pour les lancements de test.
- `test_service_serveur_arrete_…` : **pas un intermittent**, une prémisse fausse du contrat. Le
  service « Server » démarre sur déclencheur ; `net session` le relance (code 0 après
  `Stop-Service`). Le test désactive le service avant de l'arrêter, puis rétablit le type de
  démarrage d'origine. Lié à d1 (F1).
- Étape 6 : SDDL relevés au run 50057781939 recopiés en constantes (`tests/test_installation.py`,
  classe `DossierCreeSousProgramFiles`) ; le pas CI temporaire est retiré. Constat : le relevé est
  **identique avant et après** `/setowner` puis `/reset` ; propriétaire BA dès la création, aucune
  entrée du créateur.
- `sonde_chemin.py` écrite hors du bac (un test voisin listait le bac).

## Critères 8.d1.x

| Critère | État | Preuve |
|---|---|---|
| 8.d1.1 F1 | vérifié | `grep -c "net session" demarrer-serveur.bat` = 0 ; `grep -c S-1-16-12288` = 1 ; CI run 50245975895 : `LanceurManuelSousWindows.test_service_serveur_arrete_…` `ok` (non sauté) sur les deux jobs Windows ; rouge sous M-d1.1 (run 50243093335) |
| 8.d1.2 F2 | vérifié | `tests.test_installation` : 147 tests verts sous `python3` et `-O` ; `InstallationSousWindows.test_une_jonction_…_meme_en_verifier` `ok` (run 50245975895), rouge sous M-d1.2 |
| 8.d1.3 Pièces | vérifié | `-k pieces` : 4 tests verts ; `grep -c '"serveur", "maj", "installation"' tests/test_maj.py` = 1 ; `sh outils/faire-paquet.sh cabinet-01` rc 0, `unzip -l … | grep -c serveur/generer_autorite.py` = 1, archive effacée, `git status --short` vide |
| 8.d1.4 Épingles | vérifié | `rapatrier` puis `verifier --dans <cache>` rc 0 / rc 0 (Python 3.9.6 du système) ; empreinte recopiée de https://www.python.org/downloads/release/python-31411/ |
| 8.d1.5 `._pth` | vérifié | `PythonEmbarqueSousWindows` : 0 saut, `ok` sur les deux jobs Windows du run 50245975895 ; rouge sous M-d1.4 (`ModuleNotFoundError: paquet_signe`, run 50243093335) ; mesure `SYS_PATH_EMBARQUE` : le dossier du script n'est pas dans `sys.path` |
| 8.d1.6 Rien d'autre ne bouge | vérifié | `git diff --quiet origin/main -- formulaire/ installer-demarrage.ps1 desinstaller-demarrage.ps1 serveur/certificat.py serveur/licence.py` rc 0 ; `--numstat` : `serveur.py` 6 ajouts, `maj.py` 1 |
| 8.d1.7 Mises en échec | vérifié | `docs/audits/C3-T3d1-mises-en-echec.md` : pures (3.14 et `-O`, témoin à chaque fois) et Windows (run 50243093335, témoin 50245975895) |
| 8.d1.8 Suites complètes | vérifié | `python3` : 1849 tests OK (75 sautés) ; `python3 -O` : 1849 OK (75 sautés) ; 19 suites Node OK ; `pyflakes` propre ; `test_confidentialite_prospect` OK (5 sautés : fiche absente sur ce poste) ; CI run 50245975895 verte sur les 7 jobs |

Base `bc0150d` : 1 788 tests Python. Après : 1 849 (+61).
