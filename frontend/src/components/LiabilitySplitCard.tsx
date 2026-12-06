import type { TimelineResponse } from '@/api/client'

interface LiabilitySplitCardProps {
  auditRun: TimelineResponse['audit_run']
  currency: string
}

export function LiabilitySplitCard({ auditRun, currency }: LiabilitySplitCardProps) {
  return (
    <div className="rounded-lg border border-[var(--color-rule)] bg-[var(--color-manifest)] p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-bold text-[var(--color-hull)]">
          无争议先行核付切分 &amp; 三栏责任切分单（原币种 {currency}）
        </h3>
        <span className="font-mono text-xs text-[var(--color-hull-muted)]">
          账单总额: {currency} {auditRun.invoiced_total}
        </span>
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded border border-[var(--color-petrol)]/40 bg-[var(--color-petrol-soft)] p-3">
          <div className="text-xs text-[var(--color-petrol)]">无争议先行核付额 (防扣单)</div>
          <div
            className="mt-1 font-mono text-lg font-bold tabular-nums text-[var(--color-hull)]"
            data-testid="split-undisputed"
          >
            {currency} {auditRun.undisputed_payable}
          </div>
        </div>

        <div className="rounded border border-[var(--color-buoy)]/40 bg-[var(--color-buoy-soft)] p-3">
          <div className="text-xs text-[var(--color-buoy)]">① 上游船司争议拒付额</div>
          <div
            className="mt-1 font-mono text-lg font-bold tabular-nums text-[var(--color-buoy)]"
            data-testid="split-upstream"
          >
            {currency} {auditRun.upstream_disputed_amount}
          </div>
        </div>

        <div className="rounded border border-[var(--color-rule)] bg-slate-50 p-3">
          <div className="text-xs text-[var(--color-hull-muted)]">② 下游货主透明分摊额</div>
          <div
            className="mt-1 font-mono text-lg font-bold tabular-nums text-[var(--color-hull)]"
            data-testid="split-downstream"
          >
            {currency} {auditRun.downstream_customer_amount}
          </div>
        </div>

        <div className="rounded border border-rose-200 bg-rose-50/70 p-3">
          <div className="text-xs text-rose-800">③ 内部操作损耗自担额</div>
          <div
            className="mt-1 font-mono text-lg font-bold tabular-nums text-rose-900"
            data-testid="split-internal"
          >
            {currency} {auditRun.internal_ops_amount}
          </div>
        </div>
      </div>
    </div>
  )
}
