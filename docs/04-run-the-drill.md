# 04 · Run the drill (the rundown)

This is your script for presenting the drill: what to prepare, which button to click, what happens behind the scenes, what you'll see, **what to say**, and how long each step takes.

You need a deployed environment ([03 · Setup](03-setup.md)). To practise without Azure, use [Replay mode](05-replay-mode.md): the buttons and the screens are the same.

---

## The drill at a glance

Real timings from a **live presentation** (drill 5), measured from the attack:

| Clock | Button | What happens | Typical duration |
|:--|:--|:--|:--|
| 0:00 | **1 · Attack** | Stolen identity reads the database password; data, server files and documents are encrypted | 1 to 2 min |
| 1:26 | **2 · Destroy the backups** | 11 attempts to destroy the backups, **11 blocked** | 3 to 5 min |
| 7:12 | **3 · Contain** | The stolen identity loses every right and its secret | under 1 min |
| 8:00 | **4 · Choose clean point** | You pick the moment 45 seconds before the attack | a few seconds |
| 8:49 | **5 · Start clean recovery** | Restores start into the isolated clean room | database ready after 4 to 6 min |
| 18:11 | **6 · Validate** | The restored copy is checked: clean | a few seconds |
| 19:06 | **7 · Switch over** | Users work on the clean copy: **back in business** | 1 to 2 min |
| (separate) | **Region failover** | The primary region "goes dark"; users move to the second region | about 2.5 min (+10 to 15 min to fail back) |

The gaps between steps (for example between 13:50, when the database was ready, and 18:11) are the presenter explaining. Without talking, the same drill takes about 13 to 14 minutes.

**Plan a 30-minute slot** for the main drill with explanations, plus 20 minutes if you also show the region failover.

---

## Before the show

### The day before

- [ ] The environment is deployed and **Pre-check** says **GO** (see [03 · Setup, Part 7](03-setup.md#part-7--first-start-reset-drill-and-pre-check)).
- [ ] You did at least one full rehearsal, then clicked **Reset drill**.
- [ ] You know where the **Replay mode** button is (your safety net if the venue network fails).

### 60 minutes before

1. Open **Windows PowerShell** and go to the repository folder:

   ```powershell
   cd C:\work\azure-cyber-resilience-drill
   ```

2. **Refresh your Azure sign-in** (sessions expire, and some organizations require fresh sign-ins):

   ```powershell
   az login
   az account set --subscription "<your subscription name or ID>"
   ```

3. Start the war room:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\start-warroom.ps1
   ```

4. Click the **gear (⚙)** → **Reset drill** → **OK**, if you rehearsed since the last reset. Wait until the console says `Reset complete`, then **wait 5 more minutes**.
5. Click **Pre-check**. You need **"GO: 8 of 8 checks passed"**, and ideally the info line *"Presenter sign-in to Microsoft Graph: OK"*.
6. Click **Open ESG Portal**: the demo app opens in a new tab. Check that the **Latest entry** time moves every 10 seconds.

### 10 minutes before

- [ ] Laptop **plugged in**, sleep and screen saver **off**, notifications **off** (Windows: **Settings** → **System** → **Notifications** → turn on **Do not disturb**).
- [ ] Two browser tabs only: **war room** (`http://127.0.0.1:8099`) and **ESG Portal**.
- [ ] War room in full screen (**F11**). Browser zoom 100% (**Ctrl+0**).
- [ ] Click the **gear** again to hide the presenter tools.

---

## The drill, button by button

### Opening: the calm before the storm

![War room, ready](images/warroom-01-ready-precheck-go.png)

**What you see:** all business services green, no attack, clocks at zero.

**What to say:**
> "This is Contoso Mining's ESG and compliance portal, running on Azure. Every 10 seconds, a new compliance record is saved, so we can measure data loss to the second. On the left are the business services; on the right, the recovery path we'll follow. Everything you'll see is real: real Azure resources, real backups, a real attack on synthetic data."

Optionally switch to the **ESG Portal** tab to show the healthy app, then come back.

---

### 1 · Attack

**Click:** **1 · Attack** (red).

**Behind the scenes:**

1. The attacker, using the stolen IT-operations identity in its own Azure CLI profile, reads the web app's settings and finds the database password.
2. The **Time since attack** clock starts, the 72-hour **UU PDP report due** countdown starts, and the **Ransom** tile shows the demand.
3. Every compliance record in the database is encrypted, and a ransom-note table is created.
4. Ransomware runs on the Windows server (through Azure *Run Command*, with the stolen identity): it encrypts the files in `C:\EvidenceData` and the 36 evidence documents in Blob storage (from inside the network, through the private endpoint), and leaves `README-RESTORE-FILES.txt` notes.

**Duration:** 1 to 2 minutes (the server step takes the longest).

**What you see:**

![After the attack](images/warroom-02-attack.png)

Switch to the **ESG Portal** tab and refresh (**F5**):

![ESG Portal under attack](images/portal-02-attacked.png)

A red **ATTACK DETECTED** banner, records **LOCKED** with scrambled text, and evidence files marked **ENCRYPTED**. Notice the **Singapore DR replica** tile in the war room is red too.

**What to say:**
> "It's 3 a.m. on a Sunday. An attacker has stolen the credentials of an IT automation account; this happens through phishing, a leaked script or a compromised laptop. With those rights, they find the database password in the app's configuration, encrypt every record, and run ransomware on the file server. The business is now running on garbage.
>
> And look at the disaster-recovery replica in Singapore: it's red too. Replication copied the attack within seconds. **A replica is not a backup.**"

---

### 2 · Destroy the backups

**Click:** **2 · Destroy the backups** (red).

**Behind the scenes:** with the same stolen identity, the attacker launches 11 attempts at once to make recovery impossible. Vault changes are checked by multi-user authorization, so some lines first say *"request held, waiting for approval by the Resource Guard owner…"* before they're rejected.

**Duration:** 3 to 5 minutes.

**What you see:** red **Trying:** lines, then green **BLOCKED:** lines with the reason, and finally **"11 of 11 destructive actions blocked. The backups survive."** The left panel shows **11 of 11 attempts to destroy the backups were blocked**.

![All 11 attempts blocked](images/warroom-03-backups-attacked-all-blocked.png)

| Attempt | Blocked by |
|:--|:--|
| Stop VM backups and delete every recovery point | Multi-user authorization (Resource Guard) |
| Delete the Recovery Services vault | A vault that still protects data can't be deleted |
| Switch off soft delete on the vault | Soft delete is always on |
| Switch off vault immutability | Multi-user authorization |
| Cut backup retention from 14 days to 7 | Multi-user authorization |
| Remove multi-user authorization from the vault | Multi-user authorization |
| Delete the Resource Guard | No rights on the security team's resources |
| Delete the instant-restore snapshots | No rights on that resource group |
| Remove the WORM policy from the report archive | No rights on the archive's settings |
| Delete archived compliance reports | Immutable storage (WORM) |
| Overwrite archived reports with encrypted data | Immutable storage (WORM) |

**What to say** (while the lines come in):
> "Real ransomware gangs don't start by encrypting. They start by destroying your backups, because then you have to pay. So let's give our attacker every chance. These are real Azure API calls, made with the stolen identity, which has Contributor rights on production **and** on the backup vault.
>
> Each one is blocked by a different layer. Immutability: backups can't be deleted early. Soft delete that can't be switched off. Multi-user authorization: dangerous changes need a second person from the security team. And least privilege: the attacker simply has no rights on the security team's resources. **Eleven of eleven blocked. The backups survive.**"

---

### 3 · Contain

**Click:** **3 · Contain**.

**Behind the scenes:** with **your** identity, the war room removes every role assignment of the stolen identity and deletes its secrets in Microsoft Entra ID.

**Duration:** 20 to 40 seconds.

**What you see:** `Stolen identity sp-crdemo-itops: 4 role assignments revoked, 1 secret(s) deleted`. Stage **3 Contain** turns green.

![Contained](images/warroom-04-contained.png)

**What to say:**
> "Before we restore anything, we change the locks. The stolen identity loses all its rights and its password is deleted, so the attacker can't come back and attack what we restore."

> [!NOTE]
> If the console says the secret was **not** deleted because *Microsoft Graph asked the presenter to sign in again*, the drill continues safely: the identity already has **no rights left**. After the show, run `az login` and **Reset drill**. Details: [06 · Troubleshooting](06-troubleshooting.md#microsoft-graph-asks-you-to-sign-in-again-tokencreatedwithoutdatedpolicies).

---

### 4 · Choose clean point

**Click:** **4 · Choose clean point** (gold).

**What you see:** a window with three restore points:

![Choose the point to recover to](images/warroom-05-choose-clean-point.png)

| Card | Meaning |
|:--|:--|
| **Last clean point** | 45 seconds before the encryption started |
| **During the attack** | Records were already being encrypted |
| **Latest** | Fully encrypted |

**Do this for effect:** click **Latest** first. A red message appears: *"That copy already contains encrypted records. Choose an earlier, clean point."* Then click **Last clean point**. A green message confirms the time, the window closes, and **5 · Start clean recovery** becomes clickable.

**What to say:**
> "Here's the trap many companies fall into: restoring the newest backup restores the encryption. Thanks to point-in-time restore, we can rewind the database to **any second**. We choose 45 seconds before the attack."

---

### 5 · Start clean recovery

**Click:** **5 · Start clean recovery**.

**Behind the scenes:**

1. **Database:** a point-in-time restore creates a new server `crdemo-mysql-clean-HHMMSS` in the **isolated clean room** (`rg-crdemo-cleanroom`), at the second you chose.
2. **Windows server:** the newest VM backup taken **before** the attack is restored as `vm-gw01-clean` into the clean-room network. It runs in the background and isn't needed for the switch-over. From a recent backup (still available as an instant-restore snapshot) it usually takes only a few minutes: 2 min 13 s in a rehearsal.
3. **Evidence documents:** the latest immutable copy of every document is copied back from the WORM archive, and the encrypted files and ransom notes are removed (within seconds).
4. The console then reports the database restore every 20 seconds: `Provisioning (2 min 9 s)` ... until `Ready`.

**Duration:** the database is usually **ready after 4 to 6 minutes**.

**What you see:**

![Restoring in the clean room](images/warroom-06-restoring-in-clean-room.png)

**What to say** (you have a few minutes, so use them):
> "We never restore into the environment the attacker touched. Everything lands in an isolated clean room: no connection to production, nothing can connect in, and it can't reach the internet. The database comes back to the exact second we chose, the server from last night's clean backup, and the documents from the immutable archive the attacker couldn't touch.
>
> While this runs, think about your own business: how long would this take today? Days? Weeks? And would you even know which backup is clean?"

> [!TIP]
> If the console says *"Waiting for the next transaction-log backup to cover the chosen point…"*, that's normal when the attack was only a few minutes ago: the database service saves its log every few minutes. The war room retries automatically.

---

### 6 · Validate

**Wait** until the console says `Clean-room database crdemo-mysql-clean-... is ready`, then **click:** **6 · Validate**.

**Behind the scenes:** the war room inspects the restored database: number of records, encrypted records, ransom note, and the time of the newest record. Data lost = attack time − newest clean record.

**Duration:** a few seconds.

**What you see:** `1,368 records, 0 encrypted, ransom note present: no` and `Last record before the attack: 14:28:57 WIB · data lost: 0 min 46 s`. The **Data lost (RPO)** clock shows **46 s**.

![Validated](images/warroom-07-validated.png)

**What to say:**
> "Never trust a restore blindly. We check it: zero encrypted records, no ransom note, and the last record was saved 46 seconds before the attack. That's our data loss: **46 seconds**."

---

### 7 · Switch over

**Click:** **7 · Switch over** (gold).

**Behind the scenes:** the ESG Portal is pointed at the clean database (an app setting change, so the app restarts). The war room waits until the app answers from the clean copy, then stops the clock.

**Duration:** 1 to 2 minutes.

**What you see:** `Back in business at 14:48:49 WIB: 1,369 verified records, files intact`. The **Time since attack** tile turns green and stops (here **19:06**).

![Back in business](images/warroom-08-back-in-business.png)

Switch to the **ESG Portal** tab and refresh: no red banner, the database label says **Clean restore - (time) WIB**, and new records arrive every 10 seconds again.

![ESG Portal on the clean copy](images/portal-03-recovered-clean-copy.png)

**What to say:**
> "Back in business. **19 minutes** from the attack to users working on verified clean data, **46 seconds** of data lost, **zero** ransom paid, and the backups were never at risk. This isn't a slide. You just watched it happen, live, on Azure."

Stage **7 Harden** reminds everyone of the last step in real life: fix the weakness the attacker used (here: a password stored in app settings → use Key Vault or passwordless authentication).

---

## After the main drill (optional extras)

### Drill report

**Click:** **Drill report**. A one-page report opens in a new tab with the measured times, the blocked attempts and the protections. Print it or save it as PDF (**Ctrl+P** → **Destination: Save as PDF** → **Save**): useful evidence for auditors and management.

![Drill report](images/drill-report.png)

### VM check

**Click:** **VM check**. It counts the files on a Windows server through Run Command (takes about a minute):

- **Before step 5** it checks the **original** server. After the attack: `vm-gw01: 94 files, 93 encrypted, ransom note: yes`.
- **From step 5 on** it checks the **restored** server `vm-gw01-clean` (once its restore has finished; see *VM restore job*): `vm-gw01-clean: 93 files, 0 encrypted, ransom note: no`.

### VM restore job

**Click:** the **gear** → **VM restore job**. Shows the restore status of the Windows server, for example `Gateway server restore: InProgress`, and later `Gateway server restore: Completed after 2 min 13 s`.

### Region failover

Show this **as a separate segment**, ideally **before** the ransomware drill or **after** a **Reset drill**, so the replica holds clean data.

**Click:** **Region failover** → confirm with **OK**.

**Behind the scenes:** the primary web app is stopped (simulated region outage), the replica in the second region is promoted to a read-write server, and Front Door's health probe moves users there. The war room stops the clock when a **new record has been saved in the second region**.

**Duration:** about **2.5 minutes** (2 min 25 s in our rehearsal).

![Region failover](images/warroom-09-region-failover.png)

**What to say:**
> "Different disaster: the whole Jakarta region goes dark. Front Door notices within seconds and sends users to Singapore, and the replica becomes the new primary. Users are back in two and a half minutes, with no change for them: same address."

**Afterwards, always fail back:** **gear** → **Fail back** → **OK**. The primary web app starts again and a **fresh replica** is built in the second region (10 to 15 minutes). Then click **Reset drill**, wait 5 minutes, and run **Pre-check**.

---

## After the show

1. Click the **gear** → **Reset drill** → **OK**. This deletes the restored database and VM (they cost money while they exist), restores the baseline and re-arms the attacker. The finished drill is kept for the **Drill report**.
2. Not presenting again soon? Delete everything: [07 · Reset, costs and teardown](07-reset-teardown-costs.md).

---

## If something goes wrong on stage

| Situation | What to do |
|:--|:--|
| The venue network is down or very slow | Click the **gear** → **Replay mode**. The badge turns orange (**REPLAY**) and every button plays back a real recorded drill. Say: *"Let me show you the recording of this morning's run."* |
| A step prints a yellow warning | Read it calmly; most steps can simply be clicked again. See [06 · Troubleshooting](06-troubleshooting.md) |
| The page looks frozen | Press **F5**. The console history and the clocks come back (the server keeps the state) |
| The war room tab was closed | Open `http://127.0.0.1:8099` again |
| The database restore takes longer than 6 minutes | Keep talking about the clean room and validation; it continues on its own |

---

## One-page quick reference

| # | Button | Wait for | Say in one line |
|:-:|:--|:--|:--|
| 1 | **Attack** | `Attack complete` | "A stolen identity, a password in the config, and the business runs on garbage." |
| 2 | **Destroy the backups** | `11 of 11 destructive actions blocked` | "They go for the backups first. Every layer holds." |
| 3 | **Contain** | `role assignments revoked` | "Change the locks before you restore." |
| 4 | **Choose clean point** | Click *Latest* (refused), then *Last clean point* | "Rewind to the second before the attack." |
| 5 | **Start clean recovery** | `is ready` (4 to 6 min) | "Restore into an isolated clean room, never into the crime scene." |
| 6 | **Validate** | `data lost: 0 min 46 s` | "Check before you trust." |
| 7 | **Switch over** | `Back in business` | "19 minutes, 46 seconds of data, zero ransom." |

Next: [05 · Replay mode](05-replay-mode.md)
