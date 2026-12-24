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
 *     node tests/test_file_depots.js --mutation J1     (J1 à J9, K1 à K11, Q1 à Q7, E2c, E2d, H1 à H7, R5, R6, R14, R15)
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
          avant: "return !estRefusee(cleBilan(e.id, e.date))\n            && !", apres: "return !" },
    K8: { attendu: "N4", quoi: "une file illisible passe pour vide en fin de tournée",
          avant: "if (tournee.restants !== 0) return;", apres: "if (tournee.restants) return;" },
    K9: { attendu: "A7", quoi: "une entrée refusée et bloquée est renvoyée",
          avant: "if (estRefusee(cle)) {", apres: "if (false) {" },
    K10: { attendu: "L2", quoi: "le nom est écrit dans le stockage",
           avant: "{ id: cle, date: date", apres: "{ id: cle, nom: nom, date: date" },
    K11: { attendu: "A2a", quoi: "la liste d'un autre onglet est ignorée",
           avant: "window.addEventListener(\"storage\", function (evenement) {",
           apres: "window.addEventListener(\"rien\", function (evenement) {" },
    // Après le réaudit (§7.5) : au moins une par décision Q1 à Q6, Q7 pour l'identifiant.
    E2c: { attendu: "E2c", quoi: "le message d'attente garde la cause de l'export",
           avant: "attente.redire(tournee.cause);", apres: "" },
    E2d: { attendu: "E2d", quoi: "un bilan que la tournée vient de refuser est redit en attente",
          avant: "&& !tournee.resultats[attente.id]) {", apres: ") {" },
    Q1: { attendu: "Q1", quoi: "« C'est fait » acquitte sans demander",
          avant: "if (!confirm(\"Avez-vous", apres: "if (false && !confirm(\"Avez-vous" },
    Q2: { attendu: "Q2a", quoi: "le refusé quitte la file dans la tournée qui l'inscrit",
          avant: "inscrireATransferer(cle, nom, copie, entree.date);",
          apres: "inscrireATransferer(cle, nom, copie, entree.date);\n"
               + "            await retirerDeLaFile(entree.id);" },
    Q2s: { attendu: "Q2b", quoi: "le refusé quitte la file sans inscription écrite",
           avant: "!listeNonEcrite && Date.now()", apres: "Date.now()" },
    Q2r: { attendu: "Q0, Q2c", quoi: "une inscription n'est pas reconnue après rechargement",
           avant: "return refusConnus.has(cle) || estInscrit(cle);",
           apres: "return refusConnus.has(cle);" },
    Q2d: { attendu: "T2", quoi: "le dépôt direct retire un refusé aussitôt",
           avant: "if (gardeEnFile && depot.ok) await",
           apres: "if (gardeEnFile && (depot.ok || depot.definitif)) await" },
    Q3: { attendu: "Q3a", quoi: "la barre tait que la saisie est la seule trace",
          avant: "if (saisieSeule || saisieDeCote) phrases.push(", apres: "if (false) phrases.push(" },
    Q3c: { attendu: "Q3b, Q3c", quoi: "les confirmations n'avertissent plus",
           avant: "return saisieSeule\n        ? ", apres: "return false\n        ? " },
    Q3e: { attendu: "Q3a", quoi: "E7 n'est pas couvert",
           avant: "|| (!!copie && (sort.etat === \"en-file\"",
           apres: "|| ((sort.etat === \"en-file\"" },
    Q4: { attendu: "Q4a", quoi: "pas d'inscription avant la copie",
          avant: "if (sort.etat === \"refuse\" || sort.etat === \"hors-file\") {",
          apres: "if (false) {" },
    Q4b: { attendu: "Q4b", quoi: "un refus pendant la copie la croit faite",
           avant: "sansCopie.add(cle);", apres: "" },
    Q5: { attendu: "Q5", quoi: "le PDF absent de la tablette n'est pas envisagé",
          avant: "return n === 1 ? \" ; s'il", apres: "return \".\"; return n === 1 ? \" ; s'il" },
    Q6: { attendu: "Q6", quoi: "la liste reste à l'écran",
          avant: "boutonListe.textContent = \"C'est fait\";\n    masquerListeBientot();",
          apres: "boutonListe.textContent = \"C'est fait\";" },
    Q7: { attendu: "Q7", quoi: "l'identifiant ne porte pas la date",
          avant: "+ \" \" + date;", apres: ";" },
    // C6-T10, e2 : les restes de la file.
    H1: { attendu: "e2-L1", quoi: "le refusé quitte la file sans délai",
          avant: "Date.now() - refusConnus.get(cle) >= DELAI_RETRAIT_REFUS", apres: "true" },
    H2: { attendu: "e2-L2", quoi: "après la copie, seul un bilan encore inscrit est réinscrit",
          avant: "if (sort.etat === \"refuse\" || sort.etat === \"hors-file\" || estRefusee(cle)) {",
          apres: "if (estInscrit(cle)) {" },
    H3: { attendu: "e2-L3", quoi: "la liste n'est pas relue après une écriture échouée",
          avant: "function relireListe() {\n    try {",
          apres: "function relireListe() {\n    if (listeNonEcrite) return;\n    try {" },
    H4: { attendu: "e2-L4", quoi: "la cause d'un « toujours en attente » n'est pas comparée",
          avant: "tournee.cause && tournee.cause !== attente.cause) {", apres: "false) {" },
    H5: { attendu: "e2-L5", quoi: "le nom n'est pas cherché dans le dossier",
          avant: "await dossier.getFileHandle(nom);", apres: "return nom;" },
    H6: { attendu: "e2-L6", quoi: "toute réponse du dossier vaut « libre »",
          avant: "if (erreur.name === \"NotFoundError\") return nom;", apres: "return nom;" },
    H7: { attendu: "e2-L7", quoi: "c'est le nom de la file qui est cité",
          avant: "const nom = nomsConnus.get(cle) || entree.nom;", apres: "const nom = entree.nom;" },
    R5: { attendu: "Q3c", quoi: "« C'est fait » ne libère pas la saisie de côté",
          avant: "saisieSeule = saisieDeCote = null;", apres: "saisieSeule = null;" },
    R6: { attendu: "Q3c", quoi: "la file ne libère pas la saisie de côté",
          avant: "if (saisieDeCote && saisieDeCote.cle === cle) saisieDeCote = null;", apres: "" },
    R14: { attendu: "e2-L8", quoi: "le fichier vide reste sous le nom du bilan",
          avant: "if (fichier) await retirerVide(dossier, nom, fichier, flux);", apres: "" },
    R15: { attendu: "e2-L8", quoi: "le fichier d'un autre est retiré avec",
          avant: "(await fichier.getFile()).size === 0", apres: "true" }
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
        ecoule: () => maintenant,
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
    const tablette = { echec: false, sorties: 0, questions: [], confirmer: true,
                       telecharges: [] };
    // `Date.now()` avance avec les minuteries : le délai d'un refusé se mesure.
    class DateSimulee extends Date {
        static now() { return Date.now() + horloge.ecoule(); }
    }
    const canvas = () => ({
        width: 100, height: 100,
        getContext: () => ({ fillStyle: "", fillRect() {}, drawImage() {},
            getImageData: () => ({ data: [255, 255, 255, 255] }) }),
        toDataURL: () => "data:image/jpeg;base64,"
    });
    const contexte = {
        confirm(question) { tablette.questions.push(question); return tablette.confirmer; },
        console: { log() {}, warn() {}, error() {} },
        setTimeout: horloge.setTimeout, clearTimeout: horloge.clearTimeout,
        setInterval: () => 0, Promise, Date: DateSimulee, JSON, Math, AbortController,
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
                    save(nom) {
                        if (tablette.echec) throw new Error("copie refusée");
                        tablette.telecharges.push(nom);
                    }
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
    await casC6T10();
    await casApresRevue();

    if (echecs.length) throw new Error(echecs.length + " cas en échec : " + echecs.join(" ; "));
    console.log("\nTout est vert.");
})().catch((e) => { console.error("ÉCHEC :", e.message); process.exit(1); });

/* ===================== C6-T11 : une file qui dit vrai ===================== */

// Les textes du contrat C6-T11 §7.2, comparés en entier.
const CONSIGNE_UN = " ; s'il n'y est pas, refaites le bilan.";
const CONSIGNE_PLUSIEURS = " ; s'il en manque un, refaites le bilan.";
const consigne = (n) => (n === 1 ? CONSIGNE_UN : CONSIGNE_PLUSIEURS);
const SAISIE = "Ne fermez pas cette page : la saisie y est encore.";
const ACQUITTER = "Avez-vous transféré ces bilans sur le PC à la main ? Ils ne seront plus "
    + "signalés.";
const NULLE_PART_EN_PLUS = " Attention : un bilan n'est enregistré nulle part.";
const EFFACER = "Effacer le bilan en cours et repartir d'une fiche vierge ?";
const SAISIE_PERDUE = "Un bilan n'est pas enregistré sur le PC : sa saisie sera perdue. ";
const IGNORER = SAISIE_PERDUE + "Ignorer ce bilan ?";
const T = "Bilan téléchargé sur la tablette";
const COPIE_PERDUE = "La copie sur la tablette a échoué";
const E1 = (fichier) => T + " et déposé sur le PC : " + fichier;
const PARTIRA = " Il partira tout seul : laissez cette page ouverte.";
const E2 = (cause) => T + ". Pas encore sur le PC : " + cause[0] + "." + PARTIRA + cause[1];
const E3 = (motif) => T + ", mais le PC l'a refusé (" + motif + "). Il n'est pas sur le PC et ne "
    + "partira pas tout seul : transférez le PDF de la tablette à la main" + CONSIGNE_UN;
const E4 = (cause) => T + ". Il n'est pas sur le PC et ne partira pas tout seul : " + cause[0]
    + ". Ne fermez pas cette page. Vérifiez que le PDF s'ouvre sur la tablette, puis "
    + "transférez-le à la main" + CONSIGNE_UN;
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
    + "sur le PC et ne partira pas tout seul : transférez le PDF de la tablette à la main"
    + CONSIGNE_UN;
const R3_PLUSIEURS = (noms) => "Le PC a refusé " + noms.length + " bilans : " + noms.join(", ")
    + ". Ils ne sont pas sur le PC et ne partiront pas tout seuls : transférez les PDF de la "
    + "tablette à la main" + CONSIGNE_PLUSIEURS;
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
      + "tablette à la main" + CONSIGNE_UN
    : n + " bilans ne sont pas sur le PC et ne partiront pas tout seuls : transférez les PDF de "
      + "la tablette à la main" + CONSIGNE_PLUSIEURS);
const NULLE_PART = (n) => (n === 1
    ? "1 bilan n'est enregistré nulle part : ni sur le PC, ni sur la tablette."
    : n + " bilans ne sont enregistrés nulle part : ni sur le PC, ni sur la tablette.");
const LISTE = (...noms) => "Pas sur le PC, à transférer depuis la tablette : " + noms.join(", ")
    + consigne(noms.length);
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

/**
 * Le dossier choisi sur la tablette, tel que Chrome 159 répond : sans `create`,
 * NotFoundError pour un nom libre, TypeMismatchError pour un nom de dossier.
 */
function faireDossier(contenu = {}) {
    const fichiers = new Map(Object.entries(contenu));     // null : un sous-dossier
    const erreur = (nom) => Object.assign(new Error(nom), { name: nom });
    const dossier = {
        name: "Bilans", fichiers, attente: null, refus: null,
        queryPermission: () => Promise.resolve("granted"),
        async getFileHandle(nom, options) {
            // Le test d'existence échoue, la création passerait : rien à écraser.
            if (dossier.refus && !(options && options.create)) throw erreur(dossier.refus);
            if (fichiers.get(nom) === null) throw erreur("TypeMismatchError");
            if (!fichiers.has(nom)) {
                if (!(options && options.create)) throw erreur("NotFoundError");
                fichiers.set(nom, "");
            }
            return {
                getFile: async () => ({ size: fichiers.get(nom).length }),
                createWritable: async () => {
                    if (dossier.attente) await dossier.attente;
                    return { write: async (blob) => {
                                 if (dossier.pleine) throw erreur("QuotaExceededError");
                                 fichiers.set(nom, String(blob));
                             },
                             close: async () => {}, abort: async () => {} };
                }
            };
        },
        async removeEntry(nom) { fichiers.delete(nom); }
    };
    return dossier;
}

async function choisirDossier(c, dossier) {
    c.window.showDirectoryPicker = () => {};
    await c.ecrireReglage("dossier-bilans", dossier);
}

const DANS_LE_DOSSIER = (nom) => "Bilan enregistré dans le dossier « Bilans » sous le nom « "
    + nom + " »";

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
        assert.deepStrictEqual(nomsEnFile(base),
            [nomDe("Ancien"), nomDe("Garde"), nomDe("Refuse")],
            "le refusé attend qu'une tournée le retire");
        // Lisible à nouveau : les deux autres partent, le refusé est retiré sans renvoi.
        delete base._pannes.getAll;
        pc.allumer();
        pc.depots.length = 0;
        await c.ecoulerFile();
        assert.deepStrictEqual(pc.depots, [nomDe("Ancien"), nomDe("Garde")]);
        assert.deepStrictEqual(nomsEnFile(base), [nomDe("Refuse")], "10 s encore en file");
        c._horloge.avancer(10000);
        await c.ecoulerFile();
        assert.deepStrictEqual(fileDe(base), []);
        assert.strictEqual(pc.depots.length, 2);
    });

    await cas("T3 refus définitif à la reprise : le bilan est nommé, sans geste comme avec", async () => {
        let { c, pc, base } = await poste();
        await c.mettreEnFile("x", nomDe("Un"));
        pc.depot = refuse;
        c.annoncer("Bilan restauré.", "succes");
        await c.ecoulerFile();
        attendu(c, R3_UN(nomDe("Un"), MOTIF), "erreur");
        assert.deepStrictEqual(nomsEnFile(base), [nomDe("Un")]);
        await c.ecoulerFile();
        assert.deepStrictEqual(fileDe(base), []);
        assert.strictEqual(pc.depots.length, 1, "le refusé a été renvoyé");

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
        assert.strictEqual(barre(c), A_TRANSFERER(1) + " " + SAISIE);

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
        await choisirDossier(c, faireDossier());
        await exporter(c, "Dossier");
        attendu(c, DANS_LE_DOSSIER(nomDe("Dossier")) + " et déposé sur le PC : "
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
        assert.strictEqual(barre(refusee), A_TRANSFERER(1) + " " + SAISIE);
    });

    await casApresAudit();
    await casApresReaudit();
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
            const reste = (sansCopie ? NULLE_PART(1) : A_TRANSFERER(1)) + " " + SAISIE;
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
            const attendue = (aLaListe === 1 ? A_TRANSFERER(1)
                : (nom === "E8" ? A_TRANSFERER(1) + " " + NULLE_PART(1) : A_TRANSFERER(2)))
                + (nom === "E5" ? "" : " " + SAISIE);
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
        assert.strictEqual(barre(tablette.c),
                           EN_ATTENTE(1) + " " + NULLE_PART(1) + " " + SAISIE);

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
        assert.strictEqual(barre(tablette.c), NULLE_PART(1) + " " + SAISIE);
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
        assert.ok(barre(c).startsWith(A_TRANSFERER(1) + " " + NULLE_PART(1)), barre(c));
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

    await cas("E2c le message d'attente dit la cause du dernier essai", async () => {
        const motDePasseRefuse = () => reponse(401, {});
        for (const [texte, type, regler] of [
            [E2, "avertissement", () => {}],
            [E5, "erreur", (t) => { t.base._pannes.getAll = "requete"; }],
            [E7, "erreur", (t) => { t.c._tablette.echec = true; }]
        ]) {
            const tablette = await demarrer(await poste());
            const { c, pc } = tablette;
            pc.eteindre();
            regler(tablette);
            await exporter(c, "Jour");
            assert.strictEqual(vu(c), texte(MUET));

            // Le PC revient et refuse le mot de passe : il est allumé, et l'écran
            // ne demande plus de le vérifier.
            delete tablette.base._pannes.getAll;
            pc.allumer();
            pc.depot = motDePasseRefuse;
            await c.ecoulerFile();
            attendu(c, texte(IDENTIFIANTS), type, true);
            await c.ecoulerFile();
            assert.strictEqual(vu(c), texte(IDENTIFIANTS), "même cause : rien ne change");
            pc.depot = () => reponse(503, {});
            await c.ecoulerFile();
            attendu(c, texte(ECRITURE), type, true);

            // Le message reste celui d'une attente : il s'éteint au départ du bilan.
            pc.allumer();
            await c.ecoulerFile();
            attendu(c, F1(nomDe("Jour")), "succes");
        }

        // Un autre onglet s'en est chargé : masqué, et non redit avec une autre cause.
        const { c, pc, base } = await demarrer(await poste());
        pc.eteindre();
        await exporter(c, "Jour");
        await c.mettreEnFile("x", nomDe("Autre"));
        base._magasins["file-depots"].delete(1);
        pc.allumer();
        pc.depot = motDePasseRefuse;
        await c.ecoulerFile();
        assert.strictEqual(vu(c), null);
    });

    await cas("E2d un bilan que la tournée vient de refuser n'est pas redit en "
            + "attente", async () => {
        // E5 et E7 tiennent le bandeau : R3 ne les recouvre pas.
        for (const [texte, regler] of [
            [E5, (t) => { t.base._pannes.getAll = "requete"; }],
            [E7, (t) => { t.c._tablette.echec = true; }]
        ]) {
            const tablette = await demarrer(await poste());
            const { c, pc, base } = tablette;
            pc.eteindre();
            regler(tablette);
            await exporter(c, "Jour");
            assert.strictEqual(vu(c), texte(MUET));

            // Un autre onglet ajoute un bilan ; le PC refuse le premier, puis
            // bute sur le second : « Il partira tout seul » serait faux.
            delete base._pannes.getAll;
            await c.mettreEnFile("y", nomDe("Autre"));
            pc.allumer();
            pc.depot = (nom) => (nom === nomDe("Jour") ? refuse() : reponse(503, {}));
            const tournee = await c.ecoulerFile();
            assert.deepStrictEqual([tournee.refuses, tournee.cause], [1, "ecriture"]);
            assert.strictEqual(vu(c), texte(MUET), "le message n'est pas redit");
        }
    });
}

/* ------------- Après le réaudit : plus de chemin où l'écran se tait -------------- */

/** « Nouveau bilan » et le brouillon proposé, câblés comme dans la page. */
const nouveauBilan = (c) => c._elements["btn-nouveau"].onclick();
const restaurer = (c) => c._elements["btn-restaurer"].onclick();
const BROUILLON = JSON.stringify({ version: 1, date: "2030-01-14T10:00:00.000Z",
                                   valeurs: { nom: "Brouillon" }, coches: {}, dessins: [] });
const listeEcrite = (stockage) => JSON.parse(stockage.valeurs.get(CLE_LISTE) || "[]");
const apres = (ms) => new Promise((r) => setTimeout(r, ms));

async function casApresReaudit() {
    await cas("Q0 refus, arrêt, rechargement, « Voir lesquels », confirmation refusée puis "
            + "acceptée : le bilan n'est jamais perdu de vue", async () => {
        const avant = await demarrer(await poste());
        avant.pc.depot = refuse;
        await exporter(avant.c, "Jour");
        attendu(avant.c, E3(MOTIF), "erreur");
        assert.deepStrictEqual(nomsEnFile(avant.base), [nomDe("Jour")], "pas encore retiré");

        // L'arrêt : la page disparaît avant toute autre tournée.
        const { c, pc, base, stockage } = await recharger(avant);
        assert.strictEqual(pc.depots.length, 1, "reconnu au rechargement, pas renvoyé");
        c._horloge.avancer(10000);
        await c.ecoulerFile();
        assert.deepStrictEqual(fileDe(base), []);
        assert.strictEqual(barre(c), A_TRANSFERER(1));

        toucherListe(c);
        assert.match(vu(c), SANS_NOM);
        c._tablette.confirmer = false;
        toucherListe(c);
        assert.strictEqual(listeEcrite(stockage).length, 1);
        assert.strictEqual(libelle(c), "C'est fait");
        assert.strictEqual(barre(c), A_TRANSFERER(1));

        c._tablette.confirmer = true;
        toucherListe(c);
        assert.deepStrictEqual(listeEcrite(stockage), []);
        assert.strictEqual(barre(c), null);
        assert.strictEqual(vu(c), null);
    });

    await cas("Q1 « C'est fait » demande confirmation, plus ferme pour un bilan nulle part", async () => {
        const { c, pc, base, stockage } = await avecUnRefus();
        // Deux touchers coup sur coup sur le même bouton : rien ne s'efface sans un oui.
        c._tablette.confirmer = false;
        toucherListe(c);
        toucherListe(c);
        assert.deepStrictEqual(c._tablette.questions, [ACQUITTER]);
        assert.strictEqual(listeEcrite(stockage).length, 1);
        assert.strictEqual(vu(c), LISTE(nomDe("Refuse")));
        assert.strictEqual(libelle(c), "C'est fait");

        c._tablette.echec = true;
        base._pannes.add = "commit";
        pc.eteindre();
        await exporter(c, "Perdu");
        c._tablette.questions.length = 0;
        toucherListe(c);
        toucherListe(c);
        assert.deepStrictEqual(c._tablette.questions, [ACQUITTER + NULLE_PART_EN_PLUS]);
        assert.strictEqual(listeEcrite(stockage).length, 2);
        c._tablette.confirmer = true;
        toucherListe(c);
        assert.deepStrictEqual(listeEcrite(stockage), []);
    });

    await cas("Q2a le refusé ne quitte la file qu'à la tournée qui suit son inscription", async () => {
        const { c, pc, base, stockage } = await demarrer(await poste());
        await c.mettreEnFile("x", nomDe("Un"));
        pc.depot = refuse;
        await c.ecoulerFile();
        assert.deepStrictEqual(nomsEnFile(base), [nomDe("Un")]);
        assert.strictEqual(listeEcrite(stockage).length, 1);
        assert.strictEqual(barre(c), A_TRANSFERER(1), "ni « en attente », ni « automatiquement »");
        assert.strictEqual(reessayerVisible(c), false);
        c._horloge.avancer(10000);
        await c.ecoulerFile();
        assert.deepStrictEqual(fileDe(base), []);
        assert.strictEqual(pc.depots.length, 1);

        // Tué avant que la liste soit sur le disque : la file l'a encore, il est redit.
        const perdu = await demarrer(await poste());
        await perdu.c.mettreEnFile("x", nomDe("Deux"));
        perdu.pc.depot = refuse;
        await perdu.c.ecoulerFile();
        perdu.stockage.valeurs.delete(CLE_LISTE);
        const repris = await recharger(perdu);
        assert.strictEqual(repris.pc.depots.length, 2);
        assert.strictEqual(barre(repris.c), A_TRANSFERER(1));
        assert.strictEqual(vu(repris.c), R3_UN(nomDe("Deux"), MOTIF));
    });

    await cas("Q2b stockage plein : le refusé reste en file, à travers un rechargement", async () => {
        const avant = await demarrer(await poste());
        avant.stockage.panne = true;
        await avant.c.mettreEnFile("x", nomDe("Un"));
        avant.pc.depot = refuse;
        // Le délai passé : seule l'écriture manquante retient encore le refusé.
        for (let i = 0; i < 3; i += 1) {
            await avant.c.ecoulerFile();
            avant.c._horloge.avancer(10000);
        }
        assert.deepStrictEqual(nomsEnFile(avant.base), [nomDe("Un")]);
        assert.strictEqual(avant.pc.depots.length, 1, "le refusé a été renvoyé");
        assert.strictEqual(barre(avant.c), A_TRANSFERER(1));

        const { c, pc, base } = await recharger(avant);
        c._horloge.avancer(10000);
        await c.ecoulerFile();
        assert.strictEqual(pc.depots.length, 2);
        assert.deepStrictEqual(nomsEnFile(base), [nomDe("Un")]);
        assert.strictEqual(barre(c), A_TRANSFERER(1));
    });

    await cas("Q2c inscrit et retrait impossible : au rechargement, ni renvoyé ni « en attente »", async () => {
        const avant = await demarrer(await poste());
        await avant.c.mettreEnFile("x", nomDe("Un"));
        avant.pc.depot = refuse;
        await avant.c.ecoulerFile();
        avant.base._pannes.delete = "requete";
        const { c, pc } = await recharger(avant);
        assert.strictEqual(pc.depots.length, 1);
        assert.strictEqual(barre(c), A_TRANSFERER(1));
        assert.strictEqual(reessayerVisible(c), false);
    });

    await cas("Q2d le message d'attente d'un bilan refusé ne reste pas, liste non écrite", async () => {
        const { c, pc, stockage } = await demarrer(await poste());
        c._tablette.echec = true;
        pc.eteindre();
        await exporter(c, "Jour");
        stockage.panne = true;
        pc.allumer();
        pc.depot = refuse;
        await c.ecoulerFile();
        await c.ecoulerFile();
        assert.strictEqual(vu(c), null, "« Il partira tout seul » est devenu faux");
        assert.strictEqual(barre(c), NULLE_PART(1) + " " + SAISIE);
    });

    await cas("Q7 base recréée, mêmes numéros : aucun bilan neuf n'est retiré sans envoi", async () => {
        // Après un rechargement.
        const avant = await demarrer(await poste());
        await avant.c.mettreEnFile("x", nomDe("Ancien"));
        avant.pc.depot = refuse;
        await avant.c.ecoulerFile();
        avant.base = faireIndexedDB();
        await apres(5);
        const suite = await poste(avant);
        avant.stockage.fermer(avant.c._onglet);
        await suite.c.mettreEnFile("y", nomDe("Neuf"));
        assert.strictEqual(fileDe(suite.base)[0].id, 1, "le numéro est bien réutilisé");
        suite.pc.depot = accepte;
        await demarrer(suite);
        assert.deepStrictEqual(suite.pc.depots, [nomDe("Ancien"), nomDe("Neuf")]);
        assert.strictEqual(barre(suite.c), A_TRANSFERER(1));

        // Dans la même page, et refusé à son tour : les deux sont comptés.
        const { c, pc, stockage } = await avecUnRefus();
        c.indexedDB = faireIndexedDB();
        await apres(5);
        await c.mettreEnFile("y", nomDe("Neuf"));
        pc.depot = refuse;
        await c.ecoulerFile();
        assert.deepStrictEqual(pc.depots, [nomDe("Refuse"), nomDe("Neuf")]);
        assert.strictEqual(barre(c), A_TRANSFERER(2));
        assert.strictEqual(new Set(listeEcrite(stockage).map((e) => e.id)).size, 2);
    });

    await cas("Q3a la barre garde la saisie pour E3, E4, E5 sans copie, E7 et E8, pas pour "
            + "les autres", async () => {
        const scenarios = [
            ["E1", false, (t) => {}],
            ["E2", false, (t) => { t.pc.eteindre(); }],
            ["E3", true, (t) => { t.pc.depot = refuse; }],
            ["E4", true, (t) => { t.pc.eteindre(); t.base._pannes.add = "commit"; }],
            ["E5", false, (t) => { t.pc.eteindre(); t.base._pannes.getAll = "requete"; }],
            ["E5 sans copie", true, (t) => { t.pc.eteindre(); t.c._tablette.echec = true;
                                             t.base._pannes.getAll = "requete"; }],
            ["E6", false, (t) => { t.c._tablette.echec = true; }],
            ["E7", true, (t) => { t.pc.eteindre(); t.c._tablette.echec = true; }],
            ["E8", true, (t) => { t.c._tablette.echec = true; t.pc.depot = refuse; }]
        ];
        for (const [nom, gardee, regler] of scenarios) {
            const tablette = await demarrer(await poste());
            regler(tablette);
            await exporter(tablette.c, "Jour");
            assert.strictEqual(String(barre(tablette.c)).endsWith(SAISIE), gardee,
                               nom + " : " + barre(tablette.c));
            // Jamais écrite : au rechargement, l'écran n'a plus la saisie.
            delete tablette.base._pannes.getAll;
            const repris = await recharger(tablette);
            assert.ok(!String(barre(repris.c)).includes(SAISIE), nom + " après rechargement");
        }
    });

    await cas("Q3b « Nouveau bilan » prévient avant d'effacer la seule saisie", async () => {
        const { c, pc, base } = await demarrer(await poste());
        c.initSauvegarde();
        c._tablette.echec = true;
        pc.depot = refuse;
        await exporter(c, "Jour");
        c._tablette.confirmer = false;
        nouveauBilan(c);
        assert.deepStrictEqual(c._tablette.questions, [SAISIE_PERDUE + EFFACER]);
        assert.strictEqual(barre(c), NULLE_PART(1) + " " + SAISIE);
        c._tablette.confirmer = true;
        nouveauBilan(c);
        assert.strictEqual(barre(c), NULLE_PART(1), "la phrase tombe, la liste reste");
        nouveauBilan(c);
        assert.strictEqual(c._tablette.questions[2], EFFACER);
    });

    await cas("Q3c « Restaurer » ne demande rien : la saisie passe de côté, et c'est "
            + "« Ignorer » sur elle qui prévient (C6-T10, B14)", async () => {
        const poser = async () => {
            const tablette = await demarrer(await poste());
            const { c, pc, stockage } = tablette;
            const nom = c.document.getElementById("nom");
            c.document.querySelectorAll = () => [nom];
            stockage.valeurs.set("bilan-posturo-brouillon", BROUILLON);
            c.initSauvegarde();
            pc.depot = refuse;
            await exporter(c, "Jour");
            tablette.nom = nom;
            tablette.deCote = () => JSON.parse(stockage.valeurs.get(
                "bilan-posturo-brouillons-de-cote")).bilans.map((e) => JSON.parse(e.brut).valeurs.nom);
            return tablette;
        };
        const ignorer = (c) => c._elements["btn-abandonner"].onclick();
        const { c, pc, nom, deCote } = await poser();
        restaurer(c);
        assert.deepStrictEqual(c._tablette.questions, [], "« Restaurer » ne demande rien");
        assert.strictEqual(nom.value, "Brouillon");
        assert.deepStrictEqual(deCote(), ["Jour"]);
        assert.strictEqual(barre(c), A_TRANSFERER(1) + " " + SAISIE);

        // « Nouveau bilan » efface le bilan restauré, pas la saisie : il ne prévient pas.
        c._tablette.confirmer = false;
        nouveauBilan(c);
        assert.deepStrictEqual(c._tablette.questions, [EFFACER]);

        // Refusé : rien ne part. Accepté : la phrase tombe.
        c._tablette.questions.length = 0;
        ignorer(c);
        assert.deepStrictEqual(c._tablette.questions, [IGNORER]);
        assert.deepStrictEqual(deCote(), ["Jour"]);
        assert.strictEqual(barre(c), A_TRANSFERER(1) + " " + SAISIE);
        c._tablette.confirmer = true;
        ignorer(c);
        assert.deepStrictEqual(deCote(), []);
        assert.strictEqual(barre(c), A_TRANSFERER(1));

        // Revenue à l'écran : « Nouveau bilan » prévient de nouveau.
        const retour = await poser();
        restaurer(retour.c);
        restaurer(retour.c);
        assert.strictEqual(retour.nom.value, "Jour");
        assert.deepStrictEqual(retour.c._tablette.questions, []);
        assert.strictEqual(barre(retour.c), A_TRANSFERER(1) + " " + SAISIE);
        retour.c._tablette.confirmer = false;
        nouveauBilan(retour.c);
        assert.deepStrictEqual(retour.c._tablette.questions, [SAISIE_PERDUE + EFFACER]);

        // Un autre bilan exporté avec succès ne lève pas la question sur la saisie de côté.
        const suite = await poser();
        restaurer(suite.c);
        suite.pc.depot = accepte;
        await exporter(suite.c, "Autre");
        assert.strictEqual(barre(suite.c), A_TRANSFERER(1) + " " + SAISIE);
        suite.c._tablette.confirmer = false;
        ignorer(suite.c);
        assert.deepStrictEqual(suite.c._tablette.questions, [IGNORER]);
        assert.deepStrictEqual(suite.deCote(), ["Jour"]);

        // « C'est fait » la libère aussi : ni phrase, ni question.
        const faite = await poser();
        restaurer(faite.c);
        toucherListe(faite.c);
        toucherListe(faite.c);
        assert.strictEqual(barre(faite.c), null);
        faite.c._tablette.questions.length = 0;
        ignorer(faite.c);
        assert.deepStrictEqual(faite.c._tablette.questions, []);

        // Partie par la file, elle n'a plus à être gardée.
        const file = await demarrer(await poste());
        const champ = file.c.document.getElementById("nom");
        file.c.document.querySelectorAll = () => [champ];
        file.stockage.valeurs.set("bilan-posturo-brouillon", BROUILLON);
        file.c.initSauvegarde();
        file.c._tablette.echec = true;
        file.pc.eteindre();
        await exporter(file.c, "Jour");
        restaurer(file.c);
        assert.strictEqual(barre(file.c), EN_ATTENTE(1) + " " + SAISIE);
        file.pc.allumer();
        await file.c.ecoulerFile();
        assert.strictEqual(barre(file.c), null);
        file.c._tablette.questions.length = 0;
        ignorer(file.c);
        assert.deepStrictEqual(file.c._tablette.questions, []);
    });

    await cas("Q3d la phrase tombe quand la saisie n'est plus seule, et pas avant", async () => {
        // Réexportée : arrivée sur le PC, ou en file avec sa copie.
        for (const panne of [false, true]) {
            const { c, pc } = await demarrer(await poste());
            pc.depot = refuse;
            await exporter(c, "Jour");
            if (panne) pc.eteindre(); else pc.allumer();
            await exporter(c, "Jour");
            assert.ok(!barre(c).includes(SAISIE), barre(c));
        }
        // Sans copie et en file (E7) : son dépôt la fait tomber, pas celui d'un autre.
        const { c, pc } = await avecUnAncien();
        c._tablette.echec = true;
        await exporter(c, "Jour");
        pc.depot = (nom) => (nom === nomDe("Ancien") ? accepte(nom) : coupure());
        await c.ecoulerFile();
        assert.strictEqual(barre(c), EN_ATTENTE(1) + " " + SAISIE);
        pc.allumer();
        await c.ecoulerFile();
        assert.strictEqual(barre(c), null);
        // « C'est fait » : seulement confirmé.
        const refusee = await demarrer(await poste());
        refusee.pc.depot = refuse;
        await exporter(refusee.c, "Jour");
        toucherListe(refusee.c);
        refusee.c._tablette.confirmer = false;
        toucherListe(refusee.c);
        assert.strictEqual(barre(refusee.c), A_TRANSFERER(1) + " " + SAISIE);
        refusee.c._tablette.confirmer = true;
        toucherListe(refusee.c);
        assert.strictEqual(barre(refusee.c), null);
    });

    await cas("Q4a inscrit avant la copie, sans copie, puis corrigé quand elle réussit", async () => {
        for (const regler of [(t) => { t.pc.depot = refuse; },
                              (t) => { t.pc.eteindre(); t.base._pannes.add = "commit"; }]) {
            const tablette = await demarrer(await poste());
            const { c, stockage } = tablette;
            regler(tablette);
            const copie = retenue();
            const vraie = c.enregistrerSurTablette;
            let commencee = false;
            c.enregistrerSurTablette = async (pdf, nom) => {
                commencee = true;
                await copie.promesse;
                return vraie(pdf, nom);
            };
            const exporte = exporter(c, "Jour");
            await jusqua(() => commencee);
            assert.strictEqual(listeEcrite(stockage)[0].copie, false);
            assert.strictEqual(barre(c), NULLE_PART(1) + " " + SAISIE, "copie qui ne finit pas");
            copie.lacher();
            await exporte;
            assert.strictEqual(listeEcrite(stockage)[0].copie, true);
            assert.strictEqual(barre(c), A_TRANSFERER(1) + " " + SAISIE);
        }
    });

    await cas("Q4b refusé pendant sa copie : l'inscription suit le sort de la copie", async () => {
        for (const echoue of [false, true]) {
            const { c, pc, stockage } = await demarrer(await poste());
            pc.eteindre();
            c._tablette.echec = echoue;
            const copie = retenue();
            const vraie = c.enregistrerSurTablette;
            let commencee = false;
            c.enregistrerSurTablette = async (pdf, nom) => {
                commencee = true;
                await copie.promesse;
                return vraie(pdf, nom);
            };
            const exporte = exporter(c, "Jour");
            await jusqua(() => commencee);
            pc.allumer();
            pc.depot = refuse;
            await c.ecoulerFile();
            assert.strictEqual(listeEcrite(stockage)[0].copie, false, "pas encore copié");
            copie.lacher();
            await exporte;
            assert.deepStrictEqual(listeEcrite(stockage).map((e) => e.copie), [!echoue]);
        }
    });

    await cas("Q5 tout « à la main » dit quoi faire si le PDF n'y est pas", async () => {
        const dits = [];
        const relever = (c) => dits.push(vu(c), barre(c));
        const { c, pc, base } = await demarrer(await poste());
        pc.depot = refuse;
        await exporter(c, "Un");
        relever(c);
        await c.mettreEnFile("x", nomDe("Deux"));
        await c.mettreEnFile("y", nomDe("Trois"));
        await c.ecoulerFile();
        relever(c);
        toucherListe(c);
        relever(c);
        pc.eteindre();
        base._pannes.add = "commit";
        await exporter(c, "Quatre");
        relever(c);
        const aLaMain = dits.filter((d) => d && d.includes("à la main"));
        assert.ok(aLaMain.length >= 5, String(aLaMain.length));
        for (const dit of aLaMain) {
            for (const suite of dit.split("à la main").slice(1)) {
                assert.ok(suite.startsWith(" ; s'il n'y est pas, refaites le bilan.")
                          || suite.startsWith(" ; s'il en manque un, refaites le bilan."), dit);
            }
        }
        const listes = dits.filter((d) => d && d.startsWith("Pas sur le PC, à transférer"));
        assert.ok(listes.length === 1 && listes[0].endsWith(CONSIGNE_PLUSIEURS), String(listes));
    });

    await cas("Q6 la liste se masque au bout de 30 s sans rien acquitter", async () => {
        const { c, stockage } = await avecUnRefus();
        toucherListe(c);
        c._horloge.avancer(29999);
        assert.strictEqual(vu(c), LISTE(nomDe("Refuse")));
        c._horloge.avancer(1);
        assert.strictEqual(vu(c), null);
        assert.strictEqual(libelle(c), "Voir lesquels");
        assert.strictEqual(listeEcrite(stockage).length, 1);
        assert.strictEqual(barre(c), A_TRANSFERER(1));
        assert.deepStrictEqual(c._tablette.questions, []);

        // Une confirmation refusée relance le délai ; un autre message l'annule.
        toucherListe(c);
        c._horloge.avancer(20000);
        c._tablette.confirmer = false;
        toucherListe(c);
        c._horloge.avancer(29999);
        assert.strictEqual(vu(c), LISTE(nomDe("Refuse")));
        c._horloge.avancer(1);
        assert.strictEqual(vu(c), null);
        toucherListe(c);
        c.annoncer("Le dossier n'a pas pu être enregistré.", "erreur", true);
        c._horloge.avancer(60000);
        assert.strictEqual(vu(c), "Le dossier n'a pas pu être enregistré.");

        // « Nouveau bilan » ôte le nom de l'écran, la barre reste.
        c.initSauvegarde();
        c._tablette.confirmer = true;
        toucherListe(c);
        nouveauBilan(c);
        assert.strictEqual(vu(c), "Nouvelle fiche vierge.");
        assert.strictEqual(barre(c), A_TRANSFERER(1));
    });
}

/* ============= C6-T10, e2 : les restes de la file, dans la page ============= */

async function casC6T10() {
    await cas("e2-L1 le refusé reste 10 s en file, quel que soit l'onglet qui l'apprend", async () => {
        const a = await demarrer(await poste());
        await a.c.mettreEnFile("x", nomDe("Un"));
        a.pc.depot = refuse;
        await a.c.ecoulerFile();
        a.c._horloge.avancer(9000);
        await a.c.ecoulerFile();
        assert.deepStrictEqual(nomsEnFile(a.base), [nomDe("Un")], "à 9 s, encore en file");

        // Un autre onglet l'apprend maintenant : ses 10 s commencent maintenant.
        const b = await demarrer(await poste(a));
        assert.strictEqual(barre(b.c), A_TRANSFERER(1));
        b.c._horloge.avancer(9000);
        await b.c.ecoulerFile();
        assert.deepStrictEqual(nomsEnFile(a.base), [nomDe("Un")], "l'autre onglet attend aussi");
        a.c._horloge.avancer(1000);
        await a.c.ecoulerFile();
        assert.deepStrictEqual(fileDe(a.base), [], "à 10 s, retiré");
        assert.strictEqual(a.pc.depots.length, 1, "le refusé a été renvoyé");

        const d = await demarrer(await poste());
        await d.c.mettreEnFile("x", nomDe("Deux"));
        d.pc.depot = refuse;
        await d.c.ecoulerFile();
        const e = await demarrer(await poste(d));
        e.c._horloge.avancer(10000);
        await e.c.ecoulerFile();
        assert.deepStrictEqual(fileDe(d.base), []);
    });

    await cas("e2-L2 « C'est fait » pendant la copie : le bilan est réinscrit, avec son sort", async () => {
        const sorts = [
            ["refusé", async (t) => { t.pc.depot = refuse; }],
            ["hors file", async (t) => { t.base._pannes.add = "commit"; t.pc.eteindre(); }],
            ["refusé par une tournée", async (t) => { t.pc.eteindre(); }]
        ];
        for (const [sort, regler] of sorts) {
            for (const reussie of [true, false]) {
                const t = await demarrer(await poste());
                await regler(t);
                const dossier = faireDossier();
                const copie = retenue();
                dossier.attente = copie.promesse;
                await choisirDossier(t.c, dossier);
                const fini = exporter(t.c, "Jour");
                await jusqua(() => dossier.fichiers.size === 1);
                if (sort === "refusé par une tournée") {
                    t.pc.depot = refuse;
                    await t.c.ecoulerFile();
                }
                toucherListe(t.c);
                toucherListe(t.c);
                assert.deepStrictEqual(listeEcrite(t.stockage), [], sort + " : acquitté");
                if (!reussie) {
                    t.c._tablette.echec = true;
                    dossier.fichiers.get = () => { throw new Error("disque"); };
                    copie.lacher(Promise.reject(new Error("copie refusée")));
                } else {
                    copie.lacher();
                }
                await fini;
                assert.deepStrictEqual(listeEcrite(t.stockage).map((e) => e.copie), [reussie],
                                       sort + ", copie " + (reussie ? "réussie" : "échouée"));
                // Refusé par une tournée, l'export le dit « en file » : avec sa
                // copie, il ne retient pas l'écran (C6-T11, inchangé).
                const retient = !(reussie && sort === "refusé par une tournée");
                assert.strictEqual(barre(t.c), (reussie ? A_TRANSFERER(1) : NULLE_PART(1))
                                   + (retient ? " " + SAISIE : ""));
            }
        }
    });

    await cas("e2-L3 deux onglets, stockage plein puis libéré : trois bilans, aucun doublon", async () => {
        const a = await demarrer(await poste());
        const b = await demarrer(await poste(a));
        a.base._pannes.add = "commit";
        a.pc.eteindre();
        const dossier = faireDossier();
        const copie = retenue();
        dossier.attente = copie.promesse;
        await choisirDossier(a.c, dossier);
        const fini = exporter(a.c, "Un");
        await jusqua(() => dossier.fichiers.size === 1);
        // Le stockage se remplit pendant la copie : « la copie est là » reste en mémoire.
        a.stockage.panne = true;
        copie.lacher();
        await fini;
        assert.deepStrictEqual(listeEcrite(a.stockage).map((e) => e.copie), [false]);

        a.stockage.panne = false;
        await choisirDossier(a.c, null);           // l'autre onglet télécharge
        const connus = () => JSON.parse(vm.runInContext("JSON.stringify(aTransferer)", a.c));
        await exporter(b.c, "Deux");
        assert.strictEqual(connus().length, 2);
        await exporter(b.c, "Trois");
        assert.strictEqual(connus().length, 3);
        assert.strictEqual(new Set(connus().map((e) => e.id)).size, 3);
        // À identifiant égal, la mémoire : « Un » garde sa copie.
        assert.strictEqual(connus().filter((e) => e.id === listeEcrite(a.stockage)[0].id
                                           && e.copie).length, 1);
    });

    await cas("e2-L4 « toujours en attente » redit la cause quand elle change", async () => {
        const a = await avecUnAncien();
        await reessayer(a.c);
        assert.strictEqual(vu(a.c), R2_UN(MUET));
        a.pc.depot = () => reponse(401, {});
        await a.c.ecoulerFile();
        attendu(a.c, R2_UN(IDENTIFIANTS), "avertissement");
        a.pc.allumer();
        await a.c.ecoulerFile();
        attendu(a.c, F2, "succes");

        // Un bilan parti par un autre onglet n'a pas été vu déposé : pas de « sur le PC ».
        const b = await avecUnAncien();
        await b.c.mettreEnFile("y", nomDe("Autre"));
        await reessayer(b.c);
        assert.strictEqual(vu(b.c), R2_PLUSIEURS(MUET));
        await b.c.retirerDeLaFile(fileDe(b.base)[0].id);
        b.pc.depot = () => reponse(401, {});
        await b.c.ecoulerFile();
        assert.strictEqual(vu(b.c), R2_UN(IDENTIFIANTS));
        b.pc.allumer();
        await b.c.ecoulerFile();
        attendu(b.c, R1, "succes");
    });

    await cas("e2-L5 un nom pris dans le dossier n'est pas écrasé, et l'écran cite le nom écrit", async () => {
        const { c, pc } = await demarrer(await poste());
        const nom = nomDe("Jour");
        const suivi = (rang) => nom.replace(".pdf", "-" + rang + ".pdf");
        const dossier = faireDossier({ [nom]: "ancien", [suivi(2)]: null });
        await choisirDossier(c, dossier);
        await exporter(c, "Jour");
        attendu(c, DANS_LE_DOSSIER(suivi(3)) + " et déposé sur le PC : " + nom, "succes");
        assert.strictEqual(dossier.fichiers.get(nom), "ancien");
        assert.strictEqual(dossier.fichiers.get(suivi(2)), null);
        assert.strictEqual(dossier.fichiers.get(suivi(3)), "%PDF-1");
        assert.strictEqual(pc.depots[0], nom, "le nom envoyé au PC ne change pas");

        pc.eteindre();
        await exporter(c, "Jour");
        pc.depot = refuse;
        await c.ecoulerFile();
        attendu(c, R3_UN(suivi(4), MOTIF), "erreur");
    });

    await cas("e2-L6 dossier qui ne répond pas, ou plus de nom libre : rien n'y est écrit", async () => {
        const nom = nomDe("Jour");
        const pleins = { [nom]: "ancien" };
        for (let i = 2; i <= 99; i += 1) pleins[nom.replace(".pdf", "-" + i + ".pdf")] = "ancien";
        const inconnu = faireDossier({ [nom]: "ancien" });
        inconnu.refus = "SecurityError";
        for (const dossier of [inconnu, faireDossier(pleins)]) {
            const { c } = await demarrer(await poste());
            const avant = JSON.stringify([...dossier.fichiers]);
            await choisirDossier(c, dossier);
            await exporter(c, "Jour");
            attendu(c, E1(nom), "succes");
            assert.strictEqual(JSON.stringify([...dossier.fichiers]), avant);
            assert.deepStrictEqual(c._tablette.telecharges, [nom]);
        }
    });

    await cas("e2-L7 la liste cite le fichier de la tablette, pas le nom envoyé au PC", async () => {
        const { c, pc } = await demarrer(await poste());
        const nom = nomDe("Jour");
        const second = nom.replace(".pdf", "-2.pdf");
        await choisirDossier(c, faireDossier({ [nom]: "ancien" }));
        pc.eteindre();
        await exporter(c, "Jour");
        pc.depot = refuse;
        await c.ecoulerFile();
        assert.strictEqual(barre(c), A_TRANSFERER(1));
        toucherListe(c);
        attendu(c, LISTE(second), "erreur");
    });
}

async function casApresRevue() {
    await cas("e2-L8 une écriture ratée ne laisse pas un fichier vide sous le nom du bilan", async () => {
        const nom = nomDe("Jour");
        const { c } = await demarrer(await poste());
        const dossier = faireDossier();
        dossier.pleine = true;
        await choisirDossier(c, dossier);
        await exporter(c, "Jour");
        attendu(c, E1(nom), "succes");
        assert.deepStrictEqual([...dossier.fichiers], []);
        assert.deepStrictEqual(c._tablette.telecharges, [nom]);

        // Rempli entre-temps par un autre : on n'y touche pas.
        dossier.pleine = false;
        dossier.attente = { then(ok, non) {
            dossier.fichiers.set(nom, "d'un autre onglet");
            non(new Error("refus"));
        } };
        await exporter(c, "Jour");
        assert.strictEqual(dossier.fichiers.get(nom), "d'un autre onglet");
    });
}
