# C1-T4b — Répétition du jour J en intégration continue

23 décembre 2026. La fiche `docs/production/mise-a-niveau-cabinet-01.md` a été jouée sur des
exécuteurs GitHub, à partir de ses propres blocs PowerShell : un pilote les lit dans la fiche, par
section, et les colle dans des consoles Windows PowerShell 5.1, non élevée ou élevée comme elle le
demande. **Ce n'est pas la VM de l'annexe B**, qui reste due (voir « Non prouvé »).

L'outillage est sur la branche `repetition-jour-j` (`tests/repetition/`, workflow
`repetition-jour-j.yml`). Il n'a pas vocation à être fusionné.

## Machines

| Exécuteur | Windows | Python d'août (pour l'utilisateur seul) |
|---|---|---|
| `windows-2025` | Server 2025, x64 | 3.14.7 et 3.13.17 |
| `windows-11-arm` | Windows 11 Entreprise 26200, ARM64 (Python amd64 émulé) | 3.14.7 |

Version « d'août » : paquet fabriqué depuis `d43350a`. Version livrée :
`19ee2fe94a24192a367e90617e2fd7e0899575cd` (future étiquette `candidat-cabinet-01-b`). Identité,
patients et mot de passe fictifs.

Les défauts ci-dessous ont été relevés sur `25364a6`, qui n'en diffère dans le paquet que par
`formulaire/script.js` (nom du PDF lu avant la capture). Le dernier passage rejoue tout sur
`19ee2fe`.

## Résultat du dernier passage

Run 51311684925 (`repetition-jour-j`, `42a82ae`), 23 décembre :

| Job | Constats | Échecs |
|---|---|---|
| Nominal x64, août en 3.14.7 | 90 | 0 |
| Nominal Windows 11 ARM, août en 3.14.7 | 90 | 0 |
| Nominal x64, août en 3.13.17 | 89 | 0 |
| Variante B | 40 | 0 |
| Pannes | 27 | 1, comportement du code livré (ci-dessous) |

## Ce que la fiche d'origine faisait échouer

| Gravité | Où | Vu | Correction apportée à la fiche |
|---|---|---|---|
| Critique | §12.3 collé ligne par ligne | Un `throw` n'arrête que sa ligne : avec une console restée dans `C:\BilanPosturo`, le paquet 1 échoue mais annonce « terminé », le paquet 2 recopie août par-dessus l'installation neuve, et **aucun serveur ne démarre** (`PermissionError` sur `config.json`) | Blocs en `& { … }`, attente de la libération du port, fermeture des autres consoles |
| Bloquant | §5.2, §6.1, §6.2 | `robocopy /LOG+:C:\…` en console ordinaire : « ERROR 5 Opening Log File », code **16**, rien de copié, sur toutes les machines. La séance s'arrête au §5.2 | Journal de copie dans Téléchargements (§1.2) |
| Bloquant si août est en 3.14 de profil | §3 | L'installeur 3.14.11 ne propose que « Upgrade Now » : pas de case « Add python.exe to PATH », « pour tous » grisé ; même `/passive InstallAllUsers=1` met à jour le Python de profil. `$python` du §7 n'existe jamais | Nouvelle étape 3 : fermer le serveur d'août, désinstaller ce 3.14, puis le §3 tel quel |
| Grave (données de santé) | §8.4 « Fermer la sauvegarde » | Sur l'image Windows 11 (ARM), la sauvegarde (clés, mot de passe haché, bilans) reste lisible **et modifiable** par tout compte : ses droits ne sont pas marqués hérités, `/inheritance:r` les garde | `/remove:g` sur les utilisateurs, `/reset` des fichiers, vérification du dossier |
| Modérée | §4 | Archive altérée : `False` s'affiche mais l'extraction a lieu ; retéléchargée, le bloc rejoué échoue sur le dossier resté | Extraction seulement si `True` |
| Modérée | §6.1 | Pose interrompue (un module absent, une feuille d'août) : contrôle « conforme » | Comparaison de tous les fichiers du paquet |
| Modérée | §5.3 | Un bilan tronqué dans la sauvegarde passe (comptes égaux, cinq fichiers seuls comparés) | Comparaison de tous les fichiers, attendu `0` |
| Modérée | §12.6 | Seconde tentative le même jour : le §4 échoue (dossier d'extraction), le §5.2 aussi (sauvegarde et journal fermés au §8.4) | Ancien dossier retiré au §4 ; suffixe sur `$jour` |
| Mineure | §8.4 | `Move-Item` du raccourci échoue à la seconde tentative | `-Force` |
| Mineure | §8.1 | Ctrl+C demande « Terminate batch job (Y/N)? », non annoncé : la règle 5 arrêterait la séance | Annoncé |

## Un comportement du code livré, non corrigé

**Le serveur démarre à côté d'un autre qui tient déjà le port 8000.** Quand la liaison double pile
échoue, `serveur.py` retombe en IPv4 ; sous Windows elle réussit. Serveur d'août oublié au §8.1 :
`localhost` répond août, l'adresse du PC répond le candidat, aucun message. `installer-demarrage.ps1
-Verifier` refuse bien (« Le port 8000 est tenu »). Gravité modérée : ne touche qu'un lancement à la
main. Contournement écrit au §8.1 : vérifier que `Get-NetTCPConnection` est muet avant de lancer.
L'étiquette ne bouge pas pour cela.

## Déroulé sur la fiche corrigée

Durées **machine** d'une commande, collage compris : ce ne sont **pas** celles d'une séance, où
chaque bloc se lit, se colle et se vérifie au téléphone. `§B.*` et `§0.*` préparent l'essai.
Le premier passage des commandes de la fiche (hors préparation) totalise environ 162 s en x64 et
225 s sur Windows 11 ARM ; un job entier, préparation comprise, prend 7 à 10 minutes.

| § | Étape ou commande | Attendu | Vu (x64) | x64 | Windows 11 ARM |
|---|---|---|---|---|---|
| 0.1 | le SHA que la fiche donne à ses commandes sh | 19ee2fe | 19ee2fe |  |  |
| 0.2 | faire-paquet.sh (d43350a) | Archive créée | BilanPosturo-2026-12-23.zip |  |  |
| 0.2 | faire-paquet.sh (19ee2fe) | Archive créée | BilanPosturo-2026-12-23.zip |  |  |
| B.1 | Python 3.14.7 pour l'utilisateur seul | sous AppData | %USERPROFILE%\AppData\Local\Programs\Python\Python314 | 15.7 s | 45.2 s |
| B.1 | trois bilans fictifs déposés sur le serveur d'août | 3 réponses 200 | 3 sur 3 | 42.3 s | 66.3 s |
| 1.2 | dossier des téléchargements | %USERPROFILE%\Downloads | affiché | 0.5 s | 0.5 s |
| 1.2 | bloc de variables, console ordinaire | aucun avertissement | muet | 0.5 s | 1.0 s |
| 1.3 | édition, architecture, compte | Windows 11, architecture, une ligne whoami | ligne S-1-5-32-544 : oui | 0.5 s | 0.5 s |
| 1.4 | racine, processus, raccourcis | tous vus | {'processus serveur.py': True, 'port 8000': True, 'racine': True, 'ra… | 2.0 s | 3.5 s |
| 1.5 | empreintes de l'installation d'août | 4 égales à la table | 4 sur 4 | 0.5 s | 0.5 s |
| 1.6 | Python présents | Python de profil reconnu | AppData | 0.5 s | 1.5 s |
| 1.7 | constat | espace libre et taille | conforme | 0.5 s | 0.5 s |
| 1.8 | constat | six clés, pas de cabinet, port 8000, bilans | conforme | 1.0 s | 1.0 s |
| 1.9 | constat | cinq True | conforme | 0.5 s | 0.5 s |
| 1.10 | constat | profil et IPv4 | conforme | 2.0 s | 2.5 s |
| 1.2 | bloc de variables, console admin | aucun avertissement | muet | 0.5 s | 1.0 s |
| 1.11 | manage-bde -status C: | protection activée (sinon D-P3) | **noté** : protection désactivée | 0.5 s | noté 0.5 s |
| A/P15 | page de la version 3.14.11 | « Windows installer (64-bit) » et empreinte | les deux |  |  |
| 3.2 | signature et empreinte de l'installeur | Valid, PSF, empreinte publiée | Valid=True PSF=True empreinte=True | 0.5 s | 0.5 s |
| 3.3 | désinstallation du Python 3.14 de profil | False | code 0, False | 20.9 s | 21.4 s |
| 3.3-3.5 | écrans de l'installeur, cases de la fiche | cases présentes, succès | conforme, chemin C:\Program Files\Python314 | 61.1 s | 94.2 s |
| 3.5 | version et pythonw.exe | Python 3.14.11, True | conforme | 0.5 s | 0.5 s |
| 4 | empreinte, extraction, contenu | True, liste attendue, rien d'interdit | conforme | 1.5 s | 1.5 s |
| 5.1 | port libéré après fermeture de la fenêtre | rien | rien | 0.5 s | 0.5 s |
| 5.2 | sauvegarde robocopy | code 0 à 7 | code 1 | 0.5 s | 0.5 s |
| 5.3 | comptes et empreintes de la sauvegarde | deux nombres égaux, Compare muet, 0 | ['26', '26', '0'] ; muet | 0.5 s | 0.5 s |
| 6.1 | pose par-dessus (variante A) | code 0 à 7 | code 3 | 0.5 s | 0.5 s |
| 6.1 | contrôle de pose | version, six True, 4 empreintes, Compare muet | True x6, empreintes 4/4, muet | 0.5 s | 0.5 s |
| 7 | --config (mot de passe et identité) | Configuration écrite dans config.json | code 0 | 7.2 s | 7.2 s |
| 7/P2 | identité accentuée tapée au clavier, relue dans config.json | cinq champs à l'identique | 5 sur 5 |  |  |
| 7 | relecture sans l'empreinte | True True True 6, [] et [] | conforme | 0.5 s | 0.5 s |
| 8.1 | démarrage en console ordinaire | démarré, sans avertissement d'identité ni de logo, /sante ok | avertissements : aucun ; /sante 200 | 0.5 s | 1.1 s |
| 8.1 | Ctrl+C | ce que dit la fiche | « Arrêt du serveur. » puis « Terminate batch job (Y/N)? », annoncé |  |  |
| 8.1 | serveur arrêté | port libre | libre |  |  |
| 8.2 | installer-demarrage.ps1 -Verifier | code 0, contrôles acceptés | code 0, chiffrement : non chiffre (volume C:) | 3.5 s | 6.0 s |
| B.3 | -Verifier avec le Python de profil | refus « python.exe introuvable a cote de pythonw.exe » | refus attendu | 0.5 s | 1.0 s |
| 8.3 | installation sans dérogation (volume non chiffré sur l'exécuteur) | refus BitLocker (D-P3) | **noté** : refusée | 3.0 s | noté 6.1 s |
| 8.3 | installation | les huit messages, code 0 | code 0 ; absents : aucun | 9.1 s | 17.2 s |
| 8.3 | adresse affichée pour la tablette | celle d'août | présente |  |  |
| 8.4 | tâches et droits | Running, Ready, pas de sonde | conforme | 1.0 s | 2.5 s |
| 8.4 | ancien raccourci déplacé | déplacé | déplacé | 0.5 s | 0.5 s |
| 8.4 | sauvegarde fermée aux comptes ordinaires | Système et Administrateurs seuls | conforme | 0.5 s | 0.5 s |
| B.35 | lire la sauvegarde en console ordinaire | accès refusé | refusé | 0.5 s | 0.5 s |
| 8.4 | ancien raccourci double-cliqué après l'installation | aucun second serveur | second serveur démarré : False ; localhost, adresse, écoutes : ('cand… |  |  |
| 10.1 | /sante sans identification, par localhost et par l'adresse | 200 {"etat":"ok"} | [200, 200] |  |  |
| 10.2 | /etat | version, identité, licence inactive, ni adresse ni nom de f… | 200 conforme |  |  |
| 10.3 | technique.log | DEMARRAGE version=1.1.0, seconde commande muette | conforme | 0.5 s | 0.5 s |
| 9 | favori de secours index-v1.html | 200 | 200 |  |  |
| 10.5 | export d'essai dans Chrome depuis /index-v1.html | « … et déposé sur le PC : … » | Bilan téléchargé sur la tablette et déposé sur le PC : Bilan_2026-12-… | 14.4 s | 16.3 s |
| 10.5 | export d'essai dans Chrome depuis / | « … et déposé sur le PC : … » | Bilan téléchargé sur la tablette et déposé sur le PC : Bilan_2026-12-… | 7.6 s | 9.5 s |
| 10.5 | liste filtrée des deux essais | deux fichiers | 2 | 0.5 s | 0.6 s |
| 10.6 | fichiers servis à l'octet | huit « identique » | 8 identiques | 1.6 s | 2.6 s |
| 10.7 | processus tués puis tâche planifiée relancée (PAS un redémarrage) | /sante ok, serveur sous SYSTEM | port libre avant : True ; /sante 200 ; C:\Program Files\Python314\pyt… | 5.4 s | 6.7 s |
| données | bilans d'août après mise à niveau | à l'octet | intacts |  |  |
| données | clés, certificat, autorité | à l'octet | intacts |  |  |
| données | configuration d'août (port, dossier, identifiant) | inchangée | (8000, 'bilans', 'cabinet') |  |  |
| données | dépôt avec le mot de passe et l'autorité d'août | 200 | True |  |  |
| 12.3 | paquet 1 : retirer l'installation neuve | « Paquet 1 terminé », sans erreur, dossier retiré | annonce=True erreurs=False dossier encore là=False | 3.6 s | 5.1 s |
| 12.3 | paquet 2 : restaurer août et les bilans de l'après | « Paquet 2 terminé » | conforme | 0.5 s | 0.5 s |
| 12.3 | empreintes après retour | celles du §1.5 | 4 sur 4 | 0.5 s | 0.5 s |
| 12.3 | raccourci remis par copie | présent | présent | 0.5 s | 0.5 s |
| 12.3/P19 | serveur d'août relancé par le double-clic d'août | 200 avec le mot de passe d'août | 200 ; C:\Program Files\Python314\python.exe ; runneradmin | 1.5 s | 2.0 s |
| 12.5 | dépôt sur le serveur d'août revenu | 200 | True |  |  |
| 12.3 | bilans d'août et d'après la mise à niveau | tous présents, à l'octet | 6 attendus, 0 manquants ou modifiés |  |  |
| 1.2 | bloc de variables, console ordinaire | aucun avertissement | muet | 0.5 s | 1.0 s |
| 12.6 | §4 rejoué à la seconde tentative | aucune erreur | conforme | 1.5 s | 2.0 s |
| 12.6 | §5.2 rejoué le même jour | code 0 à 7 | code 1 | 0.5 s | 0.5 s |
| 5.2 | sauvegarde, seconde tentative | code 0 à 7 | code 0 | 0.5 s | 0.5 s |
| 12.6 | §5.3, seconde tentative | comptes égaux, Compare muet | ['31', '31', '0'] | 0.5 s | 0.5 s |
| 12.6 | §6 à §10.7 rejoués | comme la première fois | conforme | voir ci-dessus | OK |

## Pannes et variante B

| Cas | Attendu | Vu |
|---|---|---|
| archive altérée : le §4 s'arrête avant d'extraire | False, rien d'extrait | False affiché : True ; extraction faite : False |
| archive retéléchargée après un False : le §4 rejoué passe | True, sans erreur | conforme |
| ancien serveur encore en marche : le §5.1 le montre | une ligne Listen | montré |
| sauvegarde à laquelle manque un bilan : le §5.3 la montre | deux nombres différents | ['26', '25', '1'] |
| sauvegarde au bilan tronqué : le §5.3 la montre | un fichier différent | ['26', '26', '1'] |
| pose incomplète (un module absent, une feuille d'août) : le contrôle de pose la montre | un écart | un écart |
| avant le §8.1, le port tenu par l'ancien serveur | une écoute | ['::'] |
| ancien serveur oublié : le §8.1 refuse le port | « Port 8000 indisponible » | **ÉCHEC** (code, voir plus haut) : serveur démarré malgré l'ancien |
| ancien serveur oublié : -Verifier refuse | « REFUS : Le port 8000 est tenu » | refus |
| paquet 1 avec une fenêtre ouverte dans le dossier : il s'arrête | erreur, et PAS « Paquet 1 terminé » | « Paquet 1 terminé » affiché : False ; dossier encore là : True |
| paquet 2 collé alors que l'installation neuve est en place : il n'écrit rien | config.json inchangé | inchangé |
| §6.2, variante B : copies | « Variante B : copies terminées. » | conforme |
| §8.4, variante B : ancien raccourci oublié et double-cliqué | aucun second serveur | localhost, adresse, écoutes : ('candidat', 'candidat', ['::']) |
| §données, dépôt après variante B, mot de passe d'août | 200 | True |
| §6.2, ancien dossier resté intact | à l'octet | intact |
| §12.4, retour arrière variante B | désinstallation, aucune erreur, 4 empreintes | empreintes 4/4 |
| §12.4, ancien serveur relancé depuis l'ancien dossier | 200 | 200 |
| §12.4, bilans d'août et de l'après dans l'ancien dossier | tous | 4 |

## Adaptations du pilote

C'est ce que la répétition ne prouve pas.

- Consoles « non élevées » fabriquées par un jeton restreint ; collage simulé par écriture dans la
  console ; saisies (`Read-Host`, `--config`) tapées par le pilote.
- Python préinstallés de l'exécuteur retirés ; Python d'août installé en silence et élevé, avec les
  options d'« Install Now » et « Add python.exe to PATH ».
- §0.2 : paquets fabriqués sur l'exécuteur, `zip` remplacé par un équivalent Python : l'empreinte de
  l'archive n'est pas celle du jour J.
- §1.10 : réseau passé en « Privé » par commande.
- §3 : installeur téléchargé sans navigateur ; désinstallation du 3.14 de profil par la commande
  silencieuse de Windows, sans la fenêtre des Paramètres ; écrans de l'installeur cliqués par programme.
- §4 : archive posée dans Téléchargements par le pilote.
- §8.3 : BitLocker inactif : le refus est joué, puis la dérogation avec un motif d'essai.
- §9, §10 : pages demandées en HTTPS par le pilote ; formulaire joué dans le Chrome de l'exécuteur à
  760 px ; identifiant fictif à la place de `Get-Credential`.
- §10.7 : processus tués puis tâche planifiée relancée. **Ce n'est pas un redémarrage.**

## Non prouvé

Assistance rapide et clavier à travers elle (P1 à P3) ; la tablette (P8, P9) ; un vrai redémarrage ;
un PC avec BitLocker actif ; un Python du Microsoft Store ou le « Python install manager » ;
Edge InPrivate ; une autorité installée pour l'utilisateur seul ; un Windows 11 x64 (l'image Windows 11
est ARM64) ; les durées d'une séance humaine.

## Annexe A de la fiche

Fermés : **P15** (installeur « Windows installer (64-bit) » 3.14.11 et son SHA-256 publiés),
**P19** (`d43350a` relancé par son double-clic tourne sous 3.14.11 après le retour arrière).
Tous les autres restent ouverts.
**P13** avait été levé à `25364a6` : `script.js` a changé depuis, sans toucher au rendu, et la
mesure d'inertie de la fiche de secours n'a pas été rejouée.

L'étiquette `candidat-cabinet-01-b` n'existait pas au moment de la répétition : les blocs `sh` du
§0.1 qui la nomment n'ont pas été joués, seule la lecture du SHA dans la fiche l'a été.

## Runs

| Run | Commit de `repetition-jour-j` | Ce qu'il a établi |
|---|---|---|
| 51300356022 | `57bd4d6` | fiche d'origine : §5.2, §3, §12.3 (annulé après les nominaux) |
| 51307028343 | `6f9d9f3` | §8.4 : la sauvegarde reste ouverte sur Windows 11 ARM |
| 51307945214 | `9b4ec97` | fiche corrigée sur `25364a6` |
| 51311684925 | `42a82ae` | dernier passage, sur `19ee2fe` |
