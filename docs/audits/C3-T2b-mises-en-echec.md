# C3-T2b — journal des mises en échec

**Date :** 5 décembre 2026
**Branche :** `c3-t2b-reemission`, depuis `0b5a1b6` (contrat commité)
**Règle :** un garde-fou non mis en échec ne garde rien (`CLAUDE.md`). Chaque
mutation a son **témoin** (la même commande sur l'arbre sain, avant et après) et le
**code de retour du test lui-même**, lu à la sortie de la commande jouée seule :
aucun tube, aucun `$?` lu après autre chose.

## Méthode

- Chaque mutation se joue dans un **clone jetable qui n'est pas un dépôt Git** :
  copie de l'index par `git ls-files -z` (flux `tar --null -T -`), jamais `cp -r`.
  Il ne porte que ce qui est suivi : ni `config.json`, ni clé, ni journal, ni dossier
  des bilans, et **pas d'`origin`** (pas de `.git`). Aucune mutation n'a touché
  l'arbre de travail réel.
- Le harnais (`harnais.py`, `cloner.sh`) est **hors dépôt**, dans le dossier de
  session. Il refuse une mutation dont l'ancre ne figure pas exactement une fois,
  réécrit le fichier d'origine après chaque mutation et **compare les hachages
  SHA-256** avant et après (colonne « Restaurée »). Il lit le code de retour du
  sous-processus de test seul (`subprocess.run(...).returncode`).
- Chaque mutation est jouée **deux fois** : `python3 -m unittest <suites>` puis
  `python3 -O -m unittest <suites>`, au premier plan, Python 3.14.3 (celui du Mac qui
  a `cryptography` : le 3.9.6 du Mac ne l'a pas, et la moitié des tests de la
  réémission y est sautée).
- **Témoins sains** joués avant et après chaque série, en normal et sous `-O`.

## Lot A — `serveur/certificat.py` (`python3 -m unittest tests.test_certificat`)

- TEMOIN-AVANT (normal) : rc=0, Ran 80 tests in 4.677s ; OK
- TEMOIN-AVANT (-O) : rc=0, Ran 80 tests in 4.317s ; OK
- TEMOIN-APRES (normal) : rc=0, Ran 80 tests in 4.171s ; OK
- TEMOIN-APRES (-O) : rc=0, Ran 80 tests in 3.691s ; OK

| # | Mutation | Tests rouges (normal) | Normal | `-O` | Restaurée |
|---|---|---|---|---|---|
| MA1 | Aveuglement retiré : `_exponentiation_privee(m, d, n)` | `test_l_exponentiation_privee_ne_recoit_jamais_le_message`, `test_un_r_non_inversible_est_retire` | rc=1 | rc=1 (2 rouges) | oui (hachage identique) |
| MA2 | Vérification avant usage retirée (`if False:`) | `test_la_verification_se_fait_avec_la_cle_publique_donnee`, `test_une_faute_de_calcul_est_refusee_et_rien_n_est_rendu` | rc=1 | rc=1 (2 rouges) | oui (hachage identique) |
| MA3 | Vérification avec le `n, e` de la clé privée au lieu de `autorite.crt` | `test_la_verification_se_fait_avec_la_cle_publique_donnee` | rc=1 | rc=1 (1 rouges) | oui (hachage identique) |
| MA4 | Un octet des extensions modifié dans la recopie (`localhost` du SAN) | `test_cryptography_relit_le_certificat_neuf`, `test_les_champs_recopies_le_sont_a_l_octet`, `test_une_extension_inconnue_passe_intacte` | rc=1 | rc=1 (3 rouges) | oui (hachage identique) |
| MA5 | Série de l'ancien reprise | `test_cryptography_relit_le_certificat_neuf`, `test_la_serie_est_neuve_non_nulle_et_differente`, `test_un_generateur_defaillant_est_refuse_sans_boucle_infinie`, `test_une_serie_au_bit_de_poids_fort_pose_garde_un_entier_positif`, `test_une_serie_nulle_ou_egale_a_l_ancienne_est_retiree` | rc=1 | rc=1 (5 rouges) | oui (hachage identique) |
| MA6 | Lecteur PEM qui accepte une chaîne (le contrôle « rien autour » retiré) | `test_du_texte_hors_du_bloc_est_refuse`, `test_lecture_chaine_de_deux_certificats_et_longueur_non_minimale`, `test_un_second_bloc_d_un_autre_type_est_refuse`, `test_une_chaine_de_deux_certificats_est_refusee`, `test_une_chaine_de_deux_cles_est_refusee` | rc=1 | rc=1 (5 rouges) | oui (hachage identique) |
| MA7 | Dernier octet du préfixe DigestInfo modifié (`…0420` → `…0421`) | `test_aucune_socket_n_est_ouverte`, `test_la_signature_est_celle_de_cryptography_en_2048_et_4096`, `test_la_signature_est_verifiee_par_la_cle_publique_de_l_autorite`, `test_la_signature_se_verifie_et_a_la_longueur_du_module`, `test_le_certificat_neuf_est_accepte`, `test_le_lecteur_strict_relit_le_certificat_neuf` | rc=1 | rc=1 (6 rouges) | oui (hachage identique) |
| MA8 | Oracle sans comparaison à `der_attendu` | `test_un_der_attendu_different_est_refuse` | rc=1 | rc=1 (1 rouges) | oui (hachage identique) |
| MA9 | `__repr__` de `CleRSA` retiré (repr par défaut) | `test_le_repr_et_le_str_ne_montrent_aucun_chiffre_de_la_cle` | rc=1 | rc=1 (1 rouges) | oui (hachage identique) |
| MA9b | `__repr__` de `CleRSA` qui liste `n`, `e`, `d` | `test_le_repr_et_le_str_ne_montrent_aucun_chiffre_de_la_cle` | rc=1 | rc=1 (1 rouges) | oui (hachage identique) |

MA9 et MA9b sont deux formes de la même mutation : le `repr` par défaut ne montre
aucun chiffre (`<certificat.CleRSA object at 0x…>`), c'est donc l'**égalité exacte**
à `CleRSA(<masquée>)` qui le fait rougir ; MA9b est la forme qui fuirait vraiment.

## Lot B — `serveur/serveur.py` (`python3 -m unittest tests.test_reemission tests.test_negociation_tls`)

Témoins sains de la série (94 tests, avant puis après, avant la correction de MB9) :

- TEMOIN-AVANT (normal) : rc=0, Ran 94 tests in 29.025s ; OK
- TEMOIN-AVANT (-O) : rc=0, Ran 94 tests in 31.066s ; OK
- TEMOIN-APRES (normal) : rc=0, Ran 94 tests in 29.793s ; OK
- TEMOIN-APRES (-O) : rc=0, Ran 94 tests in 30.638s ; OK

> **Une survivante à la première série : MB9.** `str(erreur)` ajouté au détail du
> dernier `except Exception` de `reemettre_si_due` laissait les 94 tests verts : les
> exceptions imprévues de mes tests étaient toutes rattrapées plus bas, dans
> `_reemettre_certificat`, et ne remontaient jamais jusqu'à ce filet. Le test
> `test_une_exception_hors_des_etapes_nommees_devient_inattendue` (commit `300f489`)
> y envoie trois fautes qui le traversent (`empreinte_certificat`,
> `echeance_certificat`, `_ecrire_certificat_neuf`). MB9 est rejouée sur le dépôt
> corrigé ; la ligne du tableau est celle de cette seconde passe (95 tests), les
> autres lignes celles de la première (le correctif n'a ajouté qu'un test).
> Témoins de la seconde passe :

- TEMOIN-AVANT (normal) : rc=0, Ran 95 tests in 30.450s ; OK
- TEMOIN-AVANT (-O) : rc=0, Ran 95 tests in 31.227s ; OK
- TEMOIN-APRES (normal) : rc=0, Ran 95 tests in 31.453s ; OK
- TEMOIN-APRES (-O) : rc=0, Ran 95 tests in 30.161s ; OK

| # | Mutation | Tests rouges (normal) | Normal | `-O` | Restaurée |
|---|---|---|---|---|---|
| MB1 | Bascule sans `verifier_par_ssl` (l'appel de l'oracle retiré) | `test_fichier_change_entre_l_oracle_et_la_bascule`, `test_l_oracle_est_appele_avec_la_vraie_cle_la_fabrique_unique_et_le_der`, `test_la_cle_de_l_autorite_n_est_plus_referencee_apres_l_appel`, `test_le_neuf_est_efface_dans_tous_les_echecs`, `test_oracle_en_echec`, `test_un_echec_est_retente_au_passage_suivant` | rc=1 | rc=1 (6 rouges) | oui (hachage identique) |
| MB2 | Second contrôle d'empreinte (étape 9, juste avant `os.replace`) retiré | `test_fichier_change_entre_l_oracle_et_la_bascule` | rc=1 | rc=1 (1 rouges) | oui (hachage identique) |
| MB3 | Mémoire échangée avant `os.replace` | `test_ecriture_du_remplacement_refusee`, `test_le_disque_d_abord_la_memoire_ensuite`, `test_rechargement_refuse_apres_la_bascule_disque` | rc=1 | rc=1 (3 rouges) | oui (hachage identique) |
| MB4 | `get_request` rend la socket brute quand `contexte_tls` vaut `None` | `test_sans_contexte_la_socket_est_fermee_et_une_oserror_levee` | rc=1 | rc=1 (1 rouges) | oui (hachage identique) |
| MB5 | `get_request` avec `do_handshake_on_connect=True` | `test_aucune_negociation_dans_get_request`, `test_connexion_muette_fermee_au_delai`, `test_connexion_muette_ne_bloque_ni_depot_ni_sante`, `test_enveloppe_la_connexion_sans_negocier`, `test_goutte_a_goutte_ferme_au_delai`, `test_requete_en_clair_refusee` | rc=1 | rc=1 (6 rouges) | oui (hachage identique) |
| MB6 | Fabrique de contexte sans ALPN | `test_adresse_changee_et_a_renouveler_tentative_au_san_inchange`, `test_alpn_http11`, `test_declencheurs_selon_l_echeance`, `test_deux_passages_la_seconde_n_a_plus_rien_a_faire`, `test_ecriture_de_la_copie_precedente_refusee`, `test_ecriture_du_remplacement_refusee`, `test_fichier_change_entre_l_oracle_et_la_bascule`, `test_l_oracle_est_appele_avec_la_vraie_cle_la_fabrique_unique_et_le_der`, `test_la_cle_de_l_autorite_est_ouverte_une_fois_et_cle_pem_jamais`, `test_la_cle_de_l_autorite_n_est_plus_referencee_apres_l_appel`, `test_la_decision_ne_touche_pas_a_l_adresse_meme_si_elle_leve`, `test_la_veille_ecrit_valide_apres_la_reemission`, `test_le_disque_d_abord_la_memoire_ensuite`, `test_le_journal_technique_reel_ne_recoit_que_le_detail_ferme`, `test_le_mode_du_fichier_est_celui_de_l_ancien`, `test_le_neuf_est_apparie_a_la_cle_et_signe_par_l_autorite`, `test_rechargement_refuse_apres_la_bascule_disque`, `test_reussite_a_sept_jours`, `test_sans_coupure_une_connexion_d_avant_la_bascule_est_servie`, `test_un_certificat_a_sept_jours_est_renouvele_sans_intervention`, `test_un_echec_est_retente_au_passage_suivant`, `test_un_neuf_laisse_par_une_tentative_precedente_est_ecrase`, `test_un_remplacement_refuse_puis_accepte_est_repris` | rc=1 | rc=1 (23 rouges) | oui (hachage identique) |
| MB7 | Déclenchement aussi sur `adresse changée` (`verdict_adresse` dans la décision) | `test_adresse_changee_et_echeance_valide_aucune_tentative`, `test_declencheurs_selon_l_echeance`, `test_deux_passages_la_seconde_n_a_plus_rien_a_faire`, `test_la_decision_ne_consulte_jamais_l_adresse`, `test_une_echeance_inconnue_ne_declenche_rien`, `test_une_echeance_lointaine_n_ouvre_pas_la_cle_de_l_autorite` | rc=1 | rc=1 (6 rouges) | oui (hachage identique) |
| MB8 | `try` de la réémission fusionné avec celui de la veille | `test_chacun_des_trois_peut_lever_sans_empecher_les_deux_autres`, `test_trois_try_independants_dans_le_source` | rc=1 | rc=1 (2 rouges) | oui (hachage identique) |
| MB9 | `str(erreur)` ajouté au détail d'échec (dernier filet, `etape=inattendue <texte>`) | `test_une_exception_hors_des_etapes_nommees_devient_inattendue` | rc=1 | rc=1 (1 rouges) | oui (hachage identique) |
| MB10 | Interrupteur ignoré (`if True:` à la place de `config.get(...) is True`) | `test_interrupteur_a_false_aucune_reemission`, `test_seul_true_active` | rc=1 | rc=1 (2 rouges) | oui (hachage identique) |
| MB11 | `CERTIFICAT_CHARGE` muté en place (`charge.update(...)`) au lieu d'être réaffecté | `test_reussite_a_sept_jours` | rc=1 | rc=1 (1 rouges) | oui (hachage identique) |
| MB12 | `import certificat` remonté au niveau du module | `test_aucun_import_de_certificat_au_niveau_du_module`, `test_module_absent_le_serveur_demarre_et_la_ligne_dit_module` | rc=1 | rc=1 (2 rouges) | oui (hachage identique) |
| MBb1 | Bonus : contrôle d'empreinte d'entrée (étape 5) retiré | `test_fichier_change_en_entree` | rc=1 | rc=1 (1 rouges) | oui (hachage identique) |
| MBb2 | Bonus : refus `horloge` retiré | `test_horloge_invraisemblable` | rc=1 | rc=1 (1 rouges) | oui (hachage identique) |
| MBb3 | Bonus : `.neuf.pem` plus effacé quand la bascule n'a pas eu lieu | `test_ecriture_de_la_copie_precedente_refusee`, `test_ecriture_du_remplacement_refusee`, `test_fichier_change_entre_l_oracle_et_la_bascule`, `test_le_neuf_est_efface_dans_tous_les_echecs`, `test_oracle_en_echec` | rc=1 | rc=1 (5 rouges) | oui (hachage identique) |
| MBb4 | Bonus : réémission après la veille dans le fil | `test_la_veille_ecrit_valide_apres_la_reemission`, `test_trois_appels_dans_l_ordre_entretien_reemission_veille`, `test_trois_try_independants_dans_le_source`, `test_un_certificat_a_sept_jours_est_renouvele_sans_intervention` | rc=1 | rc=1 (4 rouges) | oui (hachage identique) |
| MBb5 | Bonus : `contexte_tls` lu AVANT `accept()` dans `get_request` | `test_le_contexte_est_relu_apres_accept` | rc=1 | rc=1 (1 rouges) | oui (hachage identique) |
| MBb6 | Bonus : `premier_delai` non passé au fil | `test_le_demarrage_du_fil_passe_le_premier_passage`, `test_module_absent_le_serveur_demarre_et_la_ligne_dit_module`, `test_sans_coupure_une_connexion_d_avant_la_bascule_est_servie`, `test_un_certificat_a_sept_jours_est_renouvele_sans_intervention` | rc=1 | rc=1 (4 rouges) | oui (hachage identique) |
| MBb7 | Bonus : `valide` ajouté aux échéances à réémettre | `test_adresse_changee_et_echeance_valide_aucune_tentative`, `test_declencheurs_selon_l_echeance`, `test_deux_passages_la_seconde_n_a_plus_rien_a_faire`, `test_les_echeances_a_reemettre_sont_celles_de_la_fenetre`, `test_un_certificat_a_trente_et_un_jours_n_est_pas_touche`, `test_une_echeance_lointaine_n_ouvre_pas_la_cle_de_l_autorite` | rc=1 | rc=1 (6 rouges) | oui (hachage identique) |
| MBb8 | Bonus : copie `.precedent.pem` retirée | `test_declencheurs_selon_l_echeance`, `test_deux_passages_la_seconde_n_a_plus_rien_a_faire`, `test_ecriture_de_la_copie_precedente_refusee`, `test_rechargement_refuse_apres_la_bascule_disque`, `test_reussite_a_sept_jours`, `test_un_certificat_a_sept_jours_est_renouvele_sans_intervention` | rc=1 | rc=1 (6 rouges) | oui (hachage identique) |
| MBb9 | Bonus : `del cle_autorite` retiré | `test_la_cle_de_l_autorite_n_est_plus_referencee_apres_l_appel` | rc=1 | rc=1 (1 rouges) | oui (hachage identique) |
| MBb10 | Bonus : l'import paresseux ne rattrape plus que `ImportError` (module cassé) | `test_module_casse_a_l_import` | rc=1 | rc=1 (1 rouges) | oui (hachage identique) |

Les lignes « Bonus » ne sont pas au contrat : ce sont dix autres gardes du lot B,
éprouvées avec le même harnais.

## M5g — rejeu de la mutation de C3-T2a (`python3 -m unittest tests.test_veille_certificat`)

- TEMOIN-AVANT (normal) : rc=0, Ran 45 tests in 7.797s ; OK
- TEMOIN-AVANT (-O) : rc=0, Ran 45 tests in 7.014s ; OK
- TEMOIN-APRES (normal) : rc=0, Ran 45 tests in 8.028s ; OK
- TEMOIN-APRES (-O) : rc=0, Ran 45 tests in 8.893s ; OK

| # | Mutation | Tests rouges (normal) | Normal | `-O` | Restaurée |
|---|---|---|---|---|---|
| M5g | Rejeu de C3-T2a : `with _verrou_veille:` devient `if True:` (le fil change d'ordre, `CERTIFICAT_CHARGE` est réaffecté en service) | `test_des_appels_simultanes_ne_doublent_pas_la_premiere_ligne` | rc=1 | rc=1 (1 rouges) | oui (hachage identique) |

M5g reste rouge, comme le contrat l'exige : `test_des_appels_simultanes_ne_doublent_pas_la_premiere_ligne`
voit toujours deux fils écrire la première ligne sans le verrou.

## Corrections demandées par l'audit (horloge, lien du temporaire, console, noms dérivés)

Commits `28139c3` (code et tests) et `fcfaa91` (documents). Mêmes règles : clone jetable
copié par `git ls-files -z` (sans `.git`, donc sans `origin`), normal puis `-O`, hachage
avant et après, témoin avant et après, sur `python3 -m unittest tests.test_reemission
tests.test_certificat` (182 tests).

- TEMOIN-AVANT (normal) : rc=0, Ran 182 tests in 32.146s ; OK
- TEMOIN-AVANT (-O) : rc=0, Ran 182 tests in 33.747s ; OK
- TEMOIN-APRES (normal) : rc=0, Ran 182 tests in 33.062s ; OK
- TEMOIN-APRES (-O) : rc=0, Ran 182 tests in 33.942s ; OK

| # | Mutation | Tests rouges (normal) | Normal | `-O` | Restaurée |
|---|---|---|---|---|---|
| MC1 | Second déclencheur retiré : `pas_encore_valide` toujours faux | `test_la_reemission_pour_pas_encore_valide_ne_se_repete_pas`, `test_un_certificat_pas_encore_valide_est_reemis_une_fois_l_heure_corrigee`, `test_un_certificat_pas_encore_valide_est_repare_seul`, `test_une_horloge_revenue_avant_l_autorite_ne_fait_rien_d_irreparable` | rc=1 | rc=1 (4 rouges) | oui (hachage identique) |
| MC2 | Comparaison inversée : `valide_depuis < maintenant` | `test_adresse_changee_et_echeance_valide_aucune_tentative`, `test_declencheurs_selon_l_echeance`, `test_deux_passages_la_seconde_n_a_plus_rien_a_faire`, `test_la_reemission_pour_pas_encore_valide_ne_se_repete_pas`, `test_un_certificat_a_trente_et_un_jours_n_est_pas_touche`, `test_un_certificat_deja_commence_et_valide_ne_declenche_rien`, `test_un_certificat_pas_encore_valide_est_reemis_une_fois_l_heure_corrigee`, `test_un_certificat_pas_encore_valide_est_repare_seul`, `test_une_echeance_lointaine_n_ouvre_pas_la_cle_de_l_autorite`, `test_une_horloge_revenue_avant_l_autorite_ne_fait_rien_d_irreparable` | rc=1 | rc=1 (10 rouges) | oui (hachage identique) |
| MC3 | `valide_depuis` de l'ancien conservé après la réémission (état chargé non relu) | `test_la_reemission_pour_pas_encore_valide_ne_se_repete_pas`, `test_un_certificat_pas_encore_valide_est_reemis_une_fois_l_heure_corrigee` | rc=1 | rc=1 (2 rouges) | oui (hachage identique) |
| MC4 | `charger_certificat` ne lit plus le début (`valide_depuis=None`, ni au démarrage ni après) | `test_la_reemission_pour_pas_encore_valide_ne_se_repete_pas`, `test_un_certificat_deja_commence_et_valide_ne_declenche_rien`, `test_un_certificat_pas_encore_valide_est_reemis_une_fois_l_heure_corrigee`, `test_un_certificat_pas_encore_valide_est_repare_seul`, `test_une_horloge_revenue_avant_l_autorite_ne_fait_rien_d_irreparable` | rc=1 | rc=1 (5 rouges) | oui (hachage identique) |
| MC5 | Le déclencheur ne vérifie plus que l'échéance est lisible (`expire_le` vide) | `test_une_echeance_inconnue_ne_declenche_pas_meme_pas_encore_valide` | rc=1 | rc=1 (1 rouges) | oui (hachage identique) |
| MC6 | Refus d'une horloge antérieure à l'autorité retiré (`if False:`) | `test_la_borne_est_le_debut_de_l_autorite`, `test_une_horloge_anterieure_a_l_autorite_est_refusee`, `test_une_horloge_revenue_avant_l_autorite_ne_fait_rien_d_irreparable` | rc=1 | rc=1 (3 rouges) | oui (hachage identique) |
| MC7 | Refus comparé au début reculé d'un jour (`debut`) au lieu de `maintenant` | `test_la_borne_est_le_debut_de_l_autorite`, `test_sans_coupure_une_connexion_d_avant_la_bascule_est_servie`, `test_un_certificat_a_sept_jours_est_renouvele_sans_intervention`, `test_un_certificat_pas_encore_valide_est_repare_seul` | rc=1 | rc=1 (4 rouges) | oui (hachage identique) |
| MC8 | Temporaire de nouveau ouvert en `O_TRUNC`, sans `unlink` préalable (à travers un lien) | `test_l_ecriture_du_neuf_est_exclusive`, `test_un_lien_pendant_est_remplace_sans_creer_sa_cible`, `test_un_lien_preexistant_vers_la_cle_n_ecrase_pas_la_cle`, `test_un_lien_vers_un_fichier_temoin_laisse_le_temoin_intact` | rc=1 | rc=1 (4 rouges) | oui (hachage identique) |
| MC9 | `unlink` du résidu retiré (`O_EXCL` seul) | `test_un_lien_pendant_est_remplace_sans_creer_sa_cible`, `test_un_lien_preexistant_vers_la_cle_n_ecrase_pas_la_cle`, `test_un_lien_vers_un_fichier_temoin_laisse_le_temoin_intact`, `test_un_neuf_laisse_par_une_tentative_precedente_est_ecrase` | rc=1 | rc=1 (4 rouges) | oui (hachage identique) |
| MC10 | `O_EXCL` remplacé par `O_TRUNC` (l'`unlink` reste) : seul le test `ast` le voit, le comportement est le même | `test_l_ecriture_du_neuf_est_exclusive` | rc=1 | rc=1 (1 rouges) | oui (hachage identique) |
| MC11 | Garde des noms dérivés retirée (`if False:`) | `test_un_nom_derive_egal_a_la_cle_est_refuse_avant_toute_lecture`, `test_un_nom_derive_egal_a_un_fichier_de_l_autorite_est_refuse` | rc=1 | rc=1 (2 rouges) | oui (hachage identique) |
| MC12 | Garde des noms dérivés limitée à `cle.pem` (les fichiers de l'autorité n'y sont plus) | `test_un_nom_derive_egal_a_un_fichier_de_l_autorite_est_refuse` | rc=1 | rc=1 (1 rouges) | oui (hachage identique) |
| MC13 | Console : `reemission_active=True` en dur (réglage `false` ignoré) | `test_demarrer_passe_l_etat_de_la_reemission_a_l_avertissement` | rc=1 | rc=1 (1 rouges) | oui (hachage identique) |
| MC14 | Console : retour à « le réémettre sans attendre » | `test_reemission_active_la_phrase_dit_que_le_serveur_reemet_seul` | rc=1 | rc=1 (1 rouges) | oui (hachage identique) |

MC10 est la seule mutation qu'un test de comportement ne peut pas voir : avec l'`unlink`
préalable, `O_TRUNC` et `O_EXCL` ne diffèrent plus. Le test `ast`
`test_l_ecriture_du_neuf_est_exclusive` la garde ; MC8 et MC9 gardent le comportement.

## Correction de revue : `/etat` quand `reemission_automatique` vaut `false`

Jeton fermé `desactivee` ajouté à `RESULTATS_REEMISSION` (posé par `demarrer()` quand le
réglage n'est pas `true`, jamais écrit dans `technique.log`), table
`EXPLICATIONS_ECHEANCE_MANUELLE` (une phrase par échéance de `ECHEANCES_A_REEMETTRE`, avec sa
garde de module) et fonction `explication_echeance`. Mêmes règles : clone jetable copié par
`git ls-files -z` (sans `.git`, donc sans `origin`, sans aucun fichier du cabinet), mutation
d'un seul motif de `serveur/serveur.py` à la fois, normal puis `python3 -O`, fichier restauré
par le script (`cmp` avec le dépôt identique ensuite), sur `python3 -m unittest
test_reemission test_veille_certificat test_serveur` (313 tests).

- TEMOIN (normal) : rc=0, Ran 313 tests ; OK
- TEMOIN (-O) : rc=0, Ran 313 tests ; OK

| # | Mutation | Tests rouges (normal) | Normal | `-O` | Restaurée |
|---|---|---|---|---|---|
| MD1 | `explication_echeance` ignore le réglage (`if False and …`) | `test_reemission_desactivee_la_page_renvoie_au_geste_manuel` | rc=1 | rc=1 (3 rouges, sous-tests) | oui (`cmp` identique) |
| MD2 | `demarrer()` ne pose plus `desactivee` (`pass`) | `test_le_reglage_a_false_pose_le_jeton_desactivee`, `test_interrupteur_a_false_aucune_reemission` | rc=1 | rc=1 (2 rouges) | oui (`cmp` identique) |
| MD3 | La page lit `EXPLICATIONS_ECHEANCE` directement, sans la fonction | `test_reemission_desactivee_la_page_renvoie_au_geste_manuel` | rc=1 | rc=1 (3 rouges, sous-tests) | oui (`cmp` identique) |
| MD4 | Condition inversée (`reemission != "desactivee"`) : la phrase manuelle sort quand la réémission est active | `test_html_dit_chaque_echeance`, `test_reemission_active_la_page_ne_change_pas`, `test_reemission_desactivee_la_page_renvoie_au_geste_manuel` | rc=1 | rc=1 (15 rouges, sous-tests) | oui (`cmp` identique) |
| MD5 | `expire` oublié (seules `a-renouveler` et `urgent` passent au geste manuel) | `test_reemission_desactivee_la_page_renvoie_au_geste_manuel` (sous-test `expire`) | rc=1 | rc=1 (1 rouge) | oui (`cmp` identique) |
| MD6 | `desactivee` aussi écrit dans `technique.log` (`resultat=desactivee`) | `test_interrupteur_a_false_aucune_reemission` | rc=1 | rc=1 (1 rouge) | oui (`cmp` identique) |
| MD7 | Garde de module de `EXPLICATIONS_ECHEANCE_MANUELLE` retirée (`if False:`) | `test_les_explications_manuelles_sont_gardees` | rc=1 | rc=1 (1 rouge) | oui (`cmp` identique) |
| MD8 | Phrase de la ligne « Réémission du certificat » remplacée par « aucune réémission n'a été nécessaire… » pour `desactivee` | `test_reemission_desactivee_la_page_renvoie_au_geste_manuel`, `test_interrupteur_a_false_aucune_reemission` | rc=1 | rc=1 (4 rouges, sous-tests) | oui (`cmp` identique) |

Aucune survivante. Le témoin « réglage à `true` inchangé » est `test_reemission_active_la_page_ne_change_pas`
(rouge sous MD4) ; l'effet bout en bout, sur un vrai serveur démarré avec `false`, est
`test_interrupteur_a_false_aucune_reemission` (JSON, page, `technique.log` sans `desactivee`).
