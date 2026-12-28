#!/usr/bin/env python3
"""Fabrique les paquets de la recette du parc (C7-T4) : ceux qu'un client recevrait.

    python3 tests/recette/fabriquer.py --vers <dossier> [--mutation Xn]
    python3 tests/recette/fabriquer.py --inventaire <dossier>

La première forme écrit dans `<dossier>/aucune` (ou `<dossier>/mutation-Xn`) l'archive
« poste nu » de la version N du dépôt (N est lue dans `formulaire/version.json`), trois
paquets de mise à jour signés, et `recette.json` :

  bonne        N+1 : une ligne de plus dans la documentation ;
  etrangere    N+2 : signée par une clé que le cabinet ne connaît pas ;
  defectueuse  N+3 : un serveur qui sort aussitôt, et un fichier nouveau.

La seconde forme juge un artefact entier, avant son dépôt ou après son téléchargement : la
liste fermée, et aucune clé ni configuration ni journal, archives ouvertes comprises. Le
dépôt est public, son artefact se télécharge.

Les deux clés de publication sont jetables, rangées hors du dépôt et de la copie, et
effacées avant la fin ; la signature est faite par le `outils/signer-paquet.py` du DÉPÔT,
jamais par celui d'une copie mutée. Elle exige `cryptography`.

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
import secrets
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
# Les trois paquets de mise à jour, et l'écart de version mineure de chacun.
PUBLICATIONS = collections.OrderedDict((("bonne", 1), ("etrangere", 2), ("defectueuse", 3)))
SUFFIXES_D_UN_PAQUET_SIGNE = ("", ".manifeste.json", ".manifeste.sig")
CLE_DE_CONFIANCE = "publication-2026-recette"
CLE_ETRANGERE = "publication-2026-etrangere"
CLES_INSTALLEES = os.path.join("serveur", "cles_publication.json")
SERVEUR_DEFECTUEUX = b"import sys\nsys.exit(1)\n"
FICHIER_TEMOIN = "formulaire/temoin-recette.txt"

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
    # Une signature étrangère n'est plus refusée.
    ("X3", Mutation(
        "S1", "serveur/paquet_signe.py",
        b"    if not any(signature_ed25519.verifier(cle, octets, signature) for cle in cles):",
        b"    if False:  # mutation X3")),
    # Le retour arrière ne remet plus les fichiers d'avant.
    ("X4", Mutation(
        "R2", "serveur/maj.py",
        b'    poser_fichiers(racine, sauvegarde, inventaire["presents"], "SAUVEGARDE_ALTEREE")',
        b"    pass  # mutation X4")),
    # La mise à jour emporte les bilans.
    ("X5", Mutation(
        "U4", "serveur/maj.py",
        b'        ecrire_etat(racine, etape="verification")',
        b'        shutil.rmtree(os.path.join(racine, "bilans"), ignore_errors=True)\n'
        b'        ecrire_etat(racine, etape="verification")')),
    # Le désinstallateur emporte les bilans avant d'annoncer sa réussite.
    ("X6", Mutation(
        "Z3", "desinstaller-poste.ps1",
        b'Write-Host "Desinstallation terminee."',
        b'Remove-Item -LiteralPath (Join-Path $racine "bilans") -Recurse -Force\n'
        b'            Write-Host "Desinstallation terminee."')),
    # Une version en attente n'est jamais appliquée.
    ("X7", Mutation(
        "U1", "serveur/maj.py",
        b'        if etat["attente"] is None:',
        b"        if True:  # mutation X7")),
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
    # Le paquet porte le schéma de son client, posé dans l'atelier (C9-T4).
    shutil.copy(os.path.join(RACINE_DEPOT, "clients", CLIENT, "schema.json"),
                os.path.join(dossier, "schema.json"))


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


def version_suivante(version, ecart):
    """La version mineure située `ecart` crans plus loin."""
    majeur, mineur, _ = version.split(".")
    return "%s.%d.0" % (majeur, int(mineur) + ecart)


def signer_paquet(*arguments, entree):
    """Une commande de l'outil de signature du DÉPÔT ; rend sa sortie standard."""
    resultat = subprocess.run(
        [sys.executable, "-B", os.path.join(RACINE_DEPOT, "outils", "signer-paquet.py")]
        + list(arguments), input=entree.encode("utf-8") + b"\n",
        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if resultat.returncode != 0:
        raise Echec("signer-paquet.py %s a échoué (code %d) :\n%s"
                    % (arguments[0], resultat.returncode,
                       resultat.stderr.decode("utf-8", "replace")))
    return resultat.stdout


def generer_une_cle(dossier, nom):
    """(fichier de la clé privée, phrase, contenu d'un cles_publication.json)."""
    phrase = secrets.token_hex(24)
    liste = signer_paquet("generer-cle", "--dossier", dossier, "--nom", nom,
                          "--phrase-stdin", entree=phrase)
    return os.path.join(dossier, nom + "-privee.pem"), phrase, liste


def publier(copie, sortie, nom, version, cle, minimale):
    """Fabrique le paquet standard de la copie, sous ce numéro, et le signe."""
    _ecrire(os.path.join(copie, "formulaire", "version.json"),
            (json.dumps({"version": version}, indent=2) + "\n").encode("utf-8"))
    standard, _ = faire_paquet(copie)
    archive = os.path.join(sortie, nom + ".zip")
    shutil.move(standard, archive)
    fichier, phrase, _ = cle
    signer_paquet("signer", "--cle", fichier, "--client", CLIENT,
                  "--version-minimale", minimale, "--phrase-stdin", archive, entree=phrase)


def publier_les_mises_a_jour(copie, sortie, version, confiance, etrangere):
    """Les trois paquets de mise à jour. Rend {nom: version}."""
    versions = collections.OrderedDict(
        (nom, version_suivante(version, ecart)) for nom, ecart in PUBLICATIONS.items())
    installees = os.path.join(copie, CLES_INSTALLEES)

    with open(os.path.join(copie, "docs", "Mode_emploi.md"), "ab") as f:
        f.write("\nLigne de la recette du parc.\n".encode("utf-8"))
    publier(copie, sortie, "bonne", versions["bonne"], confiance, version)

    # Le paquet d'un tiers porte sa propre liste de clés : l'outil de signature l'exige,
    # et le cabinet ne doit juger qu'avec les siennes.
    _ecrire(installees, etrangere[2])
    publier(copie, sortie, "etrangere", versions["etrangere"], etrangere, version)
    _ecrire(installees, confiance[2])

    _ecrire(os.path.join(copie, "serveur", "serveur.py"), SERVEUR_DEFECTUEUX)
    _ecrire(os.path.join(copie, *FICHIER_TEMOIN.split("/")), b"temoin de la recette\n")
    publier(copie, sortie, "defectueuse", versions["defectueuse"], confiance, version)
    return versions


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
        cles = os.path.join(travail, "cles")
        copier_le_depot(copie)
        if mutation is not None:
            visee = MUTATIONS[mutation]
            chemin = os.path.join(copie, *visee.fichier.split("/"))
            _ecrire(chemin, muter(_lire(chemin), visee))
        os.mkdir(cles)
        confiance = generer_une_cle(cles, CLE_DE_CONFIANCE)
        etrangere = generer_une_cle(cles, CLE_ETRANGERE)
        # La liste de confiance d'essai entre dans la COPIE avant l'archive de N : c'est
        # elle qui jugera les mises à jour. Elle n'entre jamais dans le dépôt.
        _ecrire(os.path.join(copie, CLES_INSTALLEES), confiance[2])
        ecrire_l_atelier(atelier)
        if avant_fabrication is not None:
            avant_fabrication(copie)
        _, poste_nu = faire_paquet(copie, "--poste-nu", "--atelier", atelier)
        os.makedirs(sortie)
        shutil.move(poste_nu, sortie)
        # L'archive standard de N, fabriquée au passage, ne sert à rien ici.
        for nom in os.listdir(copie):
            if nom.endswith(".zip"):
                os.remove(os.path.join(copie, nom))
        version = version_du_depot(copie)
        versions = publier_les_mises_a_jour(copie, sortie, version, confiance, etrangere)
        recette = collections.OrderedDict((
            ("mutation", mutation),
            ("constat", None if mutation is None else MUTATIONS[mutation].constat),
            ("version", version),
            ("versions", versions),
            ("poste_nu", os.path.basename(poste_nu))))
        _ecrire(os.path.join(sortie, NOM_RECETTE),
                (json.dumps(recette, indent=2) + "\n").encode("utf-8"))
    finally:
        # Les clés privées ne survivent pas à la fabrication, même en échec.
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
    # La liste vient des constantes, jamais de recette.json : un fichier de plus ne
    # s'autorise pas lui-même.
    attendus = {NOM_RECETTE, poste_nu} | {
        nom + ".zip" + suffixe
        for nom in PUBLICATIONS for suffixe in SUFFIXES_D_UN_PAQUET_SIGNE}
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
