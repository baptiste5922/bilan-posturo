# C3-T3d2 — mises en échec

**Statut au 20 décembre 2026 : parties pures COMPLÈTES ; lignes Windows à lire sur la CI** (voir la
dernière section). Chaque mutation a été jouée dans **une copie jetable par `git ls-files -z`**
(dépôt Git neuf, sans origine, dans le dossier de travail de l'implémenteur), le fichier étant
**restauré octet pour octet** après chaque cas. Chaque cas a un **témoin** (la même épreuve, non
mutée, rendue verte) et se joue sous **quatre interpréteurs** : Python 3.14 et 3.9.6 (celui du Mac,
dans un environnement virtuel jetable portant `cryptography` 51.0.1, car le 3.9.6 d'Apple n'en a pas),
chacun avec et sans `-O`. Verdict « OK » : témoin vert **et** muté rouge. 80 exécutions, 0 anomalie
au final (douze premières exécutions signalées « anomalie » : le harnais ne faisait pas de la copie
un dépôt Git, ce dont `GenerateurEnProcessusAPart` et un test de « dépôt lui-même » ont besoin ;
elles ont été rejouées après correction du harnais, toutes « OK »).

| Id | Mutation | Épreuve qui rougit | 3.14 | 3.14 `-O` | 3.9.6 | 3.9.6 `-O` |
|---|---|---|---|---|---|---|
| M-d2.1 | contraintes de nom retirées de `creer_autorite` (`if CONTRAINTES_DE_NOM:` → `if False:`) | `GenererAutorite.test_une_autorite_neuve_porte_une_contrainte_de_nom_critique` | rouge | rouge | rouge | rouge |
| M-d2.2 | refus des adresses hors plages retiré de `noms_alternatifs` | `GenererAutorite.test_une_adresse_publique_est_refusee_et_ne_laisse_rien` | rouge | rouge | rouge | rouge |
| M-d2.3 | comparaison de l'empreinte d'une roue retirée | `CertificatDuPosteNu.test_une_empreinte_fausse_refuse_sans_rien_extraire` | rouge | rouge | rouge | rouge |
| M-d2.3b | un fichier en trop dans `fournitures\roues` toléré | `…test_un_fichier_en_trop_refuse` | rouge | rouge | rouge | rouge |
| M-d2.3c | filtre des noms de membre ET contrôle de contenance retirés (les deux barrières, ensemble : une seule retirée ne rougit rien, c'est voulu) | `…test_un_membre_qui_sort_du_dossier_refuse` | rouge | rouge | rouge | rouge |
| M-d2.3d | écrasement toléré (`xb` → `wb`) | `…test_un_fichier_ecrit_deux_fois_refuse_au_lieu_d_ecraser` | rouge | rouge | rouge | rouge |
| M-d2.3e | lien symbolique dans une roue toléré | `…test_un_lien_symbolique_dans_une_roue_refuse` | rouge | rouge | rouge | rouge |
| M-d2.4 | extraction dans `%TEMP%` (`tempfile.mkdtemp`) au lieu de la racine | `…test_le_dossier_temporaire_est_a_la_racine_et_jamais_dans_temp` et `…test_la_fonction_ne_passe_jamais_par_le_dossier_temporaire_du_systeme` (garde sur l'arbre syntaxique) | rouge (2) | rouge (2) | rouge (2) | rouge (2) |
| M-d2.4b | droits du dossier d'extraction non jugés | `…test_un_dossier_dont_les_droits_sont_en_trop_est_refuse_avant_toute_extraction` | rouge | rouge | rouge | rouge |
| M-d2.5 | `finally` de nettoyage retiré | `…test_le_dossier_est_efface_meme_si_le_generateur_leve`, `…_apres_un_delai_depasse` | rouge (2) | rouge (2) | rouge (2) | rouge (2) |
| M-d2.5b | un dossier qui ne s'efface pas n'est plus un refus | `…test_un_dossier_qui_ne_s_efface_pas_est_un_refus_et_non_un_succes` | rouge | rouge | rouge | rouge |
| M-d2.8 | le générateur est celui du dossier du module et non de la racine donnée | `…test_le_generateur_lance_est_celui_de_la_racine_donnee` | rouge | rouge | rouge | rouge |
| M-d2.9 | le fils sans `-I` | `GenerateurEnProcessusAPart` (`PYTHONPATH` du poste pris en compte) | rouge | rouge | rouge | rouge |
| M-d2.10 | dossier des roues **en tête** de `sys.path` | `GenerateurEnProcessusAPart` et la garde du programme du fils | rouge | rouge | rouge | rouge |
| M-d2.11 | le certificat en place n'est jamais conservé | `…test_un_certificat_en_place_pour_cette_adresse_est_conserve` | rouge | rouge | rouge | rouge |
| M-d2.11b | conservé sans regarder ni l'adresse ni l'échéance | `…test_ce_qui_ne_permet_pas_de_conserver_refabrique` | rouge | rouge | rouge | rouge |
| M-d2.12 | l'adresse répétée dans le refus | `…test_un_echec_du_generateur_ne_repete_pas_l_adresse` | rouge | rouge | rouge | rouge |
| M-d2.13 | `refuser_hors_cabinet` retiré de `certificat` | `CommandesAEffetRefuseesHorsCabinet` (3 épreuves) | rouge | rouge | rouge | rouge |
| M-d2.14 | `preparer-poste.ps1` : `LocalMachine\Root` → `CurrentUser\Root` | `PreparationDuPoste` (2 épreuves, garde statique) | rouge | rouge | rouge | rouge |
| M-d2.15 | `preparer-poste.ps1` : étape 7 (seconde protection) retirée | `PreparationDuPoste` (2 épreuves : ordre protection → certificat → protection → import) | rouge | rouge | rouge | rouge |

Le harnais (copie, mutation, témoin, restauration) et la liste exacte des remplacements sont des
fichiers de travail hors dépôt ; chaque ligne ci-dessus se rejoue en remplaçant le fragment indiqué
dans une copie jetable.

## Ce que la CI Windows a trouvé avant toute mutation

Trois défauts réels, révélés par le premier passage de la CI Windows (run 50662541334), que ni le
Mac ni les parties pures ne pouvaient voir :

1. **`zipfile` réécrit l'antislash en barre dans `ZipInfo.filename` sous Windows** (le piège du
   fichier `CLAUDE.md`, « Paquet signé »). Un membre `a\b` d'une roue passait pour un séparateur : le
   filtre de `membre_de_roue_sur` ne le voyait pas. Corrigé : on juge `orig_filename`
   (`test_chaque_forme_de_chemin_interdit_refuse`, sous-épreuve « antislash »).
2. **Défaut hérité de d1 : `-ArreterApres` valait 0**, soit le numéro de la première étape. Lancé
   sans argument, `preparer-poste.ps1` s'arrêtait après l'étape 0. Les tests de d1 le lançaient
   toujours avec `-ArreterApres 2` et ne l'ont jamais vu ; c'est d2, qui lance les étapes 0 à 9 sans
   arrêt, qui l'a révélé. Défaut ramené à -1, et la garde statique exige désormais cette valeur.
3. **`fournitures.verifier`** compte les roues absentes : le test d1 « empreinte altérée → 1 » doit
   désormais construire un bac qui porte les roues.

## Limites connues des épreuves

- **LibreSSL** (le Python d'Apple) refuse toute chaîne dont l'autorité porte une contrainte de noms IP,
  même la plus simple : mesuré le 20 décembre avec quatre jeux de plages. Les trois épreuves qui
  jugent le comportement du client TLS sous contrainte sautent donc sous LibreSSL ; elles sont jugées
  par OpenSSL sur les trois systèmes de la CI. Ce que LibreSSL en rend ne dit rien de la contrainte.
- **Le générateur réel n'est jamais lancé depuis le dépôt** : `GenerateurEnProcessusAPart` le joue
  dans un bac copié par `git ls-files -z`, et `GenererAutorite` dans un dossier temporaire dont les
  constantes de chemin du module sont déplacées.

## Lignes Windows

Trois branches jetables, chacune porteuse d'**une** mutation de `preparer-poste.ps1`, poussées
puis **supprimées sans jamais être fusionnées** (`c3-t3d2-mutation-w1` à `w3`, runs 50666775872,
50666778628, 50666781474). Le témoin est le même code sans mutation : **run 50667461717**, commit
`10e2cf4`, sept jobs verts (quatre `test` hors Windows et les deux `test` Windows, `lint`,
`scripts-windows`). La garde statique rougit sur les trois, sur tous les systèmes : seule la colonne
Windows dit ce que **fait** la mutation.

| Mutation | Épreuves Windows qui rougissent (3.14 et 3.9) |
|---|---|
| **W1 = M-d2.15 (contrat : M-d2.6)** — étape 7 : la seconde protection ne fait plus rien | `CertificatSousWindows.test_les_cles_et_la_configuration_sont_reservees_a_system_et_aux_administrateurs` (sous-épreuves `cle.pem`, `autorite-cle.pem`) : les clés neuves héritent de droits de lecture pour les utilisateurs |
| **W2 = M-d2.14 (contrat : M-d2.7)** — `Cert:\CurrentUser\Root` | `CertificatSousWindows` tout entière, en `setUpClass` : l'étape 8 refuse (l'autorité n'est pas dans le magasin du PC) |
| **W3** — étape 5 : la première protection ne fait plus rien | onze épreuves de `CertificatSousWindows` : `certificat` refuse de fabriquer sur une racine non protégée (`autorite.crt` n'existe pas), et `test_le_dossier_des_fournitures_n_est_pas_modifiable_par_un_compte_ordinaire` ainsi que le test des droits de `config.json` rougissent |

**Numérotation.** Le contrat nomme M-d2.6 l'étape 7 retirée et M-d2.7 le `CurrentUser\Root` ; ce
tableau-ci les range en M-d2.15 et M-d2.14 parce que M-d2.6 à M-d2.7 y ont servi à autre chose
pendant le travail. Les sept mutations du contrat (M-d2.1 à M-d2.7) sont toutes jouées.

## Découverte en marge : LibreSSL

Trois épreuves de `SondeDeSante` (`tests/test_installation.py`), qui n'ont rien à voir avec
`certificat`, rougissaient sous le Python d'Apple dès que `generer_autorite` fabriquait une
autorité contrainte : même cause, même condition de saut (`SOUS_OPENSSL`). Sous OpenSSL (CI, trois
systèmes) elles sont vertes.
