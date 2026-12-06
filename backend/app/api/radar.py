from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from fastapi import APIRouter, HTTPException

from app.config import get_settings
from app.db.connection import db_session
from app.domain.clock_engine import TariffTier, to_decimal
from app.domain.evidence_locker import GENESIS_HASH, canonical_evidence_hash
from app.domain.prepull_arbitrage import compute_prepull_arbitrage
from data.generate_demo_docs import render_portal_snapshot_png


router = APIRouter(prefix="/api/radar", tags=["radar"])


@router.get("/containers")
def list_radar_containers():
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT c.*, cs.case_code, cs.title AS case_title, cs.bl_number, cs.carrier_name,
                   cs.terminal_name, cs.dest_port, cs.jurisdiction, cs.status AS case_status,
                   cs.contract_id, cs.currency
            FROM containers c
            JOIN cases cs ON cs.id = c.case_id
            ORDER BY CASE WHEN cs.status = 'MONITORING' THEN 0 ELSE 1 END, c.lfd_date ASC
            """
        ).fetchall()

        items = []
        for r in rows:
            d = dict(r)
            events = [
                dict(e)
                for e in conn.execute(
                    "SELECT * FROM dcsa_events WHERE container_id = ? ORDER BY event_date ASC, id ASC",
                    (d["id"],),
                ).fetchall()
            ]
            snapshots = [
                dict(s)
                for s in conn.execute(
                    "SELECT * FROM evidence_snapshots WHERE case_id = ? AND container_number = ? ORDER BY seq_no DESC",
                    (d["case_id"], d["container_number"]),
                ).fetchall()
            ]
            prepull = None
            if d["contract_id"] and int(d["current_port_stay_forecast_days"] or 0) > 0:
                sc = conn.execute(
                    "SELECT tiers_json FROM service_contracts WHERE id = ?",
                    (d["contract_id"],),
                ).fetchone()
                tiers_raw = json.loads(sc["tiers_json"])
                tiers = [
                    TariffTier(
                        start_day=int(t["start_day"]),
                        end_day=int(t["end_day"]) if t["end_day"] is not None else None,
                        rate=to_decimal(t["rate"]),
                    )
                    for t in tiers_raw
                ]
                res = compute_prepull_arbitrage(
                    forecast_stay_days=int(d["current_port_stay_forecast_days"]),
                    starting_overrun_day=5,  # jumping into Tier 2 tomorrow
                    demurrage_tiers=tiers,
                    prepull_drayage_cost=d["prepull_drayage_cost"],
                    offdock_yard_daily_cost=d["offdock_yard_daily_cost"],
                    detention_free_days=int(d["detention_free_days"]),
                )
                prepull = {
                    "recommended": res.recommended,
                    "forecast_stay_days": res.forecast_stay_days,
                    "projected_demurrage_stay": str(res.projected_demurrage_stay),
                    "prepull_drayage_cost": str(res.prepull_drayage_cost),
                    "offdock_yard_total_cost": str(res.offdock_yard_total_cost),
                    "excess_detention_cost": str(res.excess_detention_cost),
                    "total_prepull_cost": str(res.total_prepull_cost),
                    "net_savings": str(res.net_savings),
                    "recommendation_cn": res.recommendation_cn,
                }

            risk_level = (
                "HIGH_JUMP_TOMORROW"
                if d["case_status"] == "MONITORING"
                else ("COMPLIANT" if d["case_status"] == "COMPLIANT_ALLOCATED" else "INVOICED_AUDIT")
            )
            items.append(
                {
                    **d,
                    "risk_level": risk_level,
                    "dcsa_events": events,
                    "snapshots": snapshots,
                    "prepull_arbitrage": prepull,
                }
            )
        return {"containers": items}


@router.post("/containers/{container_id}/lock-evidence")
def lock_portal_evidence(container_id: str):
    settings = get_settings()
    with db_session() as conn:
        cont = conn.execute(
            """
            SELECT c.*, cs.terminal_name, cs.dest_port, cs.carrier_code
            FROM containers c
            JOIN cases cs ON cs.id = c.case_id
            WHERE c.id = ?
            """,
            (container_id,),
        ).fetchone()
        if not cont:
            raise HTTPException(status_code=404, detail="Container not found")

        cont_d = dict(cont)
        last_row = conn.execute(
            "SELECT entry_hash FROM evidence_snapshots ORDER BY seq_no DESC LIMIT 1"
        ).fetchone()
        prev_hash = last_row["entry_hash"] if last_row else GENESIS_HASH

        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        obstruction_date = "2026-12-06"
        snap_code = f"SNAP-LIVE-{uuid.uuid4().hex[:6].upper()}"
        doc_id = f"doc-snap-{uuid.uuid4().hex[:8]}"

        img_name, file_hash, anchors = render_portal_snapshot_png(
            storage_dir=settings.storage_dir,
            doc_id=doc_id,
            snapshot_code=snap_code,
            portal_source=f"{cont_d['terminal_name']} Appointment & Empty Return Matrix",
            container_number=cont_d["container_number"],
            obstruction_date=obstruction_date,
            primary_status="0 PICKUP APPOINTMENTS AVAILABLE (ALL SHIFTS LOCKED)",
            alternate_status="0 FREE ALTERNATE RETURN DEPOTS AVAILABLE",
            captured_at=now_iso,
        )

        conn.execute(
            """
            INSERT INTO documents (id, case_id, doc_type, filename, sha256_hash, page_count, page_images_json, uploaded_at)
            VALUES (?, ?, 'PORTAL_SNAPSHOT', ?, ?, 1, ?, ?)
            """,
            (doc_id, cont_d["case_id"], img_name, file_hash, json.dumps([img_name]), now_iso),
        )
        for anc in anchors:
            conn.execute(
                """
                INSERT INTO spatial_anchors (id, document_id, page_index, field_key, label, raw_text, ymin, xmin, ymax, xmax)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    anc["id"], anc["document_id"], anc["page_index"], anc["field_key"],
                    anc["label"], anc["raw_text"], anc["ymin"], anc["xmin"], anc["ymax"], anc["xmax"],
                ),
            )

        primary_txt = "0 Pickup Appointments Available (All Shifts Sold Out)"
        alt_txt = "0 Free Alternate Return Depots Available"
        entry_hash = canonical_evidence_hash(
            prev_hash=prev_hash,
            snapshot_code=snap_code,
            container_number=cont_d["container_number"],
            obstruction_date=obstruction_date,
            primary_facility_status=primary_txt,
            alternate_depot_status=alt_txt,
            sha256_hash=file_hash,
            captured_at=now_iso,
        )

        cur = conn.execute(
            """
            INSERT INTO evidence_snapshots (
                snapshot_code, case_id, container_number, evidence_type, portal_source,
                obstruction_date, primary_facility_status, alternate_depot_status,
                document_id, image_rel_path, sha256_hash, prev_hash, entry_hash, captured_at
            ) VALUES (?, ?, ?, 'NO_TERMINAL_APPT', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                snap_code,
                cont_d["case_id"],
                cont_d["container_number"],
                cont_d["terminal_name"],
                obstruction_date,
                primary_txt,
                alt_txt,
                doc_id,
                img_name,
                file_hash,
                prev_hash,
                entry_hash,
                now_iso,
            ),
        )
        seq_no = cur.lastrowid

        return {
            "snapshot": {
                "seq_no": seq_no,
                "snapshot_code": snap_code,
                "case_id": cont_d["case_id"],
                "container_number": cont_d["container_number"],
                "obstruction_date": obstruction_date,
                "primary_facility_status": primary_txt,
                "alternate_depot_status": alt_txt,
                "image_rel_path": img_name,
                "sha256_hash": file_hash,
                "prev_hash": prev_hash,
                "entry_hash": entry_hash,
                "captured_at": now_iso,
                "anchors": anchors,
            }
        }
