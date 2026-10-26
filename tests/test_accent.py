import pytest

from muezza.presentation.account_manager.ui.theme.accent import (
    ACCENT_PRESETS,
    DEFAULT_ACCENT,
    accent_shades,
    normalize_accent,
    render_qss,
)


def test_default_accent_is_the_hand_tuned_muezza_violet():
    s = accent_shades(DEFAULT_ACCENT)
    assert DEFAULT_ACCENT == "#8b5cf6"
    assert s.base == "#8b5cf6"
    assert s.bright == "#a78bfa"
    assert s.bright_hover == "#c4b5fd"
    assert s.sel_border == "#8b5cf6"
    assert s.on_accent == "#ffffff"
    assert s.deep and s.soft.startswith("rgba(")


def test_presets_start_with_the_default():
    assert ACCENT_PRESETS[0][1] == DEFAULT_ACCENT
    assert len({hx for _, hx in ACCENT_PRESETS}) == len(ACCENT_PRESETS)


@pytest.mark.parametrize("_name,hx", ACCENT_PRESETS)
def test_every_preset_derives_valid_shades(_name, hx):
    s = accent_shades(hx)
    for name, value in vars(s).items():
        if name == "soft":
            assert value.startswith("rgba(") and value.endswith(")")
        else:
            assert value.startswith("#") and len(value) == 7, name


def test_derived_shades_order_by_lightness():
    s = accent_shades("#1f5fa8")

    def lum(hx):
        r, g, b = (int(hx[i : i + 2], 16) for i in (1, 3, 5))
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    assert lum(s.pressed) < lum(s.base) < lum(s.hover)
    assert lum(s.disabled_bg) < lum(s.base)
    assert lum(s.bright) > lum(s.base)


def test_text_on_accent_flips_dark_for_light_colors():
    assert accent_shades("#1f5fa8").on_accent == "#ffffff"
    assert accent_shades("#f5e6a0").on_accent != "#ffffff"


def test_achromatic_accent_does_not_crash():
    s = accent_shades("#808080")
    assert s.base == "#808080"


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("#1F5FA8", "#1f5fa8"),
        ("1f5fa8", "#1f5fa8"),
        ("#f80", "#ff8800"),
        ("  #1f5fa8 ", "#1f5fa8"),
        ("nope", DEFAULT_ACCENT),
        ("", DEFAULT_ACCENT),
        (None, DEFAULT_ACCENT),
        (123, DEFAULT_ACCENT),
    ],
)
def test_normalize_accent(raw, expected):
    assert normalize_accent(raw) == expected


def test_render_qss_substitutes_tokens():
    template = "QPushButton { background: @accent; color: @on-accent; }\nQ:hover { background: @accent-hover; }"
    out = render_qss(template, accent_shades(DEFAULT_ACCENT))
    assert out == "QPushButton { background: #8b5cf6; color: #ffffff; }\nQ:hover { background: #9a70f8; }"


def test_render_qss_rejects_unknown_tokens():
    with pytest.raises(KeyError):
        render_qss("x { color: @accent-bogus; }", accent_shades(DEFAULT_ACCENT))


def test_shipped_qss_has_no_hardcoded_accent_left():
    from muezza.presentation.account_manager.ui.theme.styles import QSS_TEMPLATE

    for old in ("#880808", "#a00a0a", "#660606", "#3a1616", "#6a3030", "#aa1010", "#8b5cf6"):
        assert old not in QSS_TEMPLATE.lower()
    assert "@accent" in QSS_TEMPLATE


@pytest.mark.parametrize("_name,hx", ACCENT_PRESETS)
def test_shipped_qss_renders_completely_for_every_preset(_name, hx):
    from muezza.presentation.account_manager.ui.theme.styles import QSS_TEMPLATE

    out = render_qss(QSS_TEMPLATE, accent_shades(hx))  # KeyError on any unknown token
    assert "@" not in out and "{{qss_dir}}" not in out


def test_shipped_qss_icons_exist():
    import re
    from pathlib import Path

    from muezza.presentation.account_manager.ui.theme.styles import QSS_TEMPLATE

    urls = re.findall(r"url\(([^)]+)\)", QSS_TEMPLATE)
    assert urls and all(Path(u).exists() for u in urls)


def test_warestore_red_becomes_violet_once():
    from muezza.presentation.account_manager.ui.theme.accent import migrate_accent

    settings = {"accent_color": "#880808"}
    assert migrate_accent(settings) is True and settings["accent_color"] == DEFAULT_ACCENT
    settings["accent_color"] = "#880808"  # picked again on purpose later
    assert migrate_accent(settings) is False and settings["accent_color"] == "#880808"


def test_a_chosen_accent_survives_the_migration():
    from muezza.presentation.account_manager.ui.theme.accent import migrate_accent

    settings = {"accent_color": "#14a8a0"}
    migrate_accent(settings)
    assert settings["accent_color"] == "#14a8a0"
