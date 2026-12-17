"""Tamper-evident audit log: each line stores the hash of the line before it (a hash chain).
Editing, deleting or reordering any past line breaks every hash after it, and `audit-check` says where."""
import hashlib, json
from datetime import datetime, timezone
from . import config as C

GENESIS = "0" * 64


def _hash(entry):
    body = {k: v for k, v in entry.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _last(path):
    if not path.exists():
        return 0, GENESIS
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines:
        return 0, GENESIS
    e = json.loads(lines[-1])
    return e["seq"], e["hash"]


def log(request_id, action, actor, **details):
    C.WORK.mkdir(parents=True, exist_ok=True)
    seq, prev = _last(C.AUDIT_LOG)
    entry = {"seq": seq + 1, "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "request_id": request_id, "actor": actor, "action": action, "details": details, "prev_hash": prev}
    entry["hash"] = _hash(entry)
    with open(C.AUDIT_LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def check(path=None):
    """Return (ok, entries_checked, message)."""
    path = path or C.AUDIT_LOG
    if not path.exists():
        return True, 0, "no audit log yet"
    prev, n = GENESIS, 0
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        e = json.loads(line)
        if e["prev_hash"] != prev:
            return False, n, f"line {n}: chain broken (a line before it was removed, added or reordered)"
        if _hash(e) != e["hash"]:
            return False, n, f"line {n}: contents changed after it was written"
        prev = e["hash"]
    return True, n, "chain intact"


def entries(request_id=None):
    if not C.AUDIT_LOG.exists():
        return []
    out = [json.loads(l) for l in C.AUDIT_LOG.read_text(encoding="utf-8").splitlines()]
    return [e for e in out if request_id is None or e["request_id"] == request_id]
