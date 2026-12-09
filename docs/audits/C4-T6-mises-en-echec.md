# C4-T6 — Mises en échec (A7)

Harnais : copie `git ls-files -z --cached --others --exclude-standard` hors du
dépôt, `cd … || exit 1`, une mutation à la fois, fichier restauré après chaque
essai, **témoin sans mutation d'abord** (code 0). Commande jouée à chaque fois :
`python3 -m unittest tests.test_scripts_installation.ChiffrementDuVolume`.
Un code 1 signifie que la garde a mordu.

| # | Mutation | Garde éprouvée | Résultat |
|---|---|---|---|
| M1 | UNC accepté (`$point[1] -ne ""`) | lettre de lecteur exigée | mord |
| M2 | erreur de lecture vaut « chiffre » | `catch` → non vérifiable | mord |
| M3 | `ProtectionStatus` jugé par `-ne "Off"` | protégé = `On` | mord |
| M4 | `$refus` indifférent à l'état | refus si non chiffré | mord |
| M5 | refus par `Write-Host` au lieu de `throw` | le refus s'arrête | mord |
| M6 | refus rendu inerte, recopié après la mise à jour | refus avant la tâche et le pare-feu | mord |
| M7 | motif vide accepté | motif non vide | mord |
| M8 | défaut `$dossierPdf = "pdf"` | défaut lu dans `serveur.py` | mord |
| M9 | consignation dans `journal.log` | fichier de dérogation | mord |
| M10 | chemin de bilan dans la ligne consignée | rien d'un patient | mord |
| M11 | message invitant à confier la clé à l'éditeur | clé chez le praticien | mord |
| M12 | `-Verifier` qui lève une erreur | `-Verifier` ne refuse pas | mord |
| M13 | état non affiché | affichage de l'état | mord |
| M14 | `.gitignore` sans le fichier | fichier ignoré | mord |
| M15 | motif CI sans le fichier | fichier refusé en CI | mord |
| M16 | recette sans « Jamais chez l'éditeur » | recette | mord |
| M17 | défaut de `serveur.py` changé | défaut comparé, jamais recopié | mord |
| M18 | « BitLocker » dans `serveur.py` | pas de contrôle au démarrage | mord |
| M19 | `Register-ScheduledTask` avant le contrôle | ordre des effets | mord |

## Correctifs d'audit (jonction, sauts de ligne, UNC)

Même harnais, même commande, témoin à 0 d'abord.

| # | Mutation | Garde éprouvée | Résultat |
|---|---|---|---|
| M20 | `ReparsePoint` remplacé par `Hidden` | jonction, lien ou point de montage cherché | mord |
| M21 | lecture BitLocker faite même en présence d'une jonction | jonction vue avant BitLocker | mord |
| M22 | `$raison` retirée du message de refus | le refus dit pourquoi | mord |
| M23 | volume UNC consigné avec son nom de partage | UNC consigné « UNC » | mord |
| M24 | `-replace "[\r\n]+"` retiré du motif | une dérogation tient sur une ligne | mord |

M24 a été jouée à la main : le harnais convertit les `\n` du motif en CRLF.
Côté Windows, `test_jonction_*`, `test_dossier_sous_une_jonction_refuse`,
`test_unc_sous_derogation_consigne_unc` et `test_motif_sur_deux_lignes_…` ne sont
éprouvés que par la CI ; la mutation de leur côté exécution n'a pas été rejouée
(pas de PowerShell ici, pas de poussée demandée).

Deux premiers essais (M2, M6, M12) en « motif introuvable » : le harnais ne
convertissait pas `\n` en `\r\n` pour le `.ps1` (CRLF). Corrigé, rejoués, mordent.

**Non éprouvé sur le Mac** : les tests `ChiffrementSousWindows` (exécution réelle
avec `Get-BitLockerVolume` simulé) exigent PowerShell, absent ici. Ils ne sont
jugés que par le job `test` de la CI sous `windows-latest`.
