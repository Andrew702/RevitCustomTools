# -*- coding: utf-8 -*-
"""Options window of Distribute Sprinklers.

Plain data in and out: the window fills an Options object and closes. The
caller picks spaces and places heads after it is gone.
"""
from __future__ import print_function

import copy
import os

from pyrevit import forms

import sprinklerlayout_core as core

XAML = os.path.join(os.path.dirname(__file__), "sprinklerlayout_dialog.xaml")

KEYWORDS = {
    core.PENDENT: (u"pendent", u"pendant"),
    core.UPRIGHT: (u"upright",),
}
# names that are the wrong kind for an area layout: listed last
OTHER_WORDS = (u"sidewall", u"side wall", u"side-wall", u"inrack", u"esfr",
               u"nozzle", u"extended")


def _parse(text, fallback, lowest=0.0):
    try:
        val = float((text or u"").replace(u",", u".").strip())
        return val if val > lowest else fallback
    except ValueError:
        return fallback


def _check_values(o):
    """A typo such as 1 mm spacing would make millions of heads."""
    if o.max_spacing_mm < 1000:
        return u"Max spacing must be at least 1000 mm."
    if o.max_area_m2 < 1:
        return u"Max area per head must be at least 1 m²."
    if o.min_spacing_mm > o.max_spacing_mm:
        return u"Min between heads is larger than max spacing."
    if o.min_wall_mm > o.max_spacing_mm / 2.0:
        return u"Min to wall is larger than half the max spacing."
    if not 0 < o.height_mm < 20000:
        return u"Height from level must be 0-20000 mm."
    return None


def _fmt(v):
    return u"{:g}".format(v)


class SprinklerDialog(forms.WPFWindow):
    """types: [(label, ElementId, supported)]
    levels: [(label, ElementId)] sorted by elevation
    opts: core.Options (initial values; opts.level_id is preselected)
    result after closing: None (cancelled) or a copy of the Options."""

    def __init__(self, types, levels, opts, dry_run=False):
        forms.WPFWindow.__init__(self, XAML)
        self.result = None
        self.opts = copy.copy(opts)     # Cancel must not change the saved one
        self.opts.type_by_kind = dict(opts.type_by_kind or {})
        opts = self.opts
        self.types = types
        self.levels = levels
        for i, (label, lid) in enumerate(levels):
            self.LevelBox.Items.Add(label)
            if opts.level_id is not None and lid.Equals(opts.level_id):
                self.LevelBox.SelectedIndex = i
        if self.LevelBox.SelectedIndex < 0 and levels:
            self.LevelBox.SelectedIndex = 0
        self._radios = {core.PENDENT: self.PendentRadio,
                        core.UPRIGHT: self.UprightRadio}
        for h in core.HAZARDS:
            self.HazardBox.Items.Add(h[0])
        self.HazardBox.SelectedItem = opts.hazard
        self._fill_values()
        self.HeightBox.Text = _fmt(opts.height_mm)
        self._picks = {core.PICK_CLICK: self.ClickRadio, core.PICK_BOX: self.BoxRadio,
                       core.PICK_TRACE: self.TraceRadio, core.PICK_WALLS: self.WallsRadio,
                       core.PICK_LINES: self.LinesRadio, core.PICK_SKETCH: self.SketchRadio}
        self._picks.get(opts.pick_mode, self.ClickRadio).IsChecked = True
        self.SkipExistingCheck.IsChecked = opts.skip_existing
        self._radios[opts.kind].IsChecked = True
        self._cur_kind = opts.kind
        self._fill_types(opts.kind, opts.type_by_kind.get(opts.kind))
        if dry_run:
            self.Title = u"Distribute Sprinklers V1.1 (dry run)"

        for kind, rb in self._radios.items():
            rb.Checked += self._make_kind_handler(kind)
        self.HazardBox.SelectionChanged += self._on_hazard
        self.OkButton.Click += self._on_ok
        self.CancelButton.Click += lambda s, a: self.Close()

    # ---------------------------------------------------------------
    def _make_kind_handler(self, kind):
        def handler(sender, args):
            # keep the type picked for the kind we leave, restore the one
            # last used for the new kind
            cur = self._selected_label()
            if cur:
                self.opts.type_by_kind[self._cur_kind] = cur
            self._cur_kind = kind
            self._fill_types(kind, self.opts.type_by_kind.get(kind))
        return handler

    def _selected_label(self):
        idx = self.TypeBox.SelectedIndex
        if 0 <= idx < len(self._shown):
            return self._shown[idx][0]
        return None

    def _kind(self):
        for kind, rb in self._radios.items():
            if rb.IsChecked:
                return kind
        return core.PENDENT

    def _fill_types(self, kind, keep_label):
        """Types whose name fits the kind first, then the rest; keep_label
        ("Family : Type") is preselected when it is loaded."""
        keys = KEYWORDS[kind]
        others = [k for kk, v in KEYWORDS.items() if kk != kind for k in v]
        others.extend(OTHER_WORDS)

        def rank(t):
            low = t[0].lower()
            if any(k in low for k in keys):
                return 0
            if any(k in low for k in others):
                return 2
            return 1
        self._shown = sorted(self.types, key=lambda t: (rank(t), t[0]))
        self.TypeBox.Items.Clear()
        sel = 0
        for i, (label, tid, ok) in enumerate(self._shown):
            self.TypeBox.Items.Add(label if ok else u"{}  (hosted: not supported)".format(label))
            if keep_label and label == keep_label:
                sel = i
        if self._shown:
            self.TypeBox.SelectedIndex = sel

    def _fill_values(self):
        o = self.opts
        self.MaxSpacingBox.Text = _fmt(o.max_spacing_mm)
        self.MaxAreaBox.Text = _fmt(o.max_area_m2)
        self.MinWallBox.Text = _fmt(o.min_wall_mm)
        self.MinSpacingBox.Text = _fmt(o.min_spacing_mm)
        self.HazardHint.Text = core.hazard_hint(o.hazard)

    def _on_hazard(self, sender, args):
        name = self.HazardBox.SelectedItem
        if name:
            self.opts.apply_hazard(name)
            self._fill_values()

    def _on_ok(self, sender, args):
        idx = self.TypeBox.SelectedIndex
        if idx < 0 or idx >= len(self._shown):
            self.StatusText.Text = u"Pick a sprinkler family type."
            return
        label, tid, ok = self._shown[idx]
        if not ok:
            self.StatusText.Text = (u"This family is hosted (face/wall based). "
                                   u"Pick a level- or work-plane-based type.")
            return
        li = self.LevelBox.SelectedIndex
        if li < 0 or li >= len(self.levels):
            self.StatusText.Text = u"Pick the reference level."
            return
        o = self.opts
        o.kind = self._kind()
        o.symbol_id = tid
        o.type_by_kind[o.kind] = label
        o.level_id = self.levels[li][1]
        o.height_mm = _parse(self.HeightBox.Text, o.height_mm)
        o.hazard = self.HazardBox.SelectedItem or o.hazard
        o.max_spacing_mm = _parse(self.MaxSpacingBox.Text, o.max_spacing_mm)
        o.max_area_m2 = _parse(self.MaxAreaBox.Text, o.max_area_m2)
        o.max_wall_mm = o.max_spacing_mm / 2.0
        o.min_wall_mm = _parse(self.MinWallBox.Text, o.min_wall_mm, -1.0)
        o.min_spacing_mm = _parse(self.MinSpacingBox.Text, o.min_spacing_mm, -1.0)
        o.pick_mode = core.PICK_CLICK
        for mode, rb in self._picks.items():
            if rb.IsChecked:
                o.pick_mode = mode
        o.skip_existing = bool(self.SkipExistingCheck.IsChecked)
        problem = _check_values(o)
        if problem:
            self.StatusText.Text = problem
            return
        self.result = o
        self.Close()
