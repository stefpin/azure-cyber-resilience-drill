"""ESG Portal: a demo ESG & compliance reporting app for the fictional Contoso Mining (synthetic data only).

Built from typical building blocks: App Service (Python), MySQL flexible server, Blob storage, plus an
immutable report archive. A background writer records a new compliance entry every 10 seconds so data loss
after a recovery can be measured to the second.
"""
import datetime as dt
import hashlib
import io
import os
import random
import threading
import time

import certifi
import pymysql
from azure.core.exceptions import ResourceExistsError, ResourceNotFoundError
from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobServiceClient
from flask import Flask, Response, abort, jsonify, render_template, request

app = Flask(__name__)

ENV = os.environ.get
MYSQL = dict(host=ENV("MYSQL_HOST", ""), user=ENV("MYSQL_USER", ""), password=ENV("MYSQL_PASSWORD", ""),
             database=ENV("MYSQL_DB", "esgportal"))
FILES_ACCOUNT, FILES_CONTAINER = ENV("FILES_ACCOUNT", ""), ENV("FILES_CONTAINER", "evidence-files")
ARCHIVE_ACCOUNT, ARCHIVE_CONTAINER = ENV("ARCHIVE_ACCOUNT", ""), ENV("ARCHIVE_CONTAINER", "report-archive")
REGION_LABEL = ENV("REGION_LABEL", "Indonesia Central - Jakarta")
SITE_ROLE = ENV("SITE_ROLE", "primary")
DB_LABEL = ENV("DB_LABEL", "Production database")
DB_LABEL_PROMOTED = ENV("DB_LABEL_PROMOTED", "Promoted replica - Singapore")
# The writer follows the database: it writes whenever the connected server accepts writes (the primary, a clean
# restore, or a promoted replica) and idles on a read-only replica. A failover therefore needs no app restart.
WRITER_ENABLED = ENV("WRITER", "auto").lower() != "off"
WRITER = {"active": False, "t": 0}
APP_KEY = ENV("APP_KEY", "")
INSTANCE = (ENV("WEBSITE_INSTANCE_ID", "local") or "local")[:6]

AREAS = ["Process Plant", "Mine Operations", "Laboratory", "Workshop", "Camp and Office", "Water Treatment"]
HW = [("Used oil drums collected", "drum"), ("Spent laboratory reagent containers", "kg"),
       ("Contaminated rags and absorbents", "kg"), ("Used batteries returned", "unit"), ("Spent filter cartridges", "kg")]
NHW = [("Scrap steel to recycler", "t"), ("Cardboard and paper", "kg"), ("Wooden pallets reused", "unit"),
        ("Food waste to composting", "kg")]
ESG = [("Water recycled at process plant", "m3"), ("Electricity consumed", "MWh"), ("Community programme attendance", "people"),
       ("Native seedlings planted", "unit"), ("Safety observations logged", "count")]

_cred = DefaultAzureCredential(exclude_interactive_browser_credential=True)
_blob = {}


def blob_client(account):
    if account not in _blob:
        _blob[account] = BlobServiceClient(f"https://{account}.blob.core.windows.net", credential=_cred)
    return _blob[account]


def file_blobs(cc):
    """Blobs in a container, without the folder markers that hierarchical-namespace (ADLS Gen2) accounts return."""
    return [b for b in cc.list_blobs(include=["metadata"]) if (b.metadata or {}).get("hdi_isfolder") != "true"]


def db(autocommit=True):
    return pymysql.connect(host=MYSQL["host"], user=MYSQL["user"], password=MYSQL["password"], database=MYSQL["database"],
                           ssl={"ca": certifi.where()}, connect_timeout=5, read_timeout=15, write_timeout=15,
                           autocommit=autocommit, charset="utf8mb4")


SCHEMA = """CREATE TABLE IF NOT EXISTS records (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  created_utc DATETIME(3) NOT NULL,
  report_type VARCHAR(10) NOT NULL,
  ref_no VARCHAR(40) NOT NULL,
  area VARCHAR(60) NOT NULL,
  description VARCHAR(255) NOT NULL,
  quantity DECIMAL(12,2) NOT NULL,
  unit VARCHAR(10) NOT NULL,
  status VARCHAR(20) NOT NULL,
  source VARCHAR(10) NOT NULL,
  INDEX ix_created (created_utc)
)"""


def make_record(ts, source, seq):
    kind = random.choices(["HW", "NHW", "ESG"], weights=[5, 3, 3])[0]
    desc, unit = random.choice({"HW": HW, "NHW": NHW, "ESG": ESG}[kind])
    qty = {"drum": random.randint(2, 30), "kg": round(random.uniform(15, 900), 1), "unit": random.randint(5, 400),
           "t": round(random.uniform(0.5, 18), 2), "m3": round(random.uniform(400, 6500), 0),
           "MWh": round(random.uniform(40, 260), 1), "people": random.randint(20, 350), "count": random.randint(5, 120)}[unit]
    prefix = {"HW": "HW", "NHW": "NHW", "ESG": "ESG"}[kind]
    ref = f"{prefix}-{ts:%Y%m}-{seq:05d}"
    status = "Verified" if source == "seed" else random.choice(["Submitted", "Verified"])
    return (ts.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3], kind, ref, random.choice(AREAS), desc, qty, unit, status, source)


INSERT = ("INSERT INTO records (created_utc, report_type, ref_no, area, description, quantity, unit, status, source) "
          "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)")


# --------------------------------------------------------------------------------------------- writer
def writer_loop():
    seq = random.randint(100, 900)
    while True:
        conn = None
        try:
            conn = db()
            with conn.cursor() as cur:
                cur.execute("SELECT @@read_only")
                if cur.fetchone()[0]:
                    conn.close()
                    WRITER["active"] = False
                    time.sleep(5)
                    continue
                cur.execute("SELECT GET_LOCK('portal_writer', 0)")
                got = cur.fetchone()[0]
            if got != 1:
                conn.close()
                time.sleep(12)
                continue
            while True:
                seq += 1
                with conn.cursor() as cur:
                    cur.execute(SCHEMA)
                    cur.execute(INSERT, make_record(dt.datetime.utcnow(), "live", seq))
                WRITER.update(active=True, t=time.time())
                time.sleep(10)
        except Exception as exc:  # keep trying; the database may be failing over or being restored
            WRITER["active"] = False
            app.logger.warning("writer: %s", exc)
            try:
                if conn:
                    conn.close()
            except Exception:
                pass
            time.sleep(5)


if WRITER_ENABLED and MYSQL["host"]:
    threading.Thread(target=writer_loop, daemon=True, name="writer").start()


# --------------------------------------------------------------------------------------------- status
_cache = {"t": 0, "v": None}
_lock = threading.Lock()


def collect_status():
    s = {"app": "ESG Portal demo app", "region": REGION_LABEL, "role": SITE_ROLE, "instance": INSTANCE,
         "server_utc": dt.datetime.utcnow().isoformat(timespec="seconds") + "Z", "writer": WRITER_ENABLED}
    d = {"host": MYSQL["host"].split(".")[0], "label": DB_LABEL, "ok": False}
    try:
        conn = db()
        with conn.cursor() as cur:
            cur.execute("SELECT @@read_only")
            read_only = bool(cur.fetchone()[0])
            if not read_only:
                cur.execute(SCHEMA)
            if SITE_ROLE == "standby" and not read_only:
                s["role"], d["label"] = "primary", DB_LABEL_PROMOTED
            s["writer"] = not read_only and WRITER_ENABLED
            cur.execute("SELECT COUNT(*), MAX(created_utc), SUM(description LIKE 'ENC::%%') FROM records")
            n, last, enc = cur.fetchone()
            cur.execute("SELECT MAX(created_utc) FROM records WHERE source='live'")
            last_live = cur.fetchone()[0]
            cur.execute("SELECT report_type, COUNT(*) FROM records GROUP BY report_type")
            by_type = {k: v for k, v in cur.fetchall()}
            cur.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=%s AND table_name LIKE 'readme%%'",
                        (MYSQL["database"],))
            ransom = cur.fetchone()[0] > 0
        conn.close()
        d.update(ok=True, records=int(n or 0), encrypted=int(enc or 0), ransom=ransom, read_only=read_only, by_type=by_type,
                 last_utc=last.isoformat(timespec="seconds") + "Z" if last else None,
                 last_live_utc=last_live.isoformat(timespec="seconds") + "Z" if last_live else None)
    except Exception as exc:
        d["error"] = str(exc)[:200]
    s["db"] = d
    f = {"ok": False}
    try:
        cc = blob_client(FILES_ACCOUNT).get_container_client(FILES_CONTAINER)
        files = [b.name for b in file_blobs(cc)]
        f.update(ok=True, total=len([x for x in files if not x.endswith("README-RESTORE-FILES.txt")]),
                 locked=len([x for x in files if x.endswith(".locked")]),
                 ransom_note=any(x.endswith("README-RESTORE-FILES.txt") for x in files))
    except Exception as exc:
        f["error"] = str(exc)[:200]
    s["files"] = f
    a = {"ok": False}
    try:
        ac = blob_client(ARCHIVE_ACCOUNT).get_container_client(ARCHIVE_CONTAINER)
        a.update(ok=True, count=sum(1 for _ in ac.list_blobs()))
    except Exception as exc:
        a["error"] = str(exc)[:200]
    s["archive"] = a
    compromised = (d.get("ransom") or d.get("encrypted", 0) > 0 or f.get("locked", 0) > 0 or f.get("ransom_note"))
    s["health"] = "compromised" if compromised else ("ok" if d["ok"] and f["ok"] else "degraded")
    return s


def status_cached():
    with _lock:
        if time.time() - _cache["t"] > 2.5 or _cache["v"] is None:
            _cache["v"] = collect_status()
            _cache["t"] = time.time()
        return _cache["v"]


# --------------------------------------------------------------------------------------------- routes
@app.route("/")
def index():
    return render_template("index.html", region=REGION_LABEL, role=SITE_ROLE, db_label=DB_LABEL)


@app.route("/healthz")
def healthz():
    try:
        conn = db()
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
        conn.close()
        return "ok", 200
    except Exception:
        return "database unavailable", 503


@app.route("/api/status")
def api_status():
    r = jsonify(status_cached())
    r.headers["Cache-Control"] = "no-store"
    r.headers["Access-Control-Allow-Origin"] = "*"
    return r


@app.route("/api/records")
def api_records():
    limit = max(1, min(int(request.args.get("limit", 15)), 100))
    try:
        conn = db()
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute("SELECT id, created_utc, report_type, ref_no, area, description, quantity, unit, status, source "
                        "FROM records ORDER BY created_utc DESC, id DESC LIMIT %s", (limit,))
            rows = cur.fetchall()
        conn.close()
        for r in rows:
            r["created_utc"] = r["created_utc"].isoformat(timespec="seconds") + "Z"
            r["quantity"] = float(r["quantity"])
        resp = jsonify(rows)
    except Exception as exc:
        resp = jsonify({"error": str(exc)[:200]})
        resp.status_code = 503
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["Access-Control-Allow-Origin"] = "*"
    return resp


@app.route("/api/files")
def api_files():
    try:
        cc = blob_client(FILES_ACCOUNT).get_container_client(FILES_CONTAINER)
        out = [{"name": b.name, "size": b.size, "modified": b.last_modified.isoformat(timespec="seconds")}
               for b in file_blobs(cc)]
        out.sort(key=lambda x: x["name"])
        return jsonify(out)
    except Exception as exc:
        return jsonify({"error": str(exc)[:200]}), 503


@app.route("/files/<path:name>")
def get_file(name):
    try:
        data = blob_client(FILES_ACCOUNT).get_blob_client(FILES_CONTAINER, name).download_blob().readall()
    except ResourceNotFoundError:
        abort(404)
    text = data.decode("utf-8", errors="replace") if not name.endswith(".locked") else data.hex(" ", 2)[:6000]
    return Response(text, mimetype="text/plain; charset=utf-8")


def _archive_copy(name, data):
    """Write a copy into the immutable archive (WORM). Existing archive blobs can't be overwritten - by design."""
    try:
        blob_client(ARCHIVE_ACCOUNT).get_blob_client(ARCHIVE_CONTAINER, name).upload_blob(data, overwrite=False)
        return True
    except ResourceExistsError:
        return False


@app.route("/api/report", methods=["POST"])
def api_report():
    now = dt.datetime.utcnow()
    try:
        conn = db()
        with conn.cursor() as cur:
            cur.execute("SELECT ref_no, created_utc, area, description, quantity, unit, status FROM records "
                        "WHERE report_type='HW' ORDER BY created_utc DESC LIMIT 200")
            rows = cur.fetchall()
        conn.close()
    except Exception as exc:
        return jsonify({"error": str(exc)[:200]}), 503
    buf = io.StringIO()
    buf.write("DEMO DATA - synthetic HW monthly summary generated by the ESG Portal demo app\n")
    buf.write("ref_no,created_utc,area,description,quantity,unit,status\n")
    for r in rows:
        buf.write(",".join(str(x) for x in r) + "\n")
    name = f"reports/HW-Monthly-{now:%Y%m%d-%H%M%S}.csv"
    data = buf.getvalue().encode()
    blob_client(FILES_ACCOUNT).get_blob_client(FILES_CONTAINER, name).upload_blob(data, overwrite=True)
    archived = _archive_copy(f"{now:%Y-%m-%d}/{name}", data)
    return jsonify({"file": name, "rows": len(rows), "archived": archived})


def _require_key():
    if not APP_KEY or request.headers.get("X-Demo-Key") != APP_KEY:
        abort(403)


@app.route("/api/admin/seed", methods=["POST"])
def api_seed():
    """Reset the demo app to a clean baseline: synthetic records, files, and an archive snapshot (presenter only)."""
    _require_key()
    random.seed()
    conn = db(autocommit=False)
    with conn.cursor() as cur:
        cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema=%s AND table_name LIKE 'readme%%'",
                    (MYSQL["database"],))
        for (t,) in cur.fetchall():
            cur.execute(f"DROP TABLE `{t}`")
        cur.execute("DROP TABLE IF EXISTS records")
        cur.execute(SCHEMA)
        start = dt.datetime.utcnow() - dt.timedelta(days=60)
        rows = []
        for i in range(720):
            ts = start + dt.timedelta(minutes=i * 120 + random.randint(0, 90))
            rows.append(make_record(ts, "seed", 1 + i))
        cur.executemany(INSERT, rows)
    conn.commit()
    conn.close()
    # Files: clean working container, then write evidence documents and archive them.
    cc = blob_client(FILES_ACCOUNT).get_container_client(FILES_CONTAINER)
    for b in file_blobs(cc):
        try:
            cc.delete_blob(b.name)
        except Exception:
            pass
    day = dt.datetime.utcnow().strftime("%Y-%m-%d")
    made = 0
    archived = 0
    for i in range(1, 13):
        docs = {
            f"HW/Manifest-HW-2026-{1000 + i:04d}.txt": f"DEMO DATA\nHW manifest HW-2026-{1000 + i:04d}\nArea: {AREAS[i % 6]}\nStatus: Verified\n",
            f"NHW/Log-NHW-2026-{i:04d}.txt": f"DEMO DATA\nNHW log {i}\nArea: {AREAS[(i + 2) % 6]}\n",
        }
        for name, body in docs.items():
            data = body.encode()
            cc.get_blob_client(name).upload_blob(data, overwrite=True)
            made += 1
            archived += _archive_copy(f"{day}/{name}", data)
    for m in range(1, 13):
        name = f"ESG/ESG-Monthly-2026-{m:02d}.txt"
        data = f"DEMO DATA\nESG monthly evidence pack 2026-{m:02d}\nChecksum {hashlib.sha1(str(m).encode()).hexdigest()[:12]}\n".encode()
        cc.get_blob_client(name).upload_blob(data, overwrite=True)
        made += 1
        archived += _archive_copy(f"{day}/{name}", data)
    _cache["v"] = None
    return jsonify({"records": 720, "files": made, "archived_new": archived, "archive_day": day})


@app.route("/api/admin/restore-files", methods=["POST"])
def api_restore_files():
    """Clean recovery of evidence documents: copy the latest archived (immutable) version of every document back into
    the working container, then remove encrypted files and ransom notes (presenter only)."""
    _require_key()
    files = blob_client(FILES_ACCOUNT).get_container_client(FILES_CONTAINER)
    arch = blob_client(ARCHIVE_ACCOUNT).get_container_client(ARCHIVE_CONTAINER)
    latest = {}
    for b in arch.list_blobs():
        day, _, rel = b.name.partition("/")
        if rel and (rel not in latest or day > latest[rel][0]):
            latest[rel] = (day, b.name)
    restored = 0
    for rel, (day, full) in latest.items():
        data = arch.get_blob_client(full).download_blob().readall()
        files.get_blob_client(rel).upload_blob(data, overwrite=True)
        restored += 1
    removed = 0
    for b in file_blobs(files):
        if b.name.endswith(".locked") or b.name.endswith("README-RESTORE-FILES.txt"):
            try:
                files.delete_blob(b.name)
                removed += 1
            except Exception:
                pass
    _cache["v"] = None
    return jsonify({"restored": restored, "removed": removed, "archive_days": sorted({d for d, _ in latest.values()})})


@app.route("/api/admin/whoami")
def whoami():
    return jsonify({"region": REGION_LABEL, "role": SITE_ROLE, "db": MYSQL["host"], "db_label": DB_LABEL,
                    "writer": WRITER_ENABLED, "instance": INSTANCE})


# Drill helpers (presenter only). They run inside Azure so the presenter's laptop needs nothing but HTTPS at the venue.
@app.route("/api/admin/encrypt", methods=["POST"])
def api_encrypt():
    """The attacker's step, with the stolen admin password: encrypt every compliance record and leave a ransom note."""
    _require_key()
    conn = db()
    with conn.cursor() as cur:
        cur.execute("UPDATE records SET description = CONCAT('ENC::', TO_BASE64(RANDOM_BYTES(30))), "
                    "ref_no = CONCAT('X', LEFT(MD5(RAND()), 11)), status = 'LOCKED'")
        n = cur.rowcount
        cur.execute("CREATE TABLE IF NOT EXISTS README_PAY_RANSOM (note TEXT)")
        cur.execute("INSERT INTO README_PAY_RANSOM VALUES ('Your ESG records are encrypted. Pay USD 5,000,000 in Bitcoin within 72 hours.')")
    conn.close()
    _cache["v"] = None
    return jsonify({"encrypted": n})


@app.route("/api/admin/inspect")
def api_inspect():
    """Validate a restored copy before anyone uses it: record count, encrypted records, ransom note, newest record."""
    _require_key()
    server = request.args.get("server", "")
    if not server.replace("-", "").isalnum():
        abort(400)
    conn = pymysql.connect(host=f"{server}.mysql.database.azure.com", user=MYSQL["user"], password=MYSQL["password"],
                           database=MYSQL["database"], ssl={"ca": certifi.where()}, connect_timeout=8, read_timeout=20)
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*), SUM(description LIKE 'ENC::%%'), MAX(created_utc) FROM records")
        n, enc, last = cur.fetchone()
        cur.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=%s AND table_name LIKE 'readme%%'",
                    (MYSQL["database"],))
        ransom = cur.fetchone()[0]
    conn.close()
    return jsonify({"records": int(n or 0), "encrypted": int(enc or 0), "ransom": ransom > 0,
                    "last_utc": last.isoformat(timespec="seconds") + "Z" if last else None})


if __name__ == "__main__":
    app.run(port=8000, debug=False)
