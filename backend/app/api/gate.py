from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.db.connection import db_session
from app.domain.clock_engine import ZERO, to_decimal
from app.services.audit_service import run_case_audit


router = APIRouter(prefix="/api/gate", tags=["gate"])


class ApproveGateRequest(BaseModel):
    approved_by: str = "陈海涛 (高级单证争议主管)"
    approval_note: str = "已核对原始单据坐标与 SHA-256 锁证链，确认放行。"
    strategy_code: str | None = None
    include_concurrent_gray_zone: bool = False


class ResolveCreditNoteRequest(BaseModel):
    credit_note_number: str
    realized_savings_amount: str
    notes: str = "船司已签发贷项凭单核销结案"


@router.post("/cases/{case_id}/approve")
def approve_human_gate(case_id: str, body: ApproveGateRequest):
    with db_session() as conn:
        case_row = conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
        if not case_row:
            raise HTTPException(status_code=404, detail="Case not found")

        run_res = run_case_audit(
            conn,
            case_id=case_id,
            include_concurrent_gray_zone=body.include_concurrent_gray_zone,
            strategy_code=body.strategy_code,
            persist=True,
        )
        split = run_res["split"]
        if split.upstream_disputed_amount <= ZERO:
            raise HTTPException(
                status_code=400,
                detail="防滥诉门禁拦截：该账单无上游争议额 ($0)，禁止向上游船司放行拒付申诉！",
            )

        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        conn.execute(
            """
            UPDATE dispute_dossiers
            SET approved_by = ?, approval_note = ?, approved_at = ?
            WHERE case_id = ?
            """,
            (body.approved_by, body.approval_note, now_iso, case_id),
        )
        conn.execute(
            "UPDATE cases SET status = 'DISPUTED' WHERE id = ?",
            (case_id,),
        )
        dossier = dict(
            conn.execute("SELECT * FROM dispute_dossiers WHERE case_id = ?", (case_id,)).fetchone()
        )
        return {
            "status": "DISPUTED",
            "approved_by": body.approved_by,
            "approved_at": now_iso,
            "upstream_disputed_amount": str(split.upstream_disputed_amount),
            "dossier": dossier,
        }


@router.post("/cases/{case_id}/resolve")
def resolve_via_credit_note(case_id: str, body: ResolveCreditNoteRequest):
    with db_session() as conn:
        case_row = conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
        if not case_row:
            raise HTTPException(status_code=404, detail="Case not found")
        if case_row["status"] not in ("DISPUTED", "PENDING_GATE"):
            raise HTTPException(status_code=400, detail="Case cannot be resolved in current status")

        ccy = case_row["currency"]
        fx_row = conn.execute(
            "SELECT usd_rate FROM pinned_fx_rates WHERE currency = ?",
            (ccy,),
        ).fetchone()
        fx_rate = Decimal(fx_row["usd_rate"]) if fx_row else Decimal("1.0000")
        realized = to_decimal(body.realized_savings_amount)
        usd_equiv = (realized * fx_rate).quantize(Decimal("0.01"))
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        cn_id = f"cn-{uuid.uuid4().hex[:8]}"
        conn.execute("DELETE FROM credit_notes WHERE case_id = ?", (case_id,))
        conn.execute(
            """
            INSERT INTO credit_notes (
                id, case_id, credit_note_number, currency,
                realized_savings_amount, usd_realized_equiv, issued_at, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (cn_id, case_id, body.credit_note_number, ccy, str(realized), str(usd_equiv), now_iso, body.notes),
        )
        conn.execute(
            "UPDATE cases SET status = 'RESOLVED_CREDIT_NOTE' WHERE id = ?",
            (case_id,),
        )
        return {
            "status": "RESOLVED_CREDIT_NOTE",
            "credit_note": {
                "id": cn_id,
                "credit_note_number": body.credit_note_number,
                "currency": ccy,
                "realized_savings_amount": str(realized),
                "usd_realized_equiv": str(usd_equiv),
                "issued_at": now_iso,
            },
        }
