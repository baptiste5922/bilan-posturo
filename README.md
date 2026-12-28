# Postural Assessment

[![tests](https://github.com/baptiste5922/bilan-posturo/actions/workflows/tests.yml/badge.svg)](https://github.com/baptiste5922/bilan-posturo/actions/workflows/tests.yml)
[![licence: BUSL-1.1](https://img.shields.io/badge/licence-BUSL--1.1-orange.svg)](LICENSE)

Tablet application for recording postural assessments, with PDF generation and
automatic delivery to the practice workstation.

Built for a podiatry practice to replace paper forms: the practitioner fills in
the form on a tablet during the consultation, annotates the diagrams with a
stylus, and the assessment lands as a PDF on the practice computer with no
further handling.

Now used daily by the podiatrist for every postural assessment. PDF generation
produces structured reports that can be sent on directly, and saves time on
write-up.

**No data leaves the local network.** No cloud, no third-party service, no
account to create. No health data and no practice data ever leaves the practice PC.
The one optional exception is the update client: **only if** an update address is
written in `config.json` (it is empty by default), it makes three anonymous HTTPS
`GET` requests to that address, with no body, no identifier, no version number and
nothing from the practice, and installs a package only if it is signed by a key
already installed on the PC. With no address, nothing is ever sent.

---

## How it works

```
    Tablet                          Practice PC
┌──────────────┐                 ┌──────────────────┐
│     Form     │                 │    serveur.py    │
│  + stylus    │ ──── HTTPS ───► │  (stdlib only)   │
│  → jsPDF     │   POST /depot   │        ↓         │
│  → queue     │ ◄─── GET ────── │ C:\Bilan_entrants│
│  (IndexedDB) │     /sante      │  (scheduled task)│
└──────────────┘                 └──────────────────┘
```

The PDF is produced **client-side** by html2canvas and jsPDF: the server only
receives an already-assembled file. It needs no Python dependency beyond the
standard library.

---

## Features

- Complete assessment form (history, examinations, orthotics)
- Stylus annotation over the skeletal diagrams and footprint charts, with a
  choice of colour and stroke width
- Multi-page PDF generation in the browser
- Automatic delivery to the practice workstation, falling back to a local
  download if the server is unreachable
- **Persistent delivery queue**: a generated assessment is stored in the
  browser before any upload and retried until the server acknowledges it, so a
  stopped server delays a delivery rather than losing one
- Automatic draft saving: a tablet that runs out of battery does not lose the
  work in progress
- Starts with the workstation as a scheduled task, with automatic restart
- HTTP Basic authentication over HTTPS
- Local copy to a desktop machine via the File System Access API

---

## Requirements

- Python 3.9 or later
- A PC and a tablet on the same local network
- `cryptography` — **only** to generate the certificates. The server itself
  runs on the standard library alone, so nothing extra has to be installed at
  the practice.

```bash
python -m pip install cryptography
```

---

## Setup

**1. Set the credentials, and the practice identity**

```bash
python serveur/serveur.py --config
```

The password is hashed with PBKDF2-SHA256 (240,000 iterations, random salt)
and written to `config.json`. It is never stored in clear text.

The same command also prompts for the practice identity (practitioner's name,
address, email, phone) — printed in the PDF header, never written to the
repository. An empty answer keeps the current value of the username and of
each identity field, so re-running `--config` to change only the password
leaves the identity untouched. The password itself is always asked again:
at an already-installed practice that only adds its identity, type the
**current** password, or the tablet loses access until the new one is entered. Skipping this step
is not an option: the server starts anyway but warns on its console, and
**export is refused** until the identity is set — a health document without a
practice header cannot be filed. Details, the file-naming template, and the
upgrade path for an already-installed practice: `docs/configuration.md`.

**2. Generate the authority and the certificate**

```bash
python serveur/generer_autorite.py 192.168.1.13
```

Declare every address of the machine if it has several interfaces:

```bash
python serveur/generer_autorite.py 192.168.1.11 192.168.1.13
```

This produces a local certificate authority (`autorite.crt`, 10 years) and a
server certificate signed by it (825 days). The authority is reused from one
run to the next, so changing IP address requires no reinstallation on the
tablet.

**3. Install the authority on the devices**

Android — Settings → Security → Encryption & credentials → Install from
storage → **CA certificate** → `autorite.crt`

Windows — from a console opened **as administrator** (the PC-wide store, so every
account and every browser trusts it): `Import-Certificate -FilePath autorite.crt -CertStoreLocation Cert:\LocalMachine\Root`

**4. Start**

```bash
python serveur/serveur.py
```

**5. Install the automatic start** (Windows, as administrator)

```powershell
.\installer-demarrage.ps1
```

Registers two scheduled tasks, both as SYSTEM: `BilanPosturo` — at system startup,
restarted within five minutes — and `BilanPosturo-MiseAJour` — the update client
(`serveur\maj.py verifier`), run three minutes after startup and then every hour, one
hour at most, **inactive until an update address is configured**. It also opens the
firewall port and prints the address to use on the tablet.
`.\desinstaller-demarrage.ps1` removes both tasks (the update one first, and it refuses
while an update is running) and reverts to manual start. On a "bare PC" installation,
`Desinstaller.cmd` removes everything the installation put on the PC and keeps the
application folder.

The installer also refuses to finish if the volume holding the PDFs
(`dossier_pdf`) is not protected by BitLocker, unless it is rerun with
`-DerogationChiffrement "<reason>"`, which is recorded in
`derogation-chiffrement.txt`. `-Verifier` reports the state without changing
anything; see `docs/recette-installation.md`.

Without this step the server depends on someone double-clicking
`demarrer-serveur.bat` every morning, and a workstation that rebooted
overnight greets the first patient with `ERR_CONNECTION_REFUSED`.

Because the task runs as SYSTEM, `dossier_pdf` must be an absolute local path
or a UNC path: a network drive mapped in the practitioner's session does not
exist for SYSTEM.

What SYSTEM runs must not be modifiable by an ordinary account, so the installer
checks it, and refuses with the gesture to make, before changing anything:

- Python must be installed **for all users** (`pythonw.exe` under `Program Files`), or
  passed by its full path with `-Python <path to pythonw.exe>`. A virtual environment
  is refused;
- the application folder belongs at the **root of a drive** (`C:\BilanPosturo`), not
  under the user profile (Downloads, Documents, Desktop): the installer judges its
  parents too;
- once it has checked, it restricts the folder's permissions (`serveur\`, `formulaire\`,
  secrets), and **commands that write there** (`serveur.py --config`,
  `demarrer-serveur.bat`) are run in an administrator console with the **full path
  of the checked `python.exe`**, never the one found through `PATH`.

`-Verifier` runs all these checks and changes nothing. Details and rollback:
`docs/exploitation.md`, `docs/USER-GUIDE.md`, `docs/recette-installation.md`.

## Configuration

`config.json`, created by `--config`:

| Key | Purpose |
|---|---|
| `port` | Listening port (8000 by default) |
| `dossier_pdf` | Where assessments are written, absolute or relative to the project |
| `utilisateur` | HTTP Basic username |
| `mot_de_passe` | PBKDF2 digest, never the password itself |
| `certificat` / `cle_privee` | Paths to the TLS files |
| `journal_technique` | `true` by default; `false` turns off the second, non-identifying log (see below) |
| `page_etat` | `true` by default; `false` switches off the authenticated diagnostic page `GET /etat`, which then answers as if it did not exist. Only `true` enables it. The page is read-only (version, start time, last delivery, free disk, certificate expiry and renewal status, practice identity, state of the last software update, last lines of `technique.log`) and shows no address or file name; details in `docs/exploitation.md`, "La page d'état" |
| `reemission_automatique` | `true` by default; `false` stops the server from reissuing its own certificate as it nears expiry (and from ever opening the authority's key); the status page then reads `desactivee` and points to the manual reissue. Only `true` enables it. The new certificate keeps the same key, authority and addresses, is checked by TLS against `autorite.crt` before it is served, and the old one is kept as `certificat.precedent.pem`; details in `docs/exploitation.md`, "Le certificat serveur expire" |
| `conservation_journaux_mois` | Retention of both logs, in months of 30 days: an integer from 1 to 120, `6` by default (anything else falls back to 6). Each log is archived past 5 MB or one month; an archive is deleted once its first line is older than this minus one day; checked at startup, at each rotation, at most once a day on write, and every six hours while the server runs |
| `licence_mode` | `inactive` by default, and for any other value (a typo never refuses an export). `avertir` shows banners about the subscription but never refuses; `exiger` also refuses to produce a **new** assessment once the licence has been expired for more than 30 days, on both the PC's and the tablet's clocks. Read at startup; the licence file `licence-abonnement.json` is re-read on each request. Details: `docs/configuration.md`, section 9; publisher's sheet: `docs/cle-licence.md` (French) |
| `mise_a_jour` | Block read by `serveur/maj.py` only; the server ignores it. `client`: `cabinet-NN`, the client this PC belongs to (required to apply a package; a package signed for another client is refused). `adresse`: the HTTPS address of the update package, ending in `.zip` — absent or `""` means **update disabled, no connection ever made**. `plage`: `"HH:MM-HH:MM"`, default `"20:00-07:00"`, the hours in which an update may be applied. `calme_minutes`: 1 to 240, default `30`, minutes without any request the server must have seen. `au_demarrage`: `true` by default, allows an update outside the range just after the system started (see the caveat on Windows Fast Startup in `docs/mise-a-jour.md`). `proxy`: `""` or `http://host:port`, the only proxy ever used (the environment is never read). A wrong value is never replaced by its default: nothing is applied. Details in `docs/configuration.md`, section 8, and `docs/mise-a-jour.md` (French) |
| `cabinet` | Practice identity (name, address, email, phone, logo path, file-naming template), set by `--config`, served by `GET /cabinet` (authenticated). The logo path is checked once at startup: only `images/cabinet/<name>.png|jpg` or the default `images/favicon.jpeg`; a refused logo means no logo, never a broken export. Details: `docs/configuration.md` |

---

## Security

The project handles health data. The following choices follow from that.

**Transport** — TLS 1.2 floor, ALPN advertised. The server refuses to start
without a valid certificate: no silent fallback to plain HTTP.

**Authentication** — HTTP Basic over TLS. The password is checked by
constant-time comparison over bytes. Both checks (username and password) always
run, with no short-circuit that would reveal through response timing whether
the username exists. After ten rejected credentials, each further rejection is
delayed (0.5 s, doubling, capped at 3 s); valid credentials are never delayed
and reset the count, and a request without credentials is never counted. The
count is global and kept in memory only, forgotten after five minutes without a
new failure. Rejections are logged in `technique.log` as an aggregate count,
with no address.

**Exposed surface** — two independent barriers. The web root is
`formulaire/`, which contains nothing but the form itself: `config.json`, the
private keys, `journal.log` and the Python source all live one level up and are
simply not inside the served tree. On top of that, only the extensions
`.html`, `.css`, `.js`, `.json`, `.png`, `.jpg`, `.jpeg`, `.svg`, `.ico` are served, on
`GET` as well as on `HEAD`. Either barrier alone would be enough; a mistake in
one is caught by the other. A symbolic link or an NTFS junction placed under
`formulaire/` is never followed: it answers 404, exactly like a missing file
(C6-T6). And the server refuses to start if `formulaire/` itself resolves to
the installation folder or above it, or contains `dossier_pdf`: the reason
goes to `technique.log` as a closed `DEMARRAGE_REFUSE` code, never a path
(C6-T7). The extension filter and the containment check read the same
decoded path the server will open; no directory listing is ever produced; a
request target that does not start with `/` answers 400, after
authentication; a malformed path answers 403 or 404, never a closed
connection (C6-T5).

**File delivery** — sanitised filename (directory traversal neutralised,
Unicode normalisation, truncation), `%PDF-` signature verified, 30 MB ceiling,
write to a temporary file followed by an atomic rename. An interrupted transfer
never leaves a partial PDF behind. Existing names are suffixed rather than
overwritten, and the very same file sent again is recognised instead of being
written twice.

**Health probe** — `GET /sante` answers `{"etat":"ok"}` without
authentication. It is the one unauthenticated route, and deliberately so: the
tablet uses it to tell a stopped server from a rejected password, which a 401
could not do. It discloses nothing beyond the open port, which already answers
401 to anyone who asks — no version, no paths, no counts — and is not written
to the log.

**Licence route** — `GET /licence` is **authenticated** like every route but
`/sante`. It answers four keys only (`mode`, `etat`, `fin`, `limite_export`):
no client name, no reason, no path. The server never refuses a delivery because
of the licence; only the tablet can refuse to produce a *new* assessment, and
only in `exiger` mode when both clocks agree the licence is past its 30-day
grace. The licence is a signed file, `licence-abonnement.json` (never committed),
checked with the Ed25519 verifier already used for update packages and with a
key list kept separate from the update one; setting `licence_mode`:
see the configuration table above, `docs/configuration.md` section 9 and
`docs/cle-licence.md` (French).

**Headers** — `X-Content-Type-Options: nosniff`, `Referrer-Policy:
no-referrer`, `Cache-Control: no-store`, `X-Frame-Options: DENY`. The `Server`
header is a plain `bilan-posturo`, with no Python version.

**Content-Security-Policy** — every response carries exactly one, chosen
closed by default. The form and its files get a strict policy:
`default-src 'self'`, no `unsafe-inline` and no `unsafe-eval`; the only
exceptions are the hash of the one `<style>` that html2canvas inserts during
capture, and `data:` images, which html2canvas uses to probe SVG support and
measure fonts. The backup form `index-v1.html`, frozen byte for byte, still
starts its export from an inline `onclick`: it gets a navigation-only policy
(`object-src`, `base-uri`, `form-action`, `frame-ancestors`), so that a faulty
form policy can never take the backup down with it. The `/etat` page keeps
`style-src 'unsafe-inline'` under `default-src 'none'`: no script can run
there. Everything else — `/sante`, `/cabinet`, `/licence`, `/depot`, 401 and error
responses — gets `default-src 'none'`. No `report-uri`: nothing is sent
anywhere.

### Known limitations

This system is designed for a trusted local network, on a single workstation.
It is not suitable for exposure to the internet: the delay on rejected
credentials slows each rejection but does not bound the rate of attempts
(parallel connections are not throttled; PBKDF2 remains the real cost), and
there is no encryption at rest for the delivered PDFs.

The delivery queue only makes progress while the form is open in the browser:
queued assessments survive a closed tab, but retries resume when the page is
loaded again. There is no service worker, and no background delivery.

Because the certificate authority is local, its private key
(`autorite-cle.pem`) must stay on the practice machine. Anyone holding it can
mint a certificate trusted by every device where `autorite.crt` is installed.

---

## Files that must never be committed

The bundled `.gitignore` excludes them:

```
config.json          password digest
*.pem                server and authority private keys
autorite.crt         local authority certificate
journal.log*         IP addresses, timestamps (and its rotated archives)
licence-abonnement.json  a practice's subscription licence (it names the client); a CI check refuses it in a tracked file
technique.log*       installation fingerprint, no IP and no patient name — still kept out of the repo
bilans/              health data
Bilan_entrants/
BilanPosturo-*.zip   distribution archives
BilanPosturo-*.zip.manifeste.json  .manifeste.sig   signed manifest of an archive (names the client)
mise-a-jour/         the update client's working folder on the practice PC (copied package, backup, state), reserved to SYSTEM and administrators
adresse-publication.json  a client's update address, kept in the workshop folder of that client (it identifies the client and opens its package); a test refuses any URL of that shape in a tracked file
formulaire/images/cabinet/   the client's own logo, placed on the practice PC only
identite-cabinet.json  apercu-atelier.html   workshop files of a client, kept outside the repository
node_modules/        build-time only; formulaire/lib/ is committed
__pycache__/  *.pyc
.DS_Store
```

`formulaire/lib/` holds the two vendored browser libraries and **is**
committed, so a fresh clone generates PDFs without any install step.

---

## Layout

```
bilan-posturo/
├── formulaire/             everything served to the tablet — the web root
│   ├── index.html          production shell: renders the schema at load time
│   ├── index-v1.html       frozen V1, the one-tap fallback (C1-T3b)
│   ├── moteur/rendu.js     the rendering engine (C1-T3)
│   ├── schema.json         the form's content, read by moteur/rendu.js
│   ├── version.json        the single version number (server, footer, technique.log)
│   ├── script.js           PDF, stylus, draft, delivery
│   ├── style.css
│   ├── lib/                jspdf + html2canvas, committed
│   └── images/             skeletal diagrams, footprints, logo
├── clients/                one folder per client: its form schema (C1-T4a)
│   └── cabinet-01/schema.json   mirrored by formulaire/schema.json, kept equal by a test
├── blocs/                  reusable schema fragments, cut from cabinet-01 (C1-T5)
├── templates/              starting recipes for a new client (C1-T5), composed by
│                           `node outils/composer-schema.js templates/<name>.json`
├── serveur/
│   ├── serveur.py          HTTPS server and delivery endpoint
│   ├── generer_autorite.py certificate authority + server certificate
│   ├── installation.py     what `installer-demarrage.ps1` runs: judges the Python and folder
│   │                       permissions, sets them, probes the server (C3-T3b)
│   ├── signature_ed25519.py  Ed25519 verification, pure Python (C5-T1)
│   ├── paquet_signe.py     checks a signed update package; extracts nothing
│   └── maj.py              update client: fetches (C5-T2b) or is given a signed package, applies it in the night range, rolls back by itself (C5-T2a)
├── docs/                   practitioner guides, French and English
├── outils/
│   ├── faire-paquet.sh     builds the archive to install at the practice:
│   │                       `sh outils/faire-paquet.sh cabinet-01` (client is required);
│   │                       `--poste-nu --atelier <workshop folder>` also builds the "bare PC"
│   │                       package for a Windows PC with no Python (it carries `Installer.cmd`,
│   │                       `Desinstaller.cmd`, the setup scripts, the pinned embedded Python and the
│   │                       client's identity, C3-T3d, C3-T3e)
│   ├── partager-paquet.sh  serves that archive over the local network
│   ├── signer-paquet.py    publisher tool: key, signature, check of a package
│   │                       (`docs/cle-publication.md`, French)
│   ├── composer-schema.js  workshop tool: composes and checks a client schema
│   ├── installateur/       `epingles.json` (the pinned embedded Python and wheels) and `fournitures.py`
│   │                       (downloads, verifies and assembles them for the "bare PC" package)
│   └── atelier/            workshop tool: builds a whole client (schema, identity, logo,
│                           preview) in a folder outside any Git repository
├── tests/                  Python for the server, Node for the delivery queue
├── demarrer-serveur.bat    manual Windows launcher, useful to see errors
├── Installer.cmd           "bare PC" double-click: asks for elevation (only in that package)
├── installer-poste.ps1     runs the two setup scripts in turn, resumes, keeps installation.log,
│                           undoes a first installation that fails
├── Desinstaller.cmd        "bare PC" double-click to remove it (only in that package)
├── desinstaller-poste.ps1  removes tasks, firewall rule, authority, embedded Python; keeps the
│                           assessments, the configuration and the keys
├── preparer-poste.ps1      "bare PC" setup (only in that package): Python, identity, certificate, store
├── installer-demarrage.ps1 registers the two scheduled tasks and the firewall rule
├── desinstaller-demarrage.ps1
└── config.json             not committed; created at the root at setup
```

Runtime state — `config.json`, `journal.log`, `technique.log`, the
certificates and `bilans/` — lives at the project root, never inside
`formulaire/`. One exception: the client's logo, in
`formulaire/images/cabinet/`, which Git ignores and `faire-paquet.sh` refuses
to package (`docs/configuration.md`, §7).


The code is in French, and so are the two documents the practice actually uses:
the software is deployed in a French practice and its sole user works in
French. Those two are the only documents a package carries; the technical
documentation is `docs/exploitation.md`. `docs/USER-GUIDE.md` and
`docs/READ-ME-FIRST.txt` are older English translations, kept in the repository
and not shipped.

---

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| `ERR_EMPTY_RESPONSE` | TLS handshake failed, or an exception in a thread (a malformed path no longer causes it). Check `journal.log`, which records TLS rejections explicitly. |
| `ERR_SSL_PROTOCOL_ERROR` | An old process holds the port and answers in plain text. On Windows, `Get-NetTCPConnection -LocalPort 8000`. |
| `ERR_CERT_AUTHORITY_INVALID` | `autorite.crt` missing from the trust store, or the browser was not restarted. |
| `ERR_CERT_COMMON_NAME_INVALID` | The address being visited is not in the `subjectAltName`. Regenerate, declaring that address. |
| Port unavailable at startup | An instance is already running. |

`journal.log` records every request, every TLS negotiation failure and every
exception traceback. Control characters sent by a client are escaped
(`\x1b`), so reading the log in a console is safe.

---

## Technical notes

A few non-obvious points hit during development, written down here because they
recur in any TLS server built on the standard library.

**ALPN** — without `set_alpn_protocols`, Chrome closes the connection without
sending a single byte, where curl silently falls back to HTTP/1.1. The symptom
is an `ERR_EMPTY_RESPONSE` with no server-side trace at all.

**TLS negotiation off the main thread** — when the listening socket is wrapped
with the default settings, negotiation happens inside `accept()`, on the thread
that runs `serve_forever()`, with no timeout: a single silent TCP connection
freezes the whole server. The socket is therefore wrapped with
`do_handshake_on_connect=False`, and `ServeurBilan.finish_request` negotiates in
each connection's own thread, with a 10 s overall deadline. It also logs the
failures that `socketserver` would otherwise swallow without a trace
(`TLS_REFUSE`, including `raison=delai-depasse` for a connection that never
negotiates), never with the client's address.

**`SO_REUSEADDR`** — the semantics differ by platform. On Windows it lets two
processes bind the same port, the old one still answering while the new one
reports a successful start. The flag is therefore conditioned on `os.name`.

**`hmac.compare_digest`** — raises `TypeError` on a string containing a
non-ASCII character. An accented username killed the thread and closed the
connection with no response. The comparison is done over UTF-8 bytes.

**Dual stack** — `localhost` resolves to `::1` first, so a server bound only to
`0.0.0.0` is unreachable there. Listening is done over IPv6 with `IPV6_V6ONLY`
disabled, falling back to IPv4 if the stack is absent.

---

## Licence

**Source-available, not open source.** The code is licensed under the
[Business Source License 1.1](https://mariadb.com/bsl11/) — see
[LICENSE](LICENSE), which is the only document that governs. Anyone can read,
audit, fork, and modify it; the restriction is on *production* use.

- **Reading, auditing, modifying and experimenting is free**, for anyone,
  with no grant needed. This is deliberate: a healthcare practice must be
  able to verify for itself that no patient data leaves the local network.
- **A healthcare practice may run the Licensed Work in production for the
  patients of its own practitioners** — see the `Additional Use Grant` in
  [LICENSE](LICENSE).
- **Providing the Licensed Work to third parties is not covered**: hosting it
  for others, distributing it, reselling it, embedding it in a commercial
  offering, or operating it on behalf of another practice all fall outside
  the grant.
- **Each version becomes MIT at most four years after its publication** — see
  `Change Date` in [LICENSE](LICENSE).
- **Everything up to and including commit `9339ee9`** (tag `frontiere-mit`,
  2026-10-14) **remains MIT forever** — a published grant cannot be
  withdrawn. That text is kept verbatim in
  [LICENSE-MIT-HISTORIQUE](LICENSE-MIT-HISTORIQUE).
- Running the software at a practice is also governed by a **separate
  subscription agreement**, which is not the licence: the licence settles
  what you may do with the code, the agreement settles the service.

Third-party components vendored under `formulaire/lib/` are attributed in
[TIERS.md](TIERS.md). French-language context for practitioners and auditors
is in [docs/licence.md](docs/licence.md).
