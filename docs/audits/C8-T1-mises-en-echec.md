# C8-T1a — Mises en échec

Chaque mutation est jouée dans un **clone jetable sans `origin`** du dépôt
(`git clone --no-hardlinks`, puis `git remote remove origin`) : jamais dans l'arbre de
travail. Pour chacune, le harnais joue le **témoin sain** avant, applique la mutation,
joue les tests **en normal puis sous `python3 -O`**, restaure par
`git checkout -- <fichier>`, compare l'empreinte SHA-256 du fichier à celle d'avant, puis
rejoue le **témoin sain** après. Le harnais lui-même est lancé en arrière-plan (la passe dure plus d'un quart d'heure) ;
chacune de ses commandes de test est attendue, et son code de retour lu sur elle seule
(jamais derrière un tube). Aucun test visé n'envoie SIGINT, donc le piège de `-O` lancé en
arrière-plan ne joue pas. Interpréteur : Python 3.14.3 avec `cryptography` (les
tests de bac à sable l'exigent) ; les mutations de `script.js` jouent
`node tests/test_licence_navigateur.js`, identique en normal et sous `-O` (Node n'a pas
de `-O` : les deux colonnes sont deux exécutions de la même commande).

La suite Node `test_licence_navigateur.js` s'arrête **à la première assertion fausse** : la
colonne « tests rouges » d'une mutation de `script.js` nomme l'étape qui suit la dernière
annoncée. C'est pourquoi une mutation du contrat rouge « trop tôt » (M14 sur N3) est
doublée d'une mutation neutre pour les étapes précédentes (M14c sur N4).

| Id | Mutation | Tests rouges (normal) | rc | Tests rouges (`-O`) | rc | Restauration, témoins avant/après |
|---|---|---|---|---|---|---|
| M1 | lire_licence ne vérifie plus la signature (U3) | 7 tests rouges dont `Lecture.test_u3_un_octet_change_donne_signature_avant_tout_decodage` | 1 | 7 tests rouges dont `Lecture.test_u3_un_octet_change_donne_signature_avant_tout_decodage` | 1 | OK 9aa4031c9517 témoin avant rc=0/0, après rc=0 |
| M2 | signature vérifiée sur un contenu resérialisé (U4) | 24 tests rouges dont `Lecture.test_u4_espaces_non_canoniques_acceptes_et_jamais_resérialises` | 1 | 24 tests rouges dont `Lecture.test_u4_espaces_non_canoniques_acceptes_et_jamais_resérialises` | 1 | OK 9aa4031c9517 témoin avant rc=0/0, après rc=0 |
| M3a | JOURS_GRACE = 29 (U6) | 5 tests rouges dont `Etat.test_u6_limite_export_vaut_fin_plus_trente` | 1 | 5 tests rouges dont `Etat.test_u6_limite_export_vaut_fin_plus_trente` | 1 | OK 9aa4031c9517 témoin avant rc=0/0, après rc=0 |
| M3b | JOURS_GRACE = 31 (U6) | 8 tests rouges dont `Etat.test_u6_limite_export_vaut_fin_plus_trente` | 1 | 8 tests rouges dont `Etat.test_u6_limite_export_vaut_fin_plus_trente` | 1 | OK 9aa4031c9517 témoin avant rc=0/0, après rc=0 |
| M4 | `jour <= fin` devient `jour < fin` (U5) | 9 tests rouges dont `Etat.test_u5_bornes_de_la_fin` | 1 | 9 tests rouges dont `Etat.test_u5_bornes_de_la_fin` | 1 | OK 9aa4031c9517 témoin avant rc=0/0, après rc=0 |
| M5 | exportBloque en OU sur les deux horloges (N3) | échoue dans l'étape qui suit N2 : ÉCHEC : AssertionError [ERR_ASSERTION]: PC seul expiré : l'export part | 1 | échoue dans l'étape qui suit N2 : ÉCHEC : AssertionError [ERR_ASSERTION]: PC seul expiré : l'export part | 1 | OK b59f497959f7 témoin avant rc=0/0, après rc=0 |
| M6 | garde placée après mettreEnFile (N2) | échoue dans l'étape qui suit N1 : ÉCHEC : AssertionError [ERR_ASSERTION]: aucune capture | 1 | échoue dans l'étape qui suit N1 : ÉCHEC : AssertionError [ERR_ASSERTION]: aucune capture | 1 | OK b59f497959f7 témoin avant rc=0/0, après rc=0 |
| M7 | échec de /licence traité comme un refus (N7) | échoue dans l'étape qui suit N6 : ÉCHEC : AssertionError [ERR_ASSERTION]: PC injoignable : l'export doit partir | 1 | échoue dans l'étape qui suit N6 : ÉCHEC : AssertionError [ERR_ASSERTION]: PC injoignable : l'export doit partir | 1 | OK b59f497959f7 témoin avant rc=0/0, après rc=0 |
| M8 | normaliser_mode rend exiger par défaut (U13, A1) | 5 tests rouges dont `Etat.test_u13_normaliser_mode` | 1 | 5 tests rouges dont `Etat.test_u13_normaliser_mode` | 1 | OK 9aa4031c9517 témoin avant rc=0/0, après rc=0 |
| M9 | clé partagée avec la publication acceptée (U12) | `EtatCourant.test_u15_cle_de_publication_posee_apres_coup`<br>`Fichiers.test_u12_charger_cles_licence_directement`<br>`Fichiers.test_u12_une_cle_dans_les_deux_listes_est_refusee` | 1 | `EtatCourant.test_u15_cle_de_publication_posee_apres_coup`<br>`Fichiers.test_u12_charger_cles_licence_directement`<br>`Fichiers.test_u12_une_cle_dans_les_deux_listes_est_refusee` | 1 | OK 9aa4031c9517 témoin avant rc=0/0, après rc=0 |
| M10 | repondre_licence sans authentifie() (seule_sante) | `IntegrationExiger.test_i2_head_sans_corps_et_sans_identifiants_401`<br>`IntegrationExiger.test_i2_la_route_est_tracee_sous_sa_classe`<br>`test_integration.ServeurEnMarche.test_seule_sante_sans_authentification` | 1 | `IntegrationExiger.test_i2_head_sans_corps_et_sans_identifiants_401`<br>`IntegrationExiger.test_i2_la_route_est_tracee_sous_sa_classe`<br>`test_integration.ServeurEnMarche.test_seule_sante_sans_authentification` | 1 | OK 96934eb94a44 témoin avant rc=0/0, après rc=0 |
| M11 | traiter_post refuse en 400 quand l'état est expiree (G3) | `Gardes.test_g3_le_depot_ne_connait_pas_la_licence` | 1 | `Gardes.test_g3_le_depot_ne_connait_pas_la_licence` | 1 | OK 96934eb94a44 témoin avant rc=0/0, après rc=0 |
| M12 | licence.py ouvre un fichier en lecture-écriture (G4) | `Gardes.test_g4_licence_py_ne_parle_pas_au_reseau_et_n_ecrit_pas` | 1 | `Gardes.test_g4_licence_py_ne_parle_pas_au_reseau_et_n_ecrit_pas` | 1 | OK 9aa4031c9517 témoin avant rc=0/0, après rc=0 |
| M13 | le client ajouté au détail de la ligne LICENCE (I4) | 10 tests rouges dont `EtatCourant.test_veille_ecrit_au_premier_appel_puis_au_changement` | 1 | 10 tests rouges dont `EtatCourant.test_veille_ecrit_au_premier_appel_puis_au_changement` | 1 | OK 96934eb94a44 témoin avant rc=0/0, après rc=0 |
| M14 | ecoulerFile conditionné à la licence (N4, N8) | échoue dans l'étape qui suit N2 : ÉCHEC : AssertionError [ERR_ASSERTION]: PC seul expiré : l'export part | 1 | échoue dans l'étape qui suit N2 : ÉCHEC : AssertionError [ERR_ASSERTION]: PC seul expiré : l'export part | 1 | OK b59f497959f7 témoin avant rc=0/0, après rc=0 |
| M15 | assert nu dans licence.py | `Gardes.test_aucun_assert_nu_dans_le_module` | 1 | `Gardes.test_aucun_assert_nu_dans_le_module` | 1 | OK 9aa4031c9517 témoin avant rc=0/0, après rc=0 |
| M16 | JOURS_GRACE dans script.js (G5) | `Gardes.test_g5_script_ne_connait_pas_la_duree_de_la_grace` | 1 | `Gardes.test_g5_script_ne_connait_pas_la_duree_de_la_grace` | 1 | OK b59f497959f7 témoin avant rc=0/0, après rc=0 |
| M17 | motif CI sans licence-abonnement (G2) | `Gardes.test_g2_le_motif_de_la_ci_attrape_la_licence` | 1 | `Gardes.test_g2_le_motif_de_la_ci_attrape_la_licence` | 1 | OK 7872e26b976c témoin avant rc=0/0, après rc=0 |
| M18 | serveur/licence.py retiré de PIECES_INDISPENSABLES (G1) | `Gardes.test_g1_le_module_est_une_piece_indispensable` | 1 | `Gardes.test_g1_le_module_est_une_piece_indispensable` | 1 | OK 224783936c06 témoin avant rc=0/0, après rc=0 |
| M19 | licence.py retirée des pièces obligatoires de faire-paquet.sh (G1) | `Gardes.test_g1_la_fabrique_de_paquet_exige_le_module`<br>`Gardes.test_g1_les_pieces_obligatoires_de_la_fabrique_couvrent_les_pieces_de_maj` | 1 | `Gardes.test_g1_la_fabrique_de_paquet_exige_le_module`<br>`Gardes.test_g1_les_pieces_obligatoires_de_la_fabrique_couvrent_les_pieces_de_maj` | 1 | OK c1d8f9709fe7 témoin avant rc=0/0, après rc=0 |
| M20 | licence-abonnement.json retiré de .gitignore (G2) | `Gardes.test_g2_gitignore_ignore_la_licence` | 1 | `Gardes.test_g2_gitignore_ignore_la_licence` | 1 | OK d958878e0396 témoin avant rc=0/0, après rc=0 |
| M21 | bandeau inséré dans #form-bilan (N5, C2) | échoue dans l'étape qui suit N1 : ÉCHEC : TypeError: Cannot read properties of null (reading 'textContent') | 1 | échoue dans l'étape qui suit N1 : ÉCHEC : TypeError: Cannot read properties of null (reading 'textContent') | 1 | OK b59f497959f7 témoin avant rc=0/0, après rc=0 |
| M22 | /licence divulgue le client (B2) | `IntegrationExiger.test_i2_route_authentifiee_aux_quatre_cles` | 1 | `IntegrationExiger.test_i2_route_authentifiee_aux_quatre_cles` | 1 | OK 96934eb94a44 témoin avant rc=0/0, après rc=0 |
| M23 | deposerSurLePC mentionne la licence (N8, B7) | échoue dans l'étape qui suit N2 : ÉCHEC : AssertionError [ERR_ASSERTION]: PC seul expiré : l'export part | 1 | échoue dans l'étape qui suit N2 : ÉCHEC : AssertionError [ERR_ASSERTION]: PC seul expiré : l'export part | 1 | OK b59f497959f7 témoin avant rc=0/0, après rc=0 |
| M24 | un cinquième état n'est pas dans ETATS (vocabulaire fermé) | 7 tests rouges dont `Etat.test_les_etats_rendus_sont_dans_etats` | 1 | 7 tests rouges dont `Etat.test_les_etats_rendus_sont_dans_etats` | 1 | OK 9aa4031c9517 témoin avant rc=0/0, après rc=0 |
| M25 | le cache ignore le remplacement de licence (U15, I3) | 6 tests rouges dont `IntegrationRemplacement.test_i3_licence_remplacee_pendant_que_le_serveur_tourne` | 1 | 6 tests rouges dont `IntegrationRemplacement.test_i3_licence_remplacee_pendant_que_le_serveur_tourne` | 1 | OK 96934eb94a44 témoin avant rc=0/0, après rc=0 |
| M26 | signer accepte une clé licence-… (S3) | `test_signer_paquet.EmissionDeLicence.test_s3_signer_refuse_une_cle_de_licence` | 1 | `test_signer_paquet.EmissionDeLicence.test_s3_signer_refuse_une_cle_de_licence` | 1 | OK caa8125b805f témoin avant rc=0/0, après rc=0 |
| M14b | mention de la licence (commentaire) dans ecoulerFile (N8) | échoue dans l'étape qui suit N7 : ÉCHEC : AssertionError [ERR_ASSERTION]: ecoulerFile ne doit rien savoir de la licence | 1 | échoue dans l'étape qui suit N7 : ÉCHEC : AssertionError [ERR_ASSERTION]: ecoulerFile ne doit rien savoir de la licence | 1 | OK b59f497959f7 témoin avant rc=0/0, après rc=0 |
| M14c | ecoulerFile conditionné aux DEUX horloges expirées (N4) | échoue dans l'étape qui suit N3 : ÉCHEC : AssertionError [ERR_ASSERTION]: Expected values to be strictly deep-equal: | 1 | échoue dans l'étape qui suit N3 : ÉCHEC : AssertionError [ERR_ASSERTION]: Expected values to be strictly deep-equal: | 1 | OK b59f497959f7 témoin avant rc=0/0, après rc=0 |
| M14d | mention dans ecoulerVraiment (N8) | échoue dans l'étape qui suit N7 : ÉCHEC : AssertionError [ERR_ASSERTION]: ecoulerVraiment ne doit rien savoir de la licence | 1 | échoue dans l'étape qui suit N7 : ÉCHEC : AssertionError [ERR_ASSERTION]: ecoulerVraiment ne doit rien savoir de la licence | 1 | OK b59f497959f7 témoin avant rc=0/0, après rc=0 |
| M23b | mention dans deposerSurLePC (N8) | échoue dans l'étape qui suit N7 : ÉCHEC : AssertionError [ERR_ASSERTION]: deposerSurLePC ne doit rien savoir de la licence | 1 | échoue dans l'étape qui suit N7 : ÉCHEC : AssertionError [ERR_ASSERTION]: deposerSurLePC ne doit rien savoir de la licence | 1 | OK b59f497959f7 témoin avant rc=0/0, après rc=0 |
| M23c | mention dans sauvegarder (N8) | échoue dans l'étape qui suit N7 : ÉCHEC : AssertionError [ERR_ASSERTION]: sauvegarder ne doit rien savoir de la licence | 1 | échoue dans l'étape qui suit N7 : ÉCHEC : AssertionError [ERR_ASSERTION]: sauvegarder ne doit rien savoir de la licence | 1 | OK b59f497959f7 témoin avant rc=0/0, après rc=0 |
| M23d | mention dans enregistrerSurTablette (N8) | échoue dans l'étape qui suit N7 : ÉCHEC : AssertionError [ERR_ASSERTION]: enregistrerSurTablette ne doit rien savoir de la l | 1 | échoue dans l'étape qui suit N7 : ÉCHEC : AssertionError [ERR_ASSERTION]: enregistrerSurTablette ne doit rien savoir de la l | 1 | OK b59f497959f7 témoin avant rc=0/0, après rc=0 |
| M23e | mention dans mettreEnFile (N8) | échoue dans l'étape qui suit N7 : ÉCHEC : AssertionError [ERR_ASSERTION]: mettreEnFile ne doit rien savoir de la licence | 1 | échoue dans l'étape qui suit N7 : ÉCHEC : AssertionError [ERR_ASSERTION]: mettreEnFile ne doit rien savoir de la licence | 1 | OK b59f497959f7 témoin avant rc=0/0, après rc=0 |
| M23f | mention ailleurs dans le script, hors bloc (N8) | échoue dans l'étape qui suit N7 : ÉCHEC : AssertionError [ERR_ASSERTION]: mention de la licence hors des deux endroits | 1 | échoue dans l'étape qui suit N7 : ÉCHEC : AssertionError [ERR_ASSERTION]: mention de la licence hors des deux endroits | 1 | OK b59f497959f7 témoin avant rc=0/0, après rc=0 |
| M23g | mention dans la page de secours (N8) | échoue dans l'étape qui suit N7 : ÉCHEC : AssertionError [ERR_ASSERTION]: les deux pages HTML ne portent rien de la licence | 1 | échoue dans l'étape qui suit N7 : ÉCHEC : AssertionError [ERR_ASSERTION]: les deux pages HTML ne portent rien de la licence | 1 | OK b3cd0df073f4 témoin avant rc=0/0, après rc=0 |
| M21b | bandeau ajouté en DERNIER enfant de <body> (N5) | échoue dans l'étape qui suit N4 : ÉCHEC : AssertionError [ERR_ASSERTION]: premier enfant de <body> | 1 | échoue dans l'étape qui suit N4 : ÉCHEC : AssertionError [ERR_ASSERTION]: premier enfant de <body> | 1 | OK b59f497959f7 témoin avant rc=0/0, après rc=0 |
| M27 | la fiche cite une option inexistante (--finale) | `test_signer_paquet.FicheDeLaCleDeLicence.test_chaque_commande_et_option_citee_existe_dans_l_aide` | 1 | `test_signer_paquet.FicheDeLaCleDeLicence.test_chaque_commande_et_option_citee_existe_dans_l_aide` | 1 | OK 757d251d54c4 témoin avant rc=0/0, après rc=0 |
| M28 | la fiche nomme un autre fichier que celui que le serveur lit | `test_signer_paquet.FicheDeLaCleDeLicence.test_le_nom_du_fichier_et_des_cles_sont_ceux_du_code` | 1 | `test_signer_paquet.FicheDeLaCleDeLicence.test_le_nom_du_fichier_et_des_cles_sont_ceux_du_code` | 1 | OK 757d251d54c4 témoin avant rc=0/0, après rc=0 |
| M29 | la fiche porte une clé privée en clair | `test_signer_paquet.FicheDeLaCleDeLicence.test_la_fiche_ne_nomme_aucun_secret_reel` | 1 | `test_signer_paquet.FicheDeLaCleDeLicence.test_la_fiche_ne_nomme_aucun_secret_reel` | 1 | OK 757d251d54c4 témoin avant rc=0/0, après rc=0 |

Lecture de la dernière colonne : `OK` = l'empreinte SHA-256 du fichier muté, après
`git checkout`, est identique à l'empreinte d'avant la mutation (les douze premiers
caractères sont donnés) ; « témoin avant/après » = code de retour des mêmes tests sur le
fichier sain, normal puis `-O` avant la mutation, normal après la restauration.

## Ce que ce tableau dit, et ce qu'il ne dit pas

- **Correspondance avec le contrat (§8, M1 à M14).** M1 à M14 sont les mutations du contrat,
  dans l'ordre ; M15 à M29 sont des gardes ajoutées par l'implémenteur (assert nu, durée de
  la grâce dans le script, motif de la CI, `.gitignore`, pièces du paquet, vocabulaire fermé,
  cache, rôle des clés, fiche de l'éditeur) et les variantes `b` à `g` qui les isolent.
- **M11 et N4.** Le contrat nomme « G3 et N4 » : N4 est une garde du navigateur, que ne voit
  pas une mutation de `serveur.py`. M11 est rouge par G3 seul. N4 est éprouvée par M14c.
- **Le fail-fast de la suite Node.** `test_licence_navigateur.js` s'arrête à la première
  assertion fausse. M14 (`ecoulerFile` conditionné à la licence) devient rouge dès l'étape N3,
  avant d'atteindre N4 et N8 ; M23 (`deposerSurLePC`), dès N3 aussi. Pour savoir si N4 et N8
  mordent par eux-mêmes, ont été ajoutées des mutations **neutres pour les étapes
  précédentes** : M14c (condition sur les deux horloges seulement : rouge dans N4), M14b,
  M14d, M23b à M23e (un simple commentaire « licence » dans chacune des fonctions de file,
  de dépôt, de brouillon et d'enregistrement : rouge dans N8), M23f (une mention hors du
  bloc) et M23g (une mention dans la fiche de secours).
- **Un survivant, trouvé et corrigé.** M21b (le bandeau ajouté en dernier enfant de `<body>`
  au lieu du premier) ne faisait rougir aucun test : le double de `<body>` de la suite Node
  n'avait aucun autre enfant, donc « premier enfant » était vrai de tout ajout. Le double
  porte maintenant un contenu déjà présent ; M21b est rouge dans N5 (« premier enfant de
  <body> »). C'est un test corrigé, pas une tolérance.
- **M21 (bandeau dans `#form-bilan`)** est rouge par un `TypeError` dans l'étape qui suit
  N1, non par l'assertion « pas dans #form-bilan » de N5 : le double ne trouve le bandeau que
  s'il est enfant de `<body>`, il ne le trouve donc plus. La mutation est détectée ; le
  libellé de l'assertion précise n'est pas celui qui la détecte.
- **Ce qui n'est pas mis en échec ici :** la CI des sept jobs et Windows (rien n'est poussé) ;
  le rendu Chrome n'est pas une mutation : l'essai piloté est consigné plus bas.

## Rendu réel : Chrome piloté contre un vrai serveur en bac à sable

Essai joué une fois par l'implémenteur, **hors dépôt** (script dans le scratchpad de la
session, qui emprunte `outils/reference-visuelle/cdp.js`) : un bac à sable copié par
`git ls-files -z`, autorité et certificat fabriqués dans le bac, licence signée avec la clé
d'essai de `tests/outils/ed25519_essai.py` (aucune clé réelle), serveur lancé **dans le bac**
jamais depuis le dépôt ; Chrome 'headless=new' sous macOS, fenêtre 1 280 x 900, cache coupé,
erreurs de certificat ignorées. Ce n'est **pas** une tablette. Résultat, étape par étape :

```
Essai Chrome C8-T1a

1. mode exiger, abonnement terminé depuis 10 jours (grâce)
  OK   bandeau de grâce, 20 jours restants : « L'abonnement de ce poste a pris fin le 27 novembre 2026. L'export des bilans reste possible jusqu'au 27 décembre 2026 (21 jours). Prévenez le support pour le renouveler. »
  OK   bandeau premier enfant de <body>, hors de #form-bilan
  OK   l'export se fait en grâce : Bilan_2026-12-07_Essai-Grace.pdf
  OK   PDF valide, {"entete":"%PDF-","pages":3,"taille":662126,"dimensions":["2404","3528"]}
2. mode exiger, abonnement valide (10 jours)
  OK   aucun bandeau : #bandeau-licence n'existe pas dans le DOM
  OK   l'export se fait : Bilan_2026-12-07_Essai-Valide.pdf
  OK   PDF {"entete":"%PDF-","pages":3,"taille":661880,"dimensions":["2404","3528"]}
  OK   le PDF de la grâce a les mêmes pages (3) et dimensions d'image que celui de l'abonnement valide ; le bandeau n'y est pas
3. mode exiger, abonnement terminé depuis 40 jours (suspendu)
  OK   bandeau de suspension : « L'abonnement de ce poste a pris fin le 28 octobre 2026. L'export des nouveaux bilans est suspendu depuis le 27 novembre 2026. Vos bilans déjà produits ne sont pas touchés. Prévenez le support. »
  OK   message de refus : « L'abonnement de ce poste a pris fin le 28 octobre 2026 : l'export des nouveaux bilans est suspendu. Votre saisie est conservée, et les bilans déjà produits restent sur le PC et sur la tablette. Prévenez le support. »
  OK   aucun PDF déposé
  OK   file des dépôts inchangée (0 → 0)
  OK   la saisie est conservée dans le champ
  OK   le brouillon localStorage porte la saisie
  OK   le bouton d'export réapparaît
4. PC expiré mais tablette en retard de 60 jours : une seule horloge au-delà
  OK   bandeau « à vérifier » : « La licence de ce poste est à vérifier. L'export reste possible. Prévenez le support. »
  OK   l'export reste autorisé (une seule horloge) : Bilan_2026-10-08_Essai-UneHorloge.pdf
5. sans licence_mode (inactive), index.html
  OK   aucun élément #bandeau-licence
  OK   GET /licence : {"mode":"inactive","etat":"inactive","fin":null,"limite_export":null}
  OK   l'export se fait : Bilan_2026-12-07_Essai-Inactive.pdf
  OK   PDF {"entete":"%PDF-","pages":3,"taille":662225,"dimensions":["2404","3528"]}
5. sans licence_mode (inactive), index-v1.html
  OK   aucun élément #bandeau-licence
  OK   GET /licence : {"mode":"inactive","etat":"inactive","fin":null,"limite_export":null}
  OK   l'export se fait : Bilan_2026-12-07_Essai-Inactive.pdf
  OK   PDF {"entete":"%PDF-","pages":3,"taille":662225,"dimensions":["2404","3528"]}

Toutes les étapes tiennent.

--- avec le script.js de main (ESSAI_MAIN=1, scénario 5 seul) ---
Essai Chrome C8-T1a

5. sans licence_mode (inactive), index.html
  OK   aucun élément #bandeau-licence
  OK   GET /licence : {"mode":"inactive","etat":"inactive","fin":null,"limite_export":null}
  OK   l'export se fait : Bilan_2026-12-07_Essai-Inactive.pdf
  OK   PDF {"entete":"%PDF-","pages":3,"taille":662208,"dimensions":["2404","3528"]}
5. sans licence_mode (inactive), index-v1.html
  OK   aucun élément #bandeau-licence
  OK   GET /licence : {"mode":"inactive","etat":"inactive","fin":null,"limite_export":null}
  OK   l'export se fait : Bilan_2026-12-07_Essai-Inactive.pdf
  OK   PDF {"entete":"%PDF-","pages":3,"taille":662208,"dimensions":["2404","3528"]}

Toutes les étapes tiennent.
```

- Le bandeau de la grâce est le premier enfant de `<body>`, hors de `#form-bilan` ; le PDF
  exporté en grâce a **le même nombre de pages (3) et les mêmes dimensions d'image
  (2 404 x 3 528)** que celui exporté sous abonnement valide : le bandeau n'y entre pas.
  Les tailles diffèrent de quelques centaines d'octets (un export n'est pas déterministe).
- En état `inactive`, aucun élément `#bandeau-licence` n'existe, sur la page courante comme sur
  la fiche de secours (`index-v1.html`), et l'export donne 3 pages de mêmes dimensions.
- Le PDF de la fiche de secours, avec le `script.js` de `main` puis avec celui de la branche,
  est de 3 pages et de mêmes dimensions (taille à 0,03 % près) : l'état `inactive` ne le change pas.
- La capture de la grâce (`grace.png`) montre le bandeau dans la palette du cabinet, au-dessus de
  la barre d'outils. La suspension a été vue par le texte et par l'état du DOM ; la capture est
  dans le scratchpad, non versionnée.


## Boucle d'audit 1 : le refus caché derrière un nom neutre, et la séparation des clés

**Constat 1 (moyen).** G3 (AST) ne voit que les noms qui contiennent « licence » *dans*
`traiter_post` et `do_POST` : un refus placé derrière une méthode au nom neutre
(`abonnement_termine()`, qui lit `etat_licence_courant()`) lui échappait, et aucun test ne
postait un bilan en mode `exiger`. Réponse : `IntegrationDepotJamaisRefuse` (dans
`tests/test_licence_abonnement.py`), qui poste un vrai PDF à `/depot` dans un bac `BacDeLicence`
en mode `exiger`, dans les états `valide`, `grace`, `expiree`, `absente`, `invalide` (mal
signée et corrompue), plus `avertir` expirée, vérifie l'état annoncé par `/licence` avant de
poster, puis 200, `ok: true` et le fichier écrit **octet pour octet** dans `bilans/`. G3 reste
(elle attrape le nom évident) ; ce test voit le comportement.

**Constat 2 (faible).** Une clé de licence recopiée dans `cles_publication.json` ferait accepter
à `maj.py` les paquets qu'elle signe. `maj.py` ne lit toujours pas la licence (D-L1). Réponses :
`signer` refuse désormais toute clé dont la publique figure dans `serveur/cles_licence.json`, celui
du paquet **et** celui du dépôt de l'éditeur, quel que soit le nom du fichier de clé (une liste
illisible ne signe rien) ; et `SeparationDesClesVersionnees` vérifie, avec le code même du serveur
(`licence.charger_cles_licence`), que les listes **versionnées** (`git ls-files -z`) sont disjointes.
Aujourd'hui aucune de ces deux listes n'est versionnée (aucune clé réelle n'existe) : le test du dépôt
est donc vide de sujet, et ne vaut que par ses trois tests sur dépôt jetable (recouvrement refusé,
disjointes acceptées, liste illisible refusée) et par la mutation C3 ci-dessous.

Mutations, mêmes conditions que plus haut (clone sans `origin`, témoins avant/après rc=0, normal et
`-O`, restauration par `git checkout` et empreinte comparée) :

| Id | Mutation | Tests rouges (normal et `-O`, identiques) | rc | Restauration |
|---|---|---|---|---|
| A1 | `traiter_post` refuse en 400 via `abonnement_termine()` (états expiree, grace, absente, invalide) | `DepotJamaisRefuse.test_un_bilan_est_ecrit_dans_chaque_etat_en_mode_exiger`<br>`DepotJamaisRefuse.test_un_bilan_est_ecrit_en_mode_avertir_expire` | 1 | OK 96934eb94a44 témoins avant rc=0/0, après rc=0 |
| A1b | même refus, limité à `expiree` | `DepotJamaisRefuse.test_un_bilan_est_ecrit_dans_chaque_etat_en_mode_exiger`<br>`DepotJamaisRefuse.test_un_bilan_est_ecrit_en_mode_avertir_expire` | 1 | OK 96934eb94a44 témoins avant rc=0/0, après rc=0 |
| A1c | même refus, limité à `invalide` | `DepotJamaisRefuse.test_un_bilan_est_ecrit_dans_chaque_etat_en_mode_exiger` | 1 | OK 96934eb94a44 témoins avant rc=0/0, après rc=0 |
| A1d | même refus, limité à `grace` | `DepotJamaisRefuse.test_un_bilan_est_ecrit_dans_chaque_etat_en_mode_exiger` | 1 | OK 96934eb94a44 témoins avant rc=0/0, après rc=0 |
| A1e | même refus, limité à `absente` | `DepotJamaisRefuse.test_un_bilan_est_ecrit_dans_chaque_etat_en_mode_exiger` | 1 | OK 96934eb94a44 témoins avant rc=0/0, après rc=0 |
| B1 | `signer` : la clé inscrite dans `cles_licence.json` n'est plus refusée | `PaquetSigne.test_a16_signer_refuse_une_cle_inscrite_dans_les_cles_de_licence_du_depot`<br>`PaquetSigne.test_a16_signer_refuse_une_cle_inscrite_dans_les_cles_de_licence_du_paquet` | 1 | OK 6438bf7cd3ae témoins avant rc=0/0, après rc=0 |
| B2 | `signer` : la liste du dépôt n'est plus lue | `PaquetSigne.test_a16_signer_refuse_une_cle_inscrite_dans_les_cles_de_licence_du_depot` | 1 | OK 6438bf7cd3ae témoins avant rc=0/0, après rc=0 |
| B3 | `signer` : la liste du paquet n'est plus lue | `PaquetSigne.test_a16_signer_refuse_une_cle_inscrite_dans_les_cles_de_licence_du_paquet`<br>`PaquetSigne.test_a16_une_liste_de_licence_illisible_ne_signe_rien` | 1 | OK 6438bf7cd3ae témoins avant rc=0/0, après rc=0 |
| B4 | `signer` : une liste de licence illisible est ignorée | `PaquetSigne.test_a16_une_liste_de_licence_illisible_ne_signe_rien` | 1 | OK 6438bf7cd3ae témoins avant rc=0/0, après rc=0 |
| B5 | `signer` n'appelle plus la garde | `PaquetSigne.test_a16_signer_refuse_une_cle_inscrite_dans_les_cles_de_licence_du_depot`<br>`PaquetSigne.test_a16_signer_refuse_une_cle_inscrite_dans_les_cles_de_licence_du_paquet`<br>`PaquetSigne.test_a16_une_liste_de_licence_illisible_ne_signe_rien` | 1 | OK 6438bf7cd3ae témoins avant rc=0/0, après rc=0 |
| B6 | `_inspecter_archive` ne garde plus `cles_licence.json` du paquet | `PaquetSigne.test_a16_signer_refuse_une_cle_inscrite_dans_les_cles_de_licence_du_paquet`<br>`PaquetSigne.test_a16_une_liste_de_licence_illisible_ne_signe_rien` | 1 | OK 6438bf7cd3ae témoins avant rc=0/0, après rc=0 |
| C1 | `charger_cles_licence` ne croise plus avec la publication | `SeparationDesClesVersionnees.test_la_garde_mord_quand_les_deux_listes_versionnees_se_recouvrent` | 1 | OK 9aa4031c9517 témoins avant rc=0/0, après rc=0 |
| C3 | recouvrement **réellement versionné** : dans le clone, `serveur/cles_licence.json` et `serveur/cles_publication.json` partagent une clé, `git add -f` | `SeparationDesClesVersionnees.test_les_listes_versionnees_du_depot_sont_disjointes` (erreur `LicenceRefusee`) | 1 (normal) et 1 (`-O`) | `git rm --cached` et suppression, `git status` vide, témoin `SeparationDesClesVersionnees` OK |

- **A1 passe G3** : le tableau ne montre aucun test `Gardes` rouge pour A1, et c'est le point :
  seul le nouveau test comportemental la tue, dans chacun des quatre états pris isolément
  (A1b à A1e).
- Les mutations sont jouées sous 3.14 (les bacs exigent `cryptography`) ; les tests de `signer`
  lancent l'outil dans un dépôt jetable copié par `git ls-files -z`.
- **Retour arrière, fiche de l'éditeur :** `docs/cle-licence.md` §7 cite maintenant l'effacement ou le
  renommage de `licence-abonnement.json` (état `absente`, export libre, sans relance) comme geste le
  plus rapide ; `FicheDeLaCleDeLicence` reste verte.


## Revue 1 : `/licence` n'est pas une activité, et d'autres corrections

**Importants.**
- *Constat 2 de la revue (arrêt concerté).* `noter_activite` n'exemptait que `/sante` ; la page relit `/licence`
  chaque heure même en `inactive`, ce qui aurait repoussé indéfiniment le calme d'une mise à jour (`calme_minutes` ≥ 60).
  `/licence` est exemptée comme `/sante`. Tests : `test_la_releve_horaire_de_la_licence_ne_compte_pas` (suit le patron
  de `test_la_sonde_de_sante_ne_compte_pas` : `/licence`, avec requête ou fragment, ne note rien ; `/licences`, `/licence/`,
  `/Licence`, `/cabinet`, `/etat` notent) et `test_une_requete_licence_servie_ne_repousse_pas_le_calme` (`do_GET` réel,
  route réellement servie, corps lu : une exemption faite seulement dans `noter_activite` ne suffirait pas).
- *Constat 1 (versionner la liste de clés de licence).* `test_a_la_main_le_nom_du_fichier_est_une_constante_unique`
  exigeait l'absence de `serveur/cles_licence.json`, alors que la fiche (§4) demande de le versionner. Assertion retirée.
  **Éprouvé dans un clone sans `origin` où une `serveur/cles_licence.json` valide est commitée** : (a) l'ancienne
  assertion devient rouge (`True is not false : aucune clé de licence n'est versionnée`), la nouvelle verte ; (b) les
  modules `test_licence_abonnement`, `test_signer_paquet`, `test_paquet_signe`, `test_maj`, `test_scripts_installation`,
  `test_suites_node` : OK en normal et sous `-O` (487 tests) ; (c) `SeparationDesClesVersionnees` verte, et cette fois
  **sur un fichier réellement versionné**. L'épreuve a trouvé un second défaut, dans mes propres tests : le paquet
  réel porte alors déjà `serveur/cles_licence.json`, et trois tests `a16` en ajoutaient un second de même nom, que
  l'outil concatène (« Extra data »). Ils retirent désormais l'entrée existante avant d'ajouter la leur
  (`SANS_LISTE_DE_LICENCE`). La suite complète a aussi été jouée dans ce clone, liste versionnée (voir le compte rendu).

Mutations de la revue (mêmes conditions : clone sans `origin`, témoins avant/après rc=0, normal et `-O`, restauration comparée) :

| Id | Mutation | Tests rouges (normal et `-O`, identiques) | rc | Restauration |
|---|---|---|---|---|
| E1 | `noter_activite` n'exempte plus `/licence` (`!= "/sante"`) | `CompteursDeDepots.test_la_releve_horaire_de_la_licence_ne_compte_pas`<br>`CompteursDeDepots.test_une_requete_licence_servie_ne_repousse_pas_le_calme` | 1 | OK 31e987629e4a témoins avant rc=0/0, après rc=0 |
| E2 | `noter_activite` exempte par préfixe (`startswith(("/sante", "/licence"))`) | `CompteursDeDepots.test_la_releve_horaire_de_la_licence_ne_compte_pas`<br>`CompteursDeDepots.test_la_sonde_de_sante_ne_compte_pas` | 1 | OK 31e987629e4a témoins avant rc=0/0, après rc=0 |
| E3 | `repondre_licence` note elle-même l'activité (`marquer_activite()`) | `CompteursDeDepots.test_une_requete_licence_servie_ne_repousse_pas_le_calme` | 1 | OK 31e987629e4a témoins avant rc=0/0, après rc=0 |
| E4 | bandeau de suspension : retour à « suspendu depuis le <limite> » | `node tests/test_licence_navigateur.js` : assertion sur le texte de `BANDEAU_SUSPENDU` (étape qui suit N1, soit N2) | 1 | OK 50bded55cb0d témoins avant rc=0/0, après rc=0 |

- E3 n'est tuée que par le test de bout en bout : le test unitaire de `noter_activite` seul la laisserait vivre.
- E4 n'est pas un test de texte copié du code : la constante `BANDEAU_SUSPENDU` du test porte la phrase du contrat corrigé.

**Mineurs.**
- *`IntegrationDepotJamaisRefuse` : « Address already in use ».* Chaque bac est arrêté (`try/finally`, `bac.arreter()`)
  avant le suivant, comme le fait `test_i4_i2_chaque_etat_au_demarrage`. `port_libre()` (helper partagé de
  `test_integration.py`, non modifié) lie le port 0 puis le **rend** : entre ce rendu et le `bind` du serveur, ce port peut
  être pris, notamment comme port source d'une connexion sortante d'un autre serveur du même processus. Le risque ne
  disparaît donc pas, il rétrécit ; ni nouvelle tentative ni tolérance n'ont été ajoutées. Un test qui ne peut pas être
  éprouvé par mutation (flaky d'ordonnancement) : trois exécutions isolées vertes, la suite complète à relire en CI.
- *Texte de suspension.* « suspendu depuis le <limite> » avançait la suspension d'un jour : `<limite>` est le dernier jour
  d'export. Texte livré : « … est suspendu (dernier jour d'export : <limite>). Vos bilans déjà produits ne sont pas
  touchés. Prévenez le support. » Mis à jour : `script.js`, `test_licence_navigateur.js`, `Mode_emploi.md`, `USER-GUIDE.md`,
  écart noté en tête de `docs/contrats/C8-T1.md`.
- *Commentaire du test N7* : il annonçait « laisse exporter » alors que le test constate le refus ; corrigé.
- *`docs/architecture-serveur.md`* : « huit » → « sept » globales reliant Démarrage et Page d'état (seule `LICENCE_MODE`
  s'ajoute ; `LICENCE_CLIENT` n'est lue que par la section Licence) ; même correction dans la docstring de `serveur.py` ;
  paragraphe sur les `try` rewrappé ; l'exemption de `/licence` y est décrite (ligne `DERNIERE_ACTIVITE`), ainsi que dans
  `docs/mise-a-jour.md`.
- *README et guide anglais.* `README.md` : clé `licence_mode`, route authentifiée `GET /licence`, `licence-abonnement.json`
  dans les fichiers à ne jamais versionner, CSP de `/licence`. `docs/USER-GUIDE.md` (traduction de `Mode_emploi.md`) :
  le cadre « abonnement », la ligne « Licence » de la page d'état et le fichier à ne pas partager.
