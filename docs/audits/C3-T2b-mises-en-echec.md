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
