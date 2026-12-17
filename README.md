# RemovalTrail

A traceable data-removal workflow: find a person's records everywhere a company keeps them,
remove them safely, prove it was done, and follow up with data brokers.

It runs on a **synthetic** data estate for a fictional loyalty company. Every person in it is made up.
No real personal data is used.

## Key findings (`run.py evaluate`, 20 requests, 320 fictional people, 4,012 records in 14 locations)

| Measure | Result |
|---|---|
| Finding a person's records | Precision **99.8%**, recall **92.3%** (exact email or name search: 57.6% / 69.3%) |
| Wrong-person records picked up | **1** (exact-match search: 226) |
| Other people's records changed by mistake | **0 of 3,361** |
| Personal data left after removal | 34 of 419 records (8.1%); 26 of those are already in the human review queue |
| Tampering with the audit log | Detected (hash chain) |
| Broker opt-outs | 16 tracked, 7 confirmed down, 9 still listed and scheduled for re-check |

The data and its messiness are synthetic and built by me, so real data will be harder.

## What it does

| Step | Command | What happens |
|---|---|---|
| 1. Intake | `run.py intake REQ-002` | Logs the request and its scope from the inbox |
| 2. Discover | `run.py discover REQ-002` | Searches 14 locations: CRM database, DuckDB warehouse (raw + dbt marts), CSV exports, an archive and broker listings. Handles spelling variants, transliteration (Məmmədov / Mammadov / Mamedov), nicknames (Bob / Robert), initials, old emails, `+tag` emails and phone formats. Pass 2 re-searches with identifiers learned from hard-evidence matches. dbt lineage lists the derived tables each source feeds. |
| 2b. Review | `run.py review REQ-002` | Name-only hits go to a human queue, never straight into the plan. Hits with a contradicting date of birth, phone or postcode are dropped. |
| 3. Dry run | `run.py remove REQ-002` | Writes a removal plan (delete / anonymise / rebuild / retain / opt-out per location) and fingerprints it. Nothing changes. |
| 4. Remove | `run.py remove REQ-002 --execute --approver "Name"` | Refuses if the plan was edited after the dry run. Deletes or anonymises (finance keeps order amounts), rebuilds dbt marts, logs exceptions (legal hold) and opens broker opt-outs. |
| 5. Verify | `run.py verify REQ-002` | Checks every planned change landed, then searches the whole estate again for anything left. |
| 6. Document | `run.py letters REQ-002` | Drafts the member update and one opt-out letter per broker. |
| 7. Brokers | `run.py brokers`, `brokers submitted REQ-002 "FindAnyone Demo"`, `brokers recheck` | Tracks opt-out status and schedules re-checks (30/45/90 days per broker) to catch re-listing. |
| Audit | `run.py audit REQ-002` | Every step is in a hash-chained log. Editing any past line is detected. |

`run.py demo` runs one request end to end. `run.py evaluate` runs all 20 and scores them against an answer key.

## Results (`run.py evaluate`)

Synthetic estate: 320 fictional people, 4012 records in 14 locations, 20 removal requests.

## Record discovery (all 20 requests pooled)

| Method | Precision | Recall | Found correctly | Wrong person | Missed |
|---|---|---|---|---|---|
| Exact email or exact name (manual-style search) | 57.6% | 69.3% | 307 | 226 | 136 |
| Fuzzy matching, one pass | 100.0% | 87.1% | 386 | 0 | 57 |
| Fuzzy matching + identifier expansion (RemovalTrail) | 99.8% | 92.3% | 409 | 1 | 34 |

Name-only hits sent to a human instead of auto-removed: 80 (26 were really the member).

## Removal and verification

| Measure | Value |
|---|---|
| Member records in removable scope | 419 |
| Still holding personal data afterwards (residual) | 34 (8.1%) |
| Of those, shown to the specialist in the review queue | 26 |
| Kept on purpose under a logged exception (legal hold) | 9 |
| Other people's records changed by mistake | 0 of 3361 |
| Requests where re-verification flagged leftovers | 0 |
| Broker opt-outs tracked / re-checked / confirmed down / still listed | 16 / 16 / 7 / 9 |
| Audit log entries / chain intact / edit detected | 405 / True / True |

Residual by location: crm.marketing_contacts 7, crm.support_tickets 4, export.newsletter_export.csv 5, warehouse.main.mart_marketing_audience 7, warehouse.raw.marketing_contacts 7, warehouse.raw.support_tickets 4

## Discovery by location (RemovalTrail method)

| Location | Precision | Recall | Missed |
|---|---|---|---|
| broker.broker_listings | 93.8% | 100.0% | 0 |
| crm.customers | 100.0% | 100.0% | 0 |
| crm.marketing_contacts | 100.0% | 82.5% | 7 |
| crm.orders | 100.0% | 100.0% | 0 |
| crm.support_tickets | 100.0% | 90.2% | 4 |
| export.archive/backup_2025_q4.csv | 100.0% | 100.0% | 0 |
| export.newsletter_export.csv | 100.0% | 83.9% | 5 |
| export.partner_feed.csv | 100.0% | 100.0% | 0 |
| warehouse.main.mart_customer_360 | 100.0% | 100.0% | 0 |
| warehouse.main.mart_marketing_audience | 100.0% | 88.3% | 7 |
| warehouse.raw.customers | 100.0% | 100.0% | 0 |
| warehouse.raw.marketing_contacts | 100.0% | 82.5% | 7 |
| warehouse.raw.orders | 100.0% | 100.0% | 0 |
| warehouse.raw.support_tickets | 100.0% | 90.2% | 4 |

### How to read this

- The answer key (`estate/_truth.json`) is only read by `evaluate`, never by discovery or removal.
- Identifier expansion lifts recall from 87.1% to 92.3% with no loss of precision. A plain exact-match search
  finds 69.3% and picks up 226 records belonging to other people with the same name.
- The 34 missed records are mostly old marketing sign-ups that share no hard identifier with the request
  (old email, no phone). 26 of them sit in the human review queue, so a specialist reviewing it closes most of the gap.
- The one wrong match is a broker listing for someone with the same name, city and age band. Broker hits are marked
  "probable" and are never used to learn new identifiers, so one wrong match can't spread.
  (An earlier version did learn from them; re-verification caught the leak.)
- Limits: I built the data and its messiness myself, so these numbers show the method works on the cases I modelled.
  Real data will be messier.

## Run it

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt   # Windows (Git Bash). macOS/Linux: .venv/bin/python
.venv/Scripts/python.exe run.py demo
.venv/Scripts/python.exe run.py evaluate
```

Outputs land in `work/` (case files, audit log, exceptions, broker tracker) and `results/`.
`run.py setup` rebuilds a fresh estate and clears `work/`.

## Layout

```
run.py              command line
rt/generate.py      synthetic estate + answer key
rt/warehouse.py     loads CRM into DuckDB, runs dbt, reads lineage from manifest.json
rt/sources.py       reads all 14 locations as uniform records
rt/normalize.py     name / email / phone / postcode normalisation
rt/discover.py      matching rules and two-pass identifier expansion
rt/workflow.py      intake, review, dry run, removal, verification, letters
rt/brokers.py       opt-out tracker and re-checks
rt/audit.py         hash-chained audit log
rt/evaluate.py      metrics
dbt_project/        staging views + two marts that copy personal data
```

Stack: Python, DuckDB, dbt (dbt-duckdb), SQLite, RapidFuzz.

## Licence

MIT. See [LICENSE](LICENSE).
