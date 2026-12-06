import { FileText } from 'lucide-react'
import type { DocumentItem, SpatialAnchor } from '@/api/client'

interface SpatialDocViewerProps {
  documents: DocumentItem[]
  activeAnchorId: string | null
  onSelectAnchor: (anchorId: string) => void
}

export function SpatialDocViewer({
  documents,
  activeAnchorId,
  onSelectAnchor,
}: SpatialDocViewerProps) {
  // Choose the document that contains the activeAnchorId, or default to the first document
  const selectedDoc =
    documents.find((d) => d.anchors.some((a) => a.id === activeAnchorId)) ?? documents[0]

  if (!selectedDoc) {
    return (
      <div className="rounded-lg border border-[var(--color-rule)] bg-[var(--color-manifest)] p-6 text-center text-sm text-[var(--color-hull-muted)]">
        暂无关联原始单证图像
      </div>
    )
  }

  const imageName = selectedDoc.page_images[0]
  const activeAnchor: SpatialAnchor | undefined = selectedDoc.anchors.find(
    (a) => a.id === activeAnchorId,
  )

  return (
    <div className="rounded-lg border border-[var(--color-rule)] bg-[var(--color-manifest)] shadow-xs">
      <div className="flex items-center justify-between border-b border-[var(--color-rule)] px-4 py-2.5">
        <div className="flex items-center gap-2 text-sm font-semibold text-[var(--color-hull)]">
          <FileText className="h-4 w-4 text-[var(--color-petrol)]" />
          原单物理坐标溯源 ({selectedDoc.filename})
        </div>
        <span className="font-mono text-xs text-[var(--color-hull-muted)]">
          SHA-256: {selectedDoc.sha256_hash.slice(0, 12)}…
        </span>
      </div>

      {/* Document switcher pills */}
      {documents.length > 1 && (
        <div className="flex flex-wrap gap-1.5 border-b border-[var(--color-rule)] bg-slate-50 px-4 py-2">
          {documents.map((doc) => {
            const isSel = doc.id === selectedDoc.id
            return (
              <button
                key={doc.id}
                type="button"
                onClick={() => {
                  const first = doc.anchors[0]
                  if (first) onSelectAnchor(first.id)
                }}
                className={`rounded px-2.5 py-1 text-xs font-medium ${
                  isSel
                    ? 'bg-[var(--color-hull)] text-white'
                    : 'border border-[var(--color-rule)] bg-white text-[var(--color-hull-muted)] hover:text-[var(--color-hull)]'
                }`}
              >
                {doc.doc_type === 'PORTAL_SNAPSHOT' ? '锁证截图' : '船司账单'}: {doc.filename}
              </button>
            )
          })}
        </div>
      )}

      {/* Image + SVG [0..1000] overlay */}
      <div className="relative bg-slate-100 p-3">
        <div className="relative overflow-hidden rounded border border-[var(--color-rule)] bg-white">
          <img
            src={`/static/${imageName}`}
            alt={selectedDoc.filename}
            className="block w-full h-auto"
          />
          <svg
            viewBox="0 0 1000 1000"
            preserveAspectRatio="none"
            className="pointer-events-none absolute inset-0 h-full w-full"
          >
            {selectedDoc.anchors.map((anc) => {
              const isActive = anc.id === activeAnchorId
              return (
                <rect
                  key={anc.id}
                  x={anc.xmin}
                  y={anc.ymin}
                  width={Math.max(20, anc.xmax - anc.xmin)}
                  height={Math.max(15, anc.ymax - anc.ymin)}
                  fill={isActive ? 'rgba(200, 75, 17, 0.18)' : 'rgba(13, 92, 99, 0.06)'}
                  stroke={isActive ? '#c84b11' : '#0d5c63'}
                  strokeWidth={isActive ? 5 : 2}
                  strokeDasharray={isActive ? undefined : '6 4'}
                />
              )
            })}
          </svg>
        </div>

        {/* Anchor chips */}
        <div className="mt-3 flex flex-wrap gap-1.5">
          {selectedDoc.anchors.map((anc) => {
            const isActive = anc.id === activeAnchorId
            return (
              <button
                key={anc.id}
                type="button"
                onClick={() => onSelectAnchor(anc.id)}
                data-testid={`anchor-chip-${anc.id}`}
                className={`rounded border px-2 py-1 text-left text-xs transition-colors ${
                  isActive
                    ? 'border-[var(--color-buoy)] bg-[var(--color-buoy-soft)] font-semibold text-[var(--color-buoy)]'
                    : 'border-[var(--color-rule)] bg-white text-[var(--color-hull-muted)] hover:border-[var(--color-petrol)]'
                }`}
              >
                {anc.label}
              </button>
            )
          })}
        </div>

        {activeAnchor && (
          <div
            className="mt-2.5 rounded border border-[var(--color-buoy)]/30 bg-[var(--color-buoy-soft)] px-3 py-2 text-xs text-[var(--color-hull)]"
            data-testid="active-anchor-citation"
          >
            <span className="font-semibold text-[var(--color-buoy)]">原文坐标命中：</span>
            <span className="font-mono">{activeAnchor.raw_text}</span>
          </div>
        )}
      </div>
    </div>
  )
}
