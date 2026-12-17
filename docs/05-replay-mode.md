# 05 · Replay mode: the drill without Azure

**Replay mode** plays back the recording of a **real drill**, step by step, in the real war room. Use it to:

- **Try the drill in 2 minutes** without an Azure subscription.
- **Practise** your presentation anywhere (on a plane, in a hotel).
- **Save the day** when the venue's network fails during a live presentation.

---

## Start it (no Azure needed)

You need **Python 3.10 or newer** and **Git**. Installing them is explained in [03 · Setup, Part 1](03-setup.md#part-1--install-the-tools).

### On Windows

Open **Windows PowerShell** (Start → type `PowerShell` → click **Windows PowerShell**) and run these lines one at a time:

```powershell
cd $HOME\Documents
git clone https://github.com/stefpin/azure-cyber-resilience-drill.git
cd azure-cyber-resilience-drill
python -m pip install -r requirements.txt
powershell -ExecutionPolicy Bypass -File .\start-warroom.ps1
```

PowerShell prints `No demo environment found (.secrets\env.json is missing): the war room starts in REPLAY mode.` and your browser opens **http://127.0.0.1:8099**.

### On macOS or Linux

Open **Terminal** and run:

```bash
cd ~
git clone https://github.com/stefpin/azure-cyber-resilience-drill.git
cd azure-cyber-resilience-drill
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python warroom/server.py
```

Then open **http://127.0.0.1:8099** in your browser. (To stop the server later, go back to Terminal and press **Ctrl+C**.) The two `.venv` lines create a private Python environment for this project, which modern macOS and Linux versions require. Next time, run `source .venv/bin/activate` before `python warroom/server.py`.

---

## Use it

1. Look at the badge at the top right: it says **REPLAY** (orange). The console says *"No Azure environment deployed: Replay mode is on. Click the buttons 1 to 7 to replay a real drill."*
2. Click the buttons **from left to right**, waiting until each step has finished printing:

| Button | What the replay shows |
|:--|:--|
| **1 · Attack** | The stolen identity, the encryption of the database, server files and documents; the clocks start |
| **2 · Destroy the backups** | The 11 attempts and the 11 **BLOCKED** lines |
| **3 · Contain** | The stolen identity's rights and secret removed |
| **4 · Choose clean point** | The same choice window as a live drill. Try **Latest** (refused), then **Last clean point** |
| **5 · Start clean recovery** | The restores into the clean room, then the database provisioning until *Ready* |
| **6 · Validate** | The checks of the restored copy and the **Data lost (RPO)** clock: **46 s** |
| **7 · Switch over** | Back in business: the clock stops |
| **Drill report** | The report of the recorded drill: 11 of 11 blocked, 46 s data loss, 19 min 06 s back in business |
| **VM check** / **Region failover** | Their recordings too |

**How long does it take?** The replay keeps the order and rhythm of the real drill but shortens the long waits (each line waits at most 4 seconds), so the whole drill plays in about **2 to 3 minutes**.

**What's different from a live drill?**

- The **Time since attack** clock measures **your replay** (from your click on *Attack* to your click on *Switch over*), so it'll be much shorter than the real 19 minutes. The **Drill report** shows the real recorded numbers.
- The service tiles on the left are simulated from the story instead of being read from Azure.
- **Open ESG Portal**, **Singapore replica**, **Backup now**, **Fail back** and **Venue IP** need a real environment. In Replay mode they print a short message instead.

---

## Use it as a safety net during a live presentation

If the network at the venue fails in the middle of a live drill:

1. Click the **gear (⚙)** (bottom right) to show the presenter tools.
2. Click **Replay mode**. The badge turns orange: **REPLAY**.
3. Continue with the next button, or start again from **1 · Attack**. Every button now plays back the recording.
4. Say: *"Let me show you the recording of the rehearsal run, so we stay on time."*

To go back to live drills, click **Replay mode** again: the badge turns green (**LIVE**).

> [!TIP]
> Switching modes doesn't change anything in Azure. A live step that was already running keeps running in Azure; when the network is back, click **Reset drill** after the show.

---

## Record your own replays

Every **live** button press saves its console output to `warroom\recordings\<step>.jsonl` (for example `attack.jsonl`). Replay mode plays the files in `warroom\recordings\golden\` first.

After a good rehearsal in **your** environment, make it your replay:

```powershell
cd C:\work\azure-cyber-resilience-drill
Copy-Item .\warroom\recordings\*.jsonl .\warroom\recordings\golden\ -Force
```

Or copy only some steps, for example:

```powershell
Copy-Item .\warroom\recordings\attack.jsonl, .\warroom\recordings\destroy-backups.jsonl .\warroom\recordings\golden\ -Force
```

> [!WARNING]
> Your own recordings contain **your** resource names (with your random suffix) and may contain your public IP address. Check them before you share them or commit them to a public repository. The recordings shipped in this repository were cleaned (suffix `x7k2q`, no IP addresses).

**Recording format** (one JSON object per line):

```json
{"dt": 5.28, "t": "2026-12-16T13:24:36+00:00", "kind": "ok", "msg": "Jakarta web tier stopped (simulated outage)"}
```

| Field | Meaning |
|:--|:--|
| `dt` | Seconds since the button was pressed |
| `t` | Time of the line (UTC). Replay replaces it with the current time |
| `kind` | `step` (gold heading), `attack` (red), `blocked` (green, bold), `ok` (green), `warn` (orange), `info` (white), `metric` (numbers for the clocks, not shown) |
| `msg` | The text shown in the console |

---

## Run it on another port

If something else already uses port 8099:

- Windows: `powershell -ExecutionPolicy Bypass -File .\start-warroom.ps1 -Port 8100`
- macOS/Linux: `WARROOM_PORT=8100 python warroom/server.py`

Then open `http://127.0.0.1:8100`.

Next: [06 · Troubleshooting](06-troubleshooting.md)
