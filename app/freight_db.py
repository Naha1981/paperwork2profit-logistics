"""DuckDB layer: tenant-scoped freight data (shipments + extracted PDF costs).

All access is serialized behind one lock + one connection: DuckDB allows a
single writer per process, which is exactly what a small/medium SaaS node
needs. Every query filters by company_id — tenant isolation is enforced here.
"""
from __future__ import annotations

import os
import threading
from pathlib import Path

import duckdb
import pandas as pd

DATA_DIR = Path(os.environ.get("P2P_DATA_DIR", Path(__file__).resolve().parents[1] / "data"))
DB_PATH = DATA_DIR / "freight.duckdb"

REVIEW_THRESHOLD = 0.85

_LOCK = threading.Lock()
_conn: duckdb.DuckDBPyConnection | None = None

SHIPMENT_COLS = ["waybill_id", "dispatch_date", "corridor", "client_type",
                 "quoted_rate_zar", "pod_signed", "billed_status",
                 "invoice_amount_zar", "carrier"]
COST_COLS = ["doc_id", "filename", "waybill_id", "doc_type", "supplier_name",
             "diesel_zar", "tolls_zar", "subcontractor_zar", "standing_time_zar",
             "confidence_score", "human_verified"]


def _connect() -> duckdb.DuckDBPyConnection:
    global _conn
    if _conn is None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        _conn = duckdb.connect(str(DB_PATH))
        _conn.execute("""CREATE TABLE IF NOT EXISTS shipments(
            company_id INTEGER NOT NULL,
            waybill_id VARCHAR NOT NULL,
            dispatch_date DATE,
            corridor VARCHAR,
            client_type VARCHAR,
            quoted_rate_zar DOUBLE,
            pod_signed BOOLEAN,
            billed_status VARCHAR,
            invoice_amount_zar DOUBLE,
            carrier VARCHAR,
            PRIMARY KEY (company_id, waybill_id))""")
        _conn.execute("""CREATE TABLE IF NOT EXISTS pdf_costs(
            company_id INTEGER NOT NULL,
            doc_id VARCHAR NOT NULL,
            filename VARCHAR NOT NULL,
            waybill_id VARCHAR,
            doc_type VARCHAR,
            supplier_name VARCHAR,
            diesel_zar DOUBLE DEFAULT 0,
            tolls_zar DOUBLE DEFAULT 0,
            subcontractor_zar DOUBLE DEFAULT 0,
            standing_time_zar DOUBLE DEFAULT 0,
            confidence_score DOUBLE,
            human_verified BOOLEAN,
            source VARCHAR DEFAULT 'docling',
            uploaded_at TIMESTAMP DEFAULT current_timestamp,
            PRIMARY KEY (company_id, doc_id))""")
    return _conn


def _df(sql: str, params: tuple) -> pd.DataFrame:
    with _LOCK:
        return _connect().execute(sql, params).fetchdf()


def _exec(sql: str, params_list: list[tuple]) -> None:
    with _LOCK:
        con = _connect()
        con.executemany(sql, params_list)


# ---------------------------------------------------------------- writers
def upsert_shipments(company_id: int, df: pd.DataFrame) -> int:
    if df is None or len(df) == 0:
        return 0
    df = df.copy()
    df["dispatch_date"] = pd.to_datetime(df["dispatch_date"]).dt.date
    for c in ("quoted_rate_zar", "invoice_amount_zar"):
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)
    df["pod_signed"] = df["pod_signed"].astype(bool)
    rows = [(company_id, *t) for t in df[SHIPMENT_COLS].itertuples(index=False, name=None)]
    _exec("INSERT OR REPLACE INTO shipments VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
    return len(rows)


def upsert_costs(company_id: int, df: pd.DataFrame, source: str = "docling") -> int:
    if df is None or len(df) == 0:
        return 0
    df = df.copy()
    for c in ("diesel_zar", "tolls_zar", "subcontractor_zar", "standing_time_zar"):
        df[c] = pd.to_numeric(df.get(c, 0.0), errors="coerce").fillna(0.0)
    df["confidence_score"] = pd.to_numeric(df["confidence_score"], errors="coerce").fillna(0.0)
    df["human_verified"] = df["human_verified"].astype(bool) if "human_verified" in df else False
    rows = [(company_id, *t, source) for t in df[COST_COLS].itertuples(index=False, name=None)]
    _exec("INSERT OR REPLACE INTO pdf_costs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,current_timestamp)", rows)
    return len(rows)


def mark_verified(company_id: int, doc_ids: list[str]) -> int:
    _exec("UPDATE pdf_costs SET human_verified = TRUE WHERE company_id = ? AND doc_id = ?",
          [(company_id, d) for d in doc_ids])
    return len(doc_ids)


# ---------------------------------------------------------------- analytics (tenant-scoped)
def unbilled_pods(company_id: int) -> pd.DataFrame:
    return _df("""SELECT waybill_id, dispatch_date, corridor, client_type, carrier,
                         quoted_rate_zar, invoice_amount_zar
                  FROM shipments WHERE company_id = ? AND pod_signed
                  AND billed_status = 'Unbilled_POD_Pending'
                  ORDER BY invoice_amount_zar DESC""", (company_id,))


def unbilled_total(company_id: int) -> dict:
    df = _df("""SELECT COUNT(*) AS loads, COALESCE(SUM(invoice_amount_zar),0) AS zar,
                       COALESCE(AVG(invoice_amount_zar),0) AS avg_zar
                FROM shipments WHERE company_id = ? AND pod_signed
                AND billed_status = 'Unbilled_POD_Pending'""", (company_id,))
    return dict(loads=int(df.loc[0, "loads"]), zar=round(float(df.loc[0, "zar"]), 2),
                avg_zar=round(float(df.loc[0, "avg_zar"]), 2))


def overbilling(company_id: int) -> pd.DataFrame:
    return _df("""WITH sub AS (
                    SELECT waybill_id, supplier_name,
                           SUM(subcontractor_zar + standing_time_zar) AS billed_cost_zar
                    FROM pdf_costs WHERE company_id = ?
                      AND (subcontractor_zar > 0 OR standing_time_zar > 0)
                    GROUP BY waybill_id, supplier_name)
                  SELECT s.waybill_id, s.corridor, sc.supplier_name AS subcontractor,
                         s.quoted_rate_zar, sc.billed_cost_zar,
                         ROUND(sc.billed_cost_zar - s.quoted_rate_zar, 2) AS overbilled_zar
                  FROM sub sc JOIN shipments s ON s.waybill_id = sc.waybill_id
                       AND s.company_id = ?
                  WHERE sc.billed_cost_zar > s.quoted_rate_zar
                  ORDER BY overbilled_zar DESC""", (company_id, company_id))


def net_profit_per_corridor(company_id: int) -> pd.DataFrame:
    return _df("""WITH costs AS (
                    SELECT waybill_id, SUM(diesel_zar + tolls_zar + subcontractor_zar
                        + standing_time_zar) AS cost_zar
                    FROM pdf_costs WHERE company_id = ? GROUP BY waybill_id)
                  SELECT s.corridor, COUNT(*) AS delivered_loads,
                         ROUND(SUM(s.invoice_amount_zar),2) AS revenue_zar,
                         ROUND(SUM(COALESCE(c.cost_zar,0)),2) AS cost_zar,
                         ROUND(SUM(s.invoice_amount_zar)-SUM(COALESCE(c.cost_zar,0)),2) AS net_profit_zar,
                         ROUND(100.0*(SUM(s.invoice_amount_zar)-SUM(COALESCE(c.cost_zar,0)))
                               / NULLIF(SUM(s.invoice_amount_zar),0),1) AS net_margin_pct
                  FROM shipments s LEFT JOIN costs c ON c.waybill_id = s.waybill_id
                  WHERE s.company_id = ? AND s.pod_signed
                  GROUP BY s.corridor ORDER BY s.corridor""", (company_id, company_id))


def review_queue(company_id: int) -> pd.DataFrame:
    return _df("""SELECT doc_id, filename, waybill_id, doc_type, supplier_name,
                         diesel_zar, tolls_zar, subcontractor_zar, standing_time_zar,
                         confidence_score, human_verified
                  FROM pdf_costs WHERE company_id = ? AND source = 'docling'
                  AND confidence_score < ? ORDER BY confidence_score""",
              (company_id, REVIEW_THRESHOLD))


def recent_docs(company_id: int, limit: int = 8) -> pd.DataFrame:
    return _df("""SELECT doc_id, filename, waybill_id, doc_type, supplier_name,
                         confidence_score, human_verified, uploaded_at
                  FROM pdf_costs WHERE company_id = ? AND source = 'docling'
                  ORDER BY uploaded_at DESC LIMIT ?""", (company_id, limit))


def dashboard(company_id: int) -> dict:
    unbilled = unbilled_total(company_id)
    overbilled = overbilling(company_id)
    review = review_queue(company_id)
    return {
        "unbilled": unbilled,
        "overbilled_zar": round(float(overbilled["overbilled_zar"].sum()), 2) if len(overbilled) else 0.0,
        "overbilled_cases": len(overbilled),
        "review_count": len(review),
        "corridors": net_profit_per_corridor(company_id).to_dict("records"),
        "recent_docs": recent_docs(company_id).to_dict("records"),
    }
