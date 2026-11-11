# -*- coding: utf-8 -*-
"""CustomTools palette: an always-available dockable panel (like the Project
Browser) that hosts your CustomTools buttons, Find Text and Selection History.

Target: Revit 2025, pyRevit 6.x, IronPython 2.7.

How it works
- startup.py calls start() on every pyRevit load.
  * The first time per Revit session it starts Selection History recording
    and registers the dockable palette.
  * Every time, it hides the ribbon panels listed in HIDE_RIBBON_PANELS
    (kept empty: see the note there).
- Your existing tools keep living in their own pushbutton folders (Align.panel,
  Selection.panel). The palette runs them with PostCommand exactly as if you'd
  clicked them, which only works while their ribbon panel is visible.
- Anything the palette does in the model goes through an ExternalEvent,
  because a dockable panel is modeless.
- Layout and styles live in customtools_palette.xaml. Colours there are
  DynamicResources; apply_theme() swaps them for the LIGHT or DARK set below.
- Palette choices (theme, open/closed sections, Find options, history
  reorder) are saved in the pyRevit config, section [CustomToolsPalette].

Edits to this file need a Revit restart, not just pyRevit Reload.
"""
import io
import re
import os.path as op
import datetime
import tempfile
import time
from collections import Counter

import clr
clr.AddReference("PresentationFramework")
clr.AddReference("PresentationCore")
clr.AddReference("WindowsBase")


try:
    clr.AddReference("System.Private.Uri")   # .NET 8 (Revit 2025+)
except Exception:
    clr.AddReference("System")               # .NET Framework (Revit 2024 and older)
from System import Uri, UriKind              # keep whatever names line 36 already imported




from System import AppDomain, EventHandler, TimeSpan
from System.Collections.Generic import List
from System.Windows import (Thickness, FontWeights, VerticalAlignment,
                            HorizontalAlignment, TextWrapping, TextTrimming,
                            TextAlignment, Visibility, GridLength, GridUnitType)
from System.Windows.Controls import (Border, StackPanel, TextBlock, Button,
                                     Grid, ColumnDefinition, WrapPanel,
                                     Orientation, Image, Control)
from System.Windows.Documents import Run, TextElement
from System.Windows.Input import Key
from System.Windows.Media import (SolidColorBrush, Color, RenderOptions,
                                  BitmapScalingMode)
from System.Windows.Media.Imaging import BitmapImage, BitmapCacheOption
from System.Windows.Controls.Primitives import ToggleButton
from System.Windows.Threading import DispatcherTimer

from Autodesk.Revit.DB import (ElementId, FilteredElementCollector, TextNote,
                               IndependentTag, BuiltInCategory, ViewSheet,
                               ElementIdSetFilter)
from Autodesk.Revit.UI import (IExternalEventHandler, ExternalEvent,
                               RevitCommandId)
from Autodesk.Revit.UI.Events import IdlingEventArgs

from pyrevit import HOST_APP, forms, script


# =============================================================================
# SETTINGS: edit these to match your extension
# =============================================================================
RIBBON_TAB = "CustomTools"

# Tool sections at the top of the palette, top to bottom.
#   (section title, [ (tile label, panel folder name, pushbutton folder name), ... ])
# Folder names are without the .panel / .pushbutton suffix. The tile shows the
# button's icon.png / icon.dark.png and uses its bundle.yaml tooltip.
TOOLS = [
    ("Align", [
        ("Batch Align", "Align", "Batch Align"),
        ("Align + Orient", "Align", "Batch Align Orient"),
        ("Check Refs", "Align", "Check Refs"),
    ]),
    ("Selection", [
        ("Advanced Filter", "Selection", "FilterByType"),
    ]),
    ("Measure", [
        ("Rectangle", "Measure", "Measure Rectangle"),
        ("Polyline", "Measure", "Measure Polyline"),
    ]),
]

# Section header icons (Segoe MDL2 / Fluent icon codes). Unlisted -> SECTION_ICON_DEFAULT.
SECTION_ICONS = {"Align": u"\uE8E4", "Selection": u"\uE8B3", "Measure": u"\uED5E"}
SECTION_ICON_DEFAULT = u""

# Ribbon panels to hide (their buttons still work from the palette).
# Set to [] to keep the full ribbon visible as a backup.
# Keep this empty: Revit refuses PostCommand ("cannot be invoked in this
# context") for buttons in a hidden panel, so the palette tiles stop working.
HIDE_RIBBON_PANELS = []
# Theme: "auto" follows Revit's light/dark UI theme. The header button cycles
# auto -> light -> dark and the choice is remembered.
DEFAULT_THEME = "auto"

# Selection History
MAX_ENTRIES = 5          # how many selections to keep
MIN_ELEMENTS = 2         # skip empty and single-element selections
MERGE_MAX_DIFF = 2       # a Ctrl/Shift-click edit of up to this many elements
                         # updates the entry you had selected instead of adding one
SUMMARY_TOP = 3          # categories listed per entry before "+N more"
SUMMARY_MAX = 5000       # bigger selections skip the per-category summary
SLOW_LOG_SEC = 0.2       # log selection handling slower than this
DEFAULT_MOVE_TO_TOP = False   # reselecting an entry moves it to the top (toggle in palette)

# Find Text
FIND_DELAY_MS = 400      # search this long after you stop typing
FIND_MIN_CHARS = 2       # live search starts at this many characters (Enter always searches)
FIND_MAX_RESULTS = 200   # results listed (the count still shows all matches)
ZOOM_FACTOR = 2.5        # zoom window = text size x this ...
ZOOM_MIN_PAPER_MM = 35   # ... but at least this many paper-mm each side of the text

PANEL_ID = "3e8b6d2c-51f4-4c7a-9a0e-6b1d2f8c7e45"
# =============================================================================

LIGHT = {
    "BgBrush": "#F3F5F8", "HeaderBgBrush": "#FFFFFF", "SurfaceBrush": "#FFFFFF",
    "SurfaceHoverBrush": "#EEF3FA", "LineBrush": "#DDE2E9", "LineStrongBrush": "#C3CAD4",
    "TextBrush": "#252A31", "MutedBrush": "#737C88", "HeaderBrush": "#4B5562",
    "AccentBrush": "#2F6FDE", "AccentHoverBrush": "#255FC4", "AccentFgBrush": "#FFFFFF",
    "AccentSoftBrush": "#E8F0FD", "InputBgBrush": "#FFFFFF", "ButtonBgBrush": "#FFFFFF",
    "ButtonHoverBrush": "#EEF3FA", "ButtonPressedBrush": "#DCE6F5", "MatchBrush": "#FFE08A",
    "ScrollThumbBrush": "#C5CCD6", "WarnBrush": "#B7791F",
}
DARK = {
    "BgBrush": "#23272E", "HeaderBgBrush": "#2A2F37", "SurfaceBrush": "#2C323B",
    "SurfaceHoverBrush": "#353C47", "LineBrush": "#3A414C", "LineStrongBrush": "#4A5260",
    "TextBrush": "#E4E8EE", "MutedBrush": "#9AA3AF", "HeaderBrush": "#B9C1CC",
    "AccentBrush": "#4D8EF7", "AccentHoverBrush": "#6AA0F8", "AccentFgBrush": "#FFFFFF",
    "AccentSoftBrush": "#2A3A55", "InputBgBrush": "#1C2026", "ButtonBgBrush": "#323843",
    "ButtonHoverBrush": "#3C4350", "ButtonPressedBrush": "#485060", "MatchBrush": "#7A6418",
    "ScrollThumbBrush": "#4A525E", "WarnBrush": "#E0A84A",
}
THEME_MODES = ["auto", "light", "dark"]
THEME_GLYPH = {"auto": u"", "light": u"", "dark": u""}
THEME_TIP = {"auto": "Theme: Auto (follows Revit). Click for Light.",
             "light": "Theme: Light. Click for Dark.",
             "dark": "Theme: Dark. Click for Auto."}

GLYPH_ZOOM = u""
MM = 1.0 / 304.8

_STARTED_FLAG = "CustomTools.Palette.Started"
_INIT_ERROR = "CustomTools.Palette.InitError"
EXT_DIR = op.dirname(op.dirname(op.abspath(__file__)))
TAB_DIR = op.join(EXT_DIR, RIBBON_TAB + ".tab")
logger = script.get_logger()


# --- Small helpers -----------------------------------------------------------
def _eid_int(eid):
    try:
        return eid.Value
    except Exception:
        return eid.IntegerValue


def _doc_valid(doc):
    try:
        return doc is not None and doc.IsValidObject
    except Exception:
        return False


def _same_doc(a, b):
    try:
        return _doc_valid(a) and _doc_valid(b) and a.Equals(b)
    except Exception:
        return False


def _hex_brush(value):
    v = value.lstrip("#")
    b = SolidColorBrush(Color.FromRgb(int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16)))
    b.Freeze()
    return b


def _revit_is_dark():
    try:
        from Autodesk.Revit.UI import UIThemeManager, UITheme
        return UIThemeManager.CurrentTheme == UITheme.Dark
    except Exception:
        return False


def _count_categories(doc, ids):
    """(Counter of category names, number of ids that no longer exist)."""
    counts = Counter()
    missing = 0
    for eid in ids:
        el = doc.GetElement(eid)
        if el is None:
            missing += 1
            continue
        cat = el.Category
        counts[cat.Name if cat is not None else "Other"] += 1
    return counts, missing


def _log_slow(text):
    """Append to the same log the Advanced Filter writes, for diagnosis."""
    try:
        path = op.join(tempfile.gettempdir(), "advfilter_timing.log")
        with io.open(path, "a", encoding="utf-8") as f:
            f.write(u"{} {}\n".format(time.strftime("%H:%M:%S"), text))
    except Exception:
        pass


def _summary_parts(counts):
    parts = [u"{} {}".format(n, name) for name, n in counts.most_common(SUMMARY_TOP)]
    rest = len(counts) - SUMMARY_TOP
    if rest > 0:
        parts.append(u"+{} more".format(rest))
    return parts


def _norm(text):
    """Collapse line breaks/tabs/repeated spaces so searches match across lines."""
    return u" ".join((text or u"").split())


# --- Saved palette choices ---------------------------------------------------
class _Prefs(object):
    """Small wrapper over the pyRevit config section [CustomToolsPalette]."""

    def __init__(self):
        self._cfg = None
        try:
            self._cfg = script.get_config("CustomToolsPalette")
        except Exception as ex:
            logger.debug("CustomTools palette: no config ({})".format(ex))

    def get(self, name, default):
        if self._cfg is None:
            return default
        try:
            value = self._cfg.get_option(name, default)
        except Exception:
            return default
        if value is None:
            return default
        if isinstance(default, bool):
            if isinstance(value, bool):
                return value
            return str(value).strip().strip("'\"").lower() in ("true", "1", "yes")
        return str(value).strip().strip("'\"")

    def set(self, name, value):
        if self._cfg is None:
            return
        try:
            setattr(self._cfg, name, value)
            script.save_config()
        except Exception as ex:
            logger.debug("CustomTools palette: couldn't save {} ({})".format(name, ex))


_PREFS = None


def prefs():
    global _PREFS
    if _PREFS is None:
        _PREFS = _Prefs()
    return _PREFS


# --- Tool tiles: icons and tooltips from the pushbutton folders --------------
_ICON_CACHE = {}


def _load_icon(folder, dark):
    names = ["icon.dark.png", "icon.png"] if dark else ["icon.png", "icon.dark.png"]
    for name in names:
        path = op.join(folder, name)
        if path in _ICON_CACHE:
            return _ICON_CACHE[path]
        if not op.exists(path):
            continue
        try:
            bmp = BitmapImage()
            bmp.BeginInit()
            bmp.UriSource = Uri(path)
            bmp.CacheOption = BitmapCacheOption.OnLoad
            bmp.DecodePixelWidth = 64
            bmp.EndInit()
            bmp.Freeze()
            _ICON_CACHE[path] = bmp
            return bmp
        except Exception as ex:
            logger.debug("CustomTools palette: icon {} ({})".format(path, ex))
    return None


def _read_text(path):
    with io.open(path, "r", encoding="utf-8") as f:
        return f.read()


def _fold(lines):
    """YAML-style folding: lines join with spaces, blank lines start a paragraph."""
    paras, cur = [], []
    for line in lines:
        line = line.strip()
        if line:
            cur.append(line)
        elif cur:
            paras.append(u" ".join(cur))
            cur = []
    if cur:
        paras.append(u" ".join(cur))
    return u"\n\n".join(paras)


def _read_tooltip(folder):
    """Tooltip from bundle.yaml, else the script.py docstring."""
    try:
        path = op.join(folder, "bundle.yaml")
        if op.exists(path):
            inside, block = False, []
            for line in _read_text(path).splitlines():
                if not inside:
                    m = re.match(r"^tooltip:\s*(.*)$", line)
                    if m:
                        rest = m.group(1).strip()
                        if rest and rest[0] not in ">|":
                            return rest.strip("'\"")
                        inside = True
                elif line.strip() and not line[0].isspace():
                    break
                else:
                    block.append(line)
            if block:
                return _fold(block)
        path = op.join(folder, "script.py")
        if op.exists(path):
            m = re.search(r'^(?:\s*#[^\n]*\n)*\s*[uUrR]?("""|\'\'\')(.*?)\1',
                          _read_text(path), re.S)
            if m:
                return _fold(m.group(2).splitlines())
    except Exception as ex:
        logger.debug("CustomTools palette: tooltip for {} ({})".format(folder, ex))
    return None


# --- Running things in Revit API context -------------------------------------
class _ActionHandler(IExternalEventHandler):
    """Runs queued callable(uiapp) actions inside Revit API context."""

    def __init__(self):
        self.queue = []
        self.event = None

    def Execute(self, uiapp):
        actions, self.queue = self.queue, []
        for action in actions:
            try:
                action(uiapp)
            except Exception as ex:
                logger.error("CustomTools palette: {}".format(ex))
        # Actions queued while running (e.g. zoom after opening a view) run
        # on the next idle.
        if self.queue and self.event is not None:
            self.event.Raise()

    def GetName(self):
        return "CustomTools Palette"


def _lookup_tool_command(panel, button):
    # pyRevit buttons get Revit command IDs in this form.
    cid = "CustomCtrl_%CustomCtrl_%{}%{}%{}".format(RIBBON_TAB, panel, button)
    try:
        return RevitCommandId.LookupCommandId(cid), cid
    except Exception:
        return None, cid


def _run_tool(uiapp, label, panel, button):
    cmd, cid = _lookup_tool_command(panel, button)
    if cmd is None:
        forms.alert("Couldn't find the '{}' button.\n\n"
                    "Looked for command ID:\n{}\n\n"
                    "Check the TOOLS names at the top of customtools_palette.py "
                    "match your .panel and .pushbutton folder names."
                    .format(label, cid))
        return
    if not uiapp.CanPostCommand(cmd):
        forms.alert("'{}' can't run right now. Finish or cancel the current "
                    "command and try again.".format(label))
        return
    uiapp.PostCommand(cmd)


def _restore_selection(uiapp, entry, zoom=False):
    if not _doc_valid(entry.doc):
        forms.alert("The model for this selection has been closed.")
        return
    uidoc = uiapp.ActiveUIDocument
    if uidoc is None or not uidoc.Document.Equals(entry.doc):
        forms.alert("This selection belongs to '{}'.\n"
                    "Switch to that model first.".format(entry.doc_title))
        return
    live = [i for i in entry.ids if entry.doc.GetElement(i) is not None]
    if not live:
        forms.alert("All elements in this selection have been deleted.")
        return
    if len(live) != len(entry.ids):
        entry.update(live, touch=False)
    ids = List[ElementId](live)
    uidoc.Selection.SetElementIds(ids)
    if zoom:
        uidoc.ShowElements(ids)


# --- Find Text (runs in API context) -----------------------------------------
class _Hit(object):

    def __init__(self, doc, el, kind, text, pos, length, view_id, view_label,
                 in_active):
        self.doc = doc
        self.id = el.Id
        self.kind = kind
        self.text = text
        self.pos = pos              # match position in text
        self.length = length        # match length
        self.view_id = view_id
        self.view_label = view_label
        self.in_active = in_active


def _tag_text(tag):
    try:
        return tag.TagText
    except Exception:
        return None


def _iter_text(doc, view, all_views, include_tags):
    """Yield (element, kind, raw text) for text notes (and tags)."""
    def col():
        if all_views:
            return FilteredElementCollector(doc)
        return FilteredElementCollector(doc, view.Id)

    for tn in col().OfClass(TextNote):
        yield tn, u"Text Note", tn.Text
    if not include_tags:
        return
    for tag in col().OfClass(IndependentTag):
        cat = tag.Category
        yield tag, (cat.Name if cat is not None else u"Tag"), _tag_text(tag)
    # Room / space / area tags are not IndependentTags.
    for bic in (BuiltInCategory.OST_RoomTags, BuiltInCategory.OST_MEPSpaceTags,
                BuiltInCategory.OST_AreaTags):
        for tag in col().OfCategory(bic).WhereElementIsNotElementType():
            cat = tag.Category
            yield tag, (cat.Name if cat is not None else u"Tag"), _tag_text(tag)


_VIEW_TYPE_NAMES = {"ThreeD": "3D View", "FloorPlan": "Floor Plan",
                    "CeilingPlan": "Ceiling Plan", "DraftingView": "Drafting View",
                    "EngineeringPlan": "Structural Plan", "AreaPlan": "Area Plan",
                    "DrawingSheet": "Sheet"}


def _view_label(doc, view_id, cache):
    key = _eid_int(view_id)
    if key in cache:
        return cache[key]
    view = doc.GetElement(view_id) if key > 0 else None
    if view is None:
        label = u"(model)"
    elif isinstance(view, ViewSheet):
        label = u"Sheet {} - {}".format(view.SheetNumber, view.Name)
    else:
        vt = str(view.ViewType)
        label = u"{}: {}".format(_VIEW_TYPE_NAMES.get(vt, vt), view.Name)
    cache[key] = label
    return label


def _find_text(uiapp, query, all_views, match_case, include_tags, done):
    """Search, then call done(hits, total, message) on the UI thread."""
    uidoc = uiapp.ActiveUIDocument
    if uidoc is None:
        done([], 0, "Open a model first.")
        return
    doc = uidoc.Document
    view = uidoc.ActiveView
    needle = _norm(query)
    if not match_case:
        needle = needle.lower()
    # Ids visible in the active view (covers dependent views, whose text is
    # owned by the parent view).
    here = set()
    if all_views:
        try:
            here = set(_eid_int(el.Id) for el, _, _ in
                       _iter_text(doc, view, False, include_tags))
        except Exception:
            pass
    cache = {}
    hits = []
    try:
        for el, kind, raw in _iter_text(doc, view, all_views, include_tags):
            if not raw:
                continue
            text = _norm(raw)
            pos = (text if match_case else text.lower()).find(needle)
            if pos < 0:
                continue
            vid = el.OwnerViewId
            in_active = (not all_views) or _eid_int(el.Id) in here
            hits.append(_Hit(doc, el, kind, text, pos, len(needle), vid,
                             _view_label(doc, vid, cache), in_active))
    except Exception as ex:
        if all_views:
            done([], 0, u"Search failed: {}".format(ex))
        else:
            done([], 0, u"Can't search this view ({}). Try All views.".format(ex))
        return
    hits.sort(key=lambda h: (not h.in_active, h.view_label.lower(), h.text.lower()))
    done(hits[:FIND_MAX_RESULTS], len(hits), None)


def _visible_in(doc, view, el):
    """True if el is drawn in view (also true for a dependent view's parent text)."""
    try:
        if el.Category is None:
            return el.OwnerViewId.Equals(view.Id)
        # Collect only this one id in the view, not the whole category.
        only = ElementIdSetFilter(List[ElementId]([el.Id]))
        return (FilteredElementCollector(doc, view.Id).WherePasses(only)
                .GetElementCount() > 0)
    except Exception:
        return el.OwnerViewId.Equals(view.Id)


def _ui_view_for(uidoc, view):
    for uiview in uidoc.GetOpenUIViews():
        if uiview.ViewId.Equals(view.Id):
            return uiview
    return None


def _zoom_to(uiapp, hit):
    uidoc = uiapp.ActiveUIDocument
    if uidoc is None:
        return
    doc = uidoc.Document
    el = doc.GetElement(hit.id)
    if el is None:
        return
    uidoc.Selection.SetElementIds(List[ElementId]([hit.id]))
    view = uidoc.ActiveView
    bb = el.get_BoundingBox(view)
    uiview = _ui_view_for(uidoc, view)
    if bb is None or uiview is None:
        uidoc.ShowElements(hit.id)
        return
    right, up = view.RightDirection, view.UpDirection
    diag = bb.Max - bb.Min
    size = max(abs(diag.DotProduct(right)), abs(diag.DotProduct(up)))
    try:
        scale = view.Scale if view.Scale > 0 else 1
    except Exception:
        scale = 1
    half = max(size * ZOOM_FACTOR / 2.0, scale * ZOOM_MIN_PAPER_MM * MM)
    centre = (bb.Min + bb.Max) * 0.5
    uiview.ZoomAndCenterRectangle(centre - right * half - up * half,
                                  centre + right * half + up * half)


def _go_to_hit(uiapp, hit):
    uidoc = uiapp.ActiveUIDocument
    if uidoc is None or not _doc_valid(hit.doc) or not uidoc.Document.Equals(hit.doc):
        forms.alert("This result belongs to another model. Switch to it first, "
                    "or search again.")
        return
    doc = uidoc.Document
    el = doc.GetElement(hit.id)
    if el is None:
        forms.alert("This text has been deleted. Search again.")
        return
    if (_eid_int(hit.view_id) > 0 and not uidoc.ActiveView.Id.Equals(hit.view_id)
            and not _visible_in(doc, uidoc.ActiveView, el)):
        target = doc.GetElement(hit.view_id)
        if target is None:
            forms.alert("The view holding this text no longer exists.")
            return
        try:
            uidoc.ActiveView = target
        except Exception as ex:
            forms.alert(u"Couldn't open '{}':\n{}".format(hit.view_label, ex))
            return
        # Zoom once the view has finished opening.
        SESSION.run(lambda app: _zoom_to(app, hit))
        return
    _zoom_to(uiapp, hit)


# --- Selection History store -------------------------------------------------
class _Entry(object):

    def __init__(self, number, doc, ids):
        self.number = number          # fixed for the entry's lifetime
        self.doc = doc
        self.doc_title = doc.Title
        self.update(ids)

    def update(self, ids, touch=True, key=None):
        """Replace the ids. With `key` (the new id set) and a small change,
        only the added/removed elements are looked up for the summary, so a
        Ctrl-click on a huge selection doesn't recount everything."""
        ids = list(ids)
        if key is None:
            key = frozenset(_eid_int(i) for i in ids)
        if len(ids) > SUMMARY_MAX:
            # Looking up every element of a huge selection (Select All)
            # would freeze Revit inside the selection event.
            self.ids = ids
            self.key = key
            self.counts = None
            self.summary = [u"large selection, not sorted by category"]
            if touch or not hasattr(self, "time"):
                self.touch()
            return
        counts = None
        if (getattr(self, "counts", None) is not None and
                len(key ^ self.key) <= MERGE_MAX_DIFF):
            added = [i for i in ids if _eid_int(i) not in self.key]
            removed = [i for i in self.ids if _eid_int(i) not in key]
            plus, _ = _count_categories(self.doc, added)
            minus, gone = _count_categories(self.doc, removed)
            if not gone:            # a deleted element can't be uncounted
                counts = self.counts.copy()
                counts.update(plus)
                counts.subtract(minus)
                counts = +counts    # drop zero / negative entries
        if counts is None:
            counts, _ = _count_categories(self.doc, ids)
        self.ids = ids
        self.key = key
        self.counts = counts
        self.summary = _summary_parts(counts)
        if touch or not hasattr(self, "time"):
            self.touch()

    def touch(self):
        self.time = datetime.datetime.now()


class _Session(object):
    """One per Revit session: history, listeners, and the ExternalEvent."""

    def __init__(self):
        self.entries = []
        self.active = None            # entry matching the current selection
        self.move_to_top = prefs().get("history_move_to_top", DEFAULT_MOVE_TO_TOP)
        self._next_number = 1
        self._last_seen = None
        self._listeners = []
        self._theme_listeners = []
        self._handler = _ActionHandler()
        self._event = ExternalEvent.Create(self._handler)
        self._handler.event = self._event

    def run(self, action):
        self._handler.queue.append(action)
        self._event.Raise()

    def add_listener(self, fn):
        self._listeners.append(fn)

    def add_theme_listener(self, fn):
        self._theme_listeners.append(fn)

    def notify(self):
        self.entries = [e for e in self.entries if _doc_valid(e.doc)]
        if self.active not in self.entries:
            self.active = None
        for fn in self._listeners:
            try:
                fn()
            except Exception as ex:
                logger.debug("CustomTools palette redraw failed: {}".format(ex))

    def on_theme_changed(self, sender, args):
        for fn in self._theme_listeners:
            try:
                fn()
            except Exception as ex:
                logger.debug("CustomTools palette theme update failed: {}".format(ex))

    def on_selection_changed(self, sender, args):
        started = time.time()
        try:
            self._on_selection_changed(args)
        finally:
            took = time.time() - started
            if took > SLOW_LOG_SEC:
                n = len(self._last_seen[1]) if self._last_seen else 0
                _log_slow(u"palette selection history: {:.2f} s for {:,} "
                          u"selected".format(took, n))

    def _on_selection_changed(self, args):
        try:
            doc = args.GetDocument()
            if doc is None:
                return
            ids = list(args.GetSelectedElements())
            key = frozenset(_eid_int(i) for i in ids)
            prev = self._last_seen
            self._last_seen = (doc, key)
            if len(ids) < MIN_ELEMENTS:
                if self.active is not None:
                    self.active = None
                    self.notify()
                return
            # Only redraw the palette when the history actually changed.
            if self._record(doc, ids, key, prev):
                self.notify()
        except Exception as ex:
            logger.debug("Selection History: {}".format(ex))

    def on_doc_closed(self, sender, args):
        self.notify()

    def _find(self, doc, key):
        for e in self.entries:
            if e.key == key and _same_doc(e.doc, doc):
                return e
        return None

    def _to_top(self, entry):
        if self.entries and self.entries[0] is not entry:
            self.entries.remove(entry)
            self.entries.insert(0, entry)

    def _record(self, doc, ids, key, prev):
        """Update the history for a new selection. Returns True if anything
        shown in the palette changed."""
        # Same set as an existing entry (e.g. its Select button): highlight it.
        # It only moves to the top if "Move reselected entry to top" is on.
        hit = self._find(doc, key)
        if hit is not None:
            changed = self.active is not hit
            if self.move_to_top:
                self._to_top(hit)
                hit.touch()
                changed = True      # order and/or time shown changed
            self.active = hit
            return changed
        # Small Ctrl/Shift-click edit of the entry you had selected: update it.
        base = self._find(prev[0], prev[1]) if prev is not None else None
        if base is not None and _same_doc(base.doc, doc):
            diff = key ^ base.key
            if (key >= base.key or key <= base.key) and 0 < len(diff) <= MERGE_MAX_DIFF:
                base.update(ids, key=key)
                if self.move_to_top:
                    self._to_top(base)
                self.active = base
                return True
        entry = _Entry(self._next_number, doc, ids)
        self._next_number += 1
        self.entries.insert(0, entry)
        del self.entries[MAX_ENTRIES:]
        self.active = entry
        return True

    def set_move_to_top(self, value):
        self.move_to_top = bool(value)
        prefs().set("history_move_to_top", self.move_to_top)

    def clear(self):
        self.entries = []
        self.active = None
        self._next_number = 1
        self.notify()


SESSION = None


# --- The palette -------------------------------------------------------------
class CustomToolsPalette(forms.WPFPanel):
    panel_id = PANEL_ID
    panel_title = "CustomTools"
    panel_source = op.join(op.dirname(__file__), "customtools_palette.xaml")

    def __init__(self):
        forms.WPFPanel.__init__(self)
        self._icons = []              # (Image, pushbutton folder) for theme swaps
        self._find_seq = 0
        self._picked_result = None
        self._theme = DEFAULT_THEME
        # If anything below fails, Revit would mark the pane as "not created"
        # and the Open Palette button would crash. Show the error inside the
        # palette instead, and keep it for show() to report.
        try:
            self._build()
            if SESSION is not None:
                SESSION.add_listener(self._render_history)
                SESSION.add_theme_listener(self.apply_theme)
            self._render_history()
            self.apply_theme()
        except Exception:
            import traceback
            err = traceback.format_exc()
            AppDomain.CurrentDomain.SetData(_INIT_ERROR, err)
            logger.error("CustomTools palette failed to build:\n{}".format(err))
            box = StackPanel()
            box.Margin = Thickness(10)
            title = TextBlock()
            title.Text = "CustomTools palette failed to build."
            title.FontWeight = FontWeights.SemiBold
            box.Children.Add(title)
            detail = TextBlock()
            detail.Text = err
            detail.FontSize = 11
            detail.TextWrapping = TextWrapping.Wrap
            detail.Margin = Thickness(0, 6, 0, 0)
            box.Children.Add(detail)
            self.Content = box

    # -- element / style helpers ---------------------------------------------
    def _el(self, name):
        el = getattr(self, name, None) or self.FindName(name)
        if el is None:
            raise Exception("'{}' not found in customtools_palette.xaml".format(name))
        return el

    def _style(self, key):
        return self.FindResource(key)

    def _text(self, text, size=None, bold=False, brush=None, margin=None,
              wrap=False, trim=False):
        t = TextBlock()
        t.Text = text
        if size:
            t.FontSize = size
        if bold:
            t.FontWeight = FontWeights.SemiBold
        if brush:
            t.SetResourceReference(TextBlock.ForegroundProperty, brush)
        if margin is not None:
            t.Margin = margin
        if wrap:
            t.TextWrapping = TextWrapping.Wrap
        if trim:
            t.TextTrimming = TextTrimming.CharacterEllipsis
        return t

    def _tooltip(self, title, body):
        box = StackPanel()
        box.MaxWidth = 320
        box.Children.Add(self._text(title, bold=True))
        if body:
            box.Children.Add(self._text(body, wrap=True, margin=Thickness(0, 4, 0, 0)))
        return box

    def _wire_section(self, key, header, body):
        is_open = prefs().get("open_" + key, True)
        header.IsChecked = is_open
        body.Visibility = Visibility.Visible if is_open else Visibility.Collapsed

        def toggled(sender, args):
            now_open = bool(header.IsChecked)
            body.Visibility = Visibility.Visible if now_open else Visibility.Collapsed
            prefs().set("open_" + key, now_open)
        header.Checked += toggled
        header.Unchecked += toggled

    # -- layout --------------------------------------------------------------
    def _build(self):
        self._theme = prefs().get("theme", DEFAULT_THEME).lower()
        if self._theme not in THEME_MODES:
            self._theme = DEFAULT_THEME
        self._el("ThemeButton").Click += self._on_theme_click

        host = self._el("ToolsHost")
        for title, tools in TOOLS:
            header = ToggleButton()
            header.Style = self._style("SectionHeader")
            header.Content = title.upper()
            header.Tag = SECTION_ICONS.get(title, SECTION_ICON_DEFAULT)
            body = WrapPanel()
            body.Orientation = Orientation.Horizontal
            for label, panel, button in tools:
                body.Children.Add(self._tool_tile(label, panel, button))
            host.Children.Add(header)
            host.Children.Add(body)
            self._wire_section("tools_" + re.sub(r"\W", "_", title.lower()), header, body)

        self._build_find()
        self._build_history()

    def _tool_tile(self, label, panel, button):
        folder = op.join(TAB_DIR, panel + ".panel", button + ".pushbutton")
        tile = Button()
        tile.Style = self._style("ToolTile")
        content = StackPanel()
        img = Image()
        img.Width = 26
        img.Height = 26
        img.HorizontalAlignment = HorizontalAlignment.Center
        RenderOptions.SetBitmapScalingMode(img, BitmapScalingMode.HighQuality)
        self._icons.append((img, folder))
        content.Children.Add(img)
        caption = self._text(label, size=11, wrap=True, margin=Thickness(0, 5, 0, 0))
        caption.TextAlignment = TextAlignment.Center
        content.Children.Add(caption)
        tile.Content = content
        tile.ToolTip = self._tooltip(label, _read_tooltip(folder))
        tile.Click += self._tool_click(label, panel, button)
        return tile

    def _build_find(self):
        self._wire_section("find", self._el("FindHeader"), self._el("FindBody"))
        box = self._el("FindBox")
        box.TextChanged += self._on_find_text_changed
        box.PreviewKeyDown += self._on_find_key
        self._el("FindButton").Click += lambda s, a: self._start_find()
        self._el("FindClear").Click += self._on_find_clear

        case, tags = self._el("FindCase"), self._el("FindTags")
        case.IsChecked = prefs().get("find_match_case", False)
        tags.IsChecked = prefs().get("find_include_tags", False)
        if prefs().get("find_all_views", False):
            self._el("ScopeAll").IsChecked = True
        for ctrl, key in ((case, "find_match_case"), (tags, "find_include_tags"),
                          (self._el("ScopeAll"), "find_all_views")):
            ctrl.Checked += self._find_option_changed(key, True)
            ctrl.Unchecked += self._find_option_changed(key, False)

        self._find_timer = DispatcherTimer()
        self._find_timer.Interval = TimeSpan.FromMilliseconds(FIND_DELAY_MS)
        self._find_timer.Tick += self._on_find_timer

    def _build_history(self):
        self._wire_section("history", self._el("HistoryHeader"), self._el("HistoryBody"))
        self._el("HistoryCaption").Text = (
            u"Last {} selections of {}+ elements, this session"
            .format(MAX_ENTRIES, MIN_ELEMENTS))
        self._el("HistoryClear").Click += lambda s, a: self._on_clear()
        reorder = self._el("HistoryReorder")
        reorder.IsChecked = SESSION.move_to_top if SESSION is not None else DEFAULT_MOVE_TO_TOP

        def changed(sender, args):
            if SESSION is not None:
                SESSION.set_move_to_top(bool(reorder.IsChecked))
        reorder.Checked += changed
        reorder.Unchecked += changed

    # -- theme ---------------------------------------------------------------
    def apply_theme(self):
        dark = self._theme == "dark" or (self._theme == "auto" and _revit_is_dark())
        for key, value in (DARK if dark else LIGHT).items():
            self.Resources[key] = _hex_brush(value)
        for img, folder in self._icons:
            img.Source = _load_icon(folder, dark)
        btn = self._el("ThemeButton")
        btn.Content = THEME_GLYPH[self._theme]
        btn.ToolTip = THEME_TIP[self._theme]

    def _on_theme_click(self, sender, args):
        i = THEME_MODES.index(self._theme) if self._theme in THEME_MODES else 0
        self._theme = THEME_MODES[(i + 1) % len(THEME_MODES)]
        prefs().set("theme", self._theme)
        self.apply_theme()

    # -- tool clicks ---------------------------------------------------------
    def _tool_click(self, label, panel, button):
        def click(sender, args):
            if SESSION is not None:
                SESSION.run(lambda uiapp: _run_tool(uiapp, label, panel, button))
        return click

    # -- Find Text -----------------------------------------------------------
    def _find_option_changed(self, key, value):
        def handler(sender, args):
            # Radio buttons: only the "All views" one is wired, so its
            # Checked/Unchecked tracks the scope.
            prefs().set(key, value)
            if self._el("FindBox").Text.strip():
                self._start_find()
        return handler

    def _on_find_text_changed(self, sender, args):
        text = self._el("FindBox").Text
        has_text = bool(text)
        self._el("FindHint").Visibility = Visibility.Collapsed if has_text else Visibility.Visible
        self._el("FindClear").Visibility = Visibility.Visible if has_text else Visibility.Collapsed
        self._find_timer.Stop()
        if len(text.strip()) >= FIND_MIN_CHARS:
            self._find_timer.Start()
        elif not text.strip():
            self._show_find_results([], 0, None, query=u"")

    def _on_find_key(self, sender, args):
        if args.Key == Key.Return:
            self._find_timer.Stop()
            self._start_find()
            args.Handled = True
        elif args.Key == Key.Escape:
            self._on_find_clear(None, None)
            args.Handled = True

    def _on_find_timer(self, sender, args):
        self._find_timer.Stop()
        self._start_find()

    def _on_find_clear(self, sender, args):
        self._find_timer.Stop()
        self._el("FindBox").Text = u""

    def _start_find(self):
        query = self._el("FindBox").Text.strip()
        if not query:
            self._show_find_results([], 0, None, query=u"")
            return
        if SESSION is None:
            return
        self._find_seq += 1
        seq = self._find_seq
        all_views = bool(self._el("ScopeAll").IsChecked)
        match_case = bool(self._el("FindCase").IsChecked)
        include_tags = bool(self._el("FindTags").IsChecked)
        self._set_find_status(u"Searching...")

        def done(hits, total, message):
            if seq == self._find_seq:      # ignore results of an older search
                self._show_find_results(hits, total, message, query, all_views)

        SESSION.run(lambda uiapp: _find_text(uiapp, query, all_views, match_case,
                                             include_tags, done))

    def _set_find_status(self, text, warn=False):
        status = self._el("FindStatus")
        status.Text = text
        status.SetResourceReference(TextBlock.ForegroundProperty,
                                    "WarnBrush" if warn else "MutedBrush")

    def _show_find_results(self, hits, total, message, query=u"", all_views=False):
        host = self._el("FindResults")
        host.Children.Clear()
        self._picked_result = None
        self._el("FindResultsBorder").Visibility = (
            Visibility.Visible if hits else Visibility.Collapsed)
        if message:
            self._set_find_status(message, warn=True)
            return
        if not query:
            self._set_find_status(u"Type to search. Click a result to zoom to it.")
            return
        where = u"in all views" if all_views else u"in this view"
        if total == 0:
            self._set_find_status(u"No text containing “{}” {}.".format(query, where),
                                  warn=True)
            return
        status = u"{} match{} {}".format(total, u"" if total == 1 else u"es", where)
        if total > len(hits):
            status += u" (showing first {})".format(len(hits))
        self._set_find_status(status + u". Click one to zoom to it.")
        for hit in hits:
            host.Children.Add(self._result_row(hit))

    def _result_row(self, hit):
        row = Button()
        row.Style = self._style("ResultItem")
        box = StackPanel()

        text, pos, qlen = hit.text, hit.pos, hit.length
        start = max(0, pos - 45)
        end = min(len(text), pos + qlen + 75)
        line = TextBlock()
        line.TextWrapping = TextWrapping.Wrap
        line.Inlines.Add(Run((u"…" if start > 0 else u"") + text[start:pos]))
        match = Run(text[pos:pos + qlen])
        match.FontWeight = FontWeights.Bold
        match.SetResourceReference(TextElement.BackgroundProperty, "MatchBrush")
        line.Inlines.Add(match)
        line.Inlines.Add(Run(text[pos + qlen:end] + (u"…" if end < len(text) else u"")))
        box.Children.Add(line)

        meta = u"{}  ·  {}".format(hit.kind, hit.view_label)
        if hit.in_active:
            meta += u"  ·  this view"
        box.Children.Add(self._text(meta, size=11, brush="MutedBrush", trim=True,
                                    margin=Thickness(0, 2, 0, 0)))
        row.Content = box
        if len(text) > end - start:
            row.ToolTip = self._tooltip(hit.kind, text)

        def click(sender, args):
            if self._picked_result is not None:
                self._picked_result.ClearValue(Control.BackgroundProperty)
            row.SetResourceReference(Control.BackgroundProperty, "AccentSoftBrush")
            self._picked_result = row
            if SESSION is not None:
                SESSION.run(lambda uiapp: _go_to_hit(uiapp, hit))
        row.Click += click
        return row

    # -- Selection History ---------------------------------------------------
    def _select_click(self, entry, zoom):
        def click(sender, args):
            if SESSION is not None:
                SESSION.run(lambda uiapp: _restore_selection(uiapp, entry, zoom))
        return click

    def _on_clear(self):
        if SESSION is not None:
            SESSION.clear()

    def _render_history(self):
        host = self._el("HistoryHost")
        entries = SESSION.entries if SESSION is not None else []
        host.Children.Clear()
        self._el("HistoryEmpty").Visibility = (
            Visibility.Collapsed if entries else Visibility.Visible)
        for entry in entries:
            host.Children.Add(self._history_card(entry))

    def _history_card(self, entry):
        active = SESSION is not None and entry is SESSION.active
        card = Border()
        card.Style = self._style("CardActive" if active else "Card")

        grid = Grid()
        c0 = ColumnDefinition()
        c0.Width = GridLength(1, GridUnitType.Star)
        c1 = ColumnDefinition()
        c1.Width = GridLength.Auto
        grid.ColumnDefinitions.Add(c0)
        grid.ColumnDefinitions.Add(c1)

        info = StackPanel()
        top = StackPanel()
        top.Orientation = Orientation.Horizontal
        badge = Border()
        badge.Style = self._style("BadgeActive" if active else "Badge")
        badge.Child = self._text(u"#{}".format(entry.number), size=11, bold=True,
                                 brush="AccentFgBrush" if active else "AccentBrush")
        top.Children.Add(badge)
        top.Children.Add(self._text(u"{} elements".format(len(entry.ids)), bold=True,
                                    margin=Thickness(7, 0, 0, 0)))
        top.Children.Add(self._text(entry.time.strftime("%H:%M:%S"), size=11,
                                    brush="MutedBrush", margin=Thickness(7, 1, 0, 0)))
        info.Children.Add(top)
        info.Children.Add(self._text(entry.doc_title, size=11, brush="MutedBrush",
                                     trim=True, margin=Thickness(0, 3, 0, 1)))
        info.Children.Add(self._text(u"  ·  ".join(entry.summary), wrap=True))
        Grid.SetColumn(info, 0)
        grid.Children.Add(info)

        actions = StackPanel()
        actions.Orientation = Orientation.Horizontal
        actions.VerticalAlignment = VerticalAlignment.Center
        actions.Margin = Thickness(6, 0, 0, 0)
        zoom = Button()
        zoom.Style = self._style("IconButton")
        zoom.Content = GLYPH_ZOOM
        zoom.ToolTip = "Select and zoom to these elements"
        zoom.Margin = Thickness(0, 0, 4, 0)
        zoom.Click += self._select_click(entry, True)
        actions.Children.Add(zoom)
        select = Button()
        select.Style = self._style("FlatButton")
        select.Content = "Select"
        select.Padding = Thickness(10, 3, 10, 3)
        select.ToolTip = "Select these elements again"
        select.Click += self._select_click(entry, False)
        actions.Children.Add(select)
        Grid.SetColumn(actions, 1)
        grid.Children.Add(actions)

        card.Child = grid
        return card


# --- Hiding the old ribbon panels --------------------------------------------
_hide_handler = None


def _hide_ribbon_panels_once(sender, args):
    """One-shot Idling handler: runs after pyRevit has built the ribbon."""
    global _hide_handler
    try:
        HOST_APP.uiapp.Idling -= _hide_handler
    except Exception:
        pass
    try:
        for panel in HOST_APP.uiapp.GetRibbonPanels(RIBBON_TAB):
            if panel.Name in HIDE_RIBBON_PANELS:
                panel.Visible = False
    except Exception as ex:
        logger.debug("CustomTools: couldn't hide ribbon panels: {}".format(ex))


# --- Entry points ------------------------------------------------------------
def start():
    """Called from startup.py on every pyRevit load."""
    global SESSION, _hide_handler

    # Hide old panels every load: pyRevit Reload rebuilds the ribbon.
    if HIDE_RIBBON_PANELS:
        _hide_handler = EventHandler[IdlingEventArgs](_hide_ribbon_panels_once)
        HOST_APP.uiapp.Idling += _hide_handler

    domain = AppDomain.CurrentDomain
    if domain.GetData(_STARTED_FLAG):
        # Palette and history already running from an earlier load. Dockable
        # panes can't be registered twice, so keep the original.
        return
    SESSION = _Session()
    HOST_APP.uiapp.SelectionChanged += SESSION.on_selection_changed
    HOST_APP.app.DocumentClosed += SESSION.on_doc_closed
    try:
        # Revit 2024+: follow Revit's light/dark switch while running.
        HOST_APP.uiapp.ThemeChanged += SESSION.on_theme_changed
    except Exception as ex:
        logger.debug("CustomTools palette: no ThemeChanged event ({})".format(ex))
    forms.register_dockable_panel(CustomToolsPalette, default_visible=True)
    domain.SetData(_STARTED_FLAG, True)


def show():
    """Called from the Open Palette ribbon button."""
    if not forms.is_registered_dockable_panel(CustomToolsPalette):
        forms.alert("The CustomTools palette isn't registered yet.\n"
                    "Restart Revit once after installing.")
        return
    try:
        forms.open_dockable_panel(PANEL_ID)
    except Exception as ex:
        if "not been created" not in str(ex):
            raise
        init_error = AppDomain.CurrentDomain.GetData(_INIT_ERROR)
        if init_error:
            forms.alert("The CustomTools palette failed to build when Revit started.",
                        expanded=str(init_error))
        elif HOST_APP.uiapp.ActiveUIDocument is None:
            forms.alert("Open a model first. Revit only creates dockable panels "
                        "once a view is open.")
        else:
            forms.alert("Revit registered the CustomTools palette but hasn't "
                        "created it.\n\nRestart Revit with a model open. If this "
                        "keeps happening, send me the pyRevit log from startup.")
