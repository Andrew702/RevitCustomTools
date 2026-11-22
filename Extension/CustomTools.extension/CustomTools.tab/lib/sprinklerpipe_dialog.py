# -*- coding: utf-8 -*-
"""Options window of Pipe & Size Sprinklers V2.1. Plain data in and out."""
from __future__ import print_function

import os

from System.Windows import Visibility

from pyrevit import forms

XAML = os.path.join(os.path.dirname(__file__), "sprinklerpipe_dialog.xaml")
TITLE = u"Pipe & Size Sprinklers V2.1"

MODE_ROOM = u"room"
MODE_SIZE = u"size"
MODES = [MODE_ROOM, MODE_SIZE]

METHODS = [(u"schedule", u"NFPA 13 pipe schedule, by heads fed"),
           (u"none", u"Don't size")]
HAZARDS = [(u"auto", u"Auto: from the heads' Distribute data (else Ordinary)"),
           (u"light", u"Light Hazard"),
           (u"oh1", u"Ordinary Hazard")]
BRANCH_DIRS = [(u"auto", u"Auto (least pipe; centre stem only past 8 heads a side)"),
               (u"parallel", u"Parallel to the main (stem across it)"),
               (u"across", u"Across the main (stem along it)")]


def _parse(text, fallback, lowest=None):
    try:
        val = float((text or u"").replace(u",", u".").strip())
    except ValueError:
        return fallback
    if lowest is not None and val < lowest:
        return fallback
    return val


def _fmt(v):
    return u"{:g}".format(round(v, 2))


def _keys(pairs):
    return [k for k, _ in pairs]


class Values(object):
    """What the dialog edits (mm; names, so they can be saved)."""

    SAVED = ("mode", "type_name", "elev_mm", "drop_mm", "row_tol_mm",
             "min_straight_mm", "snap", "extend", "max_ext_mm", "branch_dir",
             "method", "sched_hazard", "reducer_gap_mm", "debug")

    def __init__(self):
        self.mode = MODE_ROOM
        self.type_name = u""
        self.type_id = None
        self.level_id = None
        self.elev_mm = 3300.0         # stem / branch centreline from the level
        self.drop_mm = 25.0
        self.row_tol_mm = 300.0
        self.min_straight_mm = 150.0
        self.snap = True
        self.extend = True
        self.max_ext_mm = 2000.0
        self.branch_dir = u"auto"
        self.method = u"schedule"
        self.sched_hazard = u"auto"
        self.reducer_gap_mm = 150.0
        self.debug = True             # print every step in the output window

    def to_dict(self):
        return dict((k, getattr(self, k)) for k in self.SAVED)

    @classmethod
    def from_dict(cls, d):
        """Saved values; V1.1 keys (riser, hydraulic) are ignored."""
        v = cls()
        for k in cls.SAVED:
            if k not in d:
                continue
            cur = getattr(v, k)
            try:
                if isinstance(cur, bool):
                    val = bool(d[k])
                elif isinstance(cur, float):
                    val = float(d[k])
                else:
                    val = u"{}".format(d[k])
            except Exception:
                continue
            setattr(v, k, val)
        if v.mode not in MODES:
            v.mode = MODE_ROOM
        if v.method not in _keys(METHODS):
            v.method = u"schedule"          # V1.1 'hydraulic'
        if v.sched_hazard not in _keys(HAZARDS):
            v.sched_hazard = u"auto"
        if v.branch_dir not in _keys(BRANCH_DIRS):
            v.branch_dir = u"auto"
        return v


class PipeDialog(forms.WPFWindow):
    """types: [(name, ElementId)]; levels: [(label, ElementId)]
    values: Values (initial; type_id / level_id preselect)
    result after closing: None (cancelled) or the Values."""

    def __init__(self, types, levels, values, dry_run=False):
        forms.WPFWindow.__init__(self, XAML)
        self.result = None
        self.types = types
        self.levels = levels
        self.v = values
        self._radios = {MODE_ROOM: self.RoomRadio, MODE_SIZE: self.SizeRadio}
        self._radios[values.mode].IsChecked = True
        for i, (name, tid) in enumerate(types):
            self.TypeBox.Items.Add(name)
            if values.type_id is not None and tid.Equals(values.type_id):
                self.TypeBox.SelectedIndex = i
        if self.TypeBox.SelectedIndex < 0:
            for i, (name, tid) in enumerate(types):
                if name == values.type_name:
                    self.TypeBox.SelectedIndex = i
        for i, (label, lid) in enumerate(levels):
            self.LevelBox.Items.Add(label)
            if values.level_id is not None and lid.Equals(values.level_id):
                self.LevelBox.SelectedIndex = i
        self._fill(self.BranchDirBox, BRANCH_DIRS, values.branch_dir)
        self._fill(self.MethodBox, METHODS, values.method)
        self._fill(self.HazardBox, HAZARDS, values.sched_hazard)
        self.ElevBox.Text = _fmt(values.elev_mm)
        self.DropBox.Text = _fmt(values.drop_mm)
        self.RowTolBox.Text = _fmt(values.row_tol_mm)
        self.MinStraightBox.Text = _fmt(values.min_straight_mm)
        self.SnapCheck.IsChecked = values.snap
        self.ExtendCheck.IsChecked = values.extend
        self.MaxExtBox.Text = _fmt(values.max_ext_mm)
        self.GapBox.Text = _fmt(values.reducer_gap_mm)
        self.DebugCheck.IsChecked = values.debug
        if dry_run:
            self.Title = TITLE + u" (dry run: rolled back at the end)"
        self._show()
        for rb in self._radios.values():
            rb.Checked += lambda s, a: self._show()
        self.MethodBox.SelectionChanged += lambda s, a: self._show()
        self.OkButton.Click += self._on_ok
        self.CancelButton.Click += lambda s, a: self.Close()

    @staticmethod
    def _fill(box, pairs, current):
        for i, (key, label) in enumerate(pairs):
            box.Items.Add(label)
            if key == current:
                box.SelectedIndex = i
        if box.SelectedIndex < 0:
            box.SelectedIndex = 0

    @staticmethod
    def _picked(box, pairs):
        i = box.SelectedIndex
        return pairs[i][0] if 0 <= i < len(pairs) else pairs[0][0]

    def _mode(self):
        for m, rb in self._radios.items():
            if rb.IsChecked:
                return m
        return MODE_ROOM

    def _show(self):
        mode = self._mode()
        vis = Visibility.Visible
        col = Visibility.Collapsed
        self.PipingCard.Visibility = col if mode == MODE_SIZE else vis
        sized = self._picked(self.MethodBox, METHODS) == u"schedule"
        for el in (self.HazardLabel, self.HazardBox, self.GapLabel, self.GapBox,
                   self.ScheduleHint):
            el.Visibility = vis if sized else col
        if mode == MODE_ROOM:
            self.OkButton.Content = u"Pick room"
        else:
            self.OkButton.Content = u"Pick inlet pipe"

    def _on_ok(self, sender, args):
        v = self.v
        v.mode = self._mode()
        if v.mode != MODE_SIZE:
            ti = self.TypeBox.SelectedIndex
            li = self.LevelBox.SelectedIndex
            if ti < 0 or li < 0:
                self.StatusText.Text = u"Pick the pipe type and the reference level."
                return
            v.type_name, v.type_id = self.types[ti]
            v.level_id = self.levels[li][1]
        v.elev_mm = _parse(self.ElevBox.Text, v.elev_mm)
        v.drop_mm = _parse(self.DropBox.Text, v.drop_mm, 10.0)
        v.row_tol_mm = _parse(self.RowTolBox.Text, v.row_tol_mm, 0.0)
        v.min_straight_mm = _parse(self.MinStraightBox.Text, v.min_straight_mm, 0.0)
        v.snap = bool(self.SnapCheck.IsChecked)
        v.extend = bool(self.ExtendCheck.IsChecked)
        v.max_ext_mm = _parse(self.MaxExtBox.Text, v.max_ext_mm, 0.0)
        v.branch_dir = self._picked(self.BranchDirBox, BRANCH_DIRS)
        v.method = self._picked(self.MethodBox, METHODS)
        v.sched_hazard = self._picked(self.HazardBox, HAZARDS)
        v.reducer_gap_mm = _parse(self.GapBox.Text, v.reducer_gap_mm, 0.0)
        v.debug = bool(self.DebugCheck.IsChecked)
        problem = self._check(v)
        if problem:
            self.StatusText.Text = problem
            return
        self.result = v
        self.Close()

    @staticmethod
    def _check(v):
        if v.mode == MODE_SIZE and v.method == u"none":
            return u"Size only needs the pipe schedule method."
        if v.mode != MODE_SIZE:
            if v.max_ext_mm > 20000:
                return u"Extension limit must be 0-20000 mm."
            if v.min_straight_mm < 100 or v.min_straight_mm > 2000:
                return u"Min straight pipe must be 100-2000 mm."
            if v.row_tol_mm < v.min_straight_mm:
                return u"Row tolerance must be at least the min straight pipe."
            if v.drop_mm > 150:
                return u"Drop size max 150 mm."
            if not -5000 < v.elev_mm < 30000:
                return u"Branch elevation must be -5000 to 30000 mm from the level."
        if v.method == u"schedule" and v.reducer_gap_mm > 1000:
            return u"Reducer distance must be 0-1000 mm."
        return None
