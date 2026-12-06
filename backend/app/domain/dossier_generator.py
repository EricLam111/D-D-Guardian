from __future__ import annotations

from decimal import Decimal
from typing import Sequence

from app.domain.clock_engine import ZERO
from app.domain.fmc_audit import FmcAuditResult
from app.domain.liability_split import CaseAuditSplit


def generate_dossiers(
    *,
    case_row: dict,
    invoice_row: dict,
    fmc_result: FmcAuditResult,
    split: CaseAuditSplit,
    snapshots: Sequence[dict],
    strategy_code: str,
    include_concurrent_gray_zone: bool,
) -> tuple[str, str]:
    """
    Injects deterministic numbers (never LLM-computed) into the Upstream Dispute Dossier
    and Downstream Transparent Allocation Statement, strictly in original invoice currency.
    """
    ccy = invoice_row["currency"]
    inv_no = invoice_row["invoice_number"]
    bl_no = case_row["bl_number"]
    carrier = case_row["carrier_name"]
    billed_party = case_row["billed_party_name"]
    customer = case_row["customer_name"]

    if split.upstream_disputed_amount <= ZERO:
        upstream_md = (
            f"# 无上游争议（合规账单提示）\n\n"
            f"- **提单号**：`{bl_no}` | **账单号**：`{inv_no}` | **承运船司**：{carrier}\n"
            f"- **审计结论**：经确定性日历与服务长协核验，本账单计费 `{ccy} {split.invoiced_total}` **100% 合规且无任何免箱期停表事由**。\n"
            f"- **防滥诉门禁**：系统已阻断向上游船司生成拒付函，请直接向下游货主出具透明分摊对账单。"
        )
    else:
        ev_lines = "\n".join(
            f"- `{s['snapshot_code']}` ({s['obstruction_date']}): {s['primary_facility_status']} | {s['alternate_depot_status']} | `SHA-256:{s['sha256_hash'][:16]}...`"
            for s in snapshots
        ) or "- 适用法定程序瑕疵直接抗辩（无需额外港区截图）"

        line_table = "\n".join(
            f"| `{ls.container_number}` | {ls.charge_type} | {ccy} {ls.invoiced_amount} | {ccy} {ls.approved_undisputed_payable} | {ccy} {ls.upstream_disputed_amount} |"
            for ls in split.line_splits
        )

        if fmc_result.stage1_kill_switch:
            legal_basis = (
                f"Pursuant to **46 CFR § 541.7 (OSRA 2022)**, an ocean common carrier must issue a demurrage/detention "
                f"invoice within **30 calendar days** from the date on which the last charge was incurred. "
                f"Invoice `{inv_no}` was issued **{fmc_result.days_to_invoice} days** after last billing date "
                f"(`{invoice_row['last_billing_date']}`), extinguishing the carrier's statutory right to collect."
            )
        else:
            legal_basis = (
                f"Pursuant to **46 CFR § 545.5 (FMC Incentive Principle)** and signed Service Contract "
                f"`{case_row.get('contract_id') or 'N/A'}`, charges incurred during carrier/terminal-caused "
                f"unavailability (zero terminal appointments / empty depot refusal without free alternate return) "
                f"must be waived via Stop-Clock adjustment. "
                + (
                    f"Concurrent customs/terminal overlap days are included as good-faith mitigation claim."
                    if include_concurrent_gray_zone
                    else f"Penalty tier escalations during customs exam are mitigated to Tier 1 base rate."
                )
            )

        upstream_md = (
            f"# Formal Dispute Dossier & Partial Payment Notice (`{inv_no}`)\n\n"
            f"**To:** {carrier} — Billing & D&D Dispute Desk  \n"
            f"**From (Billed Party):** {billed_party}  \n"
            f"**Bill of Lading:** `{bl_no}` | **Strategy:** `{strategy_code}` | **Currency:** `{ccy}`\n\n"
            f"## 1. Deterministic Financial Summary (Original Currency `{ccy}`)\n"
            f"- **Invoiced Total:** `{ccy} {split.invoiced_total}`\n"
            f"- **Approved Undisputed Payable (Released for Payment):** `{ccy} {split.undisputed_payable}`\n"
            f"- **Disputed Hold / Waiver Requested:** **`{ccy} {split.upstream_disputed_amount}`**\n\n"
            f"| Container | Charge Scope | Invoiced | Undisputed Payable | Disputed Hold |\n"
            f"| :--- | :--- | ---: | ---: | ---: |\n"
            f"{line_table}\n\n"
            f"## 2. Statutory & Contractual Basis\n"
            f"{legal_basis}\n\n"
            f"## 3. Contemporaneous SHA-256 Evidence Chain\n"
            f"{ev_lines}\n"
        )

    downstream_md = (
        f"# 下游货主透明费用分摊对账单（Allocation Statement）\n\n"
        f"- **受票托运方（NVOCC）**：{billed_party}\n"
        f"- **结算客户（货主）**：{customer}\n"
        f"- **提单号 / 账单号**：`{bl_no}` / `{inv_no}`（原币种：`{ccy}`）\n\n"
        f"## 费用归因透明切分\n"
        f"- **船司原始账单总额**：`{ccy} {split.invoiced_total}`\n"
        f"- **我司已拦截/正向船司申诉拒付额**：`{ccy} {split.upstream_disputed_amount}`（**不转嫁客户**）\n"
        f"- **我司内部操作损耗自担额**：`{ccy} {split.internal_ops_amount}`（**不转嫁客户**）\n"
        f"- **本次建议客户实际分摊净额**：**`{ccy} {split.downstream_customer_amount}`**\n\n"
        f"> 本对账单已剔除所有码头无预约号、堆场满载拒收及船司高阶惩罚性跳档溢价，仅按客观物流里程碑核算货主侧实际占用天数。"
    )

    return upstream_md, downstream_md
