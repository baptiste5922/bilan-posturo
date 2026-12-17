# C3-T3d1 — avancement (reprise à froid)

Branche `c3-t3d1-reliquats-python-embarque` (depuis `bc0150d`). **Arrêtée le 17 décembre 2026 sur
consigne de budget de session : livraison INACHEVÉE, état cohérent et poussé.**

## Fait

- F1 (`demarrer-serveur.bat`, `whoami /groups`), F2 (`controler_parents_de_la_racine`), pièces
  indispensables (`maj.py`, `faire-paquet.sh`, `test_maj.py`), `controler-poste`, épingles et
  `fournitures.py`, `preparer-poste.ps1` étapes 0 à 2, `serveur.py` (6 lignes de `sys.path`),
  `ServeurEnModeIsole`, classes Windows `PythonEmbarqueSousWindows` et `PreparationRefuseeSousWindows`,
  pas CI « Fetch pinned embedded Python » + `BILAN_FOURNITURES`, fiche `C3-T3d-windows.md` (d1).
- Empreinte du Python recopiée de https://www.python.org/downloads/release/python-31411/
  (`52b9775f…aaec5964`), recoupée par `shasum -a 256` sur le fichier téléchargé de
  https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip : identiques.
- Mutations pures M-d1.1 à M-d1.7 : `docs/audits/C3-T3d1-mises-en-echec.md`.
- Rouge de base local : `ServeurEnModeIsole` rouge sur le code de `bc0150d` (ModuleNotFoundError),
  vert avec l'insertion.

## Critères 8.d1.x

| Critère | État | Preuve |
|---|---|---|
| 8.d1.1 F1 | partiel | `grep -c "net session"` = 0, `grep -c S-1-16-12288` = 1 ; test Windows « service arrêté » **non lu en CI** |
| 8.d1.2 F2 | partiel | `tests.test_installation` verts sous `python3` et `-O` (145 tests) ; test jonction **non lu en CI** |
| 8.d1.3 Pièces | **vérifié** | `-k pieces` vert ; `grep -c '"serveur", "maj", "installation"'` = 1 ; `faire-paquet.sh cabinet-01` rc 0, `generer_autorite.py` 1 occurrence, archive effacée |
| 8.d1.4 Épingles | **vérifié** | `rapatrier` puis `verifier` rc 0 avec `/usr/bin/python3` (3.9.6) ; avec le Python 3.14 de python.org du Mac : `CERTIFICATE_VERIFY_FAILED` (`Install Certificates.command` non lancé) — message ajouté, vérification jamais désactivée |
| 8.d1.5 `._pth` | **non vérifié** | run CI `50057781939` (commit `4951e05`, SANS l'insertion) : ubuntu 3.9 et 3.13, lint, scripts-windows verts ; **windows 3.9/3.13 et macOS en cours à l'arrêt, à lire** ; puis un run sur le dernier SHA |
| 8.d1.6 Rien d'autre ne bouge | à rejouer | `git diff --numstat bc0150d -- serveur/serveur.py` = 6 ajouts, `maj.py` = 1 |
| 8.d1.7 Mises en échec | partiel | parties pures faites ; lignes Windows non jouées |
| 8.d1.8 Suites complètes | **non vérifié** | un run local sous 3.14 sur l'arbre en mouvement a donné des échecs transitoires (tests qui lisent `serveur.py` pendant l'édition) ; rejoués isolément : 263 tests verts. Base `bc0150d` : 1 788 tests, 1 échec = `test_arret_journalise` (SIGINT ignoré en arrière-plan, piège connu). À refaire proprement, après l'arrêt du travail, avec `signal.SIGINT` remis à `SIG_DFL` si lancé en arrière-plan |

## Reste à faire

1. Lire le run `50057781939` (rouge attendu de `PythonEmbarqueSousWindows` sur `serveur.py`) et les lignes
   `SYS_PATH_EMBARQUE` ; si elle ne rougit pas, appliquer l'étape 9 du contrat.
2. Étape 6 du contrat : lire les lignes `RELEVE|` du pas CI temporaire « Survey rights under Program
   Files », recopier les SDDL en constantes de `tests/test_installation.py` (numéro de run), test
   `defauts_de_droits` vide, **puis retirer ce pas de `tests.yml`**.
3. Lancer un run sur le dernier SHA (vert attendu), puis les mutations Windows sur une branche jetable.
4. Suites complètes `python3`, `python3 -O`, `npm test`, `pyflakes` ; `test_confidentialite_prospect`
   (5 sautés sur ce poste : fiche absente).
5. Audit et revue ; ne pas fusionner entre la répétition VM du pilote et sa mise à niveau.
