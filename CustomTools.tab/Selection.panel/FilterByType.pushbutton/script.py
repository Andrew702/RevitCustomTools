# -*- coding: utf-8 -*-
"""Filter the current selection by Family / Type, then by size.

Select elements, click the button, pick whole families and/or single types
from the list (grouped by category, searchable). If what is left comes in
more than one size, pick the sizes to keep (Cancel keeps all sizes). The
selection is narrowed to the result.
The logic lives in lib/filterbytype_ui.py.
"""
from __future__ import print_function

from filterbytype_ui import run

run()
