"use strict";
// Un export joué dans le Chrome de l'exécuteur (C1-T4b, §10.4 et §10.5) : ouvrir la page,
// saisir un patient fictif, toucher « Générer le PDF », lire le message. Aucune capture, et
// rien du contenu de la page n'est rendu hors le message et le pied de version.
// Node seul (WebSocket intégré), sans dépendance. Usage : node exporter.js <url> <nom>.

const { spawn } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const [url, nom] = process.argv.slice(2);
const dormir = (ms) => new Promise((r) => setTimeout(r, ms));

function navigateur() {
    const candidats = [
        "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
        "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
        "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",
    ];
    const trouve = candidats.find((c) => fs.existsSync(c));
    if (!trouve) throw new Error("ni Chrome ni Edge");
    return trouve;
}

async function principal() {
    const profil = fs.mkdtempSync(path.join(os.tmpdir(), "repetition-"));
    // Aucun drapeau qui tolérerait le certificat : c'est le magasin de Windows qui juge.
    const processus = spawn(navigateur(), [
        "--headless=new", "--remote-debugging-port=0", "--no-first-run",
        `--user-data-dir=${profil}`, "about:blank",
    ], { stdio: "ignore" });
    try {
        const fichier = path.join(profil, "DevToolsActivePort");
        for (let i = 0; i < 150 && !fs.existsSync(fichier); i++) await dormir(200);
        await dormir(500);
        const [port, chemin] = fs.readFileSync(fichier, "utf8").trim().split("\n");
        const ws = new WebSocket(`ws://127.0.0.1:${port}${chemin}`);
        await new Promise((ok, ko) => { ws.onopen = ok; ws.onerror = () => ko(new Error("ws")); });
        let suivant = 0;
        const attentes = new Map();
        let session = null;
        const envoyer = (method, params = {}, sessionId = session) => new Promise((ok, ko) => {
            const id = ++suivant;
            attentes.set(id, { ok, ko });
            ws.send(JSON.stringify({ id, method, params, ...(sessionId ? { sessionId } : {}) }));
        });
        ws.onmessage = ({ data }) => {
            const m = JSON.parse(data);
            if (m.id && attentes.has(m.id)) {
                const a = attentes.get(m.id);
                attentes.delete(m.id);
                if (m.error) a.ko(new Error(m.error.message));
                else a.ok(m.result);
            } else if (m.method === "Fetch.requestPaused") {
                envoyer("Fetch.continueRequest", { requestId: m.params.requestId }).catch(() => {});
            } else if (m.method === "Fetch.authRequired") {
                envoyer("Fetch.continueWithAuth", {
                    requestId: m.params.requestId,
                    authChallengeResponse: {
                        response: "ProvideCredentials",
                        username: process.env.BILAN_UTILISATEUR,
                        password: process.env.BILAN_MOT_DE_PASSE,
                    },
                }).catch(() => {});
            }
        };
        const { targetId } = await envoyer("Target.createTarget", { url: "about:blank" });
        session = (await envoyer("Target.attachToTarget", { targetId, flatten: true })).sessionId;
        await envoyer("Fetch.enable", { handleAuthRequests: true });
        await envoyer("Emulation.setDeviceMetricsOverride",
            { width: 760, height: 1200, deviceScaleFactor: 1, mobile: false });
        await envoyer("Page.enable");
        const navigation = await envoyer("Page.navigate", { url });
        if (navigation.errorText) throw new Error("navigation : " + navigation.errorText);
        const evaluer = async (expression) =>
            (await envoyer("Runtime.evaluate", { expression, returnByValue: true })).result.value;
        const attendre = async (expression, secondes, quoi) => {
            for (let i = 0; i < secondes * 4; i++) {
                if (await evaluer(expression)) return;
                await dormir(250);
            }
            throw new Error("jamais vu : " + quoi);
        };
        await attendre("document.readyState === 'complete' && !!document.getElementById('nom') "
            + "&& !document.getElementById('attente-moteur')", 60, "formulaire rendu");
        await attendre("(document.getElementById('infos_podo') || {}).childElementCount > 0", 60,
            "en-tête du cabinet rempli");
        await dormir(2000);
        await evaluer(`for (const [id, v] of [["nom", ${JSON.stringify(nom)}], ["prenom", "Fictif"]]) {
            const c = document.getElementById(id);
            c.value = v;
            c.dispatchEvent(new Event("input", { bubbles: true }));
        }`);
        await evaluer("document.getElementById('btn-export').click()");
        await attendre("/déposé sur le PC|Dépôt|différé|refus|impossible|pas configurée/i.test("
            + "(document.getElementById('zone-messages') || {}).textContent || '')", 120, "un message");
        await dormir(1500);
        const message = await evaluer("document.getElementById('zone-messages').textContent.trim()");
        const version = await evaluer(
            "(document.body.innerText.match(/Bilan posturo — version [0-9.]+/) || [''])[0]");
        console.log(JSON.stringify({ message, version }));
        await envoyer("Browser.close", {}, null).catch(() => {});
    } finally {
        processus.kill();
        await dormir(1000);
    }
}

principal().then(() => process.exit(0), (e) => {
    console.log(JSON.stringify({ erreur: String(e.message || e) }));
    process.exit(1);
});
