"""Paths and removal policy for the fictional company "Northwind Loyalty Ltd"."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "estate"                     # the synthetic data estate (rebuilt by `setup`)
CRM_DB = DATA / "crm.db"                   # operational database (SQLite)
WAREHOUSE = DATA / "warehouse.duckdb"      # data warehouse (DuckDB + dbt)
EXPORTS = DATA / "exports"
ARCHIVE = EXPORTS / "archive"
BROKER_LISTINGS = DATA / "broker_listings.csv"
INBOX = DATA / "request_inbox.json"        # removal requests members sent in
TRUTH = DATA / "_truth.json"               # answer key, used ONLY by `evaluate`
DBT_DIR = ROOT / "dbt_project"

WORK = ROOT / "work"                       # case files the tool produces
REQUESTS = WORK / "requests"
AUDIT_LOG = WORK / "audit_log.jsonl"
EXCEPTIONS = WORK / "exceptions.csv"
BROKER_TRACKER = WORK / "broker_tracker.csv"
RESULTS = ROOT / "results"

BROKERS = [  # fictional data brokers; days before we re-check that a listing stayed down
    {"broker": "PeopleLookup Demo", "optout_contact": "privacy@peoplelookup.example", "recheck_days": 30},
    {"broker": "FindAnyone Demo", "optout_contact": "optout@findanyone.example", "recheck_days": 45},
    {"broker": "AddressBook Demo", "optout_contact": "dpo@addressbook.example", "recheck_days": 90},
]

# What the procedure says to do with a matched record in each location.
#   delete     remove the row
#   anonymise  keep the row, blank the personal fields (e.g. finance must keep order amounts)
#   retain     do not touch; log an exception with the reason and a follow-up date
#   optout     we cannot delete it ourselves; send the broker an opt-out letter and track it
POLICY = {
    "crm.customers": "delete",
    "crm.orders": "anonymise",
    "crm.support_tickets": "delete",
    "crm.marketing_contacts": "delete",
    "warehouse.raw.customers": "delete",
    "warehouse.raw.orders": "anonymise",
    "warehouse.raw.support_tickets": "delete",
    "warehouse.raw.marketing_contacts": "delete",
    "warehouse.main.mart_customer_360": "rebuild",      # derived: fixed by rebuilding with dbt
    "warehouse.main.mart_marketing_audience": "rebuild",
    "export.newsletter_export.csv": "delete",
    "export.partner_feed.csv": "delete",
    "export.archive/backup_2025_q4.csv": "retain",
    "broker.broker_listings": "optout",
}
RETAIN_REASON = {
    "export.archive/backup_2025_q4.csv": "Finance backup under 6-year legal hold; delete when hold ends",
}
