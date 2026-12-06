from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass


GENESIS_HASH = "0" * 64


def canonical_evidence_hash(
    *,
    prev_hash: str,
    snapshot_code: str,
    container_number: str,
    obstruction_date: str,
    primary_facility_status: str,
    alternate_depot_status: str,
    sha256_hash: str,
    captured_at: str,
) -> str:
    payload = {
        "prev_hash": prev_hash,
        "snapshot_code": snapshot_code,
        "container_number": container_number,
        "obstruction_date": obstruction_date,
        "primary_facility_status": primary_facility_status,
        "alternate_depot_status": alternate_depot_status,
        "sha256_hash": sha256_hash,
        "captured_at": captured_at,
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ChainVerificationResult:
    valid: bool
    total_snapshots: int
    broken_seq_no: int | None
    expected_hash: str | None
    actual_hash: str | None
    message_cn: str


def verify_evidence_chain(
    conn: sqlite3.Connection,
    tamper_seq_no: int | None = None,
) -> ChainVerificationResult:
    rows = conn.execute(
        """
        SELECT seq_no, snapshot_code, container_number, obstruction_date,
               primary_facility_status, alternate_depot_status,
               sha256_hash, prev_hash, entry_hash, captured_at
        FROM evidence_snapshots
        ORDER BY seq_no ASC
        """
    ).fetchall()

    if not rows:
        return ChainVerificationResult(
            valid=True,
            total_snapshots=0,
            broken_seq_no=None,
            expected_hash=None,
            actual_hash=None,
            message_cn="当前暂无锁证快照记录。",
        )

    prev = GENESIS_HASH
    for r in rows:
        seq = int(r["seq_no"])
        file_hash = r["sha256_hash"]
        if tamper_seq_no is not None and seq == tamper_seq_no:
            # Non-destructive 1-byte sandbox tamper simulation
            flipped = "f" if file_hash[0] != "f" else "0"
            file_hash = flipped + file_hash[1:]

        expected = canonical_evidence_hash(
            prev_hash=prev,
            snapshot_code=r["snapshot_code"],
            container_number=r["container_number"],
            obstruction_date=r["obstruction_date"],
            primary_facility_status=r["primary_facility_status"],
            alternate_depot_status=r["alternate_depot_status"],
            sha256_hash=file_hash,
            captured_at=r["captured_at"],
        )
        if r["prev_hash"] != prev or expected != r["entry_hash"]:
            return ChainVerificationResult(
                valid=False,
                total_snapshots=len(rows),
                broken_seq_no=seq,
                expected_hash=expected,
                actual_hash=r["entry_hash"],
                message_cn=(
                    f"检测到锁证链断裂！序号 #{seq} ({r['snapshot_code']}) 指纹不匹配，"
                    f"证据在固化后遭到篡改，已自动阻断对外采信。"
                ),
            )
        prev = r["entry_hash"]

    return ChainVerificationResult(
        valid=True,
        total_snapshots=len(rows),
        broken_seq_no=None,
        expected_hash=prev,
        actual_hash=prev,
        message_cn=f"全链 {len(rows)} 条同步锁证快照 SHA-256 指纹校验全部通过，未被篡改。",
    )
