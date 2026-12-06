from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Sequence

from app.domain.clock_engine import ZERO, DailyAttribution, to_decimal
from app.domain.fmc_audit import FmcAuditResult


@dataclass(frozen=True)
class LineItemSplit:
    container_id: str
    container_number: str
    charge_type: str
    invoiced_amount: Decimal
    approved_undisputed_payable: Decimal
    upstream_disputed_amount: Decimal
    downstream_customer_amount: Decimal
    internal_ops_amount: Decimal
    concurrent_gray_zone_amount: Decimal
    commercial_mitigation_savings: Decimal


@dataclass(frozen=True)
class CaseAuditSplit:
    invoiced_total: Decimal
    undisputed_payable: Decimal
    upstream_disputed_amount: Decimal
    downstream_customer_amount: Decimal
    internal_ops_amount: Decimal
    concurrent_gray_zone_amount: Decimal
    commercial_mitigation_savings: Decimal
    usd_disputed_equiv: Decimal
    line_splits: tuple[LineItemSplit, ...]


def compute_liability_split(
    *,
    fmc_result: FmcAuditResult,
    line_inputs: Sequence[dict],
    fx_rate_to_usd: Decimal,
    include_concurrent_gray_zone: bool = False,
) -> CaseAuditSplit:
    """
    Aggregates container-level DailyAttribution ledgers into:
    - Approved Undisputed Payable (protects credit & avoids cargo hold)
    - Upstream Disputed Amount (kept in original invoice currency)
    - 3-Bucket Split: Upstream Disputed / Downstream Customer / Internal Ops
    """
    line_splits: list[LineItemSplit] = []
    tot_inv = ZERO
    tot_undisp = ZERO
    tot_up = ZERO
    tot_cust = ZERO
    tot_int = ZERO
    tot_gray = ZERO
    tot_mit = ZERO

    for item in line_inputs:
        inv_amt = to_decimal(item["invoiced_amount"])
        days: list[DailyAttribution] = item["daily_attributions"]
        carrier_daily: list[dict] = item["carrier_daily"]
        tier1_rate = to_decimal(item.get("tier1_rate", "0.00"))

        if fmc_result.stage1_kill_switch:
            # Statutory $0 payable under 46 CFR Part 541
            line_splits.append(
                LineItemSplit(
                    container_id=item["container_id"],
                    container_number=item["container_number"],
                    charge_type=item["charge_type"],
                    invoiced_amount=inv_amt,
                    approved_undisputed_payable=ZERO,
                    upstream_disputed_amount=inv_amt,
                    downstream_customer_amount=ZERO,
                    internal_ops_amount=ZERO,
                    concurrent_gray_zone_amount=ZERO,
                    commercial_mitigation_savings=ZERO,
                )
            )
            tot_inv += inv_amt
            tot_up += inv_amt
            continue

        cust_amt = ZERO
        int_amt = ZERO
        gray_amt = ZERO
        mit_savings = ZERO

        carrier_by_date = {c["cal_date"]: to_decimal(c.get("rate", "0.00")) for c in carrier_daily}

        for d in days:
            c_rate = carrier_by_date.get(d.cal_date, ZERO)
            if d.causation_tag == "CUSTOMER_DELAY":
                cust_amt += d.guardian_rate
            elif d.causation_tag == "INTERNAL_OPS":
                int_amt += d.guardian_rate
            elif d.causation_tag == "COMMERCIAL_MITIGATION":
                cust_amt += d.guardian_rate
                if c_rate > d.guardian_rate:
                    mit_savings += (c_rate - d.guardian_rate)
            elif d.causation_tag == "CONCURRENT_HOLD":
                if include_concurrent_gray_zone:
                    # Waived to $0 in aggressive claim; gray_amt tracks waived Tier 1 amount
                    gray_amt += tier1_rate
                else:
                    # Default conservative split: Tier 1 payable to carrier/customer, Tier 2+ jump disputed
                    cust_amt += d.guardian_rate
                    gray_amt += d.guardian_rate
                    if c_rate > d.guardian_rate:
                        mit_savings += (c_rate - d.guardian_rate)

        undisp = cust_amt + int_amt
        if undisp > inv_amt:
            undisp = inv_amt
        up_disp = max(ZERO, inv_amt - undisp)

        line_splits.append(
            LineItemSplit(
                container_id=item["container_id"],
                container_number=item["container_number"],
                charge_type=item["charge_type"],
                invoiced_amount=inv_amt,
                approved_undisputed_payable=undisp,
                upstream_disputed_amount=up_disp,
                downstream_customer_amount=cust_amt,
                internal_ops_amount=int_amt,
                concurrent_gray_zone_amount=gray_amt,
                commercial_mitigation_savings=mit_savings,
            )
        )
        tot_inv += inv_amt
        tot_undisp += undisp
        tot_up += up_disp
        tot_cust += cust_amt
        tot_int += int_amt
        tot_gray += gray_amt
        tot_mit += mit_savings

    usd_equiv = (tot_up * fx_rate_to_usd).quantize(Decimal("0.01"))
    return CaseAuditSplit(
        invoiced_total=tot_inv,
        undisputed_payable=tot_undisp,
        upstream_disputed_amount=tot_up,
        downstream_customer_amount=tot_cust,
        internal_ops_amount=tot_int,
        concurrent_gray_zone_amount=tot_gray,
        commercial_mitigation_savings=tot_mit,
        usd_disputed_equiv=usd_equiv,
        line_splits=tuple(line_splits),
    )
