"""Cria um logo placeholder SYSC até o usuário substituir pelo arquivo oficial."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
LOGO_PATH = ASSETS_DIR / "logo_sysc.png"


def create_logo_placeholder() -> Path:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    if LOGO_PATH.exists():
        return LOGO_PATH

    width, height = 420, 90
    image = Image.new("RGBA", (width, height), (255, 255, 255, 0))
    draw = ImageDraw.Draw(image)

    draw.polygon([(8, 72), (8, 18), (58, 72)], fill="#1B2A6B")
    draw.ellipse((18, 58, 26, 66), fill="#FFFFFF")
    draw.line((24, 62, 110, 62), fill="#C86B2A", width=3)
    draw.line((70, 62, 70, 42), fill="#C86B2A", width=2)
    draw.line((95, 62, 95, 48), fill="#C86B2A", width=2)
    draw.ellipse((66, 38, 74, 46), fill="#C86B2A")
    draw.ellipse((91, 44, 99, 52), fill="#C86B2A")

    try:
        font_large = ImageFont.truetype("arialbd.ttf", 34)
        font_small = ImageFont.truetype("arial.ttf", 14)
    except OSError:
        font_large = ImageFont.load_default()
        font_small = ImageFont.load_default()

    draw.text((118, 16), "SYSC", fill="#111111", font=font_large)
    draw.text((198, 12), "®", fill="#111111", font=font_small)
    draw.text((118, 58), "System Control", fill="#333333", font=font_small)

    image.save(LOGO_PATH, format="PNG")
    return LOGO_PATH


if __name__ == "__main__":
    path = create_logo_placeholder()
    print(f"Logo criado em: {path}")
