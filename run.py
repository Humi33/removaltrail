"""RemovalTrail: a traceable data-removal workflow on a synthetic data estate.

Run on Windows Git Bash / UCRT64 as:  .venv/Scripts/python.exe run.py <command>
"""
import argparse, json, sys
from datetime import date

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")   # Windows consoles and Azerbaijani letters

from rt import audit, brokers, config as C, evaluate, workflow


def cmd_setup(a):
    info = evaluate.setup()
    print(f"Built estate: {info['people']} fictional people, {info['requests']} requests in the inbox.")
    print("Next: python run.py inbox")


def cmd_inbox(a):
    for r in json.loads(C.INBOX.read_text(encoding="utf-8")):
        print(f"{r['request_id']}  received {r['received']}  {r['full_name']}")


def cmd_intake(a):
    r = workflow.intake(a.request, a.actor)
    print(json.dumps({k: v for k, v in r.items()}, indent=2, ensure_ascii=False))
    print(f"\nNext: python run.py discover {a.request}")


def cmd_discover(a):
    m, rev = workflow.run_discovery(a.request, a.actor)
    print(f"{len(m)} records matched, {len(rev)} need a human decision.")
    print(f"Details: work/requests/{a.request}/discovery.md")
    print(f"Next: python run.py remove {a.request}   (dry run)")


def cmd_review(a):
    ids = lambda s: [int(x) for x in s.split(",")] if s else []
    if a.confirm or a.reject:
        workflow.review(a.request, a.actor, ids(a.confirm), ids(a.reject))
        print("Saved. Run the dry run again: python run.py remove", a.request)
        return
    q = workflow.review(a.request, a.actor)
    if not q:
        print("Review queue is empty.")
    for i, h in enumerate(q, 1):
        f = h["fields"]
        print(f"{i:>3}. {h['location']} #{h['key']}: {f.get('name')} | {f.get('email', '')} {f.get('phone', '')}")
    if q:
        print(f"\nConfirm the member's records:  python run.py review {a.request} --confirm 1,3")
        print(f"Reject the rest:               python run.py review {a.request} --reject 2,4")


def cmd_remove(a):
    if not a.execute:
        p = workflow.plan(a.request, a.actor)
        for x in p["actions"]:
            print(f"  {x['action']:<9} {len(x['keys']):>3}  {x['location']}")
        print(f"\nDRY RUN only: nothing changed. Plan: work/requests/{a.request}/plan.md")
        print(f'To carry it out: python run.py remove {a.request} --execute --approver "Your Name"')
        return
    if not a.approver:
        sys.exit("--execute needs --approver \"Name\" (the person authorising the removal).")
    for d in workflow.execute(a.request, a.approver):
        print(f"  {d['action']:<9} {d['records']:>3}  {d['location']}")
    print(f"\nDone. Next: python run.py verify {a.request}")


def cmd_verify(a):
    ok, still, residual, expected = workflow.verify(a.request, a.actor)
    print("PASS: nothing left in scope." if ok else f"RESIDUAL: {len(still)} not applied, {len(residual)} still found.")
    print(f"{len(expected)} kept on purpose (exception or broker opt-out). Details: work/requests/{a.request}/verification.md")
    print(f"Next: python run.py letters {a.request}")


def cmd_letters(a):
    n = workflow.letters(a.request, a.actor)
    print(f"Drafted member update + {n} broker opt-out letter(s) in work/requests/{a.request}/")


def cmd_brokers(a):
    if a.action == "submitted":
        print("Re-check on", brokers.mark_submitted(a.request, a.broker, a.actor))
    elif a.action == "recheck":
        today = date.fromisoformat(a.today) if a.today else date.today()
        rows = brokers.recheck(a.actor, today)
        print(f"{len(rows)} opt-out(s) were due on {today}.")
        for r in rows:
            print(f"  {r['request_id']}  {r['broker']:<18} {r['status']:<22} next check {r['recheck_on']}")
    else:
        for r in brokers.table():
            print(f"{r['request_id']}  {r['broker']:<18} {r['status']:<22} listings {r['listing_ids']:<12} re-check {r['recheck_on'] or '-'}")


def cmd_audit(a):
    ok, n, msg = audit.check()
    print(f"{'OK' if ok else 'TAMPERED'}: {n} entries checked, {msg}")
    if a.request:
        for e in audit.entries(a.request):
            print(f"  #{e['seq']} {e['ts']} {e['actor']:<10} {e['action']}")


def cmd_demo(a):
    cmd_setup(a)
    rid = "REQ-002"
    ns = argparse.Namespace(request=rid, actor=a.actor, execute=False, approver=None)
    for step in (cmd_intake, cmd_discover, cmd_remove):
        print(f"\n=== {step.__name__[4:]} ===")
        step(ns)
    print("\n=== remove --execute ===")
    cmd_remove(argparse.Namespace(request=rid, actor=a.actor, execute=True, approver=a.actor))
    for step in (cmd_verify, cmd_letters):
        print(f"\n=== {step.__name__[4:]} ===")
        step(ns)
    print("\n=== audit ===")
    cmd_audit(ns)


def cmd_evaluate(a):
    r = evaluate.run()
    print((C.RESULTS / "results.md").read_text(encoding="utf-8"))
    print("Saved results/results.md and results/results.json")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--actor", default="analyst", help="your name for the audit log")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("setup", help="build a fresh synthetic estate (wipes work/)")
    sub.add_parser("inbox", help="list removal requests")
    for name in ("intake", "discover", "verify", "letters"):
        sub.add_parser(name).add_argument("request")
    rv = sub.add_parser("review", help="decide name-only hits")
    rv.add_argument("request")
    rv.add_argument("--confirm")
    rv.add_argument("--reject")
    r = sub.add_parser("remove", help="dry run by default; add --execute --approver NAME to apply")
    r.add_argument("request")
    r.add_argument("--execute", action="store_true")
    r.add_argument("--approver")
    b = sub.add_parser("brokers", help="show tracker | submitted REQ BROKER | recheck [--today YYYY-MM-DD]")
    b.add_argument("action", nargs="?", choices=["show", "submitted", "recheck"], default="show")
    b.add_argument("request", nargs="?")
    b.add_argument("broker", nargs="?")
    b.add_argument("--today")
    sub.add_parser("audit", help="check the audit log chain").add_argument("request", nargs="?")
    sub.add_parser("demo", help="setup + one request end to end")
    sub.add_parser("evaluate", help="run all 20 requests and measure against the answer key")
    a = ap.parse_args()
    globals()[f"cmd_{a.cmd}"](a)


if __name__ == "__main__":
    main()
