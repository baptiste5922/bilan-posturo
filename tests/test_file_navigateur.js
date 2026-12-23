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
 *     node tests/test_file_navigateur.js --mutation M1     (M1 à M7, J1 J2 J4 J8 J9, K1 K5 K11,
 *                                                        Q1 Q2 Q2s Q3 Q3c, S1, H1)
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
          apres: "with open(descripteur, \"wb\") as f:\n            f.write(contenu[:-1])\n" },
    // C6-T11 : les mêmes numéros que dans tests/test_file_depots.js.
    J1: { attendu: "N10", quoi: "la file conclut au succès de la requête",
          fichier: "formulaire/script.js",
          avant: "transaction.oncomplete = function () { resoudre(requete.result); };",
          apres: "requete.onsuccess = function () { resoudre(requete.result); };" },
    J2: { attendu: "P5", quoi: "une file illisible passe pour vide",
          fichier: "formulaire/script.js",
          avant: "return magasin.getAll();\n    }) || [];",
          apres: "return magasin.getAll();\n    }).catch(function () { return []; }) || [];" },
    J4: { attendu: "N6", quoi: "la file n'est lue qu'une fois par tournée",
          fichier: "formulaire/script.js",
          avant: "const entree = entrees.find(function (e) { return !tentes.has(e.id); });",
          apres: "tentes.premiere = tentes.premiere || entrees;\n"
               + "        const entree = tentes.premiere.find(function (e) { return !tentes.has(e.id); });" },
    J8: { attendu: "N3", quoi: "le message d'attente survit au départ du bilan",
          fichier: "formulaire/script.js",
          avant: "else actualiserAttente(tournee, entrees);", apres: "" },
    J9: { attendu: "N5", quoi: "/sante n'est pas interrogée",
          fichier: "formulaire/script.js",
          avant: "const repond = await serveurRepond();", apres: "const repond = false;" },
    // La liste « à transférer » (§7.5), mêmes numéros que dans les doubles.
    K1: { attendu: "N11, N12", quoi: "la liste ne survit pas à la page",
          fichier: "formulaire/script.js",
          avant: "localStorage.setItem(CLE_A_TRANSFERER, JSON.stringify(liste));", apres: "" },
    K5: { attendu: "N13", quoi: "R3 recouvre E4",
          fichier: "formulaire/script.js",
          avant: "if (nouveaux.length && !bandeauTenu())", apres: "if (nouveaux.length)" },
    K11: { attendu: "N12", quoi: "la liste d'un autre onglet est ignorée",
           fichier: "formulaire/script.js",
           avant: "window.addEventListener(\"storage\", function (evenement) {",
           apres: "window.addEventListener(\"rien\", function (evenement) {" },
    // Après le réaudit : ce que seul un vrai Chrome juge.
    Q1: { attendu: "N11, N14", quoi: "« C'est fait » acquitte sans demander",
          fichier: "formulaire/script.js",
          avant: "if (!confirm(\"Avez-vous", apres: "if (false && !confirm(\"Avez-vous" },
    Q2: { attendu: "N15", quoi: "le refusé quitte la file dans la tournée qui l'inscrit",
          fichier: "formulaire/script.js",
          avant: "inscrireATransferer(cle, nom, copie, entree.date);",
          apres: "inscrireATransferer(cle, nom, copie, entree.date);\n"
               + "            await retirerDeLaFile(entree.id);" },
    Q2s: { attendu: "N16", quoi: "le refusé quitte la file sans inscription écrite",
           fichier: "formulaire/script.js",
           avant: "!listeNonEcrite && Date.now()", apres: "Date.now()" },
    Q3: { attendu: "N11, N13, N17", quoi: "la barre tait que la saisie est la seule trace",
          fichier: "formulaire/script.js",
          avant: "if (saisieSeule || saisieDeCote) phrases.push(", apres: "if (false) phrases.push(" },
    Q3c: { attendu: "N17", quoi: "les confirmations n'avertissent plus",
           fichier: "formulaire/script.js",
           avant: "return saisieSeule\n        ? ", apres: "return false\n        ? " },
    H1: { attendu: "N19", quoi: "le refusé quitte la file sans délai",
          fichier: "formulaire/script.js",
          avant: "Date.now() - refusConnus.get(cle) >= DELAI_RETRAIT_REFUS", apres: "true" },
    // Le serveur (C6-T11 e2). La perte du refus n'est à coup sûr que sous Windows.
    S1: { attendu: "P10 (sous Windows)", quoi: "le corps d'un refus n'est plus lu",
          fichier: "serveur/serveur.py",
          avant: "if self.corps_a_jeter:", apres: "if False:" }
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
        this.questions = [];                   // les confirm() ouverts par la page
        this.confirmer = true;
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
        canal.ecouter("Page.javascriptDialogOpening", (e) => {
            this.questions.push(e.message);
            canal.cmd("Page.handleJavaScriptDialog", { accept: this.confirmer }).catch(() => {});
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
        // Les images aussi : une planche qui arrive déplace tout ce qui la suit,
        // et un clic mesuré avant tomberait à côté.
        const etat = await attendre("l'application est démarrée", () => this.evaluer(
            "({ neuve: !window.__ancienne, largeur: window.innerWidth,"
          + " images: Array.from(document.images).every((i) => i.complete),"
          + " demarree: typeof applicationDemarree !== 'undefined' && applicationDemarree"
          + "           && identiteUtilisable() })"),
            (e) => e.neuve && e.demarree && e.images);
        assert.strictEqual(etat.largeur, LARGEUR, "largeur relue dans la page");
    }

    async charger(base, fichier = "index.html") {
        assert.strictEqual(await this.aller(base + "/" + fichier), null);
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
        let processus;
        const chrome = await ouvrirChrome({
            port: await portLibre(), largeur: LARGEUR, hauteur: HAUTEUR,
            chemin: this.chrome, profil: profil, dossierTelechargement: telechargements,
            argumentsChrome: ["--ignore-certificate-errors-spki-list=" + epingle,
                              "--use-mock-keychain", "--password-store=basic"],
            auLancement: (p) => { processus = suivre(p); }
        });
        this.chromes.push(chrome);
        const page = new Page(chrome, this.identifiants.slice());
        await page.brancher();
        return { chrome, page, profil, telechargements, processus };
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

    /**
     * L'empreinte du PDF que la tablette a gardé. L'existence ne suffit pas :
     * Chrome réserve le nom définitif par un fichier VIDE avant d'y mettre le
     * PDF. On attend un fichier entier, de l'en-tête à la marque de fin.
     */
    async telecharge(tablette, nom) {
        const chemin = path.join(tablette.telechargements, nom);
        const octets = await attendre("le PDF " + nom + " est entier sur la tablette",
            () => fs.existsSync(chemin) ? fs.readFileSync(chemin) : Buffer.alloc(0),
            (o) => o.subarray(0, 4).toString() === "%PDF"
                   && o.subarray(-16).toString().trimEnd().endsWith("%%EOF"));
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

// Ce que la personne lit, en entier (textes du contrat C6-T11 §7.2).
const TABLETTE = "Bilan téléchargé sur la tablette";
const PAS_ENCORE = TABLETTE + ". Pas encore sur le PC : ";
const PARTIRA = " Il partira tout seul : laissez cette page ouverte.";
const ALLUMER = " Vérifiez que le PC est allumé.";
const SERVEUR_MUET = PAS_ENCORE + "le PC ne répond pas." + PARTIRA + ALLUMER;
const COUPE_EN_ROUTE = PAS_ENCORE + "la connexion a été coupée pendant l'envoi." + PARTIRA;
const DEPOSE = (nom) => TABLETTE + " et déposé sur le PC : " + nom;
const NULLE_PART_SUR_LE_PC = TABLETTE + ". Il n'est pas sur le PC et ne partira pas tout seul : "
    + "le PC ne répond pas. Ne fermez pas cette page. Vérifiez que le PDF s'ouvre sur la "
    + "tablette, puis transférez-le à la main ; s'il n'y est pas, refaites le bilan.";
const GARDE_DANS_LA_TABLETTE = PAS_ENCORE + "le PC ne répond pas. Il est gardé dans la tablette : "
    + "fermez complètement le navigateur, puis rouvrez le formulaire.";
const MAINTENANT_DEPOSE = (nom) => "Le bilan en attente est maintenant sur le PC : " + nom;
const UN_EN_ATTENTE = "1 bilan en attente d'envoi vers le PC. Il partira automatiquement.";
const enAttente = (n) => n + " bilans en attente d'envoi vers le PC. Ils partiront automatiquement.";
const PLUS_AUCUN = "Plus aucun bilan en attente d'envoi.";
const A_TRANSFERER = (n) => (n === 1
    ? "1 bilan n'est pas sur le PC et ne partira pas tout seul : transférez le PDF de la "
      + "tablette à la main ; s'il n'y est pas, refaites le bilan."
    : n + " bilans ne sont pas sur le PC et ne partiront pas tout seuls : transférez les PDF de "
      + "la tablette à la main ; s'il en manque un, refaites le bilan.");
const SAISIE = "Ne fermez pas cette page : la saisie y est encore.";
const ACQUITTER = "Avez-vous transféré ces bilans sur le PC à la main ? Ils ne seront plus "
    + "signalés.";
const SAISIE_PERDUE = "Un bilan n'est pas enregistré sur le PC : sa saisie sera perdue. ";
const TOUJOURS_MUETS = "Les bilans sont toujours en attente : le PC ne répond pas." + ALLUMER;
const LISTE_ILLISIBLE = "La liste des bilans en attente ne peut pas être lue : certains ne sont "
    + "peut-être pas sur le PC. Fermez complètement le navigateur, puis rouvrez le formulaire. "
    + "N'effacez pas les données du navigateur. Si ce message revient, prévenez le support.";
const BARRE_ILLISIBLE = "Bilans en attente : liste illisible. Certains ne sont peut-être pas "
    + "sur le PC.";

const parNom = (liste) => liste.slice().sort((a, b) => (a.nom < b.nom ? -1 : 1));
const noms = (liste) => liste.map((f) => f.nom);

/** Page chargée serveur en marche, puis bilan exporté serveur arrêté : il attend. */
async function mettreEnAttente(s, tablette, patient) {
    await s.serveur.arreter();
    const vu = await tablette.page.exporter(patient);
    assert.strictEqual(vu.message, SERVEUR_MUET);
    const nom = nomBilan(patient);
    return { nom, sha: await s.telecharge(tablette, nom) };
}

async function n2(s) {
    const tablette = await s.ouvrir();
    await tablette.page.charger(s.base);
    const bilan = await mettreEnAttente(s, tablette, "Essai-deux");
    assert.strictEqual((await tablette.page.etat()).barre, UN_EN_ATTENTE);
    assert.deepStrictEqual(await tablette.page.file(), [bilan]);
    assert.deepStrictEqual(s.bilans(), []);

    // CONSTAT P6, écarté par C6-T11, D8 : rechargée PC éteint, la tablette montre
    // la page d'erreur de Chrome, sans aucun compteur. La file, elle, reste.
    const motif = await tablette.page.aller(s.base + "/index.html");
    assert.ok(motif, "la page s'est chargée sans serveur");
    await attendre("la page d'erreur de Chrome", () => tablette.page.evaluer(
        "({ adresse: location.protocol, pret: document.readyState,"
      + " barre: !!document.getElementById('barre-attente') })"),
        (e) => e.adresse === "chrome-error:" && e.pret === "complete" && !e.barre);
    console.log("    CONSTAT P6 : " + motif);

    await tablette.chrome.fermerProprement();
    await s.serveur.demarrer();
    const reprise = await s.ouvrir({ reprendre: tablette });
    await reprise.page.charger(s.base);
    await attendre("la file est vide", () => reprise.page.file(), (f) => f.length === 0);
    assert.deepStrictEqual(s.bilans(), [bilan]);

    // « Une fois » se juge après un écoulement complet de plus.
    await reprise.page.evaluer("ecoulerFile()");
    assert.deepStrictEqual(s.bilans(), [bilan]);
    assert.strictEqual((await reprise.page.etat()).barre, null);
}

async function n3(s) {
    const tablette = await s.ouvrir();
    const page = tablette.page;
    await page.charger(s.base);
    const bilan = await mettreEnAttente(s, tablette, "Essai-trois");

    // Aucun geste : on ne regarde que le disque du PC, pendant que la minuterie
    // de la page fait son tour.
    await s.serveur.demarrer();
    const depart = Date.now();
    await attendre("le bilan part seul", () => s.bilans(), (b) => b.length > 0, 80000);
    console.log("    parti seul après " + ((Date.now() - depart) / 1000).toFixed(1) + " s");
    await attendre("la file est vide", () => page.file(), (f) => f.length === 0);
    // Le bandeau orange ne survit pas au départ du bilan qu'il annonçait.
    const vu = await page.attendreMessage(MAINTENANT_DEPOSE(bilan.nom));
    assert.strictEqual(vu.classe, "message succes");
    assert.strictEqual(vu.barre, null);
    await attendre("le message s'efface", () => page.etat(), (e) => e.message === null, 10000);

    await page.evaluer("ecoulerFile()");
    assert.deepStrictEqual(s.bilans(), [bilan]);
}

async function n4(s) {
    const tablette = await s.ouvrir();
    const page = tablette.page;
    await page.charger(s.base);
    await s.serveur.arreter();

    const bilans = [];
    for (const patient of ["Essai-A", "Essai-B", "Essai-C"]) {
        const vu = await page.exporter(patient);
        assert.strictEqual(vu.message, SERVEUR_MUET);
        const nom = nomBilan(patient);
        bilans.push({ nom, sha: await s.telecharge(tablette, nom) });
    }
    assert.strictEqual((await page.etat()).barre, enAttente(3));
    assert.deepStrictEqual(await page.file(), bilans);

    // Le premier part ; le serveur s'arrête pendant que le deuxième est retenu.
    await s.serveur.demarrer();
    await page.effacerMessage();
    page.retenirDepot(2);
    await page.cliquer("#btn-reessayer");
    await page.attendreRetenue();
    assert.deepStrictEqual(s.bilans(), [bilans[0]]);
    await s.serveur.arreter();
    await page.relacher();
    await page.attendreMessage(TOUJOURS_MUETS);
    assert.deepStrictEqual(await page.file(), [bilans[1], bilans[2]]);
    assert.strictEqual((await page.etat()).barre, enAttente(2));

    // « Réessayer maintenant », PC éteint puis rallumé.
    await page.effacerMessage();
    await page.cliquer("#btn-reessayer");
    await page.attendreMessage(TOUJOURS_MUETS);
    await s.serveur.demarrer();
    await page.effacerMessage();
    await page.cliquer("#btn-reessayer");
    await page.attendreMessage(PLUS_AUCUN);
    assert.deepStrictEqual(await page.file(), []);
    assert.strictEqual((await page.etat()).barre, null);
    assert.deepStrictEqual(s.bilans(), bilans);
    assert.strictEqual(new Set(bilans.map((b) => b.sha)).size, 3);
}

/** Les lignes de technique.log du seul événement demandé (jeton exact, jamais un préfixe). */
function lignesTechniques(s, evenement) {
    const chemin = path.join(s.bac.dossier, "technique.log");
    if (!fs.existsSync(chemin)) return [];
    return fs.readFileSync(chemin, "utf8").split(/\r?\n/)
        .filter((ligne) => ligne.split(" ")[1] === evenement);
}

async function n5(s) {
    const tablette = await s.ouvrir();
    const page = tablette.page;
    await page.charger(s.base);
    const interrompus = () => lignesTechniques(s, "DEPOT")
        .filter((l) => l.split(" ").includes("motif=transfert-interrompu")).length;
    const avant = interrompus();
    const connus = dejaRecus(s);
    // Coupure au milieu de l'envoi : rien sur le PC, le bilan reste en file.
    s.relais.couper();
    const coupe = nomBilan("Essai-coupe");
    let vu = await page.exporter("Essai-coupe");
    assert.strictEqual(vu.message, COUPE_EN_ROUTE);
    assert.strictEqual(vu.classe, "message avertissement");
    assert.ok(s.relais.etat.coupes >= 1, "le relais n'a rien coupé");
    const premier = { nom: coupe, sha: await s.telecharge(tablette, coupe) };
    await attendre("le PC a vu le transfert interrompu", () => interrompus() - avant,
                   (n) => n >= s.relais.etat.coupes);
    assert.deepStrictEqual(s.bilans(), [], "ni PDF ni fichier partiel");
    assert.deepStrictEqual(await page.file(), [premier]);
    s.relais.passer();
    await page.evaluer("ecoulerFile()");
    assert.deepStrictEqual(s.bilans(), [premier]);

    // Réponse perdue après écriture.
    const muet = nomBilan("Essai-muet");
    // Le seul nom définitif, qui apparaît d'un coup (renommage atomique) : lire
    // tout le dossier tomberait sur un `.part` en train de disparaître.
    s.relais.taire(() => fs.existsSync(path.join(s.bac.dossier, "bilans", muet)));
    vu = await page.exporter("Essai-muet");
    assert.strictEqual(vu.message, COUPE_EN_ROUTE);
    assert.strictEqual(s.relais.etat.retenues, 1, "le relais n'a retenu aucune réponse");
    const second = { nom: muet, sha: await s.telecharge(tablette, muet) };
    assert.deepStrictEqual(await page.file(), [second]);
    assert.deepStrictEqual(s.bilans(), [premier, second]);
    s.relais.passer();
    await page.effacerMessage();
    await page.cliquer("#btn-reessayer");
    await page.attendreMessage(PLUS_AUCUN);
    assert.deepStrictEqual(await page.file(), []);

    // Le PC l'avait déjà : il le reconnaît à ses octets et n'écrit rien (C6-T11).
    assert.deepStrictEqual(s.bilans(), parNom([premier, second]));
    assert.strictEqual(dejaRecus(s) - connus, 1);
}

/** Combien de bilans renvoyés le PC a reconnus. */
const dejaRecus = (s) => lignesTechniques(s, "DEPOT")
    .filter((l) => l.split(" ")[2] === "deja-recu").length;

async function n6(s) {
    // Un second écoulement demandé pendant qu'un dépôt est retenu : un seul PDF.
    let tablette = await s.ouvrir();
    let page = tablette.page;
    await page.charger(s.base);
    const seul = await mettreEnAttente(s, tablette, "Essai-double");
    await s.serveur.demarrer();
    let demandes = page.depots;
    page.retenirDepot();
    await page.retrouverLeReseau();
    await page.attendreRetenue();
    await page.effacerMessage();
    await page.cliquer("#btn-reessayer");
    // Une lecture de plus, servie après celle du second écoulement : celui-ci a
    // vu la file, bilan retenu compris.
    await page.file();
    await page.relacher();
    await page.attendreMessage(PLUS_AUCUN);
    await page.depotsAcheves();
    assert.strictEqual(page.depots - demandes, 1, "nombre de dépôts demandés");
    assert.deepStrictEqual(s.bilans(), [seul]);
    assert.deepStrictEqual(await page.file(), []);

    // Deux onglets écoulent la même file : le bilan est envoyé deux fois, et le
    // PC ne l'écrit qu'une (C6-T11).
    s.viderBilans();
    const connus = dejaRecus(s);
    tablette = await s.ouvrir();
    page = tablette.page;
    await page.charger(s.base);
    const partage = await mettreEnAttente(s, tablette, "Essai-onglets");
    await s.serveur.demarrer();
    page.retenirDepot();
    await page.effacerMessage();
    await page.cliquer("#btn-reessayer");
    await page.attendreRetenue();
    const autre = await s.onglet(tablette);
    await autre.charger(s.base);
    await attendre("le second onglet a vidé la file", () => autre.file(), (f) => f.length === 0);
    assert.deepStrictEqual(s.bilans(), [partage]);
    await page.relacher();
    await page.attendreMessage(PLUS_AUCUN);
    await page.depotsAcheves();
    assert.deepStrictEqual(s.bilans(), [partage]);
    assert.strictEqual(dejaRecus(s) - connus, 1);

    // Un bilan exporté pendant un écoulement part avec lui, et l'écran le dit.
    s.viderBilans();
    tablette = await s.ouvrir();
    page = tablette.page;
    await page.charger(s.base);
    const vieux = await mettreEnAttente(s, tablette, "Essai-vieux");
    await s.serveur.demarrer();
    page.retenirDepot();
    await page.retrouverLeReseau();
    await page.attendreRetenue();
    await page.lancerExport("Essai-neuf");
    await attendre("deux bilans en file", () => page.file(), (f) => f.length === 2);
    await page.relacher();
    const vu = await page.finExport();
    assert.strictEqual(vu.message, DEPOSE(nomBilan("Essai-neuf")));
    assert.strictEqual(vu.classe, "message succes");
    assert.strictEqual(vu.barre, null);
    const neuf = { nom: nomBilan("Essai-neuf"),
                   sha: await s.telecharge(tablette, nomBilan("Essai-neuf")) };
    assert.deepStrictEqual(await page.file(), []);
    assert.deepStrictEqual(s.bilans(), parNom([vieux, neuf]));

    // Et dans la MÊME tournée : la file est relue avant chaque envoi.
    s.viderBilans();
    tablette = await s.ouvrir();
    page = tablette.page;
    await page.charger(s.base);
    await mettreEnAttente(s, tablette, "Essai-premier");
    await s.serveur.demarrer();
    page.retenirDepot();
    await page.evaluer("window.__tournee = ecoulerFile(); true");
    await page.attendreRetenue();
    await page.evaluer("mettreEnFile(new Blob([" + JSON.stringify(PETIT_PDF) + "]), "
                     + JSON.stringify(nomBilan("Essai-ajoute")) + ")");
    await page.relacher();
    assert.deepStrictEqual(await page.evaluer(
        "window.__tournee.then((t) => [t.envoyes, t.restants])"), [2, 0]);
    assert.deepStrictEqual(await page.file(), []);
}

// La lecture de la file échoue, l'écriture marche : la panne la plus trompeuse.
const CASSER_LA_LECTURE = "window.__getAll = IDBObjectStore.prototype.getAll;"
    + " IDBObjectStore.prototype.getAll = function () {"
    + "     throw new DOMException('panne injectée', 'UnknownError'); }; true";
const REPARER_LA_LECTURE = "IDBObjectStore.prototype.getAll = window.__getAll; true";

// Une file illisible ne passe jamais pour une file vide.
async function p5(s) {
    const tablette = await s.ouvrir();
    const page = tablette.page;
    await page.charger(s.base);
    const premier = await mettreEnAttente(s, tablette, "Essai-illisible");

    await page.evaluer(CASSER_LA_LECTURE);
    await page.effacerMessage();
    await page.cliquer("#btn-reessayer");
    await page.attendreMessage(LISTE_ILLISIBLE);
    assert.strictEqual((await page.etat()).barre, BARRE_ILLISIBLE);
    assert.deepStrictEqual(s.bilans(), []);

    // À l'export, PC éteint : le dépôt direct échoue, le bilan reste en file.
    let vu = await page.exporter("Essai-garde");
    assert.strictEqual(vu.message, GARDE_DANS_LA_TABLETTE);
    assert.strictEqual(vu.classe, "message erreur");
    assert.strictEqual(vu.barre, BARRE_ILLISIBLE);
    assert.deepStrictEqual(s.bilans(), []);
    const second = { nom: nomBilan("Essai-garde"),
                     sha: await s.telecharge(tablette, nomBilan("Essai-garde")) };

    // PC rallumé, lecture toujours cassée : dépôt direct, et l'entrée de CE bilan s'en va.
    await s.serveur.demarrer();
    vu = await page.exporter("Essai-direct");
    assert.strictEqual(vu.message, DEPOSE(nomBilan("Essai-direct")));
    assert.strictEqual(vu.classe, "message succes");
    const direct = { nom: nomBilan("Essai-direct"),
                     sha: await s.telecharge(tablette, nomBilan("Essai-direct")) };
    assert.deepStrictEqual(s.bilans(), [direct]);

    await page.evaluer(REPARER_LA_LECTURE);
    assert.deepStrictEqual(await page.file(), [premier, second], "les deux attendent toujours");
}

// Une transaction abandonnée APRÈS le succès de `add`, comme un quota dépassé au
// moment d'écrire : la vraie base ne garde rien.
const AVORTER_APRES_ADD = "window.__add = IDBObjectStore.prototype.add;"
    + " IDBObjectStore.prototype.add = function (...args) {"
    + "     const requete = window.__add.apply(this, args);"
    + "     const transaction = this.transaction;"
    + "     requete.addEventListener('success', () => transaction.abort());"
    + "     return requete; }; true";

async function n10(s) {
    const tablette = await s.ouvrir();
    const page = tablette.page;
    await page.charger(s.base);
    await s.serveur.arreter();
    await page.evaluer(AVORTER_APRES_ADD);

    const vu = await page.exporter("Essai-avorte");
    assert.strictEqual(vu.message, NULLE_PART_SUR_LE_PC);
    assert.strictEqual(vu.classe, "message erreur");
    assert.strictEqual(vu.barre, A_TRANSFERER(1) + " " + SAISIE);
    assert.deepStrictEqual(await page.file(), []);
    await s.telecharge(tablette, nomBilan("Essai-avorte"));
    assert.strictEqual(await page.evaluer("mettreEnFile(new Blob(['%PDF']), 'x.pdf')"), null,
                       "une écriture abandonnée ne rend aucun identifiant");
}

// N7 juge ce que la tablette fait d'un 401 reçu, à travers le relais : ses refus
// portent sur un petit PDF, mis en file par la fonction même du formulaire.
// Qu'un refus de bilan de taille réelle arrive est jugé plus bas (P10).
const PETIT_PDF = "%PDF-1.4 essai d'authentification";
const REFUS_401 = "Le bilan est toujours en attente : le PC demande l'identifiant et le mot de "
    + "passe. Touchez « Réessayer maintenant », puis saisissez-les.";

/** L'identifiant change sur le PC : la tablette garde l'ancien. Rend le nouveau. */
async function changerIdentifiant(s) {
    const nouveau = ["autre", s.identifiants[1]];
    await s.serveur.arreter();
    const config = JSON.parse(s.serveur.configOrigine);
    config.utilisateur = nouveau[0];
    fs.writeFileSync(s.serveur.config, JSON.stringify(config));
    await s.serveur.demarrer();
    return nouveau;
}

/** « Réessayer maintenant », puis le message attendu. */
async function reessayer(page, message) {
    await page.effacerMessage();
    await page.cliquer("#btn-reessayer");
    await page.attendreMessage(message);
}

async function n7(s) {
    const { page } = await s.ouvrir();
    await page.charger(s.base);
    const ancien = s.identifiants;
    const nouveau = await changerIdentifiant(s);

    page.identifiants = null;          // l'invite est annulée
    const bilan = { nom: nomBilan("Essai-auth"), sha: empreinte(Buffer.from(PETIT_PDF)) };
    await page.evaluer("mettreEnFile(new Blob([" + JSON.stringify(PETIT_PDF) + "]), "
                     + JSON.stringify(bilan.nom) + ")");
    await page.retrouverLeReseau();
    await attendre("le bilan est annoncé en attente", () => page.etat(),
                   (e) => e.barre === UN_EN_ATTENTE);
    await reessayer(page, REFUS_401);
    assert.deepStrictEqual(await page.file(), [bilan]);
    assert.deepStrictEqual(s.bilans(), []);

    // Au-delà de dix refus, le PC fait attendre ses réponses.
    const ca = fs.readFileSync(path.join(s.bac.dossier, "autorite.crt"));
    for (let i = 0; i < 13; i += 1) {
        assert.strictEqual(await s.requete("/version.json", { ca, auth: "x:y" }), 401);
    }
    page.identifiants = ancien;        // rejoués, comme un mot de passe enregistré
    const depart = Date.now();
    await reessayer(page, REFUS_401);
    const retard = Date.now() - depart;
    assert.ok(retard >= 2000 && retard <= 10000, "réponse reçue après " + retard + " ms");
    assert.deepStrictEqual(await page.file(), [bilan]);
    assert.deepStrictEqual(s.bilans(), []);

    page.identifiants = nouveau;
    await reessayer(page, PLUS_AUCUN);
    assert.deepStrictEqual(await page.file(), []);
    assert.strictEqual((await page.etat()).barre, null);
    assert.deepStrictEqual(s.bilans(), [bilan]);
}

// Un refus arrive à la tablette, même sur un bilan de taille réelle : le PC
// répond, puis lit et jette le corps avant de fermer (C6-T11). Sans cela, sous
// Windows, la réponse se perdait et la page lisait « serveur injoignable » : ni
// invite de mot de passe, ni envoi. En direct, sans le relais, qui absorbe la
// réinitialisation.
async function p10(s) {
    const { page } = await s.ouvrir();
    await page.charger("https://127.0.0.1:" + s.bac.port);
    const nouveau = await changerIdentifiant(s);
    const deposer = (octets) => page.evaluer("deposerSurLePC(new Blob(['%PDF' + 'a'.repeat("
        + octets + ")]), 'Essai-P10.pdf').then((r) => r.ok ? 'déposé ' + r.fichier : r.motif)");

    page.identifiants = null;
    const motifs = [];
    for (let i = 0; i < 20; i += 1) motifs.push(await deposer(1500000));
    assert.deepStrictEqual(motifs, Array(20).fill("code 401"));
    assert.deepStrictEqual(s.bilans(), []);

    // Les bons identifiants saisis à l'invite : le bilan de 1,5 Mo part.
    page.identifiants = nouveau;
    assert.strictEqual(await deposer(1500000), "déposé Essai-P10.pdf");
    // Et un fichier trop gros reçoit la raison de son refus. Cette réponse s'est
    // perdue une fois sous Windows : un échec dit ce qu'il faut pour l'analyser,
    // il ne se relance pas.
    const depots = () => lignesTechniques(s, "DEPOT");
    const recus = () => depots().filter((l) => l.includes("motif=trop-volumineux")).length;
    const avant = recus();
    const debut = Date.now();
    const motif = await deposer(31 * 1024 * 1024);
    const duree = Date.now() - debut;
    assert.strictEqual(motif, "Fichier trop volumineux", "413 de 31 Mo : « " + motif
        + " » après " + duree + " ms ; le PC " + (recus() > avant ? "a" : "n'a pas")
        + " reçu la requête ; dernières lignes DEPOT :\n" + depots().slice(-5).join("\n"));
    assert.deepStrictEqual(noms(s.bilans()), ["Essai-P10.pdf"]);
}

const CLE_BROUILLON = "bilan-posturo-brouillon";
const LIRE_BROUILLON = "localStorage.getItem('" + CLE_BROUILLON + "')";
const POSER_BROUILLON = (brut) => "localStorage.setItem('" + CLE_BROUILLON + "', "
                                  + JSON.stringify(brut) + ")";
const TEXTE_REPRISE = /^Un bilan non terminé du \d{2}\/\d{2}\/\d{4} à \d{2}:\d{2} a été retrouvé\.$/;
const REFERENCE = path.join(RACINE, "docs", "references-visuelles", "bilan-reference.json");

/** Ce que le formulaire montre : la barre de reprise, le nom, les traits, le calque. */
function formulaire(page) {
    return page.evaluer("(() => {"
        + " const barre = document.getElementById('barre-brouillon');"
        + " const calque = zonesDessin[0].calque;"
        + " const pixels = calque.getContext('2d')"
        + "     .getImageData(0, 0, calque.width, calque.height).data;"
        + " let encre = 0;"
        + " for (let i = 3; i < pixels.length; i += 4) if (pixels[i]) encre += 1;"
        + " return { reprise: barre.hidden ? null"
        + "              : document.getElementById('texte-brouillon').textContent,"
        + "          nom: document.getElementById('nom').value,"
        + "          traits: JSON.parse(JSON.stringify(zonesDessin.map((z) => z.traits))),"
        + "          encre: encre }; })()");
}

/** Un trait au stylet, sur la première planche. */
async function tracer(page) {
    const zone = await attendre("la première planche est prête", () => page.evaluer(
        "(() => { const c = zonesDessin[0].calque;"
      + " c.scrollIntoView({ block: 'center', behavior: 'instant' });"
      + " const r = c.getBoundingClientRect();"
      + " return { x: r.x, y: r.y, largeur: r.width, hauteur: r.height }; })()"),
        (r) => r.largeur > 100 && r.hauteur > 100);
    for (const [type, part] of [["mousePressed", 0.3], ["mouseMoved", 0.4],
                                ["mouseMoved", 0.5], ["mouseReleased", 0.5]]) {
        await page.canal.cmd("Input.dispatchMouseEvent", {
            type: type, x: zone.x + zone.largeur * part, y: zone.y + zone.hauteur * part,
            button: "left", buttons: 1, clickCount: 1, pointerType: "pen"
        });
    }
}

async function n8(s) {
    const { page } = await s.ouvrir();
    await page.charger(s.base);

    await page.saisir("nom", "Essai-brouillon");
    await page.cliquer('.pastille[data-couleur="#1F5C8B"]');
    await page.evaluer("(() => { const e = document.getElementById('epaisseur-trait');"
        + " e.value = '4'; e.dispatchEvent(new Event('input', { bubbles: true })); })()");
    await tracer(page);
    const avant = await formulaire(page);
    assert.strictEqual(avant.traits[0].length, 1, "le trait au stylet n'est pas enregistré");
    assert.ok(avant.traits[0][0].points.length >= 3);
    assert.strictEqual(avant.traits[0][0].couleur, "#1F5C8B");
    assert.strictEqual(avant.traits[0][0].epaisseur, 4);

    // La sauvegarde part seule, sans qu'on l'appelle.
    await attendre("le brouillon est écrit",
        () => page.evaluer("JSON.parse(" + LIRE_BROUILLON + " || 'null')"),
        (b) => !!b && b.valeurs.nom === "Essai-brouillon" && b.dessins[0].length === 1);

    await page.recharger();
    const vide = await formulaire(page);
    assert.strictEqual(vide.nom, "", "rien n'est restauré sans le demander");
    assert.ok(vide.traits.every((t) => t.length === 0));
    assert.strictEqual(vide.encre, 0);
    assert.match(vide.reprise, TEXTE_REPRISE);

    await page.cliquer("#btn-restaurer");
    await page.attendreMessage("Bilan restauré.");
    const apres = await formulaire(page);
    assert.strictEqual(apres.nom, "Essai-brouillon");
    assert.deepStrictEqual(apres.traits, avant.traits);
    assert.ok(apres.encre > 0, "le calque est resté vide");
    assert.strictEqual(apres.reprise, null);

    // Le bilan de référence : toutes les clés du formulaire, les quatre planches.
    const brut = fs.readFileSync(REFERENCE, "utf8");
    const reference = JSON.parse(brut);
    await page.recharger(POSER_BROUILLON(brut));
    await page.cliquer("#btn-restaurer");
    await page.attendreMessage("Bilan restauré.");
    const lu = await page.evaluer("collecterBilan()");
    assert.deepStrictEqual(lu.valeurs, reference.valeurs);
    assert.deepStrictEqual(lu.coches, reference.coches);
    assert.deepStrictEqual(lu.dessins, reference.dessins);
}

const CLE_DE_COTE = "bilan-posturo-brouillons-de-cote";
const SANS_CORRESPONDANCE = "Ce brouillon ne correspond pas à ce formulaire : rien n'a été restauré.";
const NOM_STOCKE = "(JSON.parse(" + LIRE_BROUILLON + " || '{\"valeurs\":{}}').valeurs.nom || null)";

const deCote = (page) => page.evaluer("JSON.parse(localStorage.getItem('" + CLE_DE_COTE
    + "') || '{\"bilans\":[]}').bilans.map((e) => e.brut)");

/** Un bouton de la barre du brouillon, inactif une seconde quand le bilan montré change. */
async function cliquerActif(page, selecteur) {
    await attendre(selecteur + " est actif", () => page.evaluer(
        "!document.querySelector('" + selecteur + "').disabled"));
    await page.cliquer(selecteur);
}

/** Les quatre pertes de C6-T10, sur la page et sur la fiche de secours. */
async function n9(s) {
    const reference = fs.readFileSync(REFERENCE, "utf8");
    for (const fichier of ["index.html", "index-v1.html"]) {
        // Une saisie met le proposé de côté ; « Ignorer » ne touche pas à la saisie.
        let page = (await s.ouvrir()).page;
        await page.charger(s.base, fichier);
        await page.recharger(POSER_BROUILLON(reference));
        assert.match((await formulaire(page)).reprise, TEXTE_REPRISE);
        await page.saisir("nom", "Essai-saisie");
        await attendre("la saisie est écrite",
                       () => page.evaluer(NOM_STOCKE), (n) => n === "Essai-saisie");
        assert.deepStrictEqual(await deCote(page), [reference], fichier);
        await cliquerActif(page, "#btn-abandonner");
        assert.deepStrictEqual(await deCote(page), []);
        assert.strictEqual(await page.evaluer(NOM_STOCKE), "Essai-saisie");
        assert.strictEqual((await formulaire(page)).nom, "Essai-saisie");
        assert.strictEqual((await formulaire(page)).reprise, null);

        // « Restaurer » sur une clé connue mais vide : rien ne bouge.
        page = (await s.ouvrir()).page;
        await page.charger(s.base, fichier);
        const vide = JSON.stringify({ version: 1, date: new Date().toISOString(),
            valeurs: { nom: "", "cle-disparue": "contenu" }, coches: {}, dessins: [] });
        await page.recharger(POSER_BROUILLON(vide));
        await page.cliquer("#btn-restaurer");
        await page.attendreMessage(SANS_CORRESPONDANCE);
        assert.strictEqual(await page.evaluer("sauvegarder(); " + LIRE_BROUILLON), vide, fichier);
        assert.match((await formulaire(page)).reprise, TEXTE_REPRISE);

        // Un onglet vide, ouvert avant, ne touche pas au brouillon écrit dans un autre.
        const tablette = await s.ouvrir();
        page = tablette.page;
        await page.charger(s.base, fichier);
        const autre = await s.onglet(tablette);
        await autre.charger(s.base, fichier);
        await autre.saisir("nom", "Essai-autre-onglet");
        await attendre("le brouillon de l'autre onglet est écrit",
                       () => page.evaluer(NOM_STOCKE), (n) => n === "Essai-autre-onglet");
        assert.strictEqual((await formulaire(page)).nom, "");
        assert.strictEqual(await page.evaluer("sauvegarder(); " + NOM_STOCKE),
                           "Essai-autre-onglet", fichier);
    }
}

/** Ce que Chrome a écrit du localStorage sur le disque, tel quel. */
function disque(profil) {
    const dossier = path.join(profil, "Default", "Local Storage", "leveldb");
    return fs.readdirSync(dossier).filter((f) => f.endsWith(".log"))
        .map((f) => fs.readFileSync(path.join(dossier, f), "latin1")).join("");
}

/** Proposé, saisie avec un trait, Chrome tué : les deux reviennent. */
async function n18(s) {
    const reference = fs.readFileSync(REFERENCE, "utf8");
    const tablette = await s.ouvrir();
    const page = tablette.page;
    await page.charger(s.base);
    await page.recharger(POSER_BROUILLON(reference));
    await page.saisir("nom", "Essai-saisie");
    await tracer(page);
    await attendre("la saisie et son trait sont écrits",
        () => page.evaluer("JSON.parse(" + LIRE_BROUILLON + " || 'null')"),
        (b) => !!b && b.valeurs.nom === "Essai-saisie" && b.dessins[0].length === 1);
    const saisie = await page.evaluer(LIRE_BROUILLON);
    // Chrome écrit sur le disque avec retard : on l'y attend avant de le tuer.
    await attendre("les deux écritures sont sur le disque", () => disque(tablette.profil),
        (d) => /"nom":"Essai-saisie"(?:(?!"dessins")[^])*"dessins":\[\[\{"points"/.test(d)
               && d.includes(CLE_DE_COTE), 90000);
    tablette.processus.kill("SIGKILL");
    await attendreSortie(tablette.processus, 10000);

    const reprise = (await s.ouvrir({ reprendre: tablette })).page;
    await reprise.charger(s.base);
    assert.ok((await formulaire(reprise)).reprise.endsWith(" Un autre attend ensuite."));
    assert.strictEqual(await reprise.evaluer(LIRE_BROUILLON), saisie);
    assert.deepStrictEqual(await deCote(reprise), [reference]);
    await reprise.cliquer("#btn-restaurer");
    await reprise.attendreMessage("Bilan restauré.");
    assert.strictEqual((await formulaire(reprise)).nom, "Essai-saisie");
    assert.strictEqual((await formulaire(reprise)).traits[0].length, 1);
    await cliquerActif(reprise, "#btn-restaurer");
    await attendre("le proposé d'avant revient", () => formulaire(reprise),
                   (f) => f.nom === JSON.parse(reference).valeurs.nom);
}

/* ------------------------------------------- la liste « à transférer » (§7.5) */

const MOTIF_PDF = "Le fichier reçu n'est pas un PDF";
const R3_UN = (nom) => "Le PC a refusé un bilan : " + nom + " (" + MOTIF_PDF + "). Il n'est pas "
    + "sur le PC et ne partira pas tout seul : transférez le PDF de la tablette à la main ; "
    + "s'il n'y est pas, refaites le bilan.";
const LISTE_SANS_NOM = /^Pas sur le PC, à transférer depuis la tablette : bilan du \d{2}\/\d{2} à \d{2}:\d{2} ; s'il n'y est pas, refaites le bilan\.$/;
const CLE_LISTE = "bilan-posturo-a-transferer";
const NON_PDF = "pas un pdf";
// Au-delà du seuil du relais : lui seul est coupé, les petits envois passent.
const GROS_PDF = "'%PDF-1.4 ' + 'a'.repeat(200000)";
const GROS_NON_PDF = "'pas un pdf ' + 'a'.repeat(200000)";

/** Met en file, par la fonction même du formulaire, un contenu écrit en JavaScript. */
const mettre = (page, contenu, patient) => page.evaluer("mettreEnFile(new Blob([" + contenu
    + "]), " + JSON.stringify(nomBilan(patient)) + ")");

/** Le bouton de la liste, tel qu'on le voit ; null s'il ne se voit pas. */
const libelleListe = (page) => page.evaluer("(() => {"
    + " const b = document.getElementById('btn-a-transferer');"
    + " return b && !b.hidden && !document.getElementById('barre-attente').hidden"
    + "     ? b.textContent : null; })()");

const barreDe = (page, texte) => attendre("la barre « " + texte + " »",
    async () => (await page.etat()).barre, (b) => b === texte);

/** Audit, constat 1, puis rechargement et « C'est fait ». */
async function n11(s) {
    const tablette = await s.ouvrir();
    const page = tablette.page;
    await page.charger(s.base);
    await mettreEnAttente(s, tablette, "Essai-ancien");
    await page.evaluer(AVORTER_APRES_ADD);
    const vu = await page.exporter("Essai-hors-file");
    assert.strictEqual(vu.message, NULLE_PART_SUR_LE_PC);
    assert.strictEqual(vu.barre, UN_EN_ATTENTE + " " + A_TRANSFERER(1) + " " + SAISIE);
    await page.evaluer("IDBObjectStore.prototype.add = window.__add; true");

    await s.serveur.demarrer();
    await reessayer(page, PLUS_AUCUN);
    assert.strictEqual((await page.etat()).barre, A_TRANSFERER(1) + " " + SAISIE);
    assert.strictEqual(await page.evaluer("document.getElementById('btn-reessayer').offsetParent"),
                       null, "« Réessayer » reste visible file vide");
    assert.deepStrictEqual(noms(s.bilans()), [nomBilan("Essai-ancien")]);

    await page.recharger();
    await barreDe(page, A_TRANSFERER(1));
    assert.strictEqual(await libelleListe(page), "Voir lesquels");
    const garde = await page.evaluer("localStorage.getItem('" + CLE_LISTE + "')");
    assert.ok(!/Essai|Bilan_|pdf/i.test(garde), "un nom dans le stockage : " + garde);
    await page.cliquer("#btn-a-transferer");
    await attendre("la liste", () => page.etat(), (e) => LISTE_SANS_NOM.test(e.message || ""));
    assert.strictEqual(await libelleListe(page), "C'est fait");
    await page.cliquer("#btn-a-transferer");
    await attendre("la barre s'efface", () => page.etat(),
                   (e) => e.barre === null && e.message === null);
    assert.deepStrictEqual(page.questions, [ACQUITTER]);
    await page.recharger();
    await page.evaluer("ecoulerFile()");
    assert.strictEqual((await page.etat()).barre, null);
}

/** Audit, constat 2 : deux onglets (a), rechargement (b), F2 (c). */
async function n12(s) {
    // (a) A annonce une attente, B essuie le refus.
    let tablette = await s.ouvrir();
    let page = tablette.page;
    await page.charger(s.base);
    s.relais.couper();
    await mettre(page, GROS_NON_PDF, "Essai-refuse");
    await page.retrouverLeReseau();
    await barreDe(page, UN_EN_ATTENTE);
    s.relais.passer();
    let autre = await s.onglet(tablette);
    await autre.charger(s.base);
    await barreDe(autre, A_TRANSFERER(1));
    await barreDe(page, UN_EN_ATTENTE + " " + A_TRANSFERER(1));
    const demandes = page.depots;
    await reessayer(page, PLUS_AUCUN);
    assert.strictEqual((await page.etat()).barre, A_TRANSFERER(1));
    assert.strictEqual(page.depots, demandes, "le refusé a été renvoyé");

    // (b) Un refusé, un en attente, page rechargée, « Réessayer ».
    tablette = await s.ouvrir();
    page = tablette.page;
    await page.charger(s.base);
    s.relais.couper();
    await mettre(page, JSON.stringify(NON_PDF), "Essai-refuse");
    await mettre(page, GROS_PDF, "Essai-attend");
    await page.retrouverLeReseau();
    await page.attendreMessage(R3_UN(nomBilan("Essai-refuse")));
    await page.recharger();
    await barreDe(page, UN_EN_ATTENTE + " " + A_TRANSFERER(1));
    s.relais.passer();
    await reessayer(page, PLUS_AUCUN);
    assert.strictEqual((await page.etat()).barre, A_TRANSFERER(1));

    // (c) A dit « toujours en attente » pour deux, B essuie le refus de l'un.
    s.viderBilans();
    tablette = await s.ouvrir();
    page = tablette.page;
    await page.charger(s.base);
    await s.serveur.arreter();
    await mettre(page, JSON.stringify(NON_PDF), "Essai-un");
    await mettre(page, GROS_PDF, "Essai-deux");
    await page.retrouverLeReseau();
    await barreDe(page, enAttente(2));
    await reessayer(page, TOUJOURS_MUETS);
    await s.serveur.demarrer();
    s.relais.couper();
    autre = await s.onglet(tablette);
    await autre.charger(s.base);
    await barreDe(autre, UN_EN_ATTENTE + " " + A_TRANSFERER(1));
    s.relais.passer();
    await page.retrouverLeReseau();
    await page.attendreMessage(PLUS_AUCUN);
    assert.strictEqual((await page.etat()).barre, A_TRANSFERER(1));
    assert.deepStrictEqual(noms(s.bilans()), [nomBilan("Essai-deux")]);
}

/** Audit, constat 3 : le message suivant n'emporte pas le refus. */
async function n13(s) {
    // (a) Refus à la reprise, puis « Restaurer » et un export.
    let tablette = await s.ouvrir();
    let page = tablette.page;
    await page.charger(s.base);
    await mettre(page, JSON.stringify(NON_PDF), "Essai-refuse");
    await page.recharger(POSER_BROUILLON(fs.readFileSync(REFERENCE, "utf8")));
    await page.attendreMessage(R3_UN(nomBilan("Essai-refuse")));
    await page.cliquer("#btn-restaurer");
    await page.attendreMessage("Bilan restauré.");
    await attendre("le message s'efface", () => page.etat(), (e) => e.message === null, 10000);
    assert.strictEqual((await page.etat()).barre, A_TRANSFERER(1));
    // Le brouillon restauré a rempli le prénom, qui entre dans le nom du fichier.
    const vu = await page.exporter("Essai-suivant");
    assert.ok(vu.message.startsWith(DEPOSE("Bilan_2030-01-15_Essai-suivant")), vu.message);
    assert.strictEqual(vu.barre, A_TRANSFERER(1));

    // (c) E4 à l'écran, puis le refus d'un ancien bilan.
    tablette = await s.ouvrir();
    page = tablette.page;
    await page.charger(s.base);
    await s.serveur.arreter();
    await mettre(page, JSON.stringify(NON_PDF), "Essai-ancien");
    await page.evaluer(AVORTER_APRES_ADD);
    assert.strictEqual((await page.exporter("Essai-hors-file")).message, NULLE_PART_SUR_LE_PC);
    await s.serveur.demarrer();
    await page.retrouverLeReseau();
    await barreDe(page, A_TRANSFERER(2) + " " + SAISIE);
    assert.strictEqual((await page.etat()).message, NULLE_PART_SUR_LE_PC);
}

/* ------------------------------------- après le réaudit (§7.5, Q1 à Q3) */

/** Une page dont la première reprise essuie le refus de « Essai-refuse ». */
async function avecUnRefus(s) {
    const tablette = await s.ouvrir();
    await tablette.page.charger(s.base);
    await mettre(tablette.page, JSON.stringify(NON_PDF), "Essai-refuse");
    await tablette.page.retrouverLeReseau();
    await tablette.page.attendreMessage(R3_UN(nomBilan("Essai-refuse")));
    return tablette;
}

/** Tournée après tournée : un appel pendant une tournée en cours n'en lance pas. */
const vider = (page) => attendre("la file se vide", async () => {
    await page.evaluer("ecoulerFile().then(() => true)");
    return page.file();
}, (f) => f.length === 0);

const laListe = (page) => page.evaluer("localStorage.getItem('" + CLE_LISTE + "')");

/** Q1 : « C'est fait » ne retire rien sans un oui. */
async function n14(s) {
    const { page } = await avecUnRefus(s);
    await page.cliquer("#btn-a-transferer");
    const liste = "Pas sur le PC, à transférer depuis la tablette : " + nomBilan("Essai-refuse")
        + " ; s'il n'y est pas, refaites le bilan.";
    await page.attendreMessage(liste);
    page.confirmer = false;
    await page.cliquer("#btn-a-transferer");
    await page.cliquer("#btn-a-transferer");
    await attendre("deux questions", () => page.questions.length, (n) => n === 2);
    assert.deepStrictEqual(page.questions, [ACQUITTER, ACQUITTER]);
    assert.strictEqual((await page.etat()).message, liste);
    assert.strictEqual((await page.etat()).barre, A_TRANSFERER(1));
    assert.strictEqual(await libelleListe(page), "C'est fait");
    assert.strictEqual(JSON.parse(await laListe(page)).length, 1);
    page.confirmer = true;
    await page.cliquer("#btn-a-transferer");
    await attendre("la barre s'efface", () => page.etat(),
                   (e) => e.barre === null && e.message === null);
}

/** Q2 : Chrome tué juste après le refus, avant que localStorage soit sur le disque. */
async function n15(s) {
    const tablette = await avecUnRefus(s);
    tablette.processus.kill("SIGKILL");
    await attendreSortie(tablette.processus, 10000);
    const reprise = await s.ouvrir({ reprendre: tablette });
    await reprise.page.charger(s.base);
    await barreDe(reprise.page, A_TRANSFERER(1));
    await vider(reprise.page);
    assert.strictEqual((await reprise.page.etat()).barre, A_TRANSFERER(1));
    assert.strictEqual(JSON.parse(await laListe(reprise.page)).length, 1);
}

// Jusqu'au dernier caractère : la liste, même courte, n'entre plus.
const REMPLIR = "(() => { let taille = 1 << 22; let i = 0; while (taille >= 1) {"
    + " try { localStorage.setItem('plein' + (i++), 'x'.repeat(taille)); }"
    + " catch (e) { taille >>= 1; } } return true; })()";

/** Q2 : stockage plein, puis rechargement. */
async function n16(s) {
    const tablette = await s.ouvrir();
    const page = tablette.page;
    await page.charger(s.base);
    await page.evaluer(REMPLIR);
    await mettre(page, JSON.stringify(NON_PDF), "Essai-refuse");
    await page.retrouverLeReseau();
    await page.attendreMessage(R3_UN(nomBilan("Essai-refuse")));
    // Le délai d'un refusé passé, seule l'écriture manquante le retient.
    await page.evaluer("Date.now = ((avant) => () => avant() + 11000)(Date.now), true");
    for (let i = 0; i < 3; i += 1) await page.evaluer("ecoulerFile().then(() => true)");
    assert.strictEqual(await laListe(page), null, "le stockage n'était pas plein");
    assert.strictEqual(page.depots, 1, "le refusé a été renvoyé");
    assert.deepStrictEqual(noms(await page.file()), [nomBilan("Essai-refuse")]);

    await page.recharger();
    await barreDe(page, A_TRANSFERER(1));
    assert.strictEqual(page.depots, 2);
    assert.deepStrictEqual(noms(await page.file()), [nomBilan("Essai-refuse")]);

    // La place revient : au rechargement suivant, il s'inscrit puis quitte la file.
    await page.evaluer("localStorage.clear()");
    await page.recharger();
    await barreDe(page, A_TRANSFERER(1));
    await vider(page);
    assert.strictEqual(JSON.parse(await laListe(page)).length, 1);
}

/** Q3 : la saisie qui n'existe qu'à l'écran. */
async function n17(s) {
    const tablette = await s.ouvrir();
    const page = tablette.page;
    await page.charger(s.base);
    await page.recharger(POSER_BROUILLON(fs.readFileSync(REFERENCE, "utf8")));
    await s.serveur.arreter();
    await page.evaluer(AVORTER_APRES_ADD);
    await page.evaluer("window.enregistrerSurTablette = async () => {"
        + " throw new Error('copie refusée'); }; true");
    const vu = await page.exporter("Essai-ecran");
    assert.ok(vu.message.startsWith("Le bilan n'est enregistré nulle part"), vu.message);
    const attendue = "1 bilan n'est enregistré nulle part : ni sur le PC, ni sur la tablette. "
        + SAISIE;
    assert.strictEqual(vu.barre, attendue);

    const nom = () => page.evaluer("document.getElementById('nom').value");
    const question = (n) => attendre("la question " + n, () => page.questions.length,
                                     (q) => q === n);
    page.confirmer = false;
    await page.cliquer("#btn-nouveau");
    await question(1);
    // « Restaurer » ne demande rien : la saisie passe de côté.
    await cliquerActif(page, "#btn-restaurer");
    await attendre("le proposé est à l'écran", nom,
                   (v) => v === JSON.parse(fs.readFileSync(REFERENCE, "utf8")).valeurs.nom);
    assert.strictEqual((await page.etat()).barre, attendue);
    await cliquerActif(page, "#btn-abandonner");
    await question(2);
    await page.cliquer("#btn-nouveau");
    await question(3);
    assert.strictEqual((await page.etat()).barre, attendue);
    // Elle revient à l'écran : « Nouveau bilan » prévient de nouveau.
    page.confirmer = true;
    await cliquerActif(page, "#btn-restaurer");
    await attendre("la saisie est revenue", nom, (v) => v === "Essai-ecran");
    assert.strictEqual(page.questions.length, 3);
    await page.cliquer("#btn-nouveau");
    await attendre("la fiche est vierge", nom, (v) => v === "");
    const effacer = "Effacer le bilan en cours et repartir d'une fiche vierge ?";
    assert.deepStrictEqual(page.questions, [SAISIE_PERDUE + effacer,
        SAISIE_PERDUE + "Ignorer ce bilan ?", effacer, SAISIE_PERDUE + effacer]);
    assert.strictEqual((await page.etat()).barre,
        "1 bilan n'est enregistré nulle part : ni sur le PC, ni sur la tablette.");
}

// Ce que Chrome rend d'un nom pris, par un fichier ou par un dossier.
const DOSSIER_OPFS = "(await navigator.storage.getDirectory())"
    + ".getDirectoryHandle('Bilans', { create: true })";

/** Un nom libre dans un vrai dossier de Chrome ; puis un refus, et l'arrêt. */
async function n19(s) {
    const tablette = await s.ouvrir();
    const page = tablette.page;
    await page.charger(s.base);
    const nom = nomBilan("Essai-dossier");
    const suivi = (rang) => nom.replace(".pdf", "-" + rang + ".pdf");
    // Le dossier privé du navigateur tient lieu de celui que la personne choisit.
    await page.evaluer("(async () => { const d = await " + DOSSIER_OPFS + ";"
        + " const f = await (await d.getFileHandle(" + JSON.stringify(nom)
        + ", { create: true })).createWritable();"
        + " await f.write('ancien'); await f.close();"
        + " await d.getDirectoryHandle(" + JSON.stringify(suivi(2)) + ", { create: true });"
        + " await ecrireReglage('dossier-bilans', d); return true; })()");
    assert.strictEqual((await page.exporter("Essai-dossier")).message,
        "Bilan enregistré dans le dossier « Bilans » sous le nom « " + suivi(3)
        + " » et déposé sur le PC : " + nom);
    const [ancien, nouveau] = await page.evaluer("(async () => { const d = await "
        + DOSSIER_OPFS + "; const lire = async (n) =>"
        + " (await (await d.getFileHandle(n)).getFile()).text(); return [await lire("
        + JSON.stringify(nom) + "), (await lire(" + JSON.stringify(suivi(3))
        + ")).slice(0, 5)]; })()");
    assert.deepStrictEqual([ancien, nouveau], ["ancien", "%PDF-"]);

    // Refus, tournée, Chrome tué avant que la liste soit sur le disque.
    await mettre(page, JSON.stringify(NON_PDF), "Essai-perdu");
    await page.retrouverLeReseau();
    await page.attendreMessage(R3_UN(nomBilan("Essai-perdu")));
    await page.evaluer("ecoulerFile().then(() => true)");
    tablette.processus.kill("SIGKILL");
    await attendreSortie(tablette.processus, 10000);
    const reprise = (await s.ouvrir({ reprendre: tablette })).page;
    await reprise.charger(s.base);
    await barreDe(reprise, A_TRANSFERER(1));
}

const CAS = [
    ["N0 témoins", n0],
    ["N1 dépôt nominal", n1],
    ["N2 panne et fermeture (CONSTAT P6)", n2],
    ["N3 minuterie", n3],
    ["N4 trois bilans", n4],
    ["N5 coupure et réponse perdue", n5],
    ["N6 concurrence", n6],
    ["N7 authentification", n7],
    ["N8 brouillon", n8],
    ["N9 brouillon protégé", n9],
    ["N10 transaction abandonnée", n10],
    ["N11 liste à transférer et rechargement", n11],
    ["N12 liste à transférer et deux onglets", n12],
    ["N13 bandeau recouvert", n13],
    ["N14 « C'est fait » demande confirmation", n14],
    ["N15 Chrome tué juste après le refus", n15],
    ["N16 stockage plein puis rechargement", n16],
    ["N17 la saisie qui n'existe qu'à l'écran", n17],
    ["N18 Chrome tué devant un proposé", n18],
    ["N19 nom libre dans le dossier, refus gardé", n19],
    ["P5 file illisible", p5],
    ["P10 refus reçu", p10]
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
    let nonJuges = 0;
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
            // Un cas qui rend un motif n'a rien jugé : il ne s'affiche pas « ok ».
            const motif = await cas(scenario);
            if (motif) {
                nonJuges += 1;
                console.log("non jugé - " + nom + " : " + motif);
            } else {
                console.log("ok - " + nom + duree());
            }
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
              + (echecs.length ? " : " + echecs.join(" ; ") : "")
              + (nonJuges ? ", " + nonJuges + " non jugé ici" : "") + ".");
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
