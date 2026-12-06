import { Anchor, Cpu, FileCheck2, Radar, ShieldCheck, ShieldAlert } from 'lucide-react'
import type { OverviewData } from '@/api/client'

export type ViewTab = 'radar' | 'audit' | 'gate'

interface TopNavBarProps {
  activeTab: ViewTab
  onSelectTab: (tab: ViewTab) => void
  overview: OverviewData | null
  onOpenTamperModal: () => void
  onOpenModelModal: () => void
}

export function TopNavBar({
  activeTab,
  onSelectTab,
  overview,
  onOpenTamperModal,
  onOpenModelModal,
}: TopNavBarProps) {
  const tabs: Array<{ id: ViewTab; label: string; icon: typeof Radar }> = [
    { id: 'radar', label: '① 实时免箱期雷达与锁证台', icon: Radar },
    { id: 'audit', label: '② 账单瀑布审计与双时间轴', icon: ShieldAlert },
    { id: 'gate', label: '③ 人工复核门禁与核销中心', icon: FileCheck2 },
  ]

  return (
    <header className="border-b border-[var(--color-rule)] bg-[var(--color-hull)] text-white">
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-4 px-5 py-3">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-md bg-[var(--color-petrol)] text-white">
            <Anchor className="h-5 w-5" />
          </div>
          <div>
            <div className="text-base font-bold tracking-tight">D&amp;D Guardian</div>
            <div className="text-xs text-slate-300">航运滞期与滞箱费预警及申诉代理</div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-5 text-xs">
          <div className="rounded bg-white/10 px-3 py-1.5">
            <div className="text-slate-300">待门禁 / 在途争议额 (USD)</div>
            <div className="font-mono text-sm font-semibold tabular-nums text-amber-300" data-testid="kpi-pending-usd">
              ${overview?.pending_disputed_usd ?? '0.00'}
            </div>
          </div>
          <div className="rounded bg-white/10 px-3 py-1.5">
            <div className="text-slate-300">已获贷项凭单落袋节省 (USD)</div>
            <div className="font-mono text-sm font-semibold tabular-nums text-emerald-300" data-testid="kpi-realized-usd">
              ${overview?.realized_savings_usd ?? '0.00'}
            </div>
          </div>
          <div className="rounded bg-white/10 px-3 py-1.5">
            <div className="text-slate-300">在港 Pre-Pull 套利净省</div>
            <div className="font-mono text-sm font-semibold tabular-nums text-sky-300" data-testid="kpi-prepull-usd">
              ${overview?.prepull_arbitrage_usd ?? '0.00'}
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onOpenTamperModal}
            className="inline-flex items-center gap-1.5 rounded border border-emerald-400/40 bg-emerald-950/60 px-3 py-1.5 text-xs font-medium text-emerald-200 hover:bg-emerald-900/70"
          >
            <ShieldCheck className="h-3.5 w-3.5" />
            SHA-256 锁证验真 ({overview?.evidence_snapshot_count ?? 0})
          </button>
          <button
            type="button"
            onClick={onOpenModelModal}
            className="inline-flex items-center gap-1.5 rounded border border-slate-500/50 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
          >
            <Cpu className="h-3.5 w-3.5" />
            模型路由: {overview?.model_settings.provider ?? 'offline_fallback'}
          </button>
        </div>
      </div>

      <nav className="border-t border-white/10 bg-[#13263a]">
        <div className="mx-auto flex max-w-[1440px] gap-1 px-5">
          {tabs.map((tab) => {
            const Icon = tab.icon
            const active = activeTab === tab.id
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => onSelectTab(tab.id)}
                className={`inline-flex items-center gap-2 border-b-2 px-4 py-2.5 text-sm font-medium transition-colors ${
                  active
                    ? 'border-[var(--color-buoy)] bg-[var(--color-manifest)] text-[var(--color-hull)]'
                    : 'border-transparent text-slate-300 hover:text-white'
                }`}
              >
                <Icon className="h-4 w-4" />
                {tab.label}
              </button>
            )
          })}
        </div>
      </nav>
    </header>
  )
}
