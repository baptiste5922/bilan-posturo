"""Une politique de sécurité de contenu sur chaque réponse (contrat C6-T1).

Avant la tâche, seule la page `/etat` en HTML portait une politique, envoyée à
la main. Le formulaire, qui se construit depuis un schéma que l'atelier — et
peut-être un tiers — produira, n'avait aucune seconde barrière si une valeur
atteignait le DOM comme du HTML. La fiche de secours `index-v1.html`, elle,
porte un `onclick` en ligne : une politique stricte lui retirerait son export,
le jour même où la praticienne en a besoin (D1).

  Émission       — un seul en-tête, écrit par `end_headers`, remis à zéro par
                   requête (P1 à P3) ;
  Fiche          — `est_fiche_de_secours`, décidée sur le fichier résolu (P4) ;
  Routes         — chaque réponse d'un vrai serveur, en bac à sable (P5) ;
  Valeurs        — les quatre politiques, dérivées de ce que le formulaire
                   emploie et non recopiées (P6 à P9) ;
  Justifications — les faits sur `formulaire/` qui fondent la politique
                   (P10 à P13).

    python3 -m unittest tests.test_politique_contenu
    python3 -O -m unittest tests.test_politique_contenu

Variable d'environnement facultative `BILAN_PYTHON_CERTIFICATS` : voir
`tests/test_requetes_malformees.py`.

Bibliothèque standard seule. Pas d'`assert` nu : il s'évaporerait sous -O.
Aucun test ne touche au `journal.log` du dépôt : tout ce qui sert un
fichier tourne dans un bac à sable.
"""

import ast
import base64
import hashlib
import html.parser
import io
import os
import re
import shutil
import subprocess
import sys
import threading
import unittest
import unittest.mock

DOSSIER_TESTS = os.path.dirname(os.path.abspath(__file__))
PROJET = os.path.dirname(DOSSIER_TESTS)
sys.path.insert(0, os.path.join(PROJET, "serveur"))
sys.path.insert(0, DOSSIER_TESTS)

import serveur
from test_integration import demarrer_sandbox_court
from test_requetes_malformees import (
    INTERPRETE_CERTIFICATS, cas, chemins_des_routes, echanger, octets_de,
    peut_fabriquer_les_certificats, table_illisibles)

FORMULAIRE = os.path.join(PROJET, "formulaire")

NOMS_POLITIQUES = ("POLITIQUE_CONTENU_FORMULAIRE", "POLITIQUE_CONTENU_SECOURS",
                   "POLITIQUE_CONTENU_ETAT", "POLITIQUE_CONTENU_FERMEE")

# Le mot que le contrat appelle « source dangereuse » : aucun ne doit figurer
# dans la politique du formulaire (P7, critère A5).
SOURCES_DANGEREUSES = ("'unsafe-inline'", "'unsafe-eval'", "'unsafe-hashes'",
                       "*", "http:", "https:", "blob:")

# Les trois directives de navigation : fermées dans les quatre politiques.
DIRECTIVES_NAVIGATION = ("base-uri", "form-action", "frame-ancestors")


def lire(*morceaux):
    with open(os.path.join(PROJET, *morceaux), encoding="utf-8") as f:
        return f.read()


def politique(nom):
    """La constante du serveur, ou un échec NOMMÉ : une constante absente ne
    doit pas se lire comme une erreur de test."""
    valeur = getattr(serveur, nom, None)
    if not isinstance(valeur, str):
        raise AssertionError("serveur.{} est absente ou n'est pas une chaîne"
                             .format(nom))
    return valeur


def analyser(valeur):
    """{directive: ensemble de sources}. Une directive en double est une
    erreur : le navigateur ignorerait la seconde, et le lecteur d'audit non."""
    resultat = {}
    for morceau in valeur.split(";"):
        mots = morceau.split()
        if not mots:
            continue
        if mots[0] in resultat:
            raise AssertionError("directive en double : " + mots[0])
        resultat[mots[0]] = set(mots[1:])
    return resultat


def gestionnaire_nu(version="HTTP/1.1"):
    """Un Gestionnaire sans socket : ce que end_headers et handle_one_request
    exigent, une version de requête et deux flux en mémoire."""
    g = serveur.Gestionnaire.__new__(serveur.Gestionnaire)
    g.request_version = version
    g.wfile = io.BytesIO()
    g.rfile = io.BytesIO(b"")
    return g


def lignes_csp(brut):
    """Les en-têtes Content-Security-Policy d'une réponse brute, tous, dans
    l'ordre : un dictionnaire n'en garderait qu'un et masquerait un doublon."""
    tete = brut.partition(b"\r\n\r\n")[0].split(b"\r\n")[1:]
    trouves = []
    for ligne in tete:
        nom, _, valeur = ligne.partition(b":")
        if nom.strip().lower() == b"content-security-policy":
            trouves.append(valeur.decode("latin-1").strip())
    return trouves


# --------------------------------------------------------------------------
# Émission : un seul en-tête, remis à zéro par requête
# --------------------------------------------------------------------------

class Emission(unittest.TestCase):

    def test_p1_end_headers_ecrit_une_seule_ligne(self):
        g = gestionnaire_nu()
        g.send_response_only(200)
        g.end_headers()
        brut = g.wfile.getvalue()
        self.assertEqual(lignes_csp(b"HTTP/1.1 200 OK\r\n" + brut),
                         [politique("POLITIQUE_CONTENU_FERMEE")])

    def test_p1b_end_headers_suit_l_attribut(self):
        # La valeur vient de l'attribut, pas d'une constante figée : c'est ce
        # qui permet à autorise_lecture et à repondre_etat d'élargir.
        g = gestionnaire_nu()
        g.politique_contenu = politique("POLITIQUE_CONTENU_SECOURS")
        g.send_response_only(200)
        g.end_headers()
        self.assertEqual(lignes_csp(b"HTTP/1.1 200 OK\r\n" + g.wfile.getvalue()),
                         [politique("POLITIQUE_CONTENU_SECOURS")])

    def test_p1c_aucun_en_tete_a_la_http_0_9(self):
        # La bibliothèque n'écrit aucun en-tête à la HTTP/0.9 : ces réponses
        # ne peuvent pas porter de politique (contrat §3).
        g = gestionnaire_nu("HTTP/0.9")
        g.end_headers()
        self.assertEqual(g.wfile.getvalue(), b"")

    def test_p2_handle_one_request_remet_la_valeur_fermee(self):
        g = gestionnaire_nu()
        g.politique_contenu = politique("POLITIQUE_CONTENU_SECOURS")
        g.handle_one_request()
        self.assertEqual(g.politique_contenu,
                         politique("POLITIQUE_CONTENU_FERMEE"))

    def test_p2b_valeur_par_defaut_de_classe_fermee(self):
        self.assertEqual(serveur.Gestionnaire.politique_contenu,
                         politique("POLITIQUE_CONTENU_FERMEE"))


# --------------------------------------------------------------------------
# P3 : garde dérivée de l'arbre syntaxique
# --------------------------------------------------------------------------

def admissible(noeud):
    """Une valeur affectée à `politique_contenu` : un nom parmi les quatre
    constantes, ou une alternative entre deux de ces noms. Jamais un littéral."""
    if isinstance(noeud, ast.Name):
        return noeud.id in NOMS_POLITIQUES
    if isinstance(noeud, ast.IfExp):
        return admissible(noeud.body) and admissible(noeud.orelse)
    return False


def fonctions_englobantes(arbre):
    """{id(noeud): 'Classe.méthode' ou 'méthode' ou ''} pour tout noeud."""
    table = {}

    def visiter(noeud, nom):
        table[id(noeud)] = nom
        for enfant in ast.iter_child_nodes(noeud):
            suite = nom
            if isinstance(enfant, (ast.FunctionDef, ast.AsyncFunctionDef)):
                suite = (nom + "." if nom else "") + enfant.name
            elif isinstance(enfant, ast.ClassDef):
                suite = (nom + "." if nom else "") + enfant.name
            visiter(enfant, suite)

    visiter(arbre, "")
    return table


class GardeSyntaxique(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.arbre = ast.parse(lire("serveur", "serveur.py"))
        cls.englobante = fonctions_englobantes(cls.arbre)

    def test_p3_un_seul_send_header_de_la_politique_dans_end_headers(self):
        appels = [
            n for n in ast.walk(self.arbre)
            if isinstance(n, ast.Call)
            and getattr(n.func, "attr", None) == "send_header"
            and n.args and isinstance(n.args[0], ast.Constant)
            and isinstance(n.args[0].value, str)
            and n.args[0].value.lower() == "content-security-policy"]
        self.assertEqual(
            [self.englobante[id(n)] for n in appels],
            ["Gestionnaire.end_headers"],
            "un seul send_header de la politique, dans end_headers")

    def test_p3b_aucune_autre_occurrence_du_nom_de_l_en_tete(self):
        # Un nom d'en-tête passé par une variable, ou écrit par un autre
        # moyen que send_header, échapperait au test précédent.
        litteraux = [
            n for n in ast.walk(self.arbre)
            if isinstance(n, ast.Constant) and isinstance(n.value, str)
            and n.value.strip().lower() == "content-security-policy"]
        self.assertEqual(len(litteraux), 1)

    def test_p3c_les_affectations_n_ont_que_des_constantes_pour_valeur(self):
        vues = {}
        for n in ast.walk(self.arbre):
            cible = None
            if isinstance(n, ast.Assign):
                for c in n.targets:
                    if (isinstance(c, ast.Attribute) and c.attr == "politique_contenu") \
                            or (isinstance(c, ast.Name) and c.id == "politique_contenu"):
                        cible = c
            elif isinstance(n, (ast.AugAssign, ast.AnnAssign)):
                c = n.target
                if (isinstance(c, ast.Attribute) and c.attr == "politique_contenu") \
                        or (isinstance(c, ast.Name) and c.id == "politique_contenu"):
                    cible = c
            if cible is None:
                continue
            valeur = getattr(n, "value", None)
            self.assertTrue(
                valeur is not None and admissible(valeur),
                "ligne {} : politique_contenu reçoit autre chose qu'une des "
                "quatre constantes".format(n.lineno))
            vues[self.englobante[id(n)]] = vues.get(self.englobante[id(n)], 0) + 1
        # Témoin : une garde qui ne voit rien ne garde rien.
        attendues = {"Gestionnaire", "Gestionnaire.handle_one_request",
                     "Gestionnaire.autorise_lecture", "Gestionnaire.repondre_etat"}
        self.assertTrue(attendues <= set(vues),
                        "affectations vues : {}".format(sorted(vues)))


# --------------------------------------------------------------------------
# P4 : la fiche de secours se reconnaît au fichier résolu
# --------------------------------------------------------------------------

class FicheDeSecours(unittest.TestCase):

    def setUp(self):
        self.racine = os.path.join(os.sep, "racine", "formulaire")

    def est(self, fichier):
        self.assertTrue(callable(getattr(serveur, "est_fiche_de_secours", None)),
                        "serveur.est_fiche_de_secours est absente")
        return serveur.est_fiche_de_secours(fichier, self.racine)

    def test_p4_vrai_pour_la_fiche_et_ses_formes_normalisees(self):
        fiche = os.path.join(self.racine, "index-v1.html")
        self.assertTrue(self.est(fiche))
        self.assertTrue(self.est(os.path.join(self.racine, ".", "index-v1.html")))
        self.assertTrue(self.est(os.path.join(self.racine, "sous", "..", "index-v1.html")))

    def test_p4_faux_pour_tout_autre_fichier(self):
        for nom in ("index.html", "index-v1.html.bak", "xindex-v1.html",
                    os.path.join("sous", "index-v1.html"), "index-v1.htm"):
            with self.subTest(nom=nom):
                self.assertFalse(self.est(os.path.join(self.racine, nom)))
        self.assertFalse(self.est(os.path.join(os.sep, "ailleurs", "index-v1.html")))

    def test_p4_la_casse_suit_normcase(self):
        autre = os.path.join(self.racine, "INDEX-V1.html")
        attendu = (os.path.normcase(autre)
                   == os.path.normcase(os.path.join(self.racine, "index-v1.html")))
        self.assertEqual(self.est(autre), attendu)

    def test_p4_racine_par_defaut_est_le_formulaire(self):
        self.assertTrue(serveur.est_fiche_de_secours(
            os.path.join(serveur.FORMULAIRE, "index-v1.html")))
        self.assertFalse(serveur.est_fiche_de_secours(
            os.path.join(serveur.FORMULAIRE, "index.html")))


# --------------------------------------------------------------------------
# P6 à P9 : les valeurs
# --------------------------------------------------------------------------

def texte_du_style_de_html2canvas():
    """Le texte du `<style>` que html2canvas insère à chaque capture,
    reconstruit depuis le fichier vendorisé : les littéraux Dn, vn et xn et la
    fonction Mn qui les assemble. Un motif introuvable est un ÉCHEC, jamais un
    saut : une montée de version doit rougir ici, pas se taire."""
    source = lire("formulaire", "lib", "html2canvas.min.js")
    motif = re.compile(
        r'Dn="(?P<dn>[^"]*)",vn="(?P<vn>[^"]*)",'
        r"xn='(?P<xn>(?:[^'\\]|\\.)*)',"
        r'Mn=function\(A\)\{Sn\(A,"\."\+Dn\+":before"\+xn\+'
        r'"(?P<sep>(?:[^"\\]|\\.)*)\."\+vn\+":after"\+xn\)\}')
    trouves = motif.findall(source)
    if len(trouves) != 1:
        raise AssertionError(
            "motif Dn/vn/xn/Mn de html2canvas : {} occurrence(s) au lieu d'une"
            .format(len(trouves)))
    dn, vn, xn, sep = trouves[0]
    xn = decoder_js(xn)
    sep = decoder_js(sep)
    return "." + dn + ":before" + xn + sep + "." + vn + ":after" + xn


def decoder_js(texte):
    """Les échappements d'un littéral JS qui nous servent ; tout autre est une
    erreur, pour qu'un nouvel échappement ne passe pas pour du texte."""
    simples = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "'": "'", "\\": "\\"}
    sortie = []
    i = 0
    while i < len(texte):
        c = texte[i]
        if c != "\\":
            sortie.append(c)
            i += 1
            continue
        suivant = texte[i + 1]
        if suivant not in simples:
            raise AssertionError("échappement JS inattendu : \\" + suivant)
        sortie.append(simples[suivant])
        i += 2
    return "".join(sortie)


def hachage_sha256(texte):
    return "'sha256-" + base64.b64encode(
        hashlib.sha256(texte.encode("utf-8")).digest()).decode("ascii") + "'"


class Valeurs(unittest.TestCase):

    def test_p6_structure_des_quatre_politiques(self):
        for nom in NOMS_POLITIQUES:
            with self.subTest(politique=nom):
                directives = analyser(politique(nom))
                for d in DIRECTIVES_NAVIGATION:
                    self.assertEqual(directives.get(d), {"'none'"}, d)
                ferme = (directives.get("object-src") == {"'none'"}
                         or directives.get("default-src") == {"'none'"})
                self.assertTrue(ferme, "ni object-src 'none' ni default-src 'none'")

    def test_p6b_formes_fermees_de_etat_et_fermee(self):
        self.assertEqual(analyser(politique("POLITIQUE_CONTENU_FERMEE"))
                         .get("default-src"), {"'none'"})
        etat = analyser(politique("POLITIQUE_CONTENU_ETAT"))
        self.assertEqual(etat.get("default-src"), {"'none'"})
        self.assertEqual(etat.get("style-src"), {"'unsafe-inline'"})

    def test_p7_directives_du_formulaire(self):
        directives = analyser(politique("POLITIQUE_CONTENU_FORMULAIRE"))
        # La décision D2, transcrite une seule fois, ici.
        self.assertEqual(set(directives), {
            "default-src", "script-src", "style-src", "img-src", "object-src",
            "base-uri", "form-action", "frame-ancestors"})
        self.assertEqual(directives["default-src"], {"'self'"})
        self.assertEqual(directives["script-src"], {"'self'"})
        self.assertEqual(directives["object-src"], {"'none'"})
        self.assertEqual(directives["img-src"], {"'self'", "data:"})
        for directive, sources in directives.items():
            for source in sources:
                self.assertNotIn(source, SOURCES_DANGEREUSES, directive)
                self.assertNotIn("*", source, directive)

    def test_p8_le_hachage_est_derive_de_html2canvas(self):
        directives = analyser(politique("POLITIQUE_CONTENU_FORMULAIRE"))
        attendu = hachage_sha256(texte_du_style_de_html2canvas())
        self.assertEqual(directives["style-src"], {"'self'", attendu})

    def test_p8b_la_derivation_reproduit_le_texte_mesure(self):
        # Garde de la dérivation elle-même : le texte reconstruit contient bien
        # les deux pseudo-éléments, et rien d'autre (contrat §3).
        texte = texte_du_style_de_html2canvas()
        self.assertEqual(texte.count("!important"), 4)
        self.assertIn(":before{", texte)
        self.assertIn(":after{", texte)

    def test_p9_la_politique_de_secours_ne_charge_rien(self):
        directives = analyser(politique("POLITIQUE_CONTENU_SECOURS"))
        autorisees = {"object-src", "base-uri", "form-action", "frame-ancestors"}
        self.assertTrue(set(directives) <= autorisees,
                        "directive de chargement : {}".format(
                            sorted(set(directives) - autorisees)))
        self.assertEqual(set(directives), autorisees)


# --------------------------------------------------------------------------
# P10 à P13 : ce qui fonde la politique
# --------------------------------------------------------------------------

class Attributs(html.parser.HTMLParser):
    """Relève ce qu'une politique stricte refuserait dans une page."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.adresses = []        # valeurs de src et href
        self.evenements = []      # (balise, attribut, valeur) en on…=
        self.styles = []          # attributs style=
        self.balises_style = 0
        self.scripts_en_ligne = 0
        self.javascript = []
        self._script_courant = None
        self._texte_script = ""

    def handle_starttag(self, balise, attributs):
        if balise == "style":
            self.balises_style += 1
        if balise == "script":
            self._script_courant = dict(attributs)
            self._texte_script = ""
        for nom, valeur in attributs:
            valeur = valeur or ""
            if nom in ("src", "href"):
                self.adresses.append(valeur)
            if nom.startswith("on"):
                self.evenements.append((balise, nom, valeur))
            if nom == "style":
                self.styles.append(valeur)
            if valeur.strip().lower().startswith("javascript:"):
                self.javascript.append((balise, nom))

    def handle_data(self, donnees):
        if self._script_courant is not None:
            self._texte_script += donnees

    def handle_endtag(self, balise):
        if balise == "script" and self._script_courant is not None:
            if "src" not in self._script_courant or self._texte_script.strip():
                self.scripts_en_ligne += 1
            self._script_courant = None


def relever(*morceaux):
    page = Attributs()
    page.feed(lire(*morceaux))
    return page


def est_relative(adresse):
    """Ni schéma (http:, data:, blob:, javascript:…), ni adresse sans schéma
    (« // »). Un fragment ou un chemin simple est relatif, donc de même origine."""
    adresse = adresse.strip()
    if adresse.startswith("//"):
        return False
    return re.match(r"^[A-Za-z][A-Za-z0-9+.\-]*:", adresse) is None


class JustificationsDuFormulaire(unittest.TestCase):

    def test_p10_les_adresses_sont_toutes_relatives(self):
        for page in ("index.html", "index-v1.html"):
            with self.subTest(page=page):
                adresses = relever("formulaire", page).adresses
                self.assertTrue(adresses, "aucune adresse lue : sonde aveugle")
                for adresse in adresses:
                    self.assertTrue(est_relative(adresse), adresse)

    def test_p10b_les_fetch_litteraux_sont_relatifs(self):
        trouves = []
        motif = re.compile(r"""\bfetch\(\s*(["'`])(.*?)\1""")
        for fichier in (("formulaire", "script.js"),
                        ("formulaire", "moteur", "rendu.js")):
            trouves += [m.group(2) for m in motif.finditer(lire(*fichier))]
        # Témoin : /depot, /sante, /cabinet, version.json, schema.json.
        self.assertGreaterEqual(len(trouves), 4, trouves)
        for adresse in trouves:
            self.assertTrue(est_relative(adresse), adresse)

    def test_p10c_tout_fetch_a_un_premier_argument_litteral(self):
        # Un fetch(variable) échapperait à P10b : il doit se voir.
        non_litteraux = []
        for fichier in (("formulaire", "script.js"),
                        ("formulaire", "moteur", "rendu.js")):
            for m in re.finditer(r"\bfetch\(\s*(.)", lire(*fichier)):
                if m.group(1) not in "\"'`":
                    non_litteraux.append(fichier[-1] + " : fetch(" + m.group(1))
        self.assertEqual(non_litteraux, [])

    def test_p11_index_html_n_a_rien_qu_une_politique_stricte_refuse(self):
        page = relever("formulaire", "index.html")
        self.assertEqual(page.evenements, [])
        self.assertEqual(page.styles, [])
        self.assertEqual(page.balises_style, 0)
        self.assertEqual(page.scripts_en_ligne, 0)
        self.assertEqual(page.javascript, [])
        # Témoin : le détecteur voit bien les scripts externes.
        self.assertGreaterEqual(
            sum(1 for a in page.adresses if a.endswith(".js")), 4)

    def test_p12_la_raison_de_d1_existe_toujours(self):
        page = relever("formulaire", "index-v1.html")
        self.assertEqual(
            page.evenements, [("button", "onclick", "exporterBilanPDF()")],
            "si l'onclick a disparu, retirer l'exception de la fiche de "
            "secours (D1) : elle peut recevoir la politique du formulaire")

    def test_p13_les_bibliotheques_n_evaluent_rien(self):
        dossier = os.path.join(FORMULAIRE, "lib")
        fichiers = [f for f in sorted(os.listdir(dossier)) if f.endswith(".js")]
        self.assertGreaterEqual(len(fichiers), 2)
        for nom in fichiers:
            with open(os.path.join(dossier, nom), encoding="utf-8") as f:
                source = f.read()
            with self.subTest(fichier=nom):
                self.assertIsNone(re.search(r"(?<![\w$.])eval\s*\(", source))
                self.assertIsNone(re.search(r"\bnew\s+Function\b", source))


# --------------------------------------------------------------------------
# P5 : un vrai serveur, en bac à sable
# --------------------------------------------------------------------------

def lancer_bac():
    """demarrer_sandbox_court avec la page d'état ouverte, les certificats
    pouvant venir d'un autre interpréteur (voir l'en-tête du module)."""
    if not INTERPRETE_CERTIFICATS:
        return demarrer_sandbox_court({"page_etat": True})
    reel = subprocess.run

    def run_certificats(commande, *args, **options):
        if any("generer_autorite.py" in str(mot) for mot in commande):
            commande = [INTERPRETE_CERTIFICATS] + list(commande[1:])
        return reel(commande, *args, **options)

    with unittest.mock.patch.object(subprocess, "run", run_certificats):
        return demarrer_sandbox_court({"page_etat": True})


# Les routes que do_GET et do_HEAD comparent au chemin, et la politique que
# chacune doit recevoir. Une route nouvelle, dérivée de l'arbre, qui ne figure
# pas ici fait échouer P5b : elle serait servie sans qu'on y ait pensé.
ROUTES_CONNUES = {"/sante": "FERMEE", "/cabinet": "FERMEE", "/etat": "ETAT",
                  "/licence": "FERMEE"}


def table_p5():
    """(libellé, requête, statut attendu ou None, politique attendue)."""
    lignes = []

    def get(cible, statut, attendue, methode=b"GET", **options):
        lignes.append((methode.decode() + " " + cible.decode("latin-1"),
                       cas(methode + b" " + cible + b" HTTP/1.1", statut, **options),
                       statut, attendue))

    for cible in (b"/", b"/index.html", b"/style.css", b"/script.js",
                  b"/schema.json", b"/version.json", b"/images/favicon.jpeg",
                  b"/index%2ehtml", b"/index.html?x=1"):
        get(cible, 200, "FORMULAIRE")
    get(b"/index.html", 200, "FORMULAIRE", methode=b"HEAD")

    for cible in (b"/index-v1.html", b"/./index-v1.html", b"/index-v1.html?x=1",
                  b"/index-v1%2ehtml", b"/sous/../index-v1.html",
                  b"/index-v1.html#x"):
        get(cible, 200, "SECOURS")
    get(b"/index-v1.html", 200, "SECOURS", methode=b"HEAD")

    get(b"/etat", 200, "ETAT")
    get(b"/etat", 200, "ETAT", methode=b"HEAD")
    lignes.append(("GET /etat (JSON)", cas(b"GET /etat HTTP/1.1", 200,
                   entetes=b"Accept: application/json\r\n"), 200, "FERMEE"))
    get(b"/sante", 200, "FERMEE", auth=False)
    get(b"/sante", 200, "FERMEE", methode=b"HEAD", auth=False)
    get(b"/cabinet", 200, "FERMEE")
    get(b"/cabinet", 200, "FERMEE", methode=b"HEAD")
    get(b"/licence", 200, "FERMEE")
    get(b"/licence", 200, "FERMEE", methode=b"HEAD")

    # Refus : la politique fermée, jamais celle d'une page qui n'a pas été
    # servie. Le 401 vient avant tout choix (M9).
    for cible in (b"/index-v1.html", b"/", b"/index.html", b"/etat",
                  b"/cabinet", b"/licence", b"/./index-v1.html"):
        get(cible, 401, "FERMEE", auth=False)
    get(b"/x.txt", 403, "FERMEE")
    get(b"/absent.html", 404, "FERMEE")
    get(b"/absent.html", 404, "FERMEE", methode=b"HEAD")
    get(b"/images/absent-v1.html", 404, "FERMEE")
    get(b"index.html", 400, "FERMEE")
    get(b"/depot", 501, "FERMEE", methode=b"PUT")
    get(b"/depot", 400, "FERMEE", methode=b"POST",
        entetes=b"Content-Length: 0\r\n")
    get(b"/depot", 401, "FERMEE", methode=b"POST", auth=False,
        entetes=b"Content-Length: 0\r\n")
    get(b"/autre", 404, "FERMEE", methode=b"POST",
        entetes=b"Content-Length: 0\r\n")
    return lignes


@unittest.skipUnless(peut_fabriquer_les_certificats(),
                     "cryptography requis pour fabriquer les certificats")
class PolitiqueParRoute(unittest.TestCase):
    """Un vrai serveur, démarré une fois pour la classe."""

    @classmethod
    def setUpClass(cls):
        cls.dossier, cls.port, cls.processus = lancer_bac()
        # Tube vidé en continu : un tube jamais lu fige le serveur sous
        # Windows (C7-T5).
        cls.sortie_serveur = []
        cls.lecteur = threading.Thread(
            target=lambda: cls.sortie_serveur.extend(
                iter(cls.processus.stdout.readline, "")),
            daemon=True)
        cls.lecteur.start()

    @classmethod
    def tearDownClass(cls):
        cls.processus.terminate()
        cls.processus.wait(timeout=10)
        cls.lecteur.join(timeout=5)
        cls.processus.stdout.close()
        shutil.rmtree(cls.dossier, ignore_errors=True)

    def envoyer(self, c):
        return echanger(self.dossier, self.port, octets_de(c))

    def test_p5_une_seule_politique_par_reponse_et_la_bonne(self):
        for libelle, requete, statut, attendue in table_p5():
            with self.subTest(requete=libelle):
                reponse = self.envoyer(requete)
                self.assertTrue(reponse.brut, "silence : " + libelle)
                self.assertEqual(reponse.statut, statut)
                self.assertEqual(
                    lignes_csp(reponse.brut),
                    [politique("POLITIQUE_CONTENU_" + attendue)])

    def test_p5b_chaque_route_derivee_a_son_cas(self):
        methodes, chemins = chemins_des_routes()
        self.assertEqual(methodes, {"do_GET", "do_HEAD"})
        self.assertTrue(chemins, "aucune route dérivée : sonde aveugle")
        self.assertEqual(sorted(chemins), sorted(ROUTES_CONNUES),
                         "route nouvelle ou disparue : l'ajouter à P5")
        libelles = {libelle.split(" ", 1)[1].split(" ")[0]
                    for libelle, _, _, _ in table_p5()}
        for chemin in chemins:
            self.assertIn(chemin, libelles)

    def test_p5c_les_reponses_sans_ligne_d_etat_n_ont_pas_d_en_tete(self):
        # Une ligne de requête illisible reçoit une réponse « à la HTTP/0.9 » :
        # elle ne peut pas porter de politique (contrat §3). Ici encore, jamais
        # un en-tête en double si la bibliothèque en écrivait.
        for requete in table_illisibles():
            with self.subTest(ligne=requete.ligne):
                reponse = self.envoyer(requete)
                self.assertTrue(reponse.brut)
                if reponse.statut is None:
                    self.assertEqual(lignes_csp(reponse.brut), [])
                else:
                    self.assertEqual(
                        lignes_csp(reponse.brut),
                        [politique("POLITIQUE_CONTENU_FERMEE")])


if __name__ == "__main__":
    unittest.main()
