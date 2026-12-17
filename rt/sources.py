"""Read every location in the estate as uniform records: (location, key, fields, link)."""
import csv, sqlite3
import duckdb
from . import config as C

CRM = {  # table: (key column, name expr, email col, phone col, dob col, postcode col, city col)
    "customers": ("customer_id", "first_name || ' ' || last_name", "email", "phone", "dob", "postcode", "city"),
    "orders": ("order_id", "ship_name", None, None, None, "ship_postcode", None),
    "support_tickets": ("ticket_id", "contact_name", "contact_email", None, None, None, None),
    "marketing_contacts": ("contact_id", "full_name", "email", "phone", None, None, None),
}
MARTS = {
    "mart_customer_360": ("customer_id", "full_name", "email", "phone", "dob", None, "city"),
    "mart_marketing_audience": ("audience_key", "full_name", "email", "phone", None, None, None),
}
CSVS = {  # file: (name col, email col, phone col, dob col, postcode col)
    "newsletter_export.csv": ("first_name", "email", None, None, None),
    "partner_feed.csv": ("full_name", None, "phone", None, "postcode"),
    "archive/backup_2025_q4.csv": ("name", "email", None, "dob", None),
}
FIELDS = ("name", "email", "phone", "dob", "postcode", "city")


def _sql_records(cur, location, spec, link_col):
    key, *exprs = spec
    sel = ", ".join([key] + [e or "NULL" for e in exprs] + [link_col or "NULL"])
    for row in cur.execute(f"SELECT {sel} FROM {location.split('.', 1)[1]}").fetchall():
        rec = dict(zip(FIELDS, row[1:7]))
        yield {"location": location, "key": str(row[0]), "fields": {k: v for k, v in rec.items() if v},
               "customer_id": row[7]}


def all_records(include_brokers=True):
    con = sqlite3.connect(C.CRM_DB)
    for t, spec in CRM.items():
        link = "customer_id" if t in ("orders", "support_tickets", "customers") else None
        yield from _sql_records(con, f"crm.{t}", spec, link)
    con.close()
    wh = duckdb.connect(str(C.WAREHOUSE))
    for t, spec in CRM.items():
        link = "customer_id" if t in ("orders", "support_tickets", "customers") else None
        yield from _sql_records(wh, f"warehouse.raw.{t}", spec, link)
    for t, spec in MARTS.items():
        link = "customer_id" if t == "mart_customer_360" else None
        yield from _sql_records(wh, f"warehouse.main.{t}", spec, link)
    wh.close()
    for f, (n, e, p, d, pc) in CSVS.items():
        with open(C.EXPORTS / f, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                rec = {"name": r.get(n), "email": r.get(e) if e else None, "phone": r.get(p) if p else None,
                       "dob": r.get(d) if d else None, "postcode": r.get(pc) if pc else None}
                yield {"location": f"export.{f}", "key": r["row_id"], "fields": {k: v for k, v in rec.items() if v},
                       "customer_id": r.get("customer_id")}
    if include_brokers:
        with open(C.BROKER_LISTINGS, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                rec = {"name": r["full_name"], "phone": r["phone"], "city": r["city"], "age_range": r["age_range"],
                       "broker": r["broker"], "listing_id": r["listing_id"]}
                yield {"location": "broker.broker_listings", "key": r["row_id"],
                       "fields": {k: v for k, v in rec.items() if v}, "customer_id": None}
