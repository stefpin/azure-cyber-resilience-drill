# 02 · Architecture

This page shows **what gets built**, **why each piece is there**, and **who is allowed to do what**. New to the terms? Read [01 · Concepts](01-concepts.md) first.

---

## The demo environment (what the scripts build)

![Architecture of the demo environment](../diagrams/demo-environment.png)

*Source file: [diagrams/demo-environment.drawio](../diagrams/demo-environment.drawio), editable in draw.io ([how to edit](#how-to-open-and-edit-the-diagrams)).*

### How to read the diagram

- **Left (outside Azure):** the **ESG Portal users**, the **presenter laptop** (where the war room runs, signed in with *your* identity) and the **attacker**, who holds the stolen IT-operations identity.
- **Top (global):** **Azure Front Door**, the single web address users go to. It checks both regions every 15 seconds and sends users to Jakarta first, then Singapore.
- **Middle (Indonesia Central, Jakarta, primary):** production, the backup and recovery area (security team only), and the **isolated clean room** where restores land during a drill.
- **Right (Southeast Asia, Singapore, disaster recovery):** the warm-standby web app, the database read replica's network, and the region-outage scenario.
- **Numbered circles 1 to 7** match the seven war room buttons.

---

## The 8 resource groups

Splitting resources into groups lets you give each team (and the attacker) different rights, exactly like a real organization. All names start with `rg-crdemo-` (the prefix `crdemo` is set in `infra/00-config.ps1`). `<suffix>` is a random 5-character code created at first setup, because some Azure names must be unique worldwide.

| Resource group | Region | What's inside | Who manages it in real life |
|:--|:--|:--|:--|
| `rg-crdemo-prod` | Indonesia Central | ESG Portal web app (`crdemo-portal-idc-<suffix>`) on App Service plan P1v3 × 3 (zone-redundant); MySQL flexible server `crdemo-mysql-idc-<suffix>`; its read replica `crdemo-mysql-sea-<suffix>` (the replica physically runs in Southeast Asia); evidence-document storage `crdemofiles<suffix>`; Windows VM `vm-gw01`; production network `vnet-crdemo-idc`; private endpoints; private DNS zone | IT operations |
| `rg-crdemo-dr` | Southeast Asia | Warm-standby web app `crdemo-portal-sea-<suffix>` on a B1 plan; network `vnet-crdemo-sea` | IT operations |
| `rg-crdemo-backup` | Indonesia Central | Recovery Services vault `rsv-crdemo-idc` and its backup policy `pol-crdemo-vm-daily` | Backup team |
| `rg-crdemo-irp1` | Indonesia Central | Instant-restore snapshots of the VM (created automatically by Azure Backup) | Backup team |
| `rg-crdemo-guard` | Indonesia Central | Resource Guard `rguard-crdemo-idc` (the "second key") | **Security team** |
| `rg-crdemo-archive` | Indonesia Central | Immutable report archive `crdemoarch<suffix>` and its private endpoint | Compliance / security |
| `rg-crdemo-cleanroom` | Indonesia Central | Isolated network `vnet-crdemo-cleanroom`, its locked-down network security group, restore staging storage `crdemostg<suffix>`. During a drill the restored database and VM appear here | Security / recovery team |
| `rg-crdemo-edge` | Global | Azure Front Door profile `afd-crdemo-<suffix>` | Network team |

---

## Every component and why it's there

| Component | Settings in the demo | Its job in a ransomware attack |
|:--|:--|:--|
| **Azure Front Door Standard** | Health probe `GET /healthz` every 15 s; Jakarta = priority 1, Singapore = priority 2 | Users keep the same address while the back end moves |
| **App Service (primary)** | Linux, Python 3.12, P1v3, 3 instances across availability zones, managed identity, VNet integration | Runs the business app; survives a datacenter failure |
| **App Service (standby)** | Linux, B1, in the second region, read-only until a failover | Ready to take users if the primary region fails |
| **MySQL flexible server** | General Purpose D2ds_v4, MySQL 8.0, 7-day backups | **Point-in-time restore to any second**: keeps data loss under a minute |
| **MySQL read replica** | In the second region, asynchronous | Fast region failover (but it copies the attack too) |
| **Evidence storage** | StorageV2 + hierarchical namespace (ADLS Gen2), ZRS, **public network access disabled**, **shared keys disabled**, private endpoint | Documents reachable only by Entra identities over the private network |
| **Report archive** | Blob storage, ZRS, container `report-archive` with a **7-day time-based retention (WORM)** policy | Archived reports and evidence copies can't be deleted or changed |
| **Windows VM `vm-gw01`** | Windows Server 2022, D2s_v5, no public IP, managed through *Run Command* | The "gateway and evidence server"; holds synthetic files in `C:\EvidenceData` |
| **Recovery Services vault** | **Zone-redundant**, **immutability enabled**, **soft delete always on (14 days)** | Keeps VM backups safe from deletion and tampering |
| **Backup policy** | Daily at 21:00 (your time zone), kept 14 days; instant-restore snapshots kept 2 days | A clean copy of the VM from before the attack |
| **Resource Guard** | Linked to the vault (multi-user authorization) | Destructive vault changes need the security team's approval |
| **Clean-room network** | No peering; inbound denied; outbound to the internet denied (only Azure platform endpoints allowed) | Restored systems can't be reached or re-infected while they're checked |
| **Private endpoints + private DNS** | `privatelink.blob.core.windows.net`, linked to both regional networks (which are peered) | Both web apps reach storage privately |
| **Attacker identity `sp-crdemo-itops`** | Microsoft Entra service principal, 30-day secret | Plays the "stolen IT-operations automation account" |

---

## Who can do what (the rights boundaries)

This table is the heart of the demo: **the attacker is powerful, but not all-powerful.**

| Identity | Rights | Where |
|:--|:--|:--|
| **You (the presenter)** | Owner (your own role on the subscription) + Storage Blob Data Owner | Whole subscription; the two storage accounts |
| **Attacker: `sp-crdemo-itops`** | **Contributor** | `rg-crdemo-prod` and `rg-crdemo-backup` |
| | **Storage Blob Data Contributor** | Evidence storage and report archive (data only) |
| | **Nothing** | Resource Guard, instant-restore snapshots, archive management settings, clean room, standby web app (`rg-crdemo-dr`), Front Door |
| **ESG Portal web apps** (managed identities) | Storage Blob Data Contributor | Evidence storage and report archive |

> **Note:** the Singapore read replica is created in `rg-crdemo-prod`, so the attacker's Contributor role reaches it too. They could even delete it. One more reason why a replica is not a backup.

What that means during the attack:

- The attacker **can** read the web app's settings (Contributor can), find the database password and encrypt the data. That's the realistic "way in".
- The attacker **can** encrypt documents in the evidence storage (they have data rights on it).
- The attacker **can't** destroy the backups: vault changes need the Resource Guard's approval, the vault can't be deleted while it protects data, soft delete can't be switched off, and archived files are WORM-protected.
- The attacker **can't** touch the clean room, so restored systems are safe.

---

## Data flows

### Normal day

1. Users open the Front Door address, which serves the ESG Portal from **Jakarta**.
2. The portal's background **writer** adds one compliance record **every 10 seconds**. This makes data loss measurable to the second.
3. The database keeps continuous backups (point-in-time restore, 7 days) and replicates every change to the **Singapore read replica** within seconds.
4. Every night at **21:00**, Azure Backup takes a backup of the VM into the vault (with an instant-restore snapshot kept 2 days).
5. Evidence documents and generated reports are copied into the **WORM archive**.

### During the drill's recovery

1. **Database:** a point-in-time restore creates a new server `crdemo-mysql-clean-HHMMSS` in the **clean room**, at the second you chose.
2. **VM:** the newest backup **taken before the attack** is restored as `vm-gw01-clean` into the clean-room network (disks go through the staging storage account).
3. **Documents:** the latest archived (immutable) version of every document is copied back, and the encrypted files and ransom notes are removed.
4. **Validation**, then the web app is switched to the clean database.

> **Be precise about RPO:** the "46 seconds of data lost" is for the **business database**, thanks to point-in-time restore. The VM comes back from its **last nightly backup** (with a daily policy, up to 24 hours old). The documents come back from the **latest archived copy**. Real recovery plans set a different RPO per system, and this demo shows that too.

### Region outage (the "Region failover" button)

1. The Jakarta web app is stopped (simulated outage).
2. The Singapore replica is **promoted** to a read-write server.
3. Front Door's health probe notices Jakarta is down and sends users to **Singapore**.
4. The war room waits until a **new record is written in Singapore**, then stops the clock (2 min 25 s in our rehearsal).
5. **Fail back** (presenter tools) later restarts Jakarta and builds a fresh Singapore replica.

---

## Demo shortcuts and what to do in production

These shortcuts keep the demo simple to build, show and delete. **Don't copy them into production.**

| Demo shortcut | Why it's in the demo | What to do in production |
|:--|:--|:--|
| Database password stored as an app setting | It's the attacker's way in, on purpose | **Key Vault references**, or **passwordless Microsoft Entra authentication** with managed identities |
| MySQL public access with firewall rules (your IP + "Allow Azure services") | Easy to build and inspect | **Private access** (VNet integration) or private endpoints only |
| Vault immutability and WORM policy **unlocked** | So you can delete the demo | **Lock** them (irreversible: that's the point) |
| Resource Guard in the same subscription | One subscription is easier for a demo | Put it in a **separate subscription or tenant** owned by the security team, and use PIM for approvals |
| Attacker identity with Contributor on two resource groups | To make the attack realistic | Least privilege, **Privileged Identity Management (PIM)**, Conditional Access for workload identities, short-lived credentials or federated credentials |
| Daily VM backups | Low cost | Choose a frequency that meets the RPO of each system (Enhanced policy allows several backups per day) |
| Single subscription and admin team | Simplicity | A separate **cyber-recovery boundary**: different subscriptions, admins and keys for the backup and recovery estate |
| `/api/admin/*` endpoints protected by a shared demo key | The drill needs to drive the demo app | Not needed in a real app: remove them |
| Synthetic "ransomware" (XOR of demo files) | Safe to run | Never run real malware. Use tabletop exercises and drills like this one |

---

## The production reference architecture

The demo focuses on one application. A real organization protects far more: on-premises systems, identities, Microsoft 365, and it needs detection and orchestration. This reference architecture shows how the same ideas scale up:

![Production reference architecture for cyber resilience on Azure](../diagrams/reference-architecture.png)

*Source file: [diagrams/reference-architecture.drawio](../diagrams/reference-architecture.drawio).*

What it adds compared with the demo:

- **Prevent and detect:** Microsoft Defender (endpoints, identities, cloud workloads), Microsoft Sentinel (SIEM and SOAR), Microsoft Entra ID with MFA, Conditional Access and PIM.
- **On-premises protection:** backup agents (MABS / MARS) into an immutable vault, and Azure Site Recovery to replicate on-premises servers into Azure (a "cloud DRC" whose VMs are created only during a drill or a real failover).
- **Zone and region resilience:** workloads spread across availability zones, plus a warm standby region with Site Recovery and geo-replicated databases.
- **A cyber-recovery boundary:** a primary immutable vault with a Resource Guard and customer-managed keys, an **isolated clean room built from code (IaC)**, a "recovery production" area for validated systems, and a **secondary immutable vault in its own subscription**.
- **Identity and Microsoft 365 recovery:** Entra backup and recovery, break-glass accounts, Active Directory backups, Microsoft 365 Backup.
- **Orchestrate, govern, prove:** Resiliency in Azure, recovery plans and runbooks, Azure Policy, alerts routed outside the production scope, infrastructure as code, and **quarterly drills with evidence**, which is exactly what this repository helps you practise.

---

## How to open and edit the diagrams

1. Install **draw.io Desktop** (free). In PowerShell: `winget install --id JGraph.Draw -e`, or download it from <https://www.drawio.com/>.
2. Open `diagrams\demo-environment.drawio` (double-click it, or in draw.io: **File** → **Open from** → **Device...**).
3. The Azure icons come from draw.io's built-in **Azure** shape library (left panel; if you don't see it, click **+ More Shapes** at the bottom left and tick **Azure**).
4. To export a new picture: **File** → **Export as** → **PNG...**, tick **Include a copy of my diagram** if you like, choose a zoom of 200%, and click **Export**.

You can also edit the files in a browser at <https://app.diagrams.net/> (**Open Existing Diagram** → choose the file).

Next: [03 · Setup, step by step](03-setup.md)
