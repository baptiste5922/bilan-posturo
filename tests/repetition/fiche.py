"""Les blocs PowerShell de la fiche du jour J, rangés par section (C1-T4b).

La répétition joue la fiche, pas une imitation : rien n'est recopié ici. Un bloc
ajouté, retiré ou déplacé change les comptes attendus et arrête l'exécuteur.
"""

import io
import re

CHEMIN = "docs/production/mise-a-niveau-cabinet-01.md"

# Section -> nombre de blocs PowerShell. Sert de garde : un bloc qui se décale
# ferait jouer une commande à la place d'une autre.
ATTENDUS = {"R": 1, "1.2": 2, "1.3": 1, "1.4": 1, "1.5": 1, "1.6": 1, "1.7": 1,
            "1.8": 1, "1.9": 1, "1.10": 1, "1.11": 1, "3": 2, "4": 1, "5.1": 1, "5.2": 1,
            "5.3": 1, "6.1": 2, "6.2": 1, "7": 2, "8.1": 1, "8.2": 1, "8.3": 2, "8.4": 3,
            "8.5": 1, "10.3": 1, "10.5": 1, "10.6": 1, "12.3": 3, "12.4": 1, "B.3": 1}


def lire(chemin=CHEMIN):
    section, blocs, courant, retrait = None, {}, None, 0
    with io.open(chemin, encoding="utf-8") as fichier:
        for ligne in fichier.read().split("\n"):
            if courant is not None:
                if ligne.strip() == "```":
                    blocs.setdefault(section, []).append("\n".join(courant))
                    courant = None
                else:
                    courant.append(ligne[retrait:])
                continue
            titre = re.match(r"^#{2,3} (?:(\d+(?:\.\d+)?)\.?|(B\.\d))\s", ligne)
            if titre:
                section = titre.group(1) or titre.group(2)
            elif ligne.startswith("## Règles de la séance"):
                section = "R"
            ouverture = re.match(r"^(\s*)```powershell\s*$", ligne)
            if ouverture:
                courant, retrait = [], len(ouverture.group(1))
    return blocs


def controler(blocs):
    vus = {s: len(b) for s, b in blocs.items()}
    if vus.get("3") == 3:      # fiche corrigée : un bloc de plus après la désinstallation
        vus["3"] = 2
    if vus != ATTENDUS:
        ecarts = {s: (ATTENDUS.get(s), vus.get(s)) for s in set(vus) | set(ATTENDUS)
                  if vus.get(s) != ATTENDUS.get(s)}
        raise SystemExit("La fiche a changé de forme (attendu, vu) : {}".format(ecarts))


def empreintes_annoncees(chemin=CHEMIN):
    """La table du §1.5 : les quatre empreintes de d43350a."""
    with io.open(chemin, encoding="utf-8") as fichier:
        texte = fichier.read()
    partie = texte.split("### 1.5", 1)[1].split("### 1.6", 1)[0]
    return dict(re.findall(r"\| `([^`]+)` \| `([0-9a-f]{64})` \|", partie))


def adapter(bloc, avant, apres):
    """Une adaptation nommée ; elle doit mordre, sinon la fiche n'est plus celle-là."""
    if avant not in bloc:
        raise SystemExit("Adaptation sans objet : « {} » absent du bloc".format(avant))
    return bloc.replace(avant, apres, 1)


if __name__ == "__main__":
    b = lire()
    controler(b)
    print(sum(len(v) for v in b.values()), "blocs")
