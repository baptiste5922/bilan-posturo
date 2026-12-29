"""Déroule le kit de répétition sur un Windows jetable d'intégration continue, dans l'ordre
du guide. Remplace trois choses seulement : la saisie au clavier de la configuration,
l'hébergement (local, sous une autorité d'essai posée dans le magasin) et l'arrêt du PC.

    python -B derouler_ci.py <kit>       (lancé avec le Python de Program Files)

N'imprime ni mot de passe ni adresse. Réservé à un lanceur jetable."""

import datetime
import os
import shutil
import subprocess
import sys
import tempfile

if os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("BILAN_CI_WINDOWS_JETABLE") != "1":
    sys.exit("Réservé à un lanceur jetable.")
TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.abspath(sys.argv[1])
PC, PUBLIER = os.path.join(KIT, "pc-windows"), os.path.join(KIT, "publier")
sys.path[:0] = [PC, TESTS, os.path.join(TESTS, "outils"), os.path.join(TESTS, "recette")]
import derouler  # noqa: E402
import repetition as outil  # noqa: E402

for flux in (sys.stdout, sys.stderr):
    flux.reconfigure(encoding="utf-8", errors="replace")


def verifier(vrai, quoi):
    print("%s : %s" % ("OK" if vrai else "FAUX", quoi), flush=True)
    if not vrai:
        with open(os.path.join(outil.RACINE, "technique.log"), encoding="utf-8") as f:
            print(derouler.expurger(f.read()))
        sys.exit(1)


def configurer():
    # La version du pilote ne prend pas l'identifiant en argument.
    amorce = derouler.AMORCE_DE_LA_CONFIGURATION.replace("(sys.argv[2])", "()")
    subprocess.run([outil.PYTHON, "-B", "-c", amorce, os.path.join(outil.RACINE, "serveur")],
                   input=b"mot-de-passe-de-ci\n", stdout=subprocess.DEVNULL, check=True)


def refuse(action):
    try:
        action()
    except outil.Arret as motif:
        print("refus attendu :", motif)
        return True
    return False


with open(os.path.join(PUBLIER, "chemin.txt"), encoding="ascii") as f:
    CHEMIN = f.read().strip()


def publier(nom):
    hebergement.publier(os.path.join(PUBLIER, nom, *CHEMIN.strip("/").split("/")), chemin=CHEMIN)


# Le .cmd, tel que double-cliqué : le menu s'ouvre, puis « 0 ».
menu = subprocess.run(["cmd", "/c", os.path.join(PC, "Repetition.cmd")], input=b"0\r\n\r\n",
                      stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
verifier(b"Tout retirer" in menu.stdout and menu.returncode == 0, "Repetition.cmd ouvre le menu")

# Un dossier qui n'est pas le nôtre n'est jamais touché.
os.mkdir(outil.RACINE)
verifier(refuse(outil.installer), "dossier étranger : installation refusée")
verifier(refuse(lambda: outil.retirer(confirme=True)) and os.path.isdir(outil.RACINE),
         "dossier étranger : retrait refusé")
os.rmdir(outil.RACINE)

outil.saisir_la_configuration = configurer
outil.installer()
verifier(outil.version_installee() == "1.1.0" and outil.serveur_repond(), "version du pilote en marche")
outil.installer()
verifier(outil.serveur_repond(), "le choix 1 se rejoue sans dommage")
verifier(refuse(outil.appliquer_maintenant), "chercher avant d'activer : refusé")

dossier = tempfile.mkdtemp(prefix="bilan-hebergement-")
derouler.fabriquer_les_certificats_de_l_hebergement(dossier)
hebergement = derouler.ouvrir_l_hebergement(dossier)
try:
    verifier(refuse(lambda: outil.activer("http://exemple.invalid/a.zip")), "adresse http refusée")
    outil.activer(hebergement.adresse(CHEMIN))
    verifier(refuse(outil.appliquer_maintenant), "certificat inconnu de Windows : refusé")
    verifier(outil.etat_maj().get("code") == "TLS_INVALIDE", "code TLS_INVALIDE")
    code, _ = outil.powershell("Import-Certificate -FilePath '%s' -CertStoreLocation "
                               "Cert:\\LocalMachine\\Root | Out-Null"
                               % os.path.join(dossier, "autorite.crt"))
    verifier(code == 0, "autorité d'essai posée")
    verifier(refuse(outil.appliquer_maintenant) and outil.etat_maj().get("code") == "HTTP_STATUT",
             "rien de publié : HTTP_STATUT")

    publier("1-bonne")
    verifier(outil.appliquer_maintenant() == "appliquee", "1-bonne appliquée")
    verifier(outil.version_installee() == "1.2.0" and outil.serveur_repond(), "1.2.0 en marche")
    verifier(outil.appliquer_maintenant() is None, "seconde recherche : rien de neuf")

    publier("2-cassee")
    verifier(outil.appliquer_maintenant() == "revenue", "2-cassee défaite")
    verifier(outil.version_installee() == "1.2.0" and outil.serveur_repond(), "1.2.0 toujours là")
    verifier(outil.appliquer_maintenant() is None, "2-cassee écartée")

    publier("3-demarrage")
    vrai_compteur = outil.allume_depuis
    outil.allume_depuis = lambda: 600
    verifier(refuse(outil.preparer_l_arret), "PC à peine allumé : essai refusé")
    outil.allume_depuis = lambda: 5000
    outil.preparer_l_arret()
    outil.allume_depuis = vrai_compteur
    allume = outil.allume_depuis()
    print("allumé depuis %d s" % allume)
    subprocess.run(["schtasks", "/Run", "/TN", outil.TACHE_MAJ], check=True)
    verifier(outil.attendre_la_tache(), "passage de la tâche fini")
    print("version %s, code %s" % (outil.version_installee(), outil.etat_maj().get("code")))
    # Le lanceur ne s'éteint pas : on vérifie que la règle du quart d'heure est suivie.
    if allume > 900:
        verifier(outil.version_installee() == "1.2.0"
                 and outil.etat_maj().get("code") == "HORS_PLAGE",
                 "allumé depuis longtemps : la version attend")
    texte = outil.relever()
    verifier("illisible" not in texte, "relevé complet")
    verifier("MAJ_RETOUR" in texte and "ESSAI ARRÊTER" in texte, "relevé parlant")
    # Ce lanceur n'a pas été éteint : quoi qu'il se soit passé, rien n'est prouvé.
    verifier("faite au rallumage" not in texte and
             ("ne prouve rien" in texte or "pas remis à zéro" in texte),
             "pas de fausse conclusion sans arrêt")
    avant, apres = datetime.datetime(2026, 1, 1, 18), datetime.datetime(2026, 1, 2, 8)
    verifier(outil.conclure(avant, apres, True).startswith("la mise à jour s'est faite"),
             "arrêt vu, version appliquée")
    verifier("dix minutes" in outil.conclure(avant, apres, False), "arrêt vu, pas appliquée")
    verifier(CHEMIN not in texte and "mot-de-passe" not in texte, "relevé sans adresse ni mot de passe")

    outil.retirer(confirme=True)
    verifier(not os.path.lexists(outil.RACINE), "dossier retiré")
    verifier(outil.valeur("(Get-ScheduledTask -TaskName 'BilanPosturo*').Count") == "0",
             "tâches retirées")
    verifier(outil.valeur("@(Get-NetFirewallRule | Where-Object DisplayName -eq '%s').Count"
                          % outil.REGLE) == "0", "règle de pare-feu retirée")
finally:
    hebergement.arreter()
    shutil.rmtree(dossier, ignore_errors=True)
print("TOUT EST VERT")
