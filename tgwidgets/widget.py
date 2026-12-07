"""Widget limits from https://core.telegram.org/bots/widgets#limits."""

from __future__ import annotations

import zlib
from pathlib import Path

MAX_HTML_BYTES = 32768
MAX_COMPRESSED_BYTES = 4096  # zlib level 9, counted exactly as the server does
MAX_DATA_BYTES = 1024  # chat_data, public_data, answer data
MAX_REQUEST_BYTES = 64


class WidgetError(ValueError):
    pass


def measure(html: str) -> tuple[int, int]:
    raw = html.encode("utf-8")
    return len(raw), len(zlib.compress(raw, 9))


def check_html(html: str) -> tuple[int, int]:
    if "\x00" in html:
        raise WidgetError("HTML contains NUL (INPUT_MEDIA_WIDGET_HTML_INVALID)")
    raw, packed = measure(html)
    if raw > MAX_HTML_BYTES:
        raise WidgetError(f"HTML is {raw} bytes, limit {MAX_HTML_BYTES}")
    if packed > MAX_COMPRESSED_BYTES:
        raise WidgetError(f"HTML is {packed} bytes after zlib -9, limit {MAX_COMPRESSED_BYTES}")
    return raw, packed


def check_data(data: str) -> str:
    if "\x00" in data:
        raise WidgetError("widget data contains NUL")
    size = len(data.encode("utf-8"))
    if size > MAX_DATA_BYTES:
        raise WidgetError(f"widget data is {size} bytes, limit {MAX_DATA_BYTES}")
    return data


def load(path: str | Path) -> str:
    html = Path(path).read_text(encoding="utf-8")
    check_html(html)
    return html
