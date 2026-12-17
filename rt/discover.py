"""Find every record that belongs to the person in a removal request."""
from datetime import date
from . import normalize as N

NAME_OK = 85        # name similarity needed when backed by date of birth / postcode / city+age
NAME_REVIEW = 90    # name-only hits at or above this go to a human review list, not the removal plan


def identity(req):
    return {"name": req["full_name"],
            "emails": {N.email(e) for e in [req.get("email")] + req.get("also_known_emails", []) if N.email(e)},
            "phones": {N.phone(req.get("phone"))} - {""},
            "dob": req.get("dob"), "postcode": N.postcode(req.get("postcode")),
            "city": req.get("city"), "customer_ids": set()}


def _age_ok(age_range, dob):
    if not (age_range and dob):
        return False
    lo, hi = map(int, age_range.split("-"))
    return lo <= date.today().year - int(dob[:4]) <= hi


def score(rec, ident):
    """Return (decision, reasons). decision is 'match', 'review' or None."""
    f, why = rec["fields"], []
    if f.get("email") and N.email(f["email"]) in ident["emails"]:
        why.append("email")
    if f.get("phone") and N.phone(f["phone"]) in ident["phones"]:
        why.append("phone")
    sim = N.name_similarity(ident["name"], f["name"]) if f.get("name") else 0
    if f.get("dob") and f["dob"] == ident["dob"]:
        why.append("dob")
    if f.get("postcode") and N.postcode(f["postcode"]) == ident["postcode"]:
        why.append("postcode")
    if rec.get("customer_id") is not None and str(rec["customer_id"]) in ident["customer_ids"]:
        why.append("linked customer_id")
    city_age = f.get("city") and f["city"] == ident.get("city") and _age_ok(f.get("age_range"), ident["dob"])
    strong = {"email", "phone", "linked customer_id"} & set(why)
    if strong:
        return "match", why + ([f"name {sim:.0f}"] if sim else [])
    if sim >= NAME_OK and {"dob", "postcode"} & set(why):
        return "match", why + [f"name {sim:.0f}"]
    if sim >= NAME_OK and city_age:
        return "match", ["name %.0f" % sim, "city", "age range", "probable"]
    conflict = (f.get("dob") and f["dob"] != ident["dob"]) or \
        (f.get("phone") and N.phone(f["phone"]) and N.phone(f["phone"]) not in ident["phones"]) or \
        (f.get("postcode") and N.postcode(f["postcode"]) != ident["postcode"])
    if sim >= NAME_REVIEW and not conflict:
        return "review", [f"name {sim:.0f} only, nothing contradicts it"]
    return None, why


def discover(req, records, expand=True):
    """Two passes: pass 2 adds emails/phones/customer ids learned from pass-1 matches."""
    ident = identity(req)
    hits = {}
    for p in (1, 2) if expand else (1,):
        for rec in records:
            decision, why = score(rec, ident)
            old = hits.get((rec["location"], rec["key"]))
            if decision and not (old and old["decision"] == "match"):
                hits[(rec["location"], rec["key"])] = {**rec, "decision": decision, "reasons": why, "pass": p}
        # learn from confident matches
        for h in hits.values():
            if h["decision"] != "match" or "probable" in h["reasons"]:
                continue  # learn only from hard evidence, so one wrong fuzzy match can't snowball
            f = h["fields"]
            if f.get("email"):
                ident["emails"].add(N.email(f["email"]))
            if f.get("phone") and N.phone(f["phone"]):
                ident["phones"].add(N.phone(f["phone"]))
            if h["location"].endswith("customers") or h["location"].endswith("mart_customer_360"):
                ident["customer_ids"].add(h["key"])
                ident["city"] = ident["city"] or f.get("city")
    return sorted(hits.values(), key=lambda h: (h["location"], h["key"])), ident
