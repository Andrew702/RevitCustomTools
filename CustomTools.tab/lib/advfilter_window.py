# -*- coding: utf-8 -*-
"""Advanced Filter window: a Category > Family > Type tree on the left,
size / length rules on the right, and a live "Matching: X of Y" count.

The window never changes the model. When it closes, `action` is
"select", "add" or "isolate" (or None for Close) and `result_ids` holds the
matching ElementIds; filterbytype_ui.run() applies them.
"""
from __future__ import print_function

import os.path as op
import time
from collections import OrderedDict

import clr
clr.AddReference("PresentationFramework")
clr.AddReference("PresentationCore")
clr.AddReference("WindowsBase")

from System import TimeSpan, Object
from System.Windows import (Thickness, Visibility, VerticalAlignment,
                            GridLength, GridUnitType, FontWeights)
from System.Windows.Controls import (CheckBox, TreeViewItem, TextBlock,
                                     ComboBox, TextBox, Button, Grid,
                                     DockPanel, Dock,
                                     ColumnDefinition, StackPanel,
                                     Orientation, TextChangedEventHandler)
from System.Windows.Controls.Primitives import TextBoxBase
from System.Windows.Input import Cursors
from System.Windows.Media import SolidColorBrush, Color
from System.Windows.Threading import DispatcherTimer

from pyrevit import forms, script

import advfilter_core as core

XAML = op.join(op.dirname(__file__), "advfilter_window.xaml")
MAX_VALUE_ITEMS = 300
AUTO_EXPAND_MAX = 200           # search: auto-expand when this few types match
PARAM_ITEM = u"Parameter\u2026"          # last entry of the property list
ERROR_BRUSH = SolidColorBrush(Color.FromRgb(0xC4, 0x2B, 0x1C))
MUTED_BRUSH = SolidColorBrush(Color.FromRgb(0x73, 0x7C, 0x88))


# --------------------------------------------------------------------------
# Report (also used by run() for Shift+Click dry runs)
# --------------------------------------------------------------------------
def print_report(ds, rows, heading, rules=None):
    output = script.get_output()
    groups = OrderedDict()
    for i in sorted(rows, key=lambda r: ds.keys[r]):
        groups.setdefault(ds.keys[i], []).append(ds.ids[i])
    output.print_md(u"### {}".format(heading))
    if rules:
        for r in rules:
            print(u"Rule: {}".format(r.describe(ds.doc)))
    if not groups:
        print(u"No matching elements.")
        return
    cat_now = None
    for (cat, fam, typ), ids in groups.items():
        if cat != cat_now:
            output.print_md(u"**{}**".format(cat))
            cat_now = cat
        if len(ids) <= core.MAX_LINK_IDS:
            link = output.linkify(ids, title=u"select")
        else:
            link = u"(too many to link; use Select)"
        print(u"    {} : {}  ({})  {}".format(fam, typ, len(ids), link))
    print(u"Total: {} elements".format(len(rows)))


# --------------------------------------------------------------------------
# Tree node
# --------------------------------------------------------------------------
class _Node(object):
    """One tree entry (category, family or type).

    The tick state lives here (`state`: True / False / None = partly), and so
    does the search visibility. The WPF row is only created when the parent
    is expanded: a big project can have thousands of types, and building a
    checkbox row for each up front is slow and heavy.
    """

    def __init__(self, label, parent=None, key=None, bold=False):
        self.label = label
        self.parent = parent
        self.key = key                  # (cat, fam, typ) on leaves
        self.children = []
        self.total = 0
        self.search = label.lower()
        self.bold = bold
        self.state = True
        self.visible = True
        self.built = False              # children's rows created
        self.item = None                # WPF row, once created
        self.cb = None
        self.text = None
        self._want_text = label
        self._want_muted = False
        self._shown = None              # text / colour currently in WPF
        self._muted = False
        if parent is not None:
            parent.children.append(self)

    def leaves(self):
        if self.key is not None:
            yield self
            return
        for c in self.children:
            for leaf in c.leaves():
                yield leaf

    def descendants(self):
        for c in self.children:
            yield c
            for d in c.descendants():
                yield d

    def set_state(self, state):
        self.state = state
        if self.cb is not None:
            self.cb.IsChecked = state

    def set_visible(self, visible):
        self.visible = visible
        if self.item is not None:
            self.item.Visibility = (Visibility.Visible if visible
                                    else Visibility.Collapsed)

    def set_label(self, passing, rules_active):
        if rules_active:
            self._want_text = u"{}   ({} / {})".format(self.label, passing,
                                                       self.total)
        else:
            self._want_text = u"{}   ({})".format(self.label, self.total)
        self._want_muted = rules_active and not passing
        if self.text is not None:
            self._push_label()

    def _push_label(self):
        if self._want_text != self._shown:
            self.text.Text = self._want_text
            self._shown = self._want_text
        if self._want_muted != self._muted:
            if self._want_muted:
                self.text.Foreground = MUTED_BRUSH
            else:
                self.text.ClearValue(TextBlock.ForegroundProperty)
            self._muted = self._want_muted

    def make_row(self, win):
        """The WPF row for this node (created once)."""
        if self.item is not None:
            return self.item
        self.text = TextBlock()
        if self.bold:
            self.text.FontWeight = FontWeights.SemiBold
        self.cb = CheckBox()
        self.cb.IsChecked = self.state
        self.cb.Content = self.text
        self.cb.VerticalContentAlignment = VerticalAlignment.Center
        self.cb.Click += win._node_click(self)
        self.item = TreeViewItem()
        self.item.Header = self.cb
        self.item.Visibility = (Visibility.Visible if self.visible
                                else Visibility.Collapsed)
        if self.key is None and self.children:
            self.item.Items.Add(u"\u2026")    # placeholder: shows the arrow
            self.item.Expanded += win._node_expanded(self)
        self._push_label()
        return self.item

    def build_children(self, win):
        if self.built or self.item is None:
            return
        self.built = True
        self.item.Items.Clear()
        for c in self.children:
            self.item.Items.Add(c.make_row(win))


# --------------------------------------------------------------------------
# Rule row
# --------------------------------------------------------------------------
class _RuleRow(object):
    def __init__(self, win):
        self.win = win
        self._param_prop = None         # ParamProp when PARAM_ITEM is chosen
        self._params_version = None     # which discovery fills param_box
        self._loading = False
        self.panel = StackPanel()
        self.panel.Margin = Thickness(0, 0, 0, 6)

        grid = Grid()
        for w in (130, 82, -1, 0, 0, 0):
            col = ColumnDefinition()
            if w > 0:
                col.Width = GridLength(w)
            elif w < 0:
                col.Width = GridLength(1, GridUnitType.Star)
            else:
                col.Width = GridLength.Auto
            grid.ColumnDefinitions.Add(col)

        self.prop_box = ComboBox()
        for p in core.PROPS:
            self.prop_box.Items.Add(p.label)
        self.prop_box.Items.Add(PARAM_ITEM)
        self.prop_box.SelectedIndex = 0
        self.prop_box.ToolTip = core.PROPS[0].hint

        self.op_box = ComboBox()
        self.op_box.Margin = Thickness(4, 0, 0, 0)

        self.value_box = ComboBox()
        self.value_box.IsEditable = True
        # Otherwise typing "30" auto-completes to the first "300 mm  (42)".
        self.value_box.IsTextSearchEnabled = False
        self.value_box.Margin = Thickness(4, 0, 0, 0)
        self.value_box.ToolTip = u"Type a value or open the list to pick an existing one"

        between = StackPanel()
        between.Orientation = Orientation.Horizontal
        and_text = TextBlock()
        and_text.Text = u"and"
        and_text.Margin = Thickness(6, 0, 4, 0)
        and_text.VerticalAlignment = VerticalAlignment.Center
        self.value2_box = TextBox()
        self.value2_box.Width = 70
        between.Children.Add(and_text)
        between.Children.Add(self.value2_box)
        self.between = between

        tol = StackPanel()
        tol.Orientation = Orientation.Horizontal
        pm = TextBlock()
        pm.Text = u"±"
        pm.Margin = Thickness(8, 0, 3, 0)
        pm.VerticalAlignment = VerticalAlignment.Center
        self.tol_box = TextBox()
        self.tol_box.Width = 52
        tol.Children.Add(pm)
        tol.Children.Add(self.tol_box)
        self.tol = tol

        remove = Button()
        remove.Content = u"✕"
        remove.MinWidth = 0
        remove.Padding = Thickness(6, 1, 6, 1)
        remove.Margin = Thickness(6, 0, 0, 0)
        remove.ToolTip = u"Remove this rule"

        for i, ctrl in enumerate((self.prop_box, self.op_box, self.value_box,
                                  between, tol, remove)):
            Grid.SetColumn(ctrl, i)
            grid.Children.Add(ctrl)

        # "Parameter: [name]" line, shown when PARAM_ITEM is picked.
        self.param_line = DockPanel()
        self.param_line.Margin = Thickness(0, 0, 0, 4)
        self.param_line.Visibility = Visibility.Collapsed
        plabel = TextBlock()
        plabel.Text = u"Parameter:"
        plabel.Margin = Thickness(0, 0, 6, 0)
        plabel.VerticalAlignment = VerticalAlignment.Center
        DockPanel.SetDock(plabel, Dock.Left)
        self.param_box = ComboBox()
        self.param_box.IsEditable = True
        self.param_box.IsTextSearchEnabled = True   # type to jump to a name
        self.param_box.ToolTip = (u"Any instance or type parameter found on "
                                  u"the elements. Type to search.")
        self.param_line.Children.Add(plabel)
        self.param_line.Children.Add(self.param_box)

        self.error = TextBlock()
        self.error.Foreground = ERROR_BRUSH
        self.error.FontSize = 11
        self.error.Visibility = Visibility.Collapsed
        self.panel.Children.Add(self.param_line)
        self.panel.Children.Add(grid)
        self.panel.Children.Add(self.error)

        self._fill_ops()
        self.prop_box.SelectionChanged += self._on_prop
        self.op_box.SelectionChanged += self._on_op
        self.value_box.DropDownOpened += self._on_dropdown
        self.param_box.DropDownOpened += lambda s, a: self._fill_params()
        self.param_box.AddHandler(
            TextBoxBase.TextChangedEvent,
            TextChangedEventHandler(self._on_param_text))
        changed = TextChangedEventHandler(lambda s, a: win.schedule_refresh())
        self.value_box.AddHandler(TextBoxBase.TextChangedEvent, changed)
        self.value2_box.TextChanged += changed
        self.tol_box.TextChanged += changed
        remove.Click += lambda s, a: win.remove_rule(self)

    # -- state ---------------------------------------------------------------
    @property
    def is_param(self):
        return self.prop_box.SelectedIndex == len(core.PROPS)

    @property
    def prop(self):
        """The rule's property, or None while no parameter is picked."""
        if self.is_param:
            return self._param_prop
        return core.PROPS[max(self.prop_box.SelectedIndex, 0)]

    @property
    def op(self):
        ops = core.ops_for(self.prop)
        return ops[max(self.op_box.SelectedIndex, 0)]

    def _fill_ops(self, op=None):
        self.op_box.Items.Clear()
        ops = core.ops_for(self.prop)
        for o in ops:
            self.op_box.Items.Add(o)
        self.op_box.SelectedIndex = ops.index(op) if op in ops else 0
        self._update_visibility()

    def _update_visibility(self):
        prop = self.prop
        num = prop is not None and prop.numeric
        self.between.Visibility = (Visibility.Visible
                                   if num and self.op == u"between"
                                   else Visibility.Collapsed)
        self.tol.Visibility = Visibility.Visible if num else Visibility.Collapsed
        if num:
            if prop.default_tol is not None:
                empty = prop.fmt(self.win.doc, prop.default_tol)
            elif prop.kind == "measure":
                empty = u"same value as displayed in the project units"
            else:
                empty = u"exact"
            self.tol_box.ToolTip = u"Tolerance. Empty = {}".format(empty)

    def _on_prop(self, sender, args):
        if self.is_param:
            self.param_line.Visibility = Visibility.Visible
            if not self._loading:
                self._fill_params()
                self.param_box.Focus()
        else:
            self.param_line.Visibility = Visibility.Collapsed
        prop = self.prop
        self.prop_box.ToolTip = prop.hint if prop is not None else (
            u"Pick a parameter on the line above")
        self._fill_ops()
        if not self._loading:
            self.value_box.Text = u""
            self.value2_box.Text = u""
        self.win.schedule_refresh()

    # -- any parameter --------------------------------------------------------
    def _fill_params(self):
        """Fill the parameter list (discovers parameters the first time)."""
        params = self.win.param_props()
        if self._params_version == self.win.params_version:
            return
        text = self.param_box.Text
        self._loading = True
        try:
            self.param_box.Items.Clear()
            for label in params:
                self.param_box.Items.Add(label)
            self.param_box.Text = text
        finally:
            self._loading = False
        self._params_version = self.win.params_version

    def _on_param_text(self, sender, args):
        if self._loading:
            return
        text = self.param_box.Text.strip()
        prop = self.win.param_by_label(text)
        if prop is None and self._param_prop is not None and \
                text == self._param_prop.label:
            return                      # loaded from a preset, still valid
        if prop is self._param_prop:
            return
        old_kind = self._param_prop.kind if self._param_prop else None
        old_op = self.op
        self._param_prop = prop
        self.prop_box.ToolTip = prop.hint if prop is not None else None
        self._fill_ops(old_op)
        if prop is None or prop.kind != old_kind:
            self.value_box.Text = u""
            self.value2_box.Text = u""
        self.win.schedule_refresh()

    def _on_op(self, sender, args):
        self._update_visibility()
        self.win.schedule_refresh()

    def _on_dropdown(self, sender, args):
        """List the existing values among the ticked types."""
        prop = self.prop
        if prop is None:
            return
        text = self.value_box.Text
        self.win.Cursor = Cursors.Wait
        try:
            values = self.win.ds.distinct(prop, self.win.ticked_rows())
        finally:
            self.win.Cursor = None
        self.value_box.Items.Clear()
        for v, n in values[:MAX_VALUE_ITEMS]:
            self.value_box.Items.Add(u"{}  ({})".format(
                prop.fmt(self.win.doc, v), n))
        if not values:
            self.value_box.Items.Add(u"(no {} values here)".format(prop.label))
        self.value_box.Text = text

    def load(self, rule):
        prop = rule.prop
        self._loading = True
        try:
            if isinstance(prop, core.ParamProp):
                # Use the discovered property when there is one (same key),
                # so its label matches the list.
                found = self.win.param_by_key(prop.key)
                self._param_prop = found or prop
                self.prop_box.SelectedIndex = len(core.PROPS)
                self.param_box.Text = self._param_prop.label
                rule.prop = self._param_prop
            else:
                self.prop_box.SelectedIndex = core.PROPS.index(prop)
        finally:
            self._loading = False
        self._fill_ops(rule.op)
        doc = self.win.doc
        if prop.numeric:
            self.value_box.Text = prop.fmt(doc, rule.a)
            if rule.b is not None:
                self.value2_box.Text = prop.fmt(doc, rule.b)
            if rule.tol is not None and (prop.default_tol is None or
                                         abs(rule.tol - prop.default_tol) > 1e-9):
                self.tol_box.Text = prop.fmt(doc, rule.tol)
        else:
            self.value_box.Text = rule.a or u""

    def read(self):
        """(Rule or None, error text or None). Empty value = no rule yet."""
        doc = self.win.doc
        prop, op = self.prop, self.op
        if prop is None:
            text = self.param_box.Text.strip()
            if self.is_param and text:
                return None, u"No parameter called \"{}\" here; pick one from the list.".format(text)
            return None, None
        if not prop.numeric:
            a = core.clean_text(self.value_box.Text)
            if a.startswith(u"(no "):
                return None, None
            return (core.Rule(prop, op, a) if a else None), None
        raw = core.clean_text(self.value_box.Text)
        if not raw or raw.startswith(u"(no "):
            return None, None
        what = {"angle": u"an angle", "length": u"a length",
                "number": u"a number"}.get(prop.kind, u"a value")
        a = prop.parse(doc, raw)
        if a is None:
            return None, u"Can't read \"{}\" as {}.".format(raw, what)
        b = None
        if op == u"between":
            raw2 = self.value2_box.Text.strip()
            if not raw2:
                return None, None
            b = prop.parse(doc, raw2)
            if b is None:
                return None, u"Can't read \"{}\" as {}.".format(raw2, what)
        tol = prop.default_tol
        raw_tol = self.tol_box.Text.strip()
        if raw_tol:
            tol = prop.parse(doc, raw_tol)
            if tol is None or tol < 0:
                return None, u"Can't read tolerance \"{}\".".format(raw_tol)
        return core.Rule(prop, op, a, b, tol), None

    def show_error(self, text):
        if text:
            self.error.Text = text + u" This rule is ignored."
            self.error.Visibility = Visibility.Visible
        else:
            self.error.Visibility = Visibility.Collapsed


# --------------------------------------------------------------------------
# Window
# --------------------------------------------------------------------------
class AdvFilterWindow(forms.WPFWindow):
    def __init__(self, doc, uidoc, dry_run=False, presets_path=None,
                 timer=None):
        forms.WPFWindow.__init__(self, XAML)
        self.timer = timer or core.Timer(False)
        self.marks = []                  # (label, time.time()) around closing
        self.doc = doc
        self.uidoc = uidoc
        self.dry_run = dry_run
        self.presets_path = presets_path
        self.action = None
        self.result_ids = []
        self.result_cats = []
        self.result_by_cat = {}
        self.result_rows = []
        self.rules = []
        self.ds = core.Dataset(doc, [], self.timer)
        self._rows = []                  # _RuleRow
        self._leaves = {}                # key -> leaf _Node
        self._roots = []
        self._busy = False
        self._params = None              # label -> ParamProp, discovered lazily
        self._params_by_key = {}
        self.params_version = 0
        self._mask_key = None
        self._mask = []
        self._missing = {}

        if dry_run:
            self.Title = u"Advanced Filter (dry run: nothing will change)"

        self._timer = DispatcherTimer()
        self._timer.Interval = TimeSpan.FromMilliseconds(250)
        self._timer.Tick += self._on_timer
        self._search_timer = DispatcherTimer()
        self._search_timer.Interval = TimeSpan.FromMilliseconds(250)
        self._search_timer.Tick += self._on_search_timer
        self.Closing += lambda s, a: self.mark(u"window Closing event")
        self.Closed += self._on_closed

        self._build_scope_box()
        self._el("SearchBox").TextChanged += lambda s, a: self._restart(self._search_timer)
        self._el("CheckAllButton").Click += lambda s, a: self._check_shown(True)
        self._el("CheckNoneButton").Click += lambda s, a: self._check_shown(False)
        self._el("AddRuleButton").Click += lambda s, a: self.add_rule()
        self._el("SelectButton").Click += lambda s, a: self._finish("select")
        self._el("AddSelButton").Click += lambda s, a: self._finish("add")
        self._el("IsolateButton").Click += lambda s, a: self._finish("isolate")
        self._el("ReportButton").Click += self._on_report
        self._el("SavePresetButton").Click += self._on_save_preset
        self._el("LoadPresetButton").Click += self._on_load_preset
        self._el("CloseButton").Click += lambda s, a: self._close(u"Close clicked")

        self.add_rule()
        if not self._load_scope(self._scopes[self._el("ScopeBox").SelectedIndex]):
            self._el("ScopeInfo").Text = u"Not loaded: pick another scope"

    # -- helpers ---------------------------------------------------------------
    def _el(self, name):
        el = self.FindName(name)
        if el is None:
            raise Exception("'{}' not found in advfilter_window.xaml".format(name))
        return el

    @staticmethod
    def _restart(timer):
        timer.Stop()
        timer.Start()

    def schedule_refresh(self):
        if not self._busy:
            self._restart(self._timer)

    def mark(self, label):
        self.marks.append((label, time.time()))

    def _close(self, label):
        """Hide first so the window disappears at once, then close."""
        self.mark(label)
        self.timer.write(label)
        self._timer.Stop()
        self._search_timer.Stop()
        self.Hide()
        self.Close()

    def _on_closed(self, sender, args):
        self._timer.Stop()
        self._search_timer.Stop()
        self.mark(u"window Closed event")

    def release(self):
        """After the window has closed: drop the WPF tree, the rule rows and
        every Revit object, so nothing big is left for pyRevit / the garbage
        collector to clean up when the script ends."""
        try:
            self._timer.Tick -= self._on_timer
            self._search_timer.Tick -= self._on_search_timer
        except Exception:
            pass
        self._timer.Stop()
        self._search_timer.Stop()
        try:
            self._el("TypeTree").Items.Clear()
            self._el("RulesPanel").Children.Clear()
        except Exception:
            pass
        self._leaves = {}
        self._roots = []
        self._rows = []
        self._params = None
        self._params_by_key = {}
        self._mask = []
        self.rules = []
        if self.ds is not None:
            self.ds.release()

    def _on_timer(self, sender, args):
        self._timer.Stop()
        self.refresh()

    # -- scope -----------------------------------------------------------------
    def _build_scope_box(self):
        box = self._el("ScopeBox")
        self._scopes = []
        n_sel = self.uidoc.Selection.GetElementIds().Count
        if n_sel:
            box.Items.Add(u"Current selection ({})".format(n_sel))
            self._scopes.append(core.SCOPE_SELECTION)
        box.Items.Add(u"Active view: {}".format(self.doc.ActiveView.Name))
        self._scopes.append(core.SCOPE_VIEW)
        box.Items.Add(u"Whole project")
        self._scopes.append(core.SCOPE_PROJECT)
        box.SelectedIndex = 0
        self._scope_index = 0
        box.SelectionChanged += self._on_scope

    def _on_scope(self, sender, args):
        box = self._el("ScopeBox")
        if self._busy or box.SelectedIndex == self._scope_index:
            return
        scope = self._scopes[box.SelectedIndex]
        if not self._load_scope(scope):
            self._busy = True
            box.SelectedIndex = self._scope_index
            self._busy = False
            return
        self._scope_index = box.SelectedIndex

    def _load_scope(self, scope):
        """Read the scope's elements and rebuild the tree. False = cancelled.

        The ids are collected first (one collector pass, no Element objects),
        so a big scope is caught before anything heavy happens. Every step is
        written to the log as it finishes, so a hang shows where it stopped.
        """
        timer = self.timer
        timer.write(u"load scope: {}".format(scope))
        self.Cursor = Cursors.Wait
        try:
            timer.restart()
            try:
                ids = core.scope_ids(self.doc, self.uidoc, scope)
            except Exception as ex:
                timer.write(u"scope failed: {}".format(ex))
                forms.alert(u"Can't search this scope:\n{}".format(ex))
                return False
            count = ids.Count
            timer.lap(u"collect {} ids: {:,}".format(scope, count))
        finally:
            self.Cursor = None
        if count > core.LARGE_SCOPE:
            msg = (u"This scope has {:,} elements.\n\nReading them can take "
                   u"a while, and every rule property adds more. ".format(count))
            if count > core.HUGE_SCOPE:
                msg += (u"At this size Revit may stop responding for minutes. "
                        u"Select fewer elements, or use a view with less in "
                        u"it, if you can. ")
            if not forms.alert(msg + u"\n\nContinue?", yes=True, no=True):
                timer.write(u"cancelled by user ({:,} elements)".format(count))
                return False
        unticked = set(k for k, n in self._leaves.items() if n.state != True)
        self.Cursor = Cursors.Wait
        try:
            timer.restart()
            elements = core.elements_of(self.doc, ids)
            timer.lap(u"get {:,} elements".format(len(elements)))
            self.ds = core.Dataset(self.doc, elements, timer)
            elements = None
            timer.lap(u"read category / family / type names ({:,} types)"
                      .format(len(self.ds.rows_by_key)))
        finally:
            self.Cursor = None
        self._mask_key = None
        self._params = None             # rediscover for the new scope
        self._build_tree(unticked)
        timer.lap(u"build tree ({:,} types)".format(len(self._leaves)))
        self._el("ScopeInfo").Text = u"{:,} elements".format(len(self.ds))
        self.refresh()
        return True

    # -- tree ------------------------------------------------------------------
    def _build_tree(self, unticked=None):
        tree = self._el("TypeTree")
        tree.Items.Clear()
        self._leaves = {}
        self._roots = []
        data = self.ds.tree()
        for cat in sorted(data):
            cnode = _Node(cat, bold=True)
            for fam in sorted(data[cat]):
                fnode = _Node(fam, parent=cnode)
                for typ in sorted(data[cat][fam]):
                    key = (cat, fam, typ)
                    leaf = _Node(typ, parent=fnode, key=key)
                    leaf.total = data[cat][fam][typ]
                    leaf.search = u" ".join(key).lower()
                    if unticked and key in unticked:
                        leaf.state = False
                    self._leaves[key] = leaf
                    fnode.total += leaf.total
                self._sync(fnode)
                cnode.total += fnode.total
            self._sync(cnode)
            self._roots.append(cnode)
        # Only the category rows exist now; the rest appear on expand.
        for cnode in self._roots:
            tree.Items.Add(cnode.make_row(self))
        if len(self._roots) <= 3:
            for cnode in self._roots:
                cnode.item.IsExpanded = True
        self._apply_search()

    def _node_expanded(self, node):
        def handler(sender, args):
            # Expanded bubbles up from child rows: only react to our own.
            if not Object.ReferenceEquals(args.OriginalSource, node.item):
                return
            node.build_children(self)
        return handler

    def _node_click(self, node):
        def handler(sender, args):
            state = node.cb.IsChecked == True
            node.state = state
            for d in node.descendants():
                d.set_state(state)
            parent = node.parent
            while parent is not None:
                self._sync(parent)
                parent = parent.parent
            self.refresh()
        return handler

    @staticmethod
    def _sync(node):
        states = set(c.state for c in node.children)
        node.set_state(states.pop() if len(states) == 1 else None)

    def _shown_leaves(self):
        for leaf in self._leaves.values():
            if leaf.visible and leaf.parent.visible:
                yield leaf

    def _sync_all(self):
        for cnode in self._roots:
            for fnode in cnode.children:
                self._sync(fnode)
            self._sync(cnode)

    def _check_shown(self, state):
        for leaf in self._shown_leaves():
            leaf.set_state(state)
        self._sync_all()
        self.refresh()

    def _on_search_timer(self, sender, args):
        self._search_timer.Stop()
        self._apply_search()

    def _apply_search(self):
        words = self._el("SearchBox").Text.lower().split()
        shown_leaves = 0
        for cnode in self._roots:
            cat_shown = False
            for fnode in cnode.children:
                fam_shown = False
                for leaf in fnode.children:
                    shown = all(w in leaf.search for w in words)
                    leaf.visible = shown
                    fam_shown = fam_shown or shown
                    shown_leaves += shown
                fnode.visible = fam_shown
                cat_shown = cat_shown or fam_shown
            cnode.visible = cat_shown
        # Push to the rows that exist. Auto-expand the hits only when there
        # are few of them, so a one-letter search doesn't build every row.
        expand = bool(words) and shown_leaves <= AUTO_EXPAND_MAX
        for cnode in self._roots:
            cnode.set_visible(cnode.visible)
            if words:
                cnode.item.IsExpanded = expand and cnode.visible
            for fnode in cnode.children:
                if fnode.item is None:
                    continue
                fnode.set_visible(fnode.visible)
                if words:
                    fnode.item.IsExpanded = expand and fnode.visible
                for leaf in fnode.children:
                    if leaf.item is not None:
                        leaf.set_visible(leaf.visible)

    def ticked_keys(self):
        return set(k for k, n in self._leaves.items() if n.state == True)

    def ticked_rows(self):
        return self.ds.rows_for(self.ticked_keys())

    # -- any parameter ---------------------------------------------------------
    def param_props(self):
        """label -> ParamProp for this scope (discovered on first use)."""
        if self._params is None:
            self.Cursor = Cursors.Wait
            try:
                self._params = core.discover_params(self.ds)
            finally:
                self.Cursor = None
            self._params_by_key = dict((p.key, p) for p in self._params.values())
            self.params_version += 1
        return self._params

    def param_by_label(self, label):
        if not label:
            return None
        return self.param_props().get(label)

    def param_by_key(self, key):
        return self._params_by_key.get(key) if self._params is not None else None

    # -- rules -----------------------------------------------------------------
    def add_rule(self, rule=None):
        row = _RuleRow(self)
        self._busy = True
        try:
            if rule is not None:
                row.load(rule)
        finally:
            self._busy = False
        self._rows.append(row)
        self._el("RulesPanel").Children.Add(row.panel)
        self.schedule_refresh()
        return row

    def remove_rule(self, row):
        self._el("RulesPanel").Children.Remove(row.panel)
        self._rows.remove(row)
        self.refresh()

    def _clear_rules(self):
        self._el("RulesPanel").Children.Clear()
        self._rows = []

    def _read_rules(self):
        rules = []
        bad = 0
        for row in self._rows:
            rule, err = row.read()
            row.show_error(err)
            if err:
                bad += 1
            if rule is not None:
                rules.append(rule)
        return rules, bad

    # -- counting --------------------------------------------------------------
    def refresh(self):
        self.timer.restart()
        self.rules, bad = self._read_rules()
        key = tuple(tuple(sorted(r.to_dict().items())) for r in self.rules)
        if key != self._mask_key:
            self.Cursor = Cursors.Wait
            try:
                self._mask, self._missing = self.ds.rule_mask(self.rules)
            finally:
                self.Cursor = None
            self._mask_key = key
        mask = self._mask
        rules_active = bool(self.rules)

        rows_by_key = self.ds.rows_by_key
        for cnode in self._roots:
            c_pass = 0
            for fnode in cnode.children:
                f_pass = 0
                for leaf in fnode.children:
                    rows = rows_by_key.get(leaf.key, ())
                    n = sum(1 for i in rows if mask[i]) if rules_active else len(rows)
                    leaf.set_label(n, rules_active)
                    f_pass += n
                fnode.set_label(f_pass, rules_active)
                c_pass += f_pass
            cnode.set_label(c_pass, rules_active)

        self.result_rows = self.ds.rows_for(self.ticked_keys(),
                                            mask if rules_active else None)
        status = u"Matching: {:,} of {:,}".format(len(self.result_rows),
                                                  len(self.ds))
        notes = []
        no_value = sum(self._missing.values())
        if no_value:
            notes.append(u"{:,} dropped for having no value".format(no_value))
        if bad:
            notes.append(u"{} rule(s) ignored".format(bad))
        status_el = self._el("StatusText")
        status_el.Text = status
        status_el.ToolTip = u"; ".join(notes) if notes else None
        if notes:
            status_el.Text = status + u"  ({})".format(u"; ".join(notes))
        for name in ("SelectButton", "AddSelButton", "IsolateButton"):
            self._el(name).IsEnabled = bool(self.result_rows)
        self.timer.lap(u"refresh ({} rules, {:,} matching)".format(
            len(self.rules), len(self.result_rows)), min_sec=0.1)

    # -- actions ---------------------------------------------------------------
    def _finish(self, action):
        # result_rows is already current unless an edit is still waiting
        # for its debounce tick.
        if self._timer.IsEnabled:
            self._timer.Stop()
            self.refresh()
        if not self.result_rows:
            forms.alert(u"Nothing matches.")
            return
        n = len(self.result_rows)
        if action in ("select", "add") and not self.dry_run and \
                n > core.LARGE_SELECT and not forms.alert(
                    u"Select {:,} elements?\n\nWith this many selected, Revit "
                    u"can stop responding for a long time while it highlights "
                    u"them and rebuilds the Properties palette. Isolate or "
                    u"Report are much lighter.\n\nSelect anyway?".format(n),
                    yes=True, no=True):
            self.timer.write(u"select of {:,} cancelled by user".format(n))
            return
        self.action = action
        self.result_ids = [self.ds.ids[i] for i in self.result_rows]
        self.result_cats = core.category_breakdown(
            self.ds.keys, self.ds.ids, self.result_rows)
        # ids per category, for the Ctrl+Click step-by-step select
        self.result_by_cat = {}
        for i in self.result_rows:
            self.result_by_cat.setdefault(self.ds.keys[i][0], []).append(
                self.ds.ids[i])
        self._close(u"{} clicked".format(action.capitalize()))

    def _on_report(self, sender, args):
        if self._timer.IsEnabled:
            self._timer.Stop()
            self.refresh()
        print_report(self.ds, self.result_rows,
                     u"Advanced Filter: {:,} matching elements"
                     .format(len(self.result_rows)), self.rules)

    # -- presets ---------------------------------------------------------------
    def _preset_data(self):
        ticked = self.ticked_keys()
        types = None
        if len(ticked) != len(self._leaves):
            types = [list(k) for k in sorted(ticked)]
        return {"types": types, "rules": [r.to_dict() for r in self.rules]}

    def _on_save_preset(self, sender, args):
        if not self.presets_path:
            return
        self.refresh()
        presets = core.load_presets(self.presets_path)
        name = forms.ask_for_string(prompt=u"Preset name:",
                                    title=u"Save Advanced Filter preset")
        if not name:
            return
        if name in presets and not forms.alert(
                u"Replace the preset \"{}\"?".format(name), yes=True, no=True):
            return
        presets[name] = self._preset_data()
        try:
            core.save_presets(self.presets_path, presets)
        except Exception as ex:
            forms.alert(u"Couldn't save the preset:\n{}".format(ex))

    def _on_load_preset(self, sender, args):
        presets = core.load_presets(self.presets_path)
        if not presets:
            forms.alert(u"No presets saved yet. Use Save… first.")
            return
        name = forms.SelectFromList.show(sorted(presets),
                                         title=u"Load Advanced Filter preset",
                                         button_name=u"Load")
        if not name:
            return
        self.apply_preset(presets[name])

    def apply_preset(self, data):
        types = data.get("types")
        keys = None if types is None else set(tuple(t) for t in types)
        for k, leaf in self._leaves.items():
            leaf.set_state(keys is None or k in keys)
        self._sync_all()
        self._clear_rules()
        for d in data.get("rules") or []:
            rule = core.Rule.from_dict(d, self.doc)
            if rule is not None:
                self.add_rule(rule)
        if not self._rows:
            self.add_rule()
        self.refresh()
