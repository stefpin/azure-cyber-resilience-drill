"""Cyber Recovery War Room: the local control screen for the cyber-recovery drill.

Run:  python server.py   then open http://localhost:8099   (or use start-warroom.ps1 in the repository root)
Actions call ../scripts/demo.py and stream its JSON lines to the browser (Server-Sent Events).
Replay mode plays back recordings of a real drill: use it to try the demo without Azure, or if the network fails.
Without a deployed demo environment (../.secrets/env.json), the war room runs in replay-only mode.
"""
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
import uuid

from flask import Flask, Response, jsonify, request, send_from_directory

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STATE = os.path.join(HERE, "state.json")
REC_DIR = os.path.join(HERE, "recordings")
GOLDEN = os.path.join(REC_DIR, "golden")
os.makedirs(GOLDEN, exist_ok=True)
CFG_FILE = os.path.join(ROOT, ".secrets", "env.json")
CFG = json.load(open(CFG_FILE, encoding="utf-8-sig")) if os.path.exists(CFG_FILE) else {}
REPLAY_ONLY = not CFG
P, S = CFG.get("prefix", "crdemo"), CFG.get("suffix", "")
URLS = {} if REPLAY_ONLY else {
    "frontdoor": f"https://{CFG['afdHost']}" if CFG.get("afdHost") else None,
    "jakarta": f"https://{P}-portal-idc-{S}.azurewebsites.net",
    "singapore": f"https://{P}-portal-sea-{S}.azurewebsites.net",
}
ALLOWED = {"seed", "attack", "destroy-backups", "contain", "points", "recover", "wait-restore", "validate", "switch",
           "vm-check", "vm-job", "failover", "failback", "status", "venue", "reset", "check", "backup-now", "rearm"}

app = Flask(__name__, static_folder=os.path.join(HERE, "static"))
JOBS = {}
LIVE = {"t": 0, "v": {}}
HISTORY = []  # console lines of every run since the last reset, so a page reload doesn't lose the story


def remember(item):
    HISTORY.append(item)
    del HISTORY[:-600]


def fetch(url, timeout=6):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except Exception as exc:
        return {"unreachable": True, "error": str(exc)[:160]}


def poller():
    while not REPLAY_ONLY:
        v = {}
        for k in ("frontdoor", "singapore"):
            if URLS.get(k):
                v[k] = fetch(URLS[k] + "/api/status")
        if v.get("frontdoor", {}).get("unreachable"):
            v["frontdoor"] = fetch(URLS["jakarta"] + "/api/status")
            v["frontdoor"]["via"] = "direct"
        LIVE["v"], LIVE["t"] = v, time.time()
        time.sleep(3)


threading.Thread(target=poller, daemon=True).start()


def read_state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except Exception:
        return {}


@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/report")
def report():
    return send_from_directory(app.static_folder, "report.html")


@app.route("/api/state")
def api_state():
    labels = CFG.get("labels") or {}
    return jsonify({"state": read_state(), "live": LIVE["v"], "live_age": round(time.time() - LIVE["t"], 1), "urls": URLS,
                    "replay_only": REPLAY_ONLY,
                    "cities": {"p": labels.get("primaryCity", "Jakarta"), "d": labels.get("drCity", "Singapore")}})


@app.route("/api/drill")
def api_drill():
    """The drill to report on: the current one if it has started, otherwise the last one archived by a reset."""
    cur = read_state()
    drill = cur
    if not cur.get("attack_utc"):
        d = os.path.join(HERE, "drills")
        files = sorted(f for f in os.listdir(d) if f.endswith(".json")) if os.path.isdir(d) else []
        if files:
            drill = json.load(open(os.path.join(d, files[-1]), encoding="utf-8-sig"))
    return jsonify({"state": drill, "current": cur})


def run_job(job, action, args):
    """Run a demo step and record it (recordings/<action>.jsonl = last run; recordings/golden/ = approved rehearsal)."""
    cmd = [sys.executable, "-u", os.path.join(ROOT, "scripts", "demo.py"), action, *args]
    rec = open(os.path.join(REC_DIR, f"{action}.jsonl"), "w", encoding="utf-8")
    t0 = time.time()
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", cwd=ROOT)
    for line in p.stdout:
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except Exception:
            item = {"t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "kind": "info", "msg": line[:400]}
        job["lines"].append(item)
        remember(item)
        rec.write(json.dumps({"dt": round(time.time() - t0, 2), **item}) + "\n")
        rec.flush()
    p.wait()
    rec.close()
    job["done"], job["rc"] = True, p.returncode


@app.route("/api/run/<action>", methods=["POST"])
def api_run(action):
    if action not in ALLOWED:
        return jsonify({"error": "unknown action"}), 400
    if REPLAY_ONLY:
        return jsonify({"error": "no demo environment deployed - use Replay mode (gear button), or deploy it: docs/03-setup.md"}), 409
    args = (request.get_json(silent=True) or {}).get("args", [])
    if action == "reset":
        HISTORY.clear()
    jid = uuid.uuid4().hex[:8]
    job = JOBS[jid] = {"action": action, "lines": [], "done": False, "rc": None, "replay": False}
    threading.Thread(target=run_job, args=(job, action, [str(a) for a in args]), daemon=True).start()
    return jsonify({"job": jid})


@app.route("/api/replay/<action>", methods=["POST"])
def api_replay(action):
    path = os.path.join(GOLDEN, f"{action}.jsonl")
    if not os.path.exists(path):
        path = os.path.join(REC_DIR, f"{action}.jsonl")
    if not os.path.exists(path):
        return jsonify({"error": "no recording"}), 404
    jid = uuid.uuid4().hex[:8]
    job = JOBS[jid] = {"action": action, "lines": [], "done": False, "rc": 0, "replay": True}

    def play():
        items = [json.loads(x) for x in open(path, encoding="utf-8") if x.strip()]
        t0 = time.time()
        for it in items:
            delay = min(it.get("dt", 0), 90) - (time.time() - t0)
            if delay > 0:
                time.sleep(min(delay, 4))
            it = dict(it)
            it.pop("dt", None)
            it["t"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            job["lines"].append(it)
            remember(it)
        job["done"] = True

    threading.Thread(target=play, daemon=True).start()
    return jsonify({"job": jid})


@app.route("/api/jobs/<jid>/events")
def api_events(jid):
    def gen():
        i = 0
        while True:
            job = JOBS.get(jid)
            if not job:
                break
            while i < len(job["lines"]):
                yield f"data: {json.dumps(job['lines'][i])}\n\n"
                i += 1
            if job["done"]:
                yield f"event: done\ndata: {json.dumps({'rc': job['rc']})}\n\n"
                break
            time.sleep(0.4)
    return Response(gen(), mimetype="text/event-stream", headers={"Cache-Control": "no-store"})


@app.route("/api/history")
def api_history():
    return jsonify(HISTORY)


@app.route("/api/recordings")
def api_recordings():
    return jsonify({"last": sorted(f[:-6] for f in os.listdir(REC_DIR) if f.endswith(".jsonl")),
                    "golden": sorted(f[:-6] for f in os.listdir(GOLDEN) if f.endswith(".jsonl"))})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("WARROOM_PORT", "8099")), threaded=True, debug=False)
