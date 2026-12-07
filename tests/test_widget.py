import os
from pathlib import Path

import pytest

from tgwidgets.modules.widget.domain.widget import (
    MAX_COMPRESSED_BYTES,
    MAX_DATA_BYTES,
    MAX_HTML_BYTES,
    WidgetError,
    check_data,
    check_html,
    load,
)

WIDGETS = Path(__file__).resolve().parent.parent / "widgets"


@pytest.mark.parametrize("path", sorted(WIDGETS.rglob("*.html")), ids=lambda p: p.name)
def test_shipped_widgets_fit_the_server_limits(path: Path) -> None:
    raw, packed = check_html(path.read_text("utf-8"))
    assert raw <= MAX_HTML_BYTES and packed <= MAX_COMPRESSED_BYTES


def test_rejects_html_too_big_after_compression() -> None:
    # Random bytes do not compress: well under 32 KB raw, far over 4 KB packed.
    html = os.urandom(6000).hex()
    with pytest.raises(WidgetError, match="zlib"):
        check_html(html)


def test_rejects_html_over_raw_limit() -> None:
    with pytest.raises(WidgetError, match=str(MAX_HTML_BYTES)):
        check_html("a" * (MAX_HTML_BYTES + 1))


def test_rejects_nul_in_html() -> None:
    with pytest.raises(WidgetError, match="NUL"):
        check_html("<b>a\x00</b>")


def test_data_limit_counts_utf8_bytes_not_characters() -> None:
    check_data("я" * 512)  # 1024 bytes
    with pytest.raises(WidgetError):
        check_data("я" * 513)  # 1026 bytes, 513 characters
    assert MAX_DATA_BYTES == 1024


def test_load_refuses_a_bad_file(tmp_path: Path) -> None:
    f = tmp_path / "big.html"
    f.write_text(os.urandom(6000).hex(), "utf-8")
    with pytest.raises(WidgetError):
        load(f)
