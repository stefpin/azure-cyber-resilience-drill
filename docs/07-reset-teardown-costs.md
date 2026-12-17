# 07 · Reset, costs and teardown

---

## Reset between drills

Click the **gear (⚙)** → **Reset drill** → **OK** before every drill (and after it, to stop paying for the restored copies).

**What Reset drill does:**

1. Saves the finished drill to `warroom\drills\` (the **Drill report** shows it).
2. Starts the primary web app and points it at the **production** database again.
3. Deletes everything earlier drills restored: `crdemo-mysql-clean-*` databases, `vm-gw01-clean`, and their disks and network cards (the clean-room network and staging storage stay).
4. Gives the attacker identity back its 4 role assignments and a **new 30-day secret**, and signs its Azure CLI profile in.
5. Restores the synthetic files on the Windows server.
6. Refills the database with **720 synthetic records** and writes **36 evidence documents** (also copied to the immutable archive).
7. Sets the war room back to **ready**.

**How long:** usually 5 to 10 minutes (deleting restored databases takes the longest). Then **wait 5 minutes** (new rights take a few minutes to apply everywhere) and click **Pre-check**.

> [!IMPORTANT]
> After a **Region failover**, click **Fail back** first (10 to 15 minutes), then **Reset drill**.

---

## What it costs

Approximate **retail pay-as-you-go** prices in **US dollars** for the default regions (Indonesia Central and Southeast Asia), checked in December 2026. Your prices depend on your agreement, currency and region; check the [Azure pricing calculator](https://azure.microsoft.com/pricing/calculator/).

| Resource | Size | About US$ per day |
|:--|:--|--:|
| App Service plan, primary region | P1v3 Linux × 3 instances | 11.90 |
| App Service plan, second region | B1 Linux × 1 | 0.45 |
| MySQL flexible server, primary | General Purpose, 2 vCores, 20 GB | 5.10 |
| MySQL read replica, second region | General Purpose, 2 vCores, 20 GB | 5.70 |
| Windows Server VM | D2s_v5 + Standard SSD disk | 5.10 |
| Azure Front Door | Standard (base fee) | 1.15 |
| Azure Backup | 1 protected VM + backup storage | 0.40 |
| Private endpoints | 2 | 0.50 |
| Storage accounts, private DNS, networks | Small amounts of data | 0.30 |
| **Total while the environment exists** | | **≈ 30 (≈ 900 per month)** |

**During a drill** you also pay for the restored database and the restored VM, about **US$0.40 per hour**, until you click **Reset drill**.

**Biggest savings:** delete the environment when you don't need it (next section). Rebuilding takes about 90 minutes with `infra\deploy-all.ps1`.

**Watch your real costs:** Azure portal → search bar → **Cost Management** → **Cost analysis** → **Add filter** → **Tag** → `Project` = `CyberRecoveryDemo` (or filter by **Resource group name** `rg-crdemo-...`). To get an e-mail before you overspend: **Cost Management** → **Budgets** → **+ Add**.

---

## Delete everything (teardown)

### 1. Run the teardown script

Open **Windows PowerShell** in the repository folder and sign in if needed:

```powershell
cd C:\work\azure-cyber-resilience-drill
az login
az account set --subscription "<your subscription name or ID>"
powershell -ExecutionPolicy Bypass -File .\infra\99-teardown.ps1
```

The script asks:

```text
Delete ALL rg-crdemo-* resource groups and the demo attacker identity? Type DELETE to continue:
```

Type `DELETE` (capital letters) and press **Enter**. Anything else cancels.

**What it does, in this order** (the order matters because of the protections):

1. Removes multi-user authorization from the vault (as subscription Owner you hold the Resource Guard rights, so your own request is approved).
2. Switches off vault immutability (possible because it was left *unlocked*).
3. Stops the VM backup and deletes its backup data (which stays **soft-deleted for 14 days**).
4. Asks Azure to delete the vault.
5. Removes the WORM policy from the report archive (possible because it's *unlocked*).
6. Deletes the 8 `rg-crdemo-*` resource groups (in the background) with everything inside: Front Door, networks, databases, VMs, storage and role assignments.
7. Deletes the attacker app registration `sp-crdemo-itops`.

It touches **only** the `rg-crdemo-*` resource groups and the `sp-crdemo-itops` app registration.

### 2. Check after 15 to 30 minutes

```powershell
az group list --query "[?starts_with(name, 'rg-crdemo-')].name" -o tsv
```

Or in the portal: search bar → **Resource groups** → filter `rg-crdemo`.

- **Nothing listed:** everything is gone.
- **`rg-crdemo-backup` still listed:** expected. The vault keeps the soft-deleted backup data for 14 days, the same protection that stopped the attacker. Soft-deleted data is kept for those 14 days at no extra cost. Delete the resource group after 14 days: portal → **rg-crdemo-backup** → **Delete resource group**, or run `az group delete -n rg-crdemo-backup --yes`.

### 3. Clean up your computer

1. Close the war room: close its browser tab and the minimized **python** window.
2. Delete the private files (passwords, secrets, logs) and the local drill state:

```powershell
Remove-Item -Recurse -Force .\.secrets, .\logs -ErrorAction SilentlyContinue
Remove-Item -Force .\warroom\state.json, .\app.zip -ErrorAction SilentlyContinue
```

After that, the folder works in **Replay mode** again. To build a fresh environment, start at [03 · Setup, Part 5](03-setup.md#part-5--choose-your-settings).

---

## Locked versus unlocked (why teardown works)

The demo leaves two protections **unlocked** so you can delete everything:

| Protection | Demo state | In production |
|:--|:--|:--|
| Vault immutability | Unlocked: an Owner (with Resource Guard approval) can switch it off | **Locked**: nobody can switch it off, ever |
| Report archive WORM policy | Unlocked: an Owner can remove it | **Locked**: the retention can only be extended, never shortened |

In the drill, the attacker still can't remove them: they have no rights on the archive's settings, and vault changes need the Resource Guard owner's approval. Locking adds a final layer that protects even against a compromised **Owner**. That's the right choice in production, and it's also why it's not used in a demo you want to delete.

Next: [08 · How it works](08-how-it-works.md)
