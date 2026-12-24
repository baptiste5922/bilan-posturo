# Postural assessment — user guide

Tablet-based assessment recording, with automatic saving to the practice PC.

> **Not shipped in any package.** Translation of the documentation as it stood
> before task C9-T4; the French files (`Mode_emploi.md` for the practitioner,
> `exploitation.md` for the publisher) are the reference.

---

## 1. Every morning — nothing to do

The server starts with the PC and restarts itself if it stops. No window to
open, nothing to leave running.

### Checking that it answers

From the tablet or from the PC, open:

```
https://<address>:8000/sante
```

`{"etat":"ok"}` means the server is running. This is the only check worth
making: it answers without credentials.

### Restarting it by hand

If the tablet cannot connect, on the PC, in PowerShell:

```powershell
Start-ScheduledTask -TaskName BilanPosturo
```

To see an error message, double-click `demarrer-serveur.bat` instead: the
server then runs in a visible window.

| Message | What to do |
|---|---|
| `Port 8000 indisponible` | The server is already running: if the form opens, nothing to do; otherwise close the other server window and start again. |
| `certificat.pem introuvable` | See the Maintenance section. |
| `config.json absent` | See the Maintenance section. |
| `Refus de démarrer : le dossier formulaire mène…` ("Refusing to start: the formulaire folder leads…") | See the Maintenance section; do not move the `formulaire` folder or replace it with a shortcut. |
| `Refus de démarrer : le dossier des bilans (dossier_pdf) se trouve dans le dossier formulaire…` ("Refusing to start: the assessments folder (dossier_pdf) is inside the formulaire folder…") | See the Maintenance section; in `config.json`, set `"dossier_pdf": "bilans"` again, then restart the task. |

---

## 2. During the consultation — fill in the assessment

On the **tablet**, tap the **Bilan posturo** shortcut on the home screen.

On the first launch of the day, the tablet asks for a username and password:
these are the practice credentials, entered once per session.

Fill in the form. Stylus annotations on the skeletal diagrams and the
footprints are saved into the final PDF.

> **The draft is saved automatically.** If the tablet shuts down or Chrome
> closes, the entry is offered at the top of the page at the next launch.
> **Restaurer** ("restore") puts it back on screen; what was there takes its
> place at the top. **Ignorer** ("ignore") erases the offered assessment, and
> only that one. You can start another assessment without choosing: the offered
> one is then kept for 30 days. If it left for the PC while the page that exported
> it was still open, it is erased at the next opening.
>
> A red message about the **draft** ("Un brouillon illisible a été écarté",
> "Bilan restauré, sauf …", "Ce brouillon ne correspond pas…", "La
> restauration du brouillon a échoué…") only concerns the previous entry: the
> form works, and there is no need to switch to the backup form. Check what
> was recovered, and complete or re-enter what is missing (for example a
> stroke that could not be read back).

> **If the form does not display, or a red message says so,** tap the
> **"Formulaire — secours V1"** bookmark — or, if it is gone, add
> `index-v1.html` to the end of the usual address. It is the same form, the
> same draft, the same delivery; the entry in progress is kept.

---

## 3. At the end of the consultation — generate the assessment

Tap the PDF generation button at the bottom of the form. Two things happen:

1. The PDF is sent to the PC and lands in `<assessment folder>`
2. A copy is downloaded onto the tablet

With a chosen folder, a second assessment of the same patient on the same day is
named "…-2.pdf": the first one stays.

A coloured banner then says where the assessment is (the messages themselves
are in French):

- **Green** — the assessment reached the PC. "Plus aucun bilan en attente
  d'envoi" (nothing left waiting) only says the queue is empty: if the
  assessment banner (below) is showing, there is still something to do.
- **Orange, "Pas encore sur le PC"** ("Not on the PC yet") — the assessment is
  held on the tablet and **will be sent on its own**: leave the page open. The
  message says why (the PC is not answering, the connection was cut, a password
  is required, the PC cannot save the file…) and, when there is something to do,
  what. Do not regenerate the PDF. Once it leaves, the message turns green: "Le
  bilan en attente est maintenant sur le PC".
- **Orange, "La copie sur la tablette a échoué"** ("The tablet copy failed") —
  the assessment is on the PC; only the tablet copy is missing.
- **Red** — read the message, it says what to do:
  - "le PC l'a refusé" or "Le PC a refusé un bilan" (the PC rejected it): it is
    not on the PC and will not be sent on its own. Transfer the PDF kept on the
    tablet by hand; if it is not there, redo the assessment.
  - "Il n'est pas sur le PC et ne partira pas tout seul" (not on the PC, will
    not be sent): do not close the page, check that the PDF opens on the tablet,
    then transfer it by hand; if it is not there, redo the assessment.
  - "Il est gardé dans la tablette : fermez complètement le navigateur": the
    tablet can no longer read back its queued assessments. Close Chrome
    completely, then reopen the form.
  - "La copie sur la tablette a échoué, et le bilan n'est pas encore sur le PC":
    leave the page open.
  - "Le bilan n'est enregistré nulle part" (saved nowhere): do not close the
    page, what you typed is still on screen; tell support.
  - "La création du PDF a échoué" (PDF creation failed): nothing typed is lost,
    try again.
  - "La page a changé pendant la fabrication du PDF" (the page changed while the
    PDF was being made): try again without rotating the tablet or touching the
    screen before the final message.
  - "La tablette n'a pas réussi à fabriquer le PDF" (the tablet could not make
    the PDF): nothing typed is lost. Close the other tabs, hold the tablet
    upright and try again; if it comes back, tell support.

**The assessment banner**, at the top of the page, stays as long as an
assessment needs something. It names nobody.

- "… en attente d'envoi vers le PC" (waiting): they will be sent on their own.
  **Réessayer maintenant** forces an attempt straight away.
- "… ne partira pas tout seul : transférez le PDF de la tablette à la main"
  (transfer by hand): you have to act. **Voir lesquels** ("show which") lists the
  names (after a reload, only the date and time); the list closes on its own after
  30 seconds, without removing anything. Once the PDFs are copied to the PC, tap
  **C'est fait** ("done") and confirm: only the assessments shown are removed.
  Exporting the same patient again does not remove them. **If a PDF is not on the
  tablet, redo the assessment.** If the tablet is out of space ("La sauvegarde
  automatique ne fonctionne pas"), this reminder disappears when the page closes:
  write down the patient's name and tell support beforehand.
- "… n'est enregistré nulle part" (saved nowhere): neither the PC nor the tablet
  has the PDF. Tell support.
- "Ne fermez pas cette page : la saisie y est encore" (do not close this page,
  what you typed is still in it): the only reliable trace of an assessment is on
  screen, or at the top of the page after "Restaurer". Do not close or reload the
  page. "Nouveau bilan" (new assessment) and "Ignorer" warn before erasing it.
- To send support a screenshot, **capture the assessment banner, not the list**:
  the list shows patient names.
- "liste illisible" (unreadable list): close Chrome completely and reopen the
  form; if it comes back, tell support.

**Never clear the browser data**: the queued assessments and the list of those to
transfer live there.

> **What keeps the queue moving is an open page.** Queued assessments are held
> in the tablet and survive Chrome closing, but delivery only resumes when the
> form is loaded again. At the end of the day, leave the page open until the
> banner disappears.
>
> Reloaded while the PC is off, the page does not show at all: the browser
> displays an error, with no banner. Queued assessments are not lost; they are
> sent at the next successful load, with the PC on.

> **A "subscription" frame at the top of the page** (subscribed practices only). It
> only appears when the practice's subscription is ending or the licence needs
> checking; it is never in the PDF.
>
> - **"L'abonnement de ce poste a pris fin le … L'export des bilans reste possible
>   jusqu'au … (N jours)."** ("This workstation's subscription ended on … Exporting
>   assessments remains possible until … (N days).") — the subscription is over, but
>   nothing changes during the stated period: export as usual, and tell support so
>   it can be renewed.
> - **"… L'export des nouveaux bilans est suspendu (dernier jour d'export : …). Vos
>   bilans déjà produits ne sont pas touchés."** ("Exporting new assessments is
>   suspended (last export day: …). Your assessments already produced are not
>   affected.") — the period has passed: what you typed, the draft and the
>   assessments already produced or waiting to be sent are untouched, but a **new**
>   PDF cannot be made until the renewal. A red message says so when the button is
>   tapped, with "Votre saisie est conservée" ("Your entry is kept"). Tell support:
>   a new licence is put in place in two minutes, with nothing lost.
> - **"La licence de ce poste est à vérifier. L'export reste possible."** ("This
>   workstation's licence needs checking. Exporting remains possible.") — a file is
>   missing or unreadable, or the tablet's clock and the PC's disagree: check the
>   tablet's clock, and tell support. Nothing is refused.
>
> **Your assessments are never touched by the subscription**: those already produced
> are on the PC and on the tablet, those waiting are sent on their own, and the entry
> in progress stays in the draft.

---

## 4. At the end of the day — file the assessments

This is the step not to forget. It takes two minutes.

### On the PC

Open `<assessment folder>`: the day's assessments are there, named
`Bilan_2026-08-22_Dupont-Lea.pdf`.

Move them to their permanent filing location (by patient, by year — whatever
the practice uses). `<assessment folder>` should be **empty** at the end of the
day: that is what makes it obvious at a glance what is still to be filed.

### On the tablet

The downloaded copies pile up in **Downloads**. They duplicate the ones on the
PC.

Open the **Files** app → **Downloads**, select the PDFs starting with
`Bilan_`, and delete them.

> **Why delete them?** These copies contain health data. A tablet is more
> easily lost or stolen than a desktop PC: the less it holds, the better. The
> reference copy is the one on the PC.

To be done at least once a week.

---

## 5. Weekly check

On Friday, check that the number of filed assessments matches the number of
consultations for the week.

Open the form first: that resumes delivery of queued assessments and shows the
assessment banner. An assessment the PC never received is there either as
"waiting" or as "to transfer by hand" (rejected by the PC, or impossible to keep
on the tablet).

If an assessment is missing all the same, the local copy is in the tablet's
Downloads and can be transferred by hand.

---

## Maintenance — for Baptiste

### Automatic start

Installed once, as administrator:

```powershell
.\installer-demarrage.ps1
```

It registers **two** scheduled tasks, both as SYSTEM: `BilanPosturo` (at system
startup, restarted within five minutes) and `BilanPosturo-MiseAJour`, the update client
(`python serveur\maj.py verifier`, three minutes after startup and then every hour, one
hour at most). The second **does nothing until an update address is written** in
`config.json` (no connection at all: see `docs/mise-a-jour.md`, French). It also registers
the firewall rule. `.\desinstaller-demarrage.ps1` removes the update task first, **refuses**
while it is running (retry in a few minutes), and reverts to manual start.

**After an update, close every tab of the form on the tablet before opening the new
version.** A tab left on the old one keeps rewriting its draft: typing in it piles
assessments up at the top of the page.

**Permissions (C3-T3b).** The task runs `pythonw.exe` and `serveur\serveur.py` as SYSTEM, so
the installer refuses to register it while an ordinary account can modify the Python it
launches, that Python's parent folders, the application folder, `serveur\` or `formulaire\`.
Python must be installed **for all users** (`C:\Program Files\Python3xx`); otherwise the
installer refuses with a message naming the action, and `-Python <path to pythonw.exe>`
points to an installation that is. **No waiver**: there is no reason to run code as SYSTEM that
the user can modify. The installer then sets restricted permissions itself (SYSTEM and
administrators: full control; users: read; `config.json`, `cle.pem` and `autorite-cle.pem`:
SYSTEM and administrators only; `bilans\`: modify for users, so the practitioner keeps their
PDFs), reads them back, checks that `dossier_pdf` is writable **by SYSTEM** (a throwaway task
`BilanPosturo-Sonde`, removed immediately) and, last, that `/sante` answers with a certificate
signed by the practice's authority. `mise-a-jour\` is never touched.

**Where to put the folder.** At the root of a drive (`C:\BilanPosturo`), never under Downloads,
Documents or Desktop: the installer also checks the **parents** of the application folder and
refuses while an ordinary account can rename one of them (a program in its session would then put
another `BilanPosturo` in its place, run afterwards by SYSTEM). The same check covers Python's
parents, and Python must not be a virtual environment (`pyvenv.cfg`).

**Day-to-day consequence:** the application folder is no longer writable by an ordinary
account. The commands that write into it are run in an **administrator console**, with the **full
path of the `python.exe` the installer checked** (next to the `pythonw.exe` on its `Python :`
line), **never** a bare `python`: the Python found through the `PATH` was not checked and a program
in the session may have modified it (`sitecustomize.py`). For example
`& "C:\Program Files\Python313\python.exe" serveur\serveur.py --config` or
`demarrer-serveur.bat "C:\Program Files\Python313\python.exe"`; without that path,
`demarrer-serveur.bat` refuses to start in an administrator console.

**Rollback**, only if a permission really gets in the practitioner's way: uninstall the task first
(`.\desinstaller-demarrage.ps1`), then, in an administrator console,
`icacls C:\BilanPosturo /inheritance:e` (inheritance from `C:\` comes back; the protected
`mise-a-jour\` is untouched). **This command reopens the hole this task closes**: inheritance from
`C:\` gives authenticated users the right to modify `serveur\`, which the SYSTEM task runs while it
is installed. Run `.\installer-demarrage.ps1` again as soon as the cause is removed.

**This first command is not enough.** The installer reserves the configuration and the keys to
SYSTEM and administrators, so they inherit nothing: `demarrer-serveur.bat` without elevation can no
longer read them. Reopen them one by one, after the first command (default names, see
`config.json`):
`icacls C:\BilanPosturo\config.json /reset`, `icacls C:\BilanPosturo\cle.pem /reset`,
`icacls C:\BilanPosturo\autorite-cle.pem /reset`. **This second step reopens, to every account on
the PC, for reading and writing,** the password hash, the practice identity and the private keys.
Running the installer again reserves them once more. An installer refusal that happens **after a
first permission was set** says so and gives both steps.

Before a remote installation, run the check-only mode first: it verifies the script's
location, `config.json`, `pythonw.exe` and its permissions, the bills folder (location, drive)
and the port, then stops before the permissions, the scheduled tasks and the firewall rule,
changing nothing. The SYSTEM probe is a task: it does not exist under `-Verifier`, only at
installation.

```powershell
.\installer-demarrage.ps1 -Verifier   # check only, changes nothing
.\installer-demarrage.ps1 -Python "C:\Program Files\Python313\pythonw.exe"
```

```powershell
Get-ScheduledTask -TaskName BilanPosturo          # state
Get-ScheduledTaskInfo -TaskName BilanPosturo      # last result, last run
Stop-ScheduledTask  -TaskName BilanPosturo        # stop: back within 5 minutes
Start-ScheduledTask -TaskName BilanPosturo        # restart
```

The task restarts the server every five minutes if it is no longer running,
whatever the cause. If it is running, the request is ignored and the last result
reads `2147946720`, which is normal. To **keep** it stopped, disable the task, and
remember to enable it again (disabled, it does not start even with the PC):

```powershell
Disable-ScheduledTask -TaskName BilanPosturo ; Stop-ScheduledTask -TaskName BilanPosturo
Enable-ScheduledTask -TaskName BilanPosturo ; Start-ScheduledTask -TaskName BilanPosturo
```

An installation older than this version does not have this restart: run
`installer-demarrage.ps1` again to get it.

The task runs under `pythonw.exe`, without a console: everything the server
has to say goes to `journal.log`. After editing `config.json` or the
certificate, stop and restart the task.

A consequence of the SYSTEM account: `dossier_pdf` must be an absolute local
path or a UNC path. A network drive mapped in the practitioner's session does
not exist for SYSTEM.

### The server refuses to start

Symptom: the form does not open, and `Get-ScheduledTaskInfo` shows a last
result of `1`. Under the scheduled task there is no console: the reason is in
the **last line of `technique.log`**, which can be sent, of the form
`… DEMARRAGE_REFUSE refus motif=<reason>`. `journal.log`, on site, also gives
the paths involved; `demarrer-serveur.bat` prints the same message on screen.
The task retries every five minutes: the line repeats while the cause remains, and
the server comes back on its own once it is gone.

| Reason | Cause | Action |
|---|---|---|
| `racine-cabinet` | the `formulaire` folder is a shortcut, link or junction leading to the installation folder or above it: `config.json` and the logs would be served to the tablet | delete that `formulaire`, then copy the `formulaire` folder back from the kept package: a real folder |
| `dossier-pdf` | `dossier_pdf` points to a folder inside `formulaire`: the assessments would be served to the tablet | in `config.json`, set `"dossier_pdf": "bilans"` again (or another path outside `formulaire`) |
| `indetermine` | the location of `formulaire` could not be checked | check the permissions on the installation folder; failing that, copy back `serveur/serveur.py` from the previous version's kept package |
| `port-indisponible` | the port is already taken: the server is already running, or another program holds it (one double-click too many also leaves this line) | if the form opens, nothing to do; otherwise close the other server window and start again |

Then `Start-ScheduledTask -TaskName BilanPosturo`, and check that
`https://<address>:8000/sante` answers. Assessments made during the outage
stayed in the tablet's queue: they are sent on their own once the server is
back.

### The PC's address has changed

Symptom: the tablet shows `ERR_CONNECTION_TIMED_OUT` or a security warning,
although nothing was changed. `ERR_CONNECTION_REFUSED` means the opposite: the
PC is reachable and the server is not running on it — look at the scheduled
task, not at the address.

**1. Confirm.** The server notes it itself, at most six hours after the
change: the latest `CERTIFICAT` line of `technique.log` carries
`adresse=changee`. The same verdict can be read on the status page, **on the
PC**, at `https://localhost:8000/etat` (replace `8000` with the port in
`config.json`): the certificate still covers
`localhost`, so the page stays open even when the PC's address has changed.
(`changee` can also mean an interface is unplugged, Wi-Fi off or cable pulled:
plugging it back in and reloading the page is then enough.)

**2. Preferred repair: restore the old address.** In the router's interface,
reserve the original address for the PC (static DHCP lease: bind the PC's Wi-Fi
MAC address to `<address>`), then restart the PC or reconnect its network.
**Nothing has to be reissued or reinstalled**, the tablet's shortcut works
again, and the assessment queue and the draft in progress are preserved: the
tablet files them by the shortcut's address, and that is the address you got
back.

**3. Failing that, reissue the certificate with the new address:**

```powershell
ipconfig | findstr IPv4
python serveur/generer_autorite.py <the_new_IP>
Stop-ScheduledTask  -TaskName BilanPosturo
Start-ScheduledTask -TaskName BilanPosturo
```

The certificate authority is reused: **nothing to reinstall on the tablet**.
You do have to change the tablet's shortcut to the new address, then check
that `https://<the_new_IP>:8000/sante` answers.

**Warning: assessments left in the queue under the old address will not be
sent from the new shortcut.** The tablet keeps the queue and the draft
separately for each address: a new shortcut opens an empty queue, and the old
shortcut no longer loads anything. So there is no way, that morning, to check
whether assessments are still waiting: **assume they are**. Choose step 2
whenever the old address can be restored; it sends them on its own. Step 3 is
only suitable if the queue is known to be empty, for instance because a tab of
the old shortcut, left open, shows it empty.

To stop this recurring, make the reservation of step 2 as soon as everything
works.

### Change the password

```powershell
python serveur/serveur.py --config
```

### The server certificate is expiring

Valid for 825 days. The server watches the date itself: the line
`CERTIFICAT echeance=<token> jours=<n> adresse=<token>` of `technique.log`, and
the "Échéance du certificat" line of the status page, say where things stand.
**It also reissues the certificate by itself** as it nears expiry (automatic
reissue, "réémission automatique", see below): in the ordinary case there is
nothing to do.

| Token | Meaning | Action |
|---|---|---|
| `valide` | 30 days or more left | nothing |
| `a-renouveler` | less than 30 days | nothing: the server reissues it itself, five minutes after it starts and every six hours until it has succeeded |
| `urgent` | 14 days or less | nothing if the "Réémission du certificat" line of the status page says `reemis`; otherwise send `technique.log` to support |
| `expire` | the date has passed | the automatic reissue should have happened: send `technique.log` to support, or reissue by hand (below). The server still answers, but the tablet shows a security warning at every opening |
| `inconnue` | the date could not be read | send `technique.log` to support |

With the setting `"reemission_automatique": false`, no reissue will come. The
status page says so ("Réémission du certificat": `desactivee`), and its sentences
for `a-renouveler`, `urgent` and `expire` then point to the manual step
("Reissuing by hand" below) instead of waiting for an automatic reissue.

An expired certificate **does not stop** the server: it starts and writes the
line `CERTIFICAT echeance=expire`. At startup, on the console, an `urgent` or
`expire` certificate is flagged by `AVERTISSEMENT : certificat …`.

#### Automatic reissue ("réémission automatique")

As soon as the certificate has less than 30 days left, the server makes a new
one from the practice's authority (`autorite.crt` and `autorite-cle.pem`, at the
root), with no network and nothing for anyone to do:

- the new certificate carries **the same key, the same authority and the same
  addresses** as the old one; only the dates and the serial number change. An
  automatic reissue therefore **never** changes an address: if the PC's address
  has changed, follow "The PC's address has changed" above;
- before using it, the server has TLS check it against `autorite.crt`, with the
  server's real key. A certificate that did not pass that check is never put in
  service;
- the old one is kept next to it, as `certificat.precedent.pem`;
- it also triggers when the certificate in service **does not yet start** at the
  PC's time (see "A PC clock that is too fast" below);
- the new one is used for the following connections, **without a restart** and
  without cutting the connections under way;
- a line of `technique.log` reports it: `REEMISSION resultat=reemis`, or
  `REEMISSION resultat=echec etape=<token>`, and the status page repeats it
  ("Réémission du certificat": `aucune`, `reemis`, `echec`, or `desactivee` if the
  setting is `false`, a value that `technique.log` never writes). No address and no
  path appear in it.

A failure is retried six hours later, and the old certificate stays in service.
The stage says where it stopped: `module` (the file `serveur/certificat.py` is
missing or broken), `lecture` (the certificate in place cannot be read as is,
for instance if it holds two certificates), `fichier-change` (the file was
replaced by hand since startup: the reissue never overwrites it), `horloge` (the
PC's clock is earlier than the authority's installation, or more than a year
after the expiry date of the certificate in service. If the PC's clock is right,
that certificate was made while the clock was running several years behind: put
the old one back, "Fallback" below), `autorite`
(`autorite.crt` unreadable or not the certificate's issuer), `cle-autorite`
(`autorite-cle.pem` missing, encrypted, or not that authority's key),
`signature`, `verification` (the TLS check refused the new certificate),
`ecriture` (the file could not be replaced, for instance held by an antivirus),
`rechargement` (the new file is in place; the server retries loading it on the
next pass, and the next server start loads it anyway), `inattendue`. If a failure lasts more than a day, send `technique.log` to
support.

**A PC clock that is too fast** makes a "not yet valid" certificate: if the PC
jumps forward (BIOS battery, wrong setting) while the certificate is inside the
reissue window, the server makes a new one that starts at that false date, and
**the tablet refuses that certificate, with more than a mere warning, until the
real date catches up with the false one**. Once the time is corrected, the
server notices by itself: a certificate in service that does not yet start at
the PC's time is reissued on the next pass (six hours at most, five minutes
after a start), with the same addresses. The outage therefore lasts as long as
the gap: meanwhile, correct the PC's date, restart the server to hasten the
pass, or put the old certificate back ("Fallback" below). A clock set back to
**before** the authority was installed (1970, 2000) is refused: stage
`horloge`, nothing is written.

**Fallback.** To stop the server from ever touching the certificate again (and
from opening the authority's key): in `config.json`, set
`"reemission_automatique": false`, then stop and restart the scheduled task. Only
`true` enables the reissue; the certificate in place stays in service and the
watch keeps alerting. If the tablet refuses a reissued certificate (which the
check is meant to rule out), put the old one back. **First set
`"reemission_automatique": false` in `config.json`**: otherwise the old
certificate is still inside the reissue window, and the server reissues it again
five minutes after the restart, which the tablet refuses again. Then, in an
administrator PowerShell in the application folder, put the old one back and
restart:

```powershell
Copy-Item certificat.precedent.pem certificat.pem -Force
Stop-ScheduledTask  -TaskName BilanPosturo
Start-ScheduledTask -TaskName BilanPosturo
```

`certificat.precedent.pem` holds the certificate from before **the last** reissue:
a second reissue overwrites it. After a clock repair (see above), what it holds is
therefore the "not yet valid" certificate, and it no longer works as a fallback.

#### Reissuing by hand

Failing the automatic reissue (setting at `false`, a failure stage that lasts, or
a **PC address that has changed**), reissue with the PC's **current** address
(`ipconfig | findstr IPv4`), then restart the server so that it loads the new
certificate:

```powershell
python serveur/generer_autorite.py <address>
Stop-ScheduledTask  -TaskName BilanPosturo
Start-ScheduledTask -TaskName BilanPosturo
```

The authority itself is valid for 10 years. The status page reports the
certificate **in service**: the one the server loaded at its last start, or that
its automatic reissue has put in place since. After a reissue **by hand**, until
the server has been restarted, it still shows the old date.

### Read the log

`C:\BilanPosturo\journal.log` keeps every request and every error. Search it
for `TLS refusé` or `Traceback` when something is unexplained.

It is archived as `journal.log.1` and a new log starts as soon as it passes
5 MB, **or** as soon as its first line is more than one month (30 days) old.
Older archives shift up (`.2`, `.3`, ...) and **no line is kept for more than
six months**: an archive is deleted as soon as its first line is more than six
months (180 days) minus one day old. The check runs when the server starts,
each time a new archive is made, when the log is written (at most once a day)
and, while the server runs, every six hours even if nothing is written any
more. A stopped server purges nothing until it next starts. At most seven
generations of archives exist at once in normal operation. Deletion is
permanent, and it happens archive by archive: a recent line can therefore
disappear up to a month before its six months, if it shares its archive with an
older line. **Exception, the first time:** at the first start after the update,
the whole earlier history becomes a single archive, which goes in one piece
when its first line reaches the limit. The most recent lines of that archive
can then go up to several months before their six months. Calls to `/sante`,
which arrive continuously from every tablet that is switched on, are not
recorded.

The duration is set in `config.json` with the `"conservation_journaux_mois"`
line (an integer from 1 to 120, **6 by default**); an invalid value is ignored
and replaced by 6. It applies to both logs. Restart the server after changing
it.

### The second log, the one that can be sent

A second file, `C:\BilanPosturo\technique.log`, lives next to the first one.
It notes startups, shutdowns and technical incidents (certificate,
authentication, deliveries), but **never an address, never a file name, never
anything that belongs to a patient**. That is the difference between the two:
`journal.log` must never leave the practice; `technique.log` can, by email, to
support, for a remote diagnosis without any health data leaving the PC.

When the server reissues the certificate by itself it also leaves a line
`REEMISSION resultat=reemis` or `REEMISSION resultat=echec etape=<token>` (see
"The server certificate is expiring"), with no address and no path.

Every startup leaves a line `CERTIFICAT echeance=… jours=… adresse=…` in it:
the certificate's expiry status (`valide`, `a-renouveler`, `urgent`, `expire`,
`inconnue`), the number of days left, and whether the certificate still covers
an address of the PC (`conforme`, `changee`, `indetermine`). The server writes
it again when the state changes, and once a day while it is not normal (`valide`
and `conforme`): an abnormal state therefore always appears in a recent
extract. Never the address itself.

It rotates and is purged exactly like the other log: archived past 5 MB or one
month, and no line kept beyond six months (`"conservation_journaux_mois"`, see
above). A single duration applies to both files.

An assessment upload that stops mid-way (tablet asleep, Wi-Fi lost) and stays
silent for more than two minutes is dropped by the server: `technique.log` then
carries the line `DEPOT refus motif=transfert-interrompu`, with no address, and
the tablet keeps the assessment and sends it again, whether or not it got the
server's answer. An assessment the PC already holds is not written a second
time: the line then reads `DEPOT deja-recu`. A slow upload that keeps moving is never
cut, whatever its total duration. A connection the browser opens in advance and
never uses leaves no line at all.

To switch it off (there should be no reason to, but the fallback exists): open
`config.json` at the root, add or set the `"journal_technique"` line to
`false`, save, restart the server. The file already written can stay as is;
it simply stops being fed.

### The status page

A read-only diagnostic page, to name an incident within a minute during a
support session. On the practice PC, in a browser: `https://localhost:8000/etat`
(replace `8000` with the port in `config.json`), with the usual username and
password. Without them the page answers "unauthorised" like everything else:
only the health probe `/sante` is open to everyone.

It tells, line by line:

- **Version** — the same as the form footer and `technique.log`;
- **Server started on** — the date of the last start (the `ARRET` log line is
  almost never written: this date replaces it);
- **Last assessment received** — "none since startup" until one arrives; the
  value is lost at every restart;
- **Free space** on the disk that holds the PDF folder;
- **Certificate valid until** — with the days left, and the mention "to be
  renewed" under 30 days (see "The server certificate is expiring");
- **Échéance du certificat** — `valide`, `a-renouveler`, `urgent`, `expire` or
  `inconnue`, with the sentence that says what to do (see "The server
  certificate is expiring"); the same value as the `CERTIFICAT` line of
  `technique.log`;
- **Réémission du certificat** — `aucune` (nothing was needed since startup),
  `reemis`, `echec` or `desactivee` (setting `reemission_automatique` at `false`:
  no reissue will come, the step is manual), with the sentence that says what to
  do (see "The server certificate is expiring"); it comes from the automatic
  reissue and goes back to `aucune` (or `desactivee`) at every server start;
- **Certificate fingerprint** — the same as the `DEMARRAGE` lines of
  `technique.log`;
- **PC address and certificate** — `conforme` (the certificate covers an
  address the PC carries), `adresse changée` (it covers none that the PC
  carries right now: either the address has changed, and "The PC's address has
  changed" above applies; or a network interface is unplugged, Wi-Fi off or
  cable pulled under Windows, and plugging it back in then reloading the page
  is enough) or `indéterminé` (nothing to compare: the certificate only
  carries `localhost`, or it could not be read);
- **Practice identity** — "not filled in" means assessment export is refused:
  run `python serveur/serveur.py --config`;
- **Licence** — "inactive" for a practice without a managed subscription (the pilot
  practice: nothing is active); otherwise the mode (`avertir` or `exiger`) then the
  state: "valide jusqu'au …" (valid until), "en grâce" (in grace, with the last export
  day), "expirée", "aucune licence trouvée" (no licence found) or "licence illisible
  ou refusée" (unreadable or refused; the reason, in one word, is in `technique.log`,
  `LICENCE` line). In every case except "expirée" in `exiger` mode, exporting remains
  possible. If the mode shows "inactive" while the practice should have a managed
  subscription, check the spelling of the `licence_mode` setting
  (`docs/configuration.md`, section 9, French). The publisher's sheet is
  `docs/cle-licence.md` (French);
- **Update** ("Mise à jour") — where the last server update stands
  (`docs/mise-a-jour.md`, French): "no update recorded" until the update task has
  ever run (a fresh PC, until its first pass three minutes after startup); then
  the stage (`repos`: nothing under way), the last result (`appliquee`,
  `revenue`: rolled back by itself, `refusee`, `reportee`), an upper-case code
  that says why, the version concerned, the date, and "**dernier contrôle le …**":
  the date of the last successful check against the publication address.
  **`reportee` with code `DESACTIVEE` is the normal state of a PC whose update is not
  enabled, not a fault**; `HORS_PLAGE` says a version is waiting for the night. If the
  last-check date is more than half a day old while updates are enabled, look at the
  `BilanPosturo-MiseAJour` task and the network. **`echec-retour`** or
  **"state unreadable"** need a hand: run `python serveur\maj.py etat` and follow
  `docs/mise-a-jour.md`;
- the **last 30 lines of `technique.log`**.

Nothing it shows identifies a patient, a file or an address: it can be
photographed or pasted into an email, like `technique.log`. It writes nothing
and triggers nothing.

To read it from a program, request it with the header
`Accept: application/json`.

To switch it off: in `config.json`, add or set the `"page_etat"` line to
`false`, then stop and restart the scheduled task. `/etat` then answers as it
did before it existed ("unauthorised" without credentials, "file type not
served" with them).

### Files that must never be shared

- `autorite-cle.pem` — allows forging trusted certificates
- `cle.pem` — the server key
- `config.json` — holds the password digest
- `licence-abonnement.json` — the subscription licence: it names the practice
  (`cabinet-NN`). Not a secret, but never in a repository. Carry it over, with
  `config.json`, when the PC is replaced

To be excluded from any Git repository.

---

## Quick reference

| | |
|---|---|
| Tablet address | `https://<address>:8000` |
| Assessments arrive in | `<assessment folder>` |
| Project folder | `C:\BilanPosturo` |
| Start | `demarrer-serveur.bat` |
| Fallback | *Formulaire — secours V1* bookmark, or `index-v1.html` |
