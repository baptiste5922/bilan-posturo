// Pilotage de Chrome par le protocole de débogage, sans aucune dépendance.
// Node 24 expose WebSocket en global : il n'y a rien à installer.
//
// Lance Chrome, ouvre un canal sur l'onglet, et rend un objet avec, entre
// autres, `cmd(methode, params)`, `attendre(evenement)` (une seule fois) et
// `ecouter(evenement, rappel)` (en permanence, rend la fonction qui désabonne).

const { spawn } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";

function pause(ms) {
    return new Promise((r) => setTimeout(r, ms));
}

async function lireJson(url, essais = 40) {
    for (let i = 0; i < essais; i += 1) {
        try {
            const reponse = await fetch(url);
            if (reponse.ok) return await reponse.json();
        } catch (e) { /* Chrome n'écoute pas encore */ }
        await pause(250);
    }
    throw new Error("Chrome n'a pas ouvert son port de débogage : " + url);
}

/** Vrai si l'erreur de `fetch` est un refus de connexion : rien n'écoute sur ce port. */
function estRefusDeConnexion(erreur) {
    const cause = erreur && erreur.cause;
    if (!cause) return false;
    if (cause.code === "ECONNREFUSED") return true;
    return Array.isArray(cause.errors) && cause.errors.length > 0
        && cause.errors.every((e) => e.code === "ECONNREFUSED");
}

/**
 * Un port est libre seulement si la connexion y est refusée. Une réponse HTTP
 * quel qu'en soit le statut, un délai écoulé (3 s) ou toute autre erreur
 * après connexion le disent occupé : un service qui accepte sans répondre
 * tient le port aussi sûrement qu'un autre (D2 de C1-T6b).
 */
async function portEstOccupe(port) {
    try {
        await fetch("http://127.0.0.1:" + port + "/json/version",
                    { signal: AbortSignal.timeout(3000) });
        return true;
    } catch (e) {
        return !estRefusDeConnexion(e);
    }
}

/** Branche le canal de pilotage d'un onglet, à son adresse de débogage. */
async function ouvrirCanal(url) {
    const ws = new WebSocket(url);
    await new Promise((ok, non) => {
        ws.addEventListener("open", ok, { once: true });
        ws.addEventListener("error", () => non(new Error("canal refusé")), { once: true });
    });

    let compteur = 0;
    const attentes = new Map();
    const guetteurs = [];
    // Abonnements permanents (C6-T1) : contrairement aux guetteurs, qui ne
    // servent qu'une fois, ceux-ci voient chaque évènement jusqu'à ce qu'on les
    // retire. Les violations de politique de contenu arrivent en nombre, et
    // l'essai doit toutes les compter.
    const ecouteurs = [];

    ws.addEventListener("message", (message) => {
        const donnees = JSON.parse(message.data);
        if (donnees.id && attentes.has(donnees.id)) {
            const { ok, non } = attentes.get(donnees.id);
            attentes.delete(donnees.id);
            if (donnees.error) non(new Error(donnees.error.message));
            else ok(donnees.result);
            return;
        }
        for (let i = guetteurs.length - 1; i >= 0; i -= 1) {
            if (guetteurs[i].nom === donnees.method) {
                guetteurs[i].ok(donnees.params);
                guetteurs.splice(i, 1);
            }
        }
        // Copie : un rappel peut se désabonner pendant la distribution.
        ecouteurs.slice().forEach((e) => {
            if (e.nom === donnees.method) e.rappel(donnees.params);
        });
    });

    function cmd(methode, params = {}) {
        compteur += 1;
        const id = compteur;
        return new Promise((ok, non) => {
            attentes.set(id, { ok, non });
            ws.send(JSON.stringify({ id, method: methode, params }));
            setTimeout(() => {
                if (attentes.has(id)) {
                    attentes.delete(id);
                    non(new Error("délai dépassé sur " + methode));
                }
            }, 30000);
        });
    }

    function attendre(nom, delai = 20000) {
        return new Promise((ok, non) => {
            guetteurs.push({ nom, ok });
            setTimeout(() => non(new Error("évènement jamais reçu : " + nom)), delai);
        });
    }

    /**
     * S'abonne à un évènement du protocole, pour tous ses passages. Rend la
     * fonction qui désabonne. Les évènements d'un domaine (Log, Audits) ne
     * partent qu'après son `enable`, que l'appelant doit envoyer.
     */
    function ecouter(nom, rappel) {
        const abonnement = { nom, rappel };
        ecouteurs.push(abonnement);
        return () => {
            const rang = ecouteurs.indexOf(abonnement);
            if (rang !== -1) ecouteurs.splice(rang, 1);
        };
    }

    /** Évalue une expression dans la page et rend sa valeur. */
    async function evaluer(expression) {
        const r = await cmd("Runtime.evaluate", {
            expression, returnByValue: true, awaitPromise: true
        });
        if (r.exceptionDetails) {
            throw new Error("erreur dans la page : "
                + (r.exceptionDetails.exception
                    ? r.exceptionDetails.exception.description
                    : r.exceptionDetails.text));
        }
        return r.result.value;
    }

    return { ws, cmd, attendre, ecouter, evaluer };
}

/**
 * Démarre Chrome et rend un canal de pilotage.
 *
 * `largeur`/`hauteur` fixent la fenêtre : le rendu du PDF passe par
 * html2canvas, donc la taille de la zone visible change la mise en page.
 *
 * Facultatifs (C7-T3a) : `chemin` désigne un autre exécutable ; `profil` un
 * dossier de profil fourni, donc réutilisable d'un lancement à l'autre (sans
 * lui, un profil neuf à chaque fois) ; `argumentsChrome` s'ajoute à la ligne
 * de commande ; `auLancement` reçoit le processus dès sa naissance, avant que
 * Chrome ne réponde, pour que l'appelant puisse l'arrêter à coup sûr.
 */
async function ouvrirChrome({ port = 9222, largeur = 1280, hauteur = 900,
                              dossierTelechargement, visible = false,
                              chemin = CHROME, profil: profilFourni,
                              argumentsChrome = [], auLancement } = {}) {
    // Un port qui ne refuse pas la connexion est refusé, jamais réutilisé : un
    // Chrome laissé par un essai précédent tourne à une fenêtre inconnue, et
    // `--window-size` n'a alors aucun effet. C'est ainsi qu'un verdict « au
    // pixel » a donné 6 pages au lieu de 3 (R2 de l'audit de C1-T6). La sonde
    // passe avant tout le reste pour que le refus se joue aussi hors macOS,
    // donc en CI, et sans créer de profil temporaire.
    const occupe = await portEstOccupe(port);
    if (occupe) {
        throw new Error("Le port " + port + " est déjà occupé (un Chrome laissé par "
            + "un essai précédent ?) : cdp.js ne pilote qu'un Chrome qu'il a lancé "
            + "lui-même, à une fenêtre connue. Fermez ce processus (lsof -ti tcp:"
            + port + ") ou choisissez un autre port.");
    }

    if (!fs.existsSync(chemin)) {
        throw new Error(chemin === CHROME
            ? "Google Chrome n'est pas installé dans /Applications."
            : "Chrome introuvable : " + chemin);
    }

    const profil = profilFourni || fs.mkdtempSync(path.join(os.tmpdir(), "profil-chrome-"));
    const arguments_ = [
        "--remote-debugging-port=" + port,
        "--user-data-dir=" + profil,
        "--no-first-run", "--no-default-browser-check",
        "--disable-background-networking", "--disable-sync",
        "--window-size=" + largeur + "," + hauteur,
        ...argumentsChrome,
        "about:blank"
    ];
    if (!visible) arguments_.unshift("--headless=new");

    const processus = spawn(chemin, arguments_, { stdio: "ignore" });
    const sorti = new Promise((ok) => processus.once("exit", ok));
    if (auLancement) auLancement(processus);

    // 240 essais × 250 ms = une minute de patience au premier démarrage.
    const version = await lireJson("http://127.0.0.1:" + port + "/json/version", 240);
    const onglets = await lireJson("http://127.0.0.1:" + port + "/json/list");
    const page = onglets.find((o) => o.type === "page");
    if (!page) throw new Error("aucun onglet trouvé");

    const canal = await ouvrirCanal(page.webSocketDebuggerUrl);
    const { ws, cmd, attendre, ecouter, evaluer } = canal;

    await cmd("Page.enable");
    await cmd("Runtime.enable");
    if (dossierTelechargement) {
        fs.mkdirSync(dossierTelechargement, { recursive: true });
        await cmd("Browser.setDownloadBehavior", {
            behavior: "allow", downloadPath: dossierTelechargement, eventsEnabled: true
        });
    }

    async function aller(url) {
        const chargement = attendre("Page.loadEventFired");
        await cmd("Page.navigate", { url });
        await chargement;
        await pause(400);   // laisse les scripts de démarrage s'exécuter
    }

    function fermer() {
        try { ws.close(); } catch (e) {}
        try { processus.kill(); } catch (e) {}
    }

    /**
     * Ferme Chrome comme la personne le ferait : `Browser.close` laisse au
     * profil le temps d'être écrit, ce qu'un processus tué ne garantit pas.
     * Ne rend la main qu'une fois le processus sorti.
     */
    async function fermerProprement(delai = 15000) {
        if (processus.exitCode !== null || processus.signalCode !== null) return;
        // Le canal peut tomber avant la réponse : seule la sortie compte.
        cmd("Browser.close").catch(() => {});
        let minuterie;
        const aTemps = await Promise.race([
            sorti.then(() => true),
            new Promise((ok) => { minuterie = setTimeout(() => ok(false), delai); })
        ]);
        clearTimeout(minuterie);
        fermer();
        if (!aTemps) throw new Error("Chrome ne s'est pas fermé en " + delai + " ms");
    }

    /** Ouvre un second onglet du même profil et rend son canal. */
    async function ouvrirOnglet() {
        const { targetId } = await cmd("Target.createTarget", { url: "about:blank" });
        const onglet = await ouvrirCanal(
            "ws://127.0.0.1:" + port + "/devtools/page/" + targetId);
        await onglet.cmd("Page.enable");
        await onglet.cmd("Runtime.enable");
        return onglet;
    }

    return { cmd, attendre, ecouter, evaluer, aller, fermer, fermerProprement,
             ouvrirOnglet, pause, navigateur: version["User-Agent"], profil };
}

module.exports = { ouvrirChrome, portEstOccupe, pause };
