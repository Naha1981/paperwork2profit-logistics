"""Demo data seeding: a pre-populated company for sales calls.

Imports the 90-day shipment universe (250 loads, 12 unbilled PODs summing to
exactly R184,500) and the REAL Docling output for the 15 sample SA freight
PDFs (6 PODs, 7 subcontractor invoices, 2 scanned Engen diesel slips at
confidence 0.78) — all scoped to the demo company.
"""
from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from . import freight_db, sqlite_db
from .auth import hash_password

log = logging.getLogger("seed")

DEMO_EMAIL = "demo@paperwork2profit.app"
DEMO_PASSWORD = "demo1234"
SEED_DIR = Path(__file__).resolve().parents[1] / "seed_data"


def ensure_demo_company() -> dict:
    """Find or create the demo company + user; seed freight data once."""
    user = sqlite_db.get_user_by_email(DEMO_EMAIL)
    if user:
        return user
    company_id = sqlite_db.create_company("Demo Freight (Pty) Ltd", plan="pro")
    user_id = sqlite_db.create_user(company_id, DEMO_EMAIL, hash_password(DEMO_PASSWORD))
    seed_company_data(company_id)
    log.info("demo company seeded: company_id=%s", company_id)
    return sqlite_db.get_user(user_id)


def seed_company_data(company_id: int) -> None:
    shipments = pd.read_csv(SEED_DIR / "shipments_revenue.csv")
    freight_db.upsert_shipments(company_id, shipments)

    # historical corridor costs (the pre-platform baseline import) plus the
    # REAL docling output for the 15 sample freight PDFs
    historical = pd.read_csv(SEED_DIR / "historical_costs_seed.csv")
    historical["filename"] = "historical_import"
    freight_db.upsert_costs(company_id, historical, source="historical_import")

    costs = pd.read_csv(SEED_DIR / "extracted_pdf_costs.csv")
    freight_db.upsert_costs(company_id, costs, source="docling")
