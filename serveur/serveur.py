#!/usr/bin/env python3
"""
Serveur du bilan posturologique.

Trois rôles :
  1. servir le formulaire, qui vit dans formulaire/ ;
  2. recevoir les PDF générés sur la tablette et les écrire dans le dossier
     patient du PC (route POST /depot) ;
  3. protéger l'ensemble par un mot de passe et par TLS, tous deux
     obligatoires : sans certificat, le serveur refuse de démarrer.

N'utilise que la bibliothèque standard : rien à installer au cabinet.
Le certificat, lui, se fabrique avec generer_autorite.py.

    python3 serveur/generer_autorite.py <adresse>      # certificat, une fois
    python3 serveur/serveur.py --config                # identifiant, mot de passe
    python3 serveur/serveur.py                         # démarrage

SECTIONS DE CE FICHIER, dans l'ordre. Chacune porte une bannière encadrée ;
une recherche de « # --- » les enchaîne, une recherche du titre y mène
directement. Pas de numéros de ligne ici : ils vieillissent mal, et un index
faux coûte plus cher qu'un index absent.

  En-tête et constantes       Chemins (RACINE, FORMULAIRE), vocabulaires fermés
                              des deux journaux, bornes, CONFIG_DEFAUT. Les
                              listes dont les tests se dérivent vivent ici.
  Configuration et mots de passe   charger_config, PBKDF2, comparaison à temps
                              constant.
  Logo du cabinet (C2-T2)     Le logo, ET le confinement des chemins (C6-T6 :
                              confiner_sous_racine, confiner_fichier_servi) et
                              le refus d'une racine web dangereuse (C6-T7 :
                              motif_refus_racine_web), ET la saisie --config.
                              La bannière dit moins que le contenu : voir
                              docs/architecture-serveur.md.
  Nom de fichier              assainir_nom, chemin_libre, bilan_deja_recu (C6-T11),
                              écriture atomique.
  Journal                     journal.log, nominatif : rotation, purge, le fil
                              de purge périodique (C4-T2).
  Journal technique (C4-T1)   technique.log, conçu pour circuler : vocabulaire
                              fermé, classes de route, détails fermés.
  Page d'état (C4-T3)         GET /etat, et l'analyseur DER du certificat, qui
                              ne dépend de rien d'autre.
  Réémission du certificat (C3-T2b)   fabriquer_contexte_tls, reemettre_si_due :
                              le certificat qui approche de l'expiration est
                              réémis par certificat.py, importé paresseusement.
  Licence d'abonnement (C8-T1a)   etat_licence_courant, veiller_licence : le
                              serveur lit et dit l'état, licence.py décide ; il
                              ne refuse jamais un dépôt pour elle.
  Arrêt concerté (C5-T2a)     Compteurs de dépôts, demande d'arrêt de maj.py,
                              et la protection Windows du dossier réservé
                              (sous-bannière).
  Serveur                     ServeurBilan (écoute, négociation TLS bornée) et
                              Gestionnaire (authentification, routes, dépôt).
  Démarrage                   demarrer() : l'ordre des refus, puis serve_forever.

L'état partagé tient en quatorze globales de module : huit posées au démarrage
(dont REEMISSION, C3-T2b), les autres pendant le service (DERNIER_DEPOT au dépôt,
DEPOTS_EN_COURS et DERNIERE_ACTIVITE à chaque requête, ECHECS_AUTH et
DERNIER_ECHEC_AUTH à chaque refus d'identifiants, sous leur propre verrou,
RESULTAT_REEMISSION à chaque réémission tentée). Sept relient « Démarrage » à
« Page d'état », aux deux extrémités du fichier, et maj.py en réécrit cinq le temps
d'une mise à jour. C'est le couplage réel de ce fichier, et la raison pour
laquelle le découper en modules n'est pas un geste de pure forme.
Carte détaillée, état global et gardes de tests : docs/architecture-serveur.md.
"""

import argparse
import base64
import binascii
import ctypes
import datetime
import errno
import getpass
import hashlib
import hmac
import html
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import socketserver
import ssl
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

# Le dossier du script en tête de sys.path, comme maj.py (C3-T3d1) : le `._pth` du Python
# embarqué isole l'interpréteur, sans le dossier du script ; sans cela, SYSTEM s'arrêterait là.
DOSSIER_DU_SCRIPT = os.path.dirname(os.path.abspath(__file__))
if not sys.path or sys.path[0] != DOSSIER_DU_SCRIPT:
    sys.path.insert(0, DOSSIER_DU_SCRIPT)

# Module voisin, bibliothèque standard seule : le serveur lui emprunte la forme
# d'un numéro de version et la lecture JSON stricte (C5-T2a), pour que ni la page
# d'état ni la demande d'arrêt ne lisent autrement que le client de mise à jour.
import paquet_signe

# La licence d'abonnement (C8-T1a) : lecture et état, sans réseau ni écriture. Le
# serveur ne refuse jamais rien à cause d'elle ; il ne fait que la servir à la
# tablette (GET /licence), qui décide seule de refuser un NOUVEL export.
import licence

# Le script vit dans serveur/ : la racine du projet est le dossier parent.
RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(RACINE, "config.json")
JOURNAL = os.path.join(RACINE, "journal.log")
# Journal technique : non identifiant par construction (C4-T1). Il coexiste
# avec JOURNAL, qui reste nominatif et ne quitte jamais le cabinet.
TECHNIQUE = os.path.join(RACINE, "technique.log")

# Racine web : elle ne contient que le formulaire. Ni config.json, ni les
# clés privées, ni le code Python n'y figurent, si bien qu'aucune requête ne
# peut les atteindre même si le filtre d'extensions venait à être contourné.
FORMULAIRE = os.path.join(RACINE, "formulaire")

# Source unique du numéro de version (C4-T4) : le formulaire la lit par la
# même route que schema.json, le serveur la lit ici au démarrage, et
# tests/test_version.py échoue si package.json en diverge.
FICHIER_VERSION = os.path.join(FORMULAIRE, "version.json")
VERSION_INCONNUE = "inconnue"


def lire_version(chemin=FICHIER_VERSION):
    """Le numéro de version, ou "inconnue" — jamais une levée.

    Un fichier absent, illisible ou malformé ne doit pas empêcher le cabinet
    de démarrer. Le numéro est restreint à [0-9A-Za-z.+-] : il part dans
    technique.log, le journal qui circule, et rien d'autre qu'un numéro ne
    doit pouvoir y entrer par ce chemin.
    """
    try:
        with open(chemin, encoding="utf-8") as f:
            version = json.load(f).get("version")
    except (OSError, ValueError, AttributeError):
        return VERSION_INCONNUE
    if isinstance(version, str) and re.fullmatch(r"[0-9A-Za-z.+-]{1,32}", version):
        return version
    return VERSION_INCONNUE

TAILLE_MAX = 30 * 1024 * 1024      # 30 Mo : un bilan pèse ~1 à 3 Mo

# Ce qu'un refus lit encore, après avoir répondu, pour que la réponse arrive
# (Gestionnaire.jeter_corps, C6-T11). Deux fois le plafond : un fichier un peu
# trop gros reçoit sa 413 ; au-delà, elle peut se perdre. Vingt secondes en tout :
# la tablette renonce au même moment (DELAI_DEPOT, script.js).
TAILLE_MAX_CORPS_JETE = 2 * TAILLE_MAX
DELAI_CORPS_JETE_SECONDES = 20
TAILLE_BLOC_CORPS_JETE = 64 * 1024

# Ce qu'un dépôt attend au plus le verrou d'écriture (C6-T11) : sur un dossier des
# bilans devenu lent, les dépôts s'empileraient sinon sans fin, chacun avec son PDF
# en mémoire. Sous DELAI_DEPOT (script.js, 20 s) : la tablette lit encore la 500,
# et garde le bilan.
DELAI_VERROU_DEPOT_SECONDES = 10
ITERATIONS = 240_000               # coût du hachage PBKDF2

# Le serveur tourne désormais en service, donc en continu : sans rotation, le
# journal croîtrait indéfiniment. 5 Mo représentent environ 40 000 requêtes.
JOURNAL_TAILLE_MAX = 5 * 1024 * 1024
JOURNAL_ARCHIVES = 3

# Durée de conservation des deux journaux (C4-T2). Un cabinet qui fait une
# cinquantaine de requêtes par jour met plus de deux ans à remplir 5 Mo : la
# taille seule ne borne donc pas la durée. Un mois vaut 30 jours, écrit ici
# une seule fois : la rotation mensuelle et la purge s'en dérivent toutes
# deux, jamais d'un calendrier (un mois de calendrier varie de 28 à 31 jours).
JOURS_PAR_MOIS = 30
CONSERVATION_MOIS_DEFAUT = 6
CONSERVATION_MOIS_MAX = 120
# Une archive est purgée quand sa première ligne a plus de N mois MOINS ce
# délai, et la purge est revérifiée à l'écriture au plus à cet intervalle
# (D3 bis). Les deux sont liés : la première ligne était, à la vérification
# précédente, plus jeune que le seuil ; elle ne peut donc pas avoir dépassé N
# mois à la suivante. Une constante, pour ne pas les désaccorder.
PURGE_INTERVALLE = datetime.timedelta(days=1)
# Fil de purge périodique (voir boucle_purge_periodique) : il tient la promesse
# « au plus N mois » même quand plus rien ne s'écrit. Son intervalle doit rester
# inférieur à PURGE_INTERVALLE, sans quoi l'avance d'un jour ne couvre plus
# l'attente entre deux tours (un test le vérifie).
PURGE_PERIODIQUE_SECONDES = 6 * 3600
# Positionné depuis la configuration dans demarrer(). Toujours relu via
# conservation_mois(), qui le revalide : une valeur absurde ne lève jamais.
CONSERVATION_JOURNAUX_MOIS = CONSERVATION_MOIS_DEFAUT

# Vocabulaire fermé du journal technique : la source dont les tests se
# dérivent, jamais recopiée. Un nom d'événement hors de cet ensemble devient
# "EVENEMENT_INCONNU" plutôt que de lever (journaliser_technique).
EVENEMENTS_TECHNIQUES = frozenset({
    "DEMARRAGE", "ARRET", "TLS_REFUSE", "AUTH_REFUSEE",
    "REPONSE", "DEPOT", "ECHEC_ECRITURE", "ROTATION", "LOGO",
    "DEMARRAGE_REFUSE",
    # Licence d'abonnement (C8-T1a) : un mode et un état, jetons fermés (voir
    # detail_licence), jamais un client, une date ni un chemin.
    "LICENCE",
    # Veille du certificat (C3-T2a) : échéance et adresse, sans adresse.
    "CERTIFICAT",
    # Réémission du certificat (C3-T2b) : un résultat et, en cas d'échec, une
    # étape, jetons fermés. Nommé REEMISSION et non CERTIFICAT_REEMIS : CERTIFICAT
    # en serait le préfixe, ce que la garde du vocabulaire refuse.
    "REEMISSION",
    # Mise à jour (C5-T2a). MAJ_CONTROLE ne sert qu'en C5-T2b : déclaré ici pour
    # ne toucher le vocabulaire qu'une fois. Aucun n'est préfixe d'un autre.
    "MAJ_REFUSEE", "MAJ_REPORTEE", "MAJ_APPLIQUEE", "MAJ_RETOUR", "MAJ_CONTROLE",
})

# ROTATION échappe de nécessité à journaliser_technique() (interblocage
# certain : le verrou n'est pas réentrant), donc à la garde qui ne relève
# que les appels littéraux à cette fonction. Le libellé se dérive ici une
# seule fois, jamais retranscrit au site d'écriture
# (_ajouter_ligne_technique, plus bas) : constat d'audit C4-T1.
EVENEMENT_ROTATION = "ROTATION"
if EVENEMENT_ROTATION not in EVENEMENTS_TECHNIQUES:
    # Levée explicite, jamais `assert` : sous python -O, un `assert` nu au
    # niveau du module disparaîtrait aussi silencieusement qu'ailleurs, et
    # ce lien ne serait plus vérifié du tout (constat d'audit C4-T1).
    raise AssertionError(
        "EVENEMENT_ROTATION ({!r}) doit appartenir à EVENEMENTS_TECHNIQUES"
        .format(EVENEMENT_ROTATION))

# Classes de route fermées : jamais un chemin brut, contrôlé par le client,
# n'atteint le journal technique (décision D3). "cabinet" (C2-T1, décision
# D5) permet de distinguer, à distance, « la tablette n'a jamais demandé
# l'identité » de « elle l'a demandée et a reçu 401 ». "etat" (C4-T3) fait de
# même pour la page de diagnostic, "licence" (C8-T1a) pour l'état de l'abonnement.
ROUTES_TECHNIQUES = frozenset({
    "depot", "sante", "formulaire", "cabinet", "etat", "licence", "autre"})

# Caractères de contrôle échappés dans les journaux : C0, DEL et C1, la table
# de CPython 3.12 sans la barre oblique inverse. Échappée, elle doublerait chaque
# séparateur des chemins Windows de la ligne ECHEC ecriture et rendrait le
# journal illisible pour le support (C6-T5, D9).
ECHAPPEMENT_CONTROLE = str.maketrans({
    c: "\\x{:02x}".format(c) for c in list(range(0x20)) + list(range(0x7f, 0xa0))})

# Motifs de refus de dépôt, fermés eux aussi : un motif hors de cet ensemble
# devient "motif-inconnu" (detail_refus_depot).
MOTIFS_REFUS_DEPOT = frozenset({
    "content-length-invalide", "corps-vide", "trop-volumineux",
    "transfert-interrompu", "non-pdf",
})

# Nature d'un refus d'authentification (C6-T2), fermée elle aussi : « absents »
# quand le client n'a présenté aucun identifiant exploitable (le cas ordinaire
# du premier accès d'un navigateur, jamais compté), « refuses » quand il en a
# présenté et qu'ils sont faux. Aucun jeton n'est préfixe de l'autre.
MOTIFS_AUTH_REFUSEE = frozenset({"absents", "refuses"})

# Interrupteur de retour arrière (étape 8) : à False, le journal technique
# n'est jamais écrit. Positionné depuis la configuration dans demarrer().
JOURNAL_TECHNIQUE_ACTIF = True

# Page d'état (C4-T3) : la liste fermée des informations, dans l'ordre où
# la page les présente. Source dont les tests se dérivent, jamais recopiée ;
# C3-T2a y a ajouté le sien (certificat_echeance).
CLES_ETAT = (
    "version", "demarre_le", "dernier_depot", "disque_libre_octets",
    "certificat_expire_le", "certificat_echeance", "certificat_reemission",
    "certificat_empreinte",
    "certificat_adresse", "identite_cabinet",
    "maj_etape", "maj_resultat", "maj_code", "maj_le", "maj_version",
    "maj_controle_le",
    # Licence d'abonnement (C8-T1a) : le mode lu au démarrage, l'état d'aujourd'hui
    # et la date de fin (AAAA-MM-JJ), jamais le client ni le motif d'un refus.
    "licence_mode", "licence_etat", "licence_fin",
    "journal_technique",
)
# Les seuls champs dont la valeur est un horodatage : les tests anti-adresse
# en font l'exception exprimable, car « 12:34:56 » ressemble à une adresse
# IPv6 pour le motif laxiste.
CHAMPS_ETAT_HORODATES = frozenset({
    "demarre_le", "dernier_depot", "certificat_expire_le", "maj_le",
    "maj_controle_le"})
if not CHAMPS_ETAT_HORODATES <= set(CLES_ETAT):
    # Levée explicite, jamais `assert` (voir EVENEMENT_ROTATION plus haut).
    raise AssertionError(
        "CHAMPS_ETAT_HORODATES doit être inclus dans CLES_ETAT")
# Verdict de concordance entre le certificat chargé et les adresses du PC :
# jamais une adresse, seulement un de ces trois mots (décision n°1, voie A).
VERDICTS_ADRESSE = frozenset({"conforme", "adresse changée", "indéterminé"})
# Bornes de la lecture de technique.log par la page : une page qui circule
# n'a pas besoin de plus, et la lecture reste de durée constante.
LIGNES_ETAT = 30
QUEUE_ETAT_OCTETS = 64 * 1024
# Sous ce nombre de jours restants, la page ajoute « à renouveler ».
JOURS_CERTIFICAT_A_RENOUVELER = 30
# À partir de ce nombre de jours restants (inclus) et en deçà, l'échéance est
# « urgent » : c'est aussi le seuil de l'avertissement de la console (C3-T2a).
JOURS_CERTIFICAT_URGENT = 14
# Vocabulaire fermé de l'échéance du certificat, du plus sain au moins connu.
# Un seul vocabulaire ASCII, partagé par /etat (JSON) et technique.log (D5) :
# la valeur d'un `clé=valeur` du journal ne doit contenir ni espace ni accent.
ECHEANCES_CERTIFICAT = ("valide", "a-renouveler", "urgent", "expire", "inconnue")
# Les verdicts d'adresse de VERDICTS_ADRESSE, en jetons ASCII pour le seul
# journal : « adresse changée » contient une espace et casserait le découpage
# `clé=valeur`. /etat garde, lui, les mots de VERDICTS_ADRESSE, inchangés.
JETONS_ADRESSE = {
    "conforme": "conforme",
    "adresse changée": "changee",
    "indéterminé": "indetermine",
}
if set(JETONS_ADRESSE) != VERDICTS_ADRESSE:
    # Levée explicite, jamais `assert` (voir EVENEMENT_ROTATION plus haut) : un
    # verdict ajouté sans son jeton ferait lever verdict_adresse -> la veille.
    raise AssertionError(
        "JETONS_ADRESSE doit couvrir exactement VERDICTS_ADRESSE")
# Au-delà de ce délai, en temps monotone, un état qui n'est pas nominal est
# écrit de nouveau, même inchangé : il doit figurer dans tout extrait récent.
INTERVALLE_RAPPEL_CERTIFICAT = 24 * 3600
# L'unique état sans rappel : échéance lointaine ET adresse couverte.
ETAT_CERTIFICAT_NOMINAL = ("valide", JETONS_ADRESSE["conforme"])

# Réémission automatique du certificat (C3-T2b). Trois vocabulaires fermés, ASCII,
# les seuls jetons que la réémission laisse atteindre technique.log et /etat :
# jamais un chemin, une adresse ni le texte d'une exception.
#   RESULTATS_REEMISSION : « aucune » (rien tenté depuis le démarrage), « reemis »,
#                          « echec », et « desactivee » (réglage `false` : aucune
#                          réémission ne viendra) ; la valeur de /etat. Seuls « reemis »
#                          et « echec » sont écrits dans technique.log (resultat=<jeton>).
#   ETAPES_REEMISSION    : l'étape d'un échec (etape=<jeton>). Copie de celle de
#                          certificat.py, que ce module ne peut pas importer au
#                          niveau du sien (import paresseux : un module absent coûte
#                          la réémission, jamais le démarrage). Un test les confronte.
RESULTATS_REEMISSION = ("aucune", "reemis", "echec", "desactivee")
ETAPES_REEMISSION = (
    "module", "lecture", "fichier-change", "horloge", "autorite", "cle-autorite",
    "signature", "verification", "ecriture", "rechargement", "inattendue")
# Les échéances qui déclenchent la réémission : toutes celles où le certificat est
# dans la fenêtre « à renouveler », ou déjà au-delà. « inconnue » n'en est pas : on
# ne réémet pas un certificat dont on ne sait pas lire la date.
ECHEANCES_A_REEMETTRE = frozenset({"a-renouveler", "urgent", "expire"})
if not ECHEANCES_A_REEMETTRE <= set(ECHEANCES_CERTIFICAT):
    # Levée explicite, jamais `assert` (voir EVENEMENT_ROTATION plus haut).
    raise AssertionError(
        "ECHEANCES_A_REEMETTRE doit être incluse dans ECHEANCES_CERTIFICAT")
# Une horloge qui dépasse l'expiration de plus d'un an n'est pas une date : la
# réémettre produirait un certificat « pas encore valide » pour la tablette.
JOURS_HORLOGE_INVRAISEMBLABLE = 365
# Premier passage du fil périodique, après le démarrage : assez tard pour que le
# serveur soit en service, assez tôt pour qu'un certificat déjà dans la fenêtre
# n'attende pas six heures. Les passages suivants reprennent PURGE_PERIODIQUE_SECONDES.
PREMIER_PASSAGE_SECONDES = 300
# Noms des fichiers de l'autorité, à la racine du cabinet : ceux que
# generer_autorite.py écrit. Aucune clé de config.json ne les nomme.
NOM_AUTORITE_CERT = "autorite.crt"
NOM_AUTORITE_CLE = "autorite-cle.pem"

# Mise à jour (C5-T2a). Le dossier est nommé UNE fois ici : maj.py le reprend
# par import, et le serveur n'y crée jamais rien (il est réservé à SYSTEM et aux
# administrateurs par maj.py ; un serveur qui le créerait en hériterait les droits
# de la racine). Il y lit l'état de la mise à jour et y répond à une demande
# d'arrêt.
NOM_DOSSIER_MAJ = "mise-a-jour"
DOSSIER_MAJ = os.path.join(RACINE, NOM_DOSSIER_MAJ)
ETAT_MAJ = "etat.json"
DEMANDE_ARRET = "arret.demande"
REPONSE_ARRET = "arret.reponse"
# Vocabulaire fermé de l'état de la mise à jour, dont les tests se dérivent.
ETAPES_MAJ = ("repos", "preparee", "bascule", "verification", "retour",
              "echec-retour")
RESULTATS_MAJ = ("appliquee", "revenue", "refusee", "reportee")
# Ce que /etat dit quand le fichier manque ou ne se lit pas : jamais une valeur
# recopiée du fichier.
ETAPE_MAJ_ABSENTE = "absente"
ETAPE_MAJ_ILLISIBLE = "illisible"
TAILLE_MAX_ETAT_MAJ = 16 * 1024
TAILLE_MAX_DEMANDE_ARRET = 1024
# Au-delà, la demande d'arrêt « au démarrage » est refusée (D9 du contrat C5-T2).
DELAI_DEMARRAGE_MAX_SECONDES = 900
CALME_MAX_SECONDES = 86400
# Le serveur sonde le dossier toutes les secondes ; attend au plus 30 s qu'un
# dépôt déjà commencé s'achève avant de quitter.
INTERVALLE_SURVEILLANCE_SECONDES = 1.0
DELAI_FIN_DEPOTS_SECONDES = 30
# Délai d'INACTIVITÉ d'une connexion : seul le silence compte, jamais la durée
# totale. Chaque lecture ou écriture sur la socket reçoit ce délai, si bien qu'un
# bilan de plusieurs Mo envoyé lentement par un Wi-Fi faible aboutit tant que des
# octets arrivent. Une tablette qui se tait (mise en veille, Wi-Fi perdu) lâche le
# fil au bout de ce délai : sans lui, un dépôt figé resterait compté « en cours »
# et refuserait toute mise à jour jusqu'au redémarrage du serveur (C5-T2a).
INACTIVITE_CONNEXION_SECONDES = 120
# Délai TOTAL de la négociation TLS d'une connexion entrante (C6-T8). Distinct du
# délai d'inactivité ci-dessus : une négociation est un échange fixe de quelques
# kilo-octets, sans humain dans la boucle, quelques millisecondes en réseau
# local ; 120 s laisseraient un appareil muet occuper un fil bien plus longtemps
# qu'aucune négociation légitime n'en a besoin. C'est une échéance totale : un
# client qui envoie un octet de temps en temps ne la prolonge pas.
DELAI_NEGOCIATION_TLS_SECONDES = 10
# Limitation des tentatives d'authentification (C6-T2). Dix refus présentés sont
# le chiffre de la feuille de route : une praticienne qui se trompe de mot de
# passe en tapant n'en fait pas dix de suite. Au-delà, chaque refus est retardé,
# jamais un identifiant valide (voir noter_echec_authentification).
SEUIL_ECHECS_AUTH = 10
ATTENTE_AUTH_BASE_SECONDES = 0.5
# Le plafond tient à deux bornes : strictement sous le plus court délai de la
# tablette (DELAI_CABINET, 5 s dans script.js), pour qu'un refus retardé ne passe
# jamais pour une panne du serveur ; et très au-dessous de DELAI_FIN_DEPOTS_SECONDES,
# car un POST /depot retardé reste compté « dépôt en cours » pendant son sommeil :
# l'arrêt concerté de maj.py ne doit pas pouvoir être reporté par un simple flot
# de mauvais mots de passe.
ATTENTE_AUTH_MAX_SECONDES = 3.0
# Au bout de cinq minutes sans nouvel échec, on oublie : le service normal revient
# seul après une rafale de fautes de frappe. La fenêtre GLISSE (elle repart à
# chaque échec) et la file d'attente de la tablette retente une fois par minute
# (RELANCE_FILE) : une tablette dont le mot de passe est périmé n'est jamais
# oubliée entre deux relances, et franchit seule le seuil au bout d'une dizaine
# de minutes. Ses refus reviennent alors avec au plus ATTENTE_AUTH_MAX_SECONDES
# de retard, très au-dessous de DELAI_DEPOT (script.js) : la file ne prend pas ce
# 401 pour une panne et aucun bilan n'est perdu. Le bon mot de passe passe sans
# délai et remet tout à zéro.
FENETRE_ECHECS_AUTH_SECONDES = 300
# Reprises d'une écriture atomique dont le remplacement est refusé : sous Windows,
# CPython ouvre ses fichiers sans FILE_SHARE_DELETE, et un os.replace sur un
# fichier que l'autre processus lit à cet instant échoue (PermissionError).
REPRISES_ECRITURE = 40
PAUSE_REPRISES_SECONDES = 0.05
SID_SYSTEME = "S-1-5-18"
SID_ADMINISTRATEURS = "S-1-5-32-544"
MOTIFS_ARRET = ("aucun", "depot-en-cours", "activite", "demarrage-depasse",
                "demande-invalide")
_JETON_ARRET = re.compile(r"[0-9a-f]{32}")
MOTIF_CODE_MAJ = re.compile(r"[A-Z_]{1,40}")
MOTIF_HORODATAGE_MAJ = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}")

# État du processus lu par la page d'état. Posés dans demarrer() ; None tant
# qu'il n'a pas tourné (tests unitaires).
VERSION_EN_COURS = None
DEMARRE_LE = None
# En mémoire seulement (D7) : perdu au redémarrage, sans fichier d'état.
DERNIER_DEPOT = None
# Ce que le serveur a CHARGÉ au démarrage (D6) : un fichier remplacé sans
# redémarrage ne doit pas faire mentir la page sur ce qui est servi.
CERTIFICAT_CHARGE = None
# L'empreinte du dernier certificat que la réémission a POSÉ sur le disque (C3-T3c,
# R4), jamais remise à None. Elle permet de recharger, au passage suivant, un fichier
# que ce processus a écrit et vérifié mais que la mémoire n'a pas pu charger : sans
# elle, l'étape 5 dirait `fichier-change` à chaque passage, et l'ancien certificat
# serait servi jusqu'au redémarrage. Après un rechargement réussi elle égale
# l'empreinte chargée, et la condition est fausse d'elle-même.
CERTIFICAT_POSE = None
# Ce que la réémission automatique lit (C3-T2b) : les quatre chemins et le serveur
# dont le contexte TLS s'échange. Posé dans demarrer() avant le fil périodique, et
# SEULEMENT si le réglage `reemission_automatique` vaut true : None, et la
# réémission ne fait rien — pas même ouvrir la clé de l'autorité.
REEMISSION = None
# Résultat de la dernière réémission tentée, un membre de RESULTATS_REEMISSION.
# En mémoire seulement : « aucune » à chaque démarrage, « desactivee » si le réglage
# est à `false` (posé par demarrer()). Lu par /etat.
RESULTAT_REEMISSION = "aucune"
# Licence d'abonnement (C8-T1a). Le mode et le client attendu se lisent UNE fois,
# dans demarrer() : changer `licence_mode` demande une relance de la tâche, comme
# `page_etat`. La licence, elle, se relit à chaque requête (cache sur les dates de
# modification) : en poser une neuve ne demande rien (D-L13). « inactive » tant que
# demarrer() n'a pas tourné : un test unitaire ne doit lire aucun fichier.
LICENCE_MODE = "inactive"
LICENCE_CLIENT = None

# Ce que la demande d'arrêt concerté lit (C5-T2a) : un compte de dépôts en cours
# et l'heure de la dernière requête qui n'est ni la sonde de santé ni la licence. Sous un
# verrou PROPRE : _verrou_journal n'est valable que pour les journaux, et la
# fonction qui incrémente ne doit jamais attendre une rotation.
_verrou_compteurs = threading.Lock()
DEPOTS_EN_COURS = 0
DERNIERE_ACTIVITE = None      # time.monotonic() de la dernière requête, ou None
DEMARRE_MONOTONIC = None      # time.monotonic() du démarrage, posé dans demarrer()

class VerrouDepotOccupe(OSError):
    """Le verrou d'écriture n'a pas été obtenu dans le délai : traité comme un
    échec d'écriture, puisque rien ne sera écrit."""


class VerrouDepot:
    """Un verrou qu'on n'attend pas sans fin. `with` ne le rend que s'il a été
    pris : __exit__ n'est pas appelé quand __enter__ lève."""

    def __init__(self):
        self._verrou = threading.Lock()

    def __enter__(self):
        if not self._verrou.acquire(timeout=DELAI_VERROU_DEPOT_SECONDES):
            raise VerrouDepotOccupe("verrou de dépôt occupé")

    def __exit__(self, *erreur):
        self._verrou.release()

    def locked(self):
        return self._verrou.locked()


# De la recherche d'un bilan déjà reçu jusqu'à son renommage (C6-T11) : sans lui,
# deux dépôts simultanés au même nom reçoivent le même chemin libre, et le second
# écrase le premier. Verrou PROPRE ; sous lui, ni journal, ni sommeil, ni réponse.
_verrou_depot = VerrouDepot()

# Seuls ces fichiers sont servis. Le filtre double la séparation des dossiers :
# même si la racine web venait à contenir autre chose, rien d'autre ne sortirait.
# .json y figure pour schema.json (moteur de rendu, C1-T3) : la racine web ne
# contient que le formulaire, et config.json vit un niveau au-dessus (RACINE,
# pas FORMULAIRE) — inatteignable même maintenant que l'extension est servie.
EXTENSIONS_SERVIES = {".html", ".css", ".js", ".json", ".png", ".jpg", ".jpeg", ".svg", ".ico"}

# Politiques de sécurité de contenu (C6-T1). Quatre valeurs fixes, jamais
# composées à l'exécution ; `Gestionnaire.end_headers` en écrit une, et une
# seule, sur toute réponse. Elles sont la seconde barrière du formulaire : si
# une valeur de schéma, d'identité ou de brouillon atteignait un jour le DOM
# comme du HTML, aucun script injecté ne s'exécuterait. Aucune n'a de
# `report-uri` : un rapport de violation porte l'adresse de la page, et rien
# ne doit sortir du cabinet (D6). Chacune ferme la navigation de la même façon
# (`frame-ancestors` double `X-Frame-Options`, gardé pour les vieux navigateurs).
_POLITIQUE_NAVIGATION = (
    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")

# Le formulaire (index.html et toutes ses ressources). Chaque source permise
# est exigée par un code précis, et prouvée nécessaire par une mutation dans
# Chrome (constat C6-T1) :
#   'self'   — scripts, feuille de style, images et fetch sont tous relatifs ;
#   sha256   — le <style> que html2canvas insère dans le clone à CHAQUE
#              capture (Sn, appelée par Mn). Le hachage est celui de ce texte
#              exact, dérivé de lib/html2canvas.min.js par un test : une montée
#              de version de la bibliothèque le fait rougir ;
#   data:    — deux images que html2canvas charge de lui-même : le SVG de la
#              détection SUPPORT_SVG_DRAWING (à chaque image mise en cache) et
#              le GIF d'un pixel de sa mesure de ligne de base des polices (à
#              chaque mesure de texte).
# Ni 'unsafe-inline', ni 'unsafe-eval' : aucune bibliothèque n'évalue de code.
POLITIQUE_CONTENU_FORMULAIRE = (
    "default-src 'self'; script-src 'self'; "
    "style-src 'self' 'sha256-UP0QZg7irvSMvOBz9mH2PIIE28+57UiavRfeVea0l3g='; "
    "img-src 'self' data:; object-src 'none'; " + _POLITIQUE_NAVIGATION)

# La fiche de secours index-v1.html : elle porte un onclick en ligne, que toute
# politique de script refuserait. Elle ne reçoit donc que des directives de
# navigation, qui ne peuvent empêcher ni un script, ni un style, ni une image,
# ni un fetch. C'est ce qui la rend indépendante de la politique du formulaire :
# une politique fautive ne lui retire pas son export, le jour où elle sert (D1).
POLITIQUE_CONTENU_SECOURS = "object-src 'none'; " + _POLITIQUE_NAVIGATION

# La page /etat en HTML : un bloc <style> en ligne, aucun script. Ses valeurs
# passent toutes par html.escape.
POLITIQUE_CONTENU_ETAT = (
    "default-src 'none'; style-src 'unsafe-inline'; " + _POLITIQUE_NAVIGATION)

# Tout le reste : 401, /sante, /cabinet, /depot, /etat en JSON, les refus
# d'autorise_lecture, 405 et 501. C'est la valeur par défaut : une route qui
# servirait demain du HTML sans choisir sa politique casse visiblement en
# développement, sans ouvrir de faille. Elle ne dit rien de la version de
# html2canvas, que le hachage de la politique du formulaire désigne.
POLITIQUE_CONTENU_FERMEE = (
    "default-src 'none'; " + _POLITIQUE_NAVIGATION)


def est_fiche_de_secours(fichier, racine=FORMULAIRE):
    """Vrai si `fichier`, celui que send_head ouvrira, est la fiche de secours.

    La comparaison porte sur le fichier résolu, jamais sur la chaîne demandée :
    `/./index-v1.html` et `/index-v1.html?x=1` désignent la même fiche (D4).
    Un doute (casse sur un système de fichiers insensible à la casse que
    normcase ne connaît pas) rend faux, donc la politique du formulaire : c'est
    l'erreur dans le bon sens pour la sécurité, et elle ne touche pas le
    favori, qui porte l'adresse exacte.
    """
    def forme(chemin):
        return os.path.normcase(os.path.normpath(chemin))

    return forme(fichier) == forme(os.path.join(racine, "index-v1.html"))

# Logo du cabinet (C2-T2). PNG et JPEG seulement : le SVG est un contenu actif
# et html2canvas le rend mal, l'ICO n'est pas un logo. Un sous-ensemble de
# EXTENSIONS_SERVIES, jamais un élargissement du filtre : le logo est servi par
# le gestionnaire statique, sous ses deux barrières habituelles.
EXTENSIONS_LOGO = frozenset({".png", ".jpg", ".jpeg"})
if not EXTENSIONS_LOGO <= EXTENSIONS_SERVIES:
    # Levée explicite, jamais `assert` (voir EVENEMENT_ROTATION plus haut).
    raise AssertionError(
        "EXTENSIONS_LOGO doit être incluse dans EXTENSIONS_SERVIES")
# Les huit premiers octets d'un vrai fichier de cette extension : un fichier
# renommé en .png (page HTML, archive) n'est pas proposé à la tablette.
SIGNATURES_LOGO = {
    ".png": b"\x89PNG\r\n\x1a\n",
    ".jpg": b"\xff\xd8\xff",
    ".jpeg": b"\xff\xd8\xff",
}
if set(SIGNATURES_LOGO) != EXTENSIONS_LOGO:
    raise AssertionError(
        "SIGNATURES_LOGO doit couvrir exactement EXTENSIONS_LOGO")
# Le logo s'affiche en 130 x 130 px : au-delà, c'est une photo mal exportée qui
# ralentit html2canvas sur la tablette.
LOGO_TAILLE_MAX = 512 * 1024
# Motifs de refus du logo, fermés comme MOTIFS_REFUS_DEPOT : ce sont les seules
# valeurs qui atteignent technique.log (le chemin, lui, est une saisie libre).
MOTIFS_REFUS_LOGO = frozenset({
    "hors-racine", "forme-invalide", "extension-non-servie", "lien-symbolique",
    "absent", "trop-volumineux", "illisible",
})

# Motifs de refus de démarrer : la racine web englobe le cabinet (C6-T7), ou le
# port est déjà tenu (C6-T13). Fermés comme MOTIFS_REFUS_LOGO : seules valeurs qui
# atteignent technique.log, les chemins de l'installation n'y entrent jamais.
MOTIFS_REFUS_RACINE_WEB = frozenset({
    "racine-cabinet", "dossier-pdf", "indetermine",
})
MOTIFS_REFUS_DEMARRAGE = MOTIFS_REFUS_RACINE_WEB | {"port-indisponible"}

CONFIG_DEFAUT = {
    "port": 8000,
    "dossier_pdf": "bilans",
    "utilisateur": "cabinet",
    "mot_de_passe": "",
    "certificat": "certificat.pem",
    "cle_privee": "cle.pem",
    "journal_technique": True,
    # Page de diagnostic GET /etat (C4-T3). Retour arrière niveau 1 : à false,
    # la route retombe exactement dans le comportement d'avant la tâche (401
    # sans identifiants, 403 avec). Seul `true` l'active : une fonction
    # facultative échoue fermée.
    "page_etat": True,
    # Licence d'abonnement (C8-T1a) : `licence_mode`, « inactive », « avertir » ou
    # « exiger », est volontairement ABSENT de ces défauts. Il se lit dans
    # demarrer() par licence.normaliser_mode : absent ou inconnu vaut « inactive »,
    # et `--config` n'écrit rien de plus dans le config.json d'un cabinet. Voir
    # docs/configuration.md, §9.
    # Réémission automatique du certificat serveur (C3-T2b). Retour arrière
    # niveau 1 : à false, le serveur ne lit plus jamais la clé de l'autorité et ne
    # touche plus au certificat ; la veille de C3-T2a alerte toujours. Seul `true`
    # l'active (même règle que page_etat : une fonction facultative échoue fermée).
    "reemission_automatique": True,
    # Durée de conservation des deux journaux, en mois de 30 jours (C4-T2).
    "conservation_journaux_mois": CONSERVATION_MOIS_DEFAUT,
    # Identité du cabinet (C2-T1) : chaînes vides par défaut, jamais un
    # exemple générique — un exemple finit tôt ou tard imprimé sur un bilan
    # réel (décision D3 du contrat). Sert à remplir l'en-tête du formulaire
    # via GET /cabinet, et à nommer le fichier PDF (convention_nommage).
    "cabinet": {
        "nom": "",
        "praticien": "",
        "adresse": "",
        "courriel": "",
        "telephone": "",
        "logo": "images/favicon.jpeg",
        "convention_nommage": "Bilan_{date}_{patient}",
    },
}

# Dérivée de CONFIG_DEFAUT, jamais retranscrite : la route /cabinet, la
# saisie de --config et les tests s'appuient tous sur cette même liste
# (piège « une liste normative recopiée finit fausse »).
CLES_CABINET = tuple(CONFIG_DEFAUT["cabinet"])


# --------------------------------------------------------------------------
# Configuration et mots de passe
# --------------------------------------------------------------------------

def normaliser_conservation_mois(valeur):
    """Rend la durée de conservation si c'est un entier de 1 à
    CONSERVATION_MOIS_MAX, sinon la valeur par défaut, sans jamais lever.

    Un booléen est écarté explicitement : en Python, True est un entier, et
    `"conservation_journaux_mois": true` donnerait un mois de conservation.
    Des `if` plutôt que des `assert`, qui s'évaporeraient sous python -O.
    """
    if isinstance(valeur, bool) or not isinstance(valeur, int):
        return CONSERVATION_MOIS_DEFAUT
    if valeur < 1 or valeur > CONSERVATION_MOIS_MAX:
        return CONSERVATION_MOIS_DEFAUT
    return valeur


def charger_config():
    if not os.path.exists(CONFIG):
        return None
    with open(CONFIG, encoding="utf-8") as f:
        config = json.load(f)
    complet = dict(CONFIG_DEFAUT)
    complet.update(config)

    # Fusion à deux niveaux pour la seule clé "cabinet" : une fusion de
    # surface écraserait un bloc partiel au lieu de le compléter clé à clé,
    # ce qui romprait tout config.json d'un cabinet déjà installé avant
    # cette version. Aucune levée : un "cabinet" absent, null, ou qui n'est
    # pas un dictionnaire retombe simplement sur les défauts. Une sous-clé
    # qui n'est pas une chaîne (null, nombre, objet, écrits à la main) y
    # retombe aussi : sinon demarrer() lève sur .strip() et le cabinet ne
    # redémarre plus après la réparation manuelle que la doc conseille.
    cabinet = dict(CONFIG_DEFAUT["cabinet"])
    brut = config.get("cabinet")
    if isinstance(brut, dict):
        for cle in CLES_CABINET:
            if isinstance(brut.get(cle), str):
                cabinet[cle] = brut[cle]
    complet["cabinet"] = cabinet

    # Même tolérance que pour « cabinet » : une valeur écrite à la main qui
    # n'est pas un entier de 1 à 120 retombe sur 6 au lieu d'empêcher le
    # démarrage.
    complet["conservation_journaux_mois"] = normaliser_conservation_mois(
        complet.get("conservation_journaux_mois"))

    return complet


def hacher(mot_de_passe, sel=None, iterations=ITERATIONS):
    """Hachage PBKDF2-SHA256. Le mot de passe n'est jamais stocké en clair."""
    if sel is None:
        sel = secrets.token_bytes(16)
    empreinte = hashlib.pbkdf2_hmac("sha256", mot_de_passe.encode("utf-8"),
                                    sel, iterations)
    return "pbkdf2_sha256${}${}${}".format(
        iterations, sel.hex(), empreinte.hex())


def verifier_mot_de_passe(mot_de_passe, stocke):
    """Comparaison à temps constant : ne renseigne pas sur le nombre de
    caractères corrects, contrairement à un == classique."""
    try:
        algo, iterations, sel_hex, attendu_hex = stocke.split("$")
        if algo != "pbkdf2_sha256":
            return False
        candidat = hashlib.pbkdf2_hmac(
            "sha256", mot_de_passe.encode("utf-8"),
            bytes.fromhex(sel_hex), int(iterations))
        return hmac.compare_digest(candidat.hex(), attendu_hex)
    except (ValueError, binascii.Error):
        return False


# --------------------------------------------------------------------------
# Logo du cabinet (C2-T2)
# --------------------------------------------------------------------------

# Alphabet admis d'un chemin de logo : segments de lettres, chiffres, « _ », « - »
# et « . » (jamais en tête), séparés par « / ». Tout le reste est refusé d'un
# bloc : schéma d'URL (« : »), « //hôte », « % », « ? », « # », « \ » (donc
# aussi les flux alternatifs NTFS et les noms courts), espaces, accents et
# caractères de contrôle. Une liste blanche, parce que ce chemin finit dans un
# attribut `src` côté tablette.
FORME_CHEMIN_LOGO = re.compile(
    r"(?:[A-Za-z0-9_-][A-Za-z0-9._-]*/)*[A-Za-z0-9_-][A-Za-z0-9._-]*")

# Emplacement admis d'un logo (constat d'audit C2-T2) : un seul niveau sous
# images/cabinet/, le dossier que Git ignore et que faire-paquet.sh refuse
# d'emballer — ou exactement le logo par défaut, dérivé de CONFIG_DEFAUT et
# jamais recopié. Un logo client posé ailleurs sous formulaire/ serait servi,
# non ignoré, et emballé pour le client suivant.
LOGO_PAR_DEFAUT = CONFIG_DEFAUT["cabinet"]["logo"]
FORME_LOGO_CLIENT = re.compile(
    r"images/cabinet/[A-Za-z0-9_-][A-Za-z0-9._-]*")


def forme_logo(chemin):
    """Rend le motif de refus d'un chemin de logo d'après sa seule forme, ou
    None. Purement textuelle : aucun accès au système de fichiers.

    Première des deux couches (la seconde est confiner_logo, qui tient même si
    celle-ci était un jour assouplie). Une chaîne et pas autre chose : les deux
    séparateurs sont examinés, que le chemin ait été saisi sous Windows ou non.
    """
    if not isinstance(chemin, str):
        return "forme-invalide"
    if (".." in chemin.replace("\\", "/").split("/")
            or chemin.startswith(("/", "\\"))
            or re.match(r"[A-Za-z]:", chemin)
            or os.path.isabs(chemin)):
        return "hors-racine"
    if not FORME_CHEMIN_LOGO.fullmatch(chemin):
        return "forme-invalide"
    if os.path.splitext(chemin)[1].lower() not in EXTENSIONS_LOGO:
        return "extension-non-servie"
    if chemin != LOGO_PAR_DEFAUT and not FORME_LOGO_CLIENT.fullmatch(chemin):
        return "forme-invalide"
    return None


def confiner_sous_racine(chemin, racine_web, tolerer_casse=False):
    """Rend (chemin_absolu, None) si le chemin, résolu pour de bon, reste sous
    racine_web sans passer par aucun lien, sinon ("", motif).

    Sert au logo (C2-T2) et au gestionnaire statique (C6-T6). Suppose la forme
    déjà validée mais ne s'y fie pas : c'est la seconde couche, qui regarde le
    disque. Tout lien symbolique est refusé, même vers l'intérieur (décision
    D5) ; la comparaison des chemins résolus tient aussi contre une jonction
    Windows, que islink() ne voit pas avant Python 3.12. Aucune exception ne
    sort.

    tolerer_casse : sous Windows, realpath rend la casse du disque. Une casse
    seule n'est pas un lien : par défaut (le logo, geste d'installation qui se
    corrige à froid) le chemin est refusé comme « absent ». Le service statique
    la tolère, parce que Windows sert aujourd'hui /Index.html et qu'une page
    blanche en consultation n'achète aucune sécurité ; chaque composante est
    alors relue par lstat avant d'accepter (C6-T6, amendement A1).
    """
    try:
        base = os.path.realpath(racine_web)
        attendu = os.path.normpath(os.path.join(base, *chemin.split("/")))

        # Préfixes de `attendu` strictement sous `base`, du plus profond au
        # plus haut. Un chemin qui sort de `base` n'en a aucun : c'est la
        # comparaison de résolution, plus bas, qui le refuse.
        prefixes = []
        courant = attendu
        while courant != base:
            parent = os.path.dirname(courant)
            if parent == courant:
                prefixes = []
                break
            prefixes.append(courant)
            courant = parent
        for prefixe in prefixes:
            if os.path.islink(prefixe):
                return "", "lien-symbolique"

        reel = os.path.realpath(attendu)
        if os.path.commonpath([base, reel]) != base:
            return "", "hors-racine"
        if reel != attendu:
            if os.path.normcase(reel) != os.path.normcase(attendu):
                return "", "lien-symbolique"
            # Windows : realpath rend la casse du disque. Une casse seule
            # n'est pas un lien : aucun fichier ne porte exactement ce nom.
            if not tolerer_casse:
                return "", "absent"
            # Tolérance du service statique. Elle ne doit laisser passer aucun
            # détour : chaque composante sous la racine est relue par lstat,
            # qui voit le lien même quand islink est aveugle, et le point de
            # reparse (jonction) par ses attributs Windows.
            for prefixe in prefixes:
                try:
                    infos = os.lstat(prefixe)
                except (FileNotFoundError, NotADirectoryError):
                    # Un préfixe absent (le fichier demandé lui-même, le plus
                    # souvent) n'est pas un lien : la 404 de la bibliothèque
                    # répond. `continue` et non `return` : ses parents restent
                    # à examiner, l'un d'eux peut être une jonction (C6-T7).
                    continue
                if (stat.S_ISLNK(infos.st_mode)
                        or (getattr(infos, "st_file_attributes", 0)
                            & stat.FILE_ATTRIBUTE_REPARSE_POINT)):
                    return "", "lien-symbolique"
            return reel, None
    except ValueError:
        # commonpath : lecteurs différents sous Windows, donc hors racine.
        return "", "hors-racine"
    except OSError:
        return "", "illisible"
    return attendu, None


# Nom historique de C2-T2, gardé pour valider_logo et tests/test_logo.py. Un
# alias et non une enveloppe : c'est le même objet, donc les simulations de
# serveur.os.path et la garde AST des motifs portent sur le code réel.
confiner_logo = confiner_sous_racine


def confiner_fichier_servi(chemin_traduit, racine_web):
    """Rend le motif de refus d'un fichier statique, ou None s'il peut être
    ouvert. Un fichier absent rend None : c'est la 404 de la bibliothèque qui
    répond, comme avant (C6-T6).

    chemin_traduit est celui que send_head ouvrira (translate_path), décodé.
    Seul appelant à tolérer la casse : voir confiner_sous_racine. Aucune
    exception ne sort.

    Un chemin que le système de fichiers ne sait pas nommer (octet nul, demi-
    paire de substitution isolée sous POSIX) rend « forme-invalide » : la
    réponse reste la 404 d'un absent, seul le journal nominatif le distingue
    (C6-T5).
    """
    # Refus explicite : selon la version de Python et le système, realpath lève
    # ou laisse passer un octet nul, et open() lèverait alors une ValueError
    # que send_head ne rattrape pas.
    if "\0" in chemin_traduit:
        return "forme-invalide"
    # Même famille de défaut : open() lève UnicodeEncodeError, une ValueError
    # elle aussi, sur un nom que le système n'encode pas. Le test suit
    # l'encodage réel du système (sous Windows, PEP 529, la demi-paire s'encode
    # et la 404 d'un absent répond) au lieu de transcrire une liste.
    try:
        os.fsencode(chemin_traduit)
    except UnicodeEncodeError:
        return "forme-invalide"
    try:
        relatif = os.path.relpath(chemin_traduit, racine_web)
    except ValueError:   # lecteurs différents sous Windows
        return "hors-racine"
    _, motif = confiner_sous_racine(relatif.replace(os.sep, "/"), racine_web,
                                    tolerer_casse=True)
    return motif


def chemin_contient(englobant, contenu):
    """Vrai si `contenu` est `englobant` ou se trouve dessous ; deux formes
    déjà résolues et normalisées. commonpath et non startswith : /cab-x n'est
    pas sous /cab."""
    try:
        return os.path.commonpath([englobant, contenu]) == englobant
    except ValueError:   # lecteurs différents sous Windows
        return False


def forme_comparable(chemin):
    """Forme résolue, normalisée en casse puis en NFC, d'un chemin à comparer.

    Sous macOS, un lien écrit en NFC vers un dossier stocké en NFD désigne le
    même dossier, mais realpath rend chaque forme telle qu'écrite : sans la
    normalisation, commonpath ne verrait aucune contenance. L'erreur ne peut
    aller que dans le sens du refus (deux noms que seule la normalisation
    distingue sont confondus). Lève OSError ou ValueError comme realpath."""
    return unicodedata.normalize(
        "NFC", os.path.normcase(os.path.realpath(chemin)))


def forme_non_resolue(chemin):
    """Forme normalisée en casse puis en NFC d'un chemin, SANS le résoudre.

    L'autre moitié de forme_comparable : comparer un chemin résolu à ce qu'on
    attendait à l'écrire est la seule manière de voir qu'un lien ou une jonction
    l'a détourné. Comparer deux chemins résolus ne voit rien."""
    return unicodedata.normalize("NFC", os.path.normcase(chemin))


def motif_refus_racine_web(racine_web, racine_cabinet, dossier_pdf):
    """None si la racine web résolue ne contient ni la racine du cabinet ni le
    dossier des bilans ; sinon un motif de MOTIFS_REFUS_RACINE_WEB. Jamais de
    levée.

    Le confinement des fichiers servis (D2 de C6-T6) accepte une racine web
    atteinte par un lien, indispensable sous macOS et sous une jonction. Il ne
    distingue pas un lien qui déplace la racine web d'un lien qui lui fait
    englober le cabinet : config.json (extension servie) ne serait plus
    protégé par la séparation des dossiers. Ce contrôle porte donc sur la
    contenance, des formes résolues des deux côtés, jamais sur l'existence
    d'un lien.
    """
    try:
        web = forme_comparable(racine_web)
        cabinet = forme_comparable(racine_cabinet)
        bilans = forme_comparable(dossier_pdf)
    except (OSError, ValueError):
        # Échec fermé : mieux vaut un refus visible qu'un serveur qui paraît
        # marcher, comme pour l'absence de TLS.
        return "indetermine"

    # Le motif le plus général d'abord : quand formulaire englobe le cabinet,
    # il englobe aussi les bilans.
    if chemin_contient(web, cabinet):
        return "racine-cabinet"
    if chemin_contient(web, bilans):
        return "dossier-pdf"
    return None


def valider_logo(chemin, racine_web=None):
    """Valide le chemin du logo configuré. Rend (chemin_servi, motif) :
    (chemin tel que validé, None) s'il peut être proposé à la tablette,
    ("", None) quand le cabinet n'a pas de logo (un choix, pas une anomalie),
    ("", motif) pour tout refus. Jamais de levée.

    Un logo refusé donne « pas de logo », jamais le logo par défaut
    (décision D7) : l'emblème d'une autre profession n'a rien à faire sur le
    bilan d'un autre cabinet. Validé une fois, au démarrage (décision D3).
    """
    if racine_web is None:
        racine_web = FORMULAIRE
    if not isinstance(chemin, str):
        return "", "forme-invalide"
    if chemin.strip() == "":
        return "", None

    motif = forme_logo(chemin)
    if motif:
        return "", motif
    absolu, motif = confiner_logo(chemin, racine_web)
    if motif:
        return "", motif

    try:
        infos = os.lstat(absolu)
    except (FileNotFoundError, NotADirectoryError):
        return "", "absent"
    except OSError:
        return "", "illisible"
    if not stat.S_ISREG(infos.st_mode):
        return "", "absent"
    if infos.st_size > LOGO_TAILLE_MAX:
        return "", "trop-volumineux"
    if infos.st_size == 0:
        return "", "illisible"

    signature = SIGNATURES_LOGO[os.path.splitext(chemin)[1].lower()]
    try:
        with open(absolu, "rb") as f:
            debut = f.read(8)
    except OSError:
        return "", "illisible"
    if not debut.startswith(signature):
        return "", "illisible"
    return chemin, None


# Un fichier d'identité de l'atelier pèse quelques centaines d'octets : au-delà, ce n'est
# plus lui (C3-T3d d3).
IDENTITE_IMPORTEE_TAILLE_MAX = 64 * 1024


def lire_identite_importee(chemin):
    """Rend l'identité du cabinet lue dans un fichier préparé à l'atelier, ou lève ValueError
    (message français, sans jamais citer une valeur : il peut finir dans une capture).

    Les clés sont EXACTEMENT CLES_CABINET, toutes des chaînes, praticien renseigné : un fichier
    qui n'est pas celui de l'atelier ne s'importe pas à moitié. Aucune entrée-sortie hors la
    lecture du fichier.
    """
    try:
        with open(chemin, "rb") as f:
            brut = f.read(IDENTITE_IMPORTEE_TAILLE_MAX + 1)
    except OSError:
        raise ValueError("fichier d'identité illisible.")
    if len(brut) > IDENTITE_IMPORTEE_TAILLE_MAX:
        raise ValueError("fichier d'identité trop volumineux (64 Kio au plus).")
    try:
        identite = json.loads(brut.decode("utf-8"))
    except (ValueError, RecursionError):    # JSON invalide, non UTF-8, ou imbriqué sans fin (3.9)
        raise ValueError("fichier d'identité : JSON en UTF-8 attendu.")
    if not isinstance(identite, dict):
        raise ValueError("fichier d'identité : un objet JSON est attendu.")
    # Des noms de clés seulement, tronqués et échappés : jamais une valeur.
    def noms(cles):
        return ", ".join(ascii(c[:40]) for c in sorted(cles)[:5])
    en_trop = set(identite) - set(CLES_CABINET)
    absentes = set(CLES_CABINET) - set(identite)
    pas_chaines = [c for c in CLES_CABINET if c in identite and not isinstance(identite[c], str)]
    if en_trop:
        raise ValueError("fichier d'identité : clé(s) en trop : {}.".format(noms(en_trop)))
    if absentes:
        raise ValueError("fichier d'identité : clé(s) absente(s) : {}.".format(noms(absentes)))
    if pas_chaines:
        raise ValueError("fichier d'identité : valeur(s) qui ne sont pas des chaînes : {}."
                         .format(noms(pas_chaines)))
    try:                                # un substitut isolé (\ud800) est du JSON valide, pas de l'UTF-8
        json.dumps(identite, ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("fichier d'identité : une valeur porte un caractère qu'UTF-8 ne sait pas écrire.")
    if not identite_renseignee({"cabinet": identite}):
        raise ValueError("fichier d'identité : « praticien » est vide (l'export serait refusé).")
    return identite


def saisir_cabinet(config):
    """Demande chaque champ de l'identité du cabinet, valeur courante entre
    crochets ; une saisie vide la conserve. Ne fait aucune entrée-sortie
    fichier : travaille uniquement sur le dictionnaire reçu.

    Dérivée de CLES_CABINET, jamais retranscrite : un champ ajouté au bloc
    "cabinet" de CONFIG_DEFAUT est saisi ici sans modification de cette
    fonction.
    """
    # Copie défensive : config["cabinet"] peut être le dictionnaire partagé
    # de CONFIG_DEFAUT (repli de definir_mot_de_passe sur un config.json
    # absent) — le modifier en place altérerait les défauts pour le reste
    # du processus.
    cabinet = dict(config.get("cabinet") or CONFIG_DEFAUT["cabinet"])

    print("\nIdentité du cabinet, affichée sur chaque bilan généré.")
    for cle in CLES_CABINET:
        saisie = input("{} [{}] : ".format(cle, cabinet.get(cle, ""))).strip()
        if saisie:
            cabinet[cle] = saisie

    config["cabinet"] = cabinet
    return config


def definir_mot_de_passe(fichier_identite=None):
    identite = None
    if fichier_identite is not None:
        # Avant toute question et avant tout fichier : une identité refusée ne fait rien
        # saisir et n'écrit rien (C3-T3d d3).
        try:
            identite = lire_identite_importee(fichier_identite)
        except ValueError as erreur:
            print("Refusé : {}".format(erreur))
            return 1

    config = charger_config() or dict(CONFIG_DEFAUT)

    utilisateur = input("Identifiant [{}] : ".format(config["utilisateur"])).strip()
    if utilisateur:
        config["utilisateur"] = utilisateur

    premier = getpass.getpass("Mot de passe : ")
    if len(premier) < 8:
        print("Refusé : 8 caractères minimum.")
        return 1
    if premier != getpass.getpass("Confirmation : "):
        print("Refusé : les deux saisies diffèrent.")
        return 1

    if identite is None:
        config = saisir_cabinet(config)
    else:
        config["cabinet"] = identite

    # On avertit sans empêcher (décision D11) : l'installateur peut poser le
    # fichier après avoir saisi la configuration.
    _, motif_logo = valider_logo(config["cabinet"]["logo"])
    if motif_logo:
        print("AVERTISSEMENT : ce logo sera refusé au démarrage ({}). "
              "Placez le fichier sous formulaire/images/cabinet/ et indiquez "
              "images/cabinet/<nom>.png.".format(motif_logo))

    config["mot_de_passe"] = hacher(premier)
    # Encodé AVANT d'ouvrir, écrit SUR PLACE : un fichier remplacé hériterait des droits de la racine
    # (lecture des comptes ordinaires) et perdrait la réservation de l'installateur (audit C3-T3d3).
    contenu = json.dumps(config, indent=2, ensure_ascii=False).encode("utf-8")
    with open(CONFIG, "wb") as f:
        f.write(contenu)
    os.chmod(CONFIG, 0o600)      # lisible par le seul propriétaire

    print("\nConfiguration écrite dans config.json (permissions 600).")
    print("Identifiant : {}".format(config["utilisateur"]))
    if identite is not None:
        # Le nombre de champs, jamais une valeur.
        print("Identité du cabinet importée ({} champs).".format(len(CLES_CABINET)))
    return 0


# --------------------------------------------------------------------------
# Nom de fichier
# --------------------------------------------------------------------------

def assainir_nom(nom):
    """Réduit un nom fourni par le client à une forme sûre.

    Neutralise la traversée de répertoire (../), les séparateurs de chemin et
    les caractères spéciaux. Le résultat ne peut désigner qu'un fichier du
    dossier de dépôt.
    """
    nom = os.path.basename(nom.replace("\\", "/"))
    nom = unicodedata.normalize("NFKD", nom)
    nom = nom.encode("ascii", "ignore").decode("ascii")
    nom = re.sub(r"[^A-Za-z0-9 ._-]", "_", nom).strip(" .")
    nom = re.sub(r"_{2,}", "_", nom)

    if nom.lower().endswith(".pdf"):
        nom = nom[:-4]
    if not nom:
        nom = "bilan"
    # Tronquer AVANT de remettre l'extension, sinon un nom très long
    # ressortirait sans ".pdf"
    return nom[:116] + ".pdf"


def noms_candidats(dossier, nom):
    """nom, puis nom-2, nom-3…, sans fin : la suite que parcourent à l'identique
    chemin_libre et bilan_deja_recu."""
    base, ext = os.path.splitext(nom)
    yield os.path.join(dossier, nom)
    n = 2
    while True:
        yield os.path.join(dossier, "{}-{}{}".format(base, n, ext))
        n += 1


def chemin_libre(dossier, nom):
    """Ajoute un suffixe numérique plutôt que d'écraser un bilan existant."""
    for candidat in noms_candidats(dossier, nom):
        if not os.path.exists(candidat):
            return candidat


def bilan_deja_recu(dossier, nom, contenu):
    """Chemin du bilan de ce nom, ou de ses suivants, qui porte exactement ces
    octets ; None sinon.

    Une réponse perdue, ou deux onglets, font renvoyer le même PDF : le
    reconnaître évite le doublon, sans rien mémoriser (C6-T11, D1). Deux exports
    ne donnent jamais les mêmes octets, donc un bilan neuf n'est pas avalé. Seul
    vaut un fichier ordinaire, pas un lien, de même taille et aux octets
    identiques : au moindre doute, None, et un fichier de plus sera écrit.
    """
    for candidat in noms_candidats(dossier, nom):
        if not os.path.exists(candidat):
            return None
        if os.path.islink(candidat) or not os.path.isfile(candidat):
            continue
        try:
            if os.path.getsize(candidat) != len(contenu):
                continue
            with open(candidat, "rb") as f:
                if f.read() == contenu:
                    return candidat
        except OSError:
            continue


def ecrire_atomiquement(destination, contenu):
    """Écrit le PDF sans jamais laisser de fichier partiel dans le dossier.

    Le contenu part dans un fichier temporaire du même dossier — donc du même
    système de fichiers, sans quoi le renommage ne serait pas atomique — puis
    est renommé. Le logiciel du cabinet qui surveille le dossier ne peut donc
    ouvrir qu'un bilan complet : un transfert interrompu ne laisse rien.
    """
    dossier = os.path.dirname(destination)
    descripteur, temporaire = tempfile.mkstemp(dir=dossier, suffix=".part")
    try:
        with open(descripteur, "wb") as f:
            f.write(contenu)
            f.flush()
            os.fsync(f.fileno())     # sinon un arrêt brutal perd le contenu
        os.chmod(temporaire, 0o600)
        os.replace(temporaire, destination)
    except BaseException:
        # Ne pas laisser traîner de .part si l'écriture échoue.
        try:
            os.unlink(temporaire)
        except OSError:
            pass
        raise


def ecrire_atomiquement_patient(destination, contenu, tentatives=None, pause=None):
    """ecrire_atomiquement, repris quand le remplacement est refusé.

    Pour les fichiers d'échange entre le serveur et le client de mise à jour
    (arret.reponse, etat.json), que l'autre processus relit en permanence : un
    PermissionError au remplacement est momentané. Après `tentatives` essais, la
    dernière erreur est relevée."""
    tentatives = REPRISES_ECRITURE if tentatives is None else tentatives
    pause = PAUSE_REPRISES_SECONDES if pause is None else pause
    for essai in range(tentatives):
        try:
            ecrire_atomiquement(destination, contenu)
            return
        except PermissionError:
            if essai == tentatives - 1:
                raise
            time.sleep(pause)


# --------------------------------------------------------------------------
# Journal
# --------------------------------------------------------------------------

# Le serveur est multithreadé : deux requêtes simultanées peuvent vouloir
# écrire, et surtout faire tourner le journal, au même instant.
_verrou_journal = threading.Lock()


def ecrire_stderr(ligne):
    """Écrit sur la sortie d'erreur quand il y en a une.

    Lancé par le service Windows, le serveur tourne sous `pythonw.exe`, qui
    n'ouvre pas de console : `sys.stderr` vaut alors None. Un write direct
    lèverait AttributeError au milieu d'une requête, et le thread mourrait
    sans réponse — un dépôt perdu pour une ligne de journal.
    """
    if sys.stderr is None:
        return
    try:
        sys.stderr.write(ligne)
    except (ValueError, OSError):
        pass


def conservation_mois():
    """Durée de conservation en vigueur, toujours valide."""
    return normaliser_conservation_mois(CONSERVATION_JOURNAUX_MOIS)


def seuil_purge():
    """Âge au-delà duquel la première ligne d'une archive la condamne :
    N mois moins PURGE_INTERVALLE (D3 bis). L'avance garantit qu'aucune ligne
    ne dépasse N mois entre deux vérifications ; elle coûte au plus un jour
    de conservation."""
    return (datetime.timedelta(days=JOURS_PAR_MOIS * conservation_mois())
            - PURGE_INTERVALLE)


def generations_maximales():
    """Nombre maximal d'archives d'un journal (décision D4).

    Avec une rotation mensuelle, JOURNAL_ARCHIVES = 3 couperait la
    conservation à trois mois : le compte ne doit jamais être la borne de
    durée. N + 1 générations laissent l'âge, et lui seul, décider ; la borne
    disque reste finie (au plus JOURNAL_TAILLE_MAX par génération).
    """
    return max(JOURNAL_ARCHIVES, conservation_mois() + 1)


def _horodatage_de_tete(chemin):
    """Date de la première ligne du fichier, ou None si elle est illisible.

    Les deux journaux commencent chaque ligne par
    datetime.now().isoformat(timespec="seconds"), naïf et sans espace. Le
    motif est strict à dessein : fromisoformat() accepte plus de formes
    depuis Python 3.11 qu'en 3.9 (« 20261019 », fuseaux), et un même fichier
    ne doit pas être daté différemment selon l'interpréteur.
    """
    try:
        with open(chemin, "rb") as f:
            tete = f.readline(64)
    except OSError:
        return None
    mots = tete.decode("utf-8", errors="replace").split()
    if not mots or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", mots[0]):
        return None
    try:
        return datetime.datetime.fromisoformat(mots[0])
    except ValueError:
        return None


def _age_premiere_ligne(chemin, maintenant):
    """Âge de la première ligne du fichier, ou None si rien ne permet de le
    dire.

    Horodatage illisible, ou postérieur à l'horloge (corrompu, ou horloge
    reculée : sinon il rendrait le fichier immortel) : repli sur la date de
    modification, plus prudente. La décision D1 n'est pas tenue sur un
    fichier corrompu, mais rien ne lève.
    """
    horodatage = _horodatage_de_tete(chemin)
    if horodatage is not None and horodatage <= maintenant:
        return maintenant - horodatage
    try:
        modification = datetime.datetime.fromtimestamp(os.lstat(chemin).st_mtime)
    except (OSError, OverflowError, ValueError):
        return None
    return maintenant - modification


# Instant de la dernière purge de chaque journal, pour la limiter à une par
# intervalle. Lu et écrit sous _verrou_journal (ou hors de tout fil concurrent,
# au démarrage et dans les tests).
_derniere_purge = {}


def _est_fichier_ordinaire(chemin):
    """Vrai pour un fichier ordinaire, faux pour un lien symbolique, un
    dossier, un chemin absent ou illisible. lstat, jamais stat : un lien n'est
    pas suivi."""
    try:
        return stat.S_ISREG(os.lstat(chemin).st_mode)
    except OSError:
        return False


def purger_archives(chemin=None, maintenant=None):
    """Supprime les archives dont la première ligne a plus de N mois.

    Point nommé de l'audit (décision D6) : ne supprime que des chemins de la
    forme exacte « <journal>.<entier> », entier de 1 à CONSERVATION_MOIS_MAX + 1
    (D6 bis : baisser N ne laisse pas d'archives orphelines hors d'atteinte),
    construits un à un — jamais de recherche par motif (glob) : un
    « journal.log.bak », un « journal.log.1.x » ou un autre fichier du
    dossier ne peuvent pas être désignés. Un lien symbolique ou un dossier de
    ce nom est laissé tel quel (lstat, jamais stat). Ne lève pas, et ne
    journalise rien : elle est appelée sous _verrou_journal, non réentrant,
    et journaliser_technique() le reprendrait (interblocage).

    Mémorise l'instant de la purge (_derniere_purge) pour que l'écriture ne la
    refasse pas plus d'une fois par PURGE_INTERVALLE.

    Rend le nombre d'archives supprimées. Le défaut de chemin et d'horloge se
    résout dans le corps, comme dans faire_tourner_journal().
    """
    if chemin is None:
        chemin = JOURNAL
    if maintenant is None:
        maintenant = datetime.datetime.now()

    _derniere_purge[chemin] = maintenant
    limite = seuil_purge()
    supprimees = 0
    for rang in range(1, CONSERVATION_MOIS_MAX + 2):
        archive = "{}.{}".format(chemin, rang)
        try:
            if not _est_fichier_ordinaire(archive):
                continue
            age = _age_premiere_ligne(archive, maintenant)
            if age is not None and age > limite:
                os.remove(archive)
                supprimees += 1
        except OSError:
            continue
    return supprimees


def purger_au_demarrage():
    """Purge les archives des deux journaux avant la première écriture.

    Un serveur arrêté plusieurs mois ne tourne pas et ne purge donc rien :
    sans ce passage, les archives périmées survivraient jusqu'à la prochaine
    rotation. Les deux journaux, même si journal_technique est désactivé : la
    promesse vaut pour les fichiers déjà là.
    """
    with _verrou_journal:
        for chemin in (JOURNAL, TECHNIQUE):
            purger_archives(chemin)


def entretenir_journaux(maintenant=None):
    """Passe d'entretien des deux journaux, hors de toute écriture : rotation
    si le courant a plus d'un mois ou dépasse la taille, puis purge
    inconditionnelle des archives (le plafond d'un jour de purge_due ne
    s'applique pas ici : le fil appelle déjà à intervalle fixe).

    Sans écriture, le journal courant vieillirait seul et ses lignes
    passeraient N mois. La rotation d'un technique.log par ce chemin
    n'inscrit pas de ligne ROTATION : l'écrire créerait le fichier même
    quand journal_technique est désactivé.

    Prend _verrou_journal et ne journalise rien dessous (interblocage).
    """
    if maintenant is None:
        maintenant = datetime.datetime.now()
    with _verrou_journal:
        for chemin in (JOURNAL, TECHNIQUE):
            faire_tourner_journal(chemin, maintenant)
            purger_archives(chemin, maintenant)


def boucle_purge_periodique(arret, attente=PURGE_PERIODIQUE_SECONDES,
                            horloge=None, premier_delai=None):
    """Corps du fil de purge : toutes les `attente` secondes, entretient les
    deux journaux, jusqu'à ce que `arret` (un threading.Event) soit levé.

    Attente et événement d'arrêt s'injectent : un test passe un événement
    simulé et n'attend jamais. `arret.wait()` rend True quand l'événement est
    levé, ce qui arrête la boucle sans attendre le délai. Aucune exception
    n'arrête la boucle (un journal ne doit jamais coûter autre chose que
    lui-même), et la purge ne journalise rien : une erreur de purge se
    retrouvera à l'écriture suivante, qui repasse par les mêmes fonctions.

    La veille du certificat (C3-T2a) et la réémission (C3-T2b) se greffent sur
    ce fil plutôt que d'en ouvrir un autre. Quatre `try` SÉPARÉS, dans cet ordre :
    entretien des journaux, réémission, veille du certificat, veille de la licence
    (C8-T1a). Aucun ne peut empêcher les trois autres. La réémission passe avant
    la veille du certificat pour que celle-ci, au MÊME passage, voie le certificat
    neuf et écrive `CERTIFICAT echeance=valide`. Elles n'ont pas d'horloge
    injectée ici : celle de la purge est locale et naïve, celles du certificat
    sont en UTC, et la veille de la licence juge la date locale du PC.

    `premier_delai` est l'attente du PREMIER tour seulement (`attente` s'il est
    absent) : le serveur y passe PREMIER_PASSAGE_SECONDES, pour qu'un certificat
    déjà dans la fenêtre soit réémis cinq minutes après le démarrage et non six
    heures. Effet de bord à connaître : la veille repasse donc, elle aussi, à +5
    min, ce qui ramène à cinq minutes la durée d'un faux `adresse=changee` écrit
    au démarrage (une interface réseau pas encore montée) ; à mesurer sur la VM.
    """
    delai = attente if premier_delai is None else premier_delai
    while not arret.wait(delai):
        delai = attente
        try:
            entretenir_journaux(horloge() if horloge is not None else None)
        except Exception:
            pass
        try:
            reemettre_si_due()
        except Exception:
            pass
        try:
            veiller_certificat()
        except Exception:
            pass
        try:
            veiller_licence()
        except Exception:
            pass


def demarrer_purge_periodique():
    """Lance le fil de purge, en démon : il meurt avec le processus. Rend le
    fil et son événement d'arrêt."""
    arret = threading.Event()
    fil = threading.Thread(target=boucle_purge_periodique, args=(arret,),
                           kwargs={"premier_delai": PREMIER_PASSAGE_SECONDES},
                           name="purge-journaux", daemon=True)
    fil.start()
    return fil, arret


# Nom provisoire du journal courant pendant une rotation. Hors de la forme
# « <journal>.<entier> » : la purge ne le voit pas, et il ne se confond avec
# aucune archive.
SUFFIXE_ROTATION = ".rotation"

# Dernier échec de rotation de chaque journal : on ne retente pas à chaque
# écriture un renommage qui échoue (journal tenu ouvert sous Windows), une
# fois par PURGE_INTERVALLE suffit. Même verrou que _derniere_purge.
_rotation_ratee = {}


def _rang(chemin, rang):
    return "{}.{}".format(chemin, rang)


def _liberer_le_rang_un(chemin):
    """Décale les archives pour que « <journal>.1 » soit libre. Lève OSError.

    Chaque archive monte d'un rang seulement jusqu'au premier trou : une
    archive n'est supprimée par le compte que si la chaîne est pleine. Un
    décalage interrompu à mi-chemin, relancé, ne perd donc rien (la boucle
    d'origine supprimait « la plus ancienne » avant de savoir si le courant
    pourrait être archivé : audit C4-T2).

    Une entrée qui n'est pas un fichier ordinaire (dossier, lien) à un rang
    est une barrière : on ne la touche jamais, et le décalage s'arrête sous
    elle. Une archive part alors un peu plus tôt, ce que D1 tolère ; le
    journal courant, lui, continue de tourner. Seule une barrière au rang 1
    interdit toute rotation.
    """
    borne = generations_maximales()
    plafond = borne
    for rang in range(1, borne + 1):
        nom = _rang(chemin, rang)
        if os.path.lexists(nom) and not _est_fichier_ordinaire(nom):
            plafond = rang - 1
            break
    if plafond < 1:
        raise OSError("le rang 1 des archives est occupé par autre chose "
                      "qu'un fichier")

    libre = None
    for rang in range(1, plafond + 1):
        if not os.path.lexists(_rang(chemin, rang)):
            libre = rang
            break
    if libre is None:
        # Chaîne pleine : la plus ancienne part par le compte.
        os.remove(_rang(chemin, plafond))
        libre = plafond
    for rang in range(libre - 1, 0, -1):
        os.replace(_rang(chemin, rang), _rang(chemin, rang + 1))


def _replacer_le_temporaire(chemin):
    """Place en « .1 » le journal laissé sous son nom provisoire par une
    rotation interrompue. Sans effet s'il n'y en a pas. Ne lève pas."""
    temporaire = chemin + SUFFIXE_ROTATION
    if not _est_fichier_ordinaire(temporaire):
        return
    try:
        _liberer_le_rang_un(chemin)
        os.replace(temporaire, _rang(chemin, 1))
    except OSError:
        pass


def purge_due(chemin, maintenant):
    """Vrai si la dernière purge de ce journal remonte à PURGE_INTERVALLE ou
    plus, ou n'a jamais eu lieu. Une horloge reculée (écart négatif) compte
    comme due : mieux vaut purger trop que laisser vieillir."""
    derniere = _derniere_purge.get(chemin)
    if derniere is None:
        return True
    ecart = maintenant - derniere
    return ecart < datetime.timedelta(0) or ecart >= PURGE_INTERVALLE


def faire_tourner_journal(chemin=None, maintenant=None):
    """Archive le journal au-delà de JOURNAL_TAILLE_MAX, ou dès que sa
    première ligne a plus d'un mois (décision D2), puis purge les archives
    périmées (D3). Sans rotation, la purge est quand même revérifiée, au plus
    une fois par jour (D3 bis) : sans cela, une archive devenue éligible
    attendrait la rotation suivante et ses lignes dépasseraient N mois.

    Partagée par les deux journaux : le défaut se résout ici, dans le corps,
    et non dans la signature — sinon il serait figé à l'import, et les tests
    qui remplacent le global JOURNAL (RotationDuJournal) cesseraient d'agir
    sur cette fonction. L'horloge (`maintenant`, un datetime naïf local) suit
    la même règle et s'injecte dans les tests : jamais de sleep.

    Conserve generations_maximales() générations. Toute erreur est ignorée :
    un journal qu'on ne peut pas faire tourner ne doit pas empêcher le
    serveur de répondre. Rend True si une rotation a eu lieu, pour que
    l'appelant (déjà sous verrou dans journaliser_technique) puisse noter
    l'événement sans ré-acquérir ce verrou.
    """
    if chemin is None:
        chemin = JOURNAL
    if maintenant is None:
        maintenant = datetime.datetime.now()

    # D'abord, une rotation interrompue : ses lignes ne sont dans aucune
    # archive reconnue tant qu'elles restent sous le nom provisoire.
    _replacer_le_temporaire(chemin)

    try:
        taille = os.path.getsize(chemin)
        a_tourner = taille >= JOURNAL_TAILLE_MAX
        # Un fichier vide n'a rien à archiver, quelle que soit sa date.
        if not a_tourner and taille > 0:
            age = _age_premiere_ligne(chemin, maintenant)
            a_tourner = (age is not None
                         and age > datetime.timedelta(days=JOURS_PAR_MOIS))
    except OSError:
        # Journal absent : pas de rotation, mais des archives peuvent
        # attendre leur purge.
        a_tourner = False
    if a_tourner:
        derniere = _rotation_ratee.get(chemin)
        if (derniere is not None
                and datetime.timedelta(0) <= maintenant - derniere
                < PURGE_INTERVALLE):
            a_tourner = False
    # Un nom provisoire encore là écraserait des lignes non archivées.
    if a_tourner and os.path.lexists(chemin + SUFFIXE_ROTATION):
        a_tourner = False
    # Un non-fichier au rang 1 interdit toute rotation : on ne déplace pas le
    # courant sous son nom provisoire pour ne pas pouvoir le replacer.
    rang_un = _rang(chemin, 1)
    if a_tourner and os.path.lexists(rang_un) and not _est_fichier_ordinaire(rang_un):
        a_tourner = False
    if not a_tourner:
        if purge_due(chemin, maintenant):
            purger_archives(chemin, maintenant)
        return False

    # Le courant passe d'abord sous son nom provisoire : si ce renommage
    # échoue (journal tenu ouvert sous Windows), aucune archive n'a bougé ni
    # disparu. Le décalage ne vient qu'ensuite (audit C4-T2).
    temporaire = chemin + SUFFIXE_ROTATION
    try:
        os.replace(chemin, temporaire)
    except OSError:
        _rotation_ratee[chemin] = maintenant
        if purge_due(chemin, maintenant):
            purger_archives(chemin, maintenant)
        return False
    try:
        _liberer_le_rang_un(chemin)
        os.replace(temporaire, _rang(chemin, 1))
    except OSError:
        # Le courant reste sous son nom provisoire ; _replacer_le_temporaire
        # le placera à l'écriture suivante (et tant qu'il est là, aucune
        # nouvelle rotation ne part : pas besoin de la limite quotidienne).
        return False
    _rotation_ratee.pop(chemin, None)

    # Après le décalage, pour que l'archive qui vient d'être créée soit jugée
    # elle aussi : un journal courant resté plus de N mois sans écriture
    # s'archive puis disparaît dans le même passage.
    purger_archives(chemin, maintenant)
    return True


def journaliser(ligne):
    """Trace une ligne sur la sortie d'erreur et dans le journal."""
    ecrire_stderr(ligne)
    with _verrou_journal:
        faire_tourner_journal()
        try:
            with open(JOURNAL, "a", encoding="utf-8") as f:
                f.write(ligne)
        except OSError:
            pass


# --------------------------------------------------------------------------
# Journal technique (C4-T1) — non identifiant, conçu pour circuler
# --------------------------------------------------------------------------

def _der_du_pem(texte):
    """Le DER du SEUL bloc `CERTIFICATE` de ce texte, ou None. Ne lève jamais.

    Pendant de `certificat.der_unique`, mêmes règles de cadre et de base64 : une
    ligne BEGIN et une ligne END exactes, rien d'autre que des espaces hors du
    bloc, un corps non vide en base64 strict (donc aucune ligne `-----` dedans). Le DER
    n'est PAS validé : l'empreinte d'un DER que le parseur ne sait pas lire doit
    survivre (`charger_certificat`).

    Écrite ici plutôt que importée : `certificat` est chargé paresseusement, pour
    qu'un module absent ou cassé coûte la réémission et jamais le démarrage. Le
    test `test_le_serveur_lit_ce_que_lit_la_reemission` garde l'accord des deux.
    Le décodeur laxiste de la bibliothèque `ssl` n'est plus employé : il s'arrête
    au premier `=` de bourrage et ignore les caractères hors alphabet, de sorte
    qu'un PEM écrit deux fois rendait le premier certificat, ou rien, selon la
    longueur du DER modulo 3 (C7-T8).
    """
    debut = "-----BEGIN CERTIFICATE-----"
    fin = "-----END CERTIFICATE-----"
    try:
        etat = 0                      # 0 avant, 1 dans le bloc, 2 après
        corps = []
        for ligne in texte.split("\n"):
            ligne = ligne.strip(" \t\r")
            if ligne == debut and etat == 0:
                etat = 1
            elif ligne == fin and etat == 1:
                etat = 2
            elif etat == 1:
                # Une ligne `-----…` dans le bloc (second bloc, autre type) tombe
                # sur le base64 strict : le tiret n'est pas de l'alphabet.
                corps.append(ligne)
            elif ligne:
                return None           # du texte hors du bloc, second BEGIN compris
        corps = "".join(corps)
        if etat != 2 or not corps:
            return None
        return base64.b64decode(corps, validate=True)
    except (ValueError, AttributeError):
        return None


def _der_du_fichier(chemin):
    """Le DER du certificat que contient ce fichier PEM, ou None s'il est absent,
    illisible, hors ASCII, mal encadré ou s'il contient autre chose qu'UN bloc
    `CERTIFICATE` au base64 strict. Le fichier n'est ouvert qu'une fois, et
    c'est le SEUL endroit qui l'ouvre : `charger_certificat` en tire trois réponses
    d'une même lecture, jamais d'un état hybride (C3-T3c, R5)."""
    try:
        with open(chemin, encoding="ascii") as f:
            pem = f.read()
    except (OSError, ValueError):
        return None
    return _der_du_pem(pem)


def _empreinte_der(der):
    """Seize premiers chiffres hexadécimaux du SHA-256 du DER. Une seule définition
    de l'empreinte : celle que compare la réémission est celle que le journal écrit."""
    return hashlib.sha256(der).hexdigest()[:16]


def empreinte_certificat(chemin):
    """Seize premiers chiffres hexadécimaux du SHA-256 du certificat.

    Substitut d'adresse (décision D2) : le certificat porte l'adresse en
    subjectAltName, donc toute réémission pour une nouvelle adresse change
    l'empreinte, sans que celle-ci ne soit elle-même une adresse ni ne
    s'inverse. Bibliothèque standard seule ; aucune clé privée n'est lue.
    """
    der = _der_du_fichier(chemin)
    return "indisponible" if der is None else _empreinte_der(der)


def verdict_certificat(empreinte):
    """Compare l'empreinte courante à celle inscrite au dernier démarrage.

    Relit la dernière ligne DEMARRAGE de technique.log, sans lire d'archive
    ni tenir d'état séparé (étape 7) : si rien n'est trouvé, ou en cas
    d'erreur de lecture, le verdict est "premier démarrage observé". Un
    fichier non décodable (réenregistré en ANSI par un correspondant, ou
    tronqué en plein caractère multi-octets par un disque plein) lève
    UnicodeDecodeError, qui dérive de ValueError et non d'OSError : sans ce
    second type, l'exception remonte et empêche le serveur de démarrer —
    exactement ce que le §11 du contrat interdit à ce journal de faire.
    """
    try:
        with open(TECHNIQUE, encoding="utf-8") as f:
            lignes = f.readlines()
    except (OSError, ValueError):
        return "premier démarrage observé"

    precedente = None
    for ligne in reversed(lignes):
        # Le jeton exact après l'horodatage, pas une sous-chaîne : sans cela,
        # DEMARRAGE_REFUSE (C6-T7) passait pour un démarrage sans empreinte et
        # le verdict suivant annonçait à tort « premier démarrage observé ».
        if re.match(r"\S+ DEMARRAGE(?:\s|$)", ligne):
            correspondance = re.search(r"certificat=([0-9a-f]+)", ligne)
            if correspondance:
                precedente = correspondance.group(1)
            break

    if precedente is None:
        return "premier démarrage observé"
    if precedente == empreinte:
        return "certificat identique au démarrage précédent"
    return "certificat différent du démarrage précédent"


def classe_route(chemin):
    """Classe un chemin canonique en une des catégories fermées.

    Jamais un chemin brut, contrôlé par le client, n'atteint le journal
    technique (décision D3) : une tentative de traversée ou un nom de
    fichier ne traverse jamais cette fonction, qui ne rend que des membres
    de ROUTES_TECHNIQUES.
    """
    if chemin == "/depot":
        return "depot"
    if chemin == "/sante":
        return "sante"
    if chemin == "/cabinet":
        return "cabinet"
    if chemin == "/etat":
        return "etat"
    if chemin == "/licence":
        return "licence"
    if chemin in ("/", ""):
        return "formulaire"
    extension = os.path.splitext(chemin)[1].lower()
    if extension in EXTENSIONS_SERVIES:
        return "formulaire"
    return "autre"


def detail_refus_depot(motif):
    """Compose le détail d'un dépôt refusé, sur un vocabulaire fermé : une
    valeur hors de MOTIFS_REFUS_DEPOT devient "motif-inconnu" plutôt que
    d'être recopiée telle quelle."""
    if motif not in MOTIFS_REFUS_DEPOT:
        motif = "motif-inconnu"
    return "refus motif={}".format(motif)


def detail_auth_refusee(route, motif, echecs, attente):
    """Compose le détail d'un refus d'authentification : une classe de route
    fermée, un motif fermé et deux nombres, rien d'autre. Un motif hors de
    MOTIFS_AUTH_REFUSEE devient "motif-inconnu" plutôt que d'être recopié ;
    ni identifiant présenté, ni en-tête, ni adresse, ni chemin brut n'entrent
    dans la chaîne (C6-T2)."""
    if motif not in MOTIFS_AUTH_REFUSEE:
        motif = "motif-inconnu"
    return "route={} identifiants={} echecs={} attente={:.1f}".format(
        route, motif, echecs, attente)


def detail_refus_logo(motif):
    """Compose le détail d'un logo refusé, sur un vocabulaire fermé : jamais
    le chemin, qui est une saisie libre (enseigne, nom de session Windows) et
    n'a pas sa place dans technique.log (décision D8)."""
    if motif not in MOTIFS_REFUS_LOGO:
        motif = "motif-inconnu"
    return "refus motif={}".format(motif)


def detail_refus_demarrage(motif):
    """Compose le détail d'un démarrage refusé, sur un vocabulaire fermé :
    jamais un chemin, qui peut porter un nom de session Windows et n'a pas sa
    place dans technique.log."""
    if motif not in MOTIFS_REFUS_DEMARRAGE:
        motif = "motif-inconnu"
    return "refus motif={}".format(motif)


def detail_depot_ok(octets):
    """Compose le détail d'un dépôt réussi : une taille, jamais un nom."""
    return "ok {} octets".format(octets)


def detail_depot_deja_recu(octets):
    """Compose le détail d'un bilan renvoyé, que le PC avait déjà : une taille,
    jamais un nom."""
    return "deja-recu {} octets".format(octets)


def detail_echec_ecriture(erreur):
    """Compose le détail d'un échec d'écriture à partir d'errno et de
    strerror seuls : str(OSError) inclurait le chemin complet, donc le nom
    du patient (décision D4). C'est le point le plus facile à rater de tout
    le contrat — d'où une fonction dédiée, plutôt qu'un formatage recopié à
    chaque site."""
    if isinstance(erreur, VerrouDepotOccupe):
        return "motif=verrou-occupe"
    return "errno={} {}".format(erreur.errno, erreur.strerror)


def _ajouter_ligne_technique(ligne):
    try:
        with open(TECHNIQUE, "a", encoding="utf-8") as f:
            f.write(ligne)
    except OSError:
        pass


def journaliser_technique(evenement, detail=""):
    """Trace une ligne dans technique.log, sans jamais rien écrire sur
    stderr (décision D5, pour ne pas doubler chaque ligne), ni lever sur un
    nom d'événement fautif : un journal ne doit jamais coûter un dépôt.
    """
    if not JOURNAL_TECHNIQUE_ACTIF:
        return
    if evenement not in EVENEMENTS_TECHNIQUES:
        evenement = "EVENEMENT_INCONNU"

    # L'horodatage est sans espace (isoformat, timespec="seconds") : le
    # premier mot de chaque ligne en est un, et le test anti-fuite s'appuie
    # sur ce fait pour appliquer le motif IPv6 à la ligne privée de son
    # premier mot.
    horodatage = datetime.datetime.now().isoformat(timespec="seconds")

    with _verrou_journal:
        # faire_tourner_journal() est appelée ici, sous le verrou déjà
        # acquis : surtout ne jamais rappeler journaliser_technique() depuis
        # l'intérieur de ce bloc, ce serait un interblocage (verrou non
        # réentrant). L'événement ROTATION s'écrit donc directement.
        if faire_tourner_journal(TECHNIQUE):
            _ajouter_ligne_technique("{} {} archive\n".format(
                datetime.datetime.now().isoformat(timespec="seconds"),
                EVENEMENT_ROTATION))
        _ajouter_ligne_technique("{} {} {}\n".format(
            horodatage, evenement, detail))


# --------------------------------------------------------------------------
# Page d'état (C4-T3) — lecture seule, conçue pour circuler comme technique.log
# --------------------------------------------------------------------------

# Rien de ce qui suit ne reçoit le gestionnaire de requête : ces fonctions
# n'ont structurellement pas accès à l'adresse du client (une garde statique
# de tests/test_serveur.py le vérifie sur l'arbre syntaxique).

def identite_renseignee(config):
    """Vrai quand le praticien est nommé dans la configuration.

    Même critère que le formulaire (formulaire/script.js) : sans lui l'export
    est refusé. Isolé ici pour que le démarrage et la page d'état ne
    puissent pas diverger.
    """
    return bool(config["cabinet"]["praticien"].strip())


# Étiquettes de l'ASN.1 DER utilisées par lire_certificat.
_DER_SEQUENCE = 0x30
_DER_UTCTIME = 0x17
_DER_GENERALIZEDTIME = 0x18
_DER_VERSION = 0xA0
_DER_EXTENSIONS = 0xA3
_DER_ADRESSE_IP = 0x87
_DER_OCTETS = 0x04
# 2.5.29.17, subjectAltName.
_OID_NOMS_ALTERNATIFS = bytes((0x55, 0x1D, 0x11))


def _element_der(donnees, debut, fin):
    """(étiquette, début du contenu, fin du contenu) de l'élément DER qui
    commence à `debut`. Lève ValueError si l'élément dépasse `fin`.

    Toute longueur lue est confrontée à la borne avant d'être suivie, et
    chaque appel avance d'au moins deux octets : aucune boucle de l'appelant
    ne peut tourner sans fin sur un fichier abîmé.
    """
    if fin - debut < 2:
        raise ValueError("élément DER tronqué")
    etiquette = donnees[debut]
    if etiquette & 0x1F == 0x1F:
        raise ValueError("étiquette DER à plusieurs octets non gérée")
    longueur = donnees[debut + 1]
    position = debut + 2
    if longueur & 0x80:
        nombre = longueur & 0x7F
        # 0x80 (longueur indéfinie) est interdite en DER ; plus de quatre
        # octets de longueur dépasse de loin un certificat.
        if nombre == 0 or nombre > 4 or position + nombre > fin:
            raise ValueError("longueur DER invalide")
        longueur = int.from_bytes(donnees[position:position + nombre], "big")
        position += nombre
    if position + longueur > fin:
        raise ValueError("élément DER plus long que son conteneur")
    return etiquette, position, position + longueur


def _enfants_der(donnees, debut, fin):
    """Les éléments successifs de donnees[debut:fin], en triplets."""
    enfants = []
    while debut < fin:
        element = _element_der(donnees, debut, fin)
        enfants.append(element)
        debut = element[2]
    return enfants


def _temps_der(etiquette, contenu):
    """Un UTCTime (AAMMJJhhmmssZ) ou un GeneralizedTime (AAAAMMJJhhmmssZ).

    Pour l'UTCTime, une année inférieure à 50 est en 20AA, sinon en 19AA
    (RFC 5280, 4.1.2.5.1). Les formes sans secondes ou avec décalage, que la
    RFC interdit, sont refusées plutôt que devinées.
    """
    texte = contenu.decode("ascii")
    if etiquette == _DER_UTCTIME:
        modele = r"([0-9]{2})([0-9]{2})([0-9]{2})([0-9]{2})([0-9]{2})([0-9]{2})Z"
    elif etiquette == _DER_GENERALIZEDTIME:
        modele = r"([0-9]{4})([0-9]{2})([0-9]{2})([0-9]{2})([0-9]{2})([0-9]{2})Z"
    else:
        raise ValueError("étiquette de date inattendue")
    trouve = re.fullmatch(modele, texte)
    if trouve is None:
        raise ValueError("date DER mal formée")
    nombres = [int(n) for n in trouve.groups()]
    if etiquette == _DER_UTCTIME:
        nombres[0] += 2000 if nombres[0] < 50 else 1900
    return datetime.datetime(*nombres, tzinfo=datetime.timezone.utc)


def _adresses_alternatives(der, debut, fin):
    """Adresses IP du subjectAltName, parmi les extensions de [3]."""
    etiquette, debut, fin = _element_der(der, debut, fin)
    if etiquette != _DER_SEQUENCE:
        raise ValueError("extensions : séquence attendue")
    adresses = []
    for etiquette, debut, fin in _enfants_der(der, debut, fin):
        if etiquette != _DER_SEQUENCE:
            continue
        # Extension : OID, criticité facultative, valeur en OCTET STRING.
        parties = _enfants_der(der, debut, fin)
        _, debut_oid, fin_oid = parties[0]
        if der[debut_oid:fin_oid] != _OID_NOMS_ALTERNATIFS:
            continue
        etiquette, debut, fin = parties[-1]
        if etiquette != _DER_OCTETS:
            raise ValueError("subjectAltName : octets attendus")
        etiquette, debut, fin = _element_der(der, debut, fin)
        if etiquette != _DER_SEQUENCE:
            raise ValueError("subjectAltName : séquence attendue")
        for etiquette, debut, fin in _enfants_der(der, debut, fin):
            if etiquette == _DER_ADRESSE_IP:
                adresses.append(ipaddress.ip_address(der[debut:fin]))
    return tuple(adresses)


def _analyser_certificat(der):
    """(expiration, adresses IP) du certificat DER ; lève sur tout défaut."""
    etiquette, debut, fin = _element_der(der, 0, len(der))
    if etiquette != _DER_SEQUENCE:
        raise ValueError("certificat : séquence attendue")
    etiquette, debut, fin = _element_der(der, debut, fin)
    if etiquette != _DER_SEQUENCE:
        raise ValueError("tbsCertificate : séquence attendue")
    champs = _enfants_der(der, debut, fin)

    # version [0] facultative, puis serialNumber, signature, issuer, validity,
    # subject, subjectPublicKeyInfo ; ensuite les facultatifs, dont [3].
    rang = 1 if champs[0][0] == _DER_VERSION else 0
    etiquette, debut, fin = champs[rang + 3]
    if etiquette != _DER_SEQUENCE:
        raise ValueError("validity : séquence attendue")
    dates = _enfants_der(der, debut, fin)
    etiquette, debut, fin = dates[1]
    expire_le = _temps_der(etiquette, der[debut:fin])

    adresses = ()
    for etiquette, debut, fin in champs[rang + 6:]:
        if etiquette == _DER_EXTENSIONS:
            adresses = _adresses_alternatives(der, debut, fin)
    return expire_le, adresses


def _lire_certificat_der(der):
    """Le corps de `lire_certificat`, sur un DER déjà lu : la réponse vide si ce
    n'est pas un certificat que le parseur sait lire (ou si `der` est None)."""
    vide = {"expire_le": None, "adresses": ()}
    if der is None:
        return vide
    try:
        expire_le, adresses = _analyser_certificat(der)
    except (ValueError, IndexError):
        return vide
    return {"expire_le": expire_le, "adresses": adresses}


def _lire_debut_der(der):
    """Le corps de `lire_debut_certificat`, sur un DER déjà lu : None si la date
    de début n'est pas lisible (ou si `der` est None)."""
    if der is None:
        return None
    try:
        etiquette, debut, fin = _element_der(der, 0, len(der))
        if etiquette != _DER_SEQUENCE:
            return None
        etiquette, debut, fin = _element_der(der, debut, fin)
        if etiquette != _DER_SEQUENCE:
            return None
        champs = _enfants_der(der, debut, fin)
        rang = 1 if champs[0][0] == _DER_VERSION else 0
        etiquette, debut, fin = champs[rang + 3]
        if etiquette != _DER_SEQUENCE:
            return None
        etiquette, debut, fin = _enfants_der(der, debut, fin)[0]
        return _temps_der(etiquette, der[debut:fin])
    except (ValueError, IndexError):
        return None


def lire_certificat(chemin):
    """Date d'expiration (UTC) et adresses IP du subjectAltName du certificat.

    Rend {"expire_le": datetime | None, "adresses": tuple d'ipaddress} et ne
    lève jamais : un fichier absent, tronqué ou qui n'est pas un certificat
    donne une réponse vide, que la page d'état affiche comme « inconnue ».

    Parseur DER minimal plutôt que ssl._ssl._test_decode_cert : celle-ci est
    privée et préfixée « _test », donc retirable sans dépréciation (D4). La
    bibliothèque standard n'expose rien de public pour lire ces champs.
    """
    return _lire_certificat_der(_der_du_fichier(chemin))


def lire_debut_certificat(chemin):
    """Date de début de validité (UTC) du certificat, ou None (C3-T2b).

    Totale comme `lire_certificat`, dont elle partage les lecteurs DER, mais
    écrite à part : `lire_certificat` n'a jamais lu cette date, et la veille de
    C3-T2a ne la regarde pas. Elle sert à un seul usage : savoir que le certificat
    servi n'est « pas encore valide » (une réémission faite pendant que l'horloge
    du PC avançait), pour le réémettre une fois l'heure corrigée.
    """
    return _lire_debut_der(_der_du_fichier(chemin))


def charger_certificat(chemin):
    """Ce que le serveur sait du certificat qu'il SERT : la valeur de
    CERTIFICAT_CHARGE. Une seule définition, pour le démarrage et pour la
    réémission, de sorte que les deux ne puissent pas diverger.

    Le fichier est ouvert UNE fois (C3-T3c, R5) : l'expiration, le début et
    l'empreinte viennent des mêmes octets. L'empreinte ne dépend que du décodage
    PEM, comme celle de `empreinte_certificat` : un DER que le parseur ne sait pas
    lire garde la sienne."""
    der = _der_du_fichier(chemin)
    return dict(_lire_certificat_der(der), valide_depuis=_lire_debut_der(der),
                empreinte="indisponible" if der is None else _empreinte_der(der))


def adresse_portee(adresse):
    """Vrai si cette adresse est portée par une interface de ce PC.

    Demande au système plutôt que de deviner (D5) : un bind sur le port 0
    réussit si et seulement si l'adresse est locale. Aucun paquet n'est émis,
    aucune résolution de nom n'a lieu (voir le piège getfqdn de
    ServeurBilan.server_bind), la socket n'écoute pas et se ferme aussitôt.
    """
    try:
        adresse = ipaddress.ip_address(adresse)
        famille = socket.AF_INET6 if adresse.version == 6 else socket.AF_INET
        with socket.socket(famille, socket.SOCK_STREAM) as essai:
            essai.bind((str(adresse), 0))
    except (OSError, ValueError):
        return False
    return True


def verdict_adresse(adresses, est_portee=adresse_portee):
    """Le certificat couvre-t-il encore une adresse de ce PC ?

    Rend toujours un membre de VERDICTS_ADRESSE, jamais une adresse. Les
    adresses de boucle sont ignorées : le PC les porte toujours, elles ne
    disent rien d'un changement de box. Recalculé à chaque requête, car
    l'incident survient serveur en marche.
    """
    candidates = [a for a in adresses if not a.is_loopback]
    if not candidates:
        return "indéterminé"
    if any(est_portee(a) for a in candidates):
        return "conforme"
    return "adresse changée"


def echeance_certificat(expire_le, maintenant):
    """Où en est l'échéance : (jeton d'ECHEANCES_CERTIFICAT, jours restants).

    Fonction totale : une date absente, naïve face à une date avec fuseau, ou
    qui n'est pas une date, donne ("inconnue", None). Les jours sont le plancher
    de (expire_le - maintenant), comme sur la page d'état : « J+0 » désigne
    donc les vingt-quatre dernières heures, encore « urgent ».
    """
    try:
        jours = (expire_le - maintenant).days
    except (TypeError, ValueError, OverflowError, AttributeError):
        return "inconnue", None
    if jours < 0:
        return "expire", jours
    if jours <= JOURS_CERTIFICAT_URGENT:
        return "urgent", jours
    if jours < JOURS_CERTIFICAT_A_RENOUVELER:
        return "a-renouveler", jours
    return "valide", jours


def etat_certificat(expire_le, adresses, maintenant, est_portee=adresse_portee):
    """(échéance, jours, jeton d'adresse) du certificat chargé : la matière
    de la ligne CERTIFICAT, sans rien d'écrit ni d'affiché."""
    echeance, jours = echeance_certificat(expire_le, maintenant)
    adresse = JETONS_ADRESSE[verdict_adresse(adresses, est_portee)]
    return echeance, jours, adresse


def formater_detail_certificat(echeance, jours, adresse):
    return "echeance={} jours={} adresse={}".format(
        echeance, "inconnu" if jours is None else jours, adresse)


def detail_certificat(expire_le, adresses, maintenant, est_portee=adresse_portee):
    """Détail de la ligne CERTIFICAT : trois jetons, jamais une adresse.

    Exactement `echeance=<jeton> jours=<entier ou inconnu> adresse=<jeton>` :
    ni « . » ni « : », donc rien qu'un motif d'adresse puisse reconnaître. Le
    nombre de jours est un entier, jamais un texte venu du certificat.
    """
    return formater_detail_certificat(
        *etat_certificat(expire_le, adresses, maintenant, est_portee))


# Dernier état écrit par veiller_certificat et instant monotone de l'écriture.
# En mémoire seulement : perdu au redémarrage, qui réécrit de toute façon la
# ligne (D6). Un verrou PROPRE : ni _verrou_journal ni _verrou_compteurs.
_VEILLE_CERTIFICAT = {"etat": None, "mono": None}
_verrou_veille = threading.Lock()


def veiller_certificat(maintenant=None, mono=time.monotonic):
    """Écrit la ligne CERTIFICAT quand D6 le demande, sinon se tait.

    La ligne est écrite : toujours au premier appel (le démarrage) ; ensuite si
    l'état (échéance, adresse) a changé ; ou, hors état nominal, si la dernière
    écriture date d'au moins INTERVALLE_RAPPEL_CERTIFICAT. Les jours n'entrent
    pas dans la comparaison, sans quoi chaque cabinet écrirait une ligne par
    jour. Lit CERTIFICAT_CHARGE, ce qui est servi, jamais le fichier (D8).

    Totale : sans certificat chargé elle ne fait rien. La décision se prend sous
    un verrou propre, l'écriture hors de tout verrou : journaliser_technique
    prend _verrou_journal, qui n'est pas réentrant.
    """
    charge = CERTIFICAT_CHARGE
    if charge is None:
        return
    if maintenant is None:
        maintenant = datetime.datetime.now(datetime.timezone.utc)
    echeance, jours, adresse = etat_certificat(
        charge.get("expire_le"), charge.get("adresses", ()), maintenant)
    etat = (echeance, adresse)
    with _verrou_veille:
        dernier = _VEILLE_CERTIFICAT["etat"]
        instant = mono()
        ecrire = (
            dernier is None
            or etat != dernier
            or (etat != ETAT_CERTIFICAT_NOMINAL
                and instant - _VEILLE_CERTIFICAT["mono"]
                >= INTERVALLE_RAPPEL_CERTIFICAT))
        if ecrire:
            _VEILLE_CERTIFICAT["etat"] = etat
            _VEILLE_CERTIFICAT["mono"] = instant
    if ecrire:
        journaliser_technique(
            "CERTIFICAT", formater_detail_certificat(echeance, jours, adresse))


def avertissement_certificat(echeance, jours, reemission_active=True):
    """La phrase de la console pour un certificat « urgent » ou « expire », ou
    None. Sans adresse : la console peut être photographiée.

    Avec la réémission automatique (C3-T2b), le serveur réémet seul, cinq minutes
    après le démarrage : la phrase le dit, et renvoie à la ligne `REEMISSION` de
    technique.log si cela ne se produit pas. Réglage à `false` : le geste reste
    manuel, et la phrase le dit aussi.
    """
    if echeance == "expire":
        debut = ("AVERTISSEMENT : certificat expiré — le serveur répond, mais "
                 "chaque tablette affichera un avertissement de sécurité. ")
    elif echeance == "urgent":
        reste = ("moins d'un jour" if jours == 0
                 else "{} jour{}".format(jours, "s" if jours > 1 else ""))
        debut = "AVERTISSEMENT : certificat expirant dans {} — ".format(reste)
    else:
        return None
    if reemission_active:
        return (debut + "le serveur le réémet seul dans les minutes qui suivent "
                "(ligne REEMISSION de technique.log) ; si cela n'a pas eu lieu, "
                "envoyer technique.log au support (mode d'emploi, « Le "
                "certificat serveur expire »).")
    return (debut + "la réémission automatique est désactivée : le réémettre à "
            "la main sans attendre (mode d'emploi, « Le certificat serveur "
            "expire »).")


def dernieres_lignes_techniques():
    """Au plus LIGNES_ETAT dernières lignes de technique.log courant, ou None
    quand le journal technique est désactivé.

    Jamais d'archive, jamais journal.log : seul le fichier conçu pour
    circuler. Lue sous le verrou des journaux pour ne pas tenir le fichier
    ouvert pendant une rotation, qui le renomme. Ce verrou n'est pas
    réentrant : surtout ne pas appeler cette fonction d'un point qui le tient.
    """
    if not JOURNAL_TECHNIQUE_ACTIF:
        return None
    try:
        with _verrou_journal:
            with open(TECHNIQUE, "rb") as f:
                taille = f.seek(0, os.SEEK_END)
                debut = max(0, taille - QUEUE_ETAT_OCTETS)
                f.seek(debut)
                brut = f.read(QUEUE_ETAT_OCTETS)
    except OSError:
        return []
    # Seul le saut de ligne sépare les lignes : splitlines() couperait aussi
    # sur des caractères que le texte d'une erreur TLS peut porter.
    lignes = [l.rstrip("\r") for l in brut.decode("utf-8", errors="replace").split("\n")]
    if lignes and lignes[-1] == "":
        lignes.pop()
    # La lecture a pu commencer au milieu d'une ligne.
    if debut > 0 and lignes:
        lignes = lignes[1:]
    return lignes[-LIGNES_ETAT:]


def _json_strict(octets):
    """Le JSON strict de `octets` (clé en double, NaN, BOM refusés), ou ValueError.

    La lecture est celle de paquet_signe : ce que le client de mise à jour a écrit
    se relit exactement comme il le relit lui-même."""
    try:
        return paquet_signe.lire_json_strict(octets, "MANIFESTE_MALFORME")
    except paquet_signe.PaquetRefuse as erreur:
        raise ValueError(erreur.detail)


_ETAT_MAJ_ILLISIBLE = {
    "maj_etape": ETAPE_MAJ_ILLISIBLE, "maj_resultat": None, "maj_code": None,
    "maj_le": None, "maj_version": None, "maj_controle_le": None}
_ETAT_MAJ_ABSENT = dict(_ETAT_MAJ_ILLISIBLE, maj_etape=ETAPE_MAJ_ABSENTE)


def lire_etat_maj(dossier=None):
    """Les six informations `maj_*` de /etat, lues dans `etat.json`.

    Le fichier est écrit par UN AUTRE processus (maj.py) : rien n'en est recopié
    tel quel. Chaque valeur est confrontée à un vocabulaire ou à une forme
    fermés, et une seule valeur hors forme rend `illisible` partout (un état à
    moitié cru serait pire qu'un état inconnu). Un chemin, une adresse, un nom
    de fichier ne passent pas ces formes, par construction. Aucune levée : une
    page d'état ne doit jamais coûter un diagnostic.
    """
    chemin = os.path.join(DOSSIER_MAJ if dossier is None else dossier, ETAT_MAJ)
    try:
        info = os.lstat(chemin)
    except FileNotFoundError:
        return dict(_ETAT_MAJ_ABSENT)
    except OSError:
        return dict(_ETAT_MAJ_ILLISIBLE)
    # Fichier ordinaire exigé : un lien ou un tube nommé n'est pas lu.
    if not stat.S_ISREG(info.st_mode):
        return dict(_ETAT_MAJ_ILLISIBLE)
    try:
        with open(chemin, "rb") as f:
            brut = f.read(TAILLE_MAX_ETAT_MAJ + 1)
        if len(brut) > TAILLE_MAX_ETAT_MAJ:
            return dict(_ETAT_MAJ_ILLISIBLE)
        contenu = _json_strict(brut)
    except (OSError, ValueError):
        return dict(_ETAT_MAJ_ILLISIBLE)
    if not isinstance(contenu, dict):
        return dict(_ETAT_MAJ_ILLISIBLE)

    def valeur(cle, valide):
        brute = contenu.get(cle)
        if brute is None:
            return None
        if not isinstance(brute, str) or not valide(brute):
            raise ValueError(cle)
        return brute

    try:
        etape = contenu.get("etape")
        if etape not in ETAPES_MAJ:
            raise ValueError("etape")
        return {
            "maj_etape": etape,
            "maj_resultat": valeur("resultat", lambda v: v in RESULTATS_MAJ),
            "maj_code": valeur("code", lambda v: MOTIF_CODE_MAJ.fullmatch(v) is not None),
            "maj_le": valeur(
                "le", lambda v: MOTIF_HORODATAGE_MAJ.fullmatch(v) is not None),
            "maj_version": valeur(
                "version", lambda v: paquet_signe.MOTIF_VERSION.fullmatch(v) is not None),
            # La date du dernier contrôle réseau du client (C5-T2b) : le seul signe
            # qui distingue « la tâche tourne et rien n'est publié » de « la tâche
            # ne tourne plus ».
            "maj_controle_le": valeur(
                "controle_le",
                lambda v: MOTIF_HORODATAGE_MAJ.fullmatch(v) is not None),
        }
    except ValueError:
        return dict(_ETAT_MAJ_ILLISIBLE)


def construire_etat(config, dossier_pdf):
    """Les informations de CLES_ETAT, et rien d'autre.

    Dictionnaire écrit en clair, clé par clé : ni la configuration, ni le
    dossier des PDF ne s'y sérialisent. Le chemin du dossier peut porter le
    nom de session du praticien et str(OSError) porte un chemin complet
    (décision D4 de C4-T1) : seul l'espace libre en sort, ou None.
    """
    charge = CERTIFICAT_CHARGE or {}
    expire_le = charge.get("expire_le")
    try:
        libre = shutil.disk_usage(dossier_pdf).free
    except (OSError, ValueError):
        libre = None
    etat_licence, fin_licence, _, _ = etat_licence_courant()
    return {
        "version": VERSION_EN_COURS or VERSION_INCONNUE,
        "demarre_le": DEMARRE_LE,
        "dernier_depot": DERNIER_DEPOT,
        "disque_libre_octets": libre,
        "certificat_expire_le": (
            expire_le.strftime("%Y-%m-%dT%H:%M:%SZ") if expire_le else None),
        # Un jeton seul, recalculé à chaque requête sur ce qui est servi (D8).
        "certificat_echeance": echeance_certificat(
            expire_le, datetime.datetime.now(datetime.timezone.utc))[0],
        # Un jeton de RESULTATS_REEMISSION, lu une seule fois (C3-T2b).
        "certificat_reemission": RESULTAT_REEMISSION,
        "certificat_empreinte": charge.get("empreinte", "indisponible"),
        "certificat_adresse": verdict_adresse(charge.get("adresses", ())),
        "identite_cabinet": identite_renseignee(config),
        **lire_etat_maj(),
        # Trois jetons ou une date AAAA-MM-JJ : jamais le client, ni le motif.
        "licence_mode": LICENCE_MODE,
        "licence_etat": etat_licence,
        "licence_fin": fin_licence.isoformat() if fin_licence else None,
        "journal_technique": dernieres_lignes_techniques(),
    }


def rendre_etat_json(etat):
    return json.dumps(etat, ensure_ascii=False)


# Phrase affichée par verdict : le mot seul ne dit pas quoi faire. Les clés
# se dérivent de VERDICTS_ADRESSE (un test le vérifie), sans adresse.
EXPLICATIONS_ADRESSE = {
    "conforme": "le certificat couvre une adresse portée par ce PC.",
    "adresse changée": (
        "le certificat ne couvre aucune adresse que ce PC porte en ce moment. "
        "Soit l'adresse a changé : réémettre le certificat (mode d'emploi, "
        "« L'adresse du PC a changé »). Soit une interface réseau est "
        "débranchée (Wi-Fi coupé, câble) : la rebrancher et recharger la page."),
    "indéterminé": (
        "rien à comparer : le certificat ne porte que des adresses de boucle "
        "(localhost), ou il n'a pas pu être lu."),
}


# Phrase affichée par échéance : le jeton seul ne dit pas quoi faire. Les clés se
# dérivent d'ECHEANCES_CERTIFICAT (garde de module ci-dessous), sans adresse.
EXPLICATIONS_ECHEANCE = {
    "valide": "le certificat est valable encore longtemps : rien à faire.",
    "a-renouveler": (
        "le certificat expire dans moins de {} jours : le serveur le réémet "
        "seul (réémission automatique). Si la ligne « Réémission du "
        "certificat » ci-dessous reste en échec plus d'une journée, envoyer "
        "technique.log au support (mode d'emploi, « Le certificat serveur "
        "expire »).".format(JOURS_CERTIFICAT_A_RENOUVELER)),
    "urgent": (
        "le certificat expire dans {} jours ou moins : le serveur doit l'avoir "
        "réémis seul. Si la ligne « Réémission du certificat » ci-dessous "
        "n'indique pas « reemis » depuis plus d'une journée, envoyer "
        "technique.log au support (mode d'emploi, « Le certificat serveur "
        "expire »).".format(JOURS_CERTIFICAT_URGENT)),
    "expire": (
        "le certificat a expiré : le serveur répond encore, mais chaque "
        "tablette affiche un avertissement de sécurité. La réémission "
        "automatique aurait dû avoir lieu : lire la ligne « Réémission du "
        "certificat » ci-dessous et envoyer technique.log au support (mode "
        "d'emploi, « Le certificat serveur expire »)."),
    "inconnue": (
        "la date d'expiration n'a pas pu être lue : envoyer technique.log au "
        "support (mode d'emploi, « Le second journal »)."),
}
if set(EXPLICATIONS_ECHEANCE) != set(ECHEANCES_CERTIFICAT):
    # Levée explicite, jamais `assert` (voir EVENEMENT_ROTATION plus haut).
    raise AssertionError(
        "EXPLICATIONS_ECHEANCE doit couvrir exactement ECHEANCES_CERTIFICAT")


# Les mêmes échéances quand la réémission automatique est désactivée (réglage
# `false`, C3-T2b) : aucune réémission ne viendra, la phrase renvoie donc au geste
# manuel. Seules les échéances que la réémission aurait traitées changent ; les
# autres gardent EXPLICATIONS_ECHEANCE (voir explication_echeance).
EXPLICATIONS_ECHEANCE_MANUELLE = {
    "a-renouveler": (
        "le certificat expire dans moins de {} jours et la réémission "
        "automatique est désactivée : le réémettre à la main avant l'échéance "
        "(mode d'emploi, « Le certificat serveur expire »).".format(
            JOURS_CERTIFICAT_A_RENOUVELER)),
    "urgent": (
        "le certificat expire dans {} jours ou moins et la réémission "
        "automatique est désactivée : le réémettre à la main sans attendre "
        "(mode d'emploi, « Le certificat serveur expire »).".format(
            JOURS_CERTIFICAT_URGENT)),
    "expire": (
        "le certificat a expiré : le serveur répond encore, mais chaque "
        "tablette affiche un avertissement de sécurité. La réémission "
        "automatique est désactivée : le réémettre à la main (mode d'emploi, "
        "« Le certificat serveur expire »)."),
}
if set(EXPLICATIONS_ECHEANCE_MANUELLE) != ECHEANCES_A_REEMETTRE:
    # Levée explicite, jamais `assert` (voir EVENEMENT_ROTATION plus haut).
    raise AssertionError(
        "EXPLICATIONS_ECHEANCE_MANUELLE doit couvrir exactement "
        "ECHEANCES_A_REEMETTRE")


def explication_echeance(echeance, reemission):
    """La phrase de la ligne « Échéance du certificat » : celle de la réémission
    automatique, sauf si `reemission` (la valeur de certificat_reemission) dit
    qu'elle est désactivée, auquel cas la phrase renvoie au geste manuel."""
    if reemission == "desactivee" and echeance in EXPLICATIONS_ECHEANCE_MANUELLE:
        return EXPLICATIONS_ECHEANCE_MANUELLE[echeance]
    return EXPLICATIONS_ECHEANCE.get(echeance, "")


# Phrase affichée par résultat de réémission (C3-T2b), sur le modèle de la table
# ci-dessus : sans adresse, sans chemin, sans texte d'exception.
EXPLICATIONS_REEMISSION = {
    "aucune": (
        "aucune réémission n'a été nécessaire depuis le démarrage du serveur."),
    "reemis": (
        "le certificat a été réémis automatiquement : il est servi aux "
        "nouvelles connexions, et l'ancien est gardé à côté."),
    "echec": (
        "la dernière tentative de réémission automatique a échoué ; le serveur "
        "la retente toutes les six heures et garde l'ancien certificat. Si cela "
        "dure plus d'une journée, envoyer technique.log au support (mode "
        "d'emploi, « Le certificat serveur expire »)."),
    "desactivee": (
        "la réémission automatique est désactivée (réglage "
        "reemission_automatique) : le serveur ne touche pas au certificat, qui "
        "se réémet à la main (mode d'emploi, « Le certificat serveur "
        "expire »)."),
}
if set(EXPLICATIONS_REEMISSION) != set(RESULTATS_REEMISSION):
    # Levée explicite, jamais `assert` (voir EVENEMENT_ROTATION plus haut).
    raise AssertionError(
        "EXPLICATIONS_REEMISSION doit couvrir exactement RESULTATS_REEMISSION")


def _go(octets):
    """Octets en Go (1 Go = 2^30 octets, comme l'Explorateur), une décimale,
    virgule française."""
    return "{:.1f} Go".format(octets / 1024 ** 3).replace(".", ",")


def _texte_certificat(etat, maintenant):
    expire = etat["certificat_expire_le"]
    if expire is None:
        return "inconnue"
    texte = expire.replace("T", " ").replace("Z", " UTC")
    try:
        fin = datetime.datetime.strptime(
            expire, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
    except ValueError:
        return texte
    jours = (fin - maintenant).days
    if jours < 0:
        return "{} — expiré".format(texte)
    reste = "dans {} jour{}".format(jours, "s" if jours > 1 else "")
    if jours < JOURS_CERTIFICAT_A_RENOUVELER:
        return "{} — {}, à renouveler".format(texte, reste)
    return "{} — {}".format(texte, reste)


def _texte_mise_a_jour(etat):
    """La ligne « Mise à jour » : l'étape, puis ce que l'on sait du dernier
    résultat. Les valeurs ont déjà passé lire_etat_maj ; html.escape reste
    appliqué par l'appelant, comme pour toute autre ligne."""
    etape = etat["maj_etape"]
    if etape == ETAPE_MAJ_ABSENTE:
        return "aucune mise à jour enregistrée"
    if etape == ETAPE_MAJ_ILLISIBLE:
        return "état illisible : à signaler au support"
    morceaux = ["étape « {} »".format(etape)]
    if etat["maj_resultat"] is not None:
        morceaux.append("dernier résultat : {}".format(etat["maj_resultat"]))
    if etat["maj_code"] is not None:
        morceaux.append("code : {}".format(etat["maj_code"]))
    if etat["maj_version"] is not None:
        morceaux.append("version : {}".format(etat["maj_version"]))
    if etat["maj_le"] is not None:
        morceaux.append("le {}".format(etat["maj_le"].replace("T", " ")))
    if etat["maj_controle_le"] is not None:
        morceaux.append("dernier contrôle le {}".format(
            etat["maj_controle_le"].replace("T", " ")))
    return " — ".join(morceaux)


def _texte_licence(etat):
    """La ligne « Licence » : l'état, puis ce que l'on peut en faire. Les valeurs
    sont des jetons fermés et une date ISO ; html.escape reste appliqué par
    l'appelant. Aucun client, aucun chemin, aucun motif (ils sont dans
    technique.log, en jetons)."""
    mode, etat_licence, fin = etat["licence_mode"], etat["licence_etat"], etat["licence_fin"]
    if mode == "inactive":
        return ("inactive : aucune licence n'est exigée sur ce poste. Si elle devrait "
                "l'être, vérifier l'orthographe du réglage licence_mode "
                "(inactive, avertir ou exiger) et relancer la tâche.")
    limite = None
    try:
        limite = (datetime.date.fromisoformat(fin)
                  + datetime.timedelta(days=licence.JOURS_GRACE)).isoformat()
    except (TypeError, ValueError, OverflowError):
        pass
    refus = ("l'export des nouveaux bilans est refusé à partir de là" if mode == "exiger"
             else "aucun export n'est refusé en mode avertir")
    if etat_licence == "valide":
        return "mode {} — valide jusqu'au {}".format(mode, fin)
    if etat_licence == "grace" and limite:
        return "mode {} — en grâce : fin le {}, export possible jusqu'au {} ({})".format(
            mode, fin, limite, refus)
    if etat_licence == "expiree" and limite:
        return "mode {} — expirée : fin le {}, grâce terminée le {} ({})".format(
            mode, fin, limite, refus)
    if etat_licence == "absente":
        return ("mode {} — aucune licence trouvée à la racine du cabinet : "
                "l'export reste possible, prévenir le support".format(mode))
    if etat_licence == "invalide":
        return ("mode {} — licence illisible ou refusée : l'export reste possible, "
                "envoyer technique.log au support (le motif y figure)".format(mode))
    if etat_licence == "horloge":
        return ("mode {} — l'horloge de ce PC retarde sur la date d'émission de la "
                "licence : vérifier la date et l'heure du PC".format(mode))
    return "mode {} — {}".format(mode, etat_licence)


def rendre_etat_html(etat, maintenant=None):
    """Page autonome : aucun script, aucune ressource externe. Chaque valeur
    passe par html.escape — les lignes de technique.log portent des chaînes
    d'origine externe (TLS_REFUSE raison=...). Le dossier des PDF n'est
    nommé que par son rôle, jamais par son chemin."""
    if maintenant is None:
        maintenant = datetime.datetime.now(datetime.timezone.utc)

    def date(valeur):
        return "aucun depuis le démarrage" if valeur is None else valeur.replace("T", " ")

    verdict = etat["certificat_adresse"]
    explication = EXPLICATIONS_ADRESSE.get(verdict, "")
    lignes_journal = etat["journal_technique"]
    if lignes_journal is None:
        journal = "<p>Désactivé (réglage <code>journal_technique</code>).</p>"
    elif not lignes_journal:
        journal = "<p>Aucune ligne.</p>"
    else:
        journal = "<pre>{}</pre>".format(
            html.escape("\n".join(lignes_journal)))

    lignes = [
        ("Version", etat["version"]),
        ("Serveur démarré le", "inconnu" if etat["demarre_le"] is None
         else etat["demarre_le"].replace("T", " ")),
        ("Dernier bilan reçu", date(etat["dernier_depot"])),
        ("Espace libre (dossier des PDF)", "inconnu"
         if etat["disque_libre_octets"] is None
         else _go(etat["disque_libre_octets"])),
        ("Certificat valable jusqu'au", _texte_certificat(etat, maintenant)),
        ("Échéance du certificat", "{} — {}".format(
            etat["certificat_echeance"],
            explication_echeance(
                etat["certificat_echeance"], etat["certificat_reemission"]))),
        ("Réémission du certificat", "{} — {}".format(
            etat["certificat_reemission"],
            EXPLICATIONS_REEMISSION.get(etat["certificat_reemission"], ""))),
        ("Empreinte du certificat", etat["certificat_empreinte"]),
        ("Adresse du PC et certificat", "{} — {}".format(verdict, explication)),
        ("Identité du cabinet", "renseignée" if etat["identite_cabinet"]
         else "non renseignée : l'export des bilans est refusé"),
        ("Mise à jour", _texte_mise_a_jour(etat)),
        ("Licence", _texte_licence(etat)),
    ]
    rangees = "\n".join(
        "<tr><th>{}</th><td>{}</td></tr>".format(
            html.escape(str(libelle)), html.escape(str(valeur)))
        for libelle, valeur in lignes)
    return """<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>État du serveur — bilan posturologique</title>
<style>
body {{ font-family: sans-serif; margin: 1.5em; color: #222; }}
table {{ border-collapse: collapse; }}
th, td {{ text-align: left; padding: .4em .8em; border-bottom: 1px solid #ccc; vertical-align: top; }}
pre {{ background: #f4f4f4; padding: .8em; overflow-x: auto; white-space: pre-wrap; }}
</style>
</head>
<body>
<h1>État du serveur</h1>
<table>
{rangees}
</table>
<h2>Dernières lignes du journal technique</h2>
{journal}
</body>
</html>
""".format(rangees=rangees, journal=journal)


# --------------------------------------------------------------------------
# Réémission du certificat (C3-T2b)
# --------------------------------------------------------------------------

# Un certificat qui entre dans la fenêtre « à renouveler » est réémis par le
# serveur lui-même, depuis l'autorité locale du cabinet, sans geste de personne.
# La cryptographie vit dans certificat.py, importé paresseusement : ici, la
# décision, la bascule et la trace. Contrat : docs/contrats/C3-T2b.md.
#
# Ce que cette section ne fait JAMAIS : changer une adresse (D2 : le certificat
# neuf porte les extensions de l'ancien, octet pour octet, donc aucun appel à
# verdict_adresse ni à adresse_portee ici), lire cle.pem (seul OpenSSL l'ouvre,
# comme au démarrage), garder la clé de l'autorité au-delà de l'appel qui signe,
# ni écrire autre chose que des certificats (publics).

def fabriquer_contexte_tls(certificat, cle):
    """Le contexte TLS du serveur : l'UNIQUE fabrique, celle du démarrage et celle
    de la réémission (et de son oracle), pour que ce qui est éprouvé soit
    exactement ce qui est servi. Lève ssl.SSLError ou OSError si le couple
    certificat-clé est inutilisable.
    """
    contexte = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    contexte.minimum_version = ssl.TLSVersion.TLSv1_2
    # Sans ALPN, Chrome ferme la connexion sans envoyer un octet là où curl
    # bascule sans bruit en HTTP/1.1 : un ERR_EMPTY_RESPONSE sans la moindre
    # trace côté serveur.
    contexte.set_alpn_protocols(["http/1.1"])
    contexte.load_cert_chain(certificat, cle)
    return contexte


class _EchecReemission(Exception):
    """Une réémission qui s'arrête à une étape de ETAPES_REEMISSION. Seule cette
    étape est portée : jamais le texte de l'erreur d'origine."""

    def __init__(self, etape):
        super().__init__(etape)
        self.etape = etape


def _etape_de(refus):
    """L'étape d'un refus de certificat.py, ou « inattendue » si elle n'est pas
    au vocabulaire : seul un jeton fermé atteint le journal."""
    etape = getattr(refus, "etape", None)
    return etape if etape in ETAPES_REEMISSION else "inattendue"


def _ecrire_certificat_neuf(chemin, texte, modele):
    """Écrit le PEM du certificat neuf et le force sur le disque. Ce fichier ne
    contient QUE un certificat : aucune clé n'est jamais écrite. Le mode est
    recopié de l'ancien certificat."""
    # Jamais à travers une entrée que ce code n'a pas créée : un résidu (fichier,
    # ou lien vers une clé) est supprimé SANS être suivi (`unlink` ne suit pas un
    # lien), puis le fichier est créé en exclusivité. Sans cela, `O_TRUNC` aurait
    # tronqué la cible d'un lien, `cle.pem` par exemple.
    try:
        os.unlink(chemin)
    except FileNotFoundError:
        pass
    descripteur = os.open(
        chemin, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0),
        0o600)
    with open(descripteur, "wb") as f:
        f.write(texte.encode("ascii"))
        f.flush()
        os.fsync(f.fileno())
    shutil.copymode(modele, chemin)


def _remplacer_patient(source, destination, tentatives=None, pause=None):
    """os.replace, repris quand le remplacement est refusé (Windows : un antivirus
    qui tient le fichier). Après `tentatives` essais, la dernière erreur est
    relevée. Même règle que ecrire_atomiquement_patient."""
    tentatives = REPRISES_ECRITURE if tentatives is None else tentatives
    pause = PAUSE_REPRISES_SECONDES if pause is None else pause
    for essai in range(tentatives):
        try:
            os.replace(source, destination)
            return
        except PermissionError:
            if essai == tentatives - 1:
                raise
            time.sleep(pause)


def _lire_pem(chemin, type_bloc, etape, bibliotheque):
    """Le DER du seul bloc `type_bloc` du fichier. Un fichier absent ou qui n'est
    pas de l'ASCII est un refus de l'étape `etape`."""
    try:
        with open(chemin, encoding="ascii") as f:
            texte = f.read()
    except (OSError, ValueError):
        raise _EchecReemission(etape)
    try:
        return bibliotheque.der_unique(texte, type_bloc, etape=etape)
    except Exception as refus:
        raise _EchecReemission(_etape_de(refus))


def _recharger_contexte(reemission, chemin, cle):
    """Étape 11 : le contexte TLS neuf, puis l'état chargé. Lève
    _EchecReemission("rechargement") si OpenSSL refuse le fichier ; la mémoire garde
    alors l'ancien contexte, que le passage suivant retentera (CERTIFICAT_POSE).

    Un nouvel objet contexte, affecté d'un bloc : les connexions déjà acceptées
    gardent le leur, donc l'ancien certificat, encore valide."""
    global CERTIFICAT_CHARGE
    try:
        contexte = fabriquer_contexte_tls(chemin, cle)
    except Exception:
        raise _EchecReemission("rechargement")
    reemission["serveur"].contexte_tls = contexte
    # Réaffecté d'un bloc, jamais muté en place : la veille et /etat lisent ce
    # dictionnaire une fois, sans verrou.
    CERTIFICAT_CHARGE = charger_certificat(chemin)


def _reemettre_certificat(reemission, charge, maintenant):
    """Décide, puis réémet. Rend False quand il n'y a rien à faire, True quand le
    certificat neuf est servi ; lève _EchecReemission à l'étape où elle s'arrête.
    Voir reemettre_si_due, qui seule l'appelle et rend compte."""
    global CERTIFICAT_POSE

    # 1 bis. Un fichier que CE processus a posé et que la mémoire n'a pas pu charger
    # (étape 11 en échec) est rechargé : ni décision d'échéance, ni module, ni clé,
    # rien n'est signé (C3-T3c, R4). Avant l'étape 2 : un certificat « pas encore
    # valide » peut devenir valide entre deux passages, et la décision ne verrait
    # plus rien à faire. Le fichier est reconnu à son empreinte ; tout autre fichier
    # (régénéré à la main) suit le chemin ordinaire, qui le refuse (étape 5).
    pose = CERTIFICAT_POSE
    if (pose is not None and pose != charge.get("empreinte")
            and pose == empreinte_certificat(reemission["certificat"])):
        _recharger_contexte(reemission, reemission["certificat"], reemission["cle"])
        return True

    # 2. L'échéance seule décide. Jamais verdict_adresse ni adresse_portee : un
    # changement d'adresse n'est pas une cause de réémission (D2).
    expire_le = charge.get("expire_le")
    echeance = echeance_certificat(expire_le, maintenant)[0]
    # Second déclencheur : le certificat servi n'est PAS ENCORE VALIDE à l'heure
    # du PC. C'est ce que laisse une réémission faite pendant que l'horloge était
    # en avance, une fois l'heure corrigée : la tablette le refuse jusque-là, et
    # l'échéance, elle, dit « valide ». Réémis avec l'heure corrigée, SAN inchangé.
    valide_depuis = charge.get("valide_depuis")
    pas_encore_valide = (
        echeance != "inconnue" and isinstance(valide_depuis, datetime.datetime)
        and valide_depuis > maintenant)
    if echeance not in ECHEANCES_A_REEMETTRE and not pas_encore_valide:
        return False
    # 3. Une horloge qui a quitté l'expiration de plus d'un an n'est pas une date.
    if maintenant > expire_le + datetime.timedelta(days=JOURS_HORLOGE_INVRAISEMBLABLE):
        raise _EchecReemission("horloge")
    # 4. Import paresseux : un module absent ou cassé coûte la réémission,
    # jamais le démarrage du cabinet.
    try:
        import certificat as bibliotheque
    except Exception:
        raise _EchecReemission("module")

    chemin = reemission["certificat"]
    cle = reemission["cle"]
    autorite_cert = reemission["autorite_cert"]
    # 5. Le fichier est celui qui a été chargé : s'il a été régénéré à la main
    # depuis le démarrage (nouvelle adresse), on ne l'écrase jamais, la
    # réémission reprendrait l'ancien SAN.
    if empreinte_certificat(chemin) != charge.get("empreinte"):
        raise _EchecReemission("fichier-change")
    # Les deux noms que la réémission écrit ne doivent être aucun fichier de clé ni
    # d'autorité : un `certificat` configuré qui les ferait coïncider écraserait
    # une clé. Refusé avant toute lecture de la clé de l'autorité.
    base = os.path.splitext(chemin)[0]
    neuf = base + ".neuf.pem"
    precedent = base + ".precedent.pem"
    protegees = {os.path.normcase(os.path.abspath(p)) for p in (
        cle, autorite_cert, reemission["autorite_cle"])}
    if {os.path.normcase(os.path.abspath(p)) for p in (neuf, precedent)} & protegees:
        raise _EchecReemission("ecriture")
    # 6. Lecture, puis signature : la clé de l'autorité n'existe qu'entre ces
    # deux lignes et le `del`.
    der_ancien = _lire_pem(chemin, "CERTIFICATE", "lecture", bibliotheque)
    der_autorite = _lire_pem(autorite_cert, "CERTIFICATE", "autorite", bibliotheque)
    # L'horloge se juge sur l'autorité PUBLIQUE, avant d'ouvrir sa clé (C3-T3c, R1) :
    # décider, puis ouvrir, puis `del`. Une pile de BIOS morte ne doit pas faire lire
    # `autorite-cle.pem` à chaque passage du fil périodique pour un refus déjà joué.
    try:
        bibliotheque.controler_horloge(der_autorite, maintenant)
    except Exception as refus:
        raise _EchecReemission(_etape_de(refus))
    try:
        cle_autorite = bibliotheque.lire_cle_autorite(reemission["autorite_cle"])
        try:
            der_neuf = bibliotheque.reemettre(
                der_ancien, der_autorite, cle_autorite, maintenant)
        finally:
            del cle_autorite
    except Exception as refus:
        raise _EchecReemission(_etape_de(refus))

    bascule = False
    try:
        # 7. Le certificat neuf sur le disque, à côté de l'ancien.
        try:
            _ecrire_certificat_neuf(neuf, bibliotheque.en_pem(der_neuf), chemin)
        except (OSError, ValueError):
            raise _EchecReemission("ecriture")
        # 8. L'oracle : OpenSSL vérifie le neuf contre autorite.crt, avec la vraie
        # cle.pem et la fabrique du serveur, avant toute bascule. Tout échec,
        # quel qu'il soit, est une vérification refusée.
        try:
            bibliotheque.verifier_par_ssl(
                neuf, cle, autorite_cert, fabriquer_contexte_tls, der_neuf)
        except Exception:
            raise _EchecReemission("verification")
        # 9. Juste avant la bascule : le fichier est encore celui du démarrage.
        if empreinte_certificat(chemin) != charge.get("empreinte"):
            raise _EchecReemission("fichier-change")
        # 10. L'ancien est gardé à portée de `Copy-Item`, puis le neuf le remplace.
        # Le disque d'abord, la mémoire ensuite : un échec entre les deux laisse
        # un fichier vérifié, que le prochain démarrage charge.
        try:
            with open(chemin, "rb") as f:
                ecrire_atomiquement_patient(precedent, f.read())
            _remplacer_patient(neuf, chemin)
        except OSError:
            raise _EchecReemission("ecriture")
        bascule = True
        # Ce que CE processus vient de poser, et vérifié par l'oracle : l'étape 1 bis
        # ne rechargera que ce fichier-là.
        CERTIFICAT_POSE = _empreinte_der(der_neuf)
    finally:
        if not bascule:
            try:
                os.unlink(neuf)
            except OSError:
                pass

    # 11. La mémoire. Si ce chargement échoue, CERTIFICAT_POSE (posé à l'étape 10)
    # désigne le fichier à recharger au passage suivant (R4).
    _recharger_contexte(reemission, chemin, cle)
    return True


def reemettre_si_due(maintenant=None):
    """Réémet le certificat s'il entre dans la fenêtre « à renouveler » ; sinon se
    tait. Ne lève jamais : toute exception non prévue devient `etape=inattendue`.

    Appelée par le fil périodique, jamais ailleurs. Lit REEMISSION et
    CERTIFICAT_CHARGE une seule fois chacun, et ne fait RIEN, sans rien écrire,
    s'il manque l'un des deux (réémission désactivée, ou démarrage inachevé).

    Écrit une seule ligne, fermée : `resultat=reemis` ou
    `resultat=echec etape=<jeton>`. Jamais le texte d'une exception, jamais un
    chemin. Une tentative par passage, au plus : une erreur passagère se rattrape
    seule six heures plus tard, une erreur durable reste visible (jeton de /etat,
    alerte de la veille) jusqu'à « urgent » puis « expire ».
    """
    global RESULTAT_REEMISSION
    reemission = REEMISSION
    charge = CERTIFICAT_CHARGE
    if reemission is None or charge is None:
        return
    if maintenant is None:
        maintenant = datetime.datetime.now(datetime.timezone.utc)
    etape = None
    try:
        if not _reemettre_certificat(reemission, charge, maintenant):
            return
    except _EchecReemission as echec:
        etape = echec.etape if echec.etape in ETAPES_REEMISSION else "inattendue"
    except Exception:
        etape = "inattendue"
    if etape is None:
        RESULTAT_REEMISSION = "reemis"
        journaliser_technique("REEMISSION", "resultat=reemis")
    else:
        RESULTAT_REEMISSION = "echec"
        journaliser_technique(
            "REEMISSION", "resultat=echec etape={}".format(etape))


# --------------------------------------------------------------------------
# Licence d'abonnement (C8-T1a)
# --------------------------------------------------------------------------

# Ce que cette section ne fait JAMAIS : refuser une requête, un dépôt ou le
# démarrage à cause d'une licence, écrire un fichier, ouvrir une connexion, ni
# mémoriser une date (D-L6). Elle sert l'état à la tablette, qui seule peut refuser
# un NOUVEL export : le refus côté serveur effacerait des bilans en file, un 400 les
# retirant de la file du navigateur (D-L8). traiter_post n'en lit rien (garde de
# tests). Contrat : docs/contrats/C8-T1.md.

# Le contenu des trois fichiers de licence, et les dates de modification d'où il
# vient : tant qu'elles ne changent pas, la vérification Ed25519 (en Python pur) ne
# se rejoue pas. Le JOUR, lui, se recalcule à chaque appel.
_CACHE_LICENCE = {"empreintes": None, "contenu": None}
_verrou_licence = threading.Lock()

# Veille de la licence : l'état déjà écrit, et l'instant monotone de l'écriture.
_VEILLE_LICENCE = {"etat": None, "mono": None}
_verrou_veille_licence = threading.Lock()
# Les états sans rappel : ni abonnement à surveiller (« inactive »), ni échéance
# proche (« valide »). Tout autre état se répète une fois par INTERVALLE.
ETATS_LICENCE_NOMINAUX = ("inactive", "valide")
INTERVALLE_RAPPEL_LICENCE = 24 * 3600


def _contenu_licence():
    """Ce que disent les fichiers de licence (voir licence.lire_depuis_la_racine),
    relu seulement quand l'un d'eux a changé de date de modification ou de taille.

    Une empreinte inutilisable (erreur de lecture autre qu'un fichier absent) ne
    met rien en cache : une panne passagère ne doit pas se figer.
    """
    empreintes = licence.empreintes_des_fichiers(RACINE)
    with _verrou_licence:
        if empreintes is not None and _CACHE_LICENCE["empreintes"] == empreintes:
            return _CACHE_LICENCE["contenu"]
        contenu = licence.lire_depuis_la_racine(RACINE)
        _CACHE_LICENCE["empreintes"] = empreintes
        _CACHE_LICENCE["contenu"] = contenu
        return contenu


def etat_licence_courant(jour=None):
    """(état, fin, limite_export, motif) de la licence AUJOURD'HUI (voir
    licence.etat_licence). Ne lève jamais pour une faute de fichier.

    `jour` (une `datetime.date`) s'injecte ; par défaut, la date LOCALE du PC. En
    mode « inactive », aucun fichier n'est ouvert.
    """
    if LICENCE_MODE == "inactive":
        return licence.etat_licence(LICENCE_MODE, None, None, None)
    if jour is None:
        jour = datetime.date.today()
    return licence.etat_licence(LICENCE_MODE, _contenu_licence(), LICENCE_CLIENT, jour)


def client_attendu_licence(config):
    """Le client (`cabinet-NN`) de config["mise_a_jour"]["client"], ou None.

    C'est l'identifiant que le client de mise à jour lit aussi (D-L11) : un seul
    identifiant d'installation, avec la même forme. Absent ou hors forme, il vaut
    None, et une licence ne peut alors être « valide » pour personne.
    """
    bloc = config.get("mise_a_jour") if isinstance(config, dict) else None
    client = bloc.get("client") if isinstance(bloc, dict) else None
    if isinstance(client, str) and paquet_signe._CLIENT.fullmatch(client):
        return client
    return None


def detail_licence(mode, etat, motif):
    """Le détail de la ligne LICENCE : des jetons fermés, jamais un client, une date
    ni un chemin. Un jeton hors de son vocabulaire ne passe pas (comme
    detail_refus_logo), il se replie sur un jeton neutre."""
    if mode not in licence.MODES:
        mode = "inactive"
    if etat not in licence.ETATS:
        etat = "invalide"
    detail = "mode={} etat={}".format(mode, etat)
    if etat == "invalide":
        detail += " motif={}".format(
            motif if motif in licence.MOTIFS_INVALIDE else "forme")
    return detail


def veiller_licence(jour=None, mono=time.monotonic):
    """Écrit la ligne LICENCE quand il le faut, sinon se tait.

    La ligne est écrite : toujours au premier appel (le démarrage) ; ensuite si le
    triplet (mode, état, motif) a changé ; ou, hors des états nominaux, si la
    dernière écriture date d'au moins INTERVALLE_RAPPEL_LICENCE : un abonnement en
    grâce doit figurer dans tout extrait récent du journal. Les jours ne comptent
    pas dans la comparaison, sans quoi chaque cabinet écrirait une ligne par jour.

    Totale, comme veiller_certificat : la décision se prend sous un verrou propre,
    l'écriture hors de tout verrou (journaliser_technique prend _verrou_journal,
    qui n'est pas réentrant).
    """
    etat, _, _, motif = etat_licence_courant(jour)
    cle = (LICENCE_MODE, etat, motif)
    with _verrou_veille_licence:
        dernier = _VEILLE_LICENCE["etat"]
        instant = mono()
        ecrire = (
            dernier is None
            or cle != dernier
            or (etat not in ETATS_LICENCE_NOMINAUX
                and instant - _VEILLE_LICENCE["mono"] >= INTERVALLE_RAPPEL_LICENCE))
        if ecrire:
            _VEILLE_LICENCE["etat"] = cle
            _VEILLE_LICENCE["mono"] = instant
    if ecrire:
        journaliser_technique("LICENCE", detail_licence(LICENCE_MODE, etat, motif))


# --------------------------------------------------------------------------
# Arrêt concerté pour une mise à jour (C5-T2a)
# --------------------------------------------------------------------------

# Le client de mise à jour (maj.py, un AUTRE processus) ne tue jamais le serveur :
# il dépose une demande dans DOSSIER_MAJ, et c'est le serveur, seul à savoir s'il
# reçoit un bilan, qui accepte ou refuse. Aucune route, aucun port : le dossier
# est réservé à SYSTEM et aux administrateurs.

# --- Protection du dossier réservé ----------------------------------------------
#
# Le serveur n'obéit à une demande d'arrêt que posée dans un dossier dont il a
# vérifié la protection. Ces fonctions sont partagées avec maj.py, qui les utilise
# pour protéger le dossier puis le relire : la règle est écrite UNE fois.

_ACE = re.compile(r"\(([^)]*)\)")


def sddl_est_protege(texte):
    """(vrai, motif) : le SDDL d'un dossier est-il protégé et réservé à SY et BA ?

    `D:P…` : protégé, donc sans héritage. Seules des entrées autorisantes (A) pour
    SY (SYSTEM) et BA (Administrateurs). Pure, donc testable sans Windows."""
    correspondance = re.search(r"D:([A-Z]*)((?:\([^)]*\))*)", texte)
    if correspondance is None:
        return False, "pas de liste de droits (DACL)"
    if "P" not in correspondance.group(1):
        return False, "droits hérités du dossier parent"
    sids = set()
    for ace in _ACE.findall(correspondance.group(2)):
        champs = ace.split(";")
        if len(champs) < 6 or champs[0] != "A":
            return False, "entrée de droits inattendue"
        sids.add(champs[5])
    if sids != {"SY", "BA"}:
        return False, "comptes inattendus : %s" % ",".join(sorted(sids))
    return True, ""


def sids_en_trop(texte):
    """Les comptes, hors SY et BA, que porte le SDDL d'un dossier (dans l'ordre).

    Sur un dossier neuf, Windows ajoute une entrée pour le CRÉATEUR (le compte qui
    exécute le client : abréviation `OW`, `LA`, ou son SID complet), née du dossier
    parent et qu'un retrait de l'héritage ne supprime pas. Pure, donc testable."""
    correspondance = re.search(r"D:([A-Z]*)((?:\([^)]*\))*)", texte)
    if correspondance is None:
        return []
    trouves = []
    for ace in _ACE.findall(correspondance.group(2)):
        champs = ace.split(";")
        if len(champs) >= 6 and champs[5] not in ("SY", "BA") and champs[5] not in trouves:
            trouves.append(champs[5])
    return trouves


def decoder_sortie_icacls(brut):
    """Le texte du fichier que `icacls /save` écrit : de l'UTF-16 (avec ou sans
    marque d'ordre des octets, selon la version de Windows), à défaut de l'UTF-8
    ou de la page de code locale. Ne lève jamais."""
    if brut[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return brut.decode("utf-16", "replace")
    if b"\x00" in brut[:16]:
        return brut.decode("utf-16-le", "replace")
    try:
        return brut.decode("utf-8")
    except UnicodeDecodeError:
        return brut.decode("latin-1")


def chemin_systeme32(nom):
    base = os.environ.get("SystemRoot") or r"C:\Windows"
    return os.path.join(base, "System32", nom)


def lire_sddl_windows(dossier):
    """Le SDDL du dossier, relu par `icacls /save` (OSError si icacls échoue).

    Le fichier d'enregistrement naît dans un dossier TEMPORAIRE PRIVÉ, jamais dans
    `dossier` : celui-ci peut ne pas être de confiance (c'est justement ce que l'on
    vérifie), et rien n'y doit être écrit ni lu à la place d'autre chose."""
    prive = tempfile.mkdtemp(prefix="bilan-droits-")
    try:
        fichier = os.path.join(prive, "droits.txt")
        resultat = subprocess.run(
            [chemin_systeme32("icacls.exe"), dossier, "/save", fichier],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=60,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if resultat.returncode != 0:
            raise OSError("icacls /save a échoué (code %d)" % resultat.returncode)
        with open(fichier, "rb") as f:
            brut = f.read(64 * 1024 + 1)
        if len(brut) > 64 * 1024:
            raise OSError("sortie d'icacls démesurée")
        return decoder_sortie_icacls(brut)
    finally:
        shutil.rmtree(prive, ignore_errors=True)


def proprietaire_windows(chemin):
    """Le SID (texte) du propriétaire d'un fichier ou dossier, par l'API Windows.

    Pas d'outil à lancer : `icacls /save` n'écrit pas le propriétaire, et un
    affichage de `dir /q` se traduit. OSError si l'API échoue."""
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    pointeur = ctypes.c_void_p
    advapi32.GetNamedSecurityInfoW.argtypes = [
        ctypes.c_wchar_p, ctypes.c_int, ctypes.c_uint32, ctypes.POINTER(pointeur),
        ctypes.POINTER(pointeur), ctypes.POINTER(pointeur), ctypes.POINTER(pointeur),
        ctypes.POINTER(pointeur)]
    advapi32.GetNamedSecurityInfoW.restype = ctypes.c_uint32
    advapi32.ConvertSidToStringSidW.argtypes = [pointeur, ctypes.POINTER(ctypes.c_wchar_p)]
    advapi32.ConvertSidToStringSidW.restype = ctypes.c_int
    kernel32.LocalFree.argtypes = [pointeur]
    kernel32.LocalFree.restype = pointeur
    proprietaire, descripteur = pointeur(), pointeur()
    # SE_FILE_OBJECT = 1, OWNER_SECURITY_INFORMATION = 1
    code = advapi32.GetNamedSecurityInfoW(
        chemin, 1, 1, ctypes.byref(proprietaire), None, None, None,
        ctypes.byref(descripteur))
    if code != 0:
        raise OSError("propriétaire illisible (code %d)" % code)
    try:
        texte = ctypes.c_wchar_p()
        if not advapi32.ConvertSidToStringSidW(proprietaire, ctypes.byref(texte)):
            raise OSError("SID illisible")
        sid = texte.value
        kernel32.LocalFree(ctypes.cast(texte, pointeur))
        return sid
    finally:
        kernel32.LocalFree(descripteur)


def dossier_reserve_de_confiance(dossier):
    """Vrai si `dossier` est un vrai dossier (ni lien ni jonction) réservé à un
    compte de confiance : on peut y lire une demande d'arrêt, y relire un état.

    - Windows : le SDDL est protégé et ne porte que SY et BA (`D:P`), ET le
      propriétaire est SYSTEM ou Administrateurs (un propriétaire règle ses droits
      à sa guise : le dossier qu'un utilisateur a créé n'est jamais de confiance,
      quelle que soit sa liste de droits du moment).
    - Ailleurs : propriétaire = le compte qui exécute, ou root, et ni le groupe ni
      les autres ne peuvent y écrire. Critère volontairement plus lâche que le
      0700 que pose maj.py (un 0755 appartenant au compte du serveur reste
      inaccessible en écriture à autrui) : on vérifie ce dont dépend la sécurité.
    Aucune levée : un doute est un « non »."""
    try:
        info = os.lstat(dossier)
        if not stat.S_ISDIR(info.st_mode):
            return False
        # Résolu, le chemin doit être celui que l'on a écrit : ni lien, ni jonction.
        # L'attendu n'est PAS résolu : le résoudre aussi le détournerait de la même
        # façon, et la comparaison ne verrait plus rien.
        attendu = os.path.join(os.path.realpath(os.path.dirname(dossier)),
                               os.path.basename(dossier))
        if forme_comparable(dossier) != forme_non_resolue(attendu):
            return False
        if os.name == "nt":
            protege, _ = sddl_est_protege(lire_sddl_windows(dossier))
            return protege and proprietaire_windows(dossier) in (
                SID_SYSTEME, SID_ADMINISTRATEURS)
        if hasattr(os, "geteuid") and info.st_uid not in (0, os.geteuid()):
            return False
        return stat.S_IMODE(info.st_mode) & 0o022 == 0
    except (OSError, ValueError):
        return False


def marquer_activite():
    """Note l'heure de la dernière requête autre que les sondes de fond (santé, licence)."""
    global DERNIERE_ACTIVITE
    with _verrou_compteurs:
        DERNIERE_ACTIVITE = time.monotonic()


def entrer_depot():
    global DEPOTS_EN_COURS
    with _verrou_compteurs:
        DEPOTS_EN_COURS += 1


def sortir_depot():
    """Fin d'un dépôt. L'activité est notée AUSSI à la sortie : un bilan de 30 Mo
    peut durer une minute, et le calme se mesure depuis sa fin, pas son début."""
    global DEPOTS_EN_COURS, DERNIERE_ACTIVITE
    with _verrou_compteurs:
        DEPOTS_EN_COURS -= 1
        DERNIERE_ACTIVITE = time.monotonic()


def lire_compteurs():
    """(dépôts en cours, dernière activité) d'un même instant."""
    with _verrou_compteurs:
        return DEPOTS_EN_COURS, DERNIERE_ACTIVITE


def demande_arret_valide(demande):
    """Vrai pour une demande exactement de la forme
    {"jeton": <32 hex>, "calme_secondes": <entier 0..86400>, "demarrage": <bool>}.

    `type() is` et non isinstance : True est un entier pour Python."""
    return (isinstance(demande, dict)
            and set(demande) == {"jeton", "calme_secondes", "demarrage"}
            and isinstance(demande["jeton"], str)
            and _JETON_ARRET.fullmatch(demande["jeton"]) is not None
            and type(demande["calme_secondes"]) is int
            and 0 <= demande["calme_secondes"] <= CALME_MAX_SECONDES
            and type(demande["demarrage"]) is bool)


def decider_arret(demande, depots_en_cours, derniere_activite, demarre_depuis_s,
                  maintenant):
    """(verdict, motif) d'une demande d'arrêt : fonction pure, sans serveur.

    verdict : "accepte" ou "refuse" ; motif : un membre de MOTIFS_ARRET.
    Aucun bilan n'est lu : seuls comptent un dépôt déjà commencé et l'heure de la
    dernière requête (horloge monotone, injectée).

    - un dépôt en cours refuse toujours ;
    - « au démarrage » (PC éteint la nuit) n'accepte que dans les 900 premières
      secondes ET si le serveur n'a reçu AUCUNE requête depuis ;
    - sinon, le serveur doit être calme depuis `calme_secondes` (borne incluse),
      ou n'avoir reçu aucune requête.
    """
    if not demande_arret_valide(demande):
        return "refuse", "demande-invalide"
    if depots_en_cours > 0:
        return "refuse", "depot-en-cours"
    if demande["demarrage"]:
        if demarre_depuis_s > DELAI_DEMARRAGE_MAX_SECONDES:
            return "refuse", "demarrage-depasse"
        if derniere_activite is not None:
            return "refuse", "activite"
        return "accepte", "aucun"
    if derniere_activite is None:
        return "accepte", "aucun"
    if maintenant - derniere_activite >= demande["calme_secondes"]:
        return "accepte", "aucun"
    return "refuse", "activite"


def _effacer_fichier_de_demande(chemin):
    """Efface ce qui occupe le nom d'une demande : fichier, lien (jamais sa
    cible) ou dossier vide. Ce qui ne s'efface pas reste, et sera de nouveau
    ignoré : une surveillance ne doit pas boucler sur une erreur."""
    try:
        os.remove(chemin)
        return
    except OSError:
        pass
    try:
        os.rmdir(chemin)
    except OSError:
        pass


def lire_demande_arret(chemin):
    """(statut, demande) du fichier de demande : "absente", "invalide" ou "ok".

    `lstat` d'abord : un fichier ordinaire est exigé, et un tube nommé ne doit
    jamais être ouvert (l'ouverture bloquerait). Au plus 1 024 octets, JSON
    strict. Pour "invalide", `demande` porte l'objet lu quand il l'a été, afin de
    répondre au jeton s'il est lisible ; None sinon."""
    try:
        info = os.lstat(chemin)
    except FileNotFoundError:
        return "absente", None
    except OSError:
        return "invalide", None
    if not stat.S_ISREG(info.st_mode):
        return "invalide", None
    try:
        with open(chemin, "rb") as f:
            brut = f.read(TAILLE_MAX_DEMANDE_ARRET + 1)
    except OSError:
        return "invalide", None
    if len(brut) > TAILLE_MAX_DEMANDE_ARRET:
        return "invalide", None
    try:
        demande = _json_strict(brut)
    except ValueError:
        return "invalide", None
    if demande_arret_valide(demande):
        return "ok", demande
    return "invalide", demande


def ecrire_reponse_arret(dossier, jeton, verdict, motif):
    """Écrit `arret.reponse` atomiquement ; sans effet si le dossier manque (le
    serveur ne le crée jamais)."""
    corps = json.dumps({"jeton": jeton, "verdict": verdict, "motif": motif},
                       sort_keys=True).encode("utf-8")
    try:
        ecrire_atomiquement_patient(os.path.join(dossier, REPONSE_ARRET), corps)
    except OSError:
        pass


# Une seule ligne de journal par processus, pour ne pas noyer le journal sous un
# programme qui reposerait le fichier toutes les secondes.
_PROTECTION_SIGNALEE = False


class ArretConcerte(object):
    """Ce que le fil de surveillance transmet à demarrer() : l'événement posé
    quand une demande est acceptée, et le jeton auquel répondre « arrete »."""

    def __init__(self):
        self.evenement = threading.Event()
        self.jeton = None


def traiter_demande_arret(dossier, arret, demarre_depuis_s, maintenant=None):
    """Un passage de la surveillance : lit la demande, répond, l'efface.

    Rend True si l'arrêt est accepté (`arret.jeton` est alors posé). Une demande
    malformée, d'un jeton illisible ou qui n'est pas un fichier est effacée sans
    réponse ; d'un jeton lisible mais de forme invalide, effacée avec la réponse
    « demande-invalide »."""
    chemin = os.path.join(dossier, DEMANDE_ARRET)
    if not os.path.lexists(chemin):
        return False
    # Le dossier doit être réservé à SYSTEM et aux administrateurs : sinon un
    # programme de la session du cabinet pourrait arrêter ce serveur en posant un
    # fichier. Une demande dans un dossier qui n'est pas de confiance est effacée
    # sans réponse.
    if not dossier_reserve_de_confiance(dossier):
        global _PROTECTION_SIGNALEE
        if not _PROTECTION_SIGNALEE:
            _PROTECTION_SIGNALEE = True
            journaliser("{} demande d'arrêt ignorée : le dossier de mise à jour "
                        "n'est pas réservé aux administrateurs\n".format(
                            datetime.datetime.now().isoformat(timespec="seconds")))
        _effacer_fichier_de_demande(chemin)
        return False
    statut, demande = lire_demande_arret(chemin)
    if statut == "absente":
        return False
    if maintenant is None:
        maintenant = time.monotonic()
    depots, activite = lire_compteurs()
    verdict, motif = decider_arret(demande, depots, activite, demarre_depuis_s,
                                   maintenant)
    jeton = demande.get("jeton") if isinstance(demande, dict) else None
    if isinstance(jeton, str) and _JETON_ARRET.fullmatch(jeton):
        ecrire_reponse_arret(dossier, jeton, verdict, motif)
    _effacer_fichier_de_demande(chemin)
    if verdict == "accepte":
        arret.jeton = jeton
        return True
    return False


def effacer_demandes_perimees(dossier):
    """Au démarrage : une demande ou une réponse laissées par un processus
    précédent ne valent rien. Sans cela, une demande oubliée arrêterait le
    serveur dès sa relance."""
    for nom in (DEMANDE_ARRET, REPONSE_ARRET):
        _effacer_fichier_de_demande(os.path.join(dossier, nom))


def surveiller_demande_arret(serveur, arret, fin, dossier=None):
    """Corps du fil de surveillance : sonde le dossier toutes les secondes.

    Sur acceptation : pose l'événement puis `serveur.shutdown()` — appelé depuis
    CE fil, jamais depuis celui de serve_forever(), qu'il attendrait en vain.
    Toute exception est avalée : la surveillance ne doit jamais coûter un dépôt."""
    dossier = DOSSIER_MAJ if dossier is None else dossier
    while not fin.is_set():
        try:
            demarre_depuis = (0 if DEMARRE_MONOTONIC is None
                              else time.monotonic() - DEMARRE_MONOTONIC)
            if traiter_demande_arret(dossier, arret, demarre_depuis):
                arret.evenement.set()
                serveur.shutdown()
                return
        except Exception:
            pass
        fin.wait(INTERVALLE_SURVEILLANCE_SECONDES)


def demarrer_surveillance_arret(serveur, arret):
    """Efface les restes d'un processus précédent, puis lance le fil (démon).
    Rend l'événement qui l'arrête."""
    effacer_demandes_perimees(DOSSIER_MAJ)
    fin = threading.Event()
    fil = threading.Thread(target=surveiller_demande_arret,
                           args=(serveur, arret, fin),
                           name="surveillance-arret", daemon=True)
    fil.start()
    return fin


def attendre_fin_depots(delai, pas=0.05):
    """Attend que plus aucun dépôt ne soit en cours, au plus `delai` secondes.
    Rend True si le compte est revenu à 0."""
    limite = time.monotonic() + delai
    while True:
        if lire_compteurs()[0] <= 0:
            return True
        if time.monotonic() >= limite:
            return False
        time.sleep(pas)


# --------------------------------------------------------------------------
# Serveur
# --------------------------------------------------------------------------

# --- Limitation des tentatives d'authentification (C6-T2) ---

# Compteur GLOBAL au processus, en mémoire seulement (D1, D6) : un dictionnaire
# indexé sur l'adresse du client serait une structure non bornée nourrie par le
# client, et placerait une adresse en mémoire dans la classe que la page d'état
# surveille. Sous un verrou PROPRE : jamais _verrou_compteurs, qui appartient à
# l'arrêt concerté et ne doit jamais attendre une décision d'authentification,
# ni _verrou_journal, non réentrant. Aucun sommeil ni aucune écriture de journal
# sous ce verrou (garde G2 de tests/test_limitation_auth.py).
_verrou_auth = threading.Lock()
ECHECS_AUTH = 0
DERNIER_ECHEC_AUTH = None     # time.monotonic() du dernier échec compté, ou None


def attente_apres_echec(echecs):
    """Secondes d'attente d'un refus qui porte le compte à `echecs` : nulle
    jusqu'au seuil inclus, puis 0,5 s doublant à chaque refus, plafonnée.

    Pure et sans horloge : tout se calcule ici, et se teste sans dormir. Le
    nombre d'échecs n'est pas borné : l'exposant l'est, car un 2 ** n énorme ne
    se convertit plus en flottant (OverflowError) bien avant que le plafond ne
    soit en cause."""
    if echecs <= SEUIL_ECHECS_AUTH:
        return 0.0
    exposant = min(echecs - SEUIL_ECHECS_AUTH - 1, 32)
    return min(ATTENTE_AUTH_MAX_SECONDES,
               ATTENTE_AUTH_BASE_SECONDES * 2 ** exposant)


def noter_echec_authentification(maintenant=None):
    """Compte un refus d'identifiants PRÉSENTÉS et rend (échecs, attente).

    `maintenant` s'injecte pour les tests : aucune horloge n'est simulée par un
    sleep. Un compteur dont le dernier échec date de plus que la fenêtre est
    oublié d'abord (D4 : le service normal revient seul). Le verrou est relâché
    avant de rendre : l'appelant dort hors de tout verrou."""
    global ECHECS_AUTH, DERNIER_ECHEC_AUTH
    if maintenant is None:
        maintenant = time.monotonic()
    with _verrou_auth:
        if (DERNIER_ECHEC_AUTH is not None
                and maintenant - DERNIER_ECHEC_AUTH > FENETRE_ECHECS_AUTH_SECONDES):
            ECHECS_AUTH = 0
        ECHECS_AUTH += 1
        DERNIER_ECHEC_AUTH = maintenant
        echecs = ECHECS_AUTH
    return echecs, attente_apres_echec(echecs)


def reinitialiser_echecs_authentification():
    """Un identifiant valide a été présenté : service normal retrouvé."""
    global ECHECS_AUTH, DERNIER_ECHEC_AUTH
    with _verrou_auth:
        ECHECS_AUTH = 0
        DERNIER_ECHEC_AUTH = None


def attendre(secondes):
    """Le SEUL endroit du chemin d'authentification où l'on dort : un test peut
    le remplacer, et une garde de tests peut exiger qu'il soit le seul. Le fil
    d'une connexion dort sans retarder aucune autre requête (ThreadingHTTPServer,
    un fil par connexion) ; le plafond borne ce qu'un fil endormi occupe."""
    if secondes > 0:
        time.sleep(secondes)


class ServeurBilan(ThreadingHTTPServer):
    """Serveur d'écoute, en double pile quand la machine le permet.

    `localhost` se résout d'abord en ::1 : un serveur lié au seul 0.0.0.0 y
    est injoignable, et le praticien qui ouvre le formulaire sur le PC lui-même
    obtient un refus de connexion. On écoute donc en IPv6 avec IPV6_V6ONLY
    désactivé, ce qui couvre aussi l'IPv4.

    Si la pile IPv6 est absente, ou si IPV6_V6ONLY ne peut pas être désactivé,
    on retombe entièrement en IPv4 : mieux vaut perdre l'accès par ::1 que
    d'écouter en IPv6 pur, ce qui rendrait la tablette incapable de se
    connecter tout en laissant croire que le serveur tourne.

    Sauf, sous Windows, si le port est déjà tenu (C6-T13) : le repli y réussit à
    côté d'un serveur en double pile, et deux serveurs répondent. Toute autre
    erreur garde le repli.
    """

    address_family = socket.AF_INET6
    daemon_threads = True

    # Sous Windows, SO_REUSEADDR n'a pas la sémantique POSIX : il laisse deux
    # processus se lier au même port, l'ancien continuant de répondre pendant
    # que le nouveau annonce un démarrage réussi. Un port déjà pris doit
    # échouer franchement.
    allow_reuse_address = (os.name != "nt")

    # Le contexte TLS des connexions à venir (C3-T2b). La socket d'écoute reste
    # une socket TCP ordinaire : l'API publique de `ssl` ne permet pas d'échanger
    # le contexte d'une socket d'écoute enveloppée, alors que celui-ci doit
    # pouvoir changer sans redémarrage quand le certificat est réémis. Posé par
    # demarrer() avant serve_forever(), ou par la réémission : toujours un objet
    # NEUF, affecté d'un bloc. None tant qu'aucun n'a été posé.
    contexte_tls = None

    # Windows seulement : ailleurs le repli échoue déjà sur un port tenu.
    refuse_port_tenu = (os.name == "nt")

    def __init__(self, adresse, gestionnaire):
        if self.refuse_port_tenu:
            # Windows accepte la double pile par-dessus un serveur en IPv4 seul.
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as essai:
                    essai.bind(adresse)
            except OSError as erreur:
                if erreur.errno == errno.EADDRINUSE:
                    raise
        try:
            super().__init__(adresse, gestionnaire)
        except OSError as erreur:
            if self.address_family != socket.AF_INET6 or (
                    self.refuse_port_tenu and erreur.errno == errno.EADDRINUSE):
                raise
            self.address_family = socket.AF_INET
            super().__init__(adresse, gestionnaire)

    def server_bind(self):
        if self.address_family == socket.AF_INET6:
            # Si IPV6_V6ONLY ne peut pas être désactivé, l'écoute resterait
            # purement IPv6. La tablette se connecte en 192.168.1.x : elle
            # serait injoignable, et le serveur paraîtrait pourtant démarré.
            # L'erreur est donc laissée remonter, pour que __init__ retombe
            # franchement en IPv4.
            self.socket.setsockopt(socket.IPPROTO_IPV6,
                                   socket.IPV6_V6ONLY, 0)

        # HTTPServer.server_bind() appelle socket.getfqdn(), c'est-à-dire une
        # résolution DNS inverse, entre le bind() et le listen(). Sur un
        # réseau sans DNS joignable — celui du cabinet comme celui d'un
        # runner d'intégration continue — elle peut bloquer plusieurs
        # dizaines de secondes, pendant lesquelles le serveur semble démarré
        # mais refuse toute connexion. On saute donc l'appel : server_name ne
        # sert qu'aux en-têtes CGI, que ce serveur n'émet pas.
        socketserver.TCPServer.server_bind(self)
        self.server_name = "bilan-posturo"
        self.server_port = self.server_address[1]

    def get_request(self):
        """Accepte une connexion et l'enveloppe avec le contexte TLS COURANT,
        sans négocier (C6-T8, puis C3-T2b).

        Le contexte est relu APRÈS `accept()` : un certificat réémis pendant que
        l'on attendait est servi à cette connexion même. Aucune négociation ici :
        `get_request` tourne sur le fil de `serve_forever()`, et une connexion
        TCP ouverte et muette qui s'y négocierait figerait tous les dépôts et
        `/sante` (voir finish_request). `do_handshake_on_connect=False`.

        Sans contexte, jamais de repli en clair : la socket acceptée est fermée et
        une OSError levée, que `socketserver` avale sans plus de bruit.
        """
        brute, adresse = self.socket.accept()
        contexte = self.contexte_tls
        if contexte is None:
            brute.close()
            raise OSError("aucun contexte TLS : connexion refusée")
        try:
            enveloppee = contexte.wrap_socket(
                brute, server_side=True, do_handshake_on_connect=False)
        except BaseException:
            brute.close()
            raise
        return enveloppee, adresse

    def finish_request(self, request, client_address):
        """Négocie TLS dans le fil de la connexion, avec un délai (C6-T8).

        La socket acceptée est enveloppée sans négociation automatique
        (get_request) : si l'acceptation négociait, une connexion TCP ouverte et
        muette figerait `serve_forever()` — donc tous les dépôts et `/sante` —
        sans limite.
        Ici, chaque connexion a son fil, et la négociation y est bornée par une
        échéance totale. socketserver avale les OSError sans rien journaliser :
        le navigateur affiche une erreur pendant que le serveur reste muet, d'où
        les lignes écrites ici.

        Jamais `client_address` dans un journal : aucune adresse dans
        technique.log (décision D1 de C4-T1), même maintenant qu'elle est là.
        """
        request.settimeout(DELAI_NEGOCIATION_TLS_SECONDES)
        try:
            request.do_handshake()
        except socket.timeout:
            # Avant OSError, dont socket.timeout descend ; alias de TimeoutError
            # dès Python 3.10. Jeton fermé : le texte de l'erreur varie selon la
            # version de Python, et ne doit pas dériver dans le journal.
            journaliser("{} TLS refusé : délai de négociation dépassé\n".format(
                datetime.datetime.now().isoformat(timespec="seconds")))
            journaliser_technique("TLS_REFUSE", "raison=delai-depasse")
            return
        except ssl.SSLError as erreur:
            journaliser("{} TLS refusé : {}\n".format(
                datetime.datetime.now().isoformat(timespec="seconds"), erreur))
            journaliser_technique("TLS_REFUSE", "raison={}".format(erreur))
            return
        except OSError:
            # Réinitialisation pendant la négociation : sans trace, comme avant.
            return
        # Aucun chemin ne mène au gestionnaire sans canal chiffré établi.
        if request.version() is None:
            return
        super().finish_request(request, client_address)


class Gestionnaire(SimpleHTTPRequestHandler):
    config = None
    dossier_pdf = None
    # Interrupteur de la page d'état (C4-T3), posé dans demarrer(). Fermé par
    # défaut : une page facultative échoue fermée.
    page_etat = False
    # Le logo validé au démarrage (C2-T2), seul chemin que /cabinet rend. Vide
    # par défaut : sans demarrer(), aucun logo n'est proposé (échoue fermé).
    logo = ""
    # La politique de sécurité de contenu de la réponse en cours (C6-T1). Fermée
    # par défaut, élargie seulement par autorise_lecture et repondre_etat ; seul
    # end_headers l'écrit.
    politique_contenu = POLITIQUE_CONTENU_FERMEE
    # L'en-tête Server (C6-T5, D1) : le nom du produit, sans numéro. Celui de la
    # bibliothèque donnait la version exacte de Python à qui scanne le port,
    # /sante et la 401 comprises, sans qu'il ait à s'authentifier.
    server_version = "bilan-posturo"
    sys_version = ""
    # Délai d'inactivité de chaque connexion (StreamRequestHandler.timeout, posé
    # sur la socket par setup()) : voir INACTIVITE_CONNEXION_SECONDES.
    timeout = INACTIVITE_CONNEXION_SECONDES
    # Vrai quand traiter_post a répondu sans toucher au corps de la requête
    # (C6-T11) : do_POST le lit alors pour le jeter.
    corps_a_jeter = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=FORMULAIRE, **kwargs)

    def version_string(self):
        # La bibliothèque rend server_version + " " + sys_version : même vide,
        # sys_version laisserait une espace finale.
        return self.server_version

    # --- journalisation ----------------------------------------------------

    def handle_one_request(self):
        # Une connexion persistante sert plusieurs requêtes avec la même
        # instance : sans remise à zéro, une sonde de santé rendrait muettes
        # toutes les requêtes suivantes de la même connexion, et un code de
        # réponse laissé en place ferait porter à cette requête le code
        # d'une précédente.
        self.silencieux = False
        self._code_reponse_technique = 0
        # Même raison pour le verdict d'authentification (C6-T2) : sans cette
        # remise à zéro, une requête sans identifiants hériterait du compte et
        # du motif de la précédente.
        self._auth_motif = "absents"
        self._auth_echecs = 0
        self._auth_attente = 0.0
        # Même raison pour la politique de contenu (C6-T1) : le serveur ferme
        # chaque connexion après une requête, mais un passage à HTTP/1.1 ne
        # doit pas faire hériter une réponse de la politique d'une autre, ni une
        # 401 de celle du formulaire.
        self.politique_contenu = POLITIQUE_CONTENU_FERMEE
        super().handle_one_request()

    def log_request(self, code="-", size="-"):
        # Capture le code AVANT qu'il ne soit mis en forme dans la chaîne de
        # log_message() : log_message() est aussi appelée par log_error()
        # avec une tout autre forme d'arguments (vu par exemple à l'étape 4,
        # évaluation de la fuite), et reconstruire le code à partir du
        # format interne de BaseHTTPRequestHandler serait fragile — une
        # version de Python qui modifie cette chaîne romprait
        # silencieusement l'extraction, sans rien faire échouer d'autre.
        if isinstance(code, HTTPStatus):
            code = code.value
        self._code_reponse_technique = code
        super().log_request(code, size)

    def log_error(self, format, *args):
        # Une connexion qui expire SANS avoir envoyé de requête (un navigateur en
        # ouvre une par anticipation, et n'en fait parfois rien) est muette : la
        # bibliothèque en ferait une ligne avec l'adresse du client dans
        # journal.log, et une ligne « REPONSE … code=0 » dans technique.log, le
        # fichier qui circule, que le support ne saurait pas lire. Un dépôt qui
        # s'arrête en pleine émission, lui, est tracé par traiter_post.
        if format.startswith("Request timed out"):
            return
        super().log_error(format, *args)

    def log_message(self, format, *args):
        # La sonde de santé est interrogée toutes les quelques dizaines de
        # secondes par chaque tablette allumée : la journaliser noierait les
        # dépôts et les erreurs sous des milliers de lignes par jour.
        if getattr(self, "silencieux", False):
            return
        # Les caractères de contrôle venus du client (la ligne de requête est
        # journalisée avant la 401) sont échappés : bruts, ils s'exécuteraient
        # dans la console de qui lit le journal. CPython l'a corrigé dans son
        # log_message en 3.12 ; celui-ci le remplace entièrement (C6-T5, D9).
        journaliser("{} {} {}\n".format(
            datetime.datetime.now().isoformat(timespec="seconds"),
            self.address_string(),
            (format % args).translate(ECHAPPEMENT_CONTROLE)))

        # Voie technique : ni adresse (self.address_string() n'y est jamais
        # passé), ni chemin brut — route est une classe fermée. Le code de
        # réponse n'est fiable que lorsque log_request() a déjà tourné pour
        # cette requête (remis à 0 par handle_one_request sinon) : un appel
        # ad hoc à log_message(), comme ceux de DEPOT ou ECHEC_ECRITURE, n'a
        # pas encore de code de réponse à cet instant.
        commande = getattr(self, "command", None)
        methode = commande if commande in ("GET", "HEAD", "POST") else "autre"
        if commande:
            chemin = getattr(self, "path", "") or ""
            route = classe_route(chemin.split("?", 1)[0].split("#", 1)[0])
        else:
            # Ligne de requête non analysée (414, 505, 400 de syntaxe) : le
            # chemin est vide et classe_route("") rendrait « formulaire », ce
            # qui est faux (C6-T5, D8).
            route = "autre"
        code = getattr(self, "_code_reponse_technique", 0)
        journaliser_technique("REPONSE", "methode={} route={} code={}".format(
            methode, route, code))

    # --- authentification --------------------------------------------------

    def authentifie(self):
        # Pas d'identifiants présentés : pas une tentative (D3). Compter ces 401
        # ralentirait la première page de chaque session de navigateur.
        self._auth_motif = "absents"
        entete = self.headers.get("Authorization", "")
        if not entete.startswith("Basic "):
            return False
        try:
            decode = base64.b64decode(entete[6:]).decode("utf-8")
            utilisateur, _, mot_de_passe = decode.partition(":")
        except (ValueError, binascii.Error, UnicodeDecodeError):
            return False

        # La comparaison porte sur les octets UTF-8 : compare_digest lève
        # TypeError sur une chaîne contenant un caractère non-ASCII, et un
        # identifiant accentué tuerait le thread sans qu'aucune réponse ne
        # parte.
        identifiant_ok = hmac.compare_digest(
            utilisateur.encode("utf-8"),
            self.config["utilisateur"].encode("utf-8"))
        mot_de_passe_ok = verifier_mot_de_passe(mot_de_passe,
                                                self.config["mot_de_passe"])
        # Les deux vérifications sont toujours exécutées : le temps de réponse
        # ne révèle pas si c'est l'identifiant ou le mot de passe qui est faux.
        if identifiant_ok and mot_de_passe_ok:
            # Jamais d'attente sur un succès, quoi que fasse un autre client au
            # même moment (D2) : c'est ce qui interdit le déni de service que le
            # produit s'infligerait à la praticienne.
            reinitialiser_echecs_authentification()
            return True
        self._auth_motif = "refuses"
        self._auth_echecs, self._auth_attente = noter_echec_authentification()
        attendre(self._auth_attente)
        return False

    def exiger_authentification(self):
        # Ni identifiant, ni mot de passe, ni adresse : seule la classe de
        # route, fermée (décision D3), et le verdict posé par authentifie().
        # Les attributs manquent quand la méthode est appelée sans être passée
        # par authentifie() : repli sur « aucun identifiant présenté ».
        journaliser_technique("AUTH_REFUSEE", detail_auth_refusee(
            classe_route(self.chemin_demande()),
            getattr(self, "_auth_motif", "absents"),
            getattr(self, "_auth_echecs", 0),
            getattr(self, "_auth_attente", 0.0)))
        self.send_response(HTTPStatus.UNAUTHORIZED)
        self.send_header("WWW-Authenticate", 'Basic realm="Bilan posturologique"')
        self.send_header("Content-Length", "0")
        self.end_headers()

    # --- en-têtes de sécurité ---------------------------------------------

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        # Le seul endroit qui écrit la politique : un second appel en ferait deux
        # en-têtes, que le navigateur appliquerait ensemble (C6-T1, D3).
        self.send_header("Content-Security-Policy", self.politique_contenu)
        super().end_headers()

    # --- GET ---------------------------------------------------------------

    def chemin_demande(self):
        """Chemin seul, sans chaîne de requête ni fragment."""
        return self.path.split("?", 1)[0].split("#", 1)[0]

    def autorise_lecture(self):
        """Filtre commun à GET et HEAD.

        Normalise le chemin et refuse tout ce qui n'est pas une ressource du
        formulaire. Appliqué aussi à HEAD : sans cela, un HEAD sur
        config.json confirmerait son existence et sa taille.

        Retourne False si la réponse a déjà été envoyée.
        """
        if not self.authentifie():
            self.exiger_authentification()
            return False

        chemin = self.chemin_demande()
        # Seule la forme d'origine (RFC 9112 §3.2.1) est celle d'un navigateur :
        # la forme absolue est réservée aux mandataires, « * » à OPTIONS. Après
        # l'authentification, pour qu'un client sans identifiants reçoive la
        # même 401 vide quel que soit son chemin (C6-T5, D3 et D4). Le message
        # est en ASCII : il voyage dans la ligne d'état, encodée en latin-1.
        if not chemin.startswith("/"):
            self.send_error(HTTPStatus.BAD_REQUEST, "Chemin invalide")
            return False
        if chemin == "/":
            chemin = "/index.html"

        # Le fichier que send_head ouvrira, décodé et normalisé comme lui. Le
        # filtre d'extension et le contrôle portent sur cette seule chaîne :
        # une seconde forme serait un endroit où le filtre juge une chose et
        # le disque en ouvre une autre (C6-T5, D2).
        fichier = self.translate_path(chemin)
        extension = os.path.splitext(fichier)[1].lower()
        if extension not in EXTENSIONS_SERVIES:
            self.send_error(HTTPStatus.FORBIDDEN, "Type de fichier non servi")
            return False

        motif = confiner_fichier_servi(fichier, FORMULAIRE)
        if motif:
            journaliser("{} {} lecture refusée motif={} chemin={!r}\n".format(
                datetime.datetime.now().isoformat(timespec="seconds"),
                self.address_string(), motif, chemin))
            # Libellé anglais repris à l'identique de send_head : le refus doit
            # être indiscernable d'un fichier absent (404, même corps).
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return False

        # Le choix se fait ici, après l'authentification, le filtre d'extension
        # et le confinement : un refus garde la politique fermée. Il porte sur
        # le fichier résolu, pas sur le chemin demandé (D4).
        self.politique_contenu = (
            POLITIQUE_CONTENU_SECOURS if est_fiche_de_secours(fichier)
            else POLITIQUE_CONTENU_FORMULAIRE)
        self.path = chemin
        return True

    def noter_activite(self):
        """Note la requête pour l'arrêt concerté, sauf les deux routes que la
        tablette interroge en tâche de fond : la sonde de santé, et la licence
        (relue toutes les heures par une page restée ouverte, même sans abonnement).
        Les compter interdirait à jamais une mise à jour dont le calme dépasse une
        heure (C8-T1a)."""
        if self.chemin_demande() not in ("/sante", "/licence"):
            marquer_activite()

    def do_GET(self):
        self.noter_activite()
        if self.chemin_demande() == "/sante":
            self.repondre_sante(avec_corps=True)
            return
        if self.chemin_demande() == "/cabinet":
            self.repondre_cabinet(avec_corps=True)
            return
        if self.chemin_demande() == "/licence":
            self.repondre_licence(avec_corps=True)
            return
        if self.chemin_demande() == "/etat" and self.page_etat:
            self.repondre_etat(avec_corps=True)
            return
        if self.autorise_lecture():
            super().do_GET()

    def do_HEAD(self):
        self.noter_activite()
        if self.chemin_demande() == "/sante":
            self.repondre_sante(avec_corps=False)
            return
        if self.chemin_demande() == "/cabinet":
            self.repondre_cabinet(avec_corps=False)
            return
        if self.chemin_demande() == "/licence":
            self.repondre_licence(avec_corps=False)
            return
        if self.chemin_demande() == "/etat" and self.page_etat:
            self.repondre_etat(avec_corps=False)
            return
        if self.autorise_lecture():
            super().do_HEAD()

    def send_error(self, code, message=None, explain=None):
        # Toute réponse d'erreur retombe sur la politique fermée (C6-T1). Les
        # refus d'autorise_lecture la gardent déjà, mais un fichier ABSENT n'est
        # constaté qu'à l'ouverture, dans send_head, donc après que
        # autorise_lecture a choisi la politique du formulaire : sans cette
        # remise, un 404 la porterait, et l'écart entre « absent » et « refusé »
        # se lirait dans l'en-tête (C6-T5 veut les deux indiscernables).
        self.politique_contenu = POLITIQUE_CONTENU_FERMEE
        super().send_error(code, message, explain)

    def send_head(self):
        # Filet (C6-T5, D6), qui double confiner_fichier_servi : la
        # bibliothèque n'attrape que OSError à l'open(), et une ValueError
        # (octet nul, UnicodeEncodeError) fermait la connexion sans un octet.
        # Elle ne se lève qu'à l'open(), avant tout send_response. Rien d'autre
        # n'est attrapé : une autre exception doit rester visible.
        try:
            return super().send_head()
        except ValueError:
            journaliser("{} {} lecture refusée motif=forme-invalide "
                        "chemin={!r}\n".format(
                            datetime.datetime.now().isoformat(timespec="seconds"),
                            self.address_string(), self.path))
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return None

    def list_directory(self, path):
        # Le formulaire ne sert aucun index de dossier (C6-T5, D7). Il est déjà
        # fermé par le filtre d'extension, mais ce filtre dépend de détails de
        # la bibliothèque qui ont changé entre versions (redirection d'un
        # dossier demandé en %2f, moment où la barre finale est calculée) :
        # cette surcharge le ferme quelle que soit la version.
        self.send_error(HTTPStatus.NOT_FOUND, "File not found")
        return None

    # --- sonde de santé ----------------------------------------------------

    def repondre_sante(self, avec_corps):
        """Répond « je suis là », sans authentification.

        La tablette interroge cette route en tâche de fond pour distinguer les
        pannes, que le navigateur confond toutes en une erreur de connexion :
        serveur arrêté, mauvaise adresse, mot de passe refusé. Elle est donc
        volontairement hors authentification — un 401 ne dirait pas si le
        serveur tourne.

        Elle ne révèle rien de plus que le port ouvert, qui répond déjà 401 à
        qui le sollicite : ni version, ni chemins, ni nombre de bilans.
        """
        self.silencieux = True
        corps = b'{"etat":"ok"}'
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        if avec_corps:
            self.wfile.write(corps)

    # --- identité du cabinet (C2-T1) ----------------------------------------

    def repondre_cabinet(self, avec_corps):
        """Répond l'identité du cabinet, authentifiée contrairement à
        /sante : des coordonnées professionnelles ne sont pas un secret,
        mais rien n'oblige à les offrir à qui scanne le port (décision D2).

        Construit par itération sur CLES_CABINET, jamais par sérialisation
        du sous-dictionnaire lu dans le fichier (décision D4) : un
        config.json bricolé pourrait porter n'importe quoi sous "cabinet",
        la réponse ne rend que ce qu'elle a promis.
        """
        if not self.authentifie():
            self.exiger_authentification()
            return

        cabinet = self.config.get("cabinet") or {}
        donnees = {cle: cabinet.get(cle, "") for cle in CLES_CABINET}
        # Jamais la valeur brute du fichier : seul le chemin validé au
        # démarrage (ou "") est proposé à la tablette.
        donnees["logo"] = self.logo
        corps = json.dumps(donnees, ensure_ascii=False).encode("utf-8")

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corps)))
        # Pas de Cache-Control ici : end_headers() l'émet déjà, un second
        # appel produirait l'en-tête en double.
        self.end_headers()
        if avec_corps:
            self.wfile.write(corps)

    # --- licence d'abonnement (C8-T1a) ---------------------------------------

    def repondre_licence(self, avec_corps):
        """Répond le mode et l'état de la licence, authentifiée comme /cabinet.

        Quatre clés, construites une à une (jamais le contenu de la licence) : le
        mode, l'état, la date de fin et la limite d'export (AAAA-MM-JJ ou null).
        Ni client, ni motif, ni chemin : la tablette n'a besoin de rien d'autre
        pour décider de son bandeau, et la réponse circule en capture d'écran.
        La route ne refuse rien : un état « expirée » se sert en 200, la décision
        de refuser un export appartient au navigateur (D-L8).
        """
        if not self.authentifie():
            self.exiger_authentification()
            return

        etat, fin, limite_export, _ = etat_licence_courant()
        donnees = {
            "mode": LICENCE_MODE,
            "etat": etat,
            "fin": fin.isoformat() if fin else None,
            "limite_export": limite_export.isoformat() if limite_export else None,
        }
        corps = json.dumps(donnees, ensure_ascii=False).encode("utf-8")

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corps)))
        # Pas de Cache-Control ici : end_headers() l'émet déjà (no-store), ce qui
        # compte : la tablette relit /licence avant chaque export.
        self.end_headers()
        if avec_corps:
            self.wfile.write(corps)

    # --- page d'état (C4-T3) -------------------------------------------------

    def repondre_etat(self, avec_corps):
        """Répond l'état de l'installation, en HTML ou, sur demande, en JSON.

        Authentifiée comme /cabinet, sans l'exception de /sante (D1). Tout
        l'état et le corps sont construits AVANT send_response() : celle-ci
        journalise donc prend le verrou des journaux, que
        dernieres_lignes_techniques() prend aussi, et qui n'est pas réentrant.
        """
        if not self.authentifie():
            self.exiger_authentification()
            return

        etat = construire_etat(self.config, self.dossier_pdf)
        if "application/json" in self.headers.get("Accept", "").lower():
            type_contenu = "application/json; charset=utf-8"
            corps = rendre_etat_json(etat).encode("utf-8")
        else:
            type_contenu = "text/html; charset=utf-8"
            corps = rendre_etat_html(etat).encode("utf-8")

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", type_contenu)
        if type_contenu.startswith("text/html"):
            # end_headers() l'écrit : la page embarque un bloc <style>.
            self.politique_contenu = POLITIQUE_CONTENU_ETAT
        self.send_header("Content-Length", str(len(corps)))
        # Pas de Cache-Control ici : end_headers() l'émet déjà.
        self.end_headers()
        if avec_corps:
            self.wfile.write(corps)

    # --- POST /depot -------------------------------------------------------

    def do_POST(self):
        # Le compte couvre TOUT le traitement, lecture du corps comprise : c'est
        # elle qui dure quand la tablette envoie un bilan par un Wi-Fi faible. Le
        # décrément est dans un finally, que la requête échoue ou non.
        self.noter_activite()
        entrer_depot()
        try:
            self.traiter_post()
        finally:
            sortir_depot()
        # Après sortir_depot (C6-T11, D6) : compté comme un dépôt, le corps d'un
        # inconnu repousserait l'arrêt concerté de vingt secondes par requête.
        if self.corps_a_jeter:
            self.jeter_corps()

    def jeter_corps(self):
        """Lit le corps qu'un refus a laissé en route, et le jette (C6-T11).

        Fermer une connexion sur des octets non lus la réinitialise : sous
        Windows la tablette perd alors la réponse déjà partie, lit « serveur
        injoignable » au lieu du 401, et ne demande jamais le mot de passe. La
        réponse est envoyée ; on laisse le client finir son envoi.

        Ouverte sans authentification : la lecture est bornée en octets et en
        durée TOTALE (le délai de la socket est ramené au temps qui reste), elle
        ne garde, n'écrit et ne journalise rien.
        """
        try:
            reste = int(self.headers.get("Content-Length", 0))
        except ValueError:
            return
        reste = min(reste, TAILLE_MAX_CORPS_JETE)
        echeance = time.monotonic() + DELAI_CORPS_JETE_SECONDES
        try:
            while reste > 0:
                temps = echeance - time.monotonic()
                if temps <= 0:
                    return
                self.connection.settimeout(temps)
                bloc = self.rfile.read1(min(reste, TAILLE_BLOC_CORPS_JETE))
                if not bloc:
                    return
                reste -= len(bloc)
        except OSError:
            return              # client parti ou muet : il n'y a plus rien à sauver

    def traiter_post(self):
        self.corps_a_jeter = True
        if not self.authentifie():
            self.exiger_authentification()
            return

        if self.path.split("?", 1)[0] != "/depot":
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        try:
            taille = int(self.headers.get("Content-Length", 0))
        except ValueError:
            journaliser_technique("DEPOT",
                                  detail_refus_depot("content-length-invalide"))
            self.repondre_json(HTTPStatus.BAD_REQUEST,
                               {"erreur": "Content-Length invalide"})
            return

        if taille <= 0:
            journaliser_technique("DEPOT", detail_refus_depot("corps-vide"))
            self.repondre_json(HTTPStatus.BAD_REQUEST,
                               {"erreur": "Corps de requête vide"})
            return
        if taille > TAILLE_MAX:
            journaliser_technique("DEPOT", detail_refus_depot("trop-volumineux"))
            self.repondre_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                               {"erreur": "Fichier trop volumineux"})
            return

        self.corps_a_jeter = False
        try:
            contenu = self.rfile.read(taille)
        except OSError:
            # Délai d'inactivité (INACTIVITE_CONNEXION_SECONDES) ou connexion
            # rompue : même cas qu'une coupure, et même trace, fermée et sans
            # adresse. Sans cette capture, la bibliothèque écrirait « Request timed
            # out » avec l'adresse du client et une ligne REPONSE code=0.
            contenu = b""
        if len(contenu) != taille:
            # Connexion coupée en cours d'envoi : le PDF serait tronqué.
            journaliser_technique("DEPOT",
                                  detail_refus_depot("transfert-interrompu"))
            try:
                # 408 et non 400 (C6-T11) : la page tient un 400 pour un refus
                # définitif, et une tablette réveillée après sa mise en veille
                # retirerait de sa file un bilan que le PC n'a pas.
                self.repondre_json(HTTPStatus.REQUEST_TIMEOUT,
                                   {"erreur": "Transfert interrompu"})
            except OSError:
                pass            # la tablette n'est plus là pour la lire
            return

        # Le nom voyage en base64 : un en-tête HTTP ne transporte pas
        # fiablement les accents.
        nom_brut = "bilan.pdf"
        entete_nom = self.headers.get("X-Fichier")
        if entete_nom:
            try:
                nom_brut = base64.b64decode(entete_nom).decode("utf-8")
            except (ValueError, binascii.Error, UnicodeDecodeError):
                pass

        if not contenu.startswith(b"%PDF"):
            journaliser_technique("DEPOT", detail_refus_depot("non-pdf"))
            self.repondre_json(HTTPStatus.BAD_REQUEST,
                               {"erreur": "Le fichier reçu n'est pas un PDF"})
            return

        nom = assainir_nom(nom_brut)
        # Le nom demandé, pour la ligne d'échec, tant qu'aucun nom libre n'est choisi.
        destination = os.path.join(self.dossier_pdf, nom)
        try:
            with _verrou_depot:
                existant = bilan_deja_recu(self.dossier_pdf, nom, contenu)
                if existant is None:
                    destination = chemin_libre(self.dossier_pdf, nom)
                    ecrire_atomiquement(destination, contenu)
        except OSError as erreur:
            self.log_message("ECHEC ecriture %s : %s", destination, erreur)
            # errno/strerror seuls, jamais str(erreur) : il contient le
            # chemin complet, donc le nom du patient (décision D4).
            journaliser_technique("ECHEC_ECRITURE", detail_echec_ecriture(erreur))
            self.repondre_json(HTTPStatus.INTERNAL_SERVER_ERROR,
                               {"erreur": "Écriture impossible sur le PC"})
            return

        if existant is not None:
            # Rien n'est écrit, et DERNIER_DEPOT ne bouge pas : ce bilan est
            # arrivé la première fois.
            self.log_message("DEPOT déjà reçu %s (%d octets)",
                             os.path.basename(existant), len(contenu))
            journaliser_technique("DEPOT", detail_depot_deja_recu(len(contenu)))
            self.repondre_json(HTTPStatus.OK, {
                "ok": True,
                "fichier": os.path.basename(existant),
                "octets": len(contenu),
                "deja_recu": True,
            })
            return

        self.log_message("DEPOT %s (%d octets)",
                         os.path.basename(destination), len(contenu))
        journaliser_technique("DEPOT", detail_depot_ok(len(contenu)))
        # Indépendant de l'interrupteur du journal technique (D7).
        global DERNIER_DEPOT
        DERNIER_DEPOT = datetime.datetime.now().isoformat(timespec="seconds")
        self.repondre_json(HTTPStatus.OK, {
            "ok": True,
            "fichier": os.path.basename(destination),
            "octets": len(contenu),
        })

    def repondre_json(self, statut, donnees):
        corps = json.dumps(donnees, ensure_ascii=False).encode("utf-8")
        self.send_response(statut)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)


# --------------------------------------------------------------------------
# Démarrage
# --------------------------------------------------------------------------

def signaler_refus_racine_web(motif, dossier_pdf):
    """Trace le refus de démarrer : journal nominatif (chemins résolus),
    journal technique (motif seul) et console. Écrit avant toute ouverture de
    socket ; ne crée rien sous la racine web."""
    try:
        web = os.path.realpath(FORMULAIRE)
        cible = os.path.realpath(RACINE if motif == "racine-cabinet"
                                 else dossier_pdf)
    except (OSError, ValueError):
        web = cible = "?"
    # !r : un chemin peut porter un retour à la ligne ou un caractère de
    # contrôle qui forgerait une ligne du journal nominatif.
    journaliser("{} DEMARRAGE refusé motif={} racine_web={!r} cible={!r}\n"
                .format(datetime.datetime.now().isoformat(timespec="seconds"),
                        motif, web, cible))
    journaliser_technique("DEMARRAGE_REFUSE", detail_refus_demarrage(motif))
    if motif == "racine-cabinet":
        print("Refus de démarrer : le dossier formulaire mène à la racine du "
              "cabinet ou au-dessus ; config.json et les journaux seraient "
              "servis à la tablette.")
        print("Remettez à sa place le dossier formulaire du paquet : un vrai "
              "dossier, ni raccourci ni jonction.")
    elif motif == "dossier-pdf":
        print("Refus de démarrer : le dossier des bilans (dossier_pdf) se "
              "trouve dans le dossier formulaire, servi à la tablette.")
        print("Choisissez dans config.json un dossier_pdf hors du dossier "
              "formulaire.")
    else:
        print("Refus de démarrer : impossible de vérifier l'emplacement du "
              "dossier formulaire.")
        print("Vérifiez les droits sur le dossier d'installation.")


def resoudre_dossier_pdf(config, racine=RACINE):
    """Le dossier des bilans de `config` : un chemin relatif se lit depuis la racine
    du cabinet. Pure ; aussi appelée par l'installateur (installation.py), qui doit
    juger le même dossier que le serveur."""
    dossier_pdf = config["dossier_pdf"]
    if not os.path.isabs(dossier_pdf):
        dossier_pdf = os.path.join(racine, dossier_pdf)
    return dossier_pdf


def demarrer():
    config = charger_config()
    if config is None or not config.get("mot_de_passe"):
        print("Aucun mot de passe défini.")
        print("Lancez d'abord :  python3 serveur/serveur.py --config")
        return 1

    # Posés avant tout refus : l'interrupteur journal_technique et la durée de
    # conservation s'appliquent aussi à la ligne de refus (C6-T7).
    global JOURNAL_TECHNIQUE_ACTIF
    JOURNAL_TECHNIQUE_ACTIF = config["journal_technique"]
    global CONSERVATION_JOURNAUX_MOIS
    CONSERVATION_JOURNAUX_MOIS = config["conservation_journaux_mois"]

    # Un cabinet mis à jour sans relancer --config n'a pas encore saisi son
    # identité : ce n'est pas un refus de démarrer (le formulaire reste
    # utile pour tout sauf l'export), mais un bilan ne pourra pas sortir
    # (D7) tant que l'identité manque. L'avertissement nomme le geste.
    identite_absente = not identite_renseignee(config)

    dossier_pdf = resoudre_dossier_pdf(config, RACINE)
    # Avant makedirs : un refus ne crée rien sous la racine web (C6-T7), et
    # avant toute ouverture de socket.
    motif = motif_refus_racine_web(FORMULAIRE, RACINE, dossier_pdf)
    if motif:
        signaler_refus_racine_web(motif, dossier_pdf)
        return 1
    os.makedirs(dossier_pdf, exist_ok=True)

    Gestionnaire.config = config
    Gestionnaire.dossier_pdf = dossier_pdf
    Gestionnaire.page_etat = config.get("page_etat") is True
    # Licence d'abonnement (C8-T1a), lue une fois : absent ou inconnu vaut
    # « inactive », et rien de ce qui suit ne lit alors un fichier de licence.
    global LICENCE_MODE, LICENCE_CLIENT
    LICENCE_MODE = licence.normaliser_mode(config.get("licence_mode"))
    LICENCE_CLIENT = client_attendu_licence(config)
    # Posé avant serve_forever() : /cabinet ne rend jamais le chemin brut.
    logo_servi, motif_logo = valider_logo(config["cabinet"]["logo"])
    Gestionnaire.logo = logo_servi

    certificat = os.path.join(RACINE, config["certificat"])
    cle = os.path.join(RACINE, config["cle_privee"])

    # Pas de repli silencieux en clair : le formulaire transporte des données
    # de santé et le mot de passe voyage en HTTP Basic, donc en base64
    # réversible. Sans TLS, les deux circulent en clair sur le réseau du
    # cabinet. Mieux vaut un refus visible qu'un serveur qui paraît marcher.
    manquants = [os.path.basename(c) for c in (certificat, cle)
                 if not os.path.exists(c)]
    if manquants:
        print("Refus de démarrer : {} introuvable.".format(
            " et ".join(manquants)))
        print("Générez le certificat :  python3 serveur/generer_autorite.py <ip>")
        return 1

    try:
        contexte = fabriquer_contexte_tls(certificat, cle)
    except (ssl.SSLError, OSError) as erreur:
        print("Certificat inutilisable : {}".format(erreur))
        print("Regénérez-le :  python3 serveur/generer_autorite.py <ip>")
        return 1

    try:
        serveur = ServeurBilan(("", config["port"]), Gestionnaire)
    except OSError as erreur:
        print("Port {} indisponible : {}".format(config["port"], erreur))
        print("Une autre instance du serveur tourne probablement déjà.")
        # Sous la tâche planifiée il n'y a pas de console : sans trace, rien.
        journaliser("{} DEMARRAGE refusé motif=port-indisponible port={} errno={}\n"
                    .format(datetime.datetime.now().isoformat(timespec="seconds"),
                            config["port"], erreur.errno))
        journaliser_technique("DEMARRAGE_REFUSE",
                              detail_refus_demarrage("port-indisponible"))
        return 1

    # Sans négociation à l'acceptation : elle a lieu dans le fil de chaque
    # connexion, avec un délai (voir ServeurBilan.finish_request, C6-T8). Le
    # contexte est posé sur le serveur, qui enveloppe chaque connexion acceptée
    # (get_request) : la réémission du certificat peut ainsi l'échanger.
    serveur.contexte_tls = contexte

    global VERSION_EN_COURS
    VERSION_EN_COURS = lire_version()

    print("Bilan posturologique — serveur démarré")
    print("  sur ce PC     : https://localhost:{}".format(config["port"]))
    print("  tablette      : https://<ip-du-pc>:{}".format(config["port"]))
    print("  version       : {}".format(VERSION_EN_COURS))
    print("  identifiant   : {}".format(config["utilisateur"]))
    print("  dépôt des PDF : {}".format(dossier_pdf))
    print("  journal       : {}".format(JOURNAL))
    if identite_absente:
        print("\nAVERTISSEMENT : identité du cabinet non configurée — les "
              "bilans ne pourront pas être exportés.")
        print("Lancez :  python3 serveur/serveur.py --config")
    if motif_logo:
        print("\nAVERTISSEMENT : logo refusé ({}) — l'en-tête sortira sans "
              "logo.".format(motif_logo))
    print("\nCtrl+C pour arrêter.\n")

    purger_au_demarrage()
    # Posé AVANT le fil, qui le lit : seul `true` active la réémission (une
    # fonction facultative échoue fermée), et sans elle la clé de l'autorité n'est
    # jamais ouverte.
    global REEMISSION, RESULTAT_REEMISSION
    if config.get("reemission_automatique") is True:
        REEMISSION = {
            "certificat": certificat, "cle": cle,
            "autorite_cert": os.path.join(RACINE, NOM_AUTORITE_CERT),
            "autorite_cle": os.path.join(RACINE, NOM_AUTORITE_CLE),
            "serveur": serveur}
    else:
        # /etat doit le dire : « aucune » laisserait croire qu'aucune réémission
        # n'a été nécessaire, alors qu'aucune ne viendra. Jamais écrit dans
        # technique.log, que seul reemettre_si_due alimente.
        RESULTAT_REEMISSION = "desactivee"
    _, arret_purge = demarrer_purge_periodique()

    global CERTIFICAT_CHARGE
    CERTIFICAT_CHARGE = charger_certificat(certificat)
    empreinte = CERTIFICAT_CHARGE["empreinte"]
    journaliser_technique("DEMARRAGE", "version={} port={} certificat={} {}".format(
        VERSION_EN_COURS, config["port"], empreinte, verdict_certificat(empreinte)))
    # La veille écrit sa première ligne ici, avant serve_forever(), et ne peut
    # rien refuser : un certificat expiré démarre et alerte (D3). Aucun
    # `return 1` : le refus de démarrer reste celui du chargement du certificat.
    veiller_certificat()
    # Sa première ligne, juste après celle du certificat : l'état de l'abonnement au
    # démarrage figure dans tout extrait du journal, comme l'échéance. Aucun refus
    # ni arrêt ne peut en sortir.
    veiller_licence()
    avertissement = avertissement_certificat(*echeance_certificat(
        CERTIFICAT_CHARGE.get("expire_le"),
        datetime.datetime.now(datetime.timezone.utc)),
        reemission_active=REEMISSION is not None)
    if avertissement:
        print("\n" + avertissement)
    if motif_logo:
        # !r : le chemin est une saisie libre, qu'un retour à la ligne ou un
        # caractère de contrôle ne doit pas laisser forger une ligne du
        # journal nominatif. Il n'entre jamais dans technique.log (D8).
        journaliser("{} LOGO refusé motif={} chemin={!r}\n".format(
            datetime.datetime.now().isoformat(timespec="seconds"),
            motif_logo, config["cabinet"]["logo"]))
        journaliser_technique("LOGO", detail_refus_logo(motif_logo))

    global DEMARRE_LE, DEMARRE_MONOTONIC
    DEMARRE_LE = datetime.datetime.now().isoformat(timespec="seconds")
    DEMARRE_MONOTONIC = time.monotonic()
    motif_arret = "autre"
    arret_concerte = ArretConcerte()
    fin_surveillance = None
    try:
        # Dans le try : la surveillance est lancée là où le finally qui écrit
        # ARRET la couvre, et jamais avant que serve_forever() soit atteint.
        fin_surveillance = demarrer_surveillance_arret(serveur, arret_concerte)
        serveur.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêt du serveur.")
        motif_arret = "interruption"
    finally:
        if fin_surveillance is not None:
            fin_surveillance.set()
        if arret_concerte.evenement.is_set():
            # Arrêt demandé par maj.py et accepté : un dépôt qui aurait commencé
            # entre la décision et l'arrêt de la boucle est attendu avant de
            # quitter, sans quoi la fin du processus le tuerait.
            motif_arret = "mise-a-jour"
            attendre_fin_depots(DELAI_FIN_DEPOTS_SECONDES)
        # Le port se libère d'abord, sans dépendre d'une écriture de
        # journal : un journal ne doit jamais coûter autre chose que
        # lui-même (§10 du contrat), et surtout pas la disponibilité du
        # port pour une relance.
        serveur.server_close()
        arret_purge.set()
        journaliser_technique("ARRET", "motif={}".format(motif_arret))
    if arret_concerte.evenement.is_set():
        # DERNIÈRE instruction avant la sortie : « arrete » ne se lit qu'une fois
        # la ligne ARRET écrite et le port libéré, c'est ce que maj.py attend.
        ecrire_reponse_arret(DOSSIER_MAJ, arret_concerte.jeton, "arrete", "aucun")
    return 0


def main():
    analyseur = argparse.ArgumentParser(
        description="Serveur du bilan posturologique.")
    analyseur.add_argument("--config", action="store_true",
                           help="configure l'identifiant et le mot de passe")
    analyseur.add_argument("--identite", metavar="FICHIER",
                           help="avec --config : importe l'identité du cabinet d'un fichier "
                                "préparé à l'atelier, au lieu de la saisir")
    arguments = analyseur.parse_args()

    if arguments.identite is not None and not arguments.config:
        analyseur.error("--identite n'est admis qu'avec --config")
    if arguments.config:
        return definir_mot_de_passe(arguments.identite)
    return demarrer()


if __name__ == "__main__":
    sys.exit(main())
