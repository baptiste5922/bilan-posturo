/*
 * Un relais TCP entre Chrome et le serveur du bac (C7-T3a).
 *
 * Chrome ne parle qu'à lui : son port ne change pas, donc l'origine non plus,
 * et avec elle IndexedDB et localStorage, même quand le serveur redémarre. Il
 * ne déchiffre rien : il compte les octets et coupe.
 *
 * Le serveur répond en HTTP/1.0, donc une requête par connexion ; seul un dépôt
 * dépasse le seuil en montant, ce qui suffit à le reconnaître sans le lire.
 *
 *   passe  tout est relayé ;
 *   coupe  la connexion est fermée après le seuil, au milieu de l'envoi ;
 *   muet   tout est transmis au serveur, sa réponse est retenue, et la
 *          connexion est fermée une fois que `ecrit()` dit le PDF sur le disque.
 */

const net = require("net");

const SEUIL = 64 * 1024;

function creerRelais(portServeur) {
    const prises = new Set();
    const etat = { mode: "passe", ecrit: null, coupes: 0, retenues: 0 };

    const relais = net.createServer((client) => {
        const amont = net.connect(portServeur, "127.0.0.1");
        let montants = 0;
        let muet = false;
        let guet = null;
        const tout = () => { client.destroy(); amont.destroy(); };

        [client, amont].forEach((prise) => {
            prises.add(prise);
            prise.on("close", () => prises.delete(prise));
            prise.on("error", tout);
        });
        client.on("close", () => { clearInterval(guet); amont.end(); });
        amont.on("close", () => { if (!muet) client.end(); });

        client.on("data", (morceau) => {
            montants += morceau.length;
            if (montants > SEUIL && etat.mode === "coupe") {
                etat.coupes += 1;
                // Exactement le seuil, quelle que soit la taille des blocs reçus :
                // le serveur a les en-têtes et le début du corps. Puis `end` et non
                // `destroy` de son côté, pour qu'il voie un corps tronqué suivi
                // d'une fin de connexion, comme quand le réseau tombe.
                client.removeAllListeners("data");
                amont.end(morceau.subarray(0, morceau.length - (montants - SEUIL)));
                client.destroy();
                return;
            }
            if (montants > SEUIL && etat.mode === "muet" && !muet) {
                muet = true;
                etat.retenues += 1;
                guet = setInterval(() => { if (etat.ecrit()) tout(); }, 20);
            }
            amont.write(morceau);
        });
        amont.on("data", (morceau) => { if (!muet && !client.destroyed) client.write(morceau); });
    });

    return {
        etat: etat,
        ecouter: () => new Promise((ok) => {
            relais.listen(0, "127.0.0.1", () => ok(relais.address().port));
        }),
        passer() { etat.mode = "passe"; etat.ecrit = null; etat.coupes = 0; etat.retenues = 0; },
        couper() { etat.mode = "coupe"; },
        taire(ecrit) { etat.mode = "muet"; etat.ecrit = ecrit; },
        fermer() {
            prises.forEach((prise) => prise.destroy());
            relais.close();
        }
    };
}

module.exports = { creerRelais };
