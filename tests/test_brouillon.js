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

const RACINE = path.join(__dirname, "..");
const SCRIPT = path.join(RACINE, "formulaire", "script.js");
const REFERENCE_JSON = path.join(RACINE, "docs", "references-visuelles", "bilan-reference.json");

// Le commit de la production, par son SHA complet et non par l'étiquette (qui
// bouge à chaque installation). Il s'AJOUTE aux références, il ne se remplace
// pas : un brouillon commencé sur d43350a doit toujours se rouvrir.
const REFERENCE_PRODUCTION = "d43350a0cf20fef5672eadc7bcb6f67e156dc977";

const COULEUR_PAR_DEFAUT = "#B03A2E";
const EPAISSEUR_PAR_DEFAUT = 2.5;

const MESSAGE_ILLISIBLE = "Un brouillon illisible a été écarté : il ne pouvait pas être restauré.";
const MESSAGE_SANS_CORRESPONDANCE = "Ce brouillon ne correspond pas à ce formulaire : rien n'a été restauré.";
const MESSAGE_ECHEC = "La restauration du brouillon a échoué : la saisie peut être incomplète.";
const TEXTE_SANS_DATE = "Un bilan non terminé a été retrouvé.";

/* ================================= Outillage ================================= */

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
 * Contexte vm chargé avec script.js. Options :
 *   brouillon  — ce que getItem rend pour CLE_BROUILLON (chaîne ou null) ;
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
        id, value: "", hidden: true, textContent: "", className: "",
        style: {}, classList: { contains: () => false },
        ecouteurs: {},
        addEventListener(type, f) { this.ecouteurs[type] = f; }
    });
    const stockage = {
        contenu: options.brouillon === undefined ? null : options.brouillon,
        retraits: 0, ecritures: 0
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
        fetch: () => Promise.reject(new Error("fetch non simulé")),
        document: {
            addEventListener() {},
            getElementById: (id) => (options.sansBarre && id === "barre-brouillon" ? null : element(id)),
            querySelectorAll: () => champs, querySelector: () => null
        },
        window: { addEventListener() {} },
        navigator: { onLine: true },
        confirm: () => true,
        localStorage: {
            getItem(cle) {
                if (options.getItemLeve) throw new Error("stockage désactivé");
                return cle === "bilan-posturo-brouillon" ? stockage.contenu : null;
            },
            setItem(cle, valeur) { stockage.contenu = valeur; stockage.ecritures += 1; },
            removeItem() { stockage.contenu = null; stockage.retraits += 1; }
        }
    };
    vm.createContext(contexte);
    vm.runInContext(fs.readFileSync(SCRIPT, "utf8"), contexte);

    // zonesDessin est un `const` du script : seul le contexte le voit.
    const zones = vm.runInContext("zonesDessin", contexte);
    for (let i = 0; i < (options.zones || 0); i += 1) zones.push(zoneDouble());

    return {
        c: contexte, elements: elements, stockage: stockage, console: console_, zones: zones, champs: champs,
        avancer: horloge ? horloge.avancer : null
    };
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
    const neuf = charger(Object.assign({ horloge: true }, options || {}, { brouillon: env.stockage.contenu }));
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
        valeurs: { nom: "Dupont", prenom: {}, inconnu: "x" },
        coches: { c1: true, "mdc#oui": "vrai" },
        dessins: [[traitValide(), traitValide({ points: "abc" })], "zz"]
    }, champs);

    assert.strictEqual(env.elements["barre-brouillon"].hidden, false, "proposition affichée");
    cliquerRestaurer(env);

    assert.strictEqual(nom.value, "Dupont");
    assert.strictEqual(c1.checked, true);
    assert.strictEqual(prenom.value, "avant", "une valeur illisible laisse le champ intact");
    assert.strictEqual(radioOui.checked, false);
    assert.strictEqual(env.zones[0].traits.length, 1, "le trait valide est restauré");
    assert.strictEqual(env.elements["barre-brouillon"].hidden, true, "barre cachée");
    const zone = env.elements["zone-messages"];
    // prenom, mdc#oui, un trait, dessins[1] : quatre éléments ignorés.
    assert.strictEqual(zone.textContent, "Bilan restauré, sauf 4 éléments illisibles, ignorés.");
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
    assert.strictEqual(env.elements["barre-brouillon"].hidden, true);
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
    assert.strictEqual(env.elements["barre-brouillon"].hidden, false, "la barre n'est pas touchée par une saisie");

    champs[1].value = "";
    formulaire.ecouteurs.input();
    env.avancer(1200);
    assert.strictEqual(env.stockage.contenu, null, "plus rien n'est proposé : la sévérité d'avant revient");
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

cas("T12h « Nouveau bilan » confirmé efface tout de suite, et plus rien au rechargement", () => {
    const { env } = ouvrirProposeT12();
    env.c.confirm = () => true;
    env.elements["btn-nouveau"].ecouteurs.click();
    assert.strictEqual(env.stockage.contenu, null, "effacé sans attendre le filet");
    env.avancer(15000);
    assert.strictEqual(env.stockage.contenu, null);
    const neuf = recharger(env);
    environnementsT12.push(neuf);
    assert.strictEqual(barreVisible(neuf), false, "aucune proposition");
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

cas("T12l sans barre, le brouillon n'est pas protégé : il ne serait jamais levé", () => {
    // D5. Sans barre, aucun geste ne pourrait lever la protection : le brouillon
    // deviendrait éternel. Vert avant comme après ; ne mord que si le drapeau
    // est posé avant la garde `!barre || !texte`.
    const { env } = ouvrirProposeT12({ sansBarre: true });
    env.avancer(15000);
    assert.strictEqual(env.stockage.contenu, null);
    assert.strictEqual(env.stockage.retraits, 1);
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

cas("D7 restaurer qui lève malgré tout : barre cachée, message d'échec, nom d'exception seul", () => {
    const nom = champ("text", "nom");
    const env = ouvrirProposition(brouillonDe(), [nom]);
    // Seconde barrière : une exception imprévue dans restaurerBilan.
    env.c.redessiner = function () { throw new RangeError("détail avec Dupont"); };
    cliquerRestaurer(env);
    assert.strictEqual(env.elements["barre-brouillon"].hidden, true);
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

/* ================================== conclusion =============================== */

const rouges = resultats.filter(function (r) { return !r.ok; });
console.log("\n" + resultats.length + " cas, " + rouges.length + " en échec");
if (rouges.length) {
    rouges.forEach(function (r) { console.log("  rouge : " + r.nom); });
    process.exit(1);
}
