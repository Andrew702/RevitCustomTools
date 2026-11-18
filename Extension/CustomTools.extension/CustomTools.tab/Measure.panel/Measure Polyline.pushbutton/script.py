# -*- coding: utf-8 -*-
"""Measure Polyline: click the corners of a shape in the view to get its
area and perimeter. Press Esc or click the first corner to finish. Adds
nothing to the model.

Works in plan, section, elevation and drafting views. The logic lives in
lib/measurearea_core.py.
"""
from __future__ import print_function

from measurearea_core import run, OPT_POLY

run(OPT_POLY)
