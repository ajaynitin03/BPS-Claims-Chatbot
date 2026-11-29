"""Offline OCR using the engine built into Windows. No cloud service and no model download."""
from __future__ import annotations

import asyncio
import io
import sys


class OCRUnavailable(RuntimeError):
    pass


async def _recognise(png: bytes) -> list[str]:
    from winrt.windows.globalization import Language
    from winrt.windows.graphics.imaging import BitmapDecoder
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream

    engine = OcrEngine.try_create_from_language(Language("en-US")) or OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        raise OCRUnavailable("No Windows OCR language pack is installed.")
    stream = InMemoryRandomAccessStream()
    writer = DataWriter(stream)
    writer.write_bytes(png)
    await writer.store_async()
    stream.seek(0)
    decoder = await BitmapDecoder.create_async(stream)
    result = await engine.recognize_async(await decoder.get_software_bitmap_async())
    return [line.text for line in result.lines]


def ocr_image(image) -> str:  # noqa: ANN001  -- PIL.Image
    """Must be called from a thread without a running event loop (the API uses a worker thread)."""
    if sys.platform != "win32":
        raise OCRUnavailable("OCR is only available on Windows in this prototype.")
    image = image.convert("RGB")
    limit = 2400
    if max(image.size) > limit:
        image.thumbnail((limit, limit))
    elif max(image.size) < 1200:  # small scans recognise better when enlarged
        image = image.resize((image.width * 2, image.height * 2))
    buf = io.BytesIO()
    image.save(buf, "PNG")
    try:
        lines = asyncio.run(_recognise(buf.getvalue()))
    except ImportError as e:
        raise OCRUnavailable("Windows OCR components are not installed (pip install -r requirements.txt).") from e
    return "\n".join(lines)


def ocr_available() -> bool:
    try:
        from PIL import Image
        ocr_image(Image.new("RGB", (64, 64), "white"))
        return True
    except Exception:
        return False
