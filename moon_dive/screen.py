"""Screenshot capture, compressed to save free-tier quota."""

from __future__ import annotations

import base64
import io
import os
import time

from .config import LOG_DIR


def capture_screenshot(max_width: int = 1280, jpeg_quality: int = 70,
                       debug_save: bool = False):
    """Return (jpeg_bytes, screen_width, screen_height) or (None, 0, 0).

    The image sent to the model is resized; coordinates come back
    normalized to 0-1000, so resizing does not break clicking.
    """
    img = None
    # Preferred: mss (fast, Windows-friendly)
    try:
        import mss
        from PIL import Image

        with mss.mss() as sct:
            monitor = sct.monitors[1]  # primary monitor
            shot = sct.grab(monitor)
            img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
    except Exception:
        img = None

    # Fallback: Pillow ImageGrab (Windows/macOS)
    if img is None:
        try:
            from PIL import ImageGrab

            img = ImageGrab.grab().convert("RGB")
        except Exception:
            return None, 0, 0

    screen_w, screen_h = img.size
    if screen_w > max_width:
        ratio = max_width / float(screen_w)
        img = img.resize((max_width, int(screen_h * ratio)))

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=int(jpeg_quality), optimize=True)
    data = buf.getvalue()

    if debug_save:
        try:
            os.makedirs(LOG_DIR, exist_ok=True)
            path = os.path.join(LOG_DIR, f"shot-{int(time.time())}.jpg")
            with open(path, "wb") as fh:
                fh.write(data)
        except OSError:
            pass
    # Screenshots are NOT stored after the session unless debug is on.
    return data, screen_w, screen_h


def to_base64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")
