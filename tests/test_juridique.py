"""Gardes du dossier juridique (C0-T2).

`docs/juridique/` contient les modèles du contrat de sous-traitance, du
registre, de la notice et des CGV. Le dépôt est public : le dossier est ignoré
par Git, et n'existe que sur le poste de l'éditeur. Deux gardes :

* `DossierIgnore` : tout fichier de `docs/juridique/` est ignoré par Git, que le
  dossier existe ou non (joué partout, CI comprise) ;
* `DureeDesJournaux` : la durée de conservation des journaux est **un nombre**,
  écrit à l'identique dans le contrat et dans les CGV, et égal à la constante du
  serveur (critère d'acceptation de C0-T2). Sautée là où le dossier est absent.

La constante est lue dans `serveur.py`, jamais transcrite. Aucun `assert` nu :
sous `python -O` ils s'évaporent.
"""

import os
import re
import subprocess
import sys
import unittest

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "serveur"))

import serveur

DOSSIER = os.path.join(RACINE, "docs", "juridique")
PIECES_PORTANT_LA_DUREE = (
    "01-contrat-sous-traitance.md",
    "04-conditions-generales.md",
)
# Ancrée sur la phrase en gras, seule à faire foi dans chaque pièce.
PHRASE_DUREE = re.compile(
    r"\*\*Durée de conservation des journaux : (\d+) mois\.\*\*")


class DossierIgnore(unittest.TestCase):

    def test_un_fichier_du_dossier_est_ignore(self):
        for nom in ("LISEZMOI.md", "01-contrat-sous-traitance.md",
                    "sous-dossier/piece.md"):
            chemin = "docs/juridique/" + nom
            with self.subTest(chemin=chemin):
                resultat = subprocess.run(
                    ["git", "check-ignore", "-q", "--no-index", chemin],
                    cwd=RACINE, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL)
                self.assertEqual(resultat.returncode, 0,
                                 "{} n'est pas ignoré par Git".format(chemin))

    def test_aucun_fichier_du_dossier_n_est_suivi(self):
        suivis = subprocess.run(
            ["git", "ls-files", "-z", "--", "docs/juridique"],
            cwd=RACINE, stdout=subprocess.PIPE, check=True).stdout
        self.assertEqual(suivis, b"",
                         "un fichier de docs/juridique/ est suivi par Git")


@unittest.skipUnless(os.path.isdir(DOSSIER),
                     "docs/juridique/ absent : il ne vit que chez l'éditeur")
class DureeDesJournaux(unittest.TestCase):

    def test_duree_ecrite_une_fois_et_egale_au_code(self):
        for nom in PIECES_PORTANT_LA_DUREE:
            with self.subTest(piece=nom):
                with open(os.path.join(DOSSIER, nom), encoding="utf-8") as f:
                    trouvees = PHRASE_DUREE.findall(f.read())
                self.assertEqual(len(trouvees), 1,
                                 "{} : la phrase de durée doit y figurer une "
                                 "fois, trouvée {} fois".format(nom, len(trouvees)))
                self.assertEqual(int(trouvees[0]),
                                 serveur.CONSERVATION_MOIS_DEFAUT,
                                 "{} : durée différente de "
                                 "CONSERVATION_MOIS_DEFAUT".format(nom))


if __name__ == "__main__":
    unittest.main()
