"""Contrôles et droits de l'installateur du démarrage automatique (C3-T3b).

`serveur/installation.py` juge si un compte ordinaire peut modifier ce que la
tâche SYSTEM exécute, pose des droits restreints sur le dossier de l'application
et relit ce que Windows en a retenu. Tout ce qui se juge sans Windows se juge
ici, sur les trois systèmes ; ce que seul Windows fait (icacls, tâche SYSTEM,
propriétaires) est joué par `InstallationSousWindows`, dans
tests/test_scripts_installation.py.

  AnalyseDesDroits                  — l'analyseur pur, sur des descripteurs RÉELS
                                      relevés en CI (aucun test sauté) ;
  DecoupageDeLaSortieIcacls         — le format de `icacls /save`, échoue fermé ;
  DefautsDeDroits                   — propriétaire, lecture impossible, parents ;
  ResolutionDuDossierPdf            — la fonction extraite de serveur.py ;
  ControlesEnLectureSeule           — python, lecteur, port, racine web ;
  PlanDeProtection / ProtegerRacine — les appels à icacls, jamais posés ici ;
  CommandesAEffetRefuseesHorsCabinet— hors Windows, et jamais depuis un dépôt ;
  CertificatDuPosteNu               — `certificat --adresse` (C3-T3d2) : roues épinglées,
                                      extraction, dossier jugé, effacement ;
  SondeDeSante                      — un vrai serveur en bac à sable, deux autorités ;
  GardesDuModule                    — bibliothèque standard, pas d'`assert`, cp1252.

    python3 -m unittest tests.test_installation
    python3 -O -m unittest tests.test_installation

Les tests de la sonde fabriquent un certificat : ils ont besoin de `cryptography`,
sans quoi ils sont sautés (la CI juge). Pas d'`assert` nu : il s'évaporerait sous
-O. Aucun test ne lit un fichier réel du cabinet.
"""

import ast
import contextlib
import datetime
import hashlib
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
import zipfile

DOSSIER_TESTS = os.path.dirname(os.path.abspath(__file__))
PROJET = os.path.dirname(DOSSIER_TESTS)
sys.path.insert(0, os.path.join(PROJET, "serveur"))
sys.path.insert(0, DOSSIER_TESTS)

import installation  # noqa: E402
import serveur  # noqa: E402
from test_integration import (  # noqa: E402
    SOUS_OPENSSL, cryptography_absente, demarrer_sandbox_court, port_libre, preparer_sandbox)

# ---------------------------------------------------------------------------
# Vecteurs : des descripteurs réels, relevés par `icacls /save` sur un exécuteur
# GitHub `windows-latest` (Windows Server 2025, 10.0.26100). Chacun porte le numéro
# de l'exécution CI d'où il vient : https://github.com/baptiste5922/bilan-posturo/
# actions/runs/<numéro>. On ne les réécrit pas à la main : s'ils changent, c'est un
# nouveau relevé.
# ---------------------------------------------------------------------------

def lire_texte(chemin):
    """Le texte d'un fichier, fermé aussitôt (CI : ResourceWarning en erreur)."""
    with open(chemin, encoding="utf-8") as f:
        return f.read()


# Exécution 48545186712 : `icacls C:\ /save` (le nom du volume est vide).
VECTEUR_RACINE_C = (
    "\r\nD:AI(A;;0x1000a1;;;S-1-15-3-65536-1888954469-739942743-1668119174-"
    "2468466756-4239452838-1296943325-355587736-700089176)(A;;LC;;;AU)"
    "(A;OICIIO;SDGXGWGR;;;AU)(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)"
    "(A;OICI;0x1200a9;;;BU)S:PAI(ML;OINPIO;NW;;;HI)\r\n")
# Exécution 48545186712 : `icacls "C:\Program Files" /save`. Propriétaire
# TrustedInstaller ; une partie `S:` à ignorer.
VECTEUR_PROGRAM_FILES = (
    "Program Files\r\nD:PAI(A;;FA;;;S-1-5-80-956008885-3418522649-1831038044-"
    "1853292631-2271478464)(A;CIIO;GA;;;S-1-5-80-956008885-3418522649-1831038044-"
    "1853292631-2271478464)(A;;0x1301bf;;;SY)(A;OICIIO;GA;;;SY)(A;;0x1301bf;;;BA)"
    "(A;OICIIO;GA;;;BA)(A;;0x1200a9;;;BU)(A;OICIIO;GXGR;;;BU)(A;OICIIO;GA;;;CO)"
    "(A;;0x1200a9;;;AC)(A;OICIIO;GXGR;;;AC)(A;;0x1200a9;;;S-1-15-2-2)"
    "(A;OICIIO;GXGR;;;S-1-15-2-2)S:AINO_ACCESS_CONTROL\r\n")
# Exécution 48545186712 : `icacls <sys.base_prefix> /save` du Python du lanceur
# (setup-python, sous C:\hostedtoolcache). Il hérite de C:\ : les utilisateurs
# authentifiés (AU) modifient. C'est lui que le contrôle refusera.
VECTEUR_PYTHON_DU_LANCEUR = (
    "x64\r\nD:AI(A;ID;0x1301bf;;;AU)(A;OICIIOID;SDGXGWGR;;;AU)(A;OICIID;FA;;;SY)"
    "(A;OICIID;FA;;;BA)(A;OICIID;0x1200a9;;;BU)\r\n")
# Exécution 48545186712 : `icacls C:\bilan-releve-neuf /save`, dossier créé à la
# main sous C:\ : même héritage, donc inscriptible par AU.
VECTEUR_DOSSIER_NEUF_SOUS_C = (
    "bilan-releve-neuf\r\nD:AI(A;ID;0x1301bf;;;AU)(A;OICIIOID;SDGXGWGR;;;AU)"
    "(A;OICIID;FA;;;SY)(A;OICIID;FA;;;BA)(A;OICIID;0x1200a9;;;BU)\r\n")
# Exécution 48545186712 : `icacls` d'un dossier neuf sous %TEMP% (mkdtemp de Python
# 3.13, qui le protège et le donne à OW, « droits du propriétaire »).
VECTEUR_DOSSIER_NEUF_SOUS_TEMP = (
    "bilan-releve-oit9ddzx\r\nD:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;FA;;;OW)\r\n")
# Exécution 48546125494 : `icacls <profil>\AppData\Local\Temp /save` : le compte
# d'ouverture de session (LA) y a le contrôle total.
VECTEUR_TEMP_DU_PROFIL = (
    "Temp\r\nD:(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;FA;;;LA)\r\n")
# Exécution 48546125494 : `icacls C:\Users /save`.
VECTEUR_USERS = (
    "Users\r\nD:PAI(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;;0x1200a9;;;BU)"
    "(A;OICIIO;GXGR;;;BU)(A;;0x1200a9;;;WD)(A;OICIIO;GXGR;;;WD)(A;;0x100021;;;"
    "S-1-15-3-65536-4045685566-1323397456-4055816110-285687253-194181-4019357623-"
    "1925838800-191844675)S:AINO_ACCESS_CONTROL\r\n")
# Exécution 48546125494 : une copie de Python posée sous C:\ puis protégée par la
# commande même de l'installateur (`/inheritance:r /grant:r` : SY et BA contrôle
# total, BU lecture et exécution, héritables).
VECTEUR_COPIE_PROTEGEE = (
    "bilan-py-1a462ffd\r\nD:PAI(A;OICI;0x1200a9;;;BU)(A;OICI;FA;;;BA)"
    "(A;OICI;FA;;;SY)\r\n")
# Exécution 48546125494 : `icacls /save /T` de cette copie, début de la sortie
# (le format : nom puis droits, sans ligne vide entre les éléments).
SORTIE_ARBRE = (
    "bilan-py-1a462ffd\r\nD:PAI(A;OICI;0x1200a9;;;BU)(A;OICI;FA;;;BA)(A;OICI;FA;;;SY)\r\n"
    "bilan-py-1a462ffd\\DLLs\r\nD:AI(A;OICIID;0x1200a9;;;BU)(A;OICIID;FA;;;BA)"
    "(A;OICIID;FA;;;SY)\r\n"
    "bilan-py-1a462ffd\\LICENSE.txt\r\nD:AI(A;ID;0x1200a9;;;BU)(A;ID;FA;;;BA)"
    "(A;ID;FA;;;SY)\r\n")

_TRUSTED_INSTALLER = "S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464"
# Exécution 50057781939 (C3-T3d1, étape 6) : ce que reçoit un dossier créé par un administrateur
# sous `C:\Program Files`, relevé par `icacls /save` AVANT puis APRÈS
# `icacls <d> /setowner *S-1-5-32-544 /T /C` et `icacls <d> /reset /T /C` : les deux relevés sont
# identiques, octet pour octet. Propriétaire BUILTIN\Administrators dès la création ; aucune
# entrée du compte créateur ; SY, BA et le TrustedInstaller en contrôle total (hérités de
# `Program Files`), BU et les paquets d'application en lecture et exécution seulement.
VECTEUR_DOSSIER_SOUS_PROGRAM_FILES = (
    "BilanPosturo\r\nD:AI(A;ID;FA;;;" + _TRUSTED_INSTALLER + ")(A;CIIOID;GA;;;" + _TRUSTED_INSTALLER
    + ")(A;ID;FA;;;SY)(A;OICIIOID;GA;;;SY)(A;ID;FA;;;BA)(A;OICIIOID;GA;;;BA)"
    "(A;ID;0x1200a9;;;BU)(A;OICIIOID;GXGR;;;BU)(A;OICIIOID;GA;;;CO)(A;ID;0x1200a9;;;AC)"
    "(A;OICIIOID;GXGR;;;AC)(A;ID;0x1200a9;;;S-1-15-2-2)(A;OICIIOID;GXGR;;;S-1-15-2-2)\r\n")
# Exécution 50057781939 : les fichiers extraits de l'archive du Python embarqué (python.exe,
# python314._pth, _ssl.pyd) : trois relevés identiques entre eux, avant comme après.
VECTEUR_FICHIER_DU_PYTHON_EMBARQUE = (
    "python.exe\r\nD:AI(A;ID;FA;;;SY)(A;ID;FA;;;BA)(A;ID;0x1200a9;;;BU)(A;ID;0x1200a9;;;AC)"
    "(A;ID;0x1200a9;;;S-1-15-2-2)\r\n")

BA = serveur.SID_ADMINISTRATEURS
SY = serveur.SID_SYSTEME
UN_UTILISATEUR = "S-1-5-21-1111111111-2222222222-3333333333-1001"


def sddl_de(vecteur):
    """Le descripteur seul d'un vecteur : la ligne `D:...` de la sortie d'icacls."""
    return installation.decouper_sortie_icacls(vecteur)[0][1]


def comptes(liste):
    return sorted({compte for compte, _ in liste})


class AnalyseDesDroits(unittest.TestCase):
    """8.1 et 8.2 : aucun test sauté, sur des descripteurs réels."""

    def test_dossier_neuf_sous_c_est_inscriptible_par_au(self):
        trouves = installation.droits_en_trop(sddl_de(VECTEUR_DOSSIER_NEUF_SOUS_C), "arbre")
        self.assertEqual(comptes(trouves), ["AU"])
        # L'entrée de modification (hexadécimal) ET l'entrée « héritage seulement »
        # écrite en lettres (SD GX GW GR) : l'une n'est pas l'autre.
        self.assertEqual(trouves, [("AU", "0x1301bf"), ("AU", "0xe0010000")])

    def test_le_python_du_lanceur_est_refuse(self):
        self.assertEqual(
            comptes(installation.droits_en_trop(sddl_de(VECTEUR_PYTHON_DU_LANCEUR), "arbre")),
            ["AU"])

    def test_program_files_n_est_inscriptible_par_personne(self):
        sddl = sddl_de(VECTEUR_PROGRAM_FILES)
        self.assertEqual(installation.droits_en_trop(sddl, "arbre"), [])
        self.assertEqual(installation.droits_en_trop(sddl, "parent"), [])

    def test_racine_du_volume_en_portee_parent(self):
        # AU y crée des sous-dossiers (LC = FILE_APPEND_DATA) et reçoit des droits
        # « héritage seulement » : créer un dossier sous C:\ ne permet pas d'en
        # déplacer un autre.
        sddl = sddl_de(VECTEUR_RACINE_C)
        self.assertEqual(installation.droits_en_trop(sddl, "parent"), [])
        # En portée « arbre », le même descripteur dit que AU y écrit.
        self.assertIn("AU", comptes(installation.droits_en_trop(sddl, "arbre")))

    def test_un_ancetre_intermediaire_modifiable_est_deplacable_par_delete(self):
        # Audit C3-T3b (moyen) : AU modifie (0x1301bf) sans FILE_DELETE_CHILD ni WRITE_DAC,
        # mais DELETE sur le dossier lui-même suffit à le renommer puis à recréer ce qu'il
        # contenait. Sur la racine d'un VOLUME, qui ne se renomme pas, ce n'est rien.
        sddl = sddl_de(VECTEUR_PYTHON_DU_LANCEUR)
        self.assertEqual(comptes(installation.droits_en_trop(sddl, "parent")), ["AU"])
        self.assertEqual(installation.droits_en_trop(sddl, "volume"), [])

    def test_le_compte_de_session_peut_reprendre_un_parent(self):
        trouves = installation.droits_en_trop(sddl_de(VECTEUR_TEMP_DU_PROFIL), "parent")
        self.assertEqual(trouves, [("LA", "0x1f01ff")])

    def test_users_est_sans_ecriture(self):
        sddl = sddl_de(VECTEUR_USERS)
        self.assertEqual(installation.droits_en_trop(sddl, "arbre"), [])
        self.assertEqual(installation.droits_en_trop(sddl, "parent"), [])

    def test_la_copie_protegee_est_acceptee(self):
        sddl = sddl_de(VECTEUR_COPIE_PROTEGEE)
        self.assertEqual(installation.droits_en_trop(sddl, "arbre"), [])
        self.assertEqual(installation.droits_en_trop(sddl, "parent"), [])

    def test_ow_n_est_pas_un_compte_sur(self):
        # Liste fermée : SY, BA, TrustedInstaller, CO. « Droits du propriétaire » n'en
        # fait pas partie ; le refus est un faux positif assumé (échoue fermé).
        self.assertEqual(
            comptes(installation.droits_en_trop(sddl_de(VECTEUR_DOSSIER_NEUF_SOUS_TEMP), "arbre")),
            ["OW"])

    def test_masques_en_hexadecimal_et_en_lettres_sont_la_meme_chose(self):
        # M3 : un analyseur qui ne lirait que les lettres laisserait passer 0x1301bf.
        en_hexa = "D:(A;;0x1301bf;;;BU)"
        self.assertEqual(installation.droits_en_trop(en_hexa, "arbre"), [("BU", "0x1301bf")])
        self.assertEqual(installation.droits_en_trop("D:(A;;0x1200a9;;;BU)", "arbre"), [])
        self.assertEqual(installation.droits_en_trop("D:(A;;FA;;;BU)", "arbre"),
                         installation.droits_en_trop("D:(A;;0x1f01ff;;;BU)", "arbre"))
        self.assertEqual(installation.droits_en_trop("D:(A;;0x1f01ff;;;BU)", "arbre"),
                         [("BU", "0x1f01ff")])
        # Décimal : accepté aussi, 2 = FILE_WRITE_DATA.
        self.assertEqual(installation.droits_en_trop("D:(A;;2;;;BU)", "arbre"), [("BU", "0x2")])

    def test_chaque_droit_d_ecriture_compte_seul(self):
        # Les lettres sont lues comme des valeurs de FICHIER : DC = FILE_WRITE_DATA,
        # LC = FILE_APPEND_DATA, DT = FILE_DELETE_CHILD, RP = FILE_WRITE_EA.
        for lettres in ("DC", "LC", "RP", "DT", "CR", "SD", "WD", "WO", "GW", "GA", "FW", "FA"):
            with self.subTest(lettres):
                self.assertEqual(
                    comptes(installation.droits_en_trop("D:(A;;%s;;;BU)" % lettres, "arbre")),
                    ["BU"])
        # Lire et exécuter ne suffit pas.
        for lettres in ("GR", "GX", "GXGR", "FR", "FX", "RC", "CC", "SW", "WP", "LO"):
            with self.subTest(lettres):
                self.assertEqual(
                    installation.droits_en_trop("D:(A;;%s;;;BU)" % lettres, "arbre"), [])

    def test_portee_parent_ne_compte_que_cinq_droits(self):
        for lettres in ("DT", "WD", "WO", "GA", "FA", "SD"):
            with self.subTest(lettres):
                self.assertEqual(
                    comptes(installation.droits_en_trop("D:(A;;%s;;;BU)" % lettres, "parent")),
                    ["BU"])
        for lettres in ("DC", "LC", "FW", "GW"):
            with self.subTest(lettres):
                self.assertEqual(
                    installation.droits_en_trop("D:(A;;%s;;;BU)" % lettres, "parent"), [])

    def test_portee_volume_ignore_delete(self):
        # La racine d'un volume ne se renomme pas : DELETE n'y déplace rien.
        self.assertEqual(installation.droits_en_trop("D:(A;;SD;;;BU)", "volume"), [])
        for lettres in ("DT", "WD", "WO", "GA", "FA"):
            with self.subTest(lettres):
                self.assertEqual(
                    comptes(installation.droits_en_trop("D:(A;;%s;;;BU)" % lettres, "volume")),
                    ["BU"])

    def test_parent_immediat_compte_la_creation_de_fichier(self):
        # Audit C3-T3b (moyen) : Python lit `pyvenv.cfg` dans le dossier PARENT de son
        # exécutable ; y créer un fichier déplace la bibliothèque standard.
        for lettres in ("DC", "GW"):
            with self.subTest(lettres):
                sddl = "D:(A;;%s;;;BU)" % lettres
                self.assertEqual(installation.droits_en_trop(sddl, "parent"), [])
                self.assertEqual(
                    comptes(installation.droits_en_trop(sddl, "parent", immediat=True)), ["BU"])
                self.assertEqual(
                    comptes(installation.droits_en_trop(sddl, "volume", immediat=True)), ["BU"])
        # Créer un sous-dossier (LC) ne suffit pas, y compris pour le parent immédiat.
        self.assertEqual(
            installation.droits_en_trop("D:(A;;LC;;;BU)", "parent", immediat=True), [])
        # L'option ne change rien en portée « arbre » (qui compte déjà ces droits).
        self.assertEqual(
            installation.droits_en_trop("D:(A;;LC;;;BU)", "arbre", immediat=True),
            installation.droits_en_trop("D:(A;;LC;;;BU)", "arbre"))

    def test_heritage_seulement_compte_en_arbre_pas_en_parent(self):
        # M4 : « héritage seulement » (IO) s'appliquera à tout ce qui sera créé.
        sddl = "D:(A;OICIIO;GW;;;BU)"
        self.assertEqual(installation.droits_en_trop(sddl, "arbre"), [("BU", "0x40000000")])
        self.assertEqual(installation.droits_en_trop(sddl, "parent"), [])
        self.assertEqual(
            installation.droits_en_trop("D:(A;OICIIO;GA;;;BU)", "parent"), [])
        self.assertEqual(
            comptes(installation.droits_en_trop("D:(A;OICI;GA;;;BU)", "parent")), ["BU"])

    def test_les_comptes_surs_sont_une_liste_fermee(self):
        for compte in ("SY", "BA", "CO", "S-1-5-18", "S-1-5-32-544", "S-1-3-0",
                       installation.SID_TRUSTED_INSTALLER):
            with self.subTest(compte):
                self.assertEqual(
                    installation.droits_en_trop("D:(A;;FA;;;%s)" % compte, "arbre"), [])
        for compte in ("BU", "AU", "WD", "IU", "OW", "LA", "S-1-5-32-545", "DA",
                       UN_UTILISATEUR, "S-1-5-18-1"):
            with self.subTest(compte):
                self.assertEqual(
                    comptes(installation.droits_en_trop("D:(A;;FA;;;%s)" % compte, "arbre")),
                    [compte])

    def test_les_entrees_de_refus_ne_sauvent_rien_et_ne_bloquent_rien(self):
        # Un refus n'est pas une autorisation ; il ne rend pas sûre l'autorisation
        # d'à côté non plus.
        self.assertEqual(installation.droits_en_trop("D:(D;;FA;;;BU)", "arbre"), [])
        self.assertEqual(
            comptes(installation.droits_en_trop("D:(D;;FA;;;BU)(A;;FA;;;BU)", "arbre")), ["BU"])
        self.assertEqual(
            comptes(installation.droits_en_trop("D:(A;;FA;;;BU)(D;;FA;;;BU)", "arbre")), ["BU"])

    def test_la_partie_sacl_est_ignoree(self):
        sddl = "D:(A;;FA;;;SY)S:(AU;SA;FA;;;WD)(ML;;NW;;;HI)"
        self.assertEqual(installation.droits_en_trop(sddl, "arbre"), [])

    def test_resultat_trie_et_sans_doublon(self):
        sddl = "D:(A;;FA;;;WD)(A;;GW;;;BU)(A;;FA;;;WD)(A;;DC;;;AU)"
        trouves = installation.droits_en_trop(sddl, "arbre")
        self.assertEqual(trouves, sorted(set(trouves)))
        self.assertEqual(len(trouves), 3)

    def test_une_liste_vide_ne_donne_rien_a_personne(self):
        self.assertEqual(installation.droits_en_trop("D:P", "arbre"), [])

    def test_echoue_ferme(self):
        for sddl in (
                "",                                       # rien
                "pas un descripteur",
                "(A;;FA;;;SY)",                           # pas de D:
                "O:BAG:SYD:(A;;FA;;;SY)",                 # une forme que icacls n'écrit pas
                "D:NO_ACCESS_CONTROL",                    # DACL nulle : tout le monde
                "D:(OA;;FA;bf967aba-0de6-11d0-a285-00aa003049e9;;WD)",   # entrée d'objet
                "D:(XA;;FA;;;WD;(@User.x==1))",           # entrée conditionnelle
                "D:(A;;FA;;;WD)(Z;;FA;;;SY)",             # type inconnu
                "D:(A;;ZZ;;;SY)",                         # droits inconnus
                "D:(A;;FAF;;;SY)",                        # nombre impair de lettres
                "D:(A;;0xZZ;;;SY)",
                "D:(A;QQ;FA;;;SY)",                       # drapeau inconnu
                "D:(A;O;FA;;;SY)",                        # drapeau tronqué
                "D:(A;;FA;;;)",                           # sans compte
                "D:(A;;FA;;SY)",                          # champs manquants
                "D:(A;;FA;;;SY;en-trop)",
                "D:(A;;FA;;;SY)n'importe quoi",           # reste inexpliqué
        ):
            for portee in ("arbre", "parent"):
                with self.subTest(sddl=sddl, portee=portee):
                    with self.assertRaises(installation.DroitsIllisibles):
                        installation.droits_en_trop(sddl, portee)

    def test_portee_inconnue(self):
        with self.assertRaises(ValueError):
            installation.droits_en_trop("D:(A;;FA;;;SY)", "tout")

    def test_proprietaires_surs(self):
        for sid in (SY, BA, installation.SID_TRUSTED_INSTALLER):
            self.assertTrue(installation.proprietaire_est_sur(sid), sid)
        for sid in (UN_UTILISATEUR, "S-1-5-32-545", "S-1-1-0", "S-1-3-0", "S-1-5-20"):
            self.assertFalse(installation.proprietaire_est_sur(sid), sid)

    def test_les_vecteurs_viennent_d_un_releve_ci(self):
        # 8.2 : chaque vecteur nomme son exécution, et il y en a au moins cinq.
        source = lire_texte(__file__)
        self.assertGreaterEqual(source.count("icacls"), 5)
        vecteurs = re.findall(r"^(VECTEUR_[A-Z_]+) = \(", source, re.MULTILINE)
        self.assertGreaterEqual(len(vecteurs), 5)
        for nom in vecteurs:
            avant = source[:source.index(nom + " = (")].rstrip().splitlines()
            commentaire = []
            for ligne in reversed(avant):
                if not ligne.startswith("#"):
                    break
                commentaire.append(ligne)
            self.assertRegex(" ".join(commentaire), r"Exécution \d{11}", nom)


class DossierCreeSousProgramFiles(unittest.TestCase):
    """C3-T3d1, étape 6 : les droits relevés en CI d'un dossier de `Program Files\\BilanPosturo`
    et de ce qu'on y extrait sont jugés sans défaut, dans les trois portées. Le témoin : le
    même descripteur avec une entrée du compte créateur ou des utilisateurs authentifiés."""

    def test_le_dossier_et_ses_fichiers_n_ont_aucun_droit_en_trop(self):
        for nom, vecteur in (("dossier", VECTEUR_DOSSIER_SOUS_PROGRAM_FILES),
                             ("fichier", VECTEUR_FICHIER_DU_PYTHON_EMBARQUE)):
            for portee in ("arbre", "parent", "volume"):
                with self.subTest(element=nom, portee=portee):
                    self.assertEqual(installation.droits_en_trop(sddl_de(vecteur), portee), [])

    def test_une_entree_du_createur_ou_des_utilisateurs_authentifies_est_vue(self):
        sddl = sddl_de(VECTEUR_DOSSIER_SOUS_PROGRAM_FILES)
        for compte, droits in (("AU", "0x1301bf"), (UN_UTILISATEUR, "FA")):
            for portee in ("arbre", "parent"):
                with self.subTest(compte=compte, portee=portee):
                    trouves = installation.droits_en_trop(
                        sddl + "(A;;%s;;;%s)" % (droits, compte), portee)
                    self.assertEqual(comptes(trouves), [compte])


class DecoupageDeLaSortieIcacls(unittest.TestCase):

    def test_format_reel_d_un_arbre(self):
        entrees = installation.decouper_sortie_icacls(SORTIE_ARBRE)
        self.assertEqual([nom for nom, _ in entrees],
                         ["bilan-py-1a462ffd", "bilan-py-1a462ffd\\DLLs",
                          "bilan-py-1a462ffd\\LICENSE.txt"])
        self.assertTrue(all(sddl.startswith("D:") for _, sddl in entrees))

    def test_racine_de_volume_a_un_nom_vide(self):
        self.assertEqual(installation.decouper_sortie_icacls(VECTEUR_RACINE_C)[0][0], "")

    def test_fins_de_ligne_unix_et_derniere_ligne_vide(self):
        entrees = installation.decouper_sortie_icacls("a\nD:(A;;FA;;;SY)\nb\nD:(A;;FA;;;BA)\n\n")
        self.assertEqual([nom for nom, _ in entrees], ["a", "b"])

    def test_un_element_sans_droits_est_refuse(self):
        for texte in ("a\nb\nD:(A;;FA;;;SY)\n",       # « a » sans droits
                      "a\nD:(A;;FA;;;SY)\nb\n",       # « b » sans droits
                      "D:(A;;FA;;;SY)\n",             # des droits sans nom
                      "a\nD:(A;;FA;;;SY)\nD:(A;;FA;;;WD)\n",   # une ligne de droits forgée
                      "",
                      "\n"):
            with self.subTest(texte=texte):
                with self.assertRaises(installation.DroitsIllisibles):
                    installation.decouper_sortie_icacls(texte)


class DefautsDeDroits(unittest.TestCase):
    """`defauts_de_droits` : droits ET propriétaire, avec des doubles écrits à la main."""

    @staticmethod
    def lire_surs(chemin, recursif):
        return [("x", "D:(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;0x1200a9;;;BU)")]

    def test_rien_a_dire(self):
        self.assertEqual(installation.defauts_de_droits(
            "/a/x", "arbre", False, self.lire_surs, lambda chemin: BA), [])

    def test_proprietaire_non_sur(self):
        # M5 : un propriétaire réécrit les droits à sa guise, même sur un descripteur sain.
        defauts = installation.defauts_de_droits(
            "/a/x", "arbre", False, self.lire_surs, lambda chemin: UN_UTILISATEUR)
        self.assertEqual(len(defauts), 1)
        self.assertIn("propriétaire", defauts[0])
        self.assertIn(UN_UTILISATEUR, defauts[0])

    def test_proprietaire_illisible(self):
        def illisible(chemin):
            raise OSError("refusé")
        defauts = installation.defauts_de_droits(
            "/a/x", "arbre", False, self.lire_surs, illisible)
        self.assertEqual(len(defauts), 1)
        self.assertIn("illisible", defauts[0])

    def test_droits_en_trop_cites(self):
        def lire(chemin, recursif):
            return [("x", sddl_de(VECTEUR_DOSSIER_NEUF_SOUS_C))]
        defauts = installation.defauts_de_droits("/a/x", "arbre", False, lire, lambda c: BA)
        self.assertEqual(len(defauts), 2)
        self.assertTrue(all("AU" in d for d in defauts))

    def test_lecture_impossible_est_un_defaut(self):
        for erreur in (OSError("icacls a échoué"), installation.DroitsIllisibles("démesurée"),
                       subprocess.TimeoutExpired("icacls", 1)):
            def lire(chemin, recursif, erreur=erreur):
                raise erreur
            with self.subTest(erreur=type(erreur).__name__):
                defauts = installation.defauts_de_droits(
                    "/a/x", "arbre", False, lire, lambda c: BA)
                self.assertEqual(len(defauts), 1)
                self.assertIn("illisibles", defauts[0])

    def test_un_descripteur_illisible_est_un_defaut(self):
        def lire(chemin, recursif):
            return [("x", "D:(OA;;FA;;;WD)")]
        defauts = installation.defauts_de_droits("/a/x", "arbre", False, lire, lambda c: BA)
        self.assertEqual(len(defauts), 1)

    def test_chaque_element_d_un_arbre_est_juge_avec_son_chemin(self):
        vus = []

        def lire(chemin, recursif):
            return [("py", "D:(A;;FA;;;SY)"), ("py\\Lib", "D:(A;;FA;;;SY)"),
                    ("py\\Lib\\os.py", "D:(A;;FA;;;SY)")]

        def proprietaire(chemin):
            vus.append(chemin)
            return BA
        installation.defauts_de_droits("/x/py", "arbre", True, lire, proprietaire)
        self.assertEqual(len(vus), 3)
        self.assertEqual(os.path.basename(vus[0]), "py")
        # Les noms de `lire` sont relatifs au PARENT de la racine, comme ceux d'icacls.
        parent = os.path.dirname(os.path.normpath("/x/py"))
        self.assertEqual(vus[1], os.path.join(parent, "py\\Lib"))
        self.assertEqual(vus[2], os.path.join(parent, "py\\Lib\\os.py"))

    def test_parents_jusqu_au_volume(self):
        volume = os.path.abspath(os.sep)
        chemin = os.path.join(volume, "a", "b", "c")
        self.assertEqual(
            installation.parents_jusqu_au_volume(chemin),
            [os.path.join(volume, "a", "b"), os.path.join(volume, "a"), volume])
        self.assertEqual(installation.parents_jusqu_au_volume(volume), [])


class ResolutionDuDossierPdf(unittest.TestCase):

    def test_relatif_se_lit_depuis_la_racine(self):
        racine = os.path.join(os.sep, "cabinet")
        self.assertEqual(serveur.resoudre_dossier_pdf({"dossier_pdf": "bilans"}, racine),
                         os.path.join(racine, "bilans"))
        self.assertEqual(serveur.resoudre_dossier_pdf({"dossier_pdf": "a/b"}, racine),
                         os.path.join(racine, "a/b"))

    def test_absolu_reste_tel_quel(self):
        absolu = os.path.abspath(os.path.join(os.sep, "ailleurs", "pdf"))
        self.assertEqual(
            serveur.resoudre_dossier_pdf({"dossier_pdf": absolu}, os.path.join(os.sep, "c")),
            absolu)

    def test_le_defaut_est_celui_de_config_defaut(self):
        racine = os.path.join(os.sep, "cabinet")
        self.assertEqual(
            serveur.resoudre_dossier_pdf(dict(serveur.CONFIG_DEFAUT), racine),
            os.path.join(racine, serveur.CONFIG_DEFAUT["dossier_pdf"]))

    def test_la_racine_par_defaut_est_celle_du_serveur(self):
        self.assertEqual(
            serveur.resoudre_dossier_pdf({"dossier_pdf": "bilans"}),
            os.path.join(serveur.RACINE, "bilans"))

    def test_demarrer_et_l_installateur_utilisent_la_meme_fonction(self):
        # Une résolution recopiée finirait par diverger : l'installateur doit juger
        # le dossier que le serveur ouvrira.
        arbre = ast.parse(lire_texte(serveur.__file__))
        demarrer = next(n for n in ast.walk(arbre)
                        if isinstance(n, ast.FunctionDef) and n.name == "demarrer")
        appels = {n.func.id for n in ast.walk(demarrer)
                  if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        self.assertIn("resoudre_dossier_pdf", appels)
        source = lire_texte(installation.__file__)
        self.assertIn("serveur.resoudre_dossier_pdf", source)


def faire_racine(dans=None):
    """Un faux dossier d'application, jetable : serveur\\, formulaire\\, mise-a-jour\\ et
    les fichiers que l'installateur doit connaître. Chemin résolu (macOS passe par un lien).
    `dans` : le dossier qui le porte, pour un test qui compare le contenu de ce parent."""
    racine = os.path.realpath(tempfile.mkdtemp(prefix="bilan-installation-", dir=dans))
    for sous in ("serveur", "formulaire", "mise-a-jour"):
        os.makedirs(os.path.join(racine, sous))
    for nom in ("serveur/serveur.py", "formulaire/index.html", "mise-a-jour/etat.json",
                "config.json", "cle.pem", "certificat.pem", "autorite-cle.pem",
                "autorite.crt", "journal.log", "installer-demarrage.ps1"):
        with open(os.path.join(racine, nom), "w") as f:
            f.write("x")
    return racine


def ecrire_config(racine, **valeurs):
    import json
    with open(os.path.join(racine, "config.json"), "w", encoding="utf-8") as f:
        json.dump(valeurs, f)


class ControlesEnLectureSeule(unittest.TestCase):

    def setUp(self):
        self.racine = faire_racine()
        self.addCleanup(shutil.rmtree, self.racine, ignore_errors=True)

    # --- config ---------------------------------------------------------------

    def test_config_absente_ou_mal_formee(self):
        os.remove(os.path.join(self.racine, "config.json"))
        with self.assertRaises(installation.Refus):
            installation.lire_config(self.racine)
        for contenu in ("pas du json", "[1]", '{"port": "8000"}', '{"port": 0}',
                        '{"port": 70000}', '{"port": true}', '{"dossier_pdf": ""}',
                        '{"dossier_pdf": 3}', '{"cle_privee": null}'):
            with self.subTest(contenu=contenu):
                with open(os.path.join(self.racine, "config.json"), "w") as f:
                    f.write(contenu)
                with self.assertRaises(installation.Refus):
                    installation.lire_config(self.racine)

    def test_config_completee_des_defauts_du_serveur(self):
        ecrire_config(self.racine, port=8123)
        config = installation.lire_config(self.racine)
        self.assertEqual(config["port"], 8123)
        self.assertEqual(config["dossier_pdf"], serveur.CONFIG_DEFAUT["dossier_pdf"])
        self.assertEqual(config["cle_privee"], serveur.CONFIG_DEFAUT["cle_privee"])

    # --- racine web -----------------------------------------------------------

    def test_dossier_pdf_sous_formulaire_refuse(self):
        config = {"dossier_pdf": "formulaire/bilans"}
        with self.assertRaises(installation.Refus) as ctx:
            installation.refuser_racine_web(self.racine, config)
        self.assertIn("formulaire", str(ctx.exception))

    def test_dossier_pdf_ordinaire_accepte_et_rien_n_est_cree(self):
        dossier = installation.refuser_racine_web(self.racine, {"dossier_pdf": "bilans"})
        self.assertEqual(dossier, os.path.join(self.racine, "bilans"))
        self.assertFalse(os.path.exists(dossier))

    def test_un_partage_injoignable_n_est_pas_un_emplacement_indetermine(self):
        # Sous Python 3.9, `realpath` d'un partage injoignable échoue : le serveur juge
        # « indéterminé ». Ce n'est pas un refus de l'installateur (la sonde juge l'accès),
        # mais tout autre chemin indéterminé l'est (échec fermé).
        partage = "\\\\serveur\\partage\\bilans"
        def resoudre(config, racine=None):
            return config["dossier_pdf"]
        with unittest.mock.patch.object(serveur, "motif_refus_racine_web",
                                        return_value="indetermine"), \
                unittest.mock.patch.object(serveur, "resoudre_dossier_pdf", resoudre):
            self.assertEqual(
                installation.refuser_racine_web(self.racine, {"dossier_pdf": partage}), partage)
            for autre in ("bilans", "D:\\bilans", "\\bilans"):
                with self.assertRaises(installation.Refus, msg=autre):
                    installation.refuser_racine_web(self.racine, {"dossier_pdf": autre})

    # --- l'ensemble -----------------------------------------------------------

    def test_controler_enchaine_les_cinq_controles_dans_l_ordre(self):
        # M9 : un contrôle retiré de `controler` laisserait les tests de chaque contrôle
        # verts tout en rendant l'installateur aveugle sur ce point.
        appels = []
        ecrire_config(self.racine, port=8123, dossier_pdf="bilans")

        def espion(nom, retour=None):
            def appel(*arguments, **options):
                appels.append((nom, arguments))
                return retour
            return appel
        with unittest.mock.patch.object(installation, "est_windows", lambda: True), \
                unittest.mock.patch.object(installation, "controler_python", espion("python")), \
                unittest.mock.patch.object(installation, "controler_parents_de_la_racine",
                                           espion("parents-racine")), \
                unittest.mock.patch.object(installation, "refuser_racine_web",
                                           espion("racine-web", "/bilans")), \
                unittest.mock.patch.object(installation, "controler_lecteur", espion("lecteur")), \
                unittest.mock.patch.object(installation, "controler_port", espion("port")):
            installation.controler("/p/pythonw.exe", self.racine)
        self.assertEqual([nom for nom, _ in appels],
                         ["python", "parents-racine", "racine-web", "lecteur", "port"])
        self.assertEqual(appels[0][1], ("/p/pythonw.exe",))
        self.assertEqual(appels[1][1], (self.racine,))
        self.assertEqual(appels[3][1], ("/bilans",))
        self.assertEqual(appels[4][1], (8123, self.racine))

    def test_controler_s_arrete_au_premier_refus(self):
        appels = []

        def refuse(*arguments):
            raise installation.Refus("non")
        with unittest.mock.patch.object(installation, "est_windows", lambda: True), \
                unittest.mock.patch.object(installation, "controler_python", refuse), \
                unittest.mock.patch.object(installation, "controler_port",
                                           lambda *a: appels.append(a)):
            with self.assertRaises(installation.Refus):
                installation.controler("/p/pythonw.exe", self.racine)
        self.assertEqual(appels, [])

    # --- lecteur --------------------------------------------------------------

    def test_lecteur_inexistant_ou_reseau_refuse(self):
        for genre in (installation.DRIVE_NO_ROOT_DIR, installation.DRIVE_REMOTE):
            with self.subTest(genre=genre):
                vu = []

                def lecteur(racine, genre=genre):
                    vu.append(racine)
                    return genre
                with unittest.mock.patch.object(os.path, "splitdrive",
                                                lambda p: ("Z:", "\\bilans")):
                    with self.assertRaises(installation.Refus) as ctx:
                        installation.controler_lecteur("Z:\\bilans", lecteur)
                self.assertEqual(vu, ["Z:\\"])
                self.assertIn("chemin local ou UNC", str(ctx.exception))

    def test_lecteur_fixe_accepte_et_unc_non_juge(self):
        with unittest.mock.patch.object(os.path, "splitdrive", lambda p: ("C:", "\\bilans")):
            installation.controler_lecteur("C:\\bilans", lambda racine: 3)   # DRIVE_FIXED

        def interdit(racine):
            raise AssertionError("un chemin UNC n'est pas jugé par GetDriveTypeW")
        installation.controler_lecteur("\\\\serveur\\partage\\bilans", interdit)
        # Sans lettre de lecteur (chemin POSIX, essai sur Mac) : rien à juger.
        installation.controler_lecteur("/tmp/bilans", interdit)

    # --- port -----------------------------------------------------------------

    def test_port_libre_accepte(self):
        installation.controler_port(
            8000, self.racine, libre=lambda p: True,
            sonde=lambda p, r: self.fail("un port libre n'est pas sondé"))

    def test_port_tenu_par_un_autre_programme_refuse(self):
        # M9 : sans ce contrôle, l'installateur annoncerait un serveur qui ne démarre pas.
        with self.assertRaises(installation.Refus) as ctx:
            installation.controler_port(8000, self.racine, libre=lambda p: False,
                                        sonde=lambda p, r: (False, "silence"))
        self.assertIn("8000", str(ctx.exception))
        self.assertIn("autre programme", str(ctx.exception))

    def test_port_tenu_par_le_serveur_de_cette_installation_accepte(self):
        installation.controler_port(8000, self.racine, libre=lambda p: False,
                                    sonde=lambda p, r: (True, ""))

    def test_un_vrai_port_occupe_n_est_pas_libre(self):
        with socket.create_server(("", 0), family=socket.AF_INET6, dualstack_ipv6=True) as ecoute:
            port = ecoute.getsockname()[1]
            self.assertFalse(installation.port_est_libre(port))
            with self.assertRaises(installation.Refus):
                installation.controler_port(port, self.racine)
        self.assertTrue(installation.port_est_libre(port))

    def test_le_port_est_juge_dans_les_deux_familles(self):
        # Revue C3-T3b : « IPv4 seul » survivait sur le Mac, où l'IPv4 se lie par-dessus une
        # double pile grâce à SO_REUSEADDR. Une fausse socket rend le mordant indépendant
        # du système : chaque famille est essayée, et le refus d'une seule suffit.
        for refusees, attendu in (((), True), ((socket.AF_INET6,), False),
                                  ((socket.AF_INET,), False)):
            essayees = []

            class FausseSocket(object):
                def __init__(self, famille, genre=None):
                    essayees.append(famille)
                    self.famille = famille

                def setsockopt(self, *arguments):
                    pass

                def bind(self, adresse):
                    if self.famille in refusees:
                        raise OSError("adresse déjà utilisée")

                def close(self):
                    pass

            with self.subTest(refusees=refusees):
                with unittest.mock.patch.object(installation.socket, "socket", FausseSocket):
                    self.assertEqual(installation.port_est_libre(8000), attendu)
                self.assertIn(socket.AF_INET6, essayees)
                if socket.AF_INET6 not in refusees:
                    self.assertIn(socket.AF_INET, essayees)

    def test_une_famille_absente_de_la_machine_ne_refuse_rien(self):
        def sans_ipv6(famille, genre=None):
            raise OSError("famille d'adresses non prise en charge")
        with unittest.mock.patch.object(installation.socket, "socket", sans_ipv6):
            self.assertTrue(installation.port_est_libre(8000))

    # --- python ---------------------------------------------------------------

    def faire_python(self, dossier="py"):
        chemin = os.path.join(self.racine, dossier)
        os.makedirs(chemin, exist_ok=True)
        python = os.path.join(chemin, "pythonw.exe")
        with open(python, "w") as f:
            f.write("x")
        return python

    def lire_selon(self, par_chemin):
        """Un `lire` à la main : le descripteur dépend du chemin demandé."""
        def lire(chemin, recursif):
            sddl = par_chemin(os.path.normpath(chemin), recursif)
            return [(os.path.basename(chemin), sddl)]
        return lire

    def test_python_sain_accepte(self):
        python = self.faire_python()
        installation.controler_python(
            python, self.lire_selon(lambda c, r: sddl_de(VECTEUR_COPIE_PROTEGEE)),
            lambda chemin: BA)

    def test_python_inscriptible_refuse_avec_le_geste_attendu(self):
        # M2 : un contrôle qui accepte tout ferait exécuter à SYSTEM un Python que
        # n'importe qui modifie.
        python = self.faire_python()
        dossier = os.path.dirname(python)
        lire = self.lire_selon(
            lambda c, r: sddl_de(VECTEUR_DOSSIER_NEUF_SOUS_C) if c == dossier
            else sddl_de(VECTEUR_COPIE_PROTEGEE))
        with self.assertRaises(installation.Refus) as ctx:
            installation.controler_python(python, lire, lambda chemin: BA)
        message = str(ctx.exception)
        self.assertIn("pour tous les utilisateurs", message)
        self.assertIn("-Python", message)
        self.assertIn("AU", message)
        self.assertNotIn("\n", message)

    def test_parent_reprenable_refuse(self):
        python = self.faire_python()
        parent = os.path.dirname(os.path.dirname(python))
        lire = self.lire_selon(
            lambda c, r: sddl_de(VECTEUR_TEMP_DU_PROFIL) if c == parent
            else sddl_de(VECTEUR_COPIE_PROTEGEE))
        with self.assertRaises(installation.Refus) as ctx:
            installation.controler_python(python, lire, lambda chemin: BA)
        self.assertIn("LA", str(ctx.exception))

    def test_parents_juges_en_portee_parent_seulement(self):
        # Un ancêtre où l'on peut seulement créer un sous-dossier (AU : LC) ne permet de
        # déplacer personne : accepté. En portée « arbre », il serait refusé.
        python = self.faire_python("a/b")
        ancetre = self.racine
        lire = self.lire_selon(
            lambda c, r: "D:(A;;LC;;;AU)(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)" if c == ancetre
            else sddl_de(VECTEUR_COPIE_PROTEGEE))
        installation.controler_python(python, lire, lambda chemin: BA)

    def test_un_ancetre_renommable_par_delete_est_refuse(self):
        # M13 (audit, moyen a) : D:\Outils hérite AU:M (0x1301bf), Python313 est durci.
        python = self.faire_python("a/b")
        ancetre = self.racine
        lire = self.lire_selon(
            lambda c, r: sddl_de(VECTEUR_PYTHON_DU_LANCEUR) if c == ancetre
            else sddl_de(VECTEUR_COPIE_PROTEGEE))
        with self.assertRaises(installation.Refus) as ctx:
            installation.controler_python(python, lire, lambda chemin: BA)
        self.assertIn("AU", str(ctx.exception))
        # Témoin : le même descripteur, sur la racine d'un volume, est accepté.
        volume = os.path.abspath(os.sep)
        self.assertEqual(
            installation.defauts_des_parents(
                os.path.join(volume, "x"), False,
                lambda c, r: [("", sddl_de(VECTEUR_PYTHON_DU_LANCEUR))], lambda c: BA), [])

    def test_un_parent_immediat_ou_l_on_cree_un_fichier_est_refuse(self):
        # M14 (audit, moyen b) : `pyvenv.cfg` posé au-dessus de pythonw.exe.
        python = self.faire_python("a/b")
        immediat = os.path.dirname(os.path.dirname(python))
        lire = self.lire_selon(
            lambda c, r: "D:(A;;DC;;;AU)(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)" if c == immediat
            else sddl_de(VECTEUR_COPIE_PROTEGEE))
        with self.assertRaises(installation.Refus) as ctx:
            installation.controler_python(python, lire, lambda chemin: BA)
        self.assertIn("AU", str(ctx.exception))
        # Témoin : le même droit sur un ancêtre plus haut n'est pas un refus.
        haut = os.path.dirname(immediat)
        lire = self.lire_selon(
            lambda c, r: "D:(A;;DC;;;AU)(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)" if c == haut
            else sddl_de(VECTEUR_COPIE_PROTEGEE))
        installation.controler_python(python, lire, lambda chemin: BA)

    def test_un_environnement_virtuel_est_refuse(self):
        python = self.faire_python("a/Scripts")
        for emplacement in (os.path.dirname(python), os.path.dirname(os.path.dirname(python))):
            cfg = os.path.join(emplacement, "pyvenv.cfg")
            with self.subTest(emplacement=os.path.basename(emplacement)):
                with open(cfg, "w") as f:
                    f.write("home = C:\\Python313\n")
                with self.assertRaises(installation.Refus) as ctx:
                    installation.controler_python(
                        python, lambda c, r: self.fail("rien n'est lu"),
                        lambda c: self.fail("rien n'est lu"))
                self.assertIn("environnement virtuel", str(ctx.exception))
                os.remove(cfg)

    def test_un_chemin_relatif_est_refuse(self):
        # Audit C3-T3b (faible) : le chemin jugé est celui que la tâche exécutera.
        with self.assertRaises(installation.Refus) as ctx:
            installation.controler_python(
                os.path.join("..", "py", "pythonw.exe"), lambda c, r: self.fail("rien n'est lu"),
                lambda c: self.fail("rien n'est lu"))
        self.assertIn("absolu", str(ctx.exception))

    # --- les parents de la racine --------------------------------------------

    def test_un_dossier_d_application_sous_un_dossier_du_profil_est_refuse(self):
        # M15 (audit, élevé) : un paquet extrait sous Téléchargements. Le praticien y a
        # FILE_DELETE_CHILD : un programme de sa session renomme BilanPosturo et en pose un autre.
        parent = os.path.dirname(os.path.abspath(self.racine))
        lire = self.lire_selon(
            lambda c, r: sddl_de(VECTEUR_TEMP_DU_PROFIL) if c == os.path.normpath(parent)
            else sddl_de(VECTEUR_COPIE_PROTEGEE))
        with self.assertRaises(installation.Refus) as ctx:
            installation.controler_parents_de_la_racine(self.racine, lire, lambda c: BA)
        message = str(ctx.exception)
        self.assertIn("LA", message)
        self.assertIn("C:\\BilanPosturo", message)
        self.assertNotIn("\n", message)
        # Témoin : les mêmes parents, durcis, passent.
        installation.controler_parents_de_la_racine(
            self.racine, self.lire_selon(lambda c, r: sddl_de(VECTEUR_COPIE_PROTEGEE)),
            lambda c: BA)

    @unittest.skipUnless(hasattr(os, "symlink") and os.name != "nt", "liens POSIX")
    def test_un_lien_dans_un_ancetre_de_la_racine_est_refuse(self):
        # C3-T3d1, F2 : les droits d'un parent ne valent que si le chemin est réel. Un lien
        # posé dans le chemin se retarget par un compte ordinaire, et SYSTEM suivrait l'autre
        # cible. `self.racine` est déjà résolu (faire_racine) : sous macOS, /var est lui-même
        # un lien, et le témoin ci-dessous n'aurait aucun sens sans cela.
        dehors = os.path.realpath(tempfile.mkdtemp(prefix="bilan-lien-"))
        self.addCleanup(shutil.rmtree, dehors, ignore_errors=True)
        lien = os.path.join(dehors, "raccourci")
        os.symlink(self.racine, lien)
        racine_par_le_lien = lien  # le chemin de l'application passe par le lien
        lecture = self.lire_selon(lambda c, r: sddl_de(VECTEUR_COPIE_PROTEGEE))
        # Des droits irréprochables partout : seul le lien peut faire refuser.
        with self.assertRaises(installation.Refus) as ctx:
            installation.controler_parents_de_la_racine(racine_par_le_lien, lecture, lambda c: BA)
        message = str(ctx.exception)
        self.assertIn("raccourci", message)
        self.assertIn("lien", message)
        self.assertIn("C:\\BilanPosturo", message)
        self.assertNotIn("\n", message)
        self.assertNotIn(dehors, message)
        # Un lien dans un ANCÊTRE (pas le dernier segment) est refusé aussi.
        os.makedirs(os.path.join(self.racine, "sous", "app"))
        profond = os.path.join(lien, "sous", "app")
        with self.assertRaises(installation.Refus):
            installation.controler_parents_de_la_racine(profond, lecture, lambda c: BA)
        # Témoin : le chemin réel, mêmes droits, est accepté.
        installation.controler_parents_de_la_racine(self.racine, lecture, lambda c: BA)

    def test_le_controle_des_liens_precede_toute_lecture_de_droits(self):
        # F2 refuse avant d'interroger icacls : ce qu'on y lirait serait la cible du lien.
        with unittest.mock.patch.object(installation, "liens_dans_le_chemin",
                                        return_value=[os.path.join(self.racine, "lien")]):
            with self.assertRaises(installation.Refus):
                installation.controler_parents_de_la_racine(
                    self.racine, lambda c, r: self.fail("aucun droit n'est lu"),
                    lambda c: self.fail("aucun propriétaire n'est lu"))

    def test_les_parents_de_la_racine_ont_un_proprietaire_sur(self):
        with self.assertRaises(installation.Refus):
            installation.controler_parents_de_la_racine(
                self.racine, self.lire_selon(lambda c, r: sddl_de(VECTEUR_COPIE_PROTEGEE)),
                lambda c: UN_UTILISATEUR)

    def test_des_parents_illisibles_refusent_la_racine(self):
        def lire(chemin, recursif):
            raise OSError("icacls introuvable")
        with self.assertRaises(installation.Refus):
            installation.controler_parents_de_la_racine(self.racine, lire, lambda c: BA)

    def test_proprietaire_du_python_non_sur_refuse(self):
        python = self.faire_python()
        with self.assertRaises(installation.Refus):
            installation.controler_python(
                python, self.lire_selon(lambda c, r: sddl_de(VECTEUR_COPIE_PROTEGEE)),
                lambda chemin: UN_UTILISATEUR)

    def test_droits_illisibles_refuses(self):
        python = self.faire_python()

        def lire(chemin, recursif):
            raise OSError("icacls introuvable")
        with self.assertRaises(installation.Refus):
            installation.controler_python(python, lire, lambda chemin: BA)

    def test_alias_du_store_refuse_avec_un_message_propre(self):
        # abspath : sous Windows, « \\Users\\… » n'est pas absolu (pas de lecteur).
        alias = os.path.abspath(os.path.join(os.sep, "Users", "x", "AppData", "Local",
                                             "Microsoft", "WindowsApps", "pythonw.exe"))
        with self.assertRaises(installation.Refus) as ctx:
            installation.controler_python(alias, lambda c, r: self.fail("rien n'est lu"),
                                          lambda c: self.fail("rien n'est lu"))
        self.assertIn("Microsoft Store", str(ctx.exception))

    def test_ce_qui_n_est_pas_pythonw_refuse(self):
        python = self.faire_python()
        autre = os.path.join(os.path.dirname(python), "python.exe")
        shutil.copy(python, autre)
        with self.assertRaises(installation.Refus):
            installation.controler_python(autre)
        os.remove(python)
        with self.assertRaises(installation.Refus) as ctx:
            installation.controler_python(python)
        self.assertIn("introuvable", str(ctx.exception))

    @unittest.skipUnless(hasattr(os, "symlink") and os.name != "nt", "liens POSIX")
    def test_chemin_qui_passe_par_un_lien_refuse(self):
        python = self.faire_python()
        lien = os.path.join(self.racine, "lien")
        os.symlink(os.path.dirname(python), lien)
        with self.assertRaises(installation.Refus) as ctx:
            installation.controler_python(os.path.join(lien, "pythonw.exe"),
                                          lambda c, r: self.fail("rien n'est lu"),
                                          lambda c: self.fail("rien n'est lu"))
        self.assertIn("lien", str(ctx.exception))


class PlanDeProtection(unittest.TestCase):
    """Les appels à icacls, jamais lancés ici : le plan est une fonction pure."""

    def setUp(self):
        self.racine = faire_racine()
        self.addCleanup(shutil.rmtree, self.racine, ignore_errors=True)
        ecrire_config(self.racine, port=8000, dossier_pdf="bilans")
        self.config = installation.lire_config(self.racine)

    def plan(self, bilans=None):
        fichiers = [os.path.join(self.racine, n) for n in sorted(os.listdir(self.racine))
                    if os.path.isfile(os.path.join(self.racine, n))]
        secrets_ = installation.fichiers_secrets(self.racine, self.config)
        ordinaires = [f for f in fichiers if f not in secrets_]
        return installation.plan_de_protection(self.racine, ordinaires, bilans)

    def test_fournitures_est_remis_a_zero_et_a_un_proprietaire_sur(self):
        # C3-T3d2 : `certificat` y lit les roues qu'il exécute en administrateur.
        dossier = os.path.join(self.racine, "fournitures")
        plan = installation.plan_de_protection(self.racine, [], None, dossier)
        admins = installation._sid(serveur.SID_ADMINISTRATEURS)
        self.assertIn([dossier, "/reset", "/T", "/Q"], plan)
        self.assertIn([dossier, "/setowner", admins, "/T", "/Q"], plan)
        self.assertLess(plan.index([dossier, "/reset", "/T", "/Q"]),
                        plan.index([dossier, "/setowner", admins, "/T", "/Q"]))
        sans = installation.plan_de_protection(self.racine, [], None)
        self.assertFalse([a for a in sans if a[0] == dossier])

    def test_la_racine_d_abord_jamais_en_recursif(self):
        plan = self.plan()
        self.assertEqual(plan[0][0], self.racine)
        for arguments in plan:
            if arguments[0] == self.racine:
                self.assertNotIn("/T", arguments)
        # La remise à zéro (non récursive) ôte l'entrée du créateur, puis l'héritage est coupé.
        self.assertEqual(plan[0], [self.racine, "/reset"])
        self.assertIn("/inheritance:r", plan[1])

    def test_aucune_commande_ne_touche_mise_a_jour(self):
        # M8 : « reset » sur la racine rendrait mise-a-jour\ « non de confiance » :
        # maj.py le viderait, sauvegarde de retour arrière comprise.
        for arguments in self.plan(os.path.join(self.racine, "bilans")):
            self.assertNotIn("mise-a-jour", " ".join(arguments))

    def test_remise_a_zero_recursive_sur_serveur_et_formulaire_seulement(self):
        recursives = [a[0] for a in self.plan() if "/reset" in a and "/T" in a]
        self.assertEqual(recursives, [os.path.join(self.racine, "serveur"),
                                      os.path.join(self.racine, "formulaire")])

    def test_des_sid_et_jamais_de_noms(self):
        for arguments in self.plan(os.path.join(self.racine, "bilans")):
            for argument in arguments[1:]:
                if ":" in argument and not argument.startswith("/"):
                    self.assertTrue(argument.startswith("*S-1-5-"), argument)
        # Sans les chemins (ceux d'un lanceur contiennent « Users »).
        texte = " ".join(" ".join(a[1:]) for a in self.plan())
        for nom in ("Administrators", "Administrateurs", "SYSTEM", "Users", "Utilisateurs"):
            self.assertNotIn(nom, texte)

    def test_le_plan_ne_nomme_aucun_secret(self):
        # C3-T3e e3 : les secrets se réservent en une opération, hors d'`icacls`. Un `/reset` sur
        # l'un d'eux rendrait à un fichier rempli les droits hérités de la racine.
        plan = self.plan(os.path.join(self.racine, "bilans"))
        nommes = {a[0] for a in plan}
        for secret in ("config.json", "cle.pem", "autorite-cle.pem"):
            self.assertNotIn(os.path.join(self.racine, secret), nommes, secret)
        # Témoin : le certificat public, lui, y est.
        self.assertIn(os.path.join(self.racine, "certificat.pem"), nommes)

    def test_le_descripteur_des_secrets_est_pour_sy_et_ba_seulement(self):
        protege, motif = serveur.sddl_est_protege(installation.SDDL_SECRET)
        self.assertTrue(protege, motif)
        # Propriétaire Administrateurs : la relecture exige un propriétaire sûr (audit C3-T3b).
        self.assertTrue(installation.SDDL_SECRET.startswith("O:BA"), installation.SDDL_SECRET)

    def test_les_noms_des_secrets_viennent_du_serveur(self):
        # Une liste recopiée ici finirait par diverger : on change les noms du serveur,
        # le plan suit.
        with unittest.mock.patch.object(serveur, "NOM_AUTORITE_CLE", "ca-privee.pem"):
            with open(os.path.join(self.racine, "ca-privee.pem"), "w") as f:
                f.write("x")
            self.config["cle_privee"] = "sous-cle.pem"
            with open(os.path.join(self.racine, "sous-cle.pem"), "w") as f:
                f.write("x")
            secrets_ = installation.fichiers_secrets(self.racine, self.config)
        noms = sorted(os.path.basename(s) for s in secrets_)
        self.assertEqual(noms, ["ca-privee.pem", "config.json", "sous-cle.pem"])

    def test_le_nom_de_la_config_vient_du_serveur(self):
        # Revue C3-T3b : « config.json » recopié protégerait un fichier qui n'existe plus
        # et laisserait le vrai (l'empreinte du mot de passe) lisible par tous.
        nouveau = os.path.join(self.racine, "reglages.json")
        with open(nouveau, "w") as f:
            f.write("{}")
        with unittest.mock.patch.object(serveur, "CONFIG", nouveau):
            self.assertEqual(installation.nom_de_la_config(), "reglages.json")
            self.assertIn(nouveau, installation.fichiers_secrets(self.racine, self.config))
            with self.assertRaises(installation.Refus):
                os.remove(os.path.join(self.racine, "reglages.json"))
                installation.lire_config(self.racine)
            self.assertNotIn("config.json", [os.path.basename(s) for s in
                                              installation.fichiers_secrets(self.racine, self.config)])

    def test_une_cle_hors_de_la_racine_n_est_pas_notre_affaire(self):
        dehors = os.path.realpath(tempfile.mkdtemp(prefix="bilan-dehors-"))
        self.addCleanup(shutil.rmtree, dehors, ignore_errors=True)
        cle = os.path.join(dehors, "cle-ailleurs.pem")
        with open(cle, "w") as f:
            f.write("x")
        self.config["cle_privee"] = cle
        self.assertNotIn(cle, installation.fichiers_secrets(self.racine, self.config))

    def test_les_bilans_gardent_la_modification_pour_les_utilisateurs(self):
        bilans = os.path.join(self.racine, "bilans")
        derniere = self.plan(bilans)[-1]
        self.assertEqual(derniere[0], bilans)
        self.assertIn("*S-1-5-32-545:(OI)(CI)M", derniere)
        self.assertFalse(any(a[0] == bilans for a in self.plan()))

    def test_les_fichiers_de_la_racine_sont_remis_a_zero_un_par_un(self):
        plan = self.plan()
        for nom in ("journal.log", "certificat.pem", "installer-demarrage.ps1"):
            self.assertIn([os.path.join(self.racine, nom), "/reset"], plan)

    def test_dossier_des_bilans_sous_la_racine(self):
        sous = os.path.join(self.racine, "bilans")
        self.assertEqual(installation.dossier_des_bilans_sous_la_racine(self.racine, sous), sous)
        self.assertIsNone(installation.dossier_des_bilans_sous_la_racine(
            self.racine, os.path.join(tempfile.gettempdir(), "ailleurs")))
        # La racine elle-même : donner « modifier » aux utilisateurs ouvrirait tout.
        self.assertIsNone(installation.dossier_des_bilans_sous_la_racine(self.racine, self.racine))
        for interdit in ("serveur", "serveur/bilans", "mise-a-jour", "mise-a-jour/x"):
            with self.subTest(interdit):
                with self.assertRaises(installation.Refus):
                    installation.dossier_des_bilans_sous_la_racine(
                        self.racine, os.path.join(self.racine, interdit))


class ProtegerRacine(unittest.TestCase):
    """`proteger_racine` avec un faux icacls : l'ordre, les refus et la relecture."""

    def setUp(self):
        self.racine = faire_racine()
        self.addCleanup(shutil.rmtree, self.racine, ignore_errors=True)
        ecrire_config(self.racine, port=8000, dossier_pdf="bilans")
        self.appels = []
        # Les réservations et les appels à icacls, dans l'ordre où ils ont eu lieu.
        self.ordre = []
        patch = unittest.mock.patch.object(installation, "est_windows", lambda: True)
        patch.start()
        self.addCleanup(patch.stop)

    def lancer_bon(self, arguments):
        self.appels.append(list(arguments))
        self.ordre.append(("icacls", arguments[0]))
        return 0

    def reserver_bon(self, chemin):
        self.ordre.append(("reservation", chemin))

    @staticmethod
    def lire_sain(chemin, recursif):
        return [(os.path.basename(chemin), "D:PAI(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)")]

    def proteger(self, **options):
        options.setdefault("lancer", self.lancer_bon)
        options.setdefault("lire", self.lire_sain)
        options.setdefault("proprietaire", lambda chemin: BA)
        options.setdefault("reserver", self.reserver_bon)
        return installation.proteger_racine(self.racine, **options)

    def secrets(self):
        return [os.path.join(self.racine, n)
                for n in ("config.json", "cle.pem", "autorite-cle.pem")]

    def test_accepte_quand_la_relecture_est_saine(self):
        nombre = self.proteger()
        self.assertEqual(nombre, len(self.ordre))
        self.assertTrue(os.path.isdir(os.path.join(self.racine, "bilans")))

    def poser_fournitures(self):
        dossier = os.path.join(self.racine, "fournitures", "roues")
        os.makedirs(dossier)
        with open(os.path.join(dossier, "x-1-py3-none-any.whl"), "wb") as f:
            f.write(b"x")
        return os.path.join(self.racine, "fournitures")

    def test_fournitures_est_protege_et_relu_quand_il_existe(self):
        # C3-T3d2 (audit) : `proteger-racine` sautait tout dossier hors serveur et formulaire.
        dossier = self.poser_fournitures()
        self.proteger()
        admins = installation._sid(serveur.SID_ADMINISTRATEURS)
        self.assertIn([dossier, "/reset", "/T", "/Q"], self.appels)
        self.assertIn([dossier, "/setowner", admins, "/T", "/Q"], self.appels)

    def test_la_relecture_refuse_un_fournitures_qui_reste_a_un_compte_ordinaire(self):
        dossier = self.poser_fournitures()

        def proprietaire(chemin):
            return UN_UTILISATEUR if chemin.startswith(dossier) else BA
        with self.assertRaises(installation.Refus) as ctx:
            self.proteger(proprietaire=proprietaire)
        self.assertIn("propriétaire non sûr", str(ctx.exception))

    def test_un_lien_dans_fournitures_est_refuse(self):
        dossier = self.poser_fournitures()
        faux = os.path.join(dossier, "roues")
        reel = installation._a_un_lien
        with unittest.mock.patch.object(installation, "_a_un_lien",
                                        lambda chemin: chemin == faux or reel(chemin)):
            with self.assertRaises(installation.Refus) as ctx:
                self.proteger()
        self.assertIn("lien", str(ctx.exception))
        self.assertEqual(self.appels, [])

    def test_sans_fournitures_rien_n_est_demande(self):
        # Un cabinet déjà installé n'a pas ce dossier : aucun appel ne le nomme.
        self.proteger()
        self.assertFalse([a for a in self.appels if "fournitures" in a[0]])

    def test_la_relecture_refuse_un_compte_qui_peut_encore_ecrire(self):
        # M1 : sans pose, ou avec une pose sans effet, le contrôle final ne se contente pas
        # de ce qu'on a demandé.
        def lire(chemin, recursif):
            if os.path.basename(chemin) == "serveur":
                return [("serveur", sddl_de(VECTEUR_DOSSIER_NEUF_SOUS_C))]
            return self.lire_sain(chemin, recursif)
        with self.assertRaises(installation.Refus) as ctx:
            self.proteger(lire=lire)
        self.assertIn("AU", str(ctx.exception))
        self.assertNotIn("\n", str(ctx.exception))

    def test_la_relecture_refuse_un_proprietaire_non_sur(self):
        with self.assertRaises(installation.Refus):
            self.proteger(proprietaire=lambda chemin: UN_UTILISATEUR)

    def test_un_secret_lisible_par_les_utilisateurs_est_refuse(self):
        def lire(chemin, recursif):
            if os.path.basename(chemin) == "config.json":
                return [("config.json", "D:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;0x1200a9;;;BU)")]
            return self.lire_sain(chemin, recursif)
        with self.assertRaises(installation.Refus) as ctx:
            self.proteger(lire=lire)
        self.assertIn("config.json", str(ctx.exception))

    def test_un_secret_qui_herite_encore_est_refuse(self):
        def lire(chemin, recursif):
            if os.path.basename(chemin) == "cle.pem":
                return [("cle.pem", "D:AI(A;ID;FA;;;SY)(A;ID;FA;;;BA)")]
            return self.lire_sain(chemin, recursif)
        with self.assertRaises(installation.Refus):
            self.proteger(lire=lire)

    def test_un_echec_d_icacls_arrete_tout(self):
        def lancer(arguments):
            self.appels.append(list(arguments))
            return 5 if len(self.appels) == 3 else 0
        with self.assertRaises(installation.Refus) as ctx:
            self.proteger(lancer=lancer)
        self.assertIn("code 5", str(ctx.exception))
        self.assertEqual(len(self.appels), 3)

    def test_des_parents_reprenables_refusent_avant_tout_effet(self):
        # M15 : le refus des parents précède la première commande icacls.
        parent = os.path.normpath(os.path.dirname(os.path.abspath(self.racine)))

        def lire(chemin, recursif):
            if os.path.normpath(chemin) == parent:
                return [("", sddl_de(VECTEUR_TEMP_DU_PROFIL))]
            return self.lire_sain(chemin, recursif)
        with self.assertRaises(installation.Refus) as ctx:
            self.proteger(lire=lire)
        self.assertIn("LA", str(ctx.exception))
        self.assertEqual(self.appels, [])
        self.assertFalse(os.path.exists(os.path.join(self.racine, "bilans")))

    def test_un_refus_apres_effet_le_dit_et_dit_comment_revenir_en_arriere(self):
        # Audit C3-T3b (moyen) : la racine restreinte gêne un `demarrer-serveur.bat` sans
        # élévation ; le message ne doit pas laisser croire que rien n'a bougé.
        refus = []
        def proprietaire(chemin):
            # Les parents sont sûrs ; ce que l'installateur a posé ne l'est pas.
            return UN_UTILISATEUR if os.path.abspath(chemin).startswith(
                os.path.abspath(self.racine)) else BA
        for options in ({"proprietaire": proprietaire},
                        {"lancer": lambda arguments: 5}):
            with self.assertRaises(installation.Refus) as ctx:
                self.proteger(**options)
            refus.append(str(ctx.exception))
        for message in refus:
            self.assertIn("modifiés", message)
            self.assertIn("/inheritance:e", message)
            self.assertIn("relancer l'installateur", message)
            self.assertNotIn("\n", message)

    def test_un_icacls_qui_expire_ou_disparait_apres_le_premier_effet_donne_le_retour_arriere(self):
        # Revue C3-T3b : `lancer_icacls` lève TimeoutExpired ou FileNotFoundError ; sans
        # enveloppe, le module sortait sur une trace Python, sans le message du retour arrière.
        for erreur in (subprocess.TimeoutExpired("icacls", 300),
                       FileNotFoundError("icacls.exe"), PermissionError("refusé")):
            appels = []

            def lancer(arguments, erreur=erreur, appels=appels):
                appels.append(arguments)
                if len(appels) > 1:
                    raise erreur
                return 0
            with self.subTest(erreur=erreur.__class__.__name__):
                with self.assertRaises(installation.Refus) as ctx:
                    self.proteger(lancer=lancer)
                message = str(ctx.exception)
                self.assertEqual(len(appels), 2)
                self.assertIn("modifiés", message)
                self.assertIn("/inheritance:e", message)
                self.assertNotIn("\n", message)

    def test_une_relecture_des_secrets_qui_expire_donne_le_retour_arriere(self):
        # Contrôle de l'auditeur après la revue : la seconde lecture d'un secret (`lire`) peut
        # dépasser le délai d'icacls ; `TimeoutExpired` sortait par une trace sans retour arrière.
        for erreur in (subprocess.TimeoutExpired("icacls", 300), OSError("icacls introuvable"),
                       ValueError("sortie illisible")):
            def lire(chemin, recursif, erreur=erreur):
                if os.path.basename(chemin) == "config.json":
                    raise erreur
                return self.lire_sain(chemin, recursif)
            with self.subTest(erreur=erreur.__class__.__name__):
                with self.assertRaises(installation.Refus) as ctx:
                    self.proteger(lire=lire)
                message = str(ctx.exception)
                self.assertIn("config.json", message)
                self.assertNotIn("icacls.exe", message)
                self.assertIn("modifiés", message)
                self.assertIn("/inheritance:e", message)
                self.assertNotIn("\n", message)

    # --- les secrets, en une opération et avant tout (C3-T3e e3) ------------------------------

    def test_les_secrets_sont_reserves_avant_le_premier_icacls(self):
        self.proteger()
        nombre = len(self.secrets())
        self.assertEqual([genre for genre, _ in self.ordre[:nombre]], ["reservation"] * nombre)
        self.assertEqual([chemin for _, chemin in self.ordre[:nombre]], self.secrets())
        self.assertNotIn("reservation", [genre for genre, _ in self.ordre[nombre:]])
        self.assertFalse(set(self.secrets()) & {a[0] for a in self.appels})

    def test_un_secret_designe_autrement_n_est_pas_remis_a_zero(self):
        # `./cle.pem` dans config.json : comparé comme du texte, `cle.pem` passait pour un fichier
        # ordinaire et le `/reset` le rouvrait après sa réservation.
        ecrire_config(self.racine, port=8000, dossier_pdf="bilans", cle_privee="./cle.pem")
        self.proteger()
        cle = os.path.join(self.racine, "cle.pem")
        self.assertNotIn(cle, [a[0] for a in self.appels])
        self.assertEqual(len([g for g, _ in self.ordre if g == "reservation"]), 3)

    def test_une_reservation_qui_echoue_refuse_sans_lancer_icacls(self):
        def reserver(chemin):
            raise OSError("SetNamedSecurityInfoW a échoué (code 5)")
        with self.assertRaises(installation.Refus) as ctx:
            self.proteger(reserver=reserver)
        message = str(ctx.exception)
        self.assertIn("config.json", message)
        self.assertIn("code 5", message)
        self.assertNotIn(self.racine, message)
        self.assertNotIn("\n", message)
        # Rien n'a été posé : un `/reset` rouvrirait des secrets qu'une installation précédente
        # avait réservés.
        self.assertNotIn("/reset", message)
        self.assertNotIn("/inheritance:e", message)
        self.assertIn("relancer l'installateur", message)
        self.assertEqual(self.appels, [])

    def test_une_reservation_qui_echoue_apres_une_autre_donne_le_retour_arriere(self):
        reserves = []

        def reserver(chemin):
            if reserves:
                raise OSError("SetNamedSecurityInfoW a échoué (code 5)")
            reserves.append(chemin)
        with self.assertRaises(installation.Refus) as ctx:
            self.proteger(reserver=reserver)
        message = str(ctx.exception)
        self.assertIn("cle.pem", message)
        self.assertIn("/inheritance:e", message)
        self.assertIn("/reset", message)
        self.assertNotIn("\n", message)
        self.assertEqual(self.appels, [])

    def test_un_secret_qui_porte_un_second_nom_est_refuse_avant_tout_effet(self):
        # Un lien dur n'est pas un lien symbolique : le `/reset` posé sur l'autre nom rendait au
        # même fichier les droits hérités, après sa réservation.
        for secret in ("config.json", "cle.pem", "autorite-cle.pem"):
            for autre in ("copie.pem", os.path.join("serveur", "x.pem")):
                with self.subTest(secret=secret, autre=autre):
                    chemin = os.path.join(self.racine, autre)
                    os.link(os.path.join(self.racine, secret), chemin)
                    with self.assertRaises(installation.Refus) as ctx:
                        self.proteger()
                    message = str(ctx.exception)
                    self.assertIn(secret, message)
                    self.assertIn("lien dur", message)
                    self.assertIn("fsutil hardlink list", message)
                    self.assertNotIn(self.racine, message)
                    self.assertNotIn("\n", message)
                    self.assertEqual(self.ordre, [])
                    os.remove(chemin)
        self.proteger()                                        # témoin : sans second nom
        self.assertTrue(self.ordre)

    def test_un_secret_range_dans_un_dossier_remis_a_zero_est_refuse_avant_tout_effet(self):
        # Le `/reset /T` de serveur, formulaire ou fournitures le rouvrirait après sa réservation.
        self.poser_fournitures()
        for sous_dossier in ("serveur", "formulaire", "fournitures"):
            with self.subTest(sous_dossier):
                with open(os.path.join(self.racine, sous_dossier, "cle-rangee.pem"), "w") as f:
                    f.write("x")
                ecrire_config(self.racine, port=8000, dossier_pdf="bilans",
                              cle_privee=sous_dossier + "/cle-rangee.pem")
                with self.assertRaises(installation.Refus) as ctx:
                    self.proteger()
                self.assertIn("cle-rangee.pem", str(ctx.exception))
                self.assertIn(sous_dossier, str(ctx.exception))
                self.assertNotIn(self.racine, str(ctx.exception))
                self.assertEqual(self.ordre, [])
                os.remove(os.path.join(self.racine, sous_dossier, "cle-rangee.pem"))

    def test_un_secret_atteint_par_un_lien_est_refuse_avant_tout_effet(self):
        # La réservation suit un lien : un sous-dossier que les parcours ne visitent pas.
        os.mkdir(os.path.join(self.racine, "cles"))
        with open(os.path.join(self.racine, "cles", "cle.pem"), "w") as f:
            f.write("x")
        ecrire_config(self.racine, port=8000, dossier_pdf="bilans", cle_privee="cles/cle.pem")
        reel = installation.liens_dans_le_chemin
        faux = os.path.join(self.racine, "cles")

        def liens(chemin):
            if serveur.chemin_contient(serveur.forme_comparable(faux),
                                       serveur.forme_comparable(chemin)):
                return [faux]
            return reel(chemin)
        with unittest.mock.patch.object(installation, "liens_dans_le_chemin", liens):
            with self.assertRaises(installation.Refus) as ctx:
                self.proteger()
        self.assertIn("lien", str(ctx.exception))
        self.assertNotIn(self.racine, str(ctx.exception))
        self.assertEqual(self.ordre, [])

    def test_jamais_de_commande_sur_mise_a_jour(self):
        self.proteger()
        for arguments in self.appels:
            self.assertNotIn("mise-a-jour", " ".join(arguments))

    @unittest.skipUnless(hasattr(os, "symlink") and os.name != "nt", "liens POSIX")
    def test_un_lien_dans_l_arbre_est_refuse_avant_tout_effet(self):
        os.symlink(tempfile.gettempdir(), os.path.join(self.racine, "serveur", "lien"))
        with self.assertRaises(installation.Refus) as ctx:
            self.proteger()
        self.assertIn("lien", str(ctx.exception))
        self.assertEqual(self.appels, [])

    @unittest.skipUnless(hasattr(os, "symlink") and os.name != "nt", "liens POSIX")
    def test_un_fichier_lien_dans_la_racine_est_refuse(self):
        os.symlink(os.path.join(self.racine, "config.json"), os.path.join(self.racine, "alias.json"))
        with self.assertRaises(installation.Refus):
            self.proteger()
        self.assertEqual(self.appels, [])

    def test_dossier_pdf_sous_formulaire_refuse_avant_tout_effet(self):
        ecrire_config(self.racine, port=8000, dossier_pdf="formulaire/bilans")
        with self.assertRaises(installation.Refus):
            self.proteger()
        self.assertEqual(self.appels, [])
        self.assertFalse(os.path.exists(os.path.join(self.racine, "formulaire", "bilans")))

    def test_dossier_pdf_hors_de_la_racine_n_est_pas_touche(self):
        dehors = os.path.realpath(tempfile.mkdtemp(prefix="bilan-dehors-"))
        self.addCleanup(shutil.rmtree, dehors, ignore_errors=True)
        ecrire_config(self.racine, port=8000, dossier_pdf=os.path.join(dehors, "bilans"))
        self.proteger()
        self.assertFalse(any(a[0].startswith(dehors) for a in self.appels))
        self.assertFalse(os.path.exists(os.path.join(dehors, "bilans")))

    def test_serveur_ou_formulaire_absent(self):
        shutil.rmtree(os.path.join(self.racine, "formulaire"))
        with self.assertRaises(installation.Refus):
            self.proteger()
        self.assertEqual(self.appels, [])


@unittest.skipUnless(os.name == "nt", "droits NTFS et icacls : Windows seulement")
class DroitsDesSecretsSousWindows(unittest.TestCase):
    """C3-T3e e3 : aucun secret n'est ouvert à un compte ordinaire, même entre deux opérations de
    `proteger_racine`. Le vrai `icacls`, sur un dossier jetable à la racine du volume : chaque
    secret est relu APRÈS CHAQUE appel, par l'argument `lancer` qui enveloppe `lancer_icacls`."""

    SECRETS = ("config.json", "cle.pem", "autorite-cle.pem")

    def setUp(self):
        import ctypes
        from test_scripts_installation import dossier_jetable_sous_le_volume
        if not ctypes.windll.shell32.IsUserAnAdmin():
            if os.environ.get("GITHUB_ACTIONS"):
                raise AssertionError("le lanceur CI devrait être administrateur : ce test ne se "
                                     "saute pas")
            self.skipTest("console administrateur requise")
        self.racine = dossier_jetable_sous_le_volume("bilan-cles-")
        self.addCleanup(shutil.rmtree, self.racine, ignore_errors=True)
        for sous in ("serveur", "formulaire"):
            os.makedirs(os.path.join(self.racine, sous))
        for nom in ("serveur/serveur.py", "formulaire/index.html", "cle.pem", "certificat.pem",
                    "autorite-cle.pem", "autorite.crt", "journal.log"):
            with open(os.path.join(self.racine, nom), "w") as f:
                f.write("x")
        ecrire_config(self.racine, port=8000, dossier_pdf="bilans")

    def secrets_ouverts(self):
        """Les secrets qu'à cet instant un compte ordinaire pourrait lire ou reprendre."""
        ouverts = []
        for nom in self.SECRETS:
            chemin = os.path.join(self.racine, nom)
            for _, sddl in installation.lire_droits_windows(chemin):
                protege, motif = serveur.sddl_est_protege(sddl)
                if not protege:
                    ouverts.append("%s : %s" % (nom, motif))
            if serveur.proprietaire_windows(chemin) not in (SY, BA):
                ouverts.append("%s : propriétaire ordinaire" % nom)
        return ouverts

    def proteger_en_relisant_apres_chaque_operation(self):
        constats, operations = [], []

        def lancer(arguments):
            code = installation.lancer_icacls(arguments)
            operations.append(arguments)
            ouverts = self.secrets_ouverts()
            if ouverts:
                constats.append("après icacls %s %s : %s" % (
                    os.path.relpath(arguments[0], self.racine), arguments[1], ", ".join(ouverts)))
            return code
        installation.proteger_racine(self.racine, lancer=lancer)
        # Témoin : sans appel observé, la liste vide ne prouverait rien.
        self.assertGreater(len(operations), 8)
        return constats

    def test_une_reinstallation_ne_rouvre_jamais_un_secret_deja_reserve(self):
        # Le cabinet en service : `installer-demarrage.ps1` rejoue `proteger-racine` sur des
        # secrets déjà réservés et déjà remplis.
        installation.proteger_racine(self.racine)
        self.assertEqual(self.secrets_ouverts(), [])
        # Témoin : la même lecture voit bien ouvert un fichier qui n'est pas un secret.
        for _, sddl in installation.lire_droits_windows(os.path.join(self.racine,
                                                                     "certificat.pem")):
            self.assertFalse(serveur.sddl_est_protege(sddl)[0], sddl)
        self.assertEqual(self.proteger_en_relisant_apres_chaque_operation(), [])

    def test_un_secret_laisse_a_un_compte_ordinaire_est_reserve_avant_tout_le_reste(self):
        # Le bac de la CI est créé par un processus élevé : sans cette pose, les secrets y
        # naîtraient aux administrateurs et la réservation passerait à vide.
        utilisateurs = "*" + installation.SID_UTILISATEURS
        for nom in self.SECRETS:
            chemin = os.path.join(self.racine, nom)
            for arguments in ([chemin, "/setowner", utilisateurs],
                              [chemin, "/grant", utilisateurs + ":F"]):
                self.assertEqual(installation.lancer_icacls(arguments), 0, arguments)
            self.assertEqual(serveur.proprietaire_windows(chemin), installation.SID_UTILISATEURS)
        self.assertEqual(self.proteger_en_relisant_apres_chaque_operation(), [])
        self.assertEqual(self.secrets_ouverts(), [])

    def test_un_second_nom_pose_avant_la_premiere_protection_est_refuse(self):
        # Sur un vrai NTFS : `os.stat` compte les noms, et rien n'est touché.
        cle = os.path.join(self.racine, "cle.pem")
        autre = os.path.join(self.racine, "serveur", "x.pem")
        os.link(cle, autre)
        self.assertEqual(os.stat(cle).st_nlink, 2)
        avant = installation.lire_droits_windows(cle)
        appels = []
        with self.assertRaises(installation.Refus) as ctx:
            installation.proteger_racine(self.racine, lancer=appels.append)
        self.assertIn("lien dur", str(ctx.exception))
        self.assertEqual(appels, [])
        self.assertEqual(installation.lire_droits_windows(cle), avant)
        os.remove(autre)                                       # témoin : le refus tenait à lui
        self.assertEqual(self.proteger_en_relisant_apres_chaque_operation(), [])

    def test_la_creation_reservee_ne_suit_ni_un_fichier_ni_un_lien_deja_la(self):
        # `CREATE_NEW` sans suivre les points de reprise : un lien posé au nom de la clé ne fait
        # rien créer à sa cible, et un fichier présent n'est pas touché.
        with self.assertRaises(OSError):
            installation.creer_fichier_reserve(os.path.join(self.racine, "cle.pem"))
        with open(os.path.join(self.racine, "cle.pem")) as f:
            self.assertEqual(f.read(), "x")
        cible = os.path.join(self.racine, "cible-du-lien.pem")
        lien = os.path.join(self.racine, "lien.pem")
        os.symlink(cible, lien)
        with self.assertRaises(OSError) as ctx:
            installation.creer_fichier_reserve(lien)
        self.assertNotIn(self.racine, str(ctx.exception))
        self.assertFalse(os.path.exists(cible))


class CommandesAEffetRefuseesHorsCabinet(unittest.TestCase):
    """8.4 de la feuille de route et §4 : hors Windows, et jamais depuis un dépôt."""

    def setUp(self):
        self.racine = faire_racine()
        self.addCleanup(shutil.rmtree, self.racine, ignore_errors=True)
        ecrire_config(self.racine, port=8000)

    def lancer(self, argv, racine=None):
        sortie, erreur = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(sortie), contextlib.redirect_stderr(erreur):
            code = installation.main(argv, racine or self.racine)
        return code, sortie.getvalue(), erreur.getvalue()

    @staticmethod
    def commande_complete(commande):
        """La commande avec les arguments qu'elle exige : un refus de la garde doit arriver
        avant l'usage, pas à sa place."""
        return [commande] + (["--adresse", "192.168.1.13"] if commande == "certificat" else [])

    def interdire_les_effets(self):
        # Tout appel au système échoue bruyamment : un refus ne lance rien.
        for nom in ("lancer_icacls", "lire_droits_windows"):
            patch = unittest.mock.patch.object(
                installation, nom, side_effect=AssertionError(nom + " appelé"))
            patch.start()
            self.addCleanup(patch.stop)

    def test_la_liste_des_commandes_a_effet(self):
        self.assertEqual(set(installation.COMMANDES_A_EFFET),
                         {"proteger-racine", "sonder-depot", "certificat"})
        self.assertFalse(set(installation.COMMANDES_A_EFFET)
                         & set(installation.COMMANDES_EN_LECTURE))

    def test_hors_windows_chaque_commande_a_effet_refuse(self):
        self.interdire_les_effets()
        with unittest.mock.patch.object(installation, "est_windows", lambda: False):
            for commande in installation.COMMANDES_A_EFFET:
                with self.subTest(commande):
                    code, sortie, _ = self.lancer(self.commande_complete(commande))
                    self.assertEqual(code, 1)
                    self.assertIn("Windows", sortie)
                    self.assertEqual(sortie.count("\n"), 1)

    def test_un_depot_git_refuse_meme_sous_windows(self):
        self.interdire_les_effets()
        os.mkdir(os.path.join(self.racine, ".git"))
        with unittest.mock.patch.object(installation, "est_windows", lambda: True):
            for commande in installation.COMMANDES_A_EFFET:
                with self.subTest(commande):
                    code, sortie, _ = self.lancer(self.commande_complete(commande))
                    self.assertEqual(code, 1)
                    self.assertIn("dépôt Git", sortie)

    def test_un_depot_git_en_fichier_refuse_aussi(self):
        # Un « worktree » ou un sous-module : .git est alors un fichier.
        with open(os.path.join(self.racine, ".git"), "w") as f:
            f.write("gitdir: ailleurs")
        with unittest.mock.patch.object(installation, "est_windows", lambda: True):
            with self.assertRaises(installation.Refus):
                installation.refuser_hors_cabinet(self.racine)

    def test_une_racine_sans_git_sous_windows_est_admise(self):
        with unittest.mock.patch.object(installation, "est_windows", lambda: True):
            installation.refuser_hors_cabinet(self.racine)

    def test_le_depot_lui_meme_est_refuse(self):
        with unittest.mock.patch.object(installation, "est_windows", lambda: True):
            with self.assertRaises(installation.Refus):
                installation.refuser_hors_cabinet(PROJET)

    def test_chaque_commande_a_effet_appelle_la_garde(self):
        # Dérivé du code : une commande ajoutée à COMMANDES_A_EFFET dont la fonction
        # ne passerait pas par la garde ferait rougir ce test.
        arbre = ast.parse(lire_texte(installation.__file__))
        fonctions = {n.name: n for n in arbre.body if isinstance(n, ast.FunctionDef)}
        for commande in installation.COMMANDES_A_EFFET:
            nom = commande.replace("-", "_")
            with self.subTest(commande):
                self.assertIn(nom, fonctions)
                appels = {n.func.id for n in ast.walk(fonctions[nom])
                          if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
                self.assertIn("refuser_hors_cabinet", appels)

    def test_controler_ne_s_execute_que_sous_windows(self):
        self.interdire_les_effets()
        with unittest.mock.patch.object(installation, "est_windows", lambda: False):
            code, sortie, _ = self.lancer(["controler", "--python", "pythonw.exe"])
        self.assertEqual(code, 1)
        self.assertIn("Windows", sortie)

    def test_usage(self):
        for argv in ([], ["inconnue"], ["controler"], ["controler", "--python"],
                     ["controler", "--autre", "x"], ["proteger-racine", "en-trop"],
                     ["sonder-depot", "x"], ["sonder-sante"], ["sonder-sante", "--port", "x"],
                     ["sonder-sante", "--port", "-1"], ["certificat"], ["certificat", "--adresse"],
                     ["certificat", "--autre", "x"], ["certificat", "--adresse", "x", "y"]):
            with self.subTest(argv=argv):
                code, sortie, erreur = self.lancer(argv)
                self.assertEqual(code, 2)
                self.assertIn("usage", erreur)
                self.assertEqual(sortie, "")


class ControlerLePoste(unittest.TestCase):
    """C3-T3d1, `controler-poste` : l'étape 2 de `preparer-poste.ps1`, sur un poste qui n'a ni
    `config.json`, ni clés. Lecture seule : le Python, puis les parents de la racine (F2)."""

    def setUp(self):
        self.racine = faire_racine()
        self.addCleanup(shutil.rmtree, self.racine, ignore_errors=True)
        # Un poste nu : rien n'est encore configuré.
        os.remove(os.path.join(self.racine, "config.json"))

    def lancer(self, argv):
        sortie, erreur = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(sortie), contextlib.redirect_stderr(erreur):
            code = installation.main(argv, self.racine)
        return code, sortie.getvalue(), erreur.getvalue()

    def espions(self, python=None, parents=None):
        appels = []

        def espion(nom, effet):
            def appel(*arguments, **options):
                appels.append((nom, arguments))
                if effet is not None:
                    raise effet
            return appel
        patchs = [
            unittest.mock.patch.object(installation, "est_windows", lambda: True),
            unittest.mock.patch.object(installation, "controler_python", espion("python", python)),
            unittest.mock.patch.object(installation, "controler_parents_de_la_racine",
                                       espion("parents-racine", parents)),
            unittest.mock.patch.object(installation, "lire_config", side_effect=AssertionError(
                "controler-poste n'exige pas config.json")),
        ]
        for patch in patchs:
            patch.start()
            self.addCleanup(patch.stop)
        return appels

    def test_la_commande_est_en_lecture_seule(self):
        self.assertIn("controler-poste", installation.COMMANDES_EN_LECTURE)
        self.assertNotIn("controler-poste", installation.COMMANDES_A_EFFET)

    def test_le_python_puis_les_parents_sans_config_json(self):
        appels = self.espions()
        code, sortie, _ = self.lancer(["controler-poste", "--python", "/p/pythonw.exe"])
        self.assertEqual(code, 0, sortie)
        self.assertEqual([nom for nom, _ in appels], ["python", "parents-racine"])
        self.assertEqual(appels[0][1], ("/p/pythonw.exe",))
        self.assertEqual(appels[1][1], (self.racine,))
        self.assertIn("Contrôles du poste", sortie)
        self.assertFalse(os.path.exists(os.path.join(self.racine, "config.json")))

    def test_un_refus_du_python_arrete_avant_les_parents(self):
        appels = self.espions(python=installation.Refus("Python modifiable"))
        code, sortie, _ = self.lancer(["controler-poste", "--python", "/p/pythonw.exe"])
        self.assertEqual(code, 1)
        self.assertIn("REFUS : Python modifiable", sortie)
        self.assertEqual([nom for nom, _ in appels], ["python"])

    def test_un_refus_des_parents_est_rendu(self):
        self.espions(parents=installation.Refus("lien dans le chemin"))
        code, sortie, _ = self.lancer(["controler-poste", "--python", "/p/pythonw.exe"])
        self.assertEqual(code, 1)
        self.assertIn("REFUS : lien dans le chemin", sortie)

    def test_hors_windows_la_commande_refuse(self):
        for nom in ("lancer_icacls", "lire_droits_windows", "controler_python"):
            patch = unittest.mock.patch.object(
                installation, nom, side_effect=AssertionError(nom + " appelé"))
            patch.start()
            self.addCleanup(patch.stop)
        with unittest.mock.patch.object(installation, "est_windows", lambda: False):
            code, sortie, _ = self.lancer(["controler-poste", "--python", "pythonw.exe"])
        self.assertEqual(code, 1)
        self.assertIn("Windows", sortie)
        self.assertEqual(sortie.count("\n"), 1)

    def test_usage(self):
        for argv in (["controler-poste"], ["controler-poste", "--python"],
                     ["controler-poste", "--autre", "x"],
                     ["controler-poste", "--python", "x", "en-trop"]):
            with self.subTest(argv=argv):
                code, sortie, erreur = self.lancer(argv)
                self.assertEqual(code, 2)
                self.assertIn("controler-poste", erreur)
                self.assertEqual(sortie, "")

    @unittest.skipUnless(hasattr(os, "symlink") and os.name != "nt", "liens POSIX")
    def test_un_lien_dans_le_chemin_de_la_racine_est_refuse_par_la_vraie_commande(self):
        # F2 par `main` : seuls `est_windows` et le contrôle du Python sont simulés ; le
        # contrôle des parents est le vrai, et refuse avant toute lecture de droits.
        dehors = os.path.realpath(tempfile.mkdtemp(prefix="bilan-lien-"))
        self.addCleanup(shutil.rmtree, dehors, ignore_errors=True)
        lien = os.path.join(dehors, "raccourci")
        os.symlink(self.racine, lien)
        for nom in ("lancer_icacls", "lire_droits_windows"):
            patch = unittest.mock.patch.object(
                installation, nom, side_effect=AssertionError(nom + " appelé"))
            patch.start()
            self.addCleanup(patch.stop)
        with unittest.mock.patch.object(installation, "est_windows", lambda: True), \
                unittest.mock.patch.object(installation, "controler_python", lambda p: None):
            sortie, erreur = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(sortie), contextlib.redirect_stderr(erreur):
                code = installation.main(["controler-poste", "--python", "/p/pythonw.exe"], lien)
        self.assertEqual(code, 1, sortie.getvalue())
        self.assertIn("raccourci", sortie.getvalue())
        self.assertIn("lien", sortie.getvalue())
        self.assertNotIn(dehors, sortie.getvalue())


def faire_roue(membres, liens=()):
    """Les octets d'une roue d'essai (un zip) : `membres` donne {nom: contenu}, `liens` des noms
    de lien symbolique. Les noms sont écrits tels quels, même un `..` ou un antislash."""
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as archive:
        for nom, contenu in membres.items():
            info = zipfile.ZipInfo("x")
            info.filename = nom          # après la construction : ZipInfo « corrige » les séparateurs
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, contenu)
        for nom in liens:
            info = zipfile.ZipInfo("x")
            info.filename = nom
            info.external_attr = 0o120777 << 16
            archive.writestr(info, "cible")
    return tampon.getvalue()


SAIN = "D:PAI(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)"
ADRESSE = "192.168.1.13"


class CertificatDuPosteNu(unittest.TestCase):
    """C3-T3d2, `installation.py certificat --adresse` : les roues épinglées, leur extraction dans
    un dossier de la racine, le générateur, l'effacement. Le générateur est un faux (il écrit les
    quatre fichiers) : `GenerateurEnProcessusAPart`, dans test_poste_nu, joue le vrai ; `CertificatSousWindows`
    joue le tout sous Windows."""

    def setUp(self):
        # Un parent à soi : des épreuves comparent son contenu avant et après, et le dossier
        # temporaire commun bouge dès qu'une autre suite tourne.
        parent = tempfile.mkdtemp(prefix="bilan-certificat-")
        self.addCleanup(shutil.rmtree, parent, ignore_errors=True)
        self.racine = faire_racine(parent)
        ecrire_config(self.racine, port=8000, dossier_pdf="bilans")
        # Un poste nu : ni autorité ni clés, mais une configuration.
        for nom in ("cle.pem", "certificat.pem", "autorite-cle.pem", "autorite.crt"):
            os.remove(os.path.join(self.racine, nom))
        self.roues = {
            "cryptography-1.0-cp311-abi3-win_amd64.whl": faire_roue({
                "cryptography/__init__.py": "# faux", "cryptography/hazmat/_rust.pyd": "binaire",
                "cryptography-1.0.dist-info/METADATA": "Name: cryptography"}),
            "cffi-1.0-cp314-cp314-win_amd64.whl": faire_roue({
                "cffi/__init__.py": "# faux", "_cffi_backend.cp314-win_amd64.pyd": "binaire"}),
        }
        self.poser_les_roues(self.roues)
        self.appels = []
        self.creations = []
        patch = unittest.mock.patch.object(installation, "est_windows", lambda: True)
        patch.start()
        self.addCleanup(patch.stop)
        # Aucun effacement ne doit attendre : un dossier récalcitrant échoue vite.
        for nom, valeur in (("ESSAIS_D_EFFACEMENT", 2), ("PAUSE_D_EFFACEMENT", 0)):
            patch = unittest.mock.patch.object(installation, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)

    def poser_les_roues(self, roues, epingler=None):
        """Écrit `fournitures\\roues\\` et `epingles.json`. `epingler` : {nom: sha} pour épingler
        autre chose que ce qui est posé."""
        dossier = os.path.join(self.racine, "fournitures", "roues")
        shutil.rmtree(os.path.join(self.racine, "fournitures"), ignore_errors=True)
        os.makedirs(dossier)
        for nom, octets in roues.items():
            with open(os.path.join(dossier, nom), "wb") as f:
                f.write(octets)
        empreintes = epingler if epingler is not None else {
            nom: hashlib.sha256(octets).hexdigest() for nom, octets in roues.items()}
        self.ecrire_epingles([{"fichier": nom, "url": "https://exemple.org/" + nom,
                               "sha256": sha} for nom, sha in empreintes.items()])

    def ecrire_epingles(self, roues):
        with open(os.path.join(self.racine, "fournitures", "epingles.json"), "w",
                  encoding="utf-8") as f:
            json.dump({"version": 1, "roues": roues}, f)

    def les_roues_oubliees(self):
        return [n for n in os.listdir(self.racine) if n.startswith(".roues-")]

    # Un générateur factice : il consigne ce qu'il voit, puis écrit les quatre fichiers.
    def generateur(self, racine, dossier, adresse):
        vu = sorted(os.path.relpath(os.path.join(d, n), dossier)
                    for d, _, noms in os.walk(dossier) for n in noms)
        self.appels.append({"racine": racine, "dossier": dossier, "adresse": adresse, "vu": vu})
        for nom in ("autorite.crt", "autorite-cle.pem", "certificat.pem", "cle.pem"):
            with open(os.path.join(racine, nom), "w") as f:
                f.write("x")
        return 0, "Autorité créée : autorite.crt\n"

    def creer_cle(self, chemin):
        """Une création factice : elle consigne l'appel et pose le fichier vide. Les droits ne se
        posent pas ici (`CertificatSousWindows` les mesure sur un vrai Windows)."""
        self.creations.append(chemin)
        with open(chemin, "xb"):
            pass

    def fabriquer(self, **options):
        options.setdefault("generateur", self.generateur)
        options.setdefault("creer", self.creer_cle)
        options.setdefault("lire", lambda chemin, recursif: [(os.path.basename(chemin), SAIN)])
        options.setdefault("proprietaire", lambda chemin: BA)
        return installation.certificat(ADRESSE, self.racine, **options)

    # --- le chemin nominal ---------------------------------------------------------

    def test_les_roues_sont_extraites_pour_le_generateur_puis_effacees(self):
        sortie = self.fabriquer()
        self.assertIn("Autorité créée", sortie)
        self.assertEqual(len(self.appels), 1)
        appel = self.appels[0]
        self.assertEqual(appel["adresse"], ADRESSE)
        self.assertEqual(appel["racine"], self.racine)
        self.assertEqual(appel["vu"], sorted([
            os.path.join("cffi", "__init__.py"), "_cffi_backend.cp314-win_amd64.pyd",
            os.path.join("cryptography", "__init__.py"),
            os.path.join("cryptography", "hazmat", "_rust.pyd"),
            os.path.join("cryptography-1.0.dist-info", "METADATA")]))
        # Rien ne reste : ni le dossier des roues, ni une roue extraite.
        self.assertEqual(self.les_roues_oubliees(), [])
        self.assertFalse(os.path.exists(appel["dossier"]))

    def test_le_dossier_temporaire_est_a_la_racine_et_jamais_dans_temp(self):
        # M-d2.4 : un dossier sous %TEMP% serait inscriptible par la session ordinaire, qui y
        # remplacerait une roue entre son extraction et son exécution en administrateur.
        self.fabriquer()
        dossier = self.appels[0]["dossier"]
        self.assertEqual(os.path.dirname(dossier), self.racine)
        self.assertTrue(os.path.basename(dossier).startswith(installation.PREFIXE_DES_ROUES))
        # Le même verrou, posé autrement : le parent du dossier n'est pas le dossier temporaire du
        # système (la racine d'essai est elle-même sous lui, donc seul le PARENT du dossier
        # l'écarte). Rouge si le dossier naît dans %TEMP%.
        self.assertNotEqual(serveur.forme_comparable(os.path.dirname(dossier)),
                            serveur.forme_comparable(tempfile.gettempdir()))

    def test_la_fonction_ne_passe_jamais_par_le_dossier_temporaire_du_systeme(self):
        arbre = ast.parse(lire_texte(installation.__file__))
        fonction = next(n for n in arbre.body
                        if isinstance(n, ast.FunctionDef) and n.name == "certificat")
        noms = {n.id for n in ast.walk(fonction) if isinstance(n, ast.Name)}
        self.assertNotIn("tempfile", noms)
        # Jamais `extractall` : chaque membre est jugé avant d'être écrit.
        self.assertNotIn("extractall",
                         {n.attr for n in ast.walk(arbre) if isinstance(n, ast.Attribute)})

    def test_un_dossier_dont_les_droits_sont_en_trop_est_refuse_avant_toute_extraction(self):
        # M-d2.4 : « dossier temporaire jugé ». La racine non protégée (étape 5 sautée) donne
        # au dossier neuf les droits des comptes ordinaires : refus, avant d'y écrire une roue.
        def lire(chemin, recursif):
            if os.path.basename(chemin).startswith(installation.PREFIXE_DES_ROUES):
                return [(os.path.basename(chemin), "D:AI(A;OICIID;0x1301bf;;;AU)(A;OICIID;FA;;;SY)")]
            return [(os.path.basename(chemin), SAIN)]
        with unittest.mock.patch.object(installation, "extraire_une_roue") as extraire:
            with self.assertRaises(installation.Refus) as ctx:
                self.fabriquer(lire=lire)
        self.assertIn("proteger-racine", str(ctx.exception))
        extraire.assert_not_called()
        self.assertEqual(self.appels, [])
        self.assertEqual(self.les_roues_oubliees(), [])

    def test_un_proprietaire_non_sur_du_dossier_est_refuse(self):
        with self.assertRaises(installation.Refus):
            self.fabriquer(proprietaire=lambda chemin: UN_UTILISATEUR)
        self.assertEqual(self.appels, [])
        self.assertEqual(self.les_roues_oubliees(), [])

    # --- fournitures\\ : ce que `certificat` lit pour décider de ce qu'il exécute (audit C3-T3d2) ---

    def sous_fournitures(self, chemin):
        base = os.path.join(self.racine, "fournitures")
        return chemin == base or chemin.startswith(base + os.sep)

    def refuse_sans_rien_lire(self, **options):
        """`certificat` doit refuser AVANT d'ouvrir `epingles.json` : la lecture elle-même est
        ce que l'on protège."""
        with unittest.mock.patch.object(installation, "lire_roues_epinglees") as lecture:
            with self.assertRaises(installation.Refus) as ctx:
                self.fabriquer(**options)
        lecture.assert_not_called()
        self.assertEqual(self.appels, [])
        self.assertEqual(self.creations, [])
        self.assertEqual(self.les_roues_oubliees(), [])
        return str(ctx.exception)

    def test_un_proprietaire_ordinaire_de_fournitures_est_refuse_avant_toute_lecture(self):
        # Le paquet décompressé sans élévation : `fournitures\\` a pour propriétaire le compte
        # ordinaire, qui se redonne l'écriture et remplace épingles ET roues. Seul ce dossier a un
        # propriétaire non sûr : le test rougit si `certificat` ne le juge pas LUI.
        message = self.refuse_sans_rien_lire(
            proprietaire=lambda chemin: UN_UTILISATEUR if self.sous_fournitures(chemin) else BA)
        self.assertIn("fournitures", message)
        self.assertIn("propriétaire non sûr", message)

    def test_un_compte_ordinaire_qui_peut_ecrire_dans_fournitures_est_refuse(self):
        def lire(chemin, recursif):
            if self.sous_fournitures(chemin):
                return [("fournitures", sddl_de(VECTEUR_DOSSIER_NEUF_SOUS_C))]
            return [(os.path.basename(chemin), SAIN)]
        message = self.refuse_sans_rien_lire(lire=lire)
        self.assertIn("fournitures", message)
        self.assertNotIn("\n", message)

    def test_une_racine_que_l_on_peut_reprendre_est_refusee(self):
        # Renommer `fournitures\\` suffirait : la racine elle-même est jugée.
        message = self.refuse_sans_rien_lire(
            proprietaire=lambda chemin: UN_UTILISATEUR if chemin == self.racine else BA)
        self.assertIn("propriétaire non sûr", message)

    def test_un_parent_que_l_on_peut_reprendre_est_refuse_avant_toute_lecture(self):
        # Renommer le dossier qui porte la racine suffirait à poser une autre `fournitures\\`.
        parent = os.path.dirname(self.racine)
        message = self.refuse_sans_rien_lire(
            proprietaire=lambda chemin: UN_UTILISATEUR if chemin == parent else BA)
        self.assertIn("sous un dossier", message)

    def test_un_lien_sur_le_chemin_de_fournitures_est_refuse_avant_toute_lecture(self):
        # Sans lien POSIX sous Windows : le prédicat du module est simulé comme ailleurs.
        faux = os.path.join(self.racine, "fournitures")
        with unittest.mock.patch.object(installation, "liens_dans_le_chemin",
                                        lambda chemin: [faux]):
            message = self.refuse_sans_rien_lire()
        self.assertIn("lien", message)

    def test_fournitures_absent_est_un_refus_nomme(self):
        shutil.rmtree(os.path.join(self.racine, "fournitures"))
        with self.assertRaises(installation.Refus) as ctx:
            self.fabriquer()
        self.assertIn("fournitures", str(ctx.exception))

    # --- les clés neuves naissent réservées (audit C3-T3d2, constat faible) ------------------------

    def generateur_qui_regarde_les_cles(self, racine, dossier, adresse):
        """Au moment où le générateur est lancé, les clés doivent déjà exister, VIDES, et leurs
        droits déjà posés : c'est ce que le vrai ne peut pas faire pour lui-même."""
        vu = {}
        for nom in ("autorite-cle.pem", "cle.pem"):
            chemin = os.path.join(racine, nom)
            vu[nom] = (os.path.exists(chemin),
                       os.path.getsize(chemin) if os.path.exists(chemin) else None,
                       self.creations.count(chemin))
        self.cles_vues = vu
        return self.generateur(racine, dossier, adresse)

    def test_les_cles_sont_reservees_avant_que_le_generateur_n_y_ecrive(self):
        self.fabriquer(generateur=self.generateur_qui_regarde_les_cles)
        for nom in ("autorite-cle.pem", "cle.pem"):
            with self.subTest(nom):
                existe, taille, creations = self.cles_vues[nom]
                self.assertTrue(existe)
                self.assertEqual(taille, 0)
                # Née par la création réservée, et par elle seule.
                self.assertEqual(creations, 1)

    def cles_restantes(self):
        return [n for n in ("autorite-cle.pem", "cle.pem")
                if os.path.exists(os.path.join(self.racine, n))]

    def test_un_refus_du_generateur_ne_laisse_pas_de_cle_vide(self):
        # `installation.py certificat --adresse 8.8.8.8` lancé à la main : le générateur refuse,
        # et les deux fichiers que `reserver_les_cles` venait de créer ne restent pas.
        def refuse(racine, dossier, adresse):
            self.appels.append(1)
            return 1, "Adresse refusée\n"
        with self.assertRaises(installation.Refus):
            self.fabriquer(generateur=refuse)
        self.assertEqual(len(self.appels), 1)                    # il a bien été lancé
        self.assertEqual(self.cles_restantes(), [])
        self.assertEqual(self.les_roues_oubliees(), [])

    def test_un_refus_ne_retire_jamais_une_cle_qui_porte_quelque_chose(self):
        for nom in ("autorite.crt", "autorite-cle.pem", "cle.pem"):
            with open(os.path.join(self.racine, nom), "w") as f:
                f.write("x")
        with self.assertRaises(installation.Refus):
            self.fabriquer(generateur=lambda racine, dossier, adresse: (1, "refus\n"))
        self.assertEqual(self.cles_restantes(), ["autorite-cle.pem", "cle.pem"])

    def test_un_processus_fils_qui_ne_peut_pas_etre_lance_est_un_refus_net(self):
        # Un antivirus qui bloque python.exe : un OSError, pas un SubprocessError. La trace Python
        # ne doit pas atteindre le praticien, ni le message (et son chemin) de l'exception.
        def bloque(racine, dossier, adresse):
            raise PermissionError(13, "Accès refusé", os.path.join(racine, "python.exe"))
        with self.assertRaises(installation.Refus) as ctx:
            self.fabriquer(generateur=bloque)
        message = str(ctx.exception)
        self.assertIn("n'a pas pu être lancé", message)
        self.assertIn("PermissionError", message)
        self.assertNotIn("python.exe", message)
        self.assertNotIn("\n", message)
        self.assertEqual(self.cles_restantes(), [])
        self.assertEqual(self.les_roues_oubliees(), [])

    def test_un_delai_depasse_ne_laisse_pas_de_cle_vide(self):
        def trop_long(racine, dossier, adresse):
            raise subprocess.TimeoutExpired("python", 600)
        with self.assertRaises(installation.Refus) as ctx:
            self.fabriquer(generateur=trop_long)
        self.assertIn("délai dépassé", str(ctx.exception))
        self.assertEqual(self.cles_restantes(), [])

    def test_une_cle_vide_n_est_pas_une_cle_produite(self):
        # Un générateur qui n'écrit rien laisserait la clé vide : ce n'est pas un succès.
        def paresseux(racine, dossier, adresse):
            with open(os.path.join(racine, "certificat.pem"), "w") as f:
                f.write("x")                       # le certificat est là, la clé reste vide
            return 0, "Autorité créée\n"
        with self.assertRaises(installation.Refus) as ctx:
            self.fabriquer(generateur=paresseux)
        self.assertIn("n'a pas produit cle.pem", str(ctx.exception))
        self.assertEqual(self.cles_restantes(), [])

    def test_une_cle_qui_ne_peut_pas_naitre_reservee_refuse_avant_toute_ecriture(self):
        # La seconde création échoue : le générateur n'est pas lancé, et la première clé, déjà
        # créée, ne reste pas.
        def creer(chemin):
            if self.creations:
                raise OSError("CreateFileW a échoué (code 1307)")
            self.creer_cle(chemin)
        with self.assertRaises(installation.Refus) as ctx:
            self.fabriquer(creer=creer)
        self.assertEqual(len(self.creations), 1)
        self.assertIn("rien n'a été écrit", str(ctx.exception))
        self.assertIn("code 1307", str(ctx.exception))
        self.assertNotIn(self.racine, str(ctx.exception))
        self.assertEqual(self.appels, [])
        for nom in ("autorite-cle.pem", "cle.pem"):
            self.assertFalse(os.path.exists(os.path.join(self.racine, nom)), nom)
        self.assertEqual(self.les_roues_oubliees(), [])

    def test_des_droits_relus_trop_larges_refusent_avant_toute_ecriture(self):
        # `icacls` a rendu 0 mais la relecture montre un compte ordinaire : refus, rien écrit.
        def lire(chemin, recursif):
            if os.path.basename(chemin) == "cle.pem":
                return [("cle.pem", sddl_de(VECTEUR_DOSSIER_NEUF_SOUS_C))]
            return [(os.path.basename(chemin), SAIN)]
        with self.assertRaises(installation.Refus) as ctx:
            self.fabriquer(lire=lire)
        self.assertIn("rien n'a été écrit", str(ctx.exception))
        self.assertEqual(self.appels, [])
        self.assertFalse(os.path.exists(os.path.join(self.racine, "cle.pem")))

    def test_une_cle_neuve_lisible_d_un_compte_ordinaire_refuse_avant_toute_ecriture(self):
        # `defauts_de_droits` ne juge que l'écriture : une clé née sous les droits hérités de la
        # racine protégée (lecture des utilisateurs), ou encore héritée, passait la relecture.
        for nom, sddl in (("lecture en trop", "D:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;0x1200a9;;;BU)"),
                          ("encore héritée", "D:AI(A;ID;FA;;;SY)(A;ID;FA;;;BA)")):
            with self.subTest(nom):
                def lire(chemin, recursif, sddl=sddl):
                    if os.path.basename(chemin) == "cle.pem":
                        return [("cle.pem", sddl)]
                    return [(os.path.basename(chemin), SAIN)]
                with self.assertRaises(installation.Refus) as ctx:
                    self.fabriquer(lire=lire)
                message = str(ctx.exception)
                self.assertIn("rien n'a été écrit", message)
                self.assertIn("cle.pem", message)
                self.assertNotIn(self.racine, message)
                self.assertEqual(self.appels, [])
                self.assertEqual(self.cles_restantes(), [])

    def test_une_autorite_existante_n_a_pas_sa_cle_touchee(self):
        # Seule `cle.pem` est refaite : la clé de l'autorité, déjà réservée par proteger-racine,
        # n'est ni recréée ni vidée, et sa présence seule ferait refuser le générateur.
        with open(os.path.join(self.racine, "autorite.crt"), "w") as f:
            f.write("x")
        with open(os.path.join(self.racine, "autorite-cle.pem"), "w") as f:
            f.write("x")
        self.fabriquer(generateur=self.generateur_qui_regarde_les_cles)
        self.assertEqual(self.cles_vues["autorite-cle.pem"][2], 0)
        self.assertEqual(self.cles_vues["autorite-cle.pem"][1], 1)       # intacte, non vide
        self.assertEqual(self.cles_vues["cle.pem"][1], 0)

    def test_une_autorite_a_moitie_posee_ne_cree_pas_de_cle_de_plus(self):
        # Un certificat d'autorité sans sa clé : le vrai générateur refuse (« incomplète »).
        # Créer la clé ici, vide, ferait croire à une autorité complète.
        with open(os.path.join(self.racine, "autorite.crt"), "w") as f:
            f.write("x")
        if os.path.exists(os.path.join(self.racine, "autorite-cle.pem")):
            os.remove(os.path.join(self.racine, "autorite-cle.pem"))
        vu = {}

        def regarde(racine, dossier, adresse):
            vu["cle"] = os.path.exists(os.path.join(racine, "autorite-cle.pem"))
            return 0, "refus simulé\n"
        with self.assertRaises(installation.Refus):
            self.fabriquer(generateur=regarde)
        self.assertFalse(vu["cle"])

    # --- les roues épinglées -------------------------------------------------------------

    def test_une_empreinte_fausse_refuse_sans_rien_extraire(self):
        # M-d2.3 : sans la vérification des empreintes, ce test passerait.
        un_nom = sorted(self.roues)[0]
        fausses = {nom: hashlib.sha256(octets).hexdigest() for nom, octets in self.roues.items()}
        fausses[un_nom] = fausses[un_nom][:-1] + ("0" if fausses[un_nom][-1] != "0" else "1")
        self.poser_les_roues(self.roues, epingler=fausses)
        with unittest.mock.patch.object(installation, "extraire_une_roue") as extraire:
            with self.assertRaises(installation.Refus) as ctx:
                self.fabriquer()
        self.assertIn("empreinte", str(ctx.exception))
        self.assertIn(un_nom, str(ctx.exception))
        extraire.assert_not_called()
        self.assertEqual(self.appels, [])
        self.assertEqual(self.les_roues_oubliees(), [])

    def test_un_fichier_en_trop_refuse(self):
        with open(os.path.join(self.racine, "fournitures", "roues", "autre.whl"), "wb") as f:
            f.write(b"x")
        with self.assertRaises(installation.Refus) as ctx:
            self.fabriquer()
        self.assertIn("autre.whl", str(ctx.exception))
        self.assertIn("pas épinglé", str(ctx.exception))
        self.assertEqual(self.appels, [])

    def test_une_roue_manquante_refuse(self):
        os.remove(os.path.join(self.racine, "fournitures", "roues", sorted(self.roues)[0]))
        with self.assertRaises(installation.Refus) as ctx:
            self.fabriquer()
        self.assertIn("manque", str(ctx.exception))
        self.assertEqual(self.appels, [])

    def test_un_dossier_des_roues_absent_refuse(self):
        shutil.rmtree(os.path.join(self.racine, "fournitures", "roues"))
        with self.assertRaises(installation.Refus):
            self.fabriquer()

    def test_une_roue_qui_est_un_dossier_refuse(self):
        chemin = os.path.join(self.racine, "fournitures", "roues", sorted(self.roues)[0])
        os.remove(chemin)
        os.mkdir(chemin)
        with self.assertRaises(installation.Refus):
            self.fabriquer()

    @unittest.skipUnless(hasattr(os, "symlink") and os.name != "nt", "liens POSIX")
    def test_une_roue_qui_est_un_lien_refuse(self):
        chemin = os.path.join(self.racine, "fournitures", "roues", sorted(self.roues)[0])
        os.remove(chemin)
        os.symlink(os.path.join(self.racine, "serveur", "serveur.py"), chemin)
        with self.assertRaises(installation.Refus):
            self.fabriquer()
        self.assertEqual(self.appels, [])

    def test_une_roue_trop_grosse_refuse_sans_etre_lue(self):
        with unittest.mock.patch.object(installation, "TAILLE_MAXIMALE_D_UNE_ROUE", 10):
            with self.assertRaises(installation.Refus):
                self.fabriquer()

    def test_les_epingles_mal_formees_refusent(self):
        valides = [{"fichier": "a-1-py3-none-any.whl", "url": "https://x.org/a.whl",
                    "sha256": "a" * 64}]
        cas = {
            "aucune roue": [],
            "pas une liste": {},
            "pas un objet": ["a.whl"],
            "nom avec séparateur": [dict(valides[0], fichier="../a-1-py3-none-any.whl")],
            "nom avec antislash": [dict(valides[0], fichier="x\\a.whl")],
            "pas une roue": [dict(valides[0], fichier="a-1.zip")],
            "empreinte en majuscules": [dict(valides[0], sha256="A" * 64)],
            "empreinte trop courte": [dict(valides[0], sha256="a" * 63)],
            "empreinte absente": [{"fichier": "a-1-py3-none-any.whl"}],
            "doublon": valides + [dict(valides[0], fichier="A-1-py3-none-any.whl")],
        }
        for nom, roues in cas.items():
            with self.subTest(nom):
                self.ecrire_epingles(roues)
                with self.assertRaises(installation.Refus):
                    installation.lire_roues_epinglees(self.racine)
        self.ecrire_epingles(valides)                       # témoin
        self.assertEqual(installation.lire_roues_epinglees(self.racine),
                         [("a-1-py3-none-any.whl", "a" * 64)])

    def test_des_epingles_absentes_ou_illisibles_refusent(self):
        chemin = os.path.join(self.racine, "fournitures", "epingles.json")
        for contenu in (None, "{pas du json", "[]", '{"roues": "x"}'):
            with self.subTest(contenu=contenu):
                if contenu is None:
                    os.remove(chemin)
                else:
                    with open(chemin, "w", encoding="utf-8") as f:
                        f.write(contenu)
                with self.assertRaises(installation.Refus):
                    installation.lire_roues_epinglees(self.racine)

    # --- l'extraction -----------------------------------------------------------------------

    def refuse_a_l_extraction(self, roue, fragment="interdit"):
        """Une roue épinglée (donc d'empreinte juste) dont l'extraction doit refuser, sans que
        rien ne sorte du dossier et sans rien laisser derrière."""
        self.poser_les_roues({"mauvaise-1-py3-none-any.whl": roue})
        del self.appels[:]            # une sous-épreuve précédente a pu lancer le faux générateur
        avant = sorted(os.listdir(os.path.dirname(self.racine)))
        with self.assertRaises(installation.Refus) as ctx:
            self.fabriquer()
        self.assertIn(fragment, str(ctx.exception))
        self.assertEqual(self.appels, [])
        self.assertEqual(self.les_roues_oubliees(), [])
        self.assertEqual(sorted(os.listdir(os.path.dirname(self.racine))), avant)
        return str(ctx.exception)

    def test_un_membre_qui_sort_du_dossier_refuse(self):
        # `../x` : le seul cas que le contrat nomme, et le plus classique.
        self.refuse_a_l_extraction(faire_roue({"../x": "pas ici"}))
        self.assertFalse(os.path.exists(os.path.join(self.racine, "x")))
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.racine), "x")))

    def test_chaque_forme_de_chemin_interdit_refuse(self):
        formes = {
            "dossier parent au milieu": "a/../../x",
            "absolu": "/x",
            "volume": "C:/x",
            "flux de données": "a:flux",
            "antislash": "a\\b",
            "composant vide": "a//b",
            "point": "a/./b",
            "joker": "a*b",
            "caractère de contrôle": "a\x01b",
        }
        for nom, membre in formes.items():
            with self.subTest(nom):
                self.refuse_a_l_extraction(faire_roue({membre: "x"}))

    def test_un_lien_symbolique_dans_une_roue_refuse(self):
        self.refuse_a_l_extraction(faire_roue({"a/b.py": "x"}, liens=["a/lien"]), "lien symbolique")

    def test_un_fichier_ecrit_deux_fois_refuse_au_lieu_d_ecraser(self):
        roues = {"a-1-py3-none-any.whl": faire_roue({"a/__init__.py": "premier"}),
                 "b-1-py3-none-any.whl": faire_roue({"a/__init__.py": "second"})}
        self.poser_les_roues(roues)
        with self.assertRaises(installation.Refus):
            self.fabriquer()
        self.assertEqual(self.appels, [])
        self.assertEqual(self.les_roues_oubliees(), [])

    def test_une_extraction_demesuree_refuse(self):
        with unittest.mock.patch.object(installation, "TAILLE_MAXIMALE_EXTRAITE", 10):
            self.refuse_a_l_extraction(faire_roue({"a.py": "x" * 100}), "trop de données")

    def test_trop_de_membres_refuse(self):
        with unittest.mock.patch.object(installation, "MEMBRES_MAXIMUM", 1):
            self.refuse_a_l_extraction(faire_roue({"a.py": "x", "b.py": "y"}), "trop de fichiers")

    def test_une_archive_illisible_refuse(self):
        # Des octets qui ne sont pas un zip, mais dont l'empreinte est celle qui est épinglée.
        self.refuse_a_l_extraction(b"ceci n'est pas une archive", "archive lisible")

    def test_une_archive_au_contenu_corrompu_refuse(self):
        brute = bytearray(faire_roue({"a.py": "contenu à corrompre " * 50}))
        position = brute.index(b"a.py") + len(b"a.py") + 4
        brute[position] ^= 0xFF
        self.refuse_a_l_extraction(bytes(brute), "archive lisible")

    # --- l'effacement, quoi qu'il arrive -----------------------------------------------------------

    def test_le_dossier_est_efface_meme_si_le_generateur_leve(self):
        # M-d2.5 : sans le `finally`, un échec laisse les roues (du code) à la racine.
        def generateur(racine, dossier, adresse):
            self.appels.append(dossier)
            raise RuntimeError("le générateur a planté")
        with self.assertRaises(RuntimeError):
            self.fabriquer(generateur=generateur)
        self.assertEqual(len(self.appels), 1)
        self.assertEqual(self.les_roues_oubliees(), [])
        self.assertFalse(os.path.exists(self.appels[0]))

    def test_le_dossier_est_efface_apres_un_delai_depasse(self):
        def generateur(racine, dossier, adresse):
            raise subprocess.TimeoutExpired("generer_autorite", 1)
        with self.assertRaises(installation.Refus) as ctx:
            self.fabriquer(generateur=generateur)
        self.assertIn("délai", str(ctx.exception))
        self.assertEqual(self.les_roues_oubliees(), [])

    def test_le_dossier_est_efface_apres_un_refus_du_generateur(self):
        def generateur(racine, dossier, adresse):
            return 1, "Adresse refusée\n"
        with self.assertRaises(installation.Refus):
            self.fabriquer(generateur=generateur)
        self.assertEqual(self.les_roues_oubliees(), [])

    def test_un_dossier_qui_ne_s_efface_pas_est_un_refus_et_non_un_succes(self):
        with unittest.mock.patch.object(installation.shutil, "rmtree", lambda *a, **k: None):
            with self.assertRaises(installation.Refus) as ctx:
                self.fabriquer()
        self.assertIn("effacé", str(ctx.exception))

    def test_un_dossier_laisse_par_une_execution_interrompue_est_efface_d_abord(self):
        reste = os.path.join(self.racine, ".roues-0123456789abcdef")
        os.makedirs(os.path.join(reste, "cryptography"))
        with open(os.path.join(reste, "cryptography", "__init__.py"), "w") as f:
            f.write("# code laissé")
        self.fabriquer()
        self.assertFalse(os.path.exists(reste))
        self.assertEqual(self.les_roues_oubliees(), [])

    @unittest.skipUnless(hasattr(os, "symlink") and os.name != "nt", "liens POSIX")
    def test_un_lien_nomme_comme_un_dossier_de_roues_refuse_sans_etre_suivi(self):
        cible = os.path.realpath(tempfile.mkdtemp(prefix="bilan-cible-"))
        self.addCleanup(shutil.rmtree, cible, ignore_errors=True)
        with open(os.path.join(cible, "precieux.txt"), "w") as f:
            f.write("x")
        os.symlink(cible, os.path.join(self.racine, ".roues-lien"))
        with self.assertRaises(installation.Refus) as ctx:
            self.fabriquer()
        self.assertIn(".roues-lien", str(ctx.exception))
        self.assertTrue(os.path.exists(os.path.join(cible, "precieux.txt")))

    # --- le générateur ----------------------------------------------------------------------------

    def test_un_echec_du_generateur_ne_repete_pas_l_adresse(self):
        def generateur(racine, dossier, adresse):
            return 1, "Adresse refusée : %s n'est ni privée ni de bouclage.\n" % adresse
        with self.assertRaises(installation.Refus) as ctx:
            self.fabriquer(generateur=generateur)
        message = str(ctx.exception)
        self.assertNotIn(ADRESSE, message)
        self.assertIn("<adresse>", message)
        self.assertNotIn("\n", message)

    def test_des_roues_incompletes_sont_nommees_comme_telles(self):
        def generateur(racine, dossier, adresse):
            return 1, "Module manquant.  Installez-le :  python3 -m pip install cryptography\n"
        with self.assertRaises(installation.Refus) as ctx:
            self.fabriquer(generateur=generateur)
        self.assertIn("ne suffisent pas", str(ctx.exception))
        self.assertNotIn("pip", str(ctx.exception))

    def test_un_generateur_qui_ne_produit_pas_les_fichiers_attendus_refuse(self):
        def generateur(racine, dossier, adresse):
            return 0, "ok\n"
        with self.assertRaises(installation.Refus) as ctx:
            self.fabriquer(generateur=generateur)
        self.assertIn("n'a pas produit", str(ctx.exception))

    def test_le_generateur_lance_est_celui_de_la_racine_donnee(self):
        # Le fils importe `generer_autorite` du dossier `serveur` de la RACINE, non de celui
        # d'où ce module a été lancé : un bac d'essai ne doit jamais écrire ailleurs que chez lui.
        appels = []

        def faux_run(commande, **options):
            appels.append((commande, options))
            return subprocess.CompletedProcess(commande, 0, stdout="ok".encode("utf-8"))
        with unittest.mock.patch.object(installation.subprocess, "run", faux_run):
            code, sortie = installation.lancer_le_generateur(self.racine, "/roues", ADRESSE)
        self.assertEqual((code, sortie), (0, "ok"))
        commande, options = appels[0]
        self.assertEqual(commande[:5], [sys.executable, "-I", "-B", "-X", "utf8"])
        self.assertEqual(commande[-3:], [os.path.join(self.racine, "serveur"), "/roues", ADRESSE])
        self.assertNotEqual(commande[-3], installation.DOSSIER_SCRIPT)
        self.assertEqual(options["cwd"], self.racine)

    def test_le_programme_du_fils_n_importe_que_le_generateur_et_met_les_roues_en_dernier(self):
        arbre = ast.parse(installation.CODE_DU_GENERATEUR)
        importes = {a.name for n in ast.walk(arbre) if isinstance(n, ast.Import) for a in n.names}
        self.assertEqual(importes, {"sys", "generer_autorite"})
        code = installation.CODE_DU_GENERATEUR
        self.assertLess(code.index("insert(0, sys.argv[1])"), code.index("append(sys.argv[2])"))
        self.assertLess(code.index("append(sys.argv[2])"), code.index("import generer_autorite"))

    # --- ce qui est conservé --------------------------------------------------------------------------

    def poser_un_certificat(self, jours=100, adresses=None, sans=()):
        for nom in ("autorite.crt", "autorite-cle.pem", "certificat.pem", "cle.pem"):
            chemin = os.path.join(self.racine, nom)
            if nom in sans:
                if os.path.exists(chemin):
                    os.remove(chemin)
            else:
                with open(chemin, "w") as f:
                    f.write("x")
        lu = {"expire_le": datetime.datetime.now(datetime.timezone.utc)
              + datetime.timedelta(days=jours),
              "adresses": tuple(ipaddress_de(a) for a in (adresses or [ADRESSE, "127.0.0.1"]))}
        patch = unittest.mock.patch.object(serveur, "lire_certificat", lambda chemin: lu)
        patch.start()
        self.addCleanup(patch.stop)

    def test_un_certificat_en_place_pour_cette_adresse_est_conserve(self):
        self.poser_un_certificat()
        # Sans roues, sans epingles : le saut ne les lit pas.
        shutil.rmtree(os.path.join(self.racine, "fournitures"))
        sortie = self.fabriquer()
        self.assertIn("Certificat existant conservé", sortie)
        self.assertEqual(self.appels, [])
        self.assertEqual(self.les_roues_oubliees(), [])

    def test_ce_qui_ne_permet_pas_de_conserver_refabrique(self):
        # Les témoins du test précédent : chacun, seul, fait fabriquer.
        cas = {
            "bientôt expiré": dict(jours=10),
            "une autre adresse": dict(adresses=["192.168.1.99", "127.0.0.1"]),
            "la clé du serveur manque": dict(sans=("cle.pem",)),
            "le certificat manque": dict(sans=("certificat.pem",)),
            "la clé de l'autorité manque": dict(sans=("autorite-cle.pem",)),
            "l'autorité manque": dict(sans=("autorite.crt",)),
        }
        for nom, options in cas.items():
            with self.subTest(nom):
                self.appels.clear()
                self.poser_un_certificat(**options)
                self.fabriquer()
                self.assertEqual(len(self.appels), 1)

    def test_un_certificat_illisible_est_refabrique(self):
        # `lire_certificat` ne lève jamais : un fichier qui n'en est pas un rend une réponse vide.
        for nom in ("autorite.crt", "autorite-cle.pem", "certificat.pem", "cle.pem"):
            with open(os.path.join(self.racine, nom), "w") as f:
                f.write("pas un certificat")
        self.fabriquer()
        self.assertEqual(len(self.appels), 1)

    # --- les refus de la commande ---------------------------------------------------------------------

    def test_une_adresse_qui_n_en_est_pas_une_refuse(self):
        for adresse in ("", "abc", "192.168.1", "192.168.1.999", "1.2.3.4; calc"):
            with self.subTest(adresse=adresse):
                with self.assertRaises(installation.Refus) as ctx:
                    installation.certificat(adresse, self.racine, generateur=self.generateur)
                self.assertNotIn(adresse or "\0", str(ctx.exception))
        self.assertEqual(self.appels, [])

    def test_sans_configuration_la_commande_refuse(self):
        # config.json d'abord : c'est l'ordre du script (l'identité précède toute clé).
        os.remove(os.path.join(self.racine, "config.json"))
        with self.assertRaises(installation.Refus) as ctx:
            self.fabriquer()
        self.assertIn("config.json", str(ctx.exception))
        self.assertEqual(self.appels, [])

    def test_la_commande_rend_le_message_et_le_code_par_main(self):
        sortie, erreur = io.StringIO(), io.StringIO()
        with unittest.mock.patch.object(installation, "lancer_le_generateur",
                                        lambda racine, dossier, adresse: (0, "Autorité créée\n")), \
                unittest.mock.patch.object(installation, "defauts_de_droits",
                                           lambda *a, **k: []), \
                unittest.mock.patch.object(installation, "defauts_de_reservation",
                                           lambda *a, **k: []), \
                unittest.mock.patch.object(installation, "creer_fichier_reserve", self.creer_cle), \
                contextlib.redirect_stdout(sortie), contextlib.redirect_stderr(erreur):
            code = installation.main(["certificat", "--adresse", ADRESSE], self.racine)
        self.assertEqual(code, 1, sortie.getvalue())           # le faux générateur n'écrit pas les clés
        self.assertIn("REFUS : Le générateur n'a pas produit", sortie.getvalue())
        self.assertNotIn(ADRESSE, sortie.getvalue())


def ipaddress_de(texte):
    import ipaddress
    return ipaddress.ip_address(texte)


class ProgrammeDeSonde(unittest.TestCase):
    """`sonder_depot`, rejouée en sandbox : ce que SYSTEM fera, à la place de SYSTEM."""

    def setUp(self):
        self.racine = faire_racine()
        self.addCleanup(shutil.rmtree, self.racine, ignore_errors=True)
        patch = unittest.mock.patch.object(installation, "est_windows", lambda: True)
        patch.start()
        self.addCleanup(patch.stop)

    def test_cree_le_dossier_ecrit_puis_efface(self):
        ecrire_config(self.racine, dossier_pdf="bilans")
        installation.sonder_depot(self.racine)
        dossier = os.path.join(self.racine, "bilans")
        self.assertTrue(os.path.isdir(dossier))
        self.assertEqual(os.listdir(dossier), [])

    def test_ne_touche_pas_a_un_bilan_existant(self):
        ecrire_config(self.racine, dossier_pdf="bilans")
        os.makedirs(os.path.join(self.racine, "bilans"))
        pdf = os.path.join(self.racine, "bilans", "Bilan_2026-01-01_X.pdf")
        with open(pdf, "wb") as f:
            f.write(b"%PDF-1.4\n")
        installation.sonder_depot(self.racine)
        self.assertEqual(os.listdir(os.path.join(self.racine, "bilans")),
                         ["Bilan_2026-01-01_X.pdf"])
        with open(pdf, "rb") as f:
            self.assertEqual(f.read(), b"%PDF-1.4\n")

    def test_le_nom_de_la_sonde_est_imprevisible_et_sans_patient(self):
        ecrire_config(self.racine, dossier_pdf="bilans")
        noms = []
        vrai_open = os.open

        def espion(chemin, *a, **k):
            noms.append(os.path.basename(chemin))
            return vrai_open(chemin, *a, **k)
        with unittest.mock.patch.object(os, "open", espion):
            installation.sonder_depot(self.racine)
            installation.sonder_depot(self.racine)
        self.assertEqual(len(noms), 2)
        self.assertNotEqual(noms[0], noms[1])
        for nom in noms:
            self.assertRegex(nom, r"^\.sonde-[0-9a-f]{16}$")

    def test_dossier_impossible_a_ecrire_est_refuse(self):
        ecrire_config(self.racine, dossier_pdf="bilans")
        with unittest.mock.patch.object(os, "open", side_effect=PermissionError(13, "Accès refusé")):
            with self.assertRaises(installation.Refus) as ctx:
                installation.sonder_depot(self.racine)
        self.assertIn("SYSTEM", str(ctx.exception))

    def test_dossier_sous_formulaire_refuse_sans_rien_creer(self):
        ecrire_config(self.racine, dossier_pdf="formulaire/bilans")
        with self.assertRaises(installation.Refus):
            installation.sonder_depot(self.racine)
        self.assertFalse(os.path.exists(os.path.join(self.racine, "formulaire", "bilans")))


@unittest.skipIf(cryptography_absente(), "cryptography requis pour fabriquer les certificats")
class SondeDeSante(unittest.TestCase):
    """`/sante` jugé avec l'autorité du cabinet seule : un vrai serveur, deux autorités."""

    @classmethod
    def setUpClass(cls):
        cls.dossier, cls.port, cls.processus = demarrer_sandbox_court()
        # Une AUTRE autorité : un autre bac à sable, qui ne sert à rien d'autre.
        cls.etranger, _ = preparer_sandbox()

    @classmethod
    def tearDownClass(cls):
        cls.processus.terminate()
        try:
            cls.processus.wait(timeout=10)
        except subprocess.TimeoutExpired:
            cls.processus.kill()
            cls.processus.wait()
        if cls.processus.stdout:
            cls.processus.stdout.close()
        shutil.rmtree(cls.dossier, ignore_errors=True)
        shutil.rmtree(cls.etranger, ignore_errors=True)

    @SOUS_OPENSSL
    def test_l_autorite_du_cabinet_est_acceptee(self):
        self.assertEqual(installation.une_sonde_de_sante(self.port, self.dossier), (True, ""))
        installation.sonder_sante(self.port, self.dossier, delai=5)

    def test_une_autorite_etrangere_est_refusee_en_nommant_la_chaine(self):
        # M10 : une sonde sans `cafile` (CERT_NONE) accepterait ce serveur.
        self.assertEqual(installation.une_sonde_de_sante(self.port, self.etranger),
                         (False, "chaine"))
        with self.assertRaises(installation.Refus) as ctx:
            installation.sonder_sante(self.port, self.etranger, delai=5)
        self.assertIn("autorité", str(ctx.exception))
        self.assertIn("certificat", str(ctx.exception))

    def test_la_chaine_refusee_ne_fait_pas_attendre(self):
        pauses = []
        with self.assertRaises(installation.Refus):
            installation.sonder_sante(self.port, self.etranger, delai=30, pause=pauses.append)
        self.assertEqual(pauses, [])

    def test_autorite_absente(self):
        chemin = os.path.join(self.etranger, "autorite.crt")
        with open(chemin, "rb") as f:
            sauvegarde = f.read()
        os.remove(chemin)
        try:
            self.assertEqual(installation.une_sonde_de_sante(self.port, self.etranger),
                             (False, "autorite"))
            with self.assertRaises(installation.Refus):
                installation.sonder_sante(self.port, self.etranger, delai=2)
        finally:
            with open(chemin, "wb") as f:
                f.write(sauvegarde)

    def test_rien_n_ecoute_attend_puis_refuse(self):
        libre = port_libre()
        horloge = iter([0, 0.1, 0.7, 1.3, 1.9, 2.5])
        pauses = []
        with self.assertRaises(installation.Refus) as ctx:
            installation.sonder_sante(libre, self.dossier, delai=2, pause=pauses.append,
                                      horloge=lambda: next(horloge))
        self.assertIn("ne répond pas", str(ctx.exception))
        self.assertGreaterEqual(len(pauses), 2)

    def test_un_serveur_qui_demarre_apres_quelques_essais_est_accepte(self):
        reponses = iter([(False, "silence"), (False, "silence"), (True, "")])
        installation.sonder_sante(
            1, self.dossier, delai=30, sonde=lambda p, r: next(reponses),
            pause=lambda s: None, horloge=lambda: 0)

    def test_un_programme_qui_n_est_pas_un_serveur_tls_n_est_pas_le_notre(self):
        with socket.create_server(("127.0.0.1", 0)) as muet:
            port = muet.getsockname()[1]
            ok, motif = installation.une_sonde_de_sante(port, self.dossier, delai=1)
        self.assertFalse(ok)
        self.assertEqual(motif, "silence")

    @SOUS_OPENSSL
    def test_le_port_du_serveur_de_cette_installation_est_accepte_au_controle(self):
        # La réinstallation, serveur en marche : le port est tenu, mais par NOUS.
        self.assertFalse(installation.port_est_libre(self.port))
        installation.controler_port(self.port, self.dossier)

    def test_le_port_du_serveur_d_un_autre_cabinet_est_refuse_au_controle(self):
        with self.assertRaises(installation.Refus):
            installation.controler_port(self.port, self.etranger)

    @SOUS_OPENSSL
    def test_la_commande(self):
        sortie = io.StringIO()
        with contextlib.redirect_stdout(sortie):
            self.assertEqual(
                installation.main(["sonder-sante", "--port", str(self.port)], self.dossier), 0)
            self.assertEqual(
                installation.main(["sonder-sante", "--port", str(self.port)], self.etranger), 1)
        self.assertIn("REFUS", sortie.getvalue())


class GardesDuModule(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        with open(installation.__file__, encoding="utf-8") as f:
            cls.source = f.read()
        cls.arbre = ast.parse(cls.source)

    def test_bibliotheque_standard_seule(self):
        autorises = {"http", "json", "os", "re", "secrets", "shutil", "ssl", "stat",
                     "socket", "subprocess", "sys", "tempfile", "time", "ctypes", "serveur",
                     "datetime", "hashlib", "io", "ipaddress", "zipfile", "zlib"}
        importes = set()
        for noeud in ast.walk(self.arbre):
            if isinstance(noeud, ast.Import):
                importes |= {a.name.split(".")[0] for a in noeud.names}
            elif isinstance(noeud, ast.ImportFrom):
                importes.add((noeud.module or "").split(".")[0])
        self.assertEqual(importes - autorises, set())

    def test_tout_ce_que_l_installateur_emprunte_au_serveur_existe(self):
        # docs/architecture-serveur.md : renommer une de ces entrées casserait l'installateur
        # au cabinet, pas au développement. Dérivé de l'AST, jamais une liste recopiée.
        emprunts = {n.attr for n in ast.walk(self.arbre)
                    if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
                    and n.value.id == "serveur"}
        self.assertGreaterEqual(len(emprunts), 12)
        self.assertEqual(sorted(a for a in emprunts if not hasattr(serveur, a)), [])

    def test_un_seul_predicat_de_lien(self):
        # Revue C3-T3b : la détection de liens était écrite deux fois ; la corriger (F2 de la
        # feuille de route) en laissait une copie fausse. Un seul `S_ISLNK`, appelé des deux côtés.
        self.assertEqual(self.source.count("S_ISLNK"), 1)
        self.assertEqual(self.source.count("ATTRIBUT_POINT_DE_REPRISE)"), 1)
        appelants = set()
        for noeud in ast.walk(self.arbre):
            if isinstance(noeud, ast.FunctionDef) and noeud.name != "_est_un_lien":
                if any(isinstance(n, ast.Name) and n.id == "_est_un_lien"
                       for n in ast.walk(noeud)):
                    appelants.add(noeud.name)
        self.assertEqual(appelants, {"liens_dans_le_chemin", "_a_un_lien"})

    def test_le_predicat_de_lien_reconnait_liens_jonctions_et_points_de_montage(self):
        class Info(object):
            def __init__(self, mode, attributs=None):
                self.st_mode = mode
                if attributs is not None:
                    self.st_file_attributes = attributs
        import stat as _stat
        self.assertTrue(installation._est_un_lien(Info(_stat.S_IFLNK)))
        self.assertTrue(installation._est_un_lien(
            Info(_stat.S_IFDIR, installation.ATTRIBUT_POINT_DE_REPRISE)))
        self.assertFalse(installation._est_un_lien(Info(_stat.S_IFDIR, 0x10)))
        self.assertFalse(installation._est_un_lien(Info(_stat.S_IFREG)))

    # La largeur attendue de chaque argument puis du retour, d'après la signature de Windows :
    # P un pointeur ou un HANDLE, 4 un entier de 32 bits.
    LARGEURS_WINDOWS = {
        "ConvertStringSecurityDescriptorToSecurityDescriptorW": ("P4PP", "4"),
        "GetSecurityDescriptorOwner": ("PPP", "4"),
        "GetSecurityDescriptorDacl": ("PPPP", "4"),
        "SetNamedSecurityInfoW": ("P44PPPP", "4"),
        "CreateFileW": ("P44P44P", "P"),
        "CloseHandle": ("P", "4"),
        "LocalFree": ("P", "P"),
    }

    def test_les_prototypes_des_droits_ont_la_largeur_de_windows(self):
        # C3-T3e e3 : sans prototype, ou avec un entier à la place d'un pointeur, ctypes tronque
        # un descripteur ou une poignée à 32 bits. Les fonctions jugées sont DÉRIVÉES des appels ;
        # les prototypes sont ceux que `_api_des_droits` pose réellement, sur de fausses DLL.
        import ctypes
        fonctions = {n.name: n for n in self.arbre.body if isinstance(n, ast.FunctionDef)}
        appelees = set()
        for nom in ("_descripteur_des_secrets", "creer_fichier_reserve", "reserver_fichier"):
            for noeud in ast.walk(fonctions[nom]):
                if isinstance(noeud, ast.Call) and isinstance(noeud.func, ast.Attribute) \
                        and isinstance(noeud.func.value, ast.Name) \
                        and noeud.func.value.id in ("avance", "noyau"):
                    appelees.add(noeud.func.attr)
        self.assertEqual(sorted(appelees), sorted(self.LARGEURS_WINDOWS))

        class Fonction(object):
            argtypes = restype = None

        class Bibliotheque(object):
            def __init__(self, *arguments, **options):
                self.fonctions = {}

            def __getattr__(self, nom):
                return self.fonctions.setdefault(nom, Fonction())

        with unittest.mock.patch.object(ctypes, "WinDLL", Bibliotheque, create=True):
            _, avance, noyau, attributs = installation._api_des_droits()
        posees = dict(avance.fonctions)
        posees.update(noyau.fonctions)

        def largeur(genre):
            if genre is None:
                return "?"
            if genre in (ctypes.c_void_p, ctypes.c_wchar_p) or issubclass(genre, ctypes._Pointer):
                return "P"
            return "4" if ctypes.sizeof(genre) == 4 else "?"
        for nom, (arguments, retour) in sorted(self.LARGEURS_WINDOWS.items()):
            with self.subTest(nom):
                self.assertIsNotNone(posees[nom].argtypes)
                self.assertEqual("".join(largeur(g) for g in posees[nom].argtypes), arguments)
                self.assertEqual(largeur(posees[nom].restype), retour)
        self.assertEqual("".join(largeur(g) for _, g in attributs._fields_), "4P4")

    def test_le_serveur_n_importe_jamais_l_installateur(self):
        for nom in ("serveur.py", "maj.py", "certificat.py", "licence.py"):
            texte = lire_texte(os.path.join(PROJET, "serveur", nom))
            self.assertNotRegex(texte, r"(?m)^\s*(import|from)\s+installation\b", nom)

    def test_pas_d_assert_qui_s_evaporerait_sous_O(self):
        self.assertEqual(
            [n.lineno for n in ast.walk(self.arbre) if isinstance(n, ast.Assert)], [])

    def test_rien_n_est_ecrit_dans_un_journal(self):
        # Aucune ligne nouvelle dans journal.log ni technique.log : l'installateur
        # parle à l'écran seulement, et n'emprunte aucune fonction de journal.
        for noeud in ast.walk(self.arbre):
            if isinstance(noeud, ast.Attribute) and isinstance(noeud.value, ast.Name) \
                    and noeud.value.id == "serveur":
                self.assertFalse(noeud.attr.startswith("journaliser"), noeud.attr)
                self.assertNotIn(noeud.attr, ("JOURNAL", "TECHNIQUE", "ecrire_journal"))

    def test_aucun_caractere_hors_cp1252(self):
        # La console Windows écrit en cp1252 : un caractère absent de ce jeu fait
        # planter l'installateur au moment de dire pourquoi il refuse.
        for numero, ligne in enumerate(self.source.splitlines(), 1):
            for caractere in ligne:
                if caractere.isascii():
                    continue
                try:
                    caractere.encode("cp1252")
                except UnicodeEncodeError:
                    self.fail("installation.py:%d contient %r" % (numero, caractere))

    def test_les_refus_tiennent_sur_une_ligne_sans_adresse(self):
        motifs = re.compile(r"\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}")
        textes = [n.value for n in ast.walk(self.arbre)
                  if isinstance(n, ast.Constant) and isinstance(n.value, str)]
        for texte in textes:
            self.assertIsNone(motifs.search(texte), texte)
        for noeud in ast.walk(self.arbre):
            if (isinstance(noeud, ast.Raise) and isinstance(noeud.exc, ast.Call)
                    and getattr(noeud.exc.func, "id", "") == "Refus"):
                for sous in ast.walk(noeud.exc):
                    if isinstance(sous, ast.Constant) and isinstance(sous.value, str):
                        self.assertNotIn("\n", sous.value)

    def test_la_sonde_ne_desactive_jamais_la_verification(self):
        # Jugé sur l'arbre syntaxique : un commentaire peut nommer ce que le code ne fait pas.
        noms = {n.attr for n in ast.walk(self.arbre) if isinstance(n, ast.Attribute)}
        noms |= {n.id for n in ast.walk(self.arbre) if isinstance(n, ast.Name)}
        for interdit in ("CERT_NONE", "_create_unverified_context", "HTTPConnection",
                         "_create_stdlib_context"):
            self.assertNotIn(interdit, noms)
        for n in ast.walk(self.arbre):
            if isinstance(n, ast.Assign) and any(
                    isinstance(c, ast.Attribute) and c.attr == "check_hostname"
                    for c in n.targets):
                self.assertTrue(isinstance(n.value, ast.Constant) and n.value.value is True)
        appels = [n for n in ast.walk(self.arbre) if isinstance(n, ast.Call)
                  and getattr(n.func, "attr", "") == "create_default_context"]
        self.assertEqual(len(appels), 1)
        self.assertEqual([k.arg for k in appels[0].keywords], ["cafile"])

    def test_les_comptes_se_donnent_en_sid(self):
        for nom in ("Administrators", "Administrateurs", "SYSTEM", "Utilisateurs"):
            self.assertNotIn('"%s' % nom, self.source)


if __name__ == "__main__":
    unittest.main()
