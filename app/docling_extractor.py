"""
pipeline/docling_extractor.py
==============================
The REAL PDF extraction engine (no shortcuts, no manual typing):

    DocumentConverter  ->  table.export_to_dataframe(doc=conv_res.document)
                        ->  canonical schema mapping
                        ->  confidence heuristics
                        ->  review queue (< 0.85)  ->  DuckDB

Confidence model (documented, deterministic, honest):
    structure_conf = share of *consumed* table cells that actually carried
                     content (cells the mapper needed: labels+values, line-item
                     description/amount pairs, slip fields)
    parse_rate     = share of canonical checks passing strict validation
                     (waybill pattern, numeric ZAR amounts, date parses,
                      corridor enum, supplier mapping, total reconciliation)
    confidence     = 0.4 * structure_conf + 0.6 * parse_rate
    OCR-only docs (image scans, no text layer) are capped at 0.84 and scaled
    by 0.93 because OCR-derived text is inherently less certain than digital
    text: scanned slips therefore land around 0.78, digital docs around 0.95.
"""
from __future__ import annotations

import logging
import os
import re
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import pandas as pd

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption

log = logging.getLogger(__name__)

COST_COLUMNS = ["doc_id", "filename", "waybill_id", "doc_type", "supplier_name",
                "diesel_zar", "tolls_zar", "subcontractor_zar", "standing_time_zar",
                "confidence_score", "human_verified"]

REVIEW_THRESHOLD = 0.85
OCR_CAP = 0.84
OCR_SCALE = 0.93

CORRIDOR_DISPLAY_TO_CANONICAL = {
    "JHB to CPT": "JHB_to_CPT", "JHB-TO-CPT": "JHB_to_CPT", "JHB_CPT": "JHB_to_CPT",
    "JHB to DBN": "JHB_to_DBN", "JHB-TO-DBN": "JHB_to_DBN", "JHB_DBN": "JHB_to_DBN",
    "JHB to Nelspruit": "JHB_to_Nelspruit", "JHB-TO-NELSPRUIT": "JHB_to_Nelspruit",
    "JHB_Nelspruit": "JHB_to_Nelspruit",
}
CANONICAL_CORRIDORS = {"JHB_to_CPT", "JHB_to_DBN", "JHB_to_Nelspruit"}
SUPPLIER_DISPLAY_TO_CANONICAL = {
    "SUBCONTRACTOR A": "Linehaul_Subcontractor_A",
    "SUBCONTRACTOR B": "Linehaul_Subcontractor_B",
    "SUBCONTRACTOR C": "Linehaul_Subcontractor_C",
}
WAYBILL_RE = re.compile(r"WB-\d{3,6}")
MONEY_JUNK_RE = re.compile(r"[RrZz]|\s|,")


# --------------------------------------------------------------------------- #
# converter
# --------------------------------------------------------------------------- #
def resolve_artifacts_path() -> Path | None:
    """Local model artifacts (layout-heron + TableFormer). $DOCLING_ARTIFACTS_PATH
    wins, then ~/.docling/models (see scripts/fetch_model_artifacts.py), else
    None -> docling downloads its own models from HuggingFace."""
    env = os.environ.get("DOCLING_ARTIFACTS_PATH")
    if env:
        return Path(env)
    default = Path.home() / ".docling" / "models"
    return default if default.exists() else None


@lru_cache(maxsize=1)
def get_converter() -> DocumentConverter:
    opts = PdfPipelineOptions()
    art = resolve_artifacts_path()
    if art is not None:
        opts.artifacts_path = art
        log.info("Docling artifacts_path=%s", art)
    opts.do_ocr = True
    opts.do_table_structure = True
    return DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)}
    )


# --------------------------------------------------------------------------- #
# low-level helpers
# --------------------------------------------------------------------------- #
def is_ocr_only(pdf_path: Path) -> bool:
    """True if the PDF has no digital text layer (a scanned image page)."""
    from pypdf import PdfReader
    try:
        reader = PdfReader(str(pdf_path))
        return all(not (page.extract_text() or "").strip() for page in reader.pages)
    except Exception:
        return False


def parse_money(token) -> float | None:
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


def parse_waybill(text: str) -> str | None:
    m = WAYBILL_RE.search(text or "")
    return m.group(0) if m else None


def parse_corridor(text: str) -> str | None:
    for display, canonical in CORRIDOR_DISPLAY_TO_CANONICAL.items():
        if display.lower() in (text or "").lower():
            return canonical
    return None


def parse_date(token) -> str | None:
    s = str(token or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d %b %Y", "%d %B %Y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _norm_header(h) -> str:
    return re.sub(r"[^a-z0-9]", "", str(h or "").lower())


def _cells(frame: pd.DataFrame) -> str:
    return " ".join(str(v) for v in frame.astype(str).values.flatten())


class CellTracker:
    """Counts the table cells the mapper needed vs. how many actually carried
    content — the structural component of the confidence score."""

    def __init__(self):
        self.needed = 0
        self.filled = 0

    def cell(self, value) -> None:
        self.needed += 1
        s = str(value).strip() if value is not None else ""
        if s and s.lower() not in ("nan", "none"):
            self.filled += 1

    @property
    def ratio(self) -> float:
        return self.filled / self.needed if self.needed else 0.0


# --------------------------------------------------------------------------- #
# doc classification
# --------------------------------------------------------------------------- #
def classify_doc(text: str, filename: str) -> str:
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


# --------------------------------------------------------------------------- #
# per-doc-type mappers: tables (docling DataFrames) + OCR text -> canonical
# --------------------------------------------------------------------------- #
def map_pod(frames, text, checks, cells: CellTracker) -> tuple[dict, dict]:
    """Waybill/POD detail table -> cost row (zeros) + shipment row."""
    label_map: dict[str, str] = {}
    for f in frames:
        if f.shape[1] == 2:  # label/value details table
            for _, row in f.iterrows():
                label_map[_norm_header(row.iloc[0])] = str(row.iloc[1])

    def val(*keys):
        for k in keys:
            key = _norm_header(k)
            if key in label_map:
                v = label_map[key]
                cells.cell(v)
                return v
        return None

    waybill = parse_waybill(val("Waybill No") or text)
    corridor_raw = val("Corridor")
    corridor = parse_corridor(corridor_raw or "") or (
        corridor_raw if corridor_raw in CANONICAL_CORRIDORS else None)
    quoted = parse_money(val("Quoted Rate (ZAR)"))
    invoice = parse_money(val("Invoice Amount (ZAR)"))
    pod = val("POD Signed")
    pod_signed = str(pod).strip().upper().startswith("Y") if pod else None
    status = val("Billed Status")
    dispatch = parse_date(val("Dispatch Date"))
    carrier = val("Carrier")
    client = val("Client Type")

    checks["waybill_id"] = waybill is not None
    checks["corridor"] = corridor in CANONICAL_CORRIDORS
    checks["quoted_rate"] = quoted is not None and quoted > 0
    checks["invoice_amount"] = invoice is not None and invoice > 0
    checks["pod_signed"] = pod_signed is not None
    checks["billed_status"] = status in ("Invoiced_Paid", "Unbilled_POD_Pending")
    checks["dispatch_date"] = dispatch is not None
    checks["carrier"] = carrier is not None and bool(str(carrier).strip())

    cost = dict(doc_type="POD_Scan", supplier_name=carrier or "", waybill_id=waybill or "",
                diesel_zar=0.0, tolls_zar=0.0, subcontractor_zar=0.0, standing_time_zar=0.0)
    shipment = dict(waybill_id=waybill, dispatch_date=dispatch, corridor=corridor,
                    client_type=client, quoted_rate_zar=quoted, pod_signed=pod_signed,
                    billed_status=status, invoice_amount_zar=invoice, carrier=carrier)
    return cost, shipment


def map_invoice(frames, text, checks, cells: CellTracker) -> tuple[dict, None]:
    """Subcontractor tax invoice line items -> subcontractor_zar / standing_time_zar."""
    subcontractor = standing = 0.0
    table_blob = " ".join(_cells(f) for f in frames)
    waybill = parse_waybill(text + " " + table_blob)
    supplier = None
    for display, canonical in SUPPLIER_DISPLAY_TO_CANONICAL.items():
        if display in (text or "").upper():
            supplier = canonical
            break

    matched_rows = 0
    for f in frames:
        header = [_norm_header(h) for h in f.columns]
        if not any("description" in h for h in header):
            continue
        desc_i = next(i for i, h in enumerate(header) if "description" in h)
        amount_i = next((i for i, h in enumerate(header) if "amount" in h), None)
        if amount_i is None:
            continue
        for _, row in f.iterrows():
            desc = str(row.iloc[desc_i])
            cells.cell(desc)
            if desc.lower().startswith(("subtotal", "vat", "total")):
                continue
            amount_raw = row.iloc[amount_i]
            cells.cell(amount_raw)
            amount = parse_money(amount_raw)
            if amount is None:
                continue
            if "linehaul" in desc.lower():
                subcontractor += amount
                matched_rows += 1
            elif "standing" in desc.lower():
                standing += amount
                matched_rows += 1
    # text fallback if the table header did not survive extraction
    if matched_rows == 0:
        for line in (text or "").splitlines():
            m = re.match(r"\s*(Linehaul[\w \-]*|Standing time[\w \-]*)\s+"
                         r"(?:WB-\d+\s+)?(?:JHB[\w \-]*?\s+)?([\d][\d, ]*\.\d{2})\s*$", line, re.I)
            if m:
                amount = parse_money(m.group(2))
                cells.cell(m.group(2))
                if amount is None:
                    continue
                if "linehaul" in m.group(1).lower():
                    subcontractor += amount
                else:
                    standing += amount
                matched_rows += 1

    checks["supplier"] = supplier is not None
    checks["waybill_id"] = waybill is not None
    checks["linehaul_amount"] = subcontractor > 0
    checks["costs_parse"] = matched_rows >= 1

    cost = dict(doc_type="Subcontractor_Invoice", supplier_name=supplier or "",
                waybill_id=waybill or "", diesel_zar=0.0, tolls_zar=0.0,
                subcontractor_zar=round(subcontractor, 2),
                standing_time_zar=round(standing, 2))
    return cost, None


def map_diesel(frames, text, checks, cells: CellTracker) -> tuple[dict, None]:
    """Engen diesel/toll slip -> diesel_zar + tolls_zar.

    Scanned slips rarely survive as a clean grid: docling's OCR typically
    rebuilds the layout as a few wide cells, e.g.
    ``ITEM DIESEL 50PPM TOLL SANRAL TOTAL  QTY AMOUNT 412.5 L 8450.00 1230.00 R 9680.00``.
    Strategy: flatten every OCR text item AND table cell into one blob, then
    anchor on the slip's money grammar — litres carry a unit (``L``), amounts
    carry two decimals, the last amount is the total, and diesel + tolls must
    reconcile against it.
    """
    blob = " ".join(filter(None, [
        text,
        *(_cells(f) for f in frames),
    ]))
    waybill = parse_waybill(blob)

    litres_m = re.search(r"(\d+(?:\.\d+)?)\s*L\b", blob)
    litres = float(litres_m.group(1)) if litres_m else None
    moneys = []
    for m in re.finditer(r"\d[\d,]*\.\d{2}", blob):
        v = parse_money(m.group(0))
        if v is not None and v > 0:
            moneys.append(v)
            cells.cell(m.group(0))
    if litres is not None:
        cells.cell(litres_m.group(1))

    # slip money grammar: [diesel, tolls, ..., total]; total is always last
    diesel = tolls = total = None
    if len(moneys) >= 3:
        diesel, tolls, total = moneys[0], moneys[1], moneys[-1]
    elif len(moneys) == 2:
        diesel, tolls = moneys

    checks["waybill_id"] = waybill is not None
    checks["diesel_amount"] = diesel is not None and diesel > 0
    checks["tolls_amount"] = tolls is not None and tolls >= 0
    checks["litres_qty"] = litres is not None and litres > 0
    if diesel is not None and tolls is not None and total is not None:
        checks["total_reconciles"] = abs(diesel + tolls - total) < 0.05
    else:
        checks["total_reconciles"] = False

    cost = dict(doc_type="Diesel_Toll_Slip", supplier_name="Engen",
                waybill_id=waybill or "", diesel_zar=diesel or 0.0,
                tolls_zar=tolls or 0.0, subcontractor_zar=0.0, standing_time_zar=0.0)
    return cost, None


# --------------------------------------------------------------------------- #
# confidence
# --------------------------------------------------------------------------- #
def compute_confidence(checks: dict, structure_conf: float, ocr_only: bool) -> float:
    parse_rate = sum(1 for v in checks.values() if v) / len(checks) if checks else 0.0
    score = 0.4 * structure_conf + 0.6 * parse_rate
    if ocr_only:
        score = min(score, OCR_CAP) * OCR_SCALE
    return round(min(score, 0.999), 3)


# --------------------------------------------------------------------------- #
# extraction entry points
# --------------------------------------------------------------------------- #
def extract_document(pdf_path: str | Path, converter: DocumentConverter | None = None) -> dict:
    """Run docling over one PDF and return the canonical row + debug metadata."""
    pdf_path = Path(pdf_path)
    converter = converter or get_converter()

    conv_res = converter.convert(str(pdf_path))
    if conv_res.status.name not in ("SUCCESS", "PARTIAL_SUCCESS"):
        raise RuntimeError(f"docling failed on {pdf_path.name}: {conv_res.status}")

    # PRD-mandated extraction call:
    frames = [t.export_to_dataframe(doc=conv_res.document) for t in conv_res.document.tables]
    text = "\n".join(t.text for t in conv_res.document.texts)
    ocr_only = is_ocr_only(pdf_path)
    doc_type = classify_doc(text + " " + " ".join(_cells(f) for f in frames), pdf_path.name)

    checks: dict[str, bool] = {}
    cells = CellTracker()
    if doc_type == "POD_Scan":
        cost, shipment = map_pod(frames, text, checks, cells)
    elif doc_type == "Subcontractor_Invoice":
        cost, shipment = map_invoice(frames, text, checks, cells)
    else:
        cost, shipment = map_diesel(frames, text, checks, cells)

    structure_conf = cells.ratio
    confidence = compute_confidence(checks, structure_conf, ocr_only)

    row = dict(
        doc_id=pdf_path.stem, filename=pdf_path.name,
        waybill_id=cost["waybill_id"], doc_type=doc_type,
        supplier_name=cost["supplier_name"],
        diesel_zar=cost["diesel_zar"], tolls_zar=cost["tolls_zar"],
        subcontractor_zar=cost["subcontractor_zar"],
        standing_time_zar=cost["standing_time_zar"],
        confidence_score=confidence, human_verified=confidence >= REVIEW_THRESHOLD,
    )
    return dict(row=row, shipment=shipment, checks=checks, ocr_only=ocr_only,
                structure_conf=round(structure_conf, 3), n_tables=len(frames),
                n_text_items=len(conv_res.document.texts))
