# 03 · Setup, step by step

This guide takes you from an empty computer to a **ready-to-run drill** in your own Azure subscription. Every command is shown in full, with where to type it and what you should see.

**Time:** about 30 minutes of your attention and about 90 minutes of waiting.
**Cost:** roughly **US$30 per day** while the environment exists ([details](07-reset-teardown-costs.md)). Delete it when you're done.

> [!TIP]
> Only want to *see* the drill? You don't need any of this. Use **Replay mode**: [05 · Replay mode](05-replay-mode.md).

**Contents**

- [Part 0 — What you need](#part-0--what-you-need)
- [Part 1 — Install the tools](#part-1--install-the-tools)
- [Part 2 — Download the code](#part-2--download-the-code)
- [Part 3 — Install the Python packages](#part-3--install-the-python-packages)
- [Part 4 — Sign in to Azure](#part-4--sign-in-to-azure)
- [Part 5 — Choose your settings](#part-5--choose-your-settings)
- [Part 6 — Build the environment](#part-6--build-the-environment)
- [Part 7 — First start: Reset drill and Pre-check](#part-7--first-start-reset-drill-and-pre-check)
- [Part 8 — Look around in the Azure portal](#part-8--look-around-in-the-azure-portal)
- [Part 9 — Optional: tag inheritance](#part-9--optional-tag-inheritance)
- [Part 10 — Keep your private files private](#part-10--keep-your-private-files-private)

---

## Part 0 — What you need

Tick every box before you start.

- [ ] **A Windows 10 or Windows 11 computer.** The setup scripts are written for *Windows PowerShell*, which is built into Windows. (Replay mode works on macOS and Linux too.)
- [ ] **An Azure subscription where you have the Owner role.** Owner is needed because the scripts give rights to identities (role assignments).
  *How to check:* open <https://portal.azure.com> → in the **search bar at the top**, type `Subscriptions` and click **Subscriptions** → click your subscription's name → in the left menu click **Access control (IAM)** → click the **View my access** button. The list must include **Owner**.
- [ ] **Permission to create app registrations in Microsoft Entra ID** (the drill creates one "attacker" app identity).
  *How to check:* in the portal search bar type `App registrations` → click **App registrations** → the **+ New registration** button at the top must be clickable (you don't need to click it). If it's greyed out, ask your Entra administrator.
- [ ] **Enough capacity (quota)** in the two regions you'll use: 3 × App Service **P1v3** instances and 1 × **B1**, 2 × **MySQL flexible server** *General Purpose* servers with 2 vCores, 1 VM with 2 vCPUs (*Dsv5* family), and Front Door Standard. Pay-As-You-Go and company subscriptions usually have this. Free trial subscriptions often don't.
- [ ] **About US$30 per day** of budget while the environment runs.

---

## Part 1 — Install the tools

### 1.1 Open PowerShell

1. Press the **Windows key** on your keyboard (or click **Start**).
2. Type `PowerShell`.
3. Click **Windows PowerShell** in the results.

A window with a blinking cursor opens. This is where you'll type (or paste) commands.

- **To paste** a command: copy it from this page, then **right-click** inside the PowerShell window (or press **Ctrl+V**).
- **To run** it: press **Enter**.
- Paste **one command at a time** and wait until the cursor comes back (a line starting with `PS C:\...>`) before the next one.

### 1.2 Install Git, Python and the Azure CLI

Windows has a built-in installer called **winget**. Run these three commands one at a time:

```powershell
winget install --id Git.Git -e
```

```powershell
winget install --id Python.Python.3.12 -e
```

```powershell
winget install --id Microsoft.AzureCLI -e
```

- If winget asks you to accept terms, type `Y` and press **Enter**.
- If Windows asks *"Do you want to allow this app to make changes to your device?"*, click **Yes**.
- Each install takes 1 to 3 minutes.

**Optional but handy:**

```powershell
winget install --id Microsoft.VisualStudioCode -e
winget install --id JGraph.Draw -e
```

(Visual Studio Code is a friendly text editor; draw.io opens the architecture diagrams.)

### 1.3 Close PowerShell and open a new one

New tools are only found by **new** PowerShell windows. Close the window (click the **X**) and open a new one as in step 1.1.

### 1.4 Check the tools

Run these three commands:

```powershell
git --version
python --version
az version
```

You should see something like:

```text
git version 2.47.1.windows.1
Python 3.12.8
{
  "azure-cli": "2.xx.x",
  ...
}
```

The exact numbers don't matter, as long as Python is **3.10 or newer**.

> [!NOTE]
> If `python` opens the Microsoft Store, or you see *"python is not recognized"*, see [06 · Troubleshooting](06-troubleshooting.md#python-is-not-recognized-or-opens-the-microsoft-store).

---

## Part 2 — Download the code

We recommend a folder that is **not** synced to OneDrive or another cloud drive, because the setup will store passwords in it (in a hidden-from-Git folder called `.secrets`). `C:\work` is a good choice.

Run these commands one at a time:

```powershell
New-Item -ItemType Directory -Force C:\work | Out-Null
cd C:\work
git clone https://github.com/stefpin/azure-cyber-resilience-drill.git
cd azure-cyber-resilience-drill
```

What they do:

| Command | Meaning |
|:--|:--|
| `New-Item -ItemType Directory -Force C:\work` | Create the folder `C:\work` (no harm if it already exists) |
| `cd C:\work` | "Change directory": go into that folder |
| `git clone https://...` | Download this repository into a new folder `C:\work\azure-cyber-resilience-drill` |
| `cd azure-cyber-resilience-drill` | Go into the downloaded folder |

Your prompt now ends with `azure-cyber-resilience-drill>`.

> [!IMPORTANT]
> **Every command from here on must run inside this folder.** If you open a new PowerShell window later, first type:
> ```powershell
> cd C:\work\azure-cyber-resilience-drill
> ```

*No Git?* On the GitHub page, click the green **<> Code** button → **Download ZIP**, unzip it into `C:\work`, and rename the folder to `azure-cyber-resilience-drill`.

---

## Part 3 — Install the Python packages

The war room needs three small Python packages (Flask, PyMySQL, certifi):

```powershell
python -m pip install -r requirements.txt
```

You should see `Successfully installed ...` (or `Requirement already satisfied`, which is also fine).

---

## Part 4 — Sign in to Azure

### 4.1 Sign in

```powershell
az login
```

A browser window (or a Windows account picker) opens. Choose your account and sign in (with MFA if your organization requires it). When it's done, PowerShell may show a numbered list of your subscriptions and ask you to pick one: type its number and press **Enter**.

*Your account works in several organizations (tenants)?* Sign in to the right one directly:

```powershell
az login --tenant <your tenant ID>
```

To find the tenant ID: in the Azure portal search bar type `Microsoft Entra ID` → **Overview** → copy **Tenant ID**.

### 4.2 Choose the subscription

```powershell
az account set --subscription "<your subscription name or ID>"
```

To find the name or ID: Azure portal → search bar → `Subscriptions` → the list shows **Subscription name** and **Subscription ID**. Keep the quotes around names with spaces.

### 4.3 Check you're in the right place

```powershell
az account show --query "{subscription:name, id:id, user:user.name}" -o table
```

The output shows the subscription name, its ID and your account. If it's the wrong subscription, repeat step 4.2.

---

## Part 5 — Choose your settings

All settings are in **one** file. Open it in Notepad:

```powershell
notepad .\infra\00-config.ps1
```

Change **only** the block between the `YOUR SETTINGS` lines:

| Setting | Default | What it means |
|:--|:--|:--|
| `$Prefix` | `'crdemo'` | A short name (lowercase letters and digits, max 8 characters) used in every resource name, e.g. `rg-crdemo-prod`. Keep it unless you want two copies of the demo |
| `$Loc` | `'indonesiacentral'` | The **primary** Azure region (production) |
| `$DrLoc` | `'southeastasia'` | The **disaster-recovery** region (standby web app and read replica) |
| `$Tags` | `@('Project=CyberRecoveryDemo')` | Tags added to every resource. Add any your organization requires, e.g. `@('Project=CyberRecoveryDemo', 'Owner=you@example.com')` |
| `$BackupTimeZone` | `'SE Asia Standard Time'` | Time zone of the daily VM backup (Windows time-zone name) |
| `$BackupHour` | `21` | Hour of the daily VM backup (0 to 23) |
| `$PrimaryName`, `$PrimaryCity` | `'Indonesia Central'`, `'Jakarta'` | Text shown on screen for the primary region |
| `$DrName`, `$DrCity` | `'Southeast Asia'`, `'Singapore'` | Text shown on screen for the disaster-recovery region |

Press **Ctrl+S** to save, then close Notepad.

**Choosing regions.** The defaults are tested. Both regions need: availability zones, App Service P1v3 (Linux), Azure Database for MySQL flexible server, zone-redundant storage and Recovery Services vaults. To list region names:

```powershell
az account list-locations --query "[?metadata.regionType=='Physical'].{name:name, display:displayName}" -o table
```

If you change the regions, also change the four on-screen names. (The war room's *Replay mode* always shows the recorded Jakarta/Singapore story.)

**Finding a time-zone name:**

```powershell
[System.TimeZoneInfo]::GetSystemTimeZones() | Select-Object Id, DisplayName
```

> [!WARNING]
> Change the settings **before** the first deployment. The first script run saves the prefix and a random suffix in `.secrets\env.json`. To use a different prefix later, tear the environment down first ([07](07-reset-teardown-costs.md)) and delete the `.secrets` folder.

> [!NOTE]
> The war room's clocks show **WIB** (Western Indonesia Time, UTC+7). To use another time zone for the on-screen clocks, see [08 · How it works](08-how-it-works.md#change-the-on-screen-time-zone).

---

## Part 6 — Build the environment

### 6.1 Start the build

```powershell
powershell -ExecutionPolicy Bypass -File .\infra\deploy-all.ps1
```

*Why `-ExecutionPolicy Bypass`?* Windows blocks downloaded scripts by default. This runs just this script without changing any setting on your computer.

The script runs steps **01 to 11** in order. Each step prints a header like `==== 03-database  (00:04:12 elapsed)` and then progress lines:

- `ok: ...` means that part worked.
- `FAILED: ...` means that part needs a look (the script carries on; see 6.3).

**Leave the window open** until you see `Finished in ...`. Your computer must stay awake and online.

### 6.2 What each step builds, and how long it takes

| Step | What it builds | Typical time |
|:--|:--|:--|
| 01-resource-groups | Registers the Azure services the demo uses, creates the 8 resource groups | 1 to 3 min |
| 02-network | Production network, isolated clean-room network (locked-down firewall rules), disaster-recovery network | 2 to 3 min |
| 03-database | MySQL flexible server in the primary region, database `esgportal`, **read replica** in the second region | 15 to 25 min |
| 04-vm | Windows Server VM `vm-gw01` (no public IP) with synthetic evidence files | 4 to 8 min |
| 05-storage | Evidence storage, **immutable (WORM)** report archive, restore staging storage: all private, no keys | 2 to 4 min |
| 06-vault-and-guard | Recovery Services vault (zone-redundant, **immutable**, **soft delete always on**) and the **Resource Guard** | 2 to 4 min |
| 07-backup | Daily backup policy (21:00, 14 days), protects the VM, starts the **first backup** (it continues in the background for 20 to 40 min) | 3 to 5 min |
| 08-web-apps | App Service plans and the ESG Portal in both regions, managed identities, then deploys the code | 10 to 20 min |
| 09-attacker | The "stolen" identity `sp-crdemo-itops` with its rights, and its own Azure CLI profile | 1 to 2 min |
| 10-private-access | Private endpoints, private DNS, network peering, VNet integration for both web apps | 5 to 10 min |
| 11-front-door | Azure Front Door with both regions behind one address | 3 to 5 min (+5 to 15 min to go live worldwide) |

### 6.3 Check the result

At the end you see:

```text
Finished in 01:12:45. Lines marked FAILED: 0
Next: start the war room (start-warroom.ps1), click the gear, then "Reset drill". See docs/03-setup.md, part 6.
```

- **0 FAILED lines:** go to Part 7.
- **Some FAILED lines:** they're listed in yellow. Look the message up in [06 · Troubleshooting](06-troubleshooting.md), fix the cause, and **run only that step again**, for example:

```powershell
powershell -ExecutionPolicy Bypass -File .\infra\08-web-apps.ps1
```

Running a step again is safe: things that already exist are reused or updated. Then run the **later** steps again too, in order (for example 09, 10, 11).

Everything the scripts print is also saved in `logs\build.log`.

---

## Part 7 — First start: Reset drill and Pre-check

### 7.1 Start the war room

```powershell
powershell -ExecutionPolicy Bypass -File .\start-warroom.ps1
```

Your browser opens **http://127.0.0.1:8099** with the **Cyber Recovery War Room**. The badge at the top right says **LIVE** (green). The war room runs only on your computer.

- Press **F11** for full screen (press F11 again to leave).
- Behind the scenes, a minimized window runs the war room server. Leave it open while you use the war room.

### 7.2 Open the presenter tools

Click the **gear button (⚙)** at the bottom right. A second row of small buttons appears:

![The war room with the presenter tools open](images/warroom-00-ready-presenter-tools.png)

| Button | What it does |
|:--|:--|
| **Pre-check** | Checks that everything is ready and prints **GO** or **NO-GO** |
| **VM restore job** | Shows the progress of the VM restore after step 5 |
| **Backup now** | Starts an extra VM backup (when the newest one is too old) |
| **Fail back** | Returns to the primary region after a region failover |
| **Reset drill** | Puts everything back to the clean starting point |
| **Venue IP** | Allows your current internet address on the database firewall (optional) |
| **Replay mode** | Switches between live drills and replays of a recorded drill |

### 7.3 Reset the drill (needed once after the build)

1. Click **Reset drill**.
2. Your browser asks *"Reset the whole drill?..."*: click **OK**.
3. The console (right side) prints the progress. After a few minutes you see:
   `Reset complete in X min Y s. Wait 5 minutes for the attacker's rights to propagate.`

What Reset does: points the ESG Portal at the production database, fills it with 720 synthetic records and 36 evidence documents (also copied to the immutable archive), resets the files on the VM, deletes anything earlier drills restored, and gives the "attacker" identity its rights and a fresh secret.

### 7.4 Wait 5 minutes

Azure needs a few minutes to apply new rights everywhere. Get a coffee.

> [!IMPORTANT]
> The **first VM backup** (started in step 07) must have finished before the first drill: the drill restores the VM from a backup taken *before* the attack. It usually finishes 20 to 40 minutes after step 07. Pre-check (next) tells you whether a recovery point exists.

### 7.5 Run Pre-check

Click **Pre-check**. After about a minute the console shows eight checks and a verdict:

![Pre-check: GO, 8 of 8 checks passed](images/warroom-01-ready-precheck-go.png)

| # | Check | It's **GO** when... |
|:-:|:--|:--|
| 1 | `idc: ok, db crdemo-mysql-idc-...` | The primary ESG Portal is healthy and uses the production database |
| 2 | `sea: ok, db crdemo-mysql-sea-...` | The standby ESG Portal is healthy and uses the read replica |
| 3 | `Front Door serves Indonesia Central - Jakarta` | Users reach the primary region through Front Door |
| 4 | `Gateway server: N recovery points, newest ... (X h old)` | The VM has at least one backup, less than 30 hours old |
| 5 | `Attacker identity has 4 of 4 role assignments` | The "stolen" identity has its rights back |
| 6 | `Attacker CLI profile signed in (secret verified with Microsoft Entra)` | The attacker can sign in |
| 7 | `Clean room empty (0 VMs, 0 databases)` | No leftovers from an earlier drill |
| 8 | `War room state: ready` | The war room is at the starting point |

Two extra **info** lines (not counted) tell you whether your internet address is on the database firewall (not needed) and whether your sign-in to Microsoft Graph is fresh (needed for step 3 to delete the attacker's secret).

**"GO: 8 of 8 checks passed"** means you're ready. **NO-GO** lines tell you what's missing; fixes are in [06 · Troubleshooting](06-troubleshooting.md#pre-check-shows-no-go).

### 7.6 Open the ESG Portal

Click **Open ESG Portal** (bottom right). A new browser tab opens the demo app through Azure Front Door:

![The healthy ESG Portal](images/portal-01-healthy.png)

A new compliance record appears every 10 seconds (the **Latest entry** time keeps moving). That's how the drill measures data loss to the second.

**You're ready.** Continue with [04 · Run the drill](04-run-the-drill.md).

---

## Part 8 — Look around in the Azure portal

Seeing the protections with your own eyes makes the story stronger. Open <https://portal.azure.com>. (Menu names in the portal change from time to time; if a name differs slightly, look for the closest match.)

### 8.1 The resource groups

1. Search bar → type `Resource groups` → click **Resource groups**.
2. In the **Filter for any field...** box, type `rg-crdemo`.
3. You see 8 resource groups. Click any of them to see what's inside.

### 8.2 The backup vault's protections

1. Search bar → type `rsv-crdemo` → click **rsv-crdemo-idc** (type *Recovery Services vault*).
2. Left menu → **Settings** → **Properties**. On this page:
   - **Immutable vault** → **Settings**: immutability is **enabled** (left *unlocked* in the demo so you can delete it later).
   - **Multi-User Authorization** → **Update**: the vault is protected by the Resource Guard **rguard-crdemo-idc**.
   - **Security Settings** (soft delete): soft delete is on with a 14-day retention. Azure applies soft delete to every vault and no longer lets anyone switch it off, which is exactly why the attacker's attempt fails.
3. Left menu → **Protected items** → **Backup items** → **Azure Virtual Machine** → click **vm-gw01**: the list of **restore points** (recovery points).
4. Left menu → **Monitoring** → **Backup jobs**: the first backup job and its status.

### 8.3 The Resource Guard

1. Search bar → `rguard-crdemo` → click **rguard-crdemo-idc**.
2. Left menu → **Properties** → **Recovery Services vault** tab: the vault operations that need the security team's approval (for example *Disable soft delete*, *Remove MUA protection*, *Modify protection (reduced retention)*, *Stop protection with delete data*).

### 8.4 The immutable report archive

1. Search bar → `crdemoarch` → click the storage account **crdemoarch<suffix>**.
2. Left menu → **Data storage** → **Containers** → click **report-archive** → left menu **Access policy**: under **Immutable blob storage** you see the **time-based retention** of 7 days.
3. Back on the storage account → **Security + networking** → **Networking**: **Public network access** is **Disabled**.

> [!NOTE]
> Because public network access is disabled, the portal can't list the files from your computer (you'll see an access message in the container). That's the protection working. The web apps read the files through private endpoints.

### 8.5 The database, its replica and point-in-time restore

1. Search bar → `crdemo-mysql-idc` → click the server.
2. Left menu → **Settings** → **Replication**: the read replica in the second region.
3. Left menu → **Settings** → **Backup and restore**: the earliest restore point and the **Restore** button (point-in-time restore).

### 8.6 The web app's settings (the attacker's way in)

1. Search bar → `crdemo-portal-idc` → click the web app.
2. Left menu → **Settings** → **Environment variables** → **App settings** tab: `MYSQL_PASSWORD` is there (values are hidden until you click **Show value**). This is the deliberate weakness the attacker uses. In production, use Key Vault references or passwordless authentication.

### 8.7 Front Door

1. Search bar → `afd-crdemo` → click the Front Door profile.
2. Left menu → **Settings** → **Origin groups** → **og-esgportal**: two origins, **primary** (priority 1) and **secondary** (priority 2), and the health probe on `/healthz` every 15 seconds.
3. Left menu → **Overview**: the **Endpoint hostname** is your ESG Portal address.

### 8.8 The attacker identity

1. Search bar → `App registrations` → **All applications** tab → search `sp-crdemo-itops`.
2. Click it → **Certificates & secrets**: the secret named **drill** (valid 30 days, renewed by every Reset drill).
3. To see its rights: open the resource group **rg-crdemo-prod** → **Access control (IAM)** → **Role assignments** tab → search `sp-crdemo-itops`: **Contributor**.

---

## Part 9 — Optional: tag inheritance

During a drill, Azure creates resources for you (the restored database, VM, disks, network cards). If your organization requires tags on **every** resource, run:

```powershell
powershell -ExecutionPolicy Bypass -File .\infra\12-optional-tag-inheritance.ps1
```

It assigns the built-in Azure Policy *"Inherit a tag from the resource group if missing"* on the 8 resource groups. It needs the Owner role.

---

## Part 10 — Keep your private files private

The setup creates these files **only on your computer**. They are listed in `.gitignore`, so Git never uploads them:

| File or folder | Contains |
|:--|:--|
| `.secrets\env.json` | Your subscription ID, the random suffix, database and VM passwords, the demo app key, the Front Door address |
| `.secrets\attacker.json` | The attacker identity's secret |
| `.secrets\azcfg-attacker\` | The attacker's Azure CLI sign-in |
| `.secrets\*.json` (other) | Backup policy files |
| `logs\` | Build and drill logs |

- **Never** share or commit these files.
- If you fork this repository, double-check with `git status` that `.secrets` and `logs` never appear.
- When you tear the environment down, delete the `.secrets` folder too ([07](07-reset-teardown-costs.md)).

Next: [04 · Run the drill](04-run-the-drill.md)
