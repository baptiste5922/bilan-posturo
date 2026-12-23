"""Le client de mise à jour contre le vrai Windows (C5-T2a, critère A17).

Windows seulement. `schtasks.exe` et `icacls.exe` ne se simulent pas : ce que
`maj.PiloteTachePlanifiee` et le dossier réservé font de ces deux outils ne
s'éprouve que sur le vrai système. En intégration continue (`windows-latest`),
le lanceur est administrateur ; s'il ne l'est pas, le test ÉCHOUE au lieu de se
sauter, comme `ExecutionReelleSousWindows` : un saut ferait croire à une
couverture que l'on n'a pas.

    python -m unittest tests.test_maj_windows -v
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import uuid

DOSSIER_TESTS = os.path.dirname(os.path.abspath(__file__))
PROJET = os.path.dirname(DOSSIER_TESTS)
sys.path.insert(0, os.path.join(PROJET, "serveur"))
sys.path.insert(0, DOSSIER_TESTS)
sys.path.insert(0, os.path.join(DOSSIER_TESTS, "outils"))

import maj  # noqa: E402
import paquet_essai as pe  # noqa: E402
import serveur  # noqa: E402


def lire_battement(dossier, delai=5):
    """Le battement courant. Windows refuse d'ouvrir un fichier à l'instant où un autre
    processus le remplace (run 51183009130) : le lecteur reprend, comme l'écrivain."""
    limite = time.monotonic() + delai
    while True:
        try:
            with open(os.path.join(dossier, "battement.txt")) as f:
                return f.read()
        except PermissionError:
            if time.monotonic() > limite:
                raise
            time.sleep(0.02)


# Le battement se remplace, il ne se réécrit pas : `open(..., "w")` tronque le
# fichier avant d'y écrire, et un lecteur arrivé entre les deux lit `""` (C7-T7,
# M1). Le crochet `pause` (secondes, 0 en usage normal) fige le script au point
# exact où la fenêtre s'ouvrirait, pour qu'un test la reproduise à coup sûr.
SCRIPT_BATTEMENT = '''
import os, sys, time
dossier = sys.argv[1]
pause = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
battement = os.path.join(dossier, "battement.txt")
temporaire = os.path.join(dossier, "battement.tmp")
signal = os.path.join(dossier, "en-ecriture.txt")
n = 0
demarre = False
while True:
    n += 1
    with open(temporaire, "w") as f:
        f.write(str(n))
    if pause > 0 and n >= 2:
        open(signal, "w").close()
        time.sleep(pause)
        os.remove(signal)
    try:
        os.replace(temporaire, battement)
    except PermissionError:
        # Python ouvre sans FILE_SHARE_DELETE : un lecteur qui tient battement.txt
        # ouvert bloque le remplacement sous Windows. Le battement suivant réessaie.
        time.sleep(0.05)
        continue
    if not demarre:
        # Après le premier battement : un lecteur qui voit demarre.txt trouve
        # battement.txt.
        with open(os.path.join(dossier, "demarre.txt"), "w") as f:
            f.write("ok")
        demarre = True
    time.sleep(0.2)
'''


def est_administrateur():
    import ctypes
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def lancer(*arguments):
    return subprocess.run(list(arguments), stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, errors="replace", timeout=120)


@unittest.skipUnless(os.name == "nt", "Windows seulement")
class WindowsReel(unittest.TestCase):

    def test_le_lanceur_est_administrateur(self):
        # Échec, et non saut : sans droits, ni la tâche jetable ni les droits du
        # dossier ne s'éprouvent, et le critère A17 ne serait pas tenu.
        if not est_administrateur():
            self.fail("le lanceur n'est pas administrateur : A17 exige l'exécution "
                      "réelle de schtasks et d'icacls. Ce test ne se saute pas.")

    def test_nom_de_la_tache_egal_a_celui_du_script_d_installation(self):
        with open(os.path.join(PROJET, "installer-demarrage.ps1"), encoding="utf-8-sig") as f:
            correspondance = re.search(r'^\$NOM_TACHE\s*=\s*"([^"]+)"', f.read(), re.MULTILINE)
        self.assertIsNotNone(correspondance)
        self.assertEqual(maj.NOM_TACHE_SERVEUR, correspondance.group(1))

    def test_pilote_de_tache_planifiee_sur_une_tache_jetable(self):
        if not est_administrateur():
            self.fail("le lanceur n'est pas administrateur")
        nom = "BilanPosturo-essai-" + uuid.uuid4().hex[:8]
        dossier = tempfile.mkdtemp(prefix="bilan-maj-tache-",
                                   dir=os.path.join(os.environ["SystemRoot"], "Temp"))
        self.addCleanup(shutil.rmtree, dossier, True)
        script = os.path.join(dossier, "battement.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(SCRIPT_BATTEMENT)
        pilote = maj.PiloteTachePlanifiee(nom)
        self.assertFalse(pilote.existe())

        action = '"%s" "%s" "%s"' % (sys.executable, script, dossier)
        creation = lancer(maj._systeme32("schtasks.exe"), "/Create", "/TN", nom, "/TR", action,
                          "/SC", "ONCE", "/ST", "23:59", "/RU", "SYSTEM", "/RL", "HIGHEST", "/F")
        # Nettoyage dans tous les cas, y compris si la création échoue à moitié.
        self.addCleanup(lancer, maj._systeme32("schtasks.exe"), "/Delete", "/TN", nom, "/F")
        self.addCleanup(lancer, maj._systeme32("schtasks.exe"), "/End", "/TN", nom)
        self.assertEqual(creation.returncode, 0, creation.stdout + creation.stderr)

        self.assertTrue(pilote.existe())
        pilote.demarrer()
        marque = os.path.join(dossier, "demarre.txt")
        limite = time.monotonic() + 30
        while not os.path.exists(marque) and time.monotonic() < limite:
            time.sleep(0.2)
        self.assertTrue(os.path.exists(marque), "la tâche n'a pas démarré")

        # /Run sur une tâche DÉJÀ en marche (-MultipleInstances IgnoreNew côté
        # serveur ; ici le défaut de schtasks /Create) : c'est ce que le client
        # envoie toutes les 5 s tant que /sante est muette, et un serveur lent à
        # démarrer est justement une tâche en marche. Le vrai code de sortie est
        # relevé dans le journal de la CI. Le test n'en dépend pas : attendre_sante
        # avale toute erreur de cette relance, pour ne jamais défaire une version saine.
        code_second_run = pilote._schtasks("/Run", "/TN", nom)
        print("[C5-T2a] schtasks /Run sur une tâche déjà en marche : code de sortie %d"
              % code_second_run, file=sys.stderr)
        try:
            pilote.demarrer()
            second_demarrer = "n'a pas levé"
        except maj.Refus as erreur:
            second_demarrer = "a levé " + erreur.code
        print("[C5-T2a] PiloteTachePlanifiee.demarrer() sur une tâche déjà en marche : %s"
              % second_demarrer, file=sys.stderr)
        self.assertIsInstance(code_second_run, int)
        lu = lire_battement(dossier)
        self.assertTrue(lu.strip().isdigit(), "la tâche ne bat plus : battement lu %r" % lu)

        self.assertTrue(pilote.arreter_de_force())
        time.sleep(1.5)
        avant = lire_battement(dossier)
        time.sleep(1.5)
        self.assertEqual(lire_battement(dossier), avant, "la tâche tourne encore après /End")
        # Rien (plus) à arrêter : le code de sortie ne dit pas la même chose selon
        # la version de Windows, et le client ne s'y fie pas. L'appel ne doit
        # simplement pas lever.
        pilote.arreter_de_force()

        lancer(maj._systeme32("schtasks.exe"), "/Delete", "/TN", nom, "/F")
        self.assertFalse(pilote.existe())

    def test_la_tache_de_l_installateur_relance_un_serveur_tue(self):
        """C6-T14 : le texte MÊME de l'installateur pose une tâche jetable (seul
        l'intervalle est réduit à une minute). Vivant, le programme reste unique ;
        tué, il est relancé sans geste de personne."""
        if not est_administrateur():
            self.fail("le lanceur n'est pas administrateur")
        with open(os.path.join(PROJET, "installer-demarrage.ps1"), encoding="utf-8-sig") as f:
            script = f.read()
        debut = script.index("$action = New-ScheduledTaskAction -Execute $pythonw")
        fin = script.index("| Out-Null", script.index(
            "Register-ScheduledTask -TaskName $NOM_TACHE ", debut)) + len("| Out-Null")
        bloc = script[debut:fin]
        self.assertEqual(bloc.count("-Minutes 5)"), 1)
        self.assertEqual(bloc.count("AddMinutes(5)"), 1)
        bloc = bloc.replace("-Minutes 5)", "-Minutes 1)").replace("AddMinutes(5)", "AddMinutes(1)")

        nom = "BilanPosturo-essai-" + uuid.uuid4().hex[:8]
        dossier = tempfile.mkdtemp(prefix="bilan-relance-",
                                   dir=os.path.join(os.environ["SystemRoot"], "Temp"))
        self.addCleanup(shutil.rmtree, dossier, True)
        programme = os.path.join(dossier, "faux_serveur.py")
        with open(programme, "w", encoding="utf-8") as f:
            f.write("import os, time\n"
                    "with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),\n"
                    "                       'pids.txt'), 'a') as f:\n"
                    "    f.write('%d\\n' % os.getpid())\n"
                    "time.sleep(600)\n")
        pose = os.path.join(dossier, "pose.ps1")
        with open(pose, "w", encoding="utf-8-sig") as f:
            f.write("$ErrorActionPreference = 'Stop'\n"
                    "$NOM_TACHE = '%s'\n$pythonw = '%s'\n$serveur = '%s'\n$racine = '%s'\n"
                    "$principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' "
                    "-LogonType ServiceAccount -RunLevel Highest\n%s\n"
                    % (nom, sys.executable, programme, dossier, bloc))
        schtasks = maj._systeme32("schtasks.exe")
        self.addCleanup(lancer, schtasks, "/Delete", "/TN", nom, "/F")
        self.addCleanup(lancer, schtasks, "/End", "/TN", nom)
        resultat = lancer("powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                          "-File", pose)
        self.assertEqual(resultat.returncode, 0, resultat.stdout + resultat.stderr)
        maj.PiloteTachePlanifiee(nom).demarrer()

        def pids():
            try:
                with open(os.path.join(dossier, "pids.txt")) as f:
                    return f.read().split()
            except OSError:
                return []

        def attendre(nombre, delai):
            limite = time.monotonic() + delai
            while len(pids()) < nombre and time.monotonic() < limite:
                time.sleep(0.5)
            return pids()

        self.assertEqual(len(attendre(1, 30)), 1, "la tâche n'a pas démarré")
        time.sleep(80)      # une relance au moins est passée
        self.assertEqual(len(pids()), 1, "un second serveur a été lancé à côté du premier")
        tue = lancer(maj._systeme32("taskkill.exe"), "/F", "/PID", pids()[0])
        self.assertEqual(tue.returncode, 0, tue.stdout + tue.stderr)
        self.assertEqual(len(attendre(2, 100)), 2, "le serveur tué n'a pas été relancé")

    def test_tache_inexistante(self):
        pilote = maj.PiloteTachePlanifiee("BilanPosturo-absente-" + uuid.uuid4().hex)
        self.assertFalse(pilote.existe())
        with self.assertRaises(maj.Refus) as contexte:
            pilote.demarrer()
        self.assertEqual(contexte.exception.code, "TACHE_ABSENTE")

    def test_droits_du_dossier_reserve_relus_apres_icacls(self):
        if not est_administrateur():
            self.fail("le lanceur n'est pas administrateur")
        racine = os.path.realpath(tempfile.mkdtemp(prefix="bilan-maj-droits-"))
        self.addCleanup(shutil.rmtree, racine, True)
        maj.preparer_dossier_prive(racine)
        dossier = os.path.join(racine, serveur.NOM_DOSSIER_MAJ)
        # Un fichier créé dedans hérite des mêmes droits.
        fichier = os.path.join(dossier, "essai.txt")
        with open(fichier, "w") as f:
            f.write("x")
        for cible in (dossier, fichier):
            with self.subTest(cible=os.path.basename(cible)):
                enregistrement = os.path.join(racine, "droits-" + os.path.basename(cible) + ".txt")
                resultat = lancer(maj._systeme32("icacls.exe"), cible, "/save", enregistrement)
                self.assertEqual(resultat.returncode, 0, resultat.stdout + resultat.stderr)
                with open(enregistrement, "rb") as f:
                    brut = f.read()
                texte = maj.decoder_sortie_icacls(brut)
                # Lecture INDÉPENDANTE de maj.sddl_est_protege : deux lecteurs qui
                # s'accordent valent mieux qu'un seul qui se juge lui-même.
                self.assertEqual(set(re.findall(r";;;([A-Z0-9-]+)\)", texte)), {"SY", "BA"}, texte)
                if cible == dossier:
                    # Le dossier est protégé ; le fichier, lui, HÉRITE (D:AI).
                    self.assertRegex(texte, r"D:P")
                    self.assertTrue(maj.sddl_est_protege(texte)[0], texte)
                else:
                    self.assertRegex(texte, r"D:AI")

    def test_dossier_reserve_relu_a_chaque_fois(self):
        racine = os.path.realpath(tempfile.mkdtemp(prefix="bilan-maj-droits-"))
        self.addCleanup(shutil.rmtree, racine, True)
        maj.preparer_dossier_prive(racine)
        maj.preparer_dossier_prive(racine)
        self.assertEqual(os.listdir(os.path.join(racine, serveur.NOM_DOSSIER_MAJ)), [])

    def test_icacls_refuse_est_un_dossier_non_protege(self):
        racine = os.path.realpath(tempfile.mkdtemp(prefix="bilan-maj-droits-"))
        self.addCleanup(shutil.rmtree, racine, True)
        os.mkdir(os.path.join(racine, serveur.NOM_DOSSIER_MAJ))
        reel = maj._lancer_windows
        maj._lancer_windows = lambda arguments, delai=60: 5
        try:
            with self.assertRaises(maj.Refus) as contexte:
                maj.preparer_dossier_prive(racine)
        finally:
            maj._lancer_windows = reel
        self.assertEqual(contexte.exception.code, "DOSSIER_NON_PROTEGE")

    def racine_jetable(self):
        racine = os.path.realpath(tempfile.mkdtemp(prefix="bilan-maj-droits-"))
        self.addCleanup(shutil.rmtree, racine, True)
        return racine

    def test_confiance_du_serveur_dans_le_dossier_reserve(self):
        # Le serveur n'obéit qu'à un dossier de confiance : SDDL D:P + SY + BA ET
        # propriétaire SYSTEM ou Administrateurs.
        racine = self.racine_jetable()
        dossier = os.path.join(racine, serveur.NOM_DOSSIER_MAJ)
        os.mkdir(dossier)
        self.assertFalse(serveur.dossier_reserve_de_confiance(dossier),
                         "un dossier créé sans protection ne doit pas être de confiance")
        maj.preparer_dossier_prive(racine)
        self.assertTrue(serveur.dossier_reserve_de_confiance(dossier))
        self.assertIn(serveur.proprietaire_windows(dossier),
                      (serveur.SID_SYSTEME, serveur.SID_ADMINISTRATEURS))
        self.assertEqual(serveur.proprietaire_windows(dossier), serveur.SID_ADMINISTRATEURS)
        self.assertFalse(serveur.dossier_reserve_de_confiance(os.path.join(racine, "absent")))
        fichier = os.path.join(racine, "fichier.txt")
        with open(fichier, "w") as f:
            f.write("x")
        self.assertFalse(serveur.dossier_reserve_de_confiance(fichier))

    def test_proprietaire_de_la_racine_jetable_se_lit(self):
        racine = self.racine_jetable()
        sid = serveur.proprietaire_windows(racine)
        self.assertRegex(sid, r"^S-1-5-")

    def test_contenu_pose_dans_un_dossier_non_reserve_est_vide(self):
        racine = self.racine_jetable()
        dossier = os.path.join(racine, serveur.NOM_DOSSIER_MAJ)
        os.mkdir(dossier)
        with open(os.path.join(dossier, "etat.json"), "w") as f:
            f.write('{"etape": "bascule"}')
        os.makedirs(os.path.join(dossier, "sauvegarde"))
        maj.preparer_dossier_prive(racine)
        self.assertEqual(os.listdir(dossier), [])
        # Une fois de confiance, le contenu est gardé.
        with open(os.path.join(dossier, "etat.json"), "w") as f:
            f.write('{"etape": "repos"}')
        maj.preparer_dossier_prive(racine)
        self.assertEqual(os.listdir(dossier), ["etat.json"])

    def test_vraie_jonction_a_la_place_du_dossier_reserve(self):
        # Sous Windows, lstat rend S_IFDIR pour une jonction : la comparaison du
        # chemin résolu est la seule barrière, et rien derrière la jonction ne doit
        # être effacé ni protégé.
        racine = self.racine_jetable()
        cible = self.racine_jetable()
        with open(os.path.join(cible, "derriere.txt"), "w") as f:
            f.write("derrière la jonction")
        jonction = os.path.join(racine, serveur.NOM_DOSSIER_MAJ)
        resultat = lancer(maj._systeme32("cmd.exe"), "/c", "mklink", "/J", jonction, cible)
        self.assertEqual(resultat.returncode, 0, resultat.stdout + resultat.stderr)
        with self.assertRaises(maj.Refus) as contexte:
            maj.preparer_dossier_prive(racine)
        self.assertEqual(contexte.exception.code, "DOSSIER_NON_PROTEGE")
        self.assertEqual(os.listdir(cible), ["derriere.txt"])
        self.assertFalse(serveur.dossier_reserve_de_confiance(jonction))
        # Retirer la jonction ne supprime pas la cible.
        os.rmdir(jonction)
        self.assertEqual(os.listdir(cible), ["derriere.txt"])

    # --- C5-T2b ---------------------------------------------------------------

    def test_proteger_par_main_pose_les_droits_exacts(self):
        # B23 : ce que l'installateur lance, par le point d'entrée du client.
        if not est_administrateur():
            self.fail("le lanceur n'est pas administrateur")
        racine = self.racine_jetable()
        self.assertEqual(maj.main(["proteger"], racine=racine), 0)
        dossier = os.path.join(racine, serveur.NOM_DOSSIER_MAJ)
        enregistrement = os.path.join(racine, "droits-proteger.txt")
        resultat = lancer(maj._systeme32("icacls.exe"), dossier, "/save", enregistrement)
        self.assertEqual(resultat.returncode, 0, resultat.stdout + resultat.stderr)
        with open(enregistrement, "rb") as f:
            texte = maj.decoder_sortie_icacls(f.read())
        # Lecture indépendante du lecteur du client, comme pour le dossier réservé.
        self.assertRegex(texte, r"D:P")
        self.assertEqual(set(re.findall(r";;;([A-Z0-9-]+)\)", texte)), {"SY", "BA"}, texte)
        self.assertIn(serveur.proprietaire_windows(dossier),
                      (serveur.SID_SYSTEME, serveur.SID_ADMINISTRATEURS))
        self.assertTrue(serveur.dossier_reserve_de_confiance(dossier))
        # Rien d'autre n'a été créé : proteger ne fait que cela.
        self.assertEqual(os.listdir(dossier), [])

    def test_proteger_refuse_une_jonction(self):
        racine = self.racine_jetable()
        cible = self.racine_jetable()
        resultat = lancer(maj._systeme32("cmd.exe"), "/c", "mklink", "/J",
                          os.path.join(racine, serveur.NOM_DOSSIER_MAJ), cible)
        self.assertEqual(resultat.returncode, 0, resultat.stdout + resultat.stderr)
        self.assertEqual(maj.main(["proteger"], racine=racine), 1)
        self.assertEqual(os.listdir(cible), [])

    def test_depuis_demarrage_reel_est_positif_et_ne_decroit_pas(self):
        premier = maj.depuis_demarrage_systeme()
        time.sleep(0.05)
        second = maj.depuis_demarrage_systeme()
        self.assertGreater(premier, 0)
        self.assertGreaterEqual(second, premier)
        # Des secondes : un PC allumé depuis moins de dix ans.
        self.assertLess(second, 10 * 365 * 24 * 3600)

    def test_nom_de_la_tache_de_mise_a_jour_egal_a_celui_des_deux_scripts(self):
        for script in ("installer-demarrage.ps1", "desinstaller-demarrage.ps1"):
            with open(os.path.join(PROJET, script), encoding="utf-8-sig") as f:
                correspondance = re.search(r'^\$NOM_TACHE_MAJ\s*=\s*"([^"]+)"', f.read(),
                                           re.MULTILINE)
            self.assertIsNotNone(correspondance, script)
            self.assertEqual(maj.NOM_TACHE_MAJ, correspondance.group(1), script)

    def test_paquet_essai_est_importable_sous_windows(self):
        # Le bout en bout fabrique ses paquets sans sh ni zip : il tourne ici aussi.
        self.assertTrue(callable(pe.fabriquer_trio))


class BattementAtomique(unittest.TestCase):
    """Le script de battement ne laisse jamais voir un fichier vide (C7-T7, M1).

    Portable : un simple sous-processus, sans tâche planifiée. Le test du pilote
    ci-dessus ne tourne que sous Windows ; la course, elle, est de tous les
    systèmes."""

    PAUSE = 1.5

    def test_le_battement_n_est_jamais_relu_vide(self):
        dossier = tempfile.mkdtemp(prefix="bilan-battement-")
        self.addCleanup(shutil.rmtree, dossier, True)
        script = os.path.join(dossier, "battement.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(SCRIPT_BATTEMENT)
        processus = subprocess.Popen([sys.executable, script, dossier, str(self.PAUSE)],
                                     stdin=subprocess.DEVNULL)
        self.addCleanup(processus.wait)
        self.addCleanup(processus.kill)
        # Le script se fige au point exact de l'ancienne fenêtre (entre le fichier
        # temporaire écrit et le remplacement) et le signale.
        signal = os.path.join(dossier, "en-ecriture.txt")
        limite = time.monotonic() + 15
        while not os.path.exists(signal) and time.monotonic() < limite:
            time.sleep(0.02)
        self.assertTrue(os.path.exists(signal), "le script n'a jamais atteint la pause")
        lu = lire_battement(dossier)
        self.assertTrue(lu.strip().isdigit(), "battement lu pendant l'écriture : %r" % lu)

    def test_demarre_n_apparait_qu_apres_le_premier_battement(self):
        dossier = tempfile.mkdtemp(prefix="bilan-battement-")
        self.addCleanup(shutil.rmtree, dossier, True)
        script = os.path.join(dossier, "battement.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(SCRIPT_BATTEMENT)
        processus = subprocess.Popen([sys.executable, script, dossier],
                                     stdin=subprocess.DEVNULL)
        self.addCleanup(processus.wait)
        self.addCleanup(processus.kill)
        marque = os.path.join(dossier, "demarre.txt")
        limite = time.monotonic() + 15
        while not os.path.exists(marque) and time.monotonic() < limite:
            time.sleep(0.005)
        self.assertTrue(os.path.exists(marque), "le script n'a jamais démarré")
        lu = lire_battement(dossier)
        self.assertTrue(lu.strip().isdigit(), "battement lu à l'apparition de demarre : %r" % lu)


if __name__ == "__main__":
    unittest.main()
