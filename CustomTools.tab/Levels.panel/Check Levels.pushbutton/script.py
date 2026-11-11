# -*- coding: utf-8 -*-
"""Check Levels: find MEP elements whose level association will break
connections when a level's elevation changes, and re-associate the ones the
API allows to their connected run's level, without moving them.

Usage: select elements (or nothing, to scan the active view) -> click Check
Levels -> read the report -> choose Fix or Report only.
Shift+Click: dry run (nothing is kept).
The logic lives in lib/levelcheck_ui.py and lib/levelcheck_core.py.
"""
from __future__ import print_function

from levelcheck_ui import run

run()
