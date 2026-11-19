# -*- coding: utf-8 -*-
"""UI flow for the "Pipe Smart Tag" button.

1. Pipes = the current selection, or every pipe visible in the active view
   when nothing is selected.
2. Dialog: tag type per piping system (remembered per project) + options.
3. One tag per run (same system + size, through elbows / couplings / valves,
   stopping at tees), on the longest visible segment, at the chosen distance
   from the pipe, in the first spot that does not overlap other tags, text,
   fittings or pipes, preferring spots off the linked model.
4. Report. Shift+Click = dry run: tags are placed, reported, rolled back.
"""
from __future__ import print_function

import io
import json

from pyrevit import revit, DB, forms, script, EXEC_PARAMS
from Autodesk.Revit.DB.Plumbing import Pipe

import mepalign_core as mep
import smarttag_core as core
from smarttag_dialog import SmartTagDialog, SKIP

TOOL = "Pipe Smart Tag_V1.0"
SETTINGS_ID = "SmartTag"          # kept: remembered choices survive the rename
SETTINGS_VERSION = 3

# Set by run(): lib modules are cached between clicks.
doc = None
uidoc = None
view = None


# --------------------------------------------------------------------------
# Remembered settings (per project)
# --------------------------------------------------------------------------
def _settings_file():
    try:
        return script.get_document_data_file(SETTINGS_ID, "json")
    except Exception:
        return None


def load_settings():
    path = _settings_file()
    if not path:
        return {}
    try:
        with io.open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_settings(mapping, opts):
    path = _settings_file()
    if not path:
        return
    data = {
        "map": mapping,
        "min_length_mm": opts.min_length_mm,
        "offset_mm": opts.offset_mm,
        "gap_mm": opts.gap_mm,
        "per_segment": opts.per_segment,
        "leaders": opts.leaders,
        "follow_pipe": opts.follow_pipe,
        "stack": opts.stack,
        "skip_short": opts.skip_short,
        "avoid_link": opts.avoid_link,
        "version": SETTINGS_VERSION,
    }
    try:
        text = json.dumps(data, indent=2, ensure_ascii=False)
        with io.open(path, "w", encoding="utf-8") as f:
            f.write(u"{}".format(text))
    except Exception:
        pass


def options_from(saved):
    o = core.Options()
    version = saved.get("version", 1)
    keys = ["min_length_mm", "gap_mm", "offset_mm"]
    if version < 2:
        keys.remove("gap_mm")        # v1 default gap (1.5 mm) was too wide
    for key in keys:
        try:
            setattr(o, key, float(saved.get(key, getattr(o, key))))
        except (TypeError, ValueError):
            pass
    flags = ["per_segment", "leaders", "follow_pipe", "stack", "skip_short",
             "avoid_link"]
    if version < 3:
        flags.remove("leaders")      # v3: tags sit beside the pipe by default
    for key in flags:
        if key in saved:
            setattr(o, key, bool(saved[key]))
    return o


# --------------------------------------------------------------------------
# Run
# --------------------------------------------------------------------------
def _check_view(v):
    if v is None or v.IsTemplate:
        return False
    if isinstance(v, DB.ViewPlan):
        return True
    return isinstance(v, DB.ViewSection)


def _scope_pipes():
    sel = [doc.GetElement(i) for i in uidoc.Selection.GetElementIds()]
    if sel:
        visible = set(mep.eid_int(p.Id) for p in core.view_pipes(doc, view))
        pipes = [e for e in sel if isinstance(e, Pipe) and
                 mep.eid_int(e.Id) in visible]
        return pipes, True
    return core.view_pipes(doc, view), False


def run():
    global doc, uidoc, view
    doc = revit.doc
    uidoc = revit.uidoc
    view = doc.ActiveView
    output = script.get_output()
    dry_run = bool(EXEC_PARAMS.config_mode)     # Shift+Click

    # ---- 1. Checks and scope ----------------------------------------------
    if not _check_view(view):
        forms.alert("Pipe Smart Tag works in plan, section and elevation "
                    "views.\n\n"
                    "Open one of those and run it again.", exitscript=True)

    pipes, from_selection = _scope_pipes()
    if not pipes:
        forms.alert("No pipes to tag." if not from_selection else
                    "The selection has no pipes visible in this view.",
                    exitscript=True)

    tag_types = core.pipe_tag_types(doc)
    if not tag_types:
        forms.alert("No pipe tag family is loaded in this project.\n\n"
                    "Load one (Insert > Load Autodesk Family > Annotations > "
                    "Mechanical > Pipe) and run it again.", exitscript=True)
    label_to_id = dict(tag_types)
    default_id = core.default_pipe_tag(doc)
    default_label = None
    for label, tid in tag_types:
        if default_id is not None and tid == default_id:
            default_label = label
    if default_label is None:
        default_label = tag_types[0][0]

    systems = {}
    for p in pipes:
        name = core.system_type_name(doc, p)
        systems[name] = systems.get(name, 0) + 1
    system_rows = sorted(systems.items(), key=lambda x: x[0].lower())

    # ---- 2. Dialog ----------------------------------------------------------
    saved = load_settings()
    opts = options_from(saved)
    dlg = SmartTagDialog(system_rows, tag_types, saved.get("map", {}),
                         default_label, opts, dry_run=dry_run)
    dlg.ShowDialog()
    if not dlg.result:
        script.exit()
    mapping = dlg.result["map"]
    opts = dlg.result["opts"]
    merged = dict(saved.get("map", {}))
    merged.update(mapping)
    save_settings(merged, opts)

    # ---- 3. Plan what to tag -----------------------------------------------
    frame = core.ViewFrame(view)
    existing = core.existing_tags(doc, view)
    min_len = opts.min_length_mm * mep.MM

    skipped = []           # Placed(SKIP)
    segments = []
    for p in pipes:
        try:
            seg = core.Segment(p, frame)
        except Exception as ex:
            skipped.append(core.Placed(None, core.Placed.ERROR,
                                       u"{} ({})".format(ex, mep.eid_int(p.Id))))
            continue
        segments.append(seg)

    seg_type = {}
    for seg in segments:
        label = mapping.get(core.system_type_name(doc, seg.pipe), SKIP)
        seg_type[seg.id] = label_to_id.get(label) if label != SKIP else None

    runs = core.build_runs(segments, per_segment=opts.per_segment)
    todo = []
    tagged_segs = []       # runs that already carry their tag
    for run_ in runs:
        seg = run_[0]
        tid = seg_type.get(seg.id)
        if tid is None:
            skipped.append(core.Placed(seg, core.Placed.SKIP,
                                       u"system set to <Skip>", None,
                                       len(run_)))
            continue
        tid_int = mep.eid_int(tid)
        if any(tid_int in existing.get(s.id, ()) for s in run_):
            skipped.append(core.Placed(seg, core.Placed.SKIP,
                                       u"already tagged", None, len(run_)))
            tagged_segs.extend(run_)
            continue
        if seg.vis is None:
            skipped.append(core.Placed(seg, core.Placed.SKIP,
                                       u"outside the crop region", None,
                                       len(run_)))
            continue
        if seg.length < 1e-6:
            skipped.append(core.Placed(seg, core.Placed.SKIP,
                                       u"seen end-on in this view", None,
                                       len(run_)))
            continue
        # Short runs are still sent on: core.keep_lone_sizes skips one only
        # when a tag of the same system + size is nearby.
        short = None
        if seg.length < min_len:
            short = u"shorter than {:g} mm".format(opts.min_length_mm)
        todo.append((run_, tid, short))

    # Longest runs first: they get the best spots.
    todo.sort(key=lambda x: -sum(s.length for s in x[0]))

    # ---- 4. Obstacles --------------------------------------------------------
    anno = core.annotation_boxes(doc, view, frame)
    obstacles = core.Obstacles(frame.paper(20.0))
    for b in anno:
        obstacles.add_box(b)
    for b in core.inline_boxes(doc, view, frame):
        obstacles.add_box(b)
    for p in core.view_pipes(doc, view):
        try:
            s = core.Segment(p, frame)
        except Exception:
            continue
        if s.length > 1e-6:
            obstacles.add_seg(s.a, s.b, s.half, owner=s.id)

    soft, link_count = None, 0
    if opts.avoid_link and todo:
        pts = []
        for item in todo:
            for s in item[0]:
                pts.append(s.p0)
                pts.append(s.p1)
        # Reach of the farthest spot: leaders, plus stacked columns of up to
        # ~30 tags (about 5 paper mm each) beside a rack.
        pad = frame.paper(40.0 + 5.0 * min(len(todo), 30))
        try:
            soft, link_count = core.link_obstacles(doc, view, frame, pts, pad)
        except Exception as ex:
            soft, link_count = None, None
            output.print_md(u"*Linked model not checked: {}*".format(
                core._msg(ex)))

    # ---- 5. Tag -------------------------------------------------------------
    placed = []
    cancelled = False
    commit_errors = []
    collector = mep.FailureCollector()
    tg = DB.TransactionGroup(doc, TOOL)
    tg.Start()
    t = None
    try:
        t = mep.start_transaction(doc, TOOL, collector)
        with forms.ProgressBar(title=TOOL + ": {value} of {max_value}",
                               cancellable=True) as pb:
            def progress(i, msg):
                try:
                    pb.title = (TOOL + u": " + msg +
                                u" ({value} of {max_value})")
                except Exception:
                    pass
                pb.update_progress(i, 5)

            placed = core.place_all(doc, view, frame, todo, obstacles, opts,
                                    progress=progress,
                                    cancelled=lambda: pb.cancelled,
                                    soft=soft, tagged_segs=tagged_segs)
            cancelled = bool(pb.cancelled)
        skipped += [p for p in placed if p.status == core.Placed.SKIP]
        placed = [p for p in placed if p.status != core.Placed.SKIP]
        for p in placed:
            p.tag_int = mep.eid_int(p.tag.Id) if p.tag is not None else None
        if t.Commit() != DB.TransactionStatus.Committed:
            commit_errors = collector.errors[:] or [u"unknown error"]
    except Exception:
        if t is not None and t.HasStarted() and not t.HasEnded():
            t.RollBack()
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
        raise

    if dry_run or commit_errors:
        tg.RollBack()
    else:
        tg.Assimilate()

    # ---- 6. Report -----------------------------------------------------------
    _report(output, dry_run, cancelled, from_selection, placed, skipped,
            collector, commit_errors, opts, link_count)


def _pipe_text(output, seg):
    if seg is None:
        return u"-"
    return output.linkify(seg.pipe.Id)


def _report(output, dry_run, cancelled, from_selection, placed, skipped,
            collector, commit_errors, opts, link_count):
    output.set_title(TOOL)
    if dry_run:
        output.print_md("## DRY RUN - nothing was changed")
    if commit_errors:
        output.print_md(u"**Revit rejected the tags and nothing was kept:** "
                        u"{}".format(u"; ".join(commit_errors)))
    if cancelled:
        output.print_md(u"**Stopped early** - every tag was placed, but the "
                        u"arrangement was not fully optimised. Check the "
                        u"list below.")

    ok = [p for p in placed if p.status == core.Placed.OK]
    over = [p for p in placed if p.status == core.Placed.OVERLAP]
    errs = [p for p in placed + skipped if p.status == core.Placed.ERROR]
    skip = [p for p in skipped if p.status == core.Placed.SKIP]

    output.print_md(
        u"**Scope:** {}  \n"
        u"**Tagged:** {} (beside the pipe: {}, with a leader: {}, "
        u"stacked in a rack: {})  \n"
        u"**Need a check:** {} &nbsp;|&nbsp; **Skipped:** {} "
        u"&nbsp;|&nbsp; **Errors:** {}".format(
            u"selected pipes" if from_selection else u"all pipes in the view",
            len(ok) + len(over),
            len([p for p in placed if p.kind == "beside"]),
            len([p for p in placed if p.kind == "leader"]),
            len([p for p in placed if p.kind == "stack"]),
            len(over), len(skip), len(errs)))
    forced = [p for p in placed if getattr(p, "forced", False)]
    if forced:
        output.print_md(
            u"*{} short pipe(s) tagged anyway: no tag of the same system and "
            u"size nearby.*".format(len(forced)))
    if opts.avoid_link and link_count is not None:
        output.print_md(
            u"**Linked model:** {} element(s) checked near the pipes; {} "
            u"tag(s) still sit over one (no clear spot close to the "
            u"pipe).".format(link_count,
                             len([p for p in placed
                                  if getattr(p, "over_link", False)])))

    # Count per system
    per_sys = {}
    for p in ok + over:
        name = core.system_type_name(doc, p.seg.pipe)
        per_sys[name] = per_sys.get(name, 0) + 1
    if per_sys:
        output.print_table(
            sorted([[k, v] for k, v in per_sys.items()]),
            columns=["System", "Tags placed"], title="Tags per system")

    refused = [p for p in placed if getattr(p, "note", None)]
    if refused:
        output.print_md(
            u"*{} tag(s) could not be rotated with their pipe and were placed "
            u"horizontal ({}). Check that the tag family allows it.*".format(
                len(refused), refused[0].note))

    rows = []
    for p in over + errs:
        tag = (output.linkify(DB.ElementId(p.tag_int))
               if getattr(p, "tag_int", None) and not dry_run else u"-")
        rows.append([_pipe_text(output, p.seg), tag,
                     u"Check" if p.status == core.Placed.OVERLAP else u"Error",
                     p.detail])
    if rows:
        output.print_table(rows, columns=["Pipe", "Tag", "Result", "Notes"],
                           title="Need attention")

    reasons = {}
    for p in skip:
        reasons[p.detail] = reasons.get(p.detail, 0) + 1
    if reasons:
        output.print_table(
            sorted([[k, v] for k, v in reasons.items()]),
            columns=["Skipped because", "Runs"], title="Skipped")

    if collector.warnings:
        output.print_md(u"*Revit warnings (dismissed):* {}".format(
            u"; ".join(sorted(set(collector.warnings)))))
