# -*- coding: utf-8 -*-
"""Measure Area: quick area check that adds nothing to the model.

- Elements with an area selected (rooms, spaces, floors, ceilings, roofs,
  walls, filled regions, duct surface area...): shows the total by category.
- Nothing (or nothing with an area) selected: draw a rectangle (2 clicks)
  or a polyline (click corners, Esc or click corner 1 to finish). The area
  shows in the status bar as you draw, then in a dialog.

Works in plan, section, elevation and drafting views. Preview lines are
rolled back: nothing stays in the model and nothing goes on the Undo list.
The logic lives in lib/measurearea_core.py.
"""
from __future__ import print_function

from measurearea_core import run

run()
