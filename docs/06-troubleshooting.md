# 06 · Troubleshooting

Find your situation in the list, then follow the fix. Messages are quoted as they appear on screen.

**Where to look for details**

- The **war room console** (right side of the war room) shows every step's result. Yellow lines are warnings.
- `logs\build.log` has everything the setup scripts printed.
- `logs\attempts-raw.log` has the raw Azure answers to the attacker's attempts in step 2.
- The minimized **python** window started by `start-warroom.ps1` shows war room server errors.

**Contents**

- [Installing and starting](#installing-and-starting)
- [Signing in](#signing-in)
- [Building the environment](#building-the-environment)
- [Pre-check shows NO-GO](#pre-check-shows-no-go)
- [During the drill](#during-the-drill)
- [Region failover and fail back](#region-failover-and-fail-back)
- [Teardown](#teardown)

---

## Installing and starting

### Python is not recognized, or opens the Microsoft Store

Windows has "app execution aliases" that point `python` to the Microsoft Store.

1. Open **Settings** → **Apps** → **Advanced app settings** → **App execution aliases**.
2. Turn **off** the two entries **App Installer python.exe** and **App Installer python3.exe**.
3. Close PowerShell, open a new one, and run `python --version`.

Still not found? Reinstall Python with `winget install --id Python.Python.3.12 -e`, or download it from <https://www.python.org/downloads/> and tick **Add python.exe to PATH** on the first installer screen. As a shortcut, the Python launcher `py` usually works too: `py -m pip install -r requirements.txt`.

### "... cannot be loaded because running scripts is disabled on this system"

You ran a script directly (for example `.\infra\deploy-all.ps1`). Run it like this instead, which allows just this one script:

```powershell
powershell -ExecutionPolicy Bypass -File .\infra\deploy-all.ps1
```

### "error: externally-managed-environment" (macOS or Linux)

Modern macOS and Linux protect the system Python. Use a project environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

### The war room page doesn't open, or shows "This site can't be reached"

1. Check the minimized **python** window in the taskbar for an error.
2. *"Address already in use"* means another program uses port 8099. Start the war room on another port:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\start-warroom.ps1 -Port 8100
   ```
3. *"ModuleNotFoundError: No module named 'flask'"* means Part 3 of the setup was skipped: run `python -m pip install -r requirements.txt`.
4. Then open `http://127.0.0.1:8099` (or your port) yourself.

### The war room says REPLAY although I deployed to Azure

The war room couldn't find `.secrets\env.json`. Make sure you start it from the repository folder you deployed from (the `.secrets` folder lives there). After the fix, close the minimized python window, then run `start-warroom.ps1` again.

---

## Signing in

### "Please run 'az login' to setup account" or "The refresh token has expired"

Your Azure CLI session expired. Run:

```powershell
az login
az account set --subscription "<your subscription name or ID>"
```

### The wrong account or the wrong organization (tenant)

```powershell
az logout
az login --tenant <your tenant ID>
az account set --subscription "<your subscription name or ID>"
az account show --query "{subscription:name, user:user.name}" -o table
```

Find the tenant ID in the Azure portal: search bar → **Microsoft Entra ID** → **Overview** → **Tenant ID**.

### Microsoft Graph asks you to sign in again (TokenCreatedWithOutdatedPolicies)

**What you see:** Pre-check prints *"Presenter sign-in to Microsoft Graph needs a refresh (TokenCreatedWithOutdatedPolicies)..."*, or step 3 says *"Its secret was not deleted: Microsoft Graph asked the presenter to sign in again"*, or Reset drill says *"New attacker secret not created..."*.

**What it means:** Microsoft Graph (the API behind Microsoft Entra ID) uses **continuous access evaluation**. When your organization changes a Conditional Access policy, Graph can reject sign-in tokens issued before the change, even fresh-looking ones, until Microsoft Entra issues new ones. Azure Resource Manager (everything else in the drill) keeps working.

**Is the drill affected?** Hardly:

- Steps 1, 2 and 4 to 7 use Azure Resource Manager and run normally.
- In step 3, the stolen identity still loses **all its rights**. Only the deletion of its secret is skipped, and the console says so.
- During Reset drill, if a new attacker secret can't be created, the war room keeps using the existing secret (after checking with Microsoft Entra that it still works).

**Fix:**

1. Sign in again:
   ```powershell
   az logout
   az login
   az account set --subscription "<your subscription name or ID>"
   ```
2. In the war room: **gear** → **Pre-check**. Look for *"Presenter sign-in to Microsoft Graph: OK"*.
3. If it still fails, wait 5 to 10 minutes and try again: right after a policy change, Graph can accept and refuse tokens alternately for a while.
4. After the presentation, click **Reset drill** to rotate the attacker's secret.

**Advanced (optional):** recent Azure CLI versions request "CAE-capable" tokens by default. In some tenants, opting out for the current PowerShell window avoids the refusals. It affects only that window, so set it before `az login` and before starting the war room from that window:

```powershell
$env:AZURE_IDENTITY_DISABLE_CP1 = 'true'
az login
powershell -ExecutionPolicy Bypass -File .\start-warroom.ps1
```

---

## Building the environment

### A step printed "FAILED: ..."

1. Read the message just above the `FAILED` line (and in `logs\build.log`).
2. Fix the cause using the sections below.
3. Run **only that step** again, then the later steps in order. For example, if 08 failed:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\infra\08-web-apps.ps1
   powershell -ExecutionPolicy Bypass -File .\infra\09-attacker.ps1
   powershell -ExecutionPolicy Bypass -File .\infra\10-private-access.ps1
   powershell -ExecutionPolicy Bypass -File .\infra\11-front-door.ps1
   ```

Re-running is safe: existing resources are reused or updated.

### Quota or capacity errors ("QuotaExceeded", "SkuNotAvailable", "not available in this region", "exceeding approved ... quota")

Your subscription isn't allowed to create that size in that region.

- **Check your quotas:** Azure portal → search bar → **Quotas** → **My quotas**, or open your subscription → **Settings** → **Usage + quotas**. Filter by the region. If a limit is too low, click the pencil (or **New quota request**) to ask for more. Many requests are approved within minutes.
- **Or choose other regions** in `infra\00-config.ps1` (only possible **before** anything is deployed: then delete the `.secrets` folder and start again).

### "zone-redundant" errors in step 08

If the region can't place a zone-redundant P1v3 plan, step 08 automatically retries **without** zone redundancy and logs `plan ... (P1v3 x3, without zone redundancy)`. The demo works either way.

### "FAILED: soft delete: always on, 14 days" followed by "soft delete is currently: AlwaysON"

That's fine. New vaults often have always-on soft delete already, so the change is refused. The log line confirms it's on.

### A name is already taken ("StorageAccountAlreadyTaken", "already exists", "is not available")

Storage accounts, web apps and database servers need names that are unique worldwide. The random 5-character suffix normally prevents clashes. If it happens **before anything is deployed**, delete `.secrets\env.json` (a new suffix is created on the next run) and start again. Never delete it once resources exist: the scripts need it to find them.

### "Insufficient privileges to complete the operation" in step 09

You're not allowed to create app registrations in Microsoft Entra ID. Ask your Entra administrator to allow it or to give you the **Application Developer** role, then run step 09 again.

### "AuthorizationFailed ... Microsoft.Authorization/roleAssignments/write"

Creating role assignments needs the **Owner** (or **User Access Administrator**) role on the subscription. Ask your subscription owner, then run the failed step again.

### "FAILED: <web app> did not answer within 15 minutes"

The small B1 plan in the second region can be slow to build the Python app. Run the code deployment again:

```powershell
powershell -ExecutionPolicy Bypass -File .\infra\redeploy-app.ps1
```

To see what the app is doing: Azure portal → open the web app → **Monitoring** → **Log stream**.

### The ESG Portal shows "Application Error" or ":( Application Error"

Open the web app in the portal → **Monitoring** → **Log stream** and read the latest lines. Most often the app settings are incomplete (re-run step 08) or the code deployment didn't finish (re-run `infra\redeploy-app.ps1`).

### The Front Door address shows "Page not found" or an Azure error page

Right after step 11, Front Door needs **5 to 15 minutes** to go live worldwide. Wait and refresh. The direct web app address (`https://crdemo-portal-idc-<suffix>.azurewebsites.net`) works sooner.

---

## Pre-check shows NO-GO

Fix the line marked **NO-GO**, then click **Pre-check** again.

| NO-GO line | Likely cause | Fix |
|:--|:--|:--|
| `idc: ...` not ok, or the db is not the production server | The app is restarting, or it still points at a restored database from an earlier drill | Wait 2 minutes and Pre-check again. If it still points elsewhere: **Reset drill** |
| `sea: ...` not ok or unreachable | The B1 standby app is cold or restarting | Click **Singapore replica** to wake it, wait 2 minutes, Pre-check again. Still failing: run `infra\redeploy-app.ps1` |
| `Front Door serves ...` the wrong region, or an error | Just after the build (Front Door not live yet), or after a region failover | Wait 15 minutes after the build. After a failover: **Fail back**, then **Reset drill** |
| `Gateway server: 0 recovery points` or `(... h old)` over 30 hours | The first backup hasn't finished, or no backup ran recently | Check the vault: portal → **rsv-crdemo-idc** → **Monitoring** → **Backup jobs**. Or click **Backup now** and wait 15 to 40 minutes |
| `Attacker identity has 0 of 4 role assignments` | A drill's **Contain** step removed them | **Reset drill**, wait 5 minutes |
| `Attacker CLI profile: ...` or `its secret was rejected` | The attacker's secret was deleted (Contain) or expired (30 days) | **Reset drill**. If Reset says *"New attacker secret not created: Microsoft Graph asked..."*, see [Microsoft Graph asks you to sign in again](#microsoft-graph-asks-you-to-sign-in-again-tokencreatedwithoutdatedpolicies) |
| `Clean room empty (1 VMs, 1 databases)` | Restores from an earlier drill are still there | **Reset drill** (it deletes them). If something is stuck, delete it in the portal: **rg-crdemo-cleanroom** → tick the **restored** VM, disks, network cards and database → **Delete**. Keep the network, the network security group and the staging storage account |
| `War room state: attacked` (or anything but ready) | A drill was started after the last reset | **Reset drill** |

---

## During the drill

### Step 1: "Could not read app settings: access denied ..."

The attacker identity has no rights yet (you didn't wait 5 minutes after Reset drill), or a previous **Contain** removed them. Click **Reset drill**, wait 5 minutes, run **Pre-check**, then start again.

### Step 1: "Server/file step: ..." warning

The VM step didn't run: the VM may be stopped, or another Run Command was still busy. Check the VM: portal → **vm-gw01** → **Overview** → **Status** must be *Running* (click **Start** if not). Then click **1 · Attack** again; already-encrypted items are skipped.

### Step 2 prints "NOT BLOCKED: ..."

A protection is missing. Typical causes:

| NOT BLOCKED attempt | Missing protection | Fix (then Reset drill) |
|:--|:--|:--|
| Stop VM backups..., Cut backup retention..., Switch off vault immutability, Remove multi-user authorization | The vault isn't linked to the Resource Guard | Run `infra\06-vault-and-guard.ps1` again |
| Delete archived compliance reports / Overwrite archived reports | The WORM policy is missing | Run `infra\05-storage.ps1` again |
| Delete the Resource Guard / instant-restore snapshots / WORM policy | The attacker has extra rights | Check the attacker's role assignments (Access control (IAM) in those resource groups) and remove extras |

Pre-check verifies that the attacker can really sign in, so a **BLOCKED** line is a real block by Azure, not a login problem. The raw Azure answers are in `logs\attempts-raw.log`.

### Step 3: "Its secret was not deleted: Microsoft Graph asked the presenter to sign in again"

The drill continues safely: the identity has no rights left. See [Microsoft Graph asks you to sign in again](#microsoft-graph-asks-you-to-sign-in-again-tokencreatedwithoutdatedpolicies).

### Step 4: the window shows no Windows server backup line

The console says *"VM recovery points unavailable"*. The database points still work, so you can continue. The Windows server simply won't be restored in this run.

### Step 5: "Waiting for the next transaction-log backup to cover the chosen point…"

Normal when the attack was only minutes ago. The database service saves its log every few minutes, and the war room retries every 30 seconds (up to 6 minutes).

### Step 5: "Clean-room database restore failed to start ... retrying in the production group"

The restore is retried in `rg-crdemo-prod`. The drill continues normally; Reset drill cleans it up later.

### Step 5: "Gateway server restore did not start" or "No clean VM recovery point before the attack"

No VM backup was taken before the attack (for example, the first backup hadn't finished). The database and documents are still restored, so continue. Before the next drill, make sure Pre-check shows at least one recovery point.

### Step 6: "validate failed: ..."

You clicked **6 · Validate** before the database was ready. Wait for `Clean-room database ... is ready`, then click again.

### Step 7: "App did not confirm the switch within 4 minutes"

The web app took long to restart. Click **7 · Switch over** again. If it keeps failing, check the app's **Log stream** in the portal.

### The page looks frozen or a button does nothing

Press **F5**. The war room reloads the console history and the clocks from the server. If a button seems ignored, look at the console's last line: the step may still be running.

---

## Region failover and fail back

### "... did not confirm read-write service within 8 minutes"

The promotion or Front Door's switch took longer than usual. Check in the portal: the replica server (search `crdemo-mysql-sea`) → **Overview** → **Replication role** should be *None* (promoted). Then refresh the ESG Portal through Front Door. Finish with **Fail back**.

### "Replica creation failed: ..." during Fail back

Wait 5 minutes and click **Fail back** again. A fresh, unused replica name is chosen automatically (Azure doesn't allow reusing a recently deleted server name right away).

---

## Teardown

### `rg-crdemo-backup` won't delete

The vault still holds **soft-deleted** backup data, which Azure keeps for 14 days by design: this is the same protection that defeated the attacker. Check again after 14 days and delete the resource group then. Deleted vaults are listed under **Recovery Services vaults** → **Manage Deleted Vaults**.

### "Multi-user authorization" blocks your own teardown

Removing the vault protections needs rights on the Resource Guard. As subscription Owner you have them. If you moved the guard to another subscription, ask its owner to grant you access (or approve the request), then run `infra\99-teardown.ps1` again.

Next: [07 · Reset, costs and teardown](07-reset-teardown-costs.md)
