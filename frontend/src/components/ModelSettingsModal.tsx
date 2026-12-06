import { useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'
import { api, type OverviewData } from '@/api/client'

interface ModelSettingsModalProps {
  open: boolean
  current: OverviewData['model_settings'] | undefined
  onClose: () => void
  onSaved: () => void
}

export function ModelSettingsModal({
  open,
  current,
  onClose,
  onSaved,
}: ModelSettingsModalProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const [provider, setProvider] = useState(current?.provider ?? 'offline_fallback')
  const [geminiModel, setGeminiModel] = useState(current?.gemini_model ?? 'gemini-2.5-flash')
  const [openaiUrl, setOpenaiUrl] = useState(current?.openai_base_url ?? '')
  const [openaiModel, setOpenaiModel] = useState(current?.openai_model ?? 'moss-chat')
  const [openaiMode, setOpenaiMode] = useState(current?.openai_input_mode ?? 'TEXT_ANCHOR_ONLY')

  useEffect(() => {
    const dlg = dialogRef.current
    if (!dlg) return
    if (open && !dlg.open) {
      if (current) {
        setProvider(current.provider)
        setGeminiModel(current.gemini_model)
        setOpenaiUrl(current.openai_base_url)
        setOpenaiModel(current.openai_model)
        setOpenaiMode(current.openai_input_mode)
      }
      dlg.showModal()
    } else if (!open && dlg.open) {
      dlg.close()
    }
  }, [open, current])

  const handleSave = async () => {
    await api.updateModelSettings({
      provider,
      gemini_model: geminiModel,
      openai_base_url: openaiUrl,
      openai_model: openaiModel,
      openai_input_mode: openaiMode,
    })
    onSaved()
    onClose()
  }

  return (
    <dialog
      ref={dialogRef}
      onClose={onClose}
      className="m-auto w-full max-w-lg rounded-lg border border-[var(--color-rule)] bg-[var(--color-manifest)] p-0 text-[var(--color-hull)] shadow-xl"
    >
      <div className="flex items-center justify-between border-b border-[var(--color-rule)] bg-[var(--color-hull)] px-5 py-3 text-white">
        <div className="font-semibold">可插拔多模型路由设置 (ADR-0002)</div>
        <button type="button" onClick={onClose} className="rounded p-1 hover:bg-white/10" aria-label="关闭">
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="space-y-4 p-5 text-sm">
        <p className="text-xs text-[var(--color-hull-muted)]">
          所有模型仅消费本地归一化物理坐标锚点，严禁参与日期推算与阶梯金额计算；无密钥或 6 秒超时自动切换离线确定性兜底。
        </p>

        <div>
          <label className="mb-1 block text-xs font-semibold">当前激活路由</label>
          <select
            value={provider}
            onChange={(e) => setProvider(e.target.value)}
            className="w-full rounded border border-[var(--color-rule)] px-3 py-2 text-sm"
          >
            <option value="offline_fallback">Offline Deterministic Fallback (离线零延迟兜底)</option>
            <option value="gemini">Google Gemini Vision + Spatial Anchors</option>
            <option value="openai_compatible">OpenAI 兼容接口 (MOSS / Qwen-VL / DeepSeek / Ollama)</option>
          </select>
        </div>

        {provider === 'gemini' && (
          <div>
            <label className="mb-1 block text-xs font-semibold">Gemini 模型名称</label>
            <input
              value={geminiModel}
              onChange={(e) => setGeminiModel(e.target.value)}
              className="w-full rounded border border-[var(--color-rule)] px-3 py-2 font-mono text-xs"
            />
          </div>
        )}

        {provider === 'openai_compatible' && (
          <div className="space-y-3">
            <div>
              <label className="mb-1 block text-xs font-semibold">OpenAI Base URL</label>
              <input
                value={openaiUrl}
                onChange={(e) => setOpenaiUrl(e.target.value)}
                placeholder="https://api.example.com/v1"
                className="w-full rounded border border-[var(--color-rule)] px-3 py-2 font-mono text-xs"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs font-semibold">模型名</label>
                <input
                  value={openaiModel}
                  onChange={(e) => setOpenaiModel(e.target.value)}
                  className="w-full rounded border border-[var(--color-rule)] px-3 py-2 font-mono text-xs"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold">锚点输入模式</label>
                <select
                  value={openaiMode}
                  onChange={(e) => setOpenaiMode(e.target.value)}
                  className="w-full rounded border border-[var(--color-rule)] px-3 py-2 text-xs"
                >
                  <option value="TEXT_ANCHOR_ONLY">TEXT_ANCHOR_ONLY</option>
                  <option value="VISION_PLUS_OCR">VISION_PLUS_OCR</option>
                </select>
              </div>
            </div>
          </div>
        )}

        <div className="flex justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded border border-[var(--color-rule)] px-4 py-2 text-xs font-medium"
          >
            取消
          </button>
          <button
            type="button"
            onClick={handleSave}
            className="rounded bg-[var(--color-petrol)] px-4 py-2 text-xs font-semibold text-white hover:bg-teal-800"
          >
            保存路由配置
          </button>
        </div>
      </div>
    </dialog>
  )
}
