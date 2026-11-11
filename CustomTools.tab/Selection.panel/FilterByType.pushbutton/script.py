# -*- coding: utf-8 -*-
"""Advanced Filter: find elements by Category / Family / Type, size,
orientation and elevation.

Works on the current selection, or on the active view / whole project when
nothing is selected. Tick types in the tree and add rules on:
  - size: width, height, diameter, length, Size text
  - orientation: Horizontal / Vertical / Sloped, slope angle, plan direction,
    rotation in plan, mirrored
  - level and elevation: level, offset from level, middle / top / bottom
    elevation above the Project Base Point
  - any parameter: pick "Parameter..." and choose any instance or type
    parameter found on the elements (Mark, Comments, System Type, flow,
    shared parameters...)
Watch the live match count, then Select, Add to selection, Isolate or
Report. Presets can be saved.

Shift+Click: dry run, reports what would be selected and changes nothing.
Ctrl+Click: timing run, prints how long each step took.
The logic lives in lib/filterbytype_ui.py, advfilter_core.py and
advfilter_window.py.
"""
from __future__ import print_function

from filterbytype_ui import run

run()
