from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Sequence


ZERO = Decimal("0.00")


def to_decimal(val: str | int | float | Decimal) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class TariffTier:
    start_day: int
    end_day: int | None  # None means open-ended (e.g. Day 6+)
    rate: Decimal


@dataclass(frozen=True)
class ContractTerms:
    contract_code: str
    is_public_tariff: bool
    charge_scope: str  # DEMURRAGE | DETENTION | COMBINED
    clock_start_mode: str  # DISC_NEXT_DAY | AVAI_SAME_DAY | GTOT_NEXT_DAY
    free_days: int
    free_day_basis: str  # WORKING_DAYS | CALENDAR_DAYS
    once_on_demurrage: bool
    currency: str
    tiers: tuple[TariffTier, ...]


@dataclass(frozen=True)
class DailyAttribution:
    cal_date: str
    guardian_status: str
    guardian_rate: Decimal
    causation_tag: str
    reason_cn: str
    anchor_id: str | None = None


def parse_date(s: str) -> date:
    return date.fromisoformat(s)


def is_working_day(d: date, holidays: set[str]) -> bool:
    if d.weekday() >= 5:  # Saturday=5, Sunday=6
        return False
    if d.isoformat() in holidays:
        return False
    return True


def tier_rate_for_overrun_day(overrun_day_index: int, tiers: Sequence[TariffTier]) -> Decimal:
    for t in tiers:
        if overrun_day_index >= t.start_day and (t.end_day is None or overrun_day_index <= t.end_day):
            return t.rate
    return tiers[-1].rate if tiers else ZERO


def base_tier1_rate(tiers: Sequence[TariffTier]) -> Decimal:
    return tiers[0].rate if tiers else ZERO


def compute_clock_days(
    *,
    start_date_str: str,
    end_date_str: str,
    terms: ContractTerms,
    holidays: set[str],
    events_by_date: dict[str, set[str]],
    include_concurrent_gray_zone: bool = False,
    anchor_by_date: dict[str, str] | None = None,
) -> list[DailyAttribution]:
    """
    Deterministic D&D daily clock engine:
    - Free Time respects Working Days (excludes weekends + port holidays) or Calendar Days.
    - Once LFD is passed, Once on Demurrage bills consecutive calendar days unless an independent
      Stop-Clock Event occurs on that date.
    - 3-Tier Concurrent Hold Precedence (ADR-0003):
      1. Independent Carrier/MTO obstruction -> STOP_CLOCK_WAIVED ($0.00, does not consume free/tier counter)
      2. Concurrent (Customs Hold AND Carrier/MTO obstruction) -> CONCURRENT_HOLD:
         - default (include_concurrent_gray_zone=False): Commercial Tier 1 cap (no penalty tier jump)
         - aggressive (include_concurrent_gray_zone=True): $0.00 waived
      3. Pure Customs Hold -> COMMERCIAL_MITIGATION_TIER1 (Tier 1 base rate, no penalty tier jump)
      4. Customer / Internal Ops / Normal Overrun -> progressive Tiered Tariff
    """
    start_d = parse_date(start_date_str)
    end_d = parse_date(end_date_str)
    if terms.clock_start_mode in ("DISC_NEXT_DAY", "GTOT_NEXT_DAY"):
        start_d = start_d + timedelta(days=1)

    anchor_by_date = anchor_by_date or {}
    results: list[DailyAttribution] = []

    free_days_used = 0
    overrun_day_index = 0
    lfd_passed = False
    tier1 = base_tier1_rate(terms.tiers)

    cur = start_d
    while cur <= end_d:
        ds = cur.isoformat()
        ev = events_by_date.get(ds, set())
        anchor_id = anchor_by_date.get(ds)

        has_customs = "HOLD_CUSTOMS" in ev
        has_carrier_mto = bool(
            ev.intersection({"NO_TERMINAL_APPT", "EMPTY_DEPOT_REFUSAL", "CARRIER_OUTAGE"})
        )
        has_internal = "INTERNAL_OPS_DELAY" in ev

        # Check independent Stop-Clock first (Carrier/MTO obstruction with customs cleared)
        if has_carrier_mto and not has_customs:
            reason = (
                "码头预约系统无可用提箱号（已同步锁证），依法/依约停表免计"
                if "NO_TERMINAL_APPT" in ev
                else (
                    "指定空箱堆场爆满拒收且无免费替代归还堆场（双因子锁证），停表免计"
                    if "EMPTY_DEPOT_REFUSAL" in ev
                    else "船司放货/系统异常扣货，停表免计"
                )
            )
            results.append(
                DailyAttribution(
                    cal_date=ds,
                    guardian_status="STOP_CLOCK_WAIVED",
                    guardian_rate=ZERO,
                    causation_tag="CARRIER_MTO_STOP_CLOCK",
                    reason_cn=reason,
                    anchor_id=anchor_id,
                )
            )
            cur += timedelta(days=1)
            continue

        # Free time phase
        if not lfd_passed and free_days_used < terms.free_days:
            if terms.free_day_basis == "WORKING_DAYS" and not is_working_day(cur, holidays):
                results.append(
                    DailyAttribution(
                        cal_date=ds,
                        guardian_status="FREE_EXCLUDED",
                        guardian_rate=ZERO,
                        causation_tag="FREE_TIME",
                        reason_cn="免费期内周末或港口法定假日（不计入免费天数）",
                        anchor_id=anchor_id,
                    )
                )
                cur += timedelta(days=1)
                continue

            free_days_used += 1
            if free_days_used >= terms.free_days:
                lfd_passed = True
            results.append(
                DailyAttribution(
                    cal_date=ds,
                    guardian_status="FREE_TIME",
                    guardian_rate=ZERO,
                    causation_tag="FREE_TIME",
                    reason_cn=f"合同免费期第 {free_days_used}/{terms.free_days} 天（{'最后免费日 LFD' if free_days_used == terms.free_days else '免箱期内'}）",
                    anchor_id=anchor_id,
                )
            )
            cur += timedelta(days=1)
            continue

        # Post-LFD Overrun Phase (Once on Demurrage = consecutive calendar days unless non-once override)
        if not terms.once_on_demurrage and terms.free_day_basis == "WORKING_DAYS" and not is_working_day(cur, holidays):
            results.append(
                DailyAttribution(
                    cal_date=ds,
                    guardian_status="EXCLUDED_HOLIDAY",
                    guardian_rate=ZERO,
                    causation_tag="FREE_TIME",
                    reason_cn="特批非连续计费假日剔除",
                    anchor_id=anchor_id,
                )
            )
            cur += timedelta(days=1)
            continue

        # Concurrent Hold: Customs Hold AND Carrier/MTO obstruction overlap
        if has_customs and has_carrier_mto:
            if include_concurrent_gray_zone:
                results.append(
                    DailyAttribution(
                        cal_date=ds,
                        guardian_status="CONCURRENT_WAIVED",
                        guardian_rate=ZERO,
                        causation_tag="CONCURRENT_HOLD",
                        reason_cn="并发扣货灰区（海关查验∩无预约号）：已勾选一并主张停表全免",
                        anchor_id=anchor_id,
                    )
                )
            else:
                results.append(
                    DailyAttribution(
                        cal_date=ds,
                        guardian_status="CONCURRENT_MITIGATED",
                        guardian_rate=tier1,
                        causation_tag="CONCURRENT_HOLD",
                        reason_cn=f"并发扣货灰区（海关查验∩无预约号）：依 FMC §545.5 审慎切割，按 Tier 1 基础档 {terms.currency} {tier1} 降档核算",
                        anchor_id=anchor_id,
                    )
                )
            cur += timedelta(days=1)
            continue

        # Pure Customs Hold -> Commercial Tier 1 Mitigation
        if has_customs:
            results.append(
                DailyAttribution(
                    cal_date=ds,
                    guardian_status="COMMERCIAL_TIER1",
                    guardian_rate=tier1,
                    causation_tag="COMMERCIAL_MITIGATION",
                    reason_cn=f"纯海关查验超期：申请豁免高阶惩罚跳档，按 Tier 1 基础档 {terms.currency} {tier1} 结算",
                    anchor_id=anchor_id,
                )
            )
            cur += timedelta(days=1)
            continue

        # Normal chargeable overrun day (Customer or Internal Ops)
        overrun_day_index += 1
        rate = tier_rate_for_overrun_day(overrun_day_index, terms.tiers)
        if has_internal:
            results.append(
                DailyAttribution(
                    cal_date=ds,
                    guardian_status="INTERNAL_OPS",
                    guardian_rate=rate,
                    causation_tag="INTERNAL_OPS",
                    reason_cn=f"超期第 {overrun_day_index} 天（内部跟单晚发到货通知损耗，按长协阶梯 {terms.currency} {rate}）",
                    anchor_id=anchor_id,
                )
            )
        else:
            results.append(
                DailyAttribution(
                    cal_date=ds,
                    guardian_status="CUSTOMER_PAYABLE",
                    guardian_rate=rate,
                    causation_tag="CUSTOMER_DELAY",
                    reason_cn=f"超期第 {overrun_day_index} 天（货主提/还箱延误，按有效长协阶梯 {terms.currency} {rate}）",
                    anchor_id=anchor_id,
                )
            )
        cur += timedelta(days=1)

    return results
