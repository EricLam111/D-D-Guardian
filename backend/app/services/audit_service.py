from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from app.domain.clock_engine import ContractTerms, TariffTier, compute_clock_days, to_decimal
from app.domain.dossier_generator import generate_dossiers
from app.domain.fmc_audit import evaluate_fmc_compliance
from app.domain.liability_split import compute_liability_split


def _load_holidays(conn: sqlite3.Connection, port_code: str) -> set[str]:
    rows = conn.execute(
        "SELECT holiday_date FROM port_holidays WHERE port_code = ?",
        (port_code,),
    ).fetchall()
    return {r["holiday_date"] for r in rows}


def _load_fx_rate(conn: sqlite3.Connection, currency: str) -> Decimal:
    row = conn.execute(
        "SELECT usd_rate FROM pinned_fx_rates WHERE currency = ?",
        (currency,),
    ).fetchone()
    return Decimal(row["usd_rate"]) if row else Decimal("1.0000")


def _load_contract_terms(conn: sqlite3.Connection, contract_id: str) -> ContractTerms:
    row = conn.execute(
        "SELECT * FROM service_contracts WHERE id = ?",
        (contract_id,),
    ).fetchone()
    tiers_raw = json.loads(row["tiers_json"])
    tiers = tuple(
        TariffTier(
            start_day=int(t["start_day"]),
            end_day=int(t["end_day"]) if t["end_day"] is not None else None,
            rate=to_decimal(t["rate"]),
        )
        for t in tiers_raw
    )
    return ContractTerms(
        contract_code=row["contract_code"],
        is_public_tariff=bool(row["is_public_tariff"]),
        charge_scope=row["charge_scope"],
        clock_start_mode=row["clock_start_mode"],
        free_days=int(row["free_days"]),
        free_day_basis=row["free_day_basis"],
        once_on_demurrage=bool(row["once_on_demurrage"]),
        currency=row["currency"],
        tiers=tiers,
    )


def run_case_audit(
    conn: sqlite3.Connection,
    *,
    case_id: str,
    include_concurrent_gray_zone: bool = False,
    strategy_code: str | None = None,
    persist: bool = True,
) -> dict:
    case_row = dict(conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone())
    inv_row = dict(
        conn.execute(
            "SELECT * FROM carrier_invoices WHERE case_id = ? ORDER BY issue_date DESC LIMIT 1",
            (case_id,),
        ).fetchone()
    )
    line_rows = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM invoice_line_items WHERE invoice_id = ?",
            (inv_row["id"],),
        ).fetchall()
    ]

    effective_contract_id = case_row["contract_id"] or case_row["public_tariff_id"]
    terms = _load_contract_terms(conn, effective_contract_id)
    sc_override = bool(
        case_row["contract_id"]
        and inv_row["applied_tariff_code"] != terms.contract_code
    )

    holidays = _load_holidays(conn, case_row["dest_port"])
    fx_rate = _load_fx_rate(conn, inv_row["currency"])

    fmc_res = evaluate_fmc_compliance(
        jurisdiction=case_row["jurisdiction"],
        issue_date_str=inv_row["issue_date"],
        last_billing_date_str=inv_row["last_billing_date"],
        billed_party_eligible=bool(inv_row["billed_party_eligible"]),
        present_fields=json.loads(inv_row["mandatory_elements_json"]),
    )

    snapshots = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM evidence_snapshots WHERE case_id = ? ORDER BY seq_no ASC",
            (case_id,),
        ).fetchall()
    ]
    snap_anchor_by_date: dict[str, str] = {}
    for s in snapshots:
        anc = conn.execute(
            "SELECT id FROM spatial_anchors WHERE document_id = ? LIMIT 1",
            (s["document_id"],),
        ).fetchone()
        if anc:
            snap_anchor_by_date[s["obstruction_date"]] = anc["id"]

    inv_anchor = conn.execute(
        "SELECT id FROM spatial_anchors WHERE document_id = ? LIMIT 1",
        (inv_row["document_id"],),
    ).fetchone()
    default_inv_anchor = inv_anchor["id"] if inv_anchor else None

    line_inputs: list[dict] = []
    all_daily_ledgers: list[dict] = []

    for line in line_rows:
        cont = dict(
            conn.execute("SELECT * FROM containers WHERE id = ?", (line["container_id"],)).fetchone()
        )
        ev_rows = conn.execute(
            "SELECT * FROM dcsa_events WHERE container_id = ?",
            (cont["id"],),
        ).fetchall()
        events_by_date: dict[str, set[str]] = {}
        from datetime import date, timedelta

        for er in ev_rows:
            d0 = date.fromisoformat(er["event_date"])
            d1 = date.fromisoformat(er["end_date"]) if er["end_date"] else d0
            c = d0
            while c <= d1:
                events_by_date.setdefault(c.isoformat(), set()).add(er["event_code"])
                c += timedelta(days=1)

        if line["charge_type"] == "DETENTION":
            start_dt = cont["gtot_date"]
            end_dt = cont["gtin_date"]
        else:
            start_dt = cont["disc_date"]
            end_dt = cont["gtot_date"] or inv_row["last_billing_date"]

        daily_attr = compute_clock_days(
            start_date_str=start_dt,
            end_date_str=end_dt,
            terms=terms,
            holidays=holidays,
            events_by_date=events_by_date,
            include_concurrent_gray_zone=include_concurrent_gray_zone,
            anchor_by_date=snap_anchor_by_date,
        )

        carrier_daily = json.loads(line["carrier_daily_json"])
        carrier_map = {c["cal_date"]: c for c in carrier_daily}

        for da in daily_attr:
            cd = carrier_map.get(da.cal_date, {"status": "CHARGED", "rate": "0.00"})
            all_daily_ledgers.append(
                {
                    "container_id": cont["id"],
                    "container_number": cont["container_number"],
                    "cal_date": da.cal_date,
                    "carrier_status": cd["status"],
                    "carrier_rate": str(to_decimal(cd["rate"])),
                    "guardian_status": "FMC_KILL_SWITCH" if fmc_res.stage1_kill_switch else da.guardian_status,
                    "guardian_rate": "0.00" if fmc_res.stage1_kill_switch else str(da.guardian_rate),
                    "causation_tag": "STATUTORY_DEFECT" if fmc_res.stage1_kill_switch else da.causation_tag,
                    "reason_cn": (
                        "命中 46 CFR §541.7 超30天开票失权，整单法定免付 $0"
                        if fmc_res.stage1_kill_switch
                        else da.reason_cn
                    ),
                    "anchor_id": da.anchor_id or default_inv_anchor,
                }
            )

        line_inputs.append(
            {
                "container_id": cont["id"],
                "container_number": cont["container_number"],
                "charge_type": line["charge_type"],
                "invoiced_amount": line["invoiced_amount"],
                "daily_attributions": daily_attr,
                "carrier_daily": carrier_daily,
                "tier1_rate": str(terms.tiers[0].rate),
            }
        )

    split = compute_liability_split(
        fmc_result=fmc_res,
        line_inputs=line_inputs,
        fx_rate_to_usd=fx_rate,
        include_concurrent_gray_zone=include_concurrent_gray_zone,
    )

    strat = strategy_code or (
        "FMC_30D_KILL_SWITCH"
        if fmc_res.stage1_kill_switch
        else (
            "COMPLIANT_DOWNSTREAM_ALLOCATION"
            if split.upstream_disputed_amount == Decimal("0.00")
            else ("CONTRACT_OVERRIDE_STOP_CLOCK" if sc_override else "STOP_CLOCK_AND_TIER_MITIGATION")
        )
    )

    upstream_md, downstream_md = generate_dossiers(
        case_row=case_row,
        invoice_row=inv_row,
        fmc_result=fmc_res,
        split=split,
        snapshots=snapshots,
        strategy_code=strat,
        include_concurrent_gray_zone=include_concurrent_gray_zone,
    )

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    audit_id = f"aud-{case_id}-{uuid.uuid4().hex[:6]}"

    if persist:
        conn.execute("DELETE FROM audit_runs WHERE case_id = ?", (case_id,))
        conn.execute(
            """
            INSERT INTO audit_runs (
                id, case_id, invoice_id, include_concurrent_gray_zone,
                stage1_kill_switch, stage1_defect_codes_json, days_to_invoice,
                cure_window_active, cure_window_days_left, service_contract_override,
                invoiced_total, undisputed_payable, upstream_disputed_amount,
                downstream_customer_amount, internal_ops_amount,
                concurrent_gray_zone_amount, commercial_mitigation_savings,
                usd_disputed_equiv, summary_cn, audited_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                audit_id,
                case_id,
                inv_row["id"],
                1 if include_concurrent_gray_zone else 0,
                1 if fmc_res.stage1_kill_switch else 0,
                json.dumps(list(fmc_res.defect_codes)),
                fmc_res.days_to_invoice,
                1 if fmc_res.cure_window_active else 0,
                fmc_res.cure_window_days_left,
                1 if sc_override else 0,
                str(split.invoiced_total),
                str(split.undisputed_payable),
                str(split.upstream_disputed_amount),
                str(split.downstream_customer_amount),
                str(split.internal_ops_amount),
                str(split.concurrent_gray_zone_amount),
                str(split.commercial_mitigation_savings),
                str(split.usd_disputed_equiv),
                fmc_res.advisory_cn,
                now_iso,
            ),
        )
        for dl in all_daily_ledgers:
            conn.execute(
                """
                INSERT INTO daily_clock_ledgers (
                    audit_run_id, container_id, container_number, cal_date,
                    carrier_status, carrier_rate, guardian_status, guardian_rate,
                    causation_tag, reason_cn, anchor_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    audit_id,
                    dl["container_id"],
                    dl["container_number"],
                    dl["cal_date"],
                    dl["carrier_status"],
                    dl["carrier_rate"],
                    dl["guardian_status"],
                    dl["guardian_rate"],
                    dl["causation_tag"],
                    dl["reason_cn"],
                    dl["anchor_id"],
                ),
            )
        conn.execute("DELETE FROM dispute_dossiers WHERE case_id = ?", (case_id,))
        conn.execute(
            """
            INSERT INTO dispute_dossiers (
                id, case_id, audit_run_id, strategy_code,
                upstream_letter_md, downstream_statement_md,
                approved_by, approval_note, approved_at
            ) VALUES (?, ?, ?, ?, ?, ?, NULL, NULL, NULL)
            """,
            (
                f"dos-{case_id}-{uuid.uuid4().hex[:6]}",
                case_id,
                audit_id,
                strat,
                upstream_md,
                downstream_md,
            ),
        )

    return {
        "audit_run_id": audit_id,
        "fmc_result": fmc_res,
        "service_contract_override": sc_override,
        "split": split,
        "daily_ledgers": all_daily_ledgers,
        "strategy_code": strat,
        "upstream_letter_md": upstream_md,
        "downstream_statement_md": downstream_md,
    }
