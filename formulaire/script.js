document.addEventListener('input', function (event) {
    if (event.target.classList.contains('input-auto-grow')) {
        event.target.style.height = 'auto';
        event.target.style.height = event.target.scrollHeight + 'px';
    }
});

// Format A4 portrait, en millimètres.
const PDF_LARGEUR = 210;
const PDF_HAUTEUR = 297;
const MARGE_MM = 12;                // Marge sur les 4 bords, en millimètres réels
const TAILLE_NUMERO = 9;            // Corps du numéro de page, en points
const DELAI_DEPOT = 20000;          // ms : au-delà, on renonce au dépôt
const DELAI_SONDE = 5000;           // ms : la sonde /sante ne retient ni l'export ni la file

/**
 * Convertit une couleur CSS en triplet RVB pour jsPDF.
 * getPropertyValue() rend la chaîne telle qu'elle est écrite dans la feuille
 * de style, espaces de tête compris, et non une couleur résolue : la
 * conversion est à notre charge.
 * Accepte « #RGB », « #RRGGBB », « rgb(r, g, b) » et « rgba(r, g, b, a) ».
 * Renvoie null si la valeur est vide, non reconnue, porte une composante hors
 * 0-255, ou un alpha nul (un fond totalement transparent est inutilisable :
 * mieux vaut forcer l'appelant vers son propre repli qu'aplatir en noir).
 */
function couleurEnRgb(valeur) {
    const chaine = (valeur || "").trim();

    const court = chaine.match(/^#([0-9a-fA-F])([0-9a-fA-F])([0-9a-fA-F])$/);
    if (court) {
        return [parseInt(court[1] + court[1], 16),
                parseInt(court[2] + court[2], 16),
                parseInt(court[3] + court[3], 16)];
    }

    const long = chaine.match(/^#([0-9a-fA-F]{2})([0-9a-fA-F]{2})([0-9a-fA-F]{2})$/);
    if (long) {
        return [parseInt(long[1], 16), parseInt(long[2], 16), parseInt(long[3], 16)];
    }

    // rgb() et rgba() : la forme que rend le navigateur pour le repli sur
    // document.body. Un alpha nul (transparence totale) est explicitement
    // rejeté plus bas plutôt que traité comme une couleur valide.
    const fonction = chaine.match(/^rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(?:,\s*([\d.]+)\s*)?\)$/i);
    if (fonction) {
        if (fonction[4] !== undefined && parseFloat(fonction[4]) === 0) {
            return null;
        }
        const composantes = [parseInt(fonction[1], 10), parseInt(fonction[2], 10), parseInt(fonction[3], 10)];
        if (composantes.some(function (c) { return c > 255; })) {
            return null;
        }
        return composantes;
    }

    return null;
}

/**
 * Couleurs du document, lues sur les tokens de :root à chaque génération de
 * PDF : modifier un token change l'écran et le PDF sans recharger la page.
 * En cas d'échec de lecture, voir le repli décrit dans le contrat C1-T2.
 */
function couleursDocument() {
    const racine = getComputedStyle(document.documentElement);

    let fondCss = racine.getPropertyValue("--fond").trim();
    let fondRgb = couleurEnRgb(fondCss);
    if (!fondRgb) {
        console.warn("Jeton --fond illisible, repli sur la couleur de fond résolue du document.");
        fondCss = getComputedStyle(document.body).backgroundColor;
        fondRgb = couleurEnRgb(fondCss);
    }
    if (!fondRgb) {
        // Dernier recours, si même le repli précédent est illisible (fond
        // transparent, feuille de style absente…) : le blanc n'est pas une
        // couleur de palette, c'est un neutre déjà littéral ailleurs dans ce
        // CSS (quatorze occurrences de #FFFFFF). Le préférer au noir qu'un
        // canevas transparent aplatirait sinon au moment du JPEG : un bilan
        // illisible est pire qu'un bilan neutre. Ne jamais remplacer cette
        // valeur par une couleur d'identité : ce n'est pas son rôle.
        console.warn("Couleur de fond introuvable, repli sur le blanc neutre.");
        fondCss = "#FFFFFF";
        fondRgb = [255, 255, 255];
    }

    const texteCss = racine.getPropertyValue("--texte").trim();
    const texteRgb = couleurEnRgb(texteCss);
    if (!texteRgb) {
        console.warn("Jeton --texte illisible, numéro de page écrit sans couleur.");
    }

    return { fondCss, fondRgb, texteRgb };
}

/*
 * Bornes de la capture (C6-T15). Safari limite la surface d'un canevas : au-delà
 * il ne lève aucune erreur, le canevas ne retient rien et le PDF sort vide. On
 * relit donc la capture, et on recommence plus petit quand elle est perdue.
 */
const ECHELLE_CAPTURE = 2;          // Résolution doublée pour éviter le flou du texte
const ECHELLE_CAPTURE_MIN = 1;      // La définition de l'écran : en dessous, on refuse
const SURFACE_CAPTURE_SURE = 16777216;   // pixels : borne de Safari avant iPadOS 18

const MESSAGE_CAPTURE_IMPOSSIBLE = "La tablette n'a pas réussi à fabriquer le PDF : rien n'a "
    + "été enregistré ni envoyé. Votre saisie est conservée. Fermez les autres onglets, tenez "
    + "la tablette en hauteur, puis réessayez. Si le message revient, prévenez le support.";

// Page qui change pendant la capture : nombre de captures jetées avant de renoncer.
const CAPTURES_DEPLACEES_MAX = 3;

const MESSAGE_PAGE_CHANGEE = "La page a changé pendant la fabrication du PDF : rien n'a été "
    + "enregistré ni envoyé. Votre saisie est conservée. Réessayez sans tourner la tablette "
    + "ni toucher l'écran.";

/**
 * Vrai si la capture a retenu quelque chose. Le fond du document, opaque, la
 * remplit entièrement : un coin transparent prouve qu'elle est perdue.
 */
function captureLisible(canvas) {
    if (!(canvas.width > 0 && canvas.height > 0)) return false;
    const ctx = canvas.getContext("2d");
    if (!ctx) return false;
    return [[0, 0], [canvas.width - 1, canvas.height - 1]].every(function (point) {
        return ctx.getImageData(point[0], point[1], 1, 1).data[3] > 0;
    });
}

/**
 * Échelle à essayer après une capture perdue à `echelle` : la plus grande qui
 * tient sous la borne connue, sinon un quart de moins (mémoire insuffisante),
 * et en dernier le plancher. Rend null une fois le plancher essayé.
 */
function echelleSuivante(largeur, hauteur, echelle) {
    if (!(echelle > ECHELLE_CAPTURE_MIN)) return null;
    // html2canvas arrondit d'abord les dimensions au pixel supérieur.
    const l = Math.ceil(largeur), h = Math.ceil(hauteur);
    const sure = Math.sqrt(SURFACE_CAPTURE_SURE / (l * h));
    const voulue = sure < echelle && sure > ECHELLE_CAPTURE_MIN ? sure : echelle * 0.75;
    // Une largeur entière de pixels : html2canvas tronque, et les coupes de
    // page se calculent sur le rapport des largeurs. Le centième absorbe
    // l'arrondi de la multiplication inverse ; le pixel retiré garantit qu'il
    // ne fait jamais repasser la borne.
    const suivante = (Math.floor(voulue * l) - 1 + 0.01) / l;
    return Math.max(suivante, ECHELLE_CAPTURE_MIN);
}

/** Taille du formulaire affiché et place de chacun de ses blocs, en pixels CSS. */
function releverMiseEnPage(element) {
    const origine = element.getBoundingClientRect();
    return {
        largeur: origine.width,
        hauteur: origine.height,
        blocs: Array.from(element.querySelectorAll(".bloc")).map(function (b) {
            const r = b.getBoundingClientRect();
            return {
                nom: b.id || b.className,
                haut: r.top - origine.top,
                bas: r.bottom - origine.top
            };
        })
    };
}

/** Vrai si deux relevés décrivent la même page, au pixel près. */
function memeMiseEnPage(a, b) {
    const proche = function (x, y) { return Math.abs(x - y) <= 1; };
    return proche(a.largeur, b.largeur) && proche(a.hauteur, b.hauteur)
        && a.blocs.length === b.blocs.length
        && a.blocs.every(function (bloc, i) {
            return proche(bloc.haut, b.blocs[i].haut) && proche(bloc.bas, b.blocs[i].bas);
        });
}

/** Rend tout de suite la mémoire d'un canevas : Safari en borne aussi le total. */
function libererCanvas(canvas) {
    canvas.width = 0;
    canvas.height = 0;
}

function optionsCanvas(fond, echelle) {
    return {
        scale: echelle,
        useCORS: true,     // Autorise le chargement des images du dossier images/
        backgroundColor: fond,
        logging: false,
        onclone: preparerClone
    };
}

/*
 * Grilles (C1-T6, amendement A1). La capture prend `#form-bilan` tel quel, et
 * l'échelle de tout le PDF est la largeur de ce conteneur : ce qui dépasse à
 * droite n'est pas dans l'image. Une grille plus large que le conteneur serait
 * donc rognée sans un mot. Elle est réduite dans la copie capturée, et l'export
 * est refusé quand elle serait trop petite pour se lire.
 *
 * Largeur disponible pour une grille dans `#form-bilan` à la fenêtre de
 * référence de 1 280 px (bord droit du conteneur moins bord gauche de la
 * table), mesurée dans Chrome par outils/reference-visuelle/essai-grille.js
 * (constat C1-T6). L'échelle du PDF étant proportionnelle à 1 / largeur du
 * conteneur, refuser au-delà de cette largeur revient à ne jamais imprimer une
 * grille plus petit qu'une grille qui tient sans réduction à 1 280 px.
 */
const LARGEUR_GRILLE_REFERENCE_PX = 1192;

const MESSAGE_GRILLE_TROP_LARGE = "Une grille de ce formulaire est trop large pour être "
    + "imprimée lisiblement : le PDF n'a pas été créé. Votre saisie est conservée. "
    + "Prévenez le support.";

/**
 * Mesure chaque `table.grille` de `element`, dans l'ordre du document :
 * `largeur` de la table, `disponible` (du bord gauche de la table au bord droit
 * de `element`) et `facteur` de réduction (1 si elle tient). Pure : ne modifie
 * rien. Sert au refus (exporterBilanPDF) et à la réduction (preparerClone).
 * Sans grille, rend une liste vide : tout le reste du code est alors inerte.
 */
function mesurerGrilles(element) {
    const bordDroit = element.getBoundingClientRect().right;
    return Array.from(element.querySelectorAll("table.grille")).map(function (table) {
        const boite = table.getBoundingClientRect();
        const largeur = boite.width;
        const disponible = bordDroit - boite.left;
        return {
            largeur: largeur,
            disponible: disponible,
            facteur: largeur <= disponible ? 1 : disponible / largeur
        };
    });
}

/** Vrai si une grille déborde de `element` ET dépasse la largeur de référence. */
function grilleTropLarge(element) {
    return mesurerGrilles(element).some(function (mesure) {
        return mesure.facteur < 1 && mesure.largeur > LARGEUR_GRILLE_REFERENCE_PX;
    });
}

// Styles à recopier de la textarea vers son remplaçant, pour un rendu identique
const STYLES_REPRIS = [
    "fontFamily", "fontSize", "fontWeight", "lineHeight", "color",
    "backgroundColor", "border", "borderRadius", "padding",
    "marginTop", "marginRight", "marginBottom", "marginLeft",
    "textAlign", "verticalAlign"
];

/**
 * Prépare le clone servant à la capture : masque les commandes de dessin et
 * remplace les textareas.
 * html2canvas 1.4.1 n'implémente pas la propriété CSS white-space : le contenu
 * d'une textarea est rendu comme un texte continu et les retours à la ligne
 * disparaissent. On remplace donc, dans le clone servant à la capture, chaque
 * textarea par un div où les lignes sont séparées par des <br>.
 * Le clone est un document séparé : le formulaire affiché n'est pas modifié.
 */
function preparerClone(docClone) {
    // Masquer les commandes de dessin sans les retirer : visibility conserve
    // l'espace occupé, donc les positions calculées pour la pagination restent
    // valables (display:none les décalerait)
    docClone.querySelectorAll(".sans-pdf").forEach(function (element) {
        element.style.visibility = "hidden";
    });

    const originaux = document.querySelectorAll("#form-bilan textarea");
    const clones = docClone.querySelectorAll("#form-bilan textarea");

    clones.forEach(function (zone, i) {
        const source = originaux[i];
        if (!source) return;

        const boite = source.getBoundingClientRect();
        const styles = window.getComputedStyle(source);
        const remplacant = docClone.createElement("div");

        STYLES_REPRIS.forEach(function (prop) {
            remplacant.style[prop] = styles[prop];
        });

        // Figer la géométrie : la pagination est calculée sur le document affiché
        remplacant.style.boxSizing = "border-box";
        remplacant.style.width = boite.width + "px";
        remplacant.style.height = boite.height + "px";
        remplacant.style.display = "inline-block";
        remplacant.style.overflow = "hidden";
        remplacant.style.whiteSpace = "normal";

        // Coupure par <br> et non par des div : html2canvas ne rend pas les
        // enfants de type bloc dans un parent inline-block (vérifié en A/B,
        // le texte disparaissait entièrement du PDF).
        // Tolère les fins de ligne Windows (\r\n) des tablettes
        (zone.value || "").split(/\r\n|\r|\n/).forEach(function (texte, i) {
            if (i > 0) remplacant.appendChild(docClone.createElement("br"));
            remplacant.appendChild(docClone.createTextNode(texte));
        });

        zone.parentNode.replaceChild(remplacant, zone);
    });

    // Une grille plus large que le conteneur est réduite dans la copie : la
    // mise en page ne change pas (un transform n'y touche pas), donc les
    // positions de blocs mesurées sur le document affiché restent valables.
    // Les mesures sont relues sur les originaux, comme pour les textareas.
    const formulaire = document.getElementById("form-bilan");
    if (formulaire) {
        const mesures = mesurerGrilles(formulaire);
        // Aucune grille à réduire (cas de la V1 et de la fiche de secours) : la
        // copie n'est même pas interrogée.
        if (mesures.some(function (mesure) { return mesure.facteur < 1; })) {
            const grillesClonees = docClone.querySelectorAll("#form-bilan table.grille");
            mesures.forEach(function (mesure, i) {
                const clone = grillesClonees[i];
                if (!clone || mesure.facteur >= 1) return;
                clone.style.transform = "scale(" + mesure.facteur + ")";
                clone.style.transformOrigin = "top left";
            });
        }
    }

    return docClone;
}

/**
 * Répartit les blocs sur des pages : on empile les .bloc tant qu'ils tiennent,
 * et on coupe dans l'espace qui précède le premier bloc qui déborde.
 * Retourne les tranches { debut, fin } en pixels du canvas.
 */
function calculerPages(blocs, hauteurPagePx, hauteurTotalePx) {
    const pages = [];
    let debut = 0;
    let i = 0;

    while (i < blocs.length) {
        const limite = debut + hauteurPagePx;

        // Dernier bloc qui tient entièrement dans la page courante
        let dernier = -1;
        for (let k = i; k < blocs.length && blocs[k].bas <= limite; k++) {
            dernier = k;
        }

        if (dernier === -1) {
            // Ce bloc dépasse à lui seul la hauteur d'une page : coupe franche
            console.warn("Bloc trop haut pour une page, coupé :", blocs[i].nom);
            pages.push({ debut: debut, fin: limite });
            debut = limite;
            while (i < blocs.length && blocs[i].bas <= debut) i++;
        } else {
            // Couper juste avant le bloc suivant, en gardant l'espacement
            const suivant = dernier + 1 < blocs.length
                ? Math.min(blocs[dernier + 1].haut, limite)
                : hauteurTotalePx;
            pages.push({ debut: debut, fin: suivant });
            debut = suivant;
            i = dernier + 1;
        }
    }
    return pages;
}

// Non réentrance de l'export. Avant la garde d'identité, le premier geste de
// exporterBilanPDF() était de masquer le bouton, SANS aucun point de
// suspension devant lui — ce masquage était la sérialisation. La garde a
// introduit un `await chargerCabinet()` AVANT ce masquage, rouvrant une
// fenêtre où rien ne bouge à l'écran et où un second clic lance une seconde
// exécution complète (chemin_libre() ne refuse pas un doublon, il le nomme
// "-2.pdf" : deux bilans déposés). Ce drapeau, posé en tout premier geste et
// avant tout `await`, referme cette fenêtre quelle que soit la suite de la
// fonction.
let exportEnCours = false;

async function exporterBilanPDF() {
    if (exportEnCours) return;   // second clic pendant un export : ignoré

    const { jsPDF } = window.jspdf;
    const element = document.getElementById("form-bilan");
    const bouton = document.getElementById("btn-export");

    if (!element) {
        console.error("Élément #form-bilan introuvable.");
        return;   // exportEnCours jamais posé à true : rien à relâcher
    }

    // Hors du try : le finally rend leur mémoire quel que soit le chemin de sortie.
    let canvas = null, tampon = null;

    exportEnCours = true;
    // Le bouton disparaît avant toute attente : la praticienne voit que son
    // geste est pris. Ce masquage n'arrête pas un second appel déjà en route
    // (double clic plus rapide que le rendu) : c'est le drapeau qui le fait.
    if (bouton) bouton.style.display = "none";

    try {
        // Rien ne change la fiche pendant qu'on la capture, la découpe et l'envoie.
        majBoutonsBrouillon();
        // Un bilan de santé sans en-tête n'est pas versable au dossier patient
        // (décision D7) : l'export est refusé plutôt que dégradé. La garde vit
        // ici, dans la fonction, parce que la fiche de secours l'appelle par
        // onclick= et ne passe pas par demarrerApplication(). Avant de
        // renoncer, on retente une fois : une coupure réseau au chargement de
        // la page ne doit pas condamner l'export d'une consultation entière si
        // le PC est revenu depuis.
        if (!identiteUtilisable()) {
            await chargerCabinet();
            // Resynchronise le DOM avant la capture : sans cela, un PC revenu
            // entre-temps autoriserait l'export mais html2canvas capturerait
            // encore l'en-tête vide laissé par le chargement initial.
            appliquerCabinet();
        }
        if (!identiteUtilisable()) {
            const message = cabinet
                ? "L'identité du cabinet n'est pas configurée sur le PC : "
                + "appelez le support, vous n'avez rien à lancer. "
                + "Votre saisie est conservée."
                : "Le PC ne répond pas : vérifiez qu'il est allumé et que le "
                + "serveur est démarré, puis réessayez. Votre saisie est "
                + "conservée.";
            annoncer(message, "erreur", true);
            return;
        }
        // Abonnement terminé depuis plus de la grâce, sur le PC ET sur cette tablette :
        // l'export d'un NOUVEAU bilan est refusé, comme pour l'identité, avant toute
        // capture et avant la mise en file (contrat C8-T1). Le brouillon et les champs
        // ne sont pas touchés ; la file des bilans déjà produits continue de partir.
        // Tout autre cas, dont une licence illisible, laisse exporter.
        const suspendu = await messageSiExportSuspendu();
        if (suspendu) {
            annoncer(suspendu, "erreur", true);
            return;
        }
        // Une grille trop large pour être réduite lisiblement : l'export est
        // refusé, comme pour l'identité, AVANT toute capture et avant la mise
        // en file — aucun PDF rogné n'entre dans la file ni sur le PC. Le
        // brouillon et les champs ne sont pas touchés : la saisie continue.
        if (grilleTropLarge(element)) {
            annoncer(MESSAGE_GRILLE_TROP_LARGE, "erreur", true);
            return;
        }
        // Le logo est dans #form-bilan, donc dans la capture : on attend qu'il
        // soit chargé (borné, ne rejette jamais).
        await logoPret();
        // La lecture des couleurs est dans le try : hors de lui, une
        // défaillance remonterait sans passer par le catch, donc sans
        // message, et la praticienne verrait un bouton qui ne fait rien.
        const couleurs = couleursDocument();

        // Une seule capture retenue : tous les blocs partagent ainsi la même échelle.
        // Une capture perdue recommence plus petit, ou refuse l'export (C6-T15).
        let nomFichier, photo, miseEnPage;
        let echelleDemandee = ECHELLE_CAPTURE;
        let changements = 0;
        for (;;) {
            // Rejugée ici : une page tournée entre deux essais n'a plus la même largeur.
            if (grilleTropLarge(element)) {
                annoncer(MESSAGE_GRILLE_TROP_LARGE, "erreur", true);
                return;
            }
            miseEnPage = releverMiseEnPage(element);

            // Le nom se lit ici, à l'instant où html2canvas copie la page : lu après la
            // capture, il serait celui d'un autre patient si l'écran a changé entre-temps.
            // Il se relit donc à chaque essai, comme la photo.
            nomFichier = construireNomFichier();

            // La photo de ce qui va être capturé : déposée, sa date sera notée « sur le
            // PC » (C6-T10). Ni elle ni la note ne peuvent interrompre l'export.
            photo = sauvegarder() ? ecrit : null;

            canvas = await html2canvas(element, optionsCanvas(couleurs.fondCss, echelleDemandee));

            // Tablette tournée, ou texte qui s'allonge, pendant la capture : l'image
            // montre l'ancienne page, et les coupes tomberaient au mauvais endroit.
            if (!memeMiseEnPage(miseEnPage, releverMiseEnPage(element))) {
                console.warn("La page a changé pendant la capture.");
                libererCanvas(canvas);
                changements += 1;
                if (changements >= CAPTURES_DEPLACEES_MAX) {
                    annoncer(MESSAGE_PAGE_CHANGEE, "erreur", true);
                    return;
                }
                // Sans attendre l'événement « resize », qui peut n'arriver qu'après :
                // les traits seraient copiés à la taille de l'ancienne page.
                zonesDessin.forEach(redessiner);
                continue;
            }
            if (captureLisible(canvas)) break;

            console.warn("Capture perdue à l'échelle", echelleDemandee);
            libererCanvas(canvas);
            echelleDemandee = echelleSuivante(miseEnPage.largeur, miseEnPage.hauteur, echelleDemandee);
            if (echelleDemandee === null) {
                annoncer(MESSAGE_CAPTURE_IMPOSSIBLE, "erreur", true);
                return;
            }
        }

        const echelle = canvas.width / miseEnPage.largeur;

        const marge = MARGE_MM;
        const largeurUtile = PDF_LARGEUR - 2 * marge;
        const hauteurUtile = PDF_HAUTEUR - 2 * marge;

        const blocs = miseEnPage.blocs.map(function (b) {
            return { nom: b.nom, haut: b.haut * echelle, bas: b.bas * echelle };
        });

        if (blocs.length === 0) {
            console.error("Aucun élément .bloc trouvé.");
            return;
        }

        // La largeur du canvas correspond à la largeur utile : l'échelle verticale en découle
        const hauteurPagePx = canvas.width * (hauteurUtile / largeurUtile);
        const pages = calculerPages(blocs, hauteurPagePx, canvas.height);

        // Canvas tampon d'une page pleine, prérempli au fond du document
        tampon = document.createElement("canvas");
        tampon.width = canvas.width;
        tampon.height = Math.round(hauteurPagePx);
        const ctx = tampon.getContext("2d");

        const pdf = new jsPDF("p", "mm", "a4");

        pages.forEach(function (page, index) {
            const hauteur = page.fin - page.debut;

            ctx.fillStyle = couleurs.fondCss;
            ctx.fillRect(0, 0, tampon.width, tampon.height);
            ctx.drawImage(canvas, 0, page.debut, canvas.width, hauteur,
                                  0, 0, canvas.width, hauteur);

            if (index > 0) pdf.addPage();

            // Fond beige sur toute la page : la marge n'apparaît pas en blanc
            if (couleurs.fondRgb) {
                pdf.setFillColor(couleurs.fondRgb[0], couleurs.fondRgb[1], couleurs.fondRgb[2]);
                pdf.rect(0, 0, PDF_LARGEUR, PDF_HAUTEUR, "F");
            }

            // Un canevas perdu rend « data:, » sans lever : la page serait vide.
            const image = tampon.toDataURL("image/jpeg", 0.92);
            if (!image.startsWith("data:image/jpeg")) {
                throw new Error("Page " + (index + 1) + " : image illisible.");
            }
            pdf.addImage(image, "JPEG",
                         marge, marge, largeurUtile, hauteurUtile);

            // Numéro de page, centré dans la marge du bas
            pdf.setFontSize(TAILLE_NUMERO);
            if (couleurs.texteRgb) {
                pdf.setTextColor(couleurs.texteRgb[0], couleurs.texteRgb[1], couleurs.texteRgb[2]);
            }
            pdf.text((index + 1) + " / " + pages.length,
                     PDF_LARGEUR / 2, PDF_HAUTEUR - marge / 2,
                     { align: "center" });
        });

        // Relue après la dernière page : perdue en route, elle laisserait des pages
        // au fond uni, que rien d'autre ne distingue d'une page vide.
        if (!captureLisible(canvas)) throw new Error("Capture perdue pendant la découpe.");

        // Sans attendre le finally : le dépôt qui suit peut durer.
        libererCanvas(canvas);
        libererCanvas(tampon);

        console.log("PDF généré :", pages.length, "page(s) pour", blocs.length, "blocs.");

        // Deux copies systématiques : une sur le PC, une sur la tablette.
        // Le PDF entre d'abord dans la file, avant toute tentative d'envoi :
        // une coupure entre la génération et le dépôt ne le perdrait pas. Un
        // seul Blob pour la file et un éventuel dépôt direct : mêmes octets.
        const blob = pdf.output("blob");
        const date = new Date().toISOString();
        const idBilan = await mettreEnFile(blob, nomFichier, date);
        const cle = cleBilan(idBilan, date);
        if (photo) photosExportees.set(cle, photo);   // parti plus tard, il sera noté
        // Sans copie tant qu'elle n'a pas réussi : un refus essuyé pendant
        // qu'elle traîne, par une autre tournée, s'inscrit comme tel.
        sansCopie.add(cle);

        // Le dépôt passe avant la copie locale pour que le déclenchement du
        // téléchargement ne perturbe pas la requête réseau.
        const sort = await remettreAuPC(idBilan, blob, nomFichier);
        if (sort.etat === "depose" && photo) noterSurLePC(photo);

        // Refusé, ou ni en file ni sur le PC : seul un geste le sauvera. Inscrit
        // avant la copie, qui peut traîner ou ne jamais finir (§7.5, Q4).
        if (sort.etat === "refuse" || sort.etat === "hors-file") {
            saisieSeule = cle;
            inscrireATransferer(cle, nomFichier, false, date);
        }

        // La copie a son propre try : le bilan est déjà en file ou sur le PC, son
        // échec ne doit pas faire dire que rien n'a été enregistré.
        let copie = null;
        try {
            copie = await enregistrerSurTablette(pdf, nomFichier);
        } catch (erreur) {
            console.error("Copie sur la tablette impossible :", erreur);
        }

        if (copie) sansCopie.delete(cle);
        // Le fichier de la tablette peut porter un autre nom : c'est celui-là
        // qu'il faudra transférer.
        const nomLocal = (copie && copie.nom) || nomFichier;
        nomsConnus.set(cle, nomLocal);
        // « C'est fait » a pu passer pendant la copie : ce qu'un geste doit
        // encore sauver revient dans la liste.
        if (sort.etat === "refuse" || sort.etat === "hors-file" || estRefusee(cle)) {
            inscrireATransferer(cle, nomLocal, !!copie, date);
        }

        // La saisie reste la seule version sûre tant que le PC n'a pas le bilan
        // et que la file ne le garde pas avec sa copie (§7.5, Q3).
        const sur = sort.etat === "depose"
            || (!!copie && (sort.etat === "en-file" || sort.etat === "en-file-illisible"));
        saisieSeule = sur ? null : cle;
        majBarreAttente();
        annoncerExport(sort, copie, idBilan);

    } catch (erreur) {
        console.error("Erreur lors de la génération du PDF :", erreur);
        annoncer("La création du PDF a échoué. Rien n'a été enregistré, "
               + "votre saisie est intacte.", "erreur");
    } finally {
        exportEnCours = false;
        if (canvas) libererCanvas(canvas);
        if (tampon) libererCanvas(tampon);
        if (bouton) bouton.style.display = "block";
        majBoutonsBrouillon();
    }
}

// Gabarit de secours : appliqué quand cabinet.convention_nommage est absent
// ou que sa substitution rend une chaîne vide. Avec ce gabarit précis, la
// sortie est identique caractère pour caractère à celle d'avant C2-T1 — la
// condition qui protège la production (contrat C2-T1, §9).
const GABARIT_NOMMAGE_DEFAUT = "Bilan_{date}_{patient}";

/**
 * Remplace chaque marqueur `{xxx}` du gabarit par la valeur correspondante.
 * Un marqueur inconnu du dictionnaire `marqueurs` est remplacé par la
 * chaîne vide plutôt que laissé tel quel ou levé en erreur.
 */
function appliquerGabaritNommage(gabarit, marqueurs) {
    return gabarit.replace(/\{(\w+)\}/g, function (correspondance, nom) {
        return Object.prototype.hasOwnProperty.call(marqueurs, nom)
            ? marqueurs[nom] : "";
    });
}

/** Nom de fichier construit à partir de la date, de l'identité du patient et
 *  de la convention de nommage déclarée en configuration (`cabinet`). */
function construireNomFichier() {
    const valeur = function (id) {
        const champ = document.getElementById(id);
        return champ && champ.value ? champ.value.trim() : "";
    };

    const date = valeur("date-bilan") || new Date().toISOString().slice(0, 10);
    const nom = valeur("nom");
    const prenom = valeur("prenom");
    const patient = [nom, prenom].filter(Boolean).join("-") || "sans-nom";
    const marqueurs = { date: date, nom: nom, prenom: prenom, patient: patient };

    const gabarit = (cabinet && cabinet.convention_nommage) || GABARIT_NOMMAGE_DEFAUT;
    let radical = appliquerGabaritNommage(gabarit, marqueurs);
    if (!radical) {
        // Gabarit fautif (vide, ou qui ne rend que des marqueurs inconnus) :
        // mieux vaut le nom par défaut qu'un fichier "" + ".pdf".
        radical = appliquerGabaritNommage(GABARIT_NOMMAGE_DEFAUT, marqueurs);
    }

    // L'extension est toujours ajoutée ici, jamais par le gabarit : sinon un
    // gabarit fautif pourrait produire un nom que le serveur refuse.
    return radical + ".pdf";
}

/**
 * Remet au PC le bilan qu'on vient de produire, et dit ce qu'il est devenu :
 * « depose » (avec `fichier`), « refuse » (avec `motif`), ou, avec sa `cause`,
 * « en-file », « en-file-illisible » ou « hors-file » quand rien ne le conserve.
 */
async function remettreAuPC(id, blob, nomFichier) {
    if (id === null) return deposerDirectement(null, blob, nomFichier, false);

    let tournee = await ecoulerFile();
    // Une tournée déjà en cours a pu lire la file avant que ce bilan y entre.
    if (!tournee.resultats[id] && !tournee.cause && !tournee.illisible) {
        tournee = await ecoulerFile();
    }
    if (tournee.resultats[id]) return tournee.resultats[id];
    if (tournee.illisible) return deposerDirectement(id, blob, nomFichier, true);
    if (tournee.cause) return { etat: "en-file", cause: tournee.cause };
    // Ni dans la file lue, ni dans les résultats : un autre onglet l'a retiré, et
    // rien ne dit s'il l'a déposé ou s'il a été refusé. Seul le PC peut le dire.
    return deposerDirectement(id, blob, nomFichier, false);
}

/**
 * Dépôt hors file : IndexedDB refuse d'écrire (navigation privée, quota saturé)
 * ou de relire, ou l'entrée n'y est plus. `gardeEnFile` dit si elle reste dans
 * une file illisible ; sinon rien ne conserve le bilan.
 */
async function deposerDirectement(id, blob, nomFichier, gardeEnFile) {
    const depot = await deposerSurLePC(blob, nomFichier);
    // L'entrée ne quitte la file que déposée. Refusée, elle attend que son
    // inscription soit écrite : une tournée la retirera (§7.5, Q2).
    if (gardeEnFile && depot.ok) await retirerDeLaFile(id);

    if (depot.ok) return { etat: "depose", fichier: depot.fichier };
    if (depot.definitif) return { etat: "refuse", motif: depot.motif };
    return { etat: gardeEnFile ? "en-file-illisible" : "hors-file",
             cause: depot.cause };
}

/**
 * Envoie le PDF au serveur du cabinet. Le nom voyage en base64 dans un en-tête
 * car un en-tête HTTP ne transporte pas fiablement les accents.
 *
 * Retourne avec l'échec `definitif`, vrai quand le serveur a examiné le fichier
 * et le refuse, cas où le réessayer ne servirait à rien, et `cause`, qui choisit
 * ce que l'écran dit quand le bilan n'est pas parti (CAUSES_ENVOI).
 */
async function deposerSurLePC(blob, nomFichier) {
    // Sans délai maximal, un PC qui accepte la connexion sans jamais répondre
    // bloquerait la fin de consultation.
    const abandon = new AbortController();
    const minuterie = setTimeout(function () { abandon.abort(); }, DELAI_DEPOT);
    const inattendu = { ok: false, definitif: false,
                        motif: "réponse inattendue du PC", cause: "autre" };

    try {
        const reponse = await fetch("/depot", {
            method: "POST",
            headers: {
                "Content-Type": "application/pdf",
                "X-Fichier": btoa(unescape(encodeURIComponent(nomFichier)))
            },
            body: blob,
            signal: abandon.signal
        });

        if (!reponse.ok) {
            const detail = await reponse.json().catch(function () { return null; });
            // 400 et 413 portent sur le contenu envoyé : il ne deviendra pas
            // acceptable en le renvoyant. 401 (mot de passe) et 5xx (disque
            // plein, droits) se corrigent sur le PC, donc on retente.
            return {
                ok: false,
                definitif: reponse.status === 400 || reponse.status === 413,
                motif: (detail && detail.erreur) || ("code " + reponse.status),
                cause: causeDuCode(reponse.status)
            };
        }

        const resultat = await reponse.json();
        // Seul un accusé complet vaut dépôt : dans le doute, le bilan reste en file.
        if (!resultat || resultat.ok !== true
                || typeof resultat.fichier !== "string" || !resultat.fichier) {
            return inattendu;
        }
        return { ok: true, fichier: resultat.fichier };

    } catch (erreur) {
        // fetch ne rejette que sur une panne réseau (TypeError) ou notre abandon ;
        // le reste, un corps qui n'est pas du JSON par exemple, vient d'une réponse.
        const expire = erreur.name === "AbortError";
        if (!expire && erreur.name !== "TypeError") return inattendu;

        const repond = await serveurRepond();
        return {
            ok: false,
            definitif: false,
            motif: expire ? "le PC n'a pas répondu à temps" : "serveur injoignable",
            cause: !repond ? "muet" : (expire ? "delai" : "coupure")
        };
    } finally {
        clearTimeout(minuterie);
    }
}

/** La cause d'un refus lu dans le code HTTP. */
function causeDuCode(statut) {
    if (statut === 401) return "identifiants";
    if (statut === 408) return "coupure";
    return statut >= 500 ? "ecriture" : "autre";
}

/* ===================== File d'attente des dépôts ===================== */

/*
 * Un bilan généré est un bilan qui doit arriver sur le PC, même si le serveur
 * est arrêté à cet instant — et il l'est parfois : PC redémarré pendant la
 * nuit, fenêtre du serveur fermée par mégarde. Sans file, l'échec retombait
 * sur le praticien, qui devait repérer le bandeau orange puis transférer le
 * fichier à la main ; un bandeau manqué, et le bilan restait sur la tablette.
 *
 * Chaque PDF est donc d'abord écrit dans IndexedDB, puis envoyé. Il n'est
 * retiré de la file qu'une fois le serveur accusé réception. Tant qu'il y
 * reste, il est réenvoyé : périodiquement, au retour du réseau, au
 * rechargement de la page. Une panne du serveur ne fait plus perdre de
 * bilan : elle le retarde.
 */

const RELANCE_FILE = 60000;   // ms entre deux tentatives d'écoulement

/** Promesse de l'écoulement en cours : deux tentatives simultanées
 *  déposeraient le même bilan deux fois. */
let ecoulementEnCours = null;

function transactionFile(mode, action) {
    return ouvrirBase().then(function (base) {
        return new Promise(function (resoudre, rejeter) {
            // Une écriture est demandée « stricte » : sur le disque avant d'être
            // acquittée. Un navigateur qui ignore l'option s'en passe.
            const transaction = base.transaction(MAGASIN_FILE, mode,
                mode === "readwrite" ? { durability: "strict" } : undefined);
            const requete = action(transaction.objectStore(MAGASIN_FILE));
            // Le succès de la requête n'acquiert rien : la transaction peut
            // encore être abandonnée (quota, disque).
            transaction.oncomplete = function () { resoudre(requete.result); };
            transaction.onabort = transaction.onerror = function () {
                rejeter(transaction.error || requete.error);
            };
        });
    });
}

/** Place le PDF dans la file. Retourne son identifiant, ou null si le
 *  navigateur refuse d'écrire (navigation privée, quota saturé). */
async function mettreEnFile(blob, nomFichier, date) {
    try {
        return await transactionFile("readwrite", function (magasin) {
            return magasin.add({
                nom: nomFichier,
                blob: blob,
                date: date || new Date().toISOString()
            });
        });
    } catch (erreur) {
        console.error("Mise en file impossible :", erreur);
        return null;
    }
}

/** Le contenu de la file. Lève si elle ne se lit pas : illisible n'est pas vide. */
async function listerFile() {
    return await transactionFile("readonly", function (magasin) {
        return magasin.getAll();
    }) || [];
}

function retirerDeLaFile(id) {
    return transactionFile("readwrite", function (magasin) {
        return magasin.delete(id);
    }).catch(function (erreur) {
        console.error("Retrait de la file impossible :", erreur);
    });
}

/**
 * Tente de déposer tout ce qui attend. Ne lève jamais : un échec laisse la
 * file en l'état, pour la tentative suivante.
 */
function ecoulerFile() {
    if (ecoulementEnCours) return ecoulementEnCours;
    ecoulementEnCours = ecoulerVraiment().finally(function () {
        ecoulementEnCours = null;
    });
    return ecoulementEnCours;
}

/**
 * Une tournée. Elle rend, en plus des compteurs : `illisible` (et `restants` vaut
 * alors null), `cause`, l'échec qui l'a interrompue, et `resultats`, le sort de
 * chaque entrée tranchée par le PC, par identifiant.
 */
async function ecoulerVraiment() {
    const tentes = new Set();
    const dejaRefusees = new Set();
    const resultats = {};
    let entrees = [];
    let illisible = false;
    let envoyes = 0;
    const nouveaux = [];       // les refus que cette tournée essuie
    let dernier = null;
    let motif = null;
    let cause = null;

    // La file est relue avant chaque envoi : un bilan exporté pendant la tournée
    // part avec elle. Une entrée n'est jamais tentée deux fois, même si son
    // retrait échoue.
    for (;;) {
        try {
            entrees = await listerFile();
        } catch (erreur) {
            console.error("Lecture de la file impossible :", erreur);
            illisible = true;
            break;
        }
        if (cause) break;      // tournée interrompue : cette lecture ne sert qu'à compter

        const entree = entrees.find(function (e) { return !tentes.has(e.id); });
        if (!entree) break;
        tentes.add(entree.id);
        const cle = cleBilan(entree.id, entree.date);
        // Déjà refusée, ici, ailleurs ou avant un rechargement : ni renvoyée ni
        // redite. Elle ne quitte la file qu'une fois son inscription écrite (Q2).
        if (estRefusee(cle)) {
            dejaRefusees.add(entree.id);
            // Appris d'un autre onglet, ou d'une page d'avant : le délai court d'ici.
            if (!refusConnus.has(cle)) refusConnus.set(cle, Date.now());
            if (!listeNonEcrite && Date.now() - refusConnus.get(cle) >= DELAI_RETRAIT_REFUS) {
                await retirerDeLaFile(entree.id);
            }
            continue;
        }

        const depot = await deposerSurLePC(entree.blob, entree.nom);

        if (depot.ok) {
            await retirerDeLaFile(entree.id);
            envoyes += 1;
            dernier = depot.fichier;
            if (photosExportees.has(cle)) noterSurLePC(photosExportees.get(cle));
            if (saisieSeule === cle) saisieSeule = null;
            if (saisieDeCote && saisieDeCote.cle === cle) saisieDeCote = null;
            resultats[entree.id] = { etat: "depose", fichier: depot.fichier };
            continue;
        }

        motif = depot.motif;
        if (depot.definitif) {
            // Le serveur a examiné ce fichier et le refuse : le renvoyer
            // indéfiniment ne ferait qu'encombrer la file.
            console.error("Dépôt refusé définitivement :", entree.nom, depot.motif);
            const copie = !sansCopie.has(cle);
            const nom = nomsConnus.get(cle) || entree.nom;
            refusConnus.set(cle, Date.now());
            inscrireATransferer(cle, nom, copie, entree.date);
            nouveaux.push({ nom: nom, motif: depot.motif, copie: copie });
            resultats[entree.id] = { etat: "refuse", nom: nom, motif: depot.motif };
            continue;
        }

        // La même cause frapperait les suivants : inutile d'insister.
        cause = depot.cause;
    }

    // Une refusée d'avant, restée en file, n'est plus attendue par personne.
    entrees = entrees.filter(function (e) { return !dejaRefusees.has(e.id); });
    // En attente : ni déposé ni refusé, même si le retrait n'a pas eu lieu.
    const attendent = entrees.filter(function (e) {
        return !estRefusee(cleBilan(e.id, e.date))
            && !(resultats[e.id] && resultats[e.id].etat === "depose");
    }).map(function (e) { return e.id; });
    restantsEnFile = illisible ? null : attendent.length;
    majBarreAttente();

    const tournee = { envoyes: envoyes, refuses: nouveaux.length, restants: restantsEnFile,
                      attendent: attendent, motif: motif, fichier: dernier,
                      illisible: illisible, cause: cause, resultats: resultats };
    // Un refus se dit une fois, geste ou pas, sans recouvrir un bilan à sauver.
    if (nouveaux.length && !bandeauTenu()) annoncer(texteRefus(nouveaux), "erreur", true);
    else actualiserAttente(tournee, entrees);
    return tournee;
}

/**
 * Distingue les pannes que le navigateur confond toutes en « erreur de
 * connexion ». La sonde n'est pas authentifiée : elle répond même si le mot
 * de passe est en cause.
 */
async function serveurRepond() {
    const abandon = new AbortController();
    const minuterie = setTimeout(function () { abandon.abort(); }, DELAI_SONDE);
    try {
        const reponse = await fetch("/sante", { cache: "no-store",
                                                signal: abandon.signal });
        return reponse.ok;
    } catch (erreur) {
        return false;
    } finally {
        clearTimeout(minuterie);
    }
}

/** Le PDF peut manquer sur la tablette : ce qu'il reste alors à faire (§7.5, Q5). */
function auPire(n) {
    return n === 1 ? " ; s'il n'y est pas, refaites le bilan."
                   : " ; s'il en manque un, refaites le bilan.";
}

function phraseATransferer(n) {
    return (n === 1
        ? "1 bilan n'est pas sur le PC et ne partira pas tout seul : transférez le PDF de "
          + "la tablette à la main"
        : n + " bilans ne sont pas sur le PC et ne partiront pas tout seuls : transférez les "
          + "PDF de la tablette à la main") + auPire(n);
}

function phraseNullePart(n) {
    return n === 1
        ? "1 bilan n'est enregistré nulle part : ni sur le PC, ni sur la tablette."
        : n + " bilans ne sont enregistrés nulle part : ni sur le PC, ni sur la tablette.";
}

/** La barre : ce que la file attend, puis ce que seul un geste sauvera. Sans nom. */
function majBarreAttente() {
    const barre = document.getElementById("barre-attente");
    const texte = document.getElementById("texte-attente");
    if (!barre || !texte) return;

    const phrases = [];
    if (restantsEnFile === null) {     // file illisible : on ne sait rien compter
        phrases.push("Bilans en attente : liste illisible. Certains ne sont peut-être "
            + "pas sur le PC.");
    } else if (restantsEnFile) {
        phrases.push(restantsEnFile === 1
            ? "1 bilan en attente d'envoi vers le PC. Il partira automatiquement."
            : restantsEnFile + " bilans en attente d'envoi vers le PC. Ils partiront "
              + "automatiquement.");
    }
    const copies = aTransferer.filter(function (e) { return e.copie; }).length;
    if (copies) phrases.push(phraseATransferer(copies));
    if (copies < aTransferer.length) {
        phrases.push(phraseNullePart(aTransferer.length - copies));
    }
    if (saisieSeule || saisieDeCote) phrases.push(
        "Ne fermez pas cette page : la saisie y est encore.");
    texte.textContent = phrases.join(" ");
    barre.hidden = !phrases.length;

    const reessayer = document.getElementById("btn-reessayer");
    if (reessayer) reessayer.hidden = restantsEnFile === 0;
    if (boutonListe) boutonListe.hidden = !aTransferer.length;
}

/* -------------------- La liste « à transférer » (§7.5) -------------------- */

/*
 * Un bilan qui n'est ni sur le PC ni en file ne sera sauvé que par un geste : le
 * bandeau, qui n'a qu'une place, ne suffit pas à le retenir. Il entre dans cette
 * liste, que la barre montre tant qu'elle n'est pas vide. Sur l'appareil, pour
 * survivre au rechargement : un identifiant, la date, la copie. Ni nom ni motif.
 */
const CLE_A_TRANSFERER = "bilan-posturo-a-transferer";
// ms : un refusé reste en file au moins ce temps, que sa mention atteigne le disque.
const DELAI_RETRAIT_REFUS = 10000;
let restantsEnFile = 0;               // null : file illisible
let aTransferer = [];                 // [{ id, date, copie }]
let listeNonEcrite = false;           // stockage refusé : la mémoire fait foi
const nomsConnus = new Map();         // clé -> nom, pour cette page seulement
const refusConnus = new Map();        // clé d'un refusé -> instant où cette page l'a su
const sansCopie = new Set();          // clés des bilans sans PDF sur la tablette
const photosExportees = new Map();    // clé -> la photo de ce qui a été capturé
let saisieSeule = null;               // clé du bilan que seul l'écran garde sûrement
let saisieDeCote = null;              // { cle, brut } : la même, mise de côté par « Restaurer »
let montres = null;                   // ce que « C'est fait » retirera
let minuterieListe = null;
let boutonListe = null;

/**
 * Ce qui désigne un bilan : le numéro de son entrée ET sa date, car une base
 * recréée redonne les mêmes numéros. Sans entrée (`idFile` nul), un tirage.
 */
function cleBilan(idFile, date) {
    return (idFile === null ? "x" + Math.random() : "f" + idFile) + " " + date;
}

function estInscrit(cle) {
    return aTransferer.some(function (e) { return e.id === cle; });
}

/** Refusé : par cette page, ou inscrit dans la liste par un autre ou avant elle. */
function estRefusee(cle) {
    return refusConnus.has(cle) || estInscrit(cle);
}

/** La liste telle qu'un autre onglet, ou la page d'avant, l'a laissée. */
function relireListe() {
    try {
        const ecrite = JSON.parse(localStorage.getItem(CLE_A_TRANSFERER) || "[]")
            .filter(function (e) {
                return e && typeof e.id === "string" && typeof e.date === "string";
            });
        // Dernière écriture échouée : la mémoire n'est pas sur le disque, on
        // réunit, et à identifiant égal elle prime. Un bilan acquitté ailleurs
        // peut revenir : signaler deux fois plutôt que taire.
        aTransferer = !listeNonEcrite ? ecrite
            : ecrite.filter(function (e) { return !estInscrit(e.id); }).concat(aTransferer);
    } catch (erreur) {
        console.error("Liste à transférer illisible :", erreur && erreur.name);
    }
}

function ecrireListe(liste) {
    aTransferer = liste;
    try {
        localStorage.setItem(CLE_A_TRANSFERER, JSON.stringify(liste));
        listeNonEcrite = false;
    } catch (erreur) {
        listeNonEcrite = true;
        console.error("Liste à transférer non écrite :", erreur && erreur.name);
    }
    majBarreAttente();
}

/** Inscrit un bilan, ou corrige son inscription. */
function inscrireATransferer(cle, nom, copie, date) {
    nomsConnus.set(cle, nom);
    relireListe();
    ecrireListe(aTransferer.filter(function (e) { return e.id !== cle; }).concat(
        { id: cle, date: date, copie: copie }));
}

function refermerListe() {
    clearTimeout(minuterieListe);
    montres = null;
    if (boutonListe) boutonListe.textContent = "Voir lesquels";
}

/** « Voir lesquels », puis « C'est fait » : seul ce qui a été montré est retiré. */
function voirOuAcquitter() {
    relireListe();
    if (montres) {
        const vus = montres;
        const nullePart = aTransferer.some(function (e) {
            return vus.includes(e.id) && !e.copie;
        });
        // Un double toucher tombe ici : rien ne s'acquitte sans un oui (§7.5, Q1).
        if (!confirm("Avez-vous transféré ces bilans sur le PC à la main ? Ils ne seront "
                + "plus signalés."
                + (nullePart ? " Attention : un bilan n'est enregistré nulle part." : ""))) {
            masquerListeBientot();
            return;
        }
        relireListe();          // un autre onglet a pu écrire pendant la question
        saisieSeule = saisieDeCote = null;
        ecrireListe(aTransferer.filter(function (e) { return !vus.includes(e.id); }));
        document.getElementById("zone-messages").hidden = true;
        refermerListe();
        return;
    }
    const designer = function (e) {
        const quand = new Date(e.date);
        return nomsConnus.get(e.id) || "bilan du "
            + quand.toLocaleDateString("fr-FR", { day: "2-digit", month: "2-digit" }) + " à "
            + quand.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
    };
    const phrase = function (copie, debut) {
        const lesquels = aTransferer.filter(function (e) { return !!e.copie === copie; });
        if (!lesquels.length) return "";
        return debut + lesquels.map(designer).join(", ")
            + (copie ? auPire(lesquels.length) : ".");
    };
    annoncer([phrase(true, "Pas sur le PC, à transférer depuis la tablette : "),
              phrase(false, "Ni sur le PC, ni sur la tablette : ")]
        .filter(Boolean).join(" "), "erreur", true);
    montres = aTransferer.map(function (e) { return e.id; });
    boutonListe.textContent = "C'est fait";
    masquerListeBientot();
}

/** La liste nomme des patients : elle quitte l'écran sans rien acquitter (§7.5, Q6). */
function masquerListeBientot() {
    clearTimeout(minuterieListe);
    minuterieListe = setTimeout(function () {
        document.getElementById("zone-messages").hidden = true;
        refermerListe();
    }, 30000);
}

/* ------------------- La saisie que seul l'écran garde (§7.5, Q3) ------------ */

const SAISIE_PERDUE = "Un bilan n'est pas enregistré sur le PC : sa saisie sera perdue. ";

/** À placer en tête d'une confirmation qui efface la saisie ; vide si rien ne presse. */
function avertissementSaisie() {
    return saisieSeule
        ? SAISIE_PERDUE : "";
}

function libererSaisie() {
    saisieSeule = null;
    majBarreAttente();
}

/* ---------------- Ce que l'écran dit des bilans (contrat C6-T11) ----------- */

// Pourquoi un bilan n'est pas parti, et ce que la praticienne peut y faire.
const CAUSES_ENVOI = {
    muet: { phrase: "le PC ne répond pas",
            geste: " Vérifiez que le PC est allumé." },
    coupure: { phrase: "la connexion a été coupée pendant l'envoi", geste: "" },
    delai: { phrase: "le PC n'a pas confirmé à temps", geste: "" },
    identifiants: { phrase: "le PC demande l'identifiant et le mot de passe",
                    geste: " Touchez « Réessayer maintenant », puis saisissez-les." },
    ecriture: { phrase: "le PC n'arrive pas à enregistrer le fichier",
                geste: " Prévenez le support si cela dure." },
    autre: { phrase: "le PC a répondu par une erreur",
             geste: " Prévenez le support si cela dure." }
};

/** R3 : les refus que la tournée vient d'essuyer. */
function texteRefus(refus) {
    const copies = refus.filter(function (r) { return r.copie; });
    const phrases = [];
    if (copies.length === 1) {
        phrases.push("Le PC a refusé un bilan : " + copies[0].nom + " (" + copies[0].motif
            + "). Il n'est pas sur le PC et ne partira pas tout seul : transférez le PDF de "
            + "la tablette à la main" + auPire(1));
    } else if (copies.length) {
        phrases.push("Le PC a refusé " + copies.length + " bilans : "
            + copies.map(function (r) { return r.nom; }).join(", ")
            + ". Ils ne sont pas sur le PC et ne partiront pas tout seuls : transférez les "
            + "PDF de la tablette à la main" + auPire(copies.length));
    }
    if (copies.length < refus.length) {
        phrases.push(phraseNullePart(refus.length - copies.length));
    }
    return phrases.join(" ");
}

/** Vrai tant que l'écran demande un geste pour un bilan : E4, E5, E7 ou E8. */
function bandeauTenu() {
    const zone = document.getElementById("zone-messages");
    return !!(annoncer.tenu && zone && !zone.hidden);
}

/** Le message de fin d'export : il porte sur ce bilan-là. */
function annoncerExport(sort, copie, id) {
    const surTablette = copie && "Bilan " + (copie.dossier
        ? "enregistré dans le dossier « " + copie.dossier + " » sous le nom « "
          + copie.nom + " »"
        : "téléchargé sur la tablette");
    const echouee = "La copie sur la tablette a échoué";
    const cause = CAUSES_ENVOI[sort.cause];   // absente quand le PC a tranché
    let texte;
    let type = "erreur";
    let persistant = true;
    let attente;
    let tenu = false;     // E4, E5, E7, E8 : un refus ne doit pas les recouvrir
    // Le bilan attend : si un essai suivant échoue pour une autre raison, le même
    // message est redit avec elle.
    const suivre = function () {
        return { id: id, cause: sort.cause, redire: function (autre) {
            annoncerExport({ etat: sort.etat, cause: autre }, copie, id);
        } };
    };

    if (sort.etat === "depose") {
        if (copie) {
            texte = surTablette + " et déposé sur le PC : " + sort.fichier;
            type = "succes";
            persistant = false;
        } else {
            texte = "Bilan déposé sur le PC : " + sort.fichier + ". " + echouee + ".";
            type = "avertissement";
        }
    } else if (sort.etat === "en-file") {
        const suite = " Il partira tout seul : laissez cette page ouverte." + cause.geste;
        attente = suivre();
        if (copie) {
            texte = surTablette + ". Pas encore sur le PC : " + cause.phrase + "." + suite;
            type = "avertissement";
        } else {
            texte = echouee + ", et le bilan n'est pas encore sur le PC : "
                + cause.phrase + "." + suite;
            tenu = true;
        }
    } else if (sort.etat === "en-file-illisible") {
        texte = (surTablette || echouee) + ". Pas encore sur le PC : " + cause.phrase
            + ". Il est gardé dans la tablette : fermez complètement le navigateur, "
            + "puis rouvrez le formulaire.";
        attente = suivre();
        tenu = true;
    } else if (!copie) {               // refusé ou hors file, et pas de copie
        texte = "Le bilan n'est enregistré nulle part : ni sur le PC, ni sur la tablette. "
            + "Votre saisie est toujours à l'écran : ne fermez pas cette page et prévenez "
            + "le support.";
        tenu = true;
    } else if (sort.etat === "refuse") {
        texte = surTablette + ", mais le PC l'a refusé (" + sort.motif + "). Il n'est pas "
            + "sur le PC et ne partira pas tout seul : transférez le PDF de la tablette à "
            + "la main" + auPire(1);
    } else {
        texte = surTablette + ". Il n'est pas sur le PC et ne partira pas tout seul : "
            + cause.phrase + ". Ne fermez pas cette page. Vérifiez que le PDF s'ouvre sur "
            + "la tablette, puis transférez-le à la main" + auPire(1);
        tenu = true;
    }

    annoncer(texte, type, persistant, attente);
    annoncer.tenu = tenu;
}

/** R2 : ce qui attend encore, et pourquoi. `ids` : les bilans que ce message suit. */
function direEnAttente(tournee, ids) {
    const cause = CAUSES_ENVOI[tournee.cause];
    annoncer((tournee.restants === 1
        ? "Le bilan est toujours en attente : "
        : "Les bilans sont toujours en attente : ") + cause.phrase + "." + cause.geste,
        "avertissement", true, { ids: ids, cause: tournee.cause });
}

/** La réponse à « Réessayer maintenant » : où en sont les bilans qui attendaient. */
function annoncerReprise(tournee) {
    if (tournee.illisible) {
        annoncer("La liste des bilans en attente ne peut pas être lue : certains "
            + "ne sont peut-être pas sur le PC. Fermez complètement le navigateur, puis "
            + "rouvrez le formulaire. N'effacez pas les données du navigateur. Si ce "
            + "message revient, prévenez le support.", "erreur", true);
    } else if (tournee.refuses) {
        return;                        // la tournée vient de le dire (R3)
    } else if (tournee.restants) {
        direEnAttente(tournee, tournee.attendent);
    } else {
        annoncer("Plus aucun bilan en attente d'envoi.", "succes");
    }
}

/**
 * Le message qui annonçait une attente ne survit pas à ce qu'il annonçait : il
 * est remplacé quand le bilan, ou toute la file, vient de partir, et masqué
 * quand un autre onglet s'en est chargé.
 */
function actualiserAttente(tournee, entrees) {
    const attente = annoncer.attente;
    if (!attente) return;
    const depose = function (id) {
        return !!tournee.resultats[id] && tournee.resultats[id].etat === "depose";
    };

    if (attente.ids) {
        attente.ids = attente.ids.filter(function (id) { return !depose(id); });
        if (tournee.restants && tournee.cause && tournee.cause !== attente.cause) {
            // Ceux qui sont partis sans avoir été vus déposés restent suivis :
            // sinon on les dirait « sur le PC » à tort.
            direEnAttente(tournee, Array.from(new Set(attente.ids.concat(tournee.attendent))));
        }
        if (tournee.restants !== 0) return;
        // « Maintenant sur le PC » seulement si chacun y a été vu partir.
        annoncer(attente.ids.length ? "Plus aucun bilan en attente d'envoi."
            : "Les bilans en attente sont maintenant sur le PC.", "succes");
    } else if (depose(attente.id)) {
        annoncer("Le bilan en attente est maintenant sur le PC : "
            + tournee.resultats[attente.id].fichier, "succes");
    } else if (!tournee.illisible
            && !entrees.some(function (e) { return e.id === attente.id; })) {
        document.getElementById("zone-messages").hidden = true;
        annoncer.attente = null;
    } else if (tournee.cause && tournee.cause !== attente.cause
               && !tournee.resultats[attente.id]) {
        // « Vérifiez que le PC est allumé » ne tient plus quand il répond 401.
        // Un bilan que la tournée vient de trancher, refusé, n'attend plus.
        attente.redire(tournee.cause);
    }
}

function initFileDepots() {
    const bouton = document.getElementById("btn-reessayer");
    if (bouton) {
        bouton.addEventListener("click", async function () {
            bouton.disabled = true;
            const tournee = await ecoulerFile();
            bouton.disabled = false;
            annoncerReprise(tournee);
        });
    }

    const barre = document.getElementById("barre-attente");
    if (barre) {
        // Créé ici : les deux pages HTML et la feuille de style ne changent pas.
        boutonListe = document.createElement("button");
        boutonListe.type = "button";
        boutonListe.id = "btn-a-transferer";
        boutonListe.textContent = "Voir lesquels";
        boutonListe.addEventListener("click", voirOuAcquitter);
        barre.appendChild(boutonListe);
    }
    // Un autre onglet a inscrit ou retiré un bilan.
    window.addEventListener("storage", function (evenement) {
        if (evenement.key !== CLE_A_TRANSFERER && evenement.key !== null) return;
        relireListe();
        majBarreAttente();
    });
    relireListe();
    majBarreAttente();

    // Trois occasions de rattraper une panne passée : le rechargement de la
    // page, le retour du réseau, et le simple passage du temps.
    ecoulerFile();
    window.addEventListener("online", function () { ecoulerFile(); });
    setInterval(function () {
        if (!ecoulementEnCours) ecoulerFile();
    }, RELANCE_FILE);
}

/* ===================== Dessin au stylet ===================== */

const DESSIN_COULEUR = "#B03A2E";      // Rouge brique, lisible sur les squelettes
const DESSIN_EPAISSEUR = 2.5;          // Épaisseur du trait par défaut, en pixels CSS

// Réglages courants, modifiables par le praticien. Chaque trait mémorise la
// couleur et l'épaisseur en vigueur au moment où il est tracé : changer de
// réglage n'altère jamais les traits déjà posés.
const outil = { couleur: DESSIN_COULEUR, epaisseur: DESSIN_EPAISSEUR };
const DESSIN_RESOLUTION = 2;           // Facteur de finesse du calque
const TYPES_POINTEUR = ["pen", "mouse"]; // Ajouter "touch" pour dessiner au doigt

const zonesDessin = [];

/**
 * Les traits sont mémorisés en coordonnées normalisées (0 à 1) plutôt qu'en
 * pixels : le dessin se redessine sans déformation si l'image change de
 * taille, et l'annulation se réduit à retirer le dernier trait de la liste.
 */
function initDessin() {
    document.querySelectorAll("img.dessinable").forEach(preparerZoneDessin);
    brancherReglages();

    window.addEventListener("resize", function () {
        zonesDessin.forEach(redessiner);
    });
}

function preparerZoneDessin(image) {
    const zone = document.createElement("div");
    zone.className = "zone-dessin";
    image.parentNode.insertBefore(zone, image);
    zone.appendChild(image);

    const calque = document.createElement("canvas");
    calque.className = "calque-dessin";
    zone.appendChild(calque);

    const etat = { image: image, calque: calque, traits: [], encours: null };

    const annuler = creerBouton("Annuler", function () {
        etat.traits.pop();
        redessiner(etat);
    });
    const effacer = creerBouton("Effacer", function () {
        etat.traits = [];
        redessiner(etat);
    });

    const outils = document.createElement("div");
    outils.className = "outils-dessin sans-pdf";
    outils.appendChild(annuler);
    outils.appendChild(effacer);
    zone.appendChild(outils);

    etat.boutons = [annuler, effacer];
    brancherPointeur(etat);
    zonesDessin.push(etat);

    if (image.complete) {
        redessiner(etat);
    } else {
        image.addEventListener("load", function () { redessiner(etat); });
    }
}

function creerBouton(libelle, action) {
    const bouton = document.createElement("button");
    bouton.type = "button";
    bouton.textContent = libelle;
    bouton.addEventListener("click", action);
    return bouton;
}

function brancherPointeur(etat) {
    const calque = etat.calque;

    calque.addEventListener("pointerdown", function (event) {
        if (TYPES_POINTEUR.indexOf(event.pointerType) === -1) return;
        event.preventDefault();
        calque.setPointerCapture(event.pointerId);

        etat.encours = {
            points: [positionRelative(calque, event)],
            couleur: outil.couleur,
            epaisseur: outil.epaisseur
        };
        etat.traits.push(etat.encours);
        majBoutons(etat);
    });

    calque.addEventListener("pointermove", function (event) {
        if (!etat.encours) return;
        event.preventDefault();

        const points = etat.encours.points;
        const precedent = points[points.length - 1];
        const actuel = positionRelative(calque, event);
        points.push(actuel);

        // Tracer seulement le nouveau segment : redessiner tout à chaque
        // déplacement rendrait le tracé saccadé sur tablette
        tracerSegment(calque, precedent, actuel, etat.encours);
    });

    ["pointerup", "pointercancel", "pointerleave"].forEach(function (nom) {
        calque.addEventListener(nom, function () {
            if (!etat.encours) return;
            // Un simple appui sans déplacement : marquer un point
            if (etat.encours.points.length === 1) redessiner(etat);
            etat.encours = null;
            sauvegarderBientot();   // le dessin n'émet pas d'événement "input"
        });
    });
}

function positionRelative(calque, event) {
    const boite = calque.getBoundingClientRect();
    return {
        x: (event.clientX - boite.left) / boite.width,
        y: (event.clientY - boite.top) / boite.height
    };
}

function contexteDessin(calque, couleur, epaisseur) {
    const ctx = calque.getContext("2d");
    ctx.strokeStyle = couleur;
    ctx.fillStyle = couleur;
    ctx.lineWidth = epaisseur * DESSIN_RESOLUTION;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    return ctx;
}

function tracerSegment(calque, depuis, vers, trait) {
    const ctx = contexteDessin(calque, trait.couleur, trait.epaisseur);
    ctx.beginPath();
    ctx.moveTo(depuis.x * calque.width, depuis.y * calque.height);
    ctx.lineTo(vers.x * calque.width, vers.y * calque.height);
    ctx.stroke();
}

function redessiner(etat) {
    const calque = etat.calque;
    const boite = etat.image.getBoundingClientRect();
    if (boite.width === 0) return;

    // Redimensionner remet le calque à zéro : on retrace tout ensuite
    calque.style.width = boite.width + "px";
    calque.style.height = boite.height + "px";
    calque.width = Math.round(boite.width * DESSIN_RESOLUTION);
    calque.height = Math.round(boite.height * DESSIN_RESOLUTION);

    etat.traits.forEach(function (trait) {
        const ctx = contexteDessin(calque, trait.couleur, trait.epaisseur);
        const points = trait.points;
        if (points.length === 1) {
            ctx.beginPath();
            ctx.arc(points[0].x * calque.width, points[0].y * calque.height,
                    ctx.lineWidth / 2, 0, 2 * Math.PI);
            ctx.fill();
            return;
        }
        ctx.beginPath();
        points.forEach(function (point, i) {
            const x = point.x * calque.width;
            const y = point.y * calque.height;
            if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
        });
        ctx.stroke();
    });

    majBoutons(etat);
}

function majBoutons(etat) {
    const vide = etat.traits.length === 0;
    etat.boutons.forEach(function (bouton) { bouton.disabled = vide; });
}

/* ===================== Identité du cabinet (C2-T1) ===================== */

const DELAI_CABINET = 5000;   // ms : réseau local, 5 s suffisent

/** null tant qu'aucune réponse exploitable n'a été reçue du serveur. */
let cabinet = null;

// Numéro de génération du dernier appel à chargerCabinet() démarré : la page charge l'identité une fois au démarrage, et
// l'export en relance une seconde tentative si la première n'a pas encore
// abouti. Les deux partagent la même minuterie d'abandon par instance, mais
// chacune la sienne ; sans ce compteur, un appel plus ancien resté en vol
// peut aboutir (ou s'abandonner) APRÈS un appel plus récent qui, lui, a
// réussi — et remettre `cabinet` à null par-dessus une identité déjà
// confirmée, juste avant une capture html2canvas qui sortirait alors un
// PDF sans en-tête. Seul l'appel dont la génération est encore la plus
// récente au moment où il conclut a le droit d'écrire l'état partagé :
// c'est toujours la tentative la plus tardivement DÉMARRÉE qui l'emporte,
// quel que soit l'ordre dans lequel les réponses arrivent.
let cabinetGeneration = 0;

/**
 * Lit l'identité du cabinet sur le serveur. Toute réponse non ok, tout JSON
 * invalide ou toute exception (délai dépassé, serveur injoignable) laissent
 * `cabinet` à null — aucune valeur de repli inventée : un faux en-tête sur
 * un document de santé est pire qu'un en-tête absent (décision D3 du
 * contrat C2-T1).
 */
async function chargerCabinet() {
    const generation = ++cabinetGeneration;
    const abandon = new AbortController();
    const minuterie = setTimeout(function () { abandon.abort(); }, DELAI_CABINET);
    let resultat = null;
    try {
        const reponse = await fetch("/cabinet", {
            cache: "no-store",
            signal: abandon.signal
        });
        if (reponse.ok) {
            resultat = await reponse.json();
        }
    } catch (erreur) {
        resultat = null;
    } finally {
        clearTimeout(minuterie);
    }
    // N'écrit l'état partagé que si aucun appel plus récent n'a démarré
    // entre-temps (voir le commentaire de cabinetGeneration ci-dessus).
    if (generation === cabinetGeneration) {
        cabinet = resultat;
    }
    return cabinet;
}

/**
 * Rend `true` si l'identité suffit à produire un en-tête, donc à autoriser
 * l'export (décision D7) : la route a répondu et `praticien` n'est pas
 * vide une fois nettoyé des espaces.
 */
function identiteUtilisable() {
    return !!(cabinet && cabinet.praticien && cabinet.praticien.trim());
}

/**
 * Remplit #infos_podo depuis `cabinet`, un <p> par champ non vide, dans
 * l'ordre praticien, adresse, courriel, téléphone. `textContent` seul,
 * jamais `innerHTML` (§10 du contrat) : l'identité vient d'un fichier de
 * configuration local, donc de confiance, mais elle est écrite dans la
 * page, et c'est aussi ce qui garde la voie libre pour la CSP à venir.
 */
function appliquerCabinet() {
    const section = document.getElementById("infos_podo");
    if (!section) return;

    section.textContent = "";

    if (!identiteUtilisable()) {
        annoncer("L'identité du cabinet n'a pas pu être affichée : "
               + "vérifiez que le PC est allumé et le serveur démarré.",
                 "avertissement", true);
        return;
    }

    [
        cabinet.praticien,
        cabinet.adresse,
        cabinet.courriel ? "mail: " + cabinet.courriel : "",
        cabinet.telephone ? "tel: " + cabinet.telephone : ""
    ].filter(Boolean).forEach(function (texte) {
        const paragraphe = document.createElement("p");
        paragraphe.textContent = texte;
        section.appendChild(paragraphe);
    });

    // Après la garde d'identité : sans identité, l'image reste dans l'état du
    // HTML, et l'export est refusé de toute façon.
    appliquerLogo();
}

/**
 * Applique le logo que le serveur a validé (C2-T2). Le serveur ne rend jamais
 * que le chemin d'un fichier de la racine web, ou "" pour « pas de logo » :
 * un logo refusé donne l'absence de logo, jamais l'emblème par défaut, qui
 * est celui d'une autre profession pour un autre cabinet.
 *
 * Le `src` n'est réécrit que s'il diffère de celui du HTML : avec la
 * configuration par défaut, le DOM au moment de la capture reste exactement
 * celui d'avant cette tâche (la fiche de secours charge ce même script).
 * `getAttribute`, jamais `image.src`, que le navigateur rend absolu ; et
 * `style.display`, parce que la règle `#logo { display: block }` de la feuille
 * l'emporterait sur l'attribut `hidden`.
 */
function appliquerLogo() {
    const image = document.getElementById("logo");
    if (!image) return;

    const logo = (cabinet && typeof cabinet.logo === "string") ? cabinet.logo : "";
    if (logo === "") {
        image.style.display = "none";
        return;
    }
    if (image.style.display !== "") image.style.display = "";
    if (image.getAttribute("src") !== logo) {
        image.setAttribute("src", logo);
    }
}

const DELAI_LOGO = 3000;   // ms : un logo de 512 Kio au plus, sur le réseau local

/**
 * Attend que le logo soit chargé avant la capture : html2canvas lit l'image
 * telle qu'elle est à cet instant, et un logo qui vient de changer de `src`
 * ne serait pas encore là. Se résout aussitôt s'il n'y a rien à attendre
 * (pas d'image, image masquée, image déjà complète). Ne rejette jamais, et
 * l'attente est bornée : un logo qui n'arrive pas ne doit pas bloquer
 * l'export d'une consultation.
 */
function logoPret() {
    const image = document.getElementById("logo");
    if (!image || image.style.display === "none" || image.complete) {
        return Promise.resolve();
    }
    return new Promise(function (resoudre) {
        let termine = false;
        let minuterie = null;
        function fin() {
            if (termine) return;
            termine = true;
            clearTimeout(minuterie);
            resoudre();
        }
        minuterie = setTimeout(fin, DELAI_LOGO);
        image.addEventListener("load", fin, { once: true });
        image.addEventListener("error", fin, { once: true });
    });
}

/* ===================== Licence d'abonnement (C8-T1) ===================== */

// L'abonnement d'un cabinet se lit sur le PC (GET /licence, authentifiée) ; la
// tablette en tire un bandeau et, dans un seul cas, le refus d'un NOUVEL export.
// Ce bloc et la garde d'exporterBilanPDF() sont les seuls endroits de ce fichier
// qui connaissent la licence : la file, le dépôt, le brouillon et l'enregistrement
// sur la tablette n'en savent rien, et c'est voulu. Un refus qui toucherait la file
// ferait perdre des bilans (un 400 en retire l'entrée) ; ce que la praticienne a
// déjà produit ou saisi ne dépend jamais de son abonnement (contrat C8-T1, D-L8).
//
// Ce n'est pas une protection : un navigateur de développement la contourne, et
// c'est assumé. Le mécanisme rend visible la fin d'un abonnement pour un client
// honnête. D'où la règle qui arbitre tout le reste : entre refuser à tort et
// laisser passer, on laisse passer. Le refus exige DEUX affirmations concordantes
// (le PC dit « expirée » ET la date de cette tablette le confirme), et tout le
// reste (PC injoignable, réponse illisible, licence absente, invalide, horloge
// douteuse) laisse exporter.
//
// Le nombre de jours de grâce n'est pas connu d'ici : le PC envoie la dernière date
// d'export (`limite_export`), calculée à un seul endroit.

const RELANCE_LICENCE = 3600000;   // ms : la page reste ouverte des jours, le bandeau se rafraîchit chaque heure
const MODES_LICENCE = ["inactive", "avertir", "exiger"];
const ETATS_LICENCE = ["inactive", "valide", "grace", "expiree", "absente", "invalide", "horloge"];
const MOIS_LICENCE = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
                      "août", "septembre", "octobre", "novembre", "décembre"];
const MS_PAR_JOUR_LICENCE = 86400000;

const TEXTE_LICENCE_A_VERIFIER = "La licence de ce poste est à vérifier. "
    + "L'export reste possible. Prévenez le support.";

/** null tant qu'aucune réponse exploitable n'a été reçue du serveur. */
let licenceDuPoste = null;

// Même mécanisme que cabinetGeneration : seule la lecture démarrée en dernier a le
// droit d'écrire l'état partagé, quel que soit l'ordre dans lequel les réponses
// arrivent (le bandeau au chargement et la relecture d'un export peuvent se croiser).
let licenceGeneration = 0;

/** Vrai pour `AAAA-MM-JJ` désignant un vrai jour du calendrier. */
function jourLicenceValide(valeur) {
    const morceaux = /^(\d{4})-(\d{2})-(\d{2})$/.exec(typeof valeur === "string" ? valeur : "");
    if (!morceaux) return false;
    const annee = Number(morceaux[1]), mois = Number(morceaux[2]), jour = Number(morceaux[3]);
    const date = new Date(Date.UTC(annee, mois - 1, jour));
    return date.getUTCFullYear() === annee && date.getUTCMonth() === mois - 1
        && date.getUTCDate() === jour;
}

/**
 * Vrai si la réponse a exactement la forme que le serveur promet : un mode et un
 * état connus, qui s'accordent (« inactive » va avec « inactive »), et, pour les
 * trois états qui portent une échéance, des dates réelles. Toute autre chose est
 * traitée comme une absence de réponse, donc ne refuse rien.
 */
function licenceBienFormee(donnees) {
    if (!donnees || typeof donnees !== "object") return false;
    if (MODES_LICENCE.indexOf(donnees.mode) < 0) return false;
    if (ETATS_LICENCE.indexOf(donnees.etat) < 0) return false;
    if ((donnees.mode === "inactive") !== (donnees.etat === "inactive")) return false;
    const dates = [donnees.fin, donnees.limite_export];
    for (let i = 0; i < dates.length; i++) {
        if (dates[i] !== null && !jourLicenceValide(dates[i])) return false;
    }
    const avecEcheance = ["valide", "grace", "expiree"].indexOf(donnees.etat) >= 0;
    if (avecEcheance && (donnees.fin === null || donnees.limite_export === null)) return false;
    return true;
}

/**
 * Lit l'état de la licence sur le PC. Toute réponse non ok, tout JSON hors forme ou
 * toute exception (délai dépassé, PC injoignable) rendent null : une licence qu'on
 * ne peut pas lire n'est jamais une raison de refuser un bilan (D-L5).
 */
async function chargerLicence() {
    const generation = ++licenceGeneration;
    const abandon = new AbortController();
    const minuterie = setTimeout(function () { abandon.abort(); }, DELAI_CABINET);
    let resultat = null;
    try {
        const reponse = await fetch("/licence", {
            cache: "no-store",
            signal: abandon.signal
        });
        if (reponse.ok) {
            const donnees = await reponse.json();
            if (licenceBienFormee(donnees)) resultat = donnees;
        }
    } catch (erreur) {
        resultat = null;
    } finally {
        clearTimeout(minuterie);
    }
    if (generation === licenceGeneration) {
        licenceDuPoste = resultat;
    }
    return licenceDuPoste;
}

/** `AAAA-MM-JJ` de la date LOCALE de la tablette : des jours calendaires, pas des instants. */
function jourTablette() {
    const maintenant = new Date();
    const deux = function (n) { return (n < 10 ? "0" : "") + n; };
    return maintenant.getFullYear() + "-" + deux(maintenant.getMonth() + 1) + "-"
         + deux(maintenant.getDate());
}

/**
 * Ce que dit l'horloge de la TABLETTE de l'échéance reçue : « valide », « grace »
 * ou « expiree ». Comparaison de chaînes `AAAA-MM-JJ`, qui se classent comme les
 * dates ; `fin` est le dernier jour valide et `limite_export` le dernier jour
 * d'export, tous deux inclus.
 */
function verdictTablette(licence, jour) {
    if (jour <= licence.fin) return "valide";
    if (jour <= licence.limite_export) return "grace";
    return "expiree";
}

/**
 * Vrai SEULEMENT si le PC et la tablette concordent : mode « exiger », état
 * « expiree » côté PC, et date de la tablette au-delà de la limite. Une seule
 * horloge avancée par accident donne un bandeau, jamais un refus.
 */
function exportBloque(licence, jour) {
    return !!licence
        && licence.mode === "exiger"
        && licence.etat === "expiree"
        && verdictTablette(licence, jour) === "expiree";
}

/** « 7 décembre 2026 » d'un `AAAA-MM-JJ` valide. */
function dateLicenceEnFrancais(jour) {
    const morceaux = jour.split("-");
    const numero = Number(morceaux[2]);
    return (numero === 1 ? "1er" : String(numero)) + " "
        + MOIS_LICENCE[Number(morceaux[1]) - 1] + " " + morceaux[0];
}

/** Nombre de jours d'export restants, aujourd'hui compris, jusqu'à `limite` comprise. */
function joursRestantsLicence(limite, jour) {
    const aMinuit = function (date) {
        const m = date.split("-");
        return Date.UTC(Number(m[0]), Number(m[1]) - 1, Number(m[2]));
    };
    return Math.round((aMinuit(limite) - aMinuit(jour)) / MS_PAR_JOUR_LICENCE) + 1;
}

/**
 * Le texte du bandeau, ou null quand il n'y a rien à dire. Textes fixés par le
 * contrat (D-L12) ; le moteur n'invente ni ponctuation ni formulation.
 */
function texteBandeauLicence(licence, jour) {
    if (!licence || licence.mode === "inactive") return null;
    if (licence.etat === "absente" || licence.etat === "invalide") {
        return TEXTE_LICENCE_A_VERIFIER;
    }
    if (["valide", "grace", "expiree"].indexOf(licence.etat) < 0) return null;   // « horloge » : rien à dire

    // Le PC et la tablette ne comptent pas le même jour : l'un des deux a une horloge
    // fausse. On ne devine pas laquelle, on invite à vérifier, et rien n'est refusé.
    const verdict = verdictTablette(licence, jour);
    if (verdict !== licence.etat) return TEXTE_LICENCE_A_VERIFIER;

    if (licence.etat === "valide") return null;
    const fin = dateLicenceEnFrancais(licence.fin);
    const limite = dateLicenceEnFrancais(licence.limite_export);
    if (licence.etat === "grace") {
        const restants = joursRestantsLicence(licence.limite_export, jour);
        return "L'abonnement de ce poste a pris fin le " + fin + ". L'export des bilans "
            + "reste possible jusqu'au " + limite + " (" + restants + " "
            + (restants > 1 ? "jours" : "jour") + "). Prévenez le support pour le renouveler.";
    }
    if (licence.mode === "exiger") {
        return "L'abonnement de ce poste a pris fin le " + fin + ". L'export des nouveaux "
            + "bilans est suspendu (dernier jour d'export : " + limite + "). Vos bilans "
            + "déjà produits ne sont pas touchés. Prévenez le support.";
    }
    return "L'abonnement de ce poste a pris fin le " + fin + ". "
        + "Prévenez le support pour le renouveler.";
}

/**
 * Affiche ou masque #bandeau-licence. Le bandeau est créé à la demande, PREMIER
 * ENFANT de <body> : jamais dans #form-bilan, que la capture du PDF photographie.
 * Quand il n'y a rien à dire et qu'il n'existe pas, rien n'est ajouté au DOM : la
 * page d'un cabinet sans licence reste celle d'avant. `textContent` seul. Ne lève
 * jamais : un bandeau raté ne doit rien coûter à la consultation.
 */
function appliquerBandeauLicence(licence, jour) {
    try {
        const texte = texteBandeauLicence(licence, jour === undefined ? jourTablette() : jour);
        let bandeau = document.getElementById("bandeau-licence");
        if (texte === null) {
            if (bandeau) {
                bandeau.textContent = "";
                bandeau.hidden = true;
            }
            return;
        }
        if (!bandeau) {
            bandeau = document.createElement("div");
            bandeau.id = "bandeau-licence";
            bandeau.setAttribute("role", "status");
            document.body.insertBefore(bandeau, document.body.firstChild);
        }
        bandeau.textContent = texte;
        bandeau.hidden = false;
    } catch (erreur) {
        console.warn("Bandeau de licence non affiché :", erreur);
    }
}

/** « L'abonnement… suspendu » : le message d'un export refusé (D-L12). */
function messageExportSuspendu(fin) {
    return "L'abonnement de ce poste a pris fin le " + dateLicenceEnFrancais(fin)
        + " : l'export des nouveaux bilans est suspendu. Votre saisie est conservée, "
        + "et les bilans déjà produits restent sur le PC et sur la tablette. "
        + "Prévenez le support.";
}

/**
 * La garde d'export : relit la licence (une seconde de réseau local, au pire
 * DELAI_CABINET), rafraîchit le bandeau, et rend le message de refus si, et
 * seulement si, l'export doit être refusé ; sinon null. Ne lève jamais : une
 * défaillance ici laisse exporter, comme toute réponse illisible.
 */
async function messageSiExportSuspendu() {
    try {
        const etat = await chargerLicence();
        const jour = jourTablette();
        appliquerBandeauLicence(etat, jour);
        if (exportBloque(etat, jour)) return messageExportSuspendu(etat.fin);
    } catch (erreur) {
        console.warn("Licence non vérifiée, export autorisé :", erreur);
    }
    return null;
}

/** Charge la licence au démarrage, sans attendre, puis chaque heure. */
function demarrerLicence() {
    chargerLicence().then(appliquerBandeauLicence);
    setInterval(function () {
        chargerLicence().then(appliquerBandeauLicence);
    }, RELANCE_LICENCE);
}

/* ===================== Fin de la licence d'abonnement ===================== */

/**
 * Affiche le numéro de version en pied de page (C4-T4), lu dans
 * version.json — la source unique que le serveur lit aussi au démarrage.
 * Le paragraphe est ajouté à la fin du <body>, donc hors de #form-bilan :
 * il n'entre jamais dans le PDF. Silencieux en cas d'échec : une version
 * absente ne doit rien coûter à la consultation.
 */
async function afficherVersion() {
    try {
        const reponse = await fetch("version.json",
            { credentials: "same-origin", cache: "no-store" });
        if (!reponse.ok) return;
        const donnees = await reponse.json();
        if (!donnees || typeof donnees.version !== "string") return;
        let pied = document.getElementById("version-application");
        if (!pied) {
            pied = document.createElement("p");
            pied.id = "version-application";
            document.body.appendChild(pied);
        }
        pied.textContent = "Bilan posturo — version " + donnees.version;
    } catch (erreur) {
        console.warn("Version de l'application non affichée :", erreur);
    }
}

let applicationDemarree = false;

/**
 * Démarre le stylet, le brouillon, le dossier choisi et la file de dépôts.
 * Idempotente : un second appel ne fait rien, pour que le moteur de rendu
 * (formulaire/moteur/rendu.js) puisse l'appeler après son propre rendu sans
 * se soucier de ce qu'a déjà fait ce fichier.
 */
function demarrerApplication() {
    if (applicationDemarree) return;
    applicationDemarree = true;

    // Câblage du bouton d'export sans onclick= en ligne (constat n°10,
    // audit C1-T3 : onclick= est incompatible avec la CSP à venir, C6-T1).
    // Conditionné à data-moteur : depuis la bascule (C1-T3b), c'est
    // `formulaire/index.html` (la coquille de production) qui porte cet
    // attribut et plus d'onclick= ; c'est `formulaire/index-v1.html` (la
    // fiche de secours gelée) qui porte toujours son onclick= d'origine.
    // Ajouter ce même écouteur là aussi déclencherait exporterBilanPDF()
    // deux fois par clic.
    const formulaire = document.getElementById("form-bilan");
    if (formulaire && formulaire.dataset && formulaire.dataset.moteur !== undefined) {
        const bouton = document.getElementById("btn-export");
        if (bouton) bouton.addEventListener("click", exporterBilanPDF);
    }

    initDessin();        // doit précéder : remplit zonesDessin
    initSauvegarde();    // s'appuie sur zonesDessin pour restaurer les traits
    initDossierBilans();
    initFileDepots();    // rattrape les bilans qu'une panne a laissés en attente

    // Asynchrone et sans attente : le formulaire s'affiche et se remplit
    // immédiatement, l'en-tête du cabinet arrive quand il arrive. C'est la
    // propriété à préserver — « le formulaire reste utilisable » même si le
    // PC est injoignable à cet instant.
    chargerCabinet().then(appliquerCabinet);
    demarrerLicence();
    afficherVersion();
}

document.addEventListener("DOMContentLoaded", function () {
    // Point de couture avec le moteur de rendu (contrat C1-T3) : quand
    // #form-bilan porte l'attribut data-moteur, le formulaire n'est pas
    // encore dans le DOM à cet instant — rendu.js l'y insère plus tard et
    // appelle lui-même demarrerApplication() une fois son rendu terminé.
    // Démarrer ici rendrait zonesDessin vide (script.js:619-626) : plus
    // aucun dessin, et les traits d'un brouillon restauré tomberaient dans
    // le vide. La garde tolère l'absence de `dataset` (tests/test_file_depots.js
    // fournit un double d'élément qui n'en a pas).
    const formulaire = document.getElementById("form-bilan");
    if (formulaire && formulaire.dataset && formulaire.dataset.moteur !== undefined) {
        return;
    }
    demarrerApplication();
});

/**
 * Câble la barre de réglages : pastilles de couleur, sélecteur libre et
 * curseur d'épaisseur. Les traits déjà tracés ne sont pas affectés.
 */
function brancherReglages() {
    const pastilles = document.querySelectorAll(".pastille");
    const couleurLibre = document.getElementById("couleur-libre");
    const epaisseur = document.getElementById("epaisseur-trait");

    pastilles.forEach(function (pastille) {
        const couleur = pastille.dataset.couleur;
        pastille.style.backgroundColor = couleur;

        pastille.addEventListener("click", function () {
            outil.couleur = couleur;
            if (couleurLibre) couleurLibre.value = couleur;
            marquerPastilleActive(pastilles, couleur);
            dessinerApercu();
        });
    });

    if (couleurLibre) {
        couleurLibre.addEventListener("input", function () {
            outil.couleur = couleurLibre.value;
            marquerPastilleActive(pastilles, outil.couleur);
            dessinerApercu();
        });
    }

    if (epaisseur) {
        epaisseur.value = outil.epaisseur;
        epaisseur.addEventListener("input", function () {
            outil.epaisseur = parseFloat(epaisseur.value);
            dessinerApercu();
        });
    }

    marquerPastilleActive(pastilles, outil.couleur);
    dessinerApercu();
}

function marquerPastilleActive(pastilles, couleur) {
    pastilles.forEach(function (pastille) {
        const correspond = pastille.dataset.couleur.toLowerCase() === couleur.toLowerCase();
        pastille.classList.toggle("active", correspond);
    });
}

/** Trait témoin reflétant la couleur et l'épaisseur courantes. */
function dessinerApercu() {
    const apercu = document.getElementById("apercu-trait");
    if (!apercu) return;

    const ctx = apercu.getContext("2d");
    ctx.clearRect(0, 0, apercu.width, apercu.height);
    ctx.strokeStyle = outil.couleur;
    ctx.lineWidth = outil.epaisseur;
    ctx.lineCap = "round";
    ctx.beginPath();
    ctx.moveTo(8, apercu.height / 2);
    ctx.lineTo(apercu.width - 8, apercu.height / 2);
    ctx.stroke();
}

/* ===================== Sauvegarde automatique ===================== */

const CLE_BROUILLON = "bilan-posturo-brouillon";
const DELAI_SAUVEGARDE = 1200;   // ms d'inactivité avant écriture
const PERIODE_FILET = 15000;     // ms : sauvegarde périodique de sécurité

let minuterieSauvegarde = null;

/*
 * Le brouillon (C6-T10) : aucun bilan n'en sort sans un geste qui le désigne.
 * La clé commune porte la photo d'un écran ; elle est « étrangère » quand cette
 * page ne l'a ni écrite ni restaurée. Avant d'être écrasée, une photo étrangère
 * est mise « de côté », sous une seconde clé, et la barre la propose.
 */
const CLE_DE_COTE = "bilan-posturo-brouillons-de-cote";
const DUREE_DE_COTE = 30 * 24 * 3600 * 1000;   // ms
const PERIODE_PURGE = 3600000;                 // ms
const DELAI_BOUTONS = 1000;                    // ms d'inactivité des boutons de la barre

let ecrit = null;            // le texte de la clé qui est à cet écran, ou null
let ecritContenu = null;     // ce que montrait alors l'écran, sans la date
let propose = null;          // le texte du brouillon que la barre propose
let minuterieBoutons = null;

/**
 * Identifiant stable d'un champ. Les boutons radio des tableaux n'ont pas
 * d'attribut id : on les distingue par leur couple name/value.
 */
function cleChamp(champ) {
    if (champ.id) return champ.id;
    if (champ.name) return champ.name + "#" + champ.value;
    return null;
}

function champsDuFormulaire() {
    return document.querySelectorAll(
        "#form-bilan input, #form-bilan textarea, #form-bilan select");
}

/** Photographie l'état complet du bilan : champs saisis et traits dessinés. */
function collecterBilan() {
    const valeurs = {};
    const coches = {};

    champsDuFormulaire().forEach(function (champ) {
        const cle = cleChamp(champ);
        if (!cle) return;

        if (champ.type === "checkbox" || champ.type === "radio") {
            coches[cle] = champ.checked;
        } else {
            valeurs[cle] = champ.value;
        }
    });

    return {
        version: 1,
        date: new Date().toISOString(),
        valeurs: valeurs,
        coches: coches,
        dessins: zonesDessin.map(function (zone) { return zone.traits; })
    };
}

/** Vrai si l'utilisateur a réellement saisi quelque chose. */
function bilanNonVide(bilan) {
    const texteSaisi = Object.keys(bilan.valeurs)
        .some(function (cle) { return bilan.valeurs[cle].trim() !== ""; });
    const caseCochee = Object.keys(bilan.coches)
        .some(function (cle) { return bilan.coches[cle]; });
    const traitTrace = bilan.dessins
        .some(function (traits) { return traits.length > 0; });

    return texteSaisi || caseCochee || traitTrace;
}

/** Ce qui fait un bilan, sa date mise à part. */
function contenuDe(bilan) {
    return JSON.stringify([bilan.valeurs, bilan.coches, bilan.dessins]);
}

/** La seconde clé. Illisible, elle est tenue pour vide. */
function lireDeCote() {
    const brut = localStorage.getItem(CLE_DE_COTE);
    try {
        const cote = JSON.parse(brut);
        return { surLePC: cote.surLePC, bilans: cote.bilans.filter(function (e) {
            return e && typeof e.brut === "string" && estNombreFini(e.depuis);
        }) };
    } catch (erreur) {
        return { surLePC: null, bilans: [] };
    }
}

function ecrireDeCote(cote) {
    localStorage.setItem(CLE_DE_COTE, JSON.stringify(cote));
}

/** Ne garde de côté que ce que `garder` accepte ; rien n'est écrit si tout reste. */
function filtrerDeCote(garder) {
    const cote = lireDeCote();
    const restent = cote.bilans.filter(garder);
    if (restent.length === cote.bilans.length) return;
    cote.bilans = restent;
    ecrireDeCote(cote);
}

function retirerDeCote(bruts) {
    filtrerDeCote(function (e) { return !bruts.includes(e.brut); });
}

/**
 * La SEULE écriture de la clé commune, et dans cet ordre : une photo étrangère
 * est d'abord écrite de côté (un échec laisse la clé intacte), puis la clé
 * prend `brut`, puis ce que cette page vient de remplacer quitte la liste.
 * `serre` : la place manque, ce que le PC a déjà la cède, et lui seul.
 */
function ecrireLaCle(brut, contenu, serre) {
    if (serre) filtrerDeCote(function (e) { return !e.surLePC || e.brut === brut; });
    const actuel = localStorage.getItem(CLE_BROUILLON);
    if (actuel !== null && actuel !== ecrit && actuel !== brut) {
        const relu = relireBrouillon(actuel);
        if (relu.ok && bilanNonVide(relu.bilan) && contenuDe(relu.bilan) !== contenu) {
            const cote = lireDeCote();
            const deja = !!relu.bilan.date && relu.bilan.date === cote.surLePC;
            if (!(serre && deja)) mettreDeCote(cote, actuel, contenuDe(relu.bilan), deja);
        }
    }
    localStorage.setItem(CLE_BROUILLON, brut);
    const ancien = ecrit;
    ecrit = brut;
    ecritContenu = contenu;
    retirerDeCote([ancien, brut]);
}

/**
 * Un même contenu n'occupe qu'une place : un onglet d'une version d'avant réécrit
 * le sien toutes les 15 s, date neuve, et remplirait la tablette.
 */
function mettreDeCote(cote, brut, contenu, surLePC) {
    const autres = cote.bilans.filter(function (e) {
        const relu = relireBrouillon(e.brut);
        if (e.brut !== brut && !(relu.ok && contenuDe(relu.bilan) === contenu)) return true;
        // Ce qu'on savait de cette place la suit.
        surLePC = surLePC || e.surLePC;
        if (saisieDeCote && saisieDeCote.brut === e.brut) saisieDeCote.brut = brut;
        return false;
    });
    cote.bilans = [{ brut: brut, depuis: Date.now(), surLePC: surLePC }].concat(autres);
    ecrireDeCote(cote);
}

function prendreLaCle(brut, contenu) {
    try {
        ecrireLaCle(brut, contenu, false);
    } catch (erreur) {
        ecrireLaCle(brut, contenu, true);
    }
}

/** Rend vrai si le stockage a ce que montre l'écran. */
function sauvegarder() {
    try {
        const bilan = collecterBilan();
        if (!bilanNonVide(bilan)) {
            // Un formulaire vide n'efface que ce que cette page a elle-même écrit.
            if (ecrit === null) return true;
            if (localStorage.getItem(CLE_BROUILLON) === ecrit) {
                localStorage.removeItem(CLE_BROUILLON);
            }
            retirerDeCote([ecrit]);
            ecrit = null;
        } else {
            const contenu = contenuDe(bilan);
            // Rien n'a changé depuis la dernière écriture, et elle est toujours là.
            if (ecrit !== null && contenu === ecritContenu
                    && (localStorage.getItem(CLE_BROUILLON) === ecrit
                        || lireDeCote().bilans.some(function (e) { return e.brut === ecrit; }))) {
                return true;
            }
            prendreLaCle(JSON.stringify(bilan), contenu);
        }
    } catch (erreur) {
        // Quota dépassé ou stockage désactivé : on prévient une seule fois
        console.error("Sauvegarde impossible :", erreur);
        annoncer("La sauvegarde automatique ne fonctionne pas sur cet appareil. "
               + "Exportez régulièrement.", "erreur", true);
        return false;
    }
    majBarreBrouillon();
    return true;
}

/**
 * La photo de cet écran, telle quelle, ou son contenu à toute date, sont-ils encore
 * dans la clé ou de côté ? Relu dans un formulaire qui a changé, l'écran ne vaut
 * plus aucune photo : sans le « telle quelle », deux onglets se renverraient la clé.
 */
function estGarde(contenu) {
    return [localStorage.getItem(CLE_BROUILLON)]
        .concat(lireDeCote().bilans.map(function (e) { return e.brut; }))
        .some(function (brut) {
            const relu = brut === null ? null : relireBrouillon(brut);
            return brut === ecrit || (relu !== null && relu.ok && contenuDe(relu.bilan) === contenu);
        });
}

/**
 * Deux onglets peuvent tenir la même photo, et l'un l'effacer ou la recouvrir comme
 * la sienne : celui qui la montre encore la remet. Un contenu encore gardé ne
 * demande rien, ce qui exclut aussi le va-et-vient entre deux écrans égaux.
 */
function reprendreLaCle() {
    try {
        if (ecrit === null || estGarde(ecritContenu)) return;
        // Telle quelle d'abord : elle tient dans la place libérée, même à plein.
        prendreLaCle(ecrit, ecritContenu);
    } catch (erreur) {
        console.error("Brouillon non repris :", erreur && erreur.name);
    }
    sauvegarder();
}

/** Regroupe les frappes rapprochées en une seule écriture. */
function sauvegarderBientot() {
    clearTimeout(minuterieSauvegarde);
    minuterieSauvegarde = setTimeout(sauvegarder, DELAI_SAUVEGARDE);
}

/*
 * Relecture du brouillon (C6-T3). Le brouillon EST la consultation en cours :
 * deux risques opposés, et le second est le plus grave.
 *   - un brouillon corrompu ne doit pas empêcher le formulaire de démarrer
 *     (un `null` stocké faisait lever initSauvegarde(), donc tout le
 *     démarrage, et la fiche de secours charge ce même fichier) ;
 *   - un brouillon valide ne doit JAMAIS être écarté ni altéré : tout ce que
 *     collecterBilan() écrit — par la production comme par le moteur — doit
 *     ressortir à l'identique. D'où trois motifs de rejet entier seulement, et
 *     le reste traité élément par élément, en comptant ce qu'on ignore.
 */

const MESSAGE_BROUILLON_ILLISIBLE =
    "Un brouillon illisible a été écarté : il ne pouvait pas être restauré.";
const MESSAGE_BROUILLON_SANS_CORRESPONDANCE =
    "Ce brouillon ne correspond pas à ce formulaire : rien n'a été restauré.";
const MESSAGE_RESTAURATION_ECHOUEE =
    "La restauration du brouillon a échoué : la saisie peut être incomplète.";
const MESSAGE_RESTAURATION_PARTIELLE =
    "Bilan restauré en partie : ce formulaire n'a pas toutes ses cases ou tous "
    + "ses choix. L'original reste proposé en haut de la page.";
const MESSAGE_PAS_DE_COTE =
    "Le bilan à l'écran n'a pas pu être mis de côté : rien n'a été restauré. "
    + "Exportez-le, puis touchez « Nouveau bilan ».";
const MESSAGE_PAS_RESTAURE =
    "La sauvegarde sur la tablette ne fonctionne pas : rien n'a été restauré.";
const TEXTE_BROUILLON_SANS_DATE = "Un bilan non terminé a été retrouvé.";

// Les couleurs écrites par l'application sont toujours #RRGGBB : pastilles et
// input type=color. Tout autre motif ne peut venir que d'une main extérieure.
const MOTIF_COULEUR_TRAIT = /^#[0-9a-fA-F]{6}$/;
// Bornes du curseur d'épaisseur (index.html : min=1 max=8).
const EPAISSEUR_TRAIT_MIN = 1;
const EPAISSEUR_TRAIT_MAX = 8;

/** Vrai pour un objet tel que JSON.parse en produit : ni null, ni tableau. */
function estObjetOrdinaire(valeur) {
    return Object.prototype.toString.call(valeur) === "[object Object]";
}

/** Un nombre fini : JSON.parse rend Infinity pour 1e400. */
function estNombreFini(valeur) {
    return typeof valeur === "number" && Number.isFinite(valeur);
}

/**
 * Recopie un trait en ne gardant que {points, couleur, epaisseur}. Rend null si
 * le trait est inutilisable (à écarter), sinon {trait, remplace} où `remplace`
 * dit qu'une couleur ou une épaisseur illisible a été ramenée à sa valeur par
 * défaut : mieux vaut un trait de la mauvaise couleur que pas de trait.
 *
 * Délibérément NON contrôlés : les coordonnées hors de [0, 1] (la capture du
 * pointeur livre des pointermove hors du calque) et le trait d'un seul point
 * (un appui sans déplacement). Les écarter jetterait un dessin réel.
 */
function relireTrait(trait) {
    if (!estObjetOrdinaire(trait)) return null;
    if (!Array.isArray(trait.points) || trait.points.length === 0) return null;

    const points = [];
    for (let i = 0; i < trait.points.length; i += 1) {
        const point = trait.points[i];
        if (!estObjetOrdinaire(point) || !estNombreFini(point.x) || !estNombreFini(point.y)) {
            return null;
        }
        points.push({ x: point.x, y: point.y });
    }

    const couleurLisible = typeof trait.couleur === "string"
        && MOTIF_COULEUR_TRAIT.test(trait.couleur);
    const epaisseurLisible = estNombreFini(trait.epaisseur)
        && trait.epaisseur >= EPAISSEUR_TRAIT_MIN && trait.epaisseur <= EPAISSEUR_TRAIT_MAX;

    return {
        trait: {
            points: points,
            couleur: couleurLisible ? trait.couleur : DESSIN_COULEUR,
            epaisseur: epaisseurLisible ? trait.epaisseur : DESSIN_EPAISSEUR
        },
        remplace: !(couleurLisible && epaisseurLisible)
    };
}

/**
 * Relit le texte brut d'un brouillon. Fonction pure : ni DOM, ni stockage, ni
 * zonesDessin, et elle ne lève jamais. Rend
 *   { ok: true, bilan, ecartes }  — `ecartes` : éléments ignorés ou ramenés à
 *                                    une valeur par défaut ;
 *   { ok: false, motif }          — « json », « racine » ou « version ».
 *
 * Les tables sont créées sans prototype : une clé « __proto__ » lue du
 * stockage reste une clé comme une autre et ne modifie aucun prototype. Une clé
 * inconnue du formulaire n'est pas un écart : c'est le cas normal d'un schéma
 * qui a évolué, et la restauration l'ignore en silence.
 */
function relireBrouillon(brut) {
    try {
        if (typeof brut !== "string") return { ok: false, motif: "json" };
        const racine = JSON.parse(brut);
        if (!estObjetOrdinaire(racine)) return { ok: false, motif: "racine" };
        // Strictement le nombre 1, comme collecterBilan() l'écrit depuis toujours.
        if (racine.version !== 1) return { ok: false, motif: "version" };

        let ecartes = 0;
        const lireTable = function (section, typeAttendu) {
            const table = Object.create(null);
            if (!Object.prototype.hasOwnProperty.call(racine, section)) return table;
            const source = racine[section];
            if (!estObjetOrdinaire(source)) {
                ecartes += 1;
                return table;
            }
            Object.keys(source).forEach(function (cle) {
                if (typeof source[cle] === typeAttendu) table[cle] = source[cle];
                else ecartes += 1;
            });
            return table;
        };
        const valeurs = lireTable("valeurs", "string");
        const coches = lireTable("coches", "boolean");

        // Un dessins[i] va toujours à la zone i : on garde la position.
        const dessins = [];
        if (Object.prototype.hasOwnProperty.call(racine, "dessins")) {
            if (!Array.isArray(racine.dessins)) {
                ecartes += 1;
            } else {
                racine.dessins.forEach(function (traits) {
                    const gardes = [];
                    if (!Array.isArray(traits)) {
                        ecartes += 1;
                    } else {
                        traits.forEach(function (brutTrait) {
                            const relu = relireTrait(brutTrait);
                            if (relu === null) {
                                ecartes += 1;
                                return;
                            }
                            if (relu.remplace) ecartes += 1;
                            gardes.push(relu.trait);
                        });
                    }
                    dessins.push(gardes);
                });
            }
        }

        // La date n'est jamais un motif de rejet : illisible, elle devient null.
        const dateLisible = typeof racine.date === "string"
            && !isNaN(new Date(racine.date).getTime());

        return {
            ok: true,
            ecartes: ecartes,
            bilan: {
                version: 1,
                date: dateLisible ? racine.date : null,
                valeurs: valeurs,
                coches: coches,
                dessins: dessins
            }
        };
    } catch (erreur) {
        return { ok: false, motif: "json" };
    }
}

/**
 * Remet le bilan relu dans le formulaire et rend le nombre d'éléments
 * appliqués (champs dont la clé figure au brouillon, zones qui reçoivent des
 * traits) : zéro veut dire que le brouillon ne correspond pas à ce formulaire.
 * Reste autonome, sans appel à une fonction de relecture : tests/test_grille.js
 * l'extrait seule. La protection en profondeur est hasOwnProperty (« in »
 * répondrait vrai pour « constructor ») et le try de l'appelant.
 */
function restaurerBilan(bilan) {
    let appliques = 0;

    champsDuFormulaire().forEach(function (champ) {
        const cle = cleChamp(champ);
        if (!cle) return;

        if (champ.type === "checkbox" || champ.type === "radio") {
            if (Object.prototype.hasOwnProperty.call(bilan.coches, cle)) {
                champ.checked = bilan.coches[cle];
                appliques += 1;
            }
        } else if (Object.prototype.hasOwnProperty.call(bilan.valeurs, cle)) {
            champ.value = bilan.valeurs[cle];
            // Un menu qui ne propose plus cette valeur n'affiche rien : le
            // ramener à son option vide (C1-T8). compterPlaces() l'annonce.
            if (champ.options && champ.value !== bilan.valeurs[cle]) {
                champ.value = "";
                return;
            }
            appliques += 1;
            // Rejouer l'agrandissement automatique des zones de texte
            if (champ.classList.contains("input-auto-grow")) {
                champ.style.height = "auto";
                champ.style.height = champ.scrollHeight + "px";
            }
        }
    });

    (bilan.dessins || []).forEach(function (traits, i) {
        if (zonesDessin[i]) {
            zonesDessin[i].traits = traits;
            redessiner(zonesDessin[i]);
            if (traits.length > 0) appliques += 1;
        }
    });

    return appliques;
}

function viderEcran() {
    champsDuFormulaire().forEach(function (champ) {
        if (champ.type === "checkbox" || champ.type === "radio") {
            champ.checked = false;
        } else {
            champ.value = "";
            if (champ.classList.contains("input-auto-grow")) {
                champ.style.height = "auto";
            }
        }
    });

    zonesDessin.forEach(function (zone) {
        zone.traits = [];
        redessiner(zone);
    });
}

/** « Nouveau bilan » : l'écran, et ce que cette page en a gardé. Rien d'autre. */
function effacerBilan() {
    viderEcran();
    sauvegarder();
}

/** Ce que la barre propose : la clé si elle n'est pas à cet écran, puis de côté. */
function brouillonsProposes() {
    const commun = localStorage.getItem(CLE_BROUILLON);
    const cote = lireDeCote();
    const liste = cote.bilans.filter(function (e) { return e.brut !== commun; });
    if (commun !== null && commun !== ecrit) liste.unshift({ brut: commun });
    return liste.map(function (e) {
        const relu = relireBrouillon(e.brut);
        if (!relu.ok || !bilanNonVide(relu.bilan)) return null;
        const date = relu.bilan.date;
        return { brut: e.brut, date: date, depuis: e.depuis,
                 surLePC: e.surLePC || (!!date && date === cote.surLePC) };
    }).filter(Boolean);
}

function texteDuBrouillon(brouillon, derriere) {
    let texte = TEXTE_BROUILLON_SANS_DATE;
    if (brouillon.date !== null) {
        const date = new Date(brouillon.date);
        const quand = " du " + date.toLocaleDateString("fr-FR")
            + " à " + date.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
        texte = brouillon.surLePC
            ? "Un bilan" + quand + " a été retrouvé. Il a déjà été déposé sur le PC."
            : "Un bilan non terminé" + quand + " a été retrouvé.";
    }
    // Seule la mise de côté a une durée : la clé commune n'en a pas.
    if (brouillon.depuis !== undefined && !brouillon.surLePC) {
        texte += " Il sera effacé le "
            + new Date(brouillon.depuis + DUREE_DE_COTE).toLocaleDateString("fr-FR") + ".";
    }
    if (derriere) {
        texte += derriere === 1 ? " Un autre attend ensuite."
            : " " + derriere + " autres attendent ensuite.";
    }
    return texte;
}

/** Un bouton inactif doit se voir : ceux-ci ont leurs couleurs, rien ne le montrait. */
function activerBouton(id, actif) {
    const bouton = document.getElementById(id);
    if (!bouton) return;
    bouton.disabled = !actif;
    bouton.style.opacity = actif ? "" : "0.5";
}

/** Inertes le temps d'un export ; et une seconde quand le bilan montré change. */
function majBoutonsBrouillon() {
    activerBouton("btn-restaurer", !exportEnCours && minuterieBoutons === null);
    activerBouton("btn-abandonner", minuterieBoutons === null);
    activerBouton("btn-nouveau", !exportEnCours);
}

/** Un autre bilan prend la place : un double toucher ne doit pas l'atteindre. */
function suspendreBoutons() {
    clearTimeout(minuterieBoutons);
    minuterieBoutons = setTimeout(function () {
        minuterieBoutons = null;
        majBoutonsBrouillon();
    }, DELAI_BOUTONS);
    majBoutonsBrouillon();
}

function majBarreBrouillon() {
    try {
        const barre = document.getElementById("barre-brouillon");
        const texte = document.getElementById("texte-brouillon");
        if (!barre || !texte) return;

        const liste = brouillonsProposes();
        const premier = liste.length ? liste[0].brut : null;
        if (propose !== null && premier !== null && premier !== propose) suspendreBoutons();
        propose = premier;
        if (premier !== null) texte.textContent = texteDuBrouillon(liste[0], liste.length - 1);
        barre.hidden = premier === null;
    } catch (erreur) {
        console.error("Brouillon non proposé :", erreur && erreur.name);
    }
}

/** Les éléments saisis d'un brouillon, et ceux qui n'ont pas de place dans la page. */
function compterPlaces(bilan) {
    const places = new Set(Array.from(champsDuFormulaire()).filter(function (champ) {
        // Un menu n'a de place que pour une valeur qu'il propose (C1-T8).
        return !champ.options || Array.from(champ.options).some(function (option) {
            return option.value === bilan.valeurs[cleChamp(champ)];
        });
    }).map(function (champ) {
        return (champ.type === "checkbox" || champ.type === "radio" ? "coche " : "texte ")
            + cleChamp(champ);
    }));
    const saisis = Object.keys(bilan.valeurs)
        .filter(function (cle) { return bilan.valeurs[cle].trim() !== ""; })
        .map(function (cle) { return "texte " + cle; })
        .concat(Object.keys(bilan.coches)
            .filter(function (cle) { return bilan.coches[cle]; })
            .map(function (cle) { return "coche " + cle; }));
    let total = saisis.length;
    let sans = saisis.filter(function (e) { return !places.has(e); }).length;
    bilan.dessins.forEach(function (traits, i) {
        if (!traits.length) return;
        total += 1;
        if (!zonesDessin[i]) sans += 1;
    });
    return { saisis: total, sans: sans };
}

/**
 * « Restaurer » échange : l'écran est mis de côté AVANT de changer, puis vidé,
 * pour qu'aucun champ ne garde la valeur d'un autre patient.
 */
function restaurerPropose() {
    const brut = propose;
    if (brut === null) return;
    const relu = relireBrouillon(brut);
    const places = compterPlaces(relu.bilan);
    if (places.sans === places.saisis) {
        annoncer(MESSAGE_BROUILLON_SANS_CORRESPONDANCE, "erreur", true);
        return;
    }
    const occupe = bilanNonVide(collecterBilan());
    // Sur une fiche vide, il n'y a rien à exporter : ne pas le demander.
    const refus = occupe ? MESSAGE_PAS_DE_COTE : MESSAGE_PAS_RESTAURE;
    if (!sauvegarder()) {
        annoncer(refus, "erreur", true);
        return;
    }
    const photoEcran = ecrit;
    const contenuEcran = ecritContenu;
    const contenu = contenuDe(relu.bilan);
    try {
        ecrit = null;          // la photo de l'écran devient étrangère : elle part de côté
        prendreLaCle(brut, contenu);
    } catch (erreur) {
        ecrit = photoEcran;
        ecritContenu = contenuEcran;
        console.error("Mise de côté impossible :", erreur && erreur.name);
        annoncer(refus, "erreur", true);
        return;
    }

    // La saisie que seul l'écran gardait sûrement suit sa photo, et en revient.
    const revient = saisieDeCote && saisieDeCote.brut === brut ? saisieDeCote.cle : null;
    if (revient) saisieDeCote = null;
    if (photoEcran !== null && photoEcran !== brut && contenuEcran !== contenu) {
        if (saisieSeule) saisieDeCote = { cle: saisieSeule, brut: photoEcran };
        saisieSeule = null;
    }
    if (revient) saisieSeule = revient;

    let interrompue = false;
    // Seconde barrière : relireBrouillon garantit la forme, mais une
    // restauration à moitié sans un mot est ce qu'il faut éviter.
    try {
        viderEcran();
        restaurerBilan(relu.bilan);
        ecritContenu = contenuDe(collecterBilan());
    } catch (erreur) {
        interrompue = true;
        console.error("Restauration interrompue :", erreur && erreur.name);
    }
    // Incomplet, l'écran ne vaut pas l'original : celui-ci redevient étranger.
    if (interrompue || places.sans) {
        ecrit = null;
        sauvegarder();
        // Restauré une seconde fois : la photo d'avant ne dit rien de plus que la clé.
        if (ecrit !== null && ecritContenu === contenuEcran) {
            retirerDeCote([photoEcran]);
            if (saisieDeCote && saisieDeCote.brut === photoEcran) {
                saisieSeule = saisieDeCote.cle;
                saisieDeCote = null;
            }
        }
    }
    majBarreAttente();
    majBarreBrouillon();

    if (interrompue) {
        annoncer(MESSAGE_RESTAURATION_ECHOUEE, "erreur", true);
        return;
    }
    let texte = "Bilan restauré.";
    if (places.sans) {
        texte = MESSAGE_RESTAURATION_PARTIELLE;
    } else if (relu.ecartes === 1) {
        texte = "Bilan restauré, sauf 1 élément illisible, ignoré.";
    } else if (relu.ecartes > 1) {
        texte = "Bilan restauré, sauf " + relu.ecartes + " éléments illisibles, ignorés.";
    }
    const erreur = places.sans > 0 || relu.ecartes > 0;
    // Partielle, c'est l'original qui revient devant : la promesse serait fausse.
    if (occupe && !places.sans) {
        texte += " Celui qui était à l'écran est gardé : touchez « Restaurer » pour y revenir.";
    }
    annoncer(texte, erreur ? "erreur" : "succes", erreur);
}

/** « Ignorer » retire le brouillon montré, et lui seul. */
function ignorerPropose() {
    const brut = propose;
    if (brut === null) return;
    const saisie = !!saisieDeCote && saisieDeCote.brut === brut;
    if (saisie && !confirm(SAISIE_PERDUE + "Ignorer ce bilan ?")) return;
    try {
        if (localStorage.getItem(CLE_BROUILLON) === brut) {
            localStorage.removeItem(CLE_BROUILLON);
        }
        retirerDeCote([brut]);
    } catch (erreur) {
        console.error("Brouillon non retiré :", erreur && erreur.name);
    }
    if (saisie) {
        saisieDeCote = null;
        majBarreAttente();
    }
    majBarreBrouillon();
}

/** Le PC a accusé réception de ce que montre `photo` : sa date est notée. */
function noterSurLePC(photo) {
    try {
        const date = JSON.parse(photo).date;
        const cote = lireDeCote();
        cote.surLePC = date;
        cote.bilans.forEach(function (e) {
            const relu = relireBrouillon(e.brut);
            if (relu.ok && relu.bilan.date === date) e.surLePC = true;
        });
        ecrireDeCote(cote);
    } catch (erreur) {
        console.error("Dépôt non noté sur le brouillon :", erreur && erreur.name);
    }
}

/** 30 jours après sa mise de côté ; à l'ouverture, aussi ce que le PC a déjà. */
function purgerDeCote(ouverture) {
    try {
        filtrerDeCote(function (e) {
            // Horloge reculée : la différence est négative, on garde.
            return Date.now() - e.depuis < DUREE_DE_COTE && !(ouverture && e.surLePC);
        });
    } catch (erreur) {
        console.error("Purge des brouillons impossible :", erreur && erreur.name);
    }
}

/**
 * Le brouillon n'est jamais restauré automatiquement : un bilan appartient à
 * un patient, et rouvrir la page pour le patient suivant ne doit surtout pas
 * réafficher le dossier précédent. On propose, l'utilisateur tranche.
 */
function proposerBrouillon() {
    // Rien ne remonte d'ici jusqu'à demarrerApplication() : un brouillon, même
    // empoisonné, ne doit jamais priver la praticienne de la sauvegarde
    // automatique ni du bouton « Nouveau bilan ». La console ne reçoit qu'un
    // motif ou un nom d'exception, jamais un contenu de brouillon.
    try {
        purgerDeCote(true);
        const brut = localStorage.getItem(CLE_BROUILLON);
        if (brut) {
            const relu = relireBrouillon(brut);
            // Rejet entier, ou brouillon sans rien de saisi : il n'y a rien à
            // proposer. On prévient seulement si quelque chose a été perdu.
            if (!relu.ok || !bilanNonVide(relu.bilan)) {
                localStorage.removeItem(CLE_BROUILLON);
                if (!relu.ok || relu.ecartes > 0) {
                    console.error("Brouillon écarté :", relu.ok ? "vide" : relu.motif);
                    annoncer(MESSAGE_BROUILLON_ILLISIBLE, "erreur", true);
                }
            }
        }
    } catch (erreur) {
        console.error("Brouillon non proposé :", erreur && erreur.name);
    }
    majBarreBrouillon();
}

function initSauvegarde() {
    proposerBrouillon();

    // Un seul écouteur pour tout le formulaire (délégation) : fonctionne aussi
    // pour les champs ajoutés plus tard
    const formulaire = document.getElementById("form-bilan");
    if (formulaire) {
        formulaire.addEventListener("input", sauvegarderBientot);
        formulaire.addEventListener("change", sauvegarderBientot);
    }

    // Filet de sécurité : une saisie qui n'a émis aucun évènement est écrite quand même.
    setInterval(sauvegarder, PERIODE_FILET);
    // Un autre onglet a vidé ou recouvert la clé, sans rien mettre de côté.
    window.addEventListener("storage", function (ecriture) {
        if (ecriture.key === CLE_BROUILLON) reprendreLaCle();
    });
    setInterval(function () {
        purgerDeCote(false);
        majBarreBrouillon();
    }, PERIODE_PURGE);

    const restaurer = document.getElementById("btn-restaurer");
    if (restaurer) restaurer.addEventListener("click", restaurerPropose);
    const ignorer = document.getElementById("btn-abandonner");
    if (ignorer) ignorer.addEventListener("click", ignorerPropose);

    const nouveau = document.getElementById("btn-nouveau");
    if (nouveau) {
        nouveau.addEventListener("click", function () {
            if (confirm(avertissementSaisie()
                    + "Effacer le bilan en cours et repartir d'une fiche vierge ?")) {
                effacerBilan();
                libererSaisie();
                annoncer("Nouvelle fiche vierge.", "succes");
            }
        });
    }
}

/* ===================== Messages à l'utilisateur ===================== */

/**
 * Remplace les alert() : un bandeau intégré à la page, qui ne bloque pas
 * l'interface et n'oblige pas à cliquer pour continuer.
 */
function annoncer(message, type, persistant, attente) {
    const zone = document.getElementById("zone-messages");
    if (!zone) {
        console.log(message);
        return;
    }

    zone.textContent = message;
    zone.className = "message " + (type || "info");
    zone.hidden = false;

    // Ce que le message dit attendre, un bilan ({ id }) ou toute la file : la fin
    // d'une tournée le remplacera. Tout autre message l'efface.
    annoncer.attente = attente || null;
    annoncer.tenu = false;
    refermerListe();

    // La minuterie du message précédent ne doit pas masquer celui-ci.
    clearTimeout(annoncer.minuterie);
    if (!persistant) {
        annoncer.minuterie = setTimeout(function () { zone.hidden = true; }, 6000);
    }
}

/* ============ Enregistrement dans un dossier de la tablette ============ */

/*
 * Une page web ne choisit pas librement où écrire sur l'appareil : le
 * navigateur impose son dossier de téléchargement. La seule exception est
 * l'API File System Access, qui permet à l'utilisateur de désigner un dossier
 * une fois pour toutes ; la page peut ensuite y écrire directement.
 *
 * Deux conditions : un navigateur Chromium (Chrome, Edge) — Safari sur iPad
 * ne l'implémente pas — et une page servie en HTTPS. Quand l'une manque, on
 * retombe sur le téléchargement classique, et c'est le dossier configuré dans
 * les réglages du navigateur qui décide.
 */

const BASE_REGLAGES = "bilan-posturo";
const MAGASIN_REGLAGES = "reglages";
const MAGASIN_FILE = "file-depots";
const CLE_DOSSIER = "dossier-bilans";
const VERSION_BASE = 2;

function dossierDisponible() {
    return typeof window.showDirectoryPicker === "function" && window.isSecureContext;
}

/**
 * Un handle de dossier ne tient pas dans localStorage : il faut IndexedDB.
 * La même base héberge la file d'attente des dépôts, qui a besoin de stocker
 * des Blob — hors de portée de localStorage également.
 */
function ouvrirBase() {
    return new Promise(function (resoudre, rejeter) {
        const requete = indexedDB.open(BASE_REGLAGES, VERSION_BASE);
        requete.onupgradeneeded = function () {
            // Les tablettes déjà en service portent une base en version 1 :
            // chaque magasin est créé seulement s'il manque.
            const base = requete.result;
            if (!base.objectStoreNames.contains(MAGASIN_REGLAGES)) {
                base.createObjectStore(MAGASIN_REGLAGES);
            }
            if (!base.objectStoreNames.contains(MAGASIN_FILE)) {
                base.createObjectStore(MAGASIN_FILE,
                                       { keyPath: "id", autoIncrement: true });
            }
        };
        requete.onsuccess = function () { resoudre(requete.result); };
        requete.onerror = function () { rejeter(requete.error); };
    });
}

function lireReglage(cle) {
    return ouvrirBase().then(function (base) {
        return new Promise(function (resoudre, rejeter) {
            const requete = base.transaction(MAGASIN_REGLAGES, "readonly")
                                .objectStore(MAGASIN_REGLAGES).get(cle);
            requete.onsuccess = function () { resoudre(requete.result || null); };
            requete.onerror = function () { rejeter(requete.error); };
        });
    });
}

function ecrireReglage(cle, valeur) {
    return ouvrirBase().then(function (base) {
        return new Promise(function (resoudre, rejeter) {
            const requete = base.transaction(MAGASIN_REGLAGES, "readwrite")
                                .objectStore(MAGASIN_REGLAGES).put(valeur, cle);
            requete.onsuccess = function () { resoudre(); };
            requete.onerror = function () { rejeter(requete.error); };
        });
    });
}

/**
 * Demande à l'utilisateur de désigner le dossier. Doit être appelé depuis un
 * clic : le navigateur refuse d'ouvrir le sélecteur sans geste explicite.
 */
async function choisirDossierBilans() {
    if (!dossierDisponible()) {
        annoncer("Ce navigateur ne permet pas de choisir le dossier. "
               + "Réglez le dossier de téléchargement dans ses paramètres.",
                 "avertissement", true);
        return;
    }

    try {
        const dossier = await window.showDirectoryPicker({ mode: "readwrite" });
        await ecrireReglage(CLE_DOSSIER, dossier);
        majEtiquetteDossier(dossier.name);
        annoncer("Les bilans seront enregistrés dans le dossier « "
               + dossier.name + " ».", "succes");
    } catch (erreur) {
        if (erreur.name !== "AbortError") {   // AbortError = simple annulation
            console.error("Choix du dossier impossible :", erreur);
            annoncer("Le dossier n'a pas pu être enregistré.", "erreur");
        }
    }
}

/** Handle mémorisé, s'il est toujours utilisable sans redemander l'accord. */
async function dossierMemorise() {
    if (!dossierDisponible()) return null;

    try {
        const dossier = await lireReglage(CLE_DOSSIER);
        if (!dossier) return null;

        // L'autorisation peut avoir été révoquée depuis le dernier usage
        const etat = await dossier.queryPermission({ mode: "readwrite" });
        return etat === "granted" ? dossier : null;
    } catch (erreur) {
        return null;
    }
}

/**
 * Le premier nom que rien ne porte dans le dossier : aucun bilan n'y en écrase
 * un autre. Une réponse douteuse lève, et l'on télécharge : Chrome numérote.
 */
async function nomLibre(dossier, nomFichier) {
    for (let rang = 1; rang <= 99; rang += 1) {
        const nom = rang === 1 ? nomFichier : nomFichier.replace(/\.pdf$/, "-" + rang + ".pdf");
        try {
            await dossier.getFileHandle(nom);
        } catch (erreur) {
            if (erreur.name === "NotFoundError") return nom;
            if (erreur.name !== "TypeMismatchError") throw erreur;
        }
    }
    throw new Error("aucun nom libre dans le dossier");
}

/**
 * L'écriture a échoué : le fichier que cet export vient de créer, resté vide,
 * passerait pour le bilan. Rempli entre-temps par un autre, on n'y touche pas.
 */
async function retirerVide(dossier, nom, fichier, flux) {
    try {
        if (flux) await flux.abort().catch(function () {});
        if ((await fichier.getFile()).size === 0) await dossier.removeEntry(nom);
    } catch (erreur) {
        console.error("Fichier vide non retiré :", erreur && erreur.name);
    }
}

/**
 * Écrit le PDF sur la tablette : dans le dossier choisi si possible, sinon
 * par un téléchargement classique.
 */
async function enregistrerSurTablette(pdf, nomFichier) {
    const dossier = await dossierMemorise();

    if (dossier) {
        let nom = null;
        let fichier = null;
        let flux = null;
        try {
            nom = await nomLibre(dossier, nomFichier);
            fichier = await dossier.getFileHandle(nom, { create: true });
            flux = await fichier.createWritable();
            await flux.write(pdf.output("blob"));
            await flux.close();
            return { ok: true, dossier: dossier.name, nom: nom };
        } catch (erreur) {
            // Dossier supprimé, déplacé, ou support plein : on ne perd pas
            // le bilan pour autant
            console.error("Écriture dans le dossier impossible :", erreur);
            if (fichier) await retirerVide(dossier, nom, fichier, flux);
        }
    }

    pdf.save(nomFichier);
    return { ok: true, dossier: null };
}

function majEtiquetteDossier(nom) {
    const bouton = document.getElementById("btn-dossier");
    if (!bouton) return;
    bouton.textContent = nom ? "Dossier : " + nom : "Choisir le dossier…";
}

async function initDossierBilans() {
    const bouton = document.getElementById("btn-dossier");
    if (!bouton) return;

    if (!dossierDisponible()) {
        bouton.hidden = true;   // inutile d'afficher une option indisponible
        return;
    }

    bouton.addEventListener("click", choisirDossierBilans);

    const dossier = await dossierMemorise();
    majEtiquetteDossier(dossier ? dossier.name : null);
}
