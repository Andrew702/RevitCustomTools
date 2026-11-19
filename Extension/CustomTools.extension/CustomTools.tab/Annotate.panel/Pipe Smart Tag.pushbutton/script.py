# -*- coding: utf-8 -*-
"""Pipe Smart Tag: tag pipes with the right tag type per system, one tag per
run, placed close to the pipe where it doesn't overlap other tags, text,
pipes or (where possible) the linked model.

Usage:
  1. Open a plan, section or elevation.
  2. Select pipes, or select nothing to tag every pipe visible in the view.
  3. Click Pipe Smart Tag, pick a tag type for each piping system, set the
     distance from the pipe, click Tag.

Shift+Click = dry run (tags are placed, reported, then removed).
The logic lives in lib/smarttag_ui.py and lib/smarttag_core.py.
"""
from __future__ import print_function

from smarttag_ui import run

run()
