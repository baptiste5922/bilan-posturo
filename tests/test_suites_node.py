"""
Branchement des suites Node (C7-T2).

La liste des suites Node est tenue à la main en deux endroits : le script
`test` de `package.json` (ce que le développeur lance) et les étapes de
`.github/workflows/tests.yml` (ce que l'intégration continue lance). Elle a
déjà dérivé : `tests/test_logo.js` est resté absent de la seconde pendant des
semaines, et personne ne l'a vu, puisqu'il passait en local.

Ce test dérive la liste de ce qui existe — chaque `tests/test_*.js` — et exige
que chacune figure dans les deux, sous la forme `node tests/<nom>`. Il tourne
dans `unittest discover`, donc sur les trois systèmes de la CI, sans Node.

    python3 -m unittest tests.test_suites_node
    python3 -O -m unittest tests.test_suites_node
"""

import json
import os
import re
import unittest

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOSSIER_TESTS = os.path.join(RACINE, "tests")
CHEMIN_PACKAGE = os.path.join(RACINE, "package.json")
CHEMIN_CI = os.path.join(RACINE, ".github", "workflows", "tests.yml")

MOTIF_COMMANDE = re.compile(r"node tests/(test_[A-Za-z0-9_]+\.js)\b")


def suites_node():
    return sorted(
        nom for nom in os.listdir(DOSSIER_TESTS)
        if nom.startswith("test_") and nom.endswith(".js")
    )


def lire(chemin):
    with open(chemin, encoding="utf-8") as f:
        return f.read()


def commandes_npm_test():
    """Les commandes du script `test`, séparées par « && » (forme du dépôt)."""
    scripts = json.loads(lire(CHEMIN_PACKAGE))["scripts"]
    return [c.strip() for c in scripts["test"].split("&&")]


def commandes_ci():
    """Les commandes `run: node tests/…` des étapes (les lignes commentées sont ignorées)."""
    return re.findall(r"^\s*run:\s*(node tests/\S+)\s*$", lire(CHEMIN_CI), re.MULTILINE)


class BranchementDesSuitesNode(unittest.TestCase):

    def test_les_suites_sont_trouvees(self):
        # Une liste vide ferait passer les deux contrôles suivants sans rien garder.
        suites = suites_node()
        self.assertGreater(len(suites), 10, "suites trouvées : %r" % suites)
        self.assertIn("test_moteur.js", suites)

    def test_chaque_suite_est_dans_npm_test(self):
        commandes = commandes_npm_test()
        manquantes = [s for s in suites_node() if "node tests/" + s not in commandes]
        self.assertEqual(
            manquantes, [],
            "suites absentes du script « test » de package.json : %s" % ", ".join(manquantes))

    def test_chaque_suite_est_dans_la_ci(self):
        commandes = commandes_ci()
        manquantes = [s for s in suites_node() if "node tests/" + s not in commandes]
        self.assertEqual(
            manquantes, [],
            "suites absentes de .github/workflows/tests.yml : %s" % ", ".join(manquantes))

    def test_aucune_commande_ne_vise_une_suite_inexistante(self):
        # Le sens inverse : une suite renommée ou supprimée ne doit pas laisser
        # une commande qui échoue (ou, pire, une étape qui ne lance plus rien).
        existantes = set(suites_node())
        for nom, commandes in (("package.json", commandes_npm_test()), ("tests.yml", commandes_ci())):
            for commande in commandes:
                trouvee = MOTIF_COMMANDE.search(commande)
                if trouvee is None:
                    continue
                self.assertIn(
                    trouvee.group(1), existantes,
                    "%s lance une suite qui n'existe pas : %s" % (nom, commande))


if __name__ == "__main__":
    unittest.main()
