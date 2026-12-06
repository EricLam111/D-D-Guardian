import { useEffect, useState } from 'react'
import { AlertTriangle, ArrowRight, Clock, Upload } from 'lucide-react'
import { api, type AuditCaseSummary, type TimelineResponse } from '@/api/client'
import { DualTimelineDiff } from '@/components/DualTimelineDiff'
import { LiabilitySplitCard } from '@/components/LiabilitySplitCard'
import { SpatialDocViewer } from '@/components/SpatialDocViewer'

interface WaterfallAuditPageProps {
  selectedCaseId: string
  onSelectCaseId: (id: string) => void
  onGoToGate: () => void
}

export function WaterfallAuditPage({
  selectedCaseId,
  onSelectCaseId,
  onGoToGate,
}: WaterfallAuditPageProps) {
  const [cases, setCases] = useState<AuditCaseSummary[]>([])
  const [timeline, setTimeline] = useState<TimelineResponse | null>(null)
  const [activeAnchorId, setActiveAnchorId] = useState<string | null>(null)
  const [uploadMsg, setUploadMsg] = useState<string | null>(null)

  useEffect(() => {
    api.getAuditCases().then((res) => {
      setCases(res.cases.filter((c) => c.status !== 'MONITORING'))
    })
  }, [])

  useEffect(() => {
    if (!selectedCaseId) return
    api.getCaseTimeline(selectedCaseId, false).then((res) => {
      setTimeline(res)
      const firstAnchor = res.documents[0]?.anchors[0]?.id ?? null
      setActiveAnchorId(firstAnchor)
    })
  }, [selectedCaseId])

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file || !selectedCaseId) return
    const res = await api.uploadInvoicePdf(selectedCaseId, file)
    setUploadMsg(
      `已抽取 ${file.name}（模型路由: ${res.extraction_proposal.provider_used}，提取 ${res.anchors_count} 个物理锚点）`,
    )
    const updated = await api.getCaseTimeline(selectedCaseId, false)
    setTimeline(updated)
  }

  return (
    <div className="space-y-4">
      {/* Case selector strip */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[var(--color-rule)] bg-[var(--color-manifest)] px-4 py-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-semibold text-[var(--color-hull-muted)]">选择审计案卷：</span>
          {cases.map((c) => {
            const active = c.id === selectedCaseId
            return (
              <button
                key={c.id}
                type="button"
                onClick={() => onSelectCaseId(c.id)}
                data-testid={`case-pill-${c.case_code}`}
                className={`rounded-md border px-3 py-1.5 text-xs font-medium transition-colors ${
                  active
                    ? 'border-[var(--color-hull)] bg-[var(--color-hull)] text-white'
                    : 'border-[var(--color-rule)] bg-slate-50 text-[var(--color-hull)] hover:bg-slate-100'
                }`}
              >
                {c.case_code} ({c.currency} {c.invoiced_total})
              </button>
            )
          })}
        </div>

        <div className="flex items-center gap-2">
          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded border border-[var(--color-rule)] bg-white px-3 py-1.5 text-xs font-medium text-[var(--color-hull)] hover:bg-slate-50">
            <Upload className="h-3.5 w-3.5 text-[var(--color-petrol)]" />
            上传新账单 PDF
            <input type="file" accept=".pdf" className="hidden" onChange={handleFileUpload} />
          </label>
          <button
            type="button"
            onClick={onGoToGate}
            className="inline-flex items-center gap-1.5 rounded bg-[var(--color-petrol)] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-teal-800"
          >
            进入人工复核门禁 <ArrowRight className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {uploadMsg && (
        <div className="rounded border border-emerald-300 bg-emerald-50 px-4 py-2 text-xs text-emerald-900">
          {uploadMsg}
        </div>
      )}

      {timeline && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          {/* Left 7 cols: Stage 1 + Split + Dual Timeline */}
          <div className="space-y-4 lg:col-span-7">
            {/* Stage 1 FMC / Contract Banner */}
            <div
              data-testid="stage1-banner"
              className={`rounded-lg border p-4 ${
                timeline.audit_run.stage1_kill_switch
                  ? 'border-[var(--color-buoy)] bg-[var(--color-buoy-soft)]'
                  : timeline.audit_run.cure_window_active
                    ? 'border-[var(--color-ochre)] bg-[var(--color-ochre-soft)]'
                    : 'border-[var(--color-petrol)]/40 bg-[var(--color-petrol-soft)]'
              }`}
            >
              <div className="flex items-start gap-3">
                {timeline.audit_run.stage1_kill_switch ? (
                  <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-[var(--color-buoy)]" />
                ) : (
                  <Clock className="mt-0.5 h-5 w-5 shrink-0 text-[var(--color-ochre)]" />
                )}
                <div className="space-y-1 text-xs">
                  <div className="text-sm font-bold text-[var(--color-hull)]">
                    {timeline.case.title}
                  </div>
                  <p className="leading-relaxed text-[var(--color-hull)]">
                    {timeline.audit_run.summary_cn}
                  </p>
                  <div className="flex flex-wrap gap-2 pt-1 font-mono text-[11px]">
                    <span>开票距停费: {timeline.audit_run.days_to_invoice} 天</span>
                    {timeline.audit_run.cure_window_active === 1 && (
                      <span className="rounded bg-amber-200/70 px-1.5 py-0.5 font-bold text-amber-950">
                        补正窗口剩余 {timeline.audit_run.cure_window_days_left} 天
                      </span>
                    )}
                    {timeline.audit_run.service_contract_override === 1 && (
                      <span className="rounded bg-teal-200/70 px-1.5 py-0.5 font-bold text-teal-950">
                        已执行服务长协覆盖纠偏
                      </span>
                    )}
                  </div>
                </div>
              </div>
            </div>

            <LiabilitySplitCard
              auditRun={timeline.audit_run}
              currency={String(timeline.invoice.currency)}
            />

            <DualTimelineDiff
              dailyLedger={timeline.daily_ledger}
              currency={String(timeline.invoice.currency)}
              activeAnchorId={activeAnchorId}
              onSelectDay={(ancId) => {
                if (ancId) setActiveAnchorId(ancId)
              }}
            />
          </div>

          {/* Right 5 cols: Sticky Spatial Document Viewer */}
          <div className="lg:col-span-5">
            <div className="lg:sticky lg:top-4">
              <SpatialDocViewer
                documents={timeline.documents}
                activeAnchorId={activeAnchorId}
                onSelectAnchor={(id) => setActiveAnchorId(id)}
              />
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
