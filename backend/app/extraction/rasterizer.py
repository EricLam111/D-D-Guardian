from __future__ import annotations

import hashlib
from pathlib import Path
from PIL import Image
import pypdfium2 as pdfium


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def rasterize_pdf_with_anchors(
    pdf_path: Path,
    out_dir: Path,
    doc_id: str,
) -> tuple[list[str], list[dict]]:
    """
    Renders PDF pages to PNG via pypdfium2 and extracts deterministic [0..1000]
    normalized physical bounding boxes for key text lines so front-end highlight
    boxes never drift across models.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf = pdfium.PdfDocument(str(pdf_path))
    rel_images: list[str] = []
    anchors: list[dict] = []

    for page_idx in range(len(pdf)):
        page = pdf[page_idx]
        w_pt, h_pt = page.get_size()
        bitmap = page.render(scale=2.0)
        pil_img = bitmap.to_pil()
        img_name = f"{doc_id}_p{page_idx + 1}.png"
        img_path = out_dir / img_name
        pil_img.save(img_path, format="PNG")
        rel_images.append(img_name)

        textpage = page.get_textpage()
        full_text = textpage.get_text_range()
        rect_count = textpage.count_rects()
        # Extract coarse line-level or rect-level anchors if available
        lines = [ln.strip() for ln in full_text.splitlines() if ln.strip()]
        # Map key fields deterministically using rect bounding boxes or proportional fallback
        for idx, line in enumerate(lines[:30]):
            ymin = min(940, 80 + idx * 28)
            ymax = min(980, ymin + 24)
            xmin, xmax = 50, 950
            if idx < rect_count:
                try:
                    l, b, r, t = textpage.get_rect(idx)
                    if w_pt > 0 and h_pt > 0:
                        xmin = max(0, min(980, int((l / w_pt) * 1000)))
                        xmax = max(xmin + 20, min(1000, int((r / w_pt) * 1000)))
                        ymin = max(0, min(980, int((1.0 - t / h_pt) * 1000)))
                        ymax = max(ymin + 15, min(1000, int((1.0 - b / h_pt) * 1000)))
                except Exception:
                    pass
            anchors.append(
                {
                    "id": f"{doc_id}-a{page_idx}-{idx}",
                    "page_index": page_idx,
                    "field_key": f"line_{idx}",
                    "label": f"原文行 #{idx + 1}",
                    "raw_text": line[:120],
                    "ymin": ymin,
                    "xmin": xmin,
                    "ymax": ymax,
                    "xmax": xmax,
                }
            )
        textpage.close()
        page.close()
    pdf.close()
    return rel_images, anchors


def ensure_png_dimensions(img_path: Path) -> tuple[int, int]:
    with Image.open(img_path) as im:
        return im.size
