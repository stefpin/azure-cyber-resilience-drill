<div align="center">

# Recover Fast. Recover Clean.

### A highly reliable cyber-resilience solution on Microsoft Azure

**Survive a ransomware attack with under one minute of data loss, be back in business in minutes instead of weeks, and prove it live in front of your audience.**

![drills](https://img.shields.io/badge/real%20drills-5-2ea44f)
![blocked](https://img.shields.io/badge/backup%20destruction%20attempts%20blocked-11%20of%2011-2ea44f)
![rpo](https://img.shields.io/badge/data%20lost%20(RPO)-45--49%20seconds-D6AC58)
![rto](https://img.shields.io/badge/back%20in%20business%20(RTO)-from%2013%20min%2025%20s-D6AC58)
![failover](https://img.shields.io/badge/region%20failover-2%20min%2025%20s-0A4364)
![license](https://img.shields.io/badge/license-MIT-blue)

</div>

![The Cyber Recovery War Room at the end of a live drill: back in business after 19 minutes 6 seconds, 46 seconds of data lost, no ransom paid, 11 of 11 attempts to destroy the backups blocked](docs/images/warroom-08-back-in-business.png)

<p align="center"><i>The Cyber Recovery War Room at the end of a real, live drill: back in business after <b>19 min 06 s</b>, only <b>46 seconds</b> of data lost, <b>US$0</b> ransom paid, and <b>11 of 11</b> attempts to destroy the backups blocked.</i></p>

---

## What is this?

This repository is a complete, ready-to-run **cyber-recovery drill** on Microsoft Azure.

In plain words, it:

1. **Builds** a small but realistic business application for a fictional company, *Contoso Mining*: an ESG and compliance reporting portal with a database, document storage and a Windows file server, protected the way Azure recommends.
2. **Attacks it** with harmless, simulated ransomware, using a "stolen" administrator identity, just like a real attacker would.
3. **Lets the attacker try to destroy every backup** first (that's what real ransomware gangs do), and shows that **every attempt is blocked**.
4. **Recovers the business from a clean copy** into an isolated "clean room", checks the copy is really clean, and switches users over.
5. **Measures everything with big on-screen clocks**: how much data was lost (RPO) and how long the business was down (RTO).

You run it from a single control screen, the **Cyber Recovery War Room**: one button per step, so anyone can present it.

> [!TIP]
> **No Azure subscription? No problem.** The war room has a **Replay mode** that plays back a real drill on your own computer in about 2 minutes. See [Try it in 2 minutes](#try-it-in-2-minutes-no-azure-needed).

**Who is it for?**

| You are... | You get... |
|---|---|
| A **business or IT leader** | Proof you can *see*, not slides: the business comes back clean, fast, and without paying a ransom. |
| An **architect or engineer** | A working reference for immutable backups, multi-user authorization, clean-room recovery, point-in-time restore and region failover on Azure, all in readable scripts. |
| A **beginner** | A hands-on way to learn cyber resilience. Every step is explained in simple language, with screenshots. |

---

## Watch the whole drill in 30 seconds

<p align="center"><img src="docs/images/drill-slideshow.gif" alt="Animated slideshow of the whole drill: ready, attack, backups attacked and all blocked, contain, choose clean point, restore in clean room, validate, back in business, region failover" width="900"></p>

---

## Results from five real drills

Every number below was measured by the war room in real Azure drills, not estimated.

| Drill | Attempts to destroy the backups | Data lost (RPO) | Back in business (RTO) |
|:--|:--:|:--:|:--:|
| Drill 1 | **11 of 11 blocked** | 46 s | 24 min 00 s |
| Drill 2 (fastest, buttons pressed back to back) | **11 of 11 blocked** | 47 s | **13 min 25 s** |
| Drill 3 | **11 of 11 blocked** | 45 s | 34 min 59 s |
| Drill 4 | **11 of 11 blocked** | 49 s | 18 min 31 s |
| Drill 5 (live presentation, with explanations between steps) | **11 of 11 blocked** | 46 s | 19 min 06 s |
| **Region failover** (whole primary region "goes dark") | | | **2 min 25 s** |

- **Data lost (RPO)** is measured from the restored database itself: the time between the last record in the clean copy and the start of the attack.
- **Back in business (RTO)** runs from the attacker's first malicious action until users work on verified clean data again. It includes the presenter's pauses and explanations between buttons.

---

## The attacker tried to destroy the backups. Here's what stopped them.

The attacker holds a real Azure identity with **Contributor** rights on the production and backup resource groups. That's the kind of access a stolen automation account or a compromised admin gives an attacker. They try 11 ways to make recovery impossible. All 11 fail:

| # | What the attacker tried | Result | What stopped it |
|:-:|:--|:--:|:--|
| 1 | Stop the VM backups and delete every recovery point | **BLOCKED** | **Multi-user authorization**: a second person (the security team's Resource Guard) must approve |
| 2 | Delete the Recovery Services vault | **BLOCKED** | A vault that still protects data can't be deleted |
| 3 | Switch off soft delete | **BLOCKED** | Soft delete is **always on**: nobody can switch it off |
| 4 | Switch off vault immutability | **BLOCKED** | Multi-user authorization |
| 5 | Cut backup retention from 14 days to 7 | **BLOCKED** | Multi-user authorization |
| 6 | Remove multi-user authorization from the vault | **BLOCKED** | Multi-user authorization protects itself |
| 7 | Delete the Resource Guard | **BLOCKED** | Least privilege: the attacker has no rights on the security team's resources |
| 8 | Delete the instant-restore snapshots | **BLOCKED** | Least privilege: snapshots live in a resource group the attacker can't touch |
| 9 | Remove the WORM lock from the report archive | **BLOCKED** | Least privilege on the archive's management plane |
| 10 | Delete the archived compliance reports | **BLOCKED** | **Immutable (WORM) storage**: archived files can't be deleted |
| 11 | Overwrite the archived reports with encrypted data | **BLOCKED** | Immutable (WORM) storage: archived files can't be changed |

> [!IMPORTANT]
> **A replica is not a backup.** In the drill, the database replica in the second region copies the attack within seconds: you can see the *Singapore DR replica* tile turn red in the screenshot above. Replication protects you against a region outage, not against ransomware. You need **immutable, isolated backups** for that, and this demo shows both side by side.

---

## The story in seven buttons

**1 · Attack.** At "03:00 on a Sunday", an attacker signs in with a stolen IT-operations identity. They read the database password from the app's settings, encrypt every compliance record, run ransomware on the file server and encrypt the evidence documents.

<p align="center">
<img src="docs/images/warroom-02-attack.png" width="49%" alt="War room right after the attack: services compromised, clocks running">
<img src="docs/images/portal-02-attacked.png" width="49%" alt="The ESG Portal under attack: red banner, encrypted records and encrypted evidence files">
</p>

**2 · Destroy the backups.** The attacker tries 11 ways to make recovery impossible. All 11 are blocked.

**3 · Contain.** The stolen identity loses every right and its secret is deleted.

<p align="center">
<img src="docs/images/warroom-03-backups-attacked-all-blocked.png" width="49%" alt="11 of 11 attempts to destroy the backups blocked">
<img src="docs/images/warroom-04-contained.png" width="49%" alt="The stolen identity is contained: role assignments revoked and secret deleted">
</p>

**4 · Choose a clean point.** Restoring the newest copy would bring the encryption back. Pick the moment just before the attack (the war room refuses the infected points).

**5 · Start clean recovery.** The database is restored to the chosen second into an **isolated clean room**, the file server from its last clean backup, and the evidence documents from the immutable archive.

<p align="center">
<img src="docs/images/warroom-05-choose-clean-point.png" width="49%" alt="Choose the point to recover to: last clean point, during the attack, latest">
<img src="docs/images/warroom-06-restoring-in-clean-room.png" width="49%" alt="Restoring into the isolated clean room">
</p>

**6 · Validate.** Before anyone uses the copy, check it: 0 encrypted records, no ransom note, and the exact time of the last good record.

**7 · Switch over.** Users are switched to the verified clean copy. The clock stops: back in business.

<p align="center">
<img src="docs/images/warroom-07-validated.png" width="49%" alt="Validated: 0 encrypted records, no ransom note, 46 seconds of data lost">
<img src="docs/images/portal-03-recovered-clean-copy.png" width="49%" alt="The ESG Portal running on the verified clean copy">
</p>

**Bonus: Region failover.** Simulate the loss of the whole primary region: Azure Front Door moves users to the second region and the replica is promoted to read-write. Users are back in **2 min 25 s**.

<p align="center">
<img src="docs/images/warroom-09-region-failover.png" width="49%" alt="Region failover completed in 2 minutes 25 seconds">
<img src="docs/images/drill-report.png" width="49%" alt="One-page drill report with the measured results">
</p>

Every drill also produces a one-page **drill report** (right) that you can print or save as PDF as evidence for auditors and management.

---

## Architecture

![Architecture of the demo environment: Azure Front Door, App Service in two regions, MySQL flexible server with a read replica, Recovery Services vault with Resource Guard, immutable report archive, isolated clean room](diagrams/demo-environment.png)

The demo environment runs in **two Azure regions** (Indonesia Central as the primary and Southeast Asia as the disaster-recovery region; you can choose others) and uses **8 resource groups**, so that rights can be separated the way a real organization would:

| Layer | Azure service | Why it matters in a ransomware attack |
|:--|:--|:--|
| One address for users | **Azure Front Door** (Standard) | Moves users to the healthy region automatically |
| Business app | **Azure App Service** (P1v3 × 3, zone-redundant) + warm standby (B1) | Survives a datacenter failure; standby ready in the second region |
| Business data | **Azure Database for MySQL flexible server** + cross-region read replica | **Point-in-time restore to any second** (that's how data loss stays under a minute) |
| Documents | **Azure Blob Storage** (ADLS Gen2, ZRS), private endpoints only, no keys | Only Microsoft Entra identities over a private network |
| Report archive | **Immutable Blob Storage** (WORM, 7 days) | Archived reports can't be deleted or changed, not even by an admin |
| File server | **Windows Server VM**, no public IP | Daily backup at 21:00, kept 14 days |
| Backups | **Recovery Services vault**: zone-redundant, **immutable**, **soft delete always on** | Backups survive the attacker |
| Second-person approval | **Resource Guard** (multi-user authorization) | Destructive backup changes need the security team's approval |
| Clean room | **Isolated virtual network**: no peering, no inbound, no internet outbound | Restored systems can't be reached or re-infected |

There is also a **production-grade reference architecture** (on-premises, Microsoft Defender, Microsoft Sentinel, Site Recovery, secondary immutable vault and more) in [docs/02-architecture.md](docs/02-architecture.md). Both diagrams are editable [draw.io](https://www.drawio.com/) files in [diagrams/](diagrams/).

---

## Try it in 2 minutes (no Azure needed)

You only need **Python 3.10 or newer** and **Git** (see [docs/03-setup.md](docs/03-setup.md#part-1--install-the-tools) if you don't have them yet).

**Windows** (open *Windows PowerShell* and paste these lines one by one):

```powershell
git clone https://github.com/stefpin/azure-cyber-resilience-drill.git
cd azure-cyber-resilience-drill
python -m pip install -r requirements.txt
powershell -ExecutionPolicy Bypass -File .\start-warroom.ps1
```

**macOS or Linux** (open *Terminal*):

```bash
git clone https://github.com/stefpin/azure-cyber-resilience-drill.git
cd azure-cyber-resilience-drill
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -r requirements.txt
python warroom/server.py
# then open http://127.0.0.1:8099 in your browser
```

The war room opens in your browser in **Replay mode** (orange badge at the top right). Click the buttons **1** to **7** from left to right and watch a real drill play back. Full guide: [docs/05-replay-mode.md](docs/05-replay-mode.md).

---

## Build it in your own Azure subscription

About **90 minutes** of mostly waiting, and roughly **US$30 per day** while it runs (see [costs](docs/07-reset-teardown-costs.md)). You need an Azure subscription where you are **Owner**.

```powershell
az login
az account set --subscription "<your subscription name or ID>"
powershell -ExecutionPolicy Bypass -File .\infra\deploy-all.ps1
powershell -ExecutionPolicy Bypass -File .\start-warroom.ps1
```

Then in the war room: click the **gear** button (bottom right), click **Reset drill**, wait 5 minutes, click **Pre-check**, and look for **"GO: 8 of 8 checks passed"**. You're ready to run the drill.

The full beginner-friendly walk-through, with every window, menu and field explained, is in **[docs/03-setup.md](docs/03-setup.md)**.

---

## Documentation

Start at the top and work down. Each guide is written for beginners.

| Guide | What you'll learn |
|:--|:--|
| [01 · Concepts in plain language](docs/01-concepts.md) | Ransomware, backup vs replica, RPO and RTO, immutability, soft delete, multi-user authorization, clean room |
| [02 · Architecture](docs/02-architecture.md) | Every component, the 8 resource groups, who has which rights, and the production reference architecture |
| [03 · Setup, step by step](docs/03-setup.md) | Install the tools, deploy to Azure, first start, Pre-check, and how to check everything in the Azure portal |
| [04 · Run the drill (rundown)](docs/04-run-the-drill.md) | Before-the-show checklist, every button, what to say, how long each step takes, and failover |
| [05 · Replay mode](docs/05-replay-mode.md) | Try the drill without Azure, use it as a safety net, record your own replays |
| [06 · Troubleshooting](docs/06-troubleshooting.md) | Every known error and exactly how to fix it |
| [07 · Reset, costs and teardown](docs/07-reset-teardown-costs.md) | Run the drill again, what it costs, and how to delete everything |
| [08 · How it works](docs/08-how-it-works.md) | A guided tour of the code: war room, drill engine, demo app, scripts |

---

## What's in this repository

```text
azure-cyber-resilience-drill/
├── start-warroom.ps1         Start the war room on your computer (opens your browser)
├── requirements.txt          Python packages for your computer (flask, pymysql, certifi)
├── app/                      ESG Portal: the demo business app (Python Flask) that runs on Azure App Service
├── warroom/                  Cyber Recovery War Room: the control screen you present from
│   ├── server.py             Small local web server: buttons -> drill engine -> live console
│   ├── static/               The war room page and the drill report page
│   ├── recordings/golden/    Recordings of a real drill, played back by Replay mode
│   └── drills/               Finished drills (the drill report reads them)
├── scripts/
│   ├── demo.py               The drill engine: one command per war room button
│   └── vm-*.ps1              Scripts that run inside the Windows VM (seed files, ransomware, check)
├── infra/                    Setup scripts 00 to 12, deploy-all, redeploy-app, 99-teardown
├── diagrams/                 Architecture diagrams (draw.io source + PNG)
└── docs/                     Step-by-step guides and screenshots
```

---

## Before you use any of this in production

This is a **demo**. A few things are deliberately simplified so it's easy to build, show and delete. Each one is marked in the scripts and explained in [docs/02-architecture.md](docs/02-architecture.md#demo-shortcuts-and-what-to-do-in-production):

- The database password sits in the app settings **on purpose**: it's how the attacker gets in. In production, use Key Vault references or passwordless Microsoft Entra authentication.
- The database uses public access limited by firewall rules. In production, use private access.
- Vault immutability and the WORM archive stay **unlocked** so you can delete the demo. In production, **lock** them.
- The Resource Guard is in the same subscription. In production, put it in a separate subscription (or tenant) owned by the security team.
- The "stolen" attacker identity is a real service principal with Contributor rights on two demo resource groups. The teardown script deletes it.

---

## Disclaimer

- *Contoso Mining* is a **fictional company**. All data is **synthetic**. The "ransomware" only XOR-scrambles synthetic demo files inside the demo environment.
- This is a personal community project. It is **not an official Microsoft product** and comes with no warranty or support. Microsoft, Azure and related names are trademarks of the Microsoft group of companies.
- Azure prices and features change. Check the [Azure pricing calculator](https://azure.microsoft.com/pricing/calculator/) and the Azure documentation before you build.
- Use it only in a subscription you own, and delete it when you're done ([docs/07](docs/07-reset-teardown-costs.md)).

## License

[MIT](LICENSE): free to use, change and share. If it helps you protect a real business, that's the best possible outcome.
