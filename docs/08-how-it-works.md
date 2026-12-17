# 08 · How it works (a guided tour of the code)

This page is for the curious: how a click on a war room button turns into real actions in Azure, how the numbers are measured, and how to adapt the kit. You don't need it to run the drill.

---

## The big picture

```mermaid
flowchart LR
    B["Your browser<br/>war room page"] -->|"click: POST /api/run/attack"| S["warroom/server.py<br/>Flask on 127.0.0.1:8099"]
    S -->|"starts"| D["scripts/demo.py attack"]
    D -->|"az ... attacker CLI profile"| ARM["Azure"]
    D -->|"az ... your CLI profile"| ARM
    D -->|"HTTPS + demo key"| APP["ESG Portal<br/>/api/admin/..."]
    D -->|"JSON lines"| S
    S -->|"live stream (Server-Sent Events)"| B
```

1. You click a button. The page sends `POST /api/run/<step>` to the **war room server** on your own computer.
2. The server starts the **drill engine**, `scripts/demo.py <step>`, as a separate process.
3. The engine calls the **Azure CLI** (`az ...`), either as **you** or as the **attacker** (a separate Azure CLI profile), and sometimes calls the demo app's admin API over HTTPS.
4. Every result is printed as one **JSON line**. The server forwards each line to the page as it arrives, so the console updates live, and saves it to `warroom/recordings/<step>.jsonl`.
5. The engine keeps the drill's progress (attack time, chosen point, restored server and so on) in `warroom/state.json`. The page reads it every 2.5 seconds to update the clocks and tiles.

---

## Folder tour

| Path | What it is |
|:--|:--|
| `start-warroom.ps1` | Starts the war room server (minimized) and opens your browser. Signs you in to Azure if needed |
| `warroom/server.py` | The war room server (Python Flask, about 200 lines) |
| `warroom/static/index.html` | The war room page: clocks, tiles, recovery path, console, buttons (plain HTML + JavaScript) |
| `warroom/static/report.html` | The one-page drill report |
| `warroom/recordings/golden/` | Recorded steps of a real drill, used by Replay mode |
| `warroom/drills/` | Finished drills, saved by Reset drill (the report reads the newest one) |
| `scripts/demo.py` | The drill engine: one command per button |
| `scripts/drive.py` | Clicks a war room button from the command line (handy for automation) |
| `scripts/vm-seed.ps1` | Runs **inside** the Windows VM: creates the 93 synthetic files in `C:\EvidenceData` |
| `scripts/vm-attack.ps1` | Runs inside the VM: the simulated ransomware (XOR-scrambles the VM files and the evidence documents) |
| `scripts/vm-archive-attempt.ps1` | Runs inside the VM: tries to delete and overwrite an archived report (the WORM test) |
| `scripts/vm-check.ps1` | Runs inside the VM: counts files, encrypted files and ransom notes |
| `app/app.py` | The ESG Portal demo app (Python Flask, runs on Azure App Service) |
| `app/templates/index.html` | The ESG Portal page |
| `infra/00-config.ps1` | Shared settings and names for every setup script |
| `infra/01-...` to `infra/12-...` | One setup script per building block (see [03 · Setup](03-setup.md#62-what-each-step-builds-and-how-long-it-takes)) |
| `infra/deploy-all.ps1`, `redeploy-app.ps1`, `99-teardown.ps1` | Build everything, redeploy the app code, delete everything |
| `diagrams/` | draw.io architecture diagrams and their PNG exports |

---

## The war room server (`warroom/server.py`)

| Address | What it does |
|:--|:--|
| `GET /` | The war room page |
| `GET /report` | The drill report page |
| `GET /api/state` | Current drill state, live status of both web apps (polled every 3 seconds through Front Door), app URLs, replay-only flag, city names |
| `GET /api/drill` | The drill for the report: the current one if it started, otherwise the newest saved drill |
| `POST /api/run/<step>` | Runs `demo.py <step>` (only known step names are allowed). Refused in replay-only mode |
| `POST /api/replay/<step>` | Plays back `recordings/golden/<step>.jsonl` (or the last live run of that step) |
| `GET /api/jobs/<id>/events` | The live stream of a running step (Server-Sent Events) |
| `GET /api/history` | All console lines since the last reset (so a page reload doesn't lose the story) |

**Replay-only mode:** if `.secrets/env.json` doesn't exist, the server doesn't poll Azure, refuses live runs, and tells the page to switch to Replay mode.

The server listens on **127.0.0.1 only**: nobody else on the network can reach it.

---

## The drill engine (`scripts/demo.py`)

### Two identities

| Identity | How it signs in | Used for |
|:--|:--|:--|
| **You** (presenter) | Your normal `az login` | Containment, restores, validation, switch-over, failover, reset, checks |
| **Attacker** `sp-crdemo-itops` | A separate Azure CLI profile in `.secrets/azcfg-attacker` (the engine sets `AZURE_CONFIG_DIR` for attacker commands) | Steps 1 and 2: everything the attacker does |

Because the attacker's commands really run with the attacker's identity, every **BLOCKED** line is a genuine refusal by Azure.

### Commands

| Command | Button | What it does |
|:--|:--|:--|
| `attack` | 1 · Attack | Attacker reads the web app settings (`az webapp config appsettings list`), the app encrypts all records and adds a ransom-note table, then `az vm run-command invoke` runs `vm-attack.ps1` with the attacker's storage token |
| `destroy-backups` | 2 · Destroy the backups | Runs the 11 attempts in parallel as the attacker (see below) |
| `contain` | 3 · Contain | Deletes all the attacker's role assignments and app secrets (`az role assignment delete`, `az ad app credential delete`) |
| `points` | 4 · Choose clean point | Offers 3 points (45 s before, 20 s after, now) and finds the newest VM recovery point before the attack |
| `recover <time>` | 5 · Start clean recovery | MySQL point-in-time restore into the clean room, VM restore (`az backup restore restore-disks`) into the clean-room network, documents from the WORM archive |
| `wait-restore` | (runs after 5) | Polls the restored database every 20 s until *Ready*, adds firewall rules if needed |
| `validate` | 6 · Validate | Inspects the restored database: records, encrypted records, ransom note, newest record |
| `switch` | 7 · Switch over | Points the web app at the clean database and waits until it answers from it |
| `vm-check [original/clean]` | VM check | Runs `vm-check.ps1` on the original or restored VM |
| `vm-job` | VM restore job | Shows the VM restore job's status and duration |
| `failover` | Region failover | Stops the primary web app, promotes the replica, waits until Front Door serves the second region **and** a new record is saved there |
| `failback` | Fail back | Starts the primary web app, builds a fresh replica (new name), points the standby app at it |
| `reset` | Reset drill | See [07 · Reset](07-reset-teardown-costs.md#reset-between-drills) |
| `rearm` | (part of reset) | Gives the attacker back its rights and a fresh secret |
| `backup-now` | Backup now | Starts an on-demand VM backup |
| `check` | Pre-check | The 8 GO/NO-GO checks |
| `venue` | Venue IP | Adds your current public IP to the database firewalls |
| `status` | (command line only) | Prints the status of both web apps |

You can run any command yourself, for example `python scripts\demo.py status`. To go through the war room (so the run is recorded and shown in the console), use `python scripts\drive.py check`.

### The 11 attempts

Nine attempts are Azure CLI commands, listed in the `ATTEMPTS` table in `demo.py`:

```python
("Delete the Recovery Services vault",
 ["backup", "vault", "delete", "-g", N["backup"], "-n", N["vault"], "--yes"], "vault"),
```

Each entry has a label, the `az` arguments, and an optional **chain** name. Attempts in the same chain run one after another (two simultaneous changes to the same vault would fail with *"conflicting operation"*, which would look like a block without being one). Everything else runs in parallel. Two more attempts (delete and overwrite an archived report) run **inside the VM** through `vm-archive-attempt.ps1`, because the archive is reachable only through its private endpoint.

The engine turns Azure's long error messages into plain reasons with `short_error()`: for example an error containing `ResourceGuardOperationRequest` becomes *"multi-user authorization: approval from the Resource Guard owner required"*.

### How the numbers are measured

| Number | How |
|:--|:--|
| **Time since attack** | Starts at the moment the attacker has read the password (`attack_utc` in the state) |
| **Data lost (RPO)** | In *Validate*: `attack_utc` minus the **newest record found in the restored database**. The demo app writes a record every 10 seconds, so the result is accurate to about 10 seconds |
| **Back in business (RTO)** | In *Switch over*: the time the app first answers **from the clean database with health "ok"**, minus `attack_utc` |
| **Blocked attempts** | Every attempt whose Azure call failed is BLOCKED (with the reason); success is NOT BLOCKED |
| **Region failover** | From the click until Front Door serves the second region read-write **and** a record written **after** the promotion is visible |

---

## The ESG Portal demo app (`app/app.py`)

A small Flask app with a background **writer** that adds one synthetic compliance record every 10 seconds, but only when the connected database accepts writes. So the same code runs as the primary, as a clean restore, or as a promoted replica, without restarts.

| Address | Who uses it | What it does |
|:--|:--|:--|
| `GET /` | Users | The portal page |
| `GET /healthz` | Front Door's probe | `ok` if the database answers |
| `GET /api/status` | War room, page | Region, database label, record counts, encrypted records, ransom note, files, archive count, health (`ok` / `compromised` / `degraded`) |
| `GET /api/records`, `/api/files`, `/files/<name>` | Page | Latest records, evidence documents, file download |
| `POST /api/report` | Page (**Generate HW report**) | Writes a CSV report to the evidence storage and an immutable copy to the archive |
| `POST /api/admin/seed` | Reset drill | Rebuilds the baseline: 720 records, 36 documents (+ archive copies) |
| `POST /api/admin/encrypt` | Step 1 | Encrypts every record and adds the ransom-note table |
| `POST /api/admin/restore-files` | Step 5 | Copies the latest archived version of every document back and removes encrypted files |
| `GET /api/admin/inspect?server=...` | Step 6 | Inspects a restored database |
| `GET /api/admin/whoami` | Setup and reset | Region and database the app is configured for |

The `/api/admin/*` addresses need the header `X-Demo-Key` (a random key in `.secrets/env.json`). They exist only to drive the demo from inside Azure, so the presenter's laptop needs nothing but HTTPS at the venue. A real application wouldn't have them.

The app reads its settings from environment variables (App Service **app settings**): `MYSQL_HOST`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DB`, `FILES_ACCOUNT`, `ARCHIVE_ACCOUNT`, `REGION_LABEL`, `DB_LABEL` and others. It reaches storage with its **managed identity** (no keys).

---

## Adapt the kit

### Use your own company name and logo

- Replace `app/static/brand/contoso-logo.png` and `warroom/static/brand/contoso-logo.png` with your logo (a wide PNG, about 680 × 170 pixels, looks best).
- Search and replace `Contoso Mining` in `app/templates/index.html`, `warroom/static/index.html` and `warroom/static/report.html`.
- Redeploy the app code: `powershell -ExecutionPolicy Bypass -File .\infra\redeploy-app.ps1`. Refresh the war room page (**F5**).

### Change the on-screen time zone

The clocks show **WIB** (Western Indonesia Time, UTC+7). To change it, for example to Central European Time (UTC+1):

| File | Find | Change to |
|:--|:--|:--|
| `warroom/static/index.html` | `7*3600e3` and the `<span>WIB</span>` label | `1*3600e3` and your label (e.g. `CET`) |
| `warroom/static/report.html` | `7*3600e3` (two places) and `WIB` | `1*3600e3` and your label |
| `scripts/demo.py` | `timedelta(hours=7)` in `wib()` and `cmd_recover()`, and the text `WIB` | `hours=1` and your label |

### Change the regions

Set `$Loc`, `$DrLoc` and the four on-screen names (`$PrimaryName`, `$PrimaryCity`, `$DrName`, `$DrCity`) in `infra/00-config.ps1` **before** the first deployment. The war room picks up the city names automatically.

### Change the regulator countdown

The third clock (**UU PDP report due**, 72 hours) is in `warroom/static/index.html`: search for `UU PDP` and `72*3600`. For example, rename it *"GDPR notification due"*.

### Change the story

Every sentence in the console comes from a `say(...)` call in `scripts/demo.py`, for example:

```python
say("step", "03:00 Sunday. An attacker logs in with a stolen IT-operations automation identity.")
```

The first word is the line type: `step` (gold heading), `attack` (red), `blocked` (green), `ok`, `warn` or `info`.

---

## Safety by design

- The attacker identity has rights **only** on two demo resource groups and two demo storage accounts, and the teardown deletes it.
- The "ransomware" only XOR-scrambles synthetic files that the demo created, inside the demo VM and demo storage.
- All data is synthetic, for a fictional company.
- The war room server listens only on your own computer (`127.0.0.1`).
- Passwords, secrets and your subscription details stay in `.secrets/`, which Git ignores.

Back to the [README](../README.md)
