# -*- coding: utf-8 -*-
"""CustomTools startup: registers the palette, starts Selection History,
and hides the ribbon panels that now live in the palette.

If CustomTools.extension already has a startup.py, add these lines to it
instead of replacing it.
"""
from pyrevit import script

try:
    import customtools_palette
    customtools_palette.start()
except Exception as ex:
    script.get_logger().error("CustomTools palette failed to start: {}".format(ex))
