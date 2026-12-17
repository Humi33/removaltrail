"""Build a synthetic data estate full of FICTIONAL people.

Every record carries its true owner in an answer key (estate/_truth.json) so we
can measure discovery precision/recall and the residual rate after removal.
The answer key is never read by discovery, removal or verification.
"""
import csv, json, random, shutil, sqlite3
from datetime import date, timedelta
from . import config as C

FIRST = ["Aysel", "Leyla", "Nigar", "Günel", "Rəşad", "Elvin", "Orxan", "Tural", "Kamran", "Səbinə",
         "Robert", "William", "Elizabeth", "Katherine", "James", "Margaret", "Thomas", "Sarah", "Daniel", "Emily",
         "Oliver", "Amelia", "Harry", "Isla", "George", "Sophie", "Jack", "Chloe", "Samuel", "Grace"]
LAST = ["Məmmədov", "Əliyev", "Hüseynova", "Qasımova", "Həsənov", "Rzayev", "İsmayılova", "Quliyev",
        "Smith", "Jones", "Taylor", "Brown", "Williams", "Wilson", "Johnson", "Davies", "Evans", "Thomas",
        "Roberts", "Walker", "Wright", "Robinson", "Thompson", "White", "Hughes", "Edwards"]
TRANSLIT = {"Məmmədov": ["Mammadov", "Mamedov"], "Əliyev": ["Aliyev", "Aliev"], "Hüseynova": ["Huseynova", "Guseynova"],
            "Qasımova": ["Gasimova", "Kasimova"], "Həsənov": ["Hasanov", "Gasanov"], "Rzayev": ["Rzayev", "Rzaev"],
            "İsmayılova": ["Ismayilova", "Ismailova"], "Quliyev": ["Guliyev", "Kuliev"],
            "Günel": ["Gunel"], "Rəşad": ["Rashad", "Rashad"], "Səbinə": ["Sabina", "Sabine"], "Orxan": ["Orkhan"]}
NICK = {"Robert": "Bob", "William": "Bill", "Elizabeth": "Liz", "Katherine": "Kate", "James": "Jim",
        "Margaret": "Maggie", "Thomas": "Tom", "Daniel": "Dan", "Samuel": "Sam"}
CITIES = [("Lancaster", "LA1"), ("Manchester", "M14"), ("Leeds", "LS6"), ("London", "E14"), ("Bristol", "BS8"),
          ("Baku", "AZ1000"), ("York", "YO10"), ("Preston", "PR1")]
ASCII = str.maketrans("əƏüÜöÖğĞıİşŞçÇ", "aAuUoOgGiIsScC")


def _ascii(s):
    return s.translate(ASCII)


def _typo(s, rnd):
    i = rnd.randrange(1, len(s) - 1)
    return s[:i] + s[i + 1] + s[i] + s[i + 2:]  # swap two letters


def _phone_formats(digits, rnd):  # digits like 7700900123
    return rnd.choice([f"0{digits}", f"+44 {digits[:4]} {digits[4:]}", f"+44{digits}", f"(0{digits[:4]}) {digits[4:]}"])


def build(n_people=320, n_requests=20, seed=7):
    rnd = random.Random(seed)
    if C.DATA.exists():
        shutil.rmtree(C.DATA)
    C.ARCHIVE.mkdir(parents=True)
    people = []
    for pid in range(1, n_people + 1):
        f, l = rnd.choice(FIRST), rnd.choice(LAST)
        city, pc = rnd.choice(CITIES)
        dob = date(1960, 1, 1) + timedelta(days=rnd.randrange(0, 15000))
        dom = rnd.choice(["mail.example", "post.example", "inbox.example"])
        people.append({"pid": pid, "first": f, "last": l, "dob": dob.isoformat(), "city": city,
                       "postcode": f"{pc} {rnd.randint(1, 9)}{rnd.choice('ABDEFG')}{rnd.choice('HJLNPQ')}",
                       "email": f"{_ascii(f).lower()}.{_ascii(l).lower()}{pid}@{dom}",
                       "old_email": f"{_ascii(f).lower()[0]}{_ascii(l).lower()}{rnd.randint(70, 99)}@oldmail.example",
                       "phone": f"7700{900000 + pid:06d}"})
    # Decoys: other people who share a full name with the first 15 request subjects.
    subjects = people[:n_requests]
    for k, s in enumerate(subjects[:15]):
        d = people[n_requests + 5 * k]
        d["first"], d["last"] = s["first"], s["last"]
        if k % 3 == 0:
            d["city"], d["postcode"] = s["city"], s["postcode"][:-3] + "9ZZ"  # same city, different postcode
            d["dob"] = s["dob"][:3] + str((int(s["dob"][3]) + 1) % 10) + s["dob"][4:]  # about the same age
        d["email"] = f"{_ascii(d['first']).lower()}.{_ascii(d['last']).lower()}{d['pid']}@mail.example"

    truth = {}   # "location|key" -> pid

    def mark(loc, key, pid):
        truth[f"{loc}|{key}"] = pid

    con = sqlite3.connect(C.CRM_DB)
    con.executescript("""
    CREATE TABLE customers(customer_id INTEGER PRIMARY KEY, first_name TEXT, last_name TEXT, email TEXT,
                           phone TEXT, dob TEXT, postcode TEXT, city TEXT, created_at TEXT);
    CREATE TABLE orders(order_id INTEGER PRIMARY KEY, customer_id INTEGER, ship_name TEXT, ship_postcode TEXT,
                        amount_gbp REAL, order_date TEXT);
    CREATE TABLE support_tickets(ticket_id INTEGER PRIMARY KEY, customer_id INTEGER, contact_name TEXT,
                                 contact_email TEXT, body TEXT, created_at TEXT);
    CREATE TABLE marketing_contacts(contact_id INTEGER PRIMARY KEY, full_name TEXT, email TEXT, phone TEXT, source TEXT);
    """)
    oid = tid = mid = 0
    newsletter, partner, backup, listings = [], [], [], []
    for p in people:
        pid = p["pid"]
        is_subject = pid <= n_requests
        con.execute("INSERT INTO customers VALUES(?,?,?,?,?,?,?,?,?)",
                    (pid, p["first"], p["last"], p["email"], _phone_formats(p["phone"], rnd), p["dob"],
                     p["postcode"], p["city"], f"20{rnd.randint(18, 25)}-0{rnd.randint(1, 9)}-1{rnd.randint(0, 9)}"))
        mark("crm.customers", pid, pid)
        for _ in range(rnd.randint(0, 3) + (1 if is_subject else 0)):
            oid += 1
            ship = f"{p['first']} {p['last']}" if rnd.random() < .7 else f"{p['first'][0]}. {p['last']}"
            con.execute("INSERT INTO orders VALUES(?,?,?,?,?,?)",
                        (oid, pid, ship, p["postcode"], round(rnd.uniform(5, 300), 2), f"2025-{rnd.randint(1, 12):02d}-15"))
            mark("crm.orders", oid, pid)
        n_t = rnd.randint(0, 2) + (1 if is_subject else 0)
        for j in range(n_t):
            tid += 1
            guest = is_subject and j == 0 and rnd.random() < .5   # guest ticket: no customer_id, old email
            con.execute("INSERT INTO support_tickets VALUES(?,?,?,?,?,?)",
                        (tid, None if guest else pid,
                         f"{p['first']} {p['last']}" if not guest else f"{_ascii(p['first'])} {_ascii(p['last'])}",
                         p["old_email"] if guest else p["email"],
                         rnd.choice(["Card not received", "Change of address", "Points missing", "Login problem"]),
                         f"2025-{rnd.randint(1, 12):02d}-0{rnd.randint(1, 9)}"))
            mark("crm.support_tickets", tid, pid)
        # Marketing contacts: subjects get messy duplicates (the hard part of discovery).
        variants = []
        if rnd.random() < .5 or is_subject:
            variants.append((f"{p['first']} {p['last']}", p["email"], _phone_formats(p["phone"], rnd), "web_signup"))
        if is_subject:
            first = NICK.get(p["first"], rnd.choice(TRANSLIT.get(p["first"], [_ascii(p["first"])])))
            last = rnd.choice(TRANSLIT.get(p["last"], [_typo(p["last"], rnd)]))
            variants.append((f"{first} {last}", p["old_email"],
                             _phone_formats(p["phone"], rnd) if rnd.random() < .6 else None, "event_2023"))
        for v in variants:
            mid += 1
            con.execute("INSERT INTO marketing_contacts VALUES(?,?,?,?,?)", (mid, *v))
            mark("crm.marketing_contacts", mid, pid)
            if rnd.random() < .7:
                em = v[1]
                if rnd.random() < .4:
                    user, dom = em.split("@")
                    em = f"{user}+news@{dom}"
                newsletter.append({"row_id": len(newsletter) + 1, "email": em.upper() if rnd.random() < .3 else em,
                                   "first_name": v[0].split()[0], "signup_date": "2024-05-01"})
                mark("export.newsletter_export.csv", len(newsletter), pid)
        if is_subject or rnd.random() < .3:
            last = rnd.choice(TRANSLIT.get(p["last"], [p["last"]]))
            partner.append({"full_name": f"{_ascii(p['first'])} {last}",
                            "phone": _phone_formats(p["phone"], rnd) if rnd.random() < .75 else "",
                            "postcode": p["postcode"].replace(" ", "")})
            mark("export.partner_feed.csv", len(partner), pid)
        if rnd.random() < .4 or (is_subject and pid % 4 == 0):
            backup.append({"row_id": len(backup) + 1, "customer_id": pid, "name": f"{p['first']} {p['last']}", "email": p["email"], "dob": p["dob"]})
            mark("export.archive/backup_2025_q4.csv", len(backup), pid)
        if is_subject and pid % 2 == 0 or rnd.random() < .15:
            for b in rnd.sample(C.BROKERS, rnd.randint(1, 2)):
                age = 2026 - int(p["dob"][:4])
                listings.append({"row_id": len(listings) + 1, "broker": b["broker"], "listing_id": f"L{len(listings) + 1:04d}",
                                 "full_name": f"{_ascii(p['first'])} {_ascii(p['last'])}", "city": p["city"],
                                 "age_range": f"{age // 5 * 5}-{age // 5 * 5 + 4}",
                                 "phone": _phone_formats(p["phone"], rnd) if rnd.random() < .6 else ""})
                mark("broker.broker_listings", len(listings), pid)
    con.commit()
    con.close()

    def write(path, rows):
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    write(C.EXPORTS / "newsletter_export.csv", newsletter)
    write(C.EXPORTS / "partner_feed.csv", [dict(row_id=i + 1, **r) for i, r in enumerate(partner)])
    write(C.ARCHIVE / "backup_2025_q4.csv", backup)
    write(C.BROKER_LISTINGS, listings)

    # What members actually send: current details only (no old email, no nickname).
    inbox = []
    for i, s in enumerate(subjects):
        req = {"request_id": f"REQ-{i + 1:03d}", "received": f"2026-12-{(i % 15) + 1:02d}",
               "full_name": f"{s['first']} {s['last']}", "email": s["email"], "dob": s["dob"],
               "phone": "0" + s["phone"], "postcode": s["postcode"],
               "scope": "Erase all my personal data (UK GDPR Art. 17) and opt me out of data brokers"}
        if i % 5 == 0:
            req["also_known_emails"] = [s["old_email"]]   # some members remember an old address
        inbox.append(req)
    for k, pid in list(truth.items()):
        loc, key = k.split("|")
        if loc.startswith("crm."):
            table = loc[4:]
            mark(f"warehouse.raw.{table}", key, pid)
            if table == "customers":
                mark("warehouse.main.mart_customer_360", key, pid)
                mark("warehouse.main.mart_marketing_audience", f"C-{key}", pid)
            if table == "marketing_contacts":
                mark("warehouse.main.mart_marketing_audience", f"M-{key}", pid)
    C.INBOX.write_text(json.dumps(inbox, indent=2, ensure_ascii=False), encoding="utf-8")
    C.TRUTH.write_text(json.dumps({"subjects": {r["request_id"]: s["pid"] for r, s in zip(inbox, subjects)},
                                   "records": truth}, indent=1), encoding="utf-8")
    return {"people": len(people), "records": len(truth), "requests": len(inbox)}
