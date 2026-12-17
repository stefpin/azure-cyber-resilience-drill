# 01 · Cyber resilience in plain language

This page explains every idea you'll meet in the drill, with everyday comparisons. No technical background needed. If you already know these terms, skip to [02 · Architecture](02-architecture.md).

---

## What is ransomware?

**Ransomware** is a type of attack where criminals get into a company's computers, **scramble (encrypt) the data** so nobody can read it, and then **demand money (a ransom)** to unscramble it.

*Everyday comparison:* a burglar breaks in, puts all your files into a safe, changes the combination, and leaves a note: "Pay us and we'll tell you the code."

Modern ransomware gangs are smart. **Before** they scramble anything, they try to **destroy your backups**. If the backups are gone, you have no choice but to pay. That's why the second button in the drill is called **"Destroy the backups"**: it shows what happens when the attacker tries exactly that.

---

## Backup versus replica: why you need both

People often think "we copy our database to another region, so we're safe". The drill proves that's not enough.

| | **Replica** (a live copy) | **Backup** (a saved copy) |
|:--|:--|:--|
| What it is | A second copy that's updated **within seconds** of every change | A copy saved **at a moment in time**, and kept for days or weeks |
| Everyday comparison | A mirror: it shows whatever stands in front of it, including the burglar | A photo album: yesterday's photo doesn't change when something bad happens today |
| Protects you from | A region or datacenter going down (fire, flood, power cut) | Deleted, corrupted or **encrypted** data (ransomware, mistakes) |
| In the drill | The **Singapore DR replica** turns **red** seconds after the attack: it copied the encryption | The database, file server and documents are recovered **from backups**, clean |

> **Key message:** replicas give you speed when a region fails. Backups give you a clean past when data is attacked. A resilient business needs both, and this drill shows both.

---

## RPO and RTO: the two numbers that matter

These are the two big clocks at the top of the war room.

### RPO: Recovery Point Objective ("how much data did we lose?")

The **RPO** is the amount of work you lose, measured in time. If the clean copy is from 10:00 and the attack hit at 10:30, you lost 30 minutes of work: the RPO is 30 minutes.

*Everyday comparison:* you're writing a long document and the computer crashes. If the last save was 5 minutes ago, you lost 5 minutes of typing.

In the drill the database is restored to **any second you choose** (point-in-time restore), so the RPO is typically **45 to 49 seconds**: the time between the last clean moment and the start of the attack.

### RTO: Recovery Time Objective ("how long were we down?")

The **RTO** is how long it takes until people can work again.

*Everyday comparison:* your car breaks down. The RTO is the time until you're driving again, whether with your repaired car or a rental.

In the drill the clock runs from the attacker's first move until users work on **verified clean data**: **13 min 25 s** in the fastest drill, and **19 minutes** during a live presentation with explanations between the steps.

---

## The protections, one by one

### Immutable backups ("can't be changed")

**Immutable** means *unchangeable*. Once a backup is written into an immutable vault, nobody (not the attacker, not even an administrator) can delete it or shorten how long it's kept, until it expires.

*Everyday comparison:* a document locked in a time-lock safe. Even the bank manager can't open it before the timer runs out.

### Soft delete, always on ("a recycle bin you can't empty")

If someone deletes a backup, **soft delete** keeps it for 14 more days so it can be brought back. "**Always on**" means this protection itself can't be switched off.

*Everyday comparison:* a recycle bin that keeps everything for 14 days, and whose "Empty" button has been removed.

### Multi-user authorization and the Resource Guard ("two keys to open")

Some actions are dangerous: deleting backups, reducing how long backups are kept, switching off protections. With **multi-user authorization (MUA)**, these actions need approval from a **second person**, normally the **security team**, who owns a separate object called a **Resource Guard**.

*Everyday comparison:* a bank vault that needs two keys, held by two different people. A thief who steals one key still can't open it.

In the drill, the attacker's identity has strong rights on the backup vault, but **no rights on the Resource Guard**, so every dangerous backup change is blocked.

### WORM storage ("write once, read many")

**WORM** means *Write Once, Read Many*. Files can be added and read, but for a set period (7 days in the demo) they **can't be deleted or overwritten**. The demo keeps archived compliance reports and evidence documents this way.

*Everyday comparison:* writing with a permanent marker in a notebook with glued pages. You can always add new pages and read old ones, but you can't tear any out.

### Least privilege ("only the keys you need")

Every identity gets **only the rights it needs**, and no more. The IT-operations identity that the attacker steals can manage production and the backup vault, but it has **no rights** on the security team's Resource Guard, the instant-restore snapshots, the archive's settings, the clean room or the standby web app. So stealing it doesn't give the attacker everything.

### Point-in-time restore ("rewind to any second")

The database service keeps continuous transaction-log backups, so you can **restore it to any second** in the last 7 days. That's how you choose the moment *just before* the attack.

*Everyday comparison:* a video recording you can rewind to the exact frame before something went wrong.

### The clean room ("quarantine before you trust it")

You must never restore straight back into an environment the attacker may still control. The **clean room** is an **isolated network**: nothing can connect in, it can't reach the internet, and it's not connected to production. Restored systems land there first, get checked (validated), and only then are users switched over.

*Everyday comparison:* a hospital isolation ward. Patients are examined there before they join everyone else.

### Containment ("change the locks")

Before recovering, you **contain** the attack: remove every right of the stolen identity and delete its passwords (secrets), so the attacker can't come back and attack the restored systems.

*Everyday comparison:* after a burglary you change the locks before you put new furniture in.

### Validation ("check before you trust")

A restored copy is **checked before anyone uses it**: how many records, are any still encrypted, is there a ransom note, when was the last good record? Only a validated copy is promoted.

### Region failover ("move to the other building")

A **region** is a group of Azure datacenters in one area (for example Jakarta, or Singapore). If a whole region has an outage, **failover** moves the business to another region. In the demo, **Azure Front Door** (one web address for users) automatically sends users to the standby region, and the read replica there is promoted to accept new data.

---

## The seven steps of cyber recovery

The war room shows a **recovery path** with seven stages. They follow common incident-response practice:

| Stage | Plain meaning | War room button |
|:--|:--|:--|
| 1 Protect | The protections are in place **before** anything happens | (already done by the setup) |
| 2 Detect | The attack is noticed | **1 · Attack** and **2 · Destroy the backups** |
| 3 Contain | Lock the attacker out | **3 · Contain** |
| 4 Assess | Decide what to restore, and to which moment | **4 · Choose clean point** |
| 5 Restore | Restore into the isolated clean room | **5 · Start clean recovery** |
| 6 Validate | Check the restored copy is clean | **6 · Validate** |
| 7 Harden | Switch users over, then fix the weakness that let the attacker in | **7 · Switch over** |

---

## Mini glossary

| Term | Meaning |
|:--|:--|
| **Azure subscription** | Your "account" in Azure where resources are created and billed |
| **Resource group** | A folder in Azure that holds related resources. The demo uses 8 of them, named `rg-crdemo-...` |
| **Region** | A geographic area with Azure datacenters (e.g. *Indonesia Central*, *Southeast Asia*) |
| **Availability zone** | A separate datacenter inside a region, with its own power and cooling. "Zone-redundant" = spread across zones |
| **Microsoft Entra ID** | Microsoft's identity service (formerly Azure Active Directory): users, apps and their sign-ins |
| **Service principal** | An identity for an app or automation (not a person). The "stolen identity" in the drill is one |
| **Role assignment** | A permission: *who* gets *which role* on *what* (e.g. Contributor on a resource group) |
| **Contributor** | A powerful built-in role: can create, change and delete resources, but can't grant rights to others |
| **Recovery Services vault** | The Azure Backup "safe" that stores backups of virtual machines |
| **Recovery point** | One saved backup copy at a certain time |
| **Private endpoint** | A private network address for an Azure service, so it's not reachable from the internet |
| **App Service** | Azure's service for running web applications |
| **Azure Front Door** | A global entry point that sends users to the healthy copy of a web app |
| **Azure CLI (`az`)** | A command-line tool to control Azure by typing commands |
| **PowerShell** | The command window built into Windows, used to run the setup scripts |
| **War room** | The control screen of this demo, running on your own computer |
| **UU PDP** | Indonesia's Personal Data Protection Law. Like the EU's GDPR, it expects a breach notification within 72 hours; the war room shows that countdown |

Next: [02 · Architecture](02-architecture.md)
