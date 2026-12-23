# C3-T3e e3 — mises en échec

**Statut au 21 décembre 2026.** Chaque mutation a été posée sur une copie, jamais sur la branche de la
tâche, avec un **témoin** non muté vert au même passage.

## Le test rouge avant le correctif (8.e3.1)

`DroitsDesSecretsSousWindows` (`tests/test_installation.py`) relit chaque secret après **chaque** appel
d'`icacls` de `proteger_racine`, sur un vrai Windows.

| Exécution | Commit | Code | Résultat |
|---|---|---|---|
| [50909003524](https://github.com/baptiste5922/bilan-posturo/actions/runs/50909003524) | `d1020bd` | le test seul, code d'avant | **rouge** : Windows 3.14, 1 993 tests, **2 échecs**, les deux tests ci-dessus |
| [50912681208](https://github.com/baptiste5922/bilan-posturo/actions/runs/50912681208) | `1cdd391` | test et correctif | voir « Exécution du correctif » |

Constat relevé avant le correctif : « après icacls config.json /reset : config.json : droits hérités du
dossier parent », puis de même pour `cle.pem` et `autorite-cle.pem`, sur une réinstallation. Le constat
du §3 du contrat est donc **confirmé**.

Sur la même exécution, le job Windows 3.9 portait en plus 28 échecs et erreurs sans rapport, tous en
aval d'un seul : l'étape 3 de `preparer-poste.ps1` s'est arrêtée sur
`Get-NetIPConfiguration : Exception setting "NetAdapter": "Cannot convert the "System.Object[]" value…`.
Intermittent (le job 3.14, même image `windows-2025-vs2026` 20261207.648, ne l'a pas eu), versé à la
feuille de route.

## Mutations sous Windows

Branche jetable `essai-mutation-c3-t3e3` (poussée, puis supprimée), exécution
[50912874192](https://github.com/baptiste5922/bilan-posturo/actions/runs/50912874192) : une matrice sur
`windows-latest`, Python 3.14, jouant `DroitsDesSecretsSousWindows` et `CertificatSousWindows`
(17 tests). **Témoin vert** (17 tests, `OK`).

| Id | Mutation | Verdict | Ce qui rougit |
|---|---|---|---|
| **M-e3.1** | `/reset`, `/setowner`, `/inheritance:r` rétablis sur chaque secret, après sa réservation | rouge (2) | les deux tests de 8.e3.1, avec le constat d'origine |
| **M-e3.2** | `creer_fichier_reserve` crée par `os.open` | rouge (3) | la clé relue juste après sa création (8.e3.2), la clé « née réservée », le refus de suivre un fichier déjà là |
| M-e3.2b | `CreateFileW` sans descripteur (`None`) | rouge (2) | la clé relue juste après sa création, la clé « née réservée » |
| M-e3.4 | `PROTECTED_DACL_SECURITY_INFORMATION` retiré : la liste reste héritable | rouge (12) | la relecture de `proteger_racine` refuse ; tout le bac du certificat |
| M-e3.5 | `reserver_fichier` sans effet | rouge (12) | la relecture de `proteger_racine` refuse ; tout le bac du certificat |

## Mutations jouables hors Windows

Copie neuve par `git ls-files -z` pour chaque cas, dépôt Git jetable sans origine, `tests.test_installation`
et `tests.test_licence` (226 tests), **sans et avec `-O`**. Témoin vert dans les deux modes. Un premier
passage sans `.git` dans la copie avait un témoin rouge (un test attend d'être dans un dépôt) : il n'a pas
été compté, et tout a été rejoué.

| Id | Mutation | Ce qui rougit, sans et avec `-O` |
|---|---|---|
| **M-e3.1** | `/reset` rétabli sur un secret | `test_les_secrets_sont_reserves_avant_le_premier_icacls` |
| **M-e3.2** | `os.open` à la place de la création réservée dans `reserver_les_cles` | les clés réservées avant le générateur ; la seconde création qui échoue |
| **M-e3.3** | version d'une roue (`cffi`) changée dans `epingles.json` | `test_tiers_nomme_chaque_fourniture_epinglee_avec_sa_version` |
| M-e3.3b | version du Python changée | le même |
| S1 | secrets réservés après le plan | l'ordre ; l'échec de réservation |
| S2 | fichiers ordinaires comparés comme du texte | `test_un_secret_designe_autrement_n_est_pas_remis_a_zero` |
| S3 | refus d'un secret rangé dans `serveur`, `formulaire`, `fournitures` retiré | `test_un_secret_range_dans_un_dossier_remis_a_zero_est_refuse_avant_tout_effet` |
| S4 | refus d'un lien sur le chemin d'un secret retiré | `test_un_secret_atteint_par_un_lien_est_refuse_avant_tout_effet` |
| S5 | `restype` de `CreateFileW` retiré | `test_chaque_appel_windows_des_droits_a_son_prototype` |
| S6 | échec de réservation avalé | `test_une_reservation_qui_echoue_refuse_sans_lancer_icacls` |
| S7 | `P` retiré du SDDL des secrets | `test_le_descripteur_des_secrets_est_pour_sy_et_ba_seulement` |

**Aucune mutation n'est restée verte.**

## Exécution du correctif

Exécution 50912681208 (`1cdd391`).

| Job | Résultat |
|---|---|
| lint | vert |
| scripts-windows | vert |
| Windows 3.14 | vert : 2 000 tests, 104 sautés |
| Windows 3.9 | vert : 2 000 tests, 107 sautés |
| macOS 3.14 | vert |
| Ubuntu 3.14 | vert |
| Ubuntu 3.9 | **rouge**, 1 échec sur 2 041 : `test_maj_reseau` `test_des_en_tetes_lents_ne_laissent_aucun_minuteur_ni_fil` (`3 not less than or equal to 2`), un comptage de fils du client de mise à jour, que la branche ne touche pas. Intermittent, non relancé |

Dans les deux jobs Windows, `DroitsDesSecretsSousWindows` (3), `CertificatSousWindows` (14),
`PosteNuSousWindows` (8), `InstallationSousWindows` (15), `IdentiteDuPosteNuSousWindows` (7) et
`PythonEmbarqueSousWindows` (9) sont `ok`, **aucun sauté** (8.e3.2).

Sur le Mac (Python 3.14.3), au premier plan : `python3 -m unittest` en trois parties, 2 041 tests verts,
de même sous `-O` ; les 19 suites Node vertes ; les modules touchés aussi sous le Python 3.9.6 du système,
avec et sans `-O`.
