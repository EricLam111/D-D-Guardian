from __future__ import annotations

import os
import sqlite3
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db.connection import db_session
from app.db.seed import seed_database
from app.domain.clock_engine import ContractTerms, TariffTier, compute_clock_days, to_decimal
from app.domain.fmc_audit import evaluate_fmc_compliance
from app.domain.prepull_arbitrage import compute_prepull_arbitrage
from app.main import app


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_dd.db"
    storage = tmp_path / "storage"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("STORAGE_DIR", str(storage))
    seed_database(db_file, storage, force_reset=True)
    return db_file, storage


def test_once_on_demurrage_and_working_days():
    # Thu 2026-10-01 DISC, DISC_NEXT_DAY -> Fri Oct 2 (1), Sat/Sun excluded, Mon Oct 5 (2), Tue Oct 6 (3), Wed Oct 7 (4=LFD)
    # Overrun: Thu Oct 8..Mon Oct 12 = 5 calendar days (incl. Sat Oct 10 & Sun Oct 11 per Once on Demurrage!)
    terms = ContractTerms(
        contract_code="TEST-SC",
        is_public_tariff=False,
        charge_scope="DEMURRAGE",
        clock_start_mode="DISC_NEXT_DAY",
        free_days=4,
        free_day_basis="WORKING_DAYS",
        once_on_demurrage=True,
        currency="USD",
        tiers=(
            TariffTier(1, 3, to_decimal("200.00")),
            TariffTier(4, None, to_decimal("350.00")),
        ),
    )
    days = compute_clock_days(
        start_date_str="2026-10-01",
        end_date_str="2026-10-12",
        terms=terms,
        holidays=set(),
        events_by_date={},
    )
    total = sum((d.guardian_rate for d in days), Decimal("0.00"))
    # 3*200 + 2*350 = 600 + 700 = 1300.00 (Sat & Sun post-LFD billed!)
    assert total == Decimal("1300.00")


def test_fmc_30_day_kill_switch_vs_cure_window():
    fields = {k: True for k in [
        "invoice_number", "issue_date", "last_billing_date", "billed_party",
        "container_number", "bl_number", "port_location", "last_free_day",
        "applicable_tariff_or_contract", "daily_rate_schedule", "dispute_contact_channel",
    ]}
    fields["free_time_start_end"] = False
    fields["dispute_deadline_notice"] = False

    res_late = evaluate_fmc_compliance(
        jurisdiction="US_FMC",
        issue_date_str="2026-11-28",
        last_billing_date_str="2026-10-21",
        billed_party_eligible=True,
        present_fields=fields,
    )
    assert res_late.days_to_invoice == 38
    assert res_late.stage1_kill_switch is True
    assert "ISSUED_AFTER_30_DAYS" in res_late.defect_codes

    res_cure = evaluate_fmc_compliance(
        jurisdiction="US_FMC",
        issue_date_str="2026-11-23",
        last_billing_date_str="2026-11-05",
        billed_party_eligible=True,
        present_fields=fields,
    )
    assert res_cure.days_to_invoice == 18
    assert res_cure.stage1_kill_switch is False
    assert res_cure.cure_window_active is True
    assert res_cure.cure_window_days_left == 12


def test_prepull_arbitrage_case_4_exact_1420():
    res = compute_prepull_arbitrage(
        forecast_stay_days=5,
        starting_overrun_day=5,
        demurrage_tiers=(
            TariffTier(1, 4, to_decimal("295.00")),
            TariffTier(5, None, to_decimal("450.00")),
        ),
        prepull_drayage_cost="580.00",
        offdock_yard_daily_cost="50.00",
        detention_free_days=10,
    )
    assert res.recommended is True
    assert res.projected_demurrage_stay == Decimal("2250.00")
    assert res.net_savings == Decimal("1420.00")


def test_sqlite_evidence_immutability_triggers(isolated_env):
    db_file, _ = isolated_env
    with db_session(db_file) as conn:
        with pytest.raises(sqlite3.DatabaseError, match="Immutable Contemporaneous Evidence"):
            conn.execute("UPDATE evidence_snapshots SET sha256_hash = 'tampered' WHERE seq_no = 1")
        with pytest.raises(sqlite3.DatabaseError, match="Immutable Contemporaneous Evidence"):
            conn.execute("DELETE FROM evidence_snapshots WHERE seq_no = 1")


def test_golden_cases_api_end_to_end(isolated_env):
    with TestClient(app) as client:
        # Case #1: $4,950 FMC kill-switch
        r1 = client.get("/api/audit/cases/case-la-001/timeline")
        assert r1.status_code == 200
        a1 = r1.json()["audit_run"]
        assert a1["stage1_kill_switch"] == 1
        assert a1["undisputed_payable"] == "0.00"
        assert a1["upstream_disputed_amount"] == "4950.00"

        # Case #2: Concurrent hold toggle ($3,400 -> $4,000) & 12-day cure window
        r2_def = client.get("/api/audit/cases/case-ny-002/timeline?include_concurrent=false")
        assert r2_def.status_code == 200
        a2_def = r2_def.json()["audit_run"]
        assert a2_def["cure_window_active"] == 1
        assert a2_def["cure_window_days_left"] == 12
        assert a2_def["upstream_disputed_amount"] == "3400.00"
        assert a2_def["downstream_customer_amount"] == "2000.00"
        assert a2_def["internal_ops_amount"] == "800.00"

        r2_agg = client.get("/api/audit/cases/case-ny-002/timeline?include_concurrent=true")
        assert r2_agg.status_code == 200
        assert r2_agg.json()["audit_run"]["upstream_disputed_amount"] == "4000.00"

        # Case #3: EUR Service Contract override & partial undisputed payable (€1,200 / €4,400)
        r3 = client.get("/api/audit/cases/case-rtm-003/timeline")
        assert r3.status_code == 200
        a3 = r3.json()["audit_run"]
        assert a3["service_contract_override"] == 1
        assert a3["undisputed_payable"] == "1200.00"
        assert a3["upstream_disputed_amount"] == "4400.00"

        # Case #4: Radar Pre-Pull $1,420 + live portal lock
        r4_rad = client.get("/api/radar/containers")
        assert r4_rad.status_code == 200
        lgb = next(c for c in r4_rad.json()["containers"] if c["container_number"] == "ONEU9044128")
        assert lgb["prepull_arbitrage"]["net_savings"] == "1420.00"
        r4_lock = client.post(f"/api/radar/containers/{lgb['id']}/lock-evidence")
        assert r4_lock.status_code == 200
        assert r4_lock.json()["snapshot"]["sha256_hash"]

        # Case #5: Zero-dispute compliant guard blocks upstream gate approval
        r5 = client.get("/api/audit/cases/case-hkg-005/timeline")
        assert r5.status_code == 200
        assert r5.json()["audit_run"]["upstream_disputed_amount"] == "0.00"
        r5_gate = client.post("/api/gate/cases/case-hkg-005/approve", json={"approved_by": "Tester"})
        assert r5_gate.status_code == 400

        # Evidence chain verify & tamper simulation
        rv = client.get("/api/evidence/verify-chain")
        assert rv.status_code == 200
        assert rv.json()["valid"] is True
        rt = client.post("/api/evidence/tamper-sim", json={"seq_no": 1})
        assert rt.status_code == 200
        assert rt.json()["valid"] is False
        assert rt.json()["status"] == "TAMPER_DETECTED"
