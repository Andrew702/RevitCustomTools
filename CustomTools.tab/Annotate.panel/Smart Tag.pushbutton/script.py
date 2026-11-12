# -*- coding: utf-8 -*-
"""Smart Tag: tag pipes with the right tag type per system, one tag per run,
placed where it doesn't overlap other tags, text or pipes.

Usage:
  1. Open a plan, section or elevation.
  2. Select pipes, or select nothing to tag every pipe visible in the view.
  3. Click Smart Tag, pick a tag type for each piping system, click Tag.

Shift+Click = dry run (tags are placed, reported, then removed).
The logic lives in lib/smarttag_ui.py and lib/smarttag_core.py.
"""
from __future__ import print_function

from smarttag_ui import run

run()
