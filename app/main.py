"""Paperwork2Profit — SaaS API (FastAPI).

Multi-tenant freight POD-to-profit platform:
    auth (JWT) -> company accounts -> PDF upload -> REAL Docling extraction
    (subprocess) -> human verification -> DuckDB analytics -> dashboard.

Run:  uvicorn app.main:app --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import os
import re
import tempfile
import uuid
from pathlib import Path

import pandas as pd
from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field

from . import freight_db, seed, sqlite_db
from .auth import CurrentUser, hash_password, make_token, verify_password

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("p2p")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
UPLOAD_DIR = Path(sqlite_db.DATA_DIR) / "uploads"
SAMPLE_PDF_DIR = PROJECT_ROOT / "seed_data" / "sample_pdfs"

# Full Docling stack (torch + layout/table models) is ~1.5 GB and does not
# ship on the hosted demo tier. When it is installed (Docker product,
# self-hosted) uploads run REAL Docling in a subprocess; otherwise the
# lightweight pypdf text extractor runs in-process. Both produce the same
# canonical rows. P2P_FORCE_LITE=1 forces the lite path for testing.
DOCLING_AVAILABLE = importlib.util.find_spec("docling") is not None \
    and not os.environ.get("P2P_FORCE_LITE")
ENGINE = "docling" if DOCLING_AVAILABLE else "lite"

app = FastAPI(title="Paperwork2Profit API", version="1.0.0")


# ------------------------------------------------------------------ schemas
class RegisterIn(BaseModel):
    company_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class CostRow(BaseModel):
    doc_id: str
    filename: str
    waybill_id: str = ""
    doc_type: str = ""
    supplier_name: str = ""
    diesel_zar: float = 0
    tolls_zar: float = 0
    subcontractor_zar: float = 0
    standing_time_zar: float = 0
    confidence_score: float = 0
    human_verified: bool = False


class ShipmentRow(BaseModel):
    waybill_id: str
    dispatch_date: str | None = None
    corridor: str | None = None
    client_type: str | None = None
    quoted_rate_zar: float = 0
    pod_signed: bool = False
    billed_status: str | None = None
    invoice_amount_zar: float = 0
    carrier: str | None = None


class VerifyIn(BaseModel):
    costs: list[CostRow]
    shipments: list[ShipmentRow] = []
    verified_doc_ids: list[str] = []


# ------------------------------------------------------------------ auth
@app.post("/api/auth/register")
def register(body: RegisterIn):
    if sqlite_db.get_user_by_email(body.email) is not None:
        raise HTTPException(409, "An account with this email already exists")
    company_id = sqlite_db.create_company(body.company_name)
    user_id = sqlite_db.create_user(company_id, body.email, hash_password(body.password))
    return {"token": make_token(user_id, company_id),
            "company": sqlite_db.get_company(company_id), "email": body.email}


@app.post("/api/auth/login")
def login(body: LoginIn):
    user = sqlite_db.get_user_by_email(body.email)
    if user is None or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(401, "Invalid email or password")
    return {"token": make_token(user["id"], user["company_id"]),
            "company": sqlite_db.get_company(user["company_id"]), "email": user["email"]}


@app.post("/api/auth/demo")
def demo_login():
    """Sales demo: instantly returns a token for the pre-populated demo company."""
    user = seed.ensure_demo_company()
    return {"token": make_token(user["id"], user["company_id"]),
            "company": sqlite_db.get_company(user["company_id"]), "email": user["email"]}


@app.get("/api/me")
def me(user=CurrentUser):
    company = sqlite_db.get_company(user["company_id"])
    return {"email": user["email"], "company": company,
            "usage": sqlite_db.get_usage(user["company_id"]), "engine": ENGINE}


# ------------------------------------------------------------------ analytics
@app.get("/api/dashboard")
def dashboard(user=CurrentUser):
    return freight_db.dashboard(user["company_id"])


@app.get("/api/unbilled")
def unbilled(user=CurrentUser):
    df = freight_db.unbilled_pods(user["company_id"])
    return {"total": freight_db.unbilled_total(user["company_id"]),
            "rows": df.to_dict("records")}


@app.get("/api/overbilling")
def overbilling(user=CurrentUser):
    return {"rows": freight_db.overbilling(user["company_id"]).to_dict("records")}


@app.get("/api/net-profit")
def net_profit(user=CurrentUser):
    return {"rows": freight_db.net_profit_per_corridor(user["company_id"]).to_dict("records")}


@app.get("/api/review")
def review(user=CurrentUser):
    return {"threshold": freight_db.REVIEW_THRESHOLD,
            "rows": freight_db.review_queue(user["company_id"]).to_dict("records")}


# ------------------------------------------------------------------ upload + verify
@app.get("/api/sample-pdfs")
def list_samples(user=CurrentUser):
    return {"files": sorted(p.name for p in SAMPLE_PDF_DIR.glob("*.pdf"))}


@app.get("/api/sample-pdf/{name}")
def get_sample(name: str, user=CurrentUser):
    if not re.fullmatch(r"[A-Za-z0-9_.\-]+\.pdf", name):
        raise HTTPException(400, "Bad file name")
    path = SAMPLE_PDF_DIR / name
    if not path.is_file():
        raise HTTPException(404, "Sample not found")
    return FileResponse(path, media_type="application/pdf", filename=name)


@app.post("/api/upload")
async def upload(file: UploadFile = File(...), user=CurrentUser):
    company_id = user["company_id"]

    # plan limit
    usage = sqlite_db.get_usage(company_id)
    if usage["upload_limit"] is not None and usage["uploads"] >= usage["upload_limit"]:
        raise HTTPException(402, f"Monthly upload limit reached on the "
                                 f"{usage['plan_label']} plan. Upgrade to continue.")

    # validate + store
    name = Path(file.filename or "upload.pdf").name
    if not name.lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files are accepted")
    data = await file.read()
    if not data[:5].startswith(b"%PDF"):
        raise HTTPException(400, "File does not look like a PDF (bad header)")
    dest_dir = UPLOAD_DIR / str(company_id)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{uuid.uuid4().hex[:8]}_{name}"
    dest.write_bytes(data)

    # Extraction: REAL Docling in a subprocess when the full stack is
    # installed (threaded pipeline + event loop don't mix); otherwise the
    # lightweight text extractor in-process. Same canonical output.
    if DOCLING_AVAILABLE:
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tf:
            out_json = Path(tf.name)
        try:
            proc = await asyncio.create_subprocess_exec(
                "python", "-m", "app.worker", str(out_json), str(dest),
                cwd=str(PROJECT_ROOT),
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
            _, stderr = await asyncio.wait_for(proc.communicate(), timeout=240)
            if proc.returncode != 0:
                tail = (stderr or b"").decode(errors="replace")[-400:]
                log.error("worker failed for %s: %s", name, tail)
                raise HTTPException(500, f"Extraction failed: {tail}")
            payload = json.loads(out_json.read_text())
        finally:
            out_json.unlink(missing_ok=True)
    else:
        from . import extract_lite
        result = await asyncio.to_thread(extract_lite.extract_document, dest)
        shipment = result["shipment"]
        payload = {"rows": [result["row"]],
                   "shipments": [shipment] if shipment and shipment.get("waybill_id") else []}

    sqlite_db.count_upload(company_id)
    # present rows under the customer's own file name (re-uploading the same
    # document replaces its previous extraction — predictable behaviour)
    stem = Path(name).stem
    for row in payload["rows"]:
        row["filename"] = name
        row["doc_id"] = stem
    return {"filename": name, "rows": payload["rows"],
            "shipments": payload["shipments"]}


@app.post("/api/costs/verify")
def verify_costs(body: VerifyIn, user=CurrentUser):
    company_id = user["company_id"]
    costs = pd.DataFrame([r.model_dump() for r in body.costs])
    n_costs = freight_db.upsert_costs(company_id, costs)
    n_ship = 0
    if body.shipments:
        shipments = pd.DataFrame([r.model_dump() for r in body.shipments])
        n_ship = freight_db.upsert_shipments(company_id, shipments)
    if body.verified_doc_ids:
        freight_db.mark_verified(company_id, body.verified_doc_ids)
    return {"saved_costs": n_costs, "saved_shipments": n_ship,
            "verified": len(body.verified_doc_ids)}


# ------------------------------------------------------------------ misc
@app.get("/api/health")
def health():
    return {"status": "ok", "service": "paperwork2profit", "engine": ENGINE}


# SPA (static, self-contained) — mounted last so /api wins
app.mount("/", StaticFiles(directory=str(PROJECT_ROOT / "static"), html=True), name="spa")
