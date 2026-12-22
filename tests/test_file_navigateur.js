/*
 * La file d'attente des dépôts et le brouillon dans un vrai Chrome (C7-T3a).
 *
 * Le vrai `serveur.py` tourne dans un bac à sable, en HTTPS ; Chrome, sans
 * fenêtre, lui parle à travers un relais TCP qui sait couper la ligne. Ce que
 * les doubles de tests/test_file_depots.js et tests/test_brouillon.js ne
 * peuvent pas dire est jugé ici : un vrai IndexedDB, un vrai TLS, une vraie
 * authentification, un vrai rechargement, un vrai PDF.
 *
 * Chrome n'accepte que la clé publique du bac, désignée par son empreinte :
 * aucune vérification n'est désarmée, rien n'entre dans le magasin du système.
 *
 * Les cas nommés CONSTAT décrivent un défaut du produit tel qu'il est : ils
 * sont à inverser quand le défaut sera corrigé.
 *
 * Sans Chrome, sans `cryptography` ou sans `WebSocket` (Node 22 ou plus), la
 * suite le dit et sort 0 ; en intégration continue, elle sort 1. Chrome se
 * désigne par BILAN_CHROME, sinon il est cherché à ses emplacements usuels.
 *
 *     node tests/test_file_navigateur.js
 *     node tests/test_file_navigateur.js --mutation M1     (M1 à M7)
 */

const assert = require("assert");
const crypto = require("crypto");
const fs = require("fs");
const https = require("https");
const net = require("net");
const os = require("os");
const path = require("path");
const { spawn, spawnSync } = require("child_process");

const RACINE = path.join(__dirname, "..");
const { ouvrirChrome } = require(path.join(RACINE, "outils", "reference-visuelle", "cdp.js"));
const { creerRelais } = require("./outils/relais_tcp.js");

const LARGEUR = 760;             // la largeur retenue pour la répétition
const HAUTEUR = 900;
const DUREE_MAX = 8 * 60 * 1000;
const PYTHON = process.platform === "win32" ? "python" : "python3";
const DATE_BILAN = "2030-01-15";

/* ------------------------------------------------------------------ mutations */

// Chaque mutation défait une promesse dans la COPIE du bac, jamais dans le
// dépôt : la suite doit alors rougir sur les scénarios annoncés.
const MUTATIONS = {
    M1: { attendu: "N2, N5", quoi: "le bilan quitte la file avant son envoi",
          fichier: "formulaire/script.js",
          avant: "const depot = await deposerSurLePC(entree.blob, entree.nom);",
          apres: "await retirerDeLaFile(entree.id);\n"
               + "        const depot = await deposerSurLePC(entree.blob, entree.nom);" },
    M2: { attendu: "N6", quoi: "deux écoulements simultanés ne sont plus empêchés",
          fichier: "formulaire/script.js",
          avant: "if (ecoulementEnCours) return ecoulementEnCours;", apres: "" },
    M3: { attendu: "N1", quoi: "le bilan reste en file après un dépôt réussi",
          fichier: "formulaire/script.js",
          avant: "await retirerDeLaFile(entree.id);\n            envoyes += 1;",
          apres: "envoyes += 1;" },
    M4: { attendu: "N8", quoi: "la restauration ne remet plus les valeurs",
          fichier: "formulaire/script.js",
          avant: "champ.value = bilan.valeurs[cle];", apres: "" },
    M5: { attendu: "N8", quoi: "la restauration ne remet plus les traits",
          fichier: "formulaire/script.js",
          avant: "zonesDessin[i].traits = traits;", apres: "" },
    M6: { attendu: "N7", quoi: "un 401 est pris pour un refus définitif",
          fichier: "formulaire/script.js",
          avant: "definitif: reponse.status === 400 || reponse.status === 413,",
          apres: "definitif: reponse.status === 400 || reponse.status === 413"
               + " || reponse.status === 401," },
    M7: { attendu: "N1", quoi: "le serveur perd le dernier octet du PDF",
          fichier: "serveur/serveur.py",
          avant: "with open(descripteur, \"wb\") as f:\n            f.write(contenu)\n",
          apres: "with open(descripteur, \"wb\") as f:\n            f.write(contenu[:-1])\n" }
};

/** Remplace un motif présent exactement une fois : sinon la mutation ne dirait rien. */
function muter(dossier, mutation) {
    const chemin = path.join(dossier, ...mutation.fichier.split("/"));
    const source = fs.readFileSync(chemin, "utf8");
    const morceaux = source.split(mutation.avant);
    if (morceaux.length !== 2) {
        throw new Error("mutation inapplicable : le motif figure " + (morceaux.length - 1)
                      + " fois dans " + mutation.fichier);
    }
    fs.writeFileSync(chemin, morceaux.join(mutation.apres));
}

/* ------------------------------------------------------------------ prérequis */

/** En intégration continue, un saut est un échec : rien n'y manque par hasard. */
function sauter(raison) {
    console.log("SAUTÉ : " + raison);
    process.exit(process.env.GITHUB_ACTIONS === "true" ? 1 : 0);
}

function estUnFichier(chemin) {
    try { return fs.statSync(chemin).isFile(); } catch (e) { return false; }
}

function chercherChrome() {
    const demande = process.env.BILAN_CHROME;
    if (demande) {
        // Une désignation fausse est une erreur de réglage, pas une absence.
        if (!estUnFichier(demande)) {
            console.log("ÉCHEC : BILAN_CHROME ne désigne aucun fichier : " + demande);
            process.exit(1);
        }
        return demande;
    }
    const usuels = {
        darwin: ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                 path.join(os.homedir(),
                           "Applications/Google Chrome.app/Contents/MacOS/Google Chrome")],
        linux: ["/usr/bin/google-chrome", "/usr/bin/google-chrome-stable",
                "/opt/google/chrome/chrome", "/usr/bin/chromium",
                "/usr/bin/chromium-browser"],
        win32: [process.env.ProgramFiles, process.env["ProgramFiles(x86)"],
                process.env.LOCALAPPDATA].filter(Boolean)
            .map((base) => path.join(base, "Google", "Chrome", "Application", "chrome.exe"))
    };
    return (usuels[process.platform] || []).find(estUnFichier) || null;
}

/* -------------------------------------------------- processus et nettoyage */

// Ne sont arrêtés et effacés que les processus et le dossier que la suite a
// créés, par leur identité exacte : d'autres suites tournent sur la machine.
const enfants = new Set();
let racine = null;
let relais = null;
let interrompu = false;
let nettoyage = null;

function suivre(processus) {
    enfants.add(processus);
    processus.once("exit", () => enfants.delete(processus));
    return processus;
}

function sorti(processus) {
    return processus.exitCode !== null || processus.signalCode !== null;
}

function attendreSortie(processus, delai) {
    if (sorti(processus)) return Promise.resolve(true);
    return new Promise((ok) => {
        const minuterie = setTimeout(() => ok(false), delai);
        processus.once("exit", () => { clearTimeout(minuterie); ok(true); });
    });
}

async function tuer(processus) {
    // Le fabricant du bac lance lui-même un sous-processus : on le laisse finir.
    if (processus.laisserFinir && await attendreSortie(processus, 30000)) return;
    if (sorti(processus)) return;
    processus.kill();
    if (await attendreSortie(processus, 5000)) return;
    processus.kill("SIGKILL");
    await attendreSortie(processus, 5000);
}

function nettoyer() {
    if (!nettoyage) {
        nettoyage = (async () => {
            await Promise.all(Array.from(enfants).map(tuer));
            if (relais) relais.fermer();
            if (!racine) return true;
            try {
                // Les fils de Chrome lâchent leurs fichiers un instant après lui.
                fs.rmSync(racine, { recursive: true, force: true,
                                    maxRetries: 20, retryDelay: 200 });
                return true;
            } catch (erreur) {
                console.log("Dossier non effacé : " + racine + " (" + erreur.code + ")");
                return false;
            }
        })();
    }
    return nettoyage;
}

async function abandonner(message, code) {
    if (interrompu) return;
    interrompu = true;
    console.log(message);
    await nettoyer();
    process.exit(code);
}

/* --------------------------------------------------------------- attentes */

const dormir = (ms) => new Promise((ok) => setTimeout(ok, ms));

/**
 * Jamais d'attente fixe : on relit un état jusqu'à ce qu'il convienne, sous un
 * délai borné, et l'échec dit le dernier état lu.
 */
async function attendre(libelle, lire, convient = Boolean, delai = 30000) {
    const fin = Date.now() + delai;
    let etat;
    for (;;) {
        if (interrompu) throw new Error("interrompu");
        try {
            etat = await lire();
            if (convient(etat)) return etat;
        } catch (erreur) {
            etat = "lecture impossible : " + erreur.message;
        }
        if (Date.now() > fin) {
            throw new Error("jamais « " + libelle + " » en " + delai / 1000
                          + " s ; dernier état lu : " + JSON.stringify(etat));
        }
        await dormir(50);
    }
}

function portLibre() {
    return new Promise((ok, non) => {
        const prise = net.createServer();
        prise.on("error", non);
        prise.listen(0, "127.0.0.1", () => {
            const port = prise.address().port;
            prise.close(() => ok(port));
        });
    });
}

const empreinte = (octets) => crypto.createHash("sha256").update(octets).digest("hex");

/* ------------------------------------------------------------- le bac à sable */

function fabriquerBac() {
    return new Promise((ok, non) => {
        const fabrique = suivre(spawn(PYTHON,
            [path.join(__dirname, "outils", "bac_navigateur.py"), racine],
            { stdio: ["ignore", "pipe", "pipe"] }));
        fabrique.laisserFinir = true;
        let sortie = "", erreurs = "";
        fabrique.stdout.on("data", (d) => { sortie += d; });
        fabrique.stderr.on("data", (d) => { erreurs += d; });
        fabrique.on("error", non);
        fabrique.on("close", (code) => {
            if (code !== 0) return non(new Error("bac non fabriqué :\n" + erreurs));
            ok(JSON.parse(sortie.trim().split("\n").pop()));
        });
    });
}

/** Le serveur du cabinet, dans le bac : on l'arrête et on le relance, même port. */
class Serveur {
    constructor(bac) {
        this.bac = bac;
        this.processus = null;
        this.config = path.join(bac.dossier, "config.json");
        this.configOrigine = fs.readFileSync(this.config, "utf8");
    }

    async demarrer() {
        const processus = suivre(spawn(PYTHON, ["-u", path.join("serveur", "serveur.py")],
            { cwd: this.bac.dossier, stdio: ["ignore", "pipe", "pipe"] }));
        // Les tubes sont vidés en continu : pleins, ils figeraient le serveur.
        const dernieres = [];
        const noter = (d) => { dernieres.push(String(d)); if (dernieres.length > 20) dernieres.shift(); };
        processus.stdout.on("data", noter);
        processus.stderr.on("data", noter);
        this.processus = processus;
        await attendre("le serveur du bac écoute", () => new Promise((ok) => {
            if (sorti(processus)) return ok("arrêté");
            const prise = net.connect(this.bac.port, "127.0.0.1",
                                      () => { prise.destroy(); ok("ouvert"); });
            prise.on("error", () => ok("fermé"));
        }), (etat) => etat !== "fermé");
        if (sorti(processus)) {
            throw new Error("le serveur du bac s'est arrêté :\n" + dernieres.join(""));
        }
    }

    async arreter() {
        if (this.processus) await tuer(this.processus);
        this.processus = null;
    }
}

/* ------------------------------------------------------------------- la page */

/** Un onglet : ce que la personne y voit et y fait, et ce qu'il envoie. */
class Page {
    constructor(canal, identifiants) {
        this.canal = canal;
        this.identifiants = identifiants;      // null : l'invite est annulée
        this.depots = 0;                       // dépôts demandés par la page
        this.enVol = new Set();                // dépôts sans réponse
        this.aRetenir = new Set();
        this.retenues = [];
    }

    async brancher() {
        const canal = this.canal;
        const chemin = (url) => new URL(url).pathname;
        canal.ecouter("Fetch.requestPaused", (e) => {
            if (chemin(e.request.url) === "/depot") {
                this.depots += 1;
                if (this.aRetenir.has(this.depots)) {
                    this.retenues.push(e.requestId);
                    return;
                }
            }
            canal.cmd("Fetch.continueRequest", { requestId: e.requestId }).catch(() => {});
        });
        // Une seule réponse par requête, puis l'invite est annulée : de mauvais
        // identifiants fournis sans fin bouclent.
        const repondues = new Set();
        canal.ecouter("Fetch.authRequired", (e) => {
            const fournir = this.identifiants && !repondues.has(e.requestId);
            repondues.add(e.requestId);
            canal.cmd("Fetch.continueWithAuth", {
                requestId: e.requestId,
                authChallengeResponse: fournir
                    ? { response: "ProvideCredentials",
                        username: this.identifiants[0], password: this.identifiants[1] }
                    : { response: "CancelAuth" }
            }).catch(() => {});
        });
        canal.ecouter("Network.requestWillBeSent", (e) => {
            if (chemin(e.request.url) === "/depot") this.enVol.add(e.requestId);
        });
        ["Network.loadingFinished", "Network.loadingFailed"].forEach((nom) => {
            canal.ecouter(nom, (e) => this.enVol.delete(e.requestId));
        });
        await canal.cmd("Network.enable");
        await canal.cmd("Fetch.enable", { handleAuthRequests: true });
        await canal.cmd("Emulation.setDeviceMetricsOverride",
                        { width: LARGEUR, height: HAUTEUR, deviceScaleFactor: 1, mobile: false });
    }

    evaluer(expression) { return this.canal.evaluer(expression); }

    /** Demande l'adresse ; rend le motif d'échec de Chrome, ou null. */
    async aller(url) {
        const reponse = await this.canal.cmd("Page.navigate", { url });
        return reponse.errorText || null;
    }

    async pret() {
        const etat = await attendre("l'application est démarrée", () => this.evaluer(
            "({ neuve: !window.__ancienne, largeur: window.innerWidth,"
          + " demarree: typeof applicationDemarree !== 'undefined' && applicationDemarree"
          + "           && identiteUtilisable() })"),
            (e) => e.neuve && e.demarree);
        assert.strictEqual(etat.largeur, LARGEUR, "largeur relue dans la page");
    }

    async charger(base) {
        assert.strictEqual(await this.aller(base + "/index.html"), null);
        await this.pret();
    }

    /** Recharge après avoir joué `avant` dans le même tour : rien ne s'intercale. */
    async recharger(avant = "") {
        await this.evaluer(avant + "; window.__ancienne = true; location.reload(); true");
        await this.pret();
    }

    /** Un vrai clic, au centre de l'élément, après avoir vérifié qu'il l'atteint. */
    async cliquer(selecteur) {
        const cible = await this.evaluer("(() => {"
            + " const e = document.querySelector(" + JSON.stringify(selecteur) + ");"
            + " e.scrollIntoView({ block: 'center', behavior: 'instant' });"
            + " const r = e.getBoundingClientRect();"
            + " const x = r.x + r.width / 2, y = r.y + r.height / 2;"
            + " const dessus = document.elementFromPoint(x, y);"
            + " return { x: x, y: y, atteint: dessus === e || e.contains(dessus),"
            + "          actif: !e.disabled }; })()");
        assert.ok(cible.atteint && cible.actif,
                  "clic impossible sur " + selecteur + " : " + JSON.stringify(cible));
        for (const type of ["mousePressed", "mouseReleased"]) {
            await this.canal.cmd("Input.dispatchMouseEvent",
                { type: type, x: cible.x, y: cible.y, button: "left", clickCount: 1 });
        }
    }

    /** Une frappe réelle : clic dans le champ, puis le texte par le clavier. */
    async saisir(id, texte) {
        await this.cliquer("#" + id);
        await this.evaluer("document.getElementById('" + id + "').select()");
        await this.canal.cmd("Input.insertText", { text: texte });
        assert.strictEqual(await this.evaluer("document.getElementById('" + id + "').value"),
                           texte, "la frappe n'est pas arrivée dans #" + id);
    }

    /** Ce que la personne lit : le bandeau des bilans en attente et le message. */
    etat() {
        return this.evaluer("(() => {"
            + " const b = document.getElementById('barre-attente');"
            + " const m = document.getElementById('zone-messages');"
            + " return { barre: b.hidden ? null : document.getElementById('texte-attente').textContent,"
            + "          message: m.hidden ? null : m.textContent, classe: m.className }; })()");
    }

    effacerMessage() {
        return this.evaluer("(() => { const m = document.getElementById('zone-messages');"
            + " m.hidden = true; m.textContent = ''; })()");
    }

    attendreMessage(texte, delai = 30000) {
        return attendre("le message « " + texte + " »", () => this.etat(),
                        (e) => e.message === texte, delai);
    }

    /** La file, telle qu'IndexedDB la tient : noms et empreintes, dans l'ordre. */
    file() {
        return this.evaluer("listerFile().then((l) => Promise.all(l.map(async (e) => ({"
            + " nom: e.nom, sha: Array.from(new Uint8Array(await crypto.subtle.digest("
            + " 'SHA-256', await e.blob.arrayBuffer())))"
            + " .map((o) => o.toString(16).padStart(2, '0')).join('') }))))");
    }

    async lancerExport(patient) {
        await this.saisir("nom", patient);
        await this.evaluer("(() => { const d = document.getElementById('date-bilan');"
            + " d.value = '" + DATE_BILAN + "';"
            + " d.dispatchEvent(new Event('input', { bubbles: true })); })()");
        await this.effacerMessage();
        await this.cliquer("#btn-export");
    }

    finExport() {
        return attendre("la fin de l'export", async () => Object.assign(
            { enCours: await this.evaluer("exportEnCours") }, await this.etat()),
            (e) => !e.enCours && e.message !== null, 60000);
    }

    /** Du nom saisi au message de fin ; rend ce que la personne lit alors. */
    async exporter(patient) {
        await this.lancerExport(patient);
        return this.finExport();
    }

    /** Le retour du réseau, tel que la tablette l'annonce à la page. */
    async retrouverLeReseau() {
        for (const coupe of [true, false]) {
            await this.canal.cmd("Network.emulateNetworkConditions",
                { offline: coupe, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
        }
    }

    retenirDepot(rang = 1) { this.aRetenir.add(this.depots + rang); }

    attendreRetenue() {
        return attendre("un dépôt est retenu", () => this.retenues.length);
    }

    async relacher() {
        const requestId = this.retenues.shift();
        await this.canal.cmd("Fetch.continueRequest", { requestId });
    }

    depotsAcheves() {
        return attendre("plus aucun dépôt en vol", () => this.enVol.size, (n) => n === 0);
    }
}

/* -------------------------------------------------------------- le scénario */

const nomBilan = (patient) => "Bilan_" + DATE_BILAN + "_" + patient + ".pdf";

/** Ce qu'un scénario partage avec les autres, et les Chrome qu'il a ouverts. */
class Scenario {
    constructor(contexte, rang) {
        Object.assign(this, contexte);
        this.rang = rang;
        this.chromes = [];
        this.profils = 0;
    }

    /** Une tablette : un Chrome, son profil (neuf, sauf s'il est repris), sa page. */
    async ouvrir({ reprendre, epingle = this.epingle } = {}) {
        this.profils += 1;
        const nom = this.rang + "-" + this.profils;
        const profil = reprendre ? reprendre.profil : path.join(racine, "profil-" + nom);
        const telechargements = reprendre ? reprendre.telechargements
                                          : path.join(racine, "tablette-" + nom);
        if (interrompu) throw new Error("interrompu");
        const chrome = await ouvrirChrome({
            port: await portLibre(), largeur: LARGEUR, hauteur: HAUTEUR,
            chemin: this.chrome, profil: profil, dossierTelechargement: telechargements,
            argumentsChrome: ["--ignore-certificate-errors-spki-list=" + epingle,
                              "--use-mock-keychain", "--password-store=basic"],
            auLancement: suivre
        });
        this.chromes.push(chrome);
        const page = new Page(chrome, this.identifiants.slice());
        await page.brancher();
        return { chrome, page, profil, telechargements };
    }

    /** Un second onglet de la même tablette. */
    async onglet(tablette) {
        const page = new Page(await tablette.chrome.ouvrirOnglet(), this.identifiants.slice());
        await page.brancher();
        return page;
    }

    /** Le dossier des bilans du PC : tout ce qui s'y trouve, `.part` compris. */
    bilans() {
        const dossier = path.join(this.bac.dossier, "bilans");
        if (!fs.existsSync(dossier)) return [];
        return fs.readdirSync(dossier).sort().map(
            (nom) => ({ nom, sha: empreinte(fs.readFileSync(path.join(dossier, nom))) }));
    }

    viderBilans() {
        const dossier = path.join(this.bac.dossier, "bilans");
        this.bilans().forEach((f) => fs.unlinkSync(path.join(dossier, f.nom)));
    }

    /** L'empreinte du PDF que la tablette a gardé ; Chrome ne le nomme qu'entier. */
    async telecharge(tablette, nom) {
        const chemin = path.join(tablette.telechargements, nom);
        await attendre("le PDF " + nom + " est sur la tablette", () => fs.existsSync(chemin));
        const octets = fs.readFileSync(chemin);
        assert.strictEqual(octets.subarray(0, 4).toString(), "%PDF");
        return empreinte(octets);
    }

    /** Une requête du PC à lui-même, chaîne vérifiée contre `ca`. */
    requete(chemin, { ca, auth } = {}) {
        return new Promise((ok, non) => {
            https.get({ host: "127.0.0.1", port: this.bac.port, path: chemin,
                        ca: ca, auth: auth, agent: false }, (reponse) => {
                reponse.resume();
                reponse.on("end", () => ok(reponse.statusCode));
            }).on("error", non);
        });
    }

    async fermer() {
        for (const chrome of this.chromes) {
            try { await chrome.fermerProprement(); } catch (e) { chrome.fermer(); }
        }
    }
}

/* ----------------------------------------------------------------- les cas */

async function n0(s) {
    const autre = crypto.createHash("sha256").update("une autre clé").digest("base64");
    const etrangere = await s.ouvrir({ epingle: autre });
    assert.strictEqual(await etrangere.page.aller(s.base + "/index.html"),
                       "net::ERR_CERT_AUTHORITY_INVALID", "mauvaise épingle acceptée");

    // Chrome, épinglé, ne juge pas la chaîne : Node la juge à sa place.
    const ca = fs.readFileSync(path.join(s.bac.dossier, "autorite.crt"));
    assert.strictEqual(await s.requete("/sante", { ca }), 200);
    await assert.rejects(s.requete("/sante"),
                         (e) => /SELF_SIGNED|UNABLE_TO_VERIFY|UNABLE_TO_GET/.test(e.code));

    const { chrome, page } = await s.ouvrir();
    await page.charger(s.base);
    assert.strictEqual(await page.evaluer("isSecureContext"), true);
    assert.strictEqual(await page.evaluer("window.innerWidth"), LARGEUR);
    const version = await chrome.cmd("Browser.getVersion");
    console.log("    " + version.product + ", largeur relue : " + LARGEUR + " px");
}

async function n1(s) {
    const tablette = await s.ouvrir();
    const page = tablette.page;
    await page.charger(s.base);
    const nom = nomBilan("Essai-un");

    const vu = await page.exporter("Essai-un");

    assert.strictEqual(vu.message,
        "Bilan téléchargé sur la tablette et déposé sur le PC : " + nom);
    assert.strictEqual(vu.classe, "message succes");
    assert.strictEqual(vu.barre, null);
    const sha = await s.telecharge(tablette, nom);
    assert.deepStrictEqual(s.bilans(), [{ nom, sha }]);
    assert.deepStrictEqual(await page.file(), []);
}

const CAS = [
    ["N0 témoins", n0],
    ["N1 dépôt nominal", n1]
];

/* ------------------------------------------------------------------ la suite */

async function jouer(chrome, mutation) {
    const debut = Date.now();
    racine = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "bilan-navigateur-")));
    console.log("Dossier de travail : " + racine);
    const bac = await fabriquerBac();
    if (mutation) {
        muter(bac.dossier, MUTATIONS[mutation]);
        console.log("MUTATION " + mutation + " : " + MUTATIONS[mutation].quoi
                  + " (doit rougir : " + MUTATIONS[mutation].attendu + ")");
    }

    const certificat = new crypto.X509Certificate(
        fs.readFileSync(path.join(bac.dossier, "certificat.pem")));
    const serveur = new Serveur(bac);
    relais = creerRelais(bac.port);
    const contexte = {
        bac, serveur, relais, chrome,
        base: "https://127.0.0.1:" + await relais.ecouter(),
        epingle: crypto.createHash("sha256")
            .update(certificat.publicKey.export({ type: "spki", format: "der" }))
            .digest("base64"),
        identifiants: [bac.utilisateur, bac.mot_de_passe]
    };

    const echecs = [];
    for (let rang = 0; rang < CAS.length && !interrompu; rang += 1) {
        const [nom, cas] = CAS[rang];
        const scenario = new Scenario(contexte, rang);
        const depart = Date.now();
        const duree = () => " (" + ((Date.now() - depart) / 1000).toFixed(1) + " s)";
        try {
            // Chaque cas part du même point : relais passant, réglages d'origine,
            // aucun bilan sur le PC, serveur neuf (compteur de refus à zéro).
            relais.passer();
            await serveur.arreter();
            fs.writeFileSync(serveur.config, serveur.configOrigine);
            scenario.viderBilans();
            await serveur.demarrer();
            await cas(scenario);
            console.log("ok - " + nom + duree());
        } catch (erreur) {
            if (interrompu) break;
            echecs.push(nom);
            console.log("ÉCHEC - " + nom + duree() + "\n    "
                      + String(erreur.stack || erreur.message).split("\n").join("\n    "));
        } finally {
            await scenario.fermer();
        }
    }
    if (interrompu) return;

    const propre = await nettoyer();
    console.log("\n" + CAS.length + " cas, " + echecs.length + " en échec"
              + (echecs.length ? " : " + echecs.join(" ; ") : "") + ".");
    console.log("Durée : " + Math.round((Date.now() - debut) / 1000) + " s.");
    process.exit(echecs.length || !propre ? 1 : 0);
}

function principal() {
    const [option, mutation, ...reste] = process.argv.slice(2);
    if (option !== undefined && (option !== "--mutation"
            || !Object.prototype.hasOwnProperty.call(MUTATIONS, mutation) || reste.length)) {
        console.log("Usage : node tests/test_file_navigateur.js [--mutation "
                  + Object.keys(MUTATIONS).join("|") + "]");
        process.exit(2);
    }
    const chrome = chercherChrome();
    if (!chrome) sauter("Chrome introuvable (BILAN_CHROME le désigne)");
    if (typeof WebSocket !== "function") {
        sauter("Node " + process.version + " n'a pas de WebSocket global (22 ou plus)");
    }
    if (spawnSync(PYTHON, ["-c", "import cryptography"]).status !== 0) {
        sauter("le module cryptography manque à " + PYTHON);
    }

    ["SIGINT", "SIGTERM", "SIGHUP"].forEach((signal) => {
        process.on(signal, () => abandonner("Interrompu (" + signal + ") : nettoyage.", 130));
    });
    const panne = (e) => abandonner("ÉCHEC : " + (e && e.stack || e), 1);
    process.on("uncaughtException", panne);
    process.on("unhandledRejection", panne);
    setTimeout(() => abandonner("ÉCHEC : la suite dépasse " + DUREE_MAX / 60000
                              + " minutes.", 1), DUREE_MAX);

    jouer(chrome, mutation).catch(panne);
}

principal();
