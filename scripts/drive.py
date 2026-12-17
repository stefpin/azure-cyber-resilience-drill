"""Drive the war room from the command line (same path as the buttons, so runs are recorded).

Usage: python drive.py <action> [args...]
"""
import json
import os
import sys
import urllib.request

BASE = f"http://127.0.0.1:{os.environ.get('WARROOM_PORT', '8099')}"


def run(action, args):
    req = urllib.request.Request(f"{BASE}/api/run/{action}", data=json.dumps({"args": args}).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    job = json.loads(urllib.request.urlopen(req, timeout=30).read())["job"]
    with urllib.request.urlopen(f"{BASE}/api/jobs/{job}/events", timeout=7200) as r:
        event = None
        for raw in r:
            line = raw.decode("utf-8").rstrip("\n")
            if line.startswith("event: "):
                event = line[7:]
            elif line.startswith("data: "):
                d = json.loads(line[6:])
                if event == "done":
                    return d.get("rc")
                print(f"{d.get('t', '')[11:19]} {d.get('kind', ''):8} {d.get('msg', '')}", flush=True)
            elif not line:
                event = None


if __name__ == "__main__":
    sys.exit(run(sys.argv[1], sys.argv[2:]) or 0)
