# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""The add-on menu as LibreOffice reads it from the installed package (M36)."""

from helpers import prop

from librecharts.core.messages import ADDON_GROUPS, text
from librecharts.lo import ui

ADDONS = "/org.openoffice.Office.Addons/AddonUI/"
MENU = "OfficeMenuBar/org.librecharts.menu/Submenu"
TOOLBAR = "OfficeToolBar/org.librecharts.toolbar"


def _entries(ctx, path):
    provider = ctx.getValueByName("/singletons/com.sun.star.configuration.theDefaultProvider")
    return provider.createInstanceWithArguments(
        "com.sun.star.configuration.ConfigurationAccess", (prop("nodepath", ADDONS + path),)
    )


def test_the_menu_is_grouped_and_keeps_its_order(ctx):
    menu = _entries(ctx, MENU)
    locale = ui.ui_locale(ctx)
    names = list(menu.getElementNames())
    assert names == sorted(names)
    assert menu.getByName(names[0]).URL == "org.librecharts:EditData"
    groups = [name for name in names if name in ADDON_GROUPS]
    assert len(groups) == 8
    for name in groups:
        entry = menu.getByName(name)
        assert entry.Title == text(ADDON_GROUPS[name], locale), name
        assert entry.getByName("Submenu").getElementNames(), name


def test_the_gallery_is_the_only_way_to_pick_a_chart_kind(ctx):
    charts = _entries(ctx, MENU).getByName("m03").getByName("Submenu")
    urls = [charts.getByName(name).URL for name in charts.getElementNames()]
    assert urls == [
        "org.librecharts:InsertChart",
        "private:separator",
        "org.librecharts:InsertTemplate",
        "org.librecharts:InsertFromClipboard",
    ]


def test_submenus_can_hold_submenus(ctx):
    arrange = _entries(ctx, MENU).getByName("m08").getByName("Submenu")
    align = arrange.getByName("m08_10").getByName("Submenu")
    urls = [align.getByName(name).URL for name in align.getElementNames()]
    assert urls[0] == "org.librecharts:Arrange?op=align&edge=left"
    assert len(urls) == 6


def test_the_toolbar_offers_the_gallery_and_the_tools_for_a_chart(ctx):
    toolbar = _entries(ctx, TOOLBAR)
    urls = [toolbar.getByName(name).URL for name in toolbar.getElementNames()]
    assert urls[:3] == [
        "org.librecharts:InsertChart",
        "private:separator",
        "org.librecharts:EditData",
    ]
    assert len(urls) == 14
