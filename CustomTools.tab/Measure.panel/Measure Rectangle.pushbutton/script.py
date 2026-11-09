# -*- coding: utf-8 -*-
"""Measure Rectangle: click 2 opposite corners in the view to get the area,
size and perimeter of that rectangle. Adds nothing to the model.

Works in plan, section, elevation and drafting views. The logic lives in
lib/measurearea_core.py.
"""
from __future__ import print_function

from measurearea_core import run, OPT_RECT

run(OPT_RECT)
