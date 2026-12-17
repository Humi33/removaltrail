# RemovalTrail results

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
