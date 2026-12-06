from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from app.config import get_settings
from app.db.connection import init_db, db_session
from app.domain.evidence_locker import GENESIS_HASH, canonical_evidence_hash
from app.services.audit_service import run_case_audit
from data.generate_demo_docs import generate_all_golden_fixtures


DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"


def _build_carrier_daily(start_date_str: str, free_days: int, day_rates: list[str]) -> list[dict]:
    """Helper to build carrier-claimed daily schedule for Dual-Timeline Diff."""
    d0 = date.fromisoformat(start_date_str)
    rows = []
    for i in range(free_days):
        rows.append({"cal_date": (d0 + timedelta(days=i)).isoformat(), "status": "FREE_TIME", "rate": "0.00"})
    for j, r in enumerate(day_rates):
        rows.append(
            {"cal_date": (d0 + timedelta(days=free_days + j)).isoformat(), "status": "CHARGED", "rate": r}
        )
    return rows


def seed_database(db_path: Path | None = None, storage_dir: Path | None = None, force_reset: bool = False) -> None:
    settings = get_settings()
    target_db = db_path or settings.database_path
    target_storage = storage_dir or settings.storage_dir

    if force_reset and target_db.exists():
        target_db.unlink()
        wal = Path(str(target_db) + "-wal")
        shm = Path(str(target_db) + "-shm")
        if wal.exists():
            wal.unlink()
        if shm.exists():
            shm.unlink()

    init_db(target_db)

    with db_session(target_db) as conn:
        existing = conn.execute("SELECT COUNT(*) AS cnt FROM cases").fetchone()["cnt"]
        if existing > 0 and not force_reset:
            return

        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        # 1. Pinned FX rates
        fx_data = json.loads((DATA_DIR / "pinned_fx_2026.json").read_text(encoding="utf-8"))
        for ccy, rate in fx_data["rates_to_usd"].items():
            conn.execute(
                "INSERT OR REPLACE INTO pinned_fx_rates (currency, usd_rate, pinned_date) VALUES (?, ?, ?)",
                (ccy, rate, fx_data["pinned_date"]),
            )

        # 2. Port holidays
        hol_data = json.loads((DATA_DIR / "port_holidays_2026.json").read_text(encoding="utf-8"))
        for port_code, items in hol_data.items():
            for it in items:
                conn.execute(
                    "INSERT OR REPLACE INTO port_holidays (port_code, holiday_date, holiday_name) VALUES (?, ?, ?)",
                    (port_code, it["date"], it["name"]),
                )

        # 3. Model settings
        conn.execute(
            """
            INSERT OR REPLACE INTO model_settings (
                id, provider, gemini_model, openai_base_url, openai_model, openai_input_mode, updated_at
            ) VALUES (1, ?, ?, ?, ?, ?, ?)
            """,
            (
                settings.default_model_provider,
                settings.gemini_model,
                settings.openai_base_url,
                settings.openai_model or "moss-chat",
                settings.openai_input_mode,
                now_iso,
            ),
        )

        # 4. Service Contracts & Public Tariffs
        contracts = [
            (
                "sc-la-001", "SC-MAEU-2026-LA01", "MAEU", "Maersk Line", "US_FMC", "USLAX", "40HQ",
                "DEMURRAGE", "DISC_NEXT_DAY", 4, "WORKING_DAYS", 1, "USD",
                json.dumps([
                    {"start_day": 1, "end_day": 4, "rate": "325.00"},
                    {"start_day": 5, "end_day": None, "rate": "450.00"},
                ]),
                0,
            ),
            (
                "sc-ny-002", "SC-COSU-2026-NY12", "COSU", "COSCO Shipping", "US_FMC", "USNYC", "40HQ",
                "DEMURRAGE", "DISC_NEXT_DAY", 5, "CALENDAR_DAYS", 1, "USD",
                json.dumps([
                    {"start_day": 1, "end_day": 2, "rate": "300.00"},
                    {"start_day": 3, "end_day": 6, "rate": "400.00"},
                    {"start_day": 7, "end_day": None, "rate": "600.00"},
                ]),
                0,
            ),
            (
                "pub-rtm-003", "NLRTM_PUBLIC_TARIFF", "HLCU", "Hapag-Lloyd", "EU_UK", "NLRTM", "40HQ",
                "DETENTION", "GTOT_NEXT_DAY", 4, "CALENDAR_DAYS", 1, "EUR",
                json.dumps([
                    {"start_day": 1, "end_day": 4, "rate": "180.00"},
                    {"start_day": 5, "end_day": None, "rate": "240.00"},
                ]),
                1,
            ),
            (
                "sc-rtm-003", "SC-HLCU-2026-EU88", "HLCU", "Hapag-Lloyd", "EU_UK", "NLRTM", "40HQ",
                "DETENTION", "GTOT_NEXT_DAY", 10, "CALENDAR_DAYS", 1, "EUR",
                json.dumps([
                    {"start_day": 1, "end_day": 5, "rate": "120.00"},
                    {"start_day": 6, "end_day": None, "rate": "200.00"},
                ]),
                0,
            ),
            (
                "sc-lgb-004", "SC-ONEY-2026-LGB4", "ONEY", "ONE (Ocean Network Express)", "US_FMC", "USLGB", "40HQ",
                "DEMURRAGE", "DISC_NEXT_DAY", 4, "WORKING_DAYS", 1, "USD",
                json.dumps([
                    {"start_day": 1, "end_day": 4, "rate": "295.00"},
                    {"start_day": 5, "end_day": None, "rate": "450.00"},
                ]),
                0,
            ),
            (
                "sc-hkg-005", "SC-OOLU-2026-HK40RF", "OOLU", "OOCL", "APAC", "HKHKG", "40RF",
                "DEMURRAGE", "DISC_NEXT_DAY", 3, "CALENDAR_DAYS", 1, "HKD",
                json.dumps([
                    {"start_day": 1, "end_day": 3, "rate": "2000.00"},
                    {"start_day": 4, "end_day": None, "rate": "2800.00"},
                ]),
                0,
            ),
        ]
        conn.executemany(
            """
            INSERT INTO service_contracts (
                id, contract_code, carrier_code, carrier_name, jurisdiction, port_code,
                equipment_type, charge_scope, clock_start_mode, free_days, free_day_basis,
                once_on_demurrage, currency, tiers_json, is_public_tariff
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            contracts,
        )

        # 5. Cases (5 Golden Cases)
        cases = [
            (
                "case-la-001", "CASE-2026-LA-001",
                "盐田 → 洛杉矶 · 40HQ 超30天开票法定 $0 拒付",
                "MAEU260981140", "MAEU", "Maersk Line", "APM Terminals Pier 400 (USLAX)",
                "CNYTN", "USLAX", "US_FMC", "Pacific Rim NVOCC Logistics Ltd.", "NVOCC",
                "Shenzhen Apex Electronics Co., Ltd.", "sc-la-001", None, "PENDING_GATE", "USD", now_iso,
            ),
            (
                "case-ny-002", "CASE-2026-NY-002",
                "香港 → 纽约 · 并发海关查验切割 + 无预约锁证 + 18天补正窗口",
                "COSU639182740", "COSU", "COSCO Shipping", "Maher Terminals (USNYC)",
                "HKHKG", "USNYC", "US_FMC", "Pacific Rim NVOCC Logistics Ltd.", "NVOCC",
                "Harborview Homeware Corp.", "sc-ny-002", None, "PENDING_GATE", "USD", now_iso,
            ),
            (
                "case-rtm-003", "CASE-2026-RTM-003",
                "南沙 → 鹿特丹 · 漏挂长协 EUR 纠偏 + 空箱拒收 + 双柜部分核付",
                "HLCURTM2610984", "HLCU", "Hapag-Lloyd", "RWG Terminal & Kramer Empty Depot (NLRTM)",
                "CNNSA", "NLRTM", "EU_UK", "Pacific Rim NVOCC Logistics Ltd.", "NVOCC",
                "EuroSolar GmbH", "sc-rtm-003", "pub-rtm-003", "PENDING_GATE", "EUR", now_iso,
            ),
            (
                "case-lgb-004", "CASE-2026-LGB-004",
                "蛇口 → 长滩 · 在港实时预警 Pre-Pull 套利 ($1,420) + 现场巡检锁证",
                "ONEYSZ2688410", "ONEY", "ONE (Ocean Network Express)", "LBCT Pier E (USLGB)",
                "CNSHK", "USLGB", "US_FMC", "Pacific Rim NVOCC Logistics Ltd.", "NVOCC",
                "WestCoast Outdoor Gear Inc.", "sc-lgb-004", None, "MONITORING", "USD", now_iso,
            ),
            (
                "case-hkg-005", "CASE-2026-HKG-005",
                "曼谷 → 香港葵青 · 40RF 冻柜合规账单零滥诉（100% 下游透明转嫁）",
                "OOLU408819201", "OOLU", "OOCL", "HIT Terminal 9 (HKHKG)",
                "THBKK", "HKHKG", "APAC", "Pacific Rim NVOCC Logistics Ltd.", "NVOCC",
                "Kowloon Fresh Cold-Chain Ltd.", "sc-hkg-005", None, "COMPLIANT_ALLOCATED", "HKD", now_iso,
            ),
        ]
        conn.executemany(
            """
            INSERT INTO cases (
                id, case_code, title, bl_number, carrier_code, carrier_name, terminal_name,
                origin_port, dest_port, jurisdiction, billed_party_name, billed_party_role,
                customer_name, contract_id, public_tariff_id, status, currency, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            cases,
        )

        # 6. Containers
        containers = [
            ("cnt-la-1", "case-la-001", "MSKU8012340", "40HQ", "DEMURRAGE", "2026-10-03", "2026-10-04", "2026-10-21", None, "2026-10-09", 0, "0.00", "0.00", 8),
            ("cnt-ny-1", "case-ny-002", "CSNU7492018", "40HQ", "DEMURRAGE", "2026-10-19", "2026-10-20", "2026-11-05", None, "2026-10-24", 0, "0.00", "0.00", 8),
            ("cnt-rtm-1", "case-rtm-003", "HLXU8100211", "40HQ", "DETENTION", "2026-10-28", "2026-10-29", "2026-11-01", "2026-11-19", "2026-11-11", 0, "0.00", "0.00", 10),
            ("cnt-rtm-2", "case-rtm-003", "HLXU8100227", "40HQ", "DETENTION", "2026-10-28", "2026-10-29", "2026-11-05", "2026-11-18", "2026-11-15", 0, "0.00", "0.00", 10),
            ("cnt-lgb-1", "case-lgb-004", "ONEU9044128", "40HQ", "DEMURRAGE", "2026-11-26", "2026-11-27", None, None, "2026-12-03", 5, "580.00", "50.00", 10),
            ("cnt-hkg-1", "case-hkg-005", "OOLU6029184", "40RF", "DEMURRAGE", "2026-11-11", "2026-11-12", "2026-11-20", None, "2026-11-14", 0, "0.00", "0.00", 4),
        ]
        conn.executemany(
            """
            INSERT INTO containers (
                id, case_id, container_number, equipment_type, charge_type,
                disc_date, avai_date, gtot_date, gtin_date, lfd_date,
                current_port_stay_forecast_days, prepull_drayage_cost,
                offdock_yard_daily_cost, detention_free_days
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            containers,
        )

        # 7. DCSA Events
        events = [
            # Case #1
            ("case-la-001", "cnt-la-1", "DISC", "2026-10-03", None, "APM Pier 400 卸船完成", "CARRIER"),
            ("case-la-001", "cnt-la-1", "GTOT", "2026-10-21", None, "重柜提离码头闸口 (最后计费日)", "CUSTOMER"),
            # Case #2 (Concurrent 10-25..10-26, Independent No Appt 10-27..10-30, Customer 10-31..11-03, Internal 11-04..11-05)
            ("case-ny-002", "cnt-ny-1", "DISC", "2026-10-19", None, "Maher Terminals 卸船完成", "CARRIER"),
            ("case-ny-002", "cnt-ny-1", "HOLD_CUSTOMS", "2026-10-25", "2026-10-26", "US CBP VACIS X光查验扣货", "CUSTOMS"),
            ("case-ny-002", "cnt-ny-1", "NO_TERMINAL_APPT", "2026-10-25", "2026-10-30", "Maher eModal 预约系统连续 6 天无可用提箱号", "TERMINAL"),
            ("case-ny-002", "cnt-ny-1", "CUSTOMER_DELAY", "2026-10-31", "2026-11-03", "下游收货人仓库爆仓延迟安排提柜", "CUSTOMER"),
            ("case-ny-002", "cnt-ny-1", "INTERNAL_OPS_DELAY", "2026-11-04", "2026-11-05", "操作员晚发到货通知延误 2 天", "INTERNAL"),
            ("case-ny-002", "cnt-ny-1", "GTOT", "2026-11-05", None, "重柜提离码头闸口 (最后计费日)", "CUSTOMER"),
            # Case #3
            ("case-rtm-003", "cnt-rtm-1", "GTOT", "2026-11-01", None, "柜A重柜提离闸口", "CUSTOMER"),
            ("case-rtm-003", "cnt-rtm-1", "CUSTOMER_DELAY", "2026-11-12", "2026-11-19", "下游德国工厂拆箱延误 8 天", "CUSTOMER"),
            ("case-rtm-003", "cnt-rtm-1", "GTIN", "2026-11-19", None, "柜A空柜归还", "CUSTOMER"),
            ("case-rtm-003", "cnt-rtm-2", "GTOT", "2026-11-05", None, "柜B重柜提离闸口", "CUSTOMER"),
            ("case-rtm-003", "cnt-rtm-2", "EMPTY_DEPOT_REFUSAL", "2026-11-16", "2026-11-18", "Kramer 指定堆场满载拒收且无免费替代点", "CARRIER"),
            ("case-rtm-003", "cnt-rtm-2", "GTIN", "2026-11-18", None, "柜B空柜归还", "CUSTOMER"),
            # Case #4 (Live Monitoring)
            ("case-lgb-004", "cnt-lgb-1", "ARRI", "2026-11-25", None, "船舶抵达长滩港锚地", "CARRIER"),
            ("case-lgb-004", "cnt-lgb-1", "DISC", "2026-11-26", None, "LBCT Pier E 卸船完成", "CARRIER"),
            ("case-lgb-004", "cnt-lgb-1", "AVAI", "2026-11-27", None, "已放行可提柜，明日即将跳入 Tier 2 ($450/天)", "CARRIER"),
            # Case #5
            ("case-hkg-005", "cnt-hkg-1", "DISC", "2026-11-11", None, "香港 HIT 9 号码头冻柜卸船", "CARRIER"),
            ("case-hkg-005", "cnt-hkg-1", "CUSTOMER_DELAY", "2026-11-15", "2026-11-20", "进口商冷库满库延误提柜 6 天", "CUSTOMER"),
            ("case-hkg-005", "cnt-hkg-1", "GTOT", "2026-11-20", None, "冻柜提离闸口", "CUSTOMER"),
        ]
        conn.executemany(
            """
            INSERT INTO dcsa_events (case_id, container_id, event_code, event_date, end_date, description, actor_side)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            events,
        )

        # 8. Generate realistic PDFs, PNGs, Anchors & Chained Evidence Snapshots
        fixtures = generate_all_golden_fixtures(target_storage)
        for doc in fixtures["documents"]:
            conn.execute(
                """
                INSERT INTO documents (id, case_id, doc_type, filename, sha256_hash, page_count, page_images_json, uploaded_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc["id"], doc["case_id"], doc["doc_type"], doc["filename"],
                    doc["sha256_hash"], doc["page_count"], doc["page_images_json"], now_iso,
                ),
            )
        for anc in fixtures["anchors"]:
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

        prev_hash = GENESIS_HASH
        for snap in fixtures["snapshots"]:
            entry_hash = canonical_evidence_hash(
                prev_hash=prev_hash,
                snapshot_code=snap["snapshot_code"],
                container_number=snap["container_number"],
                obstruction_date=snap["obstruction_date"],
                primary_facility_status=snap["primary_facility_status"],
                alternate_depot_status=snap["alternate_depot_status"],
                sha256_hash=snap["sha256_hash"],
                captured_at=snap["captured_at"],
            )
            conn.execute(
                """
                INSERT INTO evidence_snapshots (
                    snapshot_code, case_id, container_number, evidence_type, portal_source,
                    obstruction_date, primary_facility_status, alternate_depot_status,
                    document_id, image_rel_path, sha256_hash, prev_hash, entry_hash, captured_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    snap["snapshot_code"], snap["case_id"], snap["container_number"],
                    snap["evidence_type"], snap["portal_source"], snap["obstruction_date"],
                    snap["primary_facility_status"], snap["alternate_depot_status"],
                    snap["document_id"], snap["image_rel_path"], snap["sha256_hash"],
                    prev_hash, entry_hash, snap["captured_at"],
                ),
            )
            prev_hash = entry_hash

        # 9. Carrier Invoices & Line Items
        all_13_present = {
            "invoice_number": True, "issue_date": True, "last_billing_date": True,
            "billed_party": True, "container_number": True, "bl_number": True,
            "port_location": True, "free_time_start_end": True, "last_free_day": True,
            "applicable_tariff_or_contract": True, "daily_rate_schedule": True,
            "dispute_contact_channel": True, "dispute_deadline_notice": True,
        }
        missing_2_cfr = dict(all_13_present)
        missing_2_cfr["free_time_start_end"] = False
        missing_2_cfr["dispute_deadline_notice"] = False

        # Invoice #1 ($4,950 LA)
        conn.execute(
            """
            INSERT INTO carrier_invoices (
                id, case_id, document_id, invoice_number, issue_date, last_billing_date,
                billed_party_on_invoice, billed_party_eligible, applied_tariff_code,
                currency, invoiced_total, mandatory_elements_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "inv-la-001", "case-la-001", "doc-inv-la-001", "INV-MAEU-778102",
                "2026-11-28", "2026-10-21", "Pacific Rim NVOCC Logistics Ltd.", 1,
                "SC-MAEU-2026-LA01", "USD", "4950.00", json.dumps(missing_2_cfr),
            ),
        )
        conn.execute(
            """
            INSERT INTO invoice_line_items (
                id, invoice_id, container_id, container_number, charge_type,
                claimed_free_days, claimed_overrun_days, invoiced_amount, carrier_daily_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "line-la-1", "inv-la-001", "cnt-la-1", "MSKU8012340", "DEMURRAGE",
                4, 12, "4950.00",
                json.dumps(_build_carrier_daily("2026-10-04", 6, ["325.00"] * 4 + ["450.00"] * 8)),
            ),
        )

        # Invoice #2 ($6,200 NY, 18 days after GTOT)
        conn.execute(
            """
            INSERT INTO carrier_invoices (
                id, case_id, document_id, invoice_number, issue_date, last_billing_date,
                billed_party_on_invoice, billed_party_eligible, applied_tariff_code,
                currency, invoiced_total, mandatory_elements_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "inv-ny-002", "case-ny-002", "doc-inv-ny-002", "INV-COSU-992041",
                "2026-11-23", "2026-11-05", "Pacific Rim NVOCC Logistics Ltd.", 1,
                "SC-COSU-2026-NY12", "USD", "6200.00", json.dumps(missing_2_cfr),
            ),
        )
        # 2*300 + 4*500 + 6*600 = 600 + 2000 + 3600 = 6200.00
        conn.execute(
            """
            INSERT INTO invoice_line_items (
                id, invoice_id, container_id, container_number, charge_type,
                claimed_free_days, claimed_overrun_days, invoiced_amount, carrier_daily_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "line-ny-1", "inv-ny-002", "cnt-ny-1", "CSNU7492018", "DEMURRAGE",
                5, 12, "6200.00",
                json.dumps(_build_carrier_daily("2026-10-20", 5, ["300.00"] * 2 + ["500.00"] * 4 + ["600.00"] * 6)),
            ),
        )

        # Invoice #3 (EUR 5,600 Rotterdam 2x40HQ, misapplied public tariff)
        conn.execute(
            """
            INSERT INTO carrier_invoices (
                id, case_id, document_id, invoice_number, issue_date, last_billing_date,
                billed_party_on_invoice, billed_party_eligible, applied_tariff_code,
                currency, invoiced_total, mandatory_elements_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "inv-rtm-003", "case-rtm-003", "doc-inv-rtm-003", "INV-HLCU-550192",
                "2026-11-25", "2026-11-19", "Pacific Rim NVOCC Logistics Ltd.", 1,
                "NLRTM_PUBLIC_TARIFF", "EUR", "5600.00", json.dumps(all_13_present),
            ),
        )
        # Container A: 14 overrun days -> 4*180 + 9*240 + 1*220? Let's make exact 4*180 + 9*240 + 220 = 3100, or 14 days
        c3a_rates = ["180.00"] * 4 + ["240.00"] * 9 + ["220.00"]  # 720 + 2160 + 220 = 3100.00
        c3b_rates = ["180.00"] * 4 + ["240.00"] * 4 + ["820.00"]  # 720 + 960 + 820 = 2500.00 (incl. admin/escalation)
        conn.executemany(
            """
            INSERT INTO invoice_line_items (
                id, invoice_id, container_id, container_number, charge_type,
                claimed_free_days, claimed_overrun_days, invoiced_amount, carrier_daily_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    "line-rtm-1", "inv-rtm-003", "cnt-rtm-1", "HLXU8100211", "DETENTION",
                    4, 14, "3100.00", json.dumps(_build_carrier_daily("2026-11-02", 4, c3a_rates)),
                ),
                (
                    "line-rtm-2", "inv-rtm-003", "cnt-rtm-2", "HLXU8100227", "DETENTION",
                    4, 9, "2500.00", json.dumps(_build_carrier_daily("2026-11-06", 4, c3b_rates)),
                ),
            ],
        )

        # Invoice #5 (HKD 14,400 OOCL 40RF compliant)
        conn.execute(
            """
            INSERT INTO carrier_invoices (
                id, case_id, document_id, invoice_number, issue_date, last_billing_date,
                billed_party_on_invoice, billed_party_eligible, applied_tariff_code,
                currency, invoiced_total, mandatory_elements_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "inv-hkg-005", "case-hkg-005", "doc-inv-hkg-005", "INV-OOLU-331088",
                "2026-11-26", "2026-11-20", "Pacific Rim NVOCC Logistics Ltd.", 1,
                "SC-OOLU-2026-HK40RF", "HKD", "14400.00", json.dumps(all_13_present),
            ),
        )
        conn.execute(
            """
            INSERT INTO invoice_line_items (
                id, invoice_id, container_id, container_number, charge_type,
                claimed_free_days, claimed_overrun_days, invoiced_amount, carrier_daily_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "line-hkg-1", "inv-hkg-005", "cnt-hkg-1", "OOLU6029184", "DEMURRAGE",
                3, 6, "14400.00",
                json.dumps(_build_carrier_daily("2026-11-12", 3, ["2000.00"] * 3 + ["2800.00"] * 3)),
            ),
        )

        # 10. Run deterministic audit on invoiced cases (#1, #2, #3, #5)
        for cid in ("case-la-001", "case-ny-002", "case-rtm-003", "case-hkg-005"):
            run_case_audit(conn, case_id=cid, include_concurrent_gray_zone=False, persist=True)
