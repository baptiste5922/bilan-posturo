#!/usr/bin/env python3
"""Fabrique le kit de répétition des mises à jour (essai sur un PC Windows de l'éditeur).

    python3 tests/repetition_maj/fabriquer_kit.py --vers <dossier hors du dépôt>

Écrit dans <dossier> :
  pc-windows/   à copier sur le PC d'essai : la version installée au cabinet pilote
                (SHA_PILOTE), l'outil et la liste de clés d'essai ;
  publier/      trois dossiers à mettre en ligne l'un après l'autre : une bonne version, une
                version cassée exprès, une seconde bonne version.

La clé d'essai est jetable : rangée hors du dépôt, effacée avant la fin. Si un paquet manque,
on refabrique tout le kit. Aucun rapport avec la vraie clé de publication.
"""

import argparse
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import zipfile

DOSSIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(DOSSIER), "recette"))
import fabriquer as recette  # noqa: E402

SHA_PILOTE = "19ee2fe94a24192a367e90617e2fd7e0899575cd"
NOM_CLE = "publication-2026-essai"
VERSIONS = (("1-bonne", "1.2.0"), ("2-cassee", "1.3.0"), ("3-demarrage", "1.4.0"))
PAGE_ABSENTE = b"<!doctype html><title>404</title><p>404</p>\n"


def copier_le_pilote(destination):
    """Les fichiers du commit du pilote, à l'octet, sans l'arbre de travail."""
    archive = destination + ".zip"
    subprocess.run(["git", "archive", "--format=zip", "-o", archive, SHA_PILOTE],
                   cwd=recette.RACINE_DEPOT, check=True, stdin=subprocess.DEVNULL)
    with zipfile.ZipFile(archive) as zf:
        zf.extractall(destination)
    os.remove(archive)


def controler(archive, cles, installee, attendu):
    """Juge un paquet avec le code du PILOTE, celui qui le recevra réellement."""
    resultat = subprocess.run(
        [sys.executable, "-B", "outils/signer-paquet.py", "verifier", "--cles", cles,
         "--version-installee", installee, "--client", recette.CLIENT, archive],
        cwd=controler.copie, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT)
    texte = resultat.stdout.decode("utf-8", "replace")
    if "PAQUET ACCEPTÉ %s" % attendu not in texte:
        raise recette.Echec("refusé par la version du pilote : %s" % texte)


def fabriquer(sortie):
    sortie = os.path.realpath(sortie)
    depot = os.path.realpath(recette.RACINE_DEPOT)
    if os.path.commonpath([sortie, depot]) == depot:
        raise recette.Echec("la sortie ne peut pas être dans le dépôt")
    if os.path.lexists(sortie):
        raise recette.Echec("la sortie existe déjà : %s" % sortie)
    travail = tempfile.mkdtemp(prefix="bilan-repetition-")
    try:
        cles = os.path.join(travail, "cles")
        os.mkdir(cles)
        cle = recette.generer_une_cle(cles, NOM_CLE)

        pilote = os.path.join(travail, "pilote")
        copier_le_pilote(pilote)
        controler.copie = pilote
        pc = os.path.join(sortie, "pc-windows")
        os.makedirs(pc)
        depart, _ = recette.faire_paquet(pilote)
        # Tel que livré : sans liste de clés. C'est l'outil qui la pose, comme il faudra la
        # poser une fois au cabinet.
        with zipfile.ZipFile(depart) as zf:
            if any(n.endswith("cles_publication.json") for n in zf.namelist()):
                raise recette.Echec("la version du pilote ne doit porter aucune clé")
        shutil.move(depart, os.path.join(pc, "version-du-pilote.zip"))
        liste = os.path.join(pc, "cles_publication.json")
        recette._ecrire(liste, cle[2])
        shutil.copy(os.path.join(DOSSIER, "repetition.py"), pc)
        with open(os.path.join(DOSSIER, "Repetition.cmd"), "rb") as f:
            commande = f.read().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        recette._ecrire(os.path.join(pc, "Repetition.cmd"), commande)

        copie = os.path.join(travail, "copie")
        recette.copier_le_depot(copie)
        recette._ecrire(os.path.join(copie, recette.CLES_INSTALLEES), cle[2])
        chemin_serveur = os.path.join(copie, "serveur", "serveur.py")
        sain = recette._lire(chemin_serveur)
        canal = secrets.token_hex(16)
        for nom, version in VERSIONS:
            dossier = os.path.join(sortie, "publier", nom)
            cible = os.path.join(dossier, canal)
            os.makedirs(cible)
            recette._ecrire(chemin_serveur,
                            recette.SERVEUR_DEFECTUEUX if nom == "2-cassee" else sain)
            recette.publier(copie, cible, "stable", version, cle, "1.1.0")
            recette._ecrire(os.path.join(dossier, "404.html"), PAGE_ABSENTE)
            controler(os.path.join(cible, "stable.zip"), liste, "1.1.0", version)
        # Le chemin à coller derrière l'adresse du site : hors du dépôt, avec les paquets.
        recette._ecrire(os.path.join(sortie, "publier", "chemin.txt"),
                        ("/%s/stable.zip\n" % canal).encode("ascii"))
    finally:
        shutil.rmtree(travail)
    for chemin, _, noms in os.walk(sortie):
        for nom in noms:
            if nom.endswith((".pem", ".key", ".log")) or nom == "config.json":
                raise recette.Echec("fichier interdit dans le kit : %s" % nom)
    return sortie


if __name__ == "__main__":
    analyseur = argparse.ArgumentParser(description="Kit de répétition des mises à jour.")
    analyseur.add_argument("--vers", required=True)
    try:
        dossier = fabriquer(analyseur.parse_args().vers)
    except recette.Echec as erreur:
        sys.exit("ÉCHEC : %s" % erreur)
    print("Kit écrit : %s" % json.dumps(sorted(os.listdir(dossier))))
