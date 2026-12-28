"""Prépare le bac à sable de tests/test_file_navigateur.js (C7-T3a), puis sort.

Le bac lui-même vient de `preparer_sandbox` (autorité jetable, `config.json`) :
rien n'en est recopié ici. S'y ajoutent ce qu'un vrai navigateur exige et que les
tests Python n'ont pas besoin de servir (bibliothèques, moteur, planches) et une
identité de cabinet fictive, sans laquelle l'export est refusé.

    python bac_navigateur.py <dossier où créer le bac>

Écrit sur la sortie, en JSON : le dossier, le port et les identifiants.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

DOSSIER_TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, DOSSIER_TESTS)

import test_integration  # noqa: E402

PROJET = test_integration.PROJET

IDENTITE = {"praticien": "Cabinet d'essai", "adresse": "1 rue de l'Essai",
            "courriel": "", "telephone": "", "logo": "images/favicon.jpeg"}


def copier_formulaire(dossier):
    """La racine web telle que Git la suit, jamais telle qu'elle traîne sur le
    disque : un logo de cabinet ou un fichier oublié n'entre pas dans le bac."""
    sortie = subprocess.run(["git", "ls-files", "-z", "formulaire"], cwd=PROJET,
                            capture_output=True, check=True).stdout
    noms = [nom.decode("utf-8") for nom in sortie.split(b"\0") if nom]
    if not noms:
        raise RuntimeError("git ne suit aucun fichier sous formulaire/")
    for nom in noms:
        destination = os.path.join(dossier, *nom.split("/"))
        os.makedirs(os.path.dirname(destination), exist_ok=True)
        shutil.copyfile(os.path.join(PROJET, *nom.split("/")), destination)


def main():
    # Le bac naît DANS le dossier de la suite appelante : si elle est interrompue
    # pendant la fabrication, effacer son dossier efface aussi le bac.
    tempfile.tempdir = sys.argv[1]
    dossier, port = test_integration.preparer_sandbox({"cabinet": IDENTITE},
                                                      copier_formulaire)
    # ensure_ascii (par défaut) : l'identifiant accentué traverse la console Windows.
    print(json.dumps({"dossier": dossier, "port": port,
                      "utilisateur": test_integration.UTILISATEUR,
                      "mot_de_passe": test_integration.MOT_DE_PASSE}))


if __name__ == "__main__":
    main()
