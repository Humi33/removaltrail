"""Load the operational DB into the DuckDB warehouse and run dbt (models + lineage)."""
import json, os, sqlite3
import duckdb
from . import config as C

TABLES = ["customers", "orders", "support_tickets", "marketing_contacts"]


def load_raw():
    """Copy each CRM table into warehouse schema `raw` (a nightly ELT job in real life)."""
    src = sqlite3.connect(C.CRM_DB)
    con = duckdb.connect(str(C.WAREHOUSE))
    con.execute("CREATE SCHEMA IF NOT EXISTS raw")
    for t in TABLES:
        cols = [(r[1], r[2] or "TEXT") for r in src.execute(f"PRAGMA table_info({t})")]
        con.execute(f"CREATE OR REPLACE TABLE raw.{t} ({', '.join(f'{n} {ty}' for n, ty in cols)})")
        rows = src.execute(f"SELECT * FROM {t}").fetchall()
        con.executemany(f"INSERT INTO raw.{t} VALUES ({','.join(['?'] * len(cols))})", rows)
    con.close()
    src.close()


def dbt(*args):
    """Run dbt from Python (no PATH or venv activation needed)."""
    from dbt.cli.main import dbtRunner
    os.environ["RT_WAREHOUSE"] = str(C.WAREHOUSE)
    os.environ.setdefault("DBT_SEND_ANONYMOUS_USAGE_STATS", "False")
    res = dbtRunner().invoke([*args, "--project-dir", str(C.DBT_DIR), "--profiles-dir", str(C.DBT_DIR), "--quiet"])
    if not res.success:
        raise SystemExit(f"dbt {' '.join(args)} failed: {res.exception or res.result}")
    return res


def build():
    dbt("build")


def lineage():
    """Return {source table: [models built from it, directly or indirectly]} from dbt's manifest."""
    manifest = json.loads((C.DBT_DIR / "target" / "manifest.json").read_text(encoding="utf-8"))
    child_map, nodes = manifest["child_map"], manifest["nodes"]
    out = {}
    for sid, src in manifest["sources"].items():
        seen, stack = [], list(child_map.get(sid, []))
        while stack:
            n = stack.pop()
            if n in seen or not n.startswith("model."):
                continue
            seen.append(n)
            stack.extend(child_map.get(n, []))
        out[f"raw.{src['name']}"] = sorted(
            f"{nodes[n]['schema']}.{nodes[n]['name']} ({nodes[n]['config']['materialized']})" for n in seen)
    return out
