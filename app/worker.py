"""Docling subprocess worker: python -m app.worker <out_json> <pdf> [<pdf> ...]

Docling's threaded pipeline stalls on an asyncio event loop, so the API runs
extraction as a subprocess and reads back JSON:
    {"rows": [...], "shipments": [...]}
"""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.docling_extractor import extract_document, get_converter  # noqa: E402


def main(argv: list[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if len(argv) < 2:
        print("usage: python -m app.worker <out_json> <pdf> [<pdf> ...]", file=sys.stderr)
        return 2
    out_json, pdfs = Path(argv[0]), [Path(p) for p in argv[1:]]
    converter = get_converter()
    rows, shipments = [], []
    for pdf in pdfs:
        result = extract_document(pdf, converter)
        rows.append(result["row"])
        if result["shipment"] and result["shipment"]["waybill_id"]:
            shipments.append(result["shipment"])
        logging.info("extracted %s conf=%.3f", pdf.name, result["row"]["confidence_score"])
    out_json.write_text(json.dumps({"rows": rows, "shipments": shipments}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
