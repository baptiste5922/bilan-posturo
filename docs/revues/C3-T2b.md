# Revue C3-T2b — Réémission automatique du certificat serveur

**Date :** 2026-12-05  **Verdict :** À LIVRER (deux remarques Importantes à solder avant C1-T4b)
**Tests :** `npm test`, exécuté par moi sur `b9a642f` : `Ran 1423 tests in 499.783s`, `OK (skipped=23)` ; les 18 suites Node vertes, code de sortie 0 (chaîne `&&`). `python3 -m pyflakes serveur/ tests/` : rien.
Commit `4b2e62f` (aide `ecrire` de `tests/test_certificat.py`, UTF-8 et `newline=""`, correctif de la CI Windows) arrivé **après** mon `npm test` : il ne touche que cette aide. Je n'ai pas rejoué la suite entière dessus ; j'ai rejoué `test_certificat`, `test_reemission` et `test_negociation_tls` (202 tests, OK sous Python 3.14.3 avec `cryptography`) et `test_certificat` + `test_reemission` sous le 3.9.6 du Mac (182 tests, OK, 107 sautés faute de `cryptography`). La CI 47570469515 reste à lire : le critère « CI Linux, Windows, macOS » n'est pas vérifiable d'ici.
Plage relue : `main..c3-t2b-reemission`, 11 commits, 18 fichiers.

## Critères d'acceptation

| Critère (§8) | Vérifié par | Résultat |
|---|---|---|
| J+7 renouvelé sans intervention (`REEMISSION resultat=reemis` puis `CERTIFICAT echeance=valide`, DER servi = fichier, ALPN, `/etat`) | `test_reemission.TestBacASable.test_un_certificat_a_sept_jours_est_renouvele_sans_intervention` (vert dans `npm test`, 3.14) ; `serveur.py:2549-2584`, `3795-3851` | Conforme |
| Sans coupure (connexion d'avant la bascule servie, `/sante` tout du long) | `TestBacASable.test_sans_coupure_une_connexion_d_avant_la_bascule_est_servie` ; `serveur.py:3125-3146` | Conforme |
| Certificat neuf conforme (SAN, émetteur, sujet, clé, extensions à l'octet, série, 825 j, signature) | `test_certificat.TestRelecture`, `TestReemission.test_les_champs_recopies_le_sont_a_l_octet` ; lecture de `certificat.py:576-649` (tranches d'octets, jamais réencodées) | Conforme |
| J+31 intact, pas de `.precedent.pem` | `TestBacASable.test_un_certificat_a_trente_et_un_jours_n_est_pas_touche` | Conforme |
| `.precedent.pem` = ancien ; aucun `.neuf.pem` résiduel ; aucun `PRIVATE KEY` écrit | `TestOrchestration.test_le_neuf_est_efface_dans_tous_les_echecs`, `test_aucune_cle_n_est_ecrite` ; `serveur.py:2501-2534` (`finally`) | Conforme |
| Signature = celle de `cryptography` (2 048, 4 096) | `TestSignature.test_la_signature_est_celle_de_cryptography_en_2048_et_4096` | Conforme |
| Aveuglement observé par `_exponentiation_privee` ; faute `+1` refusée | `TestSignature.test_l_exponentiation_privee_ne_recoit_jamais_le_message`, `test_une_faute_de_calcul_est_refusee_et_rien_n_est_rendu` (aucune dépendance) | Conforme |
| Refus du lecteur, chacun avec son étape | `TestRefus`, `TestLecteur`, `TestCle` ; `certificat.py:239-287`, `454-519` | Conforme |
| `repr`/`str` de la clé sans chiffre | `TestCle.test_le_repr_et_le_str_ne_montrent_aucun_chiffre_de_la_cle` ; `__slots__` sans `p`/`q` (`certificat.py:142`) | Conforme |
| Oracle en échec : disque, `contexte_tls`, `CERTIFICAT_CHARGE` intacts, `etape=verification` | `TestOrchestration.test_oracle_en_echec` | Conforme |
| `fichier-change` en entrée et entre l'oracle et la bascule | `test_fichier_change_en_entree`, `test_fichier_change_entre_l_oracle_et_la_bascule` ; `serveur.py:2475`, `2517` | Conforme |
| Adresse jamais déclencheur ; `ast` sans `verdict_adresse`/`adresse_portee` | `test_adresse_changee_*`, `TestVocabulaire.test_la_decision_ne_consulte_jamais_l_adresse` | Conforme |
| Détails fermés, motif dérivé des vocabulaires, sans chemin ni adresse | `test_le_journal_technique_reel_ne_recoit_que_le_detail_ferme`, `test_exception_imprevue_devient_inattendue_sans_son_texte` ; `serveur.py:2380-2384`, `2574-2584` | Conforme |
| Interrupteur `false` : `REEMISSION` reste `None`, clé jamais ouverte | `TestInterrupteur`, `TestBacASable.test_interrupteur_a_false_aucune_reemission` ; `serveur.py:3830-3835` | Conforme (voir Important 1 pour `/etat`) |
| `certificat.py` absent : le serveur démarre, `etape=module` | `TestBacASable.test_module_absent_le_serveur_demarre_et_la_ligne_dit_module` ; import dans la fonction, `serveur.py:2464-2467` | Conforme |
| `get_request` : `SSLSocket` non négociée, contexte relu après `accept()`, `None` → fermeture et `OSError` | `test_negociation_tls.GetRequest` (9 tests, dont la garde `ast` et le bac « connexion muette ») ; `serveur.py:3125-3146` | Conforme |
| Fil : trois `try`, ordre entretien, réémission, veille ; premier délai | `TestFil`, `TestFilEtVeille` ; `serveur.py:1245-1296` | Conforme |
| 17 clés `/etat`, rang, HTML | `test_serveur.PageEtat.test_dix_sept_cles_horodatage_inclus`, `test_integration` (`len(CLES_ETAT) == 17`), `TestEtat` | Conforme |
| Stdlib seule, aucun import de `certificat` au niveau du module | `TestVocabulaire.test_aucun_import_de_certificat_au_niveau_du_module` ; garde stdlib de `test_serveur` (couvre `certificat.py`) | Conforme |
| `/sante` seule route non authentifiée, aucune route ajoutée | `git diff main..` : aucun ajout dans `do_GET`/`do_POST` ; gardes `ast` de `test_integration` vertes dans `npm test` | Conforme |
| Aucun `assert` nu | `git diff main..c3-t2b-reemission -- serveur/ tests/ \| grep -E '^\+\s*assert '` : rien (rc=1) | Conforme |
| `JOURS_CERTIFICAT_SERVEUR` = `JOURS_SERVEUR` lu par `ast` | `test_certificat.TestDuree` (et son test de mordant) | Conforme |
| Paquet : `certificat.py` exigé, archive effacée s'il manque | `test_paquet.test_la_bibliotheque_de_reemission_part_dans_le_paquet`, `test_bibliotheque_de_reemission_absente_efface_l_archive` ; `faire-paquet.sh:146-148` | Conforme |
| MA1-MA9, MB1-MB12, M5g consignées rouges, normal et `-O`, avec témoin | `docs/audits/C3-T2b-mises-en-echec.md` ; trois mutations rejouées par moi (ci-dessous) | Conforme |
| Suites complètes vertes en local | `npm test` ci-dessus | Conforme |
| Suites vertes en CI (Linux, Windows, macOS, 3.9 et 3.13) | non vérifiable d'ici ; la CI 47569196618 a échoué sur Windows (aide de test, corrigée par `4b2e62f`), la 47570469515 tourne | **À confirmer** |
| `grep` des trois termes dans les guides et le README | `réémission automatique` (7 occurrences FR, 1 EN), `precedent.pem` (2 et 2), `reemission_automatique` (1, 1, README 1) | Conforme |

**Mutations rejouées par moi** (clone `git ls-files -z`, sans `.git`, donc sans `origin` ; `test_certificat`, `test_reemission`, `test_negociation_tls` ; normal puis `python3 -O` ; témoins sains avant et après verts, fichiers restaurés vérifiés par `cmp`) :
- `shutil.copymode` retiré de `_ecrire_certificat_neuf` : rouge, normal et `-O` ;
- bascule UTCTime/GeneralizedTime à `<= 2050` : rouge, normal et `-O` ;
- `brute.close()` retiré du `except` de `get_request` : rouge, normal et `-O`.
Ces trois-là ne figuraient pas dans le journal des mises en échec. Aucune survivante.

## Remarques

### Important — `/etat` affirme que le serveur réémet seul alors que l'interrupteur est à `false`
**Où :** `serveur/serveur.py:2169-2188` (`EXPLICATIONS_ECHEANCE`), `2201-2211` (`EXPLICATIONS_REEMISSION["aucune"]`), `2299-2304` ; la console, elle, est corrigée (`serveur.py:1976-2006`, `3851`).
**Problème :** `reemission_automatique: false` (retour arrière de niveau 1 du contrat §11) → `REEMISSION` vaut `None`, aucune réémission n'a lieu. Avec un certificat `urgent`, la page d'état écrit « Échéance du certificat : urgent — le serveur doit l'avoir réémis seul… » et « Réémission du certificat : aucune — aucune réémission n'a été nécessaire depuis le démarrage ». Les deux phrases sont fausses : la réémission est désactivée et rien ne viendra. Le support qui lit la capture de `/etat` (conçue pour circuler) conclut que tout va bien, ou qu'il faut attendre, alors que le geste manuel s'impose. La console a reçu ce traitement (MC13, MC14) ; `/etat` non, et aucun test ne l'éprouve.
**Attendu :** que `/etat` sache que la réémission est désactivée (un jeton de plus dans `RESULTATS_REEMISSION`, par exemple `desactivee`, ou une phrase qui dépend de `REEMISSION is None`) et que les phrases `a-renouveler`, `urgent`, `expire` renvoient alors au geste manuel. Attention : toute valeur nouvelle de `certificat_reemission` doit rester dans le vocabulaire fermé, avec son explication et le motif du contrat. Sans effet au cabinet tant que rien n'y est livré, d'où Important et non Bloquant.

### Important — le guide n'ordonne pas l'interrupteur avant `Copy-Item` dans le retour arrière n°2
**Où :** `docs/Mode_emploi.md:~329-345` et `docs/USER-GUIDE.md:~320-336` (paragraphe « Retour arrière »).
**Problème :** le contrat §11 point 2 exige : rendre l'ancien certificat, **puis** appliquer le geste 1 (interrupteur à `false`, relance). Le guide présente les deux gestes comme deux phrases, la seconde (`Copy-Item`, `Stop-`, `Start-ScheduledTask`) sans dire de poser `false`. Si l'on ne restaure que le fichier, l'ancien certificat est encore dans la fenêtre « à renouveler » : cinq minutes après la relance, le serveur le réémet de nouveau et sert le certificat que la tablette refusait. Le cabinet retombe dans la panne qu'on vient de réparer, sans ligne qui l'annonce autrement qu'un nouveau `REEMISSION resultat=reemis`.
**Attendu :** dans le bloc `powershell` ou juste avant, dire de mettre d'abord `"reemission_automatique": false` (FR, puis EN).

### Mineur — la copie `.precedent.pem` est écrasée par une seconde réémission, y compris la réparation d'horloge
**Où :** `serveur/serveur.py:2522-2525`.
**Problème :** horloge en avance → réémission n°1 (certificat « pas encore valide » B1, `.precedent.pem` = l'original O, valide). Heure corrigée → second déclencheur, réémission n°2 : `.precedent.pem` devient B1 et O est perdu. Le guide propose pourtant « rendre l'ancien certificat » pour cette panne : à ce stade, il rendrait B1, inutilisable. Conséquence limitée (B2 est valide, le retour arrière n'est utile que si la tablette refuse B2), mais la promesse « l'ancien est gardé à côté » ne tient plus pour ce chemin.
**Attendu :** ne pas écraser un `.precedent.pem` dont le certificat est encore valide, ou le dire dans le guide.

### Mineur — après un échec `rechargement`, chaque passage suivant donne `fichier-change`
**Où :** `serveur/serveur.py:2538-2542`, `2475`.
**Problème :** `os.replace` a réussi, `fabriquer_contexte_tls` échoue : `CERTIFICAT_CHARGE` garde l'ancienne empreinte, le fichier sur disque est le neuf. Toutes les six heures : `etape=fichier-change`, alors que le fichier n'a été changé par personne. Le guide dit bien que le prochain démarrage charge le fichier neuf, mais l'étape lue ensuite dans `technique.log` est trompeuse. La veille continue aussi de dire `a-renouveler` sur l'ancien état chargé.
**Attendu :** mettre à jour `CERTIFICAT_CHARGE` avant le rechargement du contexte, ou ne plus retenter après un `rechargement`. Cas jugé improbable par le contrat (l'oracle a déjà chargé ce couple).

### Mineur — `charger_certificat` relit le fichier trois fois
**Où :** `serveur/serveur.py:1845-1850` (`lire_certificat`, `lire_debut_certificat`, `empreinte_certificat`).
**Problème :** pas de conséquence réelle aujourd'hui ; seul un remplacement entre deux lectures donnerait un dictionnaire hybride, et le double contrôle d'empreinte le rattrape à la tentative suivante. Une lecture unique serait plus simple et plus sûre. À regarder si `lire_certificat` est retouchée un jour.

### Mineur — CI à lire avant la fusion
La CI 47569196618 a échoué sur Windows pour une aide de test (`ecrire` en cp1252 et `\r\n`). Ce n'était pas un défaut du serveur, mais cela rappelle que les chemins `O_EXCL`, `copymode` et `os.replace` n'ont jamais tourné sous Windows réel avant cette CI. Ne pas fusionner avant que la 47570469515 soit verte sur les six combinaisons.

## Ce qui est bien fait

- **`certificat.py` est une bibliothèque saine** : docstring qui dit ce que le module ne fait jamais, lecteur DER strict distinct et sa duplication assumée dans les deux docstrings, exception à message fixe, `CleRSA` à `__slots__` et `repr` masqué, `p` et `q` jamais gardés, aucun `assert`. Python 3.9 respecté (`pow(r, -1, n)`, `ssl.MemoryBIO`, pas de syntaxe plus récente ; essai sous 3.9.6).
- **Le point d'injection `_exponentiation_privee`** rend l'aveuglement observable : c'est ce qui permet à un test de mordre sur une propriété invisible en sortie (la signature est déterministe).
- **Disque d'abord, mémoire ensuite**, double contrôle d'empreinte, garde des noms dérivés avant toute lecture de la clé, temporaire créé en `unlink` + `O_EXCL` : les constats de l'audit sont traités par le code et par des tests, y compris le test `ast` de ce que `O_TRUNC` seul ne distingue pas (MC10).
- **`get_request`** : relecture du contexte après `accept()`, jamais de repli en clair, aucune négociation sur le fil d'acceptation, le test interdisant `get_request` est remplacé par sa garde `ast` équivalente et par le bac « connexion muette ». Rien ne régresse de C6-T8.
- **Un seul vocabulaire** : fabrique unique `fabriquer_contexte_tls` (démarrage, réémission, oracle), `charger_certificat` unique constructeur de `CERTIFICAT_CHARGE`, tuples fermés dont les copies sont confrontées par un test.
- **Le journal des mises en échec** est honnête : la survivante MB9 y est consignée avec sa correction, dix mutations bonus, témoins avant et après, hachages.
- **Documentation** : guides FR et EN symétriques, ordre cohérent avec le contrat, phrase de console et table d'échéance récrites, `adressage.md`, `ROADMAP.md` et `architecture-serveur.md` à jour, trois faibles versés avec leur échéance.

## Documentation à mettre à jour

- `docs/Mode_emploi.md` et `docs/USER-GUIDE.md` : l'ordre du retour arrière n°2 (Important 2) ; la phrase sur `.precedent.pem` si la remarque Mineure n°1 n'est pas traitée.
- `README.md` : clé `reemission_automatique` et « certificate expiry and renewal status » faits. Les fichiers `*.neuf.pem` et `*.precedent.pem` sont couverts par `*.pem` de `.gitignore` (README l. 264), rien à ajouter.
- `docs/configuration.md` : ne liste pas `page_etat` non plus ; pas d'obligation.
- `docs/ROADMAP.md` : ne pas cocher avant la clôture et la CI verte, comme prévu au contrat.
- `CLAUDE.md` (par `/cloture-projet` seulement) : `serveur.py` ~3 500 l. devient ~4 000 l., 1 423 tests Python (23 sautés), dix-sept clés `/etat`.
