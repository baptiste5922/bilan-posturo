/*
 * Tests de la relecture du brouillon (contrat C6-T3).
 *
 * Le brouillon de `localStorage` est la consultation en cours : il est relu
 * par relireBrouillon() (formulaire/script.js), qui rend une copie dont chaque
 * valeur a la forme attendue, ou un refus motivé. Deux risques opposés :
 *
 *   - un brouillon corrompu fige le formulaire (un brouillon valant `null`
 *     faisait lever initSauvegarde(), donc tout le démarrage) ;
 *   - une validation trop stricte jette un bilan en cours, ce qui est pire.
 *
 * D'où des oracles tirés du code de production lui-même : T2 fabrique un
 * brouillon avec le collecterBilan() du commit `d43350a` (ce que la
 * praticienne écrit réellement), et exige qu'il soit relu SANS écart, y
 * compris pour les cas limites légitimes (trait d'un seul point, trait sortant
 * du calque, couleur en minuscules, épaisseurs extrêmes). Les mutations M6 à M8
 * du contrat éprouvent cette tolérance autant que les autres, la sévérité.
 *
 * Même outillage que tests/test_nommage.js : un contexte vm chargé avec le
 * script.js COMPLET, document et localStorage simulés à la main.
 *
 *     node tests/test_brouillon.js
 */

const fs = require("fs"), vm = require("vm"), assert = require("assert");
const path = require("path");
const { execFileSync } = require("child_process");
const { faireIndexedDB } = require("./outils/faux_indexeddb.js");

const RACINE = path.join(__dirname, "..");
const SCRIPT = path.join(RACINE, "formulaire", "script.js");
const REFERENCE_JSON = path.join(RACINE, "docs", "references-visuelles", "bilan-reference.json");

// Le commit de la production, par son SHA complet et non par l'étiquette (qui
// bouge à chaque installation). Il s'AJOUTE aux références, il ne se remplace
// pas : un brouillon commencé sur d43350a doit toujours se rouvrir.
const REFERENCE_PRODUCTION = "d43350a0cf20fef5672eadc7bcb6f67e156dc977";

const CLE = "bilan-posturo-brouillon";
const CLE_COTE = "bilan-posturo-brouillons-de-cote";
const COULEUR_PAR_DEFAUT = "#B03A2E";
const EPAISSEUR_PAR_DEFAUT = 2.5;

const MESSAGE_ILLISIBLE = "Un brouillon illisible a été écarté : il ne pouvait pas être restauré.";
const MESSAGE_SANS_CORRESPONDANCE = "Ce brouillon ne correspond pas à ce formulaire : rien n'a été restauré.";
const MESSAGE_ECHEC = "La restauration du brouillon a échoué : la saisie peut être incomplète.";
const TEXTE_SANS_DATE = "Un bilan non terminé a été retrouvé.";

/* ================================= Outillage ================================= */

const SOURCE = fs.readFileSync(SCRIPT, "utf8");

// Chaque mutation défait une promesse du contrat C6-T10 dans la source chargée en
// mémoire, jamais sur le disque : la suite doit alors rougir sur le cas annoncé.
const MUTATIONS = {
    G1: { attendu: "B1, B12", quoi: "rien n'est mis de côté",
          avant: "if (relu.ok && bilanNonVide(relu.bilan) && contenuDe(relu.bilan) !== contenu) {",
          apres: "if (false) {" },
    G2: { attendu: "B2", quoi: "« Ignorer » efface la clé sans la comparer",
          avant: "if (localStorage.getItem(CLE_BROUILLON) === brut) {", apres: "if (true) {" },
    G3: { attendu: "B7", quoi: "écran vide : la clé est effacée sans la comparer",
          avant: "if (localStorage.getItem(CLE_BROUILLON) === ecrit) {", apres: "if (true) {" },
    G4: { attendu: "B3", quoi: "« Restaurer » ne rend pas la photo de l'écran étrangère",
          avant: "ecrit = null;          //", apres: "//" },
    G5: { attendu: "B4", quoi: "une clé commune vide compte comme une place",
          avant: ".filter(function (cle) { return bilan.valeurs[cle].trim() !== \"\"; })",
          apres: ".filter(function () { return true; })" },
    G6: { attendu: "B6", quoi: "« Nouveau bilan » efface la clé d'office",
          avant: "viderEcran();\n    sauvegarder();\n}",
          apres: "viderEcran();\n    sauvegarder();\n    localStorage.removeItem(CLE_BROUILLON);\n}" },
    G7: { attendu: "B10", quoi: "aucune purge",
          avant: "return Date.now() - e.depuis < DUREE_DE_COTE && !(ouverture && e.surLePC);",
          apres: "return true;" },
    G8: { attendu: "B9", quoi: "tout bilan est noté sur le PC, déposé ou non",
          avant: "if (sort.etat === \"depose\" && photo)", apres: "if (photo)" },
    G9: { attendu: "B13", quoi: "l'écran n'est pas vidé avant de restaurer",
          avant: "viderEcran();\n        restaurerBilan(relu.bilan);",
          apres: "restaurerBilan(relu.bilan);" },
    // Après l'audit et la revue.
    R1: { attendu: "B20", quoi: "« Restaurer » reste actif pendant l'export",
          avant: "!exportEnCours && minuterieBoutons === null", apres: "minuterieBoutons === null" },
    R2: { attendu: "B25", quoi: "une photo déjà de côté n'est pas marquée au dépôt",
          avant: "if (relu.ok && relu.bilan.date === date) e.surLePC = true;", apres: "" },
    R3: { attendu: "B9", quoi: "la barre oublie la marque au second export",
          avant: "surLePC: e.surLePC || (", apres: "surLePC: (" },
    R4: { attendu: "B9", quoi: "la purge horaire efface le déposé page ouverte",
          avant: "purgerDeCote(false);", apres: "purgerDeCote(true);" },
    R7: { attendu: "B21", quoi: "un même contenu s'empile de côté",
          avant: "&& !(relu.ok && contenuDe(relu.bilan) === contenu)) return true;",
          apres: ") return true;" },
    R8: { attendu: "B23", quoi: "à plein, le déposé ne cède pas sa place",
          avant: "ecrireLaCle(brut, contenu, true);", apres: "throw erreur;" },
    R9: { attendu: "B22", quoi: "la restauration partielle répétée s'empile",
          avant: "retirerDeCote([photoEcran]);", apres: "" },
    R10: { attendu: "B8", quoi: "écran vide : le message demande d'exporter",
          avant: "occupe ? MESSAGE_PAS_DE_COTE : MESSAGE_PAS_RESTAURE", apres: "MESSAGE_PAS_DE_COTE" },
    R11: { attendu: "B24", quoi: "personne n'écoute les autres onglets",
          avant: "if (ecriture.key === CLE_BROUILLON) reprendreLaCle();", apres: "" },
    R12: { attendu: "B24b", quoi: "deux écrans égaux se renvoient la clé",
          avant: "|| estGarde(ecritContenu)", apres: "" },
    R13: { attendu: "B25", quoi: "le départ par la file n'est pas noté",
          avant: "if (photo) photosExportees.set(cle, photo);", apres: "" },
    // C1-T8 : un menu n'accepte pas toute valeur.
    L1: { attendu: "B29", quoi: "un choix disparu du menu compte comme restauré",
          avant: "return !champ.options || Array.from(", apres: "return true || Array.from(" },
    L2: { attendu: "B29", quoi: "le menu reste sans aucune option choisie",
          avant: "if (champ.options && champ.value !== bilan.valeurs[cle]) {", apres: "if (false) {" },
    // Après le second audit.
    R16: { attendu: "B26", quoi: "la photo restaurée ne compte que par son contenu relu",
          avant: "return brut === ecrit || (", apres: "return (" },
    R17: { attendu: "B27, B28", quoi: "la fonction des boutons du stylet est redéclarée",
          avant: "function activerBouton(id, actif) {",
          apres: "function majBoutons() {}\nfunction activerBouton(id, actif) {" }
};

/** La source à éprouver : celle du dépôt, ou mutée par `--mutation`. */
function lireSource() {
    const [option, nom] = process.argv.slice(2);
    if (option === undefined) return SOURCE;
    const mutation = MUTATIONS[nom];
    if (option !== "--mutation" || !mutation) {
        console.log("Usage : node tests/test_brouillon.js [--mutation "
                  + Object.keys(MUTATIONS).join("|") + "]");
        process.exit(2);
    }
    const morceaux = SOURCE.split(mutation.avant);
    if (morceaux.length !== 2) {
        console.log("Mutation inapplicable : le motif figure " + (morceaux.length - 1) + " fois.");
        process.exit(2);
    }
    console.log("MUTATION " + nom + " : " + mutation.quoi + " (doit rougir : "
              + mutation.attendu + ")");
    return morceaux.join(mutation.apres);
}

const SOURCE_EPROUVEE = lireSource();
const SCRIPT_COMPILE = new vm.Script(SOURCE_EPROUVEE);

const resultats = [];

function cas(nom, corps) {
    try {
        corps();
        resultats.push({ nom: nom, ok: true });
        console.log("ok     " + nom);
    } catch (erreur) {
        resultats.push({ nom: nom, ok: false });
        console.log("ECHEC  " + nom + "\n         " + String(erreur && erreur.message).split("\n").join("\n         "));
    }
}

// Les cas qui attendent un export se jouent après les autres, un à un.
const differes = [];
function casAsync(nom, corps) {
    differes.push({ nom: nom, corps: corps });
}

function rouge(nom, erreur) {
    resultats.push({ nom: nom, ok: false });
    console.log("ECHEC  " + nom + "\n         "
        + String(erreur && erreur.message).split("\n").join("\n         "));
}

/**
 * Un champ du formulaire, double écrit à la main. `radio#...` : un bouton radio
 * d'un tableau n'a pas d'id, il se reconnaît à son couple name/value.
 */
function champ(type, id, extra) {
    return Object.assign({
        id: id || "", name: "", type: type, value: "", checked: false,
        style: {}, classList: { contains: () => false }
    }, extra || {});
}

function zoneDouble() {
    const vus = [];
    const ctx = {
        beginPath() {}, moveTo() {}, lineTo() {}, stroke() {}, arc() {}, fill() {},
        set strokeStyle(v) { vus.push(v); }, get strokeStyle() { return vus[vus.length - 1]; },
        set fillStyle(v) {}, set lineWidth(v) {}, set lineCap(v) {}, set lineJoin(v) {}
    };
    return {
        image: { getBoundingClientRect: () => ({ width: 100, height: 100 }) },
        calque: { style: {}, width: 0, height: 0, getContext: () => ctx },
        traits: [], encours: null, boutons: [], couleursVues: vus
    };
}

/**
 * Le `localStorage` d'une tablette : une vraie table, que ses onglets partagent,
 * et son horloge. `contenu` est la clé commune du brouillon, seule comptée dans
 * `ecritures` et `retraits`. `plein` borne la taille : tout ce qui la ferait
 * croître au-delà est refusé, comme un quota.
 */
function faireStockage(brouillon) {
    const stockage = {
        valeurs: new Map(), retraits: 0, ecritures: 0, plein: null,
        temps: Date.parse("2030-01-15T10:00:00.000Z"),
        base: faireIndexedDB(),
        onglets: [],
        recus: [],          // le corps de chaque PDF que le PC a accepté
        /** L'évènement `storage` des autres onglets : en boîte jusqu'à `recevoir()`. */
        prevenir(source, cle, valeur) {
            stockage.onglets.forEach(function (onglet) {
                if (onglet !== source) onglet.boite.push({ key: cle, newValue: valeur });
            });
        },
        get contenu() { return stockage.valeurs.has(CLE) ? stockage.valeurs.get(CLE) : null; },
        set contenu(valeur) {
            if (valeur === null) stockage.valeurs.delete(CLE);
            else stockage.valeurs.set(CLE, valeur);
        },
        taille() {
            let total = 0;
            stockage.valeurs.forEach(function (valeur) { total += valeur.length; });
            return total;
        }
    };
    if (brouillon !== undefined) stockage.contenu = brouillon;
    return stockage;
}

/**
 * Contexte vm chargé avec script.js. Options :
 *   brouillon  — ce que getItem rend pour CLE_BROUILLON (chaîne ou null) ;
 *   cote       — le texte de la seconde clé ;
 *   stockage   — celui d'un autre onglet de la même tablette, ou d'avant un
 *                rechargement ;
 *   source     — un script.js muté, pour le témoin du tirage ;
 *   champs     — les champs que querySelectorAll rend pour #form-bilan ;
 *   zones      — nombre de zones de dessin ;
 *   getItemLeve — getItem lève (stockage désactivé) ;
 *   horloge    — setTimeout, clearTimeout et setInterval deviennent des doubles
 *                dont le temps n'avance que par env.avancer(ms) (C6-T9) ;
 *   sansBarre  — getElementById rend null pour « barre-brouillon » (une page
 *                sans la barre de proposition).
 * Date et JSON ne sont PAS passés : ce sont ceux du contexte, comme au
 * navigateur, pour qu'un test ne dépende pas des prototypes de l'hôte.
 */
function charger(options) {
    options = options || {};
    const elements = {};
    const element = (id) => (elements[id] = elements[id] || {
        id, value: "", hidden: true, textContent: "", className: "", disabled: false, complete: true,
        style: {}, classList: { contains: () => false },
        ecouteurs: {},
        addEventListener(type, f) { this.ecouteurs[type] = f; },
        appendChild(enfant) { this.textContent += enfant.textContent || ""; },
        getBoundingClientRect: () => ({ top: 0, bottom: 100, left: 0, right: 100, width: 100, height: 100 }),
        querySelectorAll(selecteur) { return selecteur === ".bloc" ? [this] : []; }
    });
    const stockage = options.stockage || faireStockage(options.brouillon);
    if (options.cote !== undefined) stockage.valeurs.set(CLE_COTE, options.cote);
    const canvas = () => ({
        width: 100, height: 100,
        getContext: () => ({ fillStyle: "", fillRect() {}, drawImage() {},
            getImageData: () => ({ data: [255, 255, 255, 255] }) }),
        toDataURL: () => "data:image/jpeg;base64,"
    });
    const onglet = { ecouteurs: [], boite: [] };
    stockage.onglets.push(onglet);
    // Le PC : /depot accepte, sauf si `pc.eteint` ; `pc.retenue` retarde son accusé.
    const pc = { eteint: false };
    const reponse = (corps) => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(corps) });
    const fetch_ = (url, requete) => {
        if (pc.eteint || url === "/licence") return Promise.reject(new TypeError("Failed to fetch"));
        if (url === "/cabinet") return reponse({ praticien: "Praticien fictif" });
        if (url === "/depot" && pc.retenue) {
            return pc.retenue.then(() => reponse({ ok: true, fichier: "Bilan.pdf" }));
        }
        if (url === "/depot") stockage.recus.push(String(requete.body));
        return reponse({ ok: true, fichier: "Bilan.pdf" });
    };
    const console_ = { appels: [] };
    ["log", "error", "warn", "info"].forEach(function (niveau) {
        console_[niveau] = function () {
            console_.appels.push({ niveau: niveau, args: Array.prototype.slice.call(arguments) });
        };
    });
    const champs = options.champs || [];
    const horloge = options.horloge ? horlogeSimulee() : null;
    const contexte = {
        console: console_,
        setTimeout: horloge ? horloge.setTimeout : setTimeout,
        clearTimeout: horloge ? horloge.clearTimeout : clearTimeout,
        // Sans horloge, le filet ne tourne jamais : les cas qui le jouent la demandent.
        setInterval: horloge ? horloge.setInterval : () => 0,
        AbortController: class { constructor() { this.signal = {}; } abort() {} },
        fetch: fetch_,
        indexedDB: stockage.base,
        getComputedStyle: () => ({ getPropertyValue: () => "#FFFFFF", backgroundColor: "#FFFFFF" }),
        html2canvas: () => Promise.resolve(canvas()),
        btoa: (s) => Buffer.from(s, "binary").toString("base64"),
        unescape, encodeURIComponent,
        document: {
            addEventListener() {},
            getElementById: (id) => (options.sansBarre && id === "barre-brouillon" ? null : element(id)),
            querySelectorAll: () => champs, querySelector: () => null,
            createElement: (nom) => (nom === "canvas" ? canvas() : element("cree-" + nom)),
            documentElement: {}, body: {}
        },
        window: {
            addEventListener(type, f) { if (type === "storage") onglet.ecouteurs.push(f); },
            jspdf: { jsPDF: function () {
                return {
                    addPage() {}, setFillColor() {}, rect() {}, addImage() {}, setFontSize() {},
                    setTextColor() {}, text() {}, output: () => "%PDF-" + (pc.marque || ""), save() {}
                };
            } }
        },
        navigator: { onLine: true },
        confirm: (question) => { questions.push(question); return env.confirmer; },
        localStorage: {
            getItem(cle) {
                if (options.getItemLeve) throw new Error("stockage désactivé");
                return stockage.valeurs.has(cle) ? stockage.valeurs.get(cle) : null;
            },
            setItem(cle, valeur) {
                const avant = stockage.valeurs.has(cle) ? stockage.valeurs.get(cle).length : 0;
                if (stockage.plein !== null
                        && stockage.taille() - avant + valeur.length > stockage.plein) {
                    throw new Error("QuotaExceededError");
                }
                const change = stockage.valeurs.get(cle) !== String(valeur);
                stockage.valeurs.set(cle, String(valeur));
                if (cle === CLE) stockage.ecritures += 1;
                // Comme le navigateur : une valeur inchangée n'émet rien.
                if (change) stockage.prevenir(onglet, cle, String(valeur));
            },
            removeItem(cle) {
                if (stockage.valeurs.delete(cle)) stockage.prevenir(onglet, cle, null);
                if (cle === CLE) stockage.retraits += 1;
            }
        }
    };
    const questions = [];
    vm.createContext(contexte);
    // L'heure est celle de la tablette : avancée à la main, et jamais deux fois la
    // même, pour que deux photos n'aient pas la même date.
    contexte.tablette = stockage;
    vm.runInContext("(function (t) { const D = Date; Date = class extends D {"
        + " constructor(...a) { if (a.length) super(...a); else super(Date.now()); }"
        + " static now() { t.temps += 1; return t.temps; } }; })(tablette)", contexte);
    (options.source ? new vm.Script(options.source) : SCRIPT_COMPILE).runInContext(contexte);

    // zonesDessin est un `const` du script : seul le contexte le voit.
    const zones = vm.runInContext("zonesDessin", contexte);
    for (let i = 0; i < (options.zones || 0); i += 1) zones.push(zoneDouble());

    const env = {
        c: contexte, elements: elements, stockage: stockage, console: console_, zones: zones, champs: champs,
        avancer: horloge ? horloge.avancer : null,
        pc: pc, questions: questions, confirmer: true,
        recevoir() {
            while (onglet.boite.length) {
                const evenement = onglet.boite.shift();
                onglet.ecouteurs.forEach((f) => f(evenement));
            }
        }
    };
    return env;
}

/**
 * Une horloge à la main : les rappels attendent leur échéance, et avancer(ms)
 * exécute chaque rappel échu dans l'ordre chronologique, les répétitions d'un
 * setInterval comprises. À échéance égale, le plus ancien d'abord. Le temps
 * n'avance jamais seul : un test qui n'appelle pas avancer() ne voit aucune
 * minuterie partir.
 */
function horlogeSimulee() {
    let maintenant = 0, ordre = 0;
    const rappels = new Map();
    const armer = function (id, f, delai, periode) {
        ordre += 1;
        rappels.set(id, { f: f, echeance: maintenant + Math.max(delai || 0, 0), periode: periode, ordre: ordre });
    };
    let dernierId = 0;
    return {
        setTimeout(f, delai) { dernierId += 1; armer(dernierId, f, delai, 0); return dernierId; },
        // Une période nulle ferait tourner avancer() sans fin.
        setInterval(f, delai) { dernierId += 1; armer(dernierId, f, delai, Math.max(delai || 0, 1)); return dernierId; },
        clearTimeout(id) { rappels.delete(id); },
        avancer(ms) {
            const cible = maintenant + ms;
            for (;;) {
                let prochain = null;
                rappels.forEach(function (rappel, id) {
                    if (rappel.echeance > cible) return;
                    if (prochain === null || rappel.echeance < prochain.rappel.echeance
                        || (rappel.echeance === prochain.rappel.echeance && rappel.ordre < prochain.rappel.ordre)) {
                        prochain = { id: id, rappel: rappel };
                    }
                });
                if (prochain === null) break;
                maintenant = prochain.rappel.echeance;
                if (prochain.rappel.periode > 0) armer(prochain.id, prochain.rappel.f, prochain.rappel.periode, prochain.rappel.periode);
                else rappels.delete(prochain.id);
                prochain.rappel.f();
            }
            maintenant = cible;
        }
    };
}

/**
 * Recharge la page : un nouveau contexte dont le stockage part de ce que
 * l'ancien contenait, puis initSauvegarde() comme le fait le démarrage.
 * `options` décrit le formulaire rechargé (champs, zones), vierge comme au
 * navigateur : le contenu des champs ne survit pas à un rechargement.
 */
function recharger(env, options) {
    const neuf = charger(Object.assign({ horloge: true }, options || {}, { stockage: env.stockage }));
    neuf.c.initSauvegarde();
    return neuf;
}

/** Comparaison profonde indifférente au prototype (un contexte vm a le sien). */
function egalite(a, b, chemin) {
    chemin = chemin || "$";
    if (a === null || b === null || typeof a !== "object" || typeof b !== "object") {
        assert.strictEqual(a, b, chemin + " : valeurs différentes");
        return;
    }
    assert.strictEqual(Array.isArray(a), Array.isArray(b), chemin + " : tableau contre objet");
    const clesA = Object.keys(a).sort(), clesB = Object.keys(b).sort();
    assert.strictEqual(JSON.stringify(clesA), JSON.stringify(clesB), chemin + " : clés différentes");
    clesA.forEach(function (cle) { egalite(a[cle], b[cle], chemin + "." + cle); });
}

/** Un trait légitime, tel que dessiner.js du stylet l'écrit. */
function traitValide(extra) {
    return Object.assign({
        points: [{ x: 0.1, y: 0.2 }, { x: 0.3, y: 0.4 }],
        couleur: COULEUR_PAR_DEFAUT, epaisseur: EPAISSEUR_PAR_DEFAUT
    }, extra || {});
}

function brouillonDe(extra) {
    return Object.assign({
        version: 1, date: "2026-08-22T09:30:00.000Z",
        valeurs: { nom: "Dupont" }, coches: { c1: true }, dessins: [[traitValide()]]
    }, extra || {});
}

function relire(env, objet) {
    return env.c.relireBrouillon(typeof objet === "string" ? objet : JSON.stringify(objet));
}

/** Extrait une fonction d'un source, par comptage d'accolades (test_grille.js). */
function extraireFonction(source, nom) {
    const debut = source.indexOf("function " + nom + "(");
    assert.ok(debut !== -1, nom + "() introuvable");
    let i = source.indexOf("{", debut), profondeur = 0;
    for (; i < source.length; i += 1) {
        if (source[i] === "{") profondeur += 1;
        if (source[i] === "}" && --profondeur === 0) break;
    }
    return source.slice(debut, i + 1);
}

/**
 * Un fichier du commit de production, par `git cat-file`, sans shell. Le commit
 * absent est un ÉCHEC et jamais un saut : un test qui se sauterait en silence
 * dans un clone peu profond ne garderait plus rien (voir test_schema_client.js).
 */
function lireEnProduction(cheminDansLeDepot) {
    try {
        execFileSync("git", ["cat-file", "-e", REFERENCE_PRODUCTION + "^{commit}"],
            { cwd: RACINE, stdio: ["ignore", "pipe", "pipe"] });
    } catch (erreur) {
        throw new Error("le commit de référence de la production (" + REFERENCE_PRODUCTION
            + ") est introuvable dans ce dépôt. Remède : git fetch --all --tags "
            + "(en intégration continue : fetch-depth: 0). Ce test ne se saute jamais.");
    }
    return execFileSync("git", ["cat-file", "-p", REFERENCE_PRODUCTION + ":" + cheminDansLeDepot],
        { cwd: RACINE, encoding: "utf8", maxBuffer: 64 * 1024 * 1024, stdio: ["ignore", "pipe", "pipe"] });
}

/** Le collecterBilan() de la production, sur des doubles de champs et de zones. */
function collecterEnProduction(champs, traitsParZone) {
    const source = lireEnProduction("formulaire/script.js");
    assert.ok(source.indexOf('const CLE_BROUILLON = "bilan-posturo-brouillon"') !== -1,
        "la production doit écrire sous la même clé de brouillon");
    const sandbox = {
        zonesDessin: traitsParZone.map(function (traits) { return { traits: traits }; }),
        document: { querySelectorAll: () => champs }
    };
    vm.createContext(sandbox);
    vm.runInContext(
        ["cleChamp", "champsDuFormulaire", "collecterBilan"]
            .map(function (n) { return extraireFonction(source, n); }).join("\n")
        + "\nthis.collecterBilan = collecterBilan;",
        sandbox);
    return sandbox.collecterBilan();
}

/** Des champs de tous les genres du formulaire, remplis. */
function champsRemplis(extraId) {
    const radioTableau = function (valeur, coche) {
        return champ("radio", "", { name: "mdc", value: valeur, checked: coche });
    };
    const liste = [
        champ("text", "nom", { value: "Dupont" }),
        champ("text", "prenom", { value: "Léa" }),
        champ("textarea", "remarques", { value: "Douleur « lombaire »\nirradiante <b>&</b>" }),
        champ("date", "date-bilan", { value: "2026-08-22" }),
        champ("checkbox", "antecedent-1", { checked: true }),
        champ("checkbox", "antecedent-2", { checked: false }),
        champ("radio", "lateralite-droite", { checked: true }),
        radioTableau("oui", true), radioTableau("non", false),
        champ("text", "vide")
    ];
    return extraId ? liste.concat(extraId) : liste;
}

/** Quatre zones : un point seul, un trait sortant, une couleur minuscule, deux épaisseurs. */
function traitsLimites() {
    return [
        [{ points: [{ x: 0.5, y: 0.5 }], couleur: "#B03A2E", epaisseur: 2.5 }],
        [{ points: [{ x: -0.04, y: 1.07 }, { x: 0.3, y: 0.3 }], couleur: "#B03A2E", epaisseur: 2.5 }],
        [{ points: [{ x: 0.1, y: 0.1 }, { x: 0.9, y: 0.9 }], couleur: "#1f5c8b", epaisseur: 1 }],
        [{ points: [{ x: 0.2, y: 0.8 }, { x: 0.25, y: 0.82 }, { x: 0.3, y: 0.8 }], couleur: "#2E7D32", epaisseur: 8 },
         { points: [{ x: 0.7, y: 0.7 }, { x: 0.71, y: 0.7 }], couleur: "#B03A2E", epaisseur: 4.5 }]
    ];
}

/* ===================================== T1 ==================================== */

cas("T1 bilan-reference.json : ok, aucun écart, copie identique", () => {
    const env = charger();
    const brut = fs.readFileSync(REFERENCE_JSON, "utf8");
    const relu = env.c.relireBrouillon(brut);
    assert.strictEqual(relu.ok, true, "motif : " + relu.motif);
    assert.strictEqual(relu.ecartes, 0);
    egalite(relu.bilan, JSON.parse(brut));
});

/* ===================================== T2 ==================================== */

cas("T2 un brouillon écrit par la PRODUCTION (d43350a) est relu sans écart", () => {
    const env = charger();
    const bilan = collecterEnProduction(champsRemplis(), traitsLimites());
    // Le brouillon réel passe par localStorage : un aller-retour JSON.
    const brut = JSON.stringify(bilan);
    const relu = env.c.relireBrouillon(brut);
    assert.strictEqual(relu.ok, true, "motif : " + relu.motif);
    assert.strictEqual(relu.ecartes, 0, "un brouillon de production ne doit jamais compter d'écart");
    egalite(relu.bilan, JSON.parse(brut));
    // Garde contre un oracle vide : les cas limites sont bien dans le brouillon.
    assert.strictEqual(relu.bilan.dessins.length, 4);
    assert.strictEqual(relu.bilan.dessins[0][0].points.length, 1, "trait d'un seul point conservé");
    assert.strictEqual(relu.bilan.dessins[1][0].points[0].x, -0.04, "coordonnée hors du calque conservée");
    assert.strictEqual(relu.bilan.dessins[1][0].points[0].y, 1.07);
    assert.strictEqual(relu.bilan.dessins[2][0].couleur, "#1f5c8b", "couleur minuscule conservée");
    assert.strictEqual(relu.bilan.dessins[2][0].epaisseur, 1);
    assert.strictEqual(relu.bilan.dessins[3][0].epaisseur, 8);
    assert.strictEqual(relu.bilan.coches["mdc#oui"], true, "radio de tableau name#value");
    assert.strictEqual(relu.bilan.valeurs.vide, "", "une chaîne vide est une valeur valide");
});

/* ===================================== T3 ==================================== */

cas("T3 un brouillon du collecterBilan courant, clé de grille comprise, est relu sans écart", () => {
    const champs = champsRemplis([
        champ("checkbox", "grille-1__ligne-2__colonne-4", { checked: true }),
        champ("text", "grille-1__ligne-2__colonne-5", { value: "WWWWWWWW" })
    ]);
    const env = charger({ champs: champs, zones: 4 });
    traitsLimites().forEach(function (traits, i) { env.zones[i].traits = traits; });

    const bilan = env.c.collecterBilan();
    const brut = JSON.stringify(bilan);
    const relu = env.c.relireBrouillon(brut);
    assert.strictEqual(relu.ok, true, "motif : " + relu.motif);
    assert.strictEqual(relu.ecartes, 0);
    egalite(relu.bilan, JSON.parse(brut));
    assert.strictEqual(relu.bilan.coches["grille-1__ligne-2__colonne-4"], true);
    assert.strictEqual(relu.bilan.valeurs["grille-1__ligne-2__colonne-5"], "WWWWWWWW");
});

/* ===================================== T4 ==================================== */

cas("T4 rejets entiers : trois motifs seulement", () => {
    const env = charger();
    const attendus = [
        ["pas du json", "json"],
        ["", "json"],
        ["{", "json"],
        ["[".repeat(200000), "json"],       // profondeur : JSON.parse lève, rien ne remonte
        [undefined, "json"],                // pas une chaîne
        [42, "json"],
        [{ version: 1 }, "json"],
        ["null", "racine"],
        ["42", "racine"],
        ["\"x\"", "racine"],
        ["true", "racine"],
        ["[]", "racine"],
        ["[{\"version\":1}]", "racine"],
        ["{}", "version"],
        [JSON.stringify(brouillonDe({ version: 2 })), "version"],
        [JSON.stringify(brouillonDe({ version: "1" })), "version"],
        [JSON.stringify(brouillonDe({ version: null })), "version"],
        [JSON.stringify(brouillonDe({ version: [1] })), "version"]
    ];
    attendus.forEach(function (paire) {
        const relu = env.c.relireBrouillon(paire[0]);
        const libelle = "« " + String(paire[0]).slice(0, 30) + " »";
        assert.strictEqual(relu.ok, false, libelle + " doit être refusé");
        assert.strictEqual(relu.motif, paire[1], libelle + " : motif");
    });
    // `version` 1.0 est le nombre 1 : accepté.
    assert.strictEqual(env.c.relireBrouillon("{\"version\":1.0}").ok, true);
});

/* ===================================== T5 ==================================== */

cas("T5 élément par élément : écarts comptés exactement", () => {
    const env = charger();

    // Témoin : le brouillon de base est sans écart.
    let relu = relire(env, brouillonDe());
    assert.strictEqual(relu.ok, true);
    assert.strictEqual(relu.ecartes, 0);

    // D3 : une valeur de champ qui n'est pas une chaîne.
    relu = relire(env, brouillonDe({ valeurs: { nom: {}, prenom: "Léa" } }));
    assert.strictEqual(relu.ecartes, 1, "valeurs.nom = {}");
    assert.ok(!Object.prototype.hasOwnProperty.call(relu.bilan.valeurs, "nom"));
    assert.strictEqual(relu.bilan.valeurs.prenom, "Léa", "le reste est conservé");
    [42, null, true, ["a"]].forEach(function (v) {
        assert.strictEqual(relire(env, brouillonDe({ valeurs: { nom: v } })).ecartes, 1, "valeurs.nom = " + JSON.stringify(v));
    });

    // D3 : une coche qui n'est pas un booléen.
    relu = relire(env, brouillonDe({ coches: { c: "true", d: false } }));
    assert.strictEqual(relu.ecartes, 1, "coches.c = \"true\"");
    assert.ok(!Object.prototype.hasOwnProperty.call(relu.bilan.coches, "c"));
    assert.strictEqual(relu.bilan.coches.d, false);
    [1, 0, null, {}].forEach(function (v) {
        assert.strictEqual(relire(env, brouillonDe({ coches: { c: v } })).ecartes, 1, "coches.c = " + JSON.stringify(v));
    });

    // D3 : une clé inconnue du formulaire n'est PAS un écart.
    relu = relire(env, brouillonDe({ valeurs: { "champ-disparu": "x" }, coches: { "autre#oui": true } }));
    assert.strictEqual(relu.ecartes, 0);
    assert.strictEqual(relu.bilan.valeurs["champ-disparu"], "x");

    // D2 : section absente = vide sans écart ; de mauvais type = vide, 1 écart.
    const sansSections = { version: 1 };
    relu = relire(env, sansSections);
    assert.strictEqual(relu.ok, true);
    assert.strictEqual(relu.ecartes, 0, "sections absentes");
    assert.strictEqual(Object.keys(relu.bilan.valeurs).length, 0);
    assert.strictEqual(relu.bilan.dessins.length, 0);
    ["valeurs", "coches"].forEach(function (section) {
        [[], "zz", 7, null].forEach(function (mauvais) {
            const b = brouillonDe(); b[section] = mauvais;
            const r = relire(env, b);
            assert.strictEqual(r.ok, true, section + " = " + JSON.stringify(mauvais));
            assert.strictEqual(r.ecartes, 1, section + " = " + JSON.stringify(mauvais));
            assert.strictEqual(Object.keys(r.bilan[section]).length, 0);
        });
    });

    // D4 : dessins de mauvais type = vide, 1 écart, le reste conservé.
    relu = relire(env, brouillonDe({ dessins: "zz" }));
    assert.strictEqual(relu.ecartes, 1, "dessins = \"zz\"");
    assert.strictEqual(relu.bilan.dessins.length, 0);
    assert.strictEqual(relu.bilan.valeurs.nom, "Dupont");
    relu = relire(env, brouillonDe({ dessins: { 0: [] } }));
    assert.strictEqual(relu.ecartes, 1, "dessins objet");

    // D4 : la position est conservée, une entrée non tableau devient [].
    relu = relire(env, brouillonDe({ dessins: [null, [traitValide()]] }));
    assert.strictEqual(relu.ecartes, 1, "dessins = [null, [trait]]");
    assert.strictEqual(relu.bilan.dessins.length, 2);
    assert.strictEqual(relu.bilan.dessins[0].length, 0, "dessins[0] devient []");
    assert.strictEqual(relu.bilan.dessins[1].length, 1, "dessins[1] reste à sa place");

    // D4 : trait écarté, 1 écart chacun.
    const traitsEcartes = {
        "trait non objet": null,
        "trait tableau": [[0, 0]],
        "points = \"abc\"": traitValide({ points: "abc" }),
        "points vide": traitValide({ points: [] }),
        "points absent": { couleur: COULEUR_PAR_DEFAUT, epaisseur: 2 },
        "point non objet": traitValide({ points: [[0.1, 0.2]] }),
        "point null": traitValide({ points: [null] }),
        "x = \"0.5\"": traitValide({ points: [{ x: "0.5", y: 0.2 }] }),
        "y absent": traitValide({ points: [{ x: 0.5 }] }),
        "x null": traitValide({ points: [{ x: null, y: 0.2 }] }),
        "un point mauvais parmi de bons": traitValide({ points: [{ x: 0.1, y: 0.1 }, { x: "a", y: 0.2 }, { x: 0.3, y: 0.3 }] })
    };
    Object.keys(traitsEcartes).forEach(function (nom) {
        const r = relire(env, brouillonDe({ dessins: [[traitValide(), traitsEcartes[nom]]] }));
        assert.strictEqual(r.ok, true, nom);
        assert.strictEqual(r.ecartes, 1, nom + " : un écart");
        assert.strictEqual(r.bilan.dessins[0].length, 1, nom + " : le trait valide voisin est gardé");
    });

    // D4 : x = 1e400 vaut Infinity après JSON.parse.
    const brutInfini = JSON.stringify(brouillonDe({ dessins: [[traitValide({ points: [{ x: 0.123456, y: 0.2 }] })]] }))
        .replace("0.123456", "1e400");
    assert.ok(brutInfini.indexOf("1e400") !== -1);
    relu = env.c.relireBrouillon(brutInfini);
    assert.strictEqual(relu.ok, true);
    assert.strictEqual(relu.ecartes, 1, "x = 1e400 (Infinity)");
    assert.strictEqual(relu.bilan.dessins[0].length, 0);
    relu = env.c.relireBrouillon(brutInfini.replace("1e400", "-1e400"));
    assert.strictEqual(relu.ecartes, 1, "x = -1e400");

    // D4 : couleur et épaisseur remplacées, le trait est GARDÉ, 1 écart par trait.
    relu = relire(env, brouillonDe({ dessins: [[traitValide({ couleur: "url(javascript:x)" })]] }));
    assert.strictEqual(relu.ecartes, 1, "couleur hostile");
    assert.strictEqual(relu.bilan.dessins[0].length, 1);
    assert.strictEqual(relu.bilan.dessins[0][0].couleur, COULEUR_PAR_DEFAUT);
    assert.strictEqual(relu.bilan.dessins[0][0].epaisseur, EPAISSEUR_PAR_DEFAUT);
    ["#abc", "B03A2E", "#B03A2E ", "#B03A2G", "#B03A2E00", "red", 12, null, ""].forEach(function (v) {
        const r = relire(env, brouillonDe({ dessins: [[traitValide({ couleur: v })]] }));
        assert.strictEqual(r.ecartes, 1, "couleur " + JSON.stringify(v));
        assert.strictEqual(r.bilan.dessins[0][0].couleur, COULEUR_PAR_DEFAUT);
    });
    relu = relire(env, brouillonDe({ dessins: [[traitValide({ epaisseur: 1e9 })]] }));
    assert.strictEqual(relu.ecartes, 1, "épaisseur 1e9");
    assert.strictEqual(relu.bilan.dessins[0][0].epaisseur, EPAISSEUR_PAR_DEFAUT);
    assert.strictEqual(relu.bilan.dessins[0][0].couleur, COULEUR_PAR_DEFAUT);
    [0.5, 8.5, 0, -2, "3", null].forEach(function (v) {
        const r = relire(env, brouillonDe({ dessins: [[traitValide({ epaisseur: v })]] }));
        assert.strictEqual(r.ecartes, 1, "épaisseur " + JSON.stringify(v));
        assert.strictEqual(r.bilan.dessins[0][0].epaisseur, EPAISSEUR_PAR_DEFAUT);
    });
    // Les deux fautes sur le même trait : un seul écart.
    relu = relire(env, brouillonDe({ dessins: [[traitValide({ couleur: "x", epaisseur: 99 })]] }));
    assert.strictEqual(relu.ecartes, 1, "couleur ET épaisseur fautives : 1 écart par trait");
    // Couleur ou épaisseur absentes : même traitement.
    relu = relire(env, brouillonDe({ dessins: [[{ points: [{ x: 0.1, y: 0.1 }] }]] }));
    assert.strictEqual(relu.ecartes, 1);
    assert.strictEqual(relu.bilan.dessins[0][0].couleur, COULEUR_PAR_DEFAUT);

    // D4 : le trait conservé est recopié sans propriété supplémentaire.
    relu = relire(env, brouillonDe({ dessins: [[{
        points: [{ x: 0.1, y: 0.2, pression: 0.7 }], couleur: "#112233", epaisseur: 3,
        extra: "<img src=x onerror=alert(1)>"
    }]] }));
    assert.strictEqual(relu.ecartes, 0);
    egalite(relu.bilan.dessins[0][0], { points: [{ x: 0.1, y: 0.2 }], couleur: "#112233", epaisseur: 3 });

    // Plusieurs fautes s'additionnent.
    relu = relire(env, brouillonDe({
        valeurs: { a: {}, b: 3 }, coches: { c: "x" },
        dessins: [[traitValide({ points: "abc" }), traitValide({ couleur: "z" })], "zz"]
    }));
    // 2 valeurs, 1 coche, 1 trait écarté, 1 couleur remplacée, 1 entrée de dessins.
    assert.strictEqual(relu.ecartes, 6, "les écarts de toutes les sections s'additionnent");
});

cas("T5b la clé __proto__ reste une clé comme une autre, sans pollution", () => {
    const env = charger();
    const brut = "{\"version\":1,\"valeurs\":{\"__proto__\":\"x\",\"nom\":\"y\"},"
        + "\"coches\":{\"__proto__\":true},\"dessins\":[]}";
    const relu = env.c.relireBrouillon(brut);
    assert.strictEqual(relu.ok, true);
    assert.strictEqual(relu.ecartes, 0, "une chaîne et un booléen sous __proto__ sont valides");
    assert.ok(Object.prototype.hasOwnProperty.call(relu.bilan.valeurs, "__proto__"), "valeurs.__proto__ est une propriété propre");
    assert.strictEqual(Object.getOwnPropertyDescriptor(relu.bilan.valeurs, "__proto__").value, "x");
    assert.strictEqual(Object.getOwnPropertyDescriptor(relu.bilan.coches, "__proto__").value, true);
    assert.strictEqual(Object.getPrototypeOf(relu.bilan.valeurs), null, "table sans prototype");
    assert.strictEqual(Object.getPrototypeOf(relu.bilan.coches), null);
    // Aucun prototype du contexte n'a bougé.
    assert.strictEqual(vm.runInContext("({}).nom", env.c), undefined);
    assert.strictEqual(vm.runInContext("Object.prototype.hasOwnProperty.call(Object.prototype, 'nom')", env.c), false);

    // __proto__ mal typé : écarté, compté, sans effet sur le prototype.
    const hostile = "{\"version\":1,\"valeurs\":{\"__proto__\":{\"polluee\":1}},\"coches\":{},\"dessins\":[]}";
    const r2 = env.c.relireBrouillon(hostile);
    assert.strictEqual(r2.ecartes, 1);
    assert.strictEqual(vm.runInContext("({}).polluee", env.c), undefined);
});

cas("T5c la date n'est jamais un motif de rejet", () => {
    const env = charger();
    const sansDate = brouillonDe(); delete sansDate.date;
    [[sansDate, null], [brouillonDe({ date: 12345 }), null], [brouillonDe({ date: null }), null],
     [brouillonDe({ date: {} }), null], [brouillonDe({ date: "n'importe quoi" }), null],
     [brouillonDe({ date: "" }), null],
     [brouillonDe({ date: "2026-08-22T09:30:00.000Z" }), "2026-08-22T09:30:00.000Z"]
    ].forEach(function (paire) {
        const relu = relire(env, paire[0]);
        assert.strictEqual(relu.ok, true, JSON.stringify(paire[0].date));
        assert.strictEqual(relu.ecartes, 0, "une date illisible n'est pas un écart");
        assert.strictEqual(relu.bilan.date, paire[1], "date " + JSON.stringify(paire[0].date));
    });
});

cas("T5d relireBrouillon ne touche ni au DOM, ni au stockage, ni aux zones", () => {
    const env = charger({ brouillon: "x", zones: 2, champs: [champ("text", "nom", { value: "a" })] });
    relire(env, brouillonDe({ valeurs: { nom: "b" }, dessins: [[traitValide()]] }));
    relire(env, "pas du json");
    assert.strictEqual(env.stockage.retraits, 0);
    assert.strictEqual(env.stockage.ecritures, 0);
    assert.strictEqual(env.champs[0].value, "a");
    assert.strictEqual(env.zones[0].traits.length, 0);
    assert.strictEqual(Object.keys(env.elements).length, 0, "aucun getElementById");
    assert.strictEqual(env.console.appels.length, 0);
});

/* ===================================== T6 ==================================== */

function ouvrirApplication(options) {
    const env = charger(options);
    env.c.initSauvegarde();
    return env;
}

cas("T6 un brouillon « null » ne bloque plus le démarrage", () => {
    const env = charger({ brouillon: "null" });
    env.c.initSauvegarde();   // levait : TypeError … reading 'date'

    const form = env.elements["form-bilan"];
    assert.ok(form && form.ecouteurs.input, "écouteur input sur #form-bilan");
    assert.ok(form.ecouteurs.change, "écouteur change sur #form-bilan");
    const nouveau = env.elements["btn-nouveau"];
    assert.ok(nouveau && nouveau.ecouteurs.click, "#btn-nouveau branché");
    assert.strictEqual(env.stockage.contenu, null, "le brouillon empoisonné est effacé");
    const zone = env.elements["zone-messages"];
    assert.strictEqual(zone.textContent, MESSAGE_ILLISIBLE);
    assert.ok(/erreur/.test(zone.className), "type erreur : " + zone.className);
    assert.strictEqual(zone.hidden, false);
    assert.strictEqual(env.elements["barre-brouillon"].hidden, true, "aucune proposition");
    // Le motif, et lui seul, est écrit en console : « racine » et non « json ».
    assert.deepStrictEqual(env.console.appels.map(function (a) { return a.args.join(" "); }),
        ["Brouillon écarté : racine"]);
});

cas("T6b les autres brouillons impossibles sont écartés avec le message, sans lever", () => {
    ["42", "{}", "[]", "\"x\"", "pas du json", JSON.stringify({ version: 2 }), JSON.stringify({ version: "1" })]
        .forEach(function (brut) {
            const env = charger({ brouillon: brut });
            env.c.initSauvegarde();
            assert.strictEqual(env.stockage.contenu, null, brut + " : effacé");
            assert.strictEqual(env.elements["zone-messages"].textContent, MESSAGE_ILLISIBLE, brut);
            assert.ok(env.elements["form-bilan"].ecouteurs.input, brut + " : démarrage poursuivi");
            const motifs = env.console.appels.filter(function (a) { return a.args[0] === "Brouillon écarté :"; });
            assert.strictEqual(motifs.length, 1, brut + " : un motif en console");
        });
});

/* ===================================== T7 ==================================== */

function ouvrirProposition(brouillon, champs, nbZones) {
    const env = charger({
        brouillon: typeof brouillon === "string" ? brouillon : JSON.stringify(brouillon),
        champs: champs, zones: nbZones === undefined ? 4 : nbZones
    });
    env.c.initSauvegarde();
    return env;
}

function cliquerRestaurer(env) {
    const bouton = env.elements["btn-restaurer"];
    assert.ok(bouton && bouton.ecouteurs.click, "« Restaurer » branché");
    bouton.ecouteurs.click();
}

cas("T7 restaurer un brouillon partiel : champs valides posés, « sauf N » exact", () => {
    const nom = champ("text", "nom"), prenom = champ("text", "prenom", { value: "avant" });
    const c1 = champ("checkbox", "c1");
    const radioOui = champ("radio", "", { name: "mdc", value: "oui" });
    const champs = [nom, prenom, c1, radioOui];
    const env = ouvrirProposition({
        version: 1, date: "2026-08-22T09:30:00.000Z",
        valeurs: { nom: "Dupont", prenom: {} },
        coches: { c1: true, "mdc#oui": "vrai" },
        dessins: [[traitValide(), traitValide({ points: "abc" })], "zz"]
    }, champs);

    assert.strictEqual(env.elements["barre-brouillon"].hidden, false, "proposition affichée");
    cliquerRestaurer(env);

    assert.strictEqual(nom.value, "Dupont");
    assert.strictEqual(c1.checked, true);
    assert.strictEqual(prenom.value, "", "le formulaire est vidé : rien d'un autre patient");
    assert.strictEqual(radioOui.checked, false);
    assert.strictEqual(env.zones[0].traits.length, 1, "le trait valide est restauré");
    assert.strictEqual(env.elements["barre-brouillon"].hidden, false, "l'écran d'avant y est");
    const zone = env.elements["zone-messages"];
    // prenom, mdc#oui, un trait, dessins[1] : quatre éléments ignorés.
    assert.strictEqual(zone.textContent, "Bilan restauré, sauf 4 éléments illisibles, ignorés."
        + " Celui qui était à l'écran est gardé : touchez « Restaurer » pour y revenir.");
    assert.ok(/erreur/.test(zone.className), zone.className);
});

cas("T7b un seul élément ignoré : singulier exact", () => {
    const nom = champ("text", "nom");
    const env = ouvrirProposition({
        version: 1, date: "2026-08-22T09:30:00.000Z",
        valeurs: { nom: "Dupont", prenom: 3 }, coches: {}, dessins: []
    }, [nom, champ("text", "prenom")]);
    cliquerRestaurer(env);
    assert.strictEqual(nom.value, "Dupont");
    assert.strictEqual(env.elements["zone-messages"].textContent, "Bilan restauré, sauf 1 élément illisible, ignoré.");
    assert.ok(/erreur/.test(env.elements["zone-messages"].className));
});

/* ===================================== T8 ==================================== */

cas("T8 aucune clé ne correspond : message « ne correspond pas »", () => {
    const nom = champ("text", "nom");
    const env = ouvrirProposition({
        version: 1, date: "2026-08-22T09:30:00.000Z",
        valeurs: { "champ-d-un-autre-schema": "x" }, coches: { "autre": true }, dessins: []
    }, [nom]);
    assert.strictEqual(env.elements["barre-brouillon"].hidden, false);
    cliquerRestaurer(env);
    assert.strictEqual(env.elements["zone-messages"].textContent, MESSAGE_SANS_CORRESPONDANCE);
    assert.ok(/erreur/.test(env.elements["zone-messages"].className));
    assert.strictEqual(env.elements["barre-brouillon"].hidden, false);
    assert.strictEqual(nom.value, "");
});

/* ===================================== T9 ==================================== */

cas("T9 date illisible : texte de barre sans « Invalid Date »", () => {
    ["n'importe quoi", 7, null].forEach(function (date) {
        const env = ouvrirProposition(brouillonDe({ date: date }), [champ("text", "nom")]);
        const barre = env.elements["barre-brouillon"], texte = env.elements["texte-brouillon"];
        assert.strictEqual(barre.hidden, false);
        assert.strictEqual(texte.textContent, TEXTE_SANS_DATE, "date " + JSON.stringify(date));
    });
});

/* ===================================== T10 =================================== */

cas("T10 nominal : la référence est proposée, restaurée, « Bilan restauré. » en succès", () => {
    const brut = fs.readFileSync(REFERENCE_JSON, "utf8");
    const reference = JSON.parse(brut);
    const champs = [];
    Object.keys(reference.valeurs).forEach(function (cle) {
        champs.push(champ(cle.indexOf("area") !== -1 ? "textarea" : "text", cle));
    });
    Object.keys(reference.coches).forEach(function (cle) {
        const i = cle.indexOf("#");
        champs.push(i === -1 ? champ("checkbox", cle)
                             : champ("radio", "", { name: cle.slice(0, i), value: cle.slice(i + 1) }));
    });
    const env = ouvrirProposition(brut, champs);

    const texte = env.elements["texte-brouillon"].textContent;
    assert.ok(/^Un bilan non terminé du .+ à .+ a été retrouvé\.$/.test(texte), "texte actuel conservé : " + texte);
    assert.ok(texte.indexOf("Invalid") === -1);
    cliquerRestaurer(env);

    const zone = env.elements["zone-messages"];
    assert.strictEqual(zone.textContent, "Bilan restauré.");
    assert.ok(/succes/.test(zone.className) && !/erreur/.test(zone.className), zone.className);
    assert.strictEqual(env.elements["barre-brouillon"].hidden, true);

    let posees = 0;
    champs.forEach(function (c) {
        const cle = c.id || (c.name + "#" + c.value);
        if (c.type === "checkbox" || c.type === "radio") {
            assert.strictEqual(c.checked, reference.coches[cle], cle);
            if (c.checked) posees += 1;
        } else {
            assert.strictEqual(c.value, reference.valeurs[cle], cle);
            if (c.value !== "") posees += 1;
        }
    });
    assert.ok(posees > 0, "la référence pose au moins un champ");
    reference.dessins.forEach(function (traits, i) {
        egalite(env.zones[i].traits, traits, "dessins[" + i + "]");
        assert.strictEqual(env.zones[i].couleursVues.indexOf(traits[0].couleur) !== -1, true,
            "le trait " + i + " est redessiné avec sa couleur");
    });
});

cas("T10c un brouillon valide reste dans le stockage tant qu'il est proposé", () => {
    // Proposer n'est pas consommer : sans clic, le brouillon doit survivre à un
    // rechargement. Les minuteries ne sont pas avancées ici : le filet de 15 s,
    // qui effaçait un brouillon non restauré, est joué par la série T12 (C6-T9).
    const brut = fs.readFileSync(REFERENCE_JSON, "utf8");
    const env = ouvrirProposition(brut, [champ("text", "nom")]);
    assert.strictEqual(env.elements["barre-brouillon"].hidden, false, "la proposition est affichée");
    assert.strictEqual(env.c.localStorage.getItem("bilan-posturo-brouillon"), brut,
        "le brouillon doit rester, à l'identique, dans le stockage");
    assert.strictEqual(env.stockage.retraits, 0, "aucun removeItem avant le moindre clic");
    assert.strictEqual(env.stockage.ecritures, 0, "aucune écriture non plus");
});

cas("T10b « Ignorer » efface le brouillon et cache la barre", () => {
    const env = ouvrirProposition(brouillonDe(), [champ("text", "nom")]);
    env.elements["btn-abandonner"].ecouteurs.click();
    assert.strictEqual(env.stockage.contenu, null);
    assert.strictEqual(env.elements["barre-brouillon"].hidden, true);
});

/* ===================================== T12 =================================== */

/*
 * C6-T9 : un brouillon proposé par la barre reste intact tant que la praticienne
 * n'a rien tranché, que le filet de 15 s ou une saisie revenue au vide
 * tournent. Une saisie RÉELLE, elle, reprend la main : c'est la consultation en
 * cours, et l'export ne vide pas le brouillon, donc celui qu'on propose est
 * souvent celui d'un patient déjà exporté.
 *
 * Tous les cas jouent sur une horloge simulée : sans elle, le filet ne tourne
 * jamais et ces cas passeraient à vide (T12-0 le prouve).
 */

const VALEUR_BROUILLON_T12 = "ANCIEN-PATIENT-T12";
const VALEUR_SAISIE_T12 = "SAISIE-PATIENT-T12";
const environnementsT12 = [];

/** Le brouillon proposé, et un formulaire vierge de deux champs de texte. */
function ouvrirProposeT12(options) {
    options = options || {};
    const brut = JSON.stringify(brouillonDe({ valeurs: { nom: VALEUR_BROUILLON_T12 }, coches: {}, dessins: [] }));
    const champs = options.champs || [champ("text", "nom"), champ("text", "prenom")];
    const env = charger({
        brouillon: options.sansBrouillon ? null : brut, champs: champs, horloge: true,
        sansBarre: options.sansBarre
    });
    environnementsT12.push(env);
    env.c.initSauvegarde();
    return { env: env, brut: brut, champs: champs };
}

/** La barre n'est même pas cherchée quand il n'y a rien à proposer. */
function barreVisible(env) {
    const barre = env.elements["barre-brouillon"];
    return Boolean(barre) && barre.hidden === false;
}

function assertIntact(env, brut, message) {
    assert.strictEqual(env.c.localStorage.getItem("bilan-posturo-brouillon"), brut,
        message + " : le brouillon doit être intact, octet pour octet");
    assert.strictEqual(env.stockage.retraits, 0, message + " : aucun removeItem");
    assert.strictEqual(env.stockage.ecritures, 0, message + " : aucune écriture");
}

cas("T12-0 témoin : le filet tourne sur l'horloge simulée", () => {
    const nom = champ("text", "nom", { value: "rempli" });
    const env = charger({ champs: [nom], horloge: true });
    environnementsT12.push(env);
    env.c.initSauvegarde();
    assert.strictEqual(vm.runInContext("PERIODE_FILET", env.c), 15000);
    env.avancer(14999);
    assert.strictEqual(env.stockage.ecritures, 0, "le filet n'a pas encore tourné");
    env.avancer(1);
    assert.strictEqual(env.stockage.ecritures, 1, "le filet a écrit à 15 s");
    env.avancer(15000);
    assert.strictEqual(env.stockage.ecritures, 1, "rien n'a changé : rien n'est réécrit");
    nom.value = "autre";
    env.avancer(15000);
    assert.strictEqual(env.stockage.ecritures, 2, "et il se répète");
});

cas("T12a le filet de 15 s n'efface pas le brouillon proposé", () => {
    const { env, brut } = ouvrirProposeT12();
    assert.strictEqual(env.elements["barre-brouillon"].hidden, false, "la proposition est affichée");
    env.avancer(15000);
    assertIntact(env, brut, "après 15 s");
});

cas("T12b le filet ne l'efface pas non plus après 60 s", () => {
    const { env, brut } = ouvrirProposeT12();
    env.avancer(60000);
    assertIntact(env, brut, "après 60 s");
});

cas("T12c rechargement après 60 s : la barre revient, « Restaurer » rend la valeur d'origine", () => {
    const { env } = ouvrirProposeT12();
    env.avancer(60000);
    const nom = champ("text", "nom");
    const neuf = recharger(env, { champs: [nom, champ("text", "prenom")] });
    assert.ok(neuf.elements["barre-brouillon"] && neuf.elements["barre-brouillon"].hidden === false,
        "la barre doit proposer le brouillon au rechargement");
    cliquerRestaurer(neuf);
    assert.strictEqual(nom.value, VALEUR_BROUILLON_T12);
    environnementsT12.push(neuf);
});

cas("T12d un input et un change sur formulaire vierge n'effacent pas le brouillon proposé", () => {
    const { env, brut } = ouvrirProposeT12();
    const formulaire = env.elements["form-bilan"];
    formulaire.ecouteurs.change();
    formulaire.ecouteurs.input();
    env.avancer(1200);
    assertIntact(env, brut, "1,2 s après");
    env.avancer(15000);
    assertIntact(env, brut, "puis après le filet");
});

cas("T12e une saisie effacée avant l'écriture n'efface pas le brouillon proposé", () => {
    const { env, brut, champs } = ouvrirProposeT12();
    const formulaire = env.elements["form-bilan"];
    champs[1].value = VALEUR_SAISIE_T12;
    formulaire.ecouteurs.input();
    champs[1].value = "";
    formulaire.ecouteurs.input();
    env.avancer(16200);
    assertIntact(env, brut, "saisie revenue au vide");
});

cas("T12f une saisie réelle est écrite, et reprend la main : revenue au vide, elle efface", () => {
    const { env, brut, champs } = ouvrirProposeT12();
    const formulaire = env.elements["form-bilan"];
    champs[1].value = VALEUR_SAISIE_T12;
    formulaire.ecouteurs.input();
    env.avancer(1200);
    assert.notStrictEqual(env.stockage.contenu, brut, "le brouillon proposé est remplacé par la saisie");
    assert.strictEqual(JSON.parse(env.stockage.contenu).valeurs.prenom, VALEUR_SAISIE_T12);
    assert.strictEqual(env.stockage.ecritures, 1);
    assert.strictEqual(env.elements["barre-brouillon"].hidden, false, "le proposé est de côté");

    champs[1].value = "";
    formulaire.ecouteurs.input();
    env.avancer(1200);
    assert.strictEqual(env.stockage.contenu, null, "la saisie vidée s'efface");
    assert.strictEqual(env.elements["barre-brouillon"].hidden, false, "le proposé reste de côté");
});

cas("T12g « Ignorer » efface, et plus rien au rechargement", () => {
    const { env } = ouvrirProposeT12();
    env.elements["btn-abandonner"].ecouteurs.click();
    assert.strictEqual(env.stockage.contenu, null, "effacé sans attendre le filet");
    env.avancer(15000);
    assert.strictEqual(env.stockage.contenu, null);
    const neuf = recharger(env);
    environnementsT12.push(neuf);
    assert.strictEqual(barreVisible(neuf), false, "aucune proposition");
});

cas("T12h « Nouveau bilan » confirmé laisse le proposé intact", () => {
    const { env, brut } = ouvrirProposeT12();
    env.c.confirm = () => true;
    env.elements["btn-nouveau"].ecouteurs.click();
    env.avancer(15000);
    assertIntact(env, brut, "confirmation donnée");
    const neuf = recharger(env);
    environnementsT12.push(neuf);
    assert.strictEqual(barreVisible(neuf), true, "toujours proposé");
});

cas("T12h2 « Nouveau bilan » annulé laisse le brouillon proposé intact", () => {
    const { env, brut } = ouvrirProposeT12();
    env.c.confirm = () => false;
    env.elements["btn-nouveau"].ecouteurs.click();
    env.avancer(15000);
    assertIntact(env, brut, "confirmation refusée");
});

cas("T12i « Restaurer » lève la protection : le bilan restauré puis vidé s'efface", () => {
    const { env, champs } = ouvrirProposeT12();
    cliquerRestaurer(env);
    assert.strictEqual(champs[0].value, VALEUR_BROUILLON_T12);
    champs.forEach(function (c) { c.value = ""; });
    env.avancer(15000);
    assert.strictEqual(env.stockage.contenu, null);
});

cas("T12j « Restaurer » sans correspondance ne lève pas la protection", () => {
    const { env, brut } = ouvrirProposeT12({ champs: [champ("text", "champ-d-un-autre-schema")] });
    cliquerRestaurer(env);
    assert.strictEqual(env.elements["zone-messages"].textContent, MESSAGE_SANS_CORRESPONDANCE);
    env.avancer(15000);
    assertIntact(env, brut, "rien n'a été restauré");
});

cas("T12l sans barre, le brouillon reste : un formulaire vide n'efface rien", () => {
    const { env, brut } = ouvrirProposeT12({ sansBarre: true });
    env.avancer(15000);
    assertIntact(env, brut, "page sans barre");
});

cas("T12m un setItem qui lève laisse la protection en place", () => {
    // D4. La saisie n'a pas pu être écrite : le brouillon proposé est toujours
    // le seul bilan du stockage, une saisie revenue au vide ne doit pas l'effacer.
    const { env, brut, champs } = ouvrirProposeT12();
    env.c.localStorage.setItem = function () { throw new Error("quota"); };
    const formulaire = env.elements["form-bilan"];
    champs[1].value = VALEUR_SAISIE_T12;
    formulaire.ecouteurs.input();
    env.avancer(1200);
    champs[1].value = "";
    formulaire.ecouteurs.input();
    env.avancer(1200);
    assertIntact(env, brut, "setItem en échec");
});

cas("T12k la console ne reçoit aucune valeur du brouillon ni de la saisie, sur toute la série", () => {
    assert.ok(environnementsT12.length >= 14, "la série a bien tourné : " + environnementsT12.length + " contextes");
    environnementsT12.forEach(function (env, i) {
        const journal = JSON.stringify(env.console.appels);
        assert.ok(journal.indexOf(VALEUR_BROUILLON_T12) === -1, "contexte " + i + " : valeur du brouillon en console");
        assert.ok(journal.indexOf(VALEUR_SAISIE_T12) === -1, "contexte " + i + " : valeur de la saisie en console");
    });
});

/* ===================================== T11 =================================== */

cas("T11 getItem qui lève : initSauvegarde() continue", () => {
    const env = charger({ getItemLeve: true });
    env.c.initSauvegarde();
    assert.ok(env.elements["form-bilan"].ecouteurs.input);
    assert.ok(env.elements["btn-nouveau"].ecouteurs.click);
    const brut = JSON.stringify(env.console.appels);
    assert.ok(brut.indexOf("stockage désactivé") === -1, "le texte de l'erreur n'est pas écrit en console");
});

/* ============================ D7 : cas vides et divers ======================== */

cas("D7 brouillon valide mais vide : effacé, avec message seulement s'il y a eu des écarts", () => {
    // Vide et propre : suppression silencieuse.
    let env = charger({ brouillon: JSON.stringify(brouillonDe({ valeurs: { nom: "" }, coches: { c1: false }, dessins: [[]] })) });
    env.c.initSauvegarde();
    assert.strictEqual(env.stockage.contenu, null);
    assert.strictEqual(env.elements["zone-messages"], undefined, "aucun message");
    assert.strictEqual(env.elements["barre-brouillon"].hidden, true);
    assert.strictEqual(env.console.appels.length, 0);

    // Vide mais avec un écart : message, motif « vide ».
    env = charger({ brouillon: JSON.stringify(brouillonDe({ valeurs: { nom: 5 }, coches: {}, dessins: [] })) });
    env.c.initSauvegarde();
    assert.strictEqual(env.stockage.contenu, null);
    assert.strictEqual(env.elements["zone-messages"].textContent, MESSAGE_ILLISIBLE);
    assert.deepStrictEqual(env.console.appels.map(function (a) { return a.args.join(" "); }),
        ["Brouillon écarté : vide"]);
});

cas("D7 un brouillon vide ou absent ne fait rien", () => {
    ["", null].forEach(function (brut) {
        const env = charger({ brouillon: brut });
        env.c.initSauvegarde();
        assert.strictEqual(env.stockage.retraits, 0);
        assert.strictEqual(env.elements["zone-messages"], undefined);
        assert.ok(env.elements["form-bilan"].ecouteurs.input);
    });
});

cas("D7 restaurer qui lève malgré tout : barre gardée, message d'échec, nom d'exception seul", () => {
    const nom = champ("text", "nom");
    const env = ouvrirProposition(brouillonDe(), [nom]);
    // Seconde barrière : une exception imprévue dans restaurerBilan.
    env.c.redessiner = function () { throw new RangeError("détail avec Dupont"); };
    cliquerRestaurer(env);
    assert.strictEqual(env.elements["barre-brouillon"].hidden, false);
    assert.strictEqual(env.elements["zone-messages"].textContent, MESSAGE_ECHEC);
    assert.ok(/erreur/.test(env.elements["zone-messages"].className));
    const journal = JSON.stringify(env.console.appels);
    assert.ok(journal.indexOf("Restauration interrompue :") !== -1);
    assert.ok(journal.indexOf("RangeError") !== -1);
    assert.ok(journal.indexOf("Dupont") === -1, "ni le message d'exception ni le contenu en console");
});

cas("D7 proposerBrouillon ne laisse échapper aucune exception imprévue", () => {
    const env = charger({ brouillon: JSON.stringify(brouillonDe()) });
    // Un stockage dont removeItem lève, sur un brouillon à écarter.
    env.c.localStorage.getItem = () => "null";
    env.c.localStorage.removeItem = () => { throw new Error("quota Dupont"); };
    env.c.proposerBrouillon();
    const journal = JSON.stringify(env.console.appels);
    assert.ok(journal.indexOf("Brouillon non proposé :") !== -1);
    assert.ok(journal.indexOf("Dupont") === -1);
});

/* ================================ restaurerBilan ============================== */

cas("restaurerBilan : une clé héritée de Object.prototype n'est pas une clé du brouillon", () => {
    const constructeur = champ("text", "constructor"), toString = champ("checkbox", "toString");
    const env = charger({ champs: [constructeur, toString] });
    const appliques = env.c.restaurerBilan({ valeurs: {}, coches: {}, dessins: [] });
    assert.strictEqual(appliques, 0);
    assert.strictEqual(constructeur.value, "", "aucune fonction posée dans un champ");
    assert.strictEqual(toString.checked, false);
});

cas("restaurerBilan : compte les champs et les zones appliqués", () => {
    const champs = [champ("text", "nom"), champ("text", "prenom"), champ("checkbox", "c1"), champ("checkbox", "c2")];
    const env = charger({ champs: champs, zones: 2 });
    const bilan = {
        valeurs: { nom: "a", autre: "b" }, coches: { c1: true, c2: false },
        dessins: [[traitValide()], [], [traitValide()]]       // la zone 2 n'existe pas, la 1 est vide
    };
    assert.strictEqual(env.c.restaurerBilan(bilan), 4, "nom, c1, c2 et la zone 0");
    assert.strictEqual(env.zones[0].traits.length, 1);
});

/* ============================== console sans donnée ========================== */

cas("la console ne reçoit jamais une valeur du brouillon", () => {
    const SECRET = "SECRET-PATIENT-ZZ";
    const brouillons = [
        JSON.stringify(brouillonDe({ valeurs: { nom: SECRET, prenom: { a: SECRET } }, coches: { [SECRET]: SECRET }, dessins: [[traitValide({ couleur: SECRET })]], date: SECRET })),
        JSON.stringify({ version: 2, valeurs: { nom: SECRET } }),
        "{\"nom\":\"" + SECRET + "\"",
        JSON.stringify({ version: 1, valeurs: { nom: 3 }, coches: { [SECRET]: SECRET }, dessins: [[SECRET]] })
    ];
    brouillons.forEach(function (brut) {
        const env = charger({ brouillon: brut, champs: [champ("text", "nom")], zones: 1 });
        env.c.initSauvegarde();
        if (env.elements["btn-restaurer"] && env.elements["btn-restaurer"].ecouteurs.click) {
            env.elements["btn-restaurer"].ecouteurs.click();
        }
        assert.ok(JSON.stringify(env.console.appels).indexOf(SECRET) === -1, "console : " + brut.slice(0, 40));
        const message = env.elements["zone-messages"];
        assert.ok(!message || message.textContent.indexOf(SECRET) === -1, "message : " + brut.slice(0, 40));
    });
});

/* ===================== C6-T10 : un brouillon qui ne se perd pas ================== */

/*
 * Les lignes du §4.1 du contrat et leurs cas : attendre T12a, T12b, T12d ; saisir
 * devant un proposé B1, sinon B17 ; vider à la main B15 ; « Ignorer » B2, B1, T10b ;
 * « Restaurer » B3, B4, B5, B13 et B18 ; « Nouveau bilan » B6, T12h, T12h2 ; export
 * B9 ; rechargement B1 ; onglets B7 ; stockage plein B8 ; 30 jours B10 ; saisie S
 * B14 (test_file_depots.js).
 */

// Les textes du contrat §7.2, comparés en entier.
const JOUR_MS = 24 * 3600 * 1000;
const quand = (brut) => {
    const date = new Date(JSON.parse(brut).date);
    return " du " + date.toLocaleDateString("fr-FR") + " à "
        + date.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
};
const REPRISE = (brut) => "Un bilan non terminé" + quand(brut) + " a été retrouvé.";
const DEJA_DEPOSE = (brut) => "Un bilan" + quand(brut)
    + " a été retrouvé. Il a déjà été déposé sur le PC.";
const EFFACE_LE = (depuis) => " Il sera effacé le "
    + new Date(depuis + 30 * JOUR_MS).toLocaleDateString("fr-FR") + ".";
const UN_AUTRE = " Un autre attend ensuite.";
const RESTAURE = "Bilan restauré.";
const GARDE = " Celui qui était à l'écran est gardé : touchez « Restaurer » pour y revenir.";
const EN_PARTIE = "Bilan restauré en partie : ce formulaire n'a pas toutes ses cases ou tous "
    + "ses choix. L'original reste proposé en haut de la page.";
const PAS_DE_COTE = "Le bilan à l'écran n'a pas pu être mis de côté : rien n'a été restauré. "
    + "Exportez-le, puis touchez « Nouveau bilan ».";
const PAS_RESTAURE = "La sauvegarde sur la tablette ne fonctionne pas : rien n'a été restauré.";
const SAUVEGARDE_IMPOSSIBLE = "La sauvegarde automatique ne fonctionne pas sur cet appareil. "
    + "Exportez régulièrement.";

const troisChamps = () => [champ("text", "nom"), champ("text", "prenom"), champ("checkbox", "c1")];
const photo = (valeurs, extra) => JSON.stringify(brouillonDe(
    Object.assign({ valeurs: valeurs, coches: {}, dessins: [] }, extra || {})));
const ANCIEN = photo({ nom: "Ancien" }, { date: "2026-08-22T09:30:00.000Z" });

/** Une page ouverte sur la tablette `stockage`, deux planches, horloge simulée. */
function ouvrir(stockage, champs, nbZones) {
    const env = charger({ stockage: stockage, champs: champs || troisChamps(),
                          zones: nbZones === undefined ? 2 : nbZones, horloge: true });
    env.c.initSauvegarde();
    return env;
}
const champDe = (env, id) => env.champs.find((c) => c.id === id);
/** Une frappe : le champ, l'événement, et la seconde qui suit sauf `sansAttendre`. */
function saisir(env, id, valeur, sansAttendre) {
    champDe(env, id).value = valeur;
    env.elements["form-bilan"].ecouteurs.input();
    if (!sansAttendre) env.avancer(1200);
}
const coteEntier = (stockage) => JSON.parse(stockage.valeurs.get(CLE_COTE)
                                            || "{\"surLePC\":null,\"bilans\":[]}");
const cote = (env) => coteEntier(env.stockage).bilans.map((e) => e.brut);
const nomDans = (brut) => (brut === null ? null : JSON.parse(brut).valeurs.nom);
const barreTexte = (env) => (barreVisible(env) ? env.elements["texte-brouillon"].textContent : null);
const dit = (env) => {
    const zone = env.elements["zone-messages"];
    return !zone || zone.hidden ? null : zone.textContent;
};
/** Un toucher sur un bouton de la barre : rien s'il est inactif, comme au navigateur. */
function toucher(env, id) {
    const bouton = env.elements[id];
    if (bouton.disabled) return false;
    bouton.ecouteurs.click();
    return true;
}
const restaurer = (env) => toucher(env, "btn-restaurer");
const ignorer = (env) => toucher(env, "btn-abandonner");
const nouveauBilan = (env) => toucher(env, "btn-nouveau");

cas("B1 saisir devant un proposé : il passe de côté ; au rechargement la saisie d'abord, "
        + "puis l'ancien à l'octet", () => {
    const a = ouvrir(faireStockage(ANCIEN));
    assert.strictEqual(barreTexte(a), REPRISE(ANCIEN));
    saisir(a, "nom", "Saisie");
    const saisie = a.stockage.contenu;
    assert.strictEqual(nomDans(saisie), "Saisie");
    assert.deepStrictEqual(cote(a), [ANCIEN]);
    const depuis = coteEntier(a.stockage).bilans[0].depuis;
    assert.strictEqual(barreTexte(a), REPRISE(ANCIEN) + EFFACE_LE(depuis));

    const b = ouvrir(a.stockage);
    assert.strictEqual(barreTexte(b), REPRISE(saisie) + UN_AUTRE);
    ignorer(b);
    assert.strictEqual(b.stockage.contenu, null);
    assert.deepStrictEqual(cote(b), [ANCIEN]);
    assert.strictEqual(barreTexte(b), REPRISE(ANCIEN) + EFFACE_LE(depuis));
    b.avancer(1000);
    restaurer(b);
    assert.strictEqual(champDe(b, "nom").value, "Ancien");
    assert.strictEqual(b.stockage.contenu, ANCIEN);
});

cas("B2 « Ignorer » le proposé pendant une saisie : la clé porte la saisie aussitôt", () => {
    const a = ouvrir(faireStockage(ANCIEN));
    saisir(a, "nom", "Saisie");
    ignorer(a);
    assert.strictEqual(nomDans(a.stockage.contenu), "Saisie");
    assert.deepStrictEqual(cote(a), []);
    assert.strictEqual(barreVisible(a), false);

    // Un onglet vide ignore le bilan de côté : la clé d'un autre onglet n'est pas touchée.
    const tablette = faireStockage(ANCIEN);
    const vide = ouvrir(tablette), plein = ouvrir(tablette);
    saisir(plein, "nom", "Autre");
    ignorer(vide);
    assert.strictEqual(nomDans(tablette.contenu), "Autre");
});

cas("B3 « Restaurer » sur une saisie : échange, et retour, traits compris", () => {
    for (const sansAttendre of [false, true]) {
        const proposee = photo({ nom: "Ancien" }, { dessins: [[traitValide()]] });
        const a = ouvrir(faireStockage(proposee));
        const trait = traitValide({ couleur: "#1F5C8B" });
        champDe(a, "c1").checked = true;
        a.zones[0].traits = [trait];
        a.zones[1].traits = [trait];
        saisir(a, "nom", "Saisie", sansAttendre);

        restaurer(a);
        assert.strictEqual(dit(a), RESTAURE + GARDE, "saisie " + sansAttendre);
        assert.strictEqual(champDe(a, "nom").value, "Ancien");
        assert.strictEqual(champDe(a, "c1").checked, false);
        assert.strictEqual(a.zones[1].traits.length, 0, "les traits de la saisie restent à l'écran");
        assert.strictEqual(a.stockage.contenu, proposee, "sa photo est dans la clé, telle quelle");
        assert.strictEqual(cote(a).length, 1);
        const saisie = cote(a)[0];
        assert.strictEqual(nomDans(saisie), "Saisie");
        assert.strictEqual(barreTexte(a),
                           REPRISE(saisie) + EFFACE_LE(coteEntier(a.stockage).bilans[0].depuis));
        a.avancer(30000);
        assert.strictEqual(a.stockage.contenu, proposee, "le filet ne la réécrit pas");

        restaurer(a);
        assert.strictEqual(champDe(a, "nom").value, "Saisie");
        assert.strictEqual(champDe(a, "c1").checked, true);
        egalite(a.zones[0].traits, [trait]);
        egalite(a.zones[1].traits, [trait]);
        assert.strictEqual(a.stockage.contenu, saisie);
        assert.deepStrictEqual(cote(a), [proposee]);
    }
});

cas("B4 aucune place : rien ne bouge ; une partie sans place : l'original reste proposé", () => {
    const sansPlace = photo({ nom: "", "cle-disparue": "contenu" });
    const a = ouvrir(faireStockage(sansPlace));
    champDe(a, "nom").value = "Saisie";
    restaurer(a);
    assert.strictEqual(dit(a), MESSAGE_SANS_CORRESPONDANCE);
    assert.strictEqual(champDe(a, "nom").value, "Saisie");
    assert.strictEqual(a.stockage.contenu, sansPlace);
    assert.strictEqual(a.stockage.ecritures, 0);
    assert.strictEqual(barreTexte(a), REPRISE(sansPlace));

    for (const extra of [{ valeurs: { nom: "Ancien", "cle-disparue": "contenu" } },
                         { coches: { "cle-disparue": true } },
                         { dessins: [[], [], [traitValide()]] },
                         { valeurs: { nom: "Ancien" }, coches: { nom: true } }]) {
        const partiel = photo({ nom: "Ancien" }, extra);
        const b = ouvrir(faireStockage(partiel));
        restaurer(b);
        assert.strictEqual(dit(b), EN_PARTIE, JSON.stringify(extra));
        assert.ok(/erreur/.test(b.elements["zone-messages"].className));
        b.avancer(10000);
        assert.strictEqual(dit(b), EN_PARTIE, "le message reste");
        assert.strictEqual(champDe(b, "nom").value, "Ancien");
        assert.deepStrictEqual(cote(b), [partiel], JSON.stringify(extra));
        assert.strictEqual(nomDans(b.stockage.contenu), "Ancien");
        assert.notStrictEqual(b.stockage.contenu, partiel);
        b.avancer(30000);
        assert.deepStrictEqual(cote(b), [partiel]);
        assert.strictEqual(barreVisible(b), true);
    }
});

/** Un `select` : poser une valeur qu'il ne propose pas ne choisit rien. */
function menu(id, valeurs) {
    let choisie = 0;
    const options = [""].concat(valeurs).map((v) => ({ value: v }));
    return Object.defineProperty(champ("select-one", id, { options: options, choisie: () => choisie }), "value", {
        get: () => (choisie === -1 ? "" : options[choisie].value),
        set(v) { choisie = options.findIndex((o) => o.value === String(v)); }
    });
}

cas("B29 un choix disparu du menu : « en partie », original gardé ; seul, rien ne bouge", () => {
    const formulaire = () => [champ("text", "nom"), menu("praticien", ["un", "deux"])];
    const ouvrirMenu = function (valeurs) {
        const a = charger({ horloge: true, champs: formulaire(), stockage: faireStockage(photo(valeurs)) });
        a.c.initSauvegarde();
        return a;
    };
    const present = ouvrirMenu({ nom: "Ancien", praticien: "deux" });
    restaurer(present);
    assert.strictEqual(champDe(present, "praticien").value, "deux");
    assert.strictEqual(dit(present), "Bilan restauré.");
    const sansChoix = ouvrirMenu({ nom: "Ancien", praticien: "" });
    restaurer(sansChoix);
    assert.strictEqual(dit(sansChoix), "Bilan restauré.");

    const parti = ouvrirMenu({ nom: "Ancien", praticien: "parti" });
    const original = parti.stockage.contenu;
    restaurer(parti);
    assert.strictEqual(dit(parti), EN_PARTIE);
    assert.strictEqual(champDe(parti, "nom").value, "Ancien");
    assert.strictEqual(champDe(parti, "praticien").choisie(), 0, "le menu doit montrer son option vide");
    saisir(parti, "nom", "Ancien, suite");
    parti.avancer(30000);
    assert.deepStrictEqual(cote(parti), [original]);
    assert.strictEqual(barreVisible(parti), true);

    const seul = ouvrirMenu({ nom: "", praticien: "parti" });
    const seulOriginal = seul.stockage.contenu;
    restaurer(seul);
    assert.strictEqual(dit(seul), MESSAGE_SANS_CORRESPONDANCE);
    seul.avancer(60000);
    assert.strictEqual(seul.stockage.contenu, seulOriginal);
    assert.strictEqual(barreVisible(seul), true);
});

cas("B5 restauration interrompue, puis filet : l'original est gardé", () => {
    const proposee = photo({ nom: "Ancien" }, { dessins: [[traitValide()], [traitValide()]] });
    const a = ouvrir(faireStockage(proposee));
    a.c.redessiner = function (zone) {
        if (zone.traits.length) throw new RangeError("panne");
    };
    restaurer(a);
    assert.strictEqual(dit(a), MESSAGE_ECHEC);
    a.avancer(30000);
    assert.deepStrictEqual(cote(a), [proposee]);
    assert.strictEqual(barreVisible(a), true);
});

cas("B6 « Nouveau bilan » n'efface que la saisie, jamais le proposé", () => {
    const a = ouvrir(faireStockage(ANCIEN));
    nouveauBilan(a);
    assert.strictEqual(a.stockage.contenu, ANCIEN);
    assert.strictEqual(a.stockage.retraits, 0);
    assert.strictEqual(barreTexte(a), REPRISE(ANCIEN));

    // Frappe pas encore écrite : la clé porte toujours le proposé.
    saisir(a, "nom", "Saisie", true);
    nouveauBilan(a);
    a.avancer(30000);
    assert.strictEqual(a.stockage.contenu, ANCIEN);
    assert.strictEqual(champDe(a, "nom").value, "");

    saisir(a, "nom", "Saisie");
    a.confirmer = false;
    const avant = a.stockage.contenu;
    nouveauBilan(a);
    assert.strictEqual(champDe(a, "nom").value, "Saisie");
    assert.strictEqual(a.stockage.contenu, avant);
    a.confirmer = true;
    nouveauBilan(a);
    assert.strictEqual(champDe(a, "nom").value, "");
    assert.strictEqual(a.stockage.contenu, null, "la saisie et sa photo seules");
    assert.deepStrictEqual(cote(a), [ANCIEN]);
    assert.strictEqual(barreVisible(a), true);
});

cas("B7 plusieurs onglets : chacun ne touche qu'à sa photo", () => {
    // Un onglet vide ouvert avant.
    let tablette = faireStockage();
    const vide = ouvrir(tablette);
    const autre = ouvrir(tablette);
    saisir(autre, "nom", "Autre");
    const ecrite = tablette.contenu;
    vide.avancer(60000);
    assert.strictEqual(tablette.contenu, ecrite);

    // Un onglet vidé à la main après qu'un autre a pris la clé.
    tablette = faireStockage();
    const a = ouvrir(tablette), b = ouvrir(tablette);
    saisir(a, "nom", "A");
    saisir(b, "nom", "B");
    assert.strictEqual(nomDans(tablette.contenu), "B");
    assert.deepStrictEqual(cote(a).map(nomDans), ["A"]);

    // Celui qui dort ne réécrit pas.
    const cleB = tablette.contenu, coteA = cote(a);
    a.avancer(60000);
    b.avancer(60000);
    assert.strictEqual(tablette.contenu, cleB);
    assert.deepStrictEqual(cote(a), coteA);

    saisir(a, "nom", "");
    assert.strictEqual(tablette.contenu, cleB, "la clé de B n'est pas effacée par A vide");
    assert.deepStrictEqual(cote(a), []);

    // Une seule version par onglet.
    for (let i = 0; i < 4; i += 1) {
        saisir(a, "nom", "A" + i);
        saisir(b, "nom", "B" + i);
    }
    assert.strictEqual(nomDans(tablette.contenu), "B3");
    assert.deepStrictEqual(cote(a).map(nomDans), ["A3"]);
});

cas("B8 stockage plein : rien n'est écrasé ; « Restaurer » renonce avec X1", () => {
    // À la saisie : l'ancien reste.
    const a = ouvrir(faireStockage(ANCIEN));
    a.stockage.plein = a.stockage.taille();
    saisir(a, "nom", "Saisie");
    assert.strictEqual(a.stockage.contenu, ANCIEN);
    assert.deepStrictEqual(cote(a), []);
    assert.strictEqual(dit(a), SAUVEGARDE_IMPOSSIBLE);

    // À « Restaurer » : saisie déjà écrite (la mise de côté échoue), ou pas (la sauvegarde échoue).
    for (const ecrite of [true, false]) {
        const b = ouvrir(faireStockage(ANCIEN));
        if (ecrite) saisir(b, "nom", "Saisie");
        b.stockage.plein = b.stockage.taille();
        if (!ecrite) champDe(b, "nom").value = "Saisie";
        const cle = b.stockage.contenu, deCote = cote(b);
        restaurer(b);
        assert.strictEqual(dit(b), PAS_DE_COTE, "écrite : " + ecrite);
        assert.ok(/erreur/.test(b.elements["zone-messages"].className));
        assert.strictEqual(champDe(b, "nom").value, "Saisie");
        assert.strictEqual(b.stockage.contenu, cle);
        assert.deepStrictEqual(cote(b), deCote);
        // La place revenue, la page sait toujours à qui est la clé.
        b.stockage.plein = null;
        saisir(b, "nom", "Saisie2");
        assert.deepStrictEqual(cote(b), [ANCIEN]);
        assert.strictEqual(nomDans(b.stockage.contenu), "Saisie2");
    }

    // Écran vide : il n'y a rien à exporter, le message ne le demande pas.
    const long = photo({ nom: "Ancien".repeat(20) });
    const c = ouvrir(faireStockage());
    c.stockage.valeurs.set(CLE_COTE, JSON.stringify({ surLePC: null,
        bilans: [{ brut: long, depuis: c.stockage.temps, surLePC: false }] }));
    c.c.majBarreBrouillon();
    c.stockage.plein = c.stockage.taille();
    restaurer(c);
    assert.strictEqual(dit(c), PAS_RESTAURE);
    assert.deepStrictEqual(cote(c), [long]);
    assert.strictEqual(champDe(c, "nom").value, "");
});

cas("B10 de côté : gardé 29 jours, effacé après 30, au démarrage et page ouverte", () => {
    const entree = (nom, depuis) => ({ brut: photo({ nom: nom }), depuis: depuis, surLePC: false });
    const maintenant = faireStockage().temps;
    const tablette = faireStockage();
    tablette.valeurs.set(CLE_COTE, JSON.stringify({ surLePC: null, bilans: [
        entree("Jeune", maintenant - 29 * JOUR_MS), entree("Vieux", maintenant - 31 * JOUR_MS)] }));
    const a = ouvrir(tablette);
    assert.deepStrictEqual(cote(a).map(nomDans), ["Jeune"]);
    assert.strictEqual(barreTexte(a),
                       REPRISE(cote(a)[0]) + EFFACE_LE(maintenant - 29 * JOUR_MS));

    // Horloge reculée : on garde.
    tablette.temps -= 40 * JOUR_MS;
    a.avancer(3600000);
    assert.strictEqual(cote(a).length, 1);
    tablette.temps += 40 * JOUR_MS;
    a.avancer(3600000);
    assert.strictEqual(cote(a).length, 1);
    tablette.temps += 2 * JOUR_MS;
    a.avancer(3600000);
    assert.deepStrictEqual(cote(a), []);
    assert.strictEqual(barreVisible(a), false);
});

cas("B11 un double toucher n'en efface pas deux, ni ne ramène le premier", () => {
    const deux = JSON.stringify({ surLePC: null, bilans: [
        { brut: photo({ nom: "Un" }), depuis: faireStockage().temps, surLePC: false },
        { brut: photo({ nom: "Deux" }), depuis: faireStockage().temps, surLePC: false }] });
    const a = charger({ cote: deux, champs: troisChamps(), zones: 2, horloge: true });
    a.c.initSauvegarde();
    assert.strictEqual(ignorer(a), true);
    assert.strictEqual(ignorer(a), false, "inactif");
    assert.strictEqual(a.elements["btn-restaurer"].disabled, true);
    assert.strictEqual(a.elements["btn-abandonner"].style.opacity, "0.5", "inactif, il se voit");
    assert.deepStrictEqual(cote(a).map(nomDans), ["Deux"]);
    a.avancer(999);
    assert.strictEqual(ignorer(a), false);
    a.avancer(1);
    assert.strictEqual(a.elements["btn-restaurer"].disabled, false);
    assert.strictEqual(a.elements["btn-abandonner"].style.opacity, "");
    assert.strictEqual(ignorer(a), true);
    assert.deepStrictEqual(cote(a), []);

    const b = ouvrir(faireStockage(ANCIEN));
    saisir(b, "nom", "Saisie");
    assert.strictEqual(restaurer(b), true);
    assert.strictEqual(restaurer(b), false);
    assert.strictEqual(champDe(b, "nom").value, "Ancien");
    b.avancer(1000);
    assert.strictEqual(restaurer(b), true);
});

cas("B13 « Restaurer » ne garde pas le champ d'un autre patient", () => {
    const a = ouvrir(faireStockage(ANCIEN));
    champDe(a, "prenom").value = "AutrePatient";
    champDe(a, "c1").checked = true;
    a.zones[0].traits = [traitValide()];
    restaurer(a);
    assert.strictEqual(champDe(a, "prenom").value, "");
    assert.strictEqual(champDe(a, "c1").checked, false);
    assert.strictEqual(a.zones[0].traits.length, 0);
});

cas("B15 vider les champs à la main : sa photo part, ce qui est de côté reste", () => {
    const a = ouvrir(faireStockage(ANCIEN));
    saisir(a, "nom", "Saisie");
    saisir(a, "nom", "");
    assert.strictEqual(a.stockage.contenu, null);
    assert.deepStrictEqual(cote(a), [ANCIEN]);
    assert.strictEqual(barreVisible(a), true);
});

cas("B16 la barre : plusieurs derrière, sans date, et une seconde clé illisible", () => {
    const t = faireStockage().temps;
    const bilans = [photo({ nom: "Un" }, { date: null }), photo({ nom: "Deux" }),
                    photo({ nom: "Trois" })]
        .map((brut) => ({ brut: brut, depuis: t, surLePC: false }));
    const a = charger({ cote: JSON.stringify({ surLePC: null, bilans: bilans }), horloge: true });
    a.c.initSauvegarde();
    assert.strictEqual(barreTexte(a),
                       TEXTE_SANS_DATE + EFFACE_LE(t) + " 2 autres attendent ensuite.");

    for (const illisible of ["pas du json", "null", "[]", "{\"bilans\":3}",
                             "{\"bilans\":[null,{\"brut\":4,\"depuis\":1}]}"]) {
        const b = charger({ cote: illisible, champs: troisChamps(), horloge: true });
        b.c.initSauvegarde();
        assert.strictEqual(barreVisible(b), false, illisible);
        assert.strictEqual(dit(b), null, illisible);
    }
});

cas("B17 une saisie seule : la clé, et rien de côté ; le format de la seconde clé", () => {
    const a = ouvrir(faireStockage());
    saisir(a, "nom", "Saisie");
    saisir(a, "nom", "Saisie2");
    assert.strictEqual(nomDans(a.stockage.contenu), "Saisie2");
    assert.deepStrictEqual(cote(a), []);
    assert.strictEqual(barreVisible(a), false);

    const b = ouvrir(faireStockage(ANCIEN));
    saisir(b, "nom", "Saisie");
    const garde = coteEntier(b.stockage);
    assert.deepStrictEqual(Object.keys(garde).sort(), ["bilans", "surLePC"]);
    assert.deepStrictEqual(Object.keys(garde.bilans[0]).sort(), ["brut", "depuis", "surLePC"]);
    assert.strictEqual(garde.surLePC, null);
    assert.strictEqual(garde.bilans[0].surLePC, false);
    assert.strictEqual(typeof garde.bilans[0].depuis, "number");
});

cas("B18 « Restaurer » un brouillon seul : sa photo reste telle quelle", () => {
    const a = ouvrir(faireStockage(ANCIEN));
    restaurer(a);
    assert.strictEqual(dit(a), RESTAURE);
    assert.strictEqual(barreVisible(a), false);
    a.avancer(60000);
    assert.strictEqual(a.stockage.contenu, ANCIEN);
    assert.deepStrictEqual(cote(a), []);
});

cas("B19 une panne de la barre n'est pas une panne de sauvegarde", () => {
    const a = ouvrir(faireStockage(ANCIEN));
    a.elements["barre-brouillon"] = null;
    a.c.document.getElementById = function (id) {
        if (id === "texte-brouillon") throw new TypeError("barre absente");
        return { style: {} };
    };
    champDe(a, "nom").value = "Saisie";
    assert.strictEqual(a.c.sauvegarder(), true);
    assert.strictEqual(nomDans(a.stockage.contenu), "Saisie");
});

/* ------------------------------------ B9 : « sur le PC » ----------------------------- */

/** Un export réel de la page, jusqu'à la fin ; `eteint` : le PC ne répond pas. */
async function exporter(env, eteint) {
    env.pc.eteint = !!eteint;
    await env.c.chargerCabinet();
    env.pc.eteint = false;
    await env.c.chargerCabinet();
    env.pc.eteint = !!eteint;
    await env.c.exporterBilanPDF();
    env.pc.eteint = false;
    return dit(env);
}

casAsync("B9 noté sur le PC : le texte, de côté jusqu'au rechargement ; modifié après, gardé",
         async () => {
    // Déposé.
    let a = ouvrir(faireStockage());
    champDe(a, "nom").value = "Exporte";
    assert.match(await exporter(a), /déposé sur le PC/);
    const photoExportee = a.stockage.contenu;
    assert.strictEqual(nomDans(photoExportee), "Exporte", "la photo est prise avant la capture");
    let b = ouvrir(a.stockage);
    assert.strictEqual(barreTexte(b), DEJA_DEPOSE(photoExportee));
    saisir(b, "nom", "Suivant");
    assert.strictEqual(barreTexte(b), DEJA_DEPOSE(photoExportee));
    assert.deepStrictEqual(cote(b), [photoExportee], "de côté jusqu'au rechargement");
    assert.strictEqual(coteEntier(b.stockage).bilans[0].surLePC, true);
    b.avancer(3600000);
    assert.deepStrictEqual(cote(b), [photoExportee], "page ouverte, rien ne l'efface");
    // Un second export ne fait pas oublier que le premier est sur le PC.
    b.avancer(1000);
    await exporter(b);
    b.c.majBarreBrouillon();
    assert.ok(barreTexte(b).startsWith(DEJA_DEPOSE(photoExportee)), barreTexte(b));
    let c = ouvrir(b.stockage);
    assert.deepStrictEqual(cote(c), [], "effacé à l'ouverture suivante");
    assert.strictEqual(nomDans(c.stockage.contenu), "Suivant");

    // Pas déposé : la photo n'est pas notée.
    a = ouvrir(faireStockage());
    champDe(a, "nom").value = "Exporte";
    assert.match(await exporter(a, true), /Pas encore sur le PC/);
    b = ouvrir(a.stockage);
    assert.strictEqual(barreTexte(b), REPRISE(a.stockage.contenu));
    saisir(b, "nom", "Suivant");
    c = ouvrir(b.stockage);
    assert.strictEqual(cote(c).length, 1);

    // Modifié après l'export : une autre date, gardée.
    a = ouvrir(faireStockage());
    champDe(a, "nom").value = "Exporte";
    await exporter(a);
    saisir(a, "prenom", "Ajout");
    b = ouvrir(a.stockage);
    assert.strictEqual(barreTexte(b), REPRISE(a.stockage.contenu));
    saisir(b, "nom", "Suivant");
    c = ouvrir(b.stockage);
    assert.strictEqual(cote(c).length, 1);
});

casAsync("B9b un stockage qui lève n'interrompt pas l'export", async () => {
    for (const panne of ["setItem", "getItem", "removeItem"]) {
        const a = ouvrir(faireStockage(ANCIEN));
        champDe(a, "nom").value = "Exporte";
        a.c.localStorage[panne] = function () { throw new Error("stockage désactivé"); };
        const message = await exporter(a);
        assert.ok(/déposé sur le PC/.test(message), panne + " : " + message);
        const journal = JSON.stringify(a.console.appels);
        assert.ok(journal.indexOf("Exporte") === -1 && journal.indexOf("Ancien") === -1, panne);
    }
});

/* ----------------------------- après l'audit et la revue ----------------------------- */

const BOUTONS_EXPORT = ["btn-restaurer", "btn-nouveau"];
const inactifs = (env) => BOUTONS_EXPORT.map((id) => !!env.elements[id].disabled);

casAsync("B20 pendant l'export, « Restaurer » et « Nouveau bilan » sont inertes, "
         + "et rendus à toute sortie", async () => {
    const issues = {
        succes: () => {},
        erreur: (env) => { env.c.html2canvas = () => Promise.reject(new Error("capture")); },
        refus: (env) => { env.pc.eteint = true; }          // identité jamais reçue : export refusé
    };
    for (const issue of Object.keys(issues)) {
        const a = ouvrir(faireStockage(ANCIEN));
        saisir(a, "nom", "Exporte");
        a.avancer(1000);
        const pendant = [];
        const regarder = () => {
            pendant.push(inactifs(a), restaurer(a), nouveauBilan(a),
                         a.elements["btn-nouveau"].style.opacity);
        };
        issues[issue](a);
        const capture = a.c.html2canvas;
        a.c.html2canvas = (...args) => { regarder(); return capture(...args); };
        if (issue === "refus") {
            const fetch_ = a.c.fetch;
            a.c.fetch = (url) => { regarder(); return fetch_(url); };
        } else {
            await a.c.chargerCabinet();
        }
        // Le filet et la seconde d'inactivité passent pendant l'export sans rien rendre.
        const exporte = a.c.exporterBilanPDF();
        a.avancer(1000);
        const encore = inactifs(a);
        await exporte;
        assert.deepStrictEqual(pendant.slice(0, 4), [[true, true], false, false, "0.5"], issue);
        assert.deepStrictEqual(encore, [true, true], issue);
        assert.deepStrictEqual(inactifs(a), [false, false], issue + " : rendus");
        assert.strictEqual(a.elements["btn-nouveau"].style.opacity, "", issue);
        assert.strictEqual(champDe(a, "nom").value, "Exporte", issue);
    }
});

cas("B21 un même contenu n'occupe qu'une place de côté", () => {
    const a = ouvrir(faireStockage());
    saisir(a, "nom", "Suivant");
    // Un onglet d'une version d'avant réécrit son bilan, date neuve, toutes les 15 s.
    const ancienOnglet = (n) => {
        a.stockage.contenu = photo({ nom: "Ancien" },
                                   { date: new Date(a.stockage.temps + n).toISOString() });
    };
    for (let i = 1; i <= 5; i += 1) {
        ancienOnglet(i);
        saisir(a, "nom", "Suivant" + i);
    }
    assert.deepStrictEqual(cote(a).map(nomDans), ["Ancien"]);

    // La mention « sur le PC » et la saisie gardée suivent la place.
    const garde = coteEntier(a.stockage);
    garde.bilans[0].surLePC = true;
    a.stockage.valeurs.set(CLE_COTE, JSON.stringify(garde));
    vm.runInContext("saisieDeCote = { cle: 'c', brut: " + JSON.stringify(cote(a)[0]) + " };", a.c);
    ancienOnglet(9);
    saisir(a, "nom", "Fin");
    assert.strictEqual(coteEntier(a.stockage).bilans[0].surLePC, true);
    assert.strictEqual(vm.runInContext("saisieDeCote.brut", a.c), cote(a)[0]);
});

cas("B22 restauration partielle répétée : une seule copie, et aucune promesse fausse", () => {
    const partiel = photo({ nom: "Ancien", "cle-disparue": "contenu" });
    const a = ouvrir(faireStockage(partiel));
    saisir(a, "nom", "Saisie");
    const tailles = [];
    for (let i = 0; i < 4; i += 1) {
        a.avancer(1000);
        assert.strictEqual(restaurer(a), true);
        assert.strictEqual(dit(a), EN_PARTIE);
        tailles.push(cote(a).map(nomDans).sort().join(","));
    }
    assert.deepStrictEqual(tailles, Array(4).fill("Ancien,Saisie"));
    assert.ok(barreTexte(a).endsWith(UN_AUTRE), barreTexte(a));

    // La saisie que seul l'écran gardait, restaurée deux fois, y reste protégée.
    vm.runInContext("saisieSeule = 'c';", a.c);
    a.avancer(1000);
    restaurer(a);
    assert.strictEqual(vm.runInContext("saisieSeule", a.c), "c");
    assert.strictEqual(vm.runInContext("saisieDeCote", a.c), null);
});

cas("B23 la place manque : ce que le PC a déjà la cède, jamais le reste", () => {
    const t = faireStockage().temps;
    const entree = (nom, surLePC) => ({ brut: photo({ nom: nom.repeat(30) }), depuis: t,
                                        surLePC: surLePC });
    const tablette = faireStockage();
    tablette.valeurs.set(CLE_COTE, JSON.stringify({ surLePC: null,
        bilans: [entree("Parti", true), entree("Pas", false)] }));
    const a = ouvrir(tablette);
    // La page vient de s'ouvrir : on remet le déposé, arrivé depuis.
    tablette.valeurs.set(CLE_COTE, JSON.stringify({ surLePC: null,
        bilans: [entree("Parti", true), entree("Pas", false)] }));
    saisir(a, "nom", "Un");
    tablette.plein = tablette.taille();
    saisir(a, "nom", "Un" + "u".repeat(60));
    assert.strictEqual(nomDans(tablette.contenu), "Un" + "u".repeat(60));
    assert.deepStrictEqual(cote(a).map(nomDans), ["Pas".repeat(30)]);
    assert.strictEqual(dit(a), null);

    // Plus rien qui soit sur le PC : rien n'est retiré, et l'écran le dit.
    tablette.plein = tablette.taille();
    saisir(a, "nom", "Un" + "u".repeat(600));
    assert.strictEqual(dit(a), SAUVEGARDE_IMPOSSIBLE);
    assert.deepStrictEqual(cote(a).map(nomDans), ["Pas".repeat(30)]);

    // La clé elle-même sur le PC : pas de copie à faire, la saisie prend la place.
    const depose = photo({ nom: "Parti".repeat(60) });
    const b = faireStockage(depose);
    b.valeurs.set(CLE_COTE, JSON.stringify({ surLePC: JSON.parse(depose).date, bilans: [] }));
    const c = ouvrir(b);
    b.plein = b.taille() + 100;
    saisir(c, "nom", "Neuve");
    assert.strictEqual(nomDans(b.contenu), "Neuve");
    assert.deepStrictEqual(cote(c), []);
});

cas("B24 la clé vidée par un autre onglet est récrite aussitôt par qui montre le bilan", () => {
    const tablette = faireStockage();
    const a = ouvrir(tablette);
    saisir(a, "nom", "Commun");
    const b = ouvrir(tablette);
    saisir(a, "nom", "", true);
    restaurer(b);                           // la même photo, avant la seconde de A
    a.avancer(1200);
    assert.strictEqual(tablette.contenu, null);
    b.recevoir();
    assert.strictEqual(nomDans(tablette.contenu), "Commun");

    // Récrite et non vidée, la clé ne fait rien bouger : pas de va-et-vient.
    a.recevoir();
    const ecritures = tablette.ecritures;
    saisir(a, "nom", "Autre");
    b.recevoir();
    a.recevoir();
    assert.strictEqual(tablette.ecritures, ecritures + 1);

    // À plein, la frappe en cours ne tient pas ; la photo d'avant, elle, avait sa place.
    const pleine = faireStockage();
    const c = ouvrir(pleine);
    saisir(c, "nom", "Commun");
    const d = ouvrir(pleine);
    saisir(c, "nom", "", true);
    restaurer(d);
    pleine.plein = pleine.taille();
    champDe(d, "prenom").value = "Ajout".repeat(20);
    c.avancer(1200);
    d.recevoir();
    assert.strictEqual(nomDans(pleine.contenu), "Commun");

    // Gardée de côté, la photo n'est pas reprise dans la clé quand un autre la vide.
    const deux = faireStockage();
    const e = ouvrir(deux), f = ouvrir(deux);
    saisir(e, "nom", "E");
    saisir(f, "nom", "F");
    saisir(f, "nom", "");
    e.recevoir();
    assert.strictEqual(deux.contenu, null);
    assert.deepStrictEqual(cote(e).map(nomDans), ["E"]);

    // Recouverte et non retirée : vidée ici, reprise là, puis la saisie suivante ici.
    const trois = faireStockage();
    const g = ouvrir(trois);
    saisir(g, "nom", "Commun");
    const h = ouvrir(trois);
    saisir(g, "nom", "", true);
    restaurer(h);
    saisir(g, "nom", "Suivant");
    h.recevoir();
    g.recevoir();
    assert.strictEqual(nomDans(trois.contenu), "Commun");
    assert.deepStrictEqual(cote(g).map(nomDans), ["Suivant"]);
});

cas("B24b deux écrans au même contenu ne se renvoient pas la clé", () => {
    const tablette = faireStockage();
    const a = ouvrir(tablette), b = ouvrir(tablette);
    saisir(a, "nom", "Pareil");
    saisir(b, "nom", "Pareil");
    const ecritures = tablette.ecritures;
    for (let i = 0; i < 5; i += 1) { a.recevoir(); b.recevoir(); }
    assert.strictEqual(tablette.ecritures, ecritures);
});

casAsync("B25 parti par la file après l'export, ou pendant qu'un autre onglet écrit : "
         + "noté sur le PC", async () => {
    // Le PC était éteint : la même page envoie ensuite.
    let a = ouvrir(faireStockage());
    champDe(a, "nom").value = "Exporte";
    assert.match(await exporter(a, true), /Pas encore sur le PC/);
    const exportee = a.stockage.contenu;
    await a.c.ecoulerFile();
    assert.strictEqual(barreTexte(ouvrir(a.stockage)), DEJA_DEPOSE(exportee));

    // Accusé retenu, un autre onglet met la photo de côté entre-temps : elle est marquée.
    a = ouvrir(faireStockage());
    const autre = ouvrir(a.stockage);
    champDe(a, "nom").value = "Exporte";
    let lacher;
    a.pc.retenue = new Promise((ok) => { lacher = ok; });
    await a.c.chargerCabinet();
    const fini = a.c.exporterBilanPDF();
    for (let i = 0; i < 200 && a.stockage.contenu === null; i += 1) {
        await new Promise((ok) => setImmediate(ok));
    }
    saisir(autre, "nom", "Autre");
    assert.deepStrictEqual(cote(autre).map(nomDans), ["Exporte"]);
    lacher();
    await fini;
    assert.strictEqual(coteEntier(a.stockage).bilans[0].surLePC, true);
    assert.deepStrictEqual(cote(ouvrir(a.stockage)), []);
});

/* ----------------------------------- second audit ------------------------------------ */

cas("B26 un champ ajouté depuis les brouillons : deux onglets ne se renvoient pas la clé", () => {
    const tablette = faireStockage();
    const anciens = () => [champ("text", "nom"), champ("text", "prenom")];
    const neufs = () => anciens().concat(champ("text", "ajout"));
    saisir(ouvrir(tablette, anciens()), "nom", "X");
    saisir(ouvrir(tablette, anciens()), "nom", "Y");

    // La version neuve, deux onglets : l'un restaure X, l'autre Y. Plus aucun geste ensuite.
    const a = ouvrir(tablette, neufs()), b = ouvrir(tablette, neufs());
    const restaurerJusqua = (env, nom) => {
        for (let i = 0; i < 4 && champDe(env, "nom").value !== nom; i += 1) {
            env.avancer(1000);
            restaurer(env);
        }
        assert.strictEqual(champDe(env, "nom").value, nom);
    };
    restaurerJusqua(a, "X");
    restaurerJusqua(b, "Y");

    const ecritures = tablette.ecritures;
    for (let i = 0; i < 50; i += 1) { a.recevoir(); b.recevoir(); }
    assert.ok(tablette.ecritures - ecritures <= 2, tablette.ecritures - ecritures + " écritures");
});

cas("B27 « Annuler » et « Effacer » se grisent sur une planche vide, et se dégrisent", () => {
    const a = ouvrir(faireStockage());
    const zone = a.zones[0];
    zone.boutons = [{ disabled: false, style: {} }, { disabled: false, style: {} }];
    const etats = () => zone.boutons.map((bouton) => bouton.disabled);
    a.c.redessiner(zone);
    assert.deepStrictEqual(etats(), [true, true]);
    zone.traits = [{ points: [{ x: 0.5, y: 0.5 }], couleur: "#B03A2E", epaisseur: 2 }];
    a.c.redessiner(zone);
    assert.deepStrictEqual(etats(), [false, false]);
    nouveauBilan(a);
    assert.deepStrictEqual(etats(), [true, true]);
});

cas("B28 aucune fonction de premier niveau de script.js n'est déclarée deux fois", () => {
    // La seconde remplace la première, sans un mot.
    const noms = (SOURCE_EPROUVEE.match(/^(?:async )?function\b[\s*]*[^\s(]+/gm) || [])
        .map((declaration) => declaration.replace(/^.*function[\s*]*/, ""));
    assert.ok(noms.length > 50, "déclarations lues : " + noms.length);
    assert.deepStrictEqual(noms.filter((nom, i) => noms.indexOf(nom) !== i), []);
});

/* ------------------------------- B12 : le tirage au hasard --------------------------- */

/*
 * Des gestes tirés au sort à graine fixe, sur jusqu'à trois onglets d'une même
 * tablette : saisies qui s'ajoutent sans jamais remplacer, traits, « Restaurer »,
 * « Ignorer », « Nouveau bilan », fiche vidée à la main, export déposé ou non,
 * Chrome tué, rechargement, stockage plein, jours qui passent, horloge reculée,
 * formulaire auquel il manque des cases.
 *
 * Chaque saisie porte un jeton unique. Un jeton entré dans le stockage ne doit en
 * sortir que par un geste qui le désigne, par les 30 jours, ou parce que le PC l'a.
 * BILAN_TIRAGE et BILAN_GRAINE allongent ou déplacent le tirage.
 */
const TRENTE_JOURS = 30 * 24 * 3600 * 1000;

function hasard(graine) {
    let etat = graine >>> 0;
    return function (n) {
        etat = (etat + 0x6D2B79F5) >>> 0;
        let t = etat;
        t = Math.imul(t ^ (t >>> 15), t | 1);
        t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
        return (((t ^ (t >>> 14)) >>> 0) % n);
    };
}

/** Les jetons d'une photo : « tN » dans un champ, x = N et y = -7 dans un trait. */
function jetons(brut) {
    if (typeof brut !== "string") return [];
    return (brut.match(/t\d+;/g) || []).concat(
        (brut.match(/"x":\d+,"y":-7/g) || []).map((m) => "t" + m.slice(4, -7) + ";"));
}

/** Une variable de la page, ou null si elle n'existe pas (code d'avant). */
const lire = (env, nom) => vm.runInContext(
    "typeof " + nom + " === 'undefined' ? null : " + nom, env.c);

async function tirage(source, scenarios, graine) {
    const bilan = { pertes: 0, gestes: 0, exemples: [], saisies: 0 };
    let numero = 0;
    for (let s = 0; s < scenarios; s += 1) {
        const tire = hasard(graine + s);
        const tablette = faireStockage();
        const onglets = [];
        const proteges = new Set(), rendus = new Set(), laches = new Set();
        const journal = [];
        const ouvrirOnglet = () => {
            const champs = ["f0", "f1", "f2", "f3"].map((id) => champ("text", id));
            // Un formulaire sur quatre n'a pas toutes les cases.
            const reduit = tire(4) === 0;
            const env = charger({ stockage: tablette, champs: reduit ? champs.slice(0, 3) : champs,
                                  zones: reduit ? 1 : 2, horloge: true, source: source });
            env.c.initSauvegarde();
            onglets.push(env);
        };
        const tous = (ms) => onglets.forEach((env) => env.avancer(ms));
        const ecran = (env) => jetons(JSON.stringify(env.c.collecterBilan()));
        const entrees = () => coteEntier(tablette).bilans;
        const stockes = () => jetons(tablette.contenu).concat(...entrees().map((e) => jetons(e.brut)));
        const lacher = (liste) => liste.forEach((j) => { proteges.delete(j); laches.add(j); });
        const proteger = (liste) => liste.forEach((j) => { if (!laches.has(j)) proteges.add(j); });
        const expire = (e) => tablette.temps - e.depuis >= TRENTE_JOURS;

        ouvrirOnglet();
        const longueur = 8 + tire(40);
        for (let g = 0; g < longueur; g += 1) {
            if (!onglets.length) ouvrirOnglet();
            const env = onglets[tire(onglets.length)];
            const geste = tire(20);
            journal.push(onglets.indexOf(env) + ":" + geste);
            bilan.gestes += 1;
            const avant = entrees();               // la purge peut retirer pendant le geste
            if (geste < 6) {                       // saisir, avec ou sans la seconde qui suit
                numero += 1;
                bilan.saisies += 1;
                if (geste === 5 && env.zones.length) {
                    env.zones[tire(env.zones.length)].traits.push(
                        { points: [{ x: numero, y: -7 }], couleur: "#B03A2E", epaisseur: 2 });
                } else {
                    const c = env.champs[tire(env.champs.length)];
                    c.value += "t" + numero + ";";
                }
                env.elements["form-bilan"].ecouteurs.input();
                if (tire(3)) tous(1200);
            } else if (geste === 6) {
                tous(15000);
            } else if (geste === 7 || geste === 8) {
                if (env.elements["btn-restaurer"] && barreVisible(env)) restaurer(env);
            } else if (geste === 9) {
                const bouton = env.elements["btn-abandonner"];
                if (barreVisible(env) && !bouton.disabled) {
                    // Ce que la barre montre est désigné : on le lit dans son texte.
                    const vise = jetons(lire(env, "propose"));
                    ignorer(env);
                    lacher(vise);
                }
            } else if (geste === 10 || geste === 11) {
                env.confirmer = tire(4) !== 0;
                const vise = ecran(env).concat(jetons(lire(env, "ecrit")));
                if (geste === 10) {
                    nouveauBilan(env);
                    if (env.confirmer) lacher(vise);
                } else {
                    env.champs.forEach((c) => { c.value = ""; });
                    env.zones.forEach((z) => { z.traits = []; });
                    lacher(vise);
                    env.elements["form-bilan"].ecouteurs.input();
                    if (tire(3)) tous(1200);
                }
                env.confirmer = true;
            } else if (geste === 12) {             // export, déposé ou non
                const vise = ecran(env);
                env.pc.marque = vise.join("");     // le PDF porte ce qu'il montre
                const depose = tire(3) !== 0;
                const message = await exporter(env, !depose);
                if (/déposé sur le PC/.test(message || "")) vise.forEach((j) => rendus.add(j));
            } else if (geste === 13) {             // Chrome tué, ou onglet fermé
                onglets.splice(onglets.indexOf(env), 1);
            } else if (geste === 14) {
                if (onglets.length < 3) ouvrirOnglet();
            } else if (geste === 15) {             // rechargement
                onglets.splice(onglets.indexOf(env), 1);
                ouvrirOnglet();
            } else if (geste === 16) {
                tablette.plein = tablette.plein === null ? tablette.taille() + tire(3) * 200 : null;
            } else if (geste === 17) {
                if (tire(3) === 0) {
                    tablette.temps += (tire(2) ? 31 : -40 + tire(70)) * 24 * 3600 * 1000;
                    env.avancer(3600000);
                }
            } else if (geste === 18) {
                const redessiner = env.c.redessiner;
                env.c.redessiner = function (zone) {
                    if (zone.traits.length) throw new Error("panne");
                    return redessiner(zone);
                };
                if (barreVisible(env)) restaurer(env);
                env.c.redessiner = redessiner;
            } else {
                tous(1000);
            }

            // Chaque onglet encore ouvert apprend ce que les autres ont fait.
            for (let tour = 0; tour < 3; tour += 1) onglets.forEach((e) => e.recevoir());
            if (geste === 7 || geste === 8 || geste === 18) ecran(env).forEach((j) => laches.delete(j));
            // Les 30 jours désignent aussi ; puis rien d'autre ne doit avoir disparu.
            avant.concat(entrees()).filter(expire).forEach((e) => lacher(jetons(e.brut)));
            // Ce que la file a envoyé depuis, le PC l'a aussi.
            tablette.recus.splice(0).forEach((c) => jetons(c).forEach((j) => rendus.add(j)));
            const presents = new Set(stockes());
            proteges.forEach(function (j) {
                if (presents.has(j) || rendus.has(j)) return;
                proteges.delete(j);
                bilan.pertes += 1;
                if (bilan.exemples.length < 3) {
                    bilan.exemples.push("graine " + (graine + s) + " : " + j + " perdu après "
                                        + journal.slice(-6).join(" "));
                }
            });
            proteger(jetons(tablette.contenu));
            entrees().filter((e) => !expire(e)).forEach((e) => proteger(jetons(e.brut)));
        }
    }
    return bilan;
}

casAsync("B12 tirage au hasard à graine fixe : aucun bilan perdu, et un témoin qui perd", async () => {
    const scenarios = Number(process.env.BILAN_TIRAGE || 500);
    const graine = Number(process.env.BILAN_GRAINE || 1);
    const depart = Date.now();
    const juste = await tirage(SOURCE_EPROUVEE, scenarios, graine);
    console.log("       " + scenarios + " scénarios, " + juste.gestes + " gestes, "
        + juste.saisies + " saisies, " + juste.pertes + " perte(s), "
        + Math.round((Date.now() - depart) / 1000) + " s");
    assert.strictEqual(juste.pertes, 0, juste.exemples.join("\n"));

    // Sans la mise de côté, le même tirage doit perdre : sinon il ne juge rien.
    const morceaux = SOURCE.split(MUTATIONS.G1.avant);
    assert.strictEqual(morceaux.length, 2, "motif du témoin introuvable");
    const temoin = await tirage(morceaux.join(MUTATIONS.G1.apres), 60, graine);
    console.log("       témoin sans mise de côté : " + temoin.pertes + " perte(s) sur 60 scénarios");
    assert.ok(temoin.pertes > 0, "le témoin ne perd rien");
});

/* ================================== conclusion =============================== */

// Une promesse restée en suspens laisse Node sortir sans un mot : rouge tant que
// la conclusion n'est pas atteinte.
process.exitCode = 1;
(async function () {
    for (const differe of differes) {
        try {
            await differe.corps();
            resultats.push({ nom: differe.nom, ok: true });
            console.log("ok     " + differe.nom);
        } catch (erreur) {
            rouge(differe.nom, erreur);
        }
    }
    const rouges = resultats.filter(function (r) { return !r.ok; });
    console.log("\n" + resultats.length + " cas, " + rouges.length + " en échec");
    if (rouges.length) {
        rouges.forEach(function (r) { console.log("  rouge : " + r.nom); });
        process.exit(1);
    }
    process.exitCode = 0;
})();
