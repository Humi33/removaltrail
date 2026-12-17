"""The removal workflow: intake -> discover -> dry run -> authorised removal -> verify -> document."""
import csv, hashlib, json, sqlite3
from collections import Counter, defaultdict
from datetime import date, timedelta
import duckdb
from . import audit, config as C, sources, warehouse
from .discover import discover

PLAIN = {  # how locations are described to members
    "crm": "customer database", "warehouse": "data warehouse", "export": "file exports", "broker": "data brokers"}


def case_dir(rid):
    d = C.REQUESTS / rid
    d.mkdir(parents=True, exist_ok=True)
    return d


def _read(rid, name):
    p = case_dir(rid) / name
    if not p.exists():
        raise SystemExit(f"{rid}: {name} not found. Run the earlier step first.")
    return json.loads(p.read_text(encoding="utf-8"))


def _write(rid, name, obj):
    (case_dir(rid) / name).write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=list), encoding="utf-8")


def _sha(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=list).encode()).hexdigest()


# 1. Intake -----------------------------------------------------------------
def intake(rid, actor):
    inbox = {r["request_id"]: r for r in json.loads(C.INBOX.read_text(encoding="utf-8"))}
    if rid not in inbox:
        raise SystemExit(f"{rid} is not in the inbox. Try: python run.py inbox")
    req = {**inbox[rid], "status": "intake", "handler": actor}
    _write(rid, "request.json", req)
    audit.log(rid, "intake", actor, scope=req["scope"], identifiers=sorted(k for k in req if k in (
        "full_name", "email", "dob", "phone", "postcode", "also_known_emails")))
    return req


# 2. Discover ---------------------------------------------------------------
def run_discovery(rid, actor, records=None):
    req = _read(rid, "request.json")
    records = records if records is not None else list(sources.all_records())
    hits, ident = discover(req, records)
    lin = warehouse.lineage()
    matches = [h for h in hits if h["decision"] == "match"]
    review = [h for h in hits if h["decision"] == "review"]
    _write(rid, "discovery.json", {"identity": ident, "matches": matches, "review": review, "lineage": lin})
    by_loc = Counter(h["location"] for h in matches)
    lines = [f"# Discovery for {rid}", "", f"Searched {len(records)} records in {len({r['location'] for r in records})} locations.", "",
             "| Location | Records found | Policy |", "|---|---|---|"]
    lines += [f"| {loc} | {n} | {C.POLICY.get(loc, '?')} |" for loc, n in sorted(by_loc.items())]
    lines += ["", "## Why each record matched", ""]
    lines += [f"- {h['location']} #{h['key']}: {', '.join(h['reasons'])} (pass {h['pass']})" for h in matches]
    lines += ["", "## Needs a human decision (name-only matches, NOT in the removal plan)", ""]
    lines += [f"- {h['location']} #{h['key']}: {h['fields'].get('name')} ({', '.join(h['reasons'])})" for h in review] or ["- none"]
    lines += ["", "## Derived copies (dbt lineage)", ""]
    lines += [f"- {src} feeds: {', '.join(m)}" for src, m in lin.items() if any(
        loc.endswith(src) for loc in by_loc)] or ["- none"]
    (case_dir(rid) / "discovery.md").write_text("\n".join(lines), encoding="utf-8")
    req["status"] = "discovered"
    _write(rid, "request.json", req)
    audit.log(rid, "discover", actor, matches=dict(by_loc), review=len(review),
              identifiers_learned={"emails": len(ident["emails"]), "phones": len(ident["phones"])})
    return matches, review


def review(rid, actor, confirm=None, reject=None):
    """The specialist decides name-only hits. Confirmed ones join the removal plan."""
    disc = _read(rid, "discovery.json")
    q = disc["review"]
    pick = lambda ids: [q[i - 1] for i in ids if 1 <= i <= len(q)]
    for h in pick(confirm or []):
        h.update(decision="match", reasons=h["reasons"] + [f"confirmed by {actor}"])
        disc["matches"].append(h)
    gone = {(h["location"], h["key"]) for h in pick((confirm or []) + (reject or []))}
    disc["review"] = [h for h in q if (h["location"], h["key"]) not in gone]
    _write(rid, "discovery.json", disc)
    if confirm or reject:
        audit.log(rid, "review_decision", actor,
                  confirmed=[f"{h['location']}#{h['key']}" for h in pick(confirm or [])],
                  rejected=[f"{h['location']}#{h['key']}" for h in pick(reject or [])])
    return disc["review"] if not (confirm or reject) else q


# 3. Dry run ----------------------------------------------------------------
def plan(rid, actor):
    disc = _read(rid, "discovery.json")
    actions = defaultdict(list)
    for h in disc["matches"]:
        actions[(h["location"], C.POLICY.get(h["location"], "review"))].append(h["key"])
    plan = {"request_id": rid, "actions": [{"location": l, "action": a, "keys": sorted(k, key=str)}
                                           for (l, a), k in sorted(actions.items())]}
    plan["plan_hash"] = _sha(plan["actions"])
    _write(rid, "plan.json", plan)
    lines = [f"# Removal plan for {rid} (DRY RUN: nothing changed yet)", "", "| Location | Action | Records |", "|---|---|---|"]
    lines += [f"| {a['location']} | {a['action']} | {len(a['keys'])} |" for a in plan["actions"]]
    lines += ["", f"Plan fingerprint: `{plan['plan_hash'][:16]}`",
              "", f"To carry it out: `python run.py remove {rid} --execute --approver \"Your Name\"`"]
    (case_dir(rid) / "plan.md").write_text("\n".join(lines), encoding="utf-8")
    req = _read(rid, "request.json")
    req["status"] = "planned"
    _write(rid, "request.json", req)
    audit.log(rid, "dry_run", actor, plan_hash=plan["plan_hash"],
              summary={f"{a['location']}:{a['action']}": len(a["keys"]) for a in plan["actions"]})
    return plan


# 4. Authorised removal -----------------------------------------------------
def _sql_apply(con, table, keycol, action, keys, param="?"):
    ph = ",".join([param] * len(keys))
    if action == "delete":
        con.execute(f"DELETE FROM {table} WHERE CAST({keycol} AS VARCHAR) IN ({ph})", keys)
    elif action == "anonymise":   # orders: finance keeps amount and date, personal fields go
        con.execute(f"UPDATE {table} SET ship_name='[removed]', ship_postcode=NULL, customer_id=NULL "
                    f"WHERE CAST({keycol} AS VARCHAR) IN ({ph})", keys)


def _csv_delete(path, keys):
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        return 0
    keep = [r for r in rows if r["row_id"] not in set(keys)]
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(keep)
    return len(rows) - len(keep)


def _append_csv(path, row):
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)


def execute(rid, approver, today=None):
    p = _read(rid, "plan.json")
    if _sha(p["actions"]) != p["plan_hash"]:
        raise SystemExit("plan.json was edited after the dry run. Run the dry run again.")
    logged = [e for e in audit.entries(rid) if e["action"] == "dry_run"]
    if not logged or logged[-1]["details"]["plan_hash"] != p["plan_hash"]:
        raise SystemExit("This plan has no matching dry run in the audit log. Run the dry run again.")
    today = today or date.today()
    keycols = {**{t: s[0] for t, s in sources.CRM.items()}}
    crm = sqlite3.connect(C.CRM_DB)
    wh = duckdb.connect(str(C.WAREHOUSE))
    done, needs_rebuild = [], False
    disc = _read(rid, "discovery.json")
    for a in p["actions"]:
        loc, act, keys = a["location"], a["action"], a["keys"]
        system = loc.split(".")[0]
        if system == "crm" and act in ("delete", "anonymise"):
            t = loc.split(".")[1]
            _sql_apply(crm, t, keycols[t], act, keys)
        elif system == "warehouse" and act in ("delete", "anonymise"):
            t = loc.split(".")[-1]
            _sql_apply(wh, f"raw.{t}", keycols[t], act, keys)
            needs_rebuild = True
        elif system == "export" and act == "delete":
            _csv_delete(C.EXPORTS / loc.split(".", 1)[1], keys)
        elif act == "retain":
            for k in keys:
                _append_csv(C.EXCEPTIONS, {"request_id": rid, "location": loc, "key": k,
                                           "reason": C.RETAIN_REASON.get(loc, "retention rule"),
                                           "follow_up": (today + timedelta(days=180)).isoformat(), "logged_by": approver})
        elif act == "optout":
            listings = [h for h in disc["matches"] if h["location"] == loc]
            for broker in sorted({h["fields"]["broker"] for h in listings}):
                ids = [h["fields"]["listing_id"] for h in listings if h["fields"]["broker"] == broker]
                _append_csv(C.BROKER_TRACKER, {"request_id": rid, "broker": broker, "listing_ids": " ".join(ids),
                                               "status": "opt-out drafted", "drafted_on": today.isoformat(),
                                               "submitted_on": "", "recheck_on": "", "note": ""})
        elif act == "rebuild":
            needs_rebuild = True
        done.append({"location": loc, "action": act, "records": len(keys)})
        audit.log(rid, f"remove:{act}", approver, location=loc, keys=keys)
    crm.commit()
    crm.close()
    wh.close()
    if needs_rebuild:
        warehouse.build()
        audit.log(rid, "rebuild_derived_tables", approver, tool="dbt build")
    req = _read(rid, "request.json")
    req.update(status="removed", approved_by=approver)
    _write(rid, "request.json", req)
    _write(rid, "execution.json", {"approved_by": approver, "plan_hash": p["plan_hash"], "done": done})
    return done


# 5. Verify -----------------------------------------------------------------
def verify(rid, actor):
    req = _read(rid, "request.json")
    disc = _read(rid, "discovery.json")
    p = _read(rid, "plan.json")
    records = list(sources.all_records())
    present = {(r["location"], r["key"]): r for r in records}
    # (a) every planned delete/anonymise key really changed
    still = []
    for a in p["actions"]:
        for k in a["keys"]:
            r = present.get((a["location"], k))
            if a["action"] == "delete" and r:
                still.append((a["location"], k, "row still there"))
            if a["action"] == "anonymise" and r and set(r["fields"]) & {"name", "email", "phone", "postcode"}:
                if r["fields"].get("name") != "[removed]":
                    still.append((a["location"], k, "personal fields still filled"))
    # (b) search again from scratch, using every identifier we learned
    seed = {**req, "also_known_emails": sorted(set(disc["identity"]["emails"])), "city": disc["identity"].get("city")}
    hits, _ = discover(seed, records)
    residual, expected = [], []
    for h in hits:
        if h["decision"] != "match":
            continue
        pol = C.POLICY.get(h["location"])
        (expected if pol in ("retain", "optout") else residual).append(h)
    ok = not still and not residual
    lines = [f"# Verification for {rid}", "", f"Result: **{'PASS: nothing left in scope' if ok else 'RESIDUAL DATA FOUND'}**", "",
             f"- Planned changes not applied: {len(still)}",
             f"- New search, records still found where they should be gone: {len(residual)}",
             f"- Records kept on purpose (exceptions / broker opt-outs pending): {len(expected)}", ""]
    lines += [f"- STILL PRESENT {l} #{k}: {why}" for l, k, why in still]
    lines += [f"- RESIDUAL {h['location']} #{h['key']}: {', '.join(h['reasons'])}" for h in residual]
    lines += [f"- expected {h['location']} #{h['key']} ({C.POLICY.get(h['location'])})" for h in expected]
    (case_dir(rid) / "verification.md").write_text("\n".join(lines), encoding="utf-8")
    req["status"] = "verified" if ok else "residual found"
    _write(rid, "request.json", req)
    _write(rid, "verification.json", {"ok": ok, "not_applied": still,
                                      "residual": [[h["location"], h["key"]] for h in residual],
                                      "expected": [[h["location"], h["key"]] for h in expected]})
    audit.log(rid, "verify", actor, ok=ok, not_applied=len(still), residual=len(residual), expected=len(expected))
    return ok, still, residual, expected


# 6. Letters ----------------------------------------------------------------
def letters(rid, actor, today=None):
    today = today or date.today()
    req = _read(rid, "request.json")
    ex = _read(rid, "execution.json")
    first = req["full_name"].split()[0]
    by_sys = Counter()
    kept, brokers = 0, []
    for d in ex["done"]:
        if d["action"] in ("delete", "anonymise"):
            by_sys[PLAIN[d["location"].split(".")[0]]] += d["records"]
        elif d["action"] == "retain":
            kept += d["records"]
    if C.BROKER_TRACKER.exists():
        with open(C.BROKER_TRACKER, newline="", encoding="utf-8") as fh:
            brokers = [r for r in csv.DictReader(fh) if r["request_id"] == rid]
    m = [f"Subject: Your data removal request {rid}: update", "", f"Dear {first},", "",
         f"Thank you for your request of {req['received']}. Here is what we have done so far.", "",
         "**Removed or anonymised**", ""]
    m += [f"- {n} record(s) in our {s}" for s, n in by_sys.items()]
    m += ["", "Where we must keep an order for accounting, we removed your name and address and kept only the amount and date.", ""]
    if kept:
        m += ["**Kept for now, and why**", "",
              f"- {kept} record(s) in a finance backup that is under a legal hold. It is locked and not used. "
              "We have logged it and will delete it when the hold ends.", ""]
    if brokers:
        m += ["**Data brokers**", ""]
        m += [f"- {b['broker']}: we are sending an opt-out request. We will check again that your listing has gone." for b in brokers]
        m += [""]
    m += [f"We searched again after the removal to check nothing was missed. Your reference is {rid}.", "",
          "Kind regards,", "Data Removal Team, Northwind Loyalty Ltd (fictional)"]
    (case_dir(rid) / "member_update.md").write_text("\n".join(m), encoding="utf-8")
    contacts = {b["broker"]: b for b in C.BROKERS}
    for b in brokers:
        info = contacts[b["broker"]]
        txt = [f"To: {info['optout_contact']}", f"Subject: Opt-out and erasure request, listings {b['listing_ids']}", "",
               "Dear Privacy Team,", "",
               f"We act for our member {req['full_name']}, who asks you to remove the following listing(s) from "
               f"{b['broker']} and to stop processing their personal data (UK GDPR Articles 17 and 21):", "",
               f"- Listing ID(s): {b['listing_ids']}", "",
               "Please confirm within one month that the listing(s) have been removed and will not be re-published "
               "from another source. Our member's signed authority is attached.", "",
               f"Our reference: {rid}", "", "Kind regards,", "Data Removal Team, Northwind Loyalty Ltd (fictional)"]
        (case_dir(rid) / f"broker_optout_{b['broker'].split()[0].lower()}.md").write_text("\n".join(txt), encoding="utf-8")
    audit.log(rid, "letters_drafted", actor, member_update=True, broker_letters=len(brokers))
    return len(brokers)
