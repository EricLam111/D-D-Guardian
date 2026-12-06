PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS pinned_fx_rates (
    currency TEXT PRIMARY KEY,
    usd_rate TEXT NOT NULL,
    pinned_date TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS port_holidays (
    port_code TEXT NOT NULL,
    holiday_date TEXT NOT NULL,
    holiday_name TEXT NOT NULL,
    PRIMARY KEY (port_code, holiday_date)
);

CREATE TABLE IF NOT EXISTS service_contracts (
    id TEXT PRIMARY KEY,
    contract_code TEXT UNIQUE NOT NULL,
    carrier_code TEXT NOT NULL,
    carrier_name TEXT NOT NULL,
    jurisdiction TEXT NOT NULL,
    port_code TEXT NOT NULL,
    equipment_type TEXT NOT NULL,
    charge_scope TEXT NOT NULL,
    clock_start_mode TEXT NOT NULL,
    free_days INTEGER NOT NULL,
    free_day_basis TEXT NOT NULL,
    once_on_demurrage INTEGER NOT NULL DEFAULT 1,
    currency TEXT NOT NULL,
    tiers_json TEXT NOT NULL,
    is_public_tariff INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS cases (
    id TEXT PRIMARY KEY,
    case_code TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    bl_number TEXT NOT NULL,
    carrier_code TEXT NOT NULL,
    carrier_name TEXT NOT NULL,
    terminal_name TEXT NOT NULL,
    origin_port TEXT NOT NULL,
    dest_port TEXT NOT NULL,
    jurisdiction TEXT NOT NULL,
    billed_party_name TEXT NOT NULL,
    billed_party_role TEXT NOT NULL,
    customer_name TEXT NOT NULL,
    contract_id TEXT,
    public_tariff_id TEXT,
    status TEXT NOT NULL,
    currency TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS containers (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    container_number TEXT NOT NULL,
    equipment_type TEXT NOT NULL,
    charge_type TEXT NOT NULL,
    disc_date TEXT NOT NULL,
    avai_date TEXT NOT NULL,
    gtot_date TEXT,
    gtin_date TEXT,
    lfd_date TEXT NOT NULL,
    current_port_stay_forecast_days INTEGER NOT NULL DEFAULT 0,
    prepull_drayage_cost TEXT NOT NULL DEFAULT '0.00',
    offdock_yard_daily_cost TEXT NOT NULL DEFAULT '0.00',
    detention_free_days INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS dcsa_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id TEXT NOT NULL,
    container_id TEXT NOT NULL,
    event_code TEXT NOT NULL,
    event_date TEXT NOT NULL,
    end_date TEXT,
    description TEXT NOT NULL,
    actor_side TEXT NOT NULL,
    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE,
    FOREIGN KEY (container_id) REFERENCES containers(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    doc_type TEXT NOT NULL,
    filename TEXT NOT NULL,
    sha256_hash TEXT NOT NULL,
    page_count INTEGER NOT NULL DEFAULT 1,
    page_images_json TEXT NOT NULL,
    uploaded_at TEXT NOT NULL,
    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS spatial_anchors (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL,
    page_index INTEGER NOT NULL DEFAULT 0,
    field_key TEXT NOT NULL,
    label TEXT NOT NULL,
    raw_text TEXT NOT NULL,
    ymin INTEGER NOT NULL,
    xmin INTEGER NOT NULL,
    ymax INTEGER NOT NULL,
    xmax INTEGER NOT NULL,
    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS evidence_snapshots (
    seq_no INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_code TEXT UNIQUE NOT NULL,
    case_id TEXT NOT NULL,
    container_number TEXT NOT NULL,
    evidence_type TEXT NOT NULL,
    portal_source TEXT NOT NULL,
    obstruction_date TEXT NOT NULL,
    primary_facility_status TEXT NOT NULL,
    alternate_depot_status TEXT NOT NULL,
    document_id TEXT NOT NULL,
    image_rel_path TEXT NOT NULL,
    sha256_hash TEXT NOT NULL,
    prev_hash TEXT NOT NULL,
    entry_hash TEXT NOT NULL,
    captured_at TEXT NOT NULL,
    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
);

DROP TRIGGER IF EXISTS trg_evidence_no_update;
CREATE TRIGGER trg_evidence_no_update
BEFORE UPDATE ON evidence_snapshots
BEGIN
    SELECT RAISE(ABORT, 'Immutable Contemporaneous Evidence: UPDATE forbidden');
END;

DROP TRIGGER IF EXISTS trg_evidence_no_delete;
CREATE TRIGGER trg_evidence_no_delete
BEFORE DELETE ON evidence_snapshots
BEGIN
    SELECT RAISE(ABORT, 'Immutable Contemporaneous Evidence: DELETE forbidden');
END;

CREATE TABLE IF NOT EXISTS carrier_invoices (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    document_id TEXT NOT NULL,
    invoice_number TEXT NOT NULL,
    issue_date TEXT NOT NULL,
    last_billing_date TEXT NOT NULL,
    billed_party_on_invoice TEXT NOT NULL,
    billed_party_eligible INTEGER NOT NULL DEFAULT 1,
    applied_tariff_code TEXT NOT NULL,
    currency TEXT NOT NULL,
    invoiced_total TEXT NOT NULL,
    mandatory_elements_json TEXT NOT NULL,
    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS invoice_line_items (
    id TEXT PRIMARY KEY,
    invoice_id TEXT NOT NULL,
    container_id TEXT NOT NULL,
    container_number TEXT NOT NULL,
    charge_type TEXT NOT NULL,
    claimed_free_days INTEGER NOT NULL,
    claimed_overrun_days INTEGER NOT NULL,
    invoiced_amount TEXT NOT NULL,
    carrier_daily_json TEXT NOT NULL,
    FOREIGN KEY (invoice_id) REFERENCES carrier_invoices(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS audit_runs (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    invoice_id TEXT NOT NULL,
    include_concurrent_gray_zone INTEGER NOT NULL DEFAULT 0,
    stage1_kill_switch INTEGER NOT NULL DEFAULT 0,
    stage1_defect_codes_json TEXT NOT NULL,
    days_to_invoice INTEGER NOT NULL,
    cure_window_active INTEGER NOT NULL DEFAULT 0,
    cure_window_days_left INTEGER NOT NULL DEFAULT 0,
    service_contract_override INTEGER NOT NULL DEFAULT 0,
    invoiced_total TEXT NOT NULL,
    undisputed_payable TEXT NOT NULL,
    upstream_disputed_amount TEXT NOT NULL,
    downstream_customer_amount TEXT NOT NULL,
    internal_ops_amount TEXT NOT NULL,
    concurrent_gray_zone_amount TEXT NOT NULL,
    commercial_mitigation_savings TEXT NOT NULL,
    usd_disputed_equiv TEXT NOT NULL,
    summary_cn TEXT NOT NULL,
    audited_at TEXT NOT NULL,
    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS daily_clock_ledgers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    audit_run_id TEXT NOT NULL,
    container_id TEXT NOT NULL,
    container_number TEXT NOT NULL,
    cal_date TEXT NOT NULL,
    carrier_status TEXT NOT NULL,
    carrier_rate TEXT NOT NULL,
    guardian_status TEXT NOT NULL,
    guardian_rate TEXT NOT NULL,
    causation_tag TEXT NOT NULL,
    reason_cn TEXT NOT NULL,
    anchor_id TEXT,
    FOREIGN KEY (audit_run_id) REFERENCES audit_runs(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS dispute_dossiers (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    audit_run_id TEXT NOT NULL,
    strategy_code TEXT NOT NULL,
    upstream_letter_md TEXT NOT NULL,
    downstream_statement_md TEXT NOT NULL,
    approved_by TEXT,
    approval_note TEXT,
    approved_at TEXT,
    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS credit_notes (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    credit_note_number TEXT NOT NULL,
    currency TEXT NOT NULL,
    realized_savings_amount TEXT NOT NULL,
    usd_realized_equiv TEXT NOT NULL,
    issued_at TEXT NOT NULL,
    notes TEXT NOT NULL,
    FOREIGN KEY (case_id) REFERENCES cases(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS model_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    provider TEXT NOT NULL,
    gemini_model TEXT NOT NULL,
    openai_base_url TEXT NOT NULL,
    openai_model TEXT NOT NULL,
    openai_input_mode TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
