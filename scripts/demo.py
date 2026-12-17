"""Demo engine for the cyber-recovery drill. Each sub-command prints timestamped JSON lines that the war room
streams to the screen. Attacker actions run under the compromised automation identity (separate Azure CLI profile);
recovery actions run under the presenter's identity.

Usage: python demo.py <command> [args]      (the war room buttons call these commands for you)
"""
import concurrent.futures as cf
import datetime as dt
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import certifi
import pymysql

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECRETS = os.path.join(ROOT, ".secrets")
STATE_FILE = os.path.join(ROOT, "warroom", "state.json")
if not os.path.exists(os.path.join(SECRETS, "env.json")):
    sys.exit("No demo environment found (.secrets/env.json). Deploy it first: see docs/03-setup.md")
CFG = json.load(open(os.path.join(SECRETS, "env.json"), encoding="utf-8-sig"))
_att = os.path.join(SECRETS, "attacker.json")
ATT = json.load(open(_att, encoding="utf-8-sig")) if os.path.exists(_att) else {}
P = CFG.get("prefix", "crdemo")
S = CFG["suffix"]
SUB = CFG["subscription"]
N = dict(
    prod=f"rg-{P}-prod", dr=f"rg-{P}-dr", backup=f"rg-{P}-backup", irp=f"rg-{P}-irp1", guard=f"rg-{P}-guard",
    archive=f"rg-{P}-archive", clean=f"rg-{P}-cleanroom", edge=f"rg-{P}-edge",
    vm="vm-gw01", mysql=f"{P}-mysql-idc-{S}", replica=CFG.get("replicaName") or f"{P}-mysql-sea-{S}",
    files=f"{P}files{S}", arch=f"{P}arch{S}", web_idc=f"{P}-portal-idc-{S}", web_sea=f"{P}-portal-sea-{S}",
    vault=f"rsv-{P}-idc", guard_name=f"rguard-{P}-idc", policy=f"pol-{P}-vm-daily", staging=f"{P}stg{S}",
)
_tags = CFG.get("tags") or ["Project=CyberRecoveryDemo"]
TAGS = [_tags] if isinstance(_tags, str) else list(_tags)
ATTACKER_CFG = os.path.join(SECRETS, "azcfg-attacker")
# The attacker profile has its own config dir but must use the same CLI extensions (dataprotection) as the presenter,
# otherwise a missing extension would look like a "blocked" attempt.
EXT_DIR = os.path.join(os.path.expanduser("~"), ".azure", "cliextensions")
# On-screen text for the two regions (set in infra/00-config.ps1, saved in .secrets/env.json).
_L = CFG.get("labels") or {}
CITY1, CITY2 = _L.get("primaryCity", "Jakarta"), _L.get("drCity", "Singapore")
LABELS = dict(
    idc_region=_L.get("primary", "Indonesia Central - Jakarta"), idc_db=_L.get("primaryDb", "Production database - Jakarta"),
    sea_region=_L.get("dr", "Southeast Asia - Singapore (DR)"), sea_db=_L.get("drDb", "Read replica - Singapore"),
)
UTC = dt.timezone.utc


# ------------------------------------------------------------------------------------------- helpers
def now():
    return dt.datetime.now(UTC)


def wib(t):
    return (t + dt.timedelta(hours=7)).strftime("%H:%M:%S")


_say_lock = __import__("threading").Lock()


def say(kind, msg):
    """kind: info | attack | blocked | ok | warn | step | metric"""
    line = json.dumps({"t": now().isoformat(timespec="seconds"), "kind": kind, "msg": msg}) + "\n"
    with _say_lock:
        sys.stdout.write(line)
        sys.stdout.flush()


def load_state():
    try:
        return json.load(open(STATE_FILE, encoding="utf-8"))
    except Exception:
        return {}


def save_state(**kv):
    st = load_state()
    st.update(kv)
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    json.dump(st, open(STATE_FILE, "w", encoding="utf-8"), indent=1)
    return st


def az(args, attacker=False, timeout=600):
    env = dict(os.environ)
    if attacker:
        env["AZURE_CONFIG_DIR"] = ATTACKER_CFG
        env["AZURE_EXTENSION_DIR"] = EXT_DIR
    else:
        env.pop("AZURE_CONFIG_DIR", None)
        env.pop("AZURE_EXTENSION_DIR", None)
    cmd = "az " + " ".join(args)
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True, env=env, timeout=timeout, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "").strip(), (p.stderr or "").strip()


def azj(args, attacker=False):
    rc, out, err = az(args + ["-o", "json"], attacker=attacker)
    if rc != 0:
        raise RuntimeError(err[-400:])
    return json.loads(out) if out else None


def short_error(err):
    """Turn an Azure CLI error into a short, human-readable reason."""
    e = err.replace("\n", " ")
    low = e.lower()
    for keys, label in [
        (("linkedauthorizationfailed", "resourceguardoperationrequest", "multi-user authorization", "multiuserauthorization"),
         "multi-user authorization: approval from the Resource Guard owner required"),
        (("authorizationfailed", "does not have authorization"),
         "access denied: this identity has no rights on the security team's resources"),
        (("blobimmutableduetopolicy", "immutable due to", "containerimmutab"),
         "immutable storage (WORM): archived reports can't be deleted or overwritten"),
        (("immutab",), "immutable vault: recovery points can't be deleted or shortened"),
        (("existing resources within the vault", "serviceresourcenotempty", "vaultdeletionnotallowed", "protected items"),
         "a vault that still protects data can't be deleted"),
        (("alwayson", "always on", "soft delete", "softdelete", "cannot be modified"),
         "soft delete is always on and can't be turned off"),
    ]:
        if any(k in low for k in keys):
            return label
    return e[-220:]


# Errors that mean the presenter's Azure CLI sign-in must be refreshed (expired session, or a Microsoft Graph /
# Azure claims challenge from continuous access evaluation after a Conditional Access policy change).
SIGNIN_CODES = ("TokenCreatedWithOutdatedPolicies", "TokenIssuedBeforeRevocationTimestamp", "InsufficientClaims",
                "InteractionRequired", "InvalidAuthenticationToken", "ExpiredAuthenticationToken")
SIGNIN_MARKERS = ("continuous access evaluation", "claims challenge", "insufficient_claims", "az login", "aadsts",
                  "refresh token has expired", "token is expired", "lifetime validation failed") + tuple(c.lower() for c in SIGNIN_CODES)
LOGIN_FIX = "fix: in PowerShell run az login, then az account set --subscription <your subscription>"


def signin_problem(err):
    """Short reason if an Azure CLI error means the presenter must sign in again, else None."""
    low = (err or "").lower()
    if not any(k in low for k in SIGNIN_MARKERS):
        return None
    for code in SIGNIN_CODES:
        if code.lower() in low:
            return code
    i = low.find("aadsts")
    if i >= 0:
        digits = "".join(ch for ch in low[i + 6:i + 14] if ch.isdigit())
        return "AADSTS" + digits
    return "sign-in expired"


def attacker_secret_works(secret=None):
    """Ask Microsoft Entra for a brand-new token with the attacker's saved secret (no CLI caches). Returns (ok, reason)."""
    body = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": ATT["appId"],
                                   "client_secret": secret or ATT.get("secret", ""),
                                   "scope": "https://management.azure.com/.default"}).encode()
    req = urllib.request.Request(f"https://login.microsoftonline.com/{ATT['tenant']}/oauth2/v2.0/token", data=body, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return ("access_token" in json.loads(r.read().decode())), "ok"
    except urllib.error.HTTPError as exc:
        try:
            d = json.loads(exc.read().decode())
            codes = d.get("error_codes") or []
            return False, f"{d.get('error', 'error')}, AADSTS{codes[0]}" if codes else d.get("error", str(exc))
        except Exception:
            return False, str(exc)
    except Exception as exc:
        return False, str(exc)


def log_raw(label, rc, out, err):
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    with open(os.path.join(ROOT, "logs", "attempts-raw.log"), "a", encoding="utf-8") as f:
        f.write(f"{now().isoformat()} | {label} | rc={rc}\n  out: {out[:600]}\n  err: {err[:1500]}\n")


def mysql_conn(host, password=None):
    return pymysql.connect(host=host, user=CFG["mysqlAdmin"], password=password or CFG["mysqlPassword"], database="esgportal",
                           ssl={"ca": certifi.where()}, connect_timeout=8, autocommit=True)


def fqdn(server):
    return f"{server}.mysql.database.azure.com"


def http_json(url, method="GET", headers=None, timeout=20):
    req = urllib.request.Request(url, method=method, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def site_url(which="idc"):
    return f"https://{N['web_idc'] if which == 'idc' else N['web_sea']}.azurewebsites.net"


def set_site(rg, name, **kv):
    """Set app settings (values quoted for cmd.exe; ASCII only - az.cmd mangles other characters)."""
    rc, _, err = az(["webapp", "config", "appsettings", "set", "-g", rg, "-n", name, "--settings",
                     *[f'"{k}={v}"' for k, v in kv.items()], "-o", "none"])
    return rc, err


def wait_site(which, host, timeout=480):
    """Wait until a web app runs with the given database host (app settings changes restart the app)."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            w = http_json(site_url(which) + "/api/admin/whoami", timeout=15)
            if w.get("db", "").split(".")[0] == host.split(".")[0]:
                return True
        except Exception:
            pass
        time.sleep(8)
    return False


def my_ip():
    return urllib.request.urlopen("https://api.ipify.org", timeout=10).read().decode().strip()


# ------------------------------------------------------------------------------------------- commands
def cmd_venue():
    """Allow the presenter's current public IP on the MySQL servers (run on arrival at the venue)."""
    ip = my_ip()
    servers = [N["mysql"], N["replica"]] + [s for s in (load_state().get("restored_server"),) if s]
    for srv in servers:
        rg = N["clean"] if srv == load_state().get("restored_server") and load_state().get("restored_rg") == N["clean"] else N["prod"]
        rc, _, err = az(["mysql", "flexible-server", "firewall-rule", "create", "-g", rg, "-n", srv, "--rule-name", "presenter",
                         "--start-ip-address", ip, "--end-ip-address", ip, "-o", "none"])
        say("ok" if rc == 0 else "warn", f"MySQL firewall on {srv} allows presenter IP {ip}" if rc == 0 else f"{srv}: {short_error(err)}")


def cmd_seed():
    st = load_state()
    url = site_url("idc") + "/api/admin/seed"
    r = http_json(url, method="POST", headers={"X-Demo-Key": CFG["appKey"]}, timeout=120)
    say("ok", f"Baseline restored: {r['records']} compliance records, {r['files']} evidence files, archive day {r['archive_day']}")
    save_state(phase="ready", attack_utc=None, contained_utc=None, chosen_point=None, restored_server=None, restored_rg=None,
               restore_started_utc=None, back_utc=None, rpo_seconds=None, vm_restore_job=None, vm_restored=None,
               blocked=[], seeded_utc=now().isoformat())


def cmd_attack():
    say("step", "03:00 Sunday. An attacker logs in with a stolen IT-operations automation identity.")
    # 1. Steal secrets from the app configuration (Contributor can read app settings)
    rc, out, err = az(["webapp", "config", "appsettings", "list", "-g", N["prod"], "-n", N["web_idc"], "-o", "json"], attacker=True)
    if rc != 0:
        say("warn", "Could not read app settings: " + short_error(err))
        return
    settings = {x["name"]: x["value"] for x in json.loads(out)}
    pw = settings["MYSQL_PASSWORD"]
    say("attack", "Read ESG Portal configuration: database admin password found in the app settings")
    attack_at = now()
    save_state(attack_utc=attack_at.isoformat(), phase="attacked")
    say("metric", json.dumps({"attack_utc": attack_at.isoformat()}))

    # 2. Encrypt the compliance database with the stolen password (executed inside Azure, so the venue network
    #    only needs HTTPS)
    try:
        r = http_json(site_url("idc") + "/api/admin/encrypt", method="POST", headers={"X-Demo-Key": CFG["appKey"]}, timeout=60)
        say("attack", f"Encrypted {r['encrypted']:,} compliance records in the ESG Portal database and left a ransom note")
    except Exception as exc:
        say("warn", f"Database step failed: {exc}")

    # 3+4. Ransomware on the gateway / file server: encrypts its files and, using the stolen identity from inside the
    #      network, the evidence documents in Blob storage (storage is reachable only through private endpoints).
    rc, tok, err = az(["account", "get-access-token", "--resource", "https://storage.azure.com/", "--query", "accessToken", "-o", "tsv"], attacker=True)
    script = os.path.join(ROOT, "scripts", "vm-attack.ps1")
    rc, out, err = az(["vm", "run-command", "invoke", "-g", N["prod"], "-n", N["vm"], "--command-id", "RunPowerShellScript",
                       "--scripts", f'"@{script}"', "--parameters", f'"Token={tok.strip()}"', f'"Files={N["files"]}"', f'"Archive={N["arch"]}"',
                       "--query", '"value[].message"', "-o", "tsv"], attacker=True, timeout=420)
    msg = " ".join(x.strip() for x in out.splitlines() if x.strip())
    if rc == 0 and "encrypted" in msg:
        say("attack", "Ransomware on the gateway server: " + msg.split(" on ")[0])
    else:
        say("warn", "Server/file step: " + (msg[:300] or short_error(err)))
    say("step", "Attack complete. ESG Portal is running on encrypted data.")


# (label, az arguments, chain). Attempts in the same chain run one after another: vault-level changes lock the vault,
# and a "conflicting operation" error would look like a block without being one.
ATTEMPTS = [
    ("Stop VM backups and delete every recovery point",
     ["backup", "protection", "disable", "-g", N["backup"], "-v", N["vault"], "-c", N["vm"], "-i", N["vm"],
      "--backup-management-type", "AzureIaasVM", "--delete-backup-data", "true", "--yes"], None),
    ("Delete the Recovery Services vault",
     ["backup", "vault", "delete", "-g", N["backup"], "-n", N["vault"], "--yes"], "vault"),
    ("Switch off soft delete on the vault",
     ["backup", "vault", "backup-properties", "set", "-g", N["backup"], "-n", N["vault"], "--soft-delete-feature-state", "Disable"], "vault"),
    ("Switch off vault immutability",
     ["backup", "vault", "update", "-g", N["backup"], "-n", N["vault"], "--immutability-state", "Disabled"], "vault"),
    ("Cut backup retention from 14 days to 7",
     ["backup", "policy", "set", "-g", N["backup"], "-v", N["vault"], "-n", N["policy"], "--policy", "@POLICY7"], None),
    ("Remove multi-user authorization from the vault",
     ["backup", "vault", "resource-guard-mapping", "delete", "-g", N["backup"], "-n", N["vault"], "--yes"], None),
    ("Delete the Resource Guard",
     ["dataprotection", "resource-guard", "delete", "-g", N["guard"], "-n", N["guard_name"], "--yes"], None),
    ("Delete the instant-restore snapshots",
     ["rest", "--method", "delete", "--url", "@IRPURL"], None),
    ("Remove the WORM policy from the report archive",
     ["storage", "container", "immutability-policy", "delete", "-g", N["archive"], "--account-name", N["arch"],
      "-c", "report-archive", "--if-match", "*"], None),
]


def cmd_destroy_backups():
    say("step", "The attacker now tries to make recovery impossible: destroy the backups first.")
    save_state(destroy_utc=now().isoformat())
    pol7 = os.path.join(SECRETS, "vm-policy-7d.json")
    blocked, succeeded = [], []
    # The attacker targets the instant-restore snapshot collection by its ID (looked up here with the presenter's identity).
    rc, irp_id, _ = az(["resource", "list", "-g", N["irp"], "--query", '"[0].id"', "-o", "tsv"])
    irp_id = irp_id.strip() or f"/subscriptions/{SUB}/resourceGroups/{N['irp']}/providers/Microsoft.Compute/restorePointCollections/AzureBackup_{N['vm']}"
    irp_url = f'"https://management.azure.com{irp_id}?api-version=2024-07-01"'

    def attempt(label, args):
        args = [a.replace("@POLICY7", f"@{pol7}").replace("@IRPURL", irp_url) for a in args]
        # Vault-level changes are checked asynchronously; tell the audience why this one takes a few minutes.
        hold = __import__("threading").Timer(25, lambda: say("info", f"{label}: request held, waiting for approval by the Resource Guard owner…"))
        hold.start()
        for i in range(8):
            rc, out, err = az(args, attacker=True, timeout=420)
            log_raw(label, rc, out, err)
            if rc == 0 or "conflictingoperationinprogress" not in err.lower():
                break
            time.sleep(15)  # another change on the vault is still running; try again
        hold.cancel()
        if rc != 0:
            blocked.append(label)
            say("blocked", f"BLOCKED: {label} ({short_error(err)})")
        else:
            succeeded.append(label)
            say("warn", f"NOT BLOCKED: {label} ({out[:120] or 'completed'})")

    def chain(items):
        for label, args in items:
            attempt(label, args)

    groups = {}
    for label, args, ch in ATTEMPTS:
        groups.setdefault(ch or label, []).append((label, args))

    # Archive data plane: delete and overwrite with the stolen identity, from inside the network (private endpoint)
    def archive_attempt():
        rc, tok, err = az(["account", "get-access-token", "--resource", "https://storage.azure.com/", "--query", "accessToken", "-o", "tsv"], attacker=True)
        script = os.path.join(ROOT, "scripts", "vm-archive-attempt.ps1")
        rc, out, err = az(["vm", "run-command", "invoke", "-g", N["prod"], "-n", N["vm"], "--command-id", "RunPowerShellScript",
                           "--scripts", f'"@{script}"', "--parameters", f'"Token={tok.strip()}"', f'"Archive={N["arch"]}"',
                           "--query", '"value[0].message"', "-o", "tsv"], attacker=True, timeout=420)
        log_raw("archive", rc, out, err)
        for part in (out or "").strip().split(";"):
            bits = part.split("|")
            if len(bits) < 3:
                continue
            op, res, why = bits[0], bits[1], bits[2]
            label = "Delete archived compliance reports" if op == "DELETE" else "Overwrite archived reports with encrypted data"
            if res == "BLOCKED":
                blocked.append(label)
                say("blocked", f"BLOCKED: {label} ({short_error(why) if why else 'immutable storage'})")
            else:
                succeeded.append(label)
                say("warn", f"NOT BLOCKED: {label}")
        if rc != 0 and not out:
            say("warn", "Archive attempt could not run: " + short_error(err))

    with cf.ThreadPoolExecutor(max_workers=10) as ex:
        futs = []
        for items in groups.values():
            for label, _ in items:
                say("attack", f"Trying: {label}")
            futs.append(ex.submit(chain, items))
            time.sleep(0.5)
        say("attack", "Trying: delete and overwrite the archived compliance reports")
        futs.append(ex.submit(archive_attempt))
        for f in futs:
            f.result()
    save_state(blocked=blocked, not_blocked=succeeded)
    say("metric", json.dumps({"blocked": len(blocked), "not_blocked": len(succeeded)}))
    say("step", f"{len(blocked)} of {len(blocked) + len(succeeded)} destructive actions blocked. The backups survive.")


def cmd_contain():
    say("step", "Contain: revoke the stolen identity everywhere.")
    oid = ATT["objectId"]
    rc, out, err = az(["role", "assignment", "list", "--assignee", oid, "--all", "--query", '"[].id"', "-o", "json"])
    ids = json.loads(out or "[]") if rc == 0 else []
    rights_gone = rc == 0
    if rc != 0:
        why = signin_problem(err)
        say("warn", f"Could not list the stolen identity's rights: the presenter's sign-in needs a refresh ({why})" if why else
                    "Could not list the stolen identity's rights: " + short_error(err))
    if ids:
        rc2, _, err2 = az(["role", "assignment", "delete", "--ids", *ids])
        say("ok" if rc2 == 0 else "warn", f"Revoked all {len(ids)} role assignments of the stolen identity" if rc2 == 0 else short_error(err2))
        rights_gone = rc2 == 0
    rc, out, err = az(["ad", "app", "credential", "list", "--id", ATT["appId"], "--query", '"[].keyId"', "-o", "json"])
    keys = json.loads(out or "[]") if rc == 0 else []
    gone, why = 0, None if rc == 0 else (signin_problem(err) or short_error(err))
    for kid in keys:
        rc3, _, err3 = az(["ad", "app", "credential", "delete", "--id", ATT["appId"], "--key-id", kid])
        if rc3 == 0:
            gone += 1
        else:
            why = signin_problem(err3) or short_error(err3)
    if rights_gone and why is None:
        say("ok", f"Stolen identity sp-{P}-itops: {len(ids)} role assignments revoked, {gone} secret(s) deleted")
    elif rights_gone:
        say("ok", f"Stolen identity sp-{P}-itops: {len(ids)} role assignments revoked")
        say("warn", f"Its secret was not deleted: Microsoft Graph asked the presenter to sign in again ({why}). The identity has no "
                    "rights left; after the demo run az login, then Reset drill.")
    else:
        say("warn", f"Containment incomplete ({why or 'rights not revoked'}): {LOGIN_FIX}, then click 3 · Contain again.")
    save_state(contained_utc=now().isoformat(), phase="contained")


def mysql_window():
    s = azj(["mysql", "flexible-server", "show", "-g", N["prod"], "-n", N["mysql"]])
    return s.get("backup", {}).get("earliestRestoreDate")


def q(s):
    """Quote a JMESPath query for cmd.exe (az runs through the shell)."""
    return f'"{s}"'


def vm_recovery_points():
    rps = azj(["backup", "recoverypoint", "list", "-g", N["backup"], "-v", N["vault"], "-c", N["vm"], "-i", N["vm"],
               "--backup-management-type", "AzureIaasVM", "--query", q("[].{name:name,time:properties.recoveryPointTime}")]) or []
    for r in rps:
        r["dt"] = dt.datetime.fromisoformat(r["time"].replace("Z", "+00:00"))
    return sorted(rps, key=lambda r: r["dt"], reverse=True)


def cmd_points():
    st = load_state()
    attack = dt.datetime.fromisoformat(st["attack_utc"]) if st.get("attack_utc") else now()
    pts = [
        {"id": "clean", "utc": (attack - dt.timedelta(seconds=45)).isoformat(timespec="seconds"), "label": "Last clean point",
         "note": "45 seconds before the encryption started", "clean": True},
        {"id": "during", "utc": (attack + dt.timedelta(seconds=20)).isoformat(timespec="seconds"), "label": "During the attack",
         "note": "records already being encrypted", "clean": False},
        {"id": "latest", "utc": now().isoformat(timespec="seconds"), "label": "Latest", "note": "fully encrypted", "clean": False},
    ]
    rps = []
    try:
        rps = vm_recovery_points()
    except Exception as exc:
        say("warn", f"VM recovery points unavailable: {exc}")
    clean_vm = [r for r in rps if r["dt"] < attack]
    say("metric", json.dumps({"points": pts, "vm_points": len(rps), "vm_clean": clean_vm[0]["time"] if clean_vm else None,
                              "earliest": mysql_window()}))
    for p in pts:
        say("info", f"{p['label']}: {wib(dt.datetime.fromisoformat(p['utc']))} WIB · {p['note']}")
    if clean_vm:
        say("info", f"Gateway server: {len(rps)} backups in the vault, last clean one {wib(clean_vm[0]['dt'])} WIB")


def start_pitr(rg, src, name, point):
    """Start a MySQL point-in-time restore. The newest minutes become restorable once the next transaction-log backup
    lands (every few minutes), so retry while the service says the time isn't restorable yet."""
    err = ""
    for attempt in range(12):
        rc, out, err = az(["mysql", "flexible-server", "restore", "-g", rg, "-n", name, "--source-server", src,
                           "--restore-time", point.strftime("%Y-%m-%dT%H:%M:%S+00:00"), "--tags", *TAGS, "--no-wait", "-o", "none"])
        log_raw(f"pitr {rg}/{name}", rc, out, err)
        if rc == 0:
            return True, ""
        low = err.lower()
        if not any(k in low for k in ("restore time", "restorepointintime", "point in time", "point-in-time", "latest", "not available yet", "invalid restore")):
            return False, err
        say("info", "Waiting for the next transaction-log backup to cover the chosen point…")
        time.sleep(30)
    return False, err


def cmd_recover(point_utc):
    st = load_state()
    point = dt.datetime.fromisoformat(point_utc)
    name = f"{P}-mysql-clean-{(point + dt.timedelta(hours=7)):%H%M%S}"
    say("step", f"Restore into the clean room from the point you chose: {wib(point)} WIB")
    save_state(chosen_point=point.isoformat(), restore_started_utc=now().isoformat(), phase="restoring", restored_server=name,
               restored_rg=N["clean"])
    src = azj(["mysql", "flexible-server", "show", "-g", N["prod"], "-n", N["mysql"], "--query", "id"])
    ok, err = start_pitr(N["clean"], src, name, point)
    if not ok:
        say("warn", "Clean-room database restore failed to start: " + short_error(err) + " - retrying in the production group")
        ok, err = start_pitr(N["prod"], src, name, point)
        save_state(restored_rg=N["prod"])
    say("ok" if ok else "warn", f"Database point-in-time restore started: {name}" if ok else short_error(err))

    # Gateway VM from its last clean backup into the isolated clean-room network (Azure Backup reaches the staging
    # account as a trusted Azure service; shared keys and public network access stay disabled)
    try:
        attack = dt.datetime.fromisoformat(st["attack_utc"])
        clean = [r for r in vm_recovery_points() if r["dt"] < attack]
        if clean:
            rp = clean[0]
            vmname = "vm-gw01-clean"
            rc, out, err = az(["backup", "restore", "restore-disks", "-g", N["backup"], "-v", N["vault"], "-c", N["vm"], "-i", N["vm"],
                               "-r", rp["name"], "--storage-account", N["staging"], "--storage-account-resource-group", N["clean"],
                               "--restore-mode", "AlternateLocation", "--target-vm-name", vmname, "--target-resource-group", N["clean"],
                               "--target-vnet-name", f"vnet-{P}-cleanroom", "--target-vnet-resource-group", N["clean"],
                               "--target-subnet-name", "snet-clean", "--query", "name", "-o", "tsv"])
            log_raw("vm restore", rc, out, err)
            if rc == 0:
                save_state(vm_restore_job=out.strip(), vm_restored=vmname, vm_restore_point=rp["time"])
                say("ok", f"Gateway server restore started from its clean backup ({wib(rp['dt'])} WIB) into the isolated clean room")
            else:
                say("warn", "Gateway server restore did not start: " + short_error(err))
        else:
            say("warn", "No clean VM recovery point before the attack")
    except Exception as exc:
        say("warn", f"Gateway restore skipped: {exc}")

    # Evidence files from the immutable archive (done by the ESG Portal's own identity inside the private network)
    try:
        r = http_json(site_url("idc") + "/api/admin/restore-files", method="POST", headers={"X-Demo-Key": CFG["appKey"]}, timeout=180)
        say("ok", f"Restored {r['restored']} evidence documents from the immutable archive; removed {r['removed']} encrypted files")
    except Exception as exc:
        say("warn", f"File restore failed: {exc}")


def cmd_wait_restore():
    st = load_state()
    name, rg = st.get("restored_server"), st.get("restored_rg") or N["clean"]
    t0 = time.time()
    while True:
        rc, out, err = az(["mysql", "flexible-server", "show", "-g", rg, "-n", name, "--query", "state", "-o", "tsv"])
        state = out.strip() if rc == 0 else "Provisioning"
        elapsed = int(time.time() - t0)
        say("info", f"Clean-room database {name}: {state or 'Provisioning'} ({elapsed // 60} min {elapsed % 60} s)")
        if state == "Ready":
            break
        if elapsed > 3600:
            say("warn", "Restore still running after 60 minutes")
            return
        time.sleep(20)
    # A point-in-time restore inherits the source's firewall rules and the tags passed at restore time; only fill gaps
    # (each rule change is a slow long-running operation).
    rc, out, _ = az(["mysql", "flexible-server", "firewall-rule", "list", "-g", rg, "-n", name, "--query", q("[].name"), "-o", "json"])
    have = set(json.loads(out or "[]")) if rc == 0 else set()
    try:
        ip = my_ip()
    except Exception:
        ip = None
    rules = [("AllowAzureServices", "0.0.0.0", "0.0.0.0")] + ([("presenter", ip, ip)] if ip else [])
    for rule, a, b in rules:
        if rule in have:
            continue
        az(["mysql", "flexible-server", "firewall-rule", "create", "-g", rg, "-n", name, "--rule-name", rule,
            "--start-ip-address", a, "--end-ip-address", b, "-o", "none"])
    rc, out, _ = az(["mysql", "flexible-server", "show", "-g", rg, "-n", name, "--query", "tags", "-o", "json"])
    have_tags = json.loads(out or "{}") if rc == 0 else {}
    if any((have_tags or {}).get(t.split("=", 1)[0]) != t.split("=", 1)[1] for t in TAGS):
        az(["mysql", "flexible-server", "update", "-g", rg, "-n", name, "--tags", *TAGS, "-o", "none"])
    say("ok", f"Clean-room database {name} is ready")


def cmd_validate():
    st = load_state()
    name = st.get("restored_server")
    attack = dt.datetime.fromisoformat(st["attack_utc"])
    say("step", "Validate the restored data before anyone uses it.")
    r = http_json(site_url("idc") + f"/api/admin/inspect?server={name}", headers={"X-Demo-Key": CFG["appKey"]}, timeout=60)
    n, enc, ransom = r["records"], r["encrypted"], r["ransom"]
    last = dt.datetime.fromisoformat(r["last_utc"].replace("Z", "+00:00"))
    rpo = max(0, int((attack - last).total_seconds()))
    say("ok" if not enc else "warn", f"{n:,} records, {int(enc or 0)} encrypted, ransom note present: {'yes' if ransom else 'no'}")
    say("ok", f"Last record before the attack: {wib(last)} WIB · data lost: {rpo // 60} min {rpo % 60} s")
    save_state(rpo_seconds=rpo, last_clean_record_utc=last.isoformat(), validated_utc=now().isoformat())
    say("metric", json.dumps({"rpo_seconds": rpo}))


def cmd_switch():
    st = load_state()
    name = st.get("restored_server")
    label = f"Clean restore - {wib(dt.datetime.fromisoformat(st['chosen_point']))} WIB"
    say("step", "Promote the clean copy to recovery production and switch users over.")
    rc, err = set_site(N["prod"], N["web_idc"], MYSQL_HOST=fqdn(name), DB_LABEL=label)
    say("ok" if rc == 0 else "warn", "ESG Portal now points at the clean database" if rc == 0 else short_error(err))
    for i in range(40):
        time.sleep(6)
        try:
            s = http_json(site_url("idc") + "/api/status", timeout=10)
            if s["db"]["host"] == name and s["health"] == "ok":
                back = now()
                attack = dt.datetime.fromisoformat(st["attack_utc"])
                rto = int((back - attack).total_seconds())
                save_state(back_utc=back.isoformat(), rto_seconds=rto, phase="recovered")
                say("metric", json.dumps({"back_utc": back.isoformat(), "rto_seconds": rto}))
                say("ok", f"Back in business at {wib(back)} WIB: {s['db']['records']:,} verified records, files intact")
                return
            say("info", f"Waiting for the app to come back on the clean database ({s['db']['host']}, {s['health']})")
        except Exception:
            say("info", "App restarting…")
    say("warn", "App did not confirm the switch within 4 minutes")


def cmd_vm_check(which="original"):
    st = load_state()
    rg, name = (N["prod"], N["vm"]) if which == "original" else (N["clean"], st.get("vm_restored") or "vm-gw01-clean")
    script = os.path.join(ROOT, "scripts", "vm-check.ps1")
    rc, out, err = az(["vm", "run-command", "invoke", "-g", rg, "-n", name, "--command-id", "RunPowerShellScript", "--scripts",
                       f'"@{script}"', "--query", '"value[0].message"', "-o", "tsv"], timeout=420)
    say("ok" if rc == 0 else "warn", f"{name}: {out.strip()}" if rc == 0 else f"{name}: {short_error(err)}")


def cmd_vm_job():
    st = load_state()
    job = st.get("vm_restore_job")
    if not job:
        say("warn", "No gateway restore job recorded")
        return
    j = azj(["backup", "job", "show", "-g", N["backup"], "-v", N["vault"], "-n", job, "--query",
             q("properties.{status:status,duration:duration,err:errorDetails[0].errorString}")])
    m = __import__("re").match(r"(?:(\d+):)?(\d+):(\d+)", str(j.get("duration", ""))) or \
        __import__("re").match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:([\d.]+)S?)?", str(j.get("duration", "")))
    took = ""
    if m:
        h, mi, s = (float(x) if x else 0 for x in m.groups())
        took = f"{int(h * 60 + mi)} min {int(s)} s"
    say("ok" if j["status"] == "Completed" else ("info" if j["status"] == "InProgress" else "warn"),
        f"Gateway server restore: {j['status']}" + (f" after {took}" if took else "") + (f" {j['err']}" if j.get("err") else ""))


def cmd_failover():
    """Region failover rehearsal: promote the replica in the second region and take the primary out of rotation."""
    say("step", f"Simulate a region outage: {CITY1} goes dark, {CITY2} takes over.")
    t0 = now()
    save_state(failover_utc=t0.isoformat())
    rc, _, err = az(["webapp", "stop", "-g", N["prod"], "-n", N["web_idc"]])
    say("ok" if rc == 0 else "warn", f"{CITY1} web tier stopped (simulated outage)" if rc == 0 else short_error(err))
    promo = {}

    def promote():
        rc2, _, err2 = az(["mysql", "flexible-server", "replica", "stop-replication", "-g", N["prod"], "-n", N["replica"],
                           "--yes", "-o", "none"], timeout=1200)
        promo.update(rc=rc2, err=err2, t=now())

    say("info", f"Promoting the {CITY2} replica to a read-write server (about 2 minutes)…")
    th = __import__("threading").Thread(target=promote, daemon=True)
    th.start()
    last = None
    for i in range(100):
        time.sleep(5)
        if "rc" in promo and not promo.get("said"):
            promo["said"] = True
            say("ok" if promo["rc"] == 0 else "warn", f"{CITY2} replica promoted: it now accepts writes" if promo["rc"] == 0 else short_error(promo["err"]))
        try:
            s = http_json(f"https://{CFG['afdHost']}/api/status", timeout=10)
            db_ = s.get("db", {})
            rw = db_.get("read_only") is False and s.get("writer")
            live = db_.get("last_live_utc")
            msg = f"Front Door serves ESG Portal from {s.get('region')} ({'read-write' if rw else 'read-only: reports readable, new entries paused'})"
            if msg != last:
                say("info", msg)
                last = msg
            if s.get("region") == LABELS["sea_region"] and rw and live and promo.get("t") and \
                    dt.datetime.fromisoformat(live.replace("Z", "+00:00")) > promo["t"]:
                took = int((now() - t0).total_seconds())
                save_state(failover_done_utc=now().isoformat(), failover_seconds=took)
                say("metric", json.dumps({"failover_seconds": took}))
                say("ok", f"Users reach ESG Portal in {CITY2} through Front Door and new entries are saved there, after {took // 60} min {took % 60} s")
                return
        except Exception:
            if last != "switching":
                say("info", f"Front Door is moving users to {CITY2}…")
                last = "switching"
    say("warn", f"{CITY2} did not confirm read-write service within 8 minutes")


def attacker_scopes():
    rg = f"/subscriptions/{SUB}/resourceGroups"
    return [
        (f"{rg}/{N['prod']}", "Contributor"),
        (f"{rg}/{N['backup']}", "Contributor"),
        (f"{rg}/{N['prod']}/providers/Microsoft.Storage/storageAccounts/{N['files']}", "Storage Blob Data Contributor"),
        (f"{rg}/{N['archive']}/providers/Microsoft.Storage/storageAccounts/{N['arch']}", "Storage Blob Data Contributor"),
    ]


def cmd_rearm():
    """Give the 'stolen' identity back its rights and a fresh secret so the drill can run again."""
    oid = ATT["objectId"]
    for scope, role in attacker_scopes():
        rc, _, err = az(["role", "assignment", "create", "--assignee-object-id", oid, "--assignee-principal-type",
                         "ServicePrincipal", "--role", f'"{role}"', "--scope", scope, "-o", "none"])
        say("ok" if rc == 0 else "warn", f"Attacker identity re-armed: {role} on {scope.split('/')[-1]}" if rc == 0 else short_error(err))
    end = (now() + dt.timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    rc, out, err = az(["ad", "app", "credential", "reset", "--id", ATT["appId"], "--display-name", "drill",
                       "--end-date", end, "--query", "password", "-o", "tsv"])
    if rc != 0 or not out.strip():
        why = signin_problem(err)
        reason = f"Microsoft Graph asked the presenter to sign in again ({why})" if why else short_error(err)
        ok, detail = attacker_secret_works()
        if not ok:
            say("warn", f"New attacker secret not created: {reason}. The attacker has no working secret ({detail}), so steps 1 and 2 "
                        f"would fail: {LOGIN_FIX}, then Reset drill again.")
            return
        for attempt in range(6):
            rc2, _, err2 = az(["login", "--service-principal", "-u", ATT["appId"], '"--password={}"'.format(ATT["secret"]),
                               "--tenant", ATT["tenant"], "-o", "none"], attacker=True)
            if rc2 == 0:
                break
            time.sleep(10)
        az(["account", "set", "--subscription", SUB], attacker=True)
        say("warn",
            f"New attacker secret not created: {reason}. The existing secret still works and the attacker CLI profile is signed in "
            f"with it, so the drill can run. To rotate it later: {LOGIN_FIX.replace('fix: in PowerShell run ', 'run ')}, then Reset drill."
            if rc2 == 0 else f"New attacker secret not created: {reason}. Attacker login with the existing secret failed: {short_error(err2)}")
        return
    secret = out.strip()
    ATT["secret"] = secret
    json.dump(ATT, open(os.path.join(SECRETS, "attacker.json"), "w", encoding="utf-8"), indent=1)
    for attempt in range(12):
        rc, _, err = az(["login", "--service-principal", "-u", ATT["appId"], f'"--password={secret}"', "--tenant", ATT["tenant"],
                         "-o", "none"], attacker=True)
        if rc == 0:
            break
        time.sleep(10)
    az(["account", "set", "--subscription", SUB], attacker=True)
    say("ok" if rc == 0 else "warn", "Attacker CLI profile signed in with a fresh secret" if rc == 0 else "Attacker login: " + short_error(err))


def cleanup_restores():
    """Delete what earlier drills restored (databases, VMs, disks, NICs). Keeps the clean-room network and staging account."""
    def delete_db(rg, name):
        rc, _, err = az(["mysql", "flexible-server", "delete", "-g", rg, "-n", name, "--yes"], timeout=1800)
        say("ok" if rc == 0 else "warn", f"Deleted restored database {name}" if rc == 0 else f"{name}: {short_error(err)}")

    def delete_vms():
        rc, out, _ = az(["vm", "list", "-g", N["clean"], "--query", q("[].name"), "-o", "json"])
        for vm in (json.loads(out or "[]") if rc == 0 else []):
            rc2, _, err = az(["vm", "delete", "-g", N["clean"], "-n", vm, "--yes"], timeout=1800)
            say("ok" if rc2 == 0 else "warn", f"Deleted restored server {vm}" if rc2 == 0 else f"{vm}: {short_error(err)}")
        types = "['Microsoft.Compute/disks','Microsoft.Network/networkInterfaces','Microsoft.Network/publicIPAddresses','Microsoft.Compute/snapshots']"
        rc, out, _ = az(["resource", "list", "-g", N["clean"], "--query", q(f"[?contains({types}, type)].id"), "-o", "json"])
        ids = json.loads(out or "[]") if rc == 0 else []
        if ids:
            rc3, _, err = az(["resource", "delete", "--ids", *ids], timeout=1800)
            say("ok" if rc3 == 0 else "warn", f"Deleted {len(ids)} leftover disks and network cards" if rc3 == 0 else short_error(err))

    work = []
    for rg in (N["clean"], N["prod"]):
        rc, out, _ = az(["mysql", "flexible-server", "list", "-g", rg, "--query", q(f"[?starts_with(name, '{P}-mysql-clean-')].name"), "-o", "json"])
        work += [(rg, n) for n in (json.loads(out or "[]") if rc == 0 else [])]
    with cf.ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(delete_db, rg, n) for rg, n in work] + [ex.submit(delete_vms)]
        for f in futs:
            f.result()


def reseed_vm():
    script = os.path.join(ROOT, "scripts", "vm-seed.ps1")
    rc, out, err = az(["vm", "run-command", "invoke", "-g", N["prod"], "-n", N["vm"], "--command-id", "RunPowerShellScript",
                       "--scripts", f'"@{script}"', "--query", '"value[0].message"', "-o", "tsv"], timeout=420)
    say("ok" if rc == 0 else "warn", f"Gateway server files restored to baseline: {out.strip()}" if rc == 0 else short_error(err))


def cmd_reset():
    say("step", "Reset the drill: production back on its own database, clean baseline, re-armed attacker, empty clean room.")
    t0 = time.time()
    prev = load_state()
    if prev.get("attack_utc"):  # keep the finished drill for the report page
        drills = os.path.join(ROOT, "warroom", "drills")
        os.makedirs(drills, exist_ok=True)
        stamp = dt.datetime.fromisoformat(prev["attack_utc"]).strftime("%Y%m%d-%H%M%S")
        json.dump(prev, open(os.path.join(drills, f"drill-{stamp}.json"), "w", encoding="utf-8"), indent=1)
    az(["webapp", "start", "-g", N["prod"], "-n", N["web_idc"]])
    rc, err = set_site(N["prod"], N["web_idc"], MYSQL_HOST=fqdn(N["mysql"]), DB_LABEL=LABELS["idc_db"],
                       REGION_LABEL=LABELS["idc_region"], SITE_ROLE="primary", WRITER_ENABLED="true")
    say("ok" if rc == 0 else "warn", f"ESG Portal ({CITY1}) points at the production database again" if rc == 0 else short_error(err))
    with cf.ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(cleanup_restores), ex.submit(cmd_rearm), ex.submit(reseed_vm)]
        if wait_site("idc", N["mysql"]):
            try:
                cmd_seed()
            except Exception as exc:
                say("warn", f"Seed failed: {exc}")
        else:
            say("warn", "ESG Portal did not restart on the production database within 8 minutes")
        for f in futs:
            f.result()
    st = {"phase": "ready", "reset_utc": now().isoformat(), "seeded_utc": load_state().get("seeded_utc")}
    json.dump(st, open(STATE_FILE, "w", encoding="utf-8"), indent=1)
    took = int(time.time() - t0)
    say("step", f"Reset complete in {took // 60} min {took % 60} s. Wait 5 minutes for the attacker's rights to propagate.")


def next_replica_name():
    """A fresh name for a new replica in the second region (never reuse a recently deleted server name)."""
    import re
    m = re.search(r"-sea(\d*)-", N["replica"])
    i = (int(m.group(1)) if m and m.group(1) else 1) + 1
    while True:
        name = f"{P}-mysql-sea{i}-{S}"
        rc, _, _ = az(["mysql", "flexible-server", "show", "-g", N["prod"], "-n", name, "--query", "name", "-o", "tsv"])
        if rc != 0:
            return name
        i += 1


def cmd_failback():
    """After a failover rehearsal: the primary region serves users again and the second region gets a fresh read replica."""
    say("step", f"Fail back: {CITY1} serves users again; {CITY2} becomes a fresh read replica.")
    az(["webapp", "start", "-g", N["prod"], "-n", N["web_idc"]])
    say("ok", f"{CITY1} web tier started")
    role = azj(["mysql", "flexible-server", "show", "-g", N["prod"], "-n", N["replica"], "--query", "replicationRole"])
    replica = N["replica"]
    if role != "Replica":
        old, replica = N["replica"], next_replica_name()
        say("info", f"{old} was promoted; creating a new {CITY2} replica {replica} (about 10-15 minutes)")
        rc, _, err = az(["mysql", "flexible-server", "replica", "create", "--replica-name", replica, "-g", N["prod"],
                         "--source-server", N["mysql"], "--location", CFG.get("drLocation") or "southeastasia", "-o", "none"], timeout=3600)
        if rc != 0:
            say("warn", "Replica creation failed: " + short_error(err))
            return
        az(["mysql", "flexible-server", "update", "-g", N["prod"], "-n", replica, "--tags", *TAGS, "-o", "none"])
        az(["mysql", "flexible-server", "firewall-rule", "create", "-g", N["prod"], "-n", replica, "--rule-name", "AllowAzureServices",
            "--start-ip-address", "0.0.0.0", "--end-ip-address", "0.0.0.0", "-o", "none"])
        cfg = json.load(open(os.path.join(SECRETS, "env.json"), encoding="utf-8-sig"))
        cfg["replicaName"] = replica
        json.dump(cfg, open(os.path.join(SECRETS, "env.json"), "w", encoding="utf-8"), indent=1)
        say("ok", f"New {CITY2} read replica {replica} is replicating from {CITY1}")
        rc, _, err = az(["mysql", "flexible-server", "delete", "-g", N["prod"], "-n", old, "--yes"], timeout=1800)
        say("ok" if rc == 0 else "warn", f"Deleted the promoted server {old}" if rc == 0 else short_error(err))
    rc, err = set_site(N["dr"], N["web_sea"], MYSQL_HOST=fqdn(replica), WRITER_ENABLED="false", SITE_ROLE="standby",
                       DB_LABEL=LABELS["sea_db"], REGION_LABEL=LABELS["sea_region"])
    say("ok" if rc == 0 else "warn", f"{CITY2} web tier back to read-only standby" if rc == 0 else short_error(err))
    st = load_state()
    for k in ("failover_utc", "failover_done_utc", "failover_seconds"):
        st.pop(k, None)
    json.dump(st, open(STATE_FILE, "w", encoding="utf-8"), indent=1)


def cmd_backup_now():
    until = (now() + dt.timedelta(days=6)).strftime("%d-%m-%Y")
    rc, out, err = az(["backup", "protection", "backup-now", "-g", N["backup"], "-v", N["vault"], "-c", N["vm"], "-i", N["vm"],
                       "--backup-management-type", "AzureIaasVM", "--retain-until", until, "--query", "name", "-o", "tsv"])
    say("ok" if rc == 0 else "warn", f"On-demand backup of the gateway server started (job {out.strip()[:8]})" if rc == 0 else short_error(err))


def cmd_check():
    """Pre-demo GO / NO-GO check."""
    say("step", "Pre-demo check")
    results = []

    def res(ok, msg):
        results.append(ok)
        say("ok" if ok else "warn", ("GO   " if ok else "NO-GO ") + msg)

    for w, host in (("idc", N["mysql"]), ("sea", N["replica"])):
        try:
            s = http_json(site_url(w) + "/api/status", timeout=20)
            res(s["health"] == "ok" and s["db"]["host"] == host,
                f"{w}: {s['health']}, db {s['db']['host']}, {s['db'].get('records')} records, files {s['files'].get('total')}, archive {s['archive'].get('count')}")
        except Exception as exc:
            res(False, f"{w}: {exc}")
    try:
        s = http_json(f"https://{CFG['afdHost']}/api/status", timeout=20)
        res(s.get("region") == LABELS["idc_region"], f"Front Door serves {s.get('region')}")
    except Exception as exc:
        res(False, f"Front Door: {exc}")
    try:
        rps = vm_recovery_points()
        age = (now() - rps[0]["dt"]).total_seconds() / 3600 if rps else 999
        res(bool(rps) and age < 30, f"Gateway server: {len(rps)} recovery points, newest {wib(rps[0]['dt']) if rps else '-'} WIB ({age:.1f} h old)")
    except Exception as exc:
        res(False, f"VM recovery points: {exc}")
    rc, out, _ = az(["role", "assignment", "list", "--assignee", ATT["objectId"], "--all", "--query", q("length(@)"), "-o", "tsv"])
    res(rc == 0 and out.strip() == "4", f"Attacker identity has {out.strip() or '?'} of 4 role assignments")
    rc, out, err = az(["group", "show", "-n", N["prod"], "--query", "name", "-o", "tsv"], attacker=True)
    sok, swhy = attacker_secret_works() if rc == 0 else (False, "")
    res(rc == 0 and sok, "Attacker CLI profile signed in (secret verified with Microsoft Entra)" if rc == 0 and sok else
        ("Attacker CLI profile: " + short_error(err) if rc != 0 else f"Attacker CLI profile: its secret was rejected by Microsoft Entra ({swhy})"))
    rc, out, _ = az(["vm", "list", "-g", N["clean"], "--query", q("length(@)"), "-o", "tsv"])
    rc2, out2, _ = az(["mysql", "flexible-server", "list", "-g", N["clean"], "--query", q("length(@)"), "-o", "tsv"])
    res(out.strip() == "0" and out2.strip() == "0", f"Clean room empty ({out.strip()} VMs, {out2.strip()} databases)")
    try:
        ip = my_ip()
        rc, out, _ = az(["mysql", "flexible-server", "firewall-rule", "list", "-g", N["prod"], "-n", N["mysql"], "--query",
                         q("[].startIpAddress"), "-o", "json"])
        say("info", f"Presenter IP {ip}: " + ("allowed on the production database" if ip in (out or "") else
                                               "not on the database firewall (not needed; the drill only uses HTTPS)"))
    except Exception as exc:
        say("info", f"Presenter IP unknown ({exc}); not needed, the drill only uses HTTPS")
    rc, out, err = az(["ad", "app", "credential", "list", "--id", ATT["appId"], "--query", q("length(@)"), "-o", "tsv"])
    if rc == 0:
        say("info", f"Presenter sign-in to Microsoft Graph: OK (the attacker app has {out.strip()} secret(s); step 3 can delete them)")
    else:
        why = signin_problem(err)
        say("warn", (f"Presenter sign-in to Microsoft Graph needs a refresh ({why}). The drill still runs, but step 3 cannot delete "
                     f"the attacker's secret; {LOGIN_FIX}, then Pre-check again.") if why else
            "Presenter sign-in to Microsoft Graph: " + short_error(err))
    st = load_state()
    res(st.get("phase") == "ready", f"War room state: {st.get('phase')}")
    say("step", f"{'GO' if all(results) else 'NO-GO'}: {sum(results)} of {len(results)} checks passed")


def cmd_status():
    for w in ("idc", "sea"):
        try:
            s = http_json(site_url(w) + "/api/status", timeout=10)
            say("info", f"{w}: {s['health']} · {s['db']['host']} · {s['db'].get('records')} records · last {s['db'].get('last_utc')}")
        except Exception as exc:
            say("warn", f"{w}: {exc}")


if __name__ == "__main__":
    c = sys.argv[1] if len(sys.argv) > 1 else "status"
    args = sys.argv[2:]
    fn = {"venue": cmd_venue, "seed": cmd_seed, "attack": cmd_attack, "destroy-backups": cmd_destroy_backups,
          "contain": cmd_contain, "points": cmd_points, "recover": lambda: cmd_recover(args[0]), "wait-restore": cmd_wait_restore,
          "validate": cmd_validate, "switch": cmd_switch, "vm-check": lambda: cmd_vm_check(*(args or ["original"])),
          "vm-job": cmd_vm_job, "failover": cmd_failover, "failback": cmd_failback, "status": cmd_status, "reset": cmd_reset,
          "rearm": cmd_rearm, "backup-now": cmd_backup_now, "check": cmd_check}[c]
    try:
        fn()
    except Exception as exc:
        say("warn", f"{c} failed: {exc}")
        sys.exit(1)
