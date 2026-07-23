"""Geração de banner A4 em PDF com papel timbrado SYSC."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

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
HEADER_HEIGHT = 24 * mm

SYSC_BLUE = colors.HexColor("#1B2A6B")
SYSC_ORANGE = colors.HexColor("#C86B2A")
LIGHT_GRAY = colors.HexColor("#E8E8E8")
TEXT_GRAY = colors.HexColor("#333333")


@dataclass
class BannerData:
    elements: list[dict[str, Any]]


def get_documents_folder() -> Path:
    return Path.home() / "Documents"


def get_default_output_path() -> Path:
    folder = get_documents_folder()
    folder.mkdir(parents=True, exist_ok=True)
    date_part = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    filename = f"Banner_A4_{date_part}.pdf"
    return folder / filename


def _draw_background_template(c: canvas.Canvas, logo_path: Path) -> None:
    top = PAGE_HEIGHT - MARGIN - 2 * mm
    max_width = 55 * mm
    max_height = 16 * mm

    if logo_path.exists():
        reader = ImageReader(str(logo_path))
        img_width, img_height = reader.getSize()
        ratio = min(max_width / img_width, max_height / img_height)
        draw_width = img_width * ratio
        draw_height = img_height * ratio
        c.drawImage(
            reader,
            MARGIN,
            top - draw_height,
            width=draw_width,
            height=draw_height,
            mask="auto",
        )
    else:
        c.setFont("Helvetica-Bold", 16)
        c.setFillColor(SYSC_BLUE)
        c.drawString(MARGIN, top - 12, "SYSC")
        c.setFont("Helvetica", 8)
        c.setFillColor(TEXT_GRAY)
        c.drawString(MARGIN, top - 22, "System Control")

    line_y = PAGE_HEIGHT - MARGIN - HEADER_HEIGHT + 2 * mm
    c.setStrokeColor(SYSC_ORANGE)
    c.setLineWidth(1.2)
    c.line(MARGIN, line_y, PAGE_WIDTH - MARGIN, line_y)

    c.setFont("Helvetica", 8)
    c.setFillColor(colors.HexColor("#888888"))
    footer_text = "SYSC System Control"
    text_width = pdfmetrics.stringWidth(footer_text, "Helvetica", 8)
    c.drawString(PAGE_WIDTH - MARGIN - text_width, 10 * mm, footer_text)


def generate_banner_pdf_fixed(
    data: BannerData,
    output_path: Path,
    logo_path: Path,
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    c = canvas.Canvas(str(output_path), pagesize=A4)
    
    # 1. Draw header and footer background
    _draw_background_template(c, logo_path)

    # 2. Draw user elements (images and text)
    for elem in data.elements:
        if elem["type"] == "image":
            pil_img = elem["content"]
            w = elem["width"]
            h = elem["height"]
            x = elem["x"]
            # Convert top-left (Tkinter Y) to bottom-left (ReportLab Y)
            y = PAGE_HEIGHT - (elem["y"] + h)
            c.drawImage(ImageReader(pil_img), x, y, width=w, height=h, mask="auto")
            
        elif elem["type"] == "text":
            text_str = elem["content"]
            font_size = elem["font_size"]
            x = elem["x"]
            
            # Simple margin-based auto-wrapping so text doesn't flow off the page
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
            
            # Convert top-left (Tkinter Y) to bottom-left (ReportLab Y)
            y = PAGE_HEIGHT - elem["y"] - p_height
            p.drawOn(c, x, y)

    c.showPage()
    c.save()
    return output_path
