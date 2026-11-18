# -*- coding: utf-8 -*-
"""Size Pipes: size the fire-protection pipes in the active view by the
NFPA 13 Ordinary Hazard pipe schedule (steel), by sprinklers fed downstream.

Usage:
  1. Open the plan view of the level.
  2. Click Size Pipes, read the summary, confirm.
  3. Optionally delete the old pipe tags, then run Smart Tag.

Shift+Click = dry run (report only, nothing changes).
The shared logic lives in lib/sprinklersize_ui.py and sprinklersize_core.py.
"""
from sprinklersize_ui import run

run()
