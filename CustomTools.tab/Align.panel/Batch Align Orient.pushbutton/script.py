# -*- coding: utf-8 -*-
"""Batch Align + Orient: like Batch Align, but each component is first
turned to face the same way as the anchor, so e.g. dampers end up flush
side by side instead of face to face. Then it is aligned and locked.

Orientation comes from the anchor component. If the anchor is a reference
plane, duct or wall (no "front"), the first selected component is used.
Inline (connected) components are disconnected, turned about their duct
axis and reconnected; if a connection can't be restored, the element is
rolled back and skipped.

Shift+Click = dry run (shows what would happen, changes nothing).
"""
from batchalign_ui import run

run(orient=True)
