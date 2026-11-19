# -*- coding: utf-8 -*-
"""Distribute Sprinklers V1.1: lay out pendent or upright heads inside
spaces of the linked architectural model, by NFPA 13 standard-spray spacing
(fire-sprinkler-design skill method), and check every head.

Usage:
  1. Open the floor plan of the level.
  2. Set the options in the dialog.
  3. Click inside each space (Esc to finish) or drag a box over rooms.
  4. Confirm the summary.

Shift+Click = dry run (report only, nothing changes).
The logic lives in lib/sprinklerlayout_ui.py, _core.py and _space.py.
"""
from __future__ import print_function

from sprinklerlayout_ui import run

run()
