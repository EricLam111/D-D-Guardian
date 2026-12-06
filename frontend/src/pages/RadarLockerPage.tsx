import { useEffect, useState } from 'react'
import { ArrowRight, Camera, Lock, ShieldCheck, TrendingDown } from 'lucide-react'
import { api, type RadarContainer } from '@/api/client'

interface RadarLockerPageProps {
  onOpenCaseAudit: (caseId: string) => void
  onEvidenceLocked: () => void
}

export function RadarLockerPage({ onOpenCaseAudit, onEvidenceLocked }: RadarLockerPageProps) {
  const [containers, setContainers] = useState<RadarContainer[]>([])
  const [selectedId, setSelectedId] = useState<string>('cnt-lgb-1')
  const [locking, setLocking] = useState(false)
  const [lastSnapMsg, setLastSnapMsg] = useState<string | null>(null)

  const load = async () => {
    const res = await api.getRadarContainers()
    setContainers(res.containers)
    if (res.containers.length > 0 && !res.containers.some((c) => c.id === selectedId)) {
      setSelectedId(res.containers[0].id)
    }
  }

  useEffect(() => {
    load()
  }, [])

  const selected = containers.find((c) => c.id === selectedId) ?? containers[0]

  const handleLockEvidence = async () => {
    if (!selected) return
    setLocking(true)
    try {
      const res = await api.lockPortalEvidence(selected.id)
      setLastSnapMsg(
        `已固化双因子同步锁证快照 ${res.snapshot.snapshot_code} (SHA-256: ${res.snapshot.sha256_hash.slice(0, 16)}…)`,
      )
      await load()
      onEvidenceLocked()
    } finally {
      setLocking(false)
    }
  }

  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
      {/* Left: Active container dwell table */}
      <div className="space-y-4 lg:col-span-7">
        <div className="rounded-lg border border-[var(--color-rule)] bg-[var(--color-manifest)]">
          <div className="flex items-center justify-between border-b border-[var(--color-rule)] px-4 py-3">
            <div>
              <h2 className="text-base font-bold text-[var(--color-hull)]">
                在途 / 在港集装箱免箱期雷达与锁证队列
              </h2>
              <p className="text-xs text-[var(--color-hull-muted)]">
                独立跟踪港内滞期（Demurrage）与场外滞箱（Detention）时钟，高危跳档提前预警
              </p>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[var(--color-rule)] bg-slate-50 text-[var(--color-hull-muted)]">
                <tr>
                  <th className="px-4 py-2.5">箱号 / 箱型</th>
                  <th className="px-3 py-2.5">目的港 &amp; 船司</th>
                  <th className="px-3 py-2.5">计费标的</th>
                  <th className="px-3 py-2.5">最后免费日 (LFD)</th>
                  <th className="px-3 py-2.5">状态 / 风险</th>
                  <th className="px-3 py-2.5">锁证数</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--color-rule)]">
                {containers.map((c) => {
                  const isSel = c.id === selected?.id
                  return (
                    <tr
                      key={c.id}
                      onClick={() => setSelectedId(c.id)}
                      data-testid={`radar-row-${c.container_number}`}
                      className={`cursor-pointer transition-colors ${
                        isSel ? 'bg-[var(--color-petrol-soft)]/60' : 'hover:bg-slate-50'
                      }`}
                    >
                      <td className="px-4 py-3">
                        <div className="font-mono font-bold text-[var(--color-hull)]">
                          {c.container_number}
                        </div>
                        <div className="text-[11px] text-[var(--color-hull-muted)]">
                          {c.equipment_type} · {c.case_code}
                        </div>
                      </td>
                      <td className="px-3 py-3">
                        <div className="font-semibold">{c.dest_port}</div>
                        <div className="text-[11px] text-[var(--color-hull-muted)]">{c.carrier_name}</div>
                      </td>
                      <td className="px-3 py-3 font-mono">{c.charge_type}</td>
                      <td className="px-3 py-3 font-mono tabular-nums">{c.lfd_date}</td>
                      <td className="px-3 py-3">
                        {c.risk_level === 'HIGH_JUMP_TOMORROW' ? (
                          <span className="inline-flex items-center rounded bg-[var(--color-buoy-soft)] px-2 py-0.5 font-semibold text-[var(--color-buoy)]">
                            明日跳档高危
                          </span>
                        ) : c.risk_level === 'COMPLIANT' ? (
                          <span className="inline-flex items-center rounded bg-slate-100 px-2 py-0.5 font-medium text-slate-700">
                            合规已转嫁
                          </span>
                        ) : (
                          <span className="inline-flex items-center rounded bg-[var(--color-ochre-soft)] px-2 py-0.5 font-medium text-[var(--color-ochre)]">
                            已出账待审
                          </span>
                        )}
                      </td>
                      <td className="px-3 py-3 font-mono tabular-nums">{c.snapshots.length}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </div>

        {/* Selected container DCSA milestone stream */}
        {selected && (
          <div className="rounded-lg border border-[var(--color-rule)] bg-[var(--color-manifest)] p-4">
            <div className="mb-3 flex items-center justify-between">
              <h3 className="text-sm font-bold text-[var(--color-hull)]">
                DCSA 标准箱动态事件流 — {selected.container_number}
              </h3>
              {selected.case_status !== 'MONITORING' && (
                <button
                  type="button"
                  onClick={() => onOpenCaseAudit(selected.case_id)}
                  className="inline-flex items-center gap-1 rounded bg-[var(--color-hull)] px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
                >
                  前往账单瀑布审计 <ArrowRight className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
            <div className="space-y-2">
              {selected.dcsa_events.map((ev) => (
                <div
                  key={ev.id}
                  className="flex items-center justify-between rounded border border-[var(--color-rule)] bg-slate-50 px-3 py-2 text-xs"
                >
                  <div className="flex items-center gap-2.5">
                    <span className="rounded bg-[var(--color-hull)] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-white">
                      {ev.event_code}
                    </span>
                    <span className="font-medium text-[var(--color-hull)]">{ev.description}</span>
                  </div>
                  <span className="font-mono text-[11px] text-[var(--color-hull-muted)]">
                    {ev.event_date}
                    {ev.end_date ? ` → ${ev.end_date}` : ''}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Right: Pre-Pull Arbitrage & Live Portal Evidence Locker */}
      <div className="space-y-4 lg:col-span-5">
        {selected?.prepull_arbitrage && (
          <div
            className="rounded-lg border border-[var(--color-petrol)] bg-[var(--color-manifest)] p-4 shadow-xs"
            data-testid="prepull-arbitrage-card"
          >
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-bold text-[var(--color-petrol)]">
                <TrendingDown className="h-4 w-4" />
                Pre-Pull 提柜暂存套利测算
              </div>
              <span className="rounded bg-[var(--color-petrol-soft)] px-2 py-0.5 font-mono text-xs font-bold text-[var(--color-petrol)]">
                净省 ${selected.prepull_arbitrage.net_savings}
              </span>
            </div>
            <p className="mt-2 text-xs leading-relaxed text-[var(--color-hull)]">
              {selected.prepull_arbitrage.recommendation_cn}
            </p>
            <div className="mt-3 grid grid-cols-3 gap-2 text-xs">
              <div className="rounded bg-slate-50 p-2">
                <div className="text-[11px] text-[var(--color-hull-muted)]">留港预计滞期</div>
                <div className="font-mono font-bold tabular-nums text-[var(--color-buoy)]">
                  ${selected.prepull_arbitrage.projected_demurrage_stay}
                </div>
              </div>
              <div className="rounded bg-slate-50 p-2">
                <div className="text-[11px] text-[var(--color-hull-muted)]">预提暂存总成本</div>
                <div className="font-mono font-bold tabular-nums">
                  ${selected.prepull_arbitrage.total_prepull_cost}
                </div>
              </div>
              <div className="rounded bg-[var(--color-petrol-soft)] p-2">
                <div className="text-[11px] text-[var(--color-petrol)]">套利净省</div>
                <div className="font-mono font-bold tabular-nums text-[var(--color-petrol)]">
                  ${selected.prepull_arbitrage.net_savings}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Live Portal Poller & Contemporaneous Evidence Locker */}
        {selected && (
          <div className="rounded-lg border border-[var(--color-rule)] bg-[var(--color-manifest)] p-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-bold text-[var(--color-hull)]">
                <Camera className="h-4 w-4 text-[var(--color-buoy)]" />
                港区预约门户巡检与双因子锁证
              </div>
              <button
                type="button"
                disabled={locking}
                onClick={handleLockEvidence}
                data-testid="btn-lock-evidence"
                className="inline-flex items-center gap-1.5 rounded bg-[var(--color-buoy)] px-3 py-1.5 text-xs font-semibold text-white hover:bg-orange-700 disabled:opacity-50"
              >
                <Lock className="h-3.5 w-3.5" />
                {locking ? '巡检锁证中…' : '巡检港区预约门户并实时锁证'}
              </button>
            </div>

            {lastSnapMsg && (
              <div
                data-testid="lock-success-toast"
                className="mt-3 rounded border border-emerald-300 bg-emerald-50 px-3 py-2 text-xs text-emerald-900"
              >
                {lastSnapMsg}
              </div>
            )}

            <div className="mt-3 space-y-3">
              {selected.snapshots.length === 0 ? (
                <div className="rounded border border-dashed border-[var(--color-rule)] p-4 text-center text-xs text-[var(--color-hull-muted)]">
                  该箱当前暂无事中锁证快照；点击右上角按钮即可现场抓取并 SHA-256 固化。
                </div>
              ) : (
                selected.snapshots.map((snap) => (
                  <div
                    key={snap.seq_no}
                    data-testid={`snapshot-card-${snap.snapshot_code}`}
                    className="overflow-hidden rounded border border-[var(--color-rule)] bg-slate-50"
                  >
                    <div className="flex items-center justify-between border-b border-[var(--color-rule)] bg-white px-3 py-2 text-xs">
                      <span className="inline-flex items-center gap-1 font-mono font-bold text-[var(--color-petrol)]">
                        <ShieldCheck className="h-3.5 w-3.5" />
                        {snap.snapshot_code} ({snap.obstruction_date})
                      </span>
                      <span className="font-mono text-[10px] text-[var(--color-hull-muted)]">
                        SHA-256: {snap.sha256_hash.slice(0, 14)}…
                      </span>
                    </div>
                    <img
                      src={`/static/${snap.image_rel_path}`}
                      alt={snap.snapshot_code}
                      className="block w-full h-auto border-b border-[var(--color-rule)]"
                    />
                    <div className="space-y-0.5 px-3 py-2 text-[11px] text-[var(--color-hull-muted)]">
                      <div>主港区状态: {snap.primary_facility_status}</div>
                      <div>替代堆场核验: {snap.alternate_depot_status}</div>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
