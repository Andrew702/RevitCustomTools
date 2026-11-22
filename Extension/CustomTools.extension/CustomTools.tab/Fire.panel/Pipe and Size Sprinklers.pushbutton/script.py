# -*- coding: utf-8 -*-
"""Pipe & Size Sprinklers V2.1: pipe the free heads of ONE room to a main
on an F (one stem, branch lines off it, every new pipe inside the room, one
tee on the main), then size the room's pipes by the NFPA 13 pipe schedule.
Size-only mode for networks already piped.

Usage:
  1. Open the plan view of the level; set the options.
  2. Click inside the room (or select a filled region outlining it first).
  3. Pick the main.
  4. Confirm the summary.

Shift+Click = dry run (modelled and sized, then rolled back).
The logic lives in lib/sprinklerpipe_ui.py, sprinklerroom_core.py,
sprinklerpipe_core.py and sprinklersize_core.py.
"""
from __future__ import print_function

from sprinklerpipe_ui import run

run()
