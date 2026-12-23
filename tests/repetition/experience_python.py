"""§3 quand le Python d'août est un 3.14 « pour l'utilisateur seul » : quelle voie mène à un
Python pour tous ? (C1-T4b). Trois voies, chacune depuis un poste remis à neuf.
"""

import os
import subprocess
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import installeur  # noqa: E402
import jour_j as j  # noqa: E402

R, dire = j.R, j.dire
PROFIL_PY = os.path.join(os.environ["LOCALAPPDATA"], "Programs", "Python", "Python314")


def installeur_de(version):
    chemin = os.path.join(j.REP, "python-{}-amd64.exe".format(version))
    if not os.path.exists(chemin):
        j.telecharger("https://www.python.org/ftp/python/{0}/python-{0}-amd64.exe".format(version),
                      chemin)
    return chemin


def lancer(arguments):
    return subprocess.run(arguments, capture_output=True, stdin=subprocess.DEVNULL,
                          timeout=900).returncode


def version(python):
    if not os.path.exists(python):
        return "absent"
    r = subprocess.run([python, "--version"], capture_output=True, stdin=subprocess.DEVNULL)
    return r.stdout.decode().strip() or "illisible"


def etat(titre):
    dire("--- état : " + titre)
    for nom, chemin in (("profil 3.14", os.path.join(PROFIL_PY, "python.exe")),
                        ("tous 3.14", r"C:\Program Files\Python314\python.exe"),
                        ("tous 3.13", r"C:\Program Files\Python313\python.exe")):
        dire("  {:12} : {}".format(nom, version(chemin)))
    dire(j.ps("foreach ($r in 'HKCU:\\SOFTWARE\\Python\\PythonCore', 'HKLM:\\SOFTWARE\\Python\\PythonCore') "
              "{ Get-ChildItem $r -ErrorAction SilentlyContinue | ForEach-Object { $_.Name } }; "
              "'PATH machine : ' + (([Environment]::GetEnvironmentVariable('Path','Machine') -split ';' "
              "| Where-Object { $_ -match 'Python' }) -join ' ; '); 'PATH utilisateur : ' + "
              "(([Environment]::GetEnvironmentVariable('Path','User') -split ';' | Where-Object "
              "{ $_ -match 'Python' }) -join ' ; ')"))


def remettre_a_neuf():
    for v in ("3.14.11", "3.14.7", "3.13.17"):
        lancer([installeur_de(v), "/uninstall", "/quiet"])
    j.preparer_le_poste()


def python_d_aout():
    lancer([installeur_de("3.14.7"), "/quiet", "InstallAllUsers=0", "PrependPath=1",
            "Include_test=0", "InstallLauncherAllUsers=0"])
    R.juger("prép", "Python 3.14.7 pour l'utilisateur seul", "présent",
            version(os.path.join(PROFIL_PY, "python.exe")),
            os.path.exists(os.path.join(PROFIL_PY, "python.exe")))


def voie_silencieuse():
    python_d_aout()
    code = lancer([installeur_de("3.14.11"), "/passive", "InstallAllUsers=1", "PrependPath=1",
                   "Include_test=0"])
    etat("après /passive InstallAllUsers=1 par-dessus un 3.14 de profil")
    R.juger("voie A", "3.14.11 /passive InstallAllUsers=1 à côté du 3.14.7 de profil",
            "3.14.11 sous C:\\Program Files", "code {}, tous : {}, profil : {}".format(
                code, version(r"C:\Program Files\Python314\python.exe"),
                version(os.path.join(PROFIL_PY, "python.exe"))),
            version(r"C:\Program Files\Python314\python.exe") == "Python 3.14.11")


def voie_313():
    python_d_aout()
    vu = installeur.suivre_la_fiche(installeur_de("3.13.17"), dire, mineur="3.13")
    etat("après 3.13.17 pour tous, par les écrans")
    R.juger("voie B", "3.13.17 pour tous, à côté du 3.14.7 de profil (cases de la fiche)",
            "cases présentes, 3.13 sous C:\\Program Files, 3.14.7 intact",
            "{} ; tous : {} ; profil : {}".format(
                vu["ecarts"] or "conforme", version(r"C:\Program Files\Python313\python.exe"),
                version(os.path.join(PROFIL_PY, "python.exe"))),
            not vu["ecarts"] and version(r"C:\Program Files\Python313\python.exe") == "Python 3.13.17"
            and version(os.path.join(PROFIL_PY, "python.exe")) == "Python 3.14.7")


def voie_desinstaller():
    python_d_aout()
    code = lancer([installeur_de("3.14.7"), "/uninstall", "/quiet"])
    etat("après désinstallation du 3.14.7 de profil (code {})".format(code))
    vu = installeur.suivre_la_fiche(installeur_de("3.14.11"), dire)
    etat("après 3.14.11 par les écrans")
    R.juger("voie C", "désinstaller le 3.14 de profil, puis le §3 tel quel",
            "cases présentes, 3.14.11 sous C:\\Program Files",
            "{} ; tous : {}".format(vu["ecarts"] or "conforme",
                                    version(r"C:\Program Files\Python314\python.exe")),
            not vu["ecarts"]
            and version(r"C:\Program Files\Python314\python.exe") == "Python 3.14.11")


def principal():
    if os.environ.get("GITHUB_ACTIONS") != "true":
        raise SystemExit("Uniquement sur un exécuteur neuf.")
    j.apprendre_ce_qu_il_faut_taire()
    j.preparer_le_poste()
    for i, voie in enumerate((voie_silencieuse, voie_313, voie_desinstaller)):
        try:
            if i:
                remettre_a_neuf()
            voie()
        except Exception:
            R.juger("pilote", voie.__name__, "jusqu'au bout", traceback.format_exc()[-800:], False)
    return R.bilan()


if __name__ == "__main__":
    sys.exit(principal())
