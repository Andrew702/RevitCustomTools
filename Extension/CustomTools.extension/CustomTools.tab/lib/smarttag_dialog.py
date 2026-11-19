# -*- coding: utf-8 -*-
"""Modal window of Pipe Smart Tag: pick a pipe tag type for every piping system
found, plus a few placement options.

Like the Advanced Filter dialog, the window only holds plain data (strings
and ElementIds) and only sets `result` and closes. The caller tags AFTER
the window is gone (see smarttag_ui.run).
"""
from __future__ import print_function

import os

from System.Windows import GridLength, GridUnitType, Thickness
from System.Windows.Controls import (Grid, ColumnDefinition, ComboBox,
                                     TextBlock)
from System.Windows import VerticalAlignment

from pyrevit import forms

XAML = os.path.join(os.path.dirname(__file__), "smarttag_dialog.xaml")

SKIP = u"<Skip>"


def _parse(text, fallback, lowest=0.0):
    try:
        val = float((text or u"").replace(u",", u".").strip())
        return val if val >= lowest else fallback
    except ValueError:
        return fallback


# A negative distance pulls the tag into the empty padding Revit keeps
# around a tag label, so the text itself gets closer to the pipe.
MIN_OFFSET_MM = -3.0


class SmartTagDialog(forms.WPFWindow):
    """systems: [(system name, pipe count)]
    tag_types: [(label, ElementId)]
    chosen: {system name: tag label or SKIP} (remembered choices)
    opts: smarttag_core.Options (initial values)

    result after closing: None (cancelled) or
    {"map": {system name: tag label or SKIP}, "opts": Options}"""

    def __init__(self, systems, tag_types, chosen, default_label, opts,
                 dry_run=False):
        forms.WPFWindow.__init__(self, XAML)
        self.result = None
        self.opts = opts
        self.labels = [t[0] for t in tag_types]
        self._boxes = []

        for name, count in systems:
            pick = chosen.get(name)
            if pick != SKIP and pick not in self.labels:
                pick = default_label
            self._add_row(name, count, pick)

        self.MinLengthBox.Text = u"{:g}".format(opts.min_length_mm)
        self.OffsetBox.Text = u"{:g}".format(opts.offset_mm)
        self.GapBox.Text = u"{:g}".format(opts.gap_mm)
        self.LinkCheck.IsChecked = opts.avoid_link
        self.PerRunCheck.IsChecked = not opts.per_segment
        self.LeaderCheck.IsChecked = opts.leaders
        self.FollowCheck.IsChecked = opts.follow_pipe
        self.StackCheck.IsChecked = opts.stack
        self.ShortCheck.IsChecked = opts.skip_short

        total = sum(c for _, c in systems)
        self.StatusText.Text = u"{:,} pipes in {} system{}.".format(
            total, len(systems), u"" if len(systems) == 1 else u"s")
        if dry_run:
            self.TagButton.Content = u"Report (dry run)"
            self.Title = u"Pipe Smart Tag_V1.0 (dry run)"

        self.TagButton.Click += self._on_tag
        self.CancelButton.Click += lambda s, a: self.Close()

    def _add_row(self, name, count, pick):
        grid = Grid()
        grid.Margin = Thickness(0, 0, 0, 6)
        for w in (GridLength(1, GridUnitType.Star),
                  GridLength(8),
                  GridLength(1.4, GridUnitType.Star)):
            col = ColumnDefinition()
            col.Width = w
            grid.ColumnDefinitions.Add(col)

        label = TextBlock()
        label.Text = u"{}  ({})".format(name, count)
        label.VerticalAlignment = VerticalAlignment.Center
        label.ToolTip = name
        Grid.SetColumn(label, 0)
        grid.Children.Add(label)

        box = ComboBox()
        box.Items.Add(SKIP)
        for text in self.labels:
            box.Items.Add(text)
        box.SelectedItem = pick if pick else SKIP
        Grid.SetColumn(box, 2)
        grid.Children.Add(box)

        self.SystemsPanel.Children.Add(grid)
        self._boxes.append((name, box))

    def _on_tag(self, sender, args):
        mapping = {}
        for name, box in self._boxes:
            mapping[name] = box.SelectedItem or SKIP
        if all(v == SKIP for v in mapping.values()):
            self.StatusText.Text = u"Every system is set to <Skip>."
            return
        o = self.opts
        o.min_length_mm = _parse(self.MinLengthBox.Text, o.min_length_mm)
        o.offset_mm = _parse(self.OffsetBox.Text, o.offset_mm, MIN_OFFSET_MM)
        o.gap_mm = _parse(self.GapBox.Text, o.gap_mm)
        o.avoid_link = bool(self.LinkCheck.IsChecked)
        o.per_segment = not bool(self.PerRunCheck.IsChecked)
        o.leaders = bool(self.LeaderCheck.IsChecked)
        o.follow_pipe = bool(self.FollowCheck.IsChecked)
        o.stack = bool(self.StackCheck.IsChecked)
        o.skip_short = bool(self.ShortCheck.IsChecked)
        self.result = {"map": mapping, "opts": o}
        self.Close()
