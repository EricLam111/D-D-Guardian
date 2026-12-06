export interface OverviewData {
  pending_disputed_usd: string
  realized_savings_usd: string
  prepull_arbitrage_usd: string
  evidence_snapshot_count: number
  model_settings: {
    provider: string
    gemini_model: string
    openai_base_url: string
    openai_model: string
    openai_input_mode: string
    updated_at: string
  }
}

export interface SpatialAnchor {
  id: string
  document_id: string
  page_index: number
  field_key: string
  label: string
  raw_text: string
  ymin: number
  xmin: number
  ymax: number
  xmax: number
}

export interface DocumentItem {
  id: string
  case_id: string
  doc_type: string
  filename: string
  sha256_hash: string
  page_count: number
  page_images: string[]
  anchors: SpatialAnchor[]
}

export interface EvidenceSnapshot {
  seq_no: number
  snapshot_code: string
  case_id: string
  container_number: string
  evidence_type: string
  portal_source: string
  obstruction_date: string
  primary_facility_status: string
  alternate_depot_status: string
  document_id: string
  image_rel_path: string
  sha256_hash: string
  prev_hash: string
  entry_hash: string
  captured_at: string
}

export interface RadarContainer {
  id: string
  case_id: string
  case_code: string
  case_title: string
  bl_number: string
  carrier_name: string
  terminal_name: string
  dest_port: string
  jurisdiction: string
  case_status: string
  currency: string
  container_number: string
  equipment_type: string
  charge_type: string
  disc_date: string
  avai_date: string
  gtot_date: string | null
  gtin_date: string | null
  lfd_date: string
  risk_level: string
  dcsa_events: Array<{
    id: number
    event_code: string
    event_date: string
    end_date: string | null
    description: string
    actor_side: string
  }>
  snapshots: EvidenceSnapshot[]
  prepull_arbitrage: {
    recommended: boolean
    forecast_stay_days: number
    projected_demurrage_stay: string
    prepull_drayage_cost: string
    offdock_yard_total_cost: string
    excess_detention_cost: string
    total_prepull_cost: string
    net_savings: string
    recommendation_cn: string
  } | null
}

export interface AuditCaseSummary {
  id: string
  case_code: string
  title: string
  bl_number: string
  carrier_name: string
  dest_port: string
  jurisdiction: string
  status: string
  currency: string
  invoice_number: string | null
  invoiced_total: string | null
  undisputed_payable: string | null
  upstream_disputed_amount: string | null
  downstream_customer_amount: string | null
  internal_ops_amount: string | null
  stage1_kill_switch: number | null
  cure_window_active: number | null
  cure_window_days_left: number | null
  credit_note_number: string | null
  realized_savings_amount: string | null
}

export interface TimelineResponse {
  case: Record<string, string>
  invoice: Record<string, string | number>
  line_items: Array<{
    id: string
    container_id: string
    container_number: string
    charge_type: string
    claimed_free_days: number
    claimed_overrun_days: number
    invoiced_amount: string
  }>
  audit_run: {
    id: string
    include_concurrent_gray_zone: number
    stage1_kill_switch: number
    stage1_defect_codes: string[]
    days_to_invoice: number
    cure_window_active: number
    cure_window_days_left: number
    service_contract_override: number
    invoiced_total: string
    undisputed_payable: string
    upstream_disputed_amount: string
    downstream_customer_amount: string
    internal_ops_amount: string
    concurrent_gray_zone_amount: string
    commercial_mitigation_savings: string
    usd_disputed_equiv: string
    summary_cn: string
  }
  daily_ledger: Array<{
    id: number
    container_id: string
    container_number: string
    cal_date: string
    carrier_status: string
    carrier_rate: string
    guardian_status: string
    guardian_rate: string
    causation_tag: string
    reason_cn: string
    anchor_id: string | null
  }>
  documents: DocumentItem[]
  snapshots: EvidenceSnapshot[]
  dossier: {
    id: string
    strategy_code: string
    upstream_letter_md: string
    downstream_statement_md: string
    approved_by: string | null
    approval_note: string | null
    approved_at: string | null
  } | null
  credit_note: {
    credit_note_number: string
    currency: string
    realized_savings_amount: string
    usd_realized_equiv: string
    issued_at: string
  } | null
}

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init)
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error(body.detail || `HTTP ${res.status}`)
  }
  return res.json() as Promise<T>
}

export const api = {
  getOverview: () => req<OverviewData>('/api/overview'),
  getRadarContainers: () => req<{ containers: RadarContainer[] }>('/api/radar/containers'),
  lockPortalEvidence: (containerId: string) =>
    req<{ snapshot: EvidenceSnapshot & { anchors: SpatialAnchor[] } }>(
      `/api/radar/containers/${containerId}/lock-evidence`,
      { method: 'POST' },
    ),
  getAuditCases: () => req<{ cases: AuditCaseSummary[] }>('/api/audit/cases'),
  getCaseTimeline: (caseId: string, includeConcurrent = false) =>
    req<TimelineResponse>(
      `/api/audit/cases/${caseId}/timeline?include_concurrent=${includeConcurrent}`,
    ),
  uploadInvoicePdf: (caseId: string, file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    return req<{
      document_id: string
      sha256_hash: string
      anchors_count: number
      extraction_proposal: Record<string, string | number>
    }>(`/api/audit/invoices/upload?case_id=${caseId}`, { method: 'POST', body: fd })
  },
  approveGate: (
    caseId: string,
    payload: {
      approved_by: string
      approval_note: string
      strategy_code?: string
      include_concurrent_gray_zone: boolean
    },
  ) =>
    req(`/api/gate/cases/${caseId}/approve`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  resolveCreditNote: (
    caseId: string,
    payload: { credit_note_number: string; realized_savings_amount: string; notes: string },
  ) =>
    req(`/api/gate/cases/${caseId}/resolve`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  verifyChain: () =>
    req<{
      valid: boolean
      total_snapshots: number
      broken_seq_no: number | null
      expected_hash: string | null
      actual_hash: string | null
      message_cn: string
      snapshots: EvidenceSnapshot[]
    }>('/api/evidence/verify-chain'),
  simulateTamper: (seqNo = 1) =>
    req<{
      valid: boolean
      status: string
      broken_seq_no: number | null
      expected_hash: string | null
      actual_hash: string | null
      message_cn: string
    }>('/api/evidence/tamper-sim', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ seq_no: seqNo }),
    }),
  updateModelSettings: (payload: {
    provider: string
    gemini_model: string
    openai_base_url: string
    openai_model: string
    openai_input_mode: string
  }) =>
    req('/api/settings/model', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
}
