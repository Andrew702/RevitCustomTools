# -*- coding: utf-8 -*-
import clr
clr.AddReference("AdWindows")
from Autodesk.Windows import ComponentManager
from Autodesk.Revit.UI import RevitCommandId

def walk(items, panel_title):
    for item in items:
        sub = getattr(item, "Items", None)
        if sub:
            walk(sub, panel_title)
            continue
        cid = item.Id
        found = RevitCommandId.LookupCommandId(cid) is not None
        print("{} | {} | lookup ok: {}".format(panel_title, cid, found))

for tab in ComponentManager.Ribbon.Tabs:
    if tab.Title == "CustomTools":
        for panel in tab.Panels:
            walk(panel.Source.Items, panel.Source.Title)