# Composants tiers

`bilan-posturo` est publié sous [Business Source License 1.1](LICENSE), mais
embarque deux bibliothèques JavaScript tierces, vendorisées dans
`formulaire/lib/` et versionnées telles quelles. Les deux sont sous licence
**MIT**, dont le texte figure une fois ci-dessous — leur licence propre n'est
pas affectée par celle du dépôt.

Le paquet **poste nu** redistribue en plus un Python embarqué et trois roues :
voir « Paquet poste nu », à la fin de ce fichier.

## jsPDF

- **Version :** 4.2.1
- **Fichier :** `formulaire/lib/jspdf.umd.min.js`
- **Titulaire du droit d'auteur :** James Hall et les contributeurs du projet
  jsPDF (voir le bandeau `/** @license` en tête du fichier)
- **Licence :** MIT
- **Site :** <https://github.com/parallax/jsPDF>

## html2canvas

- **Version :** 1.4.1
- **Fichier :** `formulaire/lib/html2canvas.min.js`
- **Titulaire du droit d'auteur :** Niklas von Hertzen (voir le bandeau `/*!`
  en tête du fichier)
- **Licence :** MIT
- **Site :** <https://github.com/niklasvh/html2canvas>

Les bandeaux de licence déjà présents en tête de chacun des deux fichiers ne
sont pas retirés : ils sont la preuve que l'attribution voyage avec le code,
y compris dans l'archive livrée au cabinet.

## Texte de la licence MIT (jsPDF et html2canvas)

```
MIT License

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## RFC 8032 — Ed25519

- **Fichier :** `serveur/signature_ed25519.py` (vérification seule)
- **Origine :** RFC 8032, *Edwards-Curve Digital Signature Algorithm (EdDSA)*,
  S. Josefsson et I. Liusvaara, janvier 2017 — §5.1.3 (décodage d'un point) et
  §5.1.7 (vérification) — <https://www.rfc-editor.org/rfc/rfc8032>
- **Licence :** les « Code Components » de la RFC (son §6) sont publiés sous la
  licence BSD simplifiée de l'IETF Trust (Trust Legal Provisions,
  <https://trustee.ietf.org/license-info>)
- **Ce qui est repris :** l'algorithme du §5.1 et les cinq vecteurs d'essai du
  §7.1 (`tests/donnees/externes/rfc8032-ed25519.json`, qui ne part pas au cabinet). Le
  code est écrit en français, en Python pur ; qu'il reprenne ou non la structure
  du §6, la mention figure ici et dans l'en-tête du module, pour ne laisser aucun
  doute sur une copie livrée chez un client.

## Paquet poste nu : Python embarqué et roues

Les quatre éléments qui suivent ne partent **que dans le paquet poste nu**
(`fournitures/`). Ni le dépôt, ni le paquet standard ne les portent. Leur seule
source est `outils/installateur/epingles.json` (adresse et empreinte SHA-256).

Ce qui est dit d'eux ici a été lu le 21 décembre 2026 **dans les archives
épinglées elles-mêmes**, empreintes vérifiées : leurs textes de licence, leurs
métadonnées et les informations de version de leurs binaires. C'est un relevé,
non un avis juridique (voir « Questions pour le conseil »). Une version montée
dans `epingles.json` impose de relire l'archive neuve et de reprendre sa section.

## Python (distribution embarquable pour Windows)

- **Version :** 3.14.11
- **Fichier :** `python-3.14.11-embed-amd64.zip`
- **Licence :** Python Software Foundation License Version 2 ; le même texte
  reproduit les accords BeOpen.com, CNRI et CWI des versions historiques, et la
  licence BSD « zéro clause » du code de la documentation
- **Site :** <https://www.python.org/>
- **Texte :** `LICENSE.txt`, à la racine de l'archive

Composants que ce `LICENSE.txt` énumère :

| Composant | Ce que le texte en dit |
|---|---|
| Code distribuable de Microsoft | Conditions supplémentaires, reproduites ci-dessous |
| bzip2 et libbzip2 1.0.8 | Conditions propres, Julian R Seward |
| libffi | Texte de permission, Anthony Green, Red Hat, Inc. et autres |
| Zstandard | « BSD License », Meta Platforms, Inc. et ses filiales |
| (sans intitulé) | Le texte de l'Apache License 2.0, sans dire quel composant il couvre |
| (sans intitulé) | Deux textes aux noms des Regents of the University of California, de Sun Microsystems, Scriptics, ActiveState et autres (le second ajoute Apple Inc.), sans dire quel composant ils couvrent |

L'archive contient aussi des composants que `LICENSE.txt` **ne nomme pas** :

| Fichier de l'archive | Ce que le binaire déclare |
|---|---|
| `libcrypto-3.dll`, `libssl-3.dll` | OpenSSL 3.5.10, « Copyright 1998-2026 The OpenSSL Authors » |
| `sqlite3.dll` | SQLite 3.50.4 |
| `libtommath.dll` | Aucune information de version |
| `pyexpat.pyd` | Expat 2.11.0 |
| `_decimal.pyd` | libmpdec |
| `vcruntime140.dll`, `vcruntime140_1.dll` | Microsoft Visual Studio, © Microsoft Corporation |

Conditions supplémentaires, recopiées de `LICENSE.txt` :

```
Additional Conditions for this Windows binary build
---------------------------------------------------

This program is linked with and uses Microsoft Distributable Code,
copyrighted by Microsoft Corporation. The Microsoft Distributable Code
is embedded in each .exe, .dll and .pyd file as a result of running
the code through a linker.

If you further distribute programs that include the Microsoft
Distributable Code, you must comply with the restrictions on
distribution specified by Microsoft. In particular, you must require
distributors and external end users to agree to terms that protect the
Microsoft Distributable Code at least as much as Microsoft's own
requirements for the Distributable Code. See Microsoft's documentation
(included in its developer tools and on its website at microsoft.com)
for specific details.

Redistribution of the Windows binary build of the Python interpreter
complies with this agreement, provided that you do not:

- alter any copyright, trademark or patent notice in Microsoft's
Distributable Code;

- use Microsoft's trademarks in your programs' names or in a way that
suggests your programs come from or are endorsed by Microsoft;

- distribute Microsoft's Distributable Code to run on a platform other
than Microsoft operating systems, run-time technologies or application
platforms; or

- include Microsoft Distributable Code in malicious, deceptive or
unlawful programs.

These restrictions apply only to the Microsoft Distributable Code as
defined above, not to Python itself or any programs running on the
Python interpreter. The redistribution of the Python interpreter and
libraries is governed by the Python Software License included with this
file, or by other licenses as marked.
```

## cryptography

- **Version :** 51.0.1
- **Fichier :** `cryptography-51.0.1-cp311-abi3-win_amd64.whl`
- **Licence :** Apache-2.0 OR BSD-3-Clause, au choix
- **Site :** <https://github.com/pyca/cryptography>
- **Texte :** `cryptography-51.0.1.dist-info/licenses/` (`LICENSE`,
  `LICENSE.APACHE`, `LICENSE.BSD`)

La roue compile d'autres composants dans
`cryptography/hazmat/bindings/_rust.pyd`, déclarés dans
`cryptography-51.0.1.dist-info/sboms/` :

- **OpenSSL 4.1.1** (`sbom.json`, construit avec `no-shared`). L'inventaire
  n'indique pas sa licence et la roue n'en porte pas le texte.
- **Des caisses Rust** (`cryptography-rust.cyclonedx.json`), sous les expressions
  `Apache-2.0 OR BSD-3-Clause`, `BSD-3-Clause`, `MIT`, `Apache-2.0`,
  `MIT OR Apache-2.0`, `Apache-2.0 OR GPL-2.0-only` (`self_cell`),
  `Apache-2.0 WITH LLVM-exception` (`target-lexicon`) et
  `(MIT OR Apache-2.0) AND Unicode-3.0` (`unicode-ident`). La roue ne porte pas
  leurs textes.

## cffi

- **Version :** 2.1.1
- **Fichier :** `cffi-2.1.1-cp314-cp314-win_amd64.whl`
- **Licence :** MIT-0 (« MIT No Attribution »)
- **Site :** <https://github.com/python-cffi/cffi>
- **Texte :** `cffi-2.1.1.dist-info/licenses/LICENSE`

## pycparser

- **Version :** 3.12
- **Fichier :** `pycparser-3.12-py3-none-any.whl`
- **Licence :** BSD-3-Clause, Eli Bendersky
- **Site :** <https://github.com/eliben/pycparser>
- **Texte :** `pycparser-3.12.dist-info/licenses/LICENSE`

## Questions pour le conseil (paquet poste nu)

À poser avec celles de `docs/juridique/`, avant le premier envoi :

1. Que demande à l'éditeur la clause Microsoft qui veut que les utilisateurs
   acceptent des conditions protégeant ce code au moins autant que les siennes ?
2. Faut-il joindre au paquet les textes que les archives ne portent pas :
   composants non nommés du Python embarqué, OpenSSL et caisses Rust de
   `cryptography` ?
3. Les roues ne sont pas installées : elles ne sont extraites que le temps de
   fabriquer le certificat, mais partent dans le paquet et restent dans
   `fournitures/roues/`. Cela change-t-il ce qui est dû ?
