# -*- coding: utf-8 -*-
"""Distribute Sprinklers V1.2: lay out pendent or upright heads inside
spaces of the linked architectural model, by NFPA 13 standard-spray spacing
(fire-sprinkler-design skill method), and check every head.

Usage:
  1. Open the floor plan of the level.
  2. Set the options in the dialog.
  3. Either click inside each room (Esc to finish), or sketch a region in
     Revit's Filled Region sketch: on Finish the tool runs again by itself
     and lays the heads out.
  4. Confirm the summary.

Shift+Click = dry run (report only, nothing changes).
The logic lives in lib/sprinklerlayout_ui.py, _core.py, _space.py and
_watch.py (the sketch watcher, which is why bundle.yaml keeps the engine
alive: engine: persistent).
"""
from __future__ import print_function

from sprinklerlayout_ui import run

run()
