from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from fastapi import APIRouter
from pydantic import BaseModel

from app.db.connection import db_session
from app.domain.clock_engine import TariffTier, to_decimal
from app.domain.prepull_arbitrage import compute_prepull_arbitrage


router = APIRouter(prefix="/api", tags=["overview-settings"])


class ModelSettingsUpdate(BaseModel):
    provider: str
    gemini_model: str = "gemini-2.5-flash"
    openai_base_url: str = ""
    openai_model: str = "moss-chat"
    openai_input_mode: str = "TEXT_ANCHOR_ONLY"


@router.get("/overview")
def get_overview():
    with db_session() as conn:
        runs = conn.execute(
            """
            SELECT c.status, a.usd_disputed_equiv
            FROM cases c
            JOIN audit_runs a ON a.case_id = c.id
            """
        ).fetchall()
        pending_or_disputed_usd = sum(
            (Decimal(r["usd_disputed_equiv"]) for r in runs if r["status"] in ("PENDING_GATE", "DISPUTED")),
            Decimal("0.00"),
        )
        cns = conn.execute("SELECT usd_realized_equiv FROM credit_notes").fetchall()
        realized_usd = sum((Decimal(r["usd_realized_equiv"]) for r in cns), Decimal("0.00"))

        # Monitoring Pre-Pull savings
        mon_rows = conn.execute(
            """
            SELECT c.*, cs.contract_id
            FROM containers c
            JOIN cases cs ON cs.id = c.case_id
            WHERE cs.status = 'MONITORING'
            """
        ).fetchall()
        prepull_usd = Decimal("0.00")
        import json

        for mr in mon_rows:
            if mr["contract_id"] and int(mr["current_port_stay_forecast_days"] or 0) > 0:
                sc = conn.execute(
                    "SELECT tiers_json FROM service_contracts WHERE id = ?",
                    (mr["contract_id"],),
                ).fetchone()
                tiers = [
                    TariffTier(
                        start_day=int(t["start_day"]),
                        end_day=int(t["end_day"]) if t["end_day"] is not None else None,
                        rate=to_decimal(t["rate"]),
                    )
                    for t in json.loads(sc["tiers_json"])
                ]
                res = compute_prepull_arbitrage(
                    forecast_stay_days=int(mr["current_port_stay_forecast_days"]),
                    starting_overrun_day=5,
                    demurrage_tiers=tiers,
                    prepull_drayage_cost=mr["prepull_drayage_cost"],
                    offdock_yard_daily_cost=mr["offdock_yard_daily_cost"],
                    detention_free_days=int(mr["detention_free_days"]),
                )
                prepull_usd += res.net_savings

        ms = dict(conn.execute("SELECT * FROM model_settings WHERE id = 1").fetchone())
        snap_count = conn.execute("SELECT COUNT(*) AS cnt FROM evidence_snapshots").fetchone()["cnt"]

        return {
            "pending_disputed_usd": str(pending_or_disputed_usd.quantize(Decimal("0.01"))),
            "realized_savings_usd": str(realized_usd.quantize(Decimal("0.01"))),
            "prepull_arbitrage_usd": str(prepull_usd.quantize(Decimal("0.01"))),
            "evidence_snapshot_count": snap_count,
            "model_settings": ms,
        }


@router.get("/settings/model")
def get_model_settings():
    with db_session() as conn:
        row = conn.execute("SELECT * FROM model_settings WHERE id = 1").fetchone()
        return dict(row)


@router.post("/settings/model")
def update_model_settings(body: ModelSettingsUpdate):
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with db_session() as conn:
        conn.execute(
            """
            UPDATE model_settings
            SET provider = ?, gemini_model = ?, openai_base_url = ?,
                openai_model = ?, openai_input_mode = ?, updated_at = ?
            WHERE id = 1
            """,
            (
                body.provider,
                body.gemini_model,
                body.openai_base_url,
                body.openai_model,
                body.openai_input_mode,
                now_iso,
            ),
        )
        row = conn.execute("SELECT * FROM model_settings WHERE id = 1").fetchone()
        return dict(row)
