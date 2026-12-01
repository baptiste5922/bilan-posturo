// Relève les violations de la politique de sécurité de contenu sur un parcours
// complet du formulaire (contrat C6-T1, étapes 7 et 8).
//
//   ESSAI_BASE=https://127.0.0.1:8444 \
//   ESSAI_IDENTIFIANTS=utilisateur:mot-de-passe \
//   ESSAI_BILANS=/chemin/du/bac/bilans \
//   ESSAI_SORTIE=/dossier/de/travail \
//   ESSAI_LARGEUR=1280 \
//   node outils/reference-visuelle/essai-csp.js
//
// Contre un vrai `serveur.py` en HTTPS, dans un bac à sable copié par
// `git ls-files -z` : jamais depuis le dépôt (CLAUDE.md). `ESSAI_SORTIE` doit
// contenir `bilan-reference.json` (le brouillon témoin, que `produire.js`
// relit aussi) et reçoit les PDF que le navigateur télécharge.
//
// Variables facultatives :
//   ESSAI_PAGES      pages jouées, séparées par des virgules
//                    (défaut : index.html,index-v1.html)
//   ESSAI_PORT_CDP   port de débogage de Chrome (défaut 9345)
//   ESSAI_DELAI_PDF  secondes d'attente d'un PDF déposé (défaut 90) ; une
//                    mutation qui doit EMPÊCHER l'export en met une courte
//
// Pourquoi par le protocole de débogage et non par la page (D8) : les
// violations de l'iframe que html2canvas écrit pour cloner le document
// n'atteignent pas un écouteur `securitypolicyviolation` posé sur la page.
// `Log.entryAdded` et `Audits.issueAdded` les voient, iframes comprises. On
// compte DEUX choses, séparément, sur tout le parcours : les entrées de console
// dont le texte contient « Content Security Policy », et les problèmes de code
// `ContentSecurityPolicyIssue`.
//
// Le témoin passe d'abord : une sonde qui ne voit pas la violation qu'on lui
// fabrique ne prouve rien par son silence. S'il n'est pas vu, l'essai s'arrête.
//
// Sortie 0 : témoin vu, aucune violation, un PDF déposé par page. Sinon 1.

const fs = require("fs");
const path = require("path");
const { ouvrirChrome, pause } = require("./cdp.js");

const BASE = process.env.ESSAI_BASE;
const BILANS = process.env.ESSAI_BILANS;
const IDENTIFIANTS = process.env.ESSAI_IDENTIFIANTS;
const SORTIE = process.env.ESSAI_SORTIE;
const LARGEUR = process.env.ESSAI_LARGEUR ? parseInt(process.env.ESSAI_LARGEUR, 10) : 1280;
const PAGES = (process.env.ESSAI_PAGES || "index.html,index-v1.html").split(",");
const PORT_CDP = process.env.ESSAI_PORT_CDP ? parseInt(process.env.ESSAI_PORT_CDP, 10) : 9345;
const DELAI_PDF = process.env.ESSAI_DELAI_PDF ? parseInt(process.env.ESSAI_DELAI_PDF, 10) : 90;

if (!BASE || !BILANS || !IDENTIFIANTS || !SORTIE) {
    console.error("ESSAI_BASE, ESSAI_BILANS, ESSAI_IDENTIFIANTS et ESSAI_SORTIE sont obligatoires "
        + "(voir l'en-tête du fichier).");
    process.exit(2);
}

const CLE_BROUILLON = "bilan-posturo-brouillon";

/** Les PDF présents dans un dossier. */
function pdfDans(dossier) {
    return fs.existsSync(dossier) ? fs.readdirSync(dossier).filter((f) => f.endsWith(".pdf")) : [];
}

/**
 * La sonde : deux compteurs, et le détail de chaque violation vue. `remettre`
 * repart de zéro, pour que chaque phase ait ses propres nombres.
 */
function creerSonde(chrome) {
    const sonde = { journal: [], problemes: [] };
    chrome.ecouter("Log.entryAdded", (params) => {
        const entree = params.entry || {};
        if (typeof entree.text === "string" && entree.text.indexOf("Content Security Policy") !== -1) {
            sonde.journal.push(entree);
        }
    });
    chrome.ecouter("Audits.issueAdded", (params) => {
        const probleme = params.issue || {};
        if (probleme.code === "ContentSecurityPolicyIssue") sonde.problemes.push(probleme);
    });
    sonde.remettre = () => { sonde.journal = []; sonde.problemes = []; };
    sonde.total = () => ({ journal: sonde.journal.length, problemes: sonde.problemes.length });
    return sonde;
}

/** Une ligne lisible par violation : directive, ce qui est bloqué, hachage proposé. */
function decrire(sonde) {
    const lignes = [];
    sonde.problemes.forEach((p) => {
        const d = (p.details || {}).contentSecurityPolicyIssueDetails || {};
        const lieu = d.sourceCodeLocation
            ? " (" + d.sourceCodeLocation.url + ":" + d.sourceCodeLocation.lineNumber + ")" : "";
        lignes.push("    problème : directive « " + d.violatedDirective + " », type "
            + d.contentSecurityPolicyViolationType + ", bloqué « "
            + String(d.blockedURL || "").slice(0, 80) + " »" + lieu);
    });
    sonde.journal.forEach((e) => {
        // Chrome écrit « a hash ('sha256-…') » : c'est CE hachage qui est proposé.
        // Celui que la politique contient déjà figure plus haut dans le texte,
        // dans la directive citée, et n'est pas une proposition.
        const propose = e.text.match(/a hash \('(sha256-[A-Za-z0-9+\/=]+)'\)/);
        lignes.push("    console : " + e.text.replace(/\s+/g, " ").slice(0, 160)
            + (propose ? "  [hachage proposé par Chrome : '" + propose[1] + "']" : ""));
    });
    return lignes;
}

/** Attend, de façon bornée, qu'une expression devienne vraie dans la page. */
async function attendreVrai(chrome, expression, libelle, secondes = 20) {
    for (let i = 0; i < secondes * 4; i += 1) {
        if (await chrome.evaluer(expression)) return;
        await pause(250);
    }
    throw new Error("jamais vrai : " + libelle);
}

async function clicReel(chrome, selecteur) {
    const point = await chrome.evaluer(`(() => {
        const b = document.querySelector(${JSON.stringify(selecteur)});
        if (!b) return null;
        b.scrollIntoView({ block: "center" });
        const r = b.getBoundingClientRect();
        return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
    })()`);
    if (!point) throw new Error("introuvable : " + selecteur);
    await pause(350);
    // Défiler AVANT Input.dispatchMouseEvent : ses coordonnées sont celles de
    // la zone affichée, pas du document. On relit donc le point après défilement.
    const apres = await chrome.evaluer(`(() => {
        const b = document.querySelector(${JSON.stringify(selecteur)});
        const r = b.getBoundingClientRect();
        const x = r.x + r.width / 2, y = r.y + r.height / 2;
        const dessus = document.elementFromPoint(x, y);
        return { x, y, atteint: dessus === b || b.contains(dessus) };
    })()`);
    if (!apres.atteint) throw new Error("le bouton " + selecteur + " est recouvert au point du clic");
    await chrome.cmd("Input.dispatchMouseEvent", {
        type: "mousePressed", x: apres.x, y: apres.y, button: "left", clickCount: 1, pointerType: "mouse"
    });
    await chrome.cmd("Input.dispatchMouseEvent", {
        type: "mouseReleased", x: apres.x, y: apres.y, button: "left", clickCount: 1, pointerType: "mouse"
    });
}

/** Un trait au stylet (souris simulée) sur la première planche. */
async function tracerUnTrait(chrome) {
    const avant = await chrome.evaluer(
        `zonesDessin.reduce((n, z) => n + z.traits.length, 0)`);
    await chrome.evaluer(
        `document.querySelectorAll("canvas.calque-dessin")[0].scrollIntoView({ block: "center" })`);
    await pause(350);
    const z = await chrome.evaluer(`(() => {
        const r = document.querySelectorAll("canvas.calque-dessin")[0].getBoundingClientRect();
        return { x: r.x, y: r.y, w: r.width, h: r.height };
    })()`);
    if (z.y < 0 || z.y + z.h > 900) throw new Error("planche hors de la zone affichée après défilement");
    const depart = { x: z.x + z.w * 0.25, y: z.y + z.h * 0.2 };
    const arrivee = { x: z.x + z.w * 0.75, y: z.y + z.h * 0.7 };
    await chrome.cmd("Input.dispatchMouseEvent", {
        type: "mousePressed", x: depart.x, y: depart.y, button: "left", clickCount: 1, pointerType: "mouse"
    });
    for (let k = 1; k <= 12; k += 1) {
        await chrome.cmd("Input.dispatchMouseEvent", {
            type: "mouseMoved",
            x: depart.x + (arrivee.x - depart.x) * (k / 12),
            y: depart.y + (arrivee.y - depart.y) * (k / 12),
            button: "left", pointerType: "mouse"
        });
        await pause(15);
    }
    await chrome.cmd("Input.dispatchMouseEvent", {
        type: "mouseReleased", x: arrivee.x, y: arrivee.y, button: "left", clickCount: 1, pointerType: "mouse"
    });
    await pause(150);
    const apres = await chrome.evaluer(
        `zonesDessin.reduce((n, z) => n + z.traits.length, 0)`);
    await chrome.evaluer(`window.scrollTo(0, 0)`);
    return { avant, apres };
}

/** Le parcours d'une page. Rend le détail ; ne juge rien. */
async function parcourir(chrome, sonde, page) {
    const rapport = { page, etapes: [], pdfDeposes: 0, pdfTelecharges: 0 };
    const note = (texte) => rapport.etapes.push(texte);
    const brouillon = fs.readFileSync(path.join(SORTIE, "bilan-reference.json"), "utf-8");

    sonde.remettre();

    // 1. Chargement et rendu. Le moteur remplit la coquille de index.html ;
    // la fiche de secours est statique, et ses quatre planches y sont d'emblée.
    await chrome.aller(BASE + "/" + page);
    await attendreVrai(chrome,
        `document.querySelectorAll("canvas.calque-dessin").length === 4`, "quatre planches de dessin");
    note("1. rendu : " + await chrome.evaluer(
        `document.querySelectorAll("#form-bilan input, #form-bilan textarea").length`) + " champs");

    // 2. Restauration, par le vrai bouton.
    await chrome.evaluer(`localStorage.setItem(${JSON.stringify(CLE_BROUILLON)}, ${JSON.stringify(brouillon)})`);
    await chrome.aller(BASE + "/" + page);
    await attendreVrai(chrome, `!!document.getElementById("btn-restaurer")
        && document.querySelectorAll("canvas.calque-dessin").length === 4`, "bouton Restaurer");
    await pause(800);
    await clicReel(chrome, "#btn-restaurer");
    await pause(1500);
    const restaure = await chrome.evaluer(`(() => ({
        nom: (document.getElementById("nom") || {}).value || "",
        traits: zonesDessin.reduce((n, z) => n + z.traits.length, 0)
    }))()`);
    note("2. restauration : nom « " + restaure.nom + " », " + restaure.traits + " traits");
    if (restaure.nom !== "Témoin") throw new Error("la restauration n'a pas rendu le bilan témoin");

    // 3. Un trait au stylet.
    const trait = await tracerUnTrait(chrome);
    note("3. trait : " + trait.avant + " -> " + trait.apres + " traits");
    if (trait.apres <= trait.avant) throw new Error("le trait n'a pas été enregistré");

    // 4. Logo affiché : l'image est chargée, de même origine, et non masquée.
    const logo = await chrome.evaluer(`(() => {
        const i = document.getElementById("logo");
        return { src: i.getAttribute("src"), complet: i.complete, largeur: i.naturalWidth,
                 affiche: i.style.display !== "none" };
    })()`);
    note("4. logo : " + JSON.stringify(logo));
    if (!logo.complet || logo.largeur === 0 || !logo.affiche) throw new Error("le logo n'est pas affiché");

    // 5. Export par le clic réel, puis le PDF dans bilans/ du bac. Le clic réel
    // compte pour la fiche de secours : c'est lui qui passe par l'onclick en ligne.
    const avantBilans = pdfDans(BILANS);
    const avantSortie = pdfDans(SORTIE);
    await clicReel(chrome, "#btn-export");
    for (let i = 0; i < DELAI_PDF; i += 1) {
        await pause(1000);
        if (pdfDans(BILANS).some((f) => avantBilans.indexOf(f) === -1)) break;
    }
    // Le téléchargement de repli suit le dépôt, de quelques instants : on lui
    // laisse le temps d'arriver (un fichier .crdownload n'est pas un .pdf).
    for (let i = 0; i < 10; i += 1) {
        if (pdfDans(SORTIE).some((f) => avantSortie.indexOf(f) === -1)) break;
        await pause(1000);
    }
    await pause(800);
    const nouveaux = pdfDans(BILANS).filter((f) => avantBilans.indexOf(f) === -1);
    rapport.pdfDeposes = nouveaux.length;
    const telecharges = pdfDans(SORTIE).filter((f) => avantSortie.indexOf(f) === -1);
    rapport.pdfTelecharges = telecharges.length;
    // Le nom du bilan est le même d'une page à l'autre : un second téléchargement
    // écraserait le premier, et le décompte du suivant serait faussé.
    telecharges.forEach((f) => fs.renameSync(path.join(SORTIE, f),
        path.join(SORTIE, page.replace(/\.html$/, "") + "-" + f)));
    let signature = "";
    if (nouveaux.length) {
        signature = fs.readFileSync(path.join(BILANS, nouveaux[0])).subarray(0, 5).toString();
    }
    note("5. export : " + nouveaux.length + " PDF déposé dans bilans/ (début « " + signature
        + " »), " + rapport.pdfTelecharges + " téléchargé par le navigateur");

    // 6. GET /etat en HTML : le bloc <style> de la page doit s'appliquer.
    await chrome.aller(BASE + "/etat");
    const etat = await chrome.evaluer(`({ feuilles: document.styleSheets.length,
        regles: document.styleSheets.length ? document.styleSheets[0].cssRules.length : 0 })`);
    note("6. /etat : " + etat.feuilles + " feuille de style, " + etat.regles + " règles");

    rapport.total = sonde.total();
    rapport.detail = decrire(sonde);
    return rapport;
}

(async function () {
    fs.mkdirSync(SORTIE, { recursive: true });
    let chrome;
    let code = 0;
    try {
        chrome = await ouvrirChrome({ port: PORT_CDP, largeur: LARGEUR, dossierTelechargement: SORTIE });
        console.log("navigateur : " + (await chrome.cmd("Browser.getVersion")).product
            + " (" + chrome.navigateur + ")");
        await chrome.cmd("Network.enable");
        await chrome.cmd("Network.setCacheDisabled", { cacheDisabled: true });
        await chrome.cmd("Network.setExtraHTTPHeaders", {
            headers: { Authorization: "Basic " + Buffer.from(IDENTIFIANTS).toString("base64") }
        });
        await chrome.cmd("Security.enable");
        await chrome.cmd("Security.setIgnoreCertificateErrors", { ignore: true });
        await chrome.cmd("Emulation.setDeviceMetricsOverride",
            { width: LARGEUR, height: 900, deviceScaleFactor: 1, mobile: false });
        const sonde = creerSonde(chrome);
        await chrome.cmd("Log.enable");
        await chrome.cmd("Audits.enable");

        // Le témoin, toujours sur index.html (contrat, étape 7) : seule la
        // politique du formulaire borne les styles. La fiche de secours n'en a
        // aucune (D1), donc elle ne verrait rien, et le silence de la sonde
        // sur elle ne prouverait pas qu'elle voit.
        await chrome.aller(BASE + "/index.html");
        await pause(1500);
        const avantTemoin = sonde.total();
        sonde.remettre();
        await chrome.evaluer(`(() => {
            const s = document.createElement("style");
            s.textContent = "p{}";
            document.head.appendChild(s);
        })()`);
        await pause(800);
        const temoin = sonde.problemes.filter((p) => {
            const d = (p.details || {}).contentSecurityPolicyIssueDetails || {};
            return /^style-src/.test(d.violatedDirective || "");
        });
        console.log("chargement de index.html avant le témoin : " + JSON.stringify(avantTemoin));
        console.log("témoin (style inséré par la page) : " + temoin.length
            + " violation style-src vue ; journal " + sonde.journal.length
            + ", problèmes " + sonde.problemes.length);
        if (temoin.length !== 1) {
            console.log("ÉCHEC : la sonde est aveugle, ou la page ne porte pas de politique de style. "
                + "Aucune conclusion tirée du parcours.");
            decrire(sonde).forEach((l) => console.log(l));
            code = 1;
            return;
        }
        decrire(sonde).forEach((l) => console.log(l));

        for (const page of PAGES) {
            console.log("\nparcours de " + page);
            const rapport = await parcourir(chrome, sonde, page);
            rapport.etapes.forEach((e) => console.log("  " + e));
            console.log("  violations : " + rapport.total.journal + " en console, "
                + rapport.total.problemes + " problème(s) CSP");
            rapport.detail.forEach((l) => console.log(l));
            console.log("  PDF déposés : " + rapport.pdfDeposes);
            if (rapport.total.journal !== 0 || rapport.total.problemes !== 0 || rapport.pdfDeposes !== 1) {
                code = 1;
            }
        }
    } catch (erreur) {
        console.error("ÉCHEC :", erreur.message);
        code = 1;
    } finally {
        if (chrome) chrome.fermer();
        console.log("\nsortie : " + code);
        process.exitCode = code;
    }
})();
