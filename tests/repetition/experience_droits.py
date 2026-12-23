"""§8.4, « Fermer la sauvegarde » : les commandes de la fiche ferment-elles vraiment ? (C1-T4b)

Une copie faite par une console ordinaire à la racine de C:, comme au §5.2, puis les
commandes de la fiche en console admin, et ce qu'en lit ensuite un compte ordinaire.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import consoles  # noqa: E402
import fiche  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def main():
    blocs = fiche.lire()
    admin = consoles.Console("admin", admin=True)
    ordinaire = consoles.Console("ordinaire", admin=False)

    def jouer(c, texte):
        ecran, code, ok = c.executer(texte, delai=90)
        print("--- [{}]\n{}".format(c.nom, ecran))
        return ecran

    for essai in ("premier", "second"):
        racine = "C:\\essai-{}".format(essai)
        sauvegarde = "C:\\essai-sauvegarde-{}".format(essai)
        jouer(ordinaire, "New-Item -ItemType Directory {0}\\bilans | Out-Null\n"
              "'x' | Set-Content {0}\\config.json\n'y' | Set-Content {0}\\bilans\\b.pdf\n"
              "robocopy {0} {1} /E /COPY:DAT /DCOPY:DAT /R:1 /W:1 /NP /NFL /NDL /NJH /NJS".format(
                  racine, sauvegarde))
        journal = "$env:USERPROFILE\\essai-{}.log".format(essai)
        jouer(ordinaire, "'z' | Set-Content {}".format(journal))
        jouer(admin, "$sauvegarde = \"{}\"\n$journalCopie = \"{}\"\nwhoami\nicacls $sauvegarde\n"
              "icacls $sauvegarde\\config.json".format(sauvegarde, journal))
        jouer(admin, blocs["8.4"][2])
        jouer(admin, "icacls $sauvegarde\nicacls $sauvegarde\\bilans\nicacls $sauvegarde\\bilans\\b.pdf")
        jouer(ordinaire, "Get-ChildItem {0}; Get-Content {0}\\config.json".format(sauvegarde))


if __name__ == "__main__":
    main()
