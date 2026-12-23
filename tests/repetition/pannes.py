"""Les pannes du jour J, et la variante B, avec les blocs de la fiche (C1-T4b).

    pilote.exe pannes.py --scenario pannes
    pilote.exe pannes.py --scenario variante-b

Chaque panne demande la même chose : la fiche arrête-t-elle au bon endroit, avec un
message qu'on comprend au téléphone ?
"""

import argparse
import io
import os
import re
import shutil
import subprocess
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import consoles  # noqa: E402
import fiche  # noqa: E402
import jour_j as j  # noqa: E402

R, dire = j.R, j.dire
# Un Python d'août 3.13 : la mise à niveau d'un 3.14 de profil est jugée ailleurs (§3).
AOUT_PYTHON = "3.13.17"


def python_en_silence(seance):
    """Les écrans de l'installeur sont jugés par le scénario nominal."""
    destination = os.path.join(j.REP, "python-3.14.11-amd64.exe")
    j.telecharger("https://www.python.org/ftp/python/3.14.11/python-3.14.11-amd64.exe", destination)
    subprocess.run([destination, "/quiet", "InstallAllUsers=1", "PrependPath=1", "Include_test=0"],
                   capture_output=True, stdin=subprocess.DEVNULL, timeout=900)
    R.juger("prép", "Python 3.14.11 pour tous, en silence", "présent", "présent",
            os.path.exists(r"C:\Program Files\Python314\pythonw.exe"))


def archive_alteree(seance):
    c = seance.ordinaire
    cible = os.path.join(j.TELECH, seance.nom_paquet + ".zip")
    octets = bytearray(io.open(seance.paquet, "rb").read())
    octets[len(octets) // 2] ^= 0xFF
    with open(cible, "wb") as f:
        f.write(octets)
    e, _, _, d = seance.jouer("4 (altérée)", c, seance.bloc("4"))
    extrait = os.path.join(j.TELECH, seance.nom_paquet + "-extrait")
    R.juger("panne", "archive altérée : le §4 s'arrête avant d'extraire", "False, rien d'extrait",
            "False affiché : {} ; extraction faite : {}".format(
                bool(re.search(r"^False\s*$", e, re.M)), os.path.exists(extrait)),
            bool(re.search(r"^False\s*$", e, re.M)) and not os.path.exists(extrait), d)
    # La suite que dit la fiche : « False : retélécharger ».
    seance.poser_l_archive()
    e, _, _, d = seance.jouer("4 (retéléchargée)", c, seance.bloc("4"))
    ok = re.search(r"^True\s*$", e, re.M) is not None and "CategoryInfo" not in e
    R.juger("panne", "archive retéléchargée après un False : le §4 rejoué passe", "True, sans erreur",
            "conforme" if ok else "erreurs (le dossier d'extraction précédent est resté)", ok, d)
    shutil.rmtree(extrait, ignore_errors=True)
    seance.jouer("4", c, seance.bloc("4"), montrer=False)


def ancien_serveur_oublie(seance):
    """Le §5.1 est sauté par mégarde : le serveur d'août tient toujours le port."""
    c = seance.ordinaire
    e, _, _, d = seance.jouer("5.1 (serveur en marche)", c, seance.bloc("5.1"))
    R.juger("panne", "ancien serveur encore en marche : le §5.1 le montre", "une ligne Listen",
            "montré" if "Listen" in e else "muet", "Listen" in e, d)


def sauvegarde_incomplete(seance):
    a = seance.admin
    seance.jouer("5.2", a, seance.bloc("5.2"), montrer=False)
    sauvegarde = r"C:\BilanPosturo-sauvegarde-d43350a-{}".format(seance.jour)
    bilans = os.path.join(sauvegarde, "bilans")
    victime = os.path.join(bilans, sorted(os.listdir(bilans))[0])
    contenu = io.open(victime, "rb").read()
    os.remove(victime)
    e, _, _, d = seance.jouer("5.3 (incomplète)", a, seance.bloc("5.3"))
    nombres = re.findall(r"^(\d+)\s*$", e, re.M)
    R.juger("panne", "sauvegarde à laquelle manque un bilan : le §5.3 la montre", "deux nombres différents",
            nombres, len(nombres) == 2 and nombres[0] != nombres[1], d)
    with open(victime, "wb") as f:
        f.write(contenu[:len(contenu) // 2])
    e, _, _, d = seance.jouer("5.3 (tronquée)", a, seance.bloc("5.3"))
    nombres = re.findall(r"^(\d+)\s*$", e, re.M)
    vu = len(nombres) == 2 and nombres[0] == nombres[1] and "SideIndicator" not in e
    R.juger("panne", "sauvegarde au bilan tronqué : le §5.3 la montre", "un écart",
            "rien (comptes égaux, cinq fichiers seuls comparés)" if vu else "un écart", not vu, d)
    with open(victime, "wb") as f:
        f.write(contenu)


def pose_interrompue(seance):
    """Robocopy coupé en route : la racine porte du neuf et de l'ancien. On reproduit
    l'état en remettant l'ancienne feuille de style et en retirant le dernier module."""
    a = seance.admin
    seance.jouer("6.1", a, seance.bloc("6.1", 0), montrer=False)
    style = os.path.join(j.RACINE, "formulaire", "style.css")
    ancien = subprocess.run([j.GIT, "show", j.AOUT + ":formulaire/style.css"], capture_output=True,
                            stdin=subprocess.DEVNULL, check=True).stdout
    with open(style, "wb") as f:
        f.write(ancien)
    os.remove(os.path.join(j.RACINE, "serveur", "signature_ed25519.py"))
    e, _, _, d = seance.jouer("6.1 (interrompue)", seance.ordinaire, seance.bloc("6.1", 1))
    muet = len(re.findall(r"^False\s*$", e, re.M)) == 0 and "SideIndicator" not in e \
        and len(re.findall(r"^True\s*$", e, re.M)) == 6 and not re.search(r"^MANQUE", e, re.M)
    R.juger("panne", "pose incomplète (un module absent, une feuille d'août) : le contrôle de pose "
            "la montre", "un écart", "rien : contrôle conforme" if muet else "un écart", not muet, d)
    seance.jouer("6.1", a, seance.bloc("6.1", 0), montrer=False)


def port_tenu_a_l_installation(seance):
    c, a = seance.ordinaire, seance.admin
    R.juger("panne", "avant le §8.1, le port tenu par l'ancien serveur", "une écoute", j.ecouteurs(),
            bool(j.ecouteurs()))
    depart = len(c.lignes()) - 1
    c.taper(seance.bloc("8.1") + "\n")
    try:
        c.attendre(r"Ctrl\+C pour arr|Appuyez sur une touche", 40, depart)
    except TimeoutError:
        pass
    ecran = "\n".join(c.lignes()[depart:])
    dire(ecran)
    R.juger("panne", "ancien serveur oublié : le §8.1 refuse le port", "« Port 8000 indisponible »",
            "refus" if "Port 8000 indisponible" in ecran else
            ("serveur démarré malgré l'ancien" if "Ctrl+C pour arr" in ecran else "autre"),
            "Port 8000 indisponible" in ecran)
    if "Ctrl+C pour arr" in ecran:
        R.noter("Deux serveurs : localhost répond « {} », l'adresse du PC « {} » ; écoutes {}".format(
            j.qui_repond("localhost"), j.qui_repond(seance.adresse), j.ecouteurs()))
        j.arreter_en_console(c, depart, ecran)
    else:
        c.taper("\n")
        time.sleep(2)
        c.executer("")
    e, code, _, d = seance.jouer("8.2 (port tenu)", a, seance.bloc("8.2"), delai=240)
    R.juger("panne", "ancien serveur oublié : -Verifier refuse", "« REFUS : Le port 8000 est tenu »",
            "refus" if "est tenu" in e else "code {}".format(code), "Le port 8000 est tenu" in e, d)


def retour_colle_au_mauvais_moment(seance):
    """§12.3 : « robocopy ne peut jamais écrire dans une installation encore en place »."""
    a = seance.admin
    config = os.path.join(j.RACINE, "config.json")
    avant = j.sha256(config)
    fenetre = consoles.Console("fenêtre oubliée", admin=False, dossier=j.RACINE)
    e, _, _, d = seance.jouer("12.3 (fenêtre ouverte)", a, seance.bloc("12.3", 0), delai=300)
    annonce = re.search(r"^Paquet 1 terminé", e, re.M) is not None
    R.juger("panne", "paquet 1 avec une fenêtre ouverte dans le dossier : il s'arrête",
            "erreur, et PAS « Paquet 1 terminé »",
            "« Paquet 1 terminé » affiché : {} ; dossier encore là : {}".format(
                annonce, os.path.exists(j.RACINE)), not annonce and os.path.exists(j.RACINE), d)
    fenetre.fermer()
    if not os.path.exists(j.RACINE):
        R.noter("Le dossier a été renommé malgré la fenêtre : la panne n'a pas pu être posée.")
        return
    # La tâche a été retirée : ce qui suit juge le paquet 2 collé quand même.
    e, _, _, d = seance.jouer("12.3 (paquet 2 sur installation en place)", a, seance.bloc("12.3", 1),
                              delai=300)
    ecrase = j.sha256(config) != avant
    R.juger("panne", "paquet 2 collé alors que l'installation neuve est en place : il n'écrit rien",
            "config.json inchangé", "config.json ÉCRASÉ par celui de la sauvegarde" if ecrase
            else "inchangé", not ecrase, d)


def scenario_pannes(blocs, paquets):
    serveur, ancien, adresse = j.installer_aout(paquets["aout"], AOUT_PYTHON)
    seance = j.Seance(blocs, paquets["candidat"], ancien, adresse)
    python_en_silence(seance)
    seance.console(False)
    seance.console(True)
    R.adapter("Pannes : Python installé en silence ; les écrans sont jugés par le nominal.")
    archive_alteree(seance)
    ancien_serveur_oublie(seance)
    sauvegarde_incomplete(seance)
    pose_interrompue(seance)
    seance.configuration()
    port_tenu_a_l_installation(seance)
    serveur.fermer()
    seance.controle_a_sec()
    seance.installation()
    retour_colle_au_mauvais_moment(seance)


def scenario_variante_b(blocs, paquets):
    ancienne = os.path.join(j.PROFIL, "Documents", "BilanPosturo")
    serveur, ancien, adresse = j.installer_aout(paquets["aout"], AOUT_PYTHON, racine=ancienne)
    avant = j.empreintes(os.path.join(ancienne, "bilans"))
    fige = j.empreintes(ancienne)
    seance = j.Seance(blocs, paquets["candidat"], ancien, adresse, ancienne=ancienne)
    python_en_silence(seance)
    c = seance.console(False)
    e, _, _, d = seance.jouer("1.4", c, seance.bloc("1.4"))
    R.juger("1.4", "installation sous le profil retrouvée", ancienne,
            "vue" if ancienne in e else "non vue", ancienne in e, d)
    seance.archive()
    serveur.fermer()
    seance.jouer("5.1", c, seance.bloc("5.1"))
    # La fiche enchaîne §5 puis §6.2 ; au §5 la racine du bloc est encore l'ancienne.
    seance.racine_du_bloc = ancienne
    c.fermer()
    c = seance.console(False)
    seance.copie("5.2", seance.bloc("5.2"), "sauvegarde (variante B)")
    e, _, _, d = seance.jouer("5.3", c, seance.bloc("5.3"))
    nombres = re.findall(r"^(\d+)\s*$", e, re.M)
    R.juger("5.3", "comptes et empreintes", "égaux, muet", nombres,
            len(nombres) == 2 and nombres[0] == nombres[1] and "SideIndicator" not in e, d)
    seance.racine_du_bloc = None
    c.fermer()
    c = seance.console(False)
    e, _, _, d = seance.jouer("6.2", c, seance.bloc("6.2"), delai=300)
    ok = re.search(r"^Variante B : copies terminées", e, re.M) is not None \
        and "CategoryInfo" not in e
    R.juger("6.2", "variante B : copies", "« Variante B : copies terminées. »",
            "conforme" if ok else "voir l'écran", ok, d)
    if not ok:
        R.noter("§6.2 : contournement du pilote, console admin.")
        seance.console(True)
        shutil.rmtree(j.RACINE, ignore_errors=True)
        seance.jouer("6.2", seance.admin, seance.bloc("6.2"), delai=300)
    seance.controle_de_pose()
    seance.configuration()
    seance.demarrage_en_console()
    if seance.admin is None:
        seance.console(True)
    seance.controle_a_sec()
    seance.installation()
    seance.apres_installation()
    seance.redemarrage()
    # Variante B, raccourci oublié : l'ANCIEN dossier, avec sa configuration lisible.
    oublie = consoles.Console("double-clic oublié", admin=False,
                              commande='cmd.exe /c ""{}\\demarrer-serveur.bat""'.format(ancienne),
                              dossier=ancienne)
    time.sleep(8)
    vus = (j.qui_repond("localhost"), j.qui_repond(seance.adresse), j.ecouteurs())
    dire("--- double-clic oublié\n" + "\n".join(oublie.lignes())[-900:])
    R.juger("8.4", "variante B : ancien raccourci oublié et double-cliqué", "aucun second serveur",
            "localhost, adresse, écoutes : {}".format(vus), vus[:2] == ("candidat", "candidat")
            and "Ctrl+C pour arr" not in "\n".join(oublie.lignes()))
    oublie.fermer()
    time.sleep(3)
    ok, _ = j.deposer("Fictif-Apres-B")
    R.juger("données", "dépôt après variante B, mot de passe d'août", "200", ok, ok)
    apres = j.empreintes(os.path.join(j.RACINE, "bilans"))
    R.juger("données", "bilans d'août dans la nouvelle racine", "à l'octet", len(apres),
            all(apres.get(n) == h for n, h in avant.items()))
    R.juger("6.2", "ancien dossier resté intact", "à l'octet",
            "intact" if j.empreintes(ancienne) == fige else "modifié", j.empreintes(ancienne) == fige)
    a = seance.console(True)
    e, _, _, d = seance.jouer("12.4", a, seance.bloc("12.4"), delai=300)
    egales = sum(v.lower() in e.lower() for v in fiche.empreintes_annoncees().values())
    R.juger("12.4", "retour arrière variante B", "désinstallation, aucune erreur, 4 empreintes",
            "empreintes {}/4{}".format(egales, ", erreurs" if "CategoryInfo" in e else ""),
            egales == 4 and "CategoryInfo" not in e, d)
    j.lancer_serveur_d_aout(ancienne)
    statut, _ = j.joindre("/index.html", delai=30)
    R.juger("12.4", "ancien serveur relancé depuis l'ancien dossier", "200", statut, statut == 200)
    maintenant = j.empreintes(os.path.join(ancienne, "bilans"))
    R.juger("12.4", "bilans d'août et de l'après dans l'ancien dossier", "tous", len(maintenant),
            all(maintenant.get(n) == h for n, h in apres.items()))


def principal():
    analyseur = argparse.ArgumentParser()
    analyseur.add_argument("--scenario", choices=("pannes", "variante-b"), required=True)
    options = analyseur.parse_args()
    if os.environ.get("GITHUB_ACTIONS") != "true" or os.path.exists(j.RACINE):
        raise SystemExit("Uniquement sur un exécuteur neuf.")
    j.apprendre_ce_qu_il_faut_taire()
    blocs = fiche.lire()
    fiche.controler(blocs)
    j.preparer_le_poste()
    paquets = j.construire_les_paquets()
    try:
        {"pannes": scenario_pannes, "variante-b": scenario_variante_b}[options.scenario](blocs, paquets)
    except Exception:
        R.juger("pilote", "déroulement", "jusqu'au bout", traceback.format_exc()[-1500:], False)
    return R.bilan()


if __name__ == "__main__":
    try:
        sys.exit(principal())
    except SystemExit:
        raise
    except BaseException:
        dire(traceback.format_exc())
        sys.exit(2)
