"""Remoção automática de fundo de imagens (processamento local via rembg)."""

from __future__ import annotations

import io
from typing import Any

from PIL import Image

_session: Any | None = None


def remove_image_background(pil_img: Image.Image) -> Image.Image:
    """Remove o fundo da imagem e retorna PNG RGBA com canal alfa."""
    global _session
    from rembg import remove, new_session

    if _session is None:
        _session = new_session("u2net")

    rgba = pil_img.convert("RGBA")
    buffer = io.BytesIO()
    rgba.save(buffer, format="PNG")

    result_bytes = remove(buffer.getvalue(), session=_session)
    return Image.open(io.BytesIO(result_bytes)).convert("RGBA")
