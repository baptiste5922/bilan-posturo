#!/usr/bin/env python3
"""Fabrique les paquets de la recette du parc (C7-T4) : ceux qu'un client recevrait.

    python3 tests/recette/fabriquer.py --vers <dossier> [--mutation Xn]
    python3 tests/recette/fabriquer.py --inventaire <dossier>

La première forme écrit dans `<dossier>/aucune` (ou `<dossier>/mutation-Xn`) l'archive
« poste nu » de la version du dépôt, fabriquée par `outils/faire-paquet.sh`, et
`recette.json`. La seconde juge un artefact entier, avant son dépôt ou après son
téléchargement : la liste fermée, et aucune clé ni configuration ni journal, archives
ouvertes comprises. Le dépôt est public, son artefact se télécharge.

Rien n'est écrit dans le dépôt : tout se passe sur une copie jetable des fichiers SUIVIS
(`git ls-files -z`, jamais par copie d'arborescence : la racine du dépôt porte les données
réelles d'un cabinet), avec une identité manifestement fausse.

Avec `--mutation`, un défaut volontaire est posé dans la copie avant la fabrication : la
recette doit alors rougir sur SON constat (contrat C7-T4, « Mises en échec »).
"""

import argparse
import collections
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

DOSSIER = os.path.dirname(os.path.abspath(__file__))
RACINE_DEPOT = os.path.dirname(os.path.dirname(DOSSIER))

CLIENT = "cabinet-01"
NOM_RECETTE = "recette.json"
SANS_MUTATION = "aucune"
FORME_POSTE_NU = re.compile(
    r"BilanPosturo-poste-nu-%s-[0-9]{4}-[0-9]{2}-[0-9]{2}\.zip" % CLIENT)
SUFFIXES_INTERDITS = (".pem", ".key", ".log", ".pfx", ".p12")
NOMS_INTERDITS = ("config.json",)
ARCHIVES_A_OUVRIR = (".zip", ".whl")

# Chaque mutation remplace une ancre présente EXACTEMENT une fois dans le fichier, et ne
# doit faire rougir que le constat nommé. Les ancres tiennent sur une ligne : les scripts
# sont en CRLF dans certains arbres, et faire-paquet.sh les y remet de toute façon.
Mutation = collections.namedtuple("Mutation", "constat fichier ancre remplacement")

MUTATIONS = collections.OrderedDict((
    # L'installation échoue avant le démarrage du serveur.
    ("X1", Mutation(
        "I1", "installer-demarrage.ps1",
        b"# --- Demarrage immediat",
        b'throw "mutation X1"\n# --- Demarrage immediat')),
    # La tâche de mise à jour porte un autre nom : l'installateur rend 0 quand même.
    ("X2", Mutation(
        "I2", "installer-demarrage.ps1",
        b"Register-ScheduledTask -TaskName $NOM_TACHE_MAJ",
        b'Register-ScheduledTask -TaskName "$NOM_TACHE_MAJ-X2"')),
    # Le désinstallateur emporte les bilans avant d'annoncer sa réussite.
    ("X6", Mutation(
        "Z3", "desinstaller-poste.ps1",
        b'Write-Host "Desinstallation terminee."',
        b'Remove-Item -LiteralPath (Join-Path $racine "bilans") -Recurse -Force\n'
        b'            Write-Host "Desinstallation terminee."')),
))


class Echec(Exception):
    """La fabrication refuse : le message dit pourquoi."""


def nom_de_variante(mutation):
    return SANS_MUTATION if mutation is None else "mutation-%s" % mutation


def muter(octets, mutation):
    """Les octets mutés. L'ancre doit être présente une fois : une mutation devenue sans
    effet ferait une mise en échec qui ne prouve rien."""
    nombre = octets.count(mutation.ancre)
    if nombre != 1:
        raise Echec("ancre trouvée %d fois dans %s : %r"
                    % (nombre, mutation.fichier, mutation.ancre))
    return octets.replace(mutation.ancre, mutation.remplacement)


def _lire(chemin):
    with open(chemin, "rb") as f:
        return f.read()


def _ecrire(chemin, octets):
    with open(chemin, "wb") as f:
        f.write(octets)


def copier_le_depot(destination):
    """Les fichiers suivis par Git, tels qu'ils sont dans l'arbre de travail."""
    liste = subprocess.run(["git", "ls-files", "-z"], cwd=RACINE_DEPOT,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if liste.returncode != 0:
        raise Echec("git ls-files a échoué")
    relatifs = [os.fsdecode(b) for b in liste.stdout.split(b"\0") if b]
    if not relatifs:
        raise Echec("aucun fichier suivi : rien à copier")
    for relatif in relatifs:
        cible = os.path.join(destination, *relatif.split("/"))
        os.makedirs(os.path.dirname(cible), exist_ok=True)
        shutil.copy(os.path.join(RACINE_DEPOT, *relatif.split("/")), cible)


def identite_fictive():
    """L'identité de la recette : les clés viennent du serveur, les valeurs sont
    manifestement fausses. Sans logo."""
    dossier = os.path.join(RACINE_DEPOT, "serveur")
    if dossier not in sys.path:
        sys.path.insert(0, dossier)
    import serveur
    identite = collections.OrderedDict(
        (cle, "Recette fictive (%s)" % cle) for cle in serveur.CLES_CABINET)
    identite["logo"] = ""
    identite["convention_nommage"] = serveur.CONFIG_DEFAUT["cabinet"]["convention_nommage"]
    return identite


def ecrire_l_atelier(dossier):
    os.makedirs(dossier)
    _ecrire(os.path.join(dossier, "identite-cabinet.json"),
            json.dumps(identite_fictive(), indent=2, ensure_ascii=False).encode("utf-8"))


def faire_paquet(copie, *options):
    """Lance `outils/faire-paquet.sh` dans la copie ; rend (archive standard, archive
    « poste nu » ou None)."""
    resultat = subprocess.run(
        ["sh", "outils/faire-paquet.sh", CLIENT] + list(options), cwd=copie,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if resultat.returncode != 0:
        raise Echec("faire-paquet.sh a échoué (code %d) :\n%s"
                    % (resultat.returncode, resultat.stdout.decode("utf-8", "replace")))
    standards, postes_nus = [], []
    for nom in os.listdir(copie):
        if FORME_POSTE_NU.fullmatch(nom):
            postes_nus.append(os.path.join(copie, nom))
        elif re.fullmatch(r"BilanPosturo-[0-9]{4}-[0-9]{2}-[0-9]{2}\.zip", nom):
            standards.append(os.path.join(copie, nom))
    if len(standards) != 1 or len(postes_nus) != (1 if options else 0):
        raise Echec("archives inattendues : %d standard, %d poste nu"
                    % (len(standards), len(postes_nus)))
    return standards[0], postes_nus[0] if postes_nus else None


def version_du_depot(racine):
    return json.loads(_lire(os.path.join(racine, "formulaire", "version.json"))
                      .decode("utf-8"))["version"]


def fabriquer(racine_de_sortie, mutation=None, avant_fabrication=None):
    """Écrit la variante sous `racine_de_sortie` et rend son dossier.

    `avant_fabrication(copie)` : réservé aux tests, qui remplacent les fournitures
    épinglées par des faux et ne téléchargent rien."""
    if mutation is not None and mutation not in MUTATIONS:
        raise Echec("mutation inconnue : %s" % mutation)
    sortie = os.path.join(os.path.realpath(racine_de_sortie), nom_de_variante(mutation))
    if os.path.commonpath([sortie, os.path.realpath(RACINE_DEPOT)]) \
            == os.path.realpath(RACINE_DEPOT):
        raise Echec("la sortie ne peut pas être dans le dépôt")
    if os.path.lexists(sortie):
        raise Echec("la sortie existe déjà : %s" % sortie)
    travail = tempfile.mkdtemp(prefix="bilan-recette-")
    try:
        copie = os.path.join(travail, "copie")
        atelier = os.path.join(travail, "atelier")
        copier_le_depot(copie)
        if mutation is not None:
            visee = MUTATIONS[mutation]
            chemin = os.path.join(copie, *visee.fichier.split("/"))
            _ecrire(chemin, muter(_lire(chemin), visee))
        ecrire_l_atelier(atelier)
        if avant_fabrication is not None:
            avant_fabrication(copie)
        _, poste_nu = faire_paquet(copie, "--poste-nu", "--atelier", atelier)
        os.makedirs(sortie)
        shutil.move(poste_nu, sortie)
        recette = collections.OrderedDict((
            ("mutation", mutation),
            ("constat", None if mutation is None else MUTATIONS[mutation].constat),
            ("version", version_du_depot(copie)),
            ("poste_nu", os.path.basename(poste_nu))))
        _ecrire(os.path.join(sortie, NOM_RECETTE),
                (json.dumps(recette, indent=2) + "\n").encode("utf-8"))
    finally:
        shutil.rmtree(travail, ignore_errors=True)
    defauts = defauts_d_inventaire(sortie)
    if defauts:
        raise Echec("inventaire refusé : %s" % " ; ".join(defauts))
    return sortie


# --------------------------------------------------------------------------
# Inventaire
# --------------------------------------------------------------------------

def est_interdit(nom):
    base = nom.rstrip("/").rsplit("/", 1)[-1].lower()
    return base in NOMS_INTERDITS or base.endswith(SUFFIXES_INTERDITS)


def noms_dans_une_archive(source, prefixe):
    """Tous les noms d'une archive, celles qu'elle contient ouvertes à leur tour."""
    with zipfile.ZipFile(source) as archive:
        for info in archive.infolist():
            nom = "%s!%s" % (prefixe, info.filename)
            yield nom
            if info.filename.lower().endswith(ARCHIVES_A_OUVRIR):
                for interne in noms_dans_une_archive(io.BytesIO(archive.read(info)), nom):
                    yield interne


def defauts_d_inventaire(dossier):
    """Les écarts d'une variante à la liste fermée ; vide si tout va bien."""
    try:
        recette = json.loads(_lire(os.path.join(dossier, NOM_RECETTE)).decode("utf-8"))
        poste_nu = recette["poste_nu"]
    except (OSError, ValueError, KeyError, TypeError):
        return ["%s absent ou illisible" % NOM_RECETTE]
    if not isinstance(poste_nu, str) or FORME_POSTE_NU.fullmatch(poste_nu) is None:
        return ["nom d'archive inattendu dans %s" % NOM_RECETTE]
    attendus = {NOM_RECETTE, poste_nu}
    presents = set()
    for chemin, dossiers, fichiers in os.walk(dossier):
        for nom in fichiers + [d for d in dossiers
                               if os.path.islink(os.path.join(chemin, d))]:
            presents.add(os.path.relpath(os.path.join(chemin, nom), dossier)
                         .replace(os.sep, "/"))
    defauts = ["fichier en trop : %s" % n for n in sorted(presents - attendus)]
    defauts += ["fichier absent : %s" % n for n in sorted(attendus - presents)]
    for relatif in sorted(presents):
        noms = [relatif]
        if relatif.lower().endswith(ARCHIVES_A_OUVRIR):
            try:
                noms += noms_dans_une_archive(os.path.join(dossier, relatif), relatif)
            except (OSError, zipfile.BadZipFile):
                defauts.append("archive illisible : %s" % relatif)
        defauts += ["nom interdit : %s" % n for n in noms
                    if est_interdit(n.rsplit("!", 1)[-1])]
    return defauts


def defauts_de_l_artefact(racine):
    """Un artefact ne contient que des dossiers de variantes, chacun conforme."""
    try:
        entrees = sorted(os.listdir(racine))
    except OSError:
        return ["artefact illisible : %s" % racine]
    if not entrees:
        return ["artefact vide"]
    admis = {nom_de_variante(None)} | {nom_de_variante(m) for m in MUTATIONS}
    defauts = []
    for entree in entrees:
        chemin = os.path.join(racine, entree)
        if entree not in admis or not os.path.isdir(chemin) or os.path.islink(chemin):
            defauts.append("entrée inattendue dans l'artefact : %s" % entree)
            continue
        defauts += ["%s : %s" % (entree, d) for d in defauts_d_inventaire(chemin)]
    return defauts


def main(argv=None):
    analyseur = argparse.ArgumentParser(
        prog="fabriquer.py", description="Paquets de la recette du parc (C7-T4).")
    choix = analyseur.add_mutually_exclusive_group(required=True)
    choix.add_argument("--vers", metavar="DOSSIER", help="fabrique une variante sous DOSSIER")
    choix.add_argument("--inventaire", metavar="DOSSIER", help="juge un artefact entier")
    analyseur.add_argument("--mutation", default=SANS_MUTATION,
                           choices=[SANS_MUTATION] + list(MUTATIONS))
    arguments = analyseur.parse_args(argv)
    if arguments.inventaire is not None:
        defauts = defauts_de_l_artefact(arguments.inventaire)
        for defaut in defauts:
            print("ÉCHEC : %s" % defaut)
        if not defauts:
            print("Inventaire conforme : %s" % ", ".join(sorted(os.listdir(arguments.inventaire))))
        return 1 if defauts else 0
    mutation = None if arguments.mutation == SANS_MUTATION else arguments.mutation
    try:
        sortie = fabriquer(arguments.vers, mutation)
    except Echec as erreur:
        print("ÉCHEC : %s" % erreur)
        return 1
    for nom in sorted(os.listdir(sortie)):
        print("Fabriqué : %s/%s (%d octets)"
              % (os.path.basename(sortie), nom, os.path.getsize(os.path.join(sortie, nom))))
    return 0


if __name__ == "__main__":
    for flux in (sys.stdout, sys.stderr):
        if hasattr(flux, "reconfigure"):
            flux.reconfigure(errors="replace")
    sys.exit(main())
