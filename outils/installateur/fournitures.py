"""Les fournitures épinglées d'un poste nu : rapatriement et vérification (C3-T3d1).

Un poste nu n'a pas de Python. `preparer-poste.ps1` en pose un, embarqué, que cet outil a
rapatrié ET vérifié AVANT l'envoi du paquet : la fabrication a lieu sur le Mac de l'éditeur
et en intégration continue, JAMAIS au cabinet (aucun téléchargement n'y est admis). Au
cabinet, l'empreinte ne protège que de la corruption ; la confiance vient d'ici.

    python3 outils/installateur/fournitures.py rapatrier --vers <dossier>
    python3 outils/installateur/fournitures.py verifier  --dans <dossier>

Codes de sortie : 0 tout est présent et conforme ; 1 un téléchargement ou une empreinte
échoue, ou une fourniture manque ; 2 arguments invalides, dont un <dossier> situé dans le
dépôt (une fourniture n'a pas à y entrer : Git ne doit jamais la voir).

`epingles.json` est la SEULE source des versions, des adresses et des empreintes : cet
outil, la CI, le paquet et le PC la relisent. L'empreinte du Python est recopiée de la page
de publication de python.org, puis recoupée par un calcul sur le fichier téléchargé. Un
fichier n'est conservé que si son SHA-256 est l'épinglé ; un fichier déjà vérifié n'est
jamais réécrit.

Bibliothèque standard seule, Python 3.9 compris.
"""

import argparse
import hashlib
import json
import os
import re
import ssl
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request

DOSSIER_OUTIL = os.path.dirname(os.path.abspath(__file__))
RACINE_DEPOT = os.path.dirname(os.path.dirname(DOSSIER_OUTIL))
EPINGLES = os.path.join(DOSSIER_OUTIL, "epingles.json")

# Le seul schéma admis pour un téléchargement : le TLS d'`urllib` est vérifié par défaut.
# Un essai qui sert un fichier en local le dit explicitement, jamais la ligne de commande.
SCHEMAS_ADMIS = ("https",)
DELAI_TELECHARGEMENT = 60
# Un Python embarqué pèse ~12 Mio, une roue quelques Mio : au-delà, on ne sait plus ce
# qu'on lit, et on s'arrête sans rien garder.
TAILLE_MAXIMALE = 128 * 1024 * 1024
SOUS_DOSSIER_DES_ROUES = "roues"

_SHA256 = re.compile(r"[0-9a-f]{64}")
_NOM_DE_FICHIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]*")
_VERSION = re.compile(r"3\.[0-9]{1,2}\.[0-9]{1,3}")


class EpinglesInvalides(ValueError):
    """`epingles.json` n'a pas la forme attendue : on refuse, on ne devine pas."""


def _exiger(condition, message):
    # Jamais `assert` : il s'évaporerait sous `python -O`.
    if not condition:
        raise EpinglesInvalides(message)


def _verifier_une_entree(entree, nom, avec_pth, schemas):
    _exiger(isinstance(entree, dict), "%s : un objet est attendu" % nom)
    attendues = {"fichier", "url", "sha256"} | ({"version", "pth"} if avec_pth else set())
    _exiger(set(entree) == attendues, "%s : clés attendues %s" % (nom, sorted(attendues)))
    for cle in attendues:
        _exiger(isinstance(entree[cle], str) and entree[cle], "%s.%s : texte non vide" % (nom, cle))
    _exiger(_NOM_DE_FICHIER.fullmatch(entree["fichier"]) is not None
            and ".." not in entree["fichier"],
            "%s.fichier : un nom de fichier simple est attendu" % nom)
    _exiger(_SHA256.fullmatch(entree["sha256"]) is not None,
            "%s.sha256 : 64 chiffres hexadécimaux en minuscules attendus" % nom)
    adresse = urllib.parse.urlsplit(entree["url"])
    _exiger(adresse.scheme in schemas and adresse.netloc
            and not adresse.query and not adresse.fragment,
            "%s.url : une adresse %s sans paramètre est attendue" % (nom, "/".join(schemas)))
    _exiger(os.path.basename(adresse.path) == entree["fichier"],
            "%s.url : doit se terminer par le nom du fichier" % nom)
    if avec_pth:
        _exiger(_VERSION.fullmatch(entree["version"]) is not None,
                "%s.version : X.Y.Z attendu" % nom)
        # Le `._pth` porte le numéro court (python314._pth) : le dériver ici fait refuser une
        # épingle dont la version et le fichier de chemins ne sont plus ceux de la même série.
        court = "".join(entree["version"].split(".")[:2])
        _exiger(entree["pth"] == "python%s._pth" % court,
                "%s.pth : python%s._pth attendu pour la version %s"
                % (nom, court, entree["version"]))
        _exiger(entree["fichier"] == "python-%s-embed-amd64.zip" % entree["version"],
                "%s.fichier : python-%s-embed-amd64.zip attendu" % (nom, entree["version"]))


def valider_epingles(epingles, schemas=SCHEMAS_ADMIS):
    """Refuse (EpinglesInvalides) tout ce qui n'a pas la forme exacte du format."""
    _exiger(isinstance(epingles, dict) and set(epingles) == {"version", "python", "roues"},
            "clés attendues : version, python, roues")
    _exiger(epingles["version"] == 1 and not isinstance(epingles["version"], bool),
            "version du format : 1 attendu")
    _verifier_une_entree(epingles["python"], "python", True, schemas)
    _exiger(isinstance(epingles["roues"], list), "roues : une liste est attendue")
    noms = [epingles["python"]["fichier"]]
    for rang, roue in enumerate(epingles["roues"]):
        _verifier_une_entree(roue, "roues[%d]" % rang, False, schemas)
        noms.append(roue["fichier"])
    _exiger(len(set(n.lower() for n in noms)) == len(noms), "deux fournitures portent le même nom")
    return epingles


def lire_epingles(chemin=EPINGLES, schemas=SCHEMAS_ADMIS):
    try:
        with open(chemin, encoding="utf-8") as f:
            epingles = json.load(f)
    except (OSError, ValueError) as erreur:
        raise EpinglesInvalides("%s illisible (%s)" % (os.path.basename(chemin),
                                                       erreur.__class__.__name__))
    return valider_epingles(epingles, schemas)


def fournitures(epingles):
    """Les fournitures à tenir, dans l'ordre : (sous-dossier, entrée). Le Python à la
    racine du dossier, chaque roue sous `roues/`."""
    return [("", epingles["python"])] + [(SOUS_DOSSIER_DES_ROUES, r) for r in epingles["roues"]]


def sha256_du_fichier(chemin):
    condensat = hashlib.sha256()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(1024 * 1024), b""):
            condensat.update(bloc)
    return condensat.hexdigest()


def est_dans_le_depot(dossier, racine_depot=RACINE_DEPOT):
    """Le dossier est-il (ou serait-il) sous la racine du dépôt ? Liens résolus : un lien
    vers l'intérieur du dépôt compte comme l'intérieur."""
    reel = os.path.normcase(os.path.realpath(dossier))
    depot = os.path.normcase(os.path.realpath(racine_depot))
    try:
        return os.path.commonpath([reel, depot]) == depot
    except ValueError:
        # Deux lecteurs différents sous Windows : forcément dehors.
        return False


def telecharger(url, destination, schemas=SCHEMAS_ADMIS, ouvrir=None):
    """Écrit `url` dans `destination` (un fichier qu'on vient de créer). OSError sur tout
    échec : réseau, schéma refusé, taille dépassée."""
    if urllib.parse.urlsplit(url).scheme not in schemas:
        raise OSError("schéma refusé")
    ouvrir = ouvrir or urllib.request.urlopen
    total = 0
    try:
        with ouvrir(url, timeout=DELAI_TELECHARGEMENT) as reponse, \
                open(destination, "wb") as sortie:
            for bloc in iter(lambda: reponse.read(1024 * 1024), b""):
                total += len(bloc)
                if total > TAILLE_MAXIMALE:
                    raise OSError("fichier trop gros")
                sortie.write(bloc)
    except urllib.error.URLError as erreur:
        if isinstance(erreur.reason, ssl.SSLCertVerificationError):
            # La vérification reste ACTIVE : on dit seulement pourquoi elle échoue. Le Python
            # de python.org pour macOS n'a aucune autorité de confiance tant que son
            # « Install Certificates.command » n'a pas été lancé (relevé le 17 décembre 2026).
            raise OSError("certificat TLS non vérifiable par ce Python : sous macOS, lancer "
                          "« Install Certificates.command » (dossier Applications/Python 3.x) "
                          "ou utiliser /usr/bin/python3")
        raise


def rapatrier(dossier, epingles, ecrire=print, schemas=SCHEMAS_ADMIS, ouvrir=None):
    """Tient chaque fourniture dans `dossier`. Rend le nombre d'échecs. Un fichier déjà là
    ET conforme n'est jamais retouché ; un fichier non conforme n'est jamais gardé."""
    echecs = 0
    for sous, entree in fournitures(epingles):
        cible = os.path.join(dossier, sous, entree["fichier"]) if sous else \
            os.path.join(dossier, entree["fichier"])
        if os.path.isfile(cible) and sha256_du_fichier(cible) == entree["sha256"]:
            ecrire("Déjà vérifié : %s" % entree["fichier"])
            continue
        os.makedirs(os.path.dirname(cible), exist_ok=True)
        # Le temporaire naît à côté de sa destination : le renommage final ne traverse
        # aucun volume, donc ne s'interrompt jamais à moitié.
        descripteur, partiel = tempfile.mkstemp(prefix=".partiel-", dir=os.path.dirname(cible))
        os.close(descripteur)
        try:
            try:
                telecharger(entree["url"], partiel, schemas, ouvrir)
            except OSError as erreur:
                ecrire("ÉCHEC : %s non téléchargé (%s)." % (entree["fichier"], erreur))
                echecs += 1
                continue
            if sha256_du_fichier(partiel) != entree["sha256"]:
                ecrire("ÉCHEC : l'empreinte de %s n'est pas celle qui est épinglée ; "
                       "le fichier est écarté." % entree["fichier"])
                echecs += 1
                continue
            os.chmod(partiel, 0o644)
            os.replace(partiel, cible)
            ecrire("Rapatrié et vérifié : %s" % entree["fichier"])
        finally:
            if os.path.exists(partiel):
                os.remove(partiel)
    return echecs


def verifier(dossier, epingles, ecrire=print):
    """Recalcule tout. Rend le nombre de fournitures absentes ou non conformes."""
    manques = 0
    for sous, entree in fournitures(epingles):
        cible = os.path.join(dossier, sous, entree["fichier"]) if sous else \
            os.path.join(dossier, entree["fichier"])
        if not os.path.isfile(cible):
            ecrire("MANQUE : %s" % entree["fichier"])
            manques += 1
        elif sha256_du_fichier(cible) != entree["sha256"]:
            ecrire("EMPREINTE DIFFÉRENTE : %s" % entree["fichier"])
            manques += 1
        else:
            ecrire("Conforme : %s" % entree["fichier"])
    return manques


def main(argv=None, chemin_epingles=EPINGLES, racine_depot=RACINE_DEPOT,
         schemas=SCHEMAS_ADMIS, ouvrir=None):
    analyseur = argparse.ArgumentParser(
        prog="fournitures.py", description="Fournitures épinglées du poste nu.")
    commandes = analyseur.add_subparsers(dest="commande", required=True)
    commandes.add_parser("rapatrier", help="télécharge ce qui manque, vérifié").add_argument(
        "--vers", required=True, metavar="DOSSIER")
    commandes.add_parser("verifier", help="recalcule les empreintes").add_argument(
        "--dans", required=True, metavar="DOSSIER")
    arguments = analyseur.parse_args(argv)
    dossier = arguments.vers if arguments.commande == "rapatrier" else arguments.dans
    if est_dans_le_depot(dossier, racine_depot):
        print("REFUS : le dossier des fournitures ne peut pas être dans le dépôt Git.",
              file=sys.stderr)
        return 2
    try:
        epingles = lire_epingles(chemin_epingles, schemas)
    except EpinglesInvalides as erreur:
        print("ÉCHEC : epingles.json invalide : %s." % erreur)
        return 1
    if arguments.commande == "rapatrier":
        echecs = rapatrier(dossier, epingles, schemas=schemas, ouvrir=ouvrir)
    else:
        echecs = verifier(dossier, epingles)
    return 0 if echecs == 0 else 1


if __name__ == "__main__":
    for flux in (sys.stdout, sys.stderr):
        # Une console qui ne sait pas écrire un accent ne doit pas faire planter l'outil.
        if hasattr(flux, "reconfigure"):
            flux.reconfigure(errors="replace")
    sys.exit(main())
