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
 *     node tests/test_file_depots.js --mutation J1     (J1 à J9)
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
    J3: { attendu: "T3", quoi: "« Réessayer » ignore les refus",
          avant: "} else if (refusDeLaPage.length) {", apres: "} else if (false) {" },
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
    J8: { attendu: "F1", quoi: "le message orange survit au départ du bilan",
          avant: "else actualiserAttente(tournee, entrees);", apres: "" },
    J9: { attendu: "T10", quoi: "/sante n'est pas interrogée",
          avant: "const repond = await serveurRepond();", apres: "const repond = false;" }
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

/** De quoi aller jusqu'au bout d'un export : champs, capture, PDF, tablette. */
function charger(reponsesFetch) {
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
        indexedDB: faireIndexedDB(),
        getComputedStyle: () => ({ getPropertyValue: () => "#FFFFFF", backgroundColor: "#FFFFFF" }),
        html2canvas: () => Promise.resolve(canvas()),
        document: { addEventListener() {}, getElementById: element,
                    documentElement: {}, body: {},
                    createElement: (tag) => (tag === "canvas" ? canvas() : element("cree-" + tag)),
                    querySelectorAll: () => [], querySelector: () => null },
        window: {
            addEventListener() {}, isSecureContext: true,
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
        localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
        btoa: (s) => Buffer.from(s, "binary").toString("base64"),
        unescape, encodeURIComponent
    };
    vm.createContext(contexte);
    vm.runInContext(SOURCE, contexte);
    contexte._elements = elements;
    contexte._horloge = horloge;
    contexte._tablette = tablette;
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
const R1 = "Tout est déposé sur le PC.";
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
 * remplacent ; par défaut le PC accepte tout.
 */
async function poste() {
    const pc = { depots: [], sondes: 0, depot: accepte,
                 sante: () => reponse(200, {}) };
    const c = charger((url, options) => {
        if (url === "/cabinet") return reponse(200, CABINET);
        if (url === "/sante") { pc.sondes += 1; return pc.sante(options); }
        if (url === "/depot") {
            const nom = Buffer.from(options.headers["X-Fichier"], "base64").toString("utf8");
            pc.depots.push(nom);
            return pc.depot(nom, options);
        }
        return reponse(404, {});
    });
    await c.chargerCabinet();
    c.appliquerCabinet();
    c.document.getElementById("date-bilan").value = "2030-01-15";
    pc.eteindre = () => { pc.depot = coupure; pc.sante = coupure; };
    pc.allumer = () => { pc.depot = accepte; pc.sante = () => reponse(200, {}); };
    return { c, pc, base: c.indexedDB };
}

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

        // Refusé à une tournée, le reste part au geste suivant : jamais « Tout est déposé ».
        ({ c, pc } = await poste());
        await c.mettreEnFile("x", nomDe("Refuse"));
        await c.mettreEnFile("y", nomDe("Attend"));
        pc.depot = (nom) => (nom === nomDe("Refuse") ? refuse() : coupure());
        await c.ecoulerFile();
        attendu(c, R3_UN(nomDe("Refuse"), MOTIF), "erreur");
        pc.allumer();
        await reessayer(c);
        attendu(c, R3_UN(nomDe("Refuse"), MOTIF), "erreur");
        assert.strictEqual(barre(c), null);
    });

    await cas("T4 le message de l'export porte sur ce bilan, et un refus ancien reste dit", async () => {
        // Ancien refusé, bilan du jour déposé.
        let { c, pc } = await poste();
        await c.mettreEnFile("x", nomDe("Ancien"));
        pc.depot = (nom) => (nom === nomDe("Ancien") ? refuse() : accepte(nom));
        await exporter(c, "Jour");
        attendu(c, E1(nomDe("Jour")) + " " + R3_UN(nomDe("Ancien"), MOTIF), "erreur");

        // Ancien déposé, bilan du jour refusé.
        ({ c, pc } = await poste());
        await c.mettreEnFile("x", nomDe("Ancien"));
        pc.depot = (nom) => (nom === nomDe("Ancien") ? accepte(nom) : refuse());
        await exporter(c, "Jour");
        attendu(c, E3(MOTIF), "erreur");

        // Ancien refusé, bilan du jour en attente : le refus survit à son départ.
        ({ c, pc } = await poste());
        await c.mettreEnFile("x", nomDe("Ancien"));
        pc.depot = (nom) => (nom === nomDe("Ancien") ? refuse() : coupure());
        await exporter(c, "Jour");
        attendu(c, E2(COUPURE) + " " + R3_UN(nomDe("Ancien"), MOTIF), "erreur");
        pc.allumer();
        await c.ecoulerFile();
        attendu(c, F1(nomDe("Jour")) + " " + R3_UN(nomDe("Ancien"), MOTIF), "erreur");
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

        // Parti par un autre onglet : masqué, sans rien prétendre.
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
        assert.strictEqual(vu(c), null);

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
        // Refusé : dit une fois, sans redite à la suite.
        attendu(await retireAilleurs((pc) => { pc.depot = refuse; }), E3(MOTIF), "erreur");
    });
}
