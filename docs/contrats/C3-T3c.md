# Contrat C3-T3c — Réserves du certificat

**Chantier :** C3  **Effort estimé :** S (haut de fourchette)  **Date :** 2026-12-11
**Process :** Complet — la tranche hérite du niveau de C3-T3 (règle 2 de la
feuille de route : « tout ce qui est marqué Complet le reste ») et le mérite pour
elle-même : elle déplace une lecture de la clé de l'autorité, échange le contexte
TLS à chaud par un nouveau chemin et change ce que `maj.py` exige d'un paquet. Un
« Allégé » ne serait pas justifié : si c'est faux, un cabinet s'en aperçoit le
jour d'un renouvellement, sans nous.
**Décisions bloquantes :** aucune. Aucune réserve ne demande de décision
métier. R2 est tranchée ici par la voie « à défaut » que la feuille de route
prévoit (décrire et figer plutôt que corriger), pour une raison technique
démontrée au §7 (D-C2) ; Baptiste peut la rouvrir sans rien défaire du reste.

> **Branche et voisinage.** C3-T3b est en cours sur `c3-t3b-systeme` et touche
> trois fichiers que touche aussi ce contrat : `serveur/serveur.py` (son extraction
> `resoudre_dossier_pdf`, l. 4016-4046 sur la branche), `docs/Mode_emploi.md` et
> `docs/USER-GUIDE.md` (sa section d'installation, l. 187-220 environ) et
> `docs/ROADMAP.md`. Les passages ne se recouvrent pas (ici : l. 311-324, 419,
> 1516-1886, 2563-2670 de `serveur.py` ; l. 363-389 de `Mode_emploi.md`).
> **C3-T3c part de `main` après la fusion de C3-T3b**, sur sa propre branche
> `c3-t3c-reserves-certificat`, jamais de `c3-t3b-systeme`. Si C3-T3b n'est pas
> fusionnée au moment de commencer, attendre : ne pas partir de `main` d'avant,
> ce qui rouvrirait trois conflits de documentation pour rien. `outils/faire-paquet.sh`
> **n'est pas touché** : il exige déjà `serveur/certificat.py` (l. 148-154).

## 1. Objectif

Les cinq réserves versées par l'audit et la revue de C3-T2b (R1 à R5) sont levées
ou, pour R2, décrites et figées par un test, avant le premier renouvellement réel ;
et `maj.py` refuse un paquet qui omettrait `serveur/certificat.py`. Après, la clé
de l'autorité n'est plus ouverte quand l'horloge est antérieure à l'autorité, un
échec de rechargement se rattrape seul au passage suivant au lieu de dire
`fichier-change` indéfiniment, chaque garde de nom dérivé est mise en échec par
un test, et le certificat servi est lu en une seule ouverture de fichier.

## 2. Pourquoi

Le premier renouvellement réel du pilote tombe fin octobre 2028 ; un prospect
installé en 2027 aura le sien en 2029. Ce jour-là, personne ne regarde : la
réémission tourne seule sur le fil périodique (C3-T2b). Chaque réserve est un
défaut qui ne se voit qu'à ce moment, chez un client, et qui se traduit en appel
au support :

- **R1** : une pile de BIOS morte (la panne d'horloge la plus courante) fait
  ouvrir `autorite-cle.pem` quatre fois par jour, sans fin, pour rien. C'est la
  clé qui signe la confiance de la tablette : moins elle est lue, mieux le
  cabinet est protégé (§10 de C3-T2b promettait une lecture bornée).
- **R2** : un scénario de quatre ans de service plus un recul d'horloge de plus
  de trois ans produit un certificat irréparable automatiquement ; le guide
  décrit `horloge` d'une façon qui égarera le support.
- **R3** : une garde qui protège une clé privée d'un écrasement n'est éprouvée
  par aucun test (mutation Z8 survivante) : le piège n°1 du dépôt.
- **R4** : après un échec `rechargement`, `technique.log` dit `fichier-change`
  toutes les six heures alors que personne n'a touché au fichier, et le serveur
  sert l'ancien certificat jusqu'au prochain redémarrage — au pire jusqu'à son
  expiration, cabinet à l'arrêt alors qu'un certificat valide attend sur le disque.
- **R5** : trois lectures du même fichier peuvent, en théorie, donner un état
  chargé hybride.
- **`PIECES_INDISPENSABLES`** : un paquet de mise à jour sans `certificat.py`
  serait appliqué, et la réémission tomberait en `etape=module` sans que le
  cabinet le sache. Le paquet est fait par `faire-paquet.sh`, qui l'exige ; la
  seconde barrière est au cabinet.

Local-first, bibliothèque standard, TLS : rien de cela ne change. Aucune donnée
de santé n'est concernée.

## 3. État actuel

Vérifié sur `main` (`03ff4ae`) et sur `c3-t3b-systeme` (`1fcc8d8`) : avant la
ligne 4013 de `serveur.py`, les deux sont identiques.

**R1.** `serveur/serveur.py:2614-2623` (`_reemettre_certificat`, étape 6) lit
`autorite.crt` (`_lire_pem`), puis ouvre la clé (`bibliotheque.lire_cle_autorite`,
l. 2616), puis appelle `certificat.reemettre`. Le refus « horloge antérieure au
début de l'autorité » n'est décidé que **dans** `reemettre`
(`serveur/certificat.py:626-627`), après l'ouverture. Le second déclencheur
« pas encore valide » (`serveur.py:2577-2580`) part justement dans ce cas :
`valide_depuis` > « maintenant ». Le test
`test_une_horloge_revenue_avant_l_autorite_ne_fait_rien_d_irreparable`
(`tests/test_reemission.py:990`) vérifie l'étape `horloge`, **pas** que la clé
reste fermée.

**R2.** Garde « horloge invraisemblable » : `serveur.py:2583-2585`
(`maintenant > expire_le + JOURS_HORLOGE_INVRAISEMBLABLE`, 365 j, l. 324). Second
déclencheur l. 2577-2580. Durée réémise : `certificat.py:72`
(`JOURS_CERTIFICAT_SERVEUR = 825`), début reculé d'un jour (l. 77). Le guide
décrit `horloge` à `docs/Mode_emploi.md:368` (« à plus d'un an de la date
d'expiration, ou antérieure à l'installation de l'autorité ») et
`docs/USER-GUIDE.md:360-361` ; aucun ne dit le cas R2. Scénario reproduit par
l'audit (`docs/audits/C3-T2b.md:365-393`).

**R3.** Garde des noms dérivés `serveur.py:2604-2610` :
`os.path.normcase(os.path.abspath(p))` des deux côtés. Les tests
`test_un_nom_derive_egal_a_la_cle_est_refuse_avant_toute_lecture` (l. 1072) et
`test_un_nom_derive_egal_a_un_fichier_de_l_autorite_est_refuse` (l. 1093)
passent des chemins **identiques à l'octet** : retirer `abspath` et `normcase`
(Z8, `docs/audits/C3-T2b.md:319`) ne fait rien rougir.

**R4.** Étape 10, `serveur.py:2644-2650` : disque basculé (`.precedent.pem`
écrit, `os.replace`). Étape 11, l. 2660-2670 : si `fabriquer_contexte_tls`
lève, `_EchecReemission("rechargement")`, et `CERTIFICAT_CHARGE` garde l'ancienne
empreinte. Au passage suivant, l'étape 5 (l. 2599-2600) compare le fichier, neuf,
à cette empreinte : `fichier-change`, à chaque passage. Test existant :
`test_rechargement_refuse_apres_la_bascule_disque` (l. 731), un seul passage.

**R5.** `charger_certificat` (`serveur.py:1881-1886`) appelle `lire_certificat`
(l. 1829, ouvre le fichier), `lire_debut_certificat` (l. 1851, l'ouvre) et
`empreinte_certificat` (l. 1516, l'ouvre) : trois ouvertures. Les trois lecteurs
ont des contrats de retour distincts : `{"expire_le": None, "adresses": ()}`,
`None`, `"indisponible"`. `empreinte_certificat` ne dépend que du décodage PEM :
elle rend une empreinte même quand l'analyse DER échoue. Appelants :
`charger_certificat` (démarrage l. 4140 sur `main`, réémission l. 2669) ;
`empreinte_certificat` aussi aux étapes 5 et 9 (l. 2599, 2641) ; les trois dans
`tests/test_serveur.py` (15 appels), `tests/test_reemission.py` (13),
`tests/test_certificat.py` (3).

**`PIECES_INDISPENSABLES`.** `serveur/maj.py:263-266` : `serveur.py`, `maj.py`,
`paquet_signe.py`, `signature_ed25519.py`, `cles_publication.json`,
`licence.py`, et trois fichiers du formulaire ; **pas `certificat.py`**. Lu à
`maj.py:1188` (refus `PAQUET_INCOMPLET`). Tests :
`tests/test_maj.py:197` (`test_paquet_incomplet`, un sous-test par pièce),
`tests/test_maj.py:487`, `tests/test_licence_abonnement.py:805-833` (G1, dont
une garde qui exige que la boucle `obligatoire` de `faire-paquet.sh` couvre
chaque `serveur/*.py` de la liste — `certificat.py` y est déjà). Le paquet
d'essai (`tests/outils/paquet_essai.py:88`) prend tous les `serveur/*.py`
suivis : il porte déjà `certificat.py`. `serveur.py` importe `licence` et
`paquet_signe` en tête (l. 97, 102) et `certificat` paresseusement (l. 2589) ;
`maj.py` importe `paquet_signe`, `serveur`, `signature_ed25519` (l. 121-123).

## 4. Périmètre

### Dans le périmètre

- R1 : le refus « horloge antérieure à l'autorité » décidé sur `autorite.crt`
  seul, avant l'ouverture de la clé.
- R2 : le scénario figé par un test de caractérisation ; `horloge` redécrit dans
  les deux guides ; le résiduel consigné au §12 de ce contrat.
- R3 : deux tests qui ne passent que grâce à `normcase` et à `abspath`.
- R4 : un certificat posé sur le disque par ce processus et non rechargé est
  **rechargé** au passage suivant, sans nouvelle signature.
- R5 : `charger_certificat` en une seule ouverture, résultat identique.
- `serveur/certificat.py` ajouté à `PIECES_INDISPENSABLES`, et une garde dérivée
  de l'arbre syntaxique qui l'exige.
- Les documents qui décrivent ce comportement : les deux guides,
  `docs/architecture-serveur.md`, la feuille de route.

### Hors périmètre

- La mineure de la revue sur `.precedent.pem` écrasé par une seconde réémission
  (`docs/revues/C3-T2b.md:58`) : déjà décrite dans le guide
  (`Mode_emploi.md:409-412`), non versée en réserve. Ne pas y toucher.
- Changer `JOURS_HORLOGE_INVRAISEMBLABLE`, la fenêtre de 30 jours, la durée de
  825 jours, ou retirer la garde `horloge` (voir D-C2).
- Ajouter un jeton à `ETAPES_REEMISSION` (les deux copies, l. 311 et
  `certificat.py:66`, restent identiques et inchangées).
- `serveur/installation.py` dans `PIECES_INDISPENSABLES` : il n'est importé ni
  par `serveur.py` ni par `maj.py` ; c'est l'affaire de C3-T3d/e.
- `avertissement_certificat` (« réémettre sans attendre », relevé par l'audit de
  C3-T2b) : hors des cinq réserves.
- Tout ce que porte C3-T3b, d à f. Aucun fichier `.ps1`, aucun `faire-paquet.sh`.

## 5. Fichiers touchés

| Fichier | Nature | Remarque |
|---|---|---|
| `serveur/certificat.py` | Modifié | R1 : `controler_horloge` publique ; `reemettre` l'appelle, ordre des refus inchangé |
| `serveur/serveur.py` | Modifié | R1 (étape 6), R4 (global `CERTIFICAT_POSE`, `_recharger_contexte`), R5 (lecteurs). **Aussi touché par C3-T3b**, loin (l. 4016-4046) |
| `serveur/maj.py` | Modifié | Une ligne : `"serveur/certificat.py"` dans `PIECES_INDISPENSABLES` |
| `tests/test_reemission.py` | Modifié | R1, R2, R3, R4, R5 ; `CERTIFICAT_POSE` remis à `None` dans `setUp` |
| `tests/test_certificat.py` | Modifié | `controler_horloge` en unitaire |
| `tests/test_maj.py` | Modifié | Garde dérivée des imports |
| `docs/Mode_emploi.md`, `docs/USER-GUIDE.md` | Modifiés | `horloge` (R2), `rechargement` (R4). **Aussi touchés par C3-T3b**, autre section |
| `docs/architecture-serveur.md` | Modifié | `CERTIFICAT_POSE` au tableau des globales (l. 214-222) et au paragraphe l. 136-152 |
| `docs/ROADMAP.md` | Modifié | Encadré C3-T2 (R1-R5 levées) et C3-T3 (C3-T3c livrée). **Aussi touché par C3-T3b** |
| `docs/audits/C3-T3c-mises-en-echec.md` | Nouveau | Tableau des mutations M1-M13 du §9, rejouées |

## 6. Plan d'implémentation

Lot unique, une branche, un commit par étape. Après chaque étape :
`python3 -m unittest tests.test_reemission tests.test_certificat tests.test_maj`
(le Python 3.14 du Mac, qui a `cryptography` ; le 3.9.6 saute les bacs).

1. **Branche.** `git switch main && git pull && git switch -c
   c3-t3c-reserves-certificat`, **après** la fusion de C3-T3b (vérifier :
   `git log --oneline main | grep -c C3-T3b` > 0). Sauvegarde hors du dépôt
   avant toute mutation (piège « agent interrompu »).
2. **Tests d'abord.** Écrire les tests du §9 ; vérifier qu'ils échouent tous
   pour la raison annoncée (sauf R2, caractérisation, et R3, qui passent
   aujourd'hui : leur preuve est la mutation de l'étape 9).
3. **R5 — une lecture.** Dans `serveur.py`, extraire `_der_du_fichier(chemin)`
   (rend le DER ou `None` ; attrape `OSError`, `ValueError`, `ssl.SSLError`),
   `_empreinte_der(der)` (`sha256(der).hexdigest()[:16]`),
   `_lire_certificat_der(der)` et `_lire_debut_der(der)` (le corps actuel, qui
   rend vide / `None` sur `ValueError`, `IndexError`). Les trois lecteurs publics
   deviennent des enveloppes de deux lignes, **mêmes noms, mêmes retours**.
   `charger_certificat` appelle `_der_du_fichier` une fois et compose. Bon si :
   tests R5 verts, `tests.test_serveur` et `tests.test_veille_certificat` verts.
4. **R1 — horloge avant la clé.** Dans `certificat.py`, ajouter
   `controler_horloge(der_autorite, maintenant)` : lève `ReemissionRefusee("autorite")`
   si `autorite.crt` ne se découpe pas ou n'a pas deux dates, `ReemissionRefusee("horloge")`
   si `maintenant` est sans fuseau ou antérieur au début de l'autorité ; rend
   `None` sinon. `reemettre` garde ses contrôles **au même rang** qu'aujourd'hui
   (l. 599-627) mais la comparaison passe par un seul assistant privé partagé
   avec `controler_horloge` (une seule définition de la règle). Dans
   `serveur.py`, étape 6, entre la lecture de `der_autorite` et
   `lire_cle_autorite` : `bibliotheque.controler_horloge(der_autorite, maintenant)`,
   à l'intérieur d'un `try` qui convertit par `_etape_de`. Bon si : test R1 vert,
   `TestHorloge` et `TestRefus` de `test_certificat.py` inchangés et verts.
5. **R4 — recharger ce qu'on a posé.** Dans `serveur.py` : global
   `CERTIFICAT_POSE = None` sous `CERTIFICAT_CHARGE` (l. 419), commenté.
   Extraire l'étape 11 (l. 2660-2669) en `_recharger_contexte(reemission, chemin, cle)`.
   Dans `_reemettre_certificat` : après `_remplacer_patient` réussi (l. 2648),
   `CERTIFICAT_POSE = _empreinte_der(der_neuf)` ; **avant l'étape 2**, si
   `CERTIFICAT_POSE` n'est pas `None`, diffère de `charge["empreinte"]` **et**
   égale `empreinte_certificat(chemin)`, appeler `_recharger_contexte` et rendre
   `True` — ni décision d'échéance, ni module `certificat`, ni clé. Sinon, le
   chemin ordinaire (qui dira `fichier-change` si le fichier a été remplacé à la
   main). Bon si : tests R4 verts, `test_rechargement_refuse_apres_la_bascule_disque`
   inchangé et vert.
6. **R3 — tests seuls.** Aucun changement de code. Bon si : M5, M6, M7 rougissent.
7. **R2 — caractérisation et guides.** Test du §9 ; puis `Mode_emploi.md:368` et
   `USER-GUIDE.md:360-361` : `horloge` couvre trois cas (le texte exact est au
   §7, D-C2) ; `rechargement` (`Mode_emploi.md:373-374`, `USER-GUIDE.md:366-367`) : « le fichier neuf est en
   place ; le serveur retente de le charger au passage suivant, et le prochain
   démarrage le charge de toute façon ».
8. **`PIECES_INDISPENSABLES`.** Test d'abord, puis la ligne dans `maj.py:263-266`.
   Bon si : `test_paquet_incomplet` porte un sous-test `serveur/certificat.py`
   vert, et la garde dérivée est verte.
9. **Mises en échec.** Rejouer M1 à M13 du §9 sur une copie `git ls-files -z`
   (jamais `cp -r`), en normal **et** sous `python3 -O`, au premier plan, avec un
   témoin (la suite intacte rend 0). Consigner dans
   `docs/audits/C3-T3c-mises-en-echec.md`.
10. **Documents.** `architecture-serveur.md` ; feuille de route (encadré C3-T2 :
    « R1 à R5 levées par C3-T3c, R2 décrite » ; encadré C3-T3 : C3-T3c livrée).
11. **Suites complètes**, en arrière-plan, sortie dans un fichier :
    `python3 -m unittest discover -s tests`, puis sous `-O` ; `npm test` ;
    `python3 -m unittest tests.test_confidentialite_prospect` avant chaque commit.
    Pousser, lancer la CI sur la branche, lire la conclusion des cinq combinaisons `test` *(corrigé à la revue)*.

## 7. Décisions de conception

### Tranchées

- **D-C1 (R1) — Le refus se décide dans `certificat.py`, pas dans `serveur.py`.**
  `serveur.py` ne lit aucune date d'autorité aujourd'hui ; dupliquer l'analyse
  DER de l'autorité y ferait deux règles. `controler_horloge` est publique, et
  `reemettre` garde sa propre vérification (défense en profondeur : un autre
  appelant de `reemettre` reste protégé, et les tests Z4 restent valables).
- **D-C2 (R2) — Décrire et figer, ne pas corriger.** Aucune règle locale ne
  ferme R2 sans en rouvrir une autre : au moment de décider, le serveur voit
  « certificat servi qui commence après maintenant » dans les deux cas
  (horloge corrigée après un saut en avant, réparation légitime ; horloge
  reculée de plus de trois ans, piège R2). L'écart `valide_depuis − maintenant`
  d'une réparation légitime monte jusqu'à 825 + 365 − 1 = 1 189 jours ; un
  seuil sur cet écart ne refuse qu'une partie des cas R2 (le piège dépend de
  l'écart à l'heure **réelle**, inconnue) ; retirer la garde `horloge` livre la
  tablette à une horloge partie loin en avant, cas plus probable. Le piège R2
  exige une autorité de plus de 3,3 ans **et** un recul de plus de 3,3 ans
  après son début : pas avant 2030 au pilote. Il est visible (veille `expire`,
  `/etat` `echec`) et réparable par le retour arrière n°2. Texte de `horloge`
  dans `Mode_emploi.md` (et sa traduction fidèle dans `USER-GUIDE.md`) :
  > `horloge` (l'horloge du PC est antérieure à l'installation de l'autorité,
  > ou à plus d'un an après la date d'expiration du certificat servi. Si
  > l'horloge du PC est juste, c'est que ce certificat a été fabriqué pendant
  > que l'horloge retardait de plusieurs années : rendre l'ancien, « Retour
  > arrière » ci-dessous)
- **D-C3 (R4) — Retenter le rechargement, pas la réémission.** La revue offrait
  deux voies. « Mettre à jour `CERTIFICAT_CHARGE` avant le rechargement » ferait
  mentir `/etat` et la veille sur ce qui est servi (D8 de C3-T2a : on lit ce qui
  est servi). « Ne plus retenter » laisse le cabinet sur l'ancien certificat
  jusqu'au redémarrage. Recharger un fichier que ce processus a posé et que
  l'oracle a vérifié ne signe rien et n'ouvre pas la clé. La garde est
  l'empreinte : posé par nous **et** toujours là ; tout autre fichier suit le
  chemin ordinaire. `CERTIFICAT_POSE` n'est jamais remis à `None` : après un
  rechargement réussi, il égale l'empreinte chargée et la condition est fausse ;
  une remise à zéro serait une ligne qu'aucun test ne peut mettre en échec.
  Le jeton reste `reemis` / `rechargement` : pas de vocabulaire nouveau.
- **D-C4 (R4) — Le rechargement retenté passe avant la décision d'échéance.**
  Dans le cas « pas encore valide », l'ancien certificat peut devenir valide
  entre deux passages ; placé après l'étape 2, le rechargement ne serait plus
  jamais retenté. Avec l'interrupteur à `false`, `REEMISSION` vaut `None` et
  rien n'est retenté : le retour arrière reste entier.
- **D-C5 (R5) — Les trois lecteurs publics restent**, avec leurs retours exacts :
  31 appels de tests en dépendent. Seul `charger_certificat` change de mécanique.
  `empreinte_certificat` des étapes 5 et 9 continue de relire le fichier : c'est
  voulu (elle compare le disque à ce qui a été chargé).
- **D-C6 — `PIECES_INDISPENSABLES` est gardé par dérivation**, pas par une liste
  tenue à la main : fermeture des imports locaux (`ast.walk`, donc les imports
  paresseux compris) de `serveur/serveur.py` et `serveur/maj.py`, restreinte aux
  noms qui ont un `serveur/<nom>.py`. Témoin d'ancrage : l'ensemble dérivé
  contient `certificat` et `licence`.
- **D-C7 — Process Complet**, voir l'en-tête.

### Laissés à l'implémenteur

- Le nom exact des assistants privés (`_der_du_fichier`, `_empreinte_der`…),
  pourvu qu'il n'y ait qu'une définition de chaque règle.
- L'emplacement des nouveaux tests dans les classes existantes.
- La formulation anglaise de D-C2 dans `USER-GUIDE.md`, fidèle au français.

## 8. Critères d'acceptation

Chaque commande se joue depuis la racine du dépôt, Python 3.14 du Mac (avec
`cryptography`) ; la CI juge le reste.

- [ ] **C1 (R1)** — Horloge en 2019 (avant l'autorité du banc, 2020-01-01) :
  `resultat=echec etape=horloge`, et `autorite-cle.pem` n'est **pas ouverte**,
  `certificat.lire_cle_autorite` pas appelée.
  `python3 -m unittest tests.test_reemission -k horloge_revenue_avant` → OK.
- [ ] **C2 (R1)** — `certificat.controler_horloge` : `horloge` une seconde avant
  le début de l'autorité, `None` à l'instant exact, `horloge` sans fuseau,
  `autorite` sur une date de début altérée.
  `python3 -m unittest tests.test_certificat -k controler_horloge` → OK.
- [ ] **C3 (R2)** — Le scénario de l'audit est figé : autorité de 2020, certificat
  servi commencé il y a 100 jours, passage à maintenant − 1 300 jours (oracle
  neutralisé) → `reemis` ; passage suivant à l'heure juste → `echec etape=horloge`,
  disque intact. `python3 -m unittest tests.test_reemission -k recul_de_plus_de_trois_ans` → OK.
- [ ] **C4 (R2)** — `grep -c "plusieurs années" docs/Mode_emploi.md` ≥ 1 et
  `grep -c "several years" docs/USER-GUIDE.md` ≥ 1, dans la description de `horloge`.
- [ ] **C5 (R3)** — Clé configurée `Certificat.precedent.pem` sous `normcase` de
  Windows (`ntpath.normcase` simulé hors Windows) : `echec etape=ecriture`, clé
  intacte, clé de l'autorité non lue. Idem avec une clé configurée
  `<dossier>/sous/../certificat.precedent.pem`.
  `python3 -m unittest tests.test_reemission -k nom_derive` → OK.
- [ ] **C6 (R4)** — Après un passage `etape=rechargement`, le passage suivant
  (fabrique réelle) écrit `resultat=reemis`, échange le contexte, porte dans
  `CERTIFICAT_CHARGE` l'empreinte du fichier sur disque, **sans** appeler
  `certificat.reemettre` ni `lire_cle_autorite`, et `certificat.precedent.pem`
  est toujours l'original octet pour octet.
- [ ] **C7 (R4)** — Un rechargement qui échoue encore écrit
  `etape=rechargement` (jamais `fichier-change`) ; un fichier remplacé à la main
  après l'échec écrit `etape=fichier-change` et n'est pas touché ; dans le cas
  « pas encore valide », le rechargement est retenté même quand l'échéance est
  devenue `valide`. `python3 -m unittest tests.test_reemission -k rechargement` → OK.
- [ ] **C8 (R5)** — `serveur.charger_certificat(chemin)` ouvre `chemin` **une**
  fois (espion sur `builtins.open`), et rend un dictionnaire égal à
  `dict(lire_certificat(c), valide_depuis=lire_debut_certificat(c), empreinte=empreinte_certificat(c))`
  pour chaque fichier d'un corpus d'au moins six cas : certificat valide, absent,
  vide, octets non ASCII, PEM bien encadré dont le DER n'est pas un certificat,
  deux certificats concaténés. `python3 -m unittest tests.test_reemission -k charger_certificat` → OK.
- [ ] **C9** — `serveur/certificat.py` est une pièce indispensable, et la garde
  dérivée des imports le prouve : `python3 -m unittest tests.test_maj -k pieces -k incomplet`
  → OK, sous-test `serveur/certificat.py` de `test_paquet_incomplet` compris. *(Corrigé à la revue :
  `-k pieces` seul ne sélectionne pas `test_paquet_incomplet`.)*
  (Ne jamais vérifier en important `maj.py` à la main depuis le dépôt.)
- [ ] **C10** — Les deux copies de `ETAPES_REEMISSION` sont inchangées :
  `git diff main -- serveur/serveur.py serveur/certificat.py | grep -c ETAPES_REEMISSION` → 0.
- [ ] **C11** — M1 à M13 (§9) rougissent chacune, en normal et sous `-O`,
  consignées dans `docs/audits/C3-T3c-mises-en-echec.md` avec le code de retour
  et le test qui mord ; le témoin (suite intacte) rend 0.
- [ ] **C12** — Suite Python complète verte, aussi sous `python3 -O` ; `npm test`
  vert ; CI verte sur les cinq combinaisons `test` (Linux, Windows × 3.9, 3.13 ; macOS 3.13),
  conclusion lue par `gh run view <id> --json conclusion`. *(Corrigé à la revue : la matrice compte
  cinq combinaisons `test`, macOS 3.9 étant exclu par `tests.yml`, plus `lint` et `scripts-windows`.)*
- [ ] **C13** — `git diff main --stat` ne nomme aucun fichier hors du §5, et
  `outils/faire-paquet.sh` n'y figure pas.

## 9. Tests à écrire

| Test | Fichier | Ce qu'il doit échouer à faire passer aujourd'hui |
|---|---|---|
| `test_une_horloge_revenue_avant_l_autorite_n_ouvre_pas_la_cle` | `test_reemission.py` (`TestOrchestration`) | R1 : aujourd'hui la clé est ouverte avant le refus |
| `test_controler_horloge_*` (borne, sans fuseau, autorité illisible) | `test_certificat.py` (`TestHorloge`) | La fonction n'existe pas |
| `test_un_recul_de_plus_de_trois_ans_fabrique_un_certificat_que_la_garde_refuse` | `test_reemission.py` | Passe aujourd'hui : caractérisation de R2 ; rougit si la garde ou le déclencheur change sans que le guide suive |
| `test_un_nom_derive_qui_ne_differe_que_par_la_casse_est_refuse` | `test_reemission.py` | Passe aujourd'hui ; preuve par M5, M6 |
| `test_un_nom_derive_atteint_par_un_segment_point_point_est_refuse` | `test_reemission.py` | Passe aujourd'hui ; preuve par M5, M7 |
| `test_apres_un_echec_de_rechargement_le_passage_suivant_recharge` | `test_reemission.py` | R4 : aujourd'hui `fichier-change` |
| `test_un_rechargement_qui_echoue_encore_dit_rechargement` | `test_reemission.py` | R4 : aujourd'hui `fichier-change` |
| `test_apres_un_echec_de_rechargement_un_fichier_remplace_dit_fichier_change` | `test_reemission.py` | Passe aujourd'hui ; garde la frontière de R4 (M10) |
| `test_le_rechargement_est_retente_meme_si_l_echeance_est_devenue_valide` | `test_reemission.py` | R4 : aujourd'hui rien n'est tenté |
| `test_charger_certificat_ouvre_le_fichier_une_fois` | `test_reemission.py` | R5 : trois ouvertures aujourd'hui |
| `test_charger_certificat_equivaut_aux_trois_lecteurs` | `test_reemission.py` | Passe aujourd'hui ; garde l'équivalence après refonte (M12) |
| `test_les_modules_importes_sont_des_pieces_indispensables` | `test_maj.py` | `certificat` importé par `serveur.py`, absent de la liste |

`setUp` de `TestOrchestration` : ajouter `unittest.mock.patch.object(serveur,
"CERTIFICAT_POSE", None)` à la liste des patchs (l. 307-319), sans quoi un test
fuit dans le suivant.

**Mutations** (étape 9 ; chacune doit rougir au moins le test nommé) :

| # | Mutation | Doit rougir |
|---|---|---|
| M1 | Retirer l'appel à `controler_horloge` de l'étape 6 de `serveur.py` | `…n_ouvre_pas_la_cle` |
| M2 | Déplacer l'appel **après** `lire_cle_autorite` | `…n_ouvre_pas_la_cle` |
| M3 | `controler_horloge` : `<` devient `<=` | `test_controler_horloge` (borne) |
| M4 | `JOURS_HORLOGE_INVRAISEMBLABLE` à 2 000 | `…recul_de_plus_de_trois_ans…` |
| M5 | Garde des noms dérivés sans `abspath` ni `normcase` (Z8) | casse **et** `..` |
| M6 | Sans `normcase` seul | `…par_la_casse…` |
| M7 | Sans `abspath` seul | `…segment_point_point…` |
| M8 | Supprimer le bloc « rechargement retenté » | `…le_passage_suivant_recharge`, `…echoue_encore…` |
| M9 | Placer ce bloc après l'étape 2 | `…devenue_valide` |
| M10 | Retirer la comparaison à `empreinte_certificat(chemin)` du bloc | `…fichier_remplace_dit_fichier_change` |
| M11 | `charger_certificat` revient aux trois appels | `…ouvre_le_fichier_une_fois` |
| M12 | L'empreinte n'est calculée que si l'analyse DER réussit | `…equivaut_aux_trois_lecteurs` |
| M13 | Retirer `"serveur/certificat.py"` de `PIECES_INDISPENSABLES` | `…pieces_indispensables` |

## 10. Points de sécurité à l'attention de l'auditeur

- **Clé de l'autorité** : R1 déplace un refus avant sa lecture ; vérifier qu'aucun
  chemin ne l'ouvre plus quand l'horloge est antérieure à l'autorité, et que
  l'ordre reste « décider, puis ouvrir, puis `del` ».
- **Contexte TLS échangé par un nouveau chemin** (R4) : vérifier qu'il ne charge
  que le fichier dont l'empreinte est celle que ce processus a écrite, jamais un
  fichier posé par un tiers ; et qu'il ne s'exécute pas quand `REEMISSION` vaut `None`.
- **Écriture de fichiers** : R3 éprouve la garde qui empêche d'écraser `cle.pem` ;
  R4 n'écrit rien.
- **`technique.log`** : aucun jeton nouveau ; `verifier_details_fermes` s'applique
  aux nouveaux tests de `TestOrchestration`.
- **Chaîne d'approvisionnement** : `PIECES_INDISPENSABLES` élargi ; un paquet
  sans `certificat.py` est désormais refusé `PAQUET_INCOMPLET`.
- **Lecture du certificat servi** (R5) : même tolérance aux fichiers hostiles
  (totale, jamais d'exception) ; le corpus du §8 C8 le vérifie.
- Données de santé, authentification, surface exposée : non touchées.

## 11. Retour arrière

Rien de la V2 n'est au cabinet (production `d43350a`) : aucun geste en
consultation n'est possible ni nécessaire avant C1-T4b. Sur une installation V2 :

1. **Immédiat, sans code** : `"reemission_automatique": false` dans
   `config.json`, puis `Stop-ScheduledTask -TaskName BilanPosturo` /
   `Start-ScheduledTask -TaskName BilanPosturo`. Le certificat en place est
   servi ; R4 ne retente plus rien.
2. **Au dépôt** : `git revert <fusion de C3-T3c>` ; les changements sont locaux
   à deux fonctions de `serveur.py`, une de `certificat.py`, une ligne de `maj.py`.

## 12. Risques

| Risque | Probabilité | Conséquence | Parade |
|---|---|---|---|
| R5 change un retour d'un lecteur (vide / `None` / `indisponible`) | Moyenne | `/etat` ou la veille disent `inconnue` à tort | Test d'équivalence sur corpus (C8) ; M12 |
| R4 recharge un fichier qui n'est pas le nôtre | Faible | Un certificat non vérifié servi | Condition d'empreinte (M10) ; audit §10 |
| R4 placé après la décision | Faible | Rechargement jamais retenté | M9 |
| `reemettre` change l'ordre de ses refus en appelant l'assistant | Moyenne | Un test de `TestRefus` rougit, ou pire ne rougit pas | Contrôles au même rang (étape 4) ; suites `test_certificat` intactes |
| **Résiduel R2 assumé** : recul d'horloge de plus de 1 189 jours après le début d'une autorité de plus de 3,3 ans | Très faible, pas avant 2030 au pilote | Certificat expiré servi, `horloge` à chaque passage ; tablette refusée | Visible (`expire`, `echec`) ; guide D-C2 ; retour arrière n°2 ; test de caractérisation |
| Conflit avec C3-T3b sur `serveur.py`, guides, feuille de route | Faible si l'on part de `main` après fusion | Rebasage manuel | Bandeau en tête : partir de `main` fusionné |
| Test Windows de casse sauté ou trompé (`ntpath.normcase` réel sous Windows, simulé ailleurs) | Faible | Garde non éprouvée sur un système | Le test tourne partout ; CI Windows le joue avec le vrai `normcase` |
