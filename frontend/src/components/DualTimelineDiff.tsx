import type { TimelineResponse } from '@/api/client'

interface DualTimelineDiffProps {
  dailyLedger: TimelineResponse['daily_ledger']
  currency: string
  activeAnchorId: string | null
  onSelectDay: (anchorId: string | null) => void
}

const STATUS_STYLE: Record<string, { label: string; cls: string }> = {
  FREE_TIME: { label: '免箱期', cls: 'bg-slate-100 text-slate-700 border-slate-300' },
  FREE_EXCLUDED: { label: '假日剔除', cls: 'bg-slate-50 text-slate-500 border-slate-200' },
  STOP_CLOCK_WAIVED: { label: '停表全免', cls: 'bg-[var(--color-petrol-soft)] text-[var(--color-petrol)] border-[var(--color-petrol)]' },
  FMC_KILL_SWITCH: { label: 'FMC失权$0', cls: 'bg-[var(--color-buoy-soft)] text-[var(--color-buoy)] border-[var(--color-buoy)]' },
  CONCURRENT_MITIGATED: { label: '并发降档', cls: 'bg-[var(--color-ochre-soft)] text-[var(--color-ochre)] border-[var(--color-ochre)]' },
  CONCURRENT_WAIVED: { label: '灰区主张$0', cls: 'bg-[var(--color-petrol-soft)] text-[var(--color-petrol)] border-[var(--color-petrol)]' },
  COMMERCIAL_TIER1: { label: '商业降档', cls: 'bg-[var(--color-ochre-soft)] text-[var(--color-ochre)] border-[var(--color-ochre)]' },
  CUSTOMER_PAYABLE: { label: '货主应担', cls: 'bg-white text-[var(--color-hull)] border-slate-300' },
  INTERNAL_OPS: { label: '内部损耗', cls: 'bg-rose-50 text-rose-800 border-rose-300' },
}

export function DualTimelineDiff({
  dailyLedger,
  currency,
  onSelectDay,
}: DualTimelineDiffProps) {
  // Group by container_number
  const grouped = dailyLedger.reduce<Record<string, typeof dailyLedger>>((acc, row) => {
    ;(acc[row.container_number] ||= []).push(row)
    return acc
  }, {})

  return (
    <div className="space-y-4">
      {Object.entries(grouped).map(([contNo, days]) => (
        <div
          key={contNo}
          className="rounded-lg border border-[var(--color-rule)] bg-[var(--color-manifest)] p-4"
        >
          <div className="mb-3 flex items-center justify-between">
            <div className="font-mono text-sm font-bold text-[var(--color-hull)]">
              集装箱号：{contNo}（逐日双时间轴比对，点击任意日块穿透原单坐标）
            </div>
            <div className="text-xs text-[var(--color-hull-muted)]">共 {days.length} 个自然日</div>
          </div>

          {/* Track 1: Carrier Claimed */}
          <div className="mb-2">
            <div className="mb-1 text-xs font-semibold text-slate-600">
              ① 船司账单主张计费轴（Carrier Claimed）
            </div>
            <div className="grid grid-cols-6 gap-1.5 sm:grid-cols-10">
              {days.map((d) => {
                const isCharged = Number(d.carrier_rate) > 0
                return (
                  <button
                    key={`c-${d.id}`}
                    type="button"
                    onClick={() => onSelectDay(d.anchor_id)}
                    className={`rounded border p-1.5 text-center text-[11px] transition-colors hover:ring-2 hover:ring-[var(--color-petrol)] ${
                      isCharged
                        ? 'border-rose-300 bg-rose-50 text-rose-900'
                        : 'border-slate-200 bg-slate-50 text-slate-500'
                    }`}
                    title={d.reason_cn}
                  >
                    <div className="font-mono text-[10px]">{d.cal_date.slice(5)}</div>
                    <div className="font-mono font-semibold tabular-nums">
                      {isCharged ? `${currency} ${d.carrier_rate}` : '免'}
                    </div>
                  </button>
                )
              })}
            </div>
          </div>

          {/* Track 2: Guardian Recalculated */}
          <div>
            <div className="mb-1 text-xs font-semibold text-[var(--color-petrol)]">
              ② D&amp;D Guardian 确定性重算轴（融合停表锁证与长协）
            </div>
            <div className="grid grid-cols-6 gap-1.5 sm:grid-cols-10">
              {days.map((d) => {
                const st = STATUS_STYLE[d.guardian_status] ?? {
                  label: d.guardian_status,
                  cls: 'bg-white border-slate-300 text-slate-800',
                }
                const diff = Number(d.carrier_rate) - Number(d.guardian_rate)
                return (
                  <button
                    key={`g-${d.id}`}
                    type="button"
                    data-testid={`timeline-day-${d.cal_date}`}
                    onClick={() => onSelectDay(d.anchor_id)}
                    className={`rounded border p-1.5 text-center text-[11px] transition-colors hover:ring-2 hover:ring-[var(--color-buoy)] ${st.cls}`}
                    title={d.reason_cn}
                  >
                    <div className="font-mono text-[10px]">{d.cal_date.slice(5)}</div>
                    <div className="truncate font-semibold">{st.label}</div>
                    <div className="font-mono text-[10px] tabular-nums">
                      {Number(d.guardian_rate) > 0 ? `${currency} ${d.guardian_rate}` : '0.00'}
                    </div>
                    {diff > 0 && (
                      <div className="font-mono text-[9px] font-bold text-[var(--color-buoy)]">
                        -{diff.toFixed(0)}
                      </div>
                    )}
                  </button>
                )
              })}
            </div>
          </div>
        </div>
      ))}
    </div>
  )
}
