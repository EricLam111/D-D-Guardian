from __future__ import annotations

import hashlib
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.pdfgen import canvas
import pypdfium2 as pdfium


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _render_pdf_to_png(pdf_path: Path, png_path: Path) -> None:
    pdf = pdfium.PdfDocument(str(pdf_path))
    page = pdf[0]
    bitmap = page.render(scale=2.0)
    bitmap.to_pil().save(png_path, format="PNG")
    page.close()
    pdf.close()


def _create_invoice_pdf_and_anchors(
    *,
    storage_dir: Path,
    doc_id: str,
    filename: str,
    header_title: str,
    carrier_name: str,
    invoice_no: str,
    bl_no: str,
    issue_date: str,
    last_billing_date: str,
    billed_party: str,
    applied_tariff: str,
    currency: str,
    total_amount: str,
    lines: list[tuple[str, str, str, str]],
    anchor_specs: list[dict],
) -> tuple[dict, list[dict]]:
    pdf_path = storage_dir / filename
    png_name = f"{doc_id}_p1.png"
    png_path = storage_dir / png_name

    c = canvas.Canvas(str(pdf_path), pagesize=A4)
    w, h = A4  # 595 x 842 pt

    # Header bar
    c.setFillColor(colors.HexColor("#0c1b2a"))
    c.rect(36, h - 92, w - 72, 56, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 15)
    c.drawString(48, h - 60, f"{carrier_name} — {header_title}")
    c.setFont("Helvetica", 9.5)
    c.drawString(48, h - 77, f"Invoice No: {invoice_no}   |   B/L No: {bl_no}   |   Currency: {currency}")

    # Metadata block
    c.setFillColor(colors.HexColor("#f1f5f9"))
    c.rect(36, h - 210, w - 72, 104, fill=1, stroke=1)
    c.setFillColor(colors.HexColor("#0f172a"))
    c.setFont("Helvetica-Bold", 10)
    c.drawString(48, h - 128, f"Billed Party: {billed_party}")
    c.drawString(48, h - 148, f"Invoice Issue Date: {issue_date}")
    c.drawString(310, h - 148, f"Last Billing Date (GTOT/GTIN): {last_billing_date}")
    c.drawString(48, h - 168, f"Applied Tariff / Contract: {applied_tariff}")
    c.setFillColor(colors.HexColor("#c84b11"))
    c.setFont("Helvetica-Bold", 12)
    c.drawString(48, h - 194, f"INVOICED TOTAL DUE: {currency} {total_amount}")

    # Line items table
    y_top = h - 245
    c.setFillColor(colors.HexColor("#1e293b"))
    c.rect(36, y_top, w - 72, 24, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(46, y_top + 8, "Container")
    c.drawString(165, y_top + 8, "Charge Scope")
    c.drawString(290, y_top + 8, "Claimed Breakdown")
    c.drawString(475, y_top + 8, "Amount")

    c.setFillColor(colors.HexColor("#0f172a"))
    c.setFont("Helvetica", 9.5)
    cur_y = y_top - 24
    for cont, scope, detail, amt in lines:
        c.setStrokeColor(colors.HexColor("#cbd5e1"))
        c.rect(36, cur_y, w - 72, 24, fill=0, stroke=1)
        c.drawString(46, cur_y + 7, cont)
        c.drawString(165, cur_y + 7, scope)
        c.drawString(290, cur_y + 7, detail)
        c.drawString(475, cur_y + 7, f"{currency} {amt}")
        cur_y -= 24

    c.setFont("Helvetica-Oblique", 8.5)
    c.setFillColor(colors.HexColor("#475569"))
    c.drawString(40, cur_y - 24, "Generated for D&D Guardian Deterministic Audit & Spatial Citation Verification.")
    c.save()

    _render_pdf_to_png(pdf_path, png_path)
    doc_row = {
        "id": doc_id,
        "doc_type": "CARRIER_INVOICE",
        "filename": filename,
        "sha256_hash": _sha256(pdf_path),
        "page_count": 1,
        "page_images_json": f'["{png_name}"]',
    }
    anchors = []
    for idx, spec in enumerate(anchor_specs):
        anchors.append(
            {
                "id": f"{doc_id}-anc-{idx + 1}",
                "document_id": doc_id,
                "page_index": 0,
                "field_key": spec["field_key"],
                "label": spec["label"],
                "raw_text": spec["raw_text"],
                "ymin": spec["ymin"],
                "xmin": spec["xmin"],
                "ymax": spec["ymax"],
                "xmax": spec["xmax"],
            }
        )
    return doc_row, anchors


def render_portal_snapshot_png(
    *,
    storage_dir: Path,
    doc_id: str,
    snapshot_code: str,
    portal_source: str,
    container_number: str,
    obstruction_date: str,
    primary_status: str,
    alternate_status: str,
    captured_at: str,
) -> tuple[str, str, list[dict]]:
    """
    Renders a crisp synthetic terminal/empty-depot portal verification screenshot PNG
    and returns (image_rel_path, sha256_hash, spatial_anchors).
    """
    storage_dir.mkdir(parents=True, exist_ok=True)
    img_name = f"{snapshot_code}.png"
    img_path = storage_dir / img_name

    W, H = 960, 560
    im = Image.new("RGB", (W, H), "#f8fafc")
    draw = ImageDraw.Draw(im)

    try:
        font_lg = ImageFont.truetype("arialbd.ttf", 22)
        font_md = ImageFont.truetype("arial.ttf", 16)
        font_sm = ImageFont.truetype("consola.ttf", 14)
    except Exception:
        font_lg = ImageFont.load_default()
        font_md = ImageFont.load_default()
        font_sm = ImageFont.load_default()

    # Browser / Portal top chrome
    draw.rectangle([0, 0, W, 68], fill="#0c1b2a")
    draw.text((24, 18), f"PORTAL VERIFICATION SNAPSHOT | {portal_source}", fill="#ffffff", font=font_lg)
    draw.text((24, 46), f"Snapshot: {snapshot_code}   |   Captured UTC: {captured_at}", fill="#93c5fd", font=font_sm)

    # Container badge
    draw.rectangle([24, 88, W - 24, 152], fill="#ffffff", outline="#cbd5e1", width=2)
    draw.text((40, 102), f"Equipment: {container_number}   |   Target Date: {obstruction_date}", fill="#0f172a", font=font_lg)
    draw.text((40, 130), "Verification Type: Dual-Factor Contemporaneous Obstruction Lock", fill="#475569", font=font_sm)

    # Primary Facility Box (Red Alert)
    draw.rectangle([24, 174, W - 24, 300], fill="#fef2f2", outline="#dc2626", width=2)
    draw.text((40, 190), "FACTOR 1 — PRIMARY TERMINAL / DEPOT AVAILABILITY", fill="#991b1b", font=font_md)
    draw.text((40, 224), primary_status, fill="#b91c1c", font=font_lg)
    draw.text((40, 264), "HTTP 200 OK · Slot Matrix Queried Across All Shifts (00:00 - 23:59)", fill="#7f1d1d", font=font_sm)

    # Alternate Depot Box (Amber Alert)
    draw.rectangle([24, 320, W - 24, 446], fill="#fffbeb", outline="#d97706", width=2)
    draw.text((40, 336), "FACTOR 2 — ALTERNATE FREE RETURN / PICKUP MATRIX", fill="#92400e", font=font_md)
    draw.text((40, 370), alternate_status, fill="#b45309", font=font_lg)
    draw.text((40, 410), "FMC 46 CFR § 545.5 Compliance: No Free Alternate Facility Assigned", fill="#78350f", font=font_sm)

    # Footer seal
    draw.rectangle([24, 468, W - 24, 534], fill="#0f4c5c")
    draw.text((40, 488), "D&D GUARDIAN IMMUTABLE LOCKER — APPEND-ONLY SHA-256 SEALED", fill="#e0f2fe", font=font_md)

    im.save(img_path, format="PNG")
    file_hash = _sha256(img_path)
    anchors = [
        {
            "id": f"{doc_id}-anc-1",
            "document_id": doc_id,
            "page_index": 0,
            "field_key": "primary_obstruction",
            "label": "主港区/堆场无可用号源状态",
            "raw_text": primary_status,
            "ymin": 310,
            "xmin": 25,
            "ymax": 535,
            "xmax": 975,
        },
        {
            "id": f"{doc_id}-anc-2",
            "document_id": doc_id,
            "page_index": 0,
            "field_key": "alternate_depot",
            "label": "无免费替代堆场双因子核验",
            "raw_text": alternate_status,
            "ymin": 570,
            "xmin": 25,
            "ymax": 795,
            "xmax": 975,
        },
    ]
    return img_name, file_hash, anchors


def generate_all_golden_fixtures(storage_dir: Path) -> dict:
    storage_dir.mkdir(parents=True, exist_ok=True)

    docs: list[dict] = []
    anchors: list[dict] = []

    # Case 1 Invoice PDF ($4,950 issued 38 days after GTOT)
    d1, a1 = _create_invoice_pdf_and_anchors(
        storage_dir=storage_dir,
        doc_id="doc-inv-la-001",
        filename="INV-MAEU-778102.pdf",
        header_title="DEMURRAGE INVOICE (USLAX)",
        carrier_name="Maersk Line (MAEU)",
        invoice_no="INV-MAEU-778102",
        bl_no="MAEU260981140",
        issue_date="2026-11-28",
        last_billing_date="2026-10-21",
        billed_party="Pacific Rim NVOCC Logistics Ltd.",
        applied_tariff="USLAX Public Demurrage Tariff (46 CFR 541 Non-Compliant)",
        currency="USD",
        total_amount="4,950.00",
        lines=[("MSKU8012340", "DEMURRAGE 40HQ", "12 Overrun Days (Tier 1-3)", "4,950.00")],
        anchor_specs=[
            {"field_key": "issue_date", "label": "开票日期 (超30天)", "raw_text": "Invoice Issue Date: 2026-11-28", "ymin": 160, "xmin": 70, "ymax": 195, "xmax": 440},
            {"field_key": "last_billing_date", "label": "最后计费日 (GTOT)", "raw_text": "Last Billing Date (GTOT/GTIN): 2026-10-21", "ymin": 160, "xmin": 500, "ymax": 195, "xmax": 910},
            {"field_key": "invoiced_total", "label": "账单主张总额", "raw_text": "INVOICED TOTAL DUE: USD 4,950.00", "ymin": 215, "xmin": 70, "ymax": 248, "xmax": 560},
        ],
    )
    docs.append({"case_id": "case-la-001", **d1})
    anchors.extend(a1)

    # Case 2 Invoice PDF ($6,200 NY, 18 days after GTOT, 12 overrun days)
    d2, a2 = _create_invoice_pdf_and_anchors(
        storage_dir=storage_dir,
        doc_id="doc-inv-ny-002",
        filename="INV-COSU-992041.pdf",
        header_title="DEMURRAGE INVOICE (USNYC)",
        carrier_name="COSCO Shipping (COSU)",
        invoice_no="INV-COSU-992041",
        bl_no="COSU639182740",
        issue_date="2026-11-24",
        last_billing_date="2026-11-06",
        billed_party="Pacific Rim NVOCC Logistics Ltd.",
        applied_tariff="USNYC Service Contract SC-COSU-2026-NY12 (Missing CFR Fields)",
        currency="USD",
        total_amount="6,200.00",
        lines=[("CSNU7492018", "DEMURRAGE 40HQ", "12 Overrun Days (2d@300 + 4d@500 + 6d@600)", "6,200.00")],
        anchor_specs=[
            {"field_key": "issue_date", "label": "开票日期 (距停费18天)", "raw_text": "Invoice Issue Date: 2026-11-24", "ymin": 160, "xmin": 70, "ymax": 195, "xmax": 440},
            {"field_key": "last_billing_date", "label": "最后计费日 (GTOT)", "raw_text": "Last Billing Date (GTOT/GTIN): 2026-11-06", "ymin": 160, "xmin": 500, "ymax": 195, "xmax": 910},
            {"field_key": "invoiced_total", "label": "账单主张总额", "raw_text": "INVOICED TOTAL DUE: USD 6,200.00", "ymin": 215, "xmin": 70, "ymax": 248, "xmax": 560},
            {"field_key": "line_1", "label": "超期阶梯计费行", "raw_text": "CSNU7492018 | 12 Overrun Days | USD 6,200.00", "ymin": 310, "xmin": 55, "ymax": 350, "xmax": 945},
        ],
    )
    docs.append({"case_id": "case-ny-002", **d2})
    anchors.extend(a2)

    # Case 3 Invoice PDF (EUR 5,600 Rotterdam 2x40HQ, misapplied public tariff)
    d3, a3 = _create_invoice_pdf_and_anchors(
        storage_dir=storage_dir,
        doc_id="doc-inv-rtm-003",
        filename="INV-HLCU-550192.pdf",
        header_title="DETENTION INVOICE (NLRTM)",
        carrier_name="Hapag-Lloyd (HLCU)",
        invoice_no="INV-HLCU-550192",
        bl_no="HLCURTM2610984",
        issue_date="2026-11-25",
        last_billing_date="2026-11-18",
        billed_party="Pacific Rim NVOCC Logistics Ltd.",
        applied_tariff="NLRTM PUBLIC TARIFF (4d Free) — Contract SC-HLCU-2026-EU88 Omitted",
        currency="EUR",
        total_amount="5,600.00",
        lines=[
            ("HLXU8100211", "DETENTION 40HQ", "14 Overrun Days @ Public Tariff", "3,100.00"),
            ("HLXU8100227", "DETENTION 40HQ", "9 Overrun Days (Incl. Depot Refusal)", "2,500.00"),
        ],
        anchor_specs=[
            {"field_key": "applied_tariff", "label": "错误适用公开费率表 (漏挂长协)", "raw_text": "NLRTM PUBLIC TARIFF (4d Free) — Contract Omitted", "ymin": 182, "xmin": 70, "ymax": 212, "xmax": 760},
            {"field_key": "invoiced_total", "label": "账单总额 (EUR)", "raw_text": "INVOICED TOTAL DUE: EUR 5,600.00", "ymin": 215, "xmin": 70, "ymax": 248, "xmax": 560},
            {"field_key": "line_1", "label": "柜A行项目 (HLXU8100211)", "raw_text": "HLXU8100211 | 14 Overrun Days | EUR 3,100.00", "ymin": 310, "xmin": 55, "ymax": 348, "xmax": 945},
            {"field_key": "line_2", "label": "柜B行项目 (HLXU8100227)", "raw_text": "HLXU8100227 | 9 Overrun Days | EUR 2,500.00", "ymin": 348, "xmin": 55, "ymax": 386, "xmax": 945},
        ],
    )
    docs.append({"case_id": "case-rtm-003", **d3})
    anchors.extend(a3)

    # Case 5 Invoice PDF (HKD 14,400 40RF compliant)
    d5, a5 = _create_invoice_pdf_and_anchors(
        storage_dir=storage_dir,
        doc_id="doc-inv-hkg-005",
        filename="INV-OOLU-331088.pdf",
        header_title="DEMURRAGE INVOICE (HKHKG)",
        carrier_name="OOCL (OOLU)",
        invoice_no="INV-OOLU-331088",
        bl_no="OOLU408819201",
        issue_date="2026-11-26",
        last_billing_date="2026-11-20",
        billed_party="Pacific Rim NVOCC Logistics Ltd.",
        applied_tariff="SC-OOLU-2026-HK40RF (3d Free, Tier1 HKD 2000, Tier2 HKD 2800)",
        currency="HKD",
        total_amount="14,400.00",
        lines=[("OOLU6029184", "DEMURRAGE 40RF", "6 Overrun Days (3d@2000 + 3d@2800)", "14,400.00")],
        anchor_specs=[
            {"field_key": "applied_tariff", "label": "冻柜长协计费正确", "raw_text": "SC-OOLU-2026-HK40RF (3d Free, Tier1 HKD 2000, Tier2 HKD 2800)", "ymin": 182, "xmin": 70, "ymax": 212, "xmax": 800},
            {"field_key": "invoiced_total", "label": "合规账单总额 (HKD)", "raw_text": "INVOICED TOTAL DUE: HKD 14,400.00", "ymin": 215, "xmin": 70, "ymax": 248, "xmax": 560},
        ],
    )
    docs.append({"case_id": "case-hkg-005", **d5})
    anchors.extend(a5)

    # Portal Snapshot PNGs for Case #2 (4 independent days) & Case #3 (Depot Refusal)
    snapshots_meta: list[dict] = []
    for idx, dt in enumerate(["2026-10-27", "2026-10-28", "2026-10-29", "2026-10-30"], start=1):
        snap_code = f"SNAP-NY-{idx:03d}"
        doc_id = f"doc-snap-ny-{idx:03d}"
        img_name, fhash, snap_anchors = render_portal_snapshot_png(
            storage_dir=storage_dir,
            doc_id=doc_id,
            snapshot_code=snap_code,
            portal_source="Maher Terminals eModal Appointment Portal (USNYC)",
            container_number="CSNU7492018",
            obstruction_date=dt,
            primary_status="0 PICKUP APPOINTMENTS AVAILABLE (ALL SHIFTS SOLD OUT)",
            alternate_status="N/A — Import Full Container Must Gate-Out from Maher Terminal",
            captured_at=f"{dt}T09:15:00Z",
        )
        docs.append(
            {
                "case_id": "case-ny-002",
                "id": doc_id,
                "doc_type": "PORTAL_SNAPSHOT",
                "filename": img_name,
                "sha256_hash": fhash,
                "page_count": 1,
                "page_images_json": f'["{img_name}"]',
            }
        )
        anchors.extend(snap_anchors)
        snapshots_meta.append(
            {
                "snapshot_code": snap_code,
                "case_id": "case-ny-002",
                "container_number": "CSNU7492018",
                "evidence_type": "NO_TERMINAL_APPT",
                "portal_source": "Maher Terminals eModal (USNYC)",
                "obstruction_date": dt,
                "primary_facility_status": "0 Pickup Appointments Available",
                "alternate_depot_status": "Import Full Pickup (No Alternate Terminal)",
                "document_id": doc_id,
                "image_rel_path": img_name,
                "sha256_hash": fhash,
                "captured_at": f"{dt}T09:15:00Z",
            }
        )

    # Case #3 Empty Depot Refusal Dual-Factor Snapshot
    snap3_code = "SNAP-RTM-001"
    doc3_id = "doc-snap-rtm-001"
    img3, hash3, anc3 = render_portal_snapshot_png(
        storage_dir=storage_dir,
        doc_id=doc3_id,
        snapshot_code=snap3_code,
        portal_source="Rotterdam Empty Return Matrix & Kramer Depot Portal",
        container_number="HLXU8100227",
        obstruction_date="2026-11-16",
        primary_status="KRAMER DEPOT EMPTY RETURN REJECTED — CAPACITY 100% FULL",
        alternate_status="ZERO FREE ALTERNATE RETURN DEPOTS AVAILABLE (2026-11-16 to 11-18)",
        captured_at="2026-11-16T10:30:00Z",
    )
    docs.append(
        {
            "case_id": "case-rtm-003",
            "id": doc3_id,
            "doc_type": "PORTAL_SNAPSHOT",
            "filename": img3,
            "sha256_hash": hash3,
            "page_count": 1,
            "page_images_json": f'["{img3}"]',
        }
    )
    anchors.extend(anc3)
    snapshots_meta.append(
        {
            "snapshot_code": snap3_code,
            "case_id": "case-rtm-003",
            "container_number": "HLXU8100227",
            "evidence_type": "EMPTY_DEPOT_REFUSAL",
            "portal_source": "Kramer Depot & HLCU Empty Matrix",
            "obstruction_date": "2026-11-16",
            "primary_facility_status": "Kramer Depot Full (Gate Closed for 40HQ Empty)",
            "alternate_depot_status": "0 Free Alternate Return Depots Available",
            "document_id": doc3_id,
            "image_rel_path": img3,
            "sha256_hash": hash3,
            "captured_at": "2026-11-16T10:30:00Z",
        }
    )

    return {"documents": docs, "anchors": anchors, "snapshots": snapshots_meta}
