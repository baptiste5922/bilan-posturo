/*
 * Licence d'abonnement côté navigateur (C8-T1) : bandeau, garde d'export, file.
 *
 * Ce que ces essais gardent, dans l'ordre où une régression ferait le plus mal :
 *
 *  - un bilan produit ou en file n'est JAMAIS touché par la licence (N4, N8) ;
 *  - l'export d'un NOUVEAU bilan n'est refusé que si le PC et la tablette disent
 *    tous deux « expirée » (N2, N3), et que tout le reste laisse exporter (N7) ;
 *  - le refus se fait AVANT toute capture et toute mise en file (N2) ;
 *  - le bandeau n'entre jamais dans #form-bilan, donc jamais dans le PDF (N5).
 *
 * IndexedDB, fetch, le DOM, l'horloge et les minuteries sont simulés au strict
 * nécessaire. La date de la tablette est fixée par essai (`jour`) ; celle du PC
 * est ce que répond le double de /licence.
 *
 * SCRIPT_A_TESTER permet de rejouer ces essais contre une copie antérieure ou
 * mutée du fichier (preuve qu'ils échouaient avant le correctif) :
 *
 *     node tests/test_licence_navigateur.js
 *     SCRIPT_A_TESTER=/chemin/vers/script.js node tests/test_licence_navigateur.js
 */

const fs = require("fs"), vm = require("vm"), assert = require("assert");
const path = require("path");

const RACINE = path.join(__dirname, "..");
const SCRIPT = process.env.SCRIPT_A_TESTER
    ? path.resolve(process.env.SCRIPT_A_TESTER)
    : path.join(RACINE, "formulaire", "script.js");

// Reprise de tests/test_file_depots.js : même simulation d'IndexedDB.
function faireIndexedDB() {
    const magasins = {};
    const sequences = {};
    let versionBase = 0;
    const ok = (resultat) => {
        const r = { result: resultat };
        setTimeout(() => r.onsuccess && r.onsuccess(), 0);
        return r;
    };
    const objectStore = (nom) => ({
        add(valeur) {
            sequences[nom] = (sequences[nom] || 0) + 1;
            const id = sequences[nom];
            magasins[nom].set(id, Object.assign({ id }, valeur));
            return ok(id);
        },
        put(valeur, cle) { magasins[nom].set(cle, valeur); return ok(undefined); },
        get(cle) { return ok(magasins[nom].get(cle)); },
        getAll() { return ok([...magasins[nom].values()]); },
        delete(cle) { magasins[nom].delete(cle); return ok(undefined); }
    });
    return {
        _magasins: magasins,
        open(nom, version) {
            const requete = {
                result: {
                    objectStoreNames: { contains: (n) => n in magasins },
                    createObjectStore(n) { magasins[n] = new Map(); return objectStore(n); },
                    transaction: (n) => ({ objectStore })
                }
            };
            setTimeout(() => {
                if (version > versionBase) { versionBase = version; requete.onupgradeneeded(); }
                requete.onsuccess();
            }, 0);
            return requete;
        }
    };
}

/** Un élément DOM minimal : valeur, visibilité, texte, attributs, enfants. */
function creerElement(id, tag) {
    const element = {
        id, tagName: tag || "div", value: "", hidden: true, textContent: "",
        className: "", style: {}, complete: true, parentNode: null,
        classList: { contains: () => false },
        children: [], _attributs: {},
        appendChild(enfant) { enfant.parentNode = this; this.children.push(enfant); return enfant; },
        setAttribute(nom, valeur) { this._attributs[nom] = String(valeur); },
        getAttribute(nom) { return nom in this._attributs ? this._attributs[nom] : null; },
        addEventListener(type, f) { this["on" + type] = f; },
        getBoundingClientRect() { return { top: 0, bottom: 100, left: 0, right: 100, width: 100, height: 100 }; },
        querySelectorAll() { return [this]; }
    };
    return element;
}

/** <body> : l'ordre des enfants compte (le bandeau en est le premier). */
function creerBody() {
    const body = creerElement("", "body");
    body.insertBefore = function (nouveau, reference) {
        nouveau.parentNode = this;
        const rang = reference ? this.children.indexOf(reference) : -1;
        if (rang < 0) this.children.push(nouveau);
        else this.children.splice(rang, 0, nouveau);
        return nouveau;
    };
    Object.defineProperty(body, "firstChild", {
        get() { return this.children.length ? this.children[0] : null; }
    });
    return body;
}

const CABINET_BON = {
    praticien: "Dr Témoin", adresse: "1 rue du Test",
    courriel: "", telephone: "", convention_nommage: "", logo: ""
};

const reponseJson = (corps, ok = true, statut = 200) => Promise.resolve({
    ok, status: statut, json: () => Promise.resolve(corps)
});

/**
 * Un contexte chargé avec script.js.
 *   jour      : la date de la TABLETTE (AAAA-MM-JJ), midi, heure locale
 *   licence   : fonction (options) -> Promise, la réponse de GET /licence
 *   depot     : fonction () -> réponse de POST /depot (200 par défaut)
 *   brouillon : contenu initial de localStorage
 */
function charger(reglages) {
    const jour = reglages.jour || "2026-12-07";
    const [annee, mois, quantieme] = jour.split("-").map(Number);
    const instant = new Date(annee, mois - 1, quantieme, 12, 0, 0).getTime();
    class DateTablette extends Date {
        constructor(...arguments_) {
            if (arguments_.length === 0) super(instant);
            else super(...arguments_);
        }
        static now() { return instant; }
    }

    const elements = {};
    const body = creerBody();
    // Un contenu déjà présent : sans lui, « premier enfant de <body> » serait vrai de
    // n'importe quel ajout (le bandeau serait seul), et la garde ne mordrait pas.
    body.appendChild(creerElement("contenu-existant", "main"));
    const element = (id) => {
        // Le bandeau n'existe que s'il a été inséré dans <body> : jamais fabriqué
        // à la volée, sans quoi « aucun élément ajouté » ne se verrait pas.
        if (id === "bandeau-licence") {
            return body.children.find((e) => e.id === id) || null;
        }
        return (elements[id] = elements[id] || creerElement(id));
    };

    const compteurs = { html2canvas: 0, jsPDF: 0, depots: 0, licence: 0, cabinet: 0,
                        setItem: 0, removeItem: 0 };
    const journalFetch = [];
    const stockage = new Map(Object.entries(reglages.brouillon || {}));

    const pdfFactice = () => ({
        addPage() {}, setFillColor() {}, rect() {}, addImage() {},
        setFontSize() {}, setTextColor() {}, text() {},
        output() { return "blob-factice"; }, save() {}
    });
    const canvasFactice = (largeur, hauteur) => ({
        width: largeur, height: hauteur,
        getContext() { return { fillStyle: "", fillRect() {}, drawImage() {} }; },
        toDataURL() { return "data:image/jpeg;base64,"; }
    });

    class AbortControllerDouble {
        constructor() {
            const ecouteurs = [];
            this.signal = {
                aborted: false,
                addEventListener(type, f) { ecouteurs.push(f); }
            };
            this._ecouteurs = ecouteurs;
        }
        abort() { this.signal.aborted = true; this._ecouteurs.forEach((f) => f()); }
    }

    const contexte = {
        console,
        // Les minuteries longues (5 s, 3 s, 6 s) sont raccourcies : un essai ne
        // doit pas attendre un délai réel, seulement le voir se déclencher.
        setTimeout: (f, ms) => setTimeout(f, ms >= 1000 ? 25 : ms),
        clearTimeout,
        setInterval: (f, ms) => { contexte._intervalles.push({ f, ms }); return 0; },
        _intervalles: [],
        Promise, Date: DateTablette, JSON, Math,
        AbortController: AbortControllerDouble,
        getComputedStyle() { return { getPropertyValue: () => "#FFFFFF", backgroundColor: "#FFFFFF" }; },
        html2canvas() { compteurs.html2canvas += 1; return Promise.resolve(canvasFactice(100, 100)); },
        fetch(url, options) {
            const chemin = String(url).split("?")[0];
            journalFetch.push(chemin);
            if (chemin === "/cabinet") {
                compteurs.cabinet += 1;
                return reponseJson(CABINET_BON);
            }
            if (chemin === "/licence") {
                compteurs.licence += 1;
                return reglages.licence(options || {});
            }
            if (chemin === "/depot") {
                compteurs.depots += 1;
                return reglages.depot
                    ? reglages.depot()
                    : reponseJson({ ok: true, fichier: "Bilan_test.pdf" });
            }
            if (chemin === "/sante") return Promise.resolve({ ok: true });
            return Promise.reject(new Error("fetch non simulé pour " + url));
        },
        document: {
            addEventListener() {},
            getElementById: element,
            documentElement: {}, body,
            createElement(tag) {
                if (tag === "canvas") return canvasFactice(0, 0);
                return creerElement("", tag);
            },
            querySelectorAll: () => [],
            querySelector: () => null
        },
        window: {
            addEventListener() {},
            isSecureContext: true,
            showDirectoryPicker: undefined,   // force le repli pdf.save()
            jspdf: { jsPDF: function () { compteurs.jsPDF += 1; return pdfFactice(); } }
        },
        navigator: { onLine: true },
        localStorage: {
            getItem: (cle) => (stockage.has(cle) ? stockage.get(cle) : null),
            setItem(cle, valeur) { compteurs.setItem += 1; stockage.set(cle, String(valeur)); },
            removeItem(cle) { compteurs.removeItem += 1; stockage.delete(cle); }
        },
        indexedDB: faireIndexedDB(),
        btoa: (s) => Buffer.from(s, "binary").toString("base64"),
        unescape, encodeURIComponent
    };
    vm.createContext(contexte);
    vm.runInContext(fs.readFileSync(SCRIPT, "utf8"), contexte);
    contexte._elements = elements;
    contexte._body = body;
    contexte._compteurs = compteurs;
    contexte._journalFetch = journalFetch;
    contexte._stockage = stockage;
    // Un bilan est « saisi » : de quoi nommer le fichier.
    ["date-bilan", "nom", "prenom"].forEach((id, i) => {
        element(id).value = ["2026-12-07", "Dupont", "Léa"][i];
    });
    return contexte;
}

/** La réponse de GET /licence d'un PC qui juge `etat`. */
function etatPC(mode, etat, fin, limite) {
    return { mode, etat, fin: fin === undefined ? null : fin,
             limite_export: limite === undefined ? null : limite };
}
const SERVICE = (corps) => () => reponseJson(corps);

// Une licence terminée le 15 février 2027 : dernier jour d'export le 17 mars 2027.
const FIN = "2027-02-15", LIMITE = "2027-03-17";
const INACTIVE = etatPC("inactive", "inactive");
const VALIDE = etatPC("exiger", "valide", FIN, LIMITE);
const GRACE = etatPC("exiger", "grace", FIN, LIMITE);
const EXPIREE = etatPC("exiger", "expiree", FIN, LIMITE);

const MESSAGE_REFUS = "L'abonnement de ce poste a pris fin le 15 février 2027 : "
    + "l'export des nouveaux bilans est suspendu. Votre saisie est conservée, et les "
    + "bilans déjà produits restent sur le PC et sur la tablette. Prévenez le support.";
const BANDEAU_SUSPENDU = "L'abonnement de ce poste a pris fin le 15 février 2027. "
    + "L'export des nouveaux bilans est suspendu (dernier jour d'export : 17 mars 2027). "
    + "Vos bilans déjà produits ne sont pas touchés. Prévenez le support.";
const BANDEAU_A_VERIFIER = "La licence de ce poste est à vérifier. "
    + "L'export reste possible. Prévenez le support.";

function grace(restants) {
    return "L'abonnement de ce poste a pris fin le 15 février 2027. L'export des bilans "
        + "reste possible jusqu'au 17 mars 2027 (" + restants + "). "
        + "Prévenez le support pour le renouveler.";
}

/** Prépare un contexte : identité chargée (l'export ne s'arrête pas sur elle). */
async function pret(reglages) {
    const c = charger(reglages);
    await c.chargerCabinet();
    c.appliquerCabinet();
    return c;
}

function bandeau(c) {
    return c._body.children.find((e) => e.id === "bandeau-licence") || null;
}

function file(c) {
    const magasin = c.indexedDB._magasins["file-depots"];
    return magasin ? [...magasin.values()] : [];
}

function message(c) {
    return c._elements["zone-messages"] ? c._elements["zone-messages"].textContent : "";
}

// ---------------------------------------------------------------------------
// Extraction de fonctions du script, pour les gardes de texte (N8)
// ---------------------------------------------------------------------------

function extraireFonction(source, nom) {
    const debut = source.search(new RegExp("(?:async )?function " + nom + "\\("));
    assert.ok(debut >= 0, "fonction introuvable : " + nom);
    let i = source.indexOf("{", source.indexOf(")", debut));
    let profondeur = 0;
    for (; i < source.length; i++) {
        const c = source[i];
        if (c === "'" || c === '"' || c === "`") {
            for (i++; source[i] !== c; i++) if (source[i] === "\\") i++;
        } else if (c === "/" && source[i + 1] === "/") {
            i = source.indexOf("\n", i);
        } else if (c === "/" && source[i + 1] === "*") {
            i = source.indexOf("*/", i) + 1;
        } else if (c === "{") {
            profondeur++;
        } else if (c === "}") {
            profondeur--;
            if (profondeur === 0) return source.slice(debut, i + 1);
        }
    }
    throw new Error("accolade fermante introuvable : " + nom);
}

(async () => {
    // ===================================================================
    // N1. « inactive » et « valide » : export complet, file alimentée,
    //     aucun bandeau, aucun élément ajouté au DOM.
    // ===================================================================
    for (const [nom, corps] of [["inactive", INACTIVE], ["valide", VALIDE]]) {
        const c = await pret({ licence: SERVICE(corps) });
        const avant = c._body.children.length;
        await c.exporterBilanPDF();
        assert.strictEqual(c._compteurs.html2canvas, 1, nom + " : une capture attendue");
        assert.strictEqual(c._compteurs.jsPDF, 1, nom + " : un PDF attendu");
        assert.strictEqual(c._compteurs.depots, 1, nom + " : un dépôt attendu");
        assert.strictEqual(c._compteurs.licence, 1, nom + " : /licence relue avant l'export");
        assert.strictEqual(bandeau(c), null, nom + " : aucun bandeau ne doit exister");
        assert.strictEqual(c._body.children.length, avant,
            nom + " : aucun élément ne doit être ajouté au DOM");
        assert.deepStrictEqual(file(c), [], nom + " : la file est vidée par le dépôt");
        assert.ok(!/abonnement|licence/i.test(message(c)),
            nom + " : aucun message de licence : " + message(c));
        console.log("N1. " + nom + " : export complet, aucun bandeau, DOM inchangé");
    }

    // ===================================================================
    // N2. Les deux horloges expirées, mode « exiger » : le refus.
    // ===================================================================
    {
        const brouillon = { "bilan-posturo-brouillon-v1": '{"nom":"Dupont"}', "autre": "x" };
        const c = await pret({ licence: SERVICE(EXPIREE), jour: "2027-04-01",
                               brouillon });
        const stockageAvant = JSON.stringify([...c._stockage]);
        await c.exporterBilanPDF();

        assert.strictEqual(message(c), MESSAGE_REFUS);
        assert.strictEqual(c._elements["zone-messages"].className, "message erreur");
        assert.strictEqual(c._elements["zone-messages"].hidden, false, "message persistant");
        assert.strictEqual(c._compteurs.html2canvas, 0, "aucune capture");
        assert.strictEqual(c._compteurs.jsPDF, 0, "aucun PDF fabriqué");
        assert.strictEqual(c._compteurs.depots, 0, "aucun dépôt");
        assert.deepStrictEqual(file(c), [], "aucune entrée ajoutée à la file");
        assert.strictEqual(c._compteurs.setItem + c._compteurs.removeItem, 0,
            "le brouillon n'est pas touché");
        assert.strictEqual(JSON.stringify([...c._stockage]), stockageAvant);
        assert.strictEqual(c._elements["btn-export"].style.display, "block",
            "le bouton d'export est rendu");
        assert.strictEqual(bandeau(c).textContent, BANDEAU_SUSPENDU);

        console.log("N2. deux horloges expirées : message exact, ni capture, ni file, ni brouillon");
    }

    // N2 bis : le drapeau exportEnCours est relâché après un refus, et une licence
    // renouvelée rend l'export possible sur-le-champ, sans recharger la page
    // (retour arrière n°1).
    {
        let reponse = EXPIREE;
        const c = await pret({ licence: () => reponseJson(reponse), jour: "2027-04-01" });
        await c.exporterBilanPDF();
        assert.strictEqual(c._compteurs.depots, 0);
        reponse = etatPC("exiger", "valide", "2027-12-31", "2028-01-30");
        await c.exporterBilanPDF();
        assert.strictEqual(c._compteurs.html2canvas, 1, "licence renouvelée : l'export part");
        assert.strictEqual(c._compteurs.depots, 1);
        assert.strictEqual(bandeau(c).hidden, true, "le bandeau se masque");
        assert.strictEqual(bandeau(c).textContent, "");
        console.log("N2 bis. le refus ne bloque pas l'export suivant : licence renouvelée, export reparti");
    }

    // ===================================================================
    // N3. Une seule horloge expirée : export autorisé, bandeau « à vérifier ».
    // ===================================================================
    {
        // Le PC dit « expirée », la tablette est encore en grâce.
        const c = await pret({ licence: SERVICE(EXPIREE), jour: "2027-03-01" });
        await c.exporterBilanPDF();
        assert.strictEqual(c._compteurs.depots, 1, "PC seul expiré : l'export part");
        assert.strictEqual(c._compteurs.html2canvas, 1);
        assert.strictEqual(bandeau(c).textContent, BANDEAU_A_VERIFIER);
        assert.strictEqual(bandeau(c).hidden, false);
        assert.ok(!/suspendu/.test(message(c)), message(c));
    }
    {
        // Le PC dit « en grâce », la tablette est très en avance (2027-06-01).
        const c = await pret({ licence: SERVICE(GRACE), jour: "2027-06-01" });
        await c.exporterBilanPDF();
        assert.strictEqual(c._compteurs.depots, 1, "tablette seule expirée : l'export part");
        assert.strictEqual(bandeau(c).textContent, BANDEAU_A_VERIFIER);
    }
    {
        // Même chose avec un PC « valide » et une tablette expirée.
        const c = await pret({ licence: SERVICE(VALIDE), jour: "2027-06-01" });
        await c.exporterBilanPDF();
        assert.strictEqual(c._compteurs.depots, 1);
        assert.strictEqual(bandeau(c).textContent, BANDEAU_A_VERIFIER);
    }
    console.log("N3. une seule horloge expirée (PC seul, puis tablette seule) : export autorisé, bandeau");

    // ===================================================================
    // N4. La file continue de s'écouler en état « expiree » : deux bilans
    //     déjà produits sont déposés et retirés, la licence n'est pas lue.
    // ===================================================================
    {
        const c = await pret({ licence: SERVICE(EXPIREE), jour: "2027-04-01" });
        assert.deepStrictEqual(
            await c.chargerLicence(), EXPIREE, "préalable : la licence expirée est connue");
        assert.ok(await c.mettreEnFile("pdf-a", "Bilan_a.pdf"));
        assert.ok(await c.mettreEnFile("pdf-b", "Bilan_b.pdf"));
        assert.strictEqual(file(c).length, 2);
        const lecturesAvant = c._compteurs.licence;
        const bilan = await c.ecoulerFile();
        assert.deepStrictEqual([bilan.envoyes, bilan.restants], [2, 0]);
        assert.strictEqual(c._compteurs.depots, 2, "les deux bilans sont déposés");
        assert.deepStrictEqual(file(c), [], "la file est vide");
        assert.strictEqual(c._compteurs.licence, lecturesAvant,
            "l'écoulement de la file ne lit jamais la licence");
        console.log("N4. état expiree : deux bilans en file déposés et retirés, licence non lue");
    }
    {
        // Les refus définitifs (400) restent ce qu'ils étaient : la licence n'y change rien.
        const c = await pret({ licence: SERVICE(EXPIREE), jour: "2027-04-01" });
        await c.chargerLicence();
        await c.mettreEnFile("pas-un-pdf", "Bilan_c.pdf");
        const bilan = await c.ecoulerFile();
        assert.deepStrictEqual([bilan.envoyes, bilan.restants], [1, 0]);
    }

    // ===================================================================
    // N5. « grace » : texte et décompte exacts ; bandeau hors de #form-bilan,
    //     premier enfant de <body>.
    // ===================================================================
    {
        const cas = [
            ["2027-02-16", "30 jours"],    // premier jour de grâce
            ["2027-02-20", "26 jours"],
            ["2027-03-16", "2 jours"],
            ["2027-03-17", "1 jour"],      // dernier jour d'export, compris
        ];
        for (const [jour, restants] of cas) {
            const c = await pret({ licence: SERVICE(GRACE), jour });
            const etat = await c.chargerLicence();
            c.appliquerBandeauLicence(etat);
            const b = bandeau(c);
            assert.ok(b, jour + " : un bandeau est attendu");
            assert.strictEqual(b.textContent, grace(restants), jour);
            assert.strictEqual(b.hidden, false);
            assert.strictEqual(b.getAttribute("role"), "status");
            assert.strictEqual(b.id, "bandeau-licence");
            assert.strictEqual(c._body.children[0], b, "premier enfant de <body>");
            assert.strictEqual(b.parentNode, c._body);
            // Jamais dans #form-bilan, que la capture photographie.
            const formulaire = c._elements["form-bilan"] || c.document.getElementById("form-bilan");
            assert.ok(!formulaire.children.includes(b), "pas dans #form-bilan");
            assert.strictEqual(formulaire.textContent.indexOf("abonnement"), -1);
            // Et l'export passe, le bandeau en main.
            await c.exporterBilanPDF();
            assert.strictEqual(c._compteurs.depots, 1, jour + " : export autorisé en grâce");
            assert.strictEqual(c._body.children.filter((e) => e.id === "bandeau-licence").length, 1,
                "un seul bandeau, jamais dupliqué");
        }
        // La date est celle de la TABLETTE : même réponse du PC, autre jour, autre décompte.
        console.log("N5. grace : texte exact, décompte juste, bandeau premier enfant de <body>, hors du formulaire");
    }
    {
        // « valide » après « grace » : le bandeau se masque, il ne reste pas.
        let reponse = GRACE;
        const c = await pret({ licence: () => reponseJson(reponse), jour: "2027-02-20" });
        c.appliquerBandeauLicence(await c.chargerLicence());
        assert.strictEqual(bandeau(c).hidden, false);
        reponse = etatPC("exiger", "valide", "2027-12-31", "2028-01-30");
        c.appliquerBandeauLicence(await c.chargerLicence());
        assert.strictEqual(bandeau(c).hidden, true);
        assert.strictEqual(bandeau(c).textContent, "");
    }
    {
        // Le premier du mois s'écrit « 1er ».
        const c = await pret({
            licence: SERVICE(etatPC("exiger", "grace", "2027-03-01", "2027-03-31")),
            jour: "2027-03-05" });
        c.appliquerBandeauLicence(await c.chargerLicence());
        assert.ok(bandeau(c).textContent.startsWith(
            "L'abonnement de ce poste a pris fin le 1er mars 2027."), bandeau(c).textContent);
    }

    // ===================================================================
    // N6. Mode « avertir », licence expirée depuis cent jours : bandeau seul.
    // ===================================================================
    {
        const avertir = etatPC("avertir", "expiree", FIN, LIMITE);
        const c = await pret({ licence: SERVICE(avertir), jour: "2027-05-26" });   // fin + 100
        await c.exporterBilanPDF();
        assert.strictEqual(c._compteurs.depots, 1, "avertir : l'export part toujours");
        assert.strictEqual(c._compteurs.html2canvas, 1);
        assert.strictEqual(bandeau(c).textContent,
            "L'abonnement de ce poste a pris fin le 15 février 2027. "
            + "Prévenez le support pour le renouveler.");
        assert.ok(!/suspendu/.test(message(c)));
        console.log("N6. avertir, expirée depuis 100 jours : bandeau, export autorisé");
    }

    // ===================================================================
    // N7. Tout ce qui n'est pas une affirmation positive, signée et
    //     concordante laisse exporter.
    // ===================================================================
    {
        const horsForme = [
            ["PC injoignable", () => Promise.reject(new TypeError("Failed to fetch"))],
            ["500", () => reponseJson({ erreur: "x" }, false, 500)],
            ["404", () => reponseJson({}, false, 404)],
            ["401", () => reponseJson({}, false, 401)],
            ["JSON illisible", () => Promise.resolve({ ok: true, json: () => Promise.reject(new SyntaxError("x")) })],
            ["null", SERVICE(null)],
            ["texte", SERVICE("expiree")],
            ["tableau", SERVICE([EXPIREE])],
            ["objet vide", SERVICE({})],
            ["mode inconnu", SERVICE({ ...EXPIREE, mode: "exige" })],
            ["mode absent", SERVICE({ ...EXPIREE, mode: undefined })],
            ["état inconnu", SERVICE({ ...EXPIREE, etat: "perimee" })],
            ["état absent", SERVICE({ ...EXPIREE, etat: undefined })],
            ["fin impossible", SERVICE({ ...EXPIREE, fin: "2027-02-30" })],
            ["fin sans zéros", SERVICE({ ...EXPIREE, fin: "2027-2-15" })],
            ["fin au mauvais format", SERVICE({ ...EXPIREE, fin: "15/02/2027" })],
            ["fin nombre", SERVICE({ ...EXPIREE, fin: 20270215 })],
            ["limite impossible", SERVICE({ ...EXPIREE, limite_export: "2027-13-17" })],
            ["expirée sans fin", SERVICE({ ...EXPIREE, fin: null })],
            ["expirée sans limite", SERVICE({ ...EXPIREE, limite_export: null })],
            ["expirée mais mode inactif", SERVICE({ ...EXPIREE, mode: "inactive" })],
            ["inactif mais état expiré", SERVICE({ ...INACTIVE, etat: "expiree" })],
            ["PC qui ne répond pas dans le délai", (options) => new Promise((ok, non) => {
                options.signal.addEventListener("abort", () => non(new Error("abandon")));
            })],
        ];
        for (const [nom, licence] of horsForme) {
            const c = await pret({ licence, jour: "2027-04-01" });
            await c.exporterBilanPDF();
            assert.strictEqual(c._compteurs.depots, 1, nom + " : l'export doit partir");
            assert.strictEqual(c._compteurs.html2canvas, 1, nom);
            assert.ok(!/suspendu/.test(message(c)), nom + " : " + message(c));
            assert.strictEqual(bandeau(c), null, nom + " : aucun bandeau pour une réponse inutilisable");
        }
        // Absente et invalide : « à vérifier », export autorisé, quel que soit le mode.
        for (const mode of ["exiger", "avertir"]) {
            for (const etat of ["absente", "invalide"]) {
                const c = await pret({ licence: SERVICE(etatPC(mode, etat)), jour: "2027-04-01" });
                await c.exporterBilanPDF();
                assert.strictEqual(c._compteurs.depots, 1, mode + "/" + etat);
                assert.strictEqual(bandeau(c).textContent, BANDEAU_A_VERIFIER, mode + "/" + etat);
                assert.ok(!/suspendu/.test(message(c)));
            }
        }
        // « horloge » : ni bandeau ni refus.
        const c = await pret({ licence: SERVICE(etatPC("exiger", "horloge", FIN, LIMITE)),
                               jour: "2027-04-01" });
        await c.exporterBilanPDF();
        assert.strictEqual(c._compteurs.depots, 1);
        assert.strictEqual(bandeau(c), null);
        console.log("N7. " + horsForme.length + " réponses inutilisables, absente, invalide, horloge : export autorisé");
    }
    {
        // Un bandeau qui ne peut pas s'afficher (DOM cassé) ne change pas la décision :
        // la licence est expirée sur les deux horloges, donc le refus part, sans que
        // l'erreur du bandeau ne remonte.
        const c = await pret({ licence: SERVICE(EXPIREE), jour: "2027-04-01" });
        const original = c._body.insertBefore;
        c._body.insertBefore = () => { throw new Error("DOM cassé"); };
        await c.exporterBilanPDF();
        // Le message de refus part quand même (la garde décide avant d'afficher) :
        // seul le bandeau a échoué, sans rien casser d'autre.
        assert.strictEqual(message(c), MESSAGE_REFUS);
        c._body.insertBefore = original;
    }

    // ===================================================================
    // Chargement : générations, bandeau au démarrage, relecture horaire.
    // ===================================================================
    {
        // Une lecture lente, démarrée AVANT une lecture rapide, ne peut pas
        // écraser le résultat de la seconde en aboutissant en retard.
        let finir;
        let appel = 0;
        const c = charger({ licence: () => {
            appel += 1;
            if (appel === 1) return new Promise((ok) => { finir = () => ok({
                ok: true, json: () => Promise.resolve(EXPIREE) }); });
            return reponseJson(VALIDE);
        } });
        const lente = c.chargerLicence();
        await new Promise((r) => setImmediate(r));
        const rapide = c.chargerLicence();
        assert.deepStrictEqual(await rapide, VALIDE);
        finir();
        await lente;
        assert.deepStrictEqual(vm.runInContext("licenceDuPoste", c), VALIDE,
            "l'état partagé reste celui de la lecture la plus récente");
        console.log("N-gen. une lecture plus ancienne n'écrase pas une plus récente");
    }
    {
        // Au démarrage : la licence se lit sans attendre, puis chaque heure.
        const c = charger({ licence: SERVICE(GRACE), jour: "2027-02-20" });
        c.demarrerLicence();
        await new Promise((r) => setTimeout(r, 20));
        assert.ok(bandeau(c), "le bandeau apparaît au chargement");
        assert.strictEqual(bandeau(c).textContent, grace("26 jours"));
        assert.strictEqual(c._intervalles.length, 1);
        assert.strictEqual(c._intervalles[0].ms, 3600000, "relecture toutes les heures");
        const lectures = c._compteurs.licence;
        c._intervalles[0].f();
        await new Promise((r) => setTimeout(r, 20));
        assert.strictEqual(c._compteurs.licence, lectures + 1);
        console.log("N-demarrage. bandeau au chargement, relecture horaire");
    }
    {
        // Le délai est borné : un PC qui ne répond pas ne fige pas l'export.
        const c = await pret({ licence: (options) => new Promise((ok, non) => {
            options.signal.addEventListener("abort", () => non(new Error("abandon")));
        }), jour: "2027-04-01" });
        const debut = Date.now();
        await c.exporterBilanPDF();
        assert.ok(Date.now() - debut < 3000, "l'attente est bornée");
        assert.strictEqual(c._compteurs.depots, 1);
    }

    // ===================================================================
    // N8. La licence n'est lue qu'à deux endroits du script ; la file, le
    //     dépôt, le brouillon et l'enregistrement n'en savent rien. La fiche
    //     de secours appelle la même fonction : la garde s'y applique aussi.
    // ===================================================================
    {
        const source = fs.readFileSync(SCRIPT, "utf8");
        const mention = /licen[cs]e|abonnement/i;
        for (const nom of ["ecoulerFile", "ecoulerVraiment", "deposerSurLePC",
                           "sauvegarder", "enregistrerSurTablette", "mettreEnFile",
                           "initFileDepots", "deposerDirectement"]) {
            const fonction = extraireFonction(source, nom);
            assert.ok(fonction.length > 100, nom + " : extraction trop courte, garde sans effet");
            assert.ok(!mention.test(fonction), nom + " ne doit rien savoir de la licence");
        }
        // Tout le reste du fichier, bloc de licence, export et démarrage mis à part.
        const debut = source.indexOf("/* ===================== Licence d'abonnement (C8-T1)");
        const fin = source.indexOf("/* ===================== Fin de la licence d'abonnement");
        assert.ok(debut > 0 && fin > debut, "balises du bloc introuvables");
        // La ligne de balise de fin porte le nom du bloc : elle sort avec lui.
        let reste = source.slice(0, debut) + source.slice(source.indexOf("\n", fin));
        for (const nom of ["exporterBilanPDF", "demarrerApplication"]) {
            reste = reste.replace(extraireFonction(source, nom), "");
        }
        const intrus = reste.split("\n").filter((l) => mention.test(l));
        assert.deepStrictEqual(intrus, [], "mention de la licence hors des deux endroits");
        // exporterBilanPDF, lui, la lit bien, et AVANT toute capture et mise en file.
        const exporter = extraireFonction(source, "exporterBilanPDF");
        const garde = exporter.indexOf("messageSiExportSuspendu");
        assert.ok(garde > 0);
        assert.ok(garde < exporter.indexOf("html2canvas("), "garde avant la capture");
        assert.ok(garde < exporter.indexOf("mettreEnFile("), "garde avant la mise en file");
        assert.ok(garde < exporter.indexOf("await logoPret()"));

        // La fiche de secours : même script, bouton câblé par onclick= (pas par le
        // moteur) ; la garde est dans la fonction, donc elle s'y applique aussi.
        const fiche = fs.readFileSync(path.join(RACINE, "formulaire", "index-v1.html"), "utf8");
        assert.ok(/onclick="exporterBilanPDF\(\)"/.test(fiche), "la fiche appelle exporterBilanPDF()");
        assert.ok(/<script[^>]+src="script\.js"/.test(fiche), "la fiche charge script.js");
        assert.ok(!/data-moteur/.test(fiche), "la fiche n'est pas câblée par le moteur");
        const coquille = fs.readFileSync(path.join(RACINE, "formulaire", "index.html"), "utf8");
        assert.ok(/<script[^>]+src="script\.js"/.test(coquille));
        assert.ok(!/licence|bandeau/i.test(fiche + coquille),
            "les deux pages HTML ne portent rien de la licence : le bandeau vient de script.js");

        // Appelée comme le fait la fiche (sans demarrerApplication), la fonction refuse.
        const c = await pret({ licence: SERVICE(EXPIREE), jour: "2027-04-01" });
        await c.exporterBilanPDF();
        assert.strictEqual(message(c), MESSAGE_REFUS);
        console.log("N8. licence absente de la file, du dépôt, du brouillon ; la fiche de secours est gardée aussi");
    }

    // ===================================================================
    // Le texte n'invente rien : aucune grâce chiffrée dans le script.
    // ===================================================================
    {
        const source = fs.readFileSync(SCRIPT, "utf8");
        assert.ok(!/JOURS_GRACE/.test(source));
        console.log("G. le script ne connaît pas la durée de la grâce");
    }

    console.log("\nTout est vert.");
})().catch((erreur) => {
    console.error("ÉCHEC :", erreur);
    process.exit(1);
});
