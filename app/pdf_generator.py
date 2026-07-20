"""Geração de banner A4 em PDF com papel timbrado SYSC."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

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
    cliente: str
    produto: str
    resumo: str
    informacoes_tecnicas: str
    imagem_produto: str | None = None


def sanitize_filename(value: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]', "", value.strip())
    cleaned = re.sub(r"\s+", "_", cleaned)
    return cleaned[:80] or "sem_nome"


def get_documents_folder() -> Path:
    return Path.home() / "Documents"


def get_default_output_path(cliente: str, produto: str) -> Path:
    folder = get_documents_folder()
    folder.mkdir(parents=True, exist_ok=True)
    date_part = datetime.now().strftime("%Y-%m-%d")
    filename = f"{sanitize_filename(cliente)}_{sanitize_filename(produto)}_{date_part}.pdf"
    return folder / filename


def _build_styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "produto": ParagraphStyle(
            "produto",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=22,
            textColor=SYSC_BLUE,
            alignment=TA_CENTER,
            leading=26,
            spaceAfter=8,
        ),
        "section_title": ParagraphStyle(
            "section_title",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=12,
            textColor=SYSC_BLUE,
            alignment=TA_CENTER,
            leading=15,
            spaceBefore=10,
            spaceAfter=6,
        ),
        "body": ParagraphStyle(
            "body",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=10,
            textColor=TEXT_GRAY,
            alignment=TA_JUSTIFY,
            leading=14,
        ),
        "placeholder": ParagraphStyle(
            "placeholder",
            parent=base["Normal"],
            fontName="Helvetica-Oblique",
            fontSize=10,
            textColor=colors.HexColor("#888888"),
            alignment=TA_CENTER,
            leading=14,
        ),
    }


def _scaled_image(path: str, max_width: float, max_height: float) -> Image:
    img = Image(path)
    ratio = min(max_width / img.drawWidth, max_height / img.drawHeight)
    img.drawWidth *= ratio
    img.drawHeight *= ratio
    return img


def _build_product_image(image_path: str | None, styles: dict[str, ParagraphStyle]) -> Table:
    box_width = 110 * mm
    box_height = 75 * mm

    if image_path and Path(image_path).exists():
        content = _scaled_image(image_path, box_width - 8 * mm, box_height - 8 * mm)
    else:
        content = Paragraph("Imagem do produto", styles["placeholder"])

    box = Table([[content]], colWidths=[box_width], rowHeights=[box_height])
    box.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 1, LIGHT_GRAY),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FAFAFA")),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    return box


def _draw_logo(page_canvas: canvas.Canvas, logo_path: Path) -> None:
    top = PAGE_HEIGHT - MARGIN - 2 * mm
    max_width = 55 * mm
    max_height = 16 * mm

    if logo_path.exists():
        reader = ImageReader(str(logo_path))
        img_width, img_height = reader.getSize()
        ratio = min(max_width / img_width, max_height / img_height)
        draw_width = img_width * ratio
        draw_height = img_height * ratio
        page_canvas.drawImage(
            reader,
            MARGIN,
            top - draw_height,
            width=draw_width,
            height=draw_height,
            mask="auto",
        )
        return

    page_canvas.setFont("Helvetica-Bold", 16)
    page_canvas.setFillColor(SYSC_BLUE)
    page_canvas.drawString(MARGIN, top - 12, "SYSC")
    page_canvas.setFont("Helvetica", 8)
    page_canvas.setFillColor(TEXT_GRAY)
    page_canvas.drawString(MARGIN, top - 22, "System Control")


def _make_page_callback(logo_path: Path, cliente: str):
    def on_page(page_canvas: canvas.Canvas, doc) -> None:
        _draw_logo(page_canvas, logo_path)

        page_canvas.setFont("Helvetica", 9)
        page_canvas.setFillColor(colors.HexColor("#666666"))
        page_canvas.drawRightString(PAGE_WIDTH - MARGIN, PAGE_HEIGHT - MARGIN - 2 * mm, "Cliente")

        page_canvas.setFont("Helvetica-Bold", 11)
        page_canvas.setFillColor(TEXT_GRAY)
        page_canvas.drawRightString(PAGE_WIDTH - MARGIN, PAGE_HEIGHT - MARGIN - 14, cliente or "—")

        line_y = PAGE_HEIGHT - MARGIN - HEADER_HEIGHT + 2 * mm
        page_canvas.setStrokeColor(SYSC_ORANGE)
        page_canvas.setLineWidth(1.2)
        page_canvas.line(MARGIN, line_y, PAGE_WIDTH - MARGIN, line_y)

        page_canvas.setFont("Helvetica", 8)
        page_canvas.setFillColor(colors.HexColor("#888888"))
        footer_text = "SYSC System Control"
        text_width = pdfmetrics.stringWidth(footer_text, "Helvetica", 8)
        page_canvas.drawString(PAGE_WIDTH - MARGIN - text_width, 10 * mm, footer_text)

    return on_page


def generate_banner_pdf_fixed(
    data: BannerData,
    output_path: Path,
    logo_path: Path,
) -> Path:
    styles = _build_styles()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=MARGIN + HEADER_HEIGHT,
        bottomMargin=18 * mm,
        title=f"Apresentação - {data.produto}",
        author="SYSC System Control",
    )

    product_image = _build_product_image(data.imagem_produto, styles)
    centered_image = Table([[product_image]], colWidths=[CONTENT_WIDTH])
    centered_image.setStyle(
        TableStyle(
            [
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )

    story = [
        Paragraph(data.produto or "Produto", styles["produto"]),
        Spacer(1, 6 * mm),
        centered_image,
        Spacer(1, 8 * mm),
        Paragraph("Resumo do produto", styles["section_title"]),
        Paragraph((data.resumo or "—").replace("\n", "<br/>"), styles["body"]),
        Paragraph("Informações técnicas", styles["section_title"]),
        Paragraph((data.informacoes_tecnicas or "—").replace("\n", "<br/>"), styles["body"]),
    ]

    on_page = _make_page_callback(logo_path, data.cliente)
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    return output_path
