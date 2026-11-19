# Performance on large workshared MEP models

## Budgets
Targets for a central model with links, thousands of MEP elements per run:
| Stage | Budget |
|---|---|
| Collect + filter targets | < 0.5 s per 5,000 elements |
| Plan (pure Python on cached data) | < 1 s per 1,000 elements |
| Apply (model changes) | ~10 ms per element, so 1,000 elements < 15 s total |
| Read-only tool end to end | 5,000 elements < 10 s |
| Report | < 1 s |
If the estimate from the loop structure misses the budget, change the algorithm before coding.

## Measure
Time each stage and print it in the report during development (dry run included):
```python
import time
t = time.time(); targets = core.get_targets(uidoc); t_collect = time.time() - t
```
Ask the user to run the dry run on their largest real selection and paste the timings. Keep the timing line in the final report: elapsed time is part of the Clear report metric.

## Collecting
- Quick filters first, slow filters last: `OfCategory`/`OfClass` → `WhereElementIsNotElementType` → `BoundingBoxIntersectsFilter` (quick) → `ElementIntersectsSolidFilter` (slow, only on the few left).
- `FilteredElementCollector(doc, view.Id)` limits to a view; `ElementMulticategoryFilter` for several categories in one pass.
- Collect once per run and index into dicts (`{eid_int: el}`); never re-collect inside a loop.
- `ToElementIds()` when you only need ids; it avoids creating element wrappers.

## Reading
- Parameters by `BuiltInParameter` (`el.get_Parameter(BIP.X)`); `LookupParameter("name")` is slower, language-dependent, and breaks on renamed shared parameters.
- Cache per type: type names, routing preferences, size lists, system types. Many elements share one type.
- Read geometry only when necessary; `Options()` with `ComputeReferences=False` unless you need references; `DetailLevel` coarse when enough.
- Read all values into plain Python data before opening a transaction. Reading inside a transaction after changes forces regeneration.

## Algorithms
- No nested loops over all elements above a few hundred. For "find the neighbour/nearest/overlap" problems use:
  - connectivity (connector `AllRefs`) instead of geometry when elements are connected;
  - a spatial hash: bucket elements by `(int(x / cell), int(y / cell))` and compare only within neighbouring buckets;
  - `BoundingBoxIntersectsFilter` per candidate region instead of pairwise solid tests.
- Network walks: BFS with a visited set of ints; build the adjacency once (see `sprinklersize_core.build_network`), then walk it as many times as needed in pure Python.
- Sets and dicts of `eid_int`, not lists, for membership tests.

## Writing
- Batch: one transaction for many elements is far faster than one transaction per element (each commit regenerates). Use `SubTransaction` per element for isolation inside the batch.
- Never call `doc.Regenerate()` in a loop. If later steps need updated geometry, split the work into phases: change everything, regenerate once (commit), then read again.
- Bulk APIs over loops: `doc.Delete(List[ElementId])`, `ElementTransformUtils.MoveElements(doc, ids, v)`, `CopyElements`.
- Change only what differs: compare with a tolerance and skip unchanged elements (also gives idempotency, edge case Z3).
- Worksharing: one `CheckoutElements` call for all ids up front, not one per element.

## UI cost
- Progress bar for anything over ~2 s, updated every N elements, not every element:
  ```python
  with forms.ProgressBar(title=TOOL + " ({value} of {max_value})", cancellable=True) as pb:
      for i, item in enumerate(items):
          if pb.cancelled:
              result.cancelled = True
              break
          if i % 20 == 0:
              pb.update_progress(i, len(items))
          ...
  ```
- No `print` per element; the output window is slow and floods. One table at the end, capped with a select-all link.
- Don't refresh the view or change the selection inside the loop; set the selection once at the end if the tool selects results.
