---
name: revit-api-check
description: Verify that a Revit API class/method/property/enum exists and behaves as expected in Revit 2025 before using it in CustomTools code. Use whenever unsure about an API member, overload, or deprecation.
---

# Revit API check (Revit 2025)

Work through these in order and stop at the first one that settles it:

1. **Offline reference.** Use the `revit-api-reference` skill (works with Revit closed). Grep its `INDEX.md` for `| TypeName |` to find the topic file, then grep that file for `] TypeName` and read only that section. It is generated from the installed Revit 2025 DLL, so whether a member exists, its name and its signature are exact. It says nothing about runtime behaviour.
2. **Docs.** WebFetch `https://www.revitapidocs.com/2025/` and search for the member, or use the class page. Check the "since" and "obsolete" notes.
3. **pyRevit wrappers.** Grep `%APPDATA%\pyRevit-Master\pyrevitlib\pyrevit` (for example `revit/`, `forms/`, `script.py`) for helpers already in place.

## Known 2024–2025 traps
- `ElementId.IntegerValue` is obsolete. Use `.Value`, or `core.eid_int()`.
- `DisplayUnitType`, `ParameterType` and `UnitType` are removed. Use `ForgeTypeId`: `UnitTypeId.Millimeters`, `SpecTypeId.Length`.
- `BuiltInParameterGroup` is replaced by `GroupTypeId`.
- `ElementId(int)` takes an Int64 in 2024+. Passing an `int` from IronPython is fine.
- `UnitUtils.ConvertToInternalUnits(value, UnitTypeId.Millimeters)`.

Report what you found, with the source (offline reference, docs or pyrevitlib), before writing code that depends on it.
