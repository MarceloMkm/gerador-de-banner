"""Geração de banner A4 em PDF com papel timbrado SYSC."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from PIL import Image
import numpy as np
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

PAGE_WIDTH, PAGE_HEIGHT = A4
MARGIN = 15 * mm
CONTENT_WIDTH = PAGE_WIDTH - 2 * MARGIN

SYSC_BLUE   = colors.HexColor("#1B2A6B")
SYSC_ORANGE = colors.HexColor("#C86B2A")
LIGHT_GRAY  = colors.HexColor("#E8E8E8")
TEXT_GRAY   = colors.HexColor("#333333")

_THIS_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = _THIS_DIR / "assets"
BANNER_TEMPLATE = ASSETS_DIR / "banner_template.png"

# Scale factor: Tkinter canvas pixels -> ReportLab points (both 595x842 so scale≈1)
CANVAS_W = 595
CANVAS_H = 842
SCALE_X  = PAGE_WIDTH  / CANVAS_W
SCALE_Y  = PAGE_HEIGHT / CANVAS_H

# ---------------------------------------------------------------------------
# Layout constants derived from the original 1414×2000 template,
# scaled to the A4 PDF page (PAGE_HEIGHT ≈ 841.89 pt).
#
# These boundaries define exactly where the image slots live:
#   • Header area  : top of page  →  HEADER_BOTTOM_PT  from top
#   • Image area   : HEADER_BOTTOM_PT  →  FOOTER_TOP_PT  from top
#   • Footer area  : FOOTER_TOP_PT     →  bottom of page
#
# The image slot positions (BOXES in ui.py) start at y = 176/2000 * 842 ≈ 74 px
# and end at y = 1856/2000 * 842 ≈ 782 px from the top of the canvas.
# The header and footer MUST stay outside [0, HEADER_BOTTOM_PT] and
# [FOOTER_TOP_PT, PAGE_HEIGHT] respectively so they never overlap images.
# ---------------------------------------------------------------------------
TEMPLATE_ORIG_H = 2000          # original template height (px)

# Top boundary of image area (= bottom boundary of header)
HEADER_BOTTOM_PT = 176 * PAGE_HEIGHT / TEMPLATE_ORIG_H   # ≈ 74.1 pt from top

# Bottom boundary of image area (= top boundary of footer)
FOOTER_TOP_PT    = 1856 * PAGE_HEIGHT / TEMPLATE_ORIG_H  # ≈ 781.5 pt from top
FOOTER_HEIGHT_PT = PAGE_HEIGHT - FOOTER_TOP_PT           # ≈ 60.4 pt


@dataclass
class BannerData:
    elements: list[dict[str, Any]]
    background_image: Image.Image | None = None


def get_documents_folder() -> Path:
    return Path.home() / "Documents"


def get_default_output_path() -> Path:
    folder = get_documents_folder()
    folder.mkdir(parents=True, exist_ok=True)
    date_part = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    filename = f"Banner_A4_{date_part}.pdf"
    return folder / filename


# ---------------------------------------------------------------------------
# Header helper
# Draws logo + decorative lines strictly within the top HEADER_BOTTOM_PT of
# the page (≈ top 74 pt), which is the region ABOVE the image slots.
# ---------------------------------------------------------------------------

def _draw_header(c: canvas.Canvas, logo_path: Path) -> None:
    """Draw the SYSC branded header confined to the header area (above image slots).

    The header area extends from the top of the page to HEADER_BOTTOM_PT
    (≈ 74 pt from top). Logo, lines, and top-right elements (Escaneie-me, arrow,
    and QR code) are placed proportionally within this strip to avoid overlapping
    image slots.
    """
    # Available header height in points
    available_h = HEADER_BOTTOM_PT   # ≈ 74.1 pt

    # Logo occupies the upper ~75 % of the header strip
    logo_h = available_h * 0.75          # ≈ 55.6 pt
    logo_w = logo_h * 3.5               # ~3.5:1 wide (matches logo_sysc.png proportions)

    top_margin = available_h * 0.06      # ≈ 4.5 pt gap from page top

    # ReportLab y-origin is at BOTTOM; convert top-down positions:
    logo_y_rl = PAGE_HEIGHT - top_margin - logo_h  # bottom-left of logo in RL coords

    if logo_path.exists():
        c.drawImage(
            str(logo_path),
            MARGIN, logo_y_rl,
            width=logo_w,
            height=logo_h,
            preserveAspectRatio=True,
            anchor="sw",
            mask="auto",
        )

    # Top-right header section: Escaneie-me text, arrow, and QR code
    # Extracted from banner_template.png (x=700..1414, y=0..130 in 1414x2000 coords)
    if BANNER_TEMPLATE.exists():
        try:
            tmpl_img = Image.open(BANNER_TEMPLATE).convert("RGBA")
            # Crop top-right section containing text, arrow, and QR code above decorative lines
            header_tr = tmpl_img.crop((700, 0, 1414, 130))
            data = np.array(header_tr)
            
            # Perfect alpha extraction for black text/icons antialiased against white
            max_c = data[:, :, :3].max(axis=2).astype(float)
            alpha = (255 - max_c).clip(0, 255).astype(np.uint8)
            data[:, :, :3] = 0
            data[:, :, 3] = alpha
            
            tr_transparent = Image.fromarray(data)

            tr_w = (1414 - 700) * PAGE_WIDTH / 1414
            tr_h = 130 * PAGE_HEIGHT / TEMPLATE_ORIG_H
            tr_x = 700 * PAGE_WIDTH / 1414
            tr_y = PAGE_HEIGHT - tr_h

            c.drawImage(
                ImageReader(tr_transparent),
                tr_x, tr_y,
                width=tr_w,
                height=tr_h,
                mask="auto"
            )
        except Exception as exc:
            print(f"[WARN] Falha ao renderizar elementos do QR Code no cabeçalho: {exc}")

    # Decorative lines at the BOTTOM of the header strip
    # (positioned just above HEADER_BOTTOM_PT so they separate header from image area)
    orange_y_from_top = available_h - 10   # ≈ 64 pt from top
    blue_y_from_top   = available_h -  5   # ≈ 69 pt from top

    line_y_orange = PAGE_HEIGHT - orange_y_from_top
    line_y_blue   = PAGE_HEIGHT - blue_y_from_top

    c.setStrokeColor(SYSC_ORANGE)
    c.setLineWidth(3)
    c.line(0, line_y_orange, PAGE_WIDTH, line_y_orange)

    c.setStrokeColor(SYSC_BLUE)
    c.setLineWidth(1.2)
    c.line(0, line_y_blue, PAGE_WIDTH, line_y_blue)

    c.setStrokeColor(colors.black)
    c.setLineWidth(1)



# ---------------------------------------------------------------------------
# Footer helper
# Draws decorative lines + contact text strictly within the footer area
# (≈ bottom 60 pt of the page), which is the region BELOW the image slots.
# ---------------------------------------------------------------------------

def _draw_footer(c: canvas.Canvas) -> None:
    """Draw the SYSC branded footer confined to the footer area (below image slots).

    The footer area extends from FOOTER_TOP_PT (≈ 782 pt from top) to the
    bottom of the page (≈ 60 pt tall). Decorative lines are drawn via
    ReportLab, and the contact section (icons, underlined text) is extracted
    from the banner template image to match the editor exactly.
    """
    # In ReportLab (y from bottom), the footer occupies 0 to FOOTER_HEIGHT_PT.
    # Place the decorative lines near the TOP of the footer strip
    # (= just below the last image slot = just below FOOTER_TOP_PT from top).
    orange_y_rl = FOOTER_HEIGHT_PT - 4   # a few pt below the slot boundary
    blue_y_rl   = FOOTER_HEIGHT_PT - 8

    c.setStrokeColor(SYSC_ORANGE)
    c.setLineWidth(3)
    c.line(0, orange_y_rl, PAGE_WIDTH, orange_y_rl)

    c.setStrokeColor(SYSC_BLUE)
    c.setLineWidth(1.2)
    c.line(0, blue_y_rl, PAGE_WIDTH, blue_y_rl)

    c.setStrokeColor(colors.black)
    c.setLineWidth(1)

    # Contact section: icons, underlined text extracted from banner template.
    # This region (y=1915..2000 in the 1414×2000 template) contains the
    # location/email/phone icons and the underlined contact text that the
    # previous programmatic approach was unable to reproduce.
    if BANNER_TEMPLATE.exists():
        try:
            tmpl_img = Image.open(BANNER_TEMPLATE).convert("RGBA")

            # Fix the incomplete phone underline in the template.
            # The phone text "+55 11 5589 9925" spans x≈1105..1384 but the
            # existing underline only reaches x≈1200.  We extend it to match
            # the other two underlines which span the full text width.
            tmpl_data = np.array(tmpl_img)
            # Sample the underline colour from an existing pixel (y=1970, x=1150)
            underline_color = tmpl_data[1970, 1150].copy()
            # Draw the missing portion of the underline (rows 1970-1971,
            # matching the thickness of the SaoPaulo/contato underlines)
            for uy in (1970, 1971):
                for ux in range(1201, 1385):
                    tmpl_data[uy, ux] = underline_color

            tmpl_img = Image.fromarray(tmpl_data)

            # Crop the contact section (below the decorative lines)
            footer_contact = tmpl_img.crop((0, 1915, 1414, 2000))
            data = np.array(footer_contact)
            
            # Perfect alpha extraction for black text/icons antialiased against white
            max_c = data[:, :, :3].max(axis=2).astype(float)
            alpha = (255 - max_c).clip(0, 255).astype(np.uint8)
            data[:, :, :3] = 0
            data[:, :, 3] = alpha
            
            footer_transparent = Image.fromarray(data)

            # Map template coordinates to PDF page coordinates
            fc_h = (2000 - 1915) * PAGE_HEIGHT / TEMPLATE_ORIG_H
            fc_y_rl = 0  # bottom of page (ReportLab origin)
            fc_x = 0
            fc_w = PAGE_WIDTH

            c.drawImage(
                ImageReader(footer_transparent),
                fc_x, fc_y_rl,
                width=fc_w,
                height=fc_h,
                mask="auto"
            )
        except Exception as exc:
            print(f"[WARN] Falha ao renderizar elementos do rodapé: {exc}")

    c.setFillColor(colors.black)


# ---------------------------------------------------------------------------
# Main PDF generation
# ---------------------------------------------------------------------------

def generate_banner_pdf_fixed(
    data: BannerData,
    output_path: Path,
    logo_path: Path,
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    c = canvas.Canvas(str(output_path), pagesize=A4)

    # 0. Draw background image (if present) across the entire A4 page area
    if data.background_image is not None:
        c.drawImage(
            ImageReader(data.background_image),
            0, 0,
            width=PAGE_WIDTH,
            height=PAGE_HEIGHT,
            mask="auto"
        )

    # 1. Draw branded header (confined to top HEADER_BOTTOM_PT of page)
    #    and footer (confined to bottom FOOTER_HEIGHT_PT of page).
    #    Neither region overlaps the image slot areas.
    _draw_header(c, logo_path)
    _draw_footer(c)

    # 2. Draw user elements (images and text) in the image/content area.
    #    Image coordinates come from the Tkinter canvas (top-left origin,
    #    pixels 1:1 with PDF points) and are converted to ReportLab's
    #    bottom-left origin by the formula: y_rl = PAGE_HEIGHT - (y_tk + h).
    for elem in data.elements:
        if elem["type"] == "image":
            pil_img = elem["content"]
            w = elem["width"]
            h = elem["height"]
            x = elem["x"]
            # Convert Tkinter top-left Y → ReportLab bottom-left Y
            y = PAGE_HEIGHT - (elem["y"] + h)
            c.drawImage(ImageReader(pil_img), x, y, width=w, height=h, mask="auto")

        elif elem["type"] == "text":
            text_str  = elem["content"]
            font_size = elem["font_size"]
            x         = elem["x"]

            # Simple margin-based auto-wrapping so text doesn't flow off page
            available_width = PAGE_WIDTH - x - MARGIN
            if available_width < 50:
                available_width = 100

            elem_color = elem.get("color", "#333333")
            style = ParagraphStyle(
                "UserText",
                fontName="Helvetica",
                fontSize=font_size,
                leading=font_size + 4,
                textColor=colors.HexColor(elem_color),
            )
            p = Paragraph(text_str.replace("\n", "<br/>"), style)
            p_width, p_height = p.wrap(available_width, PAGE_HEIGHT)

            # Convert Tkinter top-left Y → ReportLab bottom-left Y
            y = PAGE_HEIGHT - elem["y"] - p_height
            p.drawOn(c, x, y)

    c.showPage()
    c.save()
    return output_path
