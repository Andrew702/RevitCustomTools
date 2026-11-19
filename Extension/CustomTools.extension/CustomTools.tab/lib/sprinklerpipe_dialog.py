# -*- coding: utf-8 -*-
"""Options window of Pipe & Size Sprinklers. Plain data in and out."""
from __future__ import print_function

import os

from System.Windows import Visibility

from pyrevit import forms

import fpd_data

XAML = os.path.join(os.path.dirname(__file__), "sprinklerpipe_dialog.xaml")

MODE_MAIN = u"main"
MODE_RISER = u"riser"
MODE_SIZE = u"size"
MODES = [MODE_MAIN, MODE_RISER, MODE_SIZE]

METHODS = [(u"hydraulic", u"Hydraulic: design areas, least-cost sizes within the pressure budget"),
           (u"schedule", u"Pipe schedule only: Ordinary Hazard, by heads fed"),
           (u"none", u"Don't size")]
AXES = [(u"auto", u"Auto (best of both grid directions)"),
        (u"x", u"Along the head grid's first axis"),
        (u"y", u"Along the head grid's second axis")]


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


def costs_text(costs):
    """{nominal in: cost} -> 'DN:cost, ...'."""
    parts = []
    for inch in sorted(costs):
        dn = fpd_data.DN_MM.get(inch)
        if dn is not None:
            parts.append(u"{:g}:{:g}".format(dn, costs[inch]))
    return u", ".join(parts)


def parse_costs(text):
    """'25:14, 32:17' -> {1.0: 14, 1.25: 17}; None when unreadable."""
    out = {}
    for part in (text or u"").replace(u";", u",").split(u","):
        part = part.strip()
        if not part:
            continue
        if u":" not in part:
            return None
        a, b = part.split(u":", 1)
        try:
            dn = float(a.strip())
            cost = float(b.strip())
        except ValueError:
            return None
        inch = fpd_data.INCH_OF_DN.get(dn)
        if inch is None or cost <= 0:
            return None
        out[inch] = cost
    return out if len(out) >= 2 else None


class Values(object):
    """What the dialog edits (mm, bar; names, so they can be saved)."""

    SAVED = ("mode", "type_name", "elev_mm", "main_elev_mm", "drop_mm", "main_mm",
             "row_tol_mm", "min_straight_mm", "snap", "extend", "max_ext_mm", "axis",
             "method", "hazard", "budget_bar", "c", "material", "min_head_bar",
             "min_branch_mm", "min_main_mm", "ratio", "vmax_mps", "ga_s", "costs",
             "keep_existing")

    def __init__(self):
        self.mode = MODE_MAIN
        self.type_name = u""
        self.type_id = None
        self.level_id = None
        self.elev_mm = 3300.0         # branch centreline from the level
        self.main_elev_mm = 3600.0    # mode riser: main centreline
        self.drop_mm = 25.0
        self.main_mm = 50.0
        self.row_tol_mm = 300.0
        self.min_straight_mm = 150.0
        self.snap = True
        self.extend = True
        self.max_ext_mm = 2000.0
        self.axis = u"auto"
        self.method = u"hydraulic"
        self.hazard = fpd_data.HAZARDS["oh1"]["label"]
        self.budget_bar = 3.5
        self.c = 120.0
        self.material = u"steel_sch40"
        self.min_head_bar = 0.5
        self.min_branch_mm = 25.0
        self.min_main_mm = 50.0
        self.ratio = 1.5
        self.vmax_mps = 0.0
        self.ga_s = 5.0
        self.costs = costs_text(fpd_data.DEFAULT_PIPE_COST_PER_FT)
        self.keep_existing = True

    def to_dict(self):
        return dict((k, getattr(self, k)) for k in self.SAVED)

    @classmethod
    def from_dict(cls, d):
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
            v.mode = MODE_MAIN
        if v.method not in [m[0] for m in METHODS]:
            v.method = u"hydraulic"
        if v.axis not in [a[0] for a in AXES]:
            v.axis = u"auto"
        if v.material not in fpd_data.MATERIALS:
            v.material = u"steel_sch40"
        if fpd_data.hazard_key(v.hazard) is None:
            v.hazard = fpd_data.HAZARDS["oh1"]["label"]
        if parse_costs(v.costs) is None:
            v.costs = costs_text(fpd_data.DEFAULT_PIPE_COST_PER_FT)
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
        self._radios = {MODE_MAIN: self.MainRadio, MODE_RISER: self.RiserRadio,
                        MODE_SIZE: self.SizeRadio}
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
        self.ElevBox.Text = _fmt(values.elev_mm)
        self.MainElevBox.Text = _fmt(values.main_elev_mm)
        self.DropBox.Text = _fmt(values.drop_mm)
        self.MainSizeBox.Text = _fmt(values.main_mm)
        self.RowTolBox.Text = _fmt(values.row_tol_mm)
        self.MinStraightBox.Text = _fmt(values.min_straight_mm)
        for i, (key, label) in enumerate(AXES):
            self.AxisBox.Items.Add(label)
            if key == values.axis:
                self.AxisBox.SelectedIndex = i
        self.SnapCheck.IsChecked = values.snap
        self.ExtendCheck.IsChecked = values.extend
        self.MaxExtBox.Text = _fmt(values.max_ext_mm)
        for i, (key, label) in enumerate(METHODS):
            self.MethodBox.Items.Add(label)
            if key == values.method:
                self.MethodBox.SelectedIndex = i
        for k in fpd_data.HAZARD_KEYS:
            self.HazardBox.Items.Add(fpd_data.HAZARDS[k]["label"])
        self.HazardBox.SelectedItem = values.hazard
        self.BudgetBox.Text = _fmt(values.budget_bar)
        self.CBox.Text = _fmt(values.c)
        self.MinHeadBox.Text = _fmt(values.min_head_bar)
        self.RatioBox.Text = _fmt(values.ratio)
        self.MinBranchBox.Text = _fmt(values.min_branch_mm)
        self.MinMainBox.Text = _fmt(values.min_main_mm)
        self.VmaxBox.Text = _fmt(values.vmax_mps)
        self.GaBox.Text = _fmt(values.ga_s)
        self._materials = fpd_data.MATERIAL_KEYS
        for i, key in enumerate(self._materials):
            self.MaterialBox.Items.Add(fpd_data.MATERIALS[key]["label"])
            if key == values.material:
                self.MaterialBox.SelectedIndex = i
        self.CostBox.Text = values.costs
        self.KeepCheck.IsChecked = values.keep_existing
        if dry_run:
            self.Title = u"Pipe & Size Sprinklers V1.1 (dry run: rolled back at the end)"
        self._show()
        for rb in self._radios.values():
            rb.Checked += lambda s, a: self._show()
        self.MethodBox.SelectionChanged += lambda s, a: self._show()
        self.OkButton.Click += self._on_ok
        self.CancelButton.Click += lambda s, a: self.Close()

    def _mode(self):
        for m, rb in self._radios.items():
            if rb.IsChecked:
                return m
        return MODE_MAIN

    def _show(self):
        mode = self._mode()
        vis = Visibility.Visible
        col = Visibility.Collapsed
        self.PipingCard.Visibility = col if mode == MODE_SIZE else vis
        riser = mode == MODE_RISER
        for el in (self.MainElevLabel, self.MainElevBox, self.MainSizeLabel,
                   self.MainSizeBox, self.AxisLabel, self.AxisBox):
            el.Visibility = vis if riser else col
        idx = self.MethodBox.SelectedIndex
        method = METHODS[idx][0] if 0 <= idx < len(METHODS) else u"hydraulic"
        hydraulic = method == u"hydraulic"
        self.HydroPanel.Visibility = vis if hydraulic else col
        self.HazardLabel.Visibility = vis if hydraulic else col
        self.HazardBox.Visibility = vis if hydraulic else col
        self.ScheduleHint.Visibility = vis if method == u"schedule" else col
        self.KeepCheck.Visibility = vis if (mode == MODE_MAIN and method != u"none") else col
        if mode != MODE_SIZE:
            self.OkButton.Content = u"Pick heads"
        elif method == u"schedule":
            self.OkButton.Content = u"Pick a pipe"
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
        v.main_elev_mm = _parse(self.MainElevBox.Text, v.main_elev_mm)
        v.drop_mm = _parse(self.DropBox.Text, v.drop_mm, 10.0)
        v.main_mm = _parse(self.MainSizeBox.Text, v.main_mm, 15.0)
        v.row_tol_mm = _parse(self.RowTolBox.Text, v.row_tol_mm, 0.0)
        v.min_straight_mm = _parse(self.MinStraightBox.Text, v.min_straight_mm, 0.0)
        ai = self.AxisBox.SelectedIndex
        v.axis = AXES[ai][0] if 0 <= ai < len(AXES) else u"auto"
        v.snap = bool(self.SnapCheck.IsChecked)
        v.extend = bool(self.ExtendCheck.IsChecked)
        v.max_ext_mm = _parse(self.MaxExtBox.Text, v.max_ext_mm, 0.0)
        mi = self.MethodBox.SelectedIndex
        v.method = METHODS[mi][0] if 0 <= mi < len(METHODS) else u"hydraulic"
        v.hazard = self.HazardBox.SelectedItem or v.hazard
        v.budget_bar = _parse(self.BudgetBox.Text, v.budget_bar, 0.0)
        v.c = _parse(self.CBox.Text, v.c, 0.0)
        v.min_head_bar = _parse(self.MinHeadBox.Text, v.min_head_bar, 0.0)
        v.ratio = _parse(self.RatioBox.Text, v.ratio, 0.0)
        v.min_branch_mm = _parse(self.MinBranchBox.Text, v.min_branch_mm, 0.0)
        v.min_main_mm = _parse(self.MinMainBox.Text, v.min_main_mm, 0.0)
        v.vmax_mps = _parse(self.VmaxBox.Text, v.vmax_mps, 0.0)
        v.ga_s = _parse(self.GaBox.Text, v.ga_s, 0.0)
        mati = self.MaterialBox.SelectedIndex
        if 0 <= mati < len(self._materials):
            v.material = self._materials[mati]
        v.costs = self.CostBox.Text or v.costs
        v.keep_existing = bool(self.KeepCheck.IsChecked)
        problem = self._check(v)
        if problem:
            self.StatusText.Text = problem
            return
        self.result = v
        self.Close()

    @staticmethod
    def _check(v):
        if v.mode != MODE_SIZE:
            if v.max_ext_mm > 20000:
                return u"Extension limit must be 0-20000 mm."
            if v.min_straight_mm < 100 or v.min_straight_mm > 2000:
                return u"Min straight pipe must be 100-2000 mm."
            if v.row_tol_mm < v.min_straight_mm:
                return u"Row tolerance must be at least the min straight pipe."
            if v.drop_mm > 150 or v.main_mm > 300:
                return u"Drop size max 150 mm, main size max 300 mm."
            if not -5000 < v.elev_mm < 30000 or not -5000 < v.main_elev_mm < 30000:
                return u"Elevations must be -5000 to 30000 mm from the level."
        if v.method == u"hydraulic":
            if not 0.5 <= v.budget_bar <= 25:
                return u"Pressure budget must be 0.5-25 bar."
            if not 60 <= v.c <= 160:
                return u"Hazen-Williams C must be 60-160."
            if not 0.1 <= v.min_head_bar <= 10:
                return u"Min head pressure must be 0.1-10 bar."
            if v.min_main_mm < v.min_branch_mm:
                return u"Min main size is smaller than the min branch size."
            if v.ga_s > 120:
                return u"Optimizer time max 120 s."
            if v.ratio and v.ratio < 1.0:
                return u"Over-discharge limit must be 1 or more (0 = off)."
            if parse_costs(v.costs) is None:
                return u"Costs: write DN:cost pairs, e.g. 25:14, 32:17, 40:20."
        return None
