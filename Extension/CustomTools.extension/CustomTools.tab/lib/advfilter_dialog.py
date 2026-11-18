# -*- coding: utf-8 -*-
"""Modal window of the Advanced Filter: tick families / types on the left,
add "parameter / operator / value" conditions on the right.

Crash safety (an earlier WPF version took Revit down inside SetElementIds):
- modal ShowDialog only: no timers, no Idling handlers, no live count;
- the window holds ids, strings and ParamInfo (plain data), never Elements;
- buttons only set `result` and Close(); the caller selects AFTER the window
  is gone (see filterbytype_ui.run).
"""
from __future__ import print_function

import os

from System.Windows import GridLength, GridUnitType, Thickness
from System.Windows.Controls import (Grid, ColumnDefinition, ComboBox, Button,
                                     ComboBoxItem)
from System.Windows.Media import SolidColorBrush, Color

from pyrevit import forms

import advfilter_rules as rules_core

XAML = os.path.join(os.path.dirname(__file__), "advfilter_dialog.xaml")

ALL_GROUP = u"<All categories>"
FAMILY_GROUP = u"<Families>"

_RED = SolidColorBrush(Color.FromRgb(0xC0, 0x30, 0x30))
_TEXT = SolidColorBrush(Color.FromRgb(0x25, 0x2A, 0x31))


class Entry(object):
    """One line of the family / type list (plain data)."""

    def __init__(self, key, cat, shown, is_family):
        self.key = key            # unique text, "[Category] shown"
        self.cat = cat
        self.shown = shown
        self.is_family = is_family


class _RuleRow(object):
    def __init__(self, grid, param_box, op_box, value_box):
        self.grid = grid
        self.param_box = param_box
        self.op_box = op_box
        self.value_box = value_box
        self.ops = []             # [(op key, label)] shown in op_box
        self.value_map = None     # {shown: raw} for the value dropdown


class AdvFilterDialog(forms.WPFWindow):
    """result after closing: None (cancelled) or
    {"keys": [entry keys ticked], "rules": [Rule], "mode": MODE_ALL/ANY}."""

    def __init__(self, doc, all_ids, entries, lookup, params, dry_run=False):
        forms.WPFWindow.__init__(self, XAML)
        self.doc = doc
        self.all_ids = list(all_ids)
        self.entries = entries
        self.lookup = lookup      # entry key -> [ElementId]
        self.params = params      # [ParamInfo]
        self.result = None
        self._checked = set()     # entry keys ticked
        self._shown = {}          # text in the list -> entry key
        self._filling = False
        self._rows = []
        self._value_cache = {}

        cats = sorted(set(e.cat for e in entries), key=lambda c: c.lower())
        groups = [ALL_GROUP]
        if any(e.is_family for e in entries):
            groups.append(FAMILY_GROUP)
        for name in groups + cats:
            self.CategoryBox.Items.Add(name)
        self.CategoryBox.SelectedIndex = 0
        self.CategoryBox.SelectionChanged += self._on_filter
        self.SearchBox.TextChanged += self._on_filter
        self.TypeList.SelectionChanged += self._on_checked
        self.CheckShownButton.Click += self._on_check_shown
        self.ClearButton.Click += self._on_clear
        self.AddRuleButton.Click += lambda s, a: self.add_row()
        self.CountButton.Click += self._on_count
        self.SelectButton.Click += self._on_select
        if dry_run:
            self.SelectButton.Content = u"Report (dry run)"
            self.Title = u"Advanced Filter (dry run)"

        self._fill_list()
        self._update_picked()
        self.add_row()
        self._status(u"{:,} elements selected.".format(len(self.all_ids)))

    # -- family / type list ----------------------------------------------------
    def _visible(self):
        group = self.CategoryBox.SelectedItem or ALL_GROUP
        words = (self.SearchBox.Text or u"").lower().split()
        for e in self.entries:
            if group == FAMILY_GROUP:
                if not e.is_family:
                    continue
                text = e.key
            elif group == ALL_GROUP:
                if e.is_family:
                    continue
                text = e.key
            else:
                if e.cat != group:
                    continue
                text = e.shown
            low = text.lower()
            if all(w in low for w in words):
                yield text, e.key

    def _fill_list(self):
        self._filling = True
        try:
            self.TypeList.SelectedItems.Clear()
            self.TypeList.Items.Clear()
            self._shown = {}
            for text, key in self._visible():
                self._shown[text] = key
                self.TypeList.Items.Add(text)
            for text, key in self._shown.items():
                if key in self._checked:
                    self.TypeList.SelectedItems.Add(text)
        finally:
            self._filling = False

    def _on_filter(self, sender, args):
        self._fill_list()

    def _on_checked(self, sender, args):
        if self._filling:
            return
        for text in args.AddedItems:
            key = self._shown.get(text)
            if key is not None:
                self._checked.add(key)
        for text in args.RemovedItems:
            self._checked.discard(self._shown.get(text))
        self._update_picked()

    def _on_check_shown(self, sender, args):
        self._checked.update(self._shown.values())
        self._fill_list()
        self._update_picked()

    def _on_clear(self, sender, args):
        self._checked.clear()
        self._fill_list()
        self._update_picked()

    def picked_ids(self):
        """Ids of the ticked entries (all elements if nothing is ticked)."""
        if not self._checked:
            return list(self.all_ids)
        seen = set()
        result = []
        for key in self._checked:
            for eid in self.lookup.get(key, ()):
                k = eid.ToString()
                if k not in seen:
                    seen.add(k)
                    result.append(eid)
        return result

    def _update_picked(self):
        for row in self._rows:
            row.value_map = None   # reload for the new families / types
        if not self._checked:
            self.PickedText.Text = u"Nothing ticked = all {:,} elements".format(
                len(self.all_ids))
        else:
            self.PickedText.Text = u"{} ticked, {:,} elements".format(
                len(self._checked), len(self.picked_ids()))

    # -- conditions ------------------------------------------------------------
    def add_row(self):
        grid = Grid()
        grid.Margin = Thickness(0, 0, 0, 6)
        for width in (5, 4, 4):
            col = ColumnDefinition()
            col.Width = GridLength(width, GridUnitType.Star)
            grid.ColumnDefinitions.Add(col)
        col = ColumnDefinition()
        col.Width = GridLength.Auto
        grid.ColumnDefinitions.Add(col)

        param_box = ComboBox()
        param_box.IsEditable = True          # type to jump to a parameter
        param_box.IsTextSearchEnabled = True
        param_box.ToolTip = u"Parameter"
        for info in self.params:
            param_box.Items.Add(info.label)
        op_box = ComboBox()
        op_box.Margin = Thickness(4, 0, 0, 0)
        value_box = ComboBox()
        value_box.IsEditable = True
        value_box.Margin = Thickness(4, 0, 0, 0)
        value_box.ToolTip = u"Value: pick one found in the elements, or type"
        remove = Button()
        remove.Content = u"✕"
        remove.MinWidth = 0
        remove.Padding = Thickness(6, 0, 6, 0)
        remove.ToolTip = u"Remove this condition"

        for i, ctl in enumerate((param_box, op_box, value_box, remove)):
            Grid.SetColumn(ctl, i)
            grid.Children.Add(ctl)

        row = _RuleRow(grid, param_box, op_box, value_box)
        param_box.SelectionChanged += lambda s, a: self._on_param(row)
        op_box.SelectionChanged += lambda s, a: self._on_op(row)
        value_box.DropDownOpened += lambda s, a: self._load_values(row)
        remove.Click += lambda s, a: self._remove_row(row)
        self._rows.append(row)
        self.RulesPanel.Children.Add(grid)
        return row

    def _remove_row(self, row):
        self.RulesPanel.Children.Remove(row.grid)
        if row in self._rows:
            self._rows.remove(row)

    def _info(self, row):
        i = row.param_box.SelectedIndex
        return self.params[i] if 0 <= i < len(self.params) else None

    def _on_param(self, row):
        info = self._info(row)
        row.op_box.Items.Clear()
        row.value_box.Items.Clear()
        row.value_box.Text = u""
        row.value_map = None
        row.ops = []
        if info is None:
            return
        row.ops = rules_core.ops_for(info)
        for _op, label in row.ops:
            row.op_box.Items.Add(label)
        row.op_box.SelectedIndex = 0 if row.ops else -1

    def _load_values(self, row):
        """Fill the value dropdown with the values found in the elements.
        Runs when the dropdown opens (not while typing a parameter name) and
        is cached per parameter and set of ticked families / types."""
        info = self._info(row)
        if info is None or row.value_map is not None:
            return
        key = (info.key, frozenset(self._checked))
        if key not in self._value_cache:
            try:
                self._value_cache[key] = rules_core.distinct_values(
                    self.doc, self.picked_ids(), info)
            except Exception as ex:
                self._status(u"Couldn't read values of {}: {}".format(
                    info.label, ex), error=True)
                return
        row.value_map = self._value_cache[key]
        text = row.value_box.Text
        row.value_box.Items.Clear()
        for shown in row.value_map:
            item = ComboBoxItem()
            item.Content = shown
            row.value_box.Items.Add(item)
        row.value_box.Text = text

    def _on_op(self, row):
        i = row.op_box.SelectedIndex
        op = row.ops[i][0] if 0 <= i < len(row.ops) else None
        row.value_box.IsEnabled = op not in rules_core.NO_VALUE_OPS

    def build_rules(self):
        """[Rule] from the rows (rows without a parameter are skipped).
        Raises ValueError with a message for the user."""
        result = []
        for row in self._rows:
            info = self._info(row)
            if info is None:
                if (row.param_box.Text or u"").strip():
                    raise ValueError(u"\"{}\" is not a parameter of these "
                                     u"elements".format(row.param_box.Text))
                continue
            i = row.op_box.SelectedIndex
            if not 0 <= i < len(row.ops):
                raise ValueError(u"{}: pick an operator".format(info.label))
            if info.storage in (rules_core.S_DOUBLE, rules_core.S_INTEGER,
                                rules_core.S_ID):
                self._load_values(row)     # typed text may match a listed value
            result.append(rules_core.make_rule(
                self.doc, info, row.ops[i][0], row.value_box.Text,
                row.value_map))
        return result

    def mode(self):
        return (rules_core.MODE_ANY if self.AnyRadio.IsChecked
                else rules_core.MODE_ALL)

    # -- buttons ---------------------------------------------------------------
    def _status(self, text, error=False):
        self.StatusText.Text = text
        self.StatusText.Foreground = _RED if error else _TEXT

    def _on_count(self, sender, args):
        try:
            rules = self.build_rules()
            ids = rules_core.apply_rules(self.doc, self.picked_ids(), rules,
                                         self.mode())
        except ValueError as ex:
            self._status(u"{}".format(ex), error=True)
            return
        except Exception as ex:
            self._status(u"Couldn't apply the conditions: {}".format(ex),
                         error=True)
            return
        self._status(u"{:,} of {:,} selected elements match.".format(
            len(ids), len(self.all_ids)))

    def _on_select(self, sender, args):
        try:
            rules = self.build_rules()
        except ValueError as ex:
            self._status(u"{}".format(ex), error=True)
            return
        self.result = {"keys": list(self._checked), "rules": rules,
                       "mode": self.mode()}
        self.Close()

    def clear(self):
        """After closing: drop rows, list items and data, so nothing of the
        window is still referenced when the caller changes the selection."""
        self._filling = True
        try:
            self.RulesPanel.Children.Clear()
            self.TypeList.Items.Clear()
        except Exception:
            pass
        self._rows = []
        self.entries = []
        self.lookup = {}
        self.params = []
        self.all_ids = []
        self._value_cache = {}
        self.doc = None
