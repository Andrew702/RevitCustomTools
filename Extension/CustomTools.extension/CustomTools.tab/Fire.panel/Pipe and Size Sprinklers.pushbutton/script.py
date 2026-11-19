# -*- coding: utf-8 -*-
"""Pipe & Size Sprinklers V1.1: pipe free heads to a main (picked, or
routed from a riser point), then size the network hydraulically (NFPA 13
design areas, fire-sprinkler-design skill optimizer) or by the pipe
schedule. Size-only mode for networks already piped.

Usage:
  1. Select the heads in a plan view (or pick them after clicking).
  2. Set the mode and options.
  3. Pick the main / click the riser point / pick the inlet pipe.
  4. Confirm the summary.

Shift+Click = dry run (modelled, sized and calculated, then rolled back).
The logic lives in lib/sprinklerpipe_ui.py, sprinklerpipe_core.py,
sprinklermain_core.py, sprinklerhydro_core.py and fpd_*.py.
"""
from __future__ import print_function

from sprinklerpipe_ui import run

run()
