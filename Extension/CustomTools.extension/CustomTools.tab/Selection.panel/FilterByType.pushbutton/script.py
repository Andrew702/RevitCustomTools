# -*- coding: utf-8 -*-
"""Filter the current selection by Family / Type and by conditions.

Select elements, click the button, tick whole families and/or single types
(grouped by category, searchable), add conditions like view filter rules
(e.g. Size equals 300x200, Offset > 3000), then Select. The selection is
narrowed to the result. Shift+Click = dry run (report only).
The logic lives in lib/filterbytype_ui.py.
"""
from __future__ import print_function

from filterbytype_ui import run

run()
