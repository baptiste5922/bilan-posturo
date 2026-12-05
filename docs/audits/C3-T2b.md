# Audit C3-T2b — Réémission automatique du certificat serveur

**Date :** 2026-12-05  **Périmètre audité :** `git diff 0b5a1b6..a852ef0` (cinq commits
`2ad0870`, `1063166`, `3c9c2ce`, `300f489`, `a852ef0`) : `serveur/certificat.py` (nouveau),
`serveur/serveur.py`, `outils/faire-paquet.sh`, les tests `test_certificat.py`,
`test_reemission.py`, `test_negociation_tls.py`, `test_serveur.py`, `test_integration.py`,
`test_paquet.py`, et les documents (`Mode_emploi.md`, `USER-GUIDE.md`, `README.md`,
`architecture-serveur.md`, `adressage.md`, `ROADMAP.md`). Lus dans leur contexte :
`demarrer()`, `ServeurBilan.finish_request`, `ecrire_atomiquement(_patient)`,
`empreinte_certificat`, `lire_certificat`, `echeance_certificat`, `journaliser_technique`,
`do_GET` et `do_HEAD`, `maj.py` (`PIECES_INDISPENSABLES`).
**Verdict initial :** CONFORME SOUS RÉSERVE — **Verdict final, après réaudit de `a852ef0..eb05e61` : CONFORME** (voir « Réaudit » en fin de document)

La réserve tient au constat moyen : une horloge partie en avant produit un certificat qui
reste inutilisable après qu'on a corrigé l'heure, et que ni `/etat` ni la veille ne
signalent. Le guide dit le contraire. Les barrières propres à la tâche tiennent toutes :
aveuglement, vérification avant usage par la clé de `autorite.crt`, recopie à l'octet,
oracle avant bascule, double contrôle d'empreinte, absence de repli en clair, aucune
négociation sur le fil d'acceptation, jetons fermés. Chacune a été mise en échec ici, en
normal et sous `-O`.

## Constats

### Moyenne — Horloge en avance : le certificat réémis reste « pas encore valide » après correction de l'heure, sans aucun signal

**Où :** `serveur/serveur.py:2394` (seule borne : `expire_le + 365 j`) ;
`serveur/certificat.py:588` (début = horloge du PC − 1 jour) ; `docs/Mode_emploi.md:323-325` ;
contrat §12, première ligne.

**Scénario :** l'horloge du PC saute en avant. Il suffit que le saut place
« maintenant » entre `expire_le − 30 j` et `expire_le + 365 j`, et cela peut arriver
**à n'importe quel moment** des 27 mois de validité, pas seulement pendant la fenêtre
de 30 jours. Causes possibles : pile du BIOS, mauvais réglage, image disque restaurée.
- L'échéance calculée tombe dans `ECHEANCES_A_REEMETTRE`, et la borne « horloge » ne se
  déclenche pas.
- Le certificat est réémis avec `notBefore` = horloge fausse − 1 jour.
- L'oracle `ssl` l'accepte, puisqu'OpenSSL lit la même horloge fausse.
- La bascule a lieu.

Je l'ai reproduit dans un bac (`essai_audit.py horloge`, oracle neutralisé puisqu'on ne
peut pas décaler l'horloge d'OpenSSL). Certificat valable encore 730 jours, horloge
avancée de 900 jours : `REEMISSION resultat=reemis`, et le certificat neuf porte
`notBefore = 2029-05-22` alors qu'on est le 2026-12-05. Une fois l'horloge remise à
l'heure :
- `echeance_certificat` rend `('valide', 1723)` : aucune nouvelle réémission ne viendra ;
- `lire_certificat` ne lit pas `notBefore` : ni la veille, ni `/etat`, ni
  `technique.log` ne disent que le certificat servi n'est pas encore valide ;
- la tablette refuse le certificat jusqu'en mai 2029.

Le cabinet est arrêté, et le support n'a aucun indice, hormis une ligne
`REEMISSION` horodatée dans le futur. Le guide (`Mode_emploi.md:323-325`) promet un
avertissement « jusqu'à ce que l'heure soit corrigée », et le contrat (§12) évalue la
conséquence de la même façon. C'est faux dès que le saut dépasse un jour : l'incident
dure aussi longtemps que le saut, moins un jour. Le retour arrière n°2
(`Copy-Item certificat.precedent.pem`) répare bien, puisque l'ancien certificat est
encore valide en temps réel, mais encore faut-il penser à l'appliquer.

Ce n'est pas déclenchable à distance : W32Time borne les corrections NTP par défaut, et
il faut une défaillance locale. La probabilité reste faible. Mais l'effet est un cabinet
entier arrêté, qui ne se répare pas seul et dont la cause est invisible : cela dépasse
le résiduel que le contrat déclare.

**Propriété à rétablir :** une horloge fausse au moment de la réémission ne doit pas
laisser, une fois corrigée, un certificat servi qui n'est pas encore valide sans que le
serveur le voie. Il faut au minimum que ce soit détecté et signalé (`/etat`, veille),
au mieux que cela se répare seul. Le guide et le §12 doivent décrire la conséquence
réelle : durée égale au saut, non résolue par la correction de l'heure, réparée par le
retour arrière n°2.

### Faible — `.neuf.pem` ouvert à travers un lien préexistant, en troncature, par le compte SYSTEM

**Où :** `serveur/serveur.py:2338-2349` (`_ecrire_certificat_neuf` :
`O_WRONLY|O_CREAT|O_TRUNC`, sans `O_EXCL`, sans refus de lien ; `shutil.copymode` suit
lui aussi le lien) ; `serveur/serveur.py:2452` (`os.replace` renomme le lien lui-même).

**Scénario :** une entrée nommée `certificat.neuf.pem` existe déjà à la racine du cabinet,
sous forme de lien symbolique ou de lien physique vers un autre fichier. Le serveur, sous
SYSTEM, tronque la cible et y écrit le certificat neuf. Reproduit sous macOS
(`essai_audit.py lien`) :
- **lien vers `cle.pem`** : la clé privée du serveur est remplacée par un certificat
  (`PRIVATE KEY` absent après le passage), et la réémission échoue en
  `etape=verification`. **Au redémarrage suivant, `fabriquer_contexte_tls` lève
  `SSLError` et le serveur refuse de démarrer** : cabinet arrêté, réinstallation du
  certificat en séance ;
- **lien vers un fichier quelconque** : le fichier est écrasé par le certificat. La
  réémission réussit, et `certificat.pem` devient un lien vers ce fichier.

Le lien sur `.precedent.pem` est sans effet, parce que `ecrire_atomiquement` passe par
`mkstemp` puis `replace` : c'est le bon patron, et la cible reste intacte.

Il faut pouvoir créer cette entrée dans la racine du cabinet. Sous Windows, ces droits
ne sont pas encore durcis : c'est l'exigence n°1 de C3-T3. Un lien symbolique exige un
privilège, mais un lien physique ou une jonction combinée à un lien d'objet ne l'exige
pas toujours, selon la version de Windows : ce point n'a pas été éprouvé ici. La classe
existe déjà avec les journaux, ouverts en ajout (`"a"`) à des noms prévisibles
(`serveur.py:1613`). La tâche en ajoute une instance plus forte, puisqu'elle **tronque**
au lieu d'ajouter, et elle le fait près des clés.

**Propriété à rétablir :** le fichier temporaire de la réémission ne doit jamais être
ouvert à travers une entrée qu'il n'a pas créée lui-même. Il faut une création
exclusive, ou le patron `mkstemp` + `replace` déjà employé par `ecrire_atomiquement`.

## Mutations rejouées par l'auditeur

**Méthode :**
- Copie `git ls-files -z` dans le dossier de session (`…/scratchpad/clone`). Ce n'est
  pas un dépôt Git, il n'y a donc pas d'`origin`. Ni `*.pem`, ni `config.json`, ni
  journal.
- Harnais `harnais_audit.py`, hors dépôt. Il refuse une ancre non unique : deux de mes
  mutations ont été refusées au premier essai puis réancrées. Il lit le code de retour
  du sous-processus de test seul, restaure le fichier et compare les SHA-256.
- Python 3.14.3 (avec `cryptography` 49), `python3 -m unittest` puis
  `python3 -O -m unittest`.

**Témoins :**
- avant les mutations : 175 tests verts en normal, 175 verts sous `-O` ;
- après les mutations : 175 verts ; `cmp` confirme que `serveur.py` et `certificat.py`
  de la copie sont identiques au dépôt.

**Réserve de forme :** l'outil a basculé en arrière-plan les lots de plus de 180 s. Les
suites jouées (`test_certificat`, `test_reemission`, `test_negociation_tls`, plus un test
de `test_integration`) ne contiennent pas `test_arret_journalise`, seul test sensible à
SIGINT. Les sous-processus de test, eux, tournaient au premier plan de leur harnais.

Suites jouées : `certificat.py` → `test_certificat` et `test_reemission` (155 tests) ;
`serveur.py` → `test_reemission` et `test_negociation_tls` (95 tests).

| # | Mutation (formulation de l'auditeur) | Normal | `-O` | Tests rouges (extrait) |
|---|---|---|---|---|
| X1 | Aveuglement retiré : `_exponentiation_privee(m, d, n)` | rc=1 (2) | rc=1 (2) | `test_l_exponentiation_privee_ne_recoit_jamais_le_message` |
| X1b | `r = 1` (aveuglement neutre) | rc=1 (4) | rc=1 (4) | idem, `test_le_tirage_de_r_est_dans_l_intervalle_2_a_n_moins_1` |
| X1c | `r = 2` constant (aléa ignoré) | rc=1 (4) | rc=1 (4) | idem |
| X2 | Vérification avant usage retirée | rc=1 (3) | rc=1 (3) | `test_une_faute_de_calcul_est_refusee_et_rien_n_est_rendu` |
| X3 | Vérification avec le `n, e` de la clé privée | rc=1 (1) | rc=1 (1) | `test_la_verification_se_fait_avec_la_cle_publique_donnee` |
| X3b | Contrôle `(n, e)` d'`autorite.crt` = clé retiré | rc=1 (3) | rc=1 (3) | `test_cle_autorite_d_une_autre_autorite` |
| X3c | Contrôle émetteur = sujet de l'autorité retiré | rc=1 (2) | rc=1 (2) | `test_autorite_emetteur_different_du_sujet` |
| X4 | Extensions (SAN) non recopiées | rc=1 (8) | rc=1 (8) | `test_les_champs_recopies_le_sont_a_l_octet`, `test_le_neuf_est_servi_avec_les_adresses_de_l_ancien` |
| X4b | Sujet remplacé par l'émetteur | rc=1 (26) | rc=1 (26) | `test_cryptography_relit_le_certificat_neuf` |
| X5 | Oracle sans comparaison à `der_attendu` | rc=1 (1) | rc=1 (1) | `test_un_der_attendu_different_est_refuse` |
| X5b | Oracle : client en `CERT_NONE` | rc=1 (3) | rc=1 (3) | `test_une_autre_autorite_est_refusee`, `test_un_certificat_expire_est_refuse` |
| X5c | Oracle : contrôle ALPN retiré | rc=1 (2) | rc=1 (2) | `test_une_fabrique_sans_alpn_est_refusee` |
| X6 | Cadrage EM `00 02` au lieu de `00 01` | rc=1 (28) | rc=1 (28) | égalité avec `cryptography`, bacs |
| X7 | DER à reste accepté par `der_unique` | rc=1 (1) | rc=1 (1) | `test_un_octet_apres_le_der_est_refuse` |
| Y1 | Bascule sans appel à l'oracle | rc=1 (6) | rc=1 (6) | `test_oracle_en_echec` |
| Y1b | Échec de l'oracle avalé (`pass`) | rc=1 (2) | rc=1 (2) | `test_oracle_en_echec` |
| Y2 | Second contrôle d'empreinte retiré | rc=1 (1) | rc=1 (1) | `test_fichier_change_entre_l_oracle_et_la_bascule` |
| Y3 | `get_request` sans contexte rend la socket brute | rc=1 (1) | rc=1 (1) | `test_sans_contexte_la_socket_est_fermee_et_une_oserror_levee` |
| Y4 | `get_request` avec `do_handshake_on_connect=True` | rc=1 (6) | rc=1 (6) | `test_connexion_muette_ne_bloque_ni_depot_ni_sante` (bac réel) |
| Y4b | `enveloppee.do_handshake()` ajouté dans `get_request` | rc=1 (8) | rc=1 (8) | idem, `test_aucune_negociation_dans_get_request` |
| Y5 | Texte d'exception dans la ligne (les deux filtres `_etape_de` et final retirés ensemble) | rc=1 (4) | rc=1 (4) | `test_exception_imprevue_devient_inattendue_sans_son_texte` |
| Y5b | Chemin du certificat ajouté à la ligne d'échec | rc=1 (23) | rc=1 (23) | contrôle du motif fermé |
| Y6 | Interrupteur `== True` (accepte `1`) | rc=1 (1) | rc=1 (1) | `test_seul_true_active` |
| Y7 | Route `/reemission` non authentifiée ajoutée dans `do_GET` | rc=1 (1) | rc=1 (1) | `test_seule_sante_sans_authentification` (témoin vert en normal et `-O`) |

Aucune survivante. Le filtre final de `reemettre_si_due`
(`echec.etape if … in ETAPES_REEMISSION`) est redondant avec `_etape_de` : le muter
seul donne un mutant équivalent, c'est pourquoi Y5 retire les deux.

**Essais hors tests** (`…/scratchpad/essai_audit.py`, copie `clone2`) :
- **Conformité de la signature.** Clés de 2 048, 3 001, 4 096 bits (`e = 65537`) et de
  2 048 bits (`e = 3`) :
  - signature égale octet pour octet à `cryptography` (`PKCS1v15`, `SHA256`) ;
  - longueur = `k`, y compris pour un module dont la taille n'est pas multiple de 8 ;
  - certificat réémis accepté par `openssl verify -purpose sslserver` ;
  - préfixe DigestInfo SHA-256 conforme à RFC 8017 §9.2 ; `PS` ≥ 8 octets garanti par
    `k ≥ 62` ;
  - durée mesurée : 0,23 s en 4 096 bits.
- **`autorite-cle.pem` absente** : `etape=cle-autorite`, certificat intact, aucun
  fichier écrit.
- **`autorite.crt` absent** : `etape=autorite`.
- **Certificat et clé dans un même fichier** (`cle_privee` = `certificat`) :
  `lire_certificat` rend `inconnue`, donc aucune tentative ni aucune écriture. Le
  lecteur strict l'aurait de toute façon refusé, et `.precedent.pem` ne peut pas
  recevoir une clé.
- **Réussite nominale** : seuls `certificat.pem` (0644, mode recopié) et
  `certificat.precedent.pem` (0600) sont écrits, et aucun ne contient `PRIVATE KEY`.
  Le contexte posé est un `SSLContext` neuf.
- **Python 3.9.6** : 175 tests verts (92 sautés, faute de `cryptography`).

## Rubriques sans constat

1. **Données de santé.**
   - Aucun flux sortant ; la réémission est hors ligne.
   - `technique.log` ne reçoit que `resultat=(reemis|echec etape=<jeton>)`, motif dérivé
     du vocabulaire et mis en échec par Y5 et Y5b.
   - `/etat` gagne un jeton fermé ; aucune ligne `print` n'est ajoutée.
   - Rien n'est écrit sous `formulaire/`. `.neuf.pem` et `.precedent.pem` sont écrits
     à côté du certificat configuré, couverts par `*.pem` (`.gitignore`) et par la
     garde de CI.
2. **Surface exposée.**
   - Aucune route ajoutée ; `/sante` reste seule non authentifiée (Y7).
   - `EXTENSIONS_SERVIES` n'est pas touché, et `.pem` n'y figure pas.
   - Les chemins de la réémission viennent de `config.json` (administrateur) et de
     deux noms fixes joints à `RACINE`, sans entrée réseau.
   - Aucune réponse ne divulgue de version, de chemin ni de trace.
3. **Authentification et cryptographie.**
   - L'authentification n'est pas touchée.
   - TLS jamais en clair : `get_request` ferme et lève sans contexte (Y3), la socket
     d'écoute n'est plus enveloppée et `finish_request` négocie toujours. Le bac
     « connexion muette » est vert, et rouge sous Y4 et Y4b.
   - Une clé, un rôle : celle de l'autorité ne signe que des certificats serveur ;
     `cle.pem` n'est jamais ouverte en Python (vérifié par `grep` et par le code :
     `cle` ne va qu'à `load_cert_chain`).
   - `repr` masqué, `del` après l'appel. Le résiduel « entiers non effaçables » est
     déclaré.
   - Pas de CRT ; aveuglement avec un `r` tiré par `secrets` ; vérification par la clé
     publique de `autorite.crt` (X1 à X3c).
4. **Écriture de fichiers.**
   - `.precedent.pem` passe par `mkstemp` + `fsync` + `replace`, dans le même dossier.
   - `.neuf.pem` est effacé sur tout échec avant la bascule, ce qui est éprouvé par les
     tests de l'implémenteur (MBb3).
   - Bascule disque puis mémoire.
   - La seule réserve est le constat faible ci-dessus.
5. **Robustesse de service.**
   - `reemettre_si_due` est totale, dans un troisième `try` séparé ; l'import est
     paresseux ; aucune négociation sur le fil d'acceptation.
   - Un `get_request` qui lève `OSError` est avalé par `socketserver`, et `SSLError`
     descend de `OSError`.
   - `pow` tient le GIL environ 0,23 s (4 096 bits), une fois par tentative : les
     requêtes attendent sans erreur. Aucune entrée réseau ne déclenche la réémission.
   - Mémoire bornée : fichiers locaux, 50 allers-retours au plus.
   - Aucun bilan n'est en jeu.
6. **Côté navigateur.** Sans objet : aucun fichier sous `formulaire/` n'est touché.
   `/etat` en HTML n'affiche que des jetons et des phrases de tables gardées.
7. **Chaîne d'approvisionnement.**
   - `serveur/certificat.py` est obligatoire dans `faire-paquet.sh` (test du paquet).
   - `maj.py` n'est pas touché et n'écrit jamais de `.pem`. Le certificat, sa copie et
     la clé de l'autorité restent hors de la portée d'une mise à jour.
8. **Conformité.**
   - Rien n'est stocké chez l'éditeur, aucun sous-traitant n'apparaît, aucune aide à la
     décision.
   - Les lignes `REEMISSION` suivent la purge à six mois de `technique.log`.

## Points à surveiller plus tard

- **Fréquence réelle de lecture de la clé d'autorité.** Si l'échec est durable
  (`ecriture` à cause d'un antivirus, `verification`), la clé est lue et une signature
  calculée à chaque passage : jusqu'à quatre par jour pendant toute la fenêtre, et non
  « une fois tous les 27 mois » (§10). Le résiduel mémoire est multiplié d'autant.
- **`rechargement` après bascule disque** (déclaré) : le passage suivant voit
  `fichier-change` jusqu'au redémarrage. Si le PC ne redémarre pas avant l'expiration de
  l'ancien certificat, la tablette refuse alors qu'un certificat valide attend sur le
  disque. Rare (l'oracle a déjà chargé le même couple), mais à rappeler au support.
- **Noms dérivés sans contrôle de collision.** `<base>.neuf.pem` et
  `<base>.precedent.pem` ne sont pas comparés à `cle_privee`. Une configuration
  atypique (clé nommée `certificat.precedent.pem`) verrait la clé écrasée par la copie
  du certificat. Ce n'est pas exploitable sans écrire `config.json`.
- **Hors périmètre, relevé par l'implémenteur et confirmé :**
  - `avertissement_certificat` dit encore « réémettre sans attendre » sur la console
    (`serveur.py:1944`, `1950`) ;
  - `PIECES_INDISPENSABLES` de `maj.py` (`maj.py:263-266`) n'exige pas
    `serveur/certificat.py` : un paquet qui l'omettrait serait appliqué, et la
    réémission tomberait en `etape=module`, visible mais silencieuse pour le cabinet.
- **Limite de l'oracle** : c'est OpenSSL et non Chrome Android. La première réémission
  réelle doit être vue par une vraie tablette (VM C3-T3a, puis visite).
- **CI non lancée** au moment de l'audit : les tests en bac (sautés sur le 3.9.6 du
  Mac) ne sont jugés qu'en CI 3.9 et 3.13 × trois systèmes.

## Réaudit — `a852ef0..eb05e61`

**Date :** 2026-12-05  **Périmètre :** `28139c3` (code et tests), `fcfaa91` (guides,
`architecture-serveur.md`, contrat §10 et §12), `eb05e61` (MC1 à MC14). Relus en entier :
`_reemettre_certificat`, `reemettre_si_due`, `_ecrire_certificat_neuf`,
`lire_debut_certificat`, `charger_certificat`, `avertissement_certificat` et `demarrer`
(`serveur.py`) ; `_lire_temps` et `reemettre` (`certificat.py`).
**Verdict final :** CONFORME

### Les deux constats initiaux

- **Moyen (horloge en avance) : levé.**
  - `CERTIFICAT_CHARGE` porte `valide_depuis`. `charger_certificat` en est le seul
    constructeur, au démarrage comme après une réémission.
  - Le second déclencheur `valide_depuis > maintenant` est écarté quand l'échéance vaut
    `inconnue`.
  - Rejoué en bac (`essai_reaudit.py correction`) : horloge avancée de 900 jours, la
    réémission produit `notBefore` 2029-05-22. Au passage suivant, à l'heure juste et
    avec l'oracle réel, un nouveau certificat sort, valable du 2026-12-04 au 2029-03-08.
    Le troisième passage ne fait rien, puisque l'état est relu. La panne dure désormais
    le temps de l'écart, plus au plus 6 h, et le guide comme le §12 le disent.
- **Faible (lien sur `.neuf.pem`) : levé.**
  - Le résidu est supprimé par `os.unlink`, qui ne suit pas un lien, puis le fichier est
    créé en `O_EXCL`.
  - Si une entrée réapparaît entre les deux appels, `O_EXCL` échoue sur une entrée
    existante, lien pendant compris : l'étape devient `ecriture`, et rien n'est écrit à
    travers le lien.
  - Rejoué (`essai_reaudit.py lien`) : le témoin et `cle.pem` restent intacts, le
    redémarrage est possible et `certificat.pem` n'est pas un lien.
- **Retouches.**
  - La console ne dit plus « sans attendre » quand la réémission est active.
  - Les noms dérivés qui coïncident avec une clé ou un fichier de l'autorité sont
    refusés avant toute lecture de la clé.
  - §10 et §12 sont corrigés.

### Mutations rejouées par l'auditeur

**Méthode :**
- Copie `git ls-files -z` dans `…/scratchpad/clone3` : pas de `.git`, pas
  d'`origin`, aucun `*.pem`.
- Harnais `harnais_reaudit.py`, ancre unique, SHA-256 contrôlés.
- Suites `tests.test_reemission` et `tests.test_certificat`, 182 tests, sous
  Python 3.14.3.

**Témoins :**
- avant : 182 tests verts en normal, 182 sous `-O` ;
- après : 182 verts en normal et sous `-O` ; `cmp` confirme que les deux modules sont
  identiques au dépôt ;
- Python 3.9.6 : vert, 107 tests sautés.

| # | Mutation (formulation de l'auditeur) | Normal | `-O` | Tests rouges (extrait) |
|---|---|---|---|---|
| Z1 | Second déclencheur neutralisé (`and False`) | rc=1 (4) | rc=1 (4) | `test_un_certificat_pas_encore_valide_est_repare_seul` |
| Z2 | Garde « échéance lisible » du déclencheur retirée | rc=1 (1) | rc=1 (1) | `test_une_echeance_inconnue_ne_declenche_pas_meme_pas_encore_valide` |
| Z3 | État non relu après réémission (`valide_depuis` de l'ancien gardé) | rc=1 (2) | rc=1 (2) | `test_la_reemission_pour_pas_encore_valide_ne_se_repete_pas` |
| Z4 | Refus `horloge < début de l'autorité` retiré | rc=1 (3) | rc=1 (3) | `test_une_horloge_anterieure_a_l_autorite_est_refusee` |
| Z4b | Même refus décalé de dix ans | rc=1 (3) | rc=1 (3) | `test_la_borne_est_le_debut_de_l_autorite` |
| Z5 | `_lire_temps` : UTCTime toujours au XXᵉ siècle | rc=1 (4) | rc=1 (4) | `test_utctime_et_generalizedtime` |
| Z6 | Retour à `O_TRUNC` sans `unlink` (l'état audité) | rc=1 (4) | rc=1 (4) | `test_un_lien_preexistant_vers_la_cle_n_ecrase_pas_la_cle` |
| Z7 | `unlink` qui suit le lien (`realpath` : supprime la cible) | rc=1 (3) | rc=1 (3) | idem, `test_un_lien_pendant_est_remplace_sans_creer_sa_cible` |
| Z8 | Garde des noms dérivés **sans** `abspath` ni `normcase` (chaînes brutes) | **rc=0** | **rc=0** | **survivante** (voir le faible R3) |
| Z8b | Garde des noms dérivés limitée à `.neuf.pem` | rc=1 (1) | rc=1 (1) | `test_un_nom_derive_egal_a_la_cle_est_refuse_avant_toute_lecture` |

J'accepte MC10 (`O_EXCL` vers `O_TRUNC`, `unlink` conservé), gardée par le seul test
`ast` : les deux variantes ne diffèrent que dans la course entre `unlink` et `open`,
qu'un test de comportement ne provoque pas de façon fiable.

### Les nouveaux chemins

**Horloge qui oscille.** Rejoué (`essai_reaudit.py oscillation`) : huit passages en
alternant +900 jours et l'heure juste donnent huit lectures de la clé et huit
réémissions réussies. Il n'y a pas de boucle au sein d'un passage : au plus une
lecture, donc quatre par jour. Une boucle demande une horloge qui saute dans la fenêtre
puis revient, à chaque passage. Pendant chaque phase « en avance », la tablette refuse
le certificat, ce qui est le comportement décrit. C'est borné et acceptable.

**Horloge en retard, plus récente que le certificat servi (résiduel signalé par
l'implémenteur).** Si le retard reste inférieur à 825 jours, le certificat réémis est
valable pour la tablette, simplement plus court, et la fenêtre normale le renouvelle :
c'est acceptable. Au-delà, voir le faible R2 : le résiduel est **sous-estimé** par
l'implémenteur.

### Constats du réaudit

#### Faible R1 — Horloge revenue avant l'autorité : la clé est lue à chaque passage, sans limite de durée

**Où :** `serveur/serveur.py`, `_reemettre_certificat`. La clé est lue avant l'appel
à `certificat.reemettre`, et le refus `horloge` (`certificat.py`,
`maintenant < debut_autorite`) n'est décidé qu'après la lecture.

**Scénario :** la pile du BIOS lâche et l'horloge revient en 2000. C'est la défaillance
d'horloge la plus courante.
- Avant la correction, rien ne se passait : l'échéance valait `valide`.
- Désormais, `valide_depuis` (2024) est postérieur à « maintenant » (2000) : le second
  déclencheur part. `autorite-cle.pem` est lue et chargée en mémoire, puis la
  réémission est refusée en `etape=horloge`.
- Rejoué (`essai_reaudit.py retard`) : cinq passages, cinq lectures de la clé, cinq
  lignes `resultat=echec etape=horloge`, certificat intact.
- Cela dure tant que l'horloge reste fausse : quatre lectures par jour, sans limite de
  durée. Le §10 corrigé borne la lecture répétée à « toute la fenêtre de 30 jours »,
  ce qui n'est pas vrai ici.

**Propriété à rétablir :** un refus qui se décide sans la clé (horloge antérieure au
début de l'autorité, que fournit `autorite.crt`) doit être prononcé avant d'ouvrir
`autorite-cle.pem`. À défaut, le §10 doit nommer ce cas.

#### Faible R2 — Horloge reculée de plus de 1 189 jours, mais après l'autorité : certificat déjà expiré, que la garde `horloge` empêche ensuite de réparer

**Où :** `serveur/serveur.py`, le second déclencheur combiné à l'étape 3
(`maintenant > expire_le + 365 j`).

**Scénario :** une autorité ancienne, dont le certificat servi a déjà été réémis au
moins deux fois, ce qui suppose plus de quatre ans de service. L'horloge recule à une
date T postérieure au début de l'autorité, avec un écart à la date réelle de plus de
825 + 365 − 1 jours.
- Le second déclencheur réémet un certificat valable de T − 1 j à T + 824 j : il est
  déjà expiré en temps réel, et la tablette le refuse aussitôt.
- Une fois l'heure corrigée, l'échéance vaut `expire`, mais
  « maintenant » > `expire_le` + 365 j : refus `etape=horloge` à chaque passage, sans
  fin.
- Rejoué (`essai_recul.py`) : autorité commencée il y a 1 700 jours, certificat il y a
  100 jours, horloge à −1 300 jours. Réémission réussie, validité du 2023-05-14 au
  2025-08-16. À l'heure juste : `echec etape=horloge`, puis de même au passage
  suivant.
- La panne est visible (veille `expire`, `/etat` `echec`) et le retour arrière n°2 la
  répare. Mais le guide décrit `horloge` comme « l'horloge du PC est à plus d'un an de
  la date d'expiration », ce qui égarera le support, qui trouvera une horloge juste.
- Avant la correction, un recul d'horloge ne réémettait rien. La probabilité est très
  faible : il faut un recul de plus de 3,3 ans qui ne retombe pas avant l'installation.

**Propriété à rétablir :** la réparation automatique ne doit pas fabriquer un
certificat qu'une garde de la même fonction interdira ensuite de réparer.
Concrètement : ne pas réémettre sur ce déclencheur un certificat qui ne serait déjà
plus valide, ou ne pas opposer la garde `horloge` à un certificat que le serveur a
lui-même émis. À défaut, le décrire au §12 et dans le guide.

#### Faible R3 — La normalisation de la garde des noms dérivés n'est pas éprouvée

**Où :** `serveur/serveur.py`, la garde des noms dérivés (`abspath` et `normcase`).
Mutation Z8.

**Scénario :** si l'on retire `abspath` et `normcase` pour comparer les chaînes
brutes, les 182 tests restent verts, en normal comme sous `-O`. Or cette normalisation
est précisément ce qui couvre le cas réel, sous Windows : une `cle_privee` écrite
`Certificat.precedent.pem` dans `config.json`, face au nom dérivé
`certificat.precedent.pem`, désignent le même fichier. Une régression de la
normalisation repasserait sans bruit au cas « clé écrasée par la copie du
certificat ». Le défaut d'origine demande une configuration atypique, d'où la gravité
faible. C'est une garde non mise en échec, le piège n°1 du dépôt.

**Propriété à rétablir :** un test qui ne passe que grâce à la normalisation : casse
différente sous une `normcase` simulée, ou chemin à segment `..`.

### Le résiduel est-il acceptable ?

- **Pour l'horloge en avance : oui.** La panne dure l'écart plus au plus 6 h, se répare
  seule, et le guide le dit. L'oracle ne peut pas voir un certificat « du futur »
  quand il lit la même horloge fausse : c'est une limite assumée.
- **Pour le recul d'horloge : oui sous 825 jours** (certificat plus court, renouvelé
  par la fenêtre). **Au-delà de 1 189 jours, c'est le faible R2**, très improbable,
  visible et réparable par le retour arrière n°2, mais à décrire.
- R1, R2 et R3 ne bloquent pas : à verser dans la ROADMAP comme les faibles de
  C6-T2.

### Rubriques sans constat nouveau

1. **Données de santé.** Aucun nouveau jeton n'apparaît dans `technique.log` :
   `horloge` existait déjà. `valide_depuis` ne sort ni dans `/etat` ni dans le journal.
   La console ne montre ni adresse ni chemin.
2. **Surface exposée.** Aucune route ajoutée.
3. **Authentification et cryptographie.** Inchangées. `_lire_temps` est strict
  (forme canonique en `Z`) et ne sert qu'à l'autorité.
4. **Écriture de fichiers.** `O_EXCL` après `unlink` ; noms dérivés gardés, sous la
   réserve R3.
5. **Robustesse de service.** `lire_debut_certificat` est totale, et un `None` désactive
   le second déclencheur. `reemettre_si_due` reste totale.
6. **Côté navigateur.** Sans objet.
7. **Chaîne d'approvisionnement.** Sans objet.
8. **Conformité.** Sans objet.

## Réaudit des corrections de revue (5 décembre 2026)

**Périmètre :** `4b2e62f..35c765d` (`da0581e`, `35c765d`) : `serveur/serveur.py`,
`tests/test_reemission.py`, `docs/Mode_emploi.md`, `docs/USER-GUIDE.md`, `README.md`,
`docs/architecture-serveur.md`, `docs/audits/C3-T2b-mises-en-echec.md`. Lu en regard des
deux « Important » de `docs/revues/C3-T2b.md` et du §11 du contrat.
**Verdict :** CONFORME — aucun constat ; une observation.

### Ce qui a été vérifié

- **`desactivee` ne sort que par `/etat`.** Le jeton est posé à un seul endroit, la branche
  `else` de `demarrer()` (`serveur/serveur.py:3883-3887`), après le test `is True` qui seul
  pose `REEMISSION`. Les deux seules écritures de `technique.log` par la réémission restent
  `resultat=reemis` et `resultat=echec etape=<jeton>` (`serveur/serveur.py:2624-2630`), et
  `reemettre_si_due` rend sans rien écrire quand `REEMISSION` vaut `None` (`:2612-2613`).
  Le motif fermé du contrat est dérivé du vocabulaire, `aucune` et `desactivee` exclus
  (`tests/test_reemission.py:92-101`) : il reste celui du §8. Le bac à sable démarré avec
  `false` vérifie que `technique.log` ne contient pas `desactivee`.
- **`/etat` reste muet.** Les 17 clés sont inchangées (`list(etat) == CLES_ETAT` dans le bac).
  La valeur ajoutée est un jeton ASCII du vocabulaire fermé, gardé par la garde de module de
  `EXPLICATIONS_REEMISSION` (`:2258`). Les trois phrases de `EXPLICATIONS_ECHEANCE_MANUELLE`
  sont des constantes sans adresse, sans chemin et sans exception, avec leur propre garde
  `raise AssertionError`, jamais `assert` (`:2223-2227`) ; un test les passe à
  `chercher_adresse`. `explication_echeance` retombe sur `EXPLICATIONS_ECHEANCE.get(…, "")`
  pour toute autre échéance : elle ne lève pas, et la page ne peut pas tomber. Le HTML échappe
  toujours (`html.escape` dans les tests).
- **Avec `false`, la clé de l'autorité n'est jamais ouverte.** `REEMISSION` reste `None`, et
  c'est la seule porte vers `NOM_AUTORITE_CLE`. La correction n'ajoute qu'une affectation de
  chaîne dans la branche `else`.
- **`/sante` reste la seule route non authentifiée.** Aucune route, aucun gestionnaire
  `do_*` ni aucune condition d'authentification ne figure dans le diff.
- **Retour arrière des guides (FR et EN), comparé au §11.** Le geste n°2 du contrat est
  `Copy-Item`, puis le geste 1 (interrupteur à `false`, relance). Les guides mettent
  l'interrupteur à `false` **avant** le `Copy-Item`, puis relancent. Les deux ordres donnent
  le même état, puisque `config.json` n'est lu qu'au démarrage. Celui des guides est le plus
  sûr : une relance intercalée ne peut pas réémettre l'ancien certificat. La justification
  écrite est exacte : `PREMIER_PASSAGE_SECONDES = 300` (`:313`), et un certificat qui a été
  réémis était par construction dans la fenêtre. La phrase sur `certificat.precedent.pem`
  (écrasé par une seconde réémission, et donc le certificat « pas encore valide » après une
  réparation d'horloge) décrit exactement le scénario de la revue. Le geste ne touche à aucune
  donnée patient. Le `README.md` ne fait que nommer `desactivee`.

### Mutations rejouées par l'auditeur

Clone jetable copié par `git ls-files -z` (sans `.git`, donc sans `origin`, et aucun fichier
du cabinet, vérifié par `ls`). Une mutation de `serveur/serveur.py` à la fois, appliquée par
un remplacement à occurrence unique vérifiée, puis restaurée dans un `finally`. Le fichier
restauré est identique à celui du dépôt (`cmp`). Lot `python3 -m unittest test_reemission
test_veille_certificat test_serveur`, Python 3.14 avec `cryptography` (le bac n'est pas sauté).

| # | Mutation | Normal | `-O` | Tests rouges |
|---|---|---|---|---|
| Témoin | aucune | rc=0, 313 OK | rc=0, 313 OK | — |
| MR1 | `demarrer()` pose `"aucune"` au lieu de `"desactivee"` | rc=1 | rc=1 | `test_le_reglage_a_false_pose_le_jeton_desactivee`, `test_interrupteur_a_false_aucune_reemission` |
| MR2 | `demarrer()` écrit aussi `REEMISSION resultat=desactivee` dans `technique.log` | rc=1 | rc=1 | `test_interrupteur_a_false_aucune_reemission` |
| MR3 | `explication_echeance` perd la condition `echeance in …MANUELLE` (`KeyError` sur `valide`/`inconnue`) | rc=1 | rc=1 | `test_reemission_desactivee_les_autres_echeances_ne_changent_pas`, `test_la_page_porte_la_ligne_et_sa_phrase` |
| MR4 | `REEMISSION` posé dès que le réglage n'est pas `None` (`false` ouvrirait la clé de l'autorité) | rc=1 | rc=1 | `test_seul_true_active`, `test_interrupteur_a_false_aucune_reemission` (10 échecs) |

Aucune mutation ne survit. MR1, MR2 et MR4 diffèrent de MD2, MD6 et des mutations de
l'interrupteur de l'implémenteur : MR1 affecte une autre valeur au lieu de supprimer
l'affectation, MR2 fuit depuis `demarrer()` et non depuis `reemettre_si_due`.

### Observation

**Une seule garde, en bac, contre `desactivee` dans le journal.** MR2 n'est vue que par
`TestBacASable.test_interrupteur_a_false_aucune_reemission`, et ce test est sauté sur le
3.9.6 du Mac, qui n'a pas `cryptography`. C'est la CI (3.9 et 3.13) qui la juge. Rien à
corriger : la garde mord. Mais aucune garde statique n'interdit `journaliser_technique` dans
la branche `else` de `demarrer()`, et il ne faut pas déclarer cette propriété verte sur le
seul Python du Mac.

### Rubriques

1. **Données de santé.** Aucun nouveau contenu dans `technique.log`. `/etat` ne gagne qu'un
   jeton et trois phrases constantes.
2. **Surface exposée.** Aucune route nouvelle, `/sante` inchangée, 17 clés `/etat`
   inchangées.
3. **Authentification et cryptographie.** Inchangées. Avec `false`, la clé de l'autorité
   n'est jamais ouverte (MR4).
4. **Écriture de fichiers.** Sans objet : la correction n'écrit rien. Le retour arrière
   documenté est exact.
5. **Robustesse de service.** `explication_echeance` est totale (MR3 le prouve par
   l'absurde). Le jeton est en mémoire seulement.
6. **Côté navigateur.** Sans objet : texte serveur échappé.
7. **Chaîne d'approvisionnement.** Sans objet.
8. **Conformité.** Sans objet : aucun stockage, aucun sous-traitant, aucune aide à la
   décision.

Pendant ce réaudit, `git status` montre `docs/ROADMAP.md` modifié dans l'arbre de travail.
Ce n'est pas l'auditeur, qui n'a écrit que ce document.
