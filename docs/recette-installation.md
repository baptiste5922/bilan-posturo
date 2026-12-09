# Recette d'installation d'un cabinet

Liste de contrôle de l'installation sur le PC du cabinet. Elle est amorcée par
C4-T6 (chiffrement) ; C3-T4 l'étendra aux autres étapes.

## Étape : chiffrement du disque (bloquante)

Les bilans sont des données de santé. Un PC volé dont le disque est en clair,
c'est tous les bilans du cabinet lisibles : `installer-demarrage.ps1` refuse donc
de s'achever si le volume qui porte `dossier_pdf` (clé du `config.json`, défaut
`bilans` à la racine de l'application) n'est pas protégé.

1. **Vérifier sans rien modifier**, console PowerShell administrateur, dans le
   dossier de l'application :
   `.\installer-demarrage.ps1 -Verifier`
   La ligne `Chiffrement :` dit `chiffre`, `non chiffre` ou `non verifiable`, et
   un avertissement signale si l'installation serait refusée. Un dossier sur un
   chemin réseau (UNC) ou sur un lecteur réseau est « non vérifiable » : le
   volume est celui d'un autre PC, et on ne devine pas.
2. **Activer le chiffrement** si besoin : BitLocker (Windows Pro) ou
   « Chiffrement de l'appareil » (Paramètres > Confidentialité et sécurité).
   Le script constate, il n'active rien.
3. **Sauvegarder la clé de récupération chez le praticien** (impression rangée
   avec ses documents, ou son compte Microsoft à lui). **Jamais chez l'éditeur** :
   avec cette clé, le disque entier se lit.
4. Relancer l'installation, puis `-Verifier` : `Chiffrement : chiffre`.

### Dérogation

Si le chiffrement est réellement impossible (poste de démonstration, édition de
Windows sans chiffrement, accord écrit du praticien) :

`.\installer-demarrage.ps1 -DerogationChiffrement "motif précis"`

Le motif ne peut pas être vide. La dérogation est consignée, une ligne par
installation, dans `derogation-chiffrement.txt` à la racine de l'application :
date, volume (une lettre), état constaté, motif. Rien d'un patient, aucun chemin
de bilan. Ce fichier n'est pas versionné et reste sur le PC.

### À savoir

- Le contrôle n'a lieu qu'**à l'installation**. Un PC déjà installé, qui
  redémarre ou dont le serveur redémarre, n'est jamais rendu injoignable par lui.
- Au cabinet pilote, rien ne change tant qu'on ne relance pas l'installation. À la
  visite C1-T4b, si le PC n'est pas chiffré : activer BitLocker, ou relancer avec
  la dérogation motivée.
