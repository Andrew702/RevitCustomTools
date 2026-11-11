# -*- coding: utf-8 -*-
"""Advanced Filter: find elements by Category / Family / Type and by size.

Works on the current selection, or on the active view / whole project when
nothing is selected. Tick types in the tree, add size or length rules
(width, height, diameter, length, size text), watch the live match count,
then Select, Add to selection, Isolate or Report. Presets can be saved.

Shift+Click: dry run, reports what would be selected and changes nothing.
The logic lives in lib/filterbytype_ui.py, advfilter_core.py and
advfilter_window.py.
"""
from __future__ import print_function

from filterbytype_ui import run

run()
