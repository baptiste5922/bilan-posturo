# Audit C3-T2a — Veille du certificat : échéance et adresse, visibles à distance

**Date :** 2026-12-04  **Périmètre audité :** `git diff a2719ba..1d944cc`, branche
`c3-t2a-veille-certificat` (`65cbc24`, `c212c6b`, `0f6cf15`, `46c4747`, `a926756`,
`1d944cc`) : `serveur/serveur.py`, `tests/test_veille_certificat.py`,
`tests/test_serveur.py`, `tests/test_integration.py`, `docs/Mode_emploi.md`,
`docs/USER-GUIDE.md`, `docs/adressage.md`, `docs/architecture-serveur.md`,
`docs/ROADMAP.md`, `docs/audits/C3-T2a-mises-en-echec.md`. Lus dans leur contexte :
`lire_certificat` et le parseur DER, `adresse_portee`, `verdict_adresse`,
`journaliser_technique`, `entretenir_journaux`, `construire_etat`,
`rendre_etat_html`, `demarrer()`, `installer-demarrage.ps1`, `demarrer-serveur.bat`.
Contrat : `docs/contrats/C3-T2.md`, partie C3-T2a.
**Verdict :** CONFORME

Aucun fichier sous `formulaire/`, ni `serveur/maj.py`, ni
`serveur/generer_autorite.py`, ni `installer-demarrage.ps1` n'est touché par la
plage (`git diff --stat` vide sur ces chemins).

## Mises en échec rejouées par l'auditeur

Clone jetable `git clone --no-local` dans le dossier de session, `origin` retiré
(`git remote -v` : 0 ligne), extrait sur `1d944cc`. Harnais hors dépôt : l'ancien
texte doit figurer exactement une fois, `git checkout -- .` avant et après chaque
mutation, code de retour lu sur la commande seule. Commande :
`python3 -m unittest tests.test_veille_certificat`, puis la même sous `python3 -O`,
**au premier plan**. Python 3.14.3 avec `cryptography` : les 45 tests sont joués,
aucun n'est sauté. `git status --short` du clone vide à la fin.

| Mutation | Effet | Normal / `-O` |
|---|---|---|
| Témoin sain (avant) | 45 tests OK | 0 / 0 |
| M5g : `with _verrou_veille:` devient `if True:` | `test_des_appels_simultanes_ne_doublent_pas_la_premiere_ligne` rouge | 1 / 1 |
| M7 : `etat_certificat` rend la première adresse du certificat | 41 échecs (`TestDetail`, bac à sable, `/etat`) | 1 / 1 |
| M9c : un certificat expiré fait `return 1` | `test_expire_demarre`, `test_etat_porte_l_echeance_du_certificat_charge` rouges | 1 / 1 |
| A1 : ordre d'avant `a926756` (horloge lue avant l'état), verrou intact | 45 OK : l'inversion est neutre pour le comportement | 0 / 0 |
| A2 : ordre d'avant `a926756` **et** verrou retiré | 45 OK : **survivante** (voir Observation 1) | 0 / 0 |
| A3 : l'empreinte ajoutée à la ligne écrite par la veille | 3 rouges (forme exacte de la ligne écrite) | 1 / 1 |
| A4 : la veille lève dès qu'une date est chargée | 17 rouges, dont les démarrages en bac | 1 / 1 |
| A6 : l'avertissement console suivi des adresses du certificat | 45 OK : **survivante** (voir Observation 2) | 0 / 0 |

Suites liées sur le clone, au premier plan, sous `-O` :
`tests.test_veille_certificat tests.test_serveur tests.test_integration
tests.test_conservation tests.test_requetes_malformees` : 381 tests, code 0. Cela
couvre `test_seule_sante_sans_authentification` et les gardes AST de
`do_GET`, `do_POST` et `do_HEAD`.

Fonction totale, éprouvée hors des tests de l'implémenteur : `lire_certificat` puis
`veiller_certificat` et `avertissement_certificat`, sur des certificats fabriqués
dans le dossier de session (chaîne de deux certificats dans un même PEM, expiration
en 9999, certificat sans `subjectAltName`, expiration en 1950, `subjectAltName`
portant un réseau de 8 octets). Aucune levée, normal et `-O`. Les cas illisibles
rendent `echeance=inconnue jours=inconnu adresse=indetermine`.

## Constats

### Faible — « Regarder si la tablette a des bilans en attente » est souvent impossible à ce moment-là
**Où :** `docs/Mode_emploi.md:250` (et son miroir `docs/USER-GUIDE.md:242`), section
« L'adresse du PC a changé », étape 3.
**Scénario :** la box est remplacée et le PC change d'adresse. La veille de la
journée précédente a laissé un bilan dans la file IndexedDB de l'origine
`https://192.168.1.13:8000`, page fermée le soir. Le support prend la voie « à
défaut ». La consigne demande de « regarder si la tablette a des bilans en
attente » avant de changer le favori. Mais le formulaire ne se charge plus depuis
l'ancienne adresse : aucun service worker, ce que la même section et
`docs/adressage.md` §6 disent. Le bandeau « N bilans en attente » ne peut donc pas
s'afficher, sauf si l'onglet est resté ouvert. Ouvert depuis le nouveau favori, le
formulaire montre une file vide, puisque c'est une autre origine. On conclut « rien
en attente » et l'on change d'adresse. Le bilan reste orphelin dans le stockage de
l'ancienne origine. Il n'est pas détruit, mais personne ne sait qu'il faut aller le
chercher : c'est un acte à refaire si le stockage est vidé un jour.
**Propriété à rétablir :** la consigne doit pouvoir être exécutée dans l'état réel
de la tablette. Soit elle dit comment constater la file de l'ancienne origine
(onglet resté ouvert, par exemple). Soit, à défaut de constat possible, elle tient
la file pour non vide et renvoie à l'étape 2 (ancienne adresse rétablie, au moins
le temps de vider la file).

### Observation 1 — Le test de concurrence dépend de l'ordre de deux lignes de production
**Où :** `serveur/serveur.py:1850-1852` (`a926756`) ;
`tests/test_veille_certificat.py:518`.
**Scénario :** le changement de `a926756` est sûr. Les deux lignes sont sous le
même verrou, `time.monotonic()` ne lève pas, et l'état comparé est le même :
mutation A1, 45 tests verts. M5g est rouge sur `1d944cc`, la preuve tient donc
aujourd'hui. Mais le rendez-vous du test est placé dans l'horloge injectée. Si
une refonte future relit l'horloge avant l'état, le retrait du verrou redevient
invisible (mutation A2 : survivante). Le seul effet serait une ligne `CERTIFICAT`
en double au démarrage, sans fuite ni indisponibilité.
**Propriété à rétablir :** rien à corriger. Retenir que la garde du verrou
propre tient à l'ordre « état lu, puis horloge » : un commentaire sur ces deux
lignes le dit déjà en partie, le harnais doit rejouer M5g à chaque retouche de
`veiller_certificat`.

### Observation 2 — Le contenu de l'avertissement console n'est gardé par aucun test
**Où :** `serveur/serveur.py:1867-1883`, `3410-3414`.
**Scénario :** la mutation A6 (adresses du certificat ajoutées à l'avertissement)
survit. La console n'est pas un canal qui circule : elle affiche déjà
l'identifiant et le chemin du dossier des PDF (`serveur.py:3383-3390`), et sous la
tâche planifiée SYSTEM personne ne la voit. Aucun chemin de fuite n'est démontré.
La phrase actuelle ne porte d'ailleurs ni adresse ni chemin (relue).
**Propriété à rétablir :** rien à corriger. Il faudrait une garde si la console
devenait un jour un artefact transmis (capture demandée par le support).

### Observation 3 — Une ligne écrite qui échoue compte comme écrite
**Où :** `serveur/serveur.py:1850-1862`, `1540-1545`.
**Scénario :** l'état est noté « écrit » sous `_verrou_veille`, avant l'écriture, et
`_ajouter_ligne_technique` avale `OSError` (fichier tenu ouvert sous Windows, par
exemple). Une ligne anormale perdue ainsi revient au plus tard 24 h après ; une
ligne nominale perdue ne revient pas, ce qui est sans enjeu. `/etat` recalcule
l'échéance à chaque requête et reste juste.
**Propriété à rétablir :** rien. C'est la conséquence voulue de « décision sous
verrou, écriture hors verrou », et le rappel de 24 h la borne.

## Rubriques sans constat

1. **Données de santé.** La ligne `CERTIFICAT` porte exactement trois jetons
   (`formater_detail_certificat`, `serveur.py:1806-1808`). L'échéance appartient
   au vocabulaire fermé, `jours` est un `int` issu de `timedelta.days` ou le mot
   `inconnu`, l'adresse est un jeton de `JETONS_ADRESSE`. Il n'y a ni adresse, ni
   chemin, ni nom de fichier, ni empreinte : M7 et A3 sont rouges, normal et
   `-O`, et `chercher_adresse` passe sur toutes les combinaisons et en bac. Le
   journal reste non identifiant, et cette propriété est **gardée par des tests**,
   éprouvés par mutation. Rien n'est écrit sous `formulaire/`, aucun flux sortant
   n'est ajouté, `journal.log` n'est pas touché.
2. **Surface exposée.** Aucune route nouvelle. `/sante` reste la seule route non
   authentifiée (gardes AST vertes sous `-O`). Le nouveau champ
   `certificat_echeance` de `/etat` est un jeton fermé
   (`serveur.py:2016`), et sa phrase HTML passe par `html.escape`
   (`serveur.py:2163-2166`). Il ne dit rien de plus que `certificat_expire_le`,
   déjà exposé. Ni version, ni chemin, ni trace d'exception. La racine web et le
   filtre d'extensions ne sont pas touchés.
3. **Authentification et cryptographie.** Sans objet : ni la comparaison de mot de
   passe ni les refus temporisés ne sont touchés. **Aucune lecture de clé
   privée** dans le diff du serveur : la veille lit `CERTIFICAT_CHARGE`, posé
   depuis `lire_certificat(certificat)`, et jamais `cle.pem` ni
   `autorite-cle.pem`. Les seules lectures de clés sont celles du **bac** dans
   `poser_certificat`, côté tests. Pas de repli en clair : D3 laisse le
   certificat expiré servi en TLS, et aucun `return 1` n'est ajouté (M9c rouge).
   Aucun import tiers, aucun `assert` nu ajouté dans `serveur/`
   (`git diff … | grep '^+\s*assert '` : rien). Les deux gardes de module sont
   des `raise AssertionError` explicites (`serveur.py:264`, `2065`).
4. **Écriture de fichiers.** Sans objet hors de `technique.log`, écrit par la
   fonction existante, sous `_verrou_journal`, avec sa rotation et sa purge.
5. **Robustesse de service.** `veiller_certificat()` est appelée sans `try`
   dans `demarrer()` (`serveur.py:3409`), après le `bind` et avant
   `serve_forever()`. Elle est totale sur tout ce que `CERTIFICAT_CHARGE` peut
   contenir. `lire_certificat` ne rend qu'une date UTC avec fuseau ou `None`, et
   un tuple d'`ipaddress` : il avale `OSError`, `ValueError` (dont
   `UnicodeDecodeError` et `binascii.Error`), `IndexError` et `ssl.SSLError`.
   `echeance_certificat` avale `TypeError`, `ValueError`, `OverflowError` et
   `AttributeError` (date naïve, `None`, type inattendu). `adresse_portee` avale
   `OSError`, qui couvre `gaierror`, `PermissionError` et l'absence d'IPv6, ainsi
   que `ValueError`. L'horloge de la veille est `datetime.now(timezone.utc)` :
   le fuseau local n'y entre pas. L'écart maximal entre deux dates des années 1
   à 9999 tient dans un `timedelta`. L'avertissement console n'emploie aucun
   caractère que les `print` existants du démarrage n'emploient déjà (« — »,
   accents). Certificats inhabituels éprouvés plus haut : aucune levée. Dans le
   fil périodique, les deux `try` sont indépendants (`serveur.py:1208-1216`,
   M6/M6b/M6d du journal de l'implémenteur). Les `bind` se font dans un `with`,
   sur le port 0, sans `listen` : aucune socket ne reste ouverte. Le fil part
   avant la pose de `CERTIFICAT_CHARGE`, mais son premier passage n'a lieu qu'au
   bout de 6 h, et l'affectation d'un global est atomique. `_verrou_veille` est
   distinct de `_verrou_journal`, et `journaliser_technique` est appelée hors
   des deux (test espion, M5h). Mémoire bornée : un dictionnaire de deux
   entrées.
6. **Côté navigateur.** Sans objet : aucune ligne de `formulaire/` ne change.
7. **Chaîne d'approvisionnement et mises à jour.** Sans objet : `maj.py`, le
   paquet signé et la liste des fichiers préservés ne sont pas touchés.
8. **Conformité.** Pas de stockage chez l'éditeur, pas de sous-traitant, pas de
   flux sortant d'alerte : la ligne circule par le seul geste du praticien, comme
   le reste de `technique.log`. Aucune aide à la décision clinique : la veille
   porte sur un certificat. La conservation reste celle de `technique.log`, six
   mois et purgée. L'exemption HDS n'est pas remise en cause.

**D3** est conforme : un certificat expiré démarre, `/sante` répond, la ligne
`echeance=expire` est écrite et l'avertissement est affiché (`test_expire_demarre`).
**Documents** : la réparation préférée (réservation DHCP rétablissant l'ancienne
adresse) et l'avertissement sur la file d'attente figurent dans les deux guides.
La section « L'adresse du PC a changé » ne fait plus lancer
`python serveur/serveur.py`, elle relance par `Stop-ScheduledTask` puis
`Start-ScheduledTask`. Les deux occurrences restantes de `serveur.py` dans le
guide sont `--config`, dans d'autres sections.

## Points à surveiller plus tard

- **Fausse alerte `adresse=changee` au démarrage du PC (à mesurer sur VM).** La
  tâche du serveur part `-AtStartup` sans délai (`installer-demarrage.ps1:86`). Si
  le Wi-Fi n'a pas encore son bail DHCP à cet instant, le `bind` échoue, et la
  ligne de démarrage dit `changee`. La ligne `conforme` ne suit qu'au passage du
  fil, jusqu'à 6 h plus tard. Il n'y a pas d'effet de sécurité, mais un extrait de
  `technique.log` pourrait porter un `changee` à chaque matin et user la valeur du
  signal. À vérifier lors de l'essai Windows (C3-T3a ou C1-T4b) ; non démontré
  ici.
- **Console invisible en production.** Sous la tâche SYSTEM, l'`AVERTISSEMENT :
  certificat …` n'est vu que par `demarrer-serveur.bat`. Le canal réel reste
  `technique.log` et `/etat`, ce que les guides disent. D4 (bandeau tablette,
  avec C8-T1) reste le seul canal qui préviendrait la praticienne elle-même.
- **Certificat en chaîne.** Un PEM qui contiendrait aussi l'autorité donne, selon
  l'alignement base64, `echeance=inconnue` ou la date du premier certificat (les
  deux constatés). C'est sans levée, mais un tel certificat expiré ne serait pas
  signalé. Cela ne concerne pas `generer_autorite.py` aujourd'hui ; à garder en
  tête pour C3-T2b, qui écrira le certificat.
- **Hérité, à reporter sans l'exiger ici :** sous Windows, `autorite-cle.pem`
  hérite des droits de son dossier (`generer_autorite.py:65-75`, `0o600` sans
  effet). Toute automatisation de C3-T2b qui lit cette clé aggrave ce point : à
  lier à l'exigence n°1 de C3-T3. Cette tâche ne lit aucune clé.
- **Hérité, à porter à C3-T2b :** l'autorité n'a pas de *Name Constraints*
  (`generer_autorite.py:102-109`). Une fuite de sa clé permettrait d'intercepter
  toute navigation HTTPS de la tablette. C3-T2b, qui signera sur le PC, est le
  moment de trancher.
- **Écarts déclarés par l'implémenteur, sans incidence sur la sécurité :**
  journal des mutations sous `docs/audits/C3-T2a-mises-en-echec.md` ; §3 du
  contrat inexact (un test de refus existait déjà) ; une puce de
  `docs/adressage.md` §5 touchée en plus du §6 ; fonctions internes
  (`etat_certificat`, `formater_detail_certificat`, `avertissement_certificat`)
  ajoutées ; le fil ne passe pas d'horloge à la veille, qui lit l'UTC elle-même.
  Tous acceptables.
- La CI Linux, Windows et macOS (3.9 et 3.13) reste juge des tests en bac, qui
  sont sautés sous le Python 3.9.6 du Mac.
