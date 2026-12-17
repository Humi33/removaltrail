"""Broker opt-out tracker: who we wrote to, when, and when to check the listing stayed down."""
import csv
from datetime import date, timedelta
from . import audit, config as C


def _load():
    if not C.BROKER_TRACKER.exists():
        return []
    with open(C.BROKER_TRACKER, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _save(rows):
    with open(C.BROKER_TRACKER, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def mark_submitted(rid, broker, actor, on=None):
    on = on or date.today()
    days = {b["broker"]: b["recheck_days"] for b in C.BROKERS}[broker]
    rows = _load()
    hit = [r for r in rows if r["request_id"] == rid and r["broker"] == broker]
    if not hit:
        raise SystemExit(f"No tracker row for {rid} / {broker}.")
    for r in hit:
        r.update(status="submitted", submitted_on=on.isoformat(), recheck_on=(on + timedelta(days=days)).isoformat())
    _save(rows)
    audit.log(rid, "broker_optout_submitted", actor, broker=broker, recheck_on=hit[0]["recheck_on"])
    return hit[0]["recheck_on"]


def recheck(actor, today=None):
    """For every opt-out whose re-check date has come, look at the broker's listings again."""
    today = today or date.today()
    with open(C.BROKER_LISTINGS, newline="", encoding="utf-8") as fh:
        live = {r["listing_id"] for r in csv.DictReader(fh)}
    rows, out = _load(), []
    for r in rows:
        if r["status"] not in ("submitted", "still listed") or not r["recheck_on"] or r["recheck_on"] > today.isoformat():
            continue
        left = [i for i in r["listing_ids"].split() if i in live]
        days = {b["broker"]: b["recheck_days"] for b in C.BROKERS}[r["broker"]]
        if left:
            r.update(status="still listed", recheck_on=(today + timedelta(days=14)).isoformat(),
                     note=f"{today}: still listed ({' '.join(left)}); chase broker")
        else:
            r.update(status="removed - monitoring", recheck_on=(today + timedelta(days=days)).isoformat(),
                     note=f"{today}: listing gone; check again for re-listing")
        audit.log(r["request_id"], "broker_recheck", actor, broker=r["broker"], status=r["status"])
        out.append(r)
    if rows:
        _save(rows)
    return out


def broker_removed_listing(listing_ids):
    """Demo helper: pretend the broker acted on our letter by taking the listing down."""
    with open(C.BROKER_LISTINGS, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    keep = [r for r in rows if r["listing_id"] not in set(listing_ids)]
    with open(C.BROKER_LISTINGS, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(keep)
    return len(rows) - len(keep)


def table():
    return _load()
