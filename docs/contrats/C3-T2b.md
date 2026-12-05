# Contrat C3-T2b — Réémission automatique du certificat serveur

**Chantier :** C3  **Effort estimé :** L (deux lots M, voir l'encadré)  **Date :** 2026-12-04
**Process :** Complet (chemin TLS, clé privée de l'autorité ; ne se descend pas)
**Décisions bloquantes :** aucune. D1 = (a), D2 = (ii) et D3 ont été tranchées par
Baptiste le 4 décembre 2026 (`docs/contrats/C3-T2.md` §7) et ne se rouvrent pas.
Ce contrat **tranche six points de conception** que la feuille de route laissait
ouverts (E1 à E6, §7). Chacun suit l'option recommandée. Baptiste les confirme
ou les amende **à la relecture à froid, avant `/implementer-tache`**.
**Confirmés tels quels par Baptiste le 5 décembre 2026**, en un seul contrat à
deux lots :

| | Point | Tranché ainsi |
|---|---|---|
| E1 | Où vit la clé de l'autorité au moment de signer | Là où elle est (`autorite-cle.pem`, à la racine du cabinet). Le serveur la lit **lui-même**, seulement quand la réémission est due, et ne la garde pas |
| E2 | Rechargement à chaud ou relance | **À chaud seulement**, par `get_request`. Pas de relance par `PiloteTachePlanifiee` : le repli est le prochain démarrage, qui charge le fichier neuf |
| E3 | Échec | Une tentative par passage du fil (au plus une à +5 min du démarrage, puis toutes les 6 h). Ligne `REEMISSION resultat=echec etape=<jeton>`, et une 17ᵉ clé `/etat` |
| E4 | Durée et dates | Début = maintenant − 1 jour ; fin = début + 825 jours, valeur lue dans `generer_autorite.py` par un test |
| E5 | Numéro de série | 159 bits tirés par `secrets`, non nul, différent de l'ancien |
| E6 | Clés hors format | `cle.pem` n'est **jamais** lue en Python : son format est sans objet. Une clé d'autorité qui n'est pas RSA en PKCS#8 clair donne un échec `etape=cle-autorite`, sans autre tentative de lecture |

> **Effort : L, et non M comme l'esquissait `C3-T2.md` §7.** La mesure ajoute à
> l'esquisse quatre pièces qu'elle ne comptait pas :
> - un lecteur DER **strict**, distinct du lecteur total de `lire_certificat` ;
> - le retour de `get_request`, qu'un test de C6-T8 interdit aujourd'hui ;
> - une clé `/etat` de plus ;
> - un interrupteur de configuration pour le retour arrière.
>
> D1 = (a) **tient** une fois mesurée. `pow` sur 4 096 bits prend 0,23 s sous
> Python 3.9.6 comme sous 3.14 (mesuré le 4 décembre). `pow(r, -1, n)`,
> `ssl.MemoryBIO` et `SSLContext.wrap_bio` existent en 3.9. La signature PKCS#1
> v1.5 est déterministe : `cryptography` peut en donner l'octet attendu, en CI.
>
> **Deux lots, livrés dans cet ordre, sur la même branche** :
> - **Lot A** : `serveur/certificat.py` et ses tests. Bibliothèque pure, qui
>   n'est appelée par rien. Aucun changement de comportement du serveur.
> - **Lot B** : le branchement dans `serveur.py`, `/etat`, la configuration et
>   les documents.
>
> Le lot B ne commence qu'une fois le lot A vert et ses mutations consignées. Si
> Baptiste préfère deux contrats, la frontière est déjà tracée : le lot A devient
> C3-T2b1 sans une ligne à réécrire.

## 1. Objectif

Un certificat serveur qui entre dans la fenêtre « à renouveler » (moins de
30 jours) est réémis par le serveur lui-même, sans geste de personne. Le
certificat neuf porte la **même clé**, la **même autorité** et les **mêmes
extensions** (donc les mêmes adresses) que l'ancien ; seuls changent les dates
et le numéro de série. Avant de servir quoi que ce soit, il est vérifié par
`ssl` contre `autorite.crt`. Il est ensuite servi aux connexions suivantes,
sans redémarrage et sans couper les connexions en cours. La réémission laisse
une ligne fermée dans `technique.log` et un jeton sur `/etat`, réussite comme
échec.

## 2. Pourquoi

- **« Un certificat expiré, c'est tout un cabinet à l'arrêt un matin »** (risque
  de C3-T2, `docs/ROADMAP.md`). C3-T2a rend l'échéance visible, mais visible ne
  veut pas dire réparé. Sans C3-T2b, chaque cabinet appelle le support tous les
  27 mois pour une séance de réémission, et la voie n°2 (`docs/adressage.md`)
  n'est sans coût récurrent que si ce geste disparaît. Le pilote expire vers le
  28 novembre 2028 (`C3-T2.md` §2) ; un parc de dizaines de cabinets étale ces
  séances tout au long de l'année.
- **Local-first, aucun réseau.** La réémission est hors ligne, depuis l'autorité
  déjà présente sur le PC (`generer_autorite.py:16`, « ne doit jamais sortir du
  PC »). Aucun flux sortant, aucune donnée de santé en jeu.
- **Bibliothèque standard seule (D1 = (a)).** Le serveur tourne sous SYSTEM.
  `cryptography` y est invisible (installée par `pip` dans la session du
  praticien, `LISEZMOI.txt:19-21`) et `maj.py` ne peut pas la corriger. D'où une
  signature RSA en Python pur, sur le précédent de `serveur/signature_ed25519.py`
  (C5-T1).
- **D2 = (ii) : une réémission ne change jamais le SAN.** Un renouvellement
  automatique ne peut alors pas, par construction, faire refuser la tablette
  pour une adresse. Le changement d'adresse reste une alerte de C3-T2a, réparée
  en séance.
- **Un seul utilisateur en production.** Un certificat refusé par la tablette
  vaut un cabinet arrêté. D'où trois choix : l'oracle `ssl` avant toute bascule,
  le disque écrit avant la mémoire, et l'ancien certificat gardé à portée de
  `Copy-Item`.

## 3. État actuel

Vérifié sur `main` à `a94cf24` (aucun travail de C3-T2b dans l'arbre ;
`git status` ne montre que trois vidéos non suivies, sans rapport).

| Fait vérifié | Où |
|---|---|
| Autorité RSA 4 096 bits ; certificat serveur RSA 2 048 bits ; les deux clés écrites en PKCS#8 PEM non chiffré | `serveur/generer_autorite.py:86`, `175`, `65-76` |
| Certificat serveur : début = maintenant − 5 min, fin = maintenant + `JOURS_SERVEUR` (825) ; série `random_serial_number()` ; extensions SAN, BasicConstraints, KeyUsage, EKU serverAuth, AKI | `serveur/generer_autorite.py:62`, `174-203` |
| Noms de fichiers de l'autorité : `autorite.crt`, `autorite-cle.pem`, à la racine. Aucune clé de `config.json` ne les nomme | `serveur/generer_autorite.py:55-59` ; `serveur/serveur.py:479-506` (`CONFIG_DEFAUT`) |
| `generer_autorite.py` quitte (`sys.exit`) sans `cryptography` : le serveur ne peut pas l'importer | `serveur/generer_autorite.py:30-36` |
| **Aucune clé privée n'est lue en Python par le serveur.** `cle.pem` n'est ouverte que par OpenSSL, via `load_cert_chain` | `serveur/serveur.py:3354-3364` ; docstring de `empreinte_certificat`, `1410-1416` |
| Contexte TLS construit dans `demarrer()` seulement : `PROTOCOL_TLS_SERVER`, TLS 1.2 minimum, ALPN `http/1.1`, `load_cert_chain` ; « Certificat inutilisable » si le chargement échoue | `serveur/serveur.py:3354-3364` |
| La socket d'**écoute** est enveloppée une fois (`do_handshake_on_connect=False`) ; la négociation a lieu dans `finish_request`, bornée à 10 s (C6-T8) | `serveur/serveur.py:3376-3377`, `2719-2755` |
| `SSLSocket.accept()` relit `self.context`, mais le mutateur `context` écrit `self._sslobj.context`, qui vaut `None` sur une socket d'écoute : **impossible d'échanger le contexte de la socket d'écoute par l'API publique** (source CPython relue sous 3.14.3) | bibliothèque `ssl` |
| Un test **interdit** aujourd'hui toute surcharge de `get_request` | `tests/test_negociation_tls.py:112-114` (`test_get_request_retiree`) |
| `CERTIFICAT_CHARGE` est posé une fois, après la ligne `DEMARRAGE` ; il porte `expire_le`, `adresses` et `empreinte` (16 hex du SHA-256 du DER) | `serveur/serveur.py:360`, `3401-3405`, `1410-1424` |
| `lire_certificat` est **totale et laxiste** : elle ne vérifie ni l'unicité du bloc PEM, ni la fin de l'élément DER. Une chaîne de deux certificats donne `inconnue` ou la date du premier (audit C3-T2a, « Certificat en chaîne ») | `serveur/serveur.py:1694-1740` ; `docs/audits/C3-T2a.md:196-200` |
| Vocabulaire d'échéance et seuils : `ECHEANCES_CERTIFICAT`, `JOURS_CERTIFICAT_A_RENOUVELER = 30`, `JOURS_CERTIFICAT_URGENT = 14` | `serveur/serveur.py:248-255` |
| `veiller_certificat` : lit `CERTIFICAT_CHARGE` **une fois**, décide sous `_verrou_veille`, écrit hors verrou. La garde M5g tient à l'ordre « état lu, puis horloge » | `serveur/serveur.py:1825-1864` ; `docs/audits/C3-T2a.md:32`, `78-90` |
| Fil périodique : la première attente dure déjà 6 h ; deux `try` séparés (entretien, veille). Un test exige des attentes `[123, 123, 123, 123]` | `serveur/serveur.py:1190-1226` ; `tests/test_conservation.py:637-646` |
| Le fil démarre **avant** que `CERTIFICAT_CHARGE` soit posé | `serveur/serveur.py:3398-3403` |
| `/etat` : 16 clés, avec `16` écrit en dur dans les tests | `serveur/serveur.py:222-229` ; `tests/test_serveur.py:1321-1335`, `1502-1520` ; `tests/test_integration.py:935-937` |
| Les phrases d'`EXPLICATIONS_ECHEANCE` demandent une réémission **manuelle** | `serveur/serveur.py:2047-2070` |
| Vocabulaire fermé `EVENEMENTS_TECHNIQUES`, garde « aucun jeton préfixe d'un autre » : `CERTIFICAT_REEMIS` serait refusé, puisque `CERTIFICAT` en est le préfixe | `serveur/serveur.py:163-171` ; `tests/test_serveur.py` (`test_aucun_jeton_n_est_prefixe_d_un_autre`) |
| Écriture atomique avec reprises sur `PermissionError` (Windows) : `ecrire_atomiquement`, `ecrire_atomiquement_patient` | `serveur/serveur.py:962-1013` |
| `.gitignore` couvre `*.pem` ; la CI refuse `\.pem$` dans l'index. Un nom en `.precedent` ou `.neuf` **ne serait couvert par aucun des deux** | `.gitignore:2-4` ; `.github/workflows/tests.yml:140` |
| `maj.py` n'écrit jamais un `.pem`, un `.crt` ni un `.key` (`EXTENSIONS_REFUSEES`) ; ses pièces indispensables sont listées | `serveur/maj.py:257-266` |
| La garde « bibliothèque standard seule » couvre tout `serveur/*.py`, sauf `generer_autorite.py` | `tests/test_serveur.py:1715-1765` (`test_aucun_import_hors_bibliotheque_standard_ajoute`, sautée avant Python 3.10) |
| Les bacs à sable copient les modules voisins par **index** (`MODULES_VOISINS[0]`, `[1]`) | `tests/test_integration.py:39`, `166`, `267` |
| Le paquet n'exige que des pièces listées : un module nouveau qui manque ne fait pas échouer `faire-paquet.sh` | `outils/faire-paquet.sh:139-155` |
| Gabarit d'un certificat d'essai à J±n, signé par l'autorité du bac et portant la clé du bac | `tests/test_veille_certificat.py:115-148` (`poser_certificat`) |
| Mode d'emploi : « Le certificat serveur expire » ne décrit que la réémission manuelle | `docs/Mode_emploi.md:267-297` ; `docs/USER-GUIDE.md:258` et suivantes |

## 4. Périmètre

### Dans le périmètre

**Lot A — `serveur/certificat.py`**, bibliothèque standard seule, sans import de
`serveur` :
1. Lecture stricte d'un PEM à **un seul** bloc de type attendu, et d'un DER
   consommé exactement.
2. Lecture de la clé de l'autorité, en PKCS#8 clair, RSA : `n, e, d` et
   contrôles.
3. Construction d'un TBSCertificate neuf **à partir de l'ancien certificat** :
   version, émetteur, sujet, SubjectPublicKeyInfo et extensions recopiés à
   l'octet ; série, validité et algorithme de signature réécrits.
4. Signature RSASSA-PKCS1-v1_5 / SHA-256, **aveuglée**, puis **vérifiée** avec la
   clé publique lue dans `autorite.crt`, avant d'être rendue.
5. Oracle `ssl` : une poignée de main en mémoire (`MemoryBIO`), qui vérifie le
   certificat neuf contre `autorite.crt` avec la `cle.pem` réelle, et ALPN.

**Lot B — branchement :**
6. `fabriquer_contexte_tls(certificat, cle)` dans `serveur.py`, seule fabrique,
   employée par `demarrer()` et par la réémission.
7. `ServeurBilan.get_request` qui enveloppe chaque connexion acceptée avec
   `self.contexte_tls`, sans négocier ; la socket d'écoute n'est plus
   enveloppée.
8. `reemettre_si_due()`, appelée par le fil périodique dans un **troisième**
   `try`, entre l'entretien et la veille ; premier passage du fil à +5 min.
9. Événement `REEMISSION`, vocabulaires fermés `RESULTATS_REEMISSION` et
   `ETAPES_REEMISSION`, clé `/etat` `certificat_reemission`.
10. Interrupteur `reemission_automatique` (défaut `true`) dans `CONFIG_DEFAUT`.
11. Documents : guides FR et EN, `README.md`, `docs/architecture-serveur.md`,
    `docs/adressage.md` §5 (dire la réémission automatique), fiche C3-T2 de
    `docs/ROADMAP.md`, liste du paquet.

### Hors périmètre

- **Tout changement de SAN, d'adresse ou de clé** (D2). Aucune énumération des
  interfaces du PC.
- **Toute génération de clé ou de nombre premier en Python.** La création de
  l'autorité et de la première clé serveur reste à `generer_autorite.py`, qui
  **n'est pas modifié** (son commentaire de la ligne 62 non plus).
- **Les *Name Constraints* de l'autorité** (point hérité n°2) : versées à C3-T3.
  Les poser impose de recréer l'autorité, donc de la réinstaller sur chaque
  tablette : c'est un geste d'installation, pas de renouvellement. C3-T2b ne
  crée aucune autorité et ne change rien de ce qu'une fuite de sa clé permet.
  Elle ne change pas non plus qui peut lire cette clé (§10). À éprouver dans
  C3-T3 : Chrome Android respecte-t-il des contraintes `iPAddress` dans une
  racine installée par l'utilisateur ?
- **Les droits Windows de `autorite-cle.pem`** (point hérité n°3) : exigence n°1
  de C3-T3. C3-T2b lit cette clé sous SYSTEM, qui la lit déjà. Elle n'écrit
  aucun fichier qui contienne une clé.
- **La lecture des PEM en chaîne par `lire_certificat`** (point hérité n°1) :
  inchangée. La réémission écrit un certificat seul, comme `generer_autorite.py`.
  Son lecteur strict refuse une chaîne (échec `etape=lecture`), et la veille
  continue de dire `inconnue` ou la date du premier certificat.
- **`veiller_certificat`, `echeance_certificat`, `ECHEANCES_CERTIFICAT`** : non
  modifiés. M5g se rejoue malgré tout (§6, étape B9).
- **`serveur/maj.py`** (y compris `PIECES_INDISPENSABLES`), `installer-demarrage.ps1`,
  les tâches planifiées : aucune nouvelle tâche, aucune relance.
- Le bandeau sur la tablette (D4 de C3-T2) ; tout fichier sous `formulaire/`.
- Tout refus de démarrer nouveau (D3).

## 5. Fichiers touchés

| Fichier | Nature | Remarque |
|---|---|---|
| `serveur/certificat.py` | nouveau (lot A) | ~350 l., bibliothèque standard, n'importe pas `serveur` |
| `tests/test_certificat.py` | nouveau (lot A) | Unitaires partout ; relecture par `cryptography` sautée sans elle |
| `serveur/serveur.py` | modifié (lot B) | Constantes, `fabriquer_contexte_tls`, `ServeurBilan.get_request`, `reemettre_si_due`, fil, `demarrer`, `construire_etat`, `rendre_etat_html`, `CONFIG_DEFAUT`, docstring de tête |
| `tests/test_reemission.py` | nouveau (lot B) | Orchestration, gardes, bac à sable |
| `tests/test_negociation_tls.py` | modifié | `test_get_request_retiree` remplacé (§9) |
| `tests/test_serveur.py` | modifié | `16` → `17`, `etat_complet`, rang de la clé |
| `tests/test_integration.py` | modifié | `16` → `17` (l. 935) ; `MODULES_VOISINS` + `serveur/certificat.py`, copie par itération (l. 166, 267) |
| `outils/faire-paquet.sh` | modifié | `serveur/certificat.py` dans la liste obligatoire |
| `tests/test_paquet.py` | modifié | La pièce nouvelle est exigée |
| `docs/Mode_emploi.md`, `docs/USER-GUIDE.md` | modifiés | « Le certificat serveur expire », page d'état, second journal ; le français fait foi |
| `README.md` | modifié | Clé `reemission_automatique` ; mineur de la revue C3-T2a (l. 167) |
| `docs/architecture-serveur.md` | modifié | Section nouvelle, globales, gardes |
| `docs/adressage.md` | modifié | §5, puce C3-T2 : la réémission à l'expiration devient automatique (le renvoi à D2 est déjà en place depuis `4a5474a`) |
| `docs/ROADMAP.md` | modifié | Fiche C3-T2 : la puce C3-T2b pointe ce contrat ; rien n'est coché avant la clôture |

## 6. Plan d'implémentation

**Règles valables pour toutes les étapes.**
- Ne jamais lancer `serveur.py`, `maj.py` ni `generer_autorite.py` depuis le
  dépôt.
- Ne jamais ouvrir les `*.pem`, `autorite.crt` ni `config.json` de la racine.
- Les clés d'essai naissent dans un dossier temporaire, par `cryptography`, ou
  dans un bac (`preparer_sandbox`).
- Sauvegarder les fichiers touchés hors du dépôt avant toute mutation, et
  restaurer par `cp`.
- Aucun `assert` nu, ni dans le code ni dans les tests : levées explicites.

### Lot A — `serveur/certificat.py`

A1. **Squelette et vocabulaire.** Docstring en tête : ce que fait le module, ce
qu'il ne fait jamais (générer une clé, toucher au SAN, écrire un fichier), et
le renvoi à ce contrat.
- Une exception `ReemissionRefusee(etape)` dont `etape` appartient à
  `ETAPES_REEMISSION`. Le tuple vit dans `certificat.py` ; `serveur.py` le
  reprendra après import (étape B2).
- Valeurs : `("module", "lecture", "fichier-change", "horloge", "autorite",
  "cle-autorite", "signature", "verification", "ecriture", "rechargement",
  "inattendue")`.
- Le **message** de l'exception est un texte fixe, jamais une donnée lue.

*Vérification :* la garde stdlib de `tests/test_serveur.py` couvre le fichier
sans retouche.

A2. **Lecteur strict.**
- `der_unique(pem_texte, type_attendu)` exige :
  - exactement une ligne `-----BEGIN <type>-----` et une ligne `-----END
    <type>-----` ;
  - rien d'autre que des espaces hors de ce bloc ;
  - un décodage par `base64.b64decode(…, validate=True)`.
- Puis un décodeur DER qui **refuse** :
  - une longueur indéfinie, non minimale, ou de plus de quatre octets ;
  - un élément qui dépasse son conteneur ;
  - tout octet après l'élément racine ;
  - une étiquette sur plusieurs octets.

Il est **distinct** de `_element_der` de `serveur.py` (voir §7). *Vérification :*
une chaîne de deux certificats lève `ReemissionRefusee("lecture")`, de même
qu'un octet ajouté en fin de DER, une longueur `0x81 0x05` (non minimale) et un
PEM `-----BEGIN RSA PRIVATE KEY-----` lu comme `PRIVATE KEY`.

A3. **Clé de l'autorité.**
- `lire_cle_autorite(chemin)` rend un objet `CleRSA` (`__slots__` `n`, `e`, `d` ;
  `__repr__` = `"CleRSA(<masquée>)"`).
- Structure attendue : PrivateKeyInfo version 0, AlgorithmIdentifier
  `rsaEncryption` (1.2.840.113549.1.1.1) avec NULL, puis RSAPrivateKey version
  0.
- Contrôles : `n == p * q`, `n.bit_length() >= 2048`, `e` impair et
  supérieur à 1.
- Tout écart lève `ReemissionRefusee("cle-autorite")` : bloc
  `ENCRYPTED PRIVATE KEY`, bloc `RSA PRIVATE KEY` (PKCS#1), clé EC, contrôle en
  échec, fichier absent.

*Vérification :* un PKCS#8 RSA de 2 048 bits fabriqué par `cryptography` est lu
(sous `cryptography` seulement), avec `n` et `e` égaux à
`public_numbers()`. Un PKCS#8 EC et un PKCS#1 sont refusés avec l'étape
`cle-autorite`.

A4. **Signature.**
- `_exponentiation_privee(x, d, n)` rend `pow(x, d, n)`. C'est le **seul** point
  où `d` sert, et le point d'injection des tests.
- `signer_pkcs1_sha256(cle, message, n_publique, e_publique, aleatoire=secrets.randbelow)` :
  1. EM = `00 01 FF…FF 00 ‖ DigestInfo(SHA-256) ‖ H(message)`, sur `k` octets.
     Lever si `k < 62`.
  2. Aveuglement : tirer `r` dans [2, n−1] jusqu'à ce que `pow(r, -1, n)`
     réussisse ; `x = m · rᵉ mod n` ; `s = _exponentiation_privee(x, d, n) · r⁻¹ mod n`.
  3. **Vérification avant usage :** `pow(s, e_publique, n_publique) == m`,
     **avec `n_publique` et `e_publique` lus dans `autorite.crt`**, jamais dans
     la clé privée. Sinon lever `ReemissionRefusee("signature")`.
  4. Rendre `s` sur `k` octets.

*Vérification :* sous `cryptography`, l'octet rendu est **égal** à
`cle.sign(message, PKCS1v15(), SHA256())` (la signature est déterministe).
`_exponentiation_privee` ne reçoit jamais `m`. Une faute injectée est refusée.

A5. **Réémission du TBS.**
- `reemettre(der_ancien, der_autorite, cle, maintenant, aleatoire=secrets.randbits)`
  rend le DER du certificat neuf.
- Champs recopiés de l'ancien TBS, **par tranches d'octets** et jamais
  réencodés : `[0] version`, `issuer`, `subject`, `subjectPublicKeyInfo`, et
  l'élément `[3] extensions` entier. Les champs `[1]` et `[2]`, s'ils existent,
  sont recopiés de même.
- Refus `etape=autorite` :
  - `issuer` de l'ancien ≠ `subject` de `autorite.crt`, octet pour octet ;
  - `autorite.crt` illisible.
- Refus `etape=cle-autorite` : `(n, e)` de `autorite.crt` ≠ `(n, e)` de la
  clé.
- Réécrits :
  - série : `aleatoire(159)`, retiré tant qu'il est nul ou égal à l'ancien ;
    INTEGER DER minimal, avec `00` en tête si le bit de poids fort est posé ;
  - algorithme, dans le TBS **et** dans l'enveloppe :
    `sha256WithRSAEncryption` (1.2.840.113549.1.1.11) avec NULL ;
  - validité : `debut = maintenant − JOURS_MARGE_DEBUT` (1 jour, à la seconde)
    et `fin = debut + JOURS_CERTIFICAT_SERVEUR` (825 jours). Chaque date est en
    UTCTime avant 2050 et en GeneralizedTime à partir de 2050 (RFC 5280
    4.1.2.5).
- Signature par A4, puis enveloppe `SEQUENCE { tbs, algo, BIT STRING 00 ‖ s }`.
- Le module expose `en_pem(der)`.

*Vérification :* les tranches recopiées sont égales à l'octet. La série
diffère. Le certificat neuf se relit par le lecteur strict de A2, **et** par
`lire_certificat` de `serveur.py` : même `adresses`, `expire_le == fin`.

A6. **Oracle `ssl`.**
- Signature : `verifier_par_ssl(chemin_certificat, chemin_cle, chemin_autorite, fabrique, der_attendu)`.
- Le contexte serveur vient de `fabrique(chemin_certificat, chemin_cle)`.
  `serveur.py` passera la sienne ; les tests passent une fabrique équivalente.
- Le client est `ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)` :
  - `check_hostname = False`, puis `verify_mode` laissé à `CERT_REQUIRED` ;
  - `load_verify_locations(cafile=chemin_autorite)` ;
  - ALPN `["h2", "http/1.1"]`.
- Poignée de main par quatre `MemoryBIO`, au plus 50 allers-retours, sans socket
  ni fil.
- Exigé :
  - négociation achevée ;
  - `selected_alpn_protocol() == "http/1.1"` côté client ;
  - `getpeercert(binary_form=True) == der_attendu`.
- Toute autre issue lève `ReemissionRefusee("verification")`.

*Vérification :* la fonction accepte le certificat neuf. Elle refuse :
- une `cle.pem` étrangère ;
- une autre autorité ;
- un certificat dont un octet de signature est altéré ;
- une fabrique sans ALPN.

A7. **Mises en échec du lot A**, consignées avant d'ouvrir le lot B, en normal
puis sous `-O`, au premier plan. Chacune doit faire rougir au moins un test
nommé :

| # | Mutation |
|---|---|
| MA1 | Aveuglement retiré : `_exponentiation_privee(m, d, n)` |
| MA2 | Vérification avant usage retirée |
| MA3 | Vérification faite avec le `n, e` de la clé privée au lieu de `autorite.crt` |
| MA4 | Un octet des extensions modifié dans la recopie (le SAN) |
| MA5 | Série de l'ancien reprise |
| MA6 | Lecteur PEM qui accepte une chaîne |
| MA7 | Un octet du préfixe DigestInfo modifié |
| MA8 | Oracle sans comparaison `der_attendu` |
| MA9 | `__repr__` de `CleRSA` rendu par défaut |

### Lot B — branchement dans `serveur.py`

B1. **Fabrique unique.**
- `fabriquer_contexte_tls(certificat, cle)` reprend **à l'identique** les lignes
  `serveur.py:3354-3361` (TLS serveur, TLS 1.2 minimum, ALPN `http/1.1`,
  `load_cert_chain`) et lève comme elles.
- `demarrer()` l'appelle ; les messages « Certificat inutilisable » et le
  `return 1` sont inchangés.

*Vérification :* les tests de refus de démarrage de C3-T2a (`TestDemarrage` :
absent, non apparié) et `test_alpn_annonce_http11` passent sans retouche.

B2. **`get_request` et contexte échangeable.**
- `ServeurBilan.contexte_tls = None` au niveau de la classe.
- `get_request(self)` :
  1. accepte sur `self.socket`, qui est une socket TCP **non enveloppée** ;
  2. relit `self.contexte_tls` **après** `accept()` ;
  3. s'il vaut `None`, ferme la socket acceptée et lève `OSError` : jamais de
     repli en clair (`socketserver` avale une `OSError` de `get_request`) ;
  4. sinon, rend `contexte.wrap_socket(brute, server_side=True,
     do_handshake_on_connect=False)` et l'adresse. Si l'enveloppe lève, la
     socket brute est fermée avant de relever.
- Docstring : renvoi à C6-T8 (aucune négociation sur le fil de
  `serve_forever`) et à ce contrat.
- `demarrer()` remplace `serveur.socket = contexte.wrap_socket(…)`
  (`serveur.py:3374-3377`) par `serveur.contexte_tls = contexte`, **avant**
  `serve_forever()`.
- `finish_request` est inchangé.

*Vérification :* toute la suite `tests.test_negociation_tls` passe, le bac
« connexion muette » compris, avec le test remplacé du §9.

B3. **Vocabulaire et état.** Près des constantes de C3-T2a (`serveur.py:246-273`) :
- `"REEMISSION"` dans `EVENEMENTS_TECHNIQUES` ;
- `RESULTATS_REEMISSION = ("aucune", "reemis", "echec")` ;
- `ECHEANCES_A_REEMETTRE = frozenset({"a-renouveler", "urgent", "expire"})`,
  gardé par une levée de module s'il n'est pas inclus dans
  `ECHEANCES_CERTIFICAT` ;
- `JOURS_HORLOGE_INVRAISEMBLABLE = 365` ;
- `PREMIER_PASSAGE_SECONDES = 300` ;
- deux globales : `REEMISSION = None` (posée par `demarrer`) et
  `RESULTAT_REEMISSION = "aucune"`.

Mettre à jour le compte des globales dans la docstring de tête et dans
`docs/architecture-serveur.md`.

*Vérification :* `test_tous_les_evenements_couverts` et
`test_aucun_jeton_n_est_prefixe_d_un_autre` passent ; le second rougit si l'on
nomme l'événement `CERTIFICAT_REEMIS` (témoin, non commité).

B4. **`reemettre_si_due(maintenant=None)`**, dans une section à bannière
« Réémission du certificat (C3-T2b) ». Elle ne lève jamais : toute exception non
prévue devient `etape=inattendue`. Elle exécute, dans cet ordre :
1. Lire `REEMISSION` et `CERTIFICAT_CHARGE` **une fois chacun**. S'il manque
   l'un ou l'autre, ne rien faire et ne rien écrire.
2. Calculer `echeance_certificat(charge["expire_le"], maintenant)[0]`. S'il
   n'est pas dans `ECHEANCES_A_REEMETTRE`, ne rien faire et ne rien écrire
   (`inconnue` compris). **Aucun appel à `verdict_adresse` ni à
   `adresse_portee`** (D2, point hérité n°5).
3. Si `maintenant > expire_le + JOURS_HORLOGE_INVRAISEMBLABLE jours`, refuser
   avec l'étape `horloge`.
4. `import certificat` **dans la fonction**. Un `ImportError` donne l'étape
   `module`.
5. Lire le PEM sur disque. Si `empreinte_certificat(chemin)` ≠
   `charge["empreinte"]`, refuser avec l'étape `fichier-change` : le fichier a
   été régénéré à la main depuis le démarrage, et on ne l'écrase jamais.
6. Lire `autorite.crt`, puis `autorite-cle.pem`, puis appeler
   `certificat.reemettre(…)`. Ne garder **aucune** référence à la clé au-delà de
   cet appel (`del`).
7. Écrire `<base>.neuf.pem` (ouverture `O_WRONLY|O_CREAT|O_TRUNC`, `fsync`,
   mode recopié de l'ancien par `shutil.copymode`). `<base>` est le chemin du
   certificat sans son extension, et le nom se termine par `.pem` pour rester
   sous `.gitignore` et la garde de CI.
8. `certificat.verifier_par_ssl(neuf, cle, autorite.crt, fabriquer_contexte_tls, der_neuf)`.
9. **Juste avant la bascule**, contrôler de nouveau l'empreinte du fichier en
   place (étape `fichier-change`).
10. Copier l'ancien fichier sur `<base>.precedent.pem` par
    `ecrire_atomiquement_patient`. Puis `os.replace(neuf, certificat)`, avec les
    mêmes reprises sur `PermissionError` (`REPRISES_ECRITURE`). Tout échec à ce
    stade donne l'étape `ecriture`.
11. `REEMISSION["serveur"].contexte_tls = fabriquer_contexte_tls(certificat, cle)`
    (étape `rechargement`). Puis `CERTIFICAT_CHARGE = dict(lire_certificat(certificat),
    empreinte=empreinte_certificat(certificat))`, **réaffecté d'un bloc**, jamais
    muté en place.
12. Écrire `RESULTAT_REEMISSION` et la ligne
    `journaliser_technique("REEMISSION", "resultat=reemis")`, ou
    `"resultat=echec etape=<jeton>"`. Jamais le texte d'une exception, jamais un
    chemin.

Le fichier `.neuf.pem` est supprimé dans un `finally` dès qu'il n'a pas été
renommé.

*Vérification :* les tests d'orchestration du §9, avec des doublures pour
`certificat`.

B5. **Fil.**
- `boucle_purge_periodique` reçoit `premier_delai=None`, qui vaut `attente` s'il
  est absent : le test des attentes `[123]*4` reste vert.
- Un **troisième** `try/except Exception` appelle `reemettre_si_due()`, **après**
  l'entretien et **avant** la veille. La veille du même passage voit ainsi le
  certificat neuf et écrit `CERTIFICAT echeance=valide`.
- `demarrer_purge_periodique()` passe `premier_delai=PREMIER_PASSAGE_SECONDES`.
- Docstring mise à jour : trois `try`, premier passage à +5 min. Elle signale
  l'effet de bord : la veille repasse aussi à +5 min, ce qui raccourcit à 5 min
  un faux `changee` de démarrage, à mesurer sur la VM.

*Vérification :* `TestFil` de C3-T2a et `FilDePurgePeriodique` de
`test_conservation.py` passent sans retouche ; les tests de B5 du §9 passent.

B6. **`demarrer()`.**
- `REEMISSION` est posée **avant** `demarrer_purge_periodique()`, si et seulement
  si `config.get("reemission_automatique") is True`. Elle porte les chemins du
  certificat, de la clé, de `autorite.crt` et de `autorite-cle.pem` (noms fixés
  par deux constantes `NOM_AUTORITE_CERT` et `NOM_AUTORITE_CLE`, jointes à
  `RACINE`), ainsi que `serveur`.
- Ajouter `"reemission_automatique": True` à `CONFIG_DEFAUT`, avec le
  commentaire de retour arrière.
- Rien d'autre ne change dans l'ordre des refus.

*Vérification :* le test d'interrupteur du §9 passe.

B7. **`/etat`.**
- `"certificat_reemission"` entre dans `CLES_ETAT` juste après
  `"certificat_echeance"`, et `construire_etat` lit `RESULTAT_REEMISSION`.
- HTML : ligne « Réémission du certificat », avec le jeton et sa phrase tirée de
  `EXPLICATIONS_REEMISSION`. Cette table est gardée au niveau du module par une
  levée explicite (`set(...) == set(RESULTATS_REEMISSION)`).
- Récrire les phrases `a-renouveler`, `urgent` et `expire` d'`EXPLICATIONS_ECHEANCE` :
  - la réémission est **automatique** ;
  - si le jeton dure plus d'une journée, lire « Réémission du certificat » et
    envoyer `technique.log`.
- Passer de `16` à `17` dans les trois tests, et renommer
  `test_seize_cles_horodatage_inclus`.

*Vérification :* les suites `/etat` passent avec 17 clés. Les tests
anti-adresse passent **sans tolérance nouvelle**.

B8. **Paquet, bacs, documents.**
- `serveur/certificat.py` entre dans la liste obligatoire de
  `faire-paquet.sh`, avec la phrase « Depuis C3-T2b… ».
- `MODULES_VOISINS` gagne le module, et les deux copies itèrent sur le tuple.
- Guides (FR, puis EN) :
  - « Le certificat serveur expire » : réémission automatique à J-30, ligne
    `REEMISSION` et ses étapes, fichier `certificat.precedent.pem`, interrupteur,
    réémission manuelle **à défaut** ;
  - la phrase « La page d'état ne rend compte que du certificat chargé au
    dernier démarrage » devient « … du certificat **servi** » ;
  - « La page d'état » et « Le second journal ».
- `README.md` : la clé nouvelle, et « certificate expiry and renewal status »
  dans la ligne `page_etat`.
- `adressage.md` §5 : la puce C3-T2 renvoie déjà à D2 (`4a5474a`) ; y dire
  que la réémission à l'approche de l'expiration est désormais automatique.
- `ROADMAP.md` : la puce C3-T2b pointe ce contrat.

*Vérification :* `tests.test_conservation` (qui lit les deux guides) et
`tests.test_paquet` sont verts.

B9. **Mises en échec du lot B**, en normal puis sous `-O`, au premier plan,
chacune avec un témoin. **Rejouer M5g de C3-T2a** (`with _verrou_veille:`
devient `if True:`) : elle doit rester rouge, puisque le fil change d'ordre et
`CERTIFICAT_CHARGE` est désormais réaffecté en service.

| # | Mutation |
|---|---|
| MB1 | Bascule sans `verifier_par_ssl` |
| MB2 | Second contrôle d'empreinte (étape 9 de B4) retiré |
| MB3 | Mémoire échangée avant `os.replace` |
| MB4 | `get_request` rend la socket brute quand `contexte_tls` vaut `None` |
| MB5 | `get_request` avec `do_handshake_on_connect=True` |
| MB6 | Fabrique sans ALPN |
| MB7 | Déclenchement aussi sur `adresse changée` |
| MB8 | `try` de la réémission fusionné avec celui de la veille |
| MB9 | `str(erreur)` ajouté au détail d'échec |
| MB10 | Interrupteur ignoré |
| MB11 | `CERTIFICAT_CHARGE` muté en place au lieu d'être réaffecté |
| MB12 | `import certificat` remonté au niveau du module |

Consigner le tout dans `docs/audits/C3-T2b-mises-en-echec.md`.

## 7. Décisions de conception

### Tranchées par ce contrat (E1 à E6, à confirmer à la relecture)

- **E1 — Le serveur lit lui-même `autorite-cle.pem`, au moment de signer.**
  - D1 = (a) place la signature sur le PC, et l'esquisse écarte toute tâche
    planifiée nouvelle.
  - Un sous-processus lancé par le serveur aurait le même compte (SYSTEM), donc
    la même exposition, avec un `pythonw` de plus à localiser.
  - Héberger la réémission dans `maj.py` la lierait à un client **désactivé**
    sans adresse de publication (D-M3).
  - Déplacer la clé (DPAPI) relève de l'installation (C3-T3).
  - Le serveur, sous SYSTEM, peut **déjà** lire ce fichier : ce qui s'ajoute,
    c'est la présence de la clé en mémoire pendant ~1 s à chaque tentative : une
    fois tous les 27 mois en fonctionnement normal, **jusqu'à quatre fois par
    jour pendant toute la fenêtre de 30 jours si la réémission échoue de façon
    durable** (§10).
- **E2 — Rechargement à chaud par `get_request`, sans relance.**
  - L'API publique interdit d'échanger le contexte de la socket d'écoute (§3).
    Recharger le même `SSLContext` par un second `load_cert_chain` modifierait un
    `SSL_CTX` partagé pendant que le fil d'acceptation crée des connexions :
    écarté.
  - Un nouvel objet contexte, affecté d'un bloc, est atomique pour les lecteurs
    Python. Les connexions déjà acceptées gardent leur objet SSL, donc l'ancien
    certificat, encore valide.
  - La relance par `PiloteTachePlanifiee` (`maj.py:1444`) est **écartée** :
    - ce serait le serveur qui se tue lui-même, éventuellement en consultation,
      et `TerminateProcess` saute le `finally` (`CLAUDE.md`, pièges) ;
    - après l'oracle, le rechargement n'a plus de cause d'échec connue ;
    - le fichier neuf est sur disque, donc **le prochain démarrage est le
      repli**.
- **E3 — Cadence et trace des échecs.**
  - Une tentative par passage du fil, au plus quatre par jour, et une à +5 min
    de chaque démarrage. Une ligne par tentative ratée : en état anormal, quatre
    lignes par jour suffisent à rester visibles sans noyer le journal.
  - Pas de compteur d'essais : une erreur passagère (antivirus qui tient le
    fichier) se rattrape seule ; une erreur durable reste visible jusqu'à
    `urgent` (J-14, C3-T2a), puis `expire`.
  - `/etat` porte un jeton à part (`certificat_reemission`), parce que les
    30 dernières lignes de `technique.log` sont vite couvertes par les `REPONSE`.
- **E4 — Dates.**
  - Le début, reculé d'un jour, tolère une tablette ou un PC en retard de
    quelques heures. `generer_autorite.py` recule de 5 min, ce qui suffit à
    l'installation, en présence de l'installateur, mais pas sans lui.
  - La durée totale est de 825 jours exactement, comme la constante
    `JOURS_SERVEUR` de `generer_autorite.py`. Un test lit cette constante par
    l'AST, puisqu'on ne peut pas importer le module sans `cryptography`.
  - `JOURS_HORLOGE_INVRAISEMBLABLE` évite qu'une horloge partie très loin en
    avant réémette un certificat « pas encore valide » pour la tablette. Le
    risque résiduel est au §12.
- **E5 — Série** : 159 bits, comme `random_serial_number()`. L'unicité de la
  paire (émetteur, série) est exigée par Firefox
  (`SEC_ERROR_REUSED_ISSUER_AND_SERIAL`) et par RFC 5280.
- **E6 — Formats de clé.**
  - La « réutilisation de `cle.pem` » de D1 se fait **sans la lire** : on
    recopie la SubjectPublicKeyInfo du certificat en place, et seul OpenSSL ouvre
    `cle.pem`, comme au démarrage.
  - Le point hérité n°6 se réduit donc à **une** lecture de clé privée en Python
    (`autorite-cle.pem`), et non deux.
  - Seul le format qu'écrit `generer_autorite.py` est accepté : RSA, PKCS#8, non
    chiffré.

### Tranchées par la mesure, sans appel

- **Un lecteur DER strict, distinct de `_element_der`.** `lire_certificat` doit
  être totale (afficher `inconnue`) ; la réémission doit refuser tout ce qui
  n'est pas exact, une chaîne en tête (point hérité n°1). Mêler les deux
  sémantiques toucherait du code de C4-T3 et C3-T2a gardé par 45 tests. La
  duplication, ~40 lignes, est assumée et nommée dans les deux docstrings.
- **Copie par tranches d'octets, jamais un réencodage.** D2 tient alors par
  construction, et les extensions inconnues du code passent intactes.
- **Vérification de la signature avec la clé publique de `autorite.crt`**, et non
  celle du fichier privé : la même opération attrape une faute de calcul **et**
  une clé qui n'est pas celle de l'autorité installée sur la tablette.
- **Pas de CRT.** L'exponentiation est directe (0,23 s mesurée) : un seul chemin
  de calcul, et pas de cible pour l'attaque de Bellcore. La vérification avant
  usage la couvrirait de toute façon.
- **Oracle en mémoire (`MemoryBIO`) plutôt qu'en boucle locale TCP** : ni port,
  ni fil, ni `ResourceWarning` (la CI joue `-W error::ResourceWarning`).
  `check_hostname = False` est voulu : la couverture des noms est garantie par la
  recopie à l'octet des extensions, qui sont celles servies aujourd'hui.
- **Disque d'abord, mémoire ensuite.** Un échec entre les deux laisse un fichier
  vérifié qu'un redémarrage charge. L'ordre inverse servirait un certificat
  absent du disque.
- **Ne jamais écraser une régénération manuelle** : l'empreinte est contrôlée
  deux fois, en entrée et juste avant `os.replace`. Sinon, un `generer_autorite.py`
  lancé pour une nouvelle adresse sans relance du serveur serait **annulé** par
  la réémission, qui reprendrait l'ancien SAN.
- **Import paresseux de `certificat`** : un module absent ou cassé coûte la
  réémission (`etape=module`), jamais le démarrage du cabinet.
- **Vocabulaire séparé de l'échéance.** L'esquisse proposait d'« enrichir
  l'échéance de `reemis` et `echec` ». C'est écarté : l'échéance est une fonction
  de la date seule, sa table d'explications est gardée à l'égalité, et un même
  instant peut être `a-renouveler` **et** `echec`.
- **Interrupteur `reemission_automatique`**, actif seulement à `true`, comme
  `page_etat` : retour arrière sans toucher au code.

### Laissés à l'implémenteur

- La découpe interne de `certificat.py` en fonctions privées, et leurs noms,
  hors des noms publics cités ci-dessus.
- La formulation des phrases d'explication et des guides, à sens égal, sans
  adresse ni chemin.
- La forme interne de `REEMISSION` (dictionnaire ou petit objet figé).

## 8. Critères d'acceptation

**Le critère de la feuille de route**
- [ ] **Un certificat à 7 jours de l'expiration est renouvelé sans
      intervention.** En bac à sable, avec un certificat J+7 posé par
      `poser_certificat` et `PREMIER_PASSAGE_SECONDES` réécrit à 1 par ancre
      unique, sans aucune requête ni signal :
      - une ligne `REEMISSION resultat=reemis` apparaît, puis une ligne
        `CERTIFICAT echeance=valide` ;
      - une connexion **nouvelle** reçoit un certificat dont le DER est celui du
        fichier sur disque, vérifié contre `autorite.crt` du bac, avec ALPN
        `http/1.1` ;
      - `/etat` rend `certificat_reemission == "reemis"` et
        `certificat_echeance == "valide"`.

      `python3 -m unittest tests.test_reemission.TestBacASable -v` (CI juge ; sauté sans `cryptography`)

**Sans coupure et sans régression**
- [ ] **Sans coupure** : une connexion TLS négociée **avant** la bascule et
      interrogée **après** reçoit sa réponse `/sante`, et `/sante` répond tout au
      long. Même commande.
- [ ] **Certificat neuf conforme**, relu par `cryptography` :
      - SAN, émetteur, sujet et clé publique égaux à ceux de l'ancien ;
      - extensions égales à l'octet ;
      - série différente ;
      - `not_valid_after − not_valid_before == 825 jours` ;
      - signature vérifiée par la clé publique de l'autorité.

      `python3 -m unittest tests.test_certificat.TestRelecture -v`
- [ ] Un certificat à J+31 n'est pas touché. Après le premier passage du fil :
      aucune ligne `REEMISSION`, octets du fichier inchangés, aucun
      `*.precedent.pem`. `python3 -m unittest tests.test_reemission.TestBacASable -v`
- [ ] `certificat.precedent.pem` est égal, octet pour octet, à l'ancien
      certificat. Aucun `*.neuf.pem` ne reste après réussite ni après échec. Aucun
      fichier écrit par la réémission ne contient `PRIVATE KEY`.

**Contre-mesures cryptographiques (lot A)**
- [ ] La signature est égale à celle de `cryptography` pour la même clé et le
      même message (2 048 et 4 096 bits).
      `python3 -m unittest tests.test_certificat.TestSignature -v`
- [ ] `_exponentiation_privee` reçoit `m·rᵉ mod n` pour un `r` injecté, et
      jamais `m`. Une faute injectée (`+1`) lève `ReemissionRefusee("signature")`
      et rien n'est rendu. Même commande, sur toutes les plateformes (aucune
      dépendance).
- [ ] Refus du lecteur, chacun avec son étape :

      | Entrée | Étape |
      |---|---|
      | Chaîne de deux certificats, octet après le DER, longueur non minimale | `lecture` |
      | PKCS#1, PKCS#8 chiffré, clé EC, clé de moins de 2 048 bits | `cle-autorite` |
      | Clé d'une autre autorité | `cle-autorite` |
      | Émetteur différent de l'autorité | `autorite` |

      `python3 -m unittest tests.test_certificat.TestRefus -v`
- [ ] `repr(cle)` et `str(cle)` ne contiennent aucun chiffre de `d`, de `p`, ni
      de `q`.

**Orchestration (lot B)**
- [ ] `verifier_par_ssl` qui lève : fichier sur disque inchangé,
      `contexte_tls` inchangé, `CERTIFICAT_CHARGE` inchangé, ligne
      `REEMISSION resultat=echec etape=verification`.
      `python3 -m unittest tests.test_reemission.TestOrchestration -v`
- [ ] Fichier remplacé sur disque entre le démarrage et le passage (empreinte
      différente) : rien n'est écrit ni échangé, et la ligne porte
      `etape=fichier-change`. Même chose si le remplacement survient **entre**
      l'oracle et la bascule (doublure de `verifier_par_ssl` qui réécrit le
      fichier).
- [ ] Échéance `valide` et adresse `changee` : aucune tentative. Échéance
      `a-renouveler` et adresse `changee` : tentative avec un SAN inchangé.
      `ast` de `reemettre_si_due` : aucun appel à `verdict_adresse` ni à
      `adresse_portee`.
- [ ] Chaque détail écrit correspond à
      `^resultat=(reemis|echec etape=(module|lecture|fichier-change|horloge|autorite|cle-autorite|signature|verification|ecriture|rechargement|inattendue))$`.
      Le motif est **dérivé** de `RESULTATS_REEMISSION` et de
      `certificat.ETAPES_REEMISSION`. Une exception dont le texte porte un chemin
      et une adresse n'en laisse rien passer (`chercher_adresse`).
- [ ] `"reemission_automatique": false` : `REEMISSION` reste `None` et aucun
      passage n'ouvre `autorite-cle.pem` (doublure d'`open` qui le compte).
- [ ] `certificat.py` absent du bac : le serveur démarre, `/sante` répond, la
      ligne porte `etape=module`.
- [ ] `get_request` :
      - rend une `SSLSocket` non négociée (`do_handshake_on_connect=False`,
        `server_side=True`), enveloppée avec le contexte lu **après** `accept()` ;
      - avec `contexte_tls = None`, ferme la socket acceptée et lève `OSError`.

      `python3 -m unittest tests.test_negociation_tls -v` (bac « connexion muette » compris)
- [ ] Fil : trois `try` indépendants, dans l'ordre entretien, réémission, veille.
      Premier délai : `PREMIER_PASSAGE_SECONDES`, puis `PURGE_PERIODIQUE_SECONDES`.
      `test_la_boucle_purge_a_chaque_tour_et_s_arrete_sur_l_evenement` est
      inchangé et vert. `python3 -m unittest tests.test_reemission.TestFil tests.test_veille_certificat.TestFil tests.test_conservation -v`

**Gardes du dépôt**
- [ ] `/etat` en JSON a 17 clés, `list(etat) == list(serveur.CLES_ETAT)`,
      `certificat_reemission ∈ RESULTATS_REEMISSION`, et le HTML porte
      « Réémission du certificat ».
      `python3 -m unittest tests.test_serveur tests.test_integration -k etat -v`
- [ ] Le serveur n'importe que la bibliothèque standard, `certificat.py`
      compris, et aucun import de `certificat` n'existe au niveau du module de
      `serveur.py`. `python3 -m unittest tests.test_serveur -k bibliotheque_standard -k stdlib -v` (sous 3.10 ou plus) et le test d'`ast` de B9 (MB12)
- [ ] `/sante` reste la seule route non authentifiée, et aucune route n'est
      ajoutée :
      `python3 -m unittest tests.test_integration -k test_seule_sante_sans_authentification -k test_gardes_ast_de_do_post_do_get_do_head -v`
- [ ] Aucun `assert` nu ajouté :
      `git diff main -- serveur/ tests/ | grep -E '^\+\s*assert '` ne rend rien.
- [ ] `JOURS_CERTIFICAT_SERVEUR` de `certificat.py` est égal à `JOURS_SERVEUR`,
      lu dans `generer_autorite.py` par `ast` et non transcrit. Le test rougit si
      l'un des deux change seul.
- [ ] Le paquet contient `serveur/certificat.py`, et `faire-paquet.sh` échoue
      s'il manque. `python3 -m unittest tests.test_paquet -v`
- [ ] Chaque mutation MA1-MA9, MB1-MB12 et M5g est consignée rouge puis
      restaurée, en normal **et** sous `python3 -O`, avec témoin, dans
      `docs/audits/C3-T2b-mises-en-echec.md`.
- [ ] Suites complètes vertes : en local (Python en arrière-plan, sortie dans un
      fichier ; `npm test`), et en CI sur Linux, Windows et macOS, Python 3.9 et
      3.13 (`env -u GITHUB_TOKEN gh workflow run tests.yml --ref <branche>`).
- [ ] `grep -n "réémission automatique\|precedent.pem\|reemission_automatique" docs/Mode_emploi.md docs/USER-GUIDE.md README.md`
      trouve chacun des trois termes dans les guides. Le terme
      `reemission_automatique` figure aussi dans `README.md`.

## 9. Tests à écrire

| Test | Fichier | Ce qu'il doit échouer à faire passer aujourd'hui |
|---|---|---|
| `TestLecteur` : PEM unique, chaîne, DER à reste, longueurs non minimales ou indéfinies, étiquette longue | `tests/test_certificat.py` | `certificat.py` n'existe pas |
| `TestCle` : PKCS#8 RSA lu, `n`, `e` égaux à `cryptography` ; PKCS#1, chiffré, EC, < 2 048 refusés ; `repr` masqué | idem | idem |
| `TestSignature` : égalité octet à octet avec `cryptography` (2 048, 4 096) ; aveuglement observé par `_exponentiation_privee` doublée et `r` injecté ; faute refusée ; `k < 62` refusé | idem | idem |
| `TestReemission` : tranches recopiées à l'octet ; série neuve, non nulle, différente (aléa injecté qui rend d'abord l'ancienne) ; dates UTCTime et GeneralizedTime autour de 2050 (horloge injectée) ; durée 825 j ; émetteur étranger refusé | idem | idem |
| `TestRelecture` : `cryptography` relit le neuf (SAN, clé, émetteur, signature) ; `serveur.lire_certificat` aussi | idem | idem |
| `TestOracle` : accepte le neuf ; refuse clé étrangère, autre autorité, signature altérée, fabrique sans ALPN, DER attendu différent | idem | idem |
| `TestDuree` : `JOURS_CERTIFICAT_SERVEUR` égal à `JOURS_SERVEUR` lu par `ast` dans `generer_autorite.py` | idem | idem |
| `TestOrchestration` : déclencheurs (valide / a-renouveler / urgent / expire / inconnue), indépendance de l'adresse, `fichier-change` en entrée et avant bascule, `horloge`, `module`, oracle en échec, `ecriture` (doublure de `os.replace` qui lève), ordre disque puis mémoire, `.neuf.pem` effacé, détail fermé et sans adresse, `CERTIFICAT_CHARGE` réaffecté | `tests/test_reemission.py` | `reemettre_si_due` n'existe pas |
| `TestGetRequest` : socket d'écoute doublée, contexte doublé qui enregistre ses arguments ; contexte lu après `accept` ; `None` → fermeture et `OSError` ; `ast` : aucun `do_handshake` dans `get_request` | `tests/test_negociation_tls.py` (remplace `test_get_request_retiree`) | `get_request` n'existe pas, et le test actuel en interdit l'existence |
| `TestFil` : trois `try` indépendants, ordre, `premier_delai` | `tests/test_reemission.py` | la boucle n'appelle pas la réémission |
| `TestInterrupteur` : défaut actif ; `false`, `"true"`, `1` → inactif | idem | la clé n'existe pas |
| `TestBacASable` : J+7 renouvelé, J+31 intact, connexion d'avant la bascule servie, `/etat`, `.precedent.pem`, rien en `.neuf.pem`, module absent → démarrage et `etape=module` | idem | aucune réémission |
| 17 clés, rang de `certificat_reemission`, `EXPLICATIONS_REEMISSION` gardée par l'`ast` comme les tables de C3-T2a | `tests/test_serveur.py`, `tests/test_integration.py` | 16 clés aujourd'hui |
| `serveur/certificat.py` obligatoire dans le paquet | `tests/test_paquet.py` | la pièce n'est pas exigée |

## 10. Points de sécurité à l'attention de l'auditeur

- **Clé de l'autorité lue en Python (nouveau, cœur de la tâche).**
  - Une seule fonction l'ouvre (`certificat.lire_cle_autorite`), seulement si la
    réémission est due **et** activée. Due = une fois tous les 27 mois en
    fonctionnement normal, mais **à chaque passage du fil (jusqu'à quatre fois
    par jour) pendant toute la fenêtre de 30 jours si la réémission échoue de
    façon durable**.
  - Aucune copie de la clé n'est écrite, aucune n'est journalisée.
  - `repr` est masqué, la référence est supprimée après la signature.
  - **Résiduel déclaré :** Python ne peut pas effacer un `int`. Les chiffres
    restent dans le tas jusqu'à réutilisation de la mémoire, et un vidage
    mémoire de `pythonw.exe` (rapport d'erreur Windows) pris dans cet intervalle
    les contiendrait. À peser contre le fait que le même compte SYSTEM lit déjà
    le fichier.
- **`cle.pem` n'est jamais lue en Python** : seul `load_cert_chain` l'ouvre,
  comme au démarrage. À vérifier dans le diff (`grep -n "cle_privee\|cle.pem"`).
- **Fautes et canal temporel** :
  - aveuglement (MA1) ;
  - vérification avec la clé publique de `autorite.crt` avant tout usage (MA2,
    MA3) ;
  - `pow` n'est pas à temps constant : quelques signatures en plusieurs années,
    à base aveuglée.
- **D2 par construction** : extensions, sujet, émetteur et clé publique
  recopiés à l'octet (MA4). Une réémission ne peut ni ajouter ni retirer une
  adresse.
- **Oracle avant bascule** (MB1) : chaîne vérifiée par OpenSSL contre
  `autorite.crt`, appariement à `cle.pem`, ALPN, DER présenté égal au DER
  écrit. Limite : c'est le vérificateur d'OpenSSL, pas celui de Chrome. La CI
  relit par `cryptography`, et la VM (C3-T3a) par un vrai navigateur.
- **Écriture de fichiers à la racine du cabinet** :
  - `.neuf.pem` et `.precedent.pem` : certificats publics seulement, couverts
    par `*.pem` (`.gitignore`) et par la garde de CI ;
  - jamais sous `formulaire/`, toujours à côté du certificat configuré ;
  - aucune régénération manuelle n'est écrasée (MB2).
- **TLS jamais en clair** : `get_request` sans contexte ferme et lève (MB4) ;
  aucune négociation sur le fil d'acceptation (MB5, garde de C6-T8 conservée
  sous une forme nouvelle) ; TLS 1.2 et ALPN viennent de la fabrique unique
  (MB6).
- **Journal qui circule** : `REEMISSION` ne porte que des jetons fermés, ni
  chemin, ni adresse, ni texte d'exception (MB9). `/etat` gagne un jeton fermé.
- **Horloge du PC** : une horloge en avance réémettrait un certificat « pas
  encore valide » pour la tablette, et l'oracle ne le voit pas (OpenSSL lit la
  même horloge). Bornée par `JOURS_HORLOGE_INVRAISEMBLABLE`, par le début reculé
  d'un jour, et, **depuis l'audit**, réparée seule : un certificat servi dont le
  début est postérieur à l'heure du PC (`valide_depuis` de `CERTIFICAT_CHARGE`)
  est réémis une fois l'heure corrigée. Une horloge antérieure au début de
  l'autorité est refusée (`etape=horloge`). Le résiduel est au §12.
- **Disponibilité** :
  - import paresseux (MB12) ;
  - troisième `try` séparé (MB8) ;
  - `reemettre_si_due` totale ;
  - `pow` tient le GIL ~0,2 à 1 s par tentative (une fois tous les 27 mois en
    fonctionnement normal, jusqu'à quatre fois par jour en cas d'échec durable) :
    les requêtes en cours attendent d'autant, sans erreur.
- **Concurrence** : `CERTIFICAT_CHARGE` et `contexte_tls` sont réaffectés d'un
  bloc, lus une fois par leurs lecteurs (MB11). La réémission ne vit que dans le
  fil périodique, sans réentrance. M5g est rejouée.
- **Hérités, hors périmètre, versés à C3-T3** :
  - *Name Constraints* absentes de l'autorité (`generer_autorite.py:102-110`) ;
  - droits Windows de `autorite-cle.pem` (`generer_autorite.py:71`).

  C3-T2b n'aggrave ni l'un ni l'autre au-delà du résiduel mémoire ci-dessus.
- **`/sante`** reste la seule route non authentifiée ; aucune route n'est
  ajoutée.

## 11. Retour arrière

**Avant C1-T4b (janvier 2027 au plus tôt) : rien à défaire au cabinet.** Il
tourne sur `d43350a`, sans cette tâche. Un correctif d'urgence part de
`maintenance-cabinet-01`, jamais de `main`. Le certificat du pilote n'entre pas
dans la fenêtre de réémission avant fin octobre 2028.

Après C1-T4b, en consultation, en moins de cinq minutes, dans une séance ouverte
par la praticienne, en PowerShell administrateur dans le dossier de
l'application :

1. **La réémission inquiète, ou échoue en boucle** : mettre
   `"reemission_automatique": false` dans `config.json`, puis
   `Stop-ScheduledTask -TaskName BilanPosturo ; Start-ScheduledTask -TaskName BilanPosturo`.
   Plus aucune lecture de la clé de l'autorité. Le certificat en place reste
   servi, et la veille de C3-T2a continue d'alerter.
2. **La tablette refuse le certificat réémis** (cas que l'oracle doit exclure) :
   `Copy-Item certificat.precedent.pem certificat.pem -Force`, puis appliquer le
   geste 1 (interrupteur à `false`, relance). L'ancien certificat est valable
   encore au moins le temps qui le séparait de son expiration (jusqu'à 30 jours,
   moins s'il a été réémis tard). Réémettre à la main dans une séance suivante
   (`generer_autorite.py`).
3. **Le serveur ne démarre plus** : recopier `serveur/serveur.py` du paquet
   précédent conservé (et supprimer `serveur/certificat.py`, sans effet sur le
   démarrage), relancer la tâche, vérifier `/sante`. Les bilans en file sur la
   tablette partent seuls au retour du serveur.

Aucune donnée patient n'est touchée. Les seuls fichiers écrits sont le
certificat, sa copie `.precedent.pem` et des lignes de `technique.log`.

## 12. Risques

| Risque | Probabilité | Conséquence | Parade |
|---|---|---|---|
| Horloge du PC en avance, à **n'importe quel moment** des 27 mois où « maintenant » tombe entre `expire_le − 30 j` et `expire_le + 365 j` : certificat neuf « pas encore valide » pour la tablette (constat moyen de l'audit) | Faible (PC synchronisé par Windows ; W32Time borne les corrections) | **Refus du certificat par la tablette** (pas un simple avertissement) pendant toute la durée du saut, moins un jour | Début reculé d'un jour ; refus au-delà de 365 jours ; **second déclencheur : un certificat servi qui ne commence pas encore à l'heure du PC est réémis seul une fois l'heure corrigée** ; refus d'une horloge antérieure à l'autorité ; retour arrière n°2 ; décrit dans le guide |
| Bug du code de réémission découvert seulement en 2028, au premier renouvellement réel | Moyenne (chemin exercé une fois tous les 27 mois) | Échec visible, réémission manuelle | Tests en bac sur trois OS, J+7 et J+31 ; l'échec ne casse rien (disque intact, `etape=` nommée) ; la veille alerte à J-14 |
| Un test qui ne mord pas (aveuglement invisible en sortie, signature déterministe) | Élevée sans précaution | Contre-mesure fictive | Point d'injection `_exponentiation_privee` ; mutations MA1-MA9 sous `-O`, avec témoin |
| `get_request` réintroduit une négociation sur le fil d'acceptation (régression de C6-T8) | Faible | Un client muet fige `/sante` et les dépôts | Test remplacé, garde `ast`, bac « connexion muette » inchangé, MB5 |
| Antivirus qui tient `certificat.pem` au moment de `os.replace` | Moyenne sous Windows | Échec `ecriture`, repris six heures plus tard | Reprises `REPRISES_ECRITURE` ; rien n'est basculé tant que le disque n'a pas changé |
| La régénération manuelle et l'automatique se croisent | Faible | Ancien SAN restauré : tablette refusée | Double contrôle d'empreinte (MB2) |
| Tests en bac sautés sur le Mac (3.9.6 sans `cryptography`) | Certaine | Démarrage et relecture non éprouvés localement | Python 3.14 du Mac avec `cryptography`, puis la CI 3.9 et 3.13 qui juge ; ne pas déclarer vert sur le seul 3.9.6 |
| Le résiduel mémoire de la clé d'autorité est jugé inacceptable à l'audit | Faible | Réouverture de E1 | Retour aux options (c) ou (d) de D1, à trancher par Baptiste ; le lot A reste utile pour une réémission en séance |
| La fiche du prospect mord sur le vocabulaire des guides | Faible | Garde de confidentialité rouge | `tests.test_confidentialite_prospect` avant chaque commit, sans `| tail` |
