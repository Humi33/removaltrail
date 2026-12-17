"""Measure the workflow against the answer key on all 20 inbox requests.

Discovery: precision and recall of record discovery (full method vs. a naive baseline).
Removal:   residual rate (subject records still holding personal data after removal and
           verification) and collateral damage (other people's records changed).
"""
import json, shutil
from collections import defaultdict
from datetime import date, timedelta
from . import audit, brokers, config as C, generate, sources, warehouse, workflow
from .discover import discover
from . import normalize as N

ACTOR = "evaluate"


def setup():
    if C.WORK.exists():
        shutil.rmtree(C.WORK)
    info = generate.build()
    warehouse.load_raw()
    warehouse.build()
    return info


def baseline(req, records):
    """What a hurried manual search does: exact email or exact full name."""
    e, n = (req.get("email") or "").lower(), req["full_name"].lower()
    out = []
    for r in records:
        f = r["fields"]
        if (f.get("email") or "").lower() == e or (f.get("name") or "").lower() == n:
            out.append((r["location"], r["key"]))
    return out


def prf(found, truth_keys):
    found, truth_keys = set(found), set(truth_keys)
    tp = len(found & truth_keys)
    return tp, len(found - truth_keys), len(truth_keys - found)


def _has_pii(rec):
    f = rec["fields"]
    return bool({"email", "phone", "postcode", "dob"} & set(f)) or (f.get("name") not in (None, "[removed]"))


def run():
    info = setup()
    truth = json.loads(C.TRUTH.read_text(encoding="utf-8"))
    owner = {tuple(k.split("|", 1)): pid for k, pid in truth["records"].items()}
    subjects = truth["subjects"]
    inbox = json.loads(C.INBOX.read_text(encoding="utf-8"))
    records = list(sources.all_records())
    keyset = {(r["location"], r["key"]) for r in records}
    owner = {k: v for k, v in owner.items() if k in keyset}

    totals = defaultdict(lambda: [0, 0, 0])
    per_loc = defaultdict(lambda: [0, 0, 0])
    review_true = review_all = 0
    review_keys = set()
    for req in inbox:
        pid = subjects[req["request_id"]]
        tk = [k for k, v in owner.items() if v == pid]
        hits, _ = discover(req, records)
        full = [(h["location"], h["key"]) for h in hits if h["decision"] == "match"]
        rev = [(h["location"], h["key"]) for h in hits if h["decision"] == "review"]
        review_all += len(rev)
        review_true += sum(owner.get(k) == pid for k in rev)
        review_keys |= set(rev)
        one, _ = discover(req, records, expand=False)
        variants = {"full": full, "no_expansion": [(h["location"], h["key"]) for h in one if h["decision"] == "match"],
                    "baseline": baseline(req, records)}
        for name, found in variants.items():
            for i, v in enumerate(prf(found, tk)):
                totals[name][i] += v
        for loc in {k[0] for k in tk} | {k[0] for k in full}:
            for i, v in enumerate(prf([k for k in full if k[0] == loc], [k for k in tk if k[0] == loc])):
                per_loc[loc][i] += v

    # Removal on every request, then check the estate against the answer key.
    before = {(r["location"], r["key"]): r for r in records}
    verify_flags = 0
    for req in inbox:
        rid = req["request_id"]
        workflow.intake(rid, ACTOR)
        workflow.run_discovery(rid, ACTOR)
        workflow.plan(rid, ACTOR)
        workflow.execute(rid, approver=ACTOR)
        ok, *_ = workflow.verify(rid, ACTOR)
        verify_flags += not ok
        workflow.letters(rid, ACTOR)
    after = {(r["location"], r["key"]): r for r in sources.all_records()}
    subj_pids = set(subjects.values())
    removable = {l for l, p in C.POLICY.items() if p in ("delete", "anonymise", "rebuild")}
    in_scope = [k for k, v in owner.items() if v in subj_pids and k[0] in removable]
    residual = [k for k in in_scope if k in after and _has_pii(after[k])]
    residual_in_review = [k for k in residual if k in review_keys]
    retained = [k for k, v in owner.items() if v in subj_pids and C.POLICY.get(k[0]) == "retain" and k in after]
    others = [k for k, v in owner.items() if v not in subj_pids and k[0] in removable]
    collateral = [k for k in others if k not in after or (not _has_pii(after[k]) and _has_pii(before[k]))]

    # Broker follow-up: submit every opt-out, one broker complies, re-check later.
    for row in brokers.table():
        brokers.mark_submitted(row["request_id"], row["broker"], ACTOR, on=date(2026, 12, 17))
    complied = [r for r in brokers.table() if r["broker"] == "PeopleLookup Demo"]
    brokers.broker_removed_listing([i for r in complied for i in r["listing_ids"].split()])
    rechecked = brokers.recheck(ACTOR, today=date(2027, 4, 1))

    # Tamper test on a copy of the audit log.
    ok_before = audit.check()
    copy = C.WORK / "audit_log_tampered.jsonl"
    lines = C.AUDIT_LOG.read_text(encoding="utf-8").splitlines()
    e = json.loads(lines[5])
    e["actor"] = "someone else"
    lines[5] = json.dumps(e, ensure_ascii=False)
    copy.write_text("\n".join(lines) + "\n", encoding="utf-8")
    ok_tampered = audit.check(copy)
    copy.unlink()

    def pr(t):
        tp, fp, fn = t
        return round(100 * tp / max(tp + fp, 1), 1), round(100 * tp / max(tp + fn, 1), 1)

    res = {"estate": info, "records_searched": len(records),
           "discovery": {n: {"tp": t[0], "fp": t[1], "fn": t[2], "precision": pr(t)[0], "recall": pr(t)[1]}
                         for n, t in totals.items()},
           "per_location": {l: {"tp": t[0], "fp": t[1], "fn": t[2], "precision": pr(t)[0], "recall": pr(t)[1]}
                            for l, t in sorted(per_loc.items())},
           "review_queue": {"items": review_all, "actually_subject": review_true},
           "removal": {"in_scope_records": len(in_scope), "residual": len(residual),
                       "residual_rate_pct": round(100 * len(residual) / max(len(in_scope), 1), 1),
                       "residual_sitting_in_review_queue": len(residual_in_review),
                       "residual_by_location": {l: sum(1 for k in residual if k[0] == l) for l in {k[0] for k in residual}},
                       "retained_under_exception": len(retained),
                       "other_people_records_in_scope": len(others), "collateral_changed": len(collateral),
                       "requests_flagged_by_verify": verify_flags},
           "brokers": {"optouts": len(brokers.table()),
                       "rechecked": len(rechecked),
                       "confirmed_down": sum(r["status"].startswith("removed") for r in rechecked),
                       "still_listed": sum(r["status"] == "still listed" for r in rechecked)},
           "audit": {"entries": ok_before[1], "intact": ok_before[0],
                     "tamper_detected": not ok_tampered[0], "tamper_message": ok_tampered[2]}}
    C.RESULTS.mkdir(exist_ok=True)
    (C.RESULTS / "results.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    (C.RESULTS / "results.md").write_text(render(res), encoding="utf-8")
    return res


def render(r):
    d, m = r["discovery"], r["removal"]
    L = ["# RemovalTrail results", "",
         f"Synthetic estate: {r['estate']['people']} fictional people, {r['records_searched']} records in 14 locations, "
         f"{r['estate']['requests']} removal requests.", "",
         "## Record discovery (all 20 requests pooled)", "",
         "| Method | Precision | Recall | Found correctly | Wrong person | Missed |", "|---|---|---|---|---|---|"]
    names = {"baseline": "Exact email or exact name (manual-style search)",
             "no_expansion": "Fuzzy matching, one pass", "full": "Fuzzy matching + identifier expansion (RemovalTrail)"}
    for k in ("baseline", "no_expansion", "full"):
        v = d[k]
        L.append(f"| {names[k]} | {v['precision']}% | {v['recall']}% | {v['tp']} | {v['fp']} | {v['fn']} |")
    L += ["", f"Name-only hits sent to a human instead of auto-removed: {r['review_queue']['items']} "
          f"({r['review_queue']['actually_subject']} were really the member).", "",
          "## Removal and verification", "", "| Measure | Value |", "|---|---|",
          f"| Member records in removable scope | {m['in_scope_records']} |",
          f"| Still holding personal data afterwards (residual) | {m['residual']} ({m['residual_rate_pct']}%) |",
          f"| Of those, shown to the specialist in the review queue | {m['residual_sitting_in_review_queue']} |",
          f"| Kept on purpose under a logged exception (legal hold) | {m['retained_under_exception']} |",
          f"| Other people's records changed by mistake | {m['collateral_changed']} of {m['other_people_records_in_scope']} |",
          f"| Requests where re-verification flagged leftovers | {m['requests_flagged_by_verify']} |",
          f"| Broker opt-outs tracked / re-checked / confirmed down / still listed | {r['brokers']['optouts']} / "
          f"{r['brokers']['rechecked']} / {r['brokers']['confirmed_down']} / {r['brokers']['still_listed']} |",
          f"| Audit log entries / chain intact / edit detected | {r['audit']['entries']} / {r['audit']['intact']} / "
          f"{r['audit']['tamper_detected']} |", ""]
    if m["residual_by_location"]:
        L += ["Residual by location: " + ", ".join(f"{k} {v}" for k, v in sorted(m["residual_by_location"].items())), ""]
    L += ["## Discovery by location (RemovalTrail method)", "", "| Location | Precision | Recall | Missed |", "|---|---|---|---|"]
    L += [f"| {l} | {v['precision']}% | {v['recall']}% | {v['fn']} |" for l, v in r["per_location"].items()]
    return "\n".join(L) + "\n"
