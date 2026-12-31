"""SaaS API tests: auth, multi-tenancy, upload with REAL Docling, analytics."""
import os
import tempfile
import uuid
from pathlib import Path

# isolate data BEFORE importing the app (module-level DATA_DIR)
_TMP = tempfile.mkdtemp(prefix="p2p_test_")
os.environ["P2P_DATA_DIR"] = _TMP

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app import sqlite_db  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_PDF = PROJECT_ROOT / "seed_data" / "sample_pdfs" / "INV_LINEHAUL_A_1041_WB-10231.pdf"

client = TestClient(app)


def _register(name="Acme Freight (Pty) Ltd"):
    r = client.post("/api/auth/register", json={
        "company_name": name, "email": f"{uuid.uuid4().hex[:10]}@acme.co.za",
        "password": "supersecret1"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _auth_demo():
    r = client.post("/api/auth/demo")
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


# ------------------------------------------------------------------ auth
def test_register_login_flow():
    email, pw = f"{uuid.uuid4().hex[:8]}@test.co.za", "password123"
    r = client.post("/api/auth/register", json={"company_name": "Test Freight",
                                                "email": email, "password": pw})
    assert r.status_code == 200 and r.json()["token"]
    assert client.post("/api/auth/login", json={"email": email, "password": pw}).status_code == 200
    assert client.post("/api/auth/login", json={"email": email, "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/register", json={"company_name": "X Co", "email": email,
                                                   "password": pw}).status_code == 409


def test_endpoints_require_auth():
    for path in ["/api/me", "/api/dashboard", "/api/unbilled", "/api/overbilling",
                 "/api/net-profit", "/api/review"]:
        assert client.get(path).status_code == 401


def test_short_password_rejected():
    r = client.post("/api/auth/register", json={"company_name": "X Co", "email": "a@b.co.za",
                                                "password": "short"})
    assert r.status_code == 422


# ------------------------------------------------------------------ demo + analytics
def test_demo_company_seeded_with_story():
    """The sales demo: R184,500 unbilled PODs, 2 overbilling cases, 2 amber docs."""
    h = _auth_demo()
    me = client.get("/api/me", headers=h).json()
    assert me["company"]["name"] == "Demo Freight (Pty) Ltd"

    dash = client.get("/api/dashboard", headers=h).json()
    assert dash["unbilled"]["zar"] == 184500.0
    assert dash["unbilled"]["loads"] == 12
    assert dash["overbilled_zar"] == 4200.0  # 3,700 + 500
    assert dash["overbilled_cases"] == 2
    assert dash["review_count"] == 2

    over = client.get("/api/overbilling", headers=h).json()["rows"]
    by_wb = {r["waybill_id"]: r for r in over}
    assert by_wb["WB-10231"]["overbilled_zar"] == 3700.0
    assert by_wb["WB-10043"]["overbilled_zar"] == 500.0

    profit = client.get("/api/net-profit", headers=h).json()["rows"]
    assert {r["corridor"] for r in profit} == {"JHB_to_CPT", "JHB_to_DBN", "JHB_to_Nelspruit"}

    review = client.get("/api/review", headers=h).json()["rows"]
    assert all(r["confidence_score"] < 0.85 for r in review) and len(review) == 2


# ------------------------------------------------------------------ upload (REAL docling)
def test_upload_extracts_with_real_docling_and_is_tenant_scoped():
    ha = _register("Company A Logistics")
    hb = _register("Company B Logistics")

    with open(SAMPLE_PDF, "rb") as f:
        r = client.post("/api/upload", headers=ha, files={"file": (SAMPLE_PDF.name, f, "application/pdf")})
    assert r.status_code == 200, r.text
    rows = r.json()["rows"]
    assert len(rows) == 1
    row = rows[0]
    assert row["waybill_id"] == "WB-10231"
    assert row["subcontractor_zar"] == 29800.0
    assert row["standing_time_zar"] == 2400.0
    assert row["confidence_score"] >= 0.85

    # approve & save under company A
    r = client.post("/api/costs/verify", headers=ha, json={
        "costs": rows, "shipments": [], "verified_doc_ids": [row["doc_id"]]})
    assert r.status_code == 200 and r.json()["saved_costs"] == 1

    # tenant isolation: A sees the doc, B does not
    dash_a = client.get("/api/dashboard", headers=ha).json()
    assert any(d["doc_id"] == row["doc_id"] for d in dash_a["recent_docs"])
    dash_b = client.get("/api/dashboard", headers=hb).json()
    assert all(d["doc_id"] != row["doc_id"] for d in dash_b["recent_docs"])
    assert client.get("/api/review", headers=hb).json()["rows"] == []

    # usage meter counted the upload
    me = client.get("/api/me", headers=ha).json()
    assert me["usage"]["uploads"] >= 1


def test_upload_rejects_non_pdf():
    h = _register()
    r = client.post("/api/upload", headers=h,
                    files={"file": ("notes.txt", b"hello", "text/plain")})
    assert r.status_code == 400
    r = client.post("/api/upload", headers=h,
                    files={"file": ("fake.pdf", b"not a pdf at all", "application/pdf")})
    assert r.status_code == 400


def test_sample_pdf_endpoint_serves_file():
    h = _register()
    r = client.get("/api/sample-pdf/INV_LINEHAUL_A_1041_WB-10231.pdf", headers=h)
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
    # path traversal rejected
    assert client.get("/api/sample-pdf/..%2F..%2Fapp%2Fmain.py", headers=h).status_code in (400, 404)


def test_verify_edits_persist():
    h = _register("Edit Co")
    cost = {"doc_id": "EDIT-1", "filename": "x.pdf", "waybill_id": "WB-99999",
            "doc_type": "Diesel_Toll_Slip", "supplier_name": "Engen",
            "diesel_zar": 100.0, "tolls_zar": 20.0, "subcontractor_zar": 0,
            "standing_time_zar": 0, "confidence_score": 0.5, "human_verified": True}
    r = client.post("/api/costs/verify", headers=h,
                    json={"costs": [cost], "verified_doc_ids": ["EDIT-1"]})
    assert r.status_code == 200
    rows = client.get("/api/review", headers=h).json()["rows"]
    assert len(rows) == 1 and rows[0]["waybill_id"] == "WB-99999"


def test_plan_limit_blocks_upload():
    h = _register("Limited Co")
    me = client.get("/api/me", headers=h).json()
    sqlite_db.set_plan(me["company"]["id"], "trial")
    # burn the trial limit (100)
    import sqlite3
    con = sqlite3.connect(str(sqlite_db.DB_PATH))
    con.execute("INSERT OR REPLACE INTO usage(company_id, month, uploads) VALUES (?, ?, ?)",
                (me["company"]["id"], me["usage"]["month"], 100))
    con.commit(); con.close()
    with open(SAMPLE_PDF, "rb") as f:
        r = client.post("/api/upload", headers=h,
                        files={"file": (SAMPLE_PDF.name, f, "application/pdf")})
    assert r.status_code == 402
