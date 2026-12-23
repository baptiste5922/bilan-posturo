#!/bin/sh
# Construit l'archive à installer sur le PC du cabinet.
# N'inclut QUE ce qui est nécessaire : ni secrets, ni données patient,
# ni node_modules.
#
#     sh outils/faire-paquet.sh <client>        (par exemple : cabinet-01)
#     sh outils/faire-paquet.sh <client> --poste-nu --atelier <travail>
#
# La seconde forme (C3-T3d d3) fabrique l'archive ci-dessus PUIS une seconde,
# BilanPosturo-poste-nu-<client>-AAAA-MM-JJ.zip, pour un PC sans Python : elle y ajoute
# preparer-poste.ps1, Installer.cmd et installer-poste.ps1 (C3-T3e), le dossier fournitures/
# (Python embarqué et roues épinglés, identité et logo du client) et rien d'autre. L'archive standard ne change pas d'un
# octet et ne porte JAMAIS fournitures/ : maj.py refuserait en entier une mise à jour qui
# en contiendrait un (CHEMIN_PROTEGE), et le paquet poste nu ne sert qu'à installer, il ne se
# signe pas. <travail> est le dossier de l'atelier (outils/atelier/LISEZMOI.md) : il doit
# être HORS du dépôt, et contenir identite-cabinet.json et, le cas échéant, images/cabinet/.
# Les fournitures se téléchargent (une seule fois, vérifiées par empreinte) dans un cache hors
# du dépôt : $BILAN_CACHE_FOURNITURES, sinon ~/.cache/bilan-posturo/fournitures.
#
# Le paquet d'un client ne porte rien d'un autre (C9-T4) : la fiche de secours V1,
# formulaire du cabinet pilote, ne part que chez `cabinet-01` ; tout autre client reçoit
# outils/paquet/secours.html sous le même nom. docs/PAQUET.txt dit lequel est posé (client,
# version, date, commit ; $BILAN_COMMIT l'emporte sur git). La documentation technique et
# les traductions anglaises restent au dépôt. Avec --atelier, le schema.json de l'atelier est
# exigé, et doit être celui du client. Seul ce que Git suit part de formulaire/ et serveur/ :
# hors d'un dépôt Git, rien ne le vérifie, et le script le dit en dernier.
#
# Le client est un argument OBLIGATOIRE, sans valeur par défaut : le schéma du
# formulaire qui part dans l'archive est celui de clients/<client>/schema.json
# (C1-T4a). Un défaut livrerait par mégarde le formulaire du cabinet pilote à
# un autre cabinet. Le nom de l'archive, lui, ne change pas.
#
# Ce script ne SIGNE jamais et n'exige aucune clé : la CI, qui n'a pas la clé de
# publication, continue de fabriquer et de tester l'archive. La signature est
# l'étape suivante, séparée, sur le poste de l'éditeur :
#
#     python3 outils/signer-paquet.py signer --cle <clé> --client cabinet-01 \
#         --version-minimale X.Y.Z BilanPosturo-AAAA-MM-JJ.zip
#
# (docs/cle-publication.md). Elle pose à côté de l'archive son manifeste et sa
# signature Ed25519 ; l'archive elle-même ne change pas d'un octet.
#
# `set -e` : sans lui, une copie qui échoue laissait le script continuer,
# zipper, puis annoncer « Archive créée ». Le paquet partait au cabinet
# amputé — du texte de licence, par exemple, que BUSL exige sur chaque
# copie. Un défaut qui s'annonce comme un succès est le pire des deux.
set -e
#
# Les scripts livrés à la racine du paquet (installer-demarrage.ps1,
# demarrer-serveur.bat) prennent pour racine LEUR PROPRE DOSSIER, à côté de
# serveur/ et formulaire/. Ce n'est pas une supposition :
# tests/test_scripts_installation.py fabrique le paquet par ce script, l'extrait,
# et évalue le calcul de racine de chaque script à l'endroit où l'archive le
# dépose. Déplacer un script dans le paquet fait rougir ce test.

# Se placer à la racine du projet, quel que soit le dossier d'appel. Le dossier d'appel est
# retenu d'abord : un <travail> relatif se lit depuis lui, non depuis la racine du projet.
DOSSIER_D_APPEL=$(pwd)
cd "$(dirname "$0")/.." || exit 1

# Tout contrôle de l'argument a lieu AVANT la première copie : un refus ne
# laisse ni dossier ni archive. Le motif ancré interdit `/` et `..` : le client
# entre dans un chemin (clients/$CLIENT/schema.json).
clients_disponibles() {
    for schema in clients/*/schema.json; do
        [ -f "$schema" ] || continue
        nom=${schema#clients/}
        echo "  ${nom%/schema.json}"
    done
}

erreur_d_usage() {
    echo "ERREUR : $1" >&2
    echo "Usage : sh outils/faire-paquet.sh <client> [--poste-nu --atelier <travail>]" >&2
    echo "Clients disponibles :" >&2
    clients_disponibles >&2
    exit 2
}

if [ "$#" -lt 1 ]; then
    erreur_d_usage "le client est attendu en premier argument (par exemple : sh outils/faire-paquet.sh cabinet-01)."
fi
CLIENT="$1"
shift
POSTE_NU=non
ATELIER=""
ATELIER_DONNE=non
while [ "$#" -gt 0 ]; do
    case "$1" in
        --poste-nu)
            POSTE_NU=oui
            shift
            ;;
        --atelier)
            if [ "$#" -lt 2 ]; then
                erreur_d_usage "--atelier attend le dossier de l'atelier."
            fi
            ATELIER="$2"
            ATELIER_DONNE=oui
            shift 2
            ;;
        *)
            erreur_d_usage "argument inattendu après le client."
            ;;
    esac
done
# Les deux ensemble ou aucune : un poste nu sans l'identité du client n'a rien à importer, et
# une identité sans paquet poste nu ne servirait à rien.
if [ "$POSTE_NU" != "$ATELIER_DONNE" ]; then
    erreur_d_usage "--poste-nu et --atelier <travail> vont ensemble."
fi
# `case` d'abord : il juge la chaîne ENTIÈRE, retours à la ligne compris, là où
# `grep` ne juge que ligne par ligne (« cabinet-01<saut>../x » passerait).
case "$CLIENT" in
    *[!a-z0-9-]*) CLIENT_VALIDE=non ;;
    *) CLIENT_VALIDE=oui ;;
esac
if [ "$CLIENT_VALIDE" != oui ] || ! printf '%s\n' "$CLIENT" | grep -Eq '^cabinet-[0-9]{2,}$'; then
    echo "ERREUR : nom de client invalide. Attendu : cabinet-NN (par exemple cabinet-01)." >&2
    echo "Clients disponibles :" >&2
    clients_disponibles >&2
    exit 2
fi
if [ ! -f "clients/$CLIENT/schema.json" ]; then
    echo "ERREUR : le client $CLIENT n'existe pas (clients/$CLIENT/schema.json manque)." >&2
    echo "Clients disponibles :" >&2
    clients_disponibles >&2
    exit 2
fi

# Un logo client est une donnée identifiante : il se pose sur le PC du cabinet,
# sous formulaire/images/cabinet/, jamais dans le paquet (C2-T2). `cp -R
# formulaire` copie tout le dossier de travail, fichiers non suivis compris :
# un logo oublié ici partirait chez tous les clients suivants. Refus AVANT la
# première copie, et avant d'effacer un paquet précédent.
if [ -e formulaire/images/cabinet ]; then
    echo "ERREUR : formulaire/images/cabinet existe dans l'arbre source." >&2
    echo "Un logo client se pose au cabinet, jamais dans le paquet : retirez ce dossier de l'atelier, puis recommencez." >&2
    exit 2
fi

# Seul ce que Git suit entre dans le paquet (C9-T4) : `cp -R` prend le dossier de travail,
# fichiers ignorés compris. Sans --exclude-standard, pour les voir eux aussi ; -z pour les noms
# accentués. Un git qui échoue ne vaut pas « rien à signaler ». Sans .git (copie de bac à sable),
# rien ne peut être vérifié : c'est dit à la fin, où les listes ne le recouvrent pas.
VERIFIE_PAR_GIT=non
if [ -e .git ]; then
    LISTE=$(mktemp "${TMPDIR:-/tmp}/bilan-non-suivis.XXXXXX") || exit 1
    if ! git ls-files -o -z -- formulaire serveur > "$LISTE"; then
        rm -f "$LISTE"
        echo "ERREUR : git n'a pas pu lister les fichiers non suivis de formulaire/ et serveur/." >&2
        echo "Rien n'a été fabriqué." >&2
        exit 2
    fi
    EN_TROP=$(tr '\0' '\n' < "$LISTE" | grep -v -e '/__pycache__/' -e '/\.DS_Store$') || EN_TROP=""
    rm -f "$LISTE"
    if [ -n "$EN_TROP" ]; then
        echo "ERREUR : Git ne suit pas ces fichiers, qui partiraient chez le client :" >&2
        printf '%s\n' "$EN_TROP" >&2
        echo "Retirez-les (ou versez-les au dépôt), puis recommencez. Rien n'a été fabriqué." >&2
        exit 2
    fi
    VERIFIE_PAR_GIT=oui
fi

# Le poste nu se prépare ENTIÈREMENT avant la première copie du paquet standard : un refus (atelier
# dans le dépôt, identité fausse, fournitures non conformes) ne laisse ni archive ni dossier, et
# surtout pas la moitié d'une paire.
if [ "$POSTE_NU" = oui ]; then
    case "$ATELIER" in
        /*) ;;
        *) ATELIER="$DOSSIER_D_APPEL/$ATELIER" ;;
    esac
    if [ ! -d "$ATELIER" ]; then
        echo "ERREUR : le dossier de l'atelier n'existe pas." >&2
        exit 2
    fi
    # L'identité d'un client ne part pas avec le formulaire d'un autre (C9-T4) : le schéma
    # composé dans l'atelier, à côté de l'identité, est le seul indice qui les rapproche.
    # Absent ou illisible, il refuse aussi : « composer » l'écrit toujours, et une identité que
    # rien ne rapproche d'un client ne part pas.
    if ! cmp -s "$ATELIER/schema.json" "clients/$CLIENT/schema.json"; then
        echo "ERREUR : le schema.json de l'atelier manque, ou n'est pas celui de clients/$CLIENT/schema.json." >&2
        echo "Vérifiez le client demandé, ou versez le schéma de l'atelier. Rien n'a été fabriqué." >&2
        exit 2
    fi
    CACHE_FOURNITURES="${BILAN_CACHE_FOURNITURES:-$HOME/.cache/bilan-posturo/fournitures}"
    case "$CACHE_FOURNITURES" in
        /*) ;;
        *) CACHE_FOURNITURES="$DOSSIER_D_APPEL/$CACHE_FOURNITURES" ;;
    esac
    # Un dossier d'assemblage jetable, hors du dépôt, effacé quoi qu'il arrive.
    ASSEMBLAGE=$(mktemp -d "${TMPDIR:-/tmp}/bilan-poste-nu.XXXXXX") || exit 1
    trap 'rm -rf "$ASSEMBLAGE"' EXIT
    # `-I -B` : ni le dossier courant ni PYTHONPATH n'y entrent, et rien n'est écrit sous serveur/
    # par l'import du serveur.
    fournitures_py() {
        python3 -I -B outils/installateur/fournitures.py "$@"
    }
    # L'identité d'abord : c'est elle qui refuse un atelier dans le dépôt (code 2) ou fautif (1).
    fournitures_py identite --atelier "$ATELIER" --vers "$ASSEMBLAGE/fournitures" || {
        code=$?
        echo "ERREUR : l'identité de l'atelier est refusée (voir ci-dessus). Rien n'a été fabriqué." >&2
        exit "$code"
    }
    fournitures_py rapatrier --vers "$CACHE_FOURNITURES" || {
        code=$?
        echo "ERREUR : les fournitures épinglées n'ont pas pu être rapatriées. Rien n'a été fabriqué." >&2
        exit "$code"
    }
    fournitures_py verifier --dans "$CACHE_FOURNITURES" || {
        code=$?
        echo "ERREUR : les fournitures du cache ne sont pas conformes aux épingles. Rien n'a été fabriqué." >&2
        exit "$code"
    }
    fournitures_py assembler --depuis "$CACHE_FOURNITURES" --vers "$ASSEMBLAGE/fournitures" || {
        code=$?
        echo "ERREUR : les fournitures n'ont pas pu être assemblées. Rien n'a été fabriqué." >&2
        exit "$code"
    }
fi

PAQUET="BilanPosturo-$(date +%Y-%m-%d)"
# Le client est dans le nom : deux cabinets fabriqués le même jour ne s'écrasent pas, et le paquet se
# rattache à son client sans être ouvert (il porte une identité nominative : audit C3-T3d3). Le client
# est l'identifiant technique validé plus haut (cabinet-NN), jamais un nom de personne.
PAQUET_NU="BilanPosturo-poste-nu-$CLIENT-$(date +%Y-%m-%d)"
rm -rf "$PAQUET" "$PAQUET.zip" "$PAQUET_NU" "$PAQUET_NU.zip"
mkdir -p "$PAQUET"

# Les scripts qui s'exécutent sous Windows partent TOUJOURS en CRLF, quel que soit l'arbre
# de travail : `.gitattributes` le demande, mais un outil qui réécrit un fichier sur le Mac
# le laisse en LF, et `cmd.exe` n'est pas fiable sur des fins de ligne Unix (blocs
# multi-lignes, étiquettes). Le BOM des .ps1 est un octet comme un autre : il passe tel quel.
copier_en_crlf() {
    for source in "$@"; do
        cible="${DESTINATION_CRLF:-$PAQUET}/$(basename "$source")"
        # Deux étapes et non un tube : le statut d'un tube est celui de sa dernière commande, et
        # une source illisible donnait un script vide avec le code 0.
        if tr -d '\r' < "$source" > "$cible.lf" && awk '{ printf "%s\r\n", $0 }' < "$cible.lf" > "$cible" \
                && [ -s "$cible" ]; then
            rm -f "$cible.lf"
        else
            echo "ERREUR : conversion en CRLF de $source impossible, ou script vide." >&2
            rm -rf "$PAQUET" "$PAQUET.zip" "$PAQUET_NU" "$PAQUET_NU.zip"
            exit 1
        fi
    done
}

copier_en_crlf demarrer-serveur.bat
# Scripts d'installation du démarrage automatique : ils s'exécutent au
# cabinet, pas ici, et doivent donc voyager avec le paquet.
copier_en_crlf installer-demarrage.ps1 desinstaller-demarrage.ps1
cp -R formulaire serveur "$PAQUET/"
# Le schéma du client remplace celui de formulaire/ (son miroir, gardé égal par
# tests/test_schema_client.js). Le dossier clients/ lui-même ne voyage jamais :
# le schéma d'un client ne doit pas partir chez un autre.
cp "clients/$CLIENT/schema.json" "$PAQUET/formulaire/schema.json"
# La fiche de secours V1 est le formulaire du cabinet pilote (C9-T4). La comparaison est en
# dur, et un oubli tombe du bon côté : tout autre client reçoit la page qui dit qu'il n'en a
# pas. Le nom du fichier ne change pas, les versions installées l'exigent d'une mise à jour.
if [ "$CLIENT" = cabinet-01 ]; then
    FICHE_DE_SECOURS=formulaire/index-v1.html
else
    FICHE_DE_SECOURS=outils/paquet/secours.html
fi
cp "$FICHE_DE_SECOURS" "$PAQUET/formulaire/index-v1.html"

# Depuis C1-T3b, le formulaire de production EST le moteur : index.html est
# une coquille qui rend son corps au chargement depuis schema.json. Un
# paquet qui livrerait la coquille sans moteur ni schéma livrerait un
# formulaire VIDE au cabinet, le lendemain de l'installation — c'est pourquoi
# formulaire/moteur/rendu.js et formulaire/schema.json rejoignent la boucle
# `obligatoire` plus bas, aux côtés de formulaire/index-v1.html (la fiche de
# secours gelée) : leur présence est vérifiée dans l'archive elle-même, pas
# seulement supposée parce que `cp -R formulaire` les a copiés.

# Le code passe en Business Source License 1.1 : chaque copie doit porter le
# Notice de la licence (exigence propre à BUSL), et TIERS.md l'accompagne
# pour l'attribution des bibliothèques vendorisées dans formulaire/lib/.
cp LICENSE TIERS.md "$PAQUET/"

# La fiche d'installation reste à la racine du paquet : c'est la première chose à lire
# en dézippant. Le mode d'emploi du praticien va dans docs/. Rien d'autre : la
# documentation technique (docs/exploitation.md) et les traductions restent au dépôt.
cp docs/LISEZMOI.txt "$PAQUET/"
mkdir -p "$PAQUET/docs"
cp docs/Mode_emploi.md "$PAQUET/docs/"

# Quel paquet est posé (C9-T4) : version.json ne le dit pas, et l'archive standard ne porte
# pas le client dans son nom. Sous docs/ et non à la racine, où les versions installées
# refuseraient un nom neuf. `--exclude '*'` : le commit, jamais le nom d'une étiquette.
# Un version.json absent ne s'arrête pas ici : le contrôle des pièces le nomme et efface l'archive.
VERSION=$(sed -n 's/.*"version"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$PAQUET/formulaire/version.json" 2>/dev/null) || VERSION=""
if [ -n "$BILAN_COMMIT" ]; then
    COMMIT="$BILAN_COMMIT"
elif [ -e .git ]; then
    COMMIT=$(git describe --always --dirty --exclude '*' 2>/dev/null) || COMMIT=inconnu
else
    COMMIT=inconnu
fi
printf 'client : %s\nversion : %s\nfabrique le : %s\ncommit : %s\n' \
    "$CLIENT" "$VERSION" "$(date +%Y-%m-%d)" "$COMMIT" > "$PAQUET/docs/PAQUET.txt"

# Retirer les fichiers parasites de macOS
find "$PAQUET" -name '.DS_Store' -delete
find "$PAQUET" -name '._*' -delete
find "$PAQUET" -name '__pycache__' -type d -exec rm -rf {} +

# Le paquet poste nu est une COPIE du paquet standard, faite avant son archivage, à laquelle on
# ajoute ses seules pièces propres. Le standard n'est pas touché : il reste ce que maj.py sait
# recevoir, et ce que la mise à jour du pilote attend.
if [ "$POSTE_NU" = oui ]; then
    cp -R "$PAQUET" "$PAQUET_NU"
    # Même conversion que les scripts du paquet standard : CRLF, BOM conservé.
    DESTINATION_CRLF="$PAQUET_NU"
    # Installer.cmd et installer-poste.ps1 (C3-T3e e1) : le double-clic, et ce qu'il enchaîne.
    # Desinstaller.cmd et desinstaller-poste.ps1 (C3-T3e e2) : le retour, que l'installation
    # appelle aussi quand une première installation échoue.
    copier_en_crlf preparer-poste.ps1 installer-poste.ps1 Installer.cmd \
        desinstaller-poste.ps1 Desinstaller.cmd
    DESTINATION_CRLF=""
    cp -R "$ASSEMBLAGE/fournitures" "$PAQUET_NU/fournitures"
    find "$PAQUET_NU" -name '.DS_Store' -delete
    find "$PAQUET_NU" -name '._*' -delete
fi

zip -r -q -X "$PAQUET.zip" "$PAQUET"
rm -rf "$PAQUET"
if [ "$POSTE_NU" = oui ]; then
    zip -r -q -X "$PAQUET_NU.zip" "$PAQUET_NU"
    rm -rf "$PAQUET_NU"
fi

# Le contrôle porte sur la présence effective des pièces obligatoires, et non
# sur les dernières lignes du listing : LICENSE et TIERS.md sont triés en tête
# et n'y figuraient jamais, si bien que leur absence passait inaperçue.
# Depuis C1-T3b, formulaire/index.html (la coquille), formulaire/index-v1.html
# (la fiche de secours), formulaire/moteur/rendu.js et formulaire/schema.json
# rejoignent la liste : un paquet qui en manquerait livrerait un formulaire
# vide au cabinet, exactement comme un paquet sans LICENSE le livrerait hors
# de ses conditions d'usage. Depuis C5-T1, serveur/signature_ed25519.py et
# serveur/paquet_signe.py y figurent aussi : sans eux, le PC du cabinet ne
# pourrait pas vérifier la première mise à jour signée. Depuis C5-T2a,
# serveur/maj.py y figure aussi : sans le client, aucune mise à jour ne s'applique.
# Depuis C3-T2b, serveur/certificat.py y figure aussi : sans lui, le serveur démarre
# (il l'importe seulement au moment de réémettre) mais le certificat n'est plus
# renouvelé seul, et le cabinet retrouve la séance de réémission tous les 27 mois.
# Depuis C8-T1, serveur/licence.py y figure aussi : serveur.py l'importe en tête de
# fichier, et sans lui le serveur ne démarre plus du tout.
# Depuis C3-T3b, serveur/installation.py y figure aussi : installer-demarrage.ps1 le lance
# pour juger les droits du Python, poser ceux du dossier et sonder /sante, et refuse
# d'installer sans lui. Un paquet qui n'en porterait pas échouerait chez le client.
# Depuis C3-T3d1, serveur/generer_autorite.py y figure aussi : la commande `certificat` du poste
# nu (C3-T3d2) l'importe, et maj.py l'exige désormais parmi ses pièces indispensables.
# Les trois scripts Windows y figurent aussi : l'archive est jugée sur ce qu'elle contient.
# Jouée sur chaque archive : le paquet poste nu est jugé sur les mêmes pièces que le standard.
# Un échec efface LES DEUX archives : la moitié d'une paire a l'air d'un paquet valide.
exiger_les_pieces() {
    archive="$1"
    racine="$2"
    for obligatoire in "$PAQUET/LICENSE" "$PAQUET/TIERS.md" \
                       "$PAQUET/demarrer-serveur.bat" "$PAQUET/installer-demarrage.ps1" \
                       "$PAQUET/desinstaller-demarrage.ps1" \
                       "$PAQUET/formulaire/index.html" "$PAQUET/formulaire/index-v1.html" \
                       "$PAQUET/formulaire/moteur/rendu.js" "$PAQUET/formulaire/schema.json" \
                       "$PAQUET/formulaire/version.json" \
                       "$PAQUET/serveur/signature_ed25519.py" "$PAQUET/serveur/paquet_signe.py" \
                       "$PAQUET/serveur/maj.py" "$PAQUET/serveur/certificat.py" \
                       "$PAQUET/serveur/licence.py" "$PAQUET/serveur/installation.py" \
                       "$PAQUET/serveur/generer_autorite.py" "$PAQUET/docs/PAQUET.txt"; do
        # La liste reste écrite sous « $PAQUET/ » : deux tests (G1 de la licence, la version) la lisent
        # dans le texte du script. Pour l'archive poste nu, seul le préfixe change.
        obligatoire="$racine${obligatoire#"$PAQUET"}"
        if ! unzip -l "$archive" "$obligatoire" > /dev/null 2>&1; then
            # L'archive incomplète est effacée, comme pour le contrôle du schéma plus
            # bas : un BilanPosturo-*.zip laissé sur le disque a l'air d'un paquet
            # valide, et c'est celui que l'on emporterait au cabinet.
            rm -f "$PAQUET.zip" "$PAQUET_NU.zip"
            echo "ERREUR : $obligatoire manque dans l'archive." >&2
            echo "Le paquet ne doit pas partir incomplet : ni sans licence, ni sans moteur de rendu ni schéma." >&2
            echo "L'archive a été effacée." >&2
            exit 1
        fi
    done
}

exiger_les_pieces "$PAQUET.zip" "$PAQUET"

# Ce que contient l'archive est ce que le client a décrit, octet pour octet :
# le contrôle relit l'archive elle-même, pas la copie qui l'a fabriquée.
if ! unzip -p "$PAQUET.zip" "$PAQUET/formulaire/schema.json" | cmp -s - "clients/$CLIENT/schema.json"; then
    rm -f "$PAQUET.zip" "$PAQUET_NU.zip"
    echo "ERREUR : le formulaire/schema.json de l'archive n'est pas celui de clients/$CLIENT/schema.json." >&2
    echo "L'archive a été effacée : le paquet ne doit pas partir avec le schéma d'un autre." >&2
    exit 1
fi

# La fiche de secours, relue dans l'archive comme le schéma (C9-T4).
if ! unzip -p "$PAQUET.zip" "$PAQUET/formulaire/index-v1.html" | cmp -s - "$FICHE_DE_SECOURS"; then
    rm -f "$PAQUET.zip" "$PAQUET_NU.zip"
    echo "ERREUR : le formulaire/index-v1.html de l'archive n'est pas $FICHE_DE_SECOURS." >&2
    echo "L'archive a été effacée : le paquet ne doit pas partir avec la fiche d'un autre." >&2
    exit 1
fi

# D-d3 : le paquet standard ne porte jamais fournitures/, ni preparer-poste.ps1, ni le double-clic. maj.py refuserait
# l'archive entière (CHEMIN_PROTEGE) : un paquet de mise à jour qui les porterait ne s'appliquerait
# plus nulle part. Jugé sur l'archive, comme le reste, et non sur la copie qui l'a fabriquée.
if unzip -Z1 "$PAQUET.zip" | grep -q -e "/fournitures/" -e "/preparer-poste.ps1$" \
        -e "/installer-poste.ps1$" -e "/Installer.cmd$" \
        -e "/desinstaller-poste.ps1$" -e "/Desinstaller.cmd$"; then
    rm -f "$PAQUET.zip" "$PAQUET_NU.zip"
    echo "ERREUR : le paquet standard porte fournitures/ ou un script du poste nu." >&2
    echo "Seul le paquet poste nu les porte. Les archives ont été effacées." >&2
    exit 1
fi

if [ "$POSTE_NU" = oui ]; then
    exiger_les_pieces "$PAQUET_NU.zip" "$PAQUET_NU"
    # Les scripts, puis chaque fourniture : exactement celles de l'assemblage, ni une de moins
    # (le poste nu n'aurait pas de Python) ni une de plus (`certificat` refuse un fichier en
    # trop parmi les roues).
    for piece in preparer-poste.ps1 installer-poste.ps1 Installer.cmd \
            desinstaller-poste.ps1 Desinstaller.cmd; do
        if ! unzip -l "$PAQUET_NU.zip" "$PAQUET_NU/$piece" > /dev/null 2>&1; then
            rm -f "$PAQUET.zip" "$PAQUET_NU.zip"
            echo "ERREUR : $piece manque dans l'archive poste nu. Les archives ont été effacées." >&2
            exit 1
        fi
    done
    attendu=$(cd "$ASSEMBLAGE" && find fournitures -type f | sort | sed "s|^|$PAQUET_NU/|")
    livre=$(unzip -Z1 "$PAQUET_NU.zip" | grep "^$PAQUET_NU/fournitures/" | grep -v '/$' | sort)
    if [ -z "$attendu" ] || [ "$attendu" != "$livre" ]; then
        rm -f "$PAQUET.zip" "$PAQUET_NU.zip"
        echo "ERREUR : le contenu de fournitures/ dans l'archive poste nu n'est pas celui de l'assemblage." >&2
        echo "Les archives ont été effacées." >&2
        exit 1
    fi
    # L'identité livrée est celle de l'atelier, octet pour octet.
    if ! unzip -p "$PAQUET_NU.zip" "$PAQUET_NU/fournitures/identite-cabinet.json" \
            | cmp -s - "$ATELIER/identite-cabinet.json"; then
        rm -f "$PAQUET.zip" "$PAQUET_NU.zip"
        echo "ERREUR : l'identité de l'archive poste nu n'est pas celle de l'atelier. Les archives ont été effacées." >&2
        exit 1
    fi
fi

echo "Archive créée : $PAQUET.zip (client : $CLIENT)"
unzip -l "$PAQUET.zip"
if [ "$POSTE_NU" = oui ]; then
    echo "Archive poste nu créée : $PAQUET_NU.zip (client : $CLIENT)"
    unzip -l "$PAQUET_NU.zip"
fi
if [ "$VERIFIE_PAR_GIT" != oui ]; then
    echo "ATTENTION : hors d'un dépôt Git, rien n'a vérifié que formulaire/ et serveur/ ne portent que des fichiers suivis : ne pas envoyer ce paquet à un client." >&2
fi
