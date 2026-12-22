# Session du 22 décembre 2026 — La file d'attente, dans un vrai Chrome

**Durée approximative :** une soirée, en autonomie.
**Tâches concernées :** C7-T3 (livraison a) ; C6-T11 ouverte, cadrée, commencée
**Branche :** `c7-t3-file-navigateur`, empilée sur e2
**Commits :** `e33c872` (contrat), `d730470` (code), `841f6ba` (relecture)

## Ce qui a été fait

**C7-T3a est livrée sur sa branche.** `tests/test_file_navigateur.js` pilote un vrai Chrome
contre le vrai serveur, en HTTPS, sous Linux et Windows à chaque CI : panne du PC, fermeture
du navigateur, coupure en plein envoi, réponse perdue, deux onglets, mauvais mot de passe,
brouillon. Deux minutes sur le Mac, quatre au plus en CI. Un bilan en attente survit à la
fermeture de Chrome et part seul, identique à l'octet.

**Elle a trouvé dix défauts du produit** (P1 à P10) ; le contrat de correction, quatre de
plus (P11 à P14). Tous sont décrits dans `docs/contrats/C6-T11.md`, sur `c6-t11-file-fiable`.

**La fiche du jour J dit désormais ce que ces messages valent** (§11.1), et son retour
arrière ne se fie plus au seul « Tout est déposé sur le PC ».

## Décisions prises

| Décision | Raison | Conséquence |
|---|---|---|
| Le SHA du jour J ne bouge pas | Au cabinet, `d43350a` n'a aucune file : un envoi raté s'y rattrape à la main. La version gelée réessaie, et copie chaque bilan sur la tablette | Les défauts arrivent au cabinet, décrits dans la fiche |
| Corriger en deux livraisons, l'écran d'abord | Un « déposé » faux est le pire défaut : personne ne cherche le bilan | e1 `c6-t11-e1-navigateur`, en cours ; e2 (serveur) ensuite |
| Doublons reconnus par comparaison des octets | Deux exports diffèrent toujours ; aucun registre nominatif à tenir | Un bilan légitime n'est jamais avalé |
| Pas de service worker (P6) | Il servirait l'ancienne page après un retour arrière | Le mode d'emploi le dira |

## État des tests

2 142 tests Python (nombre inchangé) et 20 suites Node, dont la nouvelle à 12 cas ; sept
mutations, toutes rouges. Run `51174969819` : huit jobs verts sur neuf, macOS annulé faute de
machine et relancé ; les modules modifiés ont été joués sur le Mac.

## Constats de sécurité

Aucun audit : le produit ne change pas. **Cinq tests écrivaient dans `journal.log` ou
`technique.log` à la racine du dépôt**, donc dans les journaux réels d'un poste qui porte un
cabinet. Corrigé, et gardé en CI.

## Ce qui reste en suspens

- **P10** : sous Windows, le refus d'un dépôt pour mot de passe se perd (154 fois sur 155).
  Il n'est pas mesuré sur `d43350a`, ni sur Chrome Android.
- **P12** : deux bilans différents de même nom, au même instant : le second écrase le
  premier. Très improbable avec une seule tablette.
- L'essai de la file à la main, **sur la tablette**, reste dû.
- Deux questions à Baptiste : les PDF sont-ils déplacés dans les minutes qui suivent leur
  arrivée ? Les textes du §7.2 du contrat conviennent-ils à la praticienne ?

## Prochaine étape recommandée

`/implementer-tache C6-T11` : terminer, auditer et relire e1, puis e2.

## À savoir pour la prochaine session

- **Ne pas lancer `npm test` depuis le dépôt principal** avant la fusion de cette branche :
  `main` porte encore les tests qui écrivent dans les journaux.
- **Un test peut ne passer que grâce à la fuite d'un autre** : un sixième comptait des lignes
  que le fautif consommait à sa place. Jouer les modules un par un l'a montré.
- **Une réponse envoyée sans lire le corps se perd sous Windows** ; un relais entre le client
  et le serveur masque ce défaut.
- **Chrome crée le fichier téléchargé vide, à son nom final** : attendre `%PDF` et `%%EOF`.
