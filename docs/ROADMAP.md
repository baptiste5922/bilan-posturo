# Feuille de route V1 → V2

> **Objet.** Décrire, tâche par tâche, le travail qui sépare la V1 (un cabinet,
> installation manuelle, formulaire écrit à la main) de la **V2 « industrialisée »**
> définie en section 7 de `docs/projection.md` : installateur, moteur à schéma,
> mises à jour signées, diagnostic à distance, support.
>
> **Document de travail interne.** Il s'appuie sur `docs/projection.md`, dont il
> est la traduction opérationnelle. La projection dit *pourquoi* ; cette feuille
> de route dit *quoi faire, dans quel ordre, et comment savoir que c'est fini*.

**Dernière mise à jour :** 19 octobre 2026
**État de départ :** V1 en production chez un cabinet depuis deux mois.

> **Décisions métier du 3 novembre 2026** (Baptiste), reportées dans les
> tâches concernées :
> 1. **Pas de tunnel de support.** Le support passe par `technique.log` envoyé
>    par courriel et par une séance d'assistance ouverte par le praticien.
>    C4-T5 sort de la V2.
> 2. **Mises à jour tirées et signées** : le PC vérifie GitHub Releases et
>    n'installe qu'un paquet signé (C5, plan inchangé).
> 3. **Licence expirée : délai de grâce, puis export bloqué.** Trente jours de
>    bandeau, puis la saisie reste possible mais l'export est refusé. Jamais
>    d'arrêt du serveur, et jamais un bilan déjà produit n'est touché (C8-T1).
> 4. **Évolutions après livraison : une révision annuelle**, incluse dans
>    l'abonnement ; une urgence se facture à part (C9-T3).
>
> **Premier prospect hors cabinet pilote (novembre 2026)** : un formateur en
> posturologie, à installer à distance. Sa fiche impose un type `grille` que
> le vocabulaire n'a pas (C1-T6), et la relecture des scripts d'installation
> pour l'installer à distance a mis en évidence un défaut probable (C3-T3a).

---

## Sommaire

| Chantier | Intitulé | Verrou levé | Bloque la vente ? |
|---|---|---|---|
| [C0](#c0--cadre-juridique-et-licence) | Cadre juridique et licence | n°5 | **Oui, en amont de tout** |
| [C1](#c1--moteur-de-formulaire-à-schéma) | Moteur de formulaire à schéma | n°2 | **Oui** |
| [C2](#c2--identité-du-cabinet-en-configuration) | Identité du cabinet en configuration | n°2 | **Oui** |
| [C3](#c3--adressage-certificat-et-installateur) | Adressage, certificat et installateur | n°1 | **Oui** |
| [C4](#c4--observabilité-et-support-à-distance) | Observabilité et support à distance | n°4 | Oui (marge) |
| [C5](#c5--mises-à-jour-signées) | Mises à jour signées | n°3 | **Oui** |
| [C6](#c6--durcissement-de-sécurité) | Durcissement de sécurité | n°7 | Non |
| [C7](#c7--filet-de-tests) | Filet de tests | — | Non (mais pilote la marge) |
| [C8](#c8--mécanisme-de-licence-dabonnement) | Mécanisme de licence d'abonnement | — | Oui (facturation) |
| [C9](#c9--atelier-de-fabrication-dun-client) | Atelier de fabrication d'un client | — | Oui (plafond de croissance) |
| [C10](#c10--hors-périmètre-v2) | Hors périmètre V2 | — | — |

**Définition de « V2 livrée » :** un cabinet inconnu peut être installé en moins
de deux heures sans qu'un certificat racine soit manipulé à la main, son
formulaire est décrit par un fichier de schéma et non par du HTML sur mesure, un
correctif se propage à tout le parc sans déplacement, et une panne se diagnostique
à distance sans jamais lire une donnée de santé.

---

## Conventions

- **ID de tâche** : `C<chantier>-T<numéro>`. Il sert de nom de branche
  (`c1-t3-moteur-rendu`), de nom de contrat (`docs/contrats/C1-T3.md`) et de
  préfixe de message de commit.
- **Effort** : S = moins d'une demi-journée, M = 1 à 3 jours, L = 1 à 2 semaines,
  XL = au-delà, à découper avant d'être attaqué.
- **Critères d'acceptation** : rédigés pour être vérifiables sans interprétation.
  Une tâche dont les critères ne sont pas tous verts n'est pas livrée.
- **Process** : le niveau de chaîne à appliquer à la tâche, défini ci-dessous.
  Il est fixé une fois pour toutes ici et ne se renégocie pas au moment de coder.

### Les trois niveaux de process

La chaîne complète — contrat, implémentation, audit, revue, clôture — a été
écrite pour les tâches qui peuvent casser une consultation ou ouvrir une faille.
L'appliquer à l'écriture d'un document commercial coûte une session entière pour
rien. Chaque tâche porte donc un niveau, choisi sur une seule question :
**qu'est-ce qui se passe si c'est faux ?**

| Niveau | Chaîne | Pour quoi |
|---|---|---|
| **Direct** | Une consigne, l'implémentation, une vérification humaine. Pas de contrat, pas d'agent. | Documents, décisions, procédures, tests seuls, outillage hors production. Si c'est faux, on le voit et on le réécrit. |
| **Allégé** | Contrat court (périmètre + critères, pas de plan détaillé) → implémentation → tests. La revue est faite dans la foulée, sans agent séparé. | Code qui ne touche ni l'authentification, ni les données de santé, ni le formulaire de production. Si c'est faux, un test le voit. |
| **Allégé + audit** | Idem, plus l'auditeur de sécurité sur **un point nommé** dans le contrat. | Petites tâches de sécurité dont l'enjeu tient en une phrase : remontée de répertoire, purge de fichiers, validation d'entrée. L'audit cible, il ne balaie pas. |
| **Complet** | `/lancer-tache` → `/implementer-tache` (audit compris) → `/revue-code` → `/cloture-projet`. | Serveur, authentification, cryptographie, journalisation, formulaire de production, code installé chez un client. Si c'est faux, un cabinet s'en aperçoit avant nous. |

Trois règles qui ne se discutent pas :

1. **On peut monter de niveau en cours de route, jamais descendre.** Une tâche
   « Direct » qui se révèle toucher le serveur s'arrête et repart en contrat.
2. **Tout ce qui est marqué Complet le reste**, même si la modification paraît
   tenir en trois lignes le jour venu. C'est précisément là que la V1 a produit
   ses pièges.
3. **Le niveau ne change pas l'exigence de tests.** Il change qui écrit le
   cadrage et combien d'agents relisent — pas le fait qu'une tâche livrée soit
   verte en intégration continue.

**Répartition.** Sur les 33 tâches restantes : 9 en Direct, 7 en Allégé,
5 en Allégé + audit, 12 en Complet. La moitié du reste à faire n'a jamais eu
besoin de la chaîne complète.

---

## C0 — Cadre juridique et licence

**Pourquoi d'abord.** Chaque semaine de développement passée sous licence MIT
agrandit la base de code que n'importe qui — y compris un concurrent — pourra
reprendre et vendre. Le dépôt est public : ce qui est déjà publié sous MIT le
reste définitivement. Ce chantier ne produit presque pas de code, et il
conditionne la valeur de tout le reste.

### C0-T1 — Trancher la licence des développements à venir

> **État : livré le 14 octobre 2026.** BUSL 1.1 retenue, `Change License`
> MIT, `Change Date` 2030-10-14. Commit frontière `9339ee9`, étiqueté
> `frontiere-mit` et poussé. Les 17 critères sont vérifiés. Contrat,
> audit et revue : `docs/contrats/C0-T1.md`, `docs/audits/C0-T1.md`,
> `docs/revues/C0-T1.md`. Reste à faire relire l'`Additional Use Grant`
> par un conseil, groupé avec C0-T2.

- **Effort :** S (décision) + S (mise en œuvre)
- **Dépendances :** aucune
- **Périmètre :** `LICENSE`, `README.md`, en-têtes de fichiers, `package.json`
- **Travail :**
  1. Arrêter le modèle : (a) rester MIT et vendre le service ; (b) passer en
     source-available non concurrentielle (BUSL, PolyForm Noncommercial) pour la
     suite ; (c) fermer le dépôt et ne publier qu'un paquet binaire.
  2. Figer un **commit frontière** et le documenter : « tout ce qui précède
     `<sha>` reste MIT ».
  3. Si changement : nouveau `LICENSE`, `LICENSE-MIT-HISTORIQUE` conservé, section
     « Licence » du `README.md` réécrite, `license` de `package.json` mis à jour.
  4. Vérifier la compatibilité des dépendances vendorisées (jsPDF MIT, html2canvas
     MIT) : aucune ne s'oppose à un durcissement du code propre.
- **Critères d'acceptation :**
  - `LICENSE` décrit sans ambiguïté ce qui est permis à un tiers commercial.
  - Le commit frontière est nommé dans `README.md`.
  - Aucun fichier ne porte deux mentions de licence contradictoires.
- **Risque :** un durcissement rétroactif est impossible ; décider tard coûte
  définitivement.

### C0-T2 — Contrat de sous-traitance et registre

> **État : modèles rédigés le 15 décembre 2026**, dans `docs/juridique/`, ignoré par
> Git (le dépôt est public : le dossier ne vit que sur le poste de l'éditeur, à
> sauvegarder hors du dépôt). Points 1 à 4 écrits : contrat art. 28 (aucun
> sous-traitant ultérieur par défaut, Tailscale étant sorti de la V2 ; seul candidat,
> l'outil de séance d'assistance s'il fait transiter l'écran), registre art. 30.2 avec
> journal des interventions, notice et phrase du prestataire de maintenance, CGV
> (révision annuelle de C9-T3, grâce puis export refusé de C8-T1). Les reprises
> demandées par C4-T2 (« six mois de 30 jours, moins un jour, serveur en marche »,
> barrière au rang 1) et par C5-T2 (« seul flux sortant : du code public ») y sont.
> **Durée des journaux : un nombre**, écrit à l'identique au contrat (art. 8) et aux
> CGV (art. 7.2), égal à `CONSERVATION_MOIS_DEFAUT` : `tests/test_juridique.py`, mis
> en échec par quatre mutations, sous `-O`. **Reste le point 5** : la relecture par
> un conseil, questions prêtes dans `docs/juridique/05-questions-au-conseil.md` ; la
> tâche se coche après.

- **Effort :** M (dont une grande part hors code)
- **Process :** Direct — hors code ; la relecture par un conseil tient lieu de revue.
- **Dépendances :** C0-T1
- **Périmètre :** `docs/juridique/` (nouveau dossier, non versionné publiquement
  si le dépôt reste ouvert)
- **Travail :**
  1. Contrat de sous-traitance art. 28 RGPD, mentionnant nommément les
     sous-traitants ultérieurs (Tailscale, et lui seul si rien d'autre ne sort).
  2. Registre de sous-traitant art. 30.2 — une page.
  3. Notice de traitement remise au cabinet, incluant la phrase sur l'accès du
     prestataire de maintenance.
  4. CGU/CGV avec la durée de conservation de `journal.log` chiffrée en mois.
  5. Faire confirmer par un DPO l'exigibilité de l'AIPD pour un libéral seul.
- **Critères d'acceptation :**
  - Un cabinet peut signer sans que l'on ait à rédiger quoi que ce soit de plus.
  - La durée de conservation des journaux est un nombre, écrite au même endroit
    dans le contrat et dans le code (C4-T2).
- **Risque :** sans ce contrat, la non-conformité est la plus facile à constater
  lors d'un contrôle.

---

## C1 — Moteur de formulaire à schéma

**Pourquoi.** `formulaire/index.html` compte 388 lignes de HTML écrit à la main
pour une praticienne : 29 blocs, 45 champs logiques et 4 images annotables
identifiés (inventaire C1-T1), l'identité du cabinet en dur lignes 72-75.
Face au deuxième cabinet, les deux seules réponses possibles sans moteur sont
mauvaises : imposer le template (on devient le Cegedim que l'on
dénonce) ou maintenir un HTML par client (10 clients = 10 divergences, et le
premier correctif de pagination devient impossible à propager).

**Cible.** Un moteur unique, N descriptions. `schema.json` décrit les sections,
les champs et les images annotables ; `theme.json` décrit la palette, le logo et
l'en-tête ; le moteur de rendu, identique chez tous les clients, produit le DOM.

### C1-T1 — Inventorier le formulaire existant et en déduire le vocabulaire de schéma

> **État : livré le 15 octobre 2026.** `docs/schema-formulaire.md` inventorie
> les 29 blocs, 45 champs logiques et 4 images annotables de `#form-bilan`
> (contre l'estimation initiale de 17 blocs et d'une petite centaine de
> champs). Jeu fermé de sept types (`texte`, `zone-texte`, `date`, `case`,
> `radio`, `tableau`, `image-annotable`), trois types écartés et justifiés
> (`nombre`, `liste`, `paragraphe`), clés de brouillon reprises à l'identique
> des `id` actuels, fautes et accents compris — aucune table de
> correspondance. Les 13 critères sont vérifiés, dont les mises en échec
> délibérées (retrait d'une ligne de champ, retrait d'une justification,
> image annotable surnuméraire, attribut non guillemeté).
> `tests/test_inventaire_formulaire.js` (6 groupes) couvre la bijection clés
> HTML ↔ inventaire — avec recomptage des 29 blocs et des 4 images dans le
> HTML à chaque exécution, et contrôle de leur ordre —, la version du format,
> un exemple JSON par type, l'absence de type écarté dans un exemple, les
> justifications, et l'exhaustivité des clés gelées, conteneur `#form-bilan`
> compris. Un pas d'intégration continue vérifie en outre qu'aucune
> coordonnée du cabinet n'est recopiée dans les documents de la tâche. Aucun
> octet de `formulaire/` ni `serveur/` modifié. Contrat :
> `docs/contrats/C1-T1.md` ; audit : `docs/audits/C1-T1.md` (CONFORME) ;
> revue : `docs/revues/C1-T1.md` (une contradiction interne sur le titre du
> bloc 2, corrigée : un titre de bloc est une donnée du schéma, jamais du
> thème).

- **Effort :** M
- **Dépendances :** aucune
- **Périmètre :** `docs/schema-formulaire.md` (spécification), lecture de
  `formulaire/index.html`
- **Travail :**
  1. Lister les blocs et les champs du formulaire (une première estimation,
     révisée par l'inventaire, en comptait 17 et une petite centaine), avec
     pour chacun : type (`texte`, `nombre`, `date`, `case`, `radio`, `liste`, `zone-texte`,
     `image-annotable`, `paragraphe`, `tableau`), libellé, nom de clé, valeurs
     possibles, largeur, groupement.
  2. En déduire le **jeu minimal de types** qui couvre 100 % de l'existant. Tout
     type ajouté « au cas où » est à refuser : il devra être maintenu chez tous
     les clients.
  3. Écrire la spécification du schéma : structure, champs obligatoires, valeurs
     par défaut, règles de validation, numéro de version du format.
  4. Décider des **clés stables** : la clé d'un champ sert de nom dans le
     brouillon `localStorage` et devra survivre aux évolutions du schéma.
- **Critères d'acceptation :**
  - Aucun élément du formulaire actuel n'est « non exprimable » dans le schéma.
  - La spécification tient en un document relu, avec un exemple complet par type.
  - Le format porte un numéro de version dès la première ligne.
- **Risque :** un vocabulaire trop riche transforme le moteur en langage de
  programmation. Le plafond du sur-mesure se pose ici, pas plus tard.

### C1-T2 — Extraire les couleurs en tokens uniques

> **État : livré le 14 octobre 2026, sous réserve du contrôle visuel.**
> Cinq tokens, 36 littéraux remplacés, lecture par `getComputedStyle` à
> chaque génération de PDF. 15 des 18 critères sont vérifiés, **dont les deux
> critères de changement de thème**, confirmés par Baptiste le 14 octobre :
> forcer `--fond` rend magenta le fond de l'écran et la marge du PDF, forcer
> `--texte` rend rouge le numéro de page. Les deux chemins — html2canvas pour
> le fond, `setTextColor` pour le texte — sont donc validés, ce qui lève le
> seul point susceptible de faire échouer la tâche. Reste à produire le jeu de
> référence visuelle de la V1 — quatre fichiers, à faire **avant** C1-T3, qui
> rend la V1 inobservable : `docs/references-visuelles/LISEZMOI.md`. La
> comparaison avant/après C1-T2 qu'annonçait ce document est sans objet depuis
> le contrôle de thème, et a été retirée le 15 octobre.

- **Effort :** S
- **Dépendances :** aucune (peut partir en premier, gain immédiat)
- **Périmètre :** `formulaire/style.css`, `formulaire/script.js`,
  `formulaire/index.html`
- **Travail :**
  1. La palette est aujourd'hui en dur **et dupliquée** : `#cec1a3` dans
     `style.css:2` et `style.css:14`, `#8C6D53` à huit endroits du CSS, les mêmes
     valeurs redéclarées dans `script.js:11-14` (`FOND`, `FOND_RGB`,
     `TEXTE_RGB`), et `#8C6D53` une neuvième fois en style inline dans
     `index.html:26`.
  2. Définir les tokens sur `:root` (`--fond`, `--accent`, `--texte`, …) et
     remplacer toutes les occurrences CSS.
  3. Supprimer le style inline du bouton d'export, qui passe dans une classe.
  4. Côté PDF, lire les tokens via `getComputedStyle(document.documentElement)`
     et convertir en RGB : `FOND_RGB` et `TEXTE_RGB` ne sont plus écrits à la
     main. Une seule source de vérité.
- **Critères d'acceptation :**
  - `grep -E '#(cec1a3|8C6D53|3B4133)' formulaire/` ne renvoie plus que la
    définition des tokens.
  - Changer un token change simultanément l'écran et la couleur de marge du PDF.
  - Un PDF généré avant et après la bascule est visuellement identique.
- **Risque :** un PDF sortant aux couleurs du cabinet précédent est le genre de
  défaut qui se voit chez le client et pas en test.

### C1-T3 — Moteur de rendu du schéma

> **État : étapes 1 à 8 livrées le 15 octobre 2026. La bascule est C1-T3b.**
> Le moteur (`formulaire/moteur/rendu.js`), son validateur et le schéma de
> production (`formulaire/schema.json`, 28 blocs) existent et sont comparés
> automatiquement au formulaire V1 : `tests/test_comparaison_dom.js` vérifie
> les 29 blocs avec leur chaîne d'ancêtres, les champs, les deux tableaux et
> les 4 images, sous neuf tolérances écrites et motivées.
> **`formulaire/index.html` n'a pas été touché** — la V1 sert toujours les
> consultations — et le moteur n'est atteignable que par la page provisoire
> `formulaire/index-moteur.html`, exclue du paquet livré au cabinet.
> Audit **CONFORME** après correction de onze constats ; revue **À LIVRER**
> (0 bloquant, 0 important). 7 des 10 critères vérifiés : les trois autres
> (jeu de référence, PDF superposable, retour arrière éprouvé) exigent un
> navigateur et relèvent de C1-T3b.
> Contrat : `docs/contrats/C1-T3.md` ; audit : `docs/audits/C1-T3.md` ;
> revue : `docs/revues/C1-T3.md` ; journal des mises en échec :
> `docs/audits/C1-T3-mises-en-echec.md`.

- **Effort :** L
- **Process :** Complet — point de non-retour du chantier C1.
- **Dépendances :** C1-T1, C1-T2
- **Périmètre :** `formulaire/moteur/rendu.js` (nouveau),
  `formulaire/index.html` réduit à une coquille
- **Travail :**
  1. Charger `schema.json` et `theme.json` au démarrage, appliquer le thème aux
     tokens CSS avant le premier rendu (pas de clignotement).
  2. Construire le DOM section par section. Les `id` produits doivent respecter
     la convention actuelle : `collecterBilan()`, `restaurerBilan()` et
     `calculerPages()` reposent dessus.
  3. Conserver les classes de mise en page existantes (`bloc`, `titre_section`)
     pour que `style.css` continue de s'appliquer sans réécriture.
  4. Rendre les images annotables comme aujourd'hui, en déléguant à
     `preparerZoneDessin()`.
  5. Valider le schéma au chargement : un schéma invalide affiche une erreur
     explicite et ne produit pas un formulaire à moitié rendu.
- **Critères d'acceptation :**
  - Le schéma reproduisant le formulaire actuel produit un DOM **équivalent** :
    comparaison automatisée des `id`, types et libellés avec l'ancien HTML.
  - Un PDF généré depuis le moteur est superposable à un PDF de la V1 (contrôle
    visuel documenté, captures conservées).
  - Un champ ajouté au schéma apparaît sans toucher une ligne de JavaScript.
  - Un schéma volontairement cassé produit un message d'erreur lisible.
- **Hérité de l'audit de C1-T1** (`docs/audits/C1-T1.md`, faibles résiduelles,
  à traiter dans cette tâche) :
  - La garde d'intégration continue « aucune coordonnée du cabinet recopiée »
    est ancrée sur les **numéros** de ligne 72-75 de `formulaire/index.html`.
    C1-T3 réduit ce fichier à une coquille : la garde deviendra silencieusement
    verte. La réancrer sur le **contenu** du bloc d'identité, pas sur sa
    position, et conserver la règle « en cas d'échec, ne nommer qu'un numéro de
    ligne, jamais le contenu ».
  - La dérivation des clés gelées de `tests/test_inventaire_formulaire.js` ne
    reconnaît `getElementById` qu'en guillemets doubles (17 occurrences sur 17
    aujourd'hui). Un `getElementById('…')` en apostrophes y échapperait.
  - Le chemin de refus de `lireAttribut()` recopie les attributs du tag dans le
    journal d'intégration continue, qui est public. Sans exposition réelle —
    D4 interdit le préremplissage — mais à resserrer dès que le moteur écrit
    des attributs.
  - **À trancher avant d'écrire le validateur de schéma** (relevé par l'audit,
    puis par la revue) : la règle 1 de la section 7 de
    `docs/schema-formulaire.md` refuse toute clé supplémentaire à la racine,
    alors que la règle d'évolution de sa section 5.1 admet qu'« un ajout
    purement facultatif ne change pas la version ». Les deux se contredisent
    dès qu'un attribut racine facultatif est ajouté.
- **Risque :** c'est la tâche la plus lourde du chantier et le point de
  non-retour. À ne pas démarrer avant que C1-T1 soit relu.

### C1-T3b — Basculer le formulaire de production sur le moteur

> **État : livrée le 19 octobre 2026, à un geste près.** Les trois critères
> humains ont été levés : jeu de référence produit, six pages **identiques au
> pixel près** après correction de cinq écarts de rendu, et repli éprouvé de
> bout en bout contre un vrai serveur en bac à sable — une saisie commencée sur
> le moteur se reprend sur la fiche de secours, PDF déposé compris. Reste à
> poser le favori « Formulaire — secours V1 » sur la tablette et à l'ouvrir une
> fois : ce geste demande l'appareil, le chemin qu'il emprunte est éprouvé.
> Constat : `docs/references-visuelles/CONSTAT-2026-10-19.md` ; outillage
> rejouable : `outils/reference-visuelle/`.
>
> **État antérieur, conservé pour mémoire : bascule faite dans le dépôt les
> 15-16 octobre 2026.**
> `formulaire/index.html` est une coquille de 118 lignes que le moteur remplit ;
> la V1 est conservée octet pour octet dans `formulaire/index-v1.html`, servie,
> qui est le repli de niveau 1 et le témoin des clés de brouillon dans les
> tests. Le paquet livré au cabinet contient désormais le moteur et le schéma —
> l'ancienne exclusion aurait livré un formulaire vide.
> Audit **CONFORME SOUS RÉSERVE** (0 critique, 0 élevée, 0 moyenne, 2 faibles)
> après correction de huit constats, dont un **élevé** : le message de repli se
> retirait sur la foi du rendu et non du démarrage, si bien qu'un `script.js`
> tronqué produisait un formulaire d'apparence normale qui n'écrivait aucun
> brouillon — une heure de saisie perdue sans un mot. Revue **À LIVRER**.
> **Trois critères sur douze restent à prononcer, et ils n'appartiennent qu'à
> Baptiste** : le jeu de référence visuelle (critère 1), l'essai réel du favori
> de secours sur la tablette (critère 2), la superposition des PDF (critère 11).
> **Rien ne doit partir au cabinet avant.**
> Contrat : `docs/contrats/C1-T3b.md` ; audit : `docs/audits/C1-T3b.md` ;
> revue : `docs/revues/C1-T3b.md`.

> **Ouverte le 15 octobre 2026.** C'est l'étape 9 du contrat de C1-T3,
> détachée parce que son préalable — le jeu de référence visuelle de la V1 —
> n'a pas pu être produit le jour même. **C'est le point de non-retour du
> chantier.**

- **Effort :** M
- **Dépendances :** C1-T3 étapes 1 à 8 (livrées), **et le jeu de référence
  visuelle de la V1** : `docs/references-visuelles/LISEZMOI.md`, quatre
  fichiers, à produire par Baptiste au navigateur **avant** de commencer. Après
  la bascule, le critère « PDF superposable » est définitivement invérifiable.
- **Périmètre :** `formulaire/index.html` réduit à la coquille,
  `formulaire/index-v1.html` (copie gelée du repli), `tests/test_coquille.py`,
  réancrage des groupes 1 et 6 de `tests/test_inventaire_formulaire.js` sur
  « coquille + schéma », suppression de `formulaire/index-moteur.html`.
- **Travail :** la section 6, étape 9 du contrat de C1-T3, qui reste la
  référence — y compris le favori « Formulaire — secours V1 » à poser sur la
  tablette **avant** la bascule, et l'essai réel du repli.
- **Critères d'acceptation :** les critères 1, 3 et 9 du contrat de C1-T3, non
  cochés à ce jour. Le 3 est un critère **humain**, attribué à Baptiste.
- **Hérité du réaudit de C1-T3** : les `id` de la coquille situés **hors** de
  `#form-bilan` (`btn-export`, `barre-brouillon`, `zone-messages`, les boutons
  de la barre d'outils — seize au total) ne sont protégés que par l'ordre du
  document, puisqu'ils précèdent tous `#form-bilan`. Une `cle` de schéma valant
  `btn-export` rendrait un jour le bouton d'export inerte. À inscrire comme
  contrainte, ou à ajouter à `IDS_RESERVES_COQUILLE`.
- **Reste du réaudit, faible et volontairement non traité ici** : le rappel de
  CI sur `docs/references-visuelles/` repose sur `git ls-files`, donc il ne
  parle qu'**après** le commit, alors que le risque du §4 du LISEZMOI — une
  capture d'écran montrant plus que le formulaire — est irréversible. C'est une
  fuite signalée, pas une fuite empêchée. Une vraie barrière suppose de décider
  si ces images entrent dans le dépôt ou restent hors suivi : à trancher en
  C1-T4, quand les fichiers existeront.
  **Tranché par C1-T4a (D4, 6 novembre 2026) :** les images et PDF de mesure ne
  sont **jamais** versionnés ; le pas de CI devient une erreur pour tout fichier
  autre que `.md` ou `.json` sous `docs/references-visuelles/`.
- **Risque :** une consultation cassée le lendemain matin. Le retour arrière de
  niveau 1 — un favori, aucune ligne de commande — est la seule parade qui
  compte, et il se vérifie avant la bascule, pas après.

### C1-T4 — Rendre le formulaire de production depuis un schéma

> **Scindée le 6 novembre 2026** (décision de Baptiste) : le favori de secours
> ne pourra pas être posé sur la tablette avant deux mois environ. La version
> du cabinet est archivée (`production-cabinet-01` sur `d43350a`, branche
> `maintenance-cabinet-01`, fiche `docs/production/cabinet-01.md`), et le
> développement continue sans elle :
> - **C1-T4a — Écrire le schéma du cabinet dans le dépôt.** Travail 1 :
>   `clients/cabinet-01/` complet, rendu par le moteur **identique au pixel**
>   à la V1 (outillage `outils/reference-visuelle/`), brouillon et PDF compris,
>   tests. **Aucune livraison.** Process Complet. Dépendances : C1-T3b.
>   **État : livrée le 6 novembre 2026** sur la branche `c1-t4a-schema-cabinet`
>   (contrat `docs/contrats/C1-T4a.md`, mises en échec
>   `docs/audits/C1-T4a-mises-en-echec.md`, audit `docs/audits/C1-T4a.md`
>   CONFORME après réaudit, revue `docs/revues/C1-T4a.md` À LIVRER après
>   corrections). `clients/cabinet-01/schema.json` est
>   le schéma du cabinet, gardé égal à son miroir `formulaire/schema.json` ;
>   `faire-paquet.sh <client>` le livre ; la fidélité est mesurée contre
>   `d43350a`, pas contre la seule fiche de secours.
> - **C1-T4b — Livrer au cabinet.** Travaux 2 et 3 et les deux critères
>   ci-dessous : favori posé et ouvert, une semaine de bilans réels, puis
>   suppression du HTML écrit à la main. Dépendances : C1-T4a et la visite au
>   cabinet. La version installée étant celle du 26 août, cette livraison
>   franchit tout l'écart jusqu'à `main` (voir la fiche de production).
>   **Constat de la mesure : `docs/references-visuelles/CONSTAT-2026-11-06-C1-T4a.md`**
>   — la liste de ce que la praticienne verra changer (E1 à E7, N1), la consigne
>   de retour arrière (écouler la file d'attente avant de revenir à `d43350a`),
>   et la méthode de comparaison après livraison (ensembles de variantes, pas un
>   export contre un export). **Aucune décision bloquante** n'en est née : chaque
>   écart a son document.
>   **À traiter dans C1-T4b, pour le retour arrière** (consigne F9 complétée par
>   la revue de C1-T4a) : sur une base IndexedDB passée en version 2, `d43350a`
>   échoue non seulement à relire la file (les bilans en attente ne partent
>   plus : **écouler la file avant de revenir**), mais aussi à **écrire** son
>   réglage — « Choisir le dossier… » affiche « Le dossier n'a pas pu être
>   enregistré » (`d43350a:formulaire/script.js:775-783, 797-806, 812-833`) :
>   la praticienne perd son dossier d'enregistrement sans pouvoir le rétablir
>   tant qu'elle reste sur `d43350a`. Que le dossier mémorisé se retrouve au
>   retour sur `main` n'est pas vérifié. **Ce qu'il faudrait faire (supprimer la
>   base de la tablette, ou la ramener en version 1 avec le magasin `reglages`
>   seul) est à évaluer ici, pas décidé.**
>   **G4 et l'étiquette mobile.** `tests/test_schema_client.js` lit désormais le
>   brouillon de production par le **SHA complet** `d43350a0cf20…` et non par
>   l'étiquette `production-cabinet-01`, que `docs/production/cabinet-01.md`
>   déplace à chaque installation. Une nouvelle version livrée s'**ajoute**
>   comme seconde référence de brouillon ; elle ne remplace pas celle-ci, et
>   **G4 ne doit pas être assoupli**.
>
> **Décisions du 15 décembre 2026 (Baptiste) : C1-T4b se fait à distance, vers le
> 26 décembre**, comme une **mise à niveau** du poste d'août et non comme une
> installation sur poste nu : C3-T3d/e (D1, D2, D6) ne la bloquent pas.
> - **D-P1 Assistance :** séance par *Assistance rapide* de Windows, ouverte par la
>   praticienne ; outil à nommer à l'annexe 2 du contrat de C0-T2.
> - **D-P2 Python :** réinstallé « pour tous les utilisateurs » pendant la séance
>   (voie (i) de D2, pour le pilote seul) ; la tâche SYSTEM, absente de `d43350a`,
>   est créée pour la première fois et C3-T3b refuse un Python de profil.
> - **D-P3 BitLocker :** vérifier l'édition de Windows ; Famille → dérogation écrite
>   (`-DerogationChiffrement`) ou passage à Pro, au choix de la praticienne.
> - **D-P4 Retour arrière de la tablette :** consigne, pas de code — écouler la file
>   avant de revenir à `d43350a`, puis choisir de nouveau le dossier d'enregistrement.
> - **D-P5 Mises à jour automatiques :** laissées désactivées (D-M3 inchangée) ; le
>   paquet se pose à la main ; ni clé, ni hébergeur, ni D9 requis.
> - **D-P6 Favori de secours :** posé et ouvert par la praticienne, guidée au
>   téléphone, **avant** la bascule.
> - **D-P7 Date :** un jour sans consultation le lendemain ; annoncer la purge des
>   journaux à six mois. La semaine de bilans réels suit.
> **Précisions du 17 décembre 2026 (Baptiste), après la revue de la fiche**
> (`docs/revues/C1-T4b-fiche.md`) :
> - **D-P1 :** l'Assistance rapide n'aide pas depuis un Mac (Microsoft Learn) ;
>   Baptiste aide depuis une **VM Windows** sur son Mac, compte Microsoft à l'appui.
> - **D-P2 :** Python **3.14.11** de python.org, « pour tous les utilisateurs » (la
>   3.13 n'a plus d'installeur Windows) ; la CI passe de 3.9 + 3.13 à **3.9 + 3.14**
>   sur les trois systèmes **avant** la répétition, après la fusion de C3-T3d d1.
> - **D-P4 :** au retour de niveau 2, file vide et aucun bilan en cours, puis
>   **effacer les données du site** dans le navigateur de la tablette et choisir de
>   nouveau le dossier ; à mesurer pendant la répétition (P9 de la fiche).
> - **Gel :** la répétition et le jour J se jouent sur **le même SHA**, nommé en tête
>   de la fiche ; C3-T3d d1 se fusionne avant la répétition, d2 et d3 après le jour J.
> **Fiche corrigée le 18 décembre** (`docs/production/mise-a-niveau-cabinet-01.md`, revues
> `docs/revues/C1-T4b-fiche.md` et `-fiche-2.md` : jouable en répétition) :
> - **Étiquette et gel :** étiquette légère `candidat-cabinet-01`, son SHA en tête de la
>   fiche ; paquet fabriqué une fois depuis ce SHA ; rien ne se fusionne entre la répétition
>   et le jour J (§0.1 de la fiche).
> - **D-P6 se lit ainsi :** le favori se pose **après** le démarrage du nouveau serveur et
>   avant le premier bilan réel, `index-v1.html` n'existant pas dans `d43350a` (§9).
> - **P13 était fausse :** la preuve d'inertie à 760 px n'a jamais été faite ; elle se fait
>   sur le Mac avant la répétition (§0.4), et bloque le jour J.
> **23 décembre 2026 — nouveau SHA et répétition :**
> - **Correctif décidé par Baptiste malgré le gel** (`19ee2fe`, étiquette neuve
>   `candidat-cabinet-01-b`) : le nom du PDF se lit avant la capture. Lu après, un écran
>   changé pendant l'export envoyait le bilan d'un patient sous le nom d'un autre.
> - **Fiche répétée en entier sur Windows de CI** (`docs/essais/C1-T4b-repetition-ci.md`) :
>   x64 et ARM64, retour arrière et seconde tentative compris. Huit défauts corrigés.
> - **À corriger après le jour J :** sous Windows, `serveur.py` démarre en IPv4 seul, sans
>   message, quand un autre serveur tient déjà le port 8000. La fiche le contourne (§8.1).
> **Reste à faire avant :** Assistance rapide, tablette et redémarrage réel, sur une VM ou un
> PC Windows portant la version d'août (annexe B de la fiche).
>
> C1-T5 et C9-T2 ne dépendent plus que de C1-T4a. **Rien ne part au cabinet
> avant C1-T4b.** Le texte d'origine est conservé ci-dessous.

- **Effort :** M
- **Process :** Complet — touche le formulaire de production, celui d'une consultation du lendemain.
- **Dépendances :** C1-T3
- **Périmètre :** `clients/cabinet-01/schema.json`, suppression du HTML sur mesure
  (décision D8 de C2-T1 : la convention de nommage des clients ne porte jamais
  un nom de ville).
  **Amendement (D3 de C1-T4a, 6 novembre 2026) : pas de `theme.json`.** Aucun
  code ne le lirait (le moteur ne charge que `schema.json`, décision de Baptiste
  à C1-T3), et il recopierait les cinq tokens de `:root`, source unique de la
  palette depuis C1-T2 : une seconde source, le défaut que C1-T2 a fermé. Il
  naîtra avec son premier consommateur (thème d'un deuxième cabinet, ou C2-T2
  pour le logo).
- **Travail :**
  1. Écrire le schéma du cabinet actuel, en totalité.
  2. Basculer la production dessus et faire valider un bilan réel par la
     praticienne avant de supprimer l'ancien HTML.
  3. Conserver l'ancien `index.html` en `docs/historique/` le temps d'une
     campagne de bilans, pas davantage.
- **Critères d'acceptation :**
  - La praticienne réalise une semaine de bilans sans régression signalée.
  - Le dépôt ne contient plus de HTML de formulaire écrit à la main.
- **Risque :** régression chez l'unique utilisatrice en production. Prévoir le
  retour arrière (remettre l'ancien `index.html`) comme un geste d'une minute.

### C1-T5 — Bibliothèque de blocs et templates de départ

> **État : implémentée le 6 novembre 2026** sur la branche `c1-t5-blocs`
> (contrat `docs/contrats/C1-T5.md`), **pas encore livrée** : le critère A13,
> la mesure chronométrée par l'opérateur d'atelier (Baptiste), reste à faire
> (protocole : `docs/essais/C1-T5-client-fictif.md`). Neuf fragments `blocs/*.json`
> tranchés dans le schéma du pilote, deux templates (`podologue-complet`, qui
> redonne `clients/cabinet-01/schema.json` à l'octet, et `podologue-court`),
> `outils/composer-schema.js` (Node nu), suite `tests/test_blocs.js`, garde
> « ni `blocs/` ni `templates/` dans le paquet ». Rien ne part au cabinet.
> Audit `docs/audits/C1-T5.md` (CONFORME, faible corrigé), revue
> `docs/revues/C1-T5.md` (À LIVRER) ; **fusionnée sur `main`** (`715c0b1`).
> Ne cocher « livrée » qu'avec la mesure officielle consignée.

- **Effort :** M
- **Process :** Allégé — bibliothèque de départ, rien en production.
- **Dépendances :** C1-T4a (le schéma du cabinet dans le dépôt ; la livraison
  C1-T4b n'est pas requise)
- **Périmètre :** `blocs/` (fragments de schéma réutilisables),
  `templates/podologue-complet.json`, `templates/podologue-court.json`
- **Travail :** extraire de C1-T4 les blocs réutilisables (anamnèse, examen
  clinique, empreintes, orthèses, conclusion) et composer deux ou trois
  templates de départ. Un nouveau client part d'un template, pas d'une page
  blanche.
- **Critères d'acceptation :** fabriquer le schéma d'un client fictif à partir
  d'un template prend moins d'une heure, mesuré.
- **Risque :** sans ce plafond, chaque vente devient un projet et le temps
  disponible devient le facteur limitant du chiffre d'affaires.

---

### C1-T6 — Type `grille` : cases et mesures en tableau

> **État : livrée le 4 novembre 2026** sur la branche `c1-t6-grille`, après
> audit (`docs/audits/C1-T6.md`, CONFORME SOUS RÉSERVE, réserve R1 levée) et
> revue (`docs/revues/C1-T6.md`, À LIVRER). Contrat `docs/contrats/C1-T6.md`,
> 24 critères vérifiés. Format de schéma en version 2, huitième type `grille`
> (`case` et `texte-court` ; cellules à trois états écartées par décision du
> 4 novembre). **Élargie par l'amendement A1** : `script.js` réduit à l'export
> une grille trop large, et refuse au-delà de `LARGEUR_GRILLE_REFERENCE_PX`
> (1 192 px) ; la fiche de secours reste identique au pixel. Effort réel L + M.
> **Aucune grille dans un schéma client** avant les trois conditions de
> `docs/schema-formulaire.md` (« Livrer une grille dans un schéma client »),
> dont un export d'essai **sur la tablette du client**. Rien ne part au
> cabinet : le schéma pilote reste en version 1. Suites reportées : C1-T6b.

- **Effort :** M
- **Process :** Complet — révise le format de schéma (`version_schema` 2) et
  le moteur partagé par tous les cabinets.
- **Dépendances :** C1-T3b ; ne touche pas au schéma du cabinet pilote.
- **Périmètre :** `docs/schema-formulaire.md`, `formulaire/moteur/rendu.js`,
  `formulaire/script.js` (brouillon, PDF), `tests/`
- **Pourquoi :** le type `tableau` n'admet qu'**un seul choix par ligne**. Or
  la fiche du premier prospect hors pilote est faite surtout de grilles :
  - tests posturaux sur dur et mousse, en G et en D, avec plusieurs cases
    cochées par ligne ;
  - Maddox, Maddox perceptif, MCP 2 et 3, avec des valeurs à saisir ;
  - en-têtes de colonnes groupés et cellules neutralisées.

  Ce qu'il faut savoir rendre est maquetté dans une fiche de démonstration
  écrite hors moteur, non versionnée : elle reprend la fiche du prospect.
- **Travail :**
  1. Un huitième type `grille`. Ses cellules sont de nature fermée : `case` ou
     `texte-court`. Il porte des groupes d'en-têtes et des cellules
     neutralisées.
  2. La clé de brouillon de chaque cellule est stable et dérivée de la ligne et
     de la colonne.
  3. Le format passe en version 2 du schéma, et le moteur rend toujours la
     version 1 à l'identique.
- **Critères d'acceptation :**
  - Le schéma du cabinet pilote se rend au pixel près comme avant (outillage
    `outils/reference-visuelle/`).
  - Une grille saisie se restaure depuis le brouillon et s'imprime dans le PDF.
  - Chaque garde est mise en échec par une mutation, aussi sous `-O`.

### C1-T6b — Fiabiliser l'outillage et les gardes de la grille

> **État : livrée le 5 novembre 2026** sur la branche `c1-t6b-outillage`
> (tirée de `c1-t6-grille`), après audit (`docs/audits/C1-T6b.md`, CONFORME
> au réaudit) et revue (`docs/revues/C1-T6b.md`, À LIVRER). Contrat
> `docs/contrats/C1-T6b.md`, critères 1 à 27 et 21b vérifiés (DB1 et DB2 :
> voie A). Effort réel M, process monté à Allégé + audit.
> - `cdp.js` refuse tout port qui ne refuse pas la connexion.
> - La CI clone l'historique complet, et un commit de repère absent y échoue.
> - La garde de confidentialité lit les messages de commit, les noms de
>   référence, les `src`/`href` de la fiche et **tous les blobs introduits
>   dans la plage**, avec deux exemptions ancrées sur (SHA, ligne).
> - Largeur seuil de la donnée fictive : 735 px ; la hauteur se vérifie en
>   atelier, à la largeur de la tablette du client.
>
> **Restent hors garde** : les messages d'étiquettes annotées, et une image
> de la fiche commitée en binaire. Les deux exemptions visent des SHA de
> `c1-t6-grille` : une fusion qui réécrit l'historique les rendra sans objet.

- **Effort :** S
- **Process :** Allégé — outillage et CI, rien qui parte au cabinet.
- **Dépendances :** C1-T6. À faire **avant le premier schéma client à grille**.
- **Périmètre :** `outils/reference-visuelle/cdp.js`, `.github/workflows/tests.yml`,
  `tests/test_confidentialite_prospect.py`, `docs/schema-formulaire.md`
- **Pourquoi :** constats laissés ouverts par l'audit et la revue de C1-T6,
  hors de son périmètre.
- **Travail :**
  1. `cdp.js` réutilise sans le dire un Chrome déjà en écoute sur son port, à
     une taille de fenêtre inconnue (constat R2 de l'audit : six pages au lieu
     de trois pour le bilan témoin). Refuser un Chrome qu'il n'a pas lancé, ou
     le signaler et imposer la largeur.
  2. Un cas de `tests/test_export_grille.js` (options de capture identiques à
     `1ec796c`) est sauté en CI, faute d'historique : `fetch-depth: 0` ou un
     autre moyen de le jouer partout (remarque 4 de la revue).
  3. Les messages de commit et les noms de branche ne passent sous aucune garde
     de confidentialité (constat faible de l'audit) ; les valeurs `src` et
     `href` de la fiche non plus.
  4. Sous environ 680 px de fenêtre, une grille haute et trop étroite pour être
     réduite peut être coupée entre deux pages au milieu d'une ligne (réaudit) :
     mesurer, puis borner ou documenter.
- **Critères d'acceptation :** chaque point est fermé par une garde mise en
  échec par une mutation, ou consigné comme accepté avec sa raison.

### C1-T7 — Fermer les écarts du moteur avant le premier client hors pilote

> **Ouverte le 9 décembre 2026** depuis les constats de C7-T2 (consignés sous
> C7-T2 ci-dessous). Contrat court : `docs/contrats/C1-T7.md`.
>
> **État : livrée le 9 décembre 2026** sur la branche `c1-t7-ids-moteur`.
> Un registre unique tient tous les `id` du rendu (bloc, `titre_cle` quand il est
> émis, champ, option, cellule) et la clé de grille ; toute collision est refusée
> en nommant les deux emplacements. Le pilote, les 2 recettes et les 9 fragments
> restent acceptés (cas F2). `test_moteur.js` : 159 → 184 cas. Mises en échec :
> `docs/audits/C1-T7-mises-en-echec.md`. Audit `docs/audits/C1-T7.md` : CONFORME
> (1 faible : la garde F1 ne repère que `setAttribute("id", …)` sur une ligne ;
> le comptage du DOM rattrape le reste). Observation acceptée : une clé de grille
> égale à une clé de bloc est refusée, comme la règle 17 le veut déjà.

- **Effort :** S
- **Process :** Allégé + audit — touche `validerSchema`, qui décide si le
  formulaire de production s'affiche : l'audit vérifie qu'aucun schéma existant
  n'est refusé et qu'aucun `id` dupliqué ne peut plus naître.
- **Dépendances :** C7-T2
- **Périmètre :** `formulaire/moteur/rendu.js` (validation seule),
  `tests/test_moteur.js`, `docs/schema-formulaire.md`
- **Travail :** un seul espace d'`id` pour tout le schéma (collision bloc,
  `titre_cle`, champ, cellule refusée en nommant les deux emplacements) ; règle 8
  qui nomme les deux emplacements ; commentaire « 14 règles » périmé.
  `defaut` reste hors périmètre (décision produit, voir C7-T2).
- **Critères d'acceptation :** voir le contrat.

### C1-T8 — Le type « liste » : un menu déroulant dans le moteur

> **Ouverte le 28 décembre 2026.** Contrat court : `docs/contrats/C1-T8.md`.
> Implémentée sur la branche `c1-t8-audit`, **la seule à fusionner** (`c1-t8-liste`
> s'arrête avant l'amendement A1) :
> version 3 du format, règles 21 et 22. Mises en échec :
> `docs/audits/C1-T8-mises-en-echec.md`. **Auditée** (conforme sous réserve), M1, M2
> et F1 à F4 corrigés par l'amendement A1 ; relue (`docs/revues/C1-T8.md`),
> remarques corrigées ; **essai sur une vraie tablette à faire.**

## C2 — Identité du cabinet en configuration

**Pourquoi.** Le nom, l'adresse, le courriel et le téléphone de la praticienne
sont écrits dans `formulaire/index.html:65-68`, et le logo est un fichier au nom
fixe. Tant qu'il en est ainsi, installer un deuxième cabinet veut dire éditer du
HTML.

### C2-T1 — Bloc `cabinet` dans `config.json` et route `GET /cabinet`

> **État : livrée le 3 novembre 2026**, après revue (`docs/revues/C2-T1.md`)
> et constat de rendu réel. Contrat `docs/contrats/C2-T1.md`. L'identité du cabinet
> (praticienne, adresse, courriel, téléphone) ne vit plus dans le dépôt : elle
> est saisie par `--config`, servie par la route authentifiée `GET /cabinet`,
> et lue par le formulaire au chargement. Les deux en-têtes de production sont
> vides ; l'export est refusé, pas dégradé, quand l'identité manque (D7). Le
> critère ci-dessous, qui écrivait les motifs qu'il cherchait en clair, est
> remplacé par un renvoi à `tests/test_identite_absente.py` : la feuille de
> route ne doit pas elle-même porter la donnée qu'une tâche retire ailleurs.

- **Effort :** L (requalifiée par son contrat ; annoncée M)
- **Process :** Complet — nouvelle route serveur.
- **Dépendances :** C1-T2 souhaitable
- **Périmètre :** `serveur/serveur.py`, `formulaire/script.js`, `tests/test_serveur.py`
- **Travail :**
  1. Ajouter à `CONFIG_DEFAUT` un bloc `cabinet` : `nom`, `praticien`,
     `adresse`, `courriel`, `telephone`, `logo`, `convention_nommage`.
  2. Exposer `GET /cabinet` — **authentifiée**, contrairement à `/sante` : ce
     sont des coordonnées professionnelles, mais rien n'oblige à les offrir à
     qui scanne le port. Réponse JSON, `Cache-Control: no-store`.
  3. Étendre `--config` pour saisir ces champs, avec les valeurs actuelles en
     valeurs par défaut.
  4. Côté formulaire, remplir l'en-tête depuis la réponse ; en cas d'échec,
     afficher l'en-tête vide plutôt qu'un gabarit avec les coordonnées d'un
     autre cabinet — un faux en-tête sur un document de santé est pire qu'un
     en-tête absent.
  5. **Deux en-têtes à purger, pas un** (relevé par la revue de C1-T3) :
     `formulaire/index.html` et `formulaire/index-moteur.html` portent chacun
     l'identité en dur. Le second est la page du moteur, provisoire jusqu'à la
     bascule de C1-T3b ; si elle a disparu d'ici là, il n'y en aura qu'un. Le
     critère par `grep` couvre les deux de toute façon.
- **Critères d'acceptation :**
  - `python3 -m unittest tests.test_identite_absente` passe, et passe aussi
    sous `python3 -O` ; les quatre mutations de mise en échec le font rougir
    (contrat C2-T1, étape 9). Remplace l'ancien critère, qui écrivait en clair
    les quatre coordonnées qu'il cherchait — la feuille de route ne doit pas
    être elle-même le document qui les recopie.
  - `GET /cabinet` sans identifiants renvoie 401.
  - Serveur injoignable : l'en-tête reste vide, le formulaire reste utilisable,
    et l'export PDF est refusé avec un message explicite.
  - Le nom de fichier produit par `construireNomFichier()` suit la convention
    déclarée en configuration.
- **Risque :** un bilan PDF portant l'en-tête d'un autre cabinet est un incident
  à déclarer, pas un bug.

### C2-T2 — Logo et actifs propres au client

> **État : livrée le 6 novembre 2026** sur la branche `c2-t2-logo`, après
> audit (`docs/audits/C2-T2.md`, CONFORME SOUS RÉSERVE, réserve et faible n° 2
> levés, **CONFORME** au réaudit) et revue (`docs/revues/C2-T2.md`, À LIVRER).
> Contrat `docs/contrats/C2-T2.md` (D2 amendé), 22 critères vérifiés. Effort
> réel **M** : `script.js` change, et la fiche de secours le charge ; inertie au
> pixel prouvée par ensembles d'exports
> (`docs/references-visuelles/CONSTAT-2026-11-06-C2-T2.md`). Le logo d'un
> client vit dans `formulaire/images/cabinet/`, ignoré par Git et refusé par le
> paquet ; le serveur n'accepte que ce dossier ou le défaut exact, valide au
> démarrage, et un logo refusé donne « pas de logo ». Rien ne part au cabinet.
> Suites : C6-T6 (liens symboliques suivis par le gestionnaire statique),
> C5-T2 (ne pas écraser le dossier des logos).

- **Effort :** S
- **Process :** Allégé + audit — sert un fichier depuis un chemin configuré : la remontée de répertoire est le seul vrai risque, et l'audit ne regarde qu'elle.
- **Dépendances :** C2-T1
- **Périmètre :** `formulaire/images/`, `serveur/serveur.py`
- **Travail :** servir le logo depuis un chemin déclaré en configuration, en
  respectant le filtre `EXTENSIONS_SERVIES` et sans élargir la racine web.
  Vérifier que le chemin ne permet aucune remontée hors de `formulaire/`.
- **Critères d'acceptation :** un logo déclaré hors de la racine web n'est pas
  servi et l'anomalie est journalisée ; un test couvre la tentative de remontée.

---

## C3 — Adressage, certificat et installateur

**Pourquoi.** C'est le verrou n°1, celui qui « tue le projet en silence ». Un
praticien à qui l'on demande d'installer un certificat racine dans les réglages
Android abandonne, ou le fait mal et appelle au support chaque semaine. À
40 €/mois, un appel de trente minutes consomme la marge du mois.

### C3-T1 — Décider la stratégie de nom et de certificat

> **État : livrée le 19 octobre 2026.** Voie retenue : **n°2 — IP privée fixe +
> autorité locale**, soit l'existant, conservé délibérément. Coût récurrent
> **0 €/cabinet/an** ; gestes à la charge du praticien **aucun**, en usage comme
> à l'installation. Décision écrite : `docs/adressage.md`.
>
> **Le point « qui peut tout invalider » a tranché, et contre la voie n°1 :** un
> nom public résolvant vers une adresse privée n'est pas fiable en France — les
> résolveurs IPv4 de Free le refusent, leurs IPv6 l'acceptent, donc la panne est
> intermittente. S'y ajoutent deux défauts non prévus : la voie n°1 rendait un
> usage purement local dépendant d'Internet (box en panne, plus de formulaire à
> deux mètres du PC), et publiait la liste des cabinets clients dans les journaux
> de *Certificate Transparency*. Enfin, les certificats publics passent à
> 100 jours en mars 2027 et **47 jours en mars 2029** (SC-081v3) ; une autorité
> locale installée à la main en est explicitement exemptée.
>
> **Conséquences, détaillées au §5 du document :** C3-T2 change de nature (voir
> sa note), C3-T3 garde son périmètre avec l'IP fixe et la racine comme vrais
> livrables, C3-T4 doit vérifier le **bail** DHCP et non l'adresse du jour, et
> **C4-T3 + C4-T5 deviennent moins optionnelles** — elles sont ce qui rend le
> seul coût récurrent de la voie n°2 (le remplacement de la box par l'opérateur,
> ~0,2 incident/cabinet/an) traitable à distance au lieu d'un déplacement.
> Une réserve documentée (§7) garde la voie n°1 pour un client dont les appareils
> n'admettent pas l'installation d'une autorité, avec l'essai qui tranche.

- **Effort :** M (étude), décision bloquante
- **Process :** Direct — étude et décision, aucune ligne de code.
- **Dépendances :** aucune
- **Périmètre :** `docs/adressage.md`
- **Travail :** comparer, pour chaque voie, la fiabilité constatée sur Chrome
  Android, le coût récurrent et ce qu'elle exige du praticien :
  1. **Sous-domaine réel + Let's Encrypt par challenge DNS-01**, résolvant vers
     l'IP privée. La tablette fait confiance nativement : zéro manipulation.
     Suppose un domaine, un compte DNS automatisable, et un renouvellement qui
     tourne tout seul sur le PC du cabinet.
  2. **IP statique + autorité locale** : l'existant. Fonctionne, mais impose
     l'installation du certificat racine.
  3. **mDNS `.local`** — déjà écartée faute de garantie de résolution par Chrome
     sous Android. À ne pas réinstruire sans élément nouveau.
  - Vérifier le comportement d'un sous-domaine résolvant vers une IP privée
    (rebinding DNS) sur les navigateurs visés, c'est le point qui peut tout
    invalider.
- **Critères d'acceptation :** une voie retenue, écrite, avec le coût annuel par
  cabinet et la liste des gestes restant à la charge du praticien (idéalement
  vide).
- **Risque :** se tromper ici fait refaire l'installateur entier.

### C3-T2 — Renouvellement automatique du certificat

> **Livrée le 5 décembre 2026** (C3-T2a le 4, C3-T2b le 5) : les trois critères
> d'acceptation sont tenus. Les faibles et mineurs R1 à R5 sont **levés par C3-T3c**
> (R2 décrite et figée par un test, non corrigée : contrat C3-T3c §7 D-C2) ; voir
> C3-T2b ci-dessous.
>
> **Découpée le 4 décembre 2026 en C3-T2a et C3-T2b** (contrat
> `docs/contrats/C3-T2.md`). La tâche dépassait un contrat dès qu'on
> l'instruisait : la réémission hors ligne dépend d'un choix de signature qui
> heurte « bibliothèque standard seule » (D1), et sa valeur pratique d'un choix
> sur le changement d'adresse (D2). Tranchées par Baptiste le 4 décembre :
> **D1 = (a)**, signature RSA en Python pur ; **D2 = (ii)**, un changement
> d'adresse déclenche l'**alerte**, jamais une réémission ; **D3** : avec un
> certificat expiré, le serveur démarre et alerte.
> - **C3-T2a — veille** — **livrée le 4 décembre 2026** sur la branche
>   `c3-t2a-veille-certificat`, audit CONFORME (`docs/audits/C3-T2a.md`), revue
>   À LIVRER (`docs/revues/C3-T2a.md`), 1 231 tests Python. Reste à mesurer sur
>   la VM Windows : un `adresse=changee` passager au démarrage du PC, avant le
>   bail DHCP (audit, observation). (Effort M, bas de fourchette, Complet) : ligne
>   `CERTIFICAT` dans `technique.log` au démarrage puis toutes les six heures,
>   champ `certificat_echeance` sur `/etat`, démarrage figé par des tests, mode
>   d'emploi corrigé. Porte les critères « l'échec est visible à distance avant
>   l'expiration » et « le serveur ne démarre jamais sans certificat valide
>   (comportement actuel préservé) ».
> - **C3-T2b — réémission** — **livrée le 5 décembre 2026** sur la branche
>   `c3-t2b-reemission`, audit CONFORME, revue À LIVRER, 1 428 tests Python,
>   CI verte (run 47574711554). (Contrat `docs/contrats/C3-T2b.md`, confirmé le
>   5 décembre 2026, en deux lots sur une branche : A, `serveur/certificat.py`
>   et ses tests ; B, le branchement) : réémission à J-30 par le fil périodique,
>   rechargement du contexte TLS à chaud (`get_request`), signature RSA en Python
>   pur aveuglée et vérifiée, oracle `ssl` avant la bascule, interrupteur
>   `reemission_automatique`. Porte le critère « un certificat à 7 jours de
>   l'expiration est renouvelé sans intervention ». Mises en échec :
>   `docs/audits/C3-T2b-mises-en-echec.md`.
>   Audit `docs/audits/C3-T2b.md` : CONFORME au réaudit du 5 décembre 2026.
>   **R1 à R5 : levées par C3-T3c le 13 décembre 2026** (R2 décrite et figée par un
>   test, non corrigée ; `serveur/certificat.py` ajouté à `PIECES_INDISPENSABLES`).
>   Texte d'origine conservé ci-dessous.
>   **Trois faibles versés, à traiter avant le premier renouvellement réel
>   (fin octobre 2028 au pilote), au plus tard avec C3-T3 :**
>   - **R1** : horloge revenue avant le début de l'autorité (pile du BIOS) — la
>     clé de l'autorité est lue à chaque passage avant le refus `horloge`, sans
>     limite de durée. Décider ce refus avec `autorite.crt` seul, avant d'ouvrir
>     la clé ; à défaut, le nommer au §10 du contrat.
>   - **R2** : un recul d'horloge de plus de 825 jours, resté après le début de
>     l'autorité, réémet un certificat déjà expiré, que la garde `horloge`
>     refuse ensuite de réparer à l'heure juste. Ne pas fabriquer ce que la même
>     fonction interdira de réparer ; à défaut, le décrire au §12 et dans le
>     guide (`etape=horloge` n'y est décrit que comme « horloge à plus d'un an »).
>   - **R3** : la normalisation (`abspath`, `normcase`) de la garde des noms
>     dérivés n'est mise en échec par aucun test (mutation Z8 survivante) ;
>     ajouter le cas Windows `Certificat.precedent.pem`.
>   - **Hors périmètre** : `PIECES_INDISPENSABLES` de `serveur/maj.py` ne liste
>     pas `serveur/certificat.py` ; sans conséquence au démarrage (import
>     paresseux, `etape=module`), à ajouter avec la prochaine tâche sur `maj.py`.
>   Revue `docs/revues/C3-T2b.md` : À LIVRER. Les deux remarques importantes
>   sont corrigées (`da0581e`, `35c765d`) : `/etat` porte le jeton `desactivee`
>   quand l'interrupteur est à `false`, et le retour arrière des guides pose
>   l'interrupteur avant de rendre l'ancien certificat. **Deux mineurs versés,
>   avec R1 à R3 :**
>   - **R4** : après un échec `etape=rechargement` (fichier neuf posé, contexte
>     non rechargé), `CERTIFICAT_CHARGE` garde l'ancienne empreinte et chaque
>     passage suivant écrit `etape=fichier-change`, trompeur. Mettre à jour
>     `CERTIFICAT_CHARGE` avant le rechargement, ou ne plus retenter.
>   - **R5** : `charger_certificat` relit le fichier trois fois (date de fin,
>     date de début, empreinte). Une lecture unique, si `lire_certificat` est
>     retouchée.
> Rien d'autre ne change dans cette fiche : le reste est la rédaction d'origine.

> **Reconfigurée par C3-T1 le 19 octobre 2026.** Le travail décrit ci-dessous
> suppose un client ACME DNS-01 ; la voie n°1 n'ayant pas été retenue, il n'y a
> **ni challenge, ni compte DNS, ni secret d'API** : le certificat serveur se
> réémet **hors ligne** depuis l'autorité locale, déjà présente sur le PC avec sa
> clé. Le point 4 du travail devient sans objet, et l'effort tombe de L à M.
> **Second déclencheur à ajouter, et c'est le vrai sujet : le changement
> d'adresse IP du PC**, pas seulement l'approche de l'expiration. Les trois
> critères d'acceptation restent entiers. À reprendre tel quel dans le contrat.

- **Effort :** L
- **Process :** Complet — renouvellement de certificat, en plein chemin TLS.
- **Dépendances :** C3-T1 (livrée : voie locale, voir l'encadré). Lire
  `/etat` (C4-T3) : son verdict de concordance d'adresse est le déclencheur à
  surveiller, et C3-T2 y ajoutera son propre champ. Rejouer alors le test de
  résistance du lecteur de certificat.
- **Périmètre :** `serveur/certificat.py` (nouveau), tâche planifiée
- **Travail :**
  1. Client ACME DNS-01, ou appel d'un client existant, sans ajouter de
     dépendance au serveur lui-même.
  2. Renouvellement à J-30, rechargement du contexte TLS **sans coupure** ou,
     à défaut, redémarrage hors heures d'ouverture.
  3. Alerte à J-14 si le renouvellement a échoué, visible sur la page de
     diagnostic (C4-T3).
  4. Garder le secret de l'API DNS hors de la racine web et hors du dépôt.
- **Critères d'acceptation :**
  - Un certificat à 7 jours de l'expiration est renouvelé sans intervention.
  - L'échec de renouvellement est visible à distance avant l'expiration.
  - Le serveur ne démarre jamais sans certificat valide (comportement actuel
    préservé).
- **Risque :** un certificat expiré, c'est tout un cabinet à l'arrêt un matin.

### C3-T3 — Installateur en un geste

> **Découpage du 9 décembre 2026** (contrat `docs/contrats/C3-T3.md`) : C3-T3 se
> livre en cinq tranches, chacune avec son contrat.
> - **C3-T3b — Ce que SYSTEM exécute : livrée et fusionnée dans `main` le 13 décembre
>   2026** (branche `c3-t3b-systeme` ; revue À LIVRER, `docs/revues/C3-T3b.md` ; CI verte
>   48896518763 ; 1 762 tests). Exigence n°1 ci-dessous (droits) et n°2 (plus de clic
>   droit), plus les vérifications « port libre », « `dossier_pdf` inscriptible
>   par SYSTEM » (tâche jetable `BilanPosturo-Sonde`) et « `/sante` répond avec le
>   certificat de l'autorité du cabinet ». Module `serveur/installation.py`. **Restent à
>   faire par Baptiste :** l'essai sur une VM Windows propre (critère 8.11, fiche
>   `docs/essais/C3-T3a-windows.md`) ; **le paquet ne part pas au prospect avant lui.**
>   Audits : `docs/audits/C3-T3b.md`, `docs/audits/C3-T3b-mises-en-echec.md`.
>   Audit **NON CONFORME** au premier tour (1 élevé : les parents du dossier de
>   l'application n'étaient pas contrôlés ; 3 moyens, 3 faibles), **CONFORME** au
>   réaudit du 11 décembre 2026 (CI verte 48816083043). **Deux faibles restaient, et
>   C3-T3d1 les a traités (18 décembre 2026) :** (F1) `demarrer-serveur.bat` jugeait
>   l'élévation par `net session`, qui échoue aussi service Serveur désactivé : une
>   console élevée passait alors pour non élevée et lançait le Python du PATH — il juge
>   désormais le niveau d'intégrité du jeton ; (F2) un lien, une jonction ou un point de
>   montage dans le chemin de la racine n'était pas refusé — `controler_parents_de_la_racine`
>   le refuse, ancêtres compris, avant toute lecture de droits. **Restent à éprouver sur la
>   VM de 8.11** (fiche `docs/essais/C3-T3d-windows.md`, §3 et §4), pas à coder.
> - **C3-T3c — Réserves du certificat : livrée et fusionnée dans `main` le 13 décembre
>   2026** (branche `c3-t3c-reserves-certificat`, contrat `docs/contrats/C3-T3c.md`, mises en
>   échec `docs/audits/C3-T3c-mises-en-echec.md`, M1 à M14). Audit `docs/audits/C3-T3c.md` :
>   CONFORME ; revue `docs/revues/C3-T3c.md` : À LIVRER (5 mineurs, repris) ; CI verte
>   49103695710 sur la branche (dernier run vert consigné dans
>   `docs/essais/C3-T3c-avancement.md`) ; 1 781 tests. R1 (le refus
>   « horloge » décidé avant d'ouvrir la clé de l'autorité), R3 (la garde des noms
>   dérivés éprouvée), R4 (un certificat posé et non rechargé est rechargé au passage
>   suivant), R5 (`charger_certificat` en une seule ouverture) levées ; R2 (recul
>   d'horloge de plus de trois ans) décrite dans les deux guides et figée par un test ;
>   `serveur/certificat.py` ajouté à `PIECES_INDISPENSABLES`.
> - **C3-T3d1 — Reliquats et Python embarqué : livrée sur la branche
>   `c3-t3d1-reliquats-python-embarque`, audit CONFORME (`docs/audits/C3-T3d1.md`), revue
>   `docs/revues/C3-T3d1.md` : à livrer après corrections mineures (reprises le 18 décembre) ;
>   à fusionner AVANT la répétition sur VM du pilote**
>   (contrat `docs/contrats/C3-T3d.md`, avancement `docs/essais/C3-T3d1-avancement.md`, mises
>   en échec `docs/audits/C3-T3d1-mises-en-echec.md`). F1 et F2 de C3-T3b traitées ;
>   `installation.py` et `generer_autorite.py` dans `PIECES_INDISPENSABLES` ; Python 3.14.11
>   embarqué épinglé (`outils/installateur/epingles.json`) ; `preparer-poste.ps1` étapes 0 à 2 ;
>   `serveur.py` insère son dossier dans `sys.path`. **Règle de calendrier : ne pas fusionner
>   d1 entre la répétition sur VM de la mise à niveau du pilote et cette mise à niveau.**
>   La coche de C3-T3d attend d2 et d3. **Reliquats de la revue, à traiter avec d2 (non
>   corrigés en d1) :** (M4) toute la CI Windows dépend de python.org (pas « Fetch pinned
>   embedded Python » : `rapatrier` sans cache ni reprise ; un à-coup réseau rougit les deux jobs
>   Windows avant « Run tests »), à régler par un `actions/cache` sur
>   `hashFiles('outils/installateur/epingles.json')` ou une relance unique du pas, **avant**
>   que d2 y ajoute les roues de `cryptography` ; (remarque de l'implémenteur) les autres
>   classes Windows des tests lancent encore Windows PowerShell 5.1 avec le `PSModulePath` de
>   PowerShell 7 hérité ; seuls les lancements de `preparer-poste.ps1` et du test F1 le retirent
>   (`environnement_windows_powershell`) : à étendre dès qu'un script y utilise un cmdlet de
>   `Microsoft.PowerShell.Utility`.
> - **C3-T3d2 — Adresse, certificat, magasin : livrée sur la branche
>   `c3-t3d2-adresse-certificat` (20 décembre 2026), NON fusionnée : elle attend la mise à
>   niveau du pilote (étiquette `candidat-cabinet-01`, contrat §11).** `preparer-poste.ps1`
>   étapes 3 et 5 à 9 ; `installation.py certificat --adresse` (roues épinglées de `cryptography`
>   extraites à la racine protégée, générateur en processus fils, dossier effacé en `finally`) ;
>   autorité neuve à contraintes de nom critiques (réseaux privés et bouclage) ; autorité dans
>   `Cert:\LocalMachine\Root`, zéro `CurrentUser`. Mises en échec :
>   `docs/audits/C3-T3d2-mises-en-echec.md` ; fiche : `docs/essais/C3-T3d-windows.md` §6 (Chrome,
>   Edge, tablette réelle : 8.d2.8, à jouer). M4 de la revue de d1 réglé (cache et trois essais) et
>   `PSModulePath` retiré par défaut. **Reste, hors périmètre de d2 :**
>   `docs/production/mise-a-niveau-cabinet-01.md`, ligne 1314 (gelée pour le jour J, non touchée),
>   cite encore `CurrentUser\Root` ; **à corriger après la mise à niveau du pilote**. `README.md`
>   est corrigé (20 décembre).
>   **Audit de d2 (`docs/audits/C3-T3d2.md`, CONFORME SOUS RÉSERVE) : les deux constats sont
>   corrigés sur la branche** : `fournitures\` est désormais réservé aux administrateurs par
>   `proteger-racine` (et relu par elle) **et** jugé par `certificat` avant toute lecture
>   (propriétaire, droits, liens, racine et parents) ; les clés neuves sont créées vides puis
>   réservées à SY et BA par `reserver_les_cles` avant que le générateur n'y écrive un octet.
>   **Observations versées, non corrigées :** (1) l'étape 8 importe sans la juger une autorité déjà
>   présente (D-d7, à relire si l'on prépare un poste depuis un dossier existant) ; (2) l'autorité
>   n'a pas d'`extendedKeyUsage` : dans `LocalMachine\Root` elle vaut pour tous les usages, la
>   contrainte de noms ne borne que les noms ; restreindre à `serverAuth` change l'autorité de
>   d2, donc à décider **après** 8.d2.8 (Chrome Android réel), pas avant ; (3) l'adresse figure
>   dans la sortie de réussite de `certificat` (`generer_autorite.py`, « Adresses déclarées ») :
>   écran seulement en d2, le journal d'installation de C3-T3e devra la filtrer (D-d11) ; (4) les
>   droits de `Pour la tablette` (hérités du Bureau public) ne sont pas mesurés : à relever sur
>   VM avec la fiche. **Corrigée** : les plages privées de `preparer-poste.ps1` ne sont plus une
>   liste tenue à la main, un test évalue le prédicat du script contre `PLAGES_PERMISES`.
>   **Réaudit (20 décembre, `a1b592d`) : CONFORME SOUS RÉSERVE, un faible reste ouvert, versé
>   ici après deux boucles.** `reserver_les_cles` crée le fichier vide aux droits hérités (lecture
>   des Utilisateurs) avant ses trois `icacls` : un programme d'une session ordinaire qui l'ouvre
>   pendant cette fenêtre garde son descripteur, et lit la clé que le générateur y écrit ensuite
>   en `O_TRUNC`. **Condition d'exploitation :** un programme déjà actif dans une session
>   ordinaire du PC **au moment de l'installation**, qui surveille la racine et ouvre le fichier
>   dans l'intervalle de quelques millisecondes : c'est ce qui le classe « faible ».
>   Propriété à rétablir : le fichier qui recevra une clé privée n'est **à aucun
>   moment** ouvrable par un autre compte que SY et BA — par exemple le créer dans un
>   sous-dossier fermé par `icacls` **avant** toute création de fichier, puis l'y laisser ou
>   le déplacer. Ne bloque pas la fusion après le jour J ; à reprendre avant l'envoi au prospect.
>   **Refermé par C3-T3e e3** (ci-dessous) : la clé naît réservée.
> - **C3-T3d3 — Identité importée et paquet poste nu : livrée sur la branche
>   `c3-t3d3-identite` (21 décembre 2026), NON fusionnée, EMPILÉE sur d2** (`c3-t3d2-adresse-certificat`) :
>   **d2 se fusionne avant d3**, et toutes deux après la mise à niveau du pilote. `preparer-poste.ps1`
>   étapes 4 et 10 ; `serveur.py --config --identite <fichier>` (+77 lignes pour un plafond de 70, écart consigné au contrat §6 note 6 ; refus avant toute saisie,
>   aucune valeur dans un message) ; `faire-paquet.sh <client> --poste-nu --atelier <dossier>` (paquet
>   standard inchangé à l'octet, jugé sans `fournitures/` ni `preparer-poste.ps1`) ;
>   `fournitures.py assembler` et `identite` ; `maj.py` refuse déjà les deux chemins (CHEMIN_PROTEGE).
>   Mises en échec : `docs/audits/C3-T3d3-mises-en-echec.md` ; fiche : `docs/essais/C3-T3d-windows.md` §7
>   (8.d3.7 : VM neuve, de l'extraction à `/sante`, chronométrée, **à jouer par Baptiste**). **La CI ne
>   prouve pas** la saisie réelle par `getpass` sous Windows ni la copie du logo par l'étape 4 : seuls
>   les chemins de saut et de refus sont joués, la fiche couvre le reste.
>   **Audit de d3 (`docs/audits/C3-T3d3.md`) : CONFORME SOUS RÉSERVE (1 moyen, 3 faibles), corrigés le
>   21 décembre** : identité réencodée dès la validation et `config.json` encodé avant d'être ouvert
>   (écrit sur place, **pas** remplacé : un fichier remplacé perdrait la réservation de l'étape 5 ;
>   écart de plafond, 77 lignes sur 70, au contrat §6 note 6) ; logo de blancs = « pas de logo » ;
>   `RecursionError` sous 3.9 = un refus ; le client dans le nom du paquet poste nu.
>   **Reste, hors périmètre de d3, versé ici :** (1) `TIERS.md` ne cite pas la licence du Python
>   embarqué que le paquet poste nu redistribue ; (2) la fenêtre des clés neuves de d2 (réaudit,
>   faible) ; (3) **le retrait de l'autorité du magasin et du dossier `Pour la tablette` n'a toujours
>   aucun script** (la fiche §7.7 le fait à la main) : à faire par un script avec C3-T3e ; (4) un test de
>   bout en bout du paquet poste nu avec les VRAIES épingles exige le réseau et reste manuel (fiche
>   §7.1) ; (5) **limite W4, précisée par la revue** : la garde du code de sortie de l'import a **deux preuves
>   qui rougissent seules** : `test_un_mot_de_passe_vide_n_est_pas_un_mot_de_passe` (Windows ; un
>   `config.json` préexistant empêche la relecture `Test-Path` d'intervenir) et la garde statique
>   mutée (`test_chaque_regle_de_l_identite_rougit_pour_sa_raison`). Seule la garde de relecture (« config.json
>   n'a pas été écrit », pour un import qui rendrait 0 sans écrire) n'a que sa garde statique : faire mentir
>   le vrai Python n'est pas possible en CI ;
>   (6) le paquet **standard** garde un nom sans client (`BilanPosturo-AAAA-MM-JJ.zip`) : sans identité,
>   il n'expose rien, mais deux clients fabriqués le même jour se remplacent ; (7) `saisir_cabinet`
>   (la saisie au clavier) laisse passer un caractère non encodable : `config.json` est désormais
>   intact, mais le praticien voit une trace au lieu d'un refus.
> - **C3-T3e — Le geste unique : contrat écrit le 21 décembre 2026** (`docs/contrats/C3-T3e.md`),
>   **découpé en trois livraisons** : e1 (un double-clic), e2 (la désinstallation), e3 (clés et
>   licences). Aucun paquet ne part au prospect avant les trois et la fiche VM.
> - **C3-T3e e3 — Clés et licences : livrée sur la branche `c3-t3e3-cles-et-licences`
>   (22 décembre 2026), NON fusionnée, EMPILÉE sur d3 puis d2 ; audit CONFORME (4 faibles,
>   `docs/audits/C3-T3e3.md`), revue faite et corrigée (`docs/revues/C3-T3e3.md`).** Les clés
>   neuves naissent réservées (`CreateFileW`) et les secrets existants le sont en un appel, avant
>   tout `icacls` ; `TIERS.md` nomme le Python embarqué et les trois roues. **Une fenêtre plus large
>   que celle du réaudit de d2 était ouverte** : chaque `proteger-racine` rendait `config.json` et les
>   clés, déjà remplis, lisibles des utilisateurs le temps de deux appels (prouvé en CI avant le
>   correctif, exécution 50909003524 ; faible, même condition d'exploitation). Le cabinet, sur
>   `d43350a`, n'a pas `installation.py` ; **le candidat de la mise à niveau (`candidat-cabinet-01`)
>   la porte** : sans effet à la première pose (les secrets y sont déjà lisibles avant), elle joue à
>   chaque réinstallation jusqu'à ce qu'e3 y arrive. Pas de motif de rompre le gel. Mises en
>   échec : `docs/audits/C3-T3e3-mises-en-echec.md`. **Reste, hors périmètre, relevé ici :**
>   (1) **l'étape 3 de `preparer-poste.ps1` peut s'arrêter sur une exception de
>   `Get-NetIPConfiguration`** (`Exception setting "NetAdapter"`), vue une fois sur un lanceur
>   portant un commutateur virtuel (`vEthernet (nat)` sans état) : un PC avec Hyper-V pourrait la
>   rencontrer ; à traiter avec e1, qui touche cette étape (**traité par e4**, ci-dessous) ; (2) `test_maj_reseau`,
>   `test_des_en_tetes_lents_ne_laissent_aucun_minuteur_ni_fil`, a échoué une fois sur Ubuntu 3.9
>   (`3 not less than or equal to 2`, exécution 50912681208) ; (3) l'archive du Python embarqué
>   contient des composants que son `LICENSE.txt` ne nomme pas, et la roue de `cryptography` ne porte
>   pas les textes d'OpenSSL ni de ses caisses Rust : à poser au conseil avec les autres questions
>   (R2), avant le premier envoi ; (4) **un `config.json` ou une clé supprimés puis recréés à la main**
>   sous une racine protégée (`serveur.py --config`, `generer_autorite.py`) héritent de la lecture des
>   utilisateurs jusqu'au `proteger-racine` suivant (antérieur à e3) ; (5) **à jouer sur VM** : un
>   secret sans entrée pour les administrateurs (refus attendu, et le `/reset` conseillé y échouerait),
>   et un refus tardif suivi du retour arrière documenté. **Accepté :** un lien échangé entre le
>   contrôle et la pose des droits, à la première pose, ne peut que réserver un fichier étranger (déni
>   d'accès, jamais une ouverture).
> - **C3-T3e e1 — Un double-clic : livrée sur la branche `c3-t3e1-double-clic` (22 décembre 2026),
>   NON fusionnée, EMPILÉE sur e3, elle-même sur d3 puis d2 ; audit CONFORME au réaudit
>   (`docs/audits/C3-T3e1.md`), revue corrigée (`docs/revues/C3-T3e1.md`).** Les faibles R-1
>   (planificateur muet) et R-2 (relevé partiel) du réaudit sont corrigés après lui, sans nouvelle
>   relecture. Une route ou un profil « introuvable » ne vaut pas erreur du relevé : un Windows
>   sain en laisse toujours.
>   `Installer.cmd` puis `installer-poste.ps1` : refus avant tout effet, enchaînement des deux
>   scripts, `installation.log` à liste fermée, reprise, une seule adresse à la fin ; paquet poste
>   nu seulement. La tête d'e3 (`8118f07`) y est fusionnée. Au passage, l'étape 3 passe outre une
>   carte réseau illisible (reliquat (1) d'e3, traité). **Aucun paquet au prospect** avant e2 et la
>   fiche VM (`docs/essais/C3-T3e-windows.md`, 8.e1.9). Mises en échec :
>   `docs/audits/C3-T3e1-mises-en-echec.md`. **Relevé, hors périmètre :** (1) les commandes à la
>   main de la fiche d3 (§7) se heurtent à la stratégie d'exécution par défaut d'un Windows neuf :
>   les précéder de `Set-ExecutionPolicy -Scope Process Bypass` ; (2) `installer-demarrage.ps1`
>   liste toutes les adresses du PC, cartes virtuelles comprises, avant le bloc final du
>   double-clic, qui seul fait foi. **Acceptés :** dossier modifiable pendant la réservation et
>   la saisie (comme d3) ; `config.json` ouvert si l'installation s'arrête avant la protection
>   (dit au `LISEZMOI`). **Reste :** (3) **un `autorite.crt` tronqué par une coupure** bloque chaque
>   relance sur « Le générateur de certificats a refusé » : le support efface alors, en console
>   administrateur, `autorite.crt` et `autorite-cle.pem`, **sur une première installation
>   seulement** (aucune tablette équipée), puis relance ; (4) **pour e2 :** l'annulation ne se fie
>   pas au seul témoin (le témoin d'un cabinet dont la tâche est en place est désormais retiré) ;
>   un seul verrou `Global\BilanPosturo-installation` à partager avec la désinstallation.
>   **Observations du réaudit, non traitées :** (5) l'avertissement « réseau Public » regarde tous
>   les réseaux, pas celui de l'adresse retenue : faux positif avec un second réseau public, et un
>   réseau de domaine n'est pas signalé ; (6) « remettre `autorite.crt` » (clé seule) suppose que la
>   copie de « Pour la tablette » va avec la clé : le support compare avant de remettre ; (7) pour
>   un `dossier_pdf` réseau ou derrière une jonction, « activer BitLocker » n'est pas le bon geste.
> - **C3-T3e e2 — Le retour : livrée sur la branche `c3-t3e2-retour` (22 décembre 2026), NON
>   fusionnée, EMPILÉE sur e1 ; audit et revue faits et corrigés, réaudit CONFORME
>   (`docs/audits/C3-T3e2.md`, `docs/revues/C3-T3e2.md`).** `Desinstaller.cmd` et
>   `desinstaller-poste.ps1` (tâches, pare-feu, autorité par son empreinte, « Pour la tablette »,
>   Python embarqué, témoin ; le dossier, les bilans, la configuration et les clés restent) ;
>   `installer-poste.ps1` annule une installation ratée commencée sans cabinet en service, et ne
>   retire que ce qui n'était pas là avant elle. Paquet poste nu seulement. Mises en échec :
>   `docs/audits/C3-T3e2-mises-en-echec.md` ; fiche VM §11 (8.e2.7, **à jouer par Baptiste** : aucun
>   double-clic, aucun vrai Ctrl+C, aucune tablette). **Aucun paquet au prospect** avant la fiche VM.
>   **Relevé, hors périmètre :** (1) `desinstaller-demarrage.ps1` conseille à l'écran de supprimer la
>   règle de pare-feu à la main (tu pendant le retrait depuis les corrections) ; (2) son
>   `Get-ScheduledTask -ErrorAction SilentlyContinue` lit une panne comme une absence (le retrait relit
>   les tâches après lui) ; (3) ce qu'une installation tuée avait posé n'est pas retiré par
>   l'annulation de la reprise (voulu : seul `Desinstaller.cmd` le retire).
>   **Corrigé après audit et revue :** l'annulation ne retire que ce que l'exécution a pu poser
>   (une installation faite par une autre console n'est plus défaite) ; sujet exigé avec
>   l'empreinte ; autorités restantes annoncées ; retrait refusé si un programme du bilan tourne ;
>   copie de la tablette gardée sans `autorite.crt` ; messages et fiche VM. **Résidus acceptés**
>   (notes d'e2 du contrat) : numéro de processus réattribué, droits resserrés non rendus d'un
>   cabinet sans tâche, Ctrl+C entre `/sante` et la réussite, autre console pendant
>   `installer-demarrage.ps1`, tâche `BilanPosturo-…` ajoutée à la main (support), jonction non
>   mesurée sous Windows 10. **Reste du réaudit (faible, R-1) :** `Desinstaller` joué depuis un autre
>   dossier retire la règle et le Python d'un cabinet sans tâche dont le serveur est éteint.
> - **C3-T3e e4 — La carte réseau illisible : sur la branche `c3-t3e4-carte-reseau` (22 décembre
>   2026), NON fusionnée, EMPILÉE sur e2 ; audit CONFORME, trois constats faibles traités depuis
>   sans réaudit ; pas de revue.** Le double-clic s'arrêtait à
>   l'étape 3 sur une exception brute : sous le `try` de l'installateur, l'erreur de
>   `Get-NetIPConfiguration` sur une carte virtuelle emportait toutes les cartes. Le relevé part
>   désormais des routes par défaut et lit chaque carte sous son propre `try`. Corrigé aussi : le
>   test intermittent `ArretCoteClient` (le faux serveur n'essayait qu'une fois ; le vrai reprend).
>   Après l'audit : carte virtuelle ou sur liaison signalée avant la confirmation, consigne quand
>   la carte du cabinet manque au menu, passerelle de la route de plus faible métrique.
>   **Non mesuré :** un PC de bureau avec Hyper-V, un VPN actif, deux adaptateurs au même numéro.
> - C3-T3f (la racine jusqu'à la tablette, conditionnelle) : contrat à écrire. **D1 (a), D2 (iii), D3 (réservation box) et D6
>   (identité importée) tranchées le 17 décembre 2026** (`docs/contrats/C3-T3.md`) :
>   C3-T3d et C3-T3e ne sont plus bloquées. **Traité par C3-T3d1 :**
>   `serveur/installation.py` et `generer_autorite.py` sont dans `PIECES_INDISPENSABLES`, et un
>   test les tient par les scripts de la racine (ni `serveur.py` ni `maj.py` ne les importent,
>   donc la garde dérivée des imports de C3-T3c ne les verrait pas).

> **Deux exigences ajoutées le 3 novembre 2026 par l'audit et la revue de
> C3-T3a :**
> 1. **Droits de ce que SYSTEM exécute.** La tâche planifiée exécute sous
>    SYSTEM le dossier `serveur\` et un `pythonw.exe`. Or, par défaut, un
>    dossier créé sous `C:\` hérite du droit « Modifier » des utilisateurs
>    authentifiés, et un Python installé « pour l'utilisateur seul » vit dans
>    son profil. Un compte standard peut donc obtenir les droits SYSTEM.
>    L'installateur doit installer Python pour tous les utilisateurs (ou
>    embarquer le sien sous `C:\Program Files`), poser des droits restreints
>    sur le dossier de l'application, et le vérifier avant de se déclarer
>    installé. Relevé initial : fiche `docs/essais/C3-T3a-windows.md`,
>    étape (b bis).
> 2. **Ne plus conseiller « clic droit > Exécuter avec PowerShell »** si
>    l'essai confirme que la fenêtre se referme sans laisser lire le message.
>    Ce verbe n'élève pas non plus.

- **Effort :** L
- **Process :** Complet — écrit sur le poste d'un client ; le retour arrière y coûte un déplacement.
- **Dépendances :** C3-T1, C3-T2, C2-T1
- **Périmètre :** `outils/installateur/`, `installer-demarrage.ps1` absorbé
- **Travail :**
  1. Un exécutable unique pour Windows qui : vérifie Python ou embarque son
     interpréteur, écrit `config.json` à partir d'un questionnaire, obtient le
     certificat, enregistre la tâche planifiée `BilanPosturo`, ouvre le port du
     pare-feu, fixe l'IP statique si nécessaire, puis affiche l'adresse à saisir
     sur la tablette et un QR code vers celle-ci.
  2. Vérifications avant de se déclarer installé : port libre, `dossier_pdf`
     accessible **depuis le compte SYSTEM** (un lecteur réseau monté dans la
     session du praticien n'existe pas pour SYSTEM), `/sante` qui répond.
  3. Désinstallation symétrique, qui ne supprime jamais `bilans/`.
  4. Journal d'installation déposé à côté de l'exécutable, à joindre au support.
- **Critères d'acceptation :**
  - Sur une machine Windows neuve, l'installation aboutit en moins de 20 minutes
    sans ligne de commande ni manipulation de certificat.
  - Interrompre l'installateur en cours de route laisse une machine propre.
  - La tablette atteint le formulaire sans avertissement de sécurité.
- **Risque :** les scripts PowerShell actuels n'ont jamais tourné ailleurs qu'au
  cabinet ; seule leur syntaxe est vérifiée en intégration continue. Prévoir une
  VM Windows propre pour les essais, pas la machine de développement.

### C3-T3a — Corriger le calcul de racine des scripts d'installation

> **État : livrée au dépôt le 3 novembre 2026, pas encore au prospect.**
> - **Correctif :** la racine est le dossier du script, sans recherche
>   ascendante.
> - **Nouveau mode `-Verifier` :** il contrôle tout puis s'arrête avant la
>   tâche planifiée et le pare-feu.
> - **Tests et CI :** le test statique fabrique le vrai paquet. En CI, sous
>   Windows, le script est réellement exécuté : vert (run 41731923283), et
>   rouge sur la mutation (run 41730347550).
> - **Contrôles :** audit `docs/audits/C3-T3a.md`, revue
>   `docs/revues/C3-T3a.md`.
>
> **Restent à faire par Baptiste :** l'essai sur une VM Windows propre (8.9)
> et la vérification au cabinet pilote (8.10), sur
> `docs/essais/C3-T3a-windows.md`. **Le paquet ne part pas à Bordeaux avant
> 8.9.**

- **Effort :** S
- **Process :** Complet — script exécuté sur le poste d'un client.
- **Dépendances :** C6-T4 (renormalisation des `.ps1`, faite)
- **Périmètre :** `installer-demarrage.ps1`, `desinstaller-demarrage.ps1`,
  `tests/`
- **Problème, relevé à la lecture le 3 novembre 2026, à confirmer sous
  Windows :** `installer-demarrage.ps1` calcule
  `$racine = Split-Path -Parent $PSScriptRoot`, soit le dossier **parent** de
  celui du script. Or `outils/faire-paquet.sh` livre le script à la racine du
  paquet : sur une installation neuve, il chercherait `serveur\serveur.py` un
  niveau trop haut et s'arrêterait sur « introuvable ». Les scripts n'ont
  jamais tourné ailleurs qu'au cabinet pilote.
- **Critères d'acceptation :** un test lit les deux scripts et vérifie que la
  racine calculée est le dossier qui contient `serveur/`, tel que le paquet le
  livre ; essai réel sur une VM Windows propre, consigné.
- **Risque :** bloque toute installation à distance — c'est le premier geste
  du prospect de Bordeaux.

### C3-T4 — Procédure de recette d'installation

> **Écrite le 23 décembre 2026, à éprouver à la première installation** (branche
> `c3-t4-recette`) : `docs/recette-installation.md` porte en tête la liste de contrôle
> (avant le jour, installation, tablette, bilans, file d'attente, redémarrage, `/etat`,
> retour arrière, effacement, remise) et, en fin, le modèle vierge de la fiche à signer.
> Aucun de ses gestes n'a été joué sur un vrai PC ni sur une tablette.
>
> **Le critère « signée et archivée » reste ouvert** : aucune fiche n'a été remplie.
> La fiche remplie se range hors de tout dépôt, dans le dossier de travail du client à
> l'atelier.

- **Effort :** S
- **Process :** Direct — procédure écrite et liste de contrôle.
- **Dépendances :** C3-T3
- **Périmètre :** `docs/recette-installation.md`
- **Travail :** liste de contrôle à dérouler chez le client : bilan de bout en
  bout, bilan serveur arrêté puis relancé (file d'attente), redémarrage du PC,
  vérification de la page de diagnostic depuis le réseau privé.
- **Critères d'acceptation :** la liste est signée par l'installateur et
  archivée par client.

---

## C4 — Observabilité et support à distance

**Pourquoi.** Le 23 septembre 2026, la tablette affiche `ERR_CONNECTION_REFUSED`
pendant un bilan ; le diagnostic se fait par téléphone, à l'aveugle. Les trois
causes racines ont été corrigées, mais rien ne permet encore de **voir** l'état
d'une installation à distance. L'éditeur est à Lille, le cabinet en Bretagne.

### C4-T1 — Journal technique non identifiant

> **État : livrée le 20 octobre 2026.** `technique.log` à la racine du cabinet,
> huit événements à vocabulaire fermé, rotation **partagée** avec le journal
> nominatif (5 Mo × 3), interrupteur `journal_technique` pour le retour arrière
> de niveau 1. **99 tests Python** (81 avant) **+ 35 Node**, verts en mode normal
> **et sous `python3 -O`**. Audit **CONFORME** (0 critique, 0 élevée, 0 moyenne)
> après correction d'une **élevée** ; revue **À LIVRER SOUS RÉSERVE**, les deux
> réserves traitées. Contrat : `docs/contrats/C4-T1.md` ; audit :
> `docs/audits/C4-T1.md` (v1 et v2) ; revue : `docs/revues/C4-T1.md`.
>
> **La tension avec `docs/adressage.md` est tranchée (décisions D1 et D2) :**
> aucune adresse dans `technique.log`, pas même celle du serveur — une exception
> exprimable est une exception contournable, et au cabinet les deux adresses ne
> diffèrent que du dernier octet. Le changement d'adresse reste reconstituable
> par l'**empreinte tronquée du certificat** chargé, qui porte l'IP en
> `subjectAltName`, comparée au démarrage précédent déjà inscrit dans le
> fichier. L'adresse courante relève exclusivement de C4-T3.
>
> **Le motif « garde-fou qui ne garde rien » a été rencontré quatre fois sur
> cette seule tâche**, et c'est l'enseignement à retenir : le premier test
> anti-fuite ne mordait pas sur `str(erreur)` (l'échec d'écriture survenait au
> `mkstemp`, dont le chemin ne porte pas le nom du patient) ; rien n'ancrait
> l'émission des lignes `REPONSE`, par lesquelles la détection passe ; la garde
> finale reposait sur des `assert` nus et **s'évaporait sous `python -O`** ; et
> la liste des noms à vérifier, alimentée à la main, manquait déjà un dépôt
> présent dans le dépôt. Les quatre sont refermés, le dernier en **dérivant les
> noms du contenu réel de `bilans/`** au lieu de les énumérer.
>
> **Reports, tous faibles et hors périmètre :** le doublement des lignes
> `REPONSE` (voir C4-T2) ; le test anti-fuite qui ne cherche pas les fragments
> de trois caractères ; `test_journal_illisible_ne_leve_pas` sans effet si
> l'utilisateur est privilégié ; la ligne `ARRET` presque jamais écrite au
> cabinet (voir C4-T3 et C4-T4) ; le flake de `ServeurArret` (voir C7-T5).

- **Effort :** M
- **Process :** Complet — journal : le risque est d'y laisser passer une donnée de santé.
- **Dépendances :** aucune
- **Périmètre :** `serveur/serveur.py` (autour de `journaliser()`, lignes
  209-288), `tests/test_serveur.py`
- **Travail :**
  1. Deuxième journal, `technique.log`, tenu en parallèle du journal nominatif :
     démarrages, arrêts, échecs TLS, échecs d'écriture, codes de réponse, heure
     du dernier dépôt réussi, taille des dépôts.
  2. **Ni nom de fichier, ni adresse IP, ni nom de patient.** Un dépôt s'y écrit
     `DEPOT ok 1066959 octets`.
  3. Même rotation que l'existant (5 Mo, 3 générations).
  4. Un test qui échoue si une ligne du journal technique contient une adresse IP
     ou un fragment de nom de fichier déposé — c'est la garantie qui tient lieu
     de preuve en audit, elle doit être automatisée et pas seulement promise.
- **Critères d'acceptation :**
  - Après un scénario complet (démarrage, dépôt, mauvais mot de passe, échec
    TLS, arrêt), `technique.log` permet de reconstituer l'incident et ne contient
    aucune donnée identifiante.
  - Le test anti-fuite échoue si l'on réintroduit volontairement un nom de
    fichier dans une ligne.
- **Risque :** une seule ligne identifiante dans un journal qui circule rouvre la
  question de l'exemption HDS.

### C4-T2 — Durée de conservation des journaux

> **État : livrée le 4 novembre 2026** (contrat court `docs/contrats/C4-T2.md`,
> amendé ; audit `docs/audits/C4-T2.md`, conforme après suites).
> - **La promesse :** aucune ligne de `journal.log` ni de `technique.log`
>   n'est conservée plus de six mois, serveur en marche.
> - **Ce qui la tient :**
>   - une rotation mensuelle, en plus de celle par taille ;
>   - une purge des archives par horodatage de première ligne (seuil :
>     N×30 j − 1 j), faite au démarrage, à chaque rotation, à l'écriture au
>     plus une fois par jour, et par un fil toutes les 6 h ;
>   - une rotation « tout ou rien » : un journal ouvert par un autre
>     programme ne fait plus disparaître d'archives.
> - **Mesure :** sur une simulation de 900 jours, l'âge maximal d'une ligne
>   est de 179 j 6 h à tout instant, quel que soit le rythme d'écriture.
> - **Réglage :** clé `conservation_journaux_mois` (1 à 120, défaut 6).
> - **À annoncer au cabinet pilote avant la mise à jour :** l'historique
>   antérieur forme une seule archive, supprimée en bloc vers février 2027.
> - **Pour C0-T2 :** reprendre « six mois de 30 jours, moins un jour, serveur
>   en marche », et la limite de la barrière au rang 1.

> **À chiffrer avant de dimensionner la purge, relevé par l'audit de C4-T1 le
> 20 octobre :** chaque réponse d'erreur produit **deux** lignes `REPONSE` dans
> `technique.log`, dont une à `code=0` issue de `log_error`. Le volume réel n'est
> donc pas celui qu'on déduirait du nombre de requêtes. Par ailleurs
> `technique.log` est aujourd'hui borné en **taille** (5 Mo × 3) et **pas en
> durée** : c'est exactement le trou que cette tâche ferme, et la documentation
> praticien le dit déjà en ces termes — ne pas la laisser mentir après coup.

- **Effort :** S
- **Process :** Allégé + audit — la purge supprime des fichiers ; vérifier qu'elle ne sort pas du dossier d'archives.
- **Dépendances :** C0-T2, C4-T1
- **Périmètre :** `serveur/serveur.py`, configuration
- **Travail :** la rotation borne la taille, pas la durée. Ajouter une purge par
  ancienneté, en mois, paramétrée et alignée sur le chiffre du contrat.
- **Critères d'acceptation :** une archive plus ancienne que la durée configurée
  est supprimée au démarrage et à chaque rotation ; un test vérifie la bascule
  par horodatage.

### C4-T3 — Page de diagnostic authentifiée `GET /etat`

> **État : livrée le 6 novembre 2026** sur la branche `c4-t3-etat`, après audit
> (`docs/audits/C4-T3.md`, CONFORME, aucun constat) et revue
> (`docs/revues/C4-T3.md`, À LIVRER). Contrat `docs/contrats/C4-T3.md`,
> 16 critères vérifiés.
> - **Contradiction tranchée par Baptiste (voie A) :** aucune adresse IP sur la
>   page, un verdict à la place (`conforme`, `adresse changée`, `indéterminé`),
>   obtenu par un `bind` sur chaque adresse du certificat. La page doit pouvoir
>   circuler comme `technique.log`, puisque le support passe par le praticien.
> - **Liste fermée de neuf clés** (la liste ci-dessous n'en comptait que sept) :
>   « état du renouvellement », sans objet tant que C3-T2 n'existe pas, est
>   remplacé par la concordance d'adresse ; ajout de l'empreinte du certificat
>   et de l'identité du cabinet renseignée ou non.
> - Lecteur DER en bibliothèque standard, éprouvé sur 600 000 entrées
>   corrompues ; interrupteur `page_etat` pour le retour arrière ; une garde
>   prouve désormais que `/sante` est la seule route non authentifiée.
>
> **Le texte d'origine est conservé ci-dessous.**
>
> **Contradiction à trancher dans son contrat, relevée le 19 octobre 2026 par
> le cadrage de C4-T1.** Le point 3 du travail ci-dessous interdit à `/etat`
> toute adresse IP, tandis que `docs/adressage.md:263-264` attend qu'il
> « affiche l'adresse courante » — c'est ce qui rend un changement d'adresse
> diagnosticable à distance, et donc traitable sans déplacement. Les deux ne
> peuvent pas tenir ensemble. La distinction qui résout probablement le conflit
> est celle retenue par C4-T1 : l'adresse d'un **client** est identifiante,
> l'adresse d'écoute du **serveur** ne l'est pas. Mais `/etat` est une route,
> pas un fichier : elle est authentifiée et ne circule pas, contrairement à
> `technique.log`, qui lui n'en porte aucune (décision D1 de
> `docs/contrats/C4-T1.md`). À arbitrer explicitement, pas par omission.

- **Effort :** M
- **Process :** Complet — nouvelle route authentifiée qui expose l'état du serveur.
- **Dépendances :** C4-T1
- **Périmètre :** `serveur/serveur.py`, `tests/test_serveur.py`
- **Travail :**
  1. Route **authentifiée** (ne pas la greffer sur l'exception de `/sante`)
     affichant : version du logiciel, date de démarrage, dernières lignes du
     journal technique, heure du dernier dépôt réussi, espace disque restant sur
     `dossier_pdf`, date d'expiration du certificat, état du renouvellement.
  2. Rendu lisible dans un navigateur et exploitable en JSON (`Accept`).
  3. Aucune donnée de santé, aucun nom de fichier, aucune adresse IP.
- **Critères d'acceptation :**
  - Sans identifiants : 401, et rien de la page ne fuit dans le corps de la
    réponse.
  - Avec identifiants : les neuf informations ci-dessus sont présentes.
  - Un test vérifie l'absence de données identifiantes dans la réponse.

### C4-T4 — Numéro de version affiché

> **État : livrée le 3 novembre 2026** (contrat court `docs/contrats/C4-T4.md`).
> La source unique est `formulaire/version.json` (1.1.0). Elle est lue :
> - par le serveur au démarrage (console et `DEMARRAGE version=…` dans
>   `technique.log`) ;
> - par le formulaire, pour un pied de page hors de `#form-bilan`, donc hors
>   du PDF.
>
> `tests/test_version.py` échoue si `package.json` diverge. Sept mutations sont
> toutes rouges, aussi sous `-O`. **Fait par C4-T3 :** `/etat` affiche la
> même valeur, lue par un seul appel à `lire_version()` au démarrage.

- **Effort :** S
- **Process :** Allégé — une constante propagée, couverte par un test de divergence.
- **Dépendances :** aucune
- **Périmètre :** `serveur/serveur.py`, `formulaire/`, `package.json`
- **Travail :** une constante de version, unique, lue par le serveur, le
  formulaire (pied de page discret) et la page de diagnostic. Sans elle, une
  question de support commence par « quelle version avez-vous ? » à laquelle
  personne ne sait répondre.
- **Critères d'acceptation :** la version apparaît au même endroit dans
  `/etat`, dans le pied de page et dans `technique.log` au démarrage ; un test
  échoue si les sources divergent.

### C4-T5 — Réseau privé Tailscale et ACL

> **Sortie de la V2 le 3 novembre 2026** (décision métier n°1). L'argument de
> vente « aucun lien permanent avec Internet » l'emporte sur le confort du
> support. Le diagnostic à distance passe par `technique.log` (C4-T1), envoyé
> par le praticien, et par `/etat` (C4-T3) consulté pendant une séance
> d'assistance qu'il ouvre lui-même. À rouvrir seulement sur demande
> explicite d'un client, en option.

- **Effort :** M (dont exploitation)
- **Process :** Complet — ouvre un accès distant ; le périmètre des ACL est tout le sujet.
- **Dépendances :** C4-T3, C0-T2
- **Périmètre :** `docs/support-distance.md`, configuration des postes
- **Travail :**
  1. Installer Tailscale sur le poste de l'éditeur et sur le PC du cabinet.
  2. **ACL restreintes au seul port du serveur.** Sans règle, le compte de
     l'éditeur accède à toute la machine, `bilans/` compris. Avec, l'accès est
     *techniquement* borné au diagnostic — ce qui s'écrit dans le contrat et se
     démontre en audit.
  3. Double authentification obligatoire sur le compte de l'éditeur : ce compte
     devient la clé d'entrée de tous les cabinets, l'actif le plus sensible du
     parc, bien avant le code source.
  4. Traçabilité des accès de l'éditeur : qui, quand, pourquoi.
  5. Vérifier le DPA du fournisseur et son cadre de transfert hors UE ; prévoir
     l'option des relais auto-hébergés en Europe si le point doit être fermé.
- **Critères d'acceptation :**
  - Depuis le poste de l'éditeur, `/etat` répond et une tentative d'accès à un
    autre port de la même machine échoue.
  - L'ACL est versionnée et commentée.
  - Tailscale est nommé dans le contrat de sous-traitance.

### C4-T6 — Chiffrement au repos

> **État : livrée le 9 décembre 2026** sur la branche `c4-t6-chiffrement`
> (contrat court `docs/contrats/C4-T6.md`). `installer-demarrage.ps1` refuse
> l'installation si le volume de `dossier_pdf` n'est pas protégé par BitLocker,
> si l'état n'est pas vérifiable (UNC, module absent, erreur, jonction ou point
> de montage sur le chemin), sauf `-DerogationChiffrement "<motif>"`, consignée
> dans `derogation-chiffrement.txt` (date, lettre du volume ou « UNC », état,
> motif ; ignoré par Git et refusé par la CI). `-Verifier` affiche l'état sans
> rien refuser. Le contrôle n'existe qu'à l'installation : `serveur/` intact.
> Recette : `docs/recette-installation.md` (nouveau). Mises en échec :
> `docs/audits/C4-T6-mises-en-echec.md` (24). Audit `docs/audits/C4-T6.md` :
> CONFORME SOUS RÉSERVE de la CI Windows, levée ; les deux faibles (jonction,
> saut de ligne du motif) corrigés. **À la visite C1-T4b** : si le PC de la
> pilote n'est pas chiffré, relancer l'installation exige BitLocker ou une
> dérogation motivée ; un Windows sans BitLocker n'installe que sous dérogation.

- **Effort :** S
- **Process :** Allégé + audit — monté depuis « Direct » : le script s'exécute
  sur le poste d'un client.
- **Dépendances :** aucune
- **Périmètre :** `docs/recette-installation.md`, liste de contrôle
  d'installation
- **Travail :** activer BitLocker sur le PC du cabinet et en faire une étape
  bloquante de l'installation. Les PDF ne sont pas chiffrés au repos ; c'est le
  point qu'un audit soulèvera avant même d'interroger le mode d'accès à distance.
- **Critères d'acceptation :** l'installateur refuse de se déclarer terminé si le
  volume de `dossier_pdf` n'est pas chiffré, ou consigne explicitement la
  dérogation.

---

## C5 — Mises à jour signées

**Pourquoi.** Verrou n°3 : aujourd'hui, un correctif égale N déplacements. C'est
la raison économique, et pas seulement technique, pour laquelle ce chantier passe
avant toute nouvelle fonctionnalité. La fiabilité est la marge.

### C5-T1 — Format de paquet et signature Ed25519

> **État : livrée le 9 novembre 2026** (`docs/contrats/C5-T1.md`, errata au
> §13 ; audit `docs/audits/C5-T1.md` CONFORME au réaudit ; revue
> `docs/revues/C5-T1.md` À LIVRER). Vérification Ed25519 en Python pur
> (`serveur/signature_ed25519.py`, vecteurs RFC 8032, croisement avec
> `cryptography`, ~4 ms sous 3.9), format de manifeste et vérification d'un trio
> (`serveur/paquet_signe.py`, 20 codes de refus, rien n'est extrait), outil de
> l'éditeur (`outils/signer-paquet.py`) et fiche `docs/cle-publication.md`.
> 671 tests Python (473 avant) ; 66 mises en échec, M1 à M20 et Y1 à Y11
> comprises (`docs/audits/C5-T1-mises-en-echec.md`) ; CI `42523857725` verte
> sur les 7 jobs. Effort réel L (M estimé).
>
> **Reste à faire par Baptiste : générer et sauvegarder la vraie clé de
> publication** (la fiche) ; le dépôt ne porte aucune clé publique tant que le
> geste n'est pas fait, et `signer` refuse sans elle. **Décision D9** (paquet
> par client ou générique) à prendre avant C5-T3 : des paquets par client
> publiés sur un dépôt public exposeraient la liste des clients.
>
> **Reportés.** Le chiffrement du fichier de clé n'a que 2 048 tours PBKDF2
> (réglage de `cryptography`) : parade retenue, une phrase d'au moins
> 20 caractères. `port_libre()` de `tests/test_integration.py` est une course
> (échec isolé « Address already in use » sur macOS, run `42514993341`), à
> verser dans la tâche C7 de l'outillage de test. `cp -R` dans
> `faire-paquet.sh` emporte les fichiers non suivis, que le manifeste signe
> fidèlement : l'outil imprime la liste signée, la fiche demande de la relire.
> Mineurs de la revue laissés en l'état (surface publique de `paquet_signe`
> non écrite, duplications de l'outil) : voir la revue.
>
> **À reporter dans le contrat de C5-T2** (audit) : passer à `verifier_paquet`
> les clés **installées**, jamais celles du paquet ; extraire avec le même
> `zipfile`, d'après les noms du répertoire central, depuis une copie du paquet
> dans un dossier réservé à SYSTEM, et rehacher chaque fichier écrit ;
> réutiliser `valider_chemin` ; extraction tout ou rien et limite `MAX_PATH` ;
> n'écrire que `erreur.code` dans `technique.log`, jamais le détail.

- **Effort :** L (M estimé ; voir le contrat, §12)
- **Process :** Complet — format signé : une erreur ici se corrige mal une fois diffusée.
- **Dépendances :** C4-T4
- **Périmètre :** `outils/faire-paquet.sh`, `outils/signer-paquet.py` (nouveau)
- **Travail :**
  1. Paquet versionné contenant un manifeste : version, date, empreintes SHA-256
     de chaque fichier, version minimale depuis laquelle la montée est permise.
  2. Signature **Ed25519** du manifeste. La clé privée de publication ne quitte
     jamais le poste de l'éditeur et n'est pas la clé de l'autorité de
     certification — deux rôles, deux clés.
  3. Clé publique embarquée dans le paquet installé.
- **Critères d'acceptation :**
  - Un paquet dont un octet a été modifié est rejeté.
  - Un paquet signé par une autre clé est rejeté.
  - Un paquet de version antérieure est refusé (anti-retour arrière).
  - Chaque cas ci-dessus est couvert par un test.

### C5-T2 — Client de mise à jour

> **État : C5-T2a auditée CONFORME (au réaudit), revue le 12 novembre 2026** (branche
> `c5-t2a-application` ; contrat `docs/contrats/C5-T2.md`, errata au §13 ;
> fiches `docs/mise-a-jour.md` et `docs/essais/C5-T2-windows.md`). Tâche
> **découpée** : **C5-T2a** (application locale d'un paquet signé, arrêt
> concerté du serveur, retour arrière, traces, `/etat`) puis **C5-T2b**
> (téléchargement, plage horaire, seconde tâche planifiée), qui ne s'ouvre
> qu'après l'audit CONFORME et la revue de la première. Aucun appel réseau, aucune
> seconde tâche planifiée en C5-T2a. Rien n'en part au cabinet avant la visite de
> C1-T4b.
>
> **C5-T2b : auditée CONFORME au réaudit, revue le 17 novembre 2026** (branche
> `c5-t2b-telechargement`, partie de `main` = `c4e9873` ; contrat `docs/contrats/C5-T2.md`,
> **§14 qui fait foi sur le corps**, écarts et errata au §15 ; D-M1 tranchée : voie (d),
> hébergement statique à adresse imprévisible par client). Livré : sous-commandes
> `verifier` (avec `--forcer`) et `proteger`, client HTTPS `_telecharger` (TLS vérifié, trois
> `GET`, redirections `https` seules, échéance totale en-têtes compris, proxy de la seule
> configuration), politique (`adresse`, `plage`, `calme_minutes`, `au_demarrage`, `proxy`,
> échec fermé), plage et temps restant rejugés avant la demande d'arrêt, seconde tâche
> planifiée `BilanPosturo-MiseAJour` et son retrait, `maj_controle_le` dans `/etat`, garde de
> l'adresse hors du dépôt ; **R1, O1, O2** de C5-T2a refermés.
>
> **Préconditions à l'activation du client chez un cabinet (D-M3), à lever avant d'écrire
> une adresse dans un `config.json` de production :**
> 1. **C6-T8** (une connexion TCP muette ne doit plus figer l'acceptation du serveur) :
>    **code livré sur `main` le 18 novembre 2026, précondition encore ouverte** ; elle
>    n'est levée qu'une fois C6-T8 **installée au cabinet** (le cabinet tourne sur
>    `d43350a`, qui a le défaut) ; `docs/contrats/C6-T8.md` ;
> 2. **mesurer B-5, variante 4, avec le Démarrage rapide de Windows** (fiche
>    `docs/essais/C5-T2-windows.md`) : `au_demarrage` juge « moins de 900 s depuis le démarrage »
>    avec `GetTickCount64`, que le Démarrage rapide ne remet peut-être pas à zéro après
>    « Arrêter » ; le processus du serveur peut lui aussi survivre, donc `demarre_depuis_s` du
>    serveur n'est pas une référence acquise non plus. **Adapter la référence si l'écart se
>    confirme** (changement de `depuis_demarrage_systeme`, nouvel audit du seul morceau) ;
> 3. la fiche B jouée sur une VM Windows (B-1 à B-6), la case de la tâche ne se coche
>    qu'ensuite. Rien n'en part au cabinet avant la visite de C1-T4b.

> **Décision du 3 novembre 2026 :** le PC tire les mises à jour lui-même et
> n'installe qu'un paquet signé. Seul flux sortant : du code public, jamais
> une donnée de santé. C'est à écrire tel quel dans le contrat de
> sous-traitance (C0-T2).

- **Effort :** L
- **Process :** Complet — remplace du code sur le parc, vérification de signature comprise.
- **Dépendances :** C5-T1
- **Périmètre :** `serveur/maj.py` (nouveau), tâche planifiée
- **Travail :**
  1. Vérification périodique de la disponibilité d'une version, par appel
     **sortant** vers un emplacement de publication. Rien n'entre dans le
     cabinet sans que le cabinet l'ait demandé.
  2. Téléchargement, vérification de signature et d'empreintes, application
     **hors heures d'ouverture**, jamais pendant un bilan.
  3. Sauvegarde de la version précédente et **retour arrière automatique** si
     `/sante` ne répond pas dans la minute suivant le redémarrage.
  4. `config.json`, les certificats, `bilans/` et les schémas du client ne sont
     jamais écrasés. Ni le logo du client : **`formulaire/images/cabinet/`**
     vit sous la racine web (C2-T2) et un remplacement en bloc de
     `formulaire/` l'effacerait.
  5. Résultat de la mise à jour tracé dans le journal technique et visible dans
     `/etat`.
- **Critères d'acceptation :**
  - Une mise à jour volontairement cassée revient seule à la version précédente,
     et le cabinet n'a rien vu.
  - Une mise à jour pendant un dépôt en cours n'altère pas le PDF déposé.
  - La configuration du client survit à trois montées de version successives.
- **Risque :** c'est la fonctionnalité qui peut casser tout le parc d'un seul
  coup. Déploiement par vagues, le cabinet pilote en dernier.

### C5-T3 — Canal de publication

- **Effort :** S
- **Process :** Allégé — outil de publication interne, jamais exécuté chez un client.
- **Dépendances :** C5-T1
- **Périmètre :** `outils/publier.sh`
- **Travail :** emplacement de publication, canaux `stable` et `pilote`, et une
  procédure de retrait d'une version défectueuse qui ne dépende pas de la bonne
  volonté des clients.
- **Critères d'acceptation :** retirer une version la rend indisponible aux
  installations qui ne l'ont pas encore prise, en moins de cinq minutes.

---

## C6 — Durcissement de sécurité

**Pourquoi.** Le projet traite des données de santé. Ces points ne bloquent pas
la vente mais figureront dans tout audit, et deux d'entre eux sont presque
gratuits.

### C6-T1 — Politique de sécurité de contenu

> **État : livrée le 1er décembre 2026** sur `main` ; audit CONFORME après levée
> de sa réserve CI (`docs/audits/C6-T1.md`), revue À LIVRER
> (`docs/revues/C6-T1.md`), CI verte sur les sept travaux (run 46638087741).
> Contrat : `docs/contrats/C6-T1.md`. Ne part au cabinet qu'avec C1-T4b.
> Chaque réponse porte **une** CSP, émise par `end_headers` seul, fermée par
> défaut : le formulaire reçoit `default-src 'self'` sans `unsafe-inline`, avec
> le seul hachage du `<style>` de html2canvas (recalculé depuis la bibliothèque
> par P8) et `data:` en `img-src` (détection SVG et mesure des polices) ; la
> fiche de secours, dont l'`onclick` gelé demeure, reçoit une politique de
> navigation seule (D1), pour qu'une politique fautive du formulaire ne la
> désactive jamais ; `/etat` garde `style-src 'unsafe-inline'` sous
> `default-src 'none'` ; tout le reste, `default-src 'none'`. Chrome 158 :
> 0 violation sur les deux pages, MC1 à MC3 vues ; preuve au pixel des deux
> pages (`docs/references-visuelles/CONSTAT-2026-12-01-C6-T1.md`) ; treize
> mutations rougissent (`docs/audits/C6-T1-mises-en-echec.md`). Effort réel : **M**.
>
> **À mesurer à la visite C1-T4b :** un export depuis `index.html` **et** un
> depuis le favori « Formulaire — secours V1 », sur la tablette, avec ce
> serveur. C'est la seule mesure dans le navigateur réel du cabinet, qui n'est
> documenté nulle part. Une violation y coûterait une ligne de console, jamais
> un export : le PDF est déposé même sans le hachage ni `data:` (revue).
>
> **À retirer après C1-T4b** (audit, observation 6) : la fiche de secours
> partage l'origine du formulaire sans `script-src`. Aucun chemin d'injection
> aujourd'hui ; le jour où son `onclick` disparaîtra (P12 le dira), lui donner
> la politique du formulaire.

- **Effort :** S (réel : M)
- **Process :** Allégé + audit — la politique elle-même est l'objet de l'audit ; le contrat serait une paraphrase.
- **Dépendances :** C1-T2 (le style inline doit avoir disparu)
- **Périmètre :** `serveur/serveur.py` (`end_headers`, aujourd'hui à la ligne
  2674 ; le contrat `docs/contrats/C6-T1.md` relève les références à `08c2be5`).
  **Aucun fichier de `formulaire/` n'est modifié** (D1 du contrat).
- **Travail :** toutes les bibliothèques sont vendorisées localement : une CSP
  stricte (`default-src 'self'`, pas de `unsafe-inline`) est presque gratuite.
  L'`onclick="exporterBilanPDF()"` a quitté `index.html` avec C1-T3b ; il ne
  survit qu'à `index-v1.html:26`, la fiche de secours gelée, qui reçoit donc
  une politique réduite à la navigation plutôt qu'une modification (D1).
- **Critères d'acceptation :** l'en-tête CSP est présent, la console du
  navigateur ne signale aucune violation sur un parcours complet, et un test
  vérifie la présence de l'en-tête.

### C6-T2 — Limitation des tentatives d'authentification

> **État : livrée le 30 novembre 2026** sur `main` (`cd88478`) ; audit CONFORME
> au réaudit (`docs/audits/C6-T2.md`), revue À LIVRER (`docs/revues/C6-T2.md`),
> CI verte sur les sept travaux (branche : run 45860882477 ; `main` : run
> 46402291809). Contrat : `docs/contrats/C6-T2.md`.
> Ne part au cabinet qu'avec C1-T4b. Au-delà de dix identifiants **présentés et
> refusés**, chaque refus attend 0,5 s, puis 1, 2, plafonné à 3 s ; un
> identifiant valide n'attend jamais et remet à zéro ; une requête sans
> identifiants n'est pas comptée ; oubli après 5 min sans nouvel échec ;
> `/sante` hors du mécanisme. `AUTH_REFUSEE` porte
> `route= identifiants= echecs= attente=`, sans adresse. Dix mutations
> rougissent (`docs/audits/C6-T2-mises-en-echec.md`). Effort réel : **M**.
>
> **Écart assumé au libellé (D1 du contrat).** Le compteur est **global au
> processus**, pas « par source » : un dictionnaire indexé sur l'adresse serait
> non borné, nourri par le client, et placerait une adresse en mémoire à côté de
> `/etat`. Avec une seule tablette, un compteur global protège au moins autant.
>
> **Deux constats faibles de l'audit, ouverts, sans correction de code** (ils
> découlent de D1, D2 et D5) :
> - **n° 2 — ce n'est pas une borne de cadence.** Des connexions parallèles ne
>   sont pas ralenties entre elles, et chaque succès légitime remet le compteur
>   à zéro. La vraie borne reste PBKDF2. **Aucun dossier d'audit ne doit écrire
>   « cadence limitée »** : écrire « chaque refus est retardé ».
> - **n° 3 — l'activité de la tablette est observable.** Un adversaire sans
>   identifiants qui maintient le compteur au-dessus du seuil voit ses refus
>   revenir sans délai dès que la tablette s'authentifie : il apprend quand un
>   bilan est en cours. Aucune donnée de santé ni aucun nom ne sort.
>
> Une tablette au mot de passe périmé franchit seule le seuil en une dizaine de
> minutes (fenêtre glissante, relance toutes les 60 s) : ses refus reviennent
> alors avec au plus 3 s de retard, sans perte de bilan (constat faible n° 1,
> clos par un commentaire corrigé et un test).

- **Effort :** S
- **Process :** Complet — touche l'authentification.
- **Dépendances :** aucune
- **Périmètre :** `serveur/serveur.py` (`authentifie`, ligne 363)
- **Travail :** compteur d'échecs par source avec temporisation progressive, et
  trace dans le journal technique (sans adresse IP : un compteur agrégé suffit).
  Faible gravité en réseau local, mais c'est la remarque d'audit la plus facile
  à formuler.
- **Critères d'acceptation :** dix échecs consécutifs ralentissent les réponses
  suivantes ; un identifiant valide reste accepté sans délai ; test couvrant.

### C6-T3 — Validation des données relues

> **État : livrée le 1er décembre 2026** sur `main` ; audit CONFORME
> (`docs/audits/C6-T3.md`), revue À LIVRER (`docs/revues/C6-T3.md`), CI verte
> (run 46624609357). Contrat : `docs/contrats/C6-T3.md`. Ne part au cabinet qu'avec
> C1-T4b. Tout brouillon relu passe par `relireBrouillon()`, fonction pure :
> rejet entier sur trois motifs seulement (`json`, `racine`, `version`), le
> reste élément par élément, sans borne sur les coordonnées ni sur le nombre de
> points. Un brouillon `null`, qui empêchait `demarrerApplication()` de finir
> (formulaire **et** fiche de secours), est écarté avec un message. Un brouillon
> écrit par `d43350a` est relu sans un écart (oracle T2 sur son
> `collecterBilan`) ; preuve au pixel de `index-v1.html` et `index.html`
> (`docs/references-visuelles/CONSTAT-2026-12-01-C6-T3.md`) ; seize mutations
> rougissent (`docs/audits/C6-T3-mises-en-echec.md`). Effort réel : **M**.
> Changement visible : un brouillon illisible, effacé en silence jusqu'ici,
> affiche un message rouge persistant ; les deux guides le disent.
>
> **Contrainte pour toute future migration du format de brouillon** (audit) :
> un `version` autre que `1` est rejeté **et effacé**. Le jour où le format
> passera à `version: 2`, un retour arrière vers ce code effacerait le bilan en
> cours. Une migration devra donc d'abord livrer une version qui **tolère**
> `version: 2` sans l'effacer, puis seulement écrire le nouveau format.

- **Effort :** S (réel : M)
- **Process :** Allégé + audit — validation des données relues.
- **Dépendances :** aucune
- **Périmètre :** `formulaire/script.js` (`proposerBrouillon` et `restaurerBilan`, relevés à
  `e1f1576` en `:1367` et `:1317` ; la mention « ligne 845 » était périmée)
- **Travail :** contrôler la forme de ce qui sort de `localStorage` avant de le
  réinjecter dans le DOM. Le brouillon est écrit par le site lui-même, mais il
  est modifiable depuis la console et sa structure survit aux changements de
  schéma.
- **Critères d'acceptation :** un brouillon corrompu ou issu d'un schéma
  antérieur est ignoré avec un message, sans casser le formulaire ; test Node.

### C6-T4 — Nettoyage du dépôt

> **État : livrée le 3 novembre 2026**, en deux commits.
> - Renormalisation isolée des deux `.ps1` : l'index passe en LF, le disque
>   garde CRLF et BOM, et le diff est vide sous `--ignore-cr-at-eol`.
> - Contrôle des secrets étendu à `cles-editeur/` et aux extensions de clé
>   privée, avec lecture des chemins sans guillemets. Il a été éprouvé sur
>   quatre clés factices indexées, toutes refusées.
>
> `.DS_Store` n'était déjà plus suivi. Le secret d'API DNS est sans objet
> depuis C3-T1.

> **Divergence latente à refermer, diagnostiquée le 20 octobre pendant C4-T1.**
> `.gitattributes:23` exige `*.ps1 text eol=crlf`, mais les blobs de
> `installer-demarrage.ps1` et `desinstaller-demarrage.ps1` ont été commités
> **en CRLF** avant l'ajout de `.gitattributes` (commit `daf60aa`) : leur blob
> contient 125 CR. `git diff` compare donc le fichier nettoyé (0 CR) au blob
> (125 CR) et affiche **310 lignes modifiées** sur deux fichiers que personne
> n'a touchés — contenu, mode et date intacts. Conséquences : un `git add -A`
> fait entrer ces lignes fantômes dans un commit sans rapport, et tout diff de
> revue est pollué. La correction est un `git add --renormalize` isolé, dans son
> propre commit, **jamais mêlé à une tâche** — et à vérifier contre
> `tests/test_serveur.PortabiliteWindows`, qui exige CRLF et BOM sur le disque.

- **Effort :** S
- **Process :** Direct — retrait de fichiers du suivi Git et contrôle d'intégration continue.
- **Dépendances :** aucune
- **Périmètre :** `.DS_Store`, `.gitignore`
- **Travail :** retirer `.DS_Store` du suivi Git (il est versionné) et vérifier
  que le contrôle « aucun secret versionné » de l'intégration continue couvre
  bien les nouveaux fichiers sensibles (clé de publication, secret DNS).
- **Critères d'acceptation :** `git ls-files | grep DS_Store` est vide ; le
  contrôle de l'intégration continue échoue si l'on ajoute volontairement une
  clé de publication.

### C6-T5 — Une requête malformée reçoit un code, pas un silence

> **Livrée le 8 novembre 2026** (`docs/contrats/C6-T5.md`, audit CONFORME,
> revue À LIVRER). Le dernier silence (`/%ed%a0%80.html` sous Python 3.9) est
> fermé deux fois : `confiner_fichier_servi` refuse un chemin que
> `os.fsencode` ne sait pas encoder (motif `forme-invalide`, octet nul
> compris), et un filet dans `send_head` rend 404 sur une `ValueError`, et sur
> elle seule. Le filtre d'extension et le confinement lisent la même chaîne,
> le chemin traduit que `send_head` ouvrira : des formes encodées du même
> fichier (`/index%2ehtml`, `/script.j%73`, `/index.html/.`) sont servies,
> aucun fichier nouveau ne l'est. Un chemin qui ne commence pas par `/` reçoit
> 400 après l'authentification ; `list_directory` rend toujours 404 ;
> `Server: bilan-posturo`, sans version de Python ; les caractères de contrôle
> sont échappés dans `journal.log` (pas `\`) ; une requête non analysée est
> classée `route=autre`. 473 tests ; mutations M1 à M11 et M9b
> (`docs/audits/C6-T5-mises-en-echec.md`) ; CI `42470497173` verte. Effort réel
> M. Reportés : la dérivation des routes dupliquée entre
> `test_seule_sante_sans_authentification` et `test_s2` (à factoriser en C7) ;
> un test de casse du filtre d'extension hors Windows (`test_i9` ne mord que
> sous Windows). Rien ne part au cabinet avant C1-T4b.

> **Ouverte le 15 octobre 2026**, par l'audit de C1-T3. Défaut **pré-existant**,
> non introduit par cette tâche : il est antérieur à l'ajout de `.json` dans la
> liste blanche, et se reproduit à l'identique sur `.html` et `.css`.

- **Effort :** S
- **Process :** Allégé + audit — codes de réponse sur requête malformée.
- **Dépendances :** aucune
- **Périmètre :** `serveur/serveur.py`, `autorise_lecture()` (lignes 404-434)
- **Constaté :** un octet nul encodé dans le chemin ferme la connexion sans
  réponse. `GET /journal.log%00.json` rend un `RemoteDisconnected` : l'exception
  n'est pas rattrapée dans le fil de la requête. Le serveur survit — la requête
  suivante répond 200 — et l'appel exige des identifiants valides. `/index%00.html`
  et `/style%00.css` produisent le même effet. Cause : l'extension est calculée
  sur le chemin **non décodé**, la résolution sur le chemin décodé.
  *Depuis C6-T6 (7 novembre)* : `/x%00.json` rend une 404, plus une connexion
  fermée ; le calcul de l'extension sur deux formes du chemin reste à unifier.
- **Travail :** rattraper le cas, répondre un code d'erreur, et calculer
  l'extension et la résolution sur la **même** forme du chemin.
- **À ajouter (audit de C4-T3, 6 novembre) :** l'en-tête `Server` divulgue la
  version de Python sur toutes les routes, `/sante` comprise ; le réduire à un
  nom neutre (`server_version`, `sys_version`), et tester qu'aucune réponse ne
  porte plus de numéro de version Python.
- **Critères d'acceptation :** les formes malformées — octet nul compris —
  reçoivent 400, 403 ou 404, jamais un silence ; test d'intégration couvrant
  l'octet nul sur une extension servie et une extension refusée.
- **Déjà vérifié, à ne pas refaire :** la remontée de chemin est propre. Les
  22 formes essayées contre un serveur réel (`..`, `%2e%2e`, `..%2f`, `..\`,
  `%5c`, `/....//`, `//`, `/config%2Ejson`, `?`, `#`, `/moteur/../`) laissent
  `config.json` inatteignable, en 403 ou 404.

### C6-T6 — Le gestionnaire statique ne suit pas les liens symboliques

> **Ouverte le 6 novembre 2026**, par l'audit de C2-T2. Défaut
> **pré-existant**, non introduit par C2-T2 ; mais C2-T2 fait de
> `formulaire/images/cabinet/` un dossier où l'installateur dépose des fichiers
> à la main.
>
> **État : implémentée le 7 novembre 2026** (contrat `docs/contrats/C6-T6.md`,
> amendement A1 compris), fusionnée sur `main` ; audit CONFORME (un faible,
> pré-existant, versé en C6-T7), revue À LIVRER (`docs/revues/C6-T6.md`) ;
> **livrée**. Erratum du contrat : `realpath` ne lève pas toujours sur un octet
> nul (Python 3.9 POSIX), d'où une garde explicite dans `confiner_fichier_servi`.
> Le service statique résout chaque fichier (`confiner_fichier_servi`,
> même fonction que le logo) et rend une **404 identique à celle d'un fichier
> absent** pour tout lien, jonction ou cible hors de `formulaire/` ; une ligne
> `lecture refusée motif=…` va dans `journal.log` seul. Sous Windows, une casse
> seule reste servie (tolérance gardée par `lstat` sur chaque composante) ; le
> logo la refuse avec le motif `absent`. Mises en échec :
> `docs/audits/C6-T6-mises-en-echec.md`. Rien ne part au cabinet avant C1-T4b.
> **Effet de bord (R4) :** `/x%00.json` rend désormais 404 au lieu d'une
> connexion fermée ; C6-T5 (livrée le 8 novembre) a unifié la forme du chemin
> et neutralisé l'en-tête `Server`.

- **Effort :** S
- **Process :** Allégé + audit — surface servie.
- **Dépendances :** aucune
- **Périmètre :** `serveur/serveur.py`, `autorise_lecture()` et le service des
  fichiers statiques
- **Constaté :** le gestionnaire suit tout lien symbolique posé sous
  `formulaire/`. Un lien `formulaire/images/cabinet/logo.png` → `config.json`
  ou une clé privée servirait sa cible à tout client authentifié, pourvu que
  l'extension soit servie. Il faut déjà pouvoir écrire dans `formulaire/`.
- **Travail :** résoudre le chemin demandé (`realpath`) et refuser toute cible
  hors de `formulaire/`, ou tout lien tout court, comme `valider_logo` le fait
  pour le logo ; jonction Windows comprise.
- **Critères d'acceptation :** un lien sous `formulaire/` vers un fichier hors
  racine rend 403 ou 404, jamais son contenu ; test d'intégration, mis en échec
  par mutation.
- **À noter (même audit) :** sous Windows, une différence de casse dans
  `cabinet.logo` est refusée avec le motif `lien-symbolique` alors qu'il n'y a
  aucun lien (`realpath` rend la casse du disque). Le refus échoue fermé ; seul
  le motif égare le support. À traiter avec cette tâche.

### C6-T7 — La racine web ne contient jamais la racine du cabinet

> **Ouverte le 7 novembre 2026**, par l'audit de C6-T6 (constat faible,
> pré-existant, non aggravé). Mesuré en bac à sable : si `formulaire` est
> lui-même un lien vers la racine du cabinet, `GET /config.json` rend 200.
>
> **État : livrée le 7 novembre 2026** (contrat `docs/contrats/C6-T7.md`,
> amendement A1). Audit CONFORME au réaudit (`docs/audits/C6-T7.md`), revue
> À LIVRER (`docs/revues/C6-T7.md`). Ne part au cabinet qu'avec C1-T4b : à la
> visite, lancer une fois `demarrer-serveur.bat` et lire la sortie (un
> `dossier_pdf` sous `formulaire` y refuserait de démarrer). Le serveur
> **refuse de démarrer** (code 1) quand la racine web résolue contient la
> racine du cabinet ou le dossier des bilans : `journal.log` porte les chemins
> résolus, `technique.log` le seul motif fermé (`DEMARRAGE_REFUSE`), la console
> le geste à faire. Le contrôle précède `os.makedirs` et toute ouverture de
> socket. Boucle `lstat` : un préfixe absent passe au suivant, Windows ne
> journalise plus `illisible` pour un absent. Après audit : comparaison en NFC
> (contournement par une autre forme Unicode sous macOS), `verdict_certificat`
> lit le jeton `DEMARRAGE` exact. Mises en échec M1 à M14 :
> `docs/audits/C6-T7-mises-en-echec.md`. W1 (jonction réelle) et U9 verts en
> CI Windows 3.9 et 3.13 (run 42416314295).
>
> **Consigné, non corrigé (audit) :** un préfixe `\\?\` écrit à la main dans
> `dossier_pdf` n'est pas normalisé ; un `formulaire` lié à un sous-dossier du
> cabinet (`serveur/` par exemple) n'est pas refusé, conforme à D3 : seul le
> filtre d'extensions le protège alors.

- **Effort :** S
- **Process :** Allégé + audit — surface servie.
- **Dépendances :** C6-T6
- **Périmètre :** `serveur/serveur.py`, calcul et contrôle de `FORMULAIRE` au
  démarrage
- **Constaté :** la décision D2 de C6-T6 accepte une racine web atteinte par
  un lien (`base = realpath`), sans distinguer un lien qui déplace la racine
  d'un lien qui lui fait englober le dossier d'installation. Il faut une
  manipulation locale improbable ; ni le paquet ni l'installateur ne la
  produisent.
- **Travail :** au démarrage, refuser de servir si la racine web résolue
  contient la racine du cabinet résolue (ou lui est égale) ; message clair,
  rien dans `technique.log` qui nomme un chemin.
- **Critères d'acceptation :** `formulaire` lié à la racine du cabinet → le
  serveur refuse de démarrer, ou rend 404 sur `config.json` ; test en bac à
  sable, mis en échec par mutation.
- **À noter (même audit) :** un lien physique NTFS sous `formulaire/` reste
  invisible à tout contrôle de chemin. *Soldé par C6-T5 :* l'extension est
  calculée sur le chemin décodé et la page d'index reste fermée
  (`list_directory` rend 404, critère A6) ; ne pas compter sur le 403 de
  `/journal.log%2f.html`, la barrière est le confinement.
  Sous Windows, un fichier absent dans un dossier demandé avec une autre casse
  est journalisé `illisible` au lieu de passer à la 404 ordinaire (même
  réponse, ligne de `journal.log` seule différente ; revue de C6-T6) :
  traiter `FileNotFoundError` dans la boucle `lstat` comme un absent.

### C6-T8 — La négociation TLS a un délai

> **État : livrée le 18 novembre 2026** sur `main` ; audit CONFORME
> (`docs/audits/C6-T8.md`), revue À LIVRER (`docs/revues/C6-T8.md`), CI verte
> sur les sept travaux, Windows 3.9 et 3.13 compris. Part au cabinet avec
> C1-T4b ; la précondition 1 de D-M3 ne se lève qu'à cette installation. Contrat :
> `docs/contrats/C6-T8.md`. La négociation a lieu dans `finish_request`, donc
> dans le fil de la connexion, bornée par `DELAI_NEGOCIATION_TLS_SECONDES = 10`
> (échéance totale) ; `get_request()` est retirée ; l'expiration est journalisée
> `TLS_REFUSE raison=delai-depasse`, sans adresse. Six mutations rougissent
> (`docs/audits/C6-T8-mises-en-echec.md`). **À mesurer à la visite C1-T4b :**
> la tablette ne doit produire aucune ligne `delai-depasse` en usage normal
> (sinon, tâche de suivi : les rendre muettes, D3 du contrat).
>
> **Ouverte le 12 novembre 2026**, par le réaudit de C5-T2a (observation 4,
> gravité élevée, **antérieure** : présente en production sur `d43350a`).
> La socket d'écoute est chiffrée (`wrap_socket(..., server_side=True)`) : la
> négociation a lieu dans `accept()`, sur le fil principal, sans délai. Une
> seule connexion TCP ouverte et muette depuis le réseau local, sans
> identifiant, fige tout le serveur : plus aucun dépôt, `/sante` muette. Le
> délai d'inactivité de 120 s posé par C5-T2a (`Gestionnaire.timeout`) ne
> s'applique qu'après. Aucun bilan perdu (la tablette garde sa file), mais le
> cabinet ne dépose plus jusqu'à la fermeture de la connexion.

- **Effort :** S
- **Process :** Allégé + audit — surface exposée, chemin de chaque dépôt.
- **Dépendances :** aucune. **À livrer avant la visite de C1-T4b**, pour
  partir au cabinet avec elle (aucun accès distant d'ici là).
- **Périmètre :** `serveur/serveur.py`, `get_request()` et ouverture de la
  socket d'écoute.
- **Travail :** sortir la négociation du fil principal (accepter en clair,
  puis `wrap_socket` avec délai dans le fil de la requête), ou borner
  `accept()` par un délai sur la socket acceptée ; garder ALPN, la
  journalisation `TLS_REFUSE` sans adresse et le refus de tout repli en clair.
- **Critères d'acceptation :** en bac à sable, une connexion TCP ouverte et
  muette n'empêche pas un dépôt concurrent d'aboutir, ni `/sante` de répondre ;
  la connexion muette est fermée au plus tard au délai fixé ; Chrome négocie
  toujours (ALPN) ; test mis en échec par mutation, joué sous `-O` et en CI
  Windows.

### C6-T9 — La sauvegarde automatique n'efface plus un brouillon proposé

> **État : livrée le 1er décembre 2026** sur `main` ; audit CONFORME
> (`docs/audits/C6-T9.md`), revue À LIVRER (`docs/revues/C6-T9.md`), CI verte sur
> les sept travaux (run 46657269532). Contrat : `docs/contrats/C6-T9.md`. Ne part
> au cabinet qu'avec C1-T4b. Un drapeau `brouillonPropose`, posé quand la barre
> s'affiche, empêche un formulaire **vide** d'effacer le brouillon proposé : le
> filet de 15 s, un `change` sur formulaire vierge, une case cochée puis décochée
> et un « Restaurer » sans correspondance l'effaçaient (quatre chemins mesurés).
> Une saisie réelle reste écrite ; « Ignorer », « Nouveau bilan » confirmé et un
> « Restaurer » qui applique quelque chose lèvent la protection. Rien de visible
> ne change. Constat Chrome à 20 s sur les deux pages, preuve au pixel
> (`docs/references-visuelles/CONSTAT-2026-12-01-C6-T9.md`), dix mutations dont
> trois de sévérité excessive (`docs/audits/C6-T9-mises-en-echec.md`). Effort
> réel : **M**. **À rejouer à la visite C1-T4b :** veille réelle de la tablette
> et onglet déchargé.
>
> **Ouverte le 1er décembre 2026**, par le contrat de C6-T3 (§4, hors
> périmètre) et confirmée par son audit. Défaut **antérieur**, présent en
> production sur `d43350a`.

- **Effort :** S
- **Process :** Allégé + audit — touche à la conservation d'un bilan en cours.
- **Dépendances :** C6-T3 (livrée)
- **Périmètre :** `formulaire/script.js` (`sauvegarder`, le filet de 15 s
  posé par `initSauvegarde`)
- **Constat :** quand un brouillon est proposé et pas encore restauré, le
  formulaire est vierge ; le filet de 15 s appelle `sauvegarder()`, qui voit un
  bilan vide et fait `removeItem(CLE_BROUILLON)`. Le brouillon reste
  restaurable par le bouton, qui en garde une copie en mémoire, mais il est
  **perdu si l'onglet se recharge** avant le clic. C'est un chemin réel de perte
  d'une consultation en cours.
- **Travail :** tant qu'un brouillon est proposé et ni restauré ni ignoré, ne
  pas l'effacer du stockage (ni par le filet, ni par une saisie vide).
  `tests/test_brouillon.js` porte déjà T10c (le brouillon proposé reste dans le
  stockage après `initSauvegarde()`) : l'étendre à l'avance des minuteries.
- **Critères d'acceptation :** un brouillon proposé survit à 15 s, à 60 s et à un
  rechargement simulé ; « Ignorer » l'efface toujours ; test Node mis en échec
  par mutation ; preuve au pixel de `index-v1.html` (la fiche de secours charge
  `script.js`).

### C6-T10 — Ni une saisie ni « Ignorer » ne font perdre un bilan pendant qu'un brouillon est proposé

> **Livrée sur branche le 23 décembre 2026** (`c6-t10-brouillon`, `5298900`), à fusionner après le
> jour J par `repetition-ensemble-23`. Second audit : deux défauts, corrigés avec leurs tests, relus,
> sans troisième audit. Restes et essai sur la tablette : feuille de route de la branche.
> **C6-T13** (le serveur ne démarre jamais à côté d'un autre), sur `c6-t13-port-tenu` (`78400a2`),
> auditée CONFORME, suit le même chemin ; **C6-T14** (refus non relancé par Windows) y est candidate.
> **C6-T15** (aucun PDF vide ni tronqué annoncé réussi : anciens iPad, tablette tournée pendant l'export),
> sur `c6-t15-capture-limite`, auditée CONFORME : c'est cette branche, qui contient toutes les autres, qu'on
> fusionne après le jour J. Fiches C6-T11 à C6-T15 : feuille de route de la branche.

> **Ouverte le 1er décembre 2026**, par le contrat, l'audit et la revue de C6-T9.
> Défauts **antérieurs**, présents en production sur `d43350a`, non aggravés par
> C6-T9.
>
> **e1 (brouillon) codée le 23 décembre 2026** sur branche (`c6-t10-brouillon`, à fusionner après
> le jour J), à auditer : mises en échec `docs/audits/C6-T10-mises-en-echec.md`, preuve au pixel
> `docs/references-visuelles/CONSTAT-2026-12-23-C6-T10.md`. Essai sur la tablette dû.
>
> **e2 (restes de la file, dans la page) codée le 23 décembre 2026** sur la même branche, à
> auditer : refusé gardé 10 s en file, « C'est fait » pendant la copie, deux onglets à stockage
> plein, cause redite, nom libre dans le dossier choisi. Dossier Android réel non essayé.
>
> **Audit et revue corrigés le 23 décembre 2026** (contrat §13), à relire : nom du PDF et boutons
> pendant l'export, une place par contenu, place libérée par le déposé, onglets à la même photo,
> départ par la file noté, fichier vide retiré.
>
> **Restent ouverts** : F2 (une horloge avancée efface ce qui est de côté, à trancher avec la règle
> des 30 jours) ; F3 (marque « sur le PC » non portée par l'entrée) ; O1 (nom du fichier en
> console) et O2 (message de place toutes les 15 s), antérieurs ; tablette pleine et deux onglets
> à la même photo. Après fusion avec C9-T4, compléter la phrase « L'adresse du PC a changé » du
> mode d'emploi : les bilans gardés en haut de la page restent aussi à l'ancienne adresse.
>
> **Second audit, 23 décembre** : M3 (deux onglets sans fin) et F7 (boutons du stylet) corrigés ;
> M4 couverte par une consigne (fermer les onglets avant la version neuve). Restent, sans code :
> M4 dans le code (la saisie dans un onglet d'avant empile des copies partielles) ; F8 (boutons
> gris pendant l'envoi sans un mot : annoncer « Export en cours… ») ; F9 (effacement pas encore
> écrit quand un autre onglet reprend la photo : sauvegarder au passage en arrière-plan) ; F10
> (`retirerVide` mesure puis retire : intervalle entre les deux).
>
> **Cadrage du 23 décembre 2026**, contrat `docs/contrats/C6-T10.md`, deux livraisons.
> Les quatre constats sont reproduits dans un vrai Chrome (N9), et quatre
> autres pertes trouvées en décrivant les états. **e1** : le brouillon proposé et la saisie ne
> partagent plus une place ; une seconde clé garde le premier, 30 jours au plus. **e2** : les
> restes de C6-T11 dans la page, et un nom libre pour la copie dans le dossier de la tablette.
> Part de `c6-t11-e2-serveur`, à fusionner après le jour J. Les restes du serveur vont à C6-T12.

- **Effort :** L (e1 : M ; e2 : S à M)
- **Process :** Allégé + audit — touche à la conservation d'un bilan en cours.
- **Dépendances :** C6-T9 (livrée)
- **Périmètre :** `formulaire/script.js` (`sauvegarder`, `proposerBrouillon`)
- **Constats :**
  - **Une saisie écrase le brouillon proposé.** Si la praticienne saisit avant
    de trancher, l'ancien brouillon n'existe plus qu'en mémoire (la barre) et
    disparaît au rechargement (C6-T9, D3).
  - **« Ignorer » après une saisie efface la saisie en cours**, et non l'ancien
    brouillon déjà remplacé dans le stockage (revue de C6-T9, mineur) ; au plus
    15 s de saisie perdues, jusqu'au filet suivant.
  - **« Restaurer » lève la protection dès qu'une clé correspond**, même vide :
    un brouillon dont le contenu tient sous des clés absentes de la page annonce
    « Bilan restauré. » puis s'efface au filet (audit de C6-T9, faible ; chemin
    quasi inexistant tant que les clés sont gelées).
  - **Plusieurs onglets** : un onglet ouvert avant le brouillon, formulaire vide,
    efface la clé à chaque filet (audit de C6-T9, observation).
- **Piste :** garder le brouillon proposé sous une **seconde clé** tant qu'il n'est
  pas tranché, ne lever la protection de « Restaurer » que si le formulaire est
  devenu non vide, et faire porter « Ignorer » sur la seconde clé.
- **Critères d'acceptation :** aucun des quatre chemins ne perd de contenu sans
  geste explicite ; clés et format écrits inchangés ; test Node mis en échec par
  mutation ; preuve au pixel des deux pages.

### C6-T11 — La file d'attente ne perd ni ne double un bilan, et l'écran dit vrai

> **Ouverte le 22 décembre 2026**, par C7-T3a. Cadrée le même jour : contrat
> `docs/contrats/C6-T11.md`, deux livraisons.
>
> **e1 (navigateur) livrée sur branche le 22 décembre 2026** (`c6-t11-e1-navigateur`,
> à fusionner après le jour J) : P7, P5, P11, P14, P3, P4, P8 et P9 corrigés
> dans `formulaire/script.js`, seul fichier du produit modifié. Auditée non conforme et
> revue « à corriger » le 23 décembre, puis reprise le même jour (contrat §7.5 : un bilan
> que seul un geste peut sauver entre dans une liste « à transférer », montrée par la
> barre). Réauditée non conforme le même jour (constats R1 à R8) et reprise (§7.5, Q1 à
> Q6) : « C'est fait » demande confirmation, un refusé reste en file tant que son
> inscription n'est pas écrite, la barre dit quand la saisie à l'écran est la seule
> trace. **Vérification finale : conforme sous réserve, rien ne bloque la livraison** ;
> CI `51231238414` verte sur 9 jobs. Restes d'e1 : liste plus bas.
> **Avant tout retour à une version antérieure à la liste « à transférer » :** transférer
> les bilans signalés, puis vider la liste ; l'ancienne page ne la montre pas (§11).
> Mises en échec
> `docs/audits/C6-T11-mises-en-echec.md`, preuve au pixel
> `docs/references-visuelles/CONSTAT-2026-12-22-C6-T11.md`.
>
> **e2 (serveur) livrée sur branche le 23 décembre 2026** (`c6-t11-e2-serveur`, partie
> d'e1, à fusionner avec elle après le jour J) : P10, P13, P1, P2 et P12 corrigés dans
> `serveur/serveur.py`. Le PC répond à un refus puis lit et jette le corps (60 Mo et 20 s au
> total), répond 408 à un transfert interrompu, reconnaît un bilan renvoyé à ses octets et
> écrit sous un verrou. **Mesure sous Windows** (Chrome de la CI, en direct, bilan de
> 1,5 Mo) : avant, 19 refus perdus sur 20, les bons identifiants perdus 3 fois sur 3, la 413
> de 31 Mo 5 fois sur 5 ; après, 40 « code 401 » sur 40 en deux séries. La 413 s'est encore
> perdue **une fois** sur les cinq premiers essais, puis jamais sur 260 (31 Mo) et 10
> (45 Mo) ; cause non trouvée : un échec de P10 sur la seule 413 se capture, il ne se relance
> pas (l'assertion donne la durée, la réception par le PC et les dernières lignes `DEPOT`).
> Le constat 5 de l'audit d'e1 est corrigé (`script.js` : E2, E5 et E7 redisent la cause du
> dernier essai). **P6 écarté** (D8).
> **Auditée conforme sous réserve et revue « à livrer »** le 23 décembre, puis une passe de
> corrections : le verrou s'attend 10 s au plus (au-delà, 500 et le bilan reste en file), une
> erreur avant le choix du nom est journalisée, un bilan que la tournée vient de refuser
> n'est plus redit en attente, et les trous des tests sont bouchés.
> Mises en échec : `docs/audits/C6-T11-mises-en-echec.md`.
>
> **Restes d'e2 :**
>
> - *faible* — « Les bilans sont toujours en attente : … » (R2) garde la cause du dernier geste
>   si une reprise automatique échoue ensuite pour une autre ;
> - *faible* (constat 3 de l'audit) — aucun plafond des lectures jetées simultanées : 300
>   connexions sans mot de passe envoyant 60 Mo ont porté un dépôt de 0,08 à 5,8 s (boucle
>   locale). Au-delà d'un nombre fixé, fermer comme avant ;
> - au-delà de 60 Mo, une 413 peut encore se perdre (D5) ; l'essai sur la tablette (contrat
>   §12, veille, Wi-Fi coupé en plein envoi) reste dû.
>
> **Tâche candidate, distincte de C6-T11 : un bilan écrasé quand `os.path.exists` répond faux
> à tort** (micro-coupure d'un `dossier_pdf` en partage réseau). `os.replace` écrase alors le
> bilan existant ; joué par injection par l'audit d'e2, identique avant e2 : la seule voie
> d'écrasement qu'il ait trouvée. Rien n'est codé. Pistes, à mesurer sous Windows et sur un
> vrai partage :
>
> - `os.rename` au lieu de `os.replace` : sous Windows il refuse une destination existante
>   (`FileExistsError`, passer au nom suivant) ; sous Linux et macOS il écrase sans rien
>   dire, donc un test ne vaut que sous Windows, et le POSIX resterait découvert. Sur un
>   partage, un renommage dont la réponse se perd peut paraître échoué alors qu'il a eu lieu
>   (le renvoi serait alors reconnu à ses octets) ;
> - `os.link` du fichier temporaire vers le nom, puis retrait du temporaire : refus atomique
>   d'une destination existante, sous les trois systèmes ; mais les liens physiques manquent
>   sur FAT, exFAT et bien des partages, qui demanderaient un repli ;
> - réserver le nom par `open(..., "xb")` avant le renommage : création exclusive tenue par
>   NTFS et SMB2, moins sûre sur d'anciens partages NFS ; mais un arrêt entre les deux laisse
>   un PDF vide, et « un bilan n'apparaît qu'entier » cesse d'être vrai.
>
> **Après le jour J** : `docs/production/mise-a-niveau-cabinet-01.md` (l. 1022) cite encore
> « Envoi au PC différé » ; le remplacer par les messages d'e1 quand la version sera livrée.
>
> Défauts **constatés** à l'ouverture. Seul P6 reste décrit par un cas `CONSTAT` de
> `tests/test_file_navigateur.js` ; ceux de P1 à P5, P8 et P10 sont inversés. Mesures :
> Chrome de bureau, panne provoquée ou injectée ; aucune n'a été observée au cabinet.

| N° | Défaut |
|---|---|
| P10 | **Sous Windows, le refus d'un dépôt ne parvient pas à la tablette.** Le serveur répond 401 sans lire le corps puis ferme : sur un bilan de 1,5 Mo, la réponse est perdue (154 fois sur 155 mesurées, Chrome, sans relais) et l'écran dit « serveur injoignable » et l'invite de mot de passe n'apparaît pas : les bons identifiants prêts, le bilan ne part pas (40 sur 40). Aléatoire sous Linux, rare sous macOS ; aucune perte sur un dépôt de 200 octets ni après le seuil de 10 refus. Le bilan reste en file. La version du cabinet (`d43350a`) refuse aussi sans lire le corps et n'émet aucune autre requête que le dépôt : **concernée par lecture du code, non mesurée** |
| P7 | `transactionFile` conclut sur `request.onsuccess`, pas sur `transaction.oncomplete`. Un échec au commit (quota) annonce « déposé sur le PC : null » en vert, sans rien sur le PC **ni en file** (mesuré par une transaction avortée à la main, hors suite) |
| P5 | File illisible : `listerFile` rend `[]`. « Réessayer » annonce « Tout est déposé sur le PC. » avec des bilans en attente ; l'export annonce « … et déposé sur le PC : null », PC éteint compris |
| P1 | Réponse perdue après écriture : doublon `-2`, sans un mot à l'écran |
| P2 | Deux onglets écoulent la même file : doublon `-2` |
| P3 | Export pendant un écoulement : le bilan attend la relance suivante et l'écran dit « le PC refuse le dépôt (cause inconnue) », alors que le PC va bien |
| P4 | Le bandeau orange « Envoi au PC différé » reste affiché après le départ réussi du bilan |
| P6 | Page rechargée PC éteint : page d'erreur de Chrome, aucun compteur visible ; les bilans restent en file |
| P8 | Ligne coupée pendant l'envoi alors que `/sante` répond : « le PC refuse le dépôt (serveur injoignable) », deux affirmations contraires |
| P9 | Un message d'erreur persistant affiché moins de 6 s après un succès est masqué par la minuterie de ce succès (`annoncer` ne l'annule que pour un message non persistant) ; mesuré en isolant la fonction, hors suite |
| P11 | Un refus définitif pendant une reprise retire le bilan de la file sans un mot ; « Réessayer » annonce « Tout est déposé sur le PC. » (lecture) |
| P12 | Deux dépôts simultanés de bilans différents au même nom : l'un écrase l'autre, les deux sont annoncés déposés (mesuré sur les deux fonctions, pas à travers HTTP) |
| P13 | Tablette endormie en plein envoi : le serveur répond 400 « Transfert interrompu », que la page tient pour un refus définitif (lecture) |
| P14 | Le message de l'export porte sur la tournée et non sur ce bilan ; une copie tablette en échec fait dire « Rien n'a été enregistré » (lecture) |

- **Piste pour P10 (serveur) :** lire et jeter le corps, borné au plafond de 30 Mo,
  avant de fermer sur un refus (401, et par le même chemin 413 et 400 d'en-tête, **non
  mesurés** : un 413 perdu serait retenté sans fin). À noter : à l'export, la demande
  de licence précède le dépôt et provoque l'invite ; la reprise seule (bouton,
  minuterie) n'en provoque aucune.
- **Ordre proposé :** P10 d'abord s'il est confirmé au cabinet ; puis P7 et P5 (l'écran
  affirme un dépôt qui n'a pas eu lieu), P1 et P2 (doublon chez un patient), enfin les
  libellés.

**Restes d'e1**, versés par la vérification finale (`docs/audits/C6-T11-e1.md`) :

- *moyen* — un refusé retiré de la file moins de cinq secondes après le refus, Chrome tué
  aussitôt : l'écran est muet à la réouverture. Ne le retirer que 10 s après le refus ;
- *faible* — « C'est fait » confirmé pendant que la copie sur la tablette traîne : le bilan
  n'est plus dans la liste. Le réinscrire à la fin de la copie ;
- *faible* — deux onglets et `localStorage` plein puis libéré : une liste écrase l'autre.
  Fusionner par identifiant après un échec d'écriture ;
- *faible* — bilan hors file et stockage plein : plus rien après un rechargement. Le dire
  dans le mode d'emploi.

**Hors périmètre de C6-T11, à cadrer :**

- la copie dans le dossier choisi sur la tablette remplace un fichier du même nom
  (deux bilans d'un même patient le même jour) : cadré par C6-T10, e2 ;
- un bilan qui échoue toujours (Blob illisible, envoi de plus de 20 s) retient ceux
  qui le suivent dans la file ;
- `navigator.storage.persist()` contre l'éviction du stockage de la tablette.

### C6-T13 — Le serveur ne démarre jamais à côté d'un autre

> **Codée et auditée CONFORME le 23 décembre 2026**, sur la branche `c6-t13-port-tenu` : contrat
> `docs/contrats/C6-T13.md`, audit `docs/audits/C6-T13.md` (trois constats de texte, corrigés).
> Pas encore fusionnée. Vue à la répétition du jour J (`docs/essais/C1-T4b-repetition-ci.md`).
>
> **Fusion avec `c9-t4-paquet-propre` :** conflit sur `docs/Mode_emploi.md`. Prendre la version de
> C9-T4 et porter les **deux** textes dans `docs/exploitation.md` : la ligne « Port 8000 indisponible »
> du tableau des messages, et la ligne `port-indisponible` de la table des motifs.

- **Effort :** S
- **Process :** Allégé + audit — touche au démarrage du serveur : un refus à tort prive le cabinet de dépôt.
- **Dépendances :** C6-T11 e2 (même fichier) ; à fusionner après elle, après le jour J.
- **Périmètre :** `serveur/serveur.py` (`ServeurBilan`, `demarrer`), `installer-demarrage.ps1`
- **Constat :** sous Windows, le port tenu par un autre serveur fait échouer la double pile, le repli en
  IPv4 réussit, et deux serveurs répondent : l'un à `localhost`, l'autre à la tablette. L'inverse existe
  aussi : la double pile s'ouvre par-dessus un serveur en IPv4 seul.
- **Travail :** sous Windows, essayer les deux familles et refuser sur `EADDRINUSE` seulement ; garder le
  repli pour toute autre erreur ; écrire `DEMARRAGE_REFUSE refus motif=port-indisponible` ; arrêter
  l'installateur si le port reste tenu. `SO_EXCLUSIVEADDRUSE` est écarté sur mesures : il refuserait un
  cabinet où un logiciel n'écoute que sur la boucle locale.
- **Critères d'acceptation :** refus face à un serveur en double pile ou en IPv4 ; démarrage face à un
  logiciel limité à `127.0.0.1` ou `::1` ; relance immédiate au premier essai ; mutations du contrat ;
  CI Windows verte, tests joués et non sautés.
- **À voir à part :** C6-T14, ci-dessous.

### C6-T14 — Un serveur arrêté en erreur repart tout seul

> **Codée, auditée, CI verte le 23 décembre 2026** sur la branche `c6-t14-relance` (base `repetition-ensemble-23`), à
> fusionner après elle, après le jour J : contrat `docs/contrats/C6-T14.md`, audit
> `docs/audits/C6-T14.md`. D1 (relancer aussi un refus de démarrer) confirmée par Baptiste le 24 décembre.

- **Effort :** S
- **Process :** Allégé + audit — touche au démarrage du serveur et à la mise à jour.
- **Dépendances :** C6-T13, C5-T2
- **Constat :** avec les réglages de l'installateur, Windows ne relance **ni** un code 1, **ni** un
  plantage, **ni** un processus tué (mesuré sur Windows Server 2022, 2025 et Windows 11 ARM64).
  `-RestartCount` ne couvre que le programme introuvable. Le serveur restait arrêté jusqu'au prochain
  démarrage du PC, alors que le mode d'emploi promet qu'il « se relance tout seul ».
- **Travail :** un second déclencheur toutes les cinq minutes sur la tâche du serveur ; la bascule d'une
  mise à jour arrête de force tout serveur relancé pendant la pose des fichiers.
- **Reste dû :** l'essai après un vrai redémarrage du PC, sur Windows x64. Un cabinet déjà installé
  n'obtient la relance qu'en rejouant l'installateur, le pilote compris.
- **Restes de l'audit, à cadrer :** `maj.py` devrait refuser une tâche **désactivée** avant tout arrêt du
  serveur (`existe()` la dit présente, puis `/Run` échoue) ; une tâche oubliée désactivée n'apparaît ni
  sur `/etat` ni dans `technique.log`.

### C6-T15 — Aucun PDF vide n'est annoncé comme réussi

> **Ouverte et codée le 24 décembre 2026** sur la branche `c6-t15-capture-limite` (base
> `c6-t14-relance`), à fusionner après elle, après le jour J : contrat `docs/contrats/C6-T15.md`.

- **Effort :** S
- **Process :** Allégé + audit — l'export est le geste qui conserve un bilan.
- **Dépendances :** C6-T10, C6-T11 (même fonction)
- **Constat :** au-delà d'une certaine surface, Safari perd l'image du bilan **sans lever d'erreur** : trois
  pages vides, annoncées « déposé sur le PC ». Reproduit sous WebKit avec la borne des iPad d'avant
  iPadOS 18, simulée ; jamais constaté sur un vrai appareil.
- **Second constat, trouvé par l'audit et présent en production :** une tablette tournée pendant la capture
  donnait un PDF sans la fin du bilan, annoncé réussi. Reproduit sous WebKit et Chromium.
- **Travail :** relire la capture, recommencer plus petit quand elle est perdue, la refaire quand la page a
  changé, refuser sinon ; contrôler chaque page avant de l'ajouter au PDF.
- **Reste dû :** l'essai sur un vrai iPad, qui couvrira aussi l'Apple Pencil, la pose du certificat et la
  conservation du stockage par Safari après plusieurs jours sans visite.
- **À voir à part :** sous Safari, les trois champs « Pointure » sortent en très petit dans le PDF.

---

## C7 — Filet de tests

**Pourquoi.** 57 tests Python couvrent le serveur ; côté navigateur, seule la
file d'attente des dépôts est testée (`tests/test_file_depots.js`). Les ~1 100
autres lignes de `script.js` ne le sont pas, dont la pagination PDF, qui est la
partie la plus subtile du projet. Chaque régression non rattrapée par un test
devient un appel de support, et un appel de support consomme la marge du mois.

### C7-T1 — Tester `calculerPages()`

> **État : livrée le 3 novembre 2026.** `tests/test_pagination.js`, branché en
> intégration continue à côté de `test_file_depots.js`. Sept cas : les cinq
> demandés, plus une coupe ordinaire et une page unique. Des invariants sont
> vérifiés à chaque découpage : pages contiguës, première page en haut,
> dernière page au bas du document, aucun bloc ne déborde. La fonction est
> extraite du fichier de production, jamais recopiée.
>
> **Mises en échec :** trois mutations sur quatre rougissent. La quatrième
> retire la boucle `while (… blocs[i].bas <= debut) i++` qui suit une coupe
> franche. Elle reste verte parce que cette boucle **ne peut jamais avancer** :
> après la coupe, le bloc courant est par construction plus bas que la
> nouvelle limite. C'est du code mort, sans conséquence, à retirer lors d'une
> tâche qui touche `script.js`, pas ici (process Direct : tests seuls).

- **Effort :** S
- **Process :** Direct — tests seuls, aucun code de production modifié.
- **Dépendances :** aucune
- **Périmètre :** `tests/test_pagination.js` (nouveau), `formulaire/script.js:94`
- **Travail :** `calculerPages(blocs, hauteurPagePx, hauteurTotalePx)` est une
  fonction pure : c'est la prochaine à tester, et la moins chère. Cas à couvrir :
  bloc plus haut qu'une page, bloc qui tombe pile sur la coupe, dernier bloc,
  liste vide, hauteur totale nulle.
- **Critères d'acceptation :** les cinq cas passent, le test tourne en
  intégration continue à côté de `test_file_depots.js`.

### C7-T2 — Tester le moteur de rendu

> **État : livrée le 2 décembre 2026** sur la branche `c7-t2-moteur`
> (contrat `docs/contrats/C7-T2.md`, journal `docs/audits/C7-T2-mises-en-echec.md`) ;
> audit CONFORME (`docs/audits/C7-T2.md`), revue À LIVRER (`docs/revues/C7-T2.md`),
> CI verte sur les sept travaux (run 46926540159), `test_logo.js` compris. `tests/test_moteur.js`
> (159 cas) : l'arbre exact des huit types, un refus par règle (1 à 20) et par
> refus « sécurité du moteur » avec le conteneur intact, la table type par
> disposition jugée par la signature du contrôle, une panne simulée à chaque appel
> de construction, et quatre gardes dérivées du code et de la spécification.
> `tests/test_suites_node.py` exige chaque `tests/test_*.js` dans `npm test` et
> dans `tests.yml` : il a fait entrer `test_logo.js` en CI, absent depuis le
> 6 novembre. Aucun fichier de `formulaire/` modifié. Les constats ci-dessous
> sont **consignés, non traités**.
>
> - **Règle 8 : un seul emplacement nommé.** La spécification (§7) exige de
>   nommer « les deux emplacements en cause » ; le message ne nomme que le
>   second (`rendu.js:747`, `règle 8 : « cle » de champ dupliquée (bloc 0,
>   champ 1) : x`). Les tests n'affirment que le second.
> - **`defaut` accepté mais jamais rendu.** Permis sur `texte`, `zone-texte`,
>   `date`, `case` (`rendu.js:145, 460`), décrit « Valeur préremplie »
>   (`schema-formulaire.md:413`), mais `creerControleSaisie()` l'ignore en
>   silence. Aucun schéma ne l'emploie (D4) : à trancher avant le premier client
>   qui le demanderait (le rendre, ou le refuser).
> - **Collision d'`id` non vue.** Une `cle` de bloc ou un `titre_cle` égal à la
>   `cle` d'un champ est accepté (`validerSchema` rend `[]`) et produit deux
>   éléments de même `id` ; le code le reconnaît (`rendu.js:362-365`, « défaut
>   préexistant, hors périmètre »). Seul le cas des cellules de grille est fermé
>   (règle 18).
> - **Commentaire périmé.** `rendu.js:498` parle de « 14 règles numérotées » : il
>   y en a 20.
> - **Limite du groupe D** : une table de compatibilité qui se *restreint*
>   (par exemple `date` retiré de `atcd`) ne fait rougir aucune suite (M26 du
>   journal) ; la dérive échoue sûre, un schéma est refusé et non mal rendu.

- **Effort :** M
- **Process :** Allégé — le contrat court sert à fixer les cas couverts, pas à cadrer du code.
- **Dépendances :** C1-T3
- **Périmètre :** `tests/test_moteur.js`
- **Travail :** un schéma de référence produit un DOM attendu ; chaque type de
  champ a son cas ; un schéma invalide produit une erreur et non un rendu
  partiel.
- **Critères d'acceptation :** tous les types du vocabulaire C1-T1 sont couverts.

### C7-T3 — Vérifier la file d'attente dans un vrai navigateur

> **C7-T3a livrée sur branche le 22 décembre 2026** (`c7-t3-file-navigateur`, à
> fusionner après le jour J) : contrat `docs/contrats/C7-T3.md`, mises en échec
> `docs/audits/C7-T3a-mises-en-echec.md`. `tests/test_file_navigateur.js` pilote un
> vrai Chrome contre le vrai `serveur.py`, en bac à sable et en HTTPS, et tourne en
> intégration continue sous Linux et Windows.
>
> **C7-T3 reste ouverte : l'essai à la main sur la tablette du cabinet reste dû.**
> La suite ne juge ni Android, ni le toucher, ni un vrai Wi-Fi, ni l'installation
> de l'autorité sur la tablette, ni l'éviction du stockage.
>
> **Sa procédure est écrite** (C3-T4) : bloc F de la liste de contrôle de
> `docs/recette-installation.md` (serveur arrêté puis relancé, Chrome fermé, Wi-Fi
> coupé), avec la date, la version, la tablette et Chrome à consigner. Elle ne couvre
> ni l'éviction du stockage ni les cas du §12 du contrat C6-T11 (mot de passe changé,
> mise en veille, stockage presque plein).

- **Effort :** S
- **Process :** Direct — essai manuel sur la tablette du cabinet, à consigner.
- **Dépendances :** aucune
- **Périmètre :** `docs/recette-installation.md`
- **Travail :** la file n'a jamais tourné sur un IndexedDB réel ; elle est
  validée sur un double simulé. Générer un bilan serveur arrêté sur la tablette
  du cabinet, relancer le serveur, voir le bilan partir seul. Consigner le
  résultat.
- **Critères d'acceptation :** essai réalisé et consigné, avec la date et la
  version.

### C7-T4 — Recette du parc en intégration continue

> **État : écrite le 22 décembre 2026, sur la branche `c7-t4-recette-parc`, pas fusionnée.** Les
> vrais paquets d'un client sont installés sur un Windows neuf, mis à jour par la tâche SYSTEM,
> ramenés en arrière puis retirés : vingt-trois constats et sept mises en échec, à la demande
> (`docs/audits/C7-T4-mises-en-echec.md`). Ce que cette recette ne prouvera jamais reste dû aux
> fiches sur machine virtuelle (`docs/contrats/C7-T4.md`, §4). Un défaut du produit relevé en
> chemin, à l'étape 3 de l'installateur, est consigné en fin de contrat.

- **Effort :** M
- **Process :** Allégé — intégration continue, hors du chemin d'exécution du cabinet.
- **Dépendances :** C5-T2
- **Périmètre :** `.github/workflows/`
- **Travail :** ajouter un travail qui installe le paquet dans une VM Windows
  propre, applique une mise à jour, vérifie `/sante` et `/etat`. C'est le seul
  moyen de ne pas découvrir les défauts d'installation chez le client.
- **Critères d'acceptation :** le travail échoue si l'installateur ou la mise à
  jour régresse.

### C7-T5 — Stabiliser `ServeurEnMarche` sous Windows

> **État : livrée le 3 novembre 2026, cause unique trouvée.** Les deux
> instabilités ci-dessous n'en font qu'une : `ServeurEnMarche` lançait le
> serveur avec `stdout=PIPE` sans jamais lire ce tube.
> - **Le mécanisme :** le serveur écrit une ligne sur stderr par requête. Une
>   fois le petit tampon Windows plein, chaque requête qui journalise se
>   bloque, et les tests expirent en lecture TLS. `/sante`, muette, répond
>   seule.
> - **Les observations :** c'est le « délai TLS » du 14 octobre. Le
>   3 novembre, l'échec est devenu systématique sous Windows, en 3.9 comme en
>   3.13, une fois ajoutés les tests de C2-T1.
> - **Le correctif :** un fil lecteur vide le tube en continu.
> - **Mesure :** dix exécutions complètes de la CI, toutes vertes (runs
>   41731416364 à 41731824174). Le critère des trente exécutions consécutives
>   reste à compléter, au fil des CI suivantes.
> - **Vu le 7 novembre (CI macOS, run 42388329536, pendant C6-T6), deux
>   courses de l'outillage, sans lien avec la tâche :**
>   `test_arret_journalise` reçoit le `KeyboardInterrupt` pendant l'écriture
>   de `DEMARRAGE`, avant le `try:` de `demarrer()` (la synchronisation par
>   `attendre_ligne_technique` ne garantit donc pas que le `try:` est franchi) ;
>   et `port_libre` perd son port au profit d'un autre processus entre la
>   fermeture et le `bind` (« Address already in use », `LogoDemarrage`) ;
>   de nouveau le 5 décembre (CI macOS 3.13, run 47570469515, pendant C3-T2b, même
>   test `test_pas_de_repli_sur_le_logo_par_defaut`).
>   À traiter ensemble, effort S : signal envoyé après une ligne écrite
>   *dans* le `try:`, et port choisi par le serveur (port 0) puis relu.
> - **Reste :** `demarrer_sandbox_court` (`ServeurArret`) garde un `PIPE`
>   relu par `communicate()`. Son échec d'environ une fois sur soixante est le
>   même mécanisme : à traiter de la même façon si on le revoit.

> **Second flake, de mécanisme différent, mesuré le 20 octobre pendant C4-T1.**
> `ServeurArret.test_arret_journalise` échoue environ une fois sur vingt à
> soixante : ce n'est **pas** l'attente TLS de `ServeurEnMarche`, c'est le
> blocage de `Popen` dont le tube `stdout=PIPE` se remplit — banc dédié :
> 11 échecs sur 12 sous charge avec tube non vidé, **0 sur 4** avec un fil
> lecteur. Ce n'est pas `_verrou_journal` : `journaliser()` écrit sur `stderr`
> **hors** du verrou. `communicate()` a remplacé `wait()`, ce qui réduit
> nettement la fréquence et transforme l'échec en diagnostic lisible, mais ne
> l'élimine pas : un échec sur 60 subsiste, et il reviendra dès qu'une version
> plus bavarde du serveur tournera derrière ce test. **Risque en production
> nul**, argumenté dans `docs/audits/C4-T1.md` : sous `pythonw` en SYSTEM
> `sys.stderr` vaut `None` et il n'y a aucun tube, le `.bat` a une console
> drainante, et le service est tué par `TerminateProcess`, qui n'exécute jamais
> le `finally`. Critère qui discrimine au prochain échec : `ARRET` absent +
> processus vivant = tube plein ; `ARRET` absent + sortie immédiate = course du
> signal arrivant avant le `try`.

- **Effort :** S
- **Process :** Allégé — harnais de test ; le diagnostic compte plus que le correctif.
- **Dépendances :** aucune
- **Périmètre :** `tests/test_integration.py` (démarrage du serveur de test)
- **Constaté :** le 14 octobre 2026, après C1-T2, les dix tests de
  `test_integration.ServeurEnMarche` ont échoué sur la seule combinaison
  Windows + Python 3.9 — délai d'attente en lecture TLS (`ssl.recv_into`), le
  serveur de test ne répondant pas. Les cinq autres combinaisons étaient
  vertes, le commit précédent passait sur celle-ci, et une simple relance du
  même travail, sans aucune modification de code, est repassée au vert. C'est
  donc un défaut d'instabilité du harnais de test, pas une régression du
  serveur.
- **Travail :** rendre déterministe l'attente de disponibilité du serveur de
  test : attendre que le port accepte réellement une poignée de main TLS
  complète plutôt qu'une connexion TCP, et faire échouer le démarrage avec un
  message explicite plutôt que de laisser dix tests expirer un par un.
  Ce chantier croise trois pièges déjà payés : ALPN, les erreurs TLS avalées
  par `socketserver` (négociation dans `finish_request` depuis C6-T8), et
  `SO_REUSEADDR` sous Windows.
- **Critères d'acceptation :**
  - Un démarrage de serveur de test qui échoue produit **un** message nommant
    la cause, et non dix expirations de dix secondes.
  - Trente exécutions consécutives du travail Windows + Python 3.9 sans échec.
- **Risque :** un test rouge par intermittence est pire qu'un test absent — on
  prend l'habitude de relancer, et le jour où l'échec est réel, on relance
  aussi.

### C7-T6 — Un appel PowerShell de test qui expire sur un exécuteur lent

> **Ouverte le 25 novembre 2026**, à la clôture de C5-T2. Sur la CI de `main`
> `43465630699` (windows-latest, Python 3.13, exécuteur lent : 10 min 30),
> `test_lance_d_un_sous_dossier_s_arrete` a échoué par `TimeoutExpired` de
> 120 s sur un appel `installer-demarrage.ps1 -Verifier`. Le même code était
> vert sur la branche, et vert à la relance. Journal capturé hors dépôt.

- **Effort :** S
- **Process :** Direct — tests seuls.
- **Dépendances :** aucune.
- **Périmètre :** l'appel PowerShell de ce test, et l'outillage de test commun
  (courses sous macOS, `port_libre`, routes dérivées), si la cause y mène ; et
  l'unification du comptage des lignes de `technique.log` entre
  `tests/test_negociation_tls.py` et `tests/test_integration.py`
  (`compter_lignes_technique`), remarque mineure de la revue de C6-T8.
- **Travail :** mesurer la durée réelle de `-Verifier` en CI Windows ; borner
  l'attente sur une mesure, pas sur un chiffre rond ; en cas d'expiration,
  rendre la sortie partielle de PowerShell dans le message d'échec.
- **Fait le 9 décembre 2026 :** `lancer_powershell` (`tests/test_scripts_installation.py`)
  porte les deux appels `powershell.exe` : sur expiration, l'échec nomme l'appel
  et rend la sortie partielle décodée ; la durée réelle de chaque appel est écrite
  sur stderr (`DUREE_POWERSHELL <nom> : <s>`). Borne portée de 120 à 300 s, motivée
  en commentaire par l'exécuteur lent du 25 novembre, **à resserrer** sur les
  durées lues en CI. Comptage de `technique.log` unifié : `lignes_technique` /
  `compter_lignes_technique` vivent dans `tests/test_integration.py`, importées
  par `test_negociation_tls.py` et `test_veille_certificat.py` (troisième copie
  trouvée). Mises en échec : `docs/audits/C7-T6-mises-en-echec.md`.
- **Critères d'acceptation :** une expiration nomme ce que PowerShell faisait
  (**vérifié**, sous un faux PowerShell Python) ; trente exécutions consécutives
  du travail Windows 3.13 sans échec de ce test (**à observer** sur les CI à venir,
  et à relever aussi les durées `DUREE_POWERSHELL`).

- **Échec intermittent capturé, hors périmètre (9 décembre 2026)** : sur la CI
  48391607696 (Windows, Python 3.9), `test_maj_windows.WindowsReel.
  test_pilote_de_tache_planifiee_sur_une_tache_jetable` a échoué par « la tâche
  ne bat plus » : `battement.txt` relu vide, sans doute pendant que la tâche le
  réécrit. Ni ce test ni `maj.py` n'étaient touchés ; vert sur Windows 3.13 du
  même run et sur Windows 3.9 du run précédent. Non relancé, journal gardé hors
  dépôt. À traiter : lire le battement avec une attente bornée, ou l'écrire par
  remplacement atomique (`os.replace`) dans la tâche de test.
  **Revu les 10 et 11 décembre 2026** sur la branche de C3-T3b (Windows 3.13) :
  le même test est retombé (battement relu vide), ainsi que
  `test_maj_bout_en_bout.DepotFige` (19,1 s pour une fenêtre de 8 s). Ni `maj.py`
  ni ces tests n'étaient touchés. Le second a été relancé par l'implémenteur,
  contre la règle : journal non gardé. Deux intermittents de C5-T2 sous Windows,
  à corriger avant de juger le critère « trente exécutions » de C7-T6.
  **Revu les 12 et 13 décembre 2026** : un troisième, sur la CI de `main` 49098241074
  (Windows 3.13) : `test_maj_reseau.Tls.test_un_serveur_qui_ne_parle_pas_tls` a
  rendu `RESEAU_INJOIGNABLE` au lieu de `TLS_INVALIDE` — le faux serveur ferme
  juste après sa réponse, et la fermeture peut devancer la lecture du client. Puis
  le battement vide, de nouveau, sur la CI 49107072208 de C3-T3c, et le 14 décembre sur
  la CI de `main` 49330401710 (Windows 3.9). Journaux gardés
  hors dépôt, seul le job relancé. **Tâche à cadrer** (C7, niveau Allégé) : rendre
  ces trois tests de C5-T2 déterministes sous Windows — battement écrit par
  `os.replace`, fenêtre de `DepotFige` lue sur l'horloge du serveur, faux serveur
  TLS qui attend la fermeture du client. Ouverte ci-dessous : C7-T7.
  **Traités par C7-T7 (14 décembre 2026)** : les trois causes sont démontrées et
  supprimées, `docs/audits/C7-T7-mises-en-echec.md`.

### C7-T7 — Rendre déterministes trois tests de C5-T2 sous Windows

> **Ouverte le 14 décembre 2026**, depuis les intermittents consignés ci-dessus
> (quatre relevés du 9 au 14 décembre, toujours sous Windows, jamais sur le code touché).

- **Effort :** S
- **Process :** Allégé — tests seuls ; `maj.py` n'est touché que si la cause y est.
- **Dépendances :** aucune.
- **Périmètre :** `test_maj_windows.WindowsReel.test_pilote_de_tache_planifiee_sur_une_tache_jetable`
  (battement relu vide), `test_maj_bout_en_bout.DepotFige` (fenêtre de 8 s dépassée),
  `test_maj_reseau.Tls.test_un_serveur_qui_ne_parle_pas_tls` (`RESEAU_INJOIGNABLE` au lieu
  de `TLS_INVALIDE`).
- **Critères d'acceptation :** chaque cause est démontrée par une mise en échec qui
  reproduit l'intermittent à coup sûr (délai injecté), puis tuée par la correction ;
  aucune tolérance élargie sans mesure ; CI verte ; les trente exécutions de C7-T6
  redeviennent jugeables.
- **Contrat :** `docs/contrats/C7-T7.md`. **Mises en échec :**
  `docs/audits/C7-T7-mises-en-echec.md`.
- **Fait le 14 décembre 2026** sur la branche `c7-t7-tests-deterministes` (tests seuls,
  `git diff main -- serveur/` vide). CI verte, sept jobs, run 49343733512 (commit `893736c`).
  - [x] Battement : écrit par `os.replace`, première écriture avant `demarre.txt` ;
        reproduit à coup sûr (cinq sur cinq) par une pause injectée, test portable
        `BattementAtomique`.
  - [x] `DepotFige` : le dépôt envoie un octet juste avant la demande d'arrêt ; test à
        préparation ralentie. Écart au contrat : octet par seconde pendant l'extraction
        ralentie (sinon la connexion expire avant la demande), consigné.
  - [x] Faux serveur TLS : attend la fermeture du client. Cause établie par sonde de CI :
        ClientHello de 1 498 octets sous Python 3.13 Windows, au-delà du `recv(1024)`.
        Test permanent du RST sans donnée.
  - [x] Aucune tolérance élargie, aucune borne de temps modifiée.
  - [ ] Les trente exécutions de C7-T6 reprennent après la fusion.

### C7-T8 — Un certificat écrit deux fois ne doit jamais se lire

> **Ouverte le 18 décembre 2026**, depuis un intermittent capturé sur la branche de
> C3-T3d1 (run `50253779975`, commit `07b01bc`, ubuntu 3.9 et macOS 3.13 à la fois),
> vert à la relance des deux seuls jobs touchés. Sans lien avec d1 : ni
> `serveur/serveur.py` ni `tests/test_reemission.py` n'y étaient modifiés.

- **Effort :** S
- **Process :** Allégé + audit — le correctif touche `serveur.py`, lecteur du certificat.
- **Dépendances :** aucune.
- **Constat :** `TestOrchestration.test_lire_debut_certificat_est_total_et_exact`,
  sous-cas « PEM doublé », reçoit une date (début de validité) au lieu de `None`.
  `_der_du_fichier` (`serveur/serveur.py`) passe par `ssl.PEM_cert_to_DER_cert`, qui
  décode le base64 sans contrôle strict : les lettres de `END CERTIFICATE` / `BEGIN
  CERTIFICATE` sont des caractères base64 valides, et selon la longueur du DER
  (modulo 3, qui varie d'un certificat de test à l'autre) le préfixe du premier
  certificat est décodé et lu. L'intermittence vient du test, le défaut du lecteur :
  `charger_certificat` peut lire un fichier mal formé comme un certificat.
- **Travail :** rendre la lecture du PEM stricte (un seul bloc, base64 validé), dans
  la bibliothèque standard ; rendre le test déterministe en couvrant les trois
  restes modulo 3, chacun mis en échec par une mutation avec témoin, sous `-O`.
- **Critères d'acceptation :** un PEM doublé, quel que soit son reste modulo 3, rend
  `None` pour les trois lecteurs (`lire_debut_certificat`, `lire_certificat`,
  `charger_certificat`) ; aucun certificat valide du corpus n'est refusé.
- **Contrat :** `docs/contrats/C7-T8.md`. **Mises en échec :**
  `docs/audits/C7-T8-mises-en-echec.md`.
- **Fait le 20 décembre 2026** sur la branche `c7-t8-pem-strict`, **non fusionnée** : gel
  jusqu'à la mise à niveau du pilote (C1-T4b), critère A13. CI verte, sept jobs, run
  50655072269 (commit `619900e`).
  - [x] `_der_du_pem` (`serveur/serveur.py`) : un seul bloc `CERTIFICATE`, base64 strict,
        mêmes règles de cadre que `certificat.der_unique`, sans valider le DER ; plus aucun
        appel au décodeur laxiste de `ssl` dans `serveur/`.
  - [x] `LecturePemStricte` (`tests/test_serveur.py`) : trois restes modulo 3 ancrés, LF et
        CRLF, formes légitimes et fautives, accord des deux lecteurs sur le même corpus.
  - [x] Mises en échec M1 à M7 (3.9 et 3.14, avec et sans `-O`) ; M3c écartée, équivalente.
  - [x] `certificat.py` : commentaire seul. Aucune dépendance ajoutée.
  - Hors périmètre consigné : un fichier doublé reste servi par OpenSSL
    (`load_cert_chain`) alors que le lecteur Python le dit « inconnu ».
  - [x] Audit **CONFORME** (`docs/audits/C7-T8.md`, 0 constat, 3 observations) ; garde de
        confidentialité rejouée sur la branche avec la fiche du prospect (aucun saut).
  - [ ] Fusion dans `main` **après** la mise à niveau du pilote, puis CI de `main`.
  - Relevé en passant, préexistant sur `main` : sous le Python 3.9.6 du Mac,
    `test_liens_servis.ConfinementServi.test_u8_jonction_simulee_invisible_a_islink` et
    `test_logo.ConfinementLogo.test_jonction_invisible_a_islink` échouent (simulation de
    jonction Windows) ; verts en CI 3.9. À ouvrir en tâche C7 si cela se confirme.

---

## C8 — Mécanisme de licence d'abonnement

**Pourquoi.** Un abonnement en local-first suppose un moyen de distinguer un
abonné d'un ex-abonné. À cadrer pendant l'industrialisation, pas après.

### C8-T1 — Clé de licence signée à durée limitée

> **Comportement à l'expiration, tranché le 3 novembre 2026 :** trente jours
> de bandeau d'alerte, puis la saisie reste possible mais l'export est refusé,
> avec le même mécanisme et le même message clair que le refus d'un bilan
> anonyme (C2-T1). Le serveur ne s'arrête jamais, et les bilans déjà produits
> ne sont jamais touchés.
>
> **D-L1, confirmée par Baptiste le 7 décembre 2026 :** cette décision fait foi
> sur le texte plus ancien de la fiche. Le gel des mises à jour d'une installation expirée est abandonné : aucune
> ligne de `maj.py` ne lit la licence, et la fin d'un contrat se traduit **côté
> éditeur** (il cesse de publier et de renouveler). Contrat :
> `docs/contrats/C8-T1.md`.

- **Effort :** L en deux tranches (T1a L, T1b M)
- **Process :** Complet — clé signée et vérification : même exigence que C5-T1.
- **Dépendances :** C5-T1 (même outillage de signature), C0-T1, C2-T1.
  T1b ajoute C5-T3 (hébergeur), D9 et D-M3.
- **Périmètre :** `serveur/licence.py` (nouveau)
- **Découpage :**
  - **C8-T1a — licence signée, état, bandeau, refus d'export** (contractée) : format
    de licence, vérification Ed25519 locale, état (valide, grâce, expirée), route
    `GET /licence`, bandeau, refus d'export dans le navigateur, interrupteur
    `licence_mode`, outil d'émission, pose manuelle en séance. Aucune requête
    réseau.
    **Livrée le 7 décembre 2026** sur la branche `c8-t1a-licence`, fusionnée
    dans `main` le 8 décembre, CI verte sur les sept jobs (run 48064966962).
    Critères A1-A11, B1-B10 et C1-C6 vérifiés ; 1 428 → 1 559 tests Python, 18 → 19 suites
    Node. Mises en échec : `docs/audits/C8-T1-mises-en-echec.md` (57 mutations
    de l'implémenteur). Audit `docs/audits/C8-T1.md` : CONFORME au réaudit, et
    sur les corrections de revue. Revue `docs/revues/C8-T1.md` : À LIVRER ; les
    trois remarques importantes (assertion d'absence de `cles_licence.json`,
    `/licence` exemptée de l'arrêt concerté, README) sont corrigées. Écart au
    contrat consigné : texte de suspension « dernier jour d'export : <limite> ».
    Reste à mesurer au cabinet : le rendu sur la tablette (Safari), et le délai
    d'export en `inactive` à C1-T4b.
  - **C8-T1b — renouvellement automatique** (à contracter) : licence tirée par
    `maj.py` depuis l'adresse imprévisible du client, test octet par octet de la
    requête sortante, « trois semaines sans réseau ». **Bloquée** par C5-T3, D9 et
    D-M3. Tant qu'elle n'existe pas, une licence se renouvelle par dépôt d'un
    fichier en séance d'assistance.
- **Observations de l'audit C8-T1a** (`docs/audits/C8-T1.md`, verdict CONFORME
  au réaudit ; aucune ne bloque, à reprendre avant qu'un cabinet passe en
  `exiger`) :
  - l'état `horloge` n'a pas de test de dépôt en mode `exiger` (les cinq autres
    états l'ont, `IntegrationDepotJamaisRefuse`) ;
  - une relecture de `/licence` concurrente d'un export peut rendre un état périmé et
    refuser une fois un export juste après un renouvellement (le second passe) ;
  - en `inactive`, un export attend `/licence` jusqu'à 5 s si le PC ne répond pas
    (D-L13) : à mesurer à C1-T4b ;
  - `outils/faire-paquet.sh` copie `serveur/` et `formulaire/` par `cp -R`,
    fichiers non suivis compris : une licence posée là partirait chez tous les
    clients ;
  - sous POSIX seulement, un tube nommé à la place de `licence-abonnement.json`
    bloquerait le démarrage (sans objet sous Windows) ;
  - le test de disjonction des listes de clés versionnées n'examine rien tant
    qu'aucune liste n'est versionnée : il mordra à la première clé réelle.
- **Travail :**
  1. Licence signée portant un identifiant d'installation (`cabinet-NN`) et une
     date de fin (T1a).
  2. Renouvellement par appel sortant périodique, **tiré** par `maj.py` (T1b).
     La requête est celle qui existe déjà : aucun corps, aucun cookie, et
     l'identifiant d'installation est le chemin imprévisible lui-même. Cette
     propriété doit rester vérifiable par lecture du code.
  3. Expiration **sans rien casser**, selon la décision du 3 novembre : un bandeau
     (avec le décompte des jours restants) pendant trente jours, puis la saisie et
     le brouillon restent possibles et l'export d'un **nouveau** bilan est refusé
     dans le navigateur. Jamais d'arrêt du serveur, jamais de refus côté serveur,
     jamais un bilan produit ou en file touché. Sans réglage explicite
     (`licence_mode`), rien n'est actif.
  4. Tolérance de panne réseau : elle tient dans la durée de la licence au-delà de
     sa période de republication (T1b), sans « dernier contact » mémorisé.
- **Critères d'acceptation :**
  - Une licence expirée depuis moins de trente jours affiche un bandeau et laisse
    exporter ; au-delà, la saisie et le brouillon restent possibles, l'export d'un
    nouveau bilan est refusé avec un message, et aucun bilan déjà produit ou en
    attente d'envoi n'est touché.
  - Trois semaines sans réseau n'altèrent rien (T1b).
  - La requête sortante ne contient rien de plus que ce que la requête de mise à
    jour contient déjà ; un test le vérifie octet par octet (T1b).
- **Risque :** un mécanisme trop zélé transforme une panne d'abonnement en
  incident de soin.

---

## C9 — Atelier de fabrication d'un client

**Pourquoi.** « Done for you » : le praticien ne modèle jamais son template, il
remplit une feuille de route. L'éditeur fabrique. Le temps de fabrication
détermine le prix du setup **et** le plafond de croissance.

### C9-T1 — Questionnaire de feuille de route

> **État : livrée le 3 novembre 2026** (`docs/feuille-de-route-client.md`), à
> relire par Baptiste (process Direct). Le questionnaire est dérivé du
> vocabulaire du schéma : sept formes, les dispositions, `indication`, l'ordre
> des schémas. Il reprend aussi les sept champs de `cabinet` et les marqueurs
> de `convention_nommage`, ainsi que le questionnaire matériel de
> l'installation à distance. Les grilles y sont signalées à part, en attendant
> C1-T6. **Critère à mesurer :** produire un schéma depuis la première
> feuille réellement remplie, sans rappeler le client.

- **Effort :** S
- **Process :** Direct — document commercial, aucune ligne de code.
- **Dépendances :** C1-T1 (le vocabulaire du schéma détermine les questions
  utiles)
- **Périmètre :** `docs/feuille-de-route-client.md`
- **Travail :** le document commercial rempli **avant devis** : sections et leur
  ordre, champs de chaque section, schémas à annoter, palette et logo,
  coordonnées d'en-tête, convention de nommage des fichiers. C'est l'outil de
  vente, il ne demande aucune ligne de code, et sa structure détermine la forme
  du schéma côté moteur.
- **Critères d'acceptation :** une feuille de route remplie suffit à produire
  `schema.json` et `theme.json` sans rappeler le client.

### C9-T2 — Outil d'atelier de composition

> **État : implémentée le 7 novembre 2026** sur la branche `c9-t2-atelier`
> (contrat `docs/contrats/C9-T2.md`, amendé le 7 novembre), **pas encore
> livrée** : les critères M-A et M-B, la mesure chronométrée par l'opérateur
> d'atelier (Baptiste), restent à faire (deux cas, strictement moins de trois
> heures chacun ; protocole : `docs/essais/C9-T2-fabrication.md`).
> `outils/atelier/atelier.js` (`ouvrir`, `composer`, `verifier`, `apercu`),
> auxiliaire `outils/atelier/lire_serveur.py` (importe le serveur avec `-I -B`,
> ne le lance jamais), procédure `outils/atelier/LISEZMOI.md`, suite
> `tests/test_atelier.js` (36 cas, branchée dans `npm test` et la CI ; CI verte
> sur les 7 jobs, run 42315580426). Treize mises en échec (M1 à M6 du contrat,
> M7 à M13 ajoutées) dans `docs/audits/C9-T2-mises-en-echec.md`. Constat de rendu
> réel dans Chrome piloté : aucune erreur, quatre images chargées, sept requêtes
> toutes `file://`. **Process monté à « Allégé + audit »** : l'outil écrit
> l'identité et le logo d'un client réel ; point nommé, le confinement des
> écritures hors de tout dépôt Git. Audit `docs/audits/C9-T2.md` (CONFORME au
> réaudit), revue `docs/revues/C9-T2.md` (À LIVRER après corrections de
> documentation) ; **fusionnée sur `main`**.
> Ne cocher « livrée » qu'avec la mesure officielle consignée.
> **Deux décisions ouvertes bloquent la livraison d'un vrai client, pas cette
> tâche** : **D-O1** — où vit le schéma d'un client hors pilote ? (dépôt public ;
> `clients/LISEZMOI.md`, risque de `docs/contrats/C1-T4a.md`) ; l'atelier ne verse
> rien dans `clients/`. **D-O2** — palette par client : aucun mécanisme ne livre les
> cinq couleurs de la feuille de route (`theme.json` écarté par D3 de C1-T4a) ; la
> mesure se fait palette du pilote comprise.

- **Effort :** M
- **Process :** Allégé + audit — outil d'atelier interne, jamais vendu ni
  installé ; monté depuis « Allégé » parce qu'il écrit l'identité et le logo d'un
  client réel (point nommé : le confinement des écritures hors du dépôt).
- **Dépendances :** C1-T5, C9-T1
- **Périmètre :** `outils/atelier/`
- **Travail :** un outil interne — **jamais une fonctionnalité vendue** — qui
  compose un schéma à partir des blocs, valide le résultat et produit un aperçu.
  Les praticiens ne veulent pas passer de temps dans un éditeur.
- **Critères d'acceptation :** fabriquer un client complet depuis une feuille de
  route remplie prend moins de trois heures, mesuré sur deux cas.

### C9-T3 — Politique d'évolution après livraison

> **Tranchée le 3 novembre 2026 : une révision annuelle**, incluse dans
> l'abonnement ; une modification urgente hors révision se facture à part.
> Déjà annoncée au client dans `docs/feuille-de-route-client.md`. Il reste à
> l'écrire dans les CGV, qui naîtront avec C0-T2.
> **Écrite le 15 décembre 2026** à l'article 2.5 du modèle de CGV
> (`docs/juridique/04-conditions-generales.md`, hors dépôt) ; se coche avec la
> relecture de C0-T2.

- **Effort :** S
- **Process :** Direct — décision commerciale, écrite dans les CGV.
- **Dépendances :** C9-T2
- **Périmètre :** CGV
- **Travail :** « Ajoutez-moi un champ » arrivera dès la deuxième semaine, chez
  tous les clients. Trancher maintenant : inclus, forfaité, ou groupé en une
  révision annuelle.
- **Critères d'acceptation :** la réponse est écrite dans les CGV et tarifée.

### C9-T4 — Le paquet d'un client ne porte rien d'un autre, et dit vrai

> **État : cadrée le 23 décembre 2026** (contrat `docs/contrats/C9-T4.md`, branche
> `c9-t4-paquet-propre`), rien n'est écrit. Deux livraisons : **e1** (page de secours
> selon le client, mode d'emploi du praticien, partie technique hors du paquet,
> `docs/PAQUET.txt`, garde dérivée du paquet fabriqué) et **e2** (dérogation de
> chiffrement reconduite au double-clic, sur un mot tapé et consigné).
> **Préalable à l'envoi au premier client hors pilote**, avec D-O1 et D-O2.

- **Effort :** M (e1 : M ; e2 : S)
- **Process :** Complet — textes et code installés chez un client.
- **Dépendances :** C3-T3e, C3-T4, C9-T2
- **Périmètre :** `outils/faire-paquet.sh`, `outils/paquet/`, `docs/Mode_emploi.md`,
  `docs/LISEZMOI.txt`, `docs/exploitation.md`, `installer-poste.ps1`, trois messages
  du formulaire
- **Travail :** retirer du paquet les valeurs, le formulaire de secours et les
  consignes du cabinet pilote ; ne donner au praticien que des gestes possibles sur un
  PC sans Python ; dire quel paquet est posé. Le pilote garde sa fiche de secours à
  l'octet, et `maj.py` ne change pas.
- **Critères d'acceptation :** le paquet d'un client fictif ne contient aucune valeur
  du pilote, lue dans le commit en production et jamais écrite dans le test ; les
  versions installées acceptent le paquet neuf ; un PC en dérogation se réinstalle au
  double-clic, avec une ligne consignée de plus.

**Gestes et restes, après l'audit et la revue** (`docs/audits/C9-T4.md`, `docs/revues/C9-T4.md`) :

- [ ] **Remettre la feuille du cabinet au pilote** (adresse, dossier des bilans, dossier de
  l'application, numéro du support) **avant la première mise à jour qui suit le jour J** :
  son mode d'emploi n'aura plus ni adresse ni dossier.
- [ ] **Droit de distribuer le dessin de l'onglet** (`formulaire/images/favicon.jpeg`) à
  d'autres cabinets : à trancher par Baptiste avant le premier envoi ; `TIERS.md` n'en dit
  rien. Ses métadonnées sont retirées, mais l'historique public garde l'ancien fichier, et
  `docs/contrats/C2-T1.md` le tient à tort pour non identifiant.
- [ ] **À la fusion de `c7-t4-recette-parc` :** son atelier (`ecrire_l_atelier`,
  `tests/recette/fabriquer.py`) doit écrire le `schema.json` du client, sinon le paquet poste
  nu est refusé.
- Hors d'un dépôt Git, les fichiers non suivis ne sont pas vérifiés : seulement signalé.
- Un dossier vide non suivi sous `formulaire/` ou `serveur/` part encore dans le paquet.
- La garde des valeurs du pilote cherche des valeurs exactes (audit O1) ; `BILAN_COMMIT`
  n'est pas contrôlé (O2).

---

## C10 — Hors périmètre V2

Explicitement **pas** dans la V2, pour que le périmètre tienne :

| Sujet | Renvoyé à | Pourquoi pas maintenant |
|---|---|---|
| Connecteur MSSanté | V3 | Suppose la V2 installée chez plusieurs cabinets ; dépend aussi de questions ouvertes côté Cegedim |
| PDF vectoriel | V3 | Règlerait la pagination et le poids des fichiers, mais réécrit le générateur. À faire après la stabilisation du moteur à schéma |
| Comptes par praticien, traçabilité | V4 | Le vrai levier économique, mais sans objet avant un cabinet de groupe |
| Historique et comparaison de bilans | V5 | Suppose une base de données, donc l'abandon du « bilan = image » |
| Signature patient au stylet | Option | La mécanique de dessin existe déjà ; se vend à part |
| Module HPRIM | À instruire | Dépend d'une réponse du support Cegedim (question ouverte) |

---

## Ordre d'exécution conseillé

```
C0-T1 licence ────────────────────────────────┐ (décision, avant d'investir)
C1-T2 tokens ──┐                              │
C4-T1 journal  ├─ chantiers courts, en parallèle
C4-T4 version  │
C6-T4 dépôt  ──┘
C3-T1 adressage (étude) ──────────────────────┤ (décision, bloque C3)
C1-T1 vocabulaire ──► C1-T3 moteur ──► C1-T4a schéma ──► C1-T5 blocs
                                       └─► C1-T4b livraison (à la visite au cabinet)
C2-T1 identité ───────────────────────────────┤
C4-T3 /etat ──► C4-T5 Tailscale
C3-T2 certificat ──► C3-T3 installateur ──► C3-T4 recette
C5-T1 signature ──► C5-T2 client de MAJ ──► C5-T3 publication
C8-T1a licence signée ──► C8-T1b renouvellement (après C5-T3, D9, D-M3)
C9-T1 feuille de route ──► C9-T2 atelier ──► C9-T3 politique
C3-T4 recette ──► C9-T4 paquet propre ──► premier client hors pilote
C6, C7 au fil de l'eau, chaque tâche avec ses tests
```

**Première tâche à lancer, si une seule :** `C9-T1`, le questionnaire de feuille
de route. Aucune ligne de code, c'est l'outil de vente, et sa structure
détermine ensuite la forme du schéma. Côté technique, `C4-T1` : le journal
technique conditionne tout le support à distance.

---

## Comment ce document s'utilise

Chaque tâche porte un **niveau de process** (voir
[Les trois niveaux](#les-trois-niveaux-de-process)) qui dit quelle part de la
chaîne lui appliquer. La chaîne pleine, pour les tâches marquées **Complet** :

| Étape | Commande | Produit |
|---|---|---|
| 1. Contrat | `/lancer-tache C1-T3` | `docs/contrats/C1-T3.md` |
| 2. Implémentation + audit | `/implementer-tache C1-T3` | code, tests, rapport d'audit |
| 3. Revue | `/revue-code C1-T3` | verdict et corrections |
| 4. Clôture | `/cloture-projet` | `CLAUDE.md` à jour, `docs/resumes/<date>.md` |

Pour les niveaux inférieurs, on retire des étapes par le haut :

| Niveau | 1. Contrat | 2. Implémentation | Audit | 3. Revue | 4. Clôture |
|---|---|---|---|---|---|
| Direct | — | à la main, en conversation | — | relecture humaine | groupée |
| Allégé | court | `/implementer-tache` | — | dans la foulée | groupée |
| Allégé + audit | court, avec le point à auditer | `/implementer-tache` | ciblé | dans la foulée | groupée |
| Complet | `/lancer-tache` | `/implementer-tache` | complet | `/revue-code` | `/cloture-projet` |

« Clôture groupée » : plusieurs tâches de niveau Direct ou Allégé sont closes
ensemble en fin de session, en un seul `/cloture-projet`. C'est le second gain
de temps du dispositif, après la suppression des contrats inutiles.

Une tâche n'est cochée ici que lorsque ses critères d'acceptation sont tous
vérifiés — quel que soit son niveau. Le process allégé allège le cadrage, pas
les critères.
