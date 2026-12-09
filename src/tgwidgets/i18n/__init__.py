"""Fluent translations (uz default, then ru, en). Messages live in locales/<lang>/bot.ftl."""

from __future__ import annotations

from functools import cache
from pathlib import Path

from fluent.runtime import FluentBundle, resolver
from fluent.syntax import FluentParser

# fluent.runtime 0.4.0 renders arguments over 2500 characters as an error: lift the limit (0007.16).
resolver.MAX_PART_LENGTH = 1_000_000

LOCALES = ("uz", "ru", "en")
DEFAULT = "uz"
_ROOT = Path(__file__).with_name("locales")


@cache
def _bundle(lang: str) -> FluentBundle:
    bundle = FluentBundle([lang], use_isolating=False)
    source = (_ROOT / lang / "bot.ftl").read_text(encoding="utf-8")
    bundle.add_resource(FluentParser().parse(source))
    return bundle


def t(key: str, lang: str = DEFAULT, **args: str) -> str:
    """Text for key in lang; a missing key or unknown language falls back to the default."""
    code = lang if lang in LOCALES else DEFAULT
    msg = _bundle(code).get_message(key)
    if msg is None or msg.value is None:
        code = DEFAULT
        msg = _bundle(DEFAULT).get_message(key)
    if msg is None or msg.value is None:
        raise KeyError(key)
    text, errors = _bundle(code).format_pattern(msg.value, args)
    if errors:
        raise ValueError(f"{key}: {errors}")
    return str(text)
