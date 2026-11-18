# -*- coding: utf-8 -*-
"""Batch Align: align the matching face of many elements to ONE reference,
moving each element only in the direction it is free to move, then lock
each one to that reference.

Usage:
  1. Select the elements to align.
  2. Click Batch Align.
  3. Click the ANCHOR: one of the selected components (it stays put), any
     other component/duct/wall, or a reference plane drawn in the project.
  4. For a component: click once more NEAR the line you want to align to
     (its Front/Back/Left/Right/centre reference, a named reference or a
     face) - the closest one is used, like the normal Align tool.
     For a reference plane there is no second click.

Shift+Click = dry run (shows what would happen, changes nothing).
The shared logic lives in lib/batchalign_ui.py and lib/mepalign_core.py.
"""
from batchalign_ui import run

run(orient=False)
