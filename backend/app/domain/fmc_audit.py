from __future__ import annotations

from dataclasses import dataclass
from datetime import date


MANDATORY_46_CFR_541_6_FIELDS = (
    "invoice_number",
    "issue_date",
    "last_billing_date",
    "billed_party",
    "container_number",
    "bl_number",
    "port_location",
    "free_time_start_end",
    "last_free_day",
    "applicable_tariff_or_contract",
    "daily_rate_schedule",
    "dispute_contact_channel",
    "dispute_deadline_notice",
)


@dataclass(frozen=True)
class FmcAuditResult:
    applicable: bool
    days_to_invoice: int
    stage1_kill_switch: bool
    defect_codes: tuple[str, ...]
    missing_fields: tuple[str, ...]
    cure_window_active: bool
    cure_window_days_left: int
    advisory_cn: str


def evaluate_fmc_compliance(
    *,
    jurisdiction: str,
    issue_date_str: str,
    last_billing_date_str: str,
    billed_party_eligible: bool,
    present_fields: dict[str, bool],
) -> FmcAuditResult:
    issue_d = date.fromisoformat(issue_date_str)
    last_d = date.fromisoformat(last_billing_date_str)
    days_to_invoice = (issue_d - last_d).days

    if jurisdiction != "US_FMC":
        return FmcAuditResult(
            applicable=False,
            days_to_invoice=days_to_invoice,
            stage1_kill_switch=False,
            defect_codes=(),
            missing_fields=(),
            cure_window_active=False,
            cure_window_days_left=0,
            advisory_cn="非美线法域（适用海运服务长协与履约不能减免规则）",
        )

    defects: list[str] = []
    missing = tuple(f for f in MANDATORY_46_CFR_541_6_FIELDS if not present_fields.get(f, False))

    if days_to_invoice > 30:
        defects.append("ISSUED_AFTER_30_DAYS")
    if not billed_party_eligible:
        defects.append("IMPROPER_BILLED_PARTY")
    if missing:
        defects.append("MISSING_46_CFR_541_6_ELEMENTS")

    kill_switch = ("ISSUED_AFTER_30_DAYS" in defects) or ("IMPROPER_BILLED_PARTY" in defects)

    cure_window_active = False
    cure_days_left = 0
    if not kill_switch and missing and days_to_invoice <= 30:
        cure_window_active = True
        cure_days_left = max(0, 30 - days_to_invoice)

    if "ISSUED_AFTER_30_DAYS" in defects:
        advisory = (
            f"命中 46 CFR § 541.7 永久法定失权：船司于最后计费日后第 {days_to_invoice} 天"
            f"（逾 30 自然日红线）才开具账单，受票方依法免除全部付款义务（$0 拒付）。"
        )
    elif "IMPROPER_BILLED_PARTY" in defects:
        advisory = "命中 46 CFR § 541.4 受票主体不适格瑕疵：账单错开予非签约方，依法退票拒付。"
    elif cure_window_active:
        advisory = (
            f"补正窗口期战术预警（Cure Window）：距最后计费日仅 {days_to_invoice} 天，"
            f"账单缺失 {len(missing)} 项法定要素；距第 31 天船司失权日尚余 {cure_days_left} 天，"
            f"建议勿过早仅以格式瑕疵退票以免提醒船司重开合规账单。"
        )
    else:
        advisory = "美线 46 CFR Part 541 形式要素与 30 天开票时限合规，进入阶段二实质核减。"

    return FmcAuditResult(
        applicable=True,
        days_to_invoice=days_to_invoice,
        stage1_kill_switch=kill_switch,
        defect_codes=tuple(defects),
        missing_fields=missing,
        cure_window_active=cure_window_active,
        cure_window_days_left=cure_days_left,
        advisory_cn=advisory,
    )
