"""Lightweight PDF extraction (pypdf) for environments where the full Docling
stack (~1.5 GB: torch + layout/table models) cannot ship — e.g. the hosted
public demo tier.

Parses the digital text layer of freight PDFs into the SAME canonical row
shape as app/docling_extractor.py, so the API and UI are engine-agnostic.

Differences vs Docling: no layout model, no table-structure model, no OCR.
Image-only scans produce no text, so they land in the review queue with low
confidence for human entry — the same amber review flow, minus auto-OCR'd
amounts (the full product runs Docling and OCRs those).
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

REVIEW_THRESHOLD = 0.85

MONEY_JUNK_RE = re.compile(r"[RrZz]|\s|,")
WAYBILL_RE = re.compile(r"WB-\d{3,6}")
CORRIDORS = {"JHB to CPT": "JHB_to_CPT", "JHB to DBN": "JHB_to_DBN",
             "JHB to Nelspruit": "JHB_to_Nelspruit"}
CANONICAL_CORRIDORS = set(CORRIDORS.values())
SUPPLIERS = {"SUBCONTRACTOR A": "Linehaul_Subcontractor_A",
             "SUBCONTRACTOR B": "Linehaul_Subcontractor_B",
             "SUBCONTRACTOR C": "Linehaul_Subcontractor_C"}

POD_LABELS = ["Waybill No", "Dispatch Date", "Corridor", "Client Type", "Carrier",
              "Quoted Rate (ZAR)", "Invoice Amount (ZAR)", "POD Signed", "Billed Status"]


def _money(token) -> float | None:
    if token is None:
        return None
    s = MONEY_JUNK_RE.sub("", str(token))
    if not s or not re.search(r"\d", s):
        return None
    try:
        v = float(s)
        return v if v >= 0 else None
    except ValueError:
        return None


def _waybill(text: str) -> str | None:
    m = WAYBILL_RE.search(text or "")
    return m.group(0) if m else None


def _date(token) -> str | None:
    s = str(token or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _classify(text: str, filename: str) -> str:
    t = (text or "").upper()
    if "ENGEN" in t or ("DIESEL" in t and "TOLL" in t):
        return "Diesel_Toll_Slip"
    if "TAX INVOICE" in t and "SUBCONTRACTOR" in t:
        return "Subcontractor_Invoice"
    if "PROOF OF DELIVERY" in t or "WAYBILL" in t:
        return "POD_Scan"
    name = filename.lower()
    if name.startswith("scan_"):
        return "Diesel_Toll_Slip"
    if name.startswith("inv_"):
        return "Subcontractor_Invoice"
    return "POD_Scan"


def _conf(checks: dict, structure: float) -> float:
    parse_rate = sum(1 for v in checks.values() if v) / len(checks) if checks else 0.0
    return round(min(0.4 * structure + 0.6 * parse_rate, 0.999), 3)


def _pod(text: str, checks: dict) -> tuple[dict, dict | None]:
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    label_map: dict[str, str] = {}
    for i, l in enumerate(lines):
        if l in POD_LABELS and i + 1 < len(lines):
            label_map[l] = lines[i + 1]

    def val(k):
        return label_map.get(k)

    waybill = _waybill(val("Waybill No") or text)
    corridor_raw = val("Corridor") or ""
    corridor = CORRIDORS.get(corridor_raw, corridor_raw if corridor_raw in CANONICAL_CORRIDORS else None)
    quoted = _money(val("Quoted Rate (ZAR)"))
    invoice = _money(val("Invoice Amount (ZAR)"))
    pod = val("POD Signed")
    pod_signed = str(pod).strip().upper().startswith("Y") if pod else None
    status = val("Billed Status")
    dispatch = _date(val("Dispatch Date"))
    carrier, client = val("Carrier"), val("Client Type")

    checks.update(waybill_id=waybill is not None, corridor=corridor in CANONICAL_CORRIDORS,
                  quoted_rate=quoted is not None and quoted > 0,
                  invoice_amount=invoice is not None and invoice > 0,
                  pod_signed=pod_signed is not None,
                  billed_status=status in ("Invoiced_Paid", "Unbilled_POD_Pending"),
                  dispatch_date=dispatch is not None,
                  carrier=bool(carrier))
    filled = sum(1 for k in POD_LABELS if val(k))
    conf = _conf(checks, filled / len(POD_LABELS))

    row = dict(doc_type="POD_Scan", supplier_name=carrier or "", waybill_id=waybill or "",
               diesel_zar=0.0, tolls_zar=0.0, subcontractor_zar=0.0, standing_time_zar=0.0,
               confidence_score=conf)
    shipment = None
    if waybill:
        shipment = dict(waybill_id=waybill, dispatch_date=dispatch, corridor=corridor,
                        client_type=client, quoted_rate_zar=quoted, pod_signed=pod_signed,
                        billed_status=status, invoice_amount_zar=invoice, carrier=carrier)
    return row, shipment


def _invoice(text: str, checks: dict) -> tuple[dict, None]:
    sub = standing = 0.0
    waybill = _waybill(text)
    supplier = next((canon for disp, canon in SUPPLIERS.items() if disp in text.upper()), None)
    lines = [l.strip() for l in text.splitlines()]
    matched = 0
    for i, line in enumerate(lines):
        low = line.lower()
        if not (low.startswith("linehaul") or low.startswith("standing time")):
            continue
        # amount sits on its own line after the description (cell-per-line
        # text layout); take the first money value before the totals block
        for follow in lines[i + 1:i + 5]:
            fl = follow.lower()
            if fl.startswith(("subtotal", "vat", "total")):
                break
            amount = _money(follow)
            if amount is not None and WAYBILL_RE.fullmatch(follow) is None:
                if low.startswith("linehaul"):
                    sub += amount
                else:
                    standing += amount
                matched += 1
                break
    checks.update(supplier=supplier is not None, waybill_id=waybill is not None,
                  linehaul_amount=sub > 0, costs_parse=matched >= 1)
    conf = _conf(checks, 1.0 if matched else 0.5)
    row = dict(doc_type="Subcontractor_Invoice", supplier_name=supplier or "",
               waybill_id=waybill or "", diesel_zar=0.0, tolls_zar=0.0,
               subcontractor_zar=round(sub, 2), standing_time_zar=round(standing, 2),
               confidence_score=conf)
    return row, None


def _diesel(text: str, checks: dict) -> tuple[dict, None]:
    waybill = _waybill(text)
    moneys = [v for v in (_money(m.group(0)) for m in re.finditer(r"\d[\d,]*\.\d{2}", text)) if v]
    litres_m = re.search(r"(\d+(?:\.\d+)?)\s*L\b", text)
    diesel = tolls = None
    if len(moneys) >= 3:
        diesel, tolls = moneys[0], moneys[1]
    elif len(moneys) == 2:
        diesel, tolls = moneys
    checks.update(waybill_id=waybill is not None,
                  diesel_amount=diesel is not None and diesel > 0,
                  tolls_amount=tolls is not None and tolls >= 0,
                  litres_qty=litres_m is not None)
    structure = len(moneys) / 3.0 if moneys else 0.0
    conf = _conf(checks, min(structure, 1.0))
    row = dict(doc_type="Diesel_Toll_Slip", supplier_name="Engen",
               waybill_id=waybill or "", diesel_zar=diesel or 0.0, tolls_zar=tolls or 0.0,
               subcontractor_zar=0.0, standing_time_zar=0.0,
               confidence_score=conf)
    return row, None


def extract_document(pdf_path: str | Path) -> dict:
    """One PDF -> {'row': canonical cost row, 'shipment': waybill row | None}."""
    pdf_path = Path(pdf_path)
    from pypdf import PdfReader
    text = "\n".join((p.extract_text() or "") for p in PdfReader(str(pdf_path)).pages)

    checks: dict[str, bool] = {}
    doc_type = _classify(text + " " + pdf_path.stem, pdf_path.name)
    if doc_type == "POD_Scan":
        row, shipment = _pod(text, checks)
    elif doc_type == "Subcontractor_Invoice":
        row, shipment = _invoice(text, checks)
    else:
        row, shipment = _diesel(text, checks)

    row.update(doc_id=pdf_path.stem, filename=pdf_path.name, human_verified=False)
    return dict(row=row, shipment=shipment, checks=checks)
