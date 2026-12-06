import { useEffect, useRef, useState } from 'react'
import { AlertTriangle, CheckCircle2, ShieldAlert, X } from 'lucide-react'
import { api, type EvidenceSnapshot } from '@/api/client'

interface TamperCheckModalProps {
  open: boolean
  onClose: () => void
}

export function TamperCheckModal({ open, onClose }: TamperCheckModalProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const [snapshots, setSnapshots] = useState<EvidenceSnapshot[]>([])
  const [valid, setValid] = useState(true)
  const [message, setMessage] = useState('')
  const [tamperInfo, setTamperInfo] = useState<{
    expected_hash: string | null
    actual_hash: string | null
    broken_seq_no: number | null
  } | null>(null)

  useEffect(() => {
    const dlg = dialogRef.current
    if (!dlg) return
    if (open && !dlg.open) {
      dlg.showModal()
      api.verifyChain().then((res) => {
        setValid(res.valid)
        setMessage(res.message_cn)
        setSnapshots(res.snapshots)
        setTamperInfo(null)
      })
    } else if (!open && dlg.open) {
      dlg.close()
    }
  }, [open])

  const handleTamperSim = async () => {
    const res = await api.simulateTamper(1)
    setValid(res.valid)
    setMessage(res.message_cn)
    setTamperInfo({
      expected_hash: res.expected_hash,
      actual_hash: res.actual_hash,
      broken_seq_no: res.broken_seq_no,
    })
  }

  const handleRestoreCheck = async () => {
    const res = await api.verifyChain()
    setValid(res.valid)
    setMessage(res.message_cn)
    setSnapshots(res.snapshots)
    setTamperInfo(null)
  }

  return (
    <dialog
      ref={dialogRef}
      onClose={onClose}
      className="m-auto w-full max-w-2xl rounded-lg border border-[var(--color-rule)] bg-[var(--color-manifest)] p-0 text-[var(--color-hull)] shadow-xl"
    >
      <div className="flex items-center justify-between border-b border-[var(--color-rule)] bg-[var(--color-hull)] px-5 py-3 text-white">
        <div className="font-semibold">SHA-256 同步锁证防篡改实时验真台</div>
        <button type="button" onClick={onClose} className="rounded p-1 hover:bg-white/10" aria-label="关闭">
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="space-y-4 p-5">
        <div
          data-testid="tamper-status-banner"
          className={`flex items-start gap-3 rounded-lg border p-3.5 text-sm ${
            valid
              ? 'border-emerald-300 bg-emerald-50 text-emerald-900'
              : 'border-[var(--color-buoy)] bg-[var(--color-buoy-soft)] text-[var(--color-buoy)]'
          }`}
        >
          {valid ? (
            <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
          ) : (
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-[var(--color-buoy)]" />
          )}
          <div>
            <div className="font-bold">
              {valid ? '校验通过 (VALID — 全链密码学完整)' : '篡改报警 (TAMPER_DETECTED — 哈希链断裂)'}
            </div>
            <div className="mt-0.5 text-xs">{message}</div>
            {tamperInfo && (
              <div className="mt-2 space-y-0.5 font-mono text-[11px]">
                <div>期望重算指纹: {tamperInfo.expected_hash}</div>
                <div>库内固化指纹: {tamperInfo.actual_hash}</div>
              </div>
            )}
          </div>
        </div>

        <div className="max-h-56 overflow-y-auto rounded border border-[var(--color-rule)]">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-100 text-slate-700">
              <tr>
                <th className="px-3 py-2">#</th>
                <th className="px-3 py-2">快照编号</th>
                <th className="px-3 py-2">集装箱</th>
                <th className="px-3 py-2">受阻日期</th>
                <th className="px-3 py-2">Entry Hash</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--color-rule)] font-mono">
              {snapshots.map((s) => (
                <tr
                  key={s.seq_no}
                  className={tamperInfo?.broken_seq_no === s.seq_no ? 'bg-rose-50 text-rose-900' : ''}
                >
                  <td className="px-3 py-1.5">{s.seq_no}</td>
                  <td className="px-3 py-1.5">{s.snapshot_code}</td>
                  <td className="px-3 py-1.5">{s.container_number}</td>
                  <td className="px-3 py-1.5">{s.obstruction_date}</td>
                  <td className="px-3 py-1.5">{s.entry_hash.slice(0, 16)}…</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="flex items-center justify-between pt-1">
          <button
            type="button"
            onClick={handleTamperSim}
            className="inline-flex items-center gap-1.5 rounded border border-[var(--color-buoy)] bg-[var(--color-buoy-soft)] px-3.5 py-2 text-xs font-semibold text-[var(--color-buoy)] hover:bg-orange-100"
          >
            <ShieldAlert className="h-4 w-4" />
            模拟篡改历史锁证 1 字节
          </button>

          <div className="flex gap-2">
            {!valid && (
              <button
                type="button"
                onClick={handleRestoreCheck}
                className="rounded border border-[var(--color-rule)] px-3.5 py-2 text-xs font-medium hover:bg-slate-50"
              >
                重新验真真实库
              </button>
            )}
            <button
              type="button"
              onClick={onClose}
              className="rounded bg-[var(--color-hull)] px-4 py-2 text-xs font-medium text-white hover:bg-slate-800"
            >
              关闭
            </button>
          </div>
        </div>
      </div>
    </dialog>
  )
}
