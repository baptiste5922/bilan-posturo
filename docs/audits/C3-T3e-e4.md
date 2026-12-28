# Audit C3-T3e e4 — La carte réseau illisible

**Date :** 2026-12-22  **Périmètre audité :** `417927a..9c27c23`, lu avec `installer-poste.ps1`, `Installer.cmd`, `serveur/maj.py`
et `serveur/serveur.py`, inchangés. Contrat : `docs/contrats/C3-T3e.md`, notes « e4 ».
**Verdict :** CONFORME

Ni critique, ni élevé, ni moyen ; trois faibles, trois observations. Aucune régression trouvée par rapport à `417927a`. Une mauvaise
adresse peut encore être retenue sans avertissement dans un cas (F-1) ; il existait déjà et e4 ne l'aggrave pas.

**Constaté :** le code ; les journaux des runs 51175460846 (`c7d8a4c`, sept jobs verts ; `9c27c23` n'y ajoute que quatre lignes de
contrat), 51172784766, 51175472262, et de la première tentative de 51144371547 ; huit passages de tests dans un bac à sable sur le Mac.
**Déduit :** tout comportement de Windows devant un VPN, un partage de connexion ou deux routes. Pas de Windows ici.

## Constats

### Faible — F-1. Un VPN qui porte seul la route par défaut est choisi sans avertissement
**Où :** `preparer-poste.ps1:214`, `:246-247`, `:267`, `:284-291`.
**Scénario (déduit) :** un VPN remplace la route par défaut de la box au lieu de la doubler. OpenVPN le fait avec `redirect-gateway` sans
`def1` : son manuel dit que la route d'origine est effacée. La vraie carte n'a plus de route et n'est pas relevée. L'adaptateur du VPN est
visible et en service, son adresse est privée : un seul choix, relevé complet, donc ni menu ni avertissement. Le certificat est fait pour
l'adresse du VPN, et la tablette ne joint pas le PC. Même effet avec une clé 4G, si la carte du cabinet n'a pas de passerelle.
**Ce qui limite :** l'adresse, la MAC et la « box » s'affichent, et il faut taper « oui » après une réservation impossible à faire pour cette
carte. Aucune donnée n'est exposée. Relancer hors VPN refait le certificat (`certificat_deja_en_place` compare l'adresse).
**Comparaison :** égal à `417927a`, qui ne retenait lui aussi que les cartes ayant une passerelle.
**Propriété à rétablir :** une carte qui n'est manifestement pas celle de la box n'est jamais retenue sans question. **Piste :** passer par
le menu quand la route retenue a `NextHop` 0.0.0.0 ou que l'adaptateur n'est pas matériel ; à défaut, dire « couper le VPN » avant l'étape 3.

### Faible — F-2. Si la vraie carte est écartée, le menu ne dit pas quoi faire
**Où :** `preparer-poste.ps1:241`, `:249`, `:271-273`.
**Scénario (déduit) :** la carte du cabinet a deux adaptateurs au même numéro, et une autre carte est lisible. Au double-clic, le menu ne
propose que l'autre. L'avertissement nomme bien la carte écartée, mais l'invite demande un numéro, et le refus répond « taper l'un des
numeros affiches » : la personne est poussée vers la mauvaise carte. La consigne utile (désactiver les cartes virtuelles, redémarrer)
n'existe que si **aucune** carte n'est lisible ; elle ne cite que Hyper-V, alors qu'un VPN intégré de Windows peut y mener aussi.
**Comparaison :** textes inchangés, mais e4 rend ce menu atteignable au double-clic ; avant, l'installation s'arrêtait sur l'erreur brute.
**Propriété à rétablir :** une personne qui ne voit pas sa carte sait quoi faire, sans ligne de commande. **Piste :** une phrase sous le
menu (« absente de la liste : ne rien choisir, désactiver les cartes virtuelles ou le VPN, redémarrer, relancer »), reprise dans le refus.

### Faible — F-3. La passerelle affichée n'est gardée par aucun test
**Où :** `preparer-poste.ps1:217`, `:293` ; `tests/test_scripts_installation.py:1389` ; `tests/test_geste_unique.py:3275`.
**Constat :** le code est juste, la passerelle vient des routes de la carte choisie. Mais la garde statique cherche seulement le mot
`NextHop`. En remplaçant la ligne 293 par `$passerelle = $routes[0].NextHop`, les deux modules restent **verts** sur le Mac. Sous Windows,
aucun test à plusieurs cartes ne compare la passerelle ; le relevé réel n'en juge que la forme. La MAC, elle, est comparée (`…-02`).
**Scénario :** une retouche ultérieure enverrait la personne vers la box d'une autre carte, CI verte.
**Second point (déduit) :** avec deux routes par défaut sur la même carte, la première rendue s'affiche, pas celle de plus faible métrique.
L'adresse retenue n'en dépend pas. Égal à `417927a`.
**Propriété à rétablir :** la passerelle affichée est celle de la carte choisie, prouvée. **Piste :** exiger `Passerelle(box):192.168.2.1`
là où la MAC `…-02` l'est déjà.

### Observations
- **O-1.** Le contrat (note 1) peut être plus affirmatif : le journal d'origine porte `Cannot convert the "System.Object[]" value` sur
  `$IPConfig.NetAdapter = $Adapters | where InterfaceIndex …`, et la carte sort sans état. Deux adaptateurs au même numéro sont donc bien la
  cause ; `FAUX_RELEVE` la dit encore « probable ».
- **O-2.** `installation.log` dira désormais `RuntimeException` et la ligne du refus, au lieu du type de l'erreur Windows. Le support
  distingue les refus par la ligne ; la cause exacte n'est plus qu'à l'écran.
- **O-3.** Les six mutations de l'auditeur et celles de la CI ne couvrent ni `NextHop` 0.0.0.0, ni deux routes, ni deux adresses par carte.

## Les cas demandés

« Question » : menu au double-clic, refus demandant `-Adresse` en console. Tout est déduit du code, sauf mention.

| Cas | Avec e4 | Face à `417927a` |
|---|---|---|
| VPN visible, `NextHop` 0.0.0.0, route de la box conservée | Deux choix : question | Égal |
| VPN intégré de Windows, sans adaptateur visible, route de la box conservée | Avertissement, puis question | Égal ou plus prudent (relevé d'avant non mesuré) |
| VPN seul porteur de la route | Visible : **choisi sans avertissement** (F-1). Non visible : refus total | Égal si visible ; sinon non mesuré |
| Routes 0.0.0.0/1 et 128.0.0.0/1 | VPN ignoré, la carte de la box est choisie | Égal |
| Carte masquée portant une route | `Get-NetAdapter` ne la rend pas : avertissement, puis question ou refus | Égal ou plus prudent (non mesuré) |
| Deux routes sur une carte | Une seule carte, bonne adresse ; première passerelle affichée (F-3) | Égal |
| Wi-Fi et Ethernet ensemble | Question | Égal |
| Partage de connexion | La carte partagée n'a pas de passerelle : ignorée, la carte montante est choisie | Égal |
| Carte à plusieurs adresses | Une ligne par adresse : question | Égal |
| Deux adaptateurs au même numéro, avec passerelle | Avertissement, puis question (joué en CI sur faux relevé) | **Amélioré** : exception brute au double-clic |
| Même défaut, sans passerelle (la panne de la CI) | Carte jamais lue, la bonne est choisie | **Amélioré** |
| `Get-NetRoute` en échec partiel | Avertissement, puis question (joué en CI) | **Amélioré** sous `try` si l'erreur est levée, sinon égal |
| `Get-NetRoute` en échec total | Refus expliqué, jamais « PC non relié » (joué en CI) | **Amélioré** : message clair |

## Les tests

- **Témoin rouge 51172784766 :** 13 échecs et 2 erreurs sur chaque Python, presque tous sous `sous_try=True` ou par le vrai
  `installer-poste.ps1`. Les cas `tout` rougissent aussi sans `try`. Le défaut est bien reproduit.
- **Mutations 51175472262 :** témoin vert, onze mutations rouges, chacune sur des tests en rapport. La branche ne diffère de `9c27c23` que
  par le contrat, le workflow et ses deux scripts d'essai : le code muté est bien le code livré. Joué sous Python 3.9 seulement.
- **Course :** faux serveur d'avant, 5 échecs sur 5 ; corrigé, 0 sur 5, sous 3.9 et 3.14.
- **Mutations de l'auditeur**, gardes statiques seules (`test_scripts_installation`, `test_geste_unique` ; 121 tests Windows sautés) :

| Mutation | Statique | Sous Windows (par lecture) |
|---|---|---|
| Témoin | vert | — |
| `catch` vide sur la carte ; filtre des pannes élargi à tout | rouge | rouge |
| Passerelles de toutes les cartes ; MAC de la première carte | vert | rouge attendu |
| Adresses, ou adaptateurs, lus sans numéro de carte | vert | rouge attendu |
| Passerelle de la première route | **vert** | **vert attendu** (F-3) |

## La course d'`arret.reponse` dans le produit

L'analyse du contrat est juste (lecture seule). 40 essais et 39 pauses de 50 ms : environ 2 s, puis `ecrire_reponse_arret` tait l'échec.
- *« accepte » perdu seul* : sans effet, le client lit ensuite « arrete » au même jeton. Le contrat ne le dit pas.
- *« arrete » perdu* : `ARRET_SANS_REPONSE` ; `appliquer_trio` relance dans le même passage, car l'acceptation est connue.
- *Les deux perdus* : même code ; c'est là que le drapeau `arret_en_cours` fait relancer.
- *« refuse » perdu* : le serveur n'a pas quitté, la relance est sans effet, la mise à jour est remise.

Aucun fichier n'est remplacé avant une réponse « arrete » lue et le port fermé : ni bilan perdu, ni installation à moitié faite.

## Rubriques sans constat

1. **Données de santé** : rien n'en approche. `installation.log` garde sa liste fermée : ni message, ni adresse, ni nom de carte. L'erreur
   brute de Windows n'est qu'à l'écran, une fois au lieu de deux.
2. **Surface exposée** : aucune route ni écoute touchée. Seules des adresses privées sont admises.
3. **Authentification et cryptographie** : sans objet ; la clé et le certificat naissent plus loin, inchangés.
4. **Écriture de fichiers** : l'étape 3 n'écrit rien.
5. **Robustesse** : chaque lecture a son `try`, l'erreur est versée au relevé, et un relevé incomplet interdit le choix automatique.
6. **Côté navigateur** : sans objet.
7. **Mises à jour** : produit inchangé, seuls les faux serveurs des tests changent.
8. **Conformité** : aucun flux sortant, sous-traitant ou stockage nouveau.

## Points à surveiller plus tard

- Sur la VM ou un vrai PC : un VPN actif (intégré, puis OpenVPN ou WireGuard), un commutateur Hyper-V externe, deux routes sur une carte.
- `Get-NetIPConfiguration` reste dans `tests/test_poste_nu.py` comme contre-lecture : la panne d'origine peut encore y laisser une trace
  dans le journal de la CI, sans faire échouer l'installation.

## Suites données

Écrites par l'implémenteur après l'audit ; les constats ci-dessus ne sont pas modifiés. **Aucun réaudit.** Code à `b7bc7b2`, un test
corrigé à `e2e0f26`.

| Constat | Suite | Ce qui le garde |
|---|---|---|
| F-1 | Avertissement avant la confirmation si la carte retenue n'est pas matérielle ou si sa route a `NextHop` 0.0.0.0 ; ni refus ni menu imposé ; une propriété absente ne déclenche rien | cartes seule, au menu et par `-Adresse` ; « non » sous le véritable installateur puis relance réussie ; règle statique |
| F-2 | Consigne sous le menu et dans « Numero hors de la liste » quand le relevé est incomplet, « ou couper le VPN » ajouté au refus total ; pas de ligne de commande au double-clic | menu et refus, avec et sans `try` ; liste complète sans consigne ; règle statique |
| F-3 | Routes d'une carte triées par `RouteMetric` | passerelle comparée à un et à plusieurs cartes, deux routes sur une carte ; `$routes[0].NextHop` rougit |
| O-1 | Note e4 du contrat affirmative ; « probable » retiré de `FAUX_RELEVE` | — |
| O-2 | Aucune suite | — |
| O-3 | Cartes fausses ajoutées : sur liaison, virtuelle, sans la propriété, deux routes, deux adresses | — |
| Course d'`arret.reponse` | « accepte » perdu seul ajouté à la note e4 (sans effet tant que « arrete » arrive dans le délai de réponse) | — |

**Mutations** : 21, avec témoin vert. Sous Windows (Python 3.9, run 51191036589), les 21 sont rouges, chacune sur les tests attendus. Sur
le Mac, la règle statique les voit toutes sous `python3` et `-O`. Un premier essai (run 51189663780) avait un témoin rouge : entrée
redirigée, PowerShell 5.1 n'écrit pas l'invite de `Read-Host`, et le test de l'ordre ne la trouvait pas ; ses résultats ne comptent pas.

**Vrai Windows** : sur le runner, `Get-NetRoute` rend `RouteMetric` et `NextHop`, `Get-NetAdapter` rend `HardwareInterface` (`True` pour
sa carte synthétique). **Non mesuré** : un VPN actif, un commutateur Hyper-V externe, deux routes réelles sur une carte, et la valeur de
`HardwareInterface` sur les adaptateurs d'un VPN ou d'un pont.

**Reste, non traité** : sous une route sur liaison, l'écran propose toujours `http://0.0.0.0` comme interface de la box, sous
l'avertissement.
