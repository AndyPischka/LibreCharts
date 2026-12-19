# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Further UI languages in a real LibreOffice (M21, ADR 0031)."""

from helpers import prop

from librecharts.core.messages import ADDON_GROUPS, text

MENU = "/org.openoffice.Office.Addons/AddonUI/OfficeMenuBar/org.librecharts.menu/Submenu"
INSERT_COLUMN = "m03/Submenu/m03_02"
EXPORT_CSV = "m05/Submenu/m05_10"


def _title(ctx, node, locale):
    provider = ctx.ServiceManager.createInstanceWithContext(
        "com.sun.star.configuration.ConfigurationProvider", ctx
    )
    access = provider.createInstanceWithArguments(
        "com.sun.star.configuration.ConfigurationAccess",
        (prop("nodepath", f"{MENU}/{node}"), prop("Locale", locale)),
    )
    return access.Title


def test_the_installed_menu_speaks_every_shipped_language(ctx):
    for locale in ("fr", "es", "it"):
        assert _title(ctx, INSERT_COLUMN, locale) == text("addon_insert_column", locale), locale
        assert _title(ctx, EXPORT_CSV, locale) == text("menu_export_csv", locale), locale
        for group, key in ADDON_GROUPS.items():  # "m08_09" is an entry of the submenu "m08"
            assert _title(ctx, group.replace("_", "/Submenu/" + group[:3] + "_"), locale) == text(
                key, locale
            ), (group, locale)


def test_a_language_without_translation_shows_english(ctx):
    assert _title(ctx, INSERT_COLUMN, "pt-BR") == text("addon_insert_column", "en")
