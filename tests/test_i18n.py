"""Fluent translations: the three locales carry the same messages and the same variables."""

from pathlib import Path

import pytest
from fluent.syntax import FluentParser
from fluent.syntax import ast as fa

from tgwidgets.i18n import DEFAULT, LOCALES, t

LOCALE_DIR = Path(__file__).resolve().parents[1] / "src" / "tgwidgets" / "i18n" / "locales"


def _parse(lang: str) -> fa.Resource:
    source = (LOCALE_DIR / lang / "bot.ftl").read_text(encoding="utf-8")
    resource = FluentParser().parse(source)
    assert not [e for e in resource.body if isinstance(e, fa.Junk)], lang
    return resource


def _variables(pattern: fa.Pattern) -> set[str]:
    return {
        el.expression.id.name
        for el in pattern.elements
        if isinstance(el, fa.Placeable) and isinstance(el.expression, fa.VariableReference)
    }


def _shape(lang: str) -> dict[str, set[str]]:
    return {
        entry.id.name: _variables(entry.value)
        for entry in _parse(lang).body
        if isinstance(entry, fa.Message) and entry.value is not None
    }


def test_all_locales_have_the_same_keys_and_variables() -> None:
    base = _shape(DEFAULT)
    assert base, "no messages in the default locale"
    for lang in LOCALES:
        assert _shape(lang) == base, lang


def test_default_text_is_unchanged() -> None:
    assert t("suruv-thanks") == "Rahmat!"
    assert t("suruv-feed", feed="120") == "+120 🌿"
    assert t("suruv-born", numbers="#1, #2") == "🍼 qo'zi #1, #2 tug'ildi!"


def test_unknown_language_falls_back_to_default() -> None:
    assert t("suruv-thanks", lang="xx") == t("suruv-thanks", DEFAULT)


def test_other_language_is_used_when_asked() -> None:
    assert t("suruv-thanks", lang="en") == "Thanks!"
    assert t("suruv-thanks", lang="ru") == "Спасибо!"


def test_missing_key_is_an_error() -> None:
    with pytest.raises(KeyError):
        t("no-such-key")
