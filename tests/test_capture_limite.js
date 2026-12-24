/*
 * Tests de la capture perdue (C6-T15). Safari borne la surface d'un canevas :
 * au-delà il ne lève rien, le canevas se lit transparent et toDataURL() rend
 * « data:, ». Le PDF sortait vide et l'écran annonçait « déposé sur le PC ».
 *
 * Les doubles imitent ce silence : un canevas trop grand est créé sans erreur,
 * et ne se trahit que si l'on relit son contenu. `script.js` est chargé dans un
 * contexte `vm`, jamais recopié ; ses constantes sont lues dans le contexte.
 *
 *     node tests/test_capture_limite.js
 *     SCRIPT_A_TESTER=/copie/mutée/script.js node tests/test_capture_limite.js
 */

const fs = require("fs"), vm = require("vm"), assert = require("assert");
const path = require("path");
const { faireIndexedDB } = require("./outils/faux_indexeddb.js");

const SCRIPT = process.env.SCRIPT_A_TESTER
    ? path.resolve(process.env.SCRIPT_A_TESTER)
    : path.join(__dirname, "..", "formulaire", "script.js");

const BORNE_SAFARI = 16777216;
const CABINET = { praticien: "Dr Témoin", adresse: "1 rue du Test", courriel: "", telephone: "",
                  convention_nommage: "" };

/**
 * `reglages.retient(largeur, hauteur)` : la capture de cette taille est-elle
 * gardée par la tablette ? `reglages.pageRetient` : idem pour le canevas d'une
 * page. `reglages.lecture` remplace la lecture d'un point ; `sansContexte` prive
 * la capture, elle seule, de son contexte.
 */
function charger(reglages) {
    const largeur = reglages.largeur || 1116, hauteur = reglages.hauteur || 3970;
    const vu = { captures: [], canevas: [], images: 0, enFile: [], depots: 0, copies: 0,
                 annonces: [], notees: [] };
    const elements = {};
    const boite = (haut, h) => ({ left: 0, right: largeur, width: largeur,
                                  top: haut, bottom: haut + h, height: h });
    const element = (id) => (elements[id] = elements[id] || {
        id, value: "", hidden: true, textContent: "", className: "", style: {}, children: [],
        classList: { contains: () => false },
        appendChild(enfant) { this.textContent += enfant.textContent || ""; },
        addEventListener() {},
        getBoundingClientRect: () => boite(0, hauteur),
        querySelectorAll: (s) => s === ".bloc"
            ? [0, 1, 2].map((i) => ({ id: "b" + i, className: "bloc",
                getBoundingClientRect: () => boite(i * hauteur / 3, hauteur / 3) }))
            : []
    });
    const canevas = (l, h, retient, sansContexte) => {
        const c = {
            width: l, height: h,
            getContext: () => sansContexte ? null : ({
                fillRect() {}, drawImage() {},
                getImageData(x, y) {
                    if (reglages.lecture) return reglages.lecture(x, y, c);
                    // Hors du canevas, un vrai navigateur rend du transparent.
                    const dedans = x >= 0 && y >= 0 && x < c.width && y < c.height;
                    return { data: [0, 0, 0, dedans && retient() ? 255 : 0] };
                }
            }),
            toDataURL: () => retient() ? "data:image/jpeg;base64,AAAA" : "data:,"
        };
        vu.canevas.push(c);
        return c;
    };
    const contexte = {
        console: { log() {}, warn() {}, error() {} },
        setTimeout, clearTimeout, setInterval: () => 0, Promise, Date, JSON, Math,
        AbortController: class { constructor() { this.signal = {}; } abort() {} },
        getComputedStyle: () => ({ getPropertyValue: () => "#FFFFFF", backgroundColor: "#FFFFFF" }),
        html2canvas(el, options) {
            const l = Math.floor(largeur * options.scale), h = Math.floor(hauteur * options.scale);
            vu.captures.push({ l, h, echelle: options.scale });
            if (reglages.pendant) reglages.pendant(vu.captures.length, element);
            return Promise.resolve(canevas(l, h, () => reglages.retient(l, h), reglages.sansContexte));
        },
        fetch(url) {
            const chemin = String(url).split("?")[0];
            if (chemin === "/cabinet") return Promise.resolve({ ok: true, json: async () => CABINET });
            if (chemin === "/depot") {
                vu.depots += 1;
                return Promise.resolve({ ok: true, json: async () => ({ ok: true, fichier: "x.pdf" }) });
            }
            if (chemin === "/sante") return Promise.resolve({ ok: true });
            return Promise.reject(new Error("fetch non simulé pour " + url));
        },
        document: {
            addEventListener() {}, getElementById: element, documentElement: {}, body: {},
            createElement: (tag) => tag === "canvas"
                ? canevas(0, 0, reglages.pageRetient || (() => true))
                : { tagName: tag, textContent: "" },
            querySelectorAll: () => [], querySelector: () => null
        },
        window: {
            addEventListener() {}, isSecureContext: true, showDirectoryPicker: undefined,
            jspdf: { jsPDF: function () {
                return { addPage() {}, setFillColor() {}, rect() {}, setFontSize() {},
                         setTextColor() {}, text() {}, addImage() { vu.images += 1; },
                         output: () => "blob-factice", save() { vu.copies += 1; } };
            } },
            getComputedStyle: () => ({})
        },
        navigator: { onLine: true },
        localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
        indexedDB: faireIndexedDB(),
        btoa: (s) => Buffer.from(s, "binary").toString("base64"), unescape, encodeURIComponent
    };
    vm.createContext(contexte);
    vm.runInContext(fs.readFileSync(SCRIPT, "utf8"), contexte, { filename: "script.js" });

    // Espions, posés sur les fonctions globales que l'export appelle par leur nom.
    const mettreEnFile = contexte.mettreEnFile;
    contexte.mettreEnFile = function (blob, nom) {
        vu.enFile.push(nom);
        return mettreEnFile.apply(this, arguments);
    };
    contexte.annoncer = (message, genre, persistant) => vu.annonces.push({ message, genre, persistant });
    // La photo porte le nom affiché quand elle est prise.
    contexte.sauvegarder = () => {
        contexte.__photo = "photo de " + element("nom").value;
        vm.runInContext("ecrit = __photo", contexte);
        return true;
    };
    contexte.noterSurLePC = (photo) => vu.notees.push(photo);
    return { c: contexte, vu, element };
}

const lire = (c, nom) => vm.runInContext(nom, c);

async function exporter(reglages) {
    const env = charger(reglages);
    await env.c.chargerCabinet();
    env.c.appliquerCabinet();
    await env.c.exporterBilanPDF();
    return env;
}

function verifierRienParti(vu) {
    assert.deepStrictEqual(vu.enFile, [], "rien dans la file");
    assert.strictEqual(vu.depots, 0, "aucun dépôt");
    assert.strictEqual(vu.copies, 0, "aucune copie sur la tablette");
    assert.deepStrictEqual(vu.notees, [], "aucun bilan noté « sur le PC »");
}

const sousLaBorne = (l, h) => l * h <= BORNE_SAFARI;
let echecs = 0, nb = 0;
async function cas(nom, fn) {
    nb += 1;
    try { await fn(); console.log("ok - " + nom); }
    catch (e) { echecs += 1; console.log("ECHEC - " + nom + "\n    " + e.message.split("\n").join("\n    ")); }
}

(async () => {
    await cas("A3 : une capture saine se fait une seule fois, à l'échelle 2", async () => {
        const { vu } = await exporter({ retient: () => true });
        assert.deepStrictEqual(vu.captures.map((x) => x.echelle), [2]);
        assert.strictEqual(vu.depots, 1);
        assert.ok(vu.notees.length > 0, "le bilan est noté « sur le PC »");
    });

    await cas("A1 : au-delà de la borne de Safari, la seconde capture tient et le bilan part", async () => {
        const { vu } = await exporter({ retient: sousLaBorne });
        assert.strictEqual(vu.captures.length, 2);
        assert.ok(!sousLaBorne(vu.captures[0].l, vu.captures[0].h), "le premier essai dépasse la borne");
        assert.ok(sousLaBorne(vu.captures[1].l, vu.captures[1].h), "le second tient");
        assert.ok(vu.captures[1].l * vu.captures[1].h > 0.99 * BORNE_SAFARI, "sans réduire plus qu'il ne faut");
        assert.ok(vu.images > 0);
        assert.strictEqual(vu.depots, 1);
        assert.strictEqual(vu.enFile.length, 1);
        assert.strictEqual(vu.copies, 1);
    });

    await cas("A1 : la largeur réduite est un nombre entier de pixels, à toute largeur d'écran", async () => {
        const { c } = charger({ retient: () => true });
        for (let largeur = 700; largeur <= 1400; largeur += 0.5) {
            const e = c.echelleSuivante(largeur, 5000, 2);
            const reste = largeur * e - Math.floor(largeur * e);
            assert.ok(reste < 0.02, "largeur " + largeur + " : reste " + reste);
            assert.ok(sousLaBorne(largeur * e, 5000 * e), "largeur " + largeur + " : borne dépassée");
        }
    });

    await cas("D3 : sous la borne mais sans mémoire, on réduit encore, jusqu'au plancher", async () => {
        const { vu } = await exporter({ retient: (l, h) => l * h < 6e6 });
        assert.ok(vu.captures.length > 2);
        vu.captures.forEach((x, i) => {
            if (i) assert.ok(x.echelle < vu.captures[i - 1].echelle, "chaque essai est plus petit");
            assert.ok(x.echelle >= 1, "jamais sous la définition de l'écran");
        });
        assert.strictEqual(vu.depots, 1);
    });

    await cas("A2 : aucune capture ne tient, l'export est refusé et rien ne part", async () => {
        const { c, vu, element } = await exporter({ retient: () => false });
        const message = lire(c, "MESSAGE_CAPTURE_IMPOSSIBLE");
        assert.deepStrictEqual(vu.annonces, [{ message, genre: "erreur", persistant: true }]);
        assert.ok(/saisie est conservée/.test(message));
        verifierRienParti(vu);
        assert.ok(vu.captures.every((x) => x.echelle >= 1));
        assert.strictEqual(element("btn-export").style.display, "block", "le bouton revient");
        assert.strictEqual(lire(c, "exportEnCours"), false, "un nouvel essai est possible");
    });

    await cas("A2 : une capture à moitié perdue, un seul coin lisible, n'est pas retenue", async () => {
        for (const perdu of ["debut", "fin"]) {
            const { vu } = await exporter({ retient: () => true, lecture: (x, y) => ({
                data: [0, 0, 0, ((x === 0 && y === 0) === (perdu === "debut")) ? 0 : 255] }) });
            verifierRienParti(vu);
        }
    });

    await cas("A4 : le nom et la photo sont ceux du dernier essai, pas du premier", async () => {
        const { vu } = await exporter({
            retient: sousLaBorne,
            pendant: (essai, element) => { if (essai === 1) element("nom").value = "Second"; }
        });
        assert.strictEqual(vu.captures.length, 2);
        assert.ok(/Second/.test(vu.enFile[0]), "nom : " + vu.enFile[0]);
        // Notée par la tournée de la file puis par l'export : la même photo.
        assert.deepStrictEqual([...new Set(vu.notees)], ["photo de Second"]);
    });

    await cas("A5 : une page qui ne donne pas un JPEG fait échouer l'export", async () => {
        const { vu } = await exporter({ retient: () => true, pageRetient: () => false });
        assert.strictEqual(vu.images, 0, "aucune page vide dans le PDF");
        verifierRienParti(vu);
        assert.strictEqual(vu.annonces.length, 1);
        assert.ok(/a échoué/.test(vu.annonces[0].message));
    });

    await cas("A6 : une lecture impossible n'est jamais prise pour une capture saine", async () => {
        const leve = await exporter({ retient: () => true, lecture: () => { throw new Error("illisible"); } });
        verifierRienParti(leve.vu);
        assert.strictEqual(leve.vu.annonces[0].genre, "erreur");
        const nul = await exporter({ retient: () => true, sansContexte: true });
        verifierRienParti(nul.vu);
        assert.strictEqual(nul.vu.annonces[0].genre, "erreur");
        const { c } = charger({ retient: () => true });
        assert.strictEqual(c.captureLisible({ width: 0, height: 0 }), false);
    });

    await cas("D7 : chaque canevas rend sa mémoire, essai perdu compris", async () => {
        const { vu } = await exporter({ retient: sousLaBorne });
        assert.ok(vu.canevas.length >= 3);
        vu.canevas.forEach((x) => assert.deepStrictEqual([x.width, x.height], [0, 0]));
    });

    console.log("\n" + nb + " cas joués, " + echecs + " en échec.");
    process.exit(echecs ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
