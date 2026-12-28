# Recette d'installation d'un cabinet

Trois parties :

1. la **liste de contrôle**, à dérouler chez le client, téléphone en main ;
2. les **étapes détaillées** (droits, chiffrement), quand la liste y renvoie ;
3. la **fiche à signer**, une par client.

Cette procédure est **écrite, pas éprouvée**. Elle sera jugée à la première installation.

## Ce qui n'a jamais été vu

À savoir avant de commencer. À dire au client si on vous le demande.

- « Installer » et « Desinstaller » au double-clic n'ont **jamais été joués sur un vrai PC ni sur
  une machine virtuelle par une personne**. La fiche `docs/essais/C3-T3e-windows.md` reste à
  jouer. L'intégration continue joue les scripts, pas le double-clic, pas l'autorisation, pas la
  saisie au clavier, pas les avertissements de Windows.
- Le paquet « poste nu » complet n'a pas non plus été joué à la main
  (`docs/essais/C3-T3d-windows.md`).
- La **file d'attente** (bilans envoyés plus tard) n'a jamais tourné sur une vraie tablette
  (C7-T3). Elle n'est essayée que dans un Chrome d'ordinateur. Le bloc F est cet essai.
- L'installation de l'autorité par « Pour la tablette » n'a jamais été suivie sur une vraie
  tablette. Les noms des menus Android changent d'un modèle à l'autre.
- Les fenêtres du navigateur (identifiant, avertissement de sécurité) et celles de Windows
  (autorisation, fichier venu d'Internet) ne viennent pas de l'application. Leur texte n'est
  relevé nulle part.
- Windows édition Famille, un PC avec le Contrôle intelligent des applications activé, un iPad :
  **non couverts**.
- **Aucune durée** d'installation n'est mesurée. N'en annoncer aucune au client.

## Liste de contrôle

**Pour qui.** Un PC neuf pour l'application, avec le paquet « poste nu »
(`BilanPosturo-poste-nu-cabinet-NN-AAAA-MM-JJ.zip`, celui qui contient « Installer »), et une
tablette Android avec Chrome. Pour mettre à niveau un cabinet déjà installé, ce n'est pas la
bonne fiche.

**Comment.** Une étape, un geste. Cocher quand on a **vu** le résultat. Sinon, suivre « Sinon ».
Dans le doute, s'arrêter et noter la réserve sur la fiche.

**Notations.**

- « Console » : menu Démarrer, taper « Windows PowerShell », clic droit, *Exécuter en tant
  qu'administrateur*. Jamais « PowerShell 7 ».
- `<dossier>` : `C:\BilanPosturo-poste-nu-cabinet-NN-AAAA-MM-JJ`, le dossier extrait.
- `<adresse>` : l'adresse affichée à la fin de l'installation.
- Les textes entre « » ou en `police fixe` sont ceux de l'écran. La fenêtre d'installation écrit
  **sans accents**.
- Jamais de vrai patient. Le patient d'essai s'appelle **Essai** (nom) **Recette** (prénom).
- Le mot de passe est tapé **par le praticien**. Vous ne le demandez jamais.

### A. Avant le jour

- [ ] **A1. Le bon paquet.** Le fabriquer depuis le dépôt (un clone Git, jamais une copie sans
  `.git`), et lire la dernière ligne : aucun `ATTENTION`. Puis lire le nom du fichier `.zip`.
  Voir : le numéro `cabinet-NN` de ce client.
  Sinon : ne pas l'envoyer. Un paquet porte le nom et le formulaire d'un seul cabinet.
- [ ] **A2. Un PC x64.** Dans une console : `$env:PROCESSOR_ARCHITECTURE`
  Voir : `AMD64`.
  Sinon : arrêter. L'installation refusera ce PC.
- [ ] **A3. Windows.** Menu Démarrer, taper `winver`.
  Voir : Windows 10 ou 11. Noter la version et l'édition. Puis, dans la console :
  `(Get-MpComputerStatus).SmartAppControlState`, et noter la réponse.
  Sinon : avant Windows 10, arrêter. Édition Famille, ou réponse `On` : jamais essayé, l'écrire en
  réserve.
- [ ] **A4. Disque chiffré.** Dans une console : `(Get-BitLockerVolume -MountPoint C:).ProtectionStatus`
  Voir : `On`.
  Sinon : activer le chiffrement (voir « Étape : chiffrement du disque » plus bas). Attendre la fin.
- [ ] **A5. Clé de récupération.** Demander où elle est rangée.
  Voir : le praticien l'a, sur papier ou dans son compte Microsoft.
  Sinon : la faire sauvegarder. Ne pas la recevoir, ne pas la noter.
- [ ] **A6. Compte administrateur.** Demander qui peut répondre « Oui » à Windows.
  Voir : cette personne sera là le jour même.
  Sinon : reporter.
- [ ] **A7. Aucune installation déjà là.** Dans une console : `Get-ScheduledTask -TaskName "BilanPosturo*"`
  Voir : rien.
  Sinon : arrêter. Ce PC porte déjà une installation.
- [ ] **A8. La box.** Faire ouvrir la page d'administration de la box.
  Voir : on y entre, et on trouve l'écran des adresses réservées (DHCP).
  Sinon : retrouver l'identifiant de la box avant le jour. Sans réservation, l'adresse changera.
- [ ] **A9. Sauvegarde du PC.** Demander comment le PC est sauvegardé aujourd'hui.
  Voir : une réponse claire, notée sur la fiche. Le dossier des bilans y sera ajouté (K3).
  Sinon : l'écrire en réserve. L'application ne sauvegarde rien elle-même.
- [ ] **A10. La tablette.** Elle est chargée, avec Chrome, sur le **même réseau** que le PC.
  Prévoir une clé USB ou un câble pour y copier un fichier.
  Sinon : reporter.

### B. Installation

- [ ] **B1. Extraire vers `C:\`.** Clic droit sur le `.zip`, « Extraire tout… ». Effacer la
  destination proposée, taper `C:\`, « Extraire ».
  Voir : un dossier `C:\BilanPosturo-poste-nu-cabinet-NN-AAAA-MM-JJ`, qui contient « Installer ».
  Sinon : supprimer le dossier extrait et recommencer. Ni Bureau, ni Documents, ni Téléchargements.
- [ ] **B2. Double-cliquer sur « Installer ».**
  Voir : `Windows va demander une autorisation : repondre Oui.`
  Sinon : `Extraire d'abord tout le paquet : …` veut dire qu'on est resté dans le `.zip` (B1).
  Si Windows refuse d'ouvrir le fichier, **ne rien désactiver** : noter son message, appeler le
  support.
- [ ] **B3. Répondre « Oui » à Windows.**
  Voir : une seconde fenêtre, `Etape 0 : prealables.` puis les suivantes.
  Sinon :
  - `Autorisation refusee : rien n'a ete touche.` : recommencer B2 et répondre « Oui » ;
  - `Ce dossier n'est pas a la racine d'un disque de ce PC` : refaire B1 ;
  - `Le disque de ce PC n'est pas protege par BitLocker` : revenir à A4 ;
  - `Une autre installation est en place sur ce PC` : revenir à A7.
- [ ] **B4. Si on demande un numéro** (`Numero de la ligne du reseau du cabinet`).
  Voir : une liste numérotée, carte et adresse. Taper le numéro du réseau de la box.
  Sinon : la carte du cabinet n'y est pas, appuyer sur Entrée. Rien n'est changé. Couper le VPN,
  redémarrer, reprendre à B2.
- [ ] **B5. Lire l'adresse.**
  Voir : `Adresse de ce PC :`, `Adresse MAC      :`, `Passerelle (box) :`. Noter les deux premières.
  Sinon : un avertissement « Cette carte est virtuelle (VPN ou Hyper-V) » (paquets récents
  seulement) et un VPN actif : **ne pas taper oui**, couper le VPN, reprendre à B2.
- [ ] **B6. Réserver l'adresse dans la box.** Associer l'adresse à l'adresse MAC, enregistrer.
  Puis relire la liste des réservations de la box.
  Voir : une ligne avec **cette** adresse MAC et **cette** adresse, marquée réservée ou statique.
  Une adresse « attribuée aujourd'hui » ne suffit pas.
  Sinon : ne pas continuer. Fermer la fenêtre ; aucun réglage ni aucune clé n'est encore écrit.
- [ ] **B7. Taper `oui`** à `Taper oui quand la reservation est faite dans la box`.
  Voir : `Etape 4 : identite du cabinet et identifiants.`
  Sinon : `Reservation non confirmee` : reprendre à B2.
- [ ] **B8. Le praticien choisit identifiant et mot de passe.** Vous ne regardez pas.
  Voir : `Identifiant [cabinet] :` (Entrée seule garde `cabinet`), puis `Mot de passe :` et
  `Confirmation :`. Rien ne s'affiche en tapant. Huit caractères au moins. Puis `Identité du cabinet importée (7 champs).`
  Sinon : `Refusé : 8 caractères minimum.` ou `Refusé : les deux saisies diffèrent.` : reprendre à
  B2 et retaper. `Identifiants deja poses, config.json conserve` : normal à une reprise, rien à
  retaper.
- [ ] **B9. Attendre. Ne rien taper.**
  Voir : `Ne rien taper : l'installation continue (demarrage automatique).`, puis
  `Dossier des bilans : inscriptible par SYSTEM.`, puis **`Installation terminee.`** et **une**
  adresse `https://<adresse>:8000` sous « la seule a utiliser ». Recopier cette adresse.
  Sinon : sous `L'installation s'est arretee :`, lire le motif. Puis double-cliquer à nouveau sur
  « Installer » : elle reprend. Si cela se répète, se faire envoyer
  `<dossier>\installation.log`. Ne pas laisser le PC avec une installation non terminée.
- [ ] **B10. Réseau « Public ».** Relire le bas de la fenêtre.
  Voir : pas de `ATTENTION : Windows classe ce reseau 'Public'`.
  Sinon : Paramètres, Réseau et Internet, propriétés de la connexion, « Privé ». Rien à réinstaller.
- [ ] **B11. Fermer la fenêtre** (`Appuyer sur Entree pour fermer cette fenetre`).
  Voir : le dossier « Pour la tablette » sur le Bureau, avec `autorite.crt`.
  Sinon : double-cliquer à nouveau sur « Installer » et taper `oui` pour réinstaller.

### C. La tablette

- [ ] **C1. Copier `autorite.crt`** du dossier « Pour la tablette » vers la tablette (clé USB ou câble).
  Voir : le fichier dans les Fichiers de la tablette.
  Sinon : essayer l'autre moyen. Ne copier **aucun autre** fichier du PC.
- [ ] **C2. Installer l'autorité.** Réglages, Sécurité, Chiffrement et identifiants, Installer
  depuis la mémoire, Certificat CA. Choisir `autorite.crt`.
  Voir : la tablette accepte le certificat.
  Sinon : chercher « certificat » dans la recherche des Réglages. Noter le chemin trouvé sur la fiche.
  **À refaire sur chaque tablette** du cabinet.
- [ ] **C3. Ouvrir l'adresse** `https://<adresse>:8000` dans Chrome.
  Voir : une demande d'identifiant et de mot de passe, **sans avertissement de sécurité**.
  Sinon : avertissement de sécurité : refaire C2, vérifier que l'adresse est celle de B9. Page qui
  ne répond pas : vérifier le Wi-Fi de la tablette, puis B10.
- [ ] **C4. Refus de mot de passe.** Faire taper **exprès** un mot de passe faux.
  Voir : la demande revient (c'est la fenêtre du navigateur). **Aucun champ du formulaire** ne
  s'affiche.
  Sinon : si le formulaire s'affiche, arrêter et appeler le support.
- [ ] **C5. Le bon mot de passe.**
  Voir : « Bilan Posturologique », le nom et les coordonnées du praticien en tête, et en bas
  `Bilan posturo — version …`. Noter la version. Sur le PC, ouvrir `<dossier>\docs\PAQUET.txt`
  et relever ses quatre lignes (client, version, date de fabrication, commit) : le client doit
  être celui de A1.
  Sinon : « Chargement du formulaire… » qui reste : recharger une fois. En-tête vide : arrêter,
  l'export sera refusé.
- [ ] **C6. La santé du serveur.** Dans un autre onglet : `https://<adresse>:8000/sante`
  Voir : `{"etat":"ok"}`, sans mot de passe. Fermer l'onglet.
  Sinon : revenir à B9.
- [ ] **C7. Raccourci.** Créer le raccourci d'écran d'accueil et le nommer **Bilan posturo**
  (l'onglet, lui, s'appelle `Template_bilan`).
  Voir : le raccourci ouvre le formulaire.
  Sinon : créer un favori Chrome à la place.
- [ ] **C8. Favori de secours.** Favori « Formulaire — secours V1 » sur
  `https://<adresse>:8000/index-v1.html`. Les messages du formulaire le nomment.
  Voir : au cabinet pilote (`cabinet-01`), le favori ouvre un formulaire ; chez tout autre client,
  la page « Ce cabinet n'a pas de formulaire de secours. ».
  Sinon : noter la réserve.

### D. Un bilan complet

- [ ] **D1. Remplir.** « Nom: » `Essai`, « Prénom: » `Recette`. Cocher une case. Tracer un trait au
  stylet sur un schéma.
  Voir : le trait suit le stylet.
  Sinon : essayer un autre schéma ; noter la tablette et le stylet.
- [ ] **D2. Toucher « Générer le PDF ».**
  Voir : en vert, `Bilan téléchargé sur la tablette et déposé sur le PC : Bilan_AAAA-MM-JJ_Essai-Recette.pdf`.
  Le message disparaît vite. Avec un dossier choisi sur la tablette, il commence par
  `Bilan enregistré dans le dossier « … »`.
  Sinon : lire le message. « L'identité du cabinet n'est pas configurée sur le PC » : appeler le
  support, ne lancer aucune commande. « Le PC ne répond pas » : faire C6.
- [ ] **D3. Sur le PC**, ouvrir `<dossier>\bilans`.
  Voir : le fichier, qui s'ouvre. En-tête du cabinet, logo, le nom Essai, le trait du stylet,
  aucune page coupée.
  Sinon : noter ce qui manque. Ne pas remettre au client.
- [ ] **D4. Sur la tablette**, ouvrir la copie (Fichiers, Téléchargements).
  Voir : le même bilan.
  Sinon : noter la réserve ; le bilan du PC fait foi.

### E. Deux exports du même patient

- [ ] **E1. Ajouter une ligne** au bilan d'essai, sans toucher au nom, et toucher « Générer le PDF ».
  Voir : le message finit par `Bilan_AAAA-MM-JJ_Essai-Recette-2.pdf`. Le PC a **deux** fichiers, le
  premier inchangé.
  Sinon : un seul fichier sur le PC : noter la réserve, appeler le support.
  À savoir : avec un dossier choisi sur la tablette, la seconde copie **remplace** la première
  **sur la tablette**. Le PC, lui, garde les deux.

### F. Serveur arrêté, puis relancé (essai C7-T3)

Sur la tablette, le formulaire est **déjà ouvert**. **Ne pas le recharger** pendant que le serveur
est arrêté : la page ne s'afficherait plus.

- [ ] **F1. Arrêter le serveur.** La tâche le relance toutes les cinq minutes : la désactiver d'abord.
  Console : `Disable-ScheduledTask -TaskName BilanPosturo ; Stop-ScheduledTask -TaskName BilanPosturo`, puis
  `Get-NetTCPConnection -State Listen -LocalPort 8000 -ErrorAction SilentlyContinue`
  Voir : la seconde commande ne rend rien.
  Sinon : attendre un peu et la relancer.
- [ ] **F2. Exporter** (« Générer le PDF »).
  Voir : en orange, `Bilan téléchargé sur la tablette. Pas encore sur le PC : le PC ne répond pas. Il partira tout seul : laissez cette page ouverte. Vérifiez que le PC est allumé.`
  et un bandeau `1 bilan en attente d'envoi vers le PC. Il partira automatiquement.` avec
  « Réessayer maintenant ».
  Sinon : recopier mot pour mot ce qui s'affiche.
- [ ] **F3. Relancer le serveur.** Console :
  `Enable-ScheduledTask -TaskName BilanPosturo ; Start-ScheduledTask -TaskName BilanPosturo`
  (sans la première commande, le serveur ne démarrerait plus avec le PC). Laisser la
  page ouverte. La tablette réessaie toutes les 60 secondes.
  Voir : le bandeau disparaît seul. Un message vert bref :
  `Le bilan en attente est maintenant sur le PC : …`. Un fichier **de plus** sur le PC, pas deux.
  Sinon : toucher « Réessayer maintenant ». S'il demande l'identifiant, le praticien le tape. Si le
  bilan ne part pas, ne rien effacer sur la tablette, appeler le support.
- [ ] **F4. Fermeture de Chrome avec un bilan en attente.** Refaire F1 et F2. Fermer Chrome
  complètement. Relancer le serveur (commande de F3), puis rouvrir le formulaire (le praticien
  retape son mot de passe si on le demande).
  Voir : le bandeau des bilans en attente disparaît (ou ne paraît pas), et un seul fichier de plus
  arrive sur le PC. Aucun message vert n'est prévu ici. La proposition
  `Un bilan non terminé du … a été retrouvé.` est normale : « Restaurer ».
  Sinon : noter la réserve, ne rien effacer, appeler le support.
- [ ] **F5. Wi-Fi coupé.** Couper le Wi-Fi de la tablette, exporter, attendre le message orange,
  rétablir le Wi-Fi.
  Voir : le bilan part seul, un seul fichier de plus.
  Sinon : noter le message et la réserve.
- [ ] **F6. Consigner** sur la fiche : date, version (C5), modèle de tablette, version de Chrome,
  résultat de F2 à F5. C'est la trace demandée par C7-T3.

### G. Redémarrage sans ouvrir de session

- [ ] **G1. Aucun bilan en attente** sur la tablette.
  Voir : pas de bandeau.
  Sinon : finir le bloc F.
- [ ] **G2. Redémarrer** le PC : menu Démarrer, Marche/Arrêt, **Redémarrer** (pas « Arrêter »).
  **Ne pas ouvrir de session.** La séance à distance se ferme : continuer au téléphone.
  Voir : l'écran de connexion de Windows.
  Sinon : noter ce que dit l'écran, ne rien taper au hasard, appeler le support.
- [ ] **G3. Depuis la tablette**, ouvrir `https://<adresse>:8000/sante`
  Voir : `{"etat":"ok"}`.
  Sinon : attendre, recharger. Toujours rien : ouvrir la session, vérifier
  `Get-ScheduledTask -TaskName BilanPosturo` (état `Running`), noter la réserve. Ne pas remettre au
  client.
- [ ] **G4. L'adresse n'a pas changé.** Ouvrir la session. Console : `ipconfig`
  Voir : la même adresse qu'en B5.
  Sinon : la réservation n'est pas prise (B6). La corriger avant de partir.

### H. La page d'état, depuis la tablette

- [ ] **H1. Ouvrir** `https://<adresse>:8000/etat` avec l'identifiant et le mot de passe.
  Voir : « État du serveur », puis :
  - « Version » : celle de C5 ;
  - « Identité du cabinet » : `renseignée` ;
  - « Adresse du PC et certificat » : `conforme — le certificat couvre une adresse portée par ce PC.` ;
  - « Échéance du certificat » : commence par `valide` ;
  - « Espace libre (dossier des PDF) » : une valeur en Go ;
  - « Dernier bilan reçu » : `aucun depuis le démarrage` (normal après G2) ;
  - « Licence » : commence par `inactive`, sauf abonnement prévu.
  Sinon : faire une capture de la page (elle ne nomme personne) et appeler le support.

### I. Le retour arrière, connu du client

- [ ] **I1. La page de secours.** `index-v1.html` s'ouvre chez tous, mais n'est un **formulaire**
  qu'au cabinet pilote (V1 gelée). Chez tout autre client, c'est une page qui dit quoi faire.
  Voir : le praticien ouvre le favori de C8, et revient au formulaire.
  Sinon : noter la réserve. Chez un autre client que le pilote, dire qu'il n'y a **pas** de
  formulaire de secours : un bilan se note sur papier en attendant le support.
- [ ] **I2. Qui appeler, et quoi envoyer.**
  Voir : le praticien a le numéro du support. Il sait envoyer `installation.log` et `technique.log`.
  Jamais `journal.log` (il nomme des patients), jamais `config.json` ni les fichiers `.pem`.
  Sinon : le redire.
- [ ] **I3. Retirer l'application** (l'expliquer, **ne pas le faire**). Double-clic sur
  « Desinstaller » dans `<dossier>`, « Oui », puis taper `desinstaller`, hors consultation et sans
  bilan en attente.
  Voir : le praticien sait que les bilans, la configuration et les clés **restent** dans le dossier,
  et que « Installer » remet en service.
  Sinon : le redire. Ne jamais supprimer `<dossier>` à la main.

### J. Effacer les bilans d'essai

- [ ] **J1. La tablette n'attend plus rien.**
  Voir : aucun bandeau de bilans en haut de la page.
  Sinon : un bilan « en attente » doit partir avant J2, sinon il reviendra sur le PC.
- [ ] **J2. Sur le PC**, dans `<dossier>\bilans`, supprimer **les seuls** fichiers `…Essai-Recette….pdf`
  (Maj + Suppr).
  Voir : le dossier ne contient plus de bilan d'essai.
  Sinon : vider la Corbeille.
- [ ] **J3. Sur la tablette**, supprimer les copies `…Essai-Recette….pdf` (Fichiers,
  Téléchargements, et le dossier choisi s'il y en a un).
  Voir : plus aucune, corbeille de la tablette comprise.
  Sinon : les chercher par le mot `Essai`.
- [ ] **J4. Toucher « Nouveau bilan »** et confirmer
  (`Effacer le bilan en cours et repartir d'une fiche vierge ?`).
  Voir : `Nouvelle fiche vierge.`
  Sinon : recharger la page et refaire J4.

Les journaux gardent le nom d'essai. C'est normal, ne pas les modifier.

### K. Remise au client

- [ ] **K1. L'usage.** Le matin : rien à lancer. En fin de consultation : « Générer le PDF ».
  En fin de journée : laisser la page ouverte jusqu'à disparition du bandeau.
  Voir : le praticien refait un export d'essai seul, puis on refait J1 à J4.
  Sinon : recommencer la démonstration.
- [ ] **K2. La feuille du cabinet.** Écrire et remettre : `https://<adresse>:8000`,
  `<dossier>\bilans`, `<dossier>` et le numéro du support.
  Voir : la feuille est rangée près du PC. Le mode d'emploi du paquet (`docs\Mode_emploi.md`)
  ne porte ni adresse, ni dossier, ni numéro : il renvoie à cette feuille.
  Sinon : l'écrire avec lui.
- [ ] **K3. Sauvegarde.** Ajouter `<dossier>\bilans` à la sauvegarde du cabinet (A9).
  Voir : le dossier est dans la liste sauvegardée. Ni `config.json`, ni `cle.pem`, ni `journal.log`
  ne sont copiés ailleurs.
  Sinon : l'écrire en réserve.
- [ ] **K4. La box.** Dire : « Si la box est remplacée, appelez avant de travailler. »
  Voir : compris.
  Sinon : le redire.
- [ ] **K5. Signer la fiche** (plus bas) et l'archiver.
  Voir : la fiche signée est dans le dossier du client, hors du dépôt.
  Sinon : la recette n'est pas finie.

## Étape : droits de ce que SYSTEM exécute (bloquante, C3-T3b)

La tâche du serveur s'exécute sous SYSTEM. Tant qu'un compte ordinaire peut modifier ce
qu'elle exécute, un programme lancé dans la session du praticien devient SYSTEM au
redémarrage suivant, et peut détourner chaque bilan saisi sur la tablette.

Étapes B3 à B9 de la liste. Avec le paquet « poste nu », « Installer » fait tout ce qui suit : les
points 1, 2 et 4 servent au contrôle et au dépannage.

1. **Python.** Le paquet « poste nu » apporte le sien et le pose sous
   `C:\Program Files\BilanPosturo\python-<version>` : **rien à installer** (étapes 1 et 2 de
   « Installer »). Seulement avec le paquet ordinaire : installer Python (python.org) avec
   « Customize installation » puis « Install Python for all users » ; un Python installé pour
   l'utilisateur seul (le défaut de l'installateur de python.org) est refusé.
2. **Vérifier sans rien modifier**, après l'installation (le contrôle a besoin de `config.json`),
   en console administrateur :

   ```powershell
   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
   cd C:\BilanPosturo-poste-nu-cabinet-NN-AAAA-MM-JJ
   .\installer-demarrage.ps1 -Verifier -Python "C:\Program Files\BilanPosturo\python-3.14.11\pythonw.exe"
   ```

   Sur un poste nu, `-Python` est **obligatoire** : sans lui, le script cherche dans le `PATH`, où
   il n'y a rien. Si la version diffère, lire la ligne `Python embarque          :` de la fenêtre
   d'installation, ou le nom du dossier. Le contrôle refuse, en une ligne, un Python modifiable par
   un compte ordinaire (lui, ou l'un de ses dossiers parents), l'alias du Microsoft Store, un
   `dossier_pdf` sous `formulaire\` ou sur un lecteur réseau, un port tenu par un autre programme.
   **Aucune dérogation.** La dernière ligne attendue est
   `Verification seulement : aucune tache planifiee ni regle de pare-feu n'a ete modifiee.`
3. **Installer** : « Installer » enchaîne la préparation puis `installer-demarrage.ps1`. Les droits
   du dossier de l'application sont posés et relus (refus si un compte non sûr peut encore écrire),
   puis le dossier des bilans est vérifié par SYSTEM lui-même (tâche jetable `BilanPosturo-Sonde`,
   retirée aussitôt), et l'installation n'est dite finie que quand `/sante` répond avec un
   certificat signé par l'autorité du cabinet. Un refus a lieu **avant** l'arrêt de la tâche
   existante.
4. **Constater** (console administrateur, `<dossier>` étant le dossier extrait) : `icacls <dossier>`
   ne montre ni « Utilisateurs authentifiés » ni « Utilisateurs » avec autre chose que `(RX)` ;
   `icacls <dossier>\config.json` ne montre que SYSTEM et Administrateurs ;
   `Get-ScheduledTask -TaskName "BilanPosturo*"` ne montre **pas** `BilanPosturo-Sonde`.
5. **Au quotidien** : les commandes qui écrivent dans le dossier se lancent en console
   administrateur **avec le chemin complet du `python.exe` contrôlé** (à côté du `pythonw.exe` posé
   au point 1), jamais le Python du `PATH`, que rien n'a contrôlé :
   `.\demarrer-serveur.bat "C:\Program Files\BilanPosturo\python-3.14.11\python.exe"` ou
   `& "C:\Program Files\BilanPosturo\python-3.14.11\python.exe" serveur\serveur.py --config`.
   Le dossier de l'application est à la **racine d'un disque**, jamais sous Téléchargements ou
   Documents : « Installer » le refuse ailleurs. Ne plus le déplacer ni le renommer.
6. **Si un droit gêne** (le praticien ne peut plus ouvrir un fichier du dossier) : désinstaller
   d'abord la tâche (`.\desinstaller-demarrage.ps1`), puis, console administrateur,
   `icacls <dossier> /inheritance:e` ; `mise-a-jour\` n'est pas touché. **Ce geste rouvre la
   faille** : l'héritage de `C:\` rend `serveur\` modifiable par les utilisateurs authentifiés.
   Ce geste ne touche pas la configuration ni les clés, réservées par l'installateur. Pour les
   rouvrir, ensuite : `icacls <dossier>\config.json /reset`, puis de même sur `cle.pem` et
   `autorite-cle.pem`. **Cela rouvre à tous les comptes du PC, en lecture et en écriture,**
   l'empreinte du mot de passe, l'identité du cabinet et les clés privées.
   Relancer « Installer » dès que la cause est levée.

## Étape : chiffrement du disque (bloquante)

Étapes A4 et A5 de la liste. Les bilans sont des données de santé. Un PC volé dont le
disque est en clair, c'est tous les bilans du cabinet lisibles. Deux contrôles le refusent :

- « Installer », sur un PC pas encore configuré, refuse **dès le départ**
  (`Le disque de ce PC n'est pas protege par BitLocker …`, « Rien n'a ete installe ») ;
- `installer-demarrage.ps1` refuse de s'achever si le volume qui porte `dossier_pdf` (clé du
  `config.json`, défaut `bilans` à la racine de l'application) n'est pas protégé.

1. **Vérifier sans rien modifier**, console PowerShell administrateur.
   **Avant** l'installation : `(Get-BitLockerVolume -MountPoint C:).ProtectionStatus`, attendu
   `On`. **Après** : `.\installer-demarrage.ps1 -Verifier -Python "<pythonw.exe contrôlé>"`
   (point 2 de l'étape des droits). La ligne `Chiffrement :` dit `chiffre`, `non chiffre` ou
   `non verifiable`, et un avertissement signale si l'installation serait refusée. Un dossier sur
   un chemin réseau (UNC) ou sur un lecteur réseau est « non vérifiable » : le volume est celui
   d'un autre PC, et on ne devine pas.
2. **Activer le chiffrement** si besoin : BitLocker (Windows Pro) ou
   « Chiffrement de l'appareil » (Paramètres > Confidentialité et sécurité).
   Le script constate, il n'active rien.
3. **Sauvegarder la clé de récupération chez le praticien** (impression rangée
   avec ses documents, ou son compte Microsoft à lui). **Jamais chez l'éditeur** :
   avec cette clé, le disque entier se lit.
4. Double-cliquer sur « Installer », puis `-Verifier` : `Chiffrement : chiffre`.

### Dérogation

Si le chiffrement est réellement impossible (poste de démonstration, édition de
Windows sans chiffrement, accord écrit du praticien) :

**La première dérogation se donne en console**, jamais au double-clic : « Installer » ne la
propose pas. En console Windows PowerShell administrateur :

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
cd C:\BilanPosturo-poste-nu-cabinet-NN-AAAA-MM-JJ
.\installer-poste.ps1 -DerogationChiffrement "motif précis"
```

Avec le paquet ordinaire : `.\installer-demarrage.ps1 -DerogationChiffrement "motif précis"`.

**Les suivantes se reconduisent au double-clic.** Sur un PC dont la dérogation est consignée,
« Installer » réaffiche la dernière ligne de `derogation-chiffrement.txt` et demande
`Taper derogation pour la reconduire, ou Entree pour arreter`.

- Voir : la ligne est bien celle de ce cabinet, et le motif tient toujours.
- Taper `derogation` (majuscules admises). Toute autre réponse, dont Entrée, arrête :
  `Rien n'a ete touche.`
- Le mot est demandé **à chaque fois**, et chaque reconduction ajoute une ligne, au motif
  `reconduite : <motif d'origine>`.

La question ne vient que sur un PC déjà configuré (`config.json` présent) : sans lui, le
registre n'est pas lu, et une ligne venue d'un autre PC n'ouvre rien. Elle porte sur la dernière
ligne non blanche, dont le motif doit tenir en **200 caractères**, sans caractère de contrôle.

Sans ligne consignée de cette forme, rien ne change : un PC pas encore configuré est refusé dès
le départ, un PC déjà installé à la fin. Si le volume des bilans n'est pas celui de
l'application et que celui de l'application est protégé, rien n'est demandé au départ et le
refus reste à la fin : réinstaller par la commande en console.

Le motif ne peut pas être vide. La dérogation est consignée, une ligne par
installation, dans `derogation-chiffrement.txt` à la racine de l'application :
date, volume (une lettre), état constaté, motif. Rien d'un patient, aucun chemin
de bilan. Ce fichier n'est pas versionné et reste sur le PC.

### À savoir

- Le contrôle n'a lieu qu'**à l'installation** (et à chaque réinstallation). Un PC déjà installé, qui
  redémarre ou dont le serveur redémarre, n'est jamais rendu injoignable par lui.
- Au cabinet pilote, rien ne change tant qu'on ne relance pas l'installation. À la
  visite C1-T4b, si le PC n'est pas chiffré : activer BitLocker, ou relancer avec
  la dérogation motivée.

## Fiche de recette à signer

**Une fiche par client et par installation.** Copier le modèle ci-dessous hors du dépôt, puis le
remplir.

**Où la ranger.** Dans le dossier de travail du client à l'atelier, à côté de
`identite-cabinet.json` (`outils/atelier/LISEZMOI.md`) : ce dossier est **hors de tout dépôt Git**.
Le sauvegarder avec lui. Une fiche signée sur papier s'y range scannée. **Jamais** dans ce dépôt,
qui est public : la fiche remplie nomme un cabinet.

**Jamais sur la fiche :** un mot de passe, une clé de récupération, l'identifiant de la box, un nom
de patient, le contenu d'un journal.

Modèle vierge :

```text
RECETTE D'INSTALLATION - bilan posturologique

Client (cabinet-NN) :
Cabinet :
Date :
Installateur :
Personne présente chez le client :
Sur place / à distance :

VERSION
Nom de l'archive (.zip) :
Version affichée au bas du formulaire :
PAQUET.txt (client, version, date, commit) :
Windows (winver) et édition :
Modèle de tablette, version d'Android, version de Chrome :
Adresse réservée dans la box :
Sauvegarde du cabinet (qui, comment) :

RÉSULTATS (OK / RÉSERVE / NON JOUÉ)
A  Avant le jour ................................
B  Installation .................................
C  Tablette, dont refus de mot de passe .........
D  Bilan complet ................................
E  Deux exports du même patient .................
F  File d'attente (C7-T3)
   F2/F3 serveur arrêté puis relancé ............
   F4    Chrome fermé ............................
   F5    Wi-Fi coupé .............................
G  Redémarrage sans session .....................
H  Page d'état depuis la tablette ...............
I  Retour arrière expliqué ......................
J  Bilans d'essai effacés .......................
K  Remise au client .............................

DÉROGATIONS (chiffrement : motif, accord écrit du praticien, date, reconductions)


RÉSERVES (étape, ce qu'on a vu, qui fait quoi, pour quand)


Menus ou messages vus et différents de la procédure :


Installation acceptée : oui / non

Signature de l'installateur :
Signature du client (facultative) :
```
