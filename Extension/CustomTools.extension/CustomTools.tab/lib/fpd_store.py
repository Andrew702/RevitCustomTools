# -*- coding: utf-8 -*-
"""Per-head design data kept on sprinkler instances (Extensible Storage).

Distribute Sprinklers writes the hazard and the NFPA coverage (S along the
branch, L across, in ft) of every head it places; Pipe & Size Sprinklers
reads them back for the hydraulic calculation. One string field holding
JSON, so no unit specs are needed. Invisible to the user; copied with the
element.
"""
from __future__ import print_function

import json

from pyrevit import DB

SCHEMA_GUID = "6b1f0c52-3a8e-4f7d-9c11-5e2a7d4b9f30"
SCHEMA_NAME = "CustomToolsSprinklerDesign"
FIELD = "Data"


def _es():
    from Autodesk.Revit.DB import ExtensibleStorage as ES
    return ES


def _guid():
    from System import Guid
    return Guid(SCHEMA_GUID)


def schema(create=False):
    """The schema, or None when it is not in memory and create is False."""
    ES = _es()
    sc = ES.Schema.Lookup(_guid())
    if sc is not None or not create:
        return sc
    from System import String
    b = ES.SchemaBuilder(_guid())
    b.SetSchemaName(SCHEMA_NAME)
    b.SetReadAccessLevel(ES.AccessLevel.Public)
    b.SetWriteAccessLevel(ES.AccessLevel.Public)
    b.SetDocumentation("CustomTools fire sprinkler design data (JSON)")
    b.AddSimpleField(FIELD, String)
    return b.Finish()


def write(el, data):
    """Store a dict on `el`. Call inside a transaction."""
    from System import String
    ES = _es()
    sc = schema(create=True)
    ent = ES.Entity(sc)
    ent.Set[String](FIELD, json.dumps(data))
    el.SetEntity(ent)


def read(el):
    """The stored dict, or None."""
    try:
        from System import String
        sc = schema()
        if sc is None:
            return None
        ent = el.GetEntity(sc)
        if ent is None or not ent.IsValid():
            return None
        raw = ent.Get[String](FIELD)
        return json.loads(raw) if raw else None
    except Exception:
        return None
