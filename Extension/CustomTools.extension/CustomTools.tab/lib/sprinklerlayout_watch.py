# -*- coding: utf-8 -*-
"""Waits for the Filled Region sketch that Distribute Sprinklers opened, then
runs the button again (one command for the user).

Revit's PostCommand(FilledRegion) only starts after the script ends, so the
script arms a watcher and returns:
* DocumentChanged collects new (non-masking) filled regions in the armed
  view.
* Idling follows the sketch: add-in buttons are greyed out while a sketch is
  open, so CanPostCommand(button) turns False when it opens and True again
  when it closes. Closed with new regions that have a boundary (Finish): the
  watcher stops, leaves a one-shot "fired" note and posts the button; the
  script takes the note and lays the heads out without the dialog. Closed
  with nothing new (Cancel): the watcher just stops.
* It also stops after TIMEOUT, or when the armed model is closed or another
  model becomes active.

The note lives in AppDomain data, never on disk: only a run the watcher
itself posted, within FIRED_SECONDS, skips the dialog. Only one watcher
lives per Revit session; its stop() is kept in the AppDomain too, so a later
click can stop it even from another script engine. The button's bundle.yaml
keeps its engine alive (engine: persistent) so the handlers survive.
"""
from __future__ import print_function

import json
import time

from System import AppDomain, Action, EventHandler
from Autodesk.Revit.DB import ElementClassFilter, FilledRegion
from Autodesk.Revit.DB.Events import DocumentChangedEventArgs
from Autodesk.Revit.UI import RevitCommandId
from Autodesk.Revit.UI.Events import IdlingEventArgs

TIMEOUT = 30 * 60                 # s, the sketch has this long
FIRED_SECONDS = 120               # the posted run must start within this
SLOT = "CustomTools.DistributeSprinklers.watch"
FIRED = "CustomTools.DistributeSprinklers.fired"
BUTTON_CID = "CustomCtrl_%CustomCtrl_%CustomTools%Fire%Distribute Sprinklers"


def button_command():
    """RevitCommandId of the Distribute Sprinklers button, or None."""
    try:
        return RevitCommandId.LookupCommandId(BUTTON_CID)
    except Exception:
        return None


def _set(slot, value):
    try:
        AppDomain.CurrentDomain.SetData(slot, value)
    except Exception:
        pass


def disarm():
    """Stop the watcher left by an earlier click, if any."""
    try:
        stop = AppDomain.CurrentDomain.GetData(SLOT)
        if stop is not None:
            stop.Invoke()
    except Exception:
        pass
    _set(SLOT, None)


def take_fired():
    """The note of a run the watcher just posted ({"view", "dry_run"}),
    cleared once read; None for any other run."""
    try:
        raw = AppDomain.CurrentDomain.GetData(FIRED)
    except Exception:
        raw = None
    _set(FIRED, None)
    if not raw:
        return None
    try:
        note = json.loads(u"{}".format(raw))
    except Exception:
        return None
    if time.time() - float(note.get("t", 0)) > FIRED_SECONDS:
        return None
    return note


def arm(uiapp, doc, view_id, known_ids, cmd, note):
    """Watch for the sketch's regions in view_id. known_ids: region ids
    (int) that existed before; note: dict handed to the posted run."""
    disarm()
    _set(FIRED, None)
    w = _Watcher(uiapp, doc, view_id, known_ids, cmd, note)
    _set(SLOT, Action(w.stop))
    return w


def _int(eid):
    try:
        return eid.Value
    except Exception:
        return eid.IntegerValue


class _Watcher(object):
    def __init__(self, uiapp, doc, view_id, known_ids, cmd, note):
        self.uiapp = uiapp
        self.doc = doc
        self.view_id = view_id
        self.known = set(known_ids)
        self.cmd = cmd
        self.note = dict(note)
        self.found = set()          # ElementIds of the sketched regions
        self.in_sketch = False      # the button was seen greyed out
        self.t0 = time.time()
        self.live = True
        self._dc = EventHandler[DocumentChangedEventArgs](self._on_changed)
        self._idle = EventHandler[IdlingEventArgs](self._on_idle)
        uiapp.Application.DocumentChanged += self._dc
        uiapp.Idling += self._idle

    def stop(self):
        if not self.live:
            return
        self.live = False
        try:
            self.uiapp.Application.DocumentChanged -= self._dc
        except Exception:
            pass
        try:
            self.uiapp.Idling -= self._idle
        except Exception:
            pass
        self.doc = None
        _set(SLOT, None)

    def _doc_ok(self):
        try:
            return self.doc is not None and self.doc.IsValidObject
        except Exception:
            return False

    def _on_changed(self, sender, args):
        try:
            if not self._doc_ok() or not args.GetDocument().Equals(self.doc):
                return
            for eid in args.GetAddedElementIds(ElementClassFilter(FilledRegion)):
                if _int(eid) in self.known:
                    continue
                el = self.doc.GetElement(eid)
                if el is None or el.IsMasking or not el.OwnerViewId.Equals(self.view_id):
                    continue
                self.found.add(eid)
        except Exception:
            self.stop()

    def _ready(self):
        """True when every collected region still exists with a boundary."""
        regions = [self.doc.GetElement(i) for i in self.found]
        regions = [r for r in regions if r is not None]
        self.found = set(r.Id for r in regions)
        if not regions:
            return False
        return all(r.GetBoundaries().Count > 0 for r in regions)

    def _on_idle(self, sender, args):
        uiapp = sender if sender is not None else self.uiapp   # live UIApplication
        try:
            if time.time() - self.t0 > TIMEOUT or not self._doc_ok():
                self.stop()
                return
            uidoc = uiapp.ActiveUIDocument
            if uidoc is None or not uidoc.Document.Equals(self.doc):
                self.stop()
                return
            if not uiapp.CanPostCommand(self.cmd):
                self.in_sketch = True       # the sketch is open
                return
            if not self.in_sketch:
                # not seen greyed out (yet): fire only on finished regions,
                # in case the button stays enabled during the sketch
                if self.found and self._ready():
                    self._fire(uiapp)
                return
            # the sketch has closed: Finish fires, Cancel just stops
            if self._ready():
                self._fire(uiapp)
            else:
                self.stop()
        except Exception:
            self.stop()

    def _fire(self, uiapp):
        self.stop()
        self.note["t"] = time.time()
        _set(FIRED, json.dumps(self.note))
        uiapp.PostCommand(self.cmd)
