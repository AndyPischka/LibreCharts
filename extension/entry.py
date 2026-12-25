# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""LibreOffice entry point: a protocol handler behind the "LibreCharts" menu.

Runs inside LibreOffice's bundled Python. Keep it thin: logic belongs in librecharts.core.
"""

import os
import sys
import traceback

# Make the bundled librecharts package importable from inside the .oxt.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import unohelper
from com.sun.star.frame import XDispatch, XDispatchProvider
from com.sun.star.lang import XInitialization, XServiceInfo
from com.sun.star.task import XJob
from com.sun.star.ui import XUIElementFactory

from librecharts.lo import (
    agenda,
    commands,
    contextmenu,
    doubleclick,
    links,
    resize,
    sidebar,
    simulation,
)

IMPLEMENTATION_NAME = "org.librecharts.ProtocolHandler"
SERVICE_NAME = "com.sun.star.frame.ProtocolHandler"
PROTOCOL = "org.librecharts:"
JOB_IMPLEMENTATION_NAME = "org.librecharts.DocumentJob"
JOB_SERVICE_NAME = "com.sun.star.task.Job"
PANEL_IMPLEMENTATION_NAME = "org.librecharts.PanelFactory"
PANEL_SERVICE_NAME = "org.librecharts.PanelFactory"
PRESENTATION_SERVICE = "com.sun.star.presentation.PresentationDocument"


class ProtocolHandler(unohelper.Base, XInitialization, XDispatchProvider, XDispatch, XServiceInfo):
    def __init__(self, ctx):
        self.ctx = ctx
        self.frame = None

    # XInitialization
    def initialize(self, args):
        if args:
            self.frame = args[0]

    # XDispatchProvider
    def queryDispatch(self, url, target_frame_name, search_flags):
        return self if url.Protocol == PROTOCOL else None

    def queryDispatches(self, requests):
        return [self.queryDispatch(r.FeatureURL, r.FrameName, r.SearchFlags) for r in requests]

    # XDispatch
    def dispatch(self, url, arguments):
        if self.frame is None:
            return
        try:
            # also covers documents opened hidden, which the document job does not see; link
            # commands also come from the info bar of a data sheet, a Calc frame
            if _is_presentation(self.frame):
                doubleclick.attach(self.ctx, self.frame)
                contextmenu.attach(self.ctx, self.frame)
            if url.Path.startswith("InsertChart"):
                commands.insert_from_gallery(self.ctx, self.frame, _query(url))
            elif url.Path == "InsertColumnChart":
                commands.insert_chart(self.ctx, self.frame, "column")
            elif url.Path == "InsertBarChart":
                commands.insert_chart(self.ctx, self.frame, "bar")
            elif url.Path == "InsertLineChart":
                commands.insert_chart(self.ctx, self.frame, "line")
            elif url.Path == "InsertAreaChart":
                commands.insert_chart(self.ctx, self.frame, "area")
            elif url.Path == "InsertWaterfallChart":
                commands.insert_chart(self.ctx, self.frame, "waterfall")
            elif url.Path == "InsertMekkoChart":
                commands.insert_chart(self.ctx, self.frame, "mekko")
            elif url.Path == "InsertPieChart":
                commands.insert_chart(self.ctx, self.frame, "pie")
            elif url.Path == "InsertScatterChart":
                commands.insert_chart(self.ctx, self.frame, "scatter")
            elif url.Path == "InsertButterflyChart":
                commands.insert_chart(self.ctx, self.frame, "butterfly")
            elif url.Path == "InsertGanttChart":
                commands.insert_chart(self.ctx, self.frame, "gantt")
            elif url.Path == "InsertDumbbellChart":
                commands.insert_chart(self.ctx, self.frame, "dumbbell")
            elif url.Path == "InsertBulletChart":
                commands.insert_chart(self.ctx, self.frame, "bullet")
            elif url.Path == "InsertFunnelChart":
                commands.insert_chart(self.ctx, self.frame, "funnel")
            elif url.Path == "InsertBoxplotChart":
                commands.insert_chart(self.ctx, self.frame, "boxplot")
            elif url.Path == "InsertTableChart":
                commands.insert_chart(self.ctx, self.frame, "table")
            elif url.Path == "InsertMatrixChart":
                commands.insert_chart(self.ctx, self.frame, "matrix")
            elif url.Path == "InsertSankeyChart":
                commands.insert_chart(self.ctx, self.frame, "sankey")
            elif url.Path.startswith("ImportGanttCsv"):
                commands.import_gantt_csv(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("ImportGanttProject"):
                commands.import_gantt_project(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("InsertIcon"):
                commands.insert_icon(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("InsertGraphic"):
                commands.insert_graphic(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("ChangeGraphic"):
                commands.change_graphic(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("InsertElement"):
                commands.insert_element(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("SetElement"):
                commands.set_element(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("Arrange"):
                commands.arrange(self.ctx, self.frame, _query(url))
            elif url.Path == "InsertAgenda":
                commands.insert_agenda(self.ctx, self.frame)
            elif url.Path.startswith("StartChapter"):
                commands.start_chapter(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("EditAgenda"):
                commands.edit_agenda(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("ShowChapter"):
                commands.show_chapter(self.ctx, self.frame, _query(url))
            elif url.Path == "UpdateAgenda":
                commands.update_agenda(self.ctx, self.frame)
            elif url.Path.startswith("OpenDataOnInsert"):
                commands.open_data_on_insert(self.ctx, self.frame, _query(url))
            elif url.Path == "EditData":
                commands.edit_data(self.ctx, self.frame)
            elif url.Path.startswith("LinkShared"):
                commands.share_link(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("LinkText"):
                commands.link_text(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("LinkData"):
                commands.link_data(self.ctx, self.frame, _query(url))
            elif url.Path == "UpdateLink":
                commands.update_link(self.ctx, self.frame)
            elif url.Path == "UpdateAllLinks":
                commands.update_all_links(self.ctx, self.frame)
            elif url.Path.startswith("BuildDeck"):
                commands.build_deck(self.ctx, self.frame, _query(url))
            elif url.Path == "OpenSource":
                commands.open_source(self.ctx, self.frame)
            elif url.Path == "RemoveLink":
                commands.remove_link(self.ctx, self.frame)
            elif url.Path.startswith("AddAnnotation"):
                commands.add_annotation(self.ctx, self.frame, _query(url))
            elif url.Path in ("AxisBreak", "EditAxisBreak"):
                commands.axis_break(self.ctx, self.frame)
            elif url.Path.startswith("PickAnnotation"):
                commands.pick_annotation(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("ChangeChart"):
                commands.change_chart(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("ChangeFocus"):
                commands.change_focus(self.ctx, self.frame, _query(url))
            elif url.Path == "ClearFocus":
                commands.change_chart(self.ctx, self.frame, "focus=none")
            elif url.Path.startswith("SetLabelText"):
                commands.set_label(self.ctx, self.frame, _query(url), "SetLabelText")
            elif url.Path.startswith("SetLabel"):
                commands.set_label(self.ctx, self.frame, _query(url))
            elif url.Path == "ResetLabels":  # before its prefix "ResetLabel"
                commands.reset_labels(self.ctx, self.frame)
            elif url.Path.startswith("ResetLabel"):
                commands.set_label(self.ctx, self.frame, _query(url), "ResetLabel")
            elif url.Path.startswith("EditLabel"):
                commands.edit_label(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("LegendTitle"):
                commands.legend_title(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("SetSource"):
                commands.set_source(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("AddNote"):
                commands.add_note(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("RemoveNote"):
                commands.remove_note(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("EditNote"):
                commands.edit_note(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("MoveNote"):
                commands.move_note(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("ChangeFormat"):
                commands.change_format(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("CombineOther"):
                commands.combine_other(self.ctx, self.frame, _query(url))
            elif url.Path == "MoveDates":
                commands.move_dates(self.ctx, self.frame)
            elif url.Path == "MoveLabels":
                commands.move_labels(self.ctx, self.frame)
            elif url.Path == "NumberFormat":
                commands.number_format(self.ctx, self.frame)
            elif url.Path == "AltTextAll":
                commands.alt_text_all(self.ctx, self.frame)
            elif url.Path == "Theme":
                commands.theme_editor(self.ctx, self.frame)
            elif url.Path.startswith("TableOptions"):
                commands.table_options(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("MatrixOptions"):
                commands.matrix_options(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("Axes"):
                commands.axes(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("SecondaryAxis"):
                commands.secondary_axis(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("AddTrendline"):
                commands.add_trendline(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("EditTrendline"):
                commands.edit_trendline(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("RemoveTrendline"):
                commands.remove_trendline(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("AddRegion"):
                commands.add_region(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("EditRegion"):
                commands.edit_region(self.ctx, self.frame, _query(url))
            elif url.Path == "RemoveRegions":  # before its prefix "RemoveRegion"
                commands.remove_region(self.ctx, self.frame, "", "RemoveRegions")
            elif url.Path.startswith("RemoveRegion"):
                commands.remove_region(self.ctx, self.frame, _query(url))
            elif url.Path == "SameScale":
                commands.same_scale(self.ctx, self.frame)
            elif url.Path == "RemoveSameScale":
                commands.remove_same_scale(self.ctx, self.frame)
            elif url.Path == "CopyChartFormat":
                commands.copy_chart_format(self.ctx, self.frame)
            elif url.Path == "ApplyChartFormat":
                commands.apply_chart_format(self.ctx, self.frame)
            elif url.Path.startswith("SetScheme"):
                commands.set_scheme(self.ctx, self.frame, _query(url))
            elif url.Path == "LoadScheme":
                commands.load_scheme(self.ctx, self.frame)
            elif url.Path == "SaveScheme":
                commands.save_scheme(self.ctx, self.frame)
            elif url.Path.startswith("SimulateColorblind"):
                commands.simulate_colorblind(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("AuditDeck"):
                commands.audit_deck(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("BatchFormat"):
                commands.batch_format(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("BatchImport"):
                commands.batch_import(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("ExportDeckSpec"):
                commands.export_deck_spec(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("ImportData"):
                commands.import_data(self.ctx, self.frame, _query(url))
            elif url.Path == "OpenSample":
                commands.open_sample(self.ctx, self.frame)
            elif url.Path.startswith("InsertFromClipboard"):
                commands.insert_from_clipboard(self.ctx, self.frame)
            elif url.Path.startswith("SaveTemplate"):
                commands.save_template(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("InsertTemplate"):
                commands.insert_template(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("ExportCsv"):
                commands.export_csv(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("CheckDesign"):
                commands.check_design(self.ctx, self.frame, _query(url))
            elif url.Path == "ValueLine":
                commands.value_line(self.ctx, self.frame)
            elif url.Path == "TodayLine":
                commands.today_line(self.ctx, self.frame)
            elif url.Path.startswith("WorkingDays"):
                commands.working_days(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("EditValueLine"):
                commands.edit_value_line(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("EditBracketText"):
                commands.edit_bracket_text(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("ChangeAnnotation"):
                commands.change_annotation(self.ctx, self.frame, _query(url))
            elif url.Path.startswith("RemoveAnnotations"):
                commands.remove_annotations(self.ctx, self.frame)
            elif url.Path.startswith("RemoveAnnotation"):
                commands.remove_annotation(self.ctx, self.frame, _query(url))
        except Exception:
            # An exception escaping a Python dispatch can take LibreOffice down with it.
            traceback.print_exc()

    def addStatusListener(self, control, url):
        pass

    def removeStatusListener(self, control, url):
        pass

    # XServiceInfo
    def getImplementationName(self):
        return IMPLEMENTATION_NAME

    def supportsService(self, name):
        return name == SERVICE_NAME

    def getSupportedServiceNames(self):
        return (SERVICE_NAME,)


def _query(url):
    """The ``a=1&b=2`` part of ``org.librecharts:Command?a=1&b=2``."""
    return url.Complete.partition("?")[2]


def _is_presentation(frame):
    controller = frame.getController()
    return controller is not None and controller.getModel().supportsService(PRESENTATION_SERVICE)


class DocumentJob(unohelper.Base, XJob, XServiceInfo):
    """Runs for every opened document (Jobs.xcu): resize watcher, double-click handler, context
    menu, and info bars if the sources of links changed (never an update by itself) or a
    colour-blindness simulation is on.

    LibreOffice runs document-event jobs for visible documents only; hidden ones are not watched.
    """

    def __init__(self, ctx):
        self.ctx = ctx

    def execute(self, args):
        try:
            environment = next((a.Value for a in args if a.Name == "Environment"), ())
            model = next((a.Value for a in environment if a.Name == "Model"), None)
            if model is not None and model.supportsService(PRESENTATION_SERVICE):
                resize.watch(model)
                frame = model.getCurrentController().getFrame()
                doubleclick.attach(self.ctx, frame)
                contextmenu.attach(self.ctx, frame)
                links.offer_update(self.ctx, model)
                if agenda.stored(model):
                    agenda.watch(model)
                simulation.remind(self.ctx, model)
                if links.has_auto(model):
                    from librecharts import api
                    from librecharts.lo import ui

                    api.update_links(self.ctx, model, None, ui.ui_locale(self.ctx))
        except Exception:
            traceback.print_exc()
        return None

    def getImplementationName(self):
        return JOB_IMPLEMENTATION_NAME

    def supportsService(self, name):
        return name == JOB_SERVICE_NAME

    def getSupportedServiceNames(self):
        return (JOB_SERVICE_NAME,)


class PanelFactory(unohelper.Base, XUIElementFactory, XServiceInfo):
    """Creates the LibreCharts sidebar panel (registered in Factories.xcu and Sidebar.xcu)."""

    def __init__(self, ctx):
        self.ctx = ctx

    def createUIElement(self, resource_url, args):
        try:
            return sidebar.create(self.ctx, resource_url, args)
        except Exception:
            traceback.print_exc()
            raise

    def getImplementationName(self):
        return PANEL_IMPLEMENTATION_NAME

    def supportsService(self, name):
        return name == PANEL_SERVICE_NAME

    def getSupportedServiceNames(self):
        return (PANEL_SERVICE_NAME,)


g_ImplementationHelper = unohelper.ImplementationHelper()
g_ImplementationHelper.addImplementation(ProtocolHandler, IMPLEMENTATION_NAME, (SERVICE_NAME,))
g_ImplementationHelper.addImplementation(DocumentJob, JOB_IMPLEMENTATION_NAME, (JOB_SERVICE_NAME,))
g_ImplementationHelper.addImplementation(
    PanelFactory, PANEL_IMPLEMENTATION_NAME, (PANEL_SERVICE_NAME,)
)
