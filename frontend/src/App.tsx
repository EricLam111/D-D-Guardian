import { useEffect, useState } from 'react'
import { api, type OverviewData } from '@/api/client'
import { ModelSettingsModal } from '@/components/ModelSettingsModal'
import { TamperCheckModal } from '@/components/TamperCheckModal'
import { TopNavBar, type ViewTab } from '@/components/TopNavBar'
import { GateDossierPage } from '@/pages/GateDossierPage'
import { RadarLockerPage } from '@/pages/RadarLockerPage'
import { WaterfallAuditPage } from '@/pages/WaterfallAuditPage'

export function App() {
  const [activeTab, setActiveTab] = useState<ViewTab>('radar')
  const [selectedCaseId, setSelectedCaseId] = useState<string>('case-la-001')
  const [overview, setOverview] = useState<OverviewData | null>(null)
  const [tamperOpen, setTamperOpen] = useState(false)
  const [modelOpen, setModelOpen] = useState(false)

  const refreshOverview = () => {
    api.getOverview().then(setOverview).catch(console.error)
  }

  useEffect(() => {
    refreshOverview()
  }, [])

  return (
    <div className="min-h-screen bg-[var(--color-canvas)] text-[var(--color-hull)]">
      <TopNavBar
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        overview={overview}
        onOpenTamperModal={() => setTamperOpen(true)}
        onOpenModelModal={() => setModelOpen(true)}
      />

      <main className="mx-auto max-w-[1440px] px-5 py-5">
        {activeTab === 'radar' && (
          <RadarLockerPage
            onOpenCaseAudit={(cid) => {
              setSelectedCaseId(cid)
              setActiveTab('audit')
            }}
            onEvidenceLocked={refreshOverview}
          />
        )}

        {activeTab === 'audit' && (
          <WaterfallAuditPage
            selectedCaseId={selectedCaseId}
            onSelectCaseId={setSelectedCaseId}
            onGoToGate={() => setActiveTab('gate')}
          />
        )}

        {activeTab === 'gate' && (
          <GateDossierPage
            selectedCaseId={selectedCaseId}
            onSelectCaseId={setSelectedCaseId}
            onStateChanged={refreshOverview}
          />
        )}
      </main>

      <TamperCheckModal open={tamperOpen} onClose={() => setTamperOpen(false)} />
      <ModelSettingsModal
        open={modelOpen}
        current={overview?.model_settings}
        onClose={() => setModelOpen(false)}
        onSaved={refreshOverview}
      />
    </div>
  )
}

export default App
