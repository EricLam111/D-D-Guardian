from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Sequence

from app.domain.clock_engine import ZERO, TariffTier, tier_rate_for_overrun_day, to_decimal


@dataclass(frozen=True)
class PrePullArbitrageResult:
    recommended: bool
    forecast_stay_days: int
    projected_demurrage_stay: Decimal
    prepull_drayage_cost: Decimal
    offdock_yard_total_cost: Decimal
    excess_detention_cost: Decimal
    total_prepull_cost: Decimal
    net_savings: Decimal
    recommendation_cn: str


def compute_prepull_arbitrage(
    *,
    forecast_stay_days: int,
    starting_overrun_day: int,
    demurrage_tiers: Sequence[TariffTier],
    prepull_drayage_cost: str | Decimal,
    offdock_yard_daily_cost: str | Decimal,
    detention_free_days: int,
    detention_tier1_rate: str | Decimal = "180.00",
) -> PrePullArbitrageResult:
    """
    Compares staying at terminal (ProjectedDemurrage) vs Pre-Pull to off-dock yard:
    NetSavings = ProjectedDemurrage_stay - (PrePullDrayage + YardStorageDaily * N + ExcessDetention)
    """
    drayage = to_decimal(prepull_drayage_cost)
    yard_daily = to_decimal(offdock_yard_daily_cost)
    det_rate = to_decimal(detention_tier1_rate)

    proj_dem = ZERO
    for offset in range(forecast_stay_days):
        day_idx = starting_overrun_day + offset
        proj_dem += tier_rate_for_overrun_day(day_idx, demurrage_tiers)

    yard_total = yard_daily * Decimal(forecast_stay_days)
    excess_det_days = max(0, forecast_stay_days - detention_free_days)
    excess_det = det_rate * Decimal(excess_det_days)
    total_prepull = drayage + yard_total + excess_det
    net_savings = proj_dem - total_prepull

    recommended = forecast_stay_days > 0 and net_savings > ZERO
    if recommended:
        rec = (
            f"建议立即执行 Pre-Pull 提柜暂存：留港 {forecast_stay_days} 天预计滞期费 {proj_dem}，"
            f"港外暂存总成本 {total_prepull}（含预提拖车 {drayage} + 车场堆存 {yard_total}），预计净省 {net_savings}。"
        )
    else:
        rec = "当前暂无需 Pre-Pull 套利或免箱期尚充裕。"

    return PrePullArbitrageResult(
        recommended=recommended,
        forecast_stay_days=forecast_stay_days,
        projected_demurrage_stay=proj_dem,
        prepull_drayage_cost=drayage,
        offdock_yard_total_cost=yard_total,
        excess_detention_cost=excess_det,
        total_prepull_cost=total_prepull,
        net_savings=max(ZERO, net_savings),
        recommendation_cn=rec,
    )
