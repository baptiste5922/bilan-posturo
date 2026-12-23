/*
 * Tests de la file d'attente des dépôts (formulaire/script.js).
 *
 * La file est le filet qui garantit qu'un bilan généré finit sur le PC même
 * si le serveur du cabinet est arrêté : elle mérite d'être vérifiée, et elle
 * ne peut pas l'être par les tests Python, qui s'arrêtent au serveur.
 *
 * IndexedDB, fetch et le DOM sont simulés au strict nécessaire — assez pour
 * exercer la file, pas pour faire tourner le formulaire entier.
 *
 *     node tests/test_file_depots.js
 *     node tests/test_file_depots.js --mutation J1     (J1 à J9, K1 à K11)
 */

const fs = require("fs"), vm = require("vm"), assert = require("assert");
const path = require("path");

const SCRIPT = path.join(__dirname, "..", "formulaire", "script.js");

const { faireIndexedDB } = require("./outils/faux_indexeddb.js");

// Chaque mutation défait une promesse dans la source chargée en mémoire, jamais
// sur le disque : la suite doit alors rougir sur les cas annoncés (C6-T11).
const MUTATIONS = {
    J1: { attendu: "T1", quoi: "la file conclut au succès de la requête",
          avant: "transaction.oncomplete = function () { resoudre(requete.result); };",
          apres: "requete.onsuccess = function () { resoudre(requete.result); };" },
    J2: { attendu: "T2", quoi: "une file illisible passe pour vide",
          avant: "return magasin.getAll();\n    }) || [];",
          apres: "return magasin.getAll();\n    }).catch(function () { return []; }) || [];" },
    J3: { attendu: "R1r", quoi: "« Réessayer » remplace le R3 de sa tournée",
          avant: "} else if (tournee.refuses) {", apres: "} else if (false) {" },
    J4: { attendu: "T5", quoi: "la file n'est lue qu'une fois par tournée",
          avant: "const entree = entrees.find(function (e) { return !tentes.has(e.id); });",
          apres: "tentes.premiere = tentes.premiere || entrees;\n"
               + "        const entree = tentes.premiere.find(function (e) { return !tentes.has(e.id); });" },
    J5: { attendu: "T5", quoi: "le second appel de l'export est retiré",
          avant: "if (!tournee.resultats[id] && !tournee.cause && !tournee.illisible) {",
          apres: "if (false) {" },
    J6: { attendu: "T4", quoi: "l'export lit le fichier de la tournée, pas de son bilan",
          avant: "if (tournee.resultats[id]) return tournee.resultats[id];",
          apres: "if (tournee.fichier) return { etat: \"depose\", fichier: tournee.fichier };\n"
               + "    if (tournee.resultats[id]) return tournee.resultats[id];" },
    J7: { attendu: "T8", quoi: "la minuterie n'est annulée que pour un message passager",
          avant: "clearTimeout(annoncer.minuterie);\n    if (!persistant) {",
          apres: "if (!persistant) {\n        clearTimeout(annoncer.minuterie);" },
    J8: { attendu: "F1", quoi: "le message d'attente survit au départ du bilan",
          avant: "else actualiserAttente(tournee, entrees);", apres: "" },
    J9: { attendu: "T10", quoi: "/sante n'est pas interrogée",
          avant: "const repond = await serveurRepond();", apres: "const repond = false;" },
    // La liste « à transférer » (§7.5) : K1 à K7 pour les décisions N1 à N7.
    K1: { attendu: "A2b", quoi: "la liste ne survit pas à la page",
          avant: "localStorage.setItem(CLE_A_TRANSFERER, JSON.stringify(liste));", apres: "" },
    K2: { attendu: "A1", quoi: "la barre ignore la liste",
          avant: "if (copies) phrases.push(phraseATransferer(copies));", apres: "" },
    K3: { attendu: "L1", quoi: "« C'est fait » vide toute la liste",
          avant: "return !vus.includes(e.id);", apres: "return false;" },
    K4: { attendu: "A2c", quoi: "F2 sans que chaque bilan visé ait été déposé",
          avant: "attente.ids.length ? \"Plus aucun", apres: "false ? \"Plus aucun" },
    K5: { attendu: "A3c", quoi: "R3 recouvre E4, E5, E7 et E8",
          avant: "if (nouveaux.length && !bandeauTenu())", apres: "if (nouveaux.length)" },
    K6: { attendu: "N6", quoi: "E5 et E7 ne sont pas remplacés",
          avant: "annoncer.tenu = tenu;",
          apres: "if (tenu) annoncer.attente = null;\n    annoncer.tenu = tenu;" },
    K7: { attendu: "A7", quoi: "un refusé bloqué est compté en attente",
          avant: "return !refusConnus.has(e.id)\n            && !", apres: "return !" },
    K8: { attendu: "N4", quoi: "une file illisible passe pour vide en fin de tournée",
          avant: "if (tournee.restants !== 0) return;", apres: "if (tournee.restants) return;" },
    K9: { attendu: "A7", quoi: "une entrée refusée et bloquée est renvoyée",
          avant: "if (refusConnus.has(entree.id)) {", apres: "if (false) {" },
    K10: { attendu: "L2", quoi: "le nom est écrit dans le stockage",
           avant: "{ id: id, date: deja", apres: "{ id: id, nom: nom, date: deja" },
    K11: { attendu: "A2a", quoi: "la liste d'un autre onglet est ignorée",
           avant: "window.addEventListener(\"storage\", function (evenement) {",
           apres: "window.addEventListener(\"rien\", function (evenement) {" }
};

/** La source à éprouver : celle du dépôt, ou mutée par `--mutation`. */
function lireSource() {
    const source = fs.readFileSync(SCRIPT, "utf8");
    const [option, nom] = process.argv.slice(2);
    if (option === undefined) return source;
    const mutation = MUTATIONS[nom];
    if (option !== "--mutation" || !mutation) {
        console.log("Usage : node tests/test_file_depots.js [--mutation "
                  + Object.keys(MUTATIONS).join("|") + "]");
        process.exit(2);
    }
    const morceaux = source.split(mutation.avant);
    if (morceaux.length !== 2) {
        console.log("Mutation inapplicable : le motif figure " + (morceaux.length - 1) + " fois.");
        process.exit(2);
    }
    console.log("MUTATION " + nom + " : " + mutation.quoi + " (doit rougir : "
              + mutation.attendu + ")");
    return morceaux.join(mutation.apres);
}

const SOURCE = lireSource();

// Les minuteries longues (messages, délais d'envoi et de sonde) n'avancent que
// quand le test le dit ; les courtes restent celles de Node.
function faireHorloge() {
    let maintenant = 0;
    const prevues = new Set();
    return {
        setTimeout(f, ms) {
            if (!(ms >= 1000)) return setTimeout(f, ms);
            const prevue = { f: f, a: maintenant + ms };
            prevues.add(prevue);
            return prevue;
        },
        clearTimeout(prevue) {
            if (!prevues.delete(prevue)) clearTimeout(prevue);
        },
        avancer(ms) {
            const fin = maintenant + ms;
            for (;;) {
                const due = [...prevues].filter((p) => p.a <= fin).sort((a, b) => a.a - b.a)[0];
                if (!due) break;
                maintenant = due.a;
                prevues.delete(due);
                due.f();
            }
            maintenant = fin;
        }
    };
}

/**
 * Le `localStorage` d'une tablette : partagé par ses onglets, et qui prévient
 * les AUTRES par l'événement `storage`, comme un navigateur.
 */
function faireStockage() {
    const valeurs = new Map();
    const onglets = new Set();
    const stockage = {
        valeurs, ecrits: [], panne: false,
        fermer(onglet) { onglets.delete(onglet); },
        pour(onglet) {
            onglets.add(onglet);
            const prevenir = (cle) => onglets.forEach((autre) => {
                if (autre !== onglet) autre.ecouteurs.forEach((f) => f({ key: cle }));
            });
            return {
                getItem: (cle) => (valeurs.has(cle) ? valeurs.get(cle) : null),
                setItem(cle, valeur) {
                    if (stockage.panne) throw new Error("QuotaExceededError");
                    valeurs.set(cle, String(valeur));
                    stockage.ecrits.push([cle, String(valeur)]);
                    prevenir(cle);
                },
                removeItem(cle) { valeurs.delete(cle); prevenir(cle); }
            };
        }
    };
    return stockage;
}

/** De quoi aller jusqu'au bout d'un export : champs, capture, PDF, tablette. */
function charger(reponsesFetch, commun = {}) {
    const onglet = { ecouteurs: [] };
    const stockage = commun.stockage || faireStockage();
    const elements = {};
    const element = (id) => (elements[id] = elements[id] || {
        id, value: "", hidden: true, textContent: "", className: "", disabled: false,
        style: {}, classList: { contains: () => false }, children: [],
        appendChild(enfant) { this.children.push(enfant); this.textContent += enfant.textContent || ""; },
        addEventListener(type, f) { this["on" + type] = f; },
        getBoundingClientRect: () => ({ top: 0, bottom: 100, left: 0, right: 100, width: 100, height: 100 }),
        querySelectorAll() { return [this]; }
    });
    const horloge = faireHorloge();
    const tablette = { echec: false, sorties: 0 };
    const canvas = () => ({
        width: 100, height: 100,
        getContext: () => ({ fillStyle: "", fillRect() {}, drawImage() {} }),
        toDataURL: () => "data:image/jpeg;base64,"
    });
    const contexte = {
        console: { log() {}, warn() {}, error() {} },
        setTimeout: horloge.setTimeout, clearTimeout: horloge.clearTimeout,
        setInterval: () => 0, Promise, Date, JSON, Math, AbortController,
        fetch: reponsesFetch,
        indexedDB: commun.base || faireIndexedDB(),
        getComputedStyle: () => ({ getPropertyValue: () => "#FFFFFF", backgroundColor: "#FFFFFF" }),
        html2canvas: () => Promise.resolve(canvas()),
        document: { addEventListener() {}, getElementById: element,
                    documentElement: {}, body: {},
                    createElement: (tag) => (tag === "canvas" ? canvas() : element("cree-" + tag)),
                    querySelectorAll: () => [], querySelector: () => null },
        window: {
            addEventListener(type, f) { if (type === "storage") onglet.ecouteurs.push(f); },
            isSecureContext: true,
            jspdf: { jsPDF: function () {
                tablette.sorties += 1;
                const octets = "%PDF-" + tablette.sorties;
                return {
                    addPage() {}, setFillColor() {}, rect() {}, addImage() {},
                    setFontSize() {}, setTextColor() {}, text() {},
                    output: () => octets,
                    save() { if (tablette.echec) throw new Error("copie refusée"); }
                };
            } }
        },
        navigator: { onLine: true },
        localStorage: stockage.pour(onglet),
        btoa: (s) => Buffer.from(s, "binary").toString("base64"),
        unescape, encodeURIComponent
    };
    vm.createContext(contexte);
    vm.runInContext(SOURCE, contexte);
    contexte._elements = elements;
    contexte._horloge = horloge;
    contexte._tablette = tablette;
    contexte._onglet = onglet;
    return contexte;
}

const reponse = (statut, corps) => Promise.resolve({
    ok: statut >= 200 && statut < 300, status: statut,
    json: () => Promise.resolve(corps)
});

(async () => {
    // 1. Serveur joignable : la file se vide, la barre reste masquée.
    let c = charger(() => reponse(200, { ok: true, fichier: "Bilan_a.pdf" }));
    assert.ok(await c.mettreEnFile("pdf-a", "Bilan_a.pdf"));
    let bilan = await c.ecoulerFile();
    assert.deepStrictEqual([bilan.envoyes, bilan.restants, bilan.fichier],
                           [1, 0, "Bilan_a.pdf"]);
    assert.strictEqual(c._elements["barre-attente"].hidden, true);
    console.log("1. dépôt nominal : file vidée");

    // 2. Serveur injoignable : le bilan reste en file, la barre s'affiche.
    let joignable = false;
    c = charger(() => joignable
        ? reponse(200, { ok: true, fichier: "Bilan_b.pdf" })
        : Promise.reject(new TypeError("Failed to fetch")));
    await c.mettreEnFile("pdf-b", "Bilan_b.pdf");
    bilan = await c.ecoulerFile();
    assert.deepStrictEqual([bilan.envoyes, bilan.restants], [0, 1]);
    assert.strictEqual(c._elements["barre-attente"].hidden, false);
    assert.match(c._elements["texte-attente"].textContent, /1 bilan en attente/);
    console.log("2. serveur éteint : bilan conservé, barre affichée");

    // 3. Le serveur revient : le même bilan part sans nouvelle saisie.
    joignable = true;
    bilan = await c.ecoulerFile();
    assert.deepStrictEqual([bilan.envoyes, bilan.restants], [1, 0]);
    assert.strictEqual(c._elements["barre-attente"].hidden, true);
    console.log("3. serveur revenu : dépôt rattrapé automatiquement");

    // 4. Refus définitif : retiré de la file, jamais rejoué en boucle.
    let appels = 0;
    c = charger(() => { appels++; return reponse(400, { erreur: "Le fichier reçu n'est pas un PDF" }); });
    await c.mettreEnFile("pas-un-pdf", "Bilan_c.pdf");
    bilan = await c.ecoulerFile();
    assert.deepStrictEqual([bilan.refuses, bilan.restants], [1, 0]);
    await c.ecoulerFile();
    assert.strictEqual(appels, 1, "un refus définitif ne doit pas être rejoué");
    console.log("4. refus définitif : retiré, non rejoué");

    // 5. Erreur serveur récupérable (disque plein) : conservé.
    c = charger(() => reponse(500, { erreur: "Écriture impossible sur le PC" }));
    await c.mettreEnFile("pdf-d", "Bilan_d.pdf");
    bilan = await c.ecoulerFile();
    assert.deepStrictEqual([bilan.refuses, bilan.restants], [0, 1]);
    console.log("5. erreur 500 : conservé pour un nouvel essai");

    // 6. Écoulements concurrents : un seul envoi, pas de doublon.
    let envois = 0;
    c = charger(() => { envois++; return new Promise((r) => setTimeout(
        () => r({ ok: true, status: 200, json: () => Promise.resolve({ ok: true, fichier: "Bilan_e.pdf" }) }), 20)); });
    await c.mettreEnFile("pdf-e", "Bilan_e.pdf");
    await Promise.all([c.ecoulerFile(), c.ecoulerFile(), c.ecoulerFile()]);
    assert.strictEqual(envois, 1, "le même bilan a été déposé " + envois + " fois");
    console.log("6. écoulements simultanés : aucun doublon");

    // 7. Plusieurs en attente : on n'insiste pas après le premier échec réseau.
    let tentatives = 0;
    c = charger((url) => {
        if (url === "/depot") tentatives++;
        return Promise.reject(new TypeError("Failed to fetch"));
    });
    for (const n of ["f", "g", "h"]) await c.mettreEnFile("pdf-" + n, "Bilan_" + n + ".pdf");
    bilan = await c.ecoulerFile();
    assert.strictEqual(bilan.restants, 3);
    assert.strictEqual(tentatives, 1, tentatives + " tentatives au lieu d'une");
    assert.match(c._elements["texte-attente"].textContent, /3 bilans en attente/);
    console.log("7. file multiple : une seule tentative, accord du pluriel");

    await casC6T11();

    if (echecs.length) throw new Error(echecs.length + " cas en échec : " + echecs.join(" ; "));
    console.log("\nTout est vert.");
})().catch((e) => { console.error("ÉCHEC :", e.message); process.exit(1); });

/* ===================== C6-T11 : une file qui dit vrai ===================== */

// Les textes du contrat C6-T11 §7.2, comparés en entier.
const T = "Bilan téléchargé sur la tablette";
const COPIE_PERDUE = "La copie sur la tablette a échoué";
const E1 = (fichier) => T + " et déposé sur le PC : " + fichier;
const PARTIRA = " Il partira tout seul : laissez cette page ouverte.";
const E2 = (cause) => T + ". Pas encore sur le PC : " + cause[0] + "." + PARTIRA + cause[1];
const E3 = (motif) => T + ", mais le PC l'a refusé (" + motif + "). Il n'est pas sur le PC et ne "
    + "partira pas tout seul : transférez le PDF de la tablette à la main.";
const E4 = (cause) => T + ". Il n'est pas sur le PC et ne partira pas tout seul : " + cause[0]
    + ". Ne fermez pas cette page. Vérifiez que le PDF s'ouvre sur la tablette, puis "
    + "transférez-le à la main.";
const E5 = (cause, debut = T) => debut + ". Pas encore sur le PC : " + cause[0]
    + ". Il est gardé dans la tablette : fermez complètement le navigateur, puis rouvrez "
    + "le formulaire.";
const E6 = (fichier) => "Bilan déposé sur le PC : " + fichier
    + ". La copie sur la tablette a échoué.";
const E7 = (cause) => "La copie sur la tablette a échoué, et le bilan n'est pas encore sur le PC : "
    + cause[0] + "." + PARTIRA + cause[1];
const E8 = "Le bilan n'est enregistré nulle part : ni sur le PC, ni sur la tablette. Votre saisie "
    + "est toujours à l'écran : ne fermez pas cette page et prévenez le support.";
const R1 = "Plus aucun bilan en attente d'envoi.";
const R2_UN = (cause) => "Le bilan est toujours en attente : " + cause[0] + "." + cause[1];
const R2_PLUSIEURS = (cause) => "Les bilans sont toujours en attente : " + cause[0] + "." + cause[1];
const R3_UN = (nom, motif) => "Le PC a refusé un bilan : " + nom + " (" + motif + "). Il n'est pas "
    + "sur le PC et ne partira pas tout seul : transférez le PDF de la tablette à la main.";
const R3_PLUSIEURS = (noms) => "Le PC a refusé " + noms.length + " bilans : " + noms.join(", ")
    + ". Ils ne sont pas sur le PC et ne partiront pas tout seuls : transférez les PDF de la "
    + "tablette à la main.";
const R4 = "La liste des bilans en attente ne peut pas être lue : certains ne sont peut-être pas "
    + "sur le PC. Fermez complètement le navigateur, puis rouvrez le formulaire. N'effacez pas "
    + "les données du navigateur. Si ce message revient, prévenez le support.";
const F1 = (fichier) => "Le bilan en attente est maintenant sur le PC : " + fichier;
const F2 = "Les bilans en attente sont maintenant sur le PC.";
const BARRE_ILLISIBLE = "Bilans en attente : liste illisible. Certains ne sont peut-être pas "
    + "sur le PC.";
const EN_ATTENTE = (n) => (n === 1
    ? "1 bilan en attente d'envoi vers le PC. Il partira automatiquement."
    : n + " bilans en attente d'envoi vers le PC. Ils partiront automatiquement.");
const A_TRANSFERER = (n) => (n === 1
    ? "1 bilan n'est pas sur le PC et ne partira pas tout seul : transférez le PDF de la "
      + "tablette à la main."
    : n + " bilans ne sont pas sur le PC et ne partiront pas tout seuls : transférez les PDF de "
      + "la tablette à la main.");
const NULLE_PART = (n) => (n === 1
    ? "1 bilan n'est enregistré nulle part : ni sur le PC, ni sur la tablette."
    : n + " bilans ne sont enregistrés nulle part : ni sur le PC, ni sur la tablette.");
const LISTE = (...noms) => "Pas sur le PC, à transférer depuis la tablette : " + noms.join(", ") + ".";
const LISTE_NULLE_PART = (...noms) => "Ni sur le PC, ni sur la tablette : " + noms.join(", ") + ".";
const SANS_NOM = /bilan du \d{2}\/\d{2} à \d{2}:\d{2}/;
const CLE_LISTE = "bilan-posturo-a-transferer";

// [phrase, geste]
const MUET = ["le PC ne répond pas", " Vérifiez que le PC est allumé."];
const COUPURE = ["la connexion a été coupée pendant l'envoi", ""];
const DELAI = ["le PC n'a pas confirmé à temps", ""];
const IDENTIFIANTS = ["le PC demande l'identifiant et le mot de passe",
                      " Touchez « Réessayer maintenant », puis saisissez-les."];
const ECRITURE = ["le PC n'arrive pas à enregistrer le fichier",
                  " Prévenez le support si cela dure."];
const AUTRE = ["le PC a répondu par une erreur", " Prévenez le support si cela dure."];

const MOTIF = "Le fichier reçu n'est pas un PDF";
const nomDe = (patient) => "Bilan_2030-01-15_" + patient + ".pdf";
const CABINET = { praticien: "Praticien fictif", adresse: "1 rue de l'Essai",
                  courriel: "", telephone: "", convention_nommage: "" };

const coupure = () => Promise.reject(new TypeError("Failed to fetch"));
/** Le PC a pris la connexion et ne répond jamais : seul l'abandon y met fin. */
const sansReponse = (options) => new Promise((ok, non) => {
    options.signal.addEventListener("abort", () => {
        const erreur = new Error("abandon");
        erreur.name = "AbortError";
        non(erreur);
    });
});
const accepte = (nom) => reponse(200, { ok: true, fichier: nom });
const refuse = () => reponse(400, { erreur: MOTIF });

/**
 * Un PC et une tablette. `pc.depot(nom, options)` et `pc.sante(options)` se
 * remplacent ; par défaut le PC accepte tout. `commun` : un autre onglet de la
 * même tablette, ou le même après rechargement.
 */
async function poste(commun) {
    const pc = commun ? commun.pc : { depots: [], sondes: 0, depot: accepte,
                                      sante: () => reponse(200, {}) };
    const stockage = commun ? commun.stockage : faireStockage();
    const c = charger((url, options) => {
        if (url === "/cabinet") return reponse(200, CABINET);
        if (url === "/sante") { pc.sondes += 1; return pc.sante(options); }
        if (url === "/depot") {
            const nom = Buffer.from(options.headers["X-Fichier"], "base64").toString("utf8");
            pc.depots.push(nom);
            return pc.depot(nom, options);
        }
        return reponse(404, {});
    }, { base: commun && commun.base, stockage });
    await c.chargerCabinet();
    c.appliquerCabinet();
    c.document.getElementById("date-bilan").value = "2030-01-15";
    pc.eteindre = () => { pc.depot = coupure; pc.sante = coupure; };
    pc.allumer = () => { pc.depot = accepte; pc.sante = () => reponse(200, {}); };
    return { c, pc, base: c.indexedDB, stockage };
}

/** La page ouverte : la file câblée, et sa première tournée finie. */
async function demarrer(tablette) {
    tablette.c.initFileDepots();
    await tablette.c.ecoulerFile();
    return tablette;
}

async function recharger(tablette) {
    tablette.stockage.fermer(tablette.c._onglet);
    return demarrer(await poste(tablette));
}

/** Le bouton de la liste, créé par le script dans la barre ; null s'il ne se voit pas. */
const boutonListe = (c) => c._elements["barre-attente"].children[0];
const libelle = (c) => (barre(c) === null || boutonListe(c).hidden
    ? null : boutonListe(c).textContent);
const reessayerVisible = (c) => barre(c) !== null && !c._elements["btn-reessayer"].hidden;
const toucherListe = (c) => boutonListe(c).onclick();

function vu(c) {
    const zone = c._elements["zone-messages"];
    return !zone || zone.hidden ? null : zone.textContent;
}
const aspect = (c) => c._elements["zone-messages"].className.replace("message ", "");
const barre = (c) => (c.document.getElementById("barre-attente").hidden
    ? null : c.document.getElementById("texte-attente").textContent);
const fileDe = (base) => [...(base._magasins["file-depots"] || new Map()).values()];
const nomsEnFile = (base) => fileDe(base).map((e) => e.nom);

async function exporter(c, patient) {
    c.document.getElementById("nom").value = patient;
    await c.exporterBilanPDF();
    return vu(c);
}

/** Message, aspect, et s'il tient dix secondes ou s'efface de lui-même. */
function attendu(c, texte, type, reste = type !== "succes") {
    assert.strictEqual(vu(c), texte);
    assert.strictEqual(aspect(c), type);
    c._horloge.avancer(10000);
    assert.strictEqual(vu(c), reste ? texte : null, reste ? "le message reste" : "il s'efface");
}

/** « Réessayer maintenant », jusqu'à la fin de son traitement. */
async function reessayer(c) {
    const bouton = c.document.getElementById("btn-reessayer");
    if (!bouton.onclick) c.initFileDepots();
    await bouton.onclick();
}

async function jusqua(condition) {
    for (let i = 0; i < 500; i += 1) {
        if (condition()) return;
        await new Promise((r) => setTimeout(r, 1));
    }
    throw new Error("condition jamais atteinte : " + condition);
}

/** Retient la réponse d'une opération une fois ; `lacher()` la laisse venir. */
function retenue() {
    let lacher;
    const promesse = new Promise((ok) => { lacher = ok; });
    return { promesse, lacher };
}

const echecs = [];
async function cas(nom, essai) {
    let garde;
    try {
        await Promise.race([essai(), new Promise((ok, non) => {
            garde = setTimeout(() => non(new Error("le cas ne se termine pas")), 5000);
        })]);
        console.log("ok - " + nom);
    } catch (erreur) {
        echecs.push(nom.split(" ")[0]);
        console.log("ÉCHEC - " + nom + "\n    " + String(erreur.message).split("\n").join("\n    "));
    } finally {
        clearTimeout(garde);
    }
}

async function casC6T11() {
    await cas("T1 écriture abandonnée après le succès de la requête : rien n'est en file, "
            + "et l'écran le dit", async () => {
        const { c, pc, base } = await poste();
        base._pannes.add = "commit";
        assert.strictEqual(await c.mettreEnFile("%PDF", nomDe("a")), null);
        assert.deepStrictEqual(fileDe(base), []);

        pc.eteindre();
        await exporter(c, "Eteint");
        attendu(c, E4(MUET), "erreur");

        pc.allumer();
        await exporter(c, "Allume");
        attendu(c, E1(nomDe("Allume")), "succes");
    });

    await cas("T2 file illisible : ni vide, ni « tout est déposé »", async () => {
        const { c, pc, base } = await poste();
        await c.mettreEnFile("%PDF", nomDe("Ancien"));
        base._pannes.getAll = "requete";

        const tournee = await c.ecoulerFile();          // reprise sans geste
        assert.deepStrictEqual([tournee.illisible, tournee.restants], [true, null]);
        assert.strictEqual(barre(c), BARRE_ILLISIBLE);
        assert.strictEqual(vu(c), null, "une reprise ne parle que par la barre");
        assert.deepStrictEqual(pc.depots, []);

        await reessayer(c);
        attendu(c, R4, "erreur");
        assert.strictEqual(barre(c), BARRE_ILLISIBLE);

        // À l'export : dépôt direct, puis l'entrée de CE bilan est retirée.
        await exporter(c, "Direct");
        attendu(c, E1(nomDe("Direct")), "succes");
        assert.deepStrictEqual(nomsEnFile(base), [nomDe("Ancien")]);

        pc.eteindre();
        await exporter(c, "Garde");
        attendu(c, E5(MUET), "erreur");
        assert.deepStrictEqual(nomsEnFile(base), [nomDe("Ancien"), nomDe("Garde")],
                               "un envoi qui échoue ne retire rien");

        pc.allumer();
        pc.depot = refuse;
        await exporter(c, "Refuse");
        attendu(c, E3(MOTIF), "erreur");
        assert.deepStrictEqual(nomsEnFile(base), [nomDe("Ancien"), nomDe("Garde")],
                               "un refus définitif quitte la file");
    });

    await cas("T3 refus définitif à la reprise : le bilan est nommé, sans geste comme avec", async () => {
        let { c, pc, base } = await poste();
        await c.mettreEnFile("x", nomDe("Un"));
        pc.depot = refuse;
        c.annoncer("Bilan restauré.", "succes");
        await c.ecoulerFile();
        attendu(c, R3_UN(nomDe("Un"), MOTIF), "erreur");
        assert.deepStrictEqual(fileDe(base), []);

        // Avec le geste, à deux.
        ({ c, pc } = await poste());
        await c.mettreEnFile("x", nomDe("Un"));
        await c.mettreEnFile("y", nomDe("Deux"));
        pc.depot = () => reponse(413, { erreur: "Fichier trop volumineux" });
        await reessayer(c);
        attendu(c, R3_PLUSIEURS([nomDe("Un"), nomDe("Deux")]), "erreur");

        // Refusé à une tournée, le reste part au geste suivant : la barre garde le refus.
        ({ c, pc } = await poste());
        await c.mettreEnFile("x", nomDe("Refuse"));
        await c.mettreEnFile("y", nomDe("Attend"));
        pc.depot = (nom) => (nom === nomDe("Refuse") ? refuse() : coupure());
        await c.ecoulerFile();
        attendu(c, R3_UN(nomDe("Refuse"), MOTIF), "erreur");
        pc.allumer();
        await reessayer(c);
        attendu(c, R1, "succes");
        assert.strictEqual(barre(c), A_TRANSFERER(1));
    });

    await cas("T4 le message de l'export porte sur ce bilan, la barre garde les autres", async () => {
        // Ancien refusé, bilan du jour déposé.
        let { c, pc } = await poste();
        await c.mettreEnFile("x", nomDe("Ancien"));
        pc.depot = (nom) => (nom === nomDe("Ancien") ? refuse() : accepte(nom));
        await exporter(c, "Jour");
        attendu(c, E1(nomDe("Jour")), "succes");
        assert.strictEqual(barre(c), A_TRANSFERER(1));

        // Ancien déposé, bilan du jour refusé : un seul bilan dans la liste.
        ({ c, pc } = await poste());
        await c.mettreEnFile("x", nomDe("Ancien"));
        pc.depot = (nom) => (nom === nomDe("Ancien") ? accepte(nom) : refuse());
        await exporter(c, "Jour");
        attendu(c, E3(MOTIF), "erreur");
        assert.strictEqual(barre(c), A_TRANSFERER(1));

        // Ancien refusé, bilan du jour en attente, puis parti.
        ({ c, pc } = await poste());
        await c.mettreEnFile("x", nomDe("Ancien"));
        pc.depot = (nom) => (nom === nomDe("Ancien") ? refuse() : coupure());
        await exporter(c, "Jour");
        attendu(c, E2(COUPURE), "avertissement");
        assert.strictEqual(barre(c), EN_ATTENTE(1) + " " + A_TRANSFERER(1));
        pc.allumer();
        await c.ecoulerFile();
        attendu(c, F1(nomDe("Jour")), "succes");
        assert.strictEqual(barre(c), A_TRANSFERER(1));
    });

    await cas("T5 un bilan ajouté pendant une tournée part avec elle", async () => {
        let { c, pc, base } = await poste();
        const envoi = retenue();
        pc.depot = (nom) => (nom === nomDe("Vieux")
            ? envoi.promesse.then(() => accepte(nom)) : accepte(nom));
        await c.mettreEnFile("x", nomDe("Vieux"));
        const tournee = c.ecoulerFile();
        await jusqua(() => pc.depots.length === 1);
        await c.mettreEnFile("y", nomDe("Neuf"));
        envoi.lacher();
        const bilan = await tournee;
        assert.deepStrictEqual([bilan.envoyes, bilan.restants], [2, 0]);
        assert.deepStrictEqual(Object.values(bilan.resultats).map((r) => r.fichier),
                               [nomDe("Vieux"), nomDe("Neuf")]);

        // Ajouté juste après la dernière lecture : un second appel le prend, avec
        // ce qu'un autre onglet a mis en file entre-temps.
        ({ c, pc, base } = await poste());
        const lecture = retenue();
        base._retenir = (operation) => {
            if (operation !== "getAll") return null;
            base._retenir = null;
            return lecture.promesse;
        };
        const perimee = c.ecoulerFile();
        const exporte = exporter(c, "Neuf");
        await jusqua(() => fileDe(base).length === 1);
        await c.mettreEnFile("y", nomDe("AutreOnglet"));
        lecture.lacher();
        await perimee;
        await exporte;
        attendu(c, E1(nomDe("Neuf")), "succes");
        assert.deepStrictEqual(pc.depots, [nomDe("Neuf"), nomDe("AutreOnglet")]);
        assert.deepStrictEqual(fileDe(base), []);
    });

    await cas("T6 retrait impossible après un dépôt : un seul envoi par tournée", async () => {
        const { c, pc, base } = await poste();
        await c.mettreEnFile("x", nomDe("Un"));
        await c.mettreEnFile("y", nomDe("Deux"));
        base._pannes.delete = "requete";
        const tournee = await c.ecoulerFile();
        assert.deepStrictEqual([tournee.envoyes, tournee.restants], [2, 0]);
        assert.deepStrictEqual(pc.depots, [nomDe("Un"), nomDe("Deux")]);
        assert.strictEqual(barre(c), null);

        pc.depots.length = 0;
        await exporter(c, "Jour");
        attendu(c, E1(nomDe("Jour")), "succes");
        assert.deepStrictEqual(pc.depots, [nomDe("Un"), nomDe("Deux"), nomDe("Jour")]);
    });

    await cas("T7 un 200 sans accusé complet n'est pas un dépôt", async () => {
        const corps = [{ ok: true }, { fichier: "a.pdf" }, { ok: true, fichier: "" },
                       { ok: "true", fichier: "a.pdf" }, { ok: true, fichier: 3 }, null];
        for (const recu of corps) {
            const { c, pc, base } = await poste();
            pc.depot = () => reponse(200, recu);
            await exporter(c, "Jour");
            assert.strictEqual(vu(c), E2(AUTRE), "200 " + JSON.stringify(recu));
            assert.deepStrictEqual(nomsEnFile(base), [nomDe("Jour")]);
        }
        // Un 200 dont le corps n'est pas du JSON.
        const { c, pc, base } = await poste();
        pc.depot = () => Promise.resolve({ ok: true, status: 200,
            json: () => Promise.reject(new SyntaxError("illisible")) });
        await exporter(c, "Jour");
        attendu(c, E2(AUTRE), "avertissement");
        assert.deepStrictEqual(nomsEnFile(base), [nomDe("Jour")]);
    });

    await cas("T8 la minuterie d'un succès ne masque pas l'erreur qui le suit", async () => {
        const { c } = await poste();
        c.annoncer("Bilan restauré.", "succes");
        c._horloge.avancer(1000);
        c.annoncer("Le dossier n'a pas pu être enregistré.", "erreur", true);
        c._horloge.avancer(9000);
        assert.strictEqual(vu(c), "Le dossier n'a pas pu être enregistré.");
    });

    await cas("T9 la copie sur la tablette échoue : l'écran ne dit pas « rien n'a été "
            + "enregistré »", async () => {
        let { c, pc, base } = await poste();
        c._tablette.echec = true;
        await exporter(c, "Depose");
        attendu(c, E6(nomDe("Depose")), "avertissement");

        pc.eteindre();
        await exporter(c, "Attente");
        attendu(c, E7(MUET), "erreur");
        assert.deepStrictEqual(nomsEnFile(base), [nomDe("Attente")]);

        ({ c, pc } = await poste());
        c._tablette.echec = true;
        pc.depot = refuse;
        await exporter(c, "Refuse");
        attendu(c, E8, "erreur");

        ({ c, pc, base } = await poste());
        c._tablette.echec = true;
        pc.eteindre();
        base._pannes.add = "commit";
        await exporter(c, "Nulle-part");
        attendu(c, E8, "erreur");

        ({ c, pc, base } = await poste());
        c._tablette.echec = true;
        pc.eteindre();
        base._pannes.getAll = "requete";
        await exporter(c, "Illisible");
        attendu(c, E5(MUET, COPIE_PERDUE), "erreur");

        // T, quand un dossier a été choisi.
        ({ c, pc, base } = await poste());
        c.window.showDirectoryPicker = () => {};
        await c.ecrireReglage("dossier-bilans", {
            name: "Bilans", queryPermission: () => Promise.resolve("granted"),
            getFileHandle: () => Promise.resolve({ createWritable: () => Promise.resolve(
                { write: () => Promise.resolve(), close: () => Promise.resolve() }) })
        });
        await exporter(c, "Dossier");
        attendu(c, "Bilan enregistré dans le dossier « Bilans » et déposé sur le PC : "
                 + nomDe("Dossier"), "succes");
    });

    await cas("T10 chaque cause a sa phrase, et /sante n'est interrogée qu'après une panne "
            + "ou un délai", async () => {
        const panne = async (regler, cause, sondes, delais = 0) => {
            const { c, pc, base } = await poste();
            regler(pc);
            c.document.getElementById("nom").value = "Jour";
            const fini = c.exporterBilanPDF();
            for (let i = 1; i <= delais; i += 1) {
                await jusqua(() => pc.depots.length + pc.sondes >= i);
                c._horloge.avancer(i === 1 ? 20000 : 5000);
            }
            await fini;
            assert.strictEqual(vu(c), E2(cause));
            assert.strictEqual(pc.sondes, sondes, "sondes pour « " + cause[0] + " »");
            assert.deepStrictEqual(nomsEnFile(base), [nomDe("Jour")]);
        };
        await panne((pc) => pc.eteindre(), MUET, 1);
        await panne((pc) => { pc.depot = coupure; }, COUPURE, 1);
        await panne((pc) => { pc.depot = coupure; pc.sante = () => reponse(503, {}); }, MUET, 1);
        await panne((pc) => { pc.depot = () => reponse(408, { erreur: "Transfert interrompu" }); },
                    COUPURE, 0);
        await panne((pc) => { pc.depot = (nom, options) => sansReponse(options); }, DELAI, 1, 1);
        await panne((pc) => { pc.depot = (nom, options) => sansReponse(options);
                              pc.sante = coupure; }, MUET, 1, 1);
        // La sonde elle-même est bornée : un PC figé ne retient pas l'export.
        await panne((pc) => { pc.depot = coupure; pc.sante = sansReponse; }, MUET, 1, 2);
        await panne((pc) => { pc.depot = () => reponse(401, {}); }, IDENTIFIANTS, 0);
        await panne((pc) => { pc.depot = () => reponse(500, {}); }, ECRITURE, 0);
        await panne((pc) => { pc.depot = () => reponse(503, {}); }, ECRITURE, 0);
        await panne((pc) => { pc.depot = () => reponse(404, {}); }, AUTRE, 0);
    });

    await cas("T10b l'entrée en file garde ses quatre clés, écrite avec durability strict", async () => {
        const { c, pc, base } = await poste();
        pc.eteindre();
        await exporter(c, "Jour");
        assert.deepStrictEqual(fileDe(base).map((e) => Object.keys(e).sort()),
                               [["blob", "date", "id", "nom"]]);
        assert.strictEqual(vm.runInContext("VERSION_BASE", c), 2);
        const ecritures = base._transactions.filter((t) => t.mode === "readwrite");
        assert.ok(ecritures.length >= 1);
        ecritures.forEach((t) => assert.strictEqual(t.options && t.options.durability, "strict"));
    });

    await cas("F1 F2 l'attente annoncée est remplacée quand le bilan part", async () => {
        let { c, pc, base } = await poste();
        pc.eteindre();
        await exporter(c, "Jour");
        attendu(c, E2(MUET), "avertissement");
        await c.ecoulerFile();
        assert.strictEqual(vu(c), E2(MUET), "toujours éteint : rien ne change");
        pc.allumer();
        await c.ecoulerFile();
        attendu(c, F1(nomDe("Jour")), "succes");

        // Toute la file : R2 au singulier puis au pluriel, et F2.
        ({ c, pc, base } = await poste());
        pc.eteindre();
        await c.mettreEnFile("x", nomDe("Un"));
        await reessayer(c);
        attendu(c, R2_UN(MUET), "avertissement");
        await c.mettreEnFile("y", nomDe("Deux"));
        await reessayer(c);
        attendu(c, R2_PLUSIEURS(MUET), "avertissement");
        pc.allumer();
        await c.ecoulerFile();
        attendu(c, F2, "succes");
        await reessayer(c);
        attendu(c, R1, "succes");

        // Parti par un autre onglet : le message d'un bilan est masqué, sans rien prétendre.
        ({ c, pc, base } = await poste());
        pc.eteindre();
        await exporter(c, "Jour");
        base._magasins["file-depots"].clear();
        await c.ecoulerFile();
        assert.strictEqual(vu(c), null);
        pc.eteindre();
        await c.mettreEnFile("x", nomDe("Un"));
        await reessayer(c);
        base._magasins["file-depots"].clear();
        await c.ecoulerFile();
        attendu(c, R1, "succes");

        // Un message qui ne parle pas de la file n'est pas remplacé.
        ({ c, pc } = await poste());
        pc.eteindre();
        await exporter(c, "Jour");
        c.annoncer("Le dossier n'a pas pu être enregistré.", "avertissement", true);
        pc.allumer();
        await c.ecoulerFile();
        attendu(c, "Le dossier n'a pas pu être enregistré.", "avertissement");
    });

    await cas("B1 un bilan retiré par un autre onglet avant d'être vu : le PC est interrogé", async () => {
        const retireAilleurs = async (regler) => {
            const { c, pc, base } = await poste();
            const lecture = retenue();
            base._retenir = (operation) => {
                if (operation !== "getAll") return null;
                base._retenir = null;
                return lecture.promesse;
            };
            const perimee = c.ecoulerFile();
            const exporte = exporter(c, "Jour");
            await jusqua(() => fileDe(base).length === 1);
            base._magasins["file-depots"].clear();
            regler(pc);
            lecture.lacher();
            await perimee;
            await exporte;
            return c;
        };
        attendu(await retireAilleurs((pc) => pc.eteindre()), E4(MUET), "erreur");
        attendu(await retireAilleurs(() => {}), E1(nomDe("Jour")), "succes");
        // Refusé : un seul bilan dans la liste.
        const refusee = await retireAilleurs((pc) => { pc.depot = refuse; });
        attendu(refusee, E3(MOTIF), "erreur");
        assert.strictEqual(barre(refusee), A_TRANSFERER(1));
    });

    await casApresAudit();
}

/* ------- Après l'audit et la revue d'e1 : la liste « à transférer » (§7.5) ------- */

/** Une tablette avec un ancien bilan qui attend, PC éteint, page démarrée. */
async function avecUnAncien() {
    const tablette = await demarrer(await poste());
    tablette.pc.eteindre();
    await tablette.c.mettreEnFile("x", nomDe("Ancien"));
    await tablette.c.ecoulerFile();
    return tablette;
}

/** Une page démarrée dont la première tournée a essuyé le refus de « Refuse ». */
async function avecUnRefus() {
    const tablette = await demarrer(await poste());
    await tablette.c.mettreEnFile("x", nomDe("Refuse"));
    tablette.pc.depot = refuse;
    await tablette.c.ecoulerFile();
    tablette.pc.depot = accepte;
    return tablette;
}

async function casApresAudit() {
    await cas("A1 après un bilan hors file (E4, E8), aucun vert ne dit que tout est "
            + "déposé, et la barre le garde", async () => {
        for (const sansCopie of [false, true]) {
            const { c, pc, base } = await avecUnAncien();
            c._tablette.echec = sansCopie;
            base._pannes.add = "commit";
            await exporter(c, "Jour");
            attendu(c, sansCopie ? E8 : E4(MUET), "erreur");
            const reste = sansCopie ? NULLE_PART(1) : A_TRANSFERER(1);
            assert.strictEqual(barre(c), EN_ATTENTE(1) + " " + reste);

            pc.allumer();
            await reessayer(c);
            attendu(c, R1, "succes");
            assert.strictEqual(barre(c), reste);
            assert.strictEqual(reessayerVisible(c), false, "la file est vide");
            assert.strictEqual(libelle(c), "Voir lesquels");
        }
    });

    await cas("A2a deux onglets : un refus essuyé dans l'un se voit dans l'autre", async () => {
        const a = await avecUnAncien();
        assert.strictEqual(barre(a.c), EN_ATTENTE(1));
        const b = await poste(a);
        a.pc.depot = refuse;
        await demarrer(b);
        const demandes = a.pc.depots.length;
        a.pc.allumer();
        await reessayer(a.c);
        attendu(a.c, R1, "succes");
        assert.strictEqual(barre(a.c), A_TRANSFERER(1));
        assert.strictEqual(a.pc.depots.length, demandes, "rien n'a été renvoyé");

        // « C'est fait » dans l'un vide la barre de l'autre.
        toucherListe(b.c);
        toucherListe(b.c);
        assert.strictEqual(barre(a.c), null);
        assert.strictEqual(barre(b.c), null);
    });

    await cas("A2b la liste survit au rechargement, sans nom", async () => {
        const avant = await avecUnRefus();
        const { c } = await recharger(avant);
        await reessayer(c);
        attendu(c, R1, "succes");
        assert.strictEqual(barre(c), A_TRANSFERER(1));
        toucherListe(c);
        assert.match(vu(c), new RegExp("^" + LISTE(SANS_NOM.source).replace(/\.$/, "\\.$")));
        assert.ok(!vu(c).includes("Refuse"));
    });

    await cas("A2c deux onglets : F2 exige que chaque bilan visé ait été déposé", async () => {
        const a = await demarrer(await poste());
        a.pc.eteindre();
        await a.c.mettreEnFile("x", nomDe("Un"));
        await a.c.mettreEnFile("y", nomDe("Deux"));
        await reessayer(a.c);
        attendu(a.c, R2_PLUSIEURS(MUET), "avertissement");

        const b = await poste(a);
        a.pc.depot = (nom) => (nom === nomDe("Un") ? refuse() : coupure());
        await demarrer(b);
        a.pc.allumer();
        await a.c.ecoulerFile();
        attendu(a.c, R1, "succes");
        assert.strictEqual(barre(a.c), A_TRANSFERER(1));
    });

    await cas("A3a un refus reste signalé après le message suivant, export compris", async () => {
        const { c } = await avecUnRefus();
        attendu(c, R3_UN(nomDe("Refuse"), MOTIF), "erreur");
        c.annoncer("Bilan restauré.", "succes");
        c._horloge.avancer(10000);
        assert.strictEqual(vu(c), null);
        assert.strictEqual(barre(c), A_TRANSFERER(1));
        await exporter(c, "Jour");
        attendu(c, E1(nomDe("Jour")), "succes");
        assert.strictEqual(barre(c), A_TRANSFERER(1));
        // Dit une fois : les tournées suivantes se taisent.
        await c.ecoulerFile();
        assert.strictEqual(vu(c), null);
    });

    await cas("A3c R3 ne recouvre ni E4, ni E5, ni E7, ni E8", async () => {
        const scenarios = [
            ["E4", E4(MUET), (t) => { t.base._pannes.add = "commit"; }, 2],
            ["E5", E5(MUET), (t) => { t.base._pannes.getAll = "requete"; }, 1],
            ["E7", E7(MUET), (t) => { t.c._tablette.echec = true; }, 1],
            ["E8", E8, (t) => { t.base._pannes.add = "commit"; t.c._tablette.echec = true; }, 2]
        ];
        for (const [nom, texte, regler, aLaListe] of scenarios) {
            const tablette = await avecUnAncien();
            regler(tablette);
            await exporter(tablette.c, "Jour");
            assert.strictEqual(vu(tablette.c), texte, nom);
            delete tablette.base._pannes.getAll;
            tablette.pc.depot = (n) => (n === nomDe("Ancien") ? refuse() : coupure());
            await tablette.c.ecoulerFile();
            assert.strictEqual(vu(tablette.c), texte, nom + " recouvert par R3");
            const attendue = aLaListe === 1 ? A_TRANSFERER(1)
                : (nom === "E8" ? A_TRANSFERER(1) + " " + NULLE_PART(1) : A_TRANSFERER(2));
            assert.ok(barre(tablette.c).endsWith(attendue), nom + " : " + barre(tablette.c));
        }
    });

    await cas("A4 un bilan sans copie ne fait jamais dire de transférer son PDF", async () => {
        // Refusé à l'export, copie échouée (E8), puis « Réessayer ».
        let tablette = await avecUnAncien();
        tablette.c._tablette.echec = true;
        tablette.pc.depot = (n) => (n === nomDe("Ancien") ? coupure() : refuse());
        tablette.base._pannes.add = "commit";
        await exporter(tablette.c, "Jour");
        attendu(tablette.c, E8, "erreur");
        await reessayer(tablette.c);
        attendu(tablette.c, R2_UN(MUET), "avertissement");
        assert.strictEqual(barre(tablette.c), EN_ATTENTE(1) + " " + NULLE_PART(1));

        // En file sans copie (E7), refusé à une tournée suivante : R3 le dit « nulle part ».
        tablette = await demarrer(await poste());
        tablette.c._tablette.echec = true;
        tablette.pc.eteindre();
        await exporter(tablette.c, "Jour");
        tablette.c.annoncer("Bilan restauré.", "succes");
        tablette.pc.allumer();
        tablette.pc.depot = refuse;
        await tablette.c.ecoulerFile();
        attendu(tablette.c, NULLE_PART(1), "erreur");
        assert.strictEqual(barre(tablette.c), NULLE_PART(1));
        toucherListe(tablette.c);
        assert.strictEqual(vu(tablette.c), LISTE_NULLE_PART(nomDe("Jour")));
    });

    await cas("A7 un refusé dont le retrait échoue n'est ni « en attente » ni renvoyé", async () => {
        const { c, pc, base } = await demarrer(await poste());
        await c.mettreEnFile("x", nomDe("Refuse"));
        base._pannes.delete = "requete";
        pc.depot = refuse;
        await c.ecoulerFile();
        attendu(c, R3_UN(nomDe("Refuse"), MOTIF), "erreur");
        assert.strictEqual(barre(c), A_TRANSFERER(1));
        assert.strictEqual(reessayerVisible(c), false);

        c.annoncer("Bilan restauré.", "erreur", true);
        await c.ecoulerFile();
        assert.strictEqual(pc.depots.length, 1, "le refusé a été renvoyé");
        assert.strictEqual(vu(c), "Bilan restauré.");
        assert.strictEqual(barre(c), A_TRANSFERER(1));
        delete base._pannes.delete;
        await c.ecoulerFile();
        assert.deepStrictEqual(fileDe(base), [], "le retrait est retenté");
    });

    await cas("A8 le nom d'un refusé n'est dit qu'une fois, et s'acquitte", async () => {
        const { c, pc } = await avecUnRefus();
        await exporter(c, "Suivant");
        pc.eteindre();
        await c.mettreEnFile("x", nomDe("Autre"));
        await reessayer(c);
        assert.strictEqual(vu(c), R2_UN(MUET));
        assert.ok(!barre(c).includes("Refuse"), barre(c));

        toucherListe(c);
        attendu(c, LISTE(nomDe("Refuse")), "erreur");
        assert.strictEqual(libelle(c), "C'est fait");
        toucherListe(c);
        assert.strictEqual(vu(c), null);
        assert.strictEqual(barre(c), EN_ATTENTE(1));
        assert.strictEqual(libelle(c), null);
    });

    await cas("R1r « Réessayer » ne fait pas disparaître le refus avant le vert", async () => {
        // Refusé puis ligne coupée sans geste : R2, puis F2, la barre garde le refus.
        const { c, pc } = await demarrer(await poste());
        await c.mettreEnFile("x", nomDe("Un"));
        await c.mettreEnFile("y", nomDe("Deux"));
        pc.depot = (nom) => (nom === nomDe("Un") ? refuse() : coupure());
        pc.sante = () => reponse(200, {});
        await c.ecoulerFile();
        attendu(c, R3_UN(nomDe("Un"), MOTIF), "erreur");
        await reessayer(c);
        attendu(c, R2_UN(COUPURE), "avertissement");
        pc.allumer();
        await c.ecoulerFile();
        attendu(c, F2, "succes");
        assert.strictEqual(barre(c), A_TRANSFERER(1));

        // La tournée du geste refuse l'un et laisse l'autre : R3 reste à l'écran.
        await c.mettreEnFile("x", nomDe("Trois"));
        await c.mettreEnFile("y", nomDe("Quatre"));
        pc.depot = (nom) => (nom === nomDe("Trois") ? refuse() : coupure());
        await reessayer(c);
        attendu(c, R3_UN(nomDe("Trois"), MOTIF), "erreur");
    });

    await cas("L1 « C'est fait » retire ce qui a été montré, et rien d'autre", async () => {
        const a = await avecUnRefus();
        toucherListe(a.c);
        // Un autre message ramène « Voir lesquels » : le toucher ne retire rien.
        a.c.annoncer("Bilan restauré.", "succes");
        assert.strictEqual(libelle(a.c), "Voir lesquels");
        toucherListe(a.c);
        assert.strictEqual(vu(a.c), LISTE(nomDe("Refuse")));

        // Un bilan arrivé depuis un autre onglet pendant que la liste est à l'écran.
        const b = await demarrer(await poste(a));
        await b.c.mettreEnFile("y", nomDe("Nouveau"));
        a.pc.depot = refuse;
        await b.c.ecoulerFile();
        assert.strictEqual(barre(a.c), A_TRANSFERER(2));
        toucherListe(a.c);
        assert.strictEqual(barre(a.c), A_TRANSFERER(1));
        toucherListe(a.c);
        assert.match(vu(a.c), SANS_NOM);

        // Un export réussi du même patient n'acquitte rien.
        a.pc.depot = accepte;
        await exporter(a.c, "Refuse");
        assert.strictEqual(barre(a.c), A_TRANSFERER(1));
    });

    await cas("L2 rien de nominatif dans localStorage ; « Nouveau bilan » ne l'efface pas", async () => {
        const { c, pc, base, stockage } = await avecUnRefus();
        c._tablette.echec = true;
        base._pannes.add = "commit";
        pc.eteindre();
        await exporter(c, "Secret");
        const ecrits = stockage.ecrits.filter(([cle]) => cle === CLE_LISTE);
        assert.ok(ecrits.length >= 2);
        for (const [, brut] of ecrits) {
            assert.ok(!/Refuse|Secret|Bilan_|pdf|PDF|2030-01-15/.test(brut), brut);
            for (const entree of JSON.parse(brut)) {
                assert.deepStrictEqual(Object.keys(entree).sort(), ["copie", "date", "id"]);
            }
        }
        assert.deepStrictEqual(JSON.parse(stockage.valeurs.get(CLE_LISTE)).map((e) => e.copie),
                               [true, false]);
        c.effacerBilan();
        assert.ok(stockage.valeurs.has(CLE_LISTE));
        assert.strictEqual(barre(c), A_TRANSFERER(1) + " " + NULLE_PART(1));
    });

    await cas("L3 stockage plein : la liste tient en mémoire, sans erreur", async () => {
        const { c, pc, stockage } = await demarrer(await poste());
        stockage.panne = true;
        await c.mettreEnFile("x", nomDe("Un"));
        pc.depot = refuse;
        await c.ecoulerFile();
        attendu(c, R3_UN(nomDe("Un"), MOTIF), "erreur");
        assert.strictEqual(barre(c), A_TRANSFERER(1));
        await c.mettreEnFile("y", nomDe("Deux"));
        await c.ecoulerFile();
        assert.strictEqual(barre(c), A_TRANSFERER(2));
        // Une liste illisible dans le stockage ne casse rien.
        stockage.valeurs.set(CLE_LISTE, "{pas du json");
        const neuve = await demarrer(await poste());
        assert.strictEqual(barre(neuve.c), null);
    });

    await cas("N6 E5 et E7 sont remplacés au départ du bilan", async () => {
        for (const [texte, regler] of [
            [E5(MUET), (t) => { t.base._pannes.getAll = "requete"; }],
            [E7(MUET), (t) => { t.c._tablette.echec = true; }]
        ]) {
            const tablette = await demarrer(await poste());
            tablette.pc.eteindre();
            regler(tablette);
            await exporter(tablette.c, "Jour");
            assert.strictEqual(vu(tablette.c), texte);
            delete tablette.base._pannes.getAll;
            tablette.pc.allumer();
            await tablette.c.ecoulerFile();
            attendu(tablette.c, F1(nomDe("Jour")), "succes");
        }
    });

    await cas("N4 une fin de tournée illisible ne passe pas pour une file vide", async () => {
        const { c, pc, base } = await demarrer(await poste());
        pc.eteindre();
        await c.mettreEnFile("x", nomDe("Un"));
        await reessayer(c);
        base._pannes.getAll = "requete";
        await c.ecoulerFile();
        assert.strictEqual(vu(c), R2_UN(MUET));
        assert.strictEqual(barre(c), BARRE_ILLISIBLE);
        assert.strictEqual(reessayerVisible(c), true);
    });
}
