# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Shared by the tests of linked text: workbooks, text shapes and the link command."""

import tempfile
import time
from pathlib import Path
from urllib.parse import quote

import uno
from helpers import close, desktop, dispatch, first_page, prop, url_of

from librecharts.lo import textlinks

FILTERS = {"ods": "calc8", "xlsx": "Calc MS Excel 2007 XML"}


def folder():
    return Path(tempfile.mkdtemp(prefix="librecharts_text_"))


def workbook(ctx, path):
    """Sheet "Data": B2 = 12.3 shown with one decimal and a unit, B3 empty, B4 a division by zero,
    C2 plain text; the name ``Revenue`` is B2. A1:B3 also serves as chart data."""
    calc = desktop(ctx).loadComponentFromURL(
        "private:factory/scalc", "_blank", 0, (prop("Hidden", True),)
    )
    try:
        sheet = calc.getSheets().getByIndex(0)
        sheet.setName("Data")
        cell = sheet.getCellRangeByName("B2")
        cell.setValue(12.3)
        locale = uno.createUnoStruct("com.sun.star.lang.Locale", "en", "US", "")
        formats = calc.getNumberFormats()
        cell.NumberFormat = formats.addNew('0.0" Mio. EUR"', locale)
        sheet.getCellRangeByName("B1").setString("2026")
        sheet.getCellRangeByName("A2").setString("Revenue")
        sheet.getCellRangeByName("B4").setFormula("=1/0")
        sheet.getCellRangeByName("C2").setString("Plan reached")
        origin = uno.createUnoStruct("com.sun.star.table.CellAddress", 0, 0, 0)
        calc.NamedRanges.addNewByName("Revenue", "$Data.$B$2", origin, 0)
        calc.storeToURL(url_of(path), (prop("FilterName", FILTERS[path.suffix[1:]]),))
    finally:
        close(ctx, calc)
    return path


def change(ctx, path, cell, value):
    """Set ``cell`` of the workbook to the number ``value`` and save it."""
    time.sleep(1.1)  # a new modification time even on file systems that keep whole seconds
    calc = desktop(ctx).loadComponentFromURL(url_of(path), "_blank", 0, (prop("Hidden", True),))
    try:
        calc.getSheets().getByIndex(0).getCellRangeByName(cell).setValue(value)
        calc.store()
    finally:
        close(ctx, calc)


def text_box(doc, text, y=8000, page=None):
    shape = doc.createInstance("com.sun.star.drawing.TextShape")
    shape.Position = uno.createUnoStruct("com.sun.star.awt.Point", 1000, y)
    shape.Size = uno.createUnoStruct("com.sun.star.awt.Size", 9000, 2000)
    (page or first_page(doc)).add(shape)
    shape.setString(text)
    return shape


def link(ctx, doc, shape, path, reference="B2", sheet="Data"):
    doc.getCurrentController().select(shape)
    command = f"org.librecharts:LinkText?url={quote(str(path), safe='')}"
    if sheet:
        command += f"&sheet={sheet}"
    dispatch(ctx, doc, f"{command}&range={quote(reference, safe='')}")


def links_of(doc):
    """(slide, text, cell) of every linked text, without changing ``doc``."""
    return [
        (target.slide, target.shape.String, target.link.range)
        for target in textlinks.find(doc, claim=False)
    ]


def undo_depth(doc):
    return len(doc.getUndoManager().getAllUndoActionTitles())
