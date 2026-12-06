import { useEffect, useRef, useState } from 'react'
import { CheckCircle2, Copy, Download, ShieldCheck, ShieldOff, X } from 'lucide-react'
import { api, type AuditCaseSummary, type TimelineResponse } from '@/api/client'

interface GateDossierPageProps {
  selectedCaseId: string
  onSelectCaseId: (id: string) => void
  onStateChanged: () => void
}

export function GateDossierPage({
  selectedCaseId,
  onSelectCaseId,
  onStateChanged,
}: GateDossierPageProps) {
  const [cases, setCases] = useState<AuditCaseSummary[]>([])
  const [timeline, setTimeline] = useState<TimelineResponse | null>(null)
  const [includeConcurrent, setIncludeConcurrent] = useState(false)
  const [strategyCode, setStrategyCode] = useState('FMC_30D_KILL_SWITCH')
  const [reviewer, setReviewer] = useState('陈海涛 (高级单证争议主管)')
  const [note, setNote] = useState('已核对原始单据物理坐标与 SHA-256 锁证链，确认放行。')
  const [cnNo, setCnNo] = useState('CN-MAEU-8801')
  const [cnAmount, setCnAmount] = useState('4950.00')
  const [statusMsg, setStatusMsg] = useState<string | null>(null)

  const confirmDialogRef = useRef<HTMLDialogElement>(null)

  const loadCases = async () => {
    const res = await api.getAuditCases()
    setCases(res.cases.filter((c) => c.status !== 'MONITORING'))
  }

  const loadTimeline = async (cid: string, concurrent: boolean) => {
    const res = await api.getCaseTimeline(cid, concurrent)
    setTimeline(res)
    if (res.dossier?.strategy_code) {
      setStrategyCode(res.dossier.strategy_code)
    }
    setCnAmount(res.audit_run.upstream_disputed_amount)
  }

  useEffect(() => {
    loadCases()
  }, [])

  useEffect(() => {
    if (!selectedCaseId) return
    loadTimeline(selectedCaseId, includeConcurrent)
  }, [selectedCaseId, includeConcurrent])

  const handleConfirmApprove = async () => {
    if (!selectedCaseId) return
    await api.approveGate(selectedCaseId, {
      approved_by: reviewer,
      approval_note: note,
      strategy_code: strategyCode,
      include_concurrent_gray_zone: includeConcurrent,
    })
    confirmDialogRef.current?.close()
    setStatusMsg('人工复核门禁已签字放行，案件已流转至「争议申诉中 (DISPUTED)」。')
    await loadCases()
    await loadTimeline(selectedCaseId, includeConcurrent)
    onStateChanged()
  }

  const handleResolveCreditNote = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!selectedCaseId) return
    await api.resolveCreditNote(selectedCaseId, {
      credit_note_number: cnNo,
      realized_savings_amount: cnAmount,
      notes: '船司已签发贷项凭单核销结案',
    })
    setStatusMsg(`贷项凭单 ${cnNo} 已核销落袋！`)
    await loadCases()
    await loadTimeline(selectedCaseId, includeConcurrent)
    onStateChanged()
  }

  const downloadMd = (filename: string, content: string) => {
    const blob = new Blob([content], { type: 'text/markdown;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    a.click()
    URL.revokeObjectURL(url)
  }

  const ccy = String(timeline?.invoice.currency ?? 'USD')
  const zeroUpstream = Number(timeline?.audit_run.upstream_disputed_amount ?? 0) <= 0
  const caseStatus = timeline?.case.status

  return (
    <div className="space-y-4">
      {/* Case strip */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[var(--color-rule)] bg-[var(--color-manifest)] px-4 py-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-semibold text-[var(--color-hull-muted)]">门禁案卷：</span>
          {cases.map((c) => {
            const active = c.id === selectedCaseId
            return (
              <button
                key={c.id}
                type="button"
                onClick={() => {
                  setIncludeConcurrent(false)
                  setStatusMsg(null)
                  onSelectCaseId(c.id)
                }}
                data-testid={`gate-case-pill-${c.case_code}`}
                className={`rounded-md border px-3 py-1.5 text-xs font-medium transition-colors ${
                  active
                    ? 'border-[var(--color-hull)] bg-[var(--color-hull)] text-white'
                    : 'border-[var(--color-rule)] bg-slate-50 text-[var(--color-hull)] hover:bg-slate-100'
                }`}
              >
                {c.case_code} · {c.status}
              </button>
            )
          })}
        </div>

        <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-[var(--color-hull)]">
          <input
            type="checkbox"
            checked={includeConcurrent}
            onChange={(e) => setIncludeConcurrent(e.target.checked)}
            data-testid="toggle-concurrent-gray"
            className="h-4 w-4 accent-[var(--color-petrol)]"
          />
          纳入并发扣货灰区主张（将海关∩无预约日一并主张停表）
        </label>
      </div>

      {statusMsg && (
        <div className="rounded border border-emerald-300 bg-emerald-50 px-4 py-2 text-xs font-medium text-emerald-900">
          {statusMsg}
        </div>
      )}

      {timeline && (
        <>
          {/* Gate Action Bar */}
          <div className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-[var(--color-rule)] bg-[var(--color-manifest)] p-4">
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <span className="font-mono text-sm font-bold text-[var(--color-hull)]">
                  {timeline.case.case_code}
                </span>
                <span
                  data-testid="gate-case-status"
                  className="rounded bg-slate-100 px-2 py-0.5 font-mono text-xs font-semibold text-[var(--color-hull)]"
                >
                  {caseStatus}
                </span>
              </div>
              <div className="text-xs text-[var(--color-hull-muted)]">
                无争议核付: <strong className="font-mono">{ccy} {timeline.audit_run.undisputed_payable}</strong> ·
                上游申诉拒付: <strong className="font-mono text-[var(--color-buoy)]" data-testid="gate-upstream-amt">{ccy} {timeline.audit_run.upstream_disputed_amount}</strong> ·
                下游透明分摊: <strong className="font-mono">{ccy} {timeline.audit_run.downstream_customer_amount}</strong>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              {zeroUpstream ? (
                <div
                  data-testid="zero-dispute-guard-banner"
                  className="inline-flex items-center gap-1.5 rounded border border-slate-300 bg-slate-100 px-3 py-2 text-xs font-semibold text-slate-700"
                >
                  <ShieldOff className="h-4 w-4 text-slate-500" />
                  合规账单无需上游申诉（防滥诉门禁已锁定）
                </div>
              ) : caseStatus === 'PENDING_GATE' ? (
                <>
                  <select
                    value={strategyCode}
                    onChange={(e) => setStrategyCode(e.target.value)}
                    className="rounded border border-[var(--color-rule)] px-2.5 py-2 text-xs"
                  >
                    <option value="FMC_30D_KILL_SWITCH">美线 FMC 46 CFR Part 541 法定驳回函</option>
                    <option value="STOP_CLOCK_AND_TIER_MITIGATION">停表锁证核减 + 海关商业降档函</option>
                    <option value="CONTRACT_OVERRIDE_STOP_CLOCK">服务长协漏挂纠偏 + 堆场拒收申诉函</option>
                  </select>
                  <button
                    type="button"
                    onClick={() => confirmDialogRef.current?.showModal()}
                    data-testid="btn-open-approval-gate"
                    className="inline-flex items-center gap-1.5 rounded bg-[var(--color-buoy)] px-4 py-2 text-xs font-semibold text-white hover:bg-orange-700"
                  >
                    <ShieldCheck className="h-4 w-4" />
                    人工复核门禁签字放行
                  </button>
                </>
              ) : caseStatus === 'DISPUTED' ? (
                <form onSubmit={handleResolveCreditNote} className="flex flex-wrap items-center gap-2">
                  <input
                    value={cnNo}
                    onChange={(e) => setCnNo(e.target.value)}
                    placeholder="贷项凭单号"
                    data-testid="input-credit-note-no"
                    className="w-36 rounded border border-[var(--color-rule)] px-2.5 py-1.5 font-mono text-xs"
                    required
                  />
                  <input
                    value={cnAmount}
                    onChange={(e) => setCnAmount(e.target.value)}
                    placeholder="核销金额"
                    data-testid="input-credit-note-amt"
                    className="w-28 rounded border border-[var(--color-rule)] px-2.5 py-1.5 font-mono text-xs"
                    required
                  />
                  <button
                    type="submit"
                    data-testid="btn-resolve-credit-note"
                    className="inline-flex items-center gap-1.5 rounded bg-[var(--color-petrol)] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-teal-800"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    录入 Credit Note 核销落袋
                  </button>
                </form>
              ) : (
                <div className="inline-flex items-center gap-1.5 rounded border border-emerald-300 bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-900">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  已核销结案 ({timeline.credit_note?.credit_note_number}: {ccy} {timeline.credit_note?.realized_savings_amount})
                </div>
              )}
            </div>
          </div>

          {/* Dual Dossier Previews */}
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            {/* Upstream Dispute Dossier */}
            <div className="rounded-lg border border-[var(--color-rule)] bg-[var(--color-manifest)]">
              <div className="flex items-center justify-between border-b border-[var(--color-rule)] px-4 py-2.5">
                <span className="text-sm font-bold text-[var(--color-hull)]">
                  ① 上游船司申诉证据包（严格保持原币种 {ccy}）
                </span>
                <div className="flex gap-1.5">
                  <button
                    type="button"
                    onClick={() => navigator.clipboard?.writeText(timeline.dossier?.upstream_letter_md ?? '')}
                    className="inline-flex items-center gap-1 rounded border border-[var(--color-rule)] px-2 py-1 text-[11px] hover:bg-slate-50"
                  >
                    <Copy className="h-3 w-3" /> 复制
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      downloadMd(
                        `${timeline.case.case_code}_upstream_dossier.md`,
                        timeline.dossier?.upstream_letter_md ?? '',
                      )
                    }
                    className="inline-flex items-center gap-1 rounded border border-[var(--color-rule)] px-2 py-1 text-[11px] hover:bg-slate-50"
                  >
                    <Download className="h-3 w-3" /> 导出
                  </button>
                </div>
              </div>
              <pre
                data-testid="upstream-dossier-preview"
                className="max-h-[440px] overflow-y-auto whitespace-pre-wrap p-4 font-mono text-xs leading-relaxed text-[var(--color-hull)]"
              >
                {timeline.dossier?.upstream_letter_md}
              </pre>
            </div>

            {/* Downstream Allocation Statement */}
            <div className="rounded-lg border border-[var(--color-rule)] bg-[var(--color-manifest)]">
              <div className="flex items-center justify-between border-b border-[var(--color-rule)] px-4 py-2.5">
                <span className="text-sm font-bold text-[var(--color-petrol)]">
                  ② 下游货主透明分摊对账单（Allocation Statement）
                </span>
                <button
                  type="button"
                  onClick={() =>
                    downloadMd(
                      `${timeline.case.case_code}_downstream_allocation.md`,
                      timeline.dossier?.downstream_statement_md ?? '',
                    )
                  }
                  className="inline-flex items-center gap-1 rounded border border-[var(--color-rule)] px-2 py-1 text-[11px] hover:bg-slate-50"
                >
                  <Download className="h-3 w-3" /> 导出
                </button>
              </div>
              <pre
                data-testid="downstream-dossier-preview"
                className="max-h-[440px] overflow-y-auto whitespace-pre-wrap p-4 font-mono text-xs leading-relaxed text-[var(--color-hull)]"
              >
                {timeline.dossier?.downstream_statement_md}
              </pre>
            </div>
          </div>
        </>
      )}

      {/* Native <dialog> Human Approval Gate */}
      <dialog
        ref={confirmDialogRef}
        className="m-auto w-full max-w-md rounded-lg border border-[var(--color-rule)] bg-[var(--color-manifest)] p-0 text-[var(--color-hull)] shadow-xl"
      >
        <div className="flex items-center justify-between border-b border-[var(--color-rule)] bg-[var(--color-hull)] px-5 py-3 text-white">
          <div className="font-semibold">人工复核门禁签字确认 (ADR-0001)</div>
          <button
            type="button"
            onClick={() => confirmDialogRef.current?.close()}
            className="rounded p-1 hover:bg-white/10"
            aria-label="关闭"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="space-y-3 p-5 text-xs">
          <p className="text-[var(--color-hull-muted)]">
            放行后将正式锁定申诉证据包中的确定性金额与 SHA-256 证据链，并对外流转至船司争议通道。
          </p>
          <div>
            <label className="mb-1 block font-semibold">授权复核人</label>
            <input
              value={reviewer}
              onChange={(e) => setReviewer(e.target.value)}
              className="w-full rounded border border-[var(--color-rule)] px-3 py-2"
            />
          </div>
          <div>
            <label className="mb-1 block font-semibold">审计放行说明</label>
            <textarea
              rows={2}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              className="w-full rounded border border-[var(--color-rule)] px-3 py-2"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => confirmDialogRef.current?.close()}
              className="rounded border border-[var(--color-rule)] px-3.5 py-2"
            >
              取消
            </button>
            <button
              type="button"
              onClick={handleConfirmApprove}
              data-testid="btn-confirm-gate-signoff"
              className="rounded bg-[var(--color-buoy)] px-4 py-2 font-semibold text-white hover:bg-orange-700"
            >
              确认签字并放行申诉
            </button>
          </div>
        </div>
      </dialog>
    </div>
  )
}
