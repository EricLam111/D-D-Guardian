from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from app.db.connection import db_session
from app.domain.evidence_locker import verify_evidence_chain


router = APIRouter(prefix="/api/evidence", tags=["evidence"])


class TamperSimRequest(BaseModel):
    seq_no: int = 1


@router.get("/verify-chain")
def verify_chain():
    with db_session() as conn:
        res = verify_evidence_chain(conn, tamper_seq_no=None)
        snapshots = [
            dict(r)
            for r in conn.execute(
                "SELECT seq_no, snapshot_code, container_number, obstruction_date, sha256_hash, prev_hash, entry_hash, captured_at FROM evidence_snapshots ORDER BY seq_no ASC"
            ).fetchall()
        ]
        return {
            "valid": res.valid,
            "total_snapshots": res.total_snapshots,
            "broken_seq_no": res.broken_seq_no,
            "expected_hash": res.expected_hash,
            "actual_hash": res.actual_hash,
            "message_cn": res.message_cn,
            "snapshots": snapshots,
        }


@router.post("/tamper-sim")
def simulate_tamper(body: TamperSimRequest):
    with db_session() as conn:
        res = verify_evidence_chain(conn, tamper_seq_no=body.seq_no)
        return {
            "valid": res.valid,
            "status": "TAMPER_DETECTED" if not res.valid else "VALID",
            "total_snapshots": res.total_snapshots,
            "broken_seq_no": res.broken_seq_no,
            "expected_hash": res.expected_hash,
            "actual_hash": res.actual_hash,
            "message_cn": res.message_cn,
        }
