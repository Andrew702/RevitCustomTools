"""Architectural plan importers -> room dictionaries {name, polygon, hazard?}.

DXF (needs `ezdxf`): closed LWPOLYLINE/POLYLINE room outlines on the room
layer(s); the TEXT/MTEXT label inside each outline becomes the room name.
A label (or layer name) containing LH / OH1 / OH2 / EH1 / EH2 sets the hazard
explicitly; otherwise the name is matched against the occupancy table.

IFC (needs `ifcopenshell` + `shapely`): every IfcSpace footprint (projected
geometry), grouped by IfcBuildingStorey, with Name/LongName as the room name.
"""
import re

HAZ_TOKENS = [("EH2", "eh2"), ("EH1", "eh1"), ("OH2", "oh2"), ("OH1", "oh1"), ("LH", "light"),
              ("NS", "none")]


def _hazard_token(text):
    for tok, hz in HAZ_TOKENS:
        if re.search(rf"(^|[^A-Z0-9]){tok}([^A-Z0-9]|$)", text.upper()):
            return hz
    return None


def _strip_token(text):
    out = text
    for tok, _ in HAZ_TOKENS:
        out = re.sub(rf"[\s\-\(\[]*\b{tok}\b[\)\]]*", "", out, flags=re.I)
    return out.strip(" -_") or text


def rooms_from_dxf(path, room_layers=None, label_layers=None, min_area=1.0):
    import ezdxf
    from . import geometry

    doc = ezdxf.readfile(path)
    msp = doc.modelspace()
    rl = [l.upper() for l in room_layers] if room_layers else None

    def room_layer(name):
        n = name.upper()
        if rl:
            return n in rl
        return any(k in n for k in ("ROOM", "AREA", "SPACE", "ZONE"))

    polys = []
    for e in msp.query("LWPOLYLINE POLYLINE"):
        if not room_layer(e.dxf.layer):
            continue
        closed = e.closed if e.dxftype() == "LWPOLYLINE" else e.is_closed
        if not closed:
            continue
        pts = [(p[0], p[1]) for p in (e.get_points("xy") if e.dxftype() == "LWPOLYLINE" else
                                      [v.dxf.location for v in e.vertices])]
        pts = geometry.clean_polygon(pts)
        if len(pts) >= 3 and geometry.area(pts) >= min_area:
            polys.append(dict(polygon=pts, layer=e.dxf.layer))
    texts = []
    ll = [l.upper() for l in label_layers] if label_layers else None
    for t in msp.query("TEXT MTEXT"):
        if ll and t.dxf.layer.upper() not in ll:
            continue
        txt = t.plain_text() if t.dxftype() == "MTEXT" else t.dxf.text
        ins = t.dxf.insert
        texts.append((txt.replace("\n", " ").strip(), (ins[0], ins[1])))
    rooms = []
    for i, p in enumerate(sorted(polys, key=lambda p: geometry.area(p["polygon"]))):
        labels = [txt for txt, pt in texts if geometry.points_in_polygon([pt], p["polygon"])[0]]
        # nested outlines: prefer labels not already used by a smaller room
        used = {r["_label"] for r in rooms}
        labels = [l for l in labels if l not in used] or labels
        label = labels[0] if labels else f"Room {i + 1}"
        r = dict(name=_strip_token(label), polygon=[list(map(float, pt)) for pt in p["polygon"]], _label=label)
        hz = _hazard_token(label) or _hazard_token(p["layer"])
        if hz:
            r["hazard"] = hz
        rooms.append(r)
    for r in rooms:
        r.pop("_label", None)
    return rooms


def rooms_from_ifc(path):
    import ifcopenshell
    import ifcopenshell.geom
    import ifcopenshell.util.element as uel
    import ifcopenshell.util.unit as uu
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    f = ifcopenshell.open(path)
    scale = uu.calculate_unit_scale(f)  # model units -> metres
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    storeys = {}
    for sp in f.by_type("IfcSpace"):
        try:
            shape = ifcopenshell.geom.create_shape(settings, sp)
        except Exception:
            continue
        v = shape.geometry.verts
        fc = shape.geometry.faces
        xyz = [(v[i], v[i + 1], v[i + 2]) for i in range(0, len(v), 3)]
        tris = []
        for i in range(0, len(fc), 3):
            pts = [xyz[fc[i]][:2], xyz[fc[i + 1]][:2], xyz[fc[i + 2]][:2]]
            poly = Polygon(pts)
            if poly.area > 1e-6:
                tris.append(poly)
        if not tris:
            continue
        fp = unary_union(tris).buffer(0)
        if fp.geom_type == "MultiPolygon":
            fp = max(fp.geoms, key=lambda g: g.area)
        fp = fp.simplify(0.01)
        zmin = min(p[2] for p in xyz)
        zmax = max(p[2] for p in xyz)
        st = uel.get_container(sp) or uel.get_aggregate(sp)
        while st is not None and not st.is_a("IfcBuildingStorey"):
            st = uel.get_aggregate(st)  # spaces nested in zones/spaces
        st_name = st.Name if st is not None else "Unassigned"
        elev = getattr(st, "Elevation", None)
        elev = float(elev) * scale if elev is not None else zmin
        parts = [x for x in (sp.Name, sp.LongName) if x]
        if len(parts) == 2 and parts[0].strip() == parts[1].strip():
            parts = parts[:1]
        name = " ".join(parts) or f"Space {sp.id()}"
        storeys.setdefault(st_name, dict(elevation=elev, rooms=[]))
        storeys[st_name]["rooms"].append(dict(
            name=name, polygon=[[round(x, 4), round(y, 4)] for x, y in list(fp.exterior.coords)[:-1]],
            ceiling_height=round(zmax - zmin, 3)))
    return storeys
