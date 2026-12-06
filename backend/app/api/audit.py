from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from fastapi import APIRouter, File, HTTPException, Query, UploadFile

from app.config import get_settings
from app.db.connection import db_session
from app.extraction.rasterizer import rasterize_pdf_with_anchors, sha256_file
from app.extraction.router import extract_invoice_with_router
from app.services.audit_service import run_case_audit


router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("/cases")
def list_audit_cases():
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT c.*, a.id AS audit_run_id, a.stage1_kill_switch, a.days_to_invoice,
                   a.cure_window_active, a.cure_window_days_left, a.service_contract_override,
                   a.invoiced_total, a.undisputed_payable, a.upstream_disputed_amount,
                   a.downstream_customer_amount, a.internal_ops_amount,
                   a.concurrent_gray_zone_amount, a.usd_disputed_equiv, a.summary_cn,
                   inv.invoice_number, inv.currency AS invoice_currency,
                   cn.credit_note_number, cn.realized_savings_amount
            FROM cases c
            LEFT JOIN audit_runs a ON a.case_id = c.id
            LEFT JOIN carrier_invoices inv ON inv.id = a.invoice_id
            LEFT JOIN credit_notes cn ON cn.case_id = c.id
            ORDER BY c.case_code ASC
            """
        ).fetchall()
        return {"cases": [dict(r) for r in rows]}


@router.get("/cases/{case_id}/timeline")
def get_case_timeline(
    case_id: str,
    include_concurrent: bool = Query(default=False),
):
    with db_session() as conn:
        case_row = conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
        if not case_row:
            raise HTTPException(status_code=404, detail="Case not found")

        inv_row = conn.execute(
            "SELECT * FROM carrier_invoices WHERE case_id = ? LIMIT 1",
            (case_id,),
        ).fetchone()
        if not inv_row:
            raise HTTPException(status_code=400, detail="Case is in monitoring stage without invoice yet")

        # Re-run deterministic audit if concurrent toggle differs from persisted run
        existing_run = conn.execute(
            "SELECT * FROM audit_runs WHERE case_id = ?",
            (case_id,),
        ).fetchone()
        if (
            not existing_run
            or bool(existing_run["include_concurrent_gray_zone"]) != include_concurrent
        ):
            run_case_audit(
                conn,
                case_id=case_id,
                include_concurrent_gray_zone=include_concurrent,
                persist=True,
            )

        audit_row = dict(
            conn.execute("SELECT * FROM audit_runs WHERE case_id = ?", (case_id,)).fetchone()
        )
        audit_row["stage1_defect_codes"] = json.loads(audit_row["stage1_defect_codes_json"])

        daily_rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM daily_clock_ledgers WHERE audit_run_id = ? ORDER BY container_number ASC, cal_date ASC",
                (audit_row["id"],),
            ).fetchall()
        ]
        docs = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM documents WHERE case_id = ? ORDER BY doc_type ASC, id ASC",
                (case_id,),
            ).fetchall()
        ]
        for d in docs:
            d["page_images"] = json.loads(d["page_images_json"])
            d["anchors"] = [
                dict(a)
                for a in conn.execute(
                    "SELECT * FROM spatial_anchors WHERE document_id = ? ORDER BY id ASC",
                    (d["id"],),
                ).fetchall()
            ]

        snapshots = [
            dict(s)
            for s in conn.execute(
                "SELECT * FROM evidence_snapshots WHERE case_id = ? ORDER BY seq_no ASC",
                (case_id,),
            ).fetchall()
        ]
        dossier = conn.execute(
            "SELECT * FROM dispute_dossiers WHERE case_id = ? ORDER BY id DESC LIMIT 1",
            (case_id,),
        ).fetchone()
        credit_note = conn.execute(
            "SELECT * FROM credit_notes WHERE case_id = ? ORDER BY issued_at DESC LIMIT 1",
            (case_id,),
        ).fetchone()

        line_items = [
            dict(li)
            for li in conn.execute(
                "SELECT * FROM invoice_line_items WHERE invoice_id = ?",
                (inv_row["id"],),
            ).fetchall()
        ]

        return {
            "case": dict(case_row),
            "invoice": dict(inv_row),
            "line_items": line_items,
            "audit_run": audit_row,
            "daily_ledger": daily_rows,
            "documents": docs,
            "snapshots": snapshots,
            "dossier": dict(dossier) if dossier else None,
            "credit_note": dict(credit_note) if credit_note else None,
        }


@router.post("/invoices/upload")
async def upload_invoice_pdf(
    case_id: str = Query(default="case-la-001"),
    file: UploadFile = File(...),
):
    settings = get_settings()
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    doc_id = f"doc-upl-{uuid.uuid4().hex[:8]}"
    safe_name = f"{doc_id}_{Path(file.filename or 'invoice.pdf').name}"
    dest_path = settings.storage_dir / safe_name

    raw = await file.read()
    dest_path.write_bytes(raw)
    fhash = sha256_file(dest_path)

    rel_images, anchors = rasterize_pdf_with_anchors(dest_path, settings.storage_dir, doc_id)
    proposal = extract_invoice_with_router(anchors=anchors)

    with db_session() as conn:
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        conn.execute(
            """
            INSERT INTO documents (id, case_id, doc_type, filename, sha256_hash, page_count, page_images_json, uploaded_at)
            VALUES (?, ?, 'CARRIER_INVOICE_UPLOAD', ?, ?, ?, ?, ?)
            """,
            (doc_id, case_id, safe_name, fhash, len(rel_images), json.dumps(rel_images), now_iso),
        )
        for anc in anchors:
            conn.execute(
                """
                INSERT INTO spatial_anchors (id, document_id, page_index, field_key, label, raw_text, ymin, xmin, ymax, xmax)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    anc["id"], doc_id, anc["page_index"], anc["field_key"],
                    anc["label"], anc["raw_text"], anc["ymin"], anc["xmin"], anc["ymax"], anc["xmax"],
                ),
            )

    return {
        "document_id": doc_id,
        "sha256_hash": fhash,
        "page_images": rel_images,
        "anchors_count": len(anchors),
        "extraction_proposal": {
            "provider_used": proposal.provider_used,
            "input_mode": proposal.input_mode,
            "invoice_number": proposal.invoice_number,
            "issue_date": proposal.issue_date,
            "last_billing_date": proposal.last_billing_date,
            "currency": proposal.currency,
            "invoiced_total": proposal.invoiced_total,
            "container_number": proposal.container_number,
            "latency_ms": proposal.latency_ms,
        },
    }
