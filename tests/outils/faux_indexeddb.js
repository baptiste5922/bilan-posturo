/*
 * IndexedDB en mémoire, au strict nécessaire pour les réglages et la file
 * d'attente, partagé par les suites Node : une seule simulation, pour qu'elle
 * ne diverge pas d'une suite à l'autre.
 *
 * Comme dans un navigateur, la requête réussit AVANT que la transaction soit
 * acquise : `oncomplete` vient après `onsuccess`, et un abandon peut encore
 * survenir entre les deux (quota, disque), qui défait l'écriture. Un double qui
 * ne signalerait que le succès de la requête rendrait vert un produit qui
 * annonce un dépôt avant qu'il soit acquis.
 *
 * Comme dans un navigateur, une transaction à qui rien n'est demandé tout de
 * suite est inactive ensuite. Un écart reste : une lecture voit ici une écriture
 * demandée avant elle mais pas encore acquise, qu'IndexedDB ne montrerait pas.
 *
 *   _pannes[operation] = "requete" | "commit"   échec de la requête, ou abandon
 *                                               après son succès
 *   _retenir(operation)                         rend une promesse pour retarder
 *                                               la réponse ; ce qu'une lecture a
 *                                               vu reste ce qu'elle a vu
 *   _transactions                               mode et options demandés
 */

function faireIndexedDB() {
    const magasins = {};              // nom -> Map(cle -> valeur)
    const sequences = {};
    let versionBase = 0;

    const fabrique = {
        _magasins: magasins,
        _pannes: {},
        _retenir: null,
        _transactions: [],
        open(nom, version) {
            const requete = {
                result: {
                    objectStoreNames: { contains: (n) => n in magasins },
                    createObjectStore(n) { magasins[n] = new Map(); return {}; },
                    transaction: (magasin, mode, options) => transaction(mode, options)
                }
            };
            setTimeout(() => {
                if (version > versionBase) { versionBase = version; requete.onupgradeneeded(); }
                requete.onsuccess();
            }, 0);
            return requete;
        }
    };

    const echec = (operation) => new Error("panne injectée : " + operation);

    function transaction(mode, options) {
        const courante = { error: null };
        fabrique._transactions.push({ mode: mode, options: options });
        let active = true;
        setTimeout(() => { active = false; }, 0);

        // `ecrire` applique tout de suite et rend de quoi défaire : une écriture
        // abandonnée ne laisse rien. `lire` est joué tout de suite aussi : une
        // lecture voit les écritures demandées avant elle, jamais les suivantes,
        // comme deux transactions qui se suivent sur le même magasin.
        const demander = (operation, lire, ecrire) => {
            if (!active) throw new Error("TransactionInactiveError : " + operation);
            const requete = { result: undefined, error: null };
            const panne = fabrique._pannes[operation];
            const retenue = fabrique._retenir && fabrique._retenir(operation);
            const defaire = panne !== "requete" && ecrire ? ecrire() : null;
            const resultat = lire ? lire() : undefined;
            setTimeout(() => {
                const repondre = () => {
                    if (panne === "requete") {
                        requete.error = courante.error = echec(operation);
                        if (requete.onerror) requete.onerror();
                        if (courante.onerror) courante.onerror();
                        if (courante.onabort) courante.onabort();
                        return;
                    }
                    requete.result = resultat;
                    if (requete.onsuccess) requete.onsuccess();
                    setTimeout(() => {
                        if (panne === "commit") {
                            // Un abandon au commit n'émet que `abort` : ni la requête,
                            // déjà réussie, ni `error` sur la transaction.
                            if (defaire) defaire();
                            courante.error = echec(operation);
                            if (courante.onabort) courante.onabort();
                            return;
                        }
                        if (courante.oncomplete) courante.oncomplete();
                    }, 0);
                };
                if (retenue) retenue.then(() => setTimeout(repondre, 0));
                else repondre();
            }, 0);
            return requete;
        };

        /** Remet la clé dans l'état où elle était. */
        const sauver = (nom, cle) => {
            const magasin = magasins[nom];
            const presente = magasin.has(cle);
            const ancienne = magasin.get(cle);
            return () => {
                if (presente) magasin.set(cle, ancienne);
                else magasin.delete(cle);
            };
        };

        // L'ordre des clés, comme IndexedDB, et non celui des insertions.
        const valeurs = (nom) => [...magasins[nom].entries()]
            .sort((a, b) => (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0))
            .map((paire) => paire[1]);

        courante.objectStore = (nom) => ({
            add(valeur) {
                sequences[nom] = (sequences[nom] || 0) + 1;
                const id = sequences[nom];
                return demander("add", () => id, () => {
                    const defaire = sauver(nom, id);
                    magasins[nom].set(id, Object.assign({ id }, valeur));
                    return defaire;
                });
            },
            put(valeur, cle) {
                return demander("put", null, () => {
                    const defaire = sauver(nom, cle);
                    magasins[nom].set(cle, valeur);
                    return defaire;
                });
            },
            get(cle) { return demander("get", () => magasins[nom].get(cle)); },
            getAll() { return demander("getAll", () => valeurs(nom)); },
            delete(cle) {
                return demander("delete", null, () => {
                    const defaire = sauver(nom, cle);
                    magasins[nom].delete(cle);
                    return defaire;
                });
            }
        });
        return courante;
    }

    return fabrique;
}

module.exports = { faireIndexedDB };
