# Session du 23 décembre 2026 — Le PC répond toujours, et n'écrit qu'une fois

**Durée approximative :** une matinée, en autonomie
**Tâches concernées :** C6-T11, livraison e2 (serveur) ; C3-T4 ; répétition de toutes les fusions
**Branches :** `c6-t11-e2-serveur`, issue de e1 ; `c3-t4-recette`, issue de e2
**Commits :** `f5406b5` (première version), `656e687` (après audit et revue) ; `cb9fc7a` (recette)

## Ce qui a été fait

**Un refus arrive toujours à la tablette.** Sous Windows, un 401 n'était lu qu'une fois sur
vingt : le PC fermait la connexion sans lire l'envoi. Il répond maintenant, puis lit et jette
le reste, 60 Mo et 20 secondes au plus. Mesuré : vingt sur vingt.

**Un même bilan renvoyé n'est écrit qu'une fois**, reconnu à ses octets. Deux bilans
différents de même nom, au même instant, sont gardés tous les deux. Un envoi interrompu rend
408 et non plus 400 : le bilan reste dans la file de la tablette.

**Les onze branches en attente ont été fusionnées ensemble** et jouées en CI pour la première
fois. Le seul conflit, dans `tests.yml` entre C7-T4 et C7-T3a, est résolu dans
`c7-t3-file-navigateur` (`f54c3a4`), qui contient donc C7-T4.

**La recette d'installation est écrite** (C3-T4) : une liste à dérouler au téléphone et une
fiche à signer. Elle n'a jamais été éprouvée.

## Décisions prises

| Décision | Raison | Conséquence |
|---|---|---|
| Attendre le verrou d'écriture dix secondes au plus | Un dossier injoignable empilait les dépôts | 500, et la tablette garde le bilan |
| Écrasement sur micro-coupure d'un partage : tâche à part (C6-T12) | Défaut ancien, et il touche à toute écriture de fichier | Mesures sous Windows d'abord |
| Paquet propre à chaque client : tâche ouverte (C9-T4) | Le mode d'emploi et la fiche de secours du pilote partent chez tous | **Rien ne part au prospect avant** |

## État des tests

Ensemble réuni : 2 239 tests Python, 20 suites Node. CI `51279880981` verte, 11 jobs sur 11,
sur `d7becb0` (branche `repetition-fusion-finale`). 21 mutations du serveur, toutes rouges.

## Constats de sécurité

Audit CONFORME SOUS RÉSERVE, revue À LIVRER. Le constat moyen (verrou sans délai) est corrigé
et relu, sans réaudit. 300 connexions lentes sans mot de passe laissent un dépôt à 0,08 s.
Reste, faible : aucun plafond des lectures jetées simultanées.

## Ce qui reste en suspens

- Une réponse 413 perdue une fois sous Windows, jamais revue en 270 essais, sans cause connue.
- Un vrai partage réseau mort ou lent n'a pas été essayé.
- L'essai sur la tablette réelle (bloc F de la recette).

## Prochaine étape recommandée

`/implementer-tache C9-T4`, dès son contrat relu : c'est le préalable à l'envoi au prospect.

## À savoir pour la prochaine session

- **Après le jour J, fusionner dans l'ordre de `CLAUDE.md`**, puis comparer l'arbre obtenu à
  `repetition-fusion-finale` : il doit lui être identique, documents de `main` mis à part.
- **Répéter les branches entre elles**, pas seulement chacune contre la dernière.
- **zsh** : `"$N:refs/…"` mange les lettres après `:` ; écrire `"${N}:refs/…"`.
