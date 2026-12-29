/*
 * Tests du moteur de rendu (C7-T2) : pour chacun des neuf types du vocabulaire,
 * le DOM exact que `formulaire/moteur/rendu.js` produit ; pour chacune des vingt-deux
 * règles de la section 7 de `docs/schema-formulaire.md` et chaque refus « sécurité
 * du moteur », un cas de refus qui ne laisse **aucun** nœud dans le conteneur.
 *
 * Ce que cette suite ne refait pas : la comparaison du rendu du pilote à
 * l'instantané et à la V1 (`test_grille.js`, `test_comparaison_dom.js`), le
 * détail de la grille (`test_grille.js`), le filet de `demarrerMoteur()`
 * (`test_demarrage_moteur.js`).
 *
 * L'arbre attendu de chaque type est écrit ICI, en littéral, d'après les formes
 * canoniques de l'en-tête de `rendu.js` et les exemples de la section 5.4 de la
 * spécification — jamais copié d'une sortie du moteur : c'est l'objet du test,
 * comme l'ancre `grille-1__ligne-2__colonne-4` de `test_grille.js`. Tout le
 * reste (liste des types, des règles, des dispositions, des refus de sécurité,
 * nombre d'appels de construction) est DÉRIVÉ du code ou de la spécification,
 * par les gardes du groupe A : un type, une règle ou un refus qui apparaît sans
 * son cas fait rougir la suite en le nommant.
 *
 * Le double DOM `tests/outils/dom-minimal.js` n'expose pas `childNodes`, que
 * `separer()` interroge : sous test, elle ne faisait jamais rien, et aucune
 * suite ne voyait les espaces entre un libellé et son contrôle. L'accesseur est
 * ajouté ICI, localement, sans toucher au double (qui sérialise l'instantané du
 * pilote) : voir `creerDocumentTest()`.
 *
 *     node tests/test_moteur.js
 */

const fs = require("fs"), vm = require("vm"), assert = require("assert");
const path = require("path");
const dom = require("./outils/dom-minimal.js");

const RACINE = path.join(__dirname, "..");
const CHEMIN_MOTEUR = path.join(RACINE, "formulaire", "moteur", "rendu.js");
const CHEMIN_SPEC = path.join(RACINE, "docs", "schema-formulaire.md");
const CHEMIN_SCHEMA_PROD = path.join(RACINE, "formulaire", "schema.json");

function lireNormalise(chemin) {
    return fs.readFileSync(chemin, "utf-8").replace(/\r\n/g, "\n");
}

function cloner(valeur) {
    return JSON.parse(JSON.stringify(valeur));
}

/* ================================== Moteur ================================= */

const sourceMoteur = lireNormalise(CHEMIN_MOTEUR);
const specTexte = lireNormalise(CHEMIN_SPEC);

const contexte = {
    console: { warn() {}, error() {}, log() {} }
};
vm.createContext(contexte);
contexte.document = Object.assign(dom.creerDocument(), { addEventListener() {} });
vm.runInContext(sourceMoteur, contexte, { filename: "rendu.js" });
const validerSchema = contexte.validerSchema;
const rendre = contexte.rendre;

/** Une constante du moteur, lue dans son contexte (comme `VERSIONS_CONNUES`). */
function constanteDuMoteur(nom) {
    return vm.runInContext(nom, contexte);
}

/**
 * Un document de test : celui de `dom-minimal.js`, dont chaque élément reçoit
 * un accesseur `childNodes` en lecture (ses `enfants`). `surveillant(nom)` est
 * appelé avant chaque création de nœud ; il peut lever, pour simuler une
 * panne de construction.
 */
function creerDocumentTest(surveillant) {
    const base = dom.creerDocument(true);
    function surveille(nom, fonction) {
        return function () {
            if (surveillant) surveillant(nom);
            return fonction.apply(null, arguments);
        };
    }
    return {
        createElement: surveille("createElement", function (balise) {
            const noeud = base.createElement(balise);
            Object.defineProperty(noeud, "childNodes", {
                get() { return noeud.enfants; }
            });
            return noeud;
        }),
        createTextNode: surveille("createTextNode", base.createTextNode),
        createDocumentFragment: surveille("createDocumentFragment", base.createDocumentFragment)
    };
}

/** Un conteneur qui porte déjà UN nœud témoin : un refus doit le laisser seul. */
function conteneurAvecTemoin() {
    const doc = creerDocumentTest();
    const conteneur = doc.createElement("main");
    const temoin = doc.createElement("div");
    temoin.setAttribute("id", "temoin");
    conteneur.appendChild(temoin);
    return { doc, conteneur, temoin };
}

function exigerConteneurIntact(conteneur, temoin, cadre) {
    assert.strictEqual(conteneur.enfants.length, 1,
        cadre + " : le conteneur porte " + conteneur.enfants.length + " nœud(s) au lieu du seul témoin");
    assert.strictEqual(conteneur.enfants[0], temoin,
        cadre + " : le nœud du conteneur n'est plus le témoin");
}

/** Joue `rendre()` sur un schéma qui doit réussir et rend le conteneur. */
function rendreSchema(schema, cadre) {
    assert.deepStrictEqual(Array.from(validerSchema(schema)), [], cadre + " : le schéma doit être valide");
    const { doc, conteneur, temoin } = conteneurAvecTemoin();
    const resultat = rendre(schema, doc, conteneur);
    assert.strictEqual(resultat.ok, true, cadre + " : rendre() doit réussir : " + JSON.stringify(resultat.erreurs));
    assert.strictEqual(conteneur.enfants[0], temoin, cadre + " : le témoin a bougé");
    exigerIdsUniquesDansLeDom(conteneur, cadre);
    return conteneur;
}

/**
 * Garde de propriété (C1-T7, A3) : un schéma accepté ne donne jamais deux
 * éléments de même `id`. Compté dans l'ARBRE RENDU, pas dans le schéma : c'est
 * ce que le navigateur voit, et ce que `cleChamp()` transforme en clé de
 * brouillon. Appelée par `rendreSchema()`, donc pour chaque schéma accepté.
 */
function idsDuDom(noeud, vus) {
    if (noeud._attributs && noeud._attributs.has("id")) {
        const id = noeud._attributs.get("id");
        vus.set(id, (vus.get(id) || 0) + 1);
    }
    (noeud.enfants || []).forEach(function (enfant) { idsDuDom(enfant, vus); });
    return vus;
}
function exigerIdsUniquesDansLeDom(conteneur, cadre) {
    const vus = idsDuDom(conteneur, new Map());
    const doubles = [...vus.entries()].filter(function (e) { return e[1] > 1; }).map(function (e) { return e[0] + " ×" + e[1]; });
    assert.deepStrictEqual(doubles, [], cadre + " : id en double dans le DOM rendu");
}

/** L'arbre rendu, sans le témoin : la liste sérialisée des blocs. */
function blocsRendus(conteneur) {
    return dom.serialiser(conteneur).enfants.slice(1);
}

/**
 * Un refus complet : un message de `validerSchema` (ou, au niveau « rendu »,
 * de `rendre()` seul : le schéma est alors valide) contient TOUS les motifs ;
 * `rendre()` ne lève pas, rend `ok: false` ; le conteneur n'a pas bougé.
 */
function exigerRefus(schema, motifs, cadre, niveau) {
    const messagesValidation = Array.from(validerSchema(schema));
    const { doc, conteneur, temoin } = conteneurAvecTemoin();
    let resultat;
    try {
        resultat = rendre(schema, doc, conteneur);
    } catch (erreur) {
        assert.fail(cadre + " : rendre() a levé « " + erreur.message + " » au lieu de refuser");
    }
    assert.strictEqual(resultat.ok, false, cadre + " : rendre() devait refuser");
    let messages = messagesValidation;
    if (niveau === "rendu") {
        assert.deepStrictEqual(messagesValidation, [],
            cadre + " : validerSchema() devait laisser passer, le refus vient de rendre()");
        messages = Array.from(resultat.erreurs);
    }
    assert.ok(messages.some(function (m) {
        return motifs.every(function (f) { return m.indexOf(f) !== -1; });
    }), cadre + " : un refus nommant " + motifs.join(" + ") + " était attendu, trouvé : " + JSON.stringify(messages));
    exigerConteneurIntact(conteneur, temoin, cadre);
}

/* ============================== Outils d'inspection ============================ */

function elementsDe(noeud, predicat, accumule) {
    accumule = accumule || [];
    if (noeud.genre === "texte") return accumule;
    if (predicat(noeud)) accumule.push(noeud);
    (noeud.enfants || []).forEach(function (e) { elementsDe(e, predicat, accumule); });
    return accumule;
}

function porteAttributs(noeud, attributs) {
    return Object.keys(attributs).every(function (nom) {
        return noeud.getAttribute(nom) === attributs[nom];
    });
}

/** Chaque ligne de `signature` doit se trouver une et une seule fois dans l'arbre. */
function exigerSignature(conteneur, signature, cadre) {
    signature.forEach(function (ligne) {
        const trouves = elementsDe(conteneur, function (n) {
            return n.balise === ligne.balise && porteAttributs(n, ligne.attributs);
        });
        assert.strictEqual(trouves.length, 1,
            cadre + " : " + trouves.length + " élément(s) « " + ligne.balise + " " + JSON.stringify(ligne.attributs)
            + " » au lieu d'un seul");
    });
}

/* Constructeurs de l'arbre attendu (forme de `dom.serialiser`, rien de plus). */
function elt(balise, attributs, enfants) {
    return { balise: balise, attributs: attributs || {}, enfants: enfants || [] };
}
function txt(valeur) {
    return { texte: valeur };
}

/* ================================== Cadre =================================== */

let nbCas = 0;
const echecs = [];
function cas(nom, fn) {
    nbCas += 1;
    try {
        fn();
        console.log("ok - " + nom);
    } catch (erreur) {
        echecs.push(nom);
        console.log("ECHEC - " + nom + "\n    " + String(erreur.message).split("\n").join("\n    "));
    }
}

function difference(a, b) {
    return a.filter(function (x) { return b.indexOf(x) === -1; });
}

function exigerEnsemblesEgaux(nomA, a, nomB, b) {
    const sansB = difference(a, b), sansA = difference(b, a);
    assert.ok(sansB.length === 0 && sansA.length === 0,
        "différence entre " + nomA + " et " + nomB + " : dans " + nomA + " seulement : ["
        + sansB.join(", ") + "] ; dans " + nomB + " seulement : [" + sansA.join(", ") + "]");
}

/* ============================ Les neuf fiches de type =========================== */

const BLOC = "bloc-essai";
const LIBELLE = "Pédieux à l'écoute <i>x</i> :";
const ALT = "Vue de dos";

const OPTIONS_RADIO = [
    { cle: "cote-g", valeur: "gauche", libelle: "Gauche" },
    { cle: "cote-d", valeur: "droite", libelle: "Droite" }
];
const LIGNES_TABLEAU = [
    {
        nom: "Positif", cle: "test-positif",
        colonnes: [{ valeur: "G", libelle: "Gauche (G)" }, { valeur: "D", libelle: "Droite (D)" }]
    },
    {
        nom: "Plus court", cle: "membre-court",
        colonnes: [{ valeur: "G", libelle: "Gauche (G)" }, { valeur: "D", libelle: "Droite (D)" }]
    }
];

/**
 * Une fiche par type : le champ minimal, l'arbre attendu (littéral), la
 * signature de son contrôle (réutilisée par le groupe D, indépendante de la
 * table de compatibilité du moteur) et ce que la spécification (§5.3 et §7)
 * dit de ses attributs : `defaut`, `indication`, `apparence` (et lesquelles),
 * `cle` et `libelle` obligatoires ; `refus` donne, pour chaque attribut fautif,
 * le numéro de la règle qui le refuse (sur `grille`, les règles 17 et 19).
 * Les classes sont écrites triées, comme les sérialise `dom-minimal.js`.
 */
const FICHES = {
    "texte": {
        version: 1,
        champ: { type: "texte", cle: "champ-texte", libelle: LIBELLE },
        attendu: elt("div", { class: "bloc", id: BLOC }, [
            elt("label", { class: "titre_section", for: "champ-texte" }, [txt(LIBELLE)]),
            txt(" "),
            elt("input", { id: "champ-texte", type: "text" }),
            elt("br")
        ]),
        signature: [
            { balise: "input", attributs: { type: "text", id: "champ-texte" } },
            { balise: "label", attributs: { for: "champ-texte" } }
        ],
        admet: { defaut: true, indication: true, apparences: [] },
        cleObligatoire: true, libelleObligatoire: true,
        refus: { defaut: 11, indication: 11, apparence: 13, cle: 8, libelle: 12 }
    },
    "zone-texte": {
        version: 1,
        champ: { type: "zone-texte", cle: "champ-zone", libelle: LIBELLE },
        attendu: elt("div", { class: "bloc", id: BLOC }, [
            elt("label", { class: "titre_section", for: "champ-zone" }, [txt(LIBELLE)]),
            txt(" "),
            elt("textarea", { class: "input-auto-grow", id: "champ-zone" }),
            elt("br")
        ]),
        signature: [
            { balise: "textarea", attributs: { id: "champ-zone" } },
            { balise: "label", attributs: { for: "champ-zone" } }
        ],
        admet: { defaut: true, indication: true, apparences: [] },
        cleObligatoire: true, libelleObligatoire: true,
        refus: { defaut: 11, indication: 11, apparence: 13, cle: 8, libelle: 12 }
    },
    "date": {
        version: 1,
        champ: { type: "date", cle: "champ-date", libelle: LIBELLE },
        attendu: elt("div", { class: "bloc", id: BLOC }, [
            elt("label", { class: "titre_section", for: "champ-date" }, [txt(LIBELLE)]),
            txt(" "),
            elt("input", { id: "champ-date", type: "date" }),
            elt("br")
        ]),
        signature: [
            { balise: "input", attributs: { type: "date", id: "champ-date" } },
            { balise: "label", attributs: { for: "champ-date" } }
        ],
        admet: { defaut: true, indication: false, apparences: [] },
        cleObligatoire: true, libelleObligatoire: true,
        refus: { defaut: 11, indication: 11, apparence: 13, cle: 8, libelle: 12 }
    },
    "case": {
        version: 1,
        champ: { type: "case", cle: "champ-case", libelle: LIBELLE },
        attendu: elt("div", { class: "bloc", id: BLOC }, [
            elt("label", { class: "checkbox-label" }, [
                elt("input", { id: "champ-case", type: "checkbox" }),
                elt("span", { class: "custom-checkbox" }),
                txt(" " + LIBELLE)
            ]),
            elt("br")
        ]),
        signature: [
            { balise: "input", attributs: { type: "checkbox", id: "champ-case" } }
        ],
        admet: { defaut: true, indication: false, apparences: ["titre_avant"] },
        cleObligatoire: true, libelleObligatoire: true,
        refus: { defaut: 11, indication: 11, apparence: 13, cle: 8, libelle: 12 }
    },
    "radio": {
        version: 1,
        champ: { type: "radio", libelle: "Côté préféré", valeurs: OPTIONS_RADIO },
        attendu: elt("div", { class: "bloc", id: BLOC }, [
            elt("div", { class: "radio-group" }, [
                elt("label", { class: "radio-label" }, [
                    elt("input", { id: "cote-g", name: "groupe-cote-g", type: "radio", value: "gauche" }),
                    elt("span", { class: "custom-radio" }),
                    txt(" Gauche")
                ]),
                elt("label", { class: "radio-label" }, [
                    elt("input", { id: "cote-d", name: "groupe-cote-g", type: "radio", value: "droite" }),
                    elt("span", { class: "custom-radio" }),
                    txt(" Droite")
                ])
            ])
        ]),
        signature: [
            { balise: "input", attributs: { type: "radio", id: "cote-g", name: "groupe-cote-g", value: "gauche" } },
            { balise: "input", attributs: { type: "radio", id: "cote-d", name: "groupe-cote-g", value: "droite" } }
        ],
        admet: { defaut: false, indication: false, apparences: [] },
        cleObligatoire: false, libelleObligatoire: false,
        refus: { defaut: 11, indication: 11, apparence: 13, cle: 8, libelle: 12 }
    },
    "tableau": {
        version: 1,
        champ: {
            type: "tableau", libelle: "Épreuve de rotation :",
            entetes: ["Gauche (G)", "Droite (D)"], lignes: LIGNES_TABLEAU
        },
        // Les boutons radio d'un tableau n'ont JAMAIS d'id (règle 10, D2) :
        // l'arbre littéral n'en porte aucun, et `deepStrictEqual` le garde.
        attendu: elt("table", { class: "bloc", id: BLOC }, [
            elt("thead", {}, [
                elt("tr", {}, [
                    elt("th", { class: "titre_section" }, [txt("Épreuve de rotation :")]),
                    elt("th", {}, [txt("Gauche (G)")]),
                    elt("th", {}, [txt("Droite (D)")])
                ])
            ]),
            elt("tbody", {}, [
                elt("tr", {}, [
                    elt("td", {}, [txt("Positif")]),
                    elt("td", {}, [elt("input", { name: "test-positif", type: "radio", value: "G" })]),
                    elt("td", {}, [elt("input", { name: "test-positif", type: "radio", value: "D" })])
                ]),
                elt("tr", {}, [
                    elt("td", {}, [txt("Plus court")]),
                    elt("td", {}, [elt("input", { name: "membre-court", type: "radio", value: "G" })]),
                    elt("td", {}, [elt("input", { name: "membre-court", type: "radio", value: "D" })])
                ])
            ])
        ]),
        signature: [
            { balise: "table", attributs: { id: BLOC } }
        ],
        admet: { defaut: false, indication: false, apparences: [] },
        cleObligatoire: false, libelleObligatoire: true,
        refus: { defaut: 11, indication: 11, apparence: 13, cle: 8, libelle: 12 }
    },
    "image-annotable": {
        version: 1,
        champ: {
            type: "image-annotable", cle: "champ-image", libelle: "Squelette de dos",
            fichier: "images/essai.png", texte_alternatif: ALT
        },
        attendu: elt("div", { class: "bloc", id: BLOC }, [
            elt("img", { alt: ALT, class: "dessinable squelette", id: "champ-image", src: "images/essai.png" })
        ]),
        signature: [
            { balise: "img", attributs: { id: "champ-image", src: "images/essai.png", alt: ALT } }
        ],
        admet: { defaut: false, indication: false, apparences: ["squelette", "encadree"] },
        cleObligatoire: true, libelleObligatoire: true,
        refus: { defaut: 11, indication: 11, apparence: 13, cle: 8, libelle: 12 }
    },
    "grille": {
        version: 2,
        champ: {
            type: "grille", cle: "grille-essai", libelle: "Grille d'essai :",
            colonnes: [
                { cle: "coche", libelle: "Coché", nature: "case" },
                { cle: "court", libelle: "Court", nature: "texte-court" }
            ],
            lignes: [{ cle: "ligne-un", libelle: "Ligne un" }]
        },
        attendu: elt("table", { class: "bloc grille", id: BLOC }, [
            elt("thead", {}, [
                elt("tr", {}, [
                    elt("th", { class: "titre_section" }, [txt("Grille d'essai :")]),
                    elt("th", {}, [txt("Coché")]),
                    elt("th", {}, [txt("Court")])
                ])
            ]),
            elt("tbody", {}, [
                elt("tr", {}, [
                    elt("td", {}, [txt("Ligne un")]),
                    elt("td", {}, [elt("input", { id: "grille-essai__ligne-un__coche", type: "checkbox" })]),
                    elt("td", {}, [elt("input", {
                        autocomplete: "off", class: "grille-texte", id: "grille-essai__ligne-un__court",
                        maxlength: "8", type: "text"
                    })])
                ])
            ])
        ]),
        signature: [
            { balise: "table", attributs: { id: BLOC } }
        ],
        admet: { defaut: false, indication: false, apparences: [] },
        cleObligatoire: true, libelleObligatoire: true,
        refus: { defaut: 19, indication: 19, apparence: 19, cle: 17, libelle: 17 }
    },
    "liste": {
        version: 3,
        champ: {
            type: "liste", cle: "champ-liste", libelle: LIBELLE,
            valeurs: [{ valeur: "un", libelle: "Premier <b>choix</b>" }, { valeur: "deux", libelle: "Second choix" }]
        },
        // L'option vide vient toujours en tête : rien n'est présélectionné (D4).
        attendu: elt("div", { class: "bloc", id: BLOC }, [
            elt("label", { class: "titre_section", for: "champ-liste" }, [txt(LIBELLE)]),
            txt(" "),
            elt("select", { id: "champ-liste" }, [
                elt("option", { value: "" }, [txt("")]),
                elt("option", { value: "un" }, [txt("Premier <b>choix</b>")]),
                elt("option", { value: "deux" }, [txt("Second choix")])
            ]),
            elt("br")
        ]),
        signature: [
            { balise: "select", attributs: { id: "champ-liste" } },
            { balise: "label", attributs: { for: "champ-liste" } },
            { balise: "option", attributs: { value: "" } }
        ],
        admet: { defaut: false, indication: true, apparences: [] },
        cleObligatoire: true, libelleObligatoire: true,
        refus: { defaut: 11, indication: 11, apparence: 13, cle: 8, libelle: 12 }
    }
};

const TYPES_DES_FICHES = Object.keys(FICHES);

/** Un schéma d'un seul bloc portant le champ de la fiche, modifiable avant usage. */
function schemaDeFiche(type, modifier) {
    const fiche = FICHES[type];
    const champ = cloner(fiche.champ);
    const bloc = { cle: BLOC, champs: [champ] };
    const schema = { version_schema: fiche.version, blocs: [bloc] };
    if (modifier) modifier(champ, bloc, schema);
    return schema;
}

/* ================== Les cas de refus, déclarés une fois pour toutes ================= */

/** Un bloc valide d'un champ texte, brique des schémas de refus. */
function blocTexte(cle, cleChamp) {
    return { cle: cle, champs: [{ type: "texte", cle: cleChamp || (cle + "-champ"), libelle: "T :" }] };
}
function schemaV1(blocs) {
    return { version_schema: 1, blocs: blocs };
}
function champRadio(cleA, cleB) {
    return {
        type: "radio", libelle: "R",
        valeurs: [{ cle: cleA, valeur: "a", libelle: "A" }, { cle: cleB, valeur: "b", libelle: "B" }]
    };
}
function champTableau(modifier) {
    const champ = {
        type: "tableau", libelle: "T",
        entetes: ["A", "B"],
        lignes: [{ cle: "ligne-t", nom: "N", colonnes: [{ valeur: "a", libelle: "A" }, { valeur: "b", libelle: "B" }] }]
    };
    if (modifier) modifier(champ);
    return champ;
}
function champImage(modifier) {
    const champ = {
        type: "image-annotable", cle: "image-r", libelle: "I",
        fichier: "images/essai.png", texte_alternatif: "essai"
    };
    if (modifier) modifier(champ);
    return champ;
}

/** `n` entrées de liste valides et distinctes. */
function nEntrees(n) {
    return Array.from({ length: n }, function (_, i) { return { valeur: "v" + i, libelle: "L" + i }; });
}

/** Un cas : le schéma doit être refusé, par la règle `numero`, en nommant `fragments`. */
function casRegle(numero, nom, schema, fragments) {
    return {
        nom: nom,
        executer: function () {
            exigerRefus(schema, ["règle " + numero + " :"].concat(fragments || []), "règle " + numero + " (" + nom + ")");
        }
    };
}

// Chaque numéro de la section 7 de la spécification doit figurer ici avec au
// moins un cas (garde A2). Les règles 11, 12, 13 et 19 sont éprouvées en croix
// sur les neuf fiches, plus bas : leurs listes sont complétées avant la garde.
const CAS_REGLES = {
    1: [
        casRegle(1, "racine qui n'est pas un objet", [], ["objet JSON"]),
        casRegle(1, "racine nulle", null, ["objet JSON"]),
        casRegle(1, "clé racine en trop", { version_schema: 1, blocs: [blocTexte("a")], en_trop: true }, ["en_trop"]),
        casRegle(1, "version_schema absente", { blocs: [blocTexte("a")] }, ["version_schema"]),
        casRegle(1, "blocs absent", { version_schema: 1 }, ["« blocs »"])
    ],
    2: [
        casRegle(2, "version non entière (chaîne)", { version_schema: "1", blocs: [blocTexte("a")] }, ["entier"]),
        casRegle(2, "version non entière (décimale)", { version_schema: 1.5, blocs: [blocTexte("a")] }, ["entier"]),
        casRegle(2, "version inconnue, citée", { version_schema: 99, blocs: [blocTexte("a")] }, ["inconnue", "99"])
    ],
    3: [
        casRegle(3, "blocs vide", schemaV1([]), ["tableau non vide"]),
        casRegle(3, "blocs qui n'est pas un tableau", { version_schema: 1, blocs: "x" }, ["tableau non vide"]),
        casRegle(3, "bloc qui n'est pas un objet", schemaV1([42]), ["index 0", "n'est pas un objet"]),
        casRegle(3, "bloc nul", schemaV1([blocTexte("a"), null]), ["index 1", "n'est pas un objet"]),
        casRegle(3, "champs qui n'est pas un tableau", schemaV1([{ cle: "a", champs: "x" }]), ["« champs »", "index 0"])
    ],
    4: [
        casRegle(4, "bloc sans cle", schemaV1([{ champs: [] }]), ["index 0"]),
        casRegle(4, "cle de bloc vide", schemaV1([{ cle: "", champs: [] }]), ["index 0"]),
        casRegle(4, "cle de bloc dupliquée", schemaV1([blocTexte("dup", "a"), blocTexte("dup", "b")]),
            ["dupliquée", "index 1", "dup", "déjà déclarée au bloc d'index 0"])
    ],
    5: [
        casRegle(5, "disposition inconnue, citée",
            schemaV1([{ cle: "a", disposition: "colonne", champs: [] }]), ["index 0", "colonne"]),
        casRegle(5, "disposition à la casse près",
            schemaV1([{ cle: "a", disposition: "Empilee", champs: [] }]), ["Empilee"])
    ],
    6: [
        casRegle(6, "en_tete sur un bloc qui n'est pas le premier",
            schemaV1([blocTexte("a"), Object.assign(blocTexte("b"), { en_tete: true })]), ["premier bloc", "index 1"]),
        casRegle(6, "deux blocs en_tete",
            schemaV1([Object.assign(blocTexte("a"), { en_tete: true }), Object.assign(blocTexte("b"), { en_tete: true })]),
            ["plusieurs blocs", "index 1"])
    ],
    7: [
        casRegle(7, "type inconnu, nommé avec le bloc",
            schemaV1([{ cle: "a", champs: [{ type: "paragraphe", cle: "x", libelle: "X" }] }]), ["paragraphe", "bloc 0, champ 0"]),
        casRegle(7, "type écarté « nombre »",
            schemaV1([{ cle: "a", champs: [{ type: "nombre", cle: "x", libelle: "X" }] }]), ["nombre"]),
        casRegle(7, "type absent",
            schemaV1([{ cle: "a", champs: [{ cle: "x", libelle: "X" }] }]), ["bloc 0, champ 0"]),
        casRegle(7, "champ qui n'est pas un objet",
            schemaV1([{ cle: "a", champs: ["texte"] }]), ["bloc 0, champ 0", "n'est pas un objet"])
    ],
    8: [
        // Le message nomme la clé et les DEUX emplacements (C1-T7), comme l'exige
        // la spécification : le second entre parenthèses, le premier après « déjà déclarée au ».
        casRegle(8, "deux champs ordinaires de même clé dans un bloc",
            schemaV1([{ cle: "a", champs: [
                { type: "texte", cle: "doublon", libelle: "A" },
                { type: "zone-texte", cle: "doublon", libelle: "B" }
            ] }]), ["dupliquée", "doublon", "bloc 0, champ 1", "déjà déclarée au bloc 0, champ 0"]),
        casRegle(8, "deux champs de même clé dans deux blocs",
            schemaV1([blocTexte("a", "doublon"), blocTexte("b", "doublon")]),
            ["doublon", "bloc 1, champ 0", "déjà déclarée au bloc 0, champ 0"]),
        casRegle(8, "champ ordinaire sans clé",
            schemaV1([{ cle: "a", champs: [{ type: "texte", libelle: "A" }] }]), ["manquante ou vide", "bloc 0, champ 0"])
    ],
    9: [
        casRegle(9, "radio à une seule option",
            schemaV1([{ cle: "a", champs: [{ type: "radio", valeurs: [OPTIONS_RADIO[0]] }] }]), ["au moins deux options"]),
        casRegle(9, "radio sans valeurs",
            schemaV1([{ cle: "a", champs: [{ type: "radio" }] }]), ["au moins deux options"]),
        casRegle(9, "option sans valeur",
            schemaV1([{ cle: "a", champs: [{ type: "radio", valeurs: [
                { cle: "o1", libelle: "O1" }, { cle: "o2", valeur: "v2", libelle: "O2" }
            ] }] }]), ["option incomplète", "option 0"]),
        casRegle(9, "option sans libellé",
            schemaV1([{ cle: "a", champs: [{ type: "radio", valeurs: [
                { cle: "o1", valeur: "v1", libelle: "O1" }, { cle: "o2", valeur: "v2" }
            ] }] }]), ["option incomplète", "option 1"]),
        // La règle 9 soumet les clés d'option à l'unicité de la règle 8 : le
        // refus d'une clé d'option dupliquée porte le numéro 8, et nomme l'option.
        casRegle(8, "clé d'option dupliquée (unicité de la règle 8, voulue par la règle 9)",
            schemaV1([{ cle: "a", champs: [champRadio("o1", "o1")] }]), ["dupliquée", "option 1", "o1", "déjà déclarée au bloc 0, champ 0, option 0"])
    ],
    10: [
        casRegle(10, "tableau sans entetes",
            schemaV1([{ cle: "a", champs: [champTableau(function (c) { delete c.entetes; })] }]), ["« entetes »"]),
        casRegle(10, "tableau à entetes vides",
            schemaV1([{ cle: "a", champs: [champTableau(function (c) { c.entetes = []; })] }]), ["« entetes »"]),
        casRegle(10, "tableau à en-tête vide",
            schemaV1([{ cle: "a", champs: [champTableau(function (c) { c.entetes = ["A", ""]; })] }]), ["« entetes »"]),
        casRegle(10, "tableau sans lignes",
            schemaV1([{ cle: "a", champs: [champTableau(function (c) { delete c.lignes; })] }]), ["« lignes »"]),
        casRegle(10, "tableau à lignes vides",
            schemaV1([{ cle: "a", champs: [champTableau(function (c) { c.lignes = []; })] }]), ["« lignes »"]),
        casRegle(10, "ligne à une seule colonne",
            schemaV1([{ cle: "a", champs: [champTableau(function (c) { c.lignes[0].colonnes.pop(); })] }]),
            ["ligne incomplète", "ligne 0"]),
        casRegle(10, "ligne sans nom",
            schemaV1([{ cle: "a", champs: [champTableau(function (c) { delete c.lignes[0].nom; })] }]), ["ligne incomplète"]),
        casRegle(10, "colonne sans libellé",
            schemaV1([{ cle: "a", champs: [champTableau(function (c) { delete c.lignes[0].colonnes[1].libelle; })] }]),
            ["colonne incomplète", "colonne 1"])
    ],
    // 11, 12, 13 : en croix sur les neuf fiches (voir `CROISES`).
    11: [],
    12: [],
    13: [],
    14: [
        casRegle(14, "titre_apparence inconnue, citée",
            schemaV1([{ cle: "a", titre_apparence: "gras", champs: [] }]), ["gras", "index 0"]),
        casRegle(14, "titre_cle vide",
            schemaV1([{ cle: "a", titre_cle: "", champs: [] }]), ["« titre_cle »", "index 0"]),
        casRegle(14, "titre_cle égale à la clé d'un bloc (un seul espace d'id)",
            schemaV1([blocTexte("a"), { cle: "b", titre: "T", titre_cle: "a", champs: [] }]),
            ["de titre de bloc dupliquée", "titre du bloc d'index 1", "déjà déclarée au bloc d'index 0"]),
        casRegle(14, "titre_apparence portée par un champ",
            schemaV1([{ cle: "a", champs: [{ type: "texte", cle: "x", libelle: "X", titre_apparence: "h3" }] }]),
            ["ne sont valides que sur un bloc", "bloc 0, champ 0"])
    ],
    15: [
        casRegle(15, "balise inconnue, citée",
            schemaV1([{ cle: "a", balise: "article", champs: [] }]), ["article", "index 0"])
    ],
    16: [
        casRegle(16, "grille dans un document de version 1",
            { version_schema: 1, blocs: [{ cle: "a", champs: [cloner(FICHES.grille.champ)] }] }, ["version 2", "bloc 0, champ 0"])
    ],
    17: [
        casRegle(17, "cle de grille en majuscules",
            schemaDeFiche("grille", function (g) { g.cle = "Grille-1"; }), ["« cle » de la grille"])
    ],
    18: [
        casRegle(18, "cellule dont la clé égale celle d'un bloc",
            { version_schema: 2, blocs: [
                { cle: "b", champs: [{ type: "grille", cle: "g", libelle: "", colonnes: [{ cle: "c", libelle: "C", nature: "case" }], lignes: [{ cle: "l", libelle: "L" }] }] },
                { cle: "g__l__c", champs: [] }
            ] }, ["de cellule dupliquée", "g__l__c", "bloc 0, champ 0, ligne l, colonne c", "déjà déclarée au bloc d'index 1"]),
        casRegle(18, "cellule dont la clé égale celle d'un champ",
            { version_schema: 2, blocs: [
                { cle: "a", champs: [{ type: "texte", cle: "g__l__c", libelle: "T :" }] },
                { cle: "b", champs: [{ type: "grille", cle: "g", libelle: "", colonnes: [{ cle: "c", libelle: "C", nature: "case" }], lignes: [{ cle: "l", libelle: "L" }] }] }
            ] }, ["de cellule dupliquée", "g__l__c", "bloc 1, champ 0, ligne l, colonne c", "déjà déclarée au bloc 0, champ 0"])
    ],
    // 19 : en croix sur la fiche `grille` (defaut, indication, apparence).
    19: [],
    20: [
        casRegle(20, "titre sur le bloc d'une grille",
            schemaDeFiche("grille", function (g, bloc) { bloc.titre = "Titre"; }), ["« titre »", "bloc 0"]),
        casRegle(20, "grille combinée à un autre champ dans son bloc",
            schemaDeFiche("grille", function (g, bloc) { bloc.champs.push({ type: "texte", cle: "x", libelle: "X" }); }),
            ["unique champ de son bloc", "bloc 0, champ 0"])
    ],
    21: [1, 2].map(function (version) {
        return casRegle(21, "liste dans un document de version " + version,
            { version_schema: version, blocs: [{ cle: "a", champs: [cloner(FICHES.liste.champ)] }] },
            ["version 3", "en version " + version, "bloc 0, champ 0"]);
    }),
    22: [
        ["sans valeurs", function (c) { delete c.valeurs; }, ["de 2 à 30"]],
        ["valeurs qui n'est pas un tableau", function (c) { c.valeurs = "un"; }, ["de 2 à 30"]],
        ["une seule entrée", function (c) { c.valeurs.pop(); }, ["de 2 à 30"]],
        ["trente et une entrées", function (c) { c.valeurs = nEntrees(31); }, ["de 2 à 30"]],
        ["entrée nulle", function (c) { c.valeurs[1] = null; }, ["incomplète", "option 1"]],
        ["entrée sans valeur", function (c) { delete c.valeurs[0].valeur; }, ["incomplète", "option 0"]],
        ["valeur vide, réservée à « rien de choisi »", function (c) { c.valeurs[0].valeur = ""; }, ["incomplète", "option 0"]],
        ["valeur numérique", function (c) { c.valeurs[0].valeur = 1; }, ["incomplète", "option 0"]],
        ["entrée sans libellé", function (c) { delete c.valeurs[1].libelle; }, ["incomplète", "option 1"]],
        ["valeur dupliquée, citée", function (c) { c.valeurs[1].valeur = "un"; }, ["dupliquée", "option 1", "un"]],
        ["valeur d'espaces", function (c) { c.valeurs[1].valeur = " \u00a0"; }, ["incomplète", "option 1"]],
        ["valeur finie par une espace", function (c) { c.valeurs[1].valeur = "un "; }, ["par une espace", "option 1"]],
        ["valeur commencée par une espace", function (c) { c.valeurs[1].valeur = " un"; }, ["par une espace", "option 1"]],
        ["libellé d'espaces", function (c) { c.valeurs[0].libelle = "  "; }, ["incomplète", "option 0"]],
        ["libellé numérique", function (c) { c.valeurs[0].libelle = 3; }, ["incomplète", "option 0"]],
        ["libellé répété", function (c) { c.valeurs[0].libelle = "Second choix"; }, ["répété", "option 1", "Second choix"]],
        ["libellé répété aux espaces et à l'écriture des accents près", function (c) {
            c.valeurs[0].libelle = "Zoé  Un"; c.valeurs[1].libelle = " Zoe\u0301 Un";
        }, ["répété", "option 1"]],
        ["libellé trop long", function (c) { c.valeurs[1].libelle = "Praticien au nom composé très long, pédicure-podologue"; },
            ["« libelle » trop long", "option 1"]],
        ["libellé court mais large", function (c) { c.valeurs[1].libelle = "M".repeat(23); }, ["« libelle » trop long", "option 1"]],
        ["indication trop longue", function (c) { c.indication = "choisir ".repeat(8); }, ["« indication » trop long"]],
        ["indication égale à un libellé", function (c) { c.indication = " Second  choix"; }, ["« indication » est aussi", "Second  choix"]],
        ["indication non textuelle", function (c) { c.indication = 5; }, ["« indication »", "une chaîne"]]
    ].map(function (c) {
        return casRegle(22, c[0], schemaDeFiche("liste", c[1]), ["bloc 0, champ 0"].concat(c[2]));
    })
};

// Les règles 11, 12, 13 (et 19 sur grille) en croix : pour chaque type, chaque
// attribut fautif est refusé ou accepté selon ce que dit la fiche.
const CROISES = [];
TYPES_DES_FICHES.forEach(function (type) {
    const fiche = FICHES[type];
    function croiser(attribut, accepte, numero, modifier, fragments) {
        CROISES.push({
            nom: type + " : « " + attribut + " » " + (accepte ? "accepté" : "refusé (règle " + numero + ")"),
            accepte: accepte,
            numero: numero,
            schema: schemaDeFiche(type, modifier),
            fragments: ["« " + attribut + " »", "bloc 0, champ 0"].concat(fragments || [])
        });
    }
    croiser("defaut", fiche.admet.defaut, fiche.refus.defaut, function (c) { c.defaut = "essai"; });
    croiser("indication", fiche.admet.indication, fiche.refus.indication, function (c) { c.indication = "aide"; });
    croiser("apparence", false, fiche.refus.apparence, function (c) { c.apparence = "valeur-inconnue"; },
        fiche.admet.apparences.length > 0 ? ["valeur-inconnue"] : []);
    fiche.admet.apparences.forEach(function (apparence) {
        CROISES.push({
            nom: type + " : « apparence » « " + apparence + " » acceptée",
            accepte: true,
            schema: schemaDeFiche(type, function (c) { c.apparence = apparence; })
        });
    });
    croiser("libelle", !fiche.libelleObligatoire, fiche.refus.libelle, function (c) { delete c.libelle; });
    croiser("cle", !fiche.cleObligatoire, fiche.refus.cle, function (c) { delete c.cle; });
});
CROISES.forEach(function (croise) {
    if (croise.accepte) return;
    CAS_REGLES[croise.numero].push({
        nom: croise.nom,
        executer: function () {
            exigerRefus(croise.schema, ["règle " + croise.numero + " :"].concat(croise.fragments), croise.nom);
        }
    });
});

/** Une mauvaise `cle` de bloc pour les schémas de sécurité. */
function schemaSecurite(champs, extras) {
    return schemaV1([Object.assign({ cle: "bloc-s", champs: champs }, extras || {})]);
}

function schemaDeuxBlocs() {
    return schemaV1([blocTexte("premier"), blocTexte("second")]);
}

/** Le nombre d'appels de construction d'un rendu réussi, COMPTÉ (jamais écrit en dur). */
function compterAppels(schema) {
    let n = 0;
    const doc = creerDocumentTest(function () { n += 1; });
    const { conteneur } = conteneurAvecTemoin();
    const resultat = rendre(schema, doc, conteneur);
    assert.strictEqual(resultat.ok, true, "le comptage exige un schéma qui se rend : " + JSON.stringify(resultat.erreurs));
    return n;
}

function documentQuiLeveAuAppel(k) {
    let n = 0;
    return creerDocumentTest(function () {
        n += 1;
        if (n === k) throw new Error("panne simulée à l'appel " + k);
    });
}

/** Rend `schema` avec un document qui lève au k-ième appel ; vérifie le refus et le conteneur. */
function exigerPanneSansRendu(schema, k, cadre) {
    const { conteneur, temoin } = conteneurAvecTemoin();
    let resultat;
    try {
        resultat = rendre(schema, documentQuiLeveAuAppel(k), conteneur);
    } catch (erreur) {
        assert.fail(cadre + " : rendre() a levé « " + erreur.message + " » à l'appel " + k);
    }
    assert.strictEqual(resultat.ok, false, cadre + " : l'appel " + k + " levait, rendre() devait refuser");
    assert.ok(Array.from(resultat.erreurs).some(function (m) { return m.indexOf("construction interrompue") !== -1; }),
        cadre + " : « construction interrompue » attendu à l'appel " + k + ", trouvé : " + JSON.stringify(resultat.erreurs));
    exigerConteneurIntact(conteneur, temoin, cadre + " (appel " + k + ")");
}

const CHEMINS_IMAGE_REFUSES = [
    "https://exemple.invalide/pixel.png",
    "//exemple.invalide/pixel.png",
    "../../../etc/passwd.png",
    "images/../secret.png",
    "/etc/passwd.png",
    "images\\x.png",
    "data:image/png;base64,AAA=",
    "essai.png",
    "images/essai.gif"
];

// Un cas par site « sécurité du moteur » de rendu.js (garde A3) : `fragment`
// est un morceau littéral du message, présent sur la ligne du site ou la
// suivante dans le source ; `niveau: "rendu"` pour un refus qui vient de
// `rendre()` seul (le schéma passe `validerSchema()`).
const CAS_SECURITE = [
    {
        nom: "clé de bloc réservée à la coquille",
        fragment: "« cle » de bloc réservée à la coquille",
        schema: schemaV1([{ cle: "maintitle", champs: [] }])
    },
    {
        nom: "titre_cle réservée à la coquille",
        fragment: "« titre_cle » réservée à la coquille",
        schema: schemaV1([{ cle: "a", titre: "T", titre_cle: "btn-export", champs: [] }])
    },
    {
        nom: "clé de champ réservée à la coquille",
        fragment: "« cle » réservée à la coquille",
        schema: schemaV1([{ cle: "a", champs: [{ type: "texte", cle: "logo", libelle: "L :" }] }])
    },
    {
        nom: "image-annotable sans fichier",
        fragment: "« fichier » est requis",
        schema: schemaSecurite([champImage(function (c) { delete c.fichier; })])
    },
    {
        nom: "image-annotable sans texte alternatif",
        fragment: "« texte_alternatif » est requis",
        schema: schemaSecurite([champImage(function (c) { delete c.texte_alternatif; })])
    },
    {
        nom: "image-annotable à texte alternatif vide",
        fragment: "« texte_alternatif » est requis",
        schema: schemaSecurite([champImage(function (c) { c.texte_alternatif = ""; })])
    },
    {
        nom: "chemin d'image hors de images/, avec traversée, antislash ou schéma d'URL",
        fragment: "« fichier » doit être un chemin relatif sous images/",
        executer: function () {
            CHEMINS_IMAGE_REFUSES.forEach(function (fichier) {
                exigerRefus(schemaSecurite([champImage(function (c) { c.fichier = fichier; })]),
                    ["sécurité du moteur", "« fichier » doit être un chemin relatif sous images/"], "chemin « " + fichier + " »");
            });
            // Le témoin sain : un chemin sous images/ est accepté.
            assert.strictEqual(rendreSchema(schemaSecurite([champImage()]), "chemin sain").enfants.length, 2);
        }
    },
    {
        nom: "tableau combiné à un autre champ du même bloc",
        fragment: "le type « tableau » n'est valide que comme unique champ",
        schema: schemaSecurite([champTableau(), { type: "texte", cle: "autre", libelle: "A :" }])
    },
    {
        nom: "champ « case » dans un bloc encadré",
        fragment: "incompatible avec un bloc encadré",
        schema: schemaSecurite([champImage(function (c) { c.apparence = "encadree"; }),
            { type: "case", cle: "coche", libelle: "C" }])
    },
    {
        nom: "champ « texte » dans un bloc en-ligne",
        fragment: "incompatible avec la disposition",
        schema: schemaSecurite([{ type: "texte", cle: "x", libelle: "X :" }], { disposition: "en-ligne" })
    },
    {
        nom: "nom de radio synthétisé en collision avec une ligne de tableau",
        fragment: "collisionne avec une ligne de tableau",
        niveau: "rendu",
        // « groupe- » + la clé de la première option, égale à la clé d'une ligne.
        schema: schemaV1([
            { cle: "bloc-radio", champs: [champRadio("x1", "x2")] },
            { cle: "bloc-tableau", champs: [champTableau(function (c) { c.lignes[0].cle = "groupe-x1"; })] }
        ])
    },
    {
        nom: "construction interrompue : rien n'est inséré, même après le premier bloc",
        fragment: "construction interrompue",
        executer: function () {
            const schema = schemaDeuxBlocs();
            const dernierAppel = compterAppels(schema);
            exigerPanneSansRendu(schema, dernierAppel, "panne au dernier appel de deux blocs");
        }
    }
];

/* =============================== A. Gardes dérivées ============================= */

cas("A1 : les types des fiches égalent ceux du moteur ET ceux de la spécification (§4.1)", () => {
    const duMoteur = ["TYPES_RETENUS", "TYPES_VERSION_2", "TYPES_VERSION_3"]
        .reduce(function (tous, nom) { return tous.concat(Array.from(constanteDuMoteur(nom))); }, []);
    const section = specTexte.split("### 4.1")[1].split("### 4.2")[0];
    const deLaSpec = [];
    const motif = /^\d+\. \*\*`([a-z-]+)`\*\*/gm;
    let m;
    while ((m = motif.exec(section)) !== null) deLaSpec.push(m[1]);
    assert.ok(deLaSpec.length >= 9, "la liste numérotée de la section 4.1 doit compter au moins neuf types, lu : " + deLaSpec.join(", "));
    exigerEnsemblesEgaux("les fiches de ce fichier", TYPES_DES_FICHES, "le moteur (TYPES_RETENUS + versions 2 et 3)", duMoteur);
    exigerEnsemblesEgaux("les fiches de ce fichier", TYPES_DES_FICHES, "la spécification (§4.1)", deLaSpec);
});

cas("A2 : les règles de la section 7 de la spécification ont chacune au moins un cas", () => {
    const section = specTexte.split("## 7. ")[1].split("## 8. ")[0];
    const deLaSpec = [];
    const motif = /^(\d+)\. /gm;
    let m;
    while ((m = motif.exec(section)) !== null) deLaSpec.push(m[1]);
    assert.ok(deLaSpec.length >= 22, "la section 7 doit compter au moins vingt-deux règles, lu : " + deLaSpec.join(", "));
    exigerEnsemblesEgaux("les cas de ce fichier (règles)", Object.keys(CAS_REGLES), "la section 7 de la spécification", deLaSpec);
    const vides = Object.keys(CAS_REGLES).filter(function (n) { return CAS_REGLES[n].length === 0; });
    assert.deepStrictEqual(vides, [], "règle(s) sans aucun cas : " + vides.join(", "));
});

cas("A3 : chaque refus « sécurité du moteur » de rendu.js a son cas, et chaque cas son refus", () => {
    const lignes = sourceMoteur.split("\n");
    const sites = [];
    lignes.forEach(function (ligne, i) {
        if (ligne.indexOf('"sécurité du moteur : ') !== -1) sites.push(i);
    });
    assert.ok(sites.length > 0, "aucun refus « sécurité du moteur » trouvé dans rendu.js : la garde ne garde rien");
    const sansCas = sites.filter(function (i) {
        return !CAS_SECURITE.some(function (c) {
            return lignes[i].indexOf(c.fragment) !== -1 || (lignes[i + 1] || "").indexOf(c.fragment) !== -1;
        });
    });
    assert.deepStrictEqual(sansCas.map(function (i) { return "rendu.js:" + (i + 1) + " " + lignes[i].trim().slice(0, 90); }), [],
        "refus de sécurité sans cas dans CAS_SECURITE");
    const orphelins = CAS_SECURITE.filter(function (c) { return sourceMoteur.indexOf(c.fragment) === -1; });
    assert.deepStrictEqual(orphelins.map(function (c) { return c.nom + " (« " + c.fragment + " »)"; }), [],
        "cas de sécurité dont le fragment ne figure plus dans rendu.js");
});

cas("A4 : chaque disposition fermée a une entrée dans la table de compatibilité", () => {
    exigerEnsemblesEgaux("TYPES_COMPATIBLES_PAR_DISPOSITION", Object.keys(constanteDuMoteur("TYPES_COMPATIBLES_PAR_DISPOSITION")),
        "DISPOSITIONS_FERMEES", Array.from(constanteDuMoteur("DISPOSITIONS_FERMEES")));
});

/* ============================ B. Un cas par type, DOM exact ============================ */

cas("B0 : le double de test expose childNodes, et le moteur sépare le libellé de son contrôle par une espace", () => {
    const conteneur = rendreSchema(schemaDeFiche("texte"), "texte");
    const bloc = conteneur.enfants[1];
    assert.deepStrictEqual(bloc.enfants.map(function (n) { return n.genre === "texte" ? "texte(" + n.valeur + ")" : n.balise; }),
        ["label", "texte( )", "input", "br"]);
});

TYPES_DES_FICHES.forEach(function (type) {
    cas("B " + type + " : le DOM rendu est exactement l'arbre attendu", () => {
        const conteneur = rendreSchema(schemaDeFiche(type), type);
        assert.deepStrictEqual(blocsRendus(conteneur), [FICHES[type].attendu]);
    });
});

cas("B texte et zone-texte : « indication » devient l'attribut placeholder", () => {
    const texte = rendreSchema(schemaDeFiche("texte", function (c) { c.indication = "Aide à la saisie"; }), "texte");
    assert.deepStrictEqual(blocsRendus(texte)[0].enfants[2],
        elt("input", { id: "champ-texte", placeholder: "Aide à la saisie", type: "text" }));
    const zone = rendreSchema(schemaDeFiche("zone-texte", function (c) { c.indication = "Aide à la saisie"; }), "zone-texte");
    assert.deepStrictEqual(blocsRendus(zone)[0].enfants[2],
        elt("textarea", { class: "input-auto-grow", id: "champ-zone", placeholder: "Aide à la saisie" }));
});

cas("B liste : « indication » est le texte de l'option vide ; la borne de trente entrées est admise", () => {
    const menu = blocsRendus(rendreSchema(schemaDeFiche("liste", function (c) { c.indication = "—"; }), "liste"))[0].enfants[2];
    assert.deepStrictEqual(menu.enfants[0], elt("option", { value: "" }, [txt("—")]));
    const pleine = rendreSchema(schemaDeFiche("liste", function (c) { c.valeurs = nEntrees(30); }), "liste pleine");
    assert.strictEqual(blocsRendus(pleine)[0].enfants[2].enfants.length, 31);
});

cas("B liste : un nom suivi d'un titre ordinaire tient dans le menu", () => {
    ["Prénom Nom-Composé, pédicure-podologue", "PRÉNOM NOM-COMPOSÉ, D.E.", "M".repeat(22)].forEach(function (libelle) {
        rendreSchema(schemaDeFiche("liste", function (c) { c.valeurs[0].libelle = libelle; }), libelle);
    });
});

// La chasse la plus large d'Arial et de Roboto, en millièmes de cadratin, mesurée
// dans Chrome et écrite en littéral : au moins un caractère par classe du moteur,
// et ceux que la revue a trouvés sous-comptés.
const CHASSES = {
    "I": 278, "\u00a0": 278, "(": 342, "r": 339, "b": 562, "w": 751, "O": 778, "Q": 778,
    "W": 944, "@": 1015, "\u2003": 1000, "\u2001": 1000, "‱": 1378, "ď": 637, "ơ": 656, "Ư": 854
};

cas("B liste : un texte qui déborderait vraiment est refusé, quel que soit son caractère", () => {
    const place = constanteDuMoteur("LISTE_LARGEUR_TEXTE_PX") / constanteDuMoteur("LISTE_TAILLE_TEXTE_PX");
    Object.keys(CHASSES).forEach(function (c) {
        // Le poids d'abord : les deux « a » plus bas masqueraient un léger sous-compte.
        const comptee = constanteDuMoteur("largeurAuPlus(" + JSON.stringify(c.repeat(3)) + ")");
        assert.ok(comptee * 1000 >= 3 * CHASSES[c], "U+" + c.codePointAt(0).toString(16) + " sous-compté : " + comptee);
        const nombre = Math.floor(place * 1000 / CHASSES[c]) + 1;
        const schema = schemaDeFiche("liste", function (l) { l.valeurs[0].libelle = "a" + c.repeat(nombre) + "a"; });
        exigerRefus(schema, ["règle 22", "trop long", "option 0"], "U+" + c.codePointAt(0).toString(16));
    });
});

cas("B liste : la largeur de la règle 22 est celle du menu dans style.css", () => {
    const css = fs.readFileSync(path.join(__dirname, "..", "formulaire", "style.css"), "utf-8");
    const regles = css.match(/^select \{[^}]*\}/gm);
    assert.strictEqual(regles.length, 1, "une seule règle « select » attendue");
    const px = function (motif) { return motif.exec(regles[0]).slice(1).map(Number); };
    const marges = px(/ padding: \d+px (\d+)px \d+px (\d+)px;/);
    assert.ok(/ box-sizing: border-box;/.test(regles[0]));
    // Sans les deux, Safari ignore min-height : 24 px au lieu de 42, trop peu au doigt.
    assert.ok(/ -webkit-appearance: none;/.test(regles[0]) && /\n +appearance: none;/.test(regles[0]), "« appearance: none » attendu");
    assert.ok(px(/ min-height: (\d+)px;/)[0] >= 42);
    assert.ok(!/url\(/.test(regles[0]), "une image dans le menu fait échouer la capture sous WebKit");
    assert.strictEqual(constanteDuMoteur("LISTE_LARGEUR_TEXTE_PX"),
        px(/ max-width: (\d+)px;/)[0] - marges[0] - marges[1] - 2 * px(/ border: (\d+)px /)[0]);
    assert.strictEqual(constanteDuMoteur("LISTE_TAILLE_TEXTE_PX"), px(/ font-size: (\d+)px;/)[0]);
});

cas("B liste : un attribut inconnu d'une entrée est averti, en nommant l'entrée", () => {
    const dits = [];
    const avant = contexte.console.warn;
    contexte.console.warn = function () { dits.push(Array.from(arguments).join(" ")); };
    try {
        rendreSchema(schemaDeFiche("liste", function (c) { c.valeurs[1].selected = true; }), "attribut inconnu");
    } finally {
        contexte.console.warn = avant;
    }
    assert.ok(dits.some(function (d) { return d.includes("selected") && d.includes("option 1"); }), "aucun avertissement : " + dits.join(" | "));
});

cas("B case, apparence « titre_avant » : le libellé précède la case, dans son propre label", () => {
    const conteneur = rendreSchema(schemaDeFiche("case", function (c) { c.apparence = "titre_avant"; }), "case titre_avant");
    assert.deepStrictEqual(blocsRendus(conteneur), [
        elt("div", { class: "bloc", id: BLOC }, [
            elt("label", { class: "checkbox-group" }, [
                elt("label", { class: "titre_section", for: "champ-case" }, [txt(LIBELLE)]),
                elt("input", { class: "custom-checkbox", id: "champ-case", type: "checkbox" }),
                elt("br")
            ]),
            elt("br")
        ])
    ]);
});

cas("B image-annotable, apparence « encadree » : l'image rejoint une empreintes-box", () => {
    const conteneur = rendreSchema(schemaDeFiche("image-annotable", function (c) { c.apparence = "encadree"; }), "image encadrée");
    assert.deepStrictEqual(blocsRendus(conteneur), [
        elt("div", { class: "bloc", id: BLOC }, [
            elt("div", { class: "appareillage-container" }, [
                elt("div", { class: "empreintes-box" }, [
                    elt("img", { alt: ALT, class: "dessinable", id: "champ-image", src: "images/essai.png" })
                ])
            ])
        ])
    ]);
});

cas("B aucun texte du schéma n'est interprété comme du balisage (libellé, titre, texte alternatif)", () => {
    const schema = schemaV1([{ cle: "a", titre: "<b>Titre</b>", champs: [{ type: "texte", cle: "x", libelle: "<i>x</i>" }] }]);
    const bloc = blocsRendus(rendreSchema(schema, "balisage"))[0];
    const textes = [];
    (function collecter(n) {
        if (n.texte !== undefined) textes.push(n.texte);
        (n.enfants || []).forEach(collecter);
    })(bloc);
    assert.deepStrictEqual(textes.filter(function (t) { return t !== " "; }), ["<b>Titre</b>", "<i>x</i>"]);
    assert.ok(!JSON.stringify(bloc).match(/"balise":"(b|i)"/), "aucun élément <b> ou <i> ne doit être créé");
});

/* ================================== C. Refus ================================== */

Object.keys(CAS_REGLES).forEach(function (numero) {
    CAS_REGLES[numero].forEach(function (c) {
        cas("C règle " + numero + " : " + c.nom, c.executer);
    });
});

CROISES.filter(function (c) { return c.accepte; }).forEach(function (croise) {
    cas("C en croix : " + croise.nom, () => {
        rendreSchema(croise.schema, croise.nom);
    });
});

CAS_SECURITE.forEach(function (c) {
    cas("C sécurité : " + c.nom, c.executer || function () {
        exigerRefus(c.schema, ["sécurité du moteur", c.fragment], c.nom, c.niveau);
    });
});

/* ====================== D. Compatibilités type × disposition ====================== */

const TYPES_DU_GROUPE_D = TYPES_DES_FICHES.filter(function (t) { return t !== "tableau" && t !== "grille"; });

cas("D : la table de compatibilité ne cite que des types connus", () => {
    const table = constanteDuMoteur("TYPES_COMPATIBLES_PAR_DISPOSITION");
    Object.keys(table).forEach(function (disposition) {
        const inconnus = difference(Array.from(table[disposition]), TYPES_DES_FICHES);
        assert.deepStrictEqual(inconnus, [], "types sans fiche dans la disposition « " + disposition + " »");
    });
});

Array.from(constanteDuMoteur("DISPOSITIONS_FERMEES")).forEach(function (disposition) {
    TYPES_DU_GROUPE_D.forEach(function (type) {
        cas("D " + type + " en « " + disposition + " »", () => {
            const compatibles = Array.from(constanteDuMoteur("TYPES_COMPATIBLES_PAR_DISPOSITION")[disposition]);
            const schema = schemaDeFiche(type, function (champ, bloc) { bloc.disposition = disposition; });
            if (compatibles.indexOf(type) !== -1) {
                // La signature du contrôle (balise, type, id) vient de la fiche,
                // pas de la table : c'est elle qui fait de ce cas une garde.
                const conteneur = rendreSchema(schema, type + "/" + disposition);
                exigerSignature(conteneur, FICHES[type].signature, type + " en « " + disposition + " »");
            } else {
                exigerRefus(schema, ["sécurité du moteur", "incompatible avec la disposition", "« " + disposition + " »",
                    "« " + type + " »", "bloc 0, champ 0"], type + " en « " + disposition + " »");
            }
        });
    });
});

[
    { type: "texte", champ: { type: "texte", cle: "champ-enc", libelle: "L" },
      controle: elt("input", { id: "champ-enc", type: "text" }) },
    { type: "zone-texte", champ: { type: "zone-texte", cle: "champ-enc", libelle: "L" },
      controle: elt("textarea", { class: "input-auto-grow", id: "champ-enc" }) },
    { type: "date", champ: { type: "date", cle: "champ-enc", libelle: "L" },
      controle: elt("input", { id: "champ-enc", type: "date" }) }
].forEach(function (fiche) {
    cas("D bloc encadré : « " + fiche.type + " » suit l'image, sans label, dans appareillage-container", () => {
        const schema = schemaV1([{ cle: BLOC, champs: [champImage(function (c) { c.cle = "image-enc"; c.apparence = "encadree"; }), fiche.champ] }]);
        assert.deepStrictEqual(blocsRendus(rendreSchema(schema, "encadré " + fiche.type)), [
            elt("div", { class: "bloc", id: BLOC }, [
                elt("div", { class: "appareillage-container" }, [
                    elt("div", { class: "empreintes-box" }, [
                        elt("img", { alt: "essai", class: "dessinable", id: "image-enc", src: "images/essai.png" })
                    ]),
                    fiche.controle
                ])
            ])
        ]);
    });
});

// Écrit en littéral : le croisement ci-dessus se lit dans la table du moteur, il
// suivrait sans un mot une disposition ajoutée par mégarde.
cas("D liste : admise en empilee, en-ligne-bas et atcd, nulle part ailleurs (contrat C1-T8)", () => {
    const table = constanteDuMoteur("TYPES_COMPATIBLES_PAR_DISPOSITION");
    const admises = Object.keys(table).filter(function (d) { return Array.from(table[d]).indexOf("liste") !== -1; });
    exigerEnsemblesEgaux("le moteur", admises, "le contrat", ["empilee", "en-ligne-bas", "atcd"]);
});

["case", "radio", "liste"].forEach(function (type) {
    cas("D bloc encadré : « " + type + " » est refusé", () => {
        const champ = type === "radio" ? champRadio("o1", "o2") : cloner(FICHES[type].champ);
        const schema = Object.assign(schemaV1([{ cle: BLOC, champs: [champImage(function (c) { c.apparence = "encadree"; }), champ] }]), { version_schema: 3 });
        exigerRefus(schema, ["sécurité du moteur", "incompatible avec un bloc encadré", "« " + type + " »"], "encadré + " + type);
    });
});

/* ===================== E. Jamais de rendu partiel, à aucun appel ===================== */

cas("E : une panne à chacun des appels de construction du schéma du pilote ne laisse rien dans le conteneur", () => {
    const pilote = JSON.parse(lireNormalise(CHEMIN_SCHEMA_PROD));
    const total = compterAppels(pilote);
    assert.ok(total > pilote.blocs.length, "le comptage des appels (" + total + ") est incohérent avec le nombre de blocs");
    const fautifs = [];
    for (let k = 1; k <= total; k += 1) {
        try {
            exigerPanneSansRendu(pilote, k, "pilote");
        } catch (erreur) {
            fautifs.push("appel " + k + " : " + String(erreur.message).split("\n")[0]);
        }
    }
    assert.deepStrictEqual(fautifs.slice(0, 5), [], fautifs.length + " appel(s) en défaut sur " + total);
    // Au-delà du dernier appel, plus de panne : le rendu complet réussit.
    const { conteneur } = conteneurAvecTemoin();
    const resultat = rendre(pilote, documentQuiLeveAuAppel(total + 1), conteneur);
    assert.strictEqual(resultat.ok, true, "sans panne le rendu doit réussir : " + JSON.stringify(resultat.erreurs));
    assert.strictEqual(conteneur.enfants.length, 1 + pilote.blocs.length, "un nœud par bloc, plus le témoin");
});

/* ============ F. Un seul espace d'`id` (C1-T7) : le registre, ses genres, ses paires ============ */

const CLE_PARTAGEE = "cle-partagee";

/**
 * Les genres d'`id`, un par façon dont une clé du schéma devient (ou, pour la
 * grille, reste unique comme) un `id`. `expression` est ce que le rendu passe à
 * `setAttribute("id", …)` : la garde F1 la relit dans `rendu.js`, donc un
 * nouveau site d'`id` sans genre ici fait rougir la suite en le nommant. `bloc(cle, i)`
 * rend le bloc d'index `i` qui déclare `cle` ; `emplacement(i)` est le texte
 * que le refus doit citer pour lui.
 */
const GENRES_D_ID = {
    "bloc": {
        expression: "bloc.cle",
        bloc: function (cle) { return { cle: cle, champs: [] }; },
        emplacement: function (i) { return "bloc d'index " + i; }
    },
    "titre": {
        expression: "bloc.titre_cle",
        bloc: function (cle, i) { return { cle: "b" + i, titre: "T", titre_cle: cle, champs: [] }; },
        emplacement: function (i) { return "titre du bloc d'index " + i; }
    },
    "champ": {
        expression: "champ.cle",
        bloc: function (cle, i) { return { cle: "b" + i, champs: [{ type: "texte", cle: cle, libelle: "T :" }] }; },
        emplacement: function (i) { return "bloc " + i + ", champ 0"; }
    },
    "option": {
        expression: "option.cle",
        bloc: function (cle, i) { return { cle: "b" + i, champs: [champRadio(cle, "o" + i)] }; },
        emplacement: function (i) { return "bloc " + i + ", champ 0, option 0"; }
    },
    "cellule": {
        expression: "cleCellule(champ, ligne, colonne)",
        // La clé d'une cellule est « grille__ligne__colonne » (règle 17 : pas de « _ » dans une clé de grille).
        cle: "gk__l__c",
        bloc: function (cle, i) {
            return { cle: "b" + i, champs: [{ type: "grille", cle: "gk", libelle: "", colonnes: [{ cle: "c", libelle: "C", nature: "case" }], lignes: [{ cle: "l", libelle: "L" }] }] };
        },
        emplacement: function (i) { return "bloc " + i + ", champ 0, ligne l, colonne c"; }
    },
    // Pas un `id` du DOM (la table porte celui de son bloc), mais une clé qui doit
    // rester unique dans le document (règle 17) : elle est donc au registre.
    "grille": {
        expression: null,
        cle: "gk",
        bloc: function (cle, i) {
            return { cle: "b" + i, champs: [{ type: "grille", cle: cle, libelle: "", colonnes: [{ cle: "c" + i, libelle: "C", nature: "case" }], lignes: [{ cle: "l", libelle: "L" }] }] };
        },
        emplacement: function (i) { return "bloc " + i + ", champ 0"; }
    }
};

cas("F1 : chaque site `setAttribute(\"id\", …)` de rendu.js appartient à un genre du registre, et chaque genre à un site", () => {
    const vues = new Set();
    sourceMoteur.split("\n").forEach(function (ligne) {
        if (/^\s*(\*|\/\/)/.test(ligne)) return;
        const m = /setAttribute\("id",\s*(.+)\);\s*$/.exec(ligne);
        if (m) vues.add(m[1]);
    });
    assert.ok(vues.size > 0, "aucun site setAttribute(\"id\") trouvé : la garde ne garde rien");
    const declarees = Object.keys(GENRES_D_ID).map(function (g) { return GENRES_D_ID[g].expression; })
        .filter(function (e) { return e !== null; });
    exigerEnsemblesEgaux("les expressions d'id de rendu.js", Array.from(vues), "les genres de GENRES_D_ID", declarees);
});

cas("F2 (A1) : le schéma du pilote, son miroir, chaque recette et chaque fragment restent acceptés", () => {
    const composeur = require(path.join(RACINE, "outils", "composer-schema.js"));
    const sources = [
        ["clients/cabinet-01/schema.json", JSON.parse(lireNormalise(path.join(RACINE, "clients", "cabinet-01", "schema.json")))],
        ["formulaire/schema.json", JSON.parse(lireNormalise(CHEMIN_SCHEMA_PROD))]
    ];
    const recettes = fs.readdirSync(path.join(RACINE, "templates")).filter(function (n) { return /\.json$/.test(n); });
    assert.ok(recettes.length >= 2, "templates/ doit contenir au moins deux recettes, lu : " + recettes.join(", "));
    recettes.forEach(function (nom) {
        const resultat = composeur.composer(path.join(RACINE, "templates", nom));
        assert.deepStrictEqual(resultat.refus, [], "recette " + nom + " refusée");
        sources.push(["templates/" + nom, resultat.schema]);
    });
    const fragments = fs.readdirSync(path.join(RACINE, "blocs")).filter(function (n) { return /\.json$/.test(n); });
    assert.ok(fragments.length >= 9, "blocs/ doit contenir au moins neuf fragments, lu : " + fragments.length);
    fragments.forEach(function (nom) {
        const lu = composeur.lireFragment(nom.replace(/\.json$/, ""));
        assert.deepStrictEqual(lu.refus, [], "fragment " + nom + " illisible");
        sources.push(["blocs/" + nom, { version_schema: 2, blocs: lu.fragment.blocs }]);
    });
    sources.forEach(function (source) {
        assert.deepStrictEqual(Array.from(validerSchema(source[1])), [], source[0] + " doit rester accepté");
        rendreSchema(source[1], source[0]); // A3 : aucun id en double dans le DOM rendu
    });
});

// A2 : chaque paire de genres (y compris deux fois le même) est refusée, et le
// refus nomme les deux emplacements. La paire cellule/grille est impossible à
// construire : une clé de cellule contient « __ », une clé de grille jamais
// (règle 17), elles ne peuvent pas être égales.
const NOMS_GENRES = Object.keys(GENRES_D_ID);
NOMS_GENRES.forEach(function (premier, indexPremier) {
    NOMS_GENRES.slice(indexPremier).forEach(function (second) {
        const ensemble = [premier, second];
        if (ensemble.indexOf("cellule") !== -1 && ensemble.indexOf("grille") !== -1) return;
        cas("F3 (A2) : collision d'id entre « " + premier + " » et « " + second + " » refusée, deux emplacements nommés", () => {
            const cle = GENRES_D_ID[premier].cle || GENRES_D_ID[second].cle || CLE_PARTAGEE;
            const schema = { version_schema: 2, blocs: [
                GENRES_D_ID[premier].bloc(cle, 0),
                GENRES_D_ID[second].bloc(cle, 1)
            ] };
            const messages = Array.from(validerSchema(schema)).filter(function (m) { return m.indexOf("dupliquée") !== -1; });
            const e0 = GENRES_D_ID[premier].emplacement(0), e1 = GENRES_D_ID[second].emplacement(1);
            const citant = messages.filter(function (m) {
                return m.indexOf(cle) !== -1 && m.indexOf(e0) !== -1 && m.indexOf(e1) !== -1;
            });
            assert.ok(citant.length >= 1, "aucun refus ne nomme la clé « " + cle + " » et les deux emplacements « " + e0
                + " » et « " + e1 + " » ; refus lus : " + JSON.stringify(messages));
            exigerRefus(schema, ["dupliquée", cle, e0, e1], premier + "/" + second);
        });
    });
});

cas("F4 : l'ordre des blocs ne change pas le refus (clé de bloc partagée avec un champ, avant ou après)", () => {
    const champ = GENRES_D_ID.champ.bloc(CLE_PARTAGEE, 0);
    const bloc = GENRES_D_ID.bloc.bloc(CLE_PARTAGEE, 1);
    [[champ, bloc], [bloc, champ]].forEach(function (blocs) {
        const messages = Array.from(validerSchema(schemaV1(blocs.map(cloner))));
        assert.strictEqual(messages.filter(function (m) { return m.indexOf("dupliquée") !== -1; }).length, 1,
            "exactement un refus de collision : " + JSON.stringify(messages));
    });
});

cas("F5 : un titre_cle que le rendu n'émet pas (sans titre, ou sur une table) ne bloque pas une clé identique", () => {
    // Le DOM n'aura qu'un seul élément de cette clé : refuser serait refuser un schéma juste.
    const sansTitre = schemaV1([{ cle: "a", titre_cle: CLE_PARTAGEE, champs: [] }, blocTexte("b", CLE_PARTAGEE)]);
    rendreSchema(sansTitre, "titre_cle sans titre");
    const surTable = schemaV1([
        { cle: "t", titre: "T", titre_cle: CLE_PARTAGEE, champs: [champTableau()] },
        blocTexte("b", CLE_PARTAGEE)
    ]);
    rendreSchema(surTable, "titre_cle sur un bloc-tableau");
});

console.log("\n" + nbCas + " cas joués, " + echecs.length + " en échec.");
if (echecs.length > 0) {
    console.log("Échecs : " + echecs.join(" ; "));
    process.exit(1);
}
console.log("Tout est vert.");
