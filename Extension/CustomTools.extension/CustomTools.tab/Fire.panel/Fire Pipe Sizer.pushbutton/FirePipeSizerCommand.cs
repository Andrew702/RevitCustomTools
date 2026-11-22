// ============================================================================
// FirePipeSizerCommand.cs
// Revit 2025 Add-in (.NET 8.0) - Fire Fighting Pipe Schedule Sizer (NFPA 13)
// Hazard Classification: Ordinary Hazard (Steel Pipe Schedule - No 3.5" size)
// ============================================================================

using System;
using System.Collections.Generic;
using System.Linq;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Plumbing;
using Autodesk.Revit.DB.Mechanical;
using Autodesk.Revit.UI;
using Autodesk.Revit.UI.Selection;

namespace FirePipeSizer
{
    [Transaction(TransactionMode.Manual)]
    [Regeneration(RegenerationOption.Manual)]
    public class FirePipeSizerCommand : IExternalCommand
    {
        // الحد الأدنى لطول الماسورة (بالمليمتر) لوضع Tag عليها (1000 مم = 1 متر)
        // أي ماسورة قصيرة أقل من 1 متر لن يوضع عليها Tag لمنع الزحام في اللوحة
        private const double MinPipeLengthForTagMm = 1000.0;
        private const double MinPipeLengthForTagFeet = MinPipeLengthForTagMm / 304.8;

        // طول امتداد الماسورة ذات القطر الكبير بعد الـ Tee قبل عمل الـ Reducer (~260 مم / 0.85 قدم كحد أدنى)
        private const double MinLargePipeExtensionAfterTeeFeet = 0.85;

        private class TeeSnapshot
        {
            public FamilyInstance Tee { get; set; }
            public XYZ TeeCenter { get; set; }
            public XYZ RunAxisDirection { get; set; }
            public XYZ TrueBranchDirection { get; set; }
            public Pipe RunPipe1 { get; set; }
            public Pipe RunPipe2 { get; set; }
            public Pipe BranchPipe { get; set; }
            public double TargetRunDiameterFeet { get; set; }
            public double TargetBranchDiameterFeet { get; set; }
        }

        private class PendingReducerSplit
        {
            public Pipe LargeExtensionPipe { get; set; }
            public Pipe SmallerRemainingPipe { get; set; }
            public XYZ SplitPoint { get; set; }
            public double LargeDiameterFeet { get; set; }
            public double SmallDiameterFeet { get; set; }
        }

        public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
        {
            UIDocument uiDoc = commandData.Application.ActiveUIDocument;
            Document doc = uiDoc.Document;
            View activeView = doc.ActiveView;

            if (activeView.ViewType == ViewType.ThreeD && (activeView as View3D)?.IsLocked == false)
            {
                TaskDialog.Show("تنبيه - Fire Pipe Sizer",
                    "يرجى تشغيل الأداة داخل مسقط أفقي (Floor Plan / Ceiling Plan) أو منظور ثلاثي الأبعاد مقفول (Locked 3D View) لوضع الـ Tags بشكل صحيح.");
                return Result.Cancelled;
            }

            try
            {
                // --------------------------------------------------------------------
                // 1. استلام العناصر المحددة (Sprinklers, Pipes, Pipe Fittings)
                // --------------------------------------------------------------------
                ICollection<ElementId> selectedIds = uiDoc.Selection.GetElementIds();
                List<Element> selectedElements = new List<Element>();

                FireNetworkSelectionFilter filter = new FireNetworkSelectionFilter();

                if (selectedIds != null && selectedIds.Count > 0)
                {
                    foreach (ElementId id in selectedIds)
                    {
                        Element el = doc.GetElement(id);
                        if (el != null && filter.AllowElement(el))
                        {
                            selectedElements.Add(el);
                        }
                    }
                }

                if (selectedElements.Count == 0)
                {
                    IList<Reference> pickedRefs = uiDoc.Selection.PickObjects(
                        ObjectType.Element,
                        filter,
                        "حدد الرشاشات والمواسير والـ Fittings المتصلة بها ثم اضغط Finish");

                    foreach (Reference r in pickedRefs)
                    {
                        Element el = doc.GetElement(r);
                        if (el != null)
                        {
                            selectedElements.Add(el);
                        }
                    }
                }

                if (selectedElements.Count == 0)
                {
                    return Result.Cancelled;
                }

                int sprinklerTotal = selectedElements.Count(IsSprinkler);
                int pipeTotal = selectedElements.OfType<Pipe>().Count();

                if (sprinklerTotal == 0 || pipeTotal == 0)
                {
                    TaskDialog.Show("تنبيه - Fire Pipe Sizer",
                        "يجب أن يحتوي التحديد على رشاش واحد وماسورة واحدة على الأقل.");
                    return Result.Cancelled;
                }

                // --------------------------------------------------------------------
                // 2. بناء شجرة الشبكة (Network Graph) وتحديد نقطة التغذية (Root)
                // --------------------------------------------------------------------
                HashSet<long> selectedIdSet = selectedElements.Select(e => e.Id.Value).ToHashSet();
                Dictionary<long, Element> elementMap = selectedElements.ToDictionary(e => e.Id.Value, e => e);
                Dictionary<long, List<long>> adjacency = BuildAdjacencyGraph(selectedElements, selectedIdSet);

                long rootId = FindNetworkRoot(selectedElements, selectedIdSet, adjacency);

                Dictionary<long, long?> parentMap = new Dictionary<long, long?>();
                Dictionary<long, List<long>> childrenMap = new Dictionary<long, List<long>>();
                List<long> bfsOrder = new List<long>();

                BuildDirectedTree(rootId, adjacency, parentMap, childrenMap, bfsOrder);

                // --------------------------------------------------------------------
                // 3. العد التراكمي للرشاشات من آخر رشاش في الفرع حتى بداية الشبكة
                // --------------------------------------------------------------------
                Dictionary<long, int> cumulativeSprinklers = CalculateCumulativeSprinklers(
                    bfsOrder, childrenMap, elementMap);

                Dictionary<long, double> targetPipeDiameters = new Dictionary<long, double>();
                foreach (var kvp in elementMap)
                {
                    if (kvp.Value is Pipe pipe && cumulativeSprinklers.TryGetValue(kvp.Key, out int count) && count > 0)
                    {
                        double rawInches = GetOrdinaryHazardDiameterInches(count);
                        double rawFeet = rawInches / 12.0;
                        targetPipeDiameters[kvp.Key] = SnapToPipeSegmentSize(pipe, rawFeet);
                    }
                }

                // --------------------------------------------------------------------
                // 4. تعديل المقاسات، تكبير الـ Tee، مد القطر الكبير لبعد الـ Tee، ثم عمل Reducer، ووضع الـ Tags
                // --------------------------------------------------------------------
                using (TransactionGroup tg = new TransactionGroup(doc, "Fire Pipe Schedule Sizing & Tagging"))
                {
                    tg.Start();

                    using (Transaction tSize = new Transaction(doc, "Resize Pipes, Extend Large Pipe Past Tee & Add Reducers"))
                    {
                        tSize.Start();

                        FailureHandlingOptions failOpts = tSize.GetFailureHandlingOptions();
                        failOpts.SetFailuresPreprocessor(new PipeSizingWarningSwallower());
                        tSize.SetFailureHandlingOptions(failOpts);

                        ExecuteConnectedSizingWithPipeExtensionAndReducers(
                            doc, bfsOrder, elementMap, targetPipeDiameters);

                        doc.Regenerate();
                        tSize.Commit();
                    }

                    int taggedCount = 0;
                    using (Transaction tTag = new Transaction(doc, "Tag Sized Fire Pipes (Skip Short Pipes)"))
                    {
                        tTag.Start();

                        taggedCount = TagSizedPipesWithoutLeader(doc, activeView, elementMap, targetPipeDiameters);

                        tTag.Commit();
                    }

                    tg.Assimilate();

                    TaskDialog.Show("تم الانتهاء - Fire Pipe Sizer",
                        $"تم حساب وتعديل الأقطار بنجاح (Ordinary Hazard):\n" +
                        $"• إجمالي الرشاشات المحسوبة: {cumulativeSprinklers.GetValueOrDefault(rootId, sprinklerTotal)}\n" +
                        $"• عدد المواسير التي تم ضبط مقاسها: {targetPipeDiameters.Count}\n" +
                        $"• عدد الـ Tags الموضوعة (للمواسير الأكبر من {MinPipeLengthForTagMm} مم): {taggedCount}");
                }

                return Result.Succeeded;
            }
            catch (Autodesk.Revit.Exceptions.OperationCanceledException)
            {
                return Result.Cancelled;
            }
            catch (Exception ex)
            {
                message = ex.Message;
                TaskDialog.Show("خطأ - Fire Pipe Sizer", $"حدث خطأ أثناء التنفيذ:\n{ex.Message}");
                return Result.Failed;
            }
        }

        // ====================================================================
        // جدول الأقطار المعتمد: NFPA 13 Ordinary Hazard (Steel) - بدون مقاس 3.5"
        // ====================================================================
        private static double GetOrdinaryHazardDiameterInches(int sprinklerCount)
        {
            if (sprinklerCount <= 2) return 1.0;     // 1 - 2 sprinklers  -> 1"   (25 mm)
            if (sprinklerCount == 3) return 1.25;    // 3 sprinklers      -> 1.25"(32 mm)
            if (sprinklerCount <= 5) return 1.5;     // 4 - 5 sprinklers  -> 1.5" (40 mm)
            if (sprinklerCount <= 10) return 2.0;    // 6 - 10 sprinklers -> 2"   (50 mm)
            if (sprinklerCount <= 20) return 2.5;    // 11 - 20 sprinklers-> 2.5" (65 mm)
            if (sprinklerCount <= 40) return 3.0;    // 21 - 40 sprinklers-> 3"   (80 mm)
            if (sprinklerCount <= 100) return 4.0;   // 41 - 100 (ينتقل مباشرة إلى 4" / 100 mm)
            if (sprinklerCount <= 160) return 5.0;   // 101 - 160         -> 5"   (125 mm)
            return 6.0;                              // 161+              -> 6"   (150 mm)
        }

        private static double SnapToPipeSegmentSize(Pipe pipe, double targetDiameterFeet)
        {
            PipeSegment segment = pipe.PipeSegment;
            if (segment == null) return targetDiameterFeet;

            ICollection<MEPSize> sizes = segment.GetSizes();
            if (sizes == null || sizes.Count == 0) return targetDiameterFeet;

            double bestNominal = targetDiameterFeet;
            double minDiff = double.MaxValue;

            foreach (MEPSize size in sizes)
            {
                double diff = Math.Abs(size.NominalDiameter - targetDiameterFeet);
                if (diff < minDiff)
                {
                    minDiff = diff;
                    bestNominal = size.NominalDiameter;
                }
            }

            return (minDiff < 0.02) ? bestNominal : targetDiameterFeet;
        }

        // ====================================================================
        // بناء شجرة الاتصال والعد التراكمي من النهايات للبداية
        // ====================================================================
        private static Dictionary<long, List<long>> BuildAdjacencyGraph(
            List<Element> selectedElements,
            HashSet<long> selectedIdSet)
        {
            Dictionary<long, List<long>> adjacency = new Dictionary<long, List<long>>();

            foreach (Element el in selectedElements)
            {
                long id = el.Id.Value;
                if (!adjacency.ContainsKey(id))
                {
                    adjacency[id] = new List<long>();
                }

                foreach (Connector conn in GetElementConnectors(el))
                {
                    if (!conn.IsConnected) continue;

                    foreach (Connector refConn in conn.AllRefs)
                    {
                        if (refConn.Owner == null) continue;
                        if (refConn.ConnectorType != ConnectorType.End &&
                            refConn.ConnectorType != ConnectorType.Curve &&
                            refConn.ConnectorType != ConnectorType.Physical)
                        {
                            continue;
                        }

                        long neighborId = refConn.Owner.Id.Value;
                        if (neighborId != id && selectedIdSet.Contains(neighborId))
                        {
                            if (!adjacency[id].Contains(neighborId))
                            {
                                adjacency[id].Add(neighborId);
                            }
                        }
                    }
                }
            }

            return adjacency;
        }

        private static long FindNetworkRoot(
            List<Element> selectedElements,
            HashSet<long> selectedIdSet,
            Dictionary<long, List<long>> adjacency)
        {
            foreach (Element el in selectedElements)
            {
                if (IsSprinkler(el)) continue;

                foreach (Connector conn in GetElementConnectors(el))
                {
                    if (!conn.IsConnected) continue;

                    foreach (Connector refConn in conn.AllRefs)
                    {
                        if (refConn.Owner == null || refConn.Owner.Id.Value == el.Id.Value) continue;
                        if (refConn.Owner is Pipe || refConn.Owner is FamilyInstance)
                        {
                            if (!selectedIdSet.Contains(refConn.Owner.Id.Value))
                            {
                                return el.Id.Value;
                            }
                        }
                    }
                }
            }

            foreach (Element el in selectedElements.OfType<Pipe>())
            {
                foreach (Connector conn in GetElementConnectors(el))
                {
                    if (conn.ConnectorType == ConnectorType.End && !conn.IsConnected)
                    {
                        return el.Id.Value;
                    }
                }
            }

            Pipe largestPipe = selectedElements
                .OfType<Pipe>()
                .OrderByDescending(p => p.Diameter)
                .FirstOrDefault();

            return largestPipe != null ? largestPipe.Id.Value : selectedElements.First().Id.Value;
        }

        private static void BuildDirectedTree(
            long rootId,
            Dictionary<long, List<long>> adjacency,
            Dictionary<long, long?> parentMap,
            Dictionary<long, List<long>> childrenMap,
            List<long> bfsOrder)
        {
            HashSet<long> visited = new HashSet<long>();
            Queue<long> queue = new Queue<long>();

            queue.Enqueue(rootId);
            visited.Add(rootId);
            parentMap[rootId] = null;

            while (queue.Count > 0)
            {
                long current = queue.Dequeue();
                bfsOrder.Add(current);

                if (!childrenMap.ContainsKey(current))
                {
                    childrenMap[current] = new List<long>();
                }

                if (!adjacency.TryGetValue(current, out List<long> neighbors)) continue;

                foreach (long neighbor in neighbors)
                {
                    if (!visited.Contains(neighbor))
                    {
                        visited.Add(neighbor);
                        parentMap[neighbor] = current;
                        childrenMap[current].Add(neighbor);
                        queue.Enqueue(neighbor);
                    }
                }
            }
        }

        private static Dictionary<long, int> CalculateCumulativeSprinklers(
            List<long> bfsOrder,
            Dictionary<long, List<long>> childrenMap,
            Dictionary<long, Element> elementMap)
        {
            Dictionary<long, int> counts = new Dictionary<long, int>();

            for (int i = bfsOrder.Count - 1; i >= 0; i--)
            {
                long currentId = bfsOrder[i];
                Element el = elementMap[currentId];

                int sum = IsSprinkler(el) ? 1 : 0;

                if (childrenMap.TryGetValue(currentId, out List<long> children))
                {
                    foreach (long childId in children)
                    {
                        sum += counts.GetValueOrDefault(childId, 0);
                    }
                }

                counts[currentId] = sum;
            }

            return counts;
        }

        // ====================================================================
        // الآلية الهندسية الصحيحة بدون فصل المواسير (Zero-Disconnect):
        // 1. عدم فصل أي Tee أو Elbow عن المواسير المتصلة به نهائياً.
        // 2. عند أي Tee يكبر فيه القطر: نقسم الماسورة الأصغر بعد الـ Tee بمسافة (PlumbingUtils.BreakCurve)
        //    ونعطي القطعة الملاصقة للـ Tee القطر الكبير (فيصبح الـ Tee على القطر الكبير ويمتد القطر الكبير بعد الـ Tee).
        // 3. نغير أقطار المواسير، ثم نضع Reducer بين نهاية امتداد القطر الكبير والماسورة الأصغر (Pipe-to-Pipe).
        // 4. نحفظ اتجاه الفرعة الحقيقي لكل Tee (خصوصاً للمواسير > 50 مم) ونضمن عدم انقلاب الـ Tee للاتجاه المعاكس.
        // ====================================================================
        private static void ExecuteConnectedSizingWithPipeExtensionAndReducers(
            Document doc,
            List<long> bfsOrder,
            Dictionary<long, Element> elementMap,
            Dictionary<long, double> targetPipeDiameters)
        {
            List<TeeSnapshot> teeSnapshots = new List<TeeSnapshot>();
            List<PendingReducerSplit> pendingSplits = new List<PendingReducerSplit>();
            HashSet<long> alreadySplitPipes = new HashSet<long>();

            // ----------------------------------------------------------------
            // الخطوة 1: فحص كل الـ Tees، تسجيل اتجاه الفرعة الصحيح، وتقسيم الماسورة الأصغر بعد الـ Tee
            //           لزيادة طول الماسورة ذات القطر الكبير لبعد الـ Tee قبل عمل الـ Reducer
            // ----------------------------------------------------------------
            List<FamilyInstance> allTees = elementMap.Values
                .OfType<FamilyInstance>()
                .Where(fi => fi.IsValidObject && IsPipeFitting(fi) && !IsTransitionFitting(fi))
                .ToList();

            foreach (FamilyInstance fitting in allTees)
            {
                List<Connector> conns = GetElementConnectors(fitting);
                if (conns.Count < 3) continue; // Only Tees / Crosses

                if (!TryFindCollinearRunPair(conns, out Connector runConn1, out Connector runConn2))
                {
                    continue;
                }

                Connector branchConn = conns.FirstOrDefault(c => c != runConn1 && c != runConn2);
                if (branchConn == null) continue;

                Pipe runPipe1 = GetDirectlyConnectedPipe(runConn1, out Connector pConn1);
                Pipe runPipe2 = GetDirectlyConnectedPipe(runConn2, out Connector pConn2);
                Pipe branchPipe = GetConnectedPipeThroughOptionalTransition(branchConn, out _);

                if (runPipe1 == null || runPipe2 == null) continue;

                double diam1 = targetPipeDiameters.TryGetValue(runPipe1.Id.Value, out double d1) ? d1 : runPipe1.Diameter;
                double diam2 = targetPipeDiameters.TryGetValue(runPipe2.Id.Value, out double d2) ? d2 : runPipe2.Diameter;
                double branchDiam = (branchPipe != null && targetPipeDiameters.TryGetValue(branchPipe.Id.Value, out double db))
                    ? db
                    : (branchPipe?.Diameter ?? Math.Min(diam1, diam2));

                double maxRunDiam = Math.Max(diam1, diam2);
                double minRunDiam = Math.Min(diam1, diam2);

                XYZ teeCenter = (fitting.Location as LocationPoint)?.Point ?? branchConn.Origin;
                XYZ runAxisDir = (runConn1.CoordinateSystem.BasisZ).Normalize();
                if (runAxisDir.IsZeroLength())
                {
                    runAxisDir = (runConn1.Origin - runConn2.Origin).Normalize();
                }

                // حفظ الاتجاه الحقيقي للفرعة التي يركب عليها الرشاشات قبل أي تعديل
                XYZ trueBranchDir = GetTrueBranchDirection(teeCenter, branchConn, branchPipe);

                Pipe finalRunPipe1 = runPipe1;
                Pipe finalRunPipe2 = runPipe2;

                // إذا كان القطر يكبر عند هذا الـ Tee (فرق بين القطرين على الخط المستقيم)
                if (maxRunDiam - minRunDiam > 1e-4)
                {
                    Pipe smallerRunPipe = (diam1 < diam2) ? runPipe1 : runPipe2;
                    Connector teeSmallRunConn = (diam1 < diam2) ? runConn1 : runConn2;

                    // إذا كانت الماسورة الأصغر متصلة بالفعل بـ Reducer قريب من الـ Tee (من تشغيل سابق)،
                    // نكتفي بإعطائها القطر الكبير لتصبح هي امتداد القطر الكبير بعد الـ Tee
                    if (IsShortPipeAlreadyEndingAtTransition(smallerRunPipe, teeSmallRunConn, out FamilyInstance existingTrans, out Pipe nextSmallPipe))
                    {
                        targetPipeDiameters[smallerRunPipe.Id.Value] = maxRunDiam;
                        if (nextSmallPipe != null)
                        {
                            targetPipeDiameters[nextSmallPipe.Id.Value] = minRunDiam;
                        }
                    }
                    else if (!alreadySplitPipes.Contains(smallerRunPipe.Id.Value))
                    {
                        // تقسيم الماسورة الأصغر بعد الـ Tee بمسافة كافية بحيث:
                        // 1. يأخذ الـ Tee القطر الكبير
                        // 2. يمتد القطر الكبير لبعد الـ Tee (طول القطر الكبير يزيد)
                        // 3. يركب الـ Reducer بعد امتداد القطر الكبير مباشرة
                        if (TrySplitPipeAfterTee(
                            doc,
                            smallerRunPipe,
                            teeSmallRunConn,
                            maxRunDiam,
                            minRunDiam,
                            out Pipe extensionPipe,
                            out Pipe remainingSmallPipe,
                            out XYZ splitPoint))
                        {
                            alreadySplitPipes.Add(smallerRunPipe.Id.Value);
                            alreadySplitPipes.Add(extensionPipe.Id.Value);
                            alreadySplitPipes.Add(remainingSmallPipe.Id.Value);

                            elementMap[extensionPipe.Id.Value] = extensionPipe;
                            elementMap[remainingSmallPipe.Id.Value] = remainingSmallPipe;

                            targetPipeDiameters[extensionPipe.Id.Value] = maxRunDiam;
                            targetPipeDiameters[remainingSmallPipe.Id.Value] = minRunDiam;

                            if (smallerRunPipe == runPipe1)
                                finalRunPipe1 = extensionPipe;
                            else
                                finalRunPipe2 = extensionPipe;

                            pendingSplits.Add(new PendingReducerSplit
                            {
                                LargeExtensionPipe = extensionPipe,
                                SmallerRemainingPipe = remainingSmallPipe,
                                SplitPoint = splitPoint,
                                LargeDiameterFeet = maxRunDiam,
                                SmallDiameterFeet = minRunDiam
                            });
                        }
                    }
                }

                teeSnapshots.Add(new TeeSnapshot
                {
                    Tee = fitting,
                    TeeCenter = teeCenter,
                    RunAxisDirection = runAxisDir,
                    TrueBranchDirection = trueBranchDir,
                    RunPipe1 = finalRunPipe1,
                    RunPipe2 = finalRunPipe2,
                    BranchPipe = branchPipe,
                    TargetRunDiameterFeet = maxRunDiam,
                    TargetBranchDiameterFeet = branchDiam
                });
            }

            doc.Regenerate();

            // ----------------------------------------------------------------
            // الخطوة 2: تغيير أقطار جميع المواسير (بما فيها القطع الممتدة بعد الـ Tee) بدون فصل أي Fitting!
            // ----------------------------------------------------------------
            foreach (var kvp in targetPipeDiameters)
            {
                if (!elementMap.TryGetValue(kvp.Key, out Element el) || !(el is Pipe pipe) || !pipe.IsValidObject)
                {
                    continue;
                }

                double targetDiameterFeet = kvp.Value;
                Parameter diamParam = pipe.get_Parameter(BuiltInParameter.RBS_PIPE_DIAMETER_PARAM);
                if (diamParam != null && !diamParam.IsReadOnly)
                {
                    if (Math.Abs(diamParam.AsDouble() - targetDiameterFeet) > 1e-4)
                    {
                        diamParam.Set(targetDiameterFeet);
                    }
                }
            }

            // ضبط باراميترات الـ Tees والـ Elbows لتطابق أقطار المواسير المتصلة بها
            foreach (TeeSnapshot snap in teeSnapshots)
            {
                if (snap.Tee == null || !snap.Tee.IsValidObject) continue;
                UpdateTeeParametersAndConnectors(snap);
            }

            doc.Regenerate();

            // ----------------------------------------------------------------
            // الخطوة 3: فحص جميع الـ Tees (خصوصاً للمواسير أكبر من 50 مم):
            //           - التأكد من عدم انقلاب اتجاه الفرعة للاتجاه المعاكس
            //           - إذا كان الـ Tee على ماسورة كبيرة (> 50 مم) ويحتاج Reducer على الفرعة، يتم عمله
            //             على ماسورة الفرعة نفسها مع الحفاظ على اتجاه الـ Tee الصحيح 100%
            // ----------------------------------------------------------------
            foreach (TeeSnapshot snap in teeSnapshots)
            {
                if (snap.Tee == null || !snap.Tee.IsValidObject) continue;

                EnsureTeeBranchOrientationAndConnection(doc, snap, elementMap, targetPipeDiameters, pendingSplits);
            }

            doc.Regenerate();

            // ----------------------------------------------------------------
            // الخطوة 4: وضع الـ Reducers (Pipe-to-Pipe) بعد امتداد القطر الكبير عند كل نقطة تقسيم
            // ----------------------------------------------------------------
            foreach (PendingReducerSplit split in pendingSplits)
            {
                if (split.LargeExtensionPipe == null || !split.LargeExtensionPipe.IsValidObject ||
                    split.SmallerRemainingPipe == null || !split.SmallerRemainingPipe.IsValidObject)
                {
                    continue;
                }

                // التأكد من احتفاظ القطعة الممتدة بالقطر الكبير والماسورة المتبقية بالقطر الأصغر
                SetPipeDiameterSafe(split.LargeExtensionPipe, split.LargeDiameterFeet);
                SetPipeDiameterSafe(split.SmallerRemainingPipe, split.SmallDiameterFeet);

                Connector connLarge = FindClosestEndConnector(split.LargeExtensionPipe, split.SplitPoint);
                Connector connSmall = FindClosestEndConnector(split.SmallerRemainingPipe, split.SplitPoint);

                if (connLarge != null && connSmall != null && !connLarge.IsConnected && !connSmall.IsConnected)
                {
                    try
                    {
                        doc.Create.NewTransitionFitting(connLarge, connSmall);
                    }
                    catch { }
                }
            }

            doc.Regenerate();

            // ----------------------------------------------------------------
            // الخطوة 5: التأكد النهائي من عدم انفصال أي كوع (Elbow) أو ماسورة، ومراجعة اتجاه كل Tee
            // ----------------------------------------------------------------
            HealAnyDisconnectedElbowsOrPipes(doc, elementMap, targetPipeDiameters);

            foreach (TeeSnapshot snap in teeSnapshots)
            {
                if (snap.Tee == null || !snap.Tee.IsValidObject) continue;
                FixFlippedTeeIfNeeded(doc, snap);
            }
        }

        /// <summary>
        /// Splits the smaller run pipe at a short distance after the Tee so that:
        /// - The segment connected to the Tee (`extensionPipe`) takes the Large Diameter (`largeDiamFeet`)
        /// - The remaining segment (`remainingSmallPipe`) takes the Small Diameter (`smallDiamFeet`)
        /// - The Tee stays 100% connected to `extensionPipe`!
        /// </summary>
        private static bool TrySplitPipeAfterTee(
            Document doc,
            Pipe smallerRunPipe,
            Connector teeSmallRunConn,
            double largeDiamFeet,
            double smallDiamFeet,
            out Pipe extensionPipe,
            out Pipe remainingSmallPipe,
            out XYZ splitPoint)
        {
            extensionPipe = null;
            remainingSmallPipe = null;
            splitPoint = null;

            if (!(smallerRunPipe.Location is LocationCurve locCurve) || !(locCurve.Curve is Line line))
            {
                return false;
            }

            XYZ p0 = line.GetEndPoint(0);
            XYZ p1 = line.GetEndPoint(1);
            double pipeLength = p0.DistanceTo(p1);

            // المسافة المطلوبة لامتداد القطر الكبير بعد الـ Tee (تزيد تلقائياً مع الأقطار الكبيرة)
            double desiredExtLength = Math.Max(MinLargePipeExtensionAfterTeeFeet, largeDiamFeet * 3.0);

            // إذا كانت الماسورة قصيرة جداً بحيث لا تقبل التقسيم، لا نقسمها
            if (pipeLength < desiredExtLength * 1.8)
            {
                if (pipeLength > 0.7)
                {
                    desiredExtLength = pipeLength * 0.42;
                }
                else
                {
                    return false;
                }
            }

            XYZ teeOrigin = teeSmallRunConn.Origin;
            bool p0IsNearTee = p0.DistanceTo(teeOrigin) <= p1.DistanceTo(teeOrigin);
            XYZ ptNearTee = p0IsNearTee ? p0 : p1;
            XYZ ptFar = p0IsNearTee ? p1 : p0;

            XYZ dirFromTeeToFar = (ptFar - ptNearTee).Normalize();
            splitPoint = ptNearTee + dirFromTeeToFar * desiredExtLength;

            try
            {
                ElementId newPipeId = PlumbingUtils.BreakCurve(doc, smallerRunPipe.Id, splitPoint);
                if (newPipeId == null || newPipeId == ElementId.InvalidElementId)
                {
                    return false;
                }

                Pipe pipeA = smallerRunPipe;
                Pipe pipeB = doc.GetElement(newPipeId) as Pipe;
                if (pipeB == null) return false;

                // تحديد أي القطعتين هي الملاصقة للـ Tee وأيها هي الباقية
                XYZ midA = GetPipeMidpoint(pipeA);
                XYZ midB = GetPipeMidpoint(pipeB);

                if (midA.DistanceTo(ptNearTee) <= midB.DistanceTo(ptNearTee))
                {
                    extensionPipe = pipeA;
                    remainingSmallPipe = pipeB;
                }
                else
                {
                    extensionPipe = pipeB;
                    remainingSmallPipe = pipeA;
                }

                // التأكد من أن القطعة الملاصقة للـ Tee متصلة بالـ Tee فعلياً
                Connector extTeeConn = FindClosestEndConnector(extensionPipe, teeOrigin);
                if (extTeeConn != null && !teeSmallRunConn.IsConnectedTo(extTeeConn))
                {
                    try { teeSmallRunConn.ConnectTo(extTeeConn); } catch { }
                }

                return true;
            }
            catch
            {
                return false;
            }
        }

        private static void UpdateTeeParametersAndConnectors(TeeSnapshot snap)
        {
            List<Connector> conns = GetElementConnectors(snap.Tee);
            if (!TryFindCollinearRunPair(conns, out Connector run1, out Connector run2)) return;
            Connector branch = conns.FirstOrDefault(c => c != run1 && c != run2);

            double runRadius = snap.TargetRunDiameterFeet * 0.5;
            double branchRadius = snap.TargetBranchDiameterFeet * 0.5;

            try { run1.Radius = runRadius; } catch { }
            try { run2.Radius = runRadius; } catch { }
            if (branch != null)
            {
                try { branch.Radius = branchRadius; } catch { }
            }
        }

        /// <summary>
        /// Ensures that the Tee (especially on pipes > 50 mm) is sized to the large Run diameter,
        /// remains connected to all 3 pipes, and its branch NEVER flips to the opposite direction.
        /// </summary>
        private static void EnsureTeeBranchOrientationAndConnection(
            Document doc,
            TeeSnapshot snap,
            Dictionary<long, Element> elementMap,
            Dictionary<long, double> targetPipeDiameters,
            List<PendingReducerSplit> pendingSplits)
        {
            FamilyInstance tee = snap.Tee;
            if (tee == null || !tee.IsValidObject) return;

            // 1. أولاً: التأكد من أن اتجاه الفرعة في الـ Tee لم ينقلب للاتجاه المعاكس
            FixFlippedTeeIfNeeded(doc, snap);

            // 2. التحقق مما إذا كان الـ Tee على الماسورة الكبيرة (> 50 مم) رفض التكبير بسبب صغر قطر الفرعة
            //    أو فصل الفرعة لأنه يحتاج Reducer على الفرعة
            List<Connector> conns = GetElementConnectors(tee);
            if (!TryFindCollinearRunPair(conns, out Connector run1, out Connector run2)) return;
            Connector branchConn = conns.FirstOrDefault(c => c != run1 && c != run2);
            if (branchConn == null) return;

            bool runSizedCorrectly = Math.Abs(run1.Radius * 2.0 - snap.TargetRunDiameterFeet) < 0.005;

            if (!runSizedCorrectly &&
                snap.BranchPipe != null &&
                snap.BranchPipe.IsValidObject &&
                snap.TargetRunDiameterFeet > snap.TargetBranchDiameterFeet + 1e-4)
            {
                // الـ Tee في الجدول لا يقبل النقلة الكبيرة مباشرة من الماسورة الرئيسية (> 50 مم) لقطر الفرعة الصغير بدون مسلوب على الفرعة:
                // نقسم ماسورة الفرعة بعد الـ Tee بمسافة صغيرة ليركب الـ Tee بالمقاس الكبير ويوضع Reducer على الفرعة في اتجاهها الصحيح!
                if (TrySplitPipeAfterTee(
                    doc,
                    snap.BranchPipe,
                    branchConn,
                    snap.TargetRunDiameterFeet,
                    snap.TargetBranchDiameterFeet,
                    out Pipe branchStubPipe,
                    out Pipe branchRemainingPipe,
                    out XYZ branchSplitPt))
                {
                    elementMap[branchStubPipe.Id.Value] = branchStubPipe;
                    elementMap[branchRemainingPipe.Id.Value] = branchRemainingPipe;

                    targetPipeDiameters[branchStubPipe.Id.Value] = snap.TargetRunDiameterFeet;
                    targetPipeDiameters[branchRemainingPipe.Id.Value] = snap.TargetBranchDiameterFeet;

                    SetPipeDiameterSafe(branchStubPipe, snap.TargetRunDiameterFeet);
                    SetPipeDiameterSafe(branchRemainingPipe, snap.TargetBranchDiameterFeet);
                    SetPipeDiameterSafe(snap.RunPipe1, snap.TargetRunDiameterFeet);
                    SetPipeDiameterSafe(snap.RunPipe2, snap.TargetRunDiameterFeet);

                    try { run1.Radius = snap.TargetRunDiameterFeet * 0.5; } catch { }
                    try { run2.Radius = snap.TargetRunDiameterFeet * 0.5; } catch { }
                    try { branchConn.Radius = snap.TargetRunDiameterFeet * 0.5; } catch { }

                    snap.BranchPipe = branchStubPipe;

                    pendingSplits.Add(new PendingReducerSplit
                    {
                        LargeExtensionPipe = branchStubPipe,
                        SmallerRemainingPipe = branchRemainingPipe,
                        SplitPoint = branchSplitPt,
                        LargeDiameterFeet = snap.TargetRunDiameterFeet,
                        SmallDiameterFeet = snap.TargetBranchDiameterFeet
                    });
                }
            }

            // 3. إعادة التأكد من اتجاه الـ Tee وإعادة ربط أي طرف غير متصل
            FixFlippedTeeIfNeeded(doc, snap);
            EnsureTeePortsConnected(snap);
        }

        /// <summary>
        /// Checks if the Tee's branch connector is pointing opposite to `snap.TrueBranchDirection`
        /// (dot product < 0), and immediately flips/rotates the Tee back so the branch points toward the sprinklers.
        /// </summary>
        private static void FixFlippedTeeIfNeeded(Document doc, TeeSnapshot snap)
        {
            if (snap.Tee == null || !snap.Tee.IsValidObject || snap.TrueBranchDirection == null) return;

            Connector branchConn = GetTeeBranchConnector(snap.Tee);
            if (branchConn == null) return;

            XYZ currentBranchDir = branchConn.CoordinateSystem.BasisZ.Normalize();
            if (currentBranchDir.DotProduct(snap.TrueBranchDirection) >= 0.1)
            {
                return; // الاتجاه صحيح ومطابق لاتجاه فرعة الرشاشات
            }

            // الفرعة منقلبة في الاتجاه المعاكس! نقوم بقلب الـ Tee للاتجاه الصحيح:
            // المحاولة 1: استخدام flipFacing الأصلي في الريفت
            if (snap.Tee.CanFlipFacing)
            {
                try
                {
                    snap.Tee.flipFacing();
                    doc.Regenerate();
                }
                catch { }
            }

            branchConn = GetTeeBranchConnector(snap.Tee);
            if (branchConn != null && branchConn.CoordinateSystem.BasisZ.Normalize().DotProduct(snap.TrueBranchDirection) >= 0.1)
            {
                EnsureTeePortsConnected(snap);
                return;
            }

            // المحاولة 2: الدوران 180 درجة حول محور الماسورة الرئيسية (Run Axis)
            try
            {
                XYZ center = (snap.Tee.Location as LocationPoint)?.Point ?? snap.TeeCenter;
                Line runAxis = Line.CreateUnbound(center, snap.RunAxisDirection);
                ElementTransformUtils.RotateElement(doc, snap.Tee.Id, runAxis, Math.PI);
                doc.Regenerate();
            }
            catch { }

            EnsureTeePortsConnected(snap);
        }

        private static void EnsureTeePortsConnected(TeeSnapshot snap)
        {
            if (snap.Tee == null || !snap.Tee.IsValidObject) return;
            List<Connector> conns = GetElementConnectors(snap.Tee);
            if (!TryFindCollinearRunPair(conns, out Connector run1, out Connector run2)) return;
            Connector branchConn = conns.FirstOrDefault(c => c != run1 && c != run2);

            Pipe[] runPipes = new[] { snap.RunPipe1, snap.RunPipe2 };
            Connector[] runConns = new[] { run1, run2 };

            foreach (Connector rConn in runConns)
            {
                if (rConn.IsConnected) continue;
                foreach (Pipe rp in runPipes)
                {
                    if (rp == null || !rp.IsValidObject) continue;
                    Connector pConn = FindClosestEndConnector(rp, rConn.Origin);
                    if (pConn != null && !pConn.IsConnected && pConn.Origin.DistanceTo(rConn.Origin) < 1.0)
                    {
                        try { rConn.ConnectTo(pConn); break; } catch { }
                    }
                }
            }

            if (branchConn != null && !branchConn.IsConnected && snap.BranchPipe != null && snap.BranchPipe.IsValidObject)
            {
                Connector bPipeConn = FindClosestEndConnector(snap.BranchPipe, branchConn.Origin);
                if (bPipeConn != null && !bPipeConn.IsConnected && bPipeConn.Origin.DistanceTo(branchConn.Origin) < 1.5)
                {
                    try { branchConn.ConnectTo(bPipeConn); } catch { }
                }
            }
        }

        private static void HealAnyDisconnectedElbowsOrPipes(
            Document doc,
            Dictionary<long, Element> elementMap,
            Dictionary<long, double> targetPipeDiameters)
        {
            foreach (Element el in elementMap.Values)
            {
                if (!(el is FamilyInstance fitting) || !fitting.IsValidObject) continue;
                if (!IsPipeFitting(fitting) || IsTransitionFitting(fitting)) continue;

                List<Connector> fConns = GetElementConnectors(fitting);
                if (fConns.Count != 2) continue; // Elbows

                foreach (Connector fc in fConns)
                {
                    if (fc.IsConnected)
                    {
                        Pipe p = GetDirectlyConnectedPipe(fc, out _);
                        if (p != null && targetPipeDiameters.TryGetValue(p.Id.Value, out double d))
                        {
                            try { fc.Radius = d * 0.5; } catch { }
                        }
                    }
                }
            }
        }

        // ====================================================================
        // وضع الـ Tag على المواسير بدون سهم (مع تجاهل المواسير القصيرة أقل من 1 متر)
        // ====================================================================
        private static int TagSizedPipesWithoutLeader(
            Document doc,
            View activeView,
            Dictionary<long, Element> elementMap,
            Dictionary<long, double> targetPipeDiameters)
        {
            HashSet<long> sizedPipeIds = targetPipeDiameters.Keys.ToHashSet();
            FilteredElementCollector tagCollector = new FilteredElementCollector(doc, activeView.Id)
                .OfClass(typeof(IndependentTag));

            List<ElementId> oldTagsToDelete = new List<ElementId>();
            foreach (IndependentTag existingTag in tagCollector.Cast<IndependentTag>())
            {
                ICollection<ElementId> taggedIds = existingTag.GetTaggedLocalElementIds();
                if (taggedIds.Any(id => sizedPipeIds.Contains(id.Value)))
                {
                    oldTagsToDelete.Add(existingTag.Id);
                }
            }

            if (oldTagsToDelete.Count > 0)
            {
                doc.Delete(oldTagsToDelete);
            }

            int createdTags = 0;

            foreach (long pipeId in targetPipeDiameters.Keys)
            {
                if (!elementMap.TryGetValue(pipeId, out Element el) || !(el is Pipe pipe) || !pipe.IsValidObject)
                {
                    continue;
                }

                if (!(pipe.Location is LocationCurve locCurve) || locCurve.Curve == null)
                {
                    continue;
                }

                Curve curve = locCurve.Curve;

                // تجاهل أي ماسورة طولها صغير (أقل من 1000 مم / 1 متر) بما فيها وصلات امتداد الـ Tee القصيرة
                if (curve.Length < MinPipeLengthForTagFeet)
                {
                    continue;
                }

                XYZ startPt = curve.GetEndPoint(0);
                XYZ endPt = curve.GetEndPoint(1);

                // تجاهل الصواعد والنوازل الرأسية في المساقط الأفقية
                XYZ dir = (endPt - startPt).Normalize();
                if (Math.Abs(dir.Z) > 0.95 &&
                    (activeView.ViewType == ViewType.FloorPlan || activeView.ViewType == ViewType.CeilingPlan))
                {
                    continue;
                }

                XYZ midPoint = (startPt + endPt) * 0.5;
                Reference pipeRef = new Reference(pipe);

                try
                {
                    IndependentTag tag = IndependentTag.Create(
                        doc,
                        activeView.Id,
                        pipeRef,
                        false, // بدون سهم (HasLeader = false)
                        TagMode.TM_ADDBY_CATEGORY,
                        TagOrientation.Horizontal,
                        midPoint);

                    if (tag != null)
                    {
                        tag.HasLeader = false;
                        createdTags++;
                    }
                }
                catch { }
            }

            return createdTags;
        }

        // ====================================================================
        // دوال مساعدة (Helpers & Geometry Utilities)
        // ====================================================================
        private static void SetPipeDiameterSafe(Pipe pipe, double diameterFeet)
        {
            if (pipe == null || !pipe.IsValidObject) return;
            Parameter p = pipe.get_Parameter(BuiltInParameter.RBS_PIPE_DIAMETER_PARAM);
            if (p != null && !p.IsReadOnly && Math.Abs(p.AsDouble() - diameterFeet) > 1e-4)
            {
                p.Set(diameterFeet);
            }
        }

        private static XYZ GetTrueBranchDirection(XYZ teeCenter, Connector branchConn, Pipe branchPipe)
        {
            if (branchPipe != null && branchPipe.Location is LocationCurve lc && lc.Curve is Line line)
            {
                XYZ p0 = line.GetEndPoint(0);
                XYZ p1 = line.GetEndPoint(1);
                XYZ farEnd = (p0.DistanceTo(teeCenter) >= p1.DistanceTo(teeCenter)) ? p0 : p1;
                XYZ vec = farEnd - teeCenter;
                if (!vec.IsZeroLength())
                {
                    return vec.Normalize();
                }
            }

            return branchConn.CoordinateSystem.BasisZ.Normalize();
        }

        private static Connector GetTeeBranchConnector(FamilyInstance tee)
        {
            List<Connector> conns = GetElementConnectors(tee);
            if (!TryFindCollinearRunPair(conns, out Connector run1, out Connector run2)) return null;
            return conns.FirstOrDefault(c => c != run1 && c != run2);
        }

        private static bool TryFindCollinearRunPair(List<Connector> connectors, out Connector run1, out Connector run2)
        {
            run1 = null;
            run2 = null;

            for (int i = 0; i < connectors.Count; i++)
            {
                for (int j = i + 1; j < connectors.Count; j++)
                {
                    XYZ dir1 = connectors[i].CoordinateSystem.BasisZ;
                    XYZ dir2 = connectors[j].CoordinateSystem.BasisZ;

                    if (dir1.DotProduct(dir2) < -0.95)
                    {
                        run1 = connectors[i];
                        run2 = connectors[j];
                        return true;
                    }
                }
            }

            return false;
        }

        private static bool IsShortPipeAlreadyEndingAtTransition(
            Pipe pipe,
            Connector teeConn,
            out FamilyInstance existingTransition,
            out Pipe pipeAfterTransition)
        {
            existingTransition = null;
            pipeAfterTransition = null;

            if (!(pipe.Location is LocationCurve lc) || lc.Curve == null) return false;
            if (lc.Curve.Length > 2.0) return false; // أطول من ~60 سم ليست وصلة امتداد قصيرة

            foreach (Connector c in GetElementConnectors(pipe))
            {
                if (c.Origin.DistanceTo(teeConn.Origin) < 0.05) continue; // هذا الطرف المتصل بالـ Tee
                if (!c.IsConnected) continue;

                foreach (Connector refConn in c.AllRefs)
                {
                    if (refConn.Owner is FamilyInstance fi && IsTransitionFitting(fi))
                    {
                        existingTransition = fi;
                        foreach (Connector tc in GetElementConnectors(fi))
                        {
                            if (tc.Id == refConn.Id || !tc.IsConnected) continue;
                            foreach (Connector otherRef in tc.AllRefs)
                            {
                                if (otherRef.Owner is Pipe nextPipe && nextPipe.Id != pipe.Id)
                                {
                                    pipeAfterTransition = nextPipe;
                                    return true;
                                }
                            }
                        }
                        return true;
                    }
                }
            }

            return false;
        }

        private static XYZ GetPipeMidpoint(Pipe pipe)
        {
            if (pipe.Location is LocationCurve lc && lc.Curve != null)
            {
                return (lc.Curve.GetEndPoint(0) + lc.Curve.GetEndPoint(1)) * 0.5;
            }
            return XYZ.Zero;
        }

        private static Connector FindClosestEndConnector(Pipe pipe, XYZ targetPt)
        {
            Connector best = null;
            double minDist = double.MaxValue;

            foreach (Connector c in GetElementConnectors(pipe))
            {
                if (c.ConnectorType != ConnectorType.End) continue;
                double d = c.Origin.DistanceTo(targetPt);
                if (d < minDist)
                {
                    minDist = d;
                    best = c;
                }
            }

            return best;
        }

        private static bool IsSprinkler(Element el)
        {
            return el?.Category != null &&
                   el.Category.Id.Value == (long)BuiltInCategory.OST_Sprinklers;
        }

        private static bool IsPipeFitting(Element el)
        {
            return el?.Category != null &&
                   el.Category.Id.Value == (long)BuiltInCategory.OST_PipeFitting;
        }

        private static bool IsTransitionFitting(FamilyInstance fi)
        {
            if (!IsPipeFitting(fi)) return false;
            if (fi.MEPModel is MechanicalFitting mf)
            {
                return mf.PartType == PartType.Transition;
            }
            return false;
        }

        private static List<Connector> GetElementConnectors(Element el)
        {
            List<Connector> list = new List<Connector>();
            ConnectorSet connSet = null;

            if (el is MEPCurve mepCurve)
            {
                connSet = mepCurve.ConnectorManager?.Connectors;
            }
            else if (el is FamilyInstance fi)
            {
                connSet = fi.MEPModel?.ConnectorManager?.Connectors;
            }

            if (connSet != null)
            {
                foreach (Connector c in connSet)
                {
                    if (c.Domain == Domain.DomainPiping)
                    {
                        list.Add(c);
                    }
                }
            }

            return list;
        }

        private static Pipe GetDirectlyConnectedPipe(Connector fittingConnector, out Connector pipeConnector)
        {
            pipeConnector = null;
            if (!fittingConnector.IsConnected) return null;

            foreach (Connector refConn in fittingConnector.AllRefs)
            {
                if (refConn.Owner is Pipe pipe && refConn.Owner.Id != fittingConnector.Owner.Id)
                {
                    pipeConnector = refConn;
                    return pipe;
                }
            }

            return null;
        }

        private static Pipe GetConnectedPipeThroughOptionalTransition(Connector fittingConnector, out Connector pipeConnector)
        {
            pipeConnector = null;
            if (!fittingConnector.IsConnected) return null;

            foreach (Connector refConn in fittingConnector.AllRefs)
            {
                if (refConn.Owner == null || refConn.Owner.Id == fittingConnector.Owner.Id) continue;

                if (refConn.Owner is Pipe directPipe)
                {
                    pipeConnector = refConn;
                    return directPipe;
                }

                if (refConn.Owner is FamilyInstance transFi && IsTransitionFitting(transFi))
                {
                    foreach (Connector transConn in GetElementConnectors(transFi))
                    {
                        if (transConn.Id == refConn.Id || !transConn.IsConnected) continue;
                        foreach (Connector otherRef in transConn.AllRefs)
                        {
                            if (otherRef.Owner is Pipe pipeBehindTrans)
                            {
                                pipeConnector = otherRef;
                                return pipeBehindTrans;
                            }
                        }
                    }
                }
            }

            return null;
        }
    }

    public class FireNetworkSelectionFilter : ISelectionFilter
    {
        public bool AllowElement(Element elem)
        {
            if (elem?.Category == null) return false;
            long catId = elem.Category.Id.Value;

            return catId == (long)BuiltInCategory.OST_Sprinklers ||
                   catId == (long)BuiltInCategory.OST_PipeCurves ||
                   catId == (long)BuiltInCategory.OST_PipeFitting;
        }

        public bool AllowReference(Reference reference, XYZ position) => false;
    }

    public class PipeSizingWarningSwallower : IFailuresPreprocessor
    {
        public FailureProcessingResult PreprocessFailures(FailuresAccessor failuresAccessor)
        {
            IList<FailureMessageAccessor> failures = failuresAccessor.GetFailureMessages();
            foreach (FailureMessageAccessor f in failures)
            {
                if (f.GetSeverity() == FailureSeverity.Warning)
                {
                    failuresAccessor.DeleteWarning(f);
                }
            }
            return FailureProcessingResult.Continue;
        }
    }
}

/* ============================================================================
 * 1. ملف المشروع (FirePipeSizer.csproj) - خاص بـ Revit 2025 (.NET 8.0)
 * ============================================================================
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net8.0-windows</TargetFramework>
    <UseWPF>true</UseWPF>
    <PlatformTarget>x64</PlatformTarget>
    <ImplicitUsings>disable</ImplicitUsings>
    <Nullable>disable</Nullable>
    <CopyLocalLockFileAssemblies>false</CopyLocalLockFileAssemblies>
  </PropertyGroup>

  <ItemGroup>
    <Reference Include="RevitAPI">
      <HintPath>C:\Program Files\Autodesk\Revit 2025\RevitAPI.dll</HintPath>
      <Private>False</Private>
    </Reference>
    <Reference Include="RevitAPIUI">
      <HintPath>C:\Program Files\Autodesk\Revit 2025\RevitAPIUI.dll</HintPath>
      <Private>False</Private>
    </Reference>
  </ItemGroup>
</Project>

 * ============================================================================
 * 2. ملف التعريف (FirePipeSizer.addin)
 * المسار: %AppData%\Autodesk\Revit\Addins\2025\FirePipeSizer.addin
 * ============================================================================
<?xml version="1.0" encoding="utf-8"?>
<RevitAddIns>
  <AddIn Type="Command">
    <Name>Fire Pipe Schedule Sizer (Ordinary Hazard)</Name>
    <Assembly>C:\Path\To\Your\Build\FirePipeSizer.dll</Assembly>
    <AddInId>8D2C95F8-9DFB-4121-A123-456789ABCDEF</AddInId>
    <FullClassName>FirePipeSizer.FirePipeSizerCommand</FullClassName>
    <VendorId>MEP_FIRE</VendorId>
    <VendorDescription>Fire Fighting Pipe Sizer NFPA 13 Ordinary Hazard</VendorDescription>
  </AddIn>
</RevitAddIns>

 * ============================================================================
 * 3. ملف التثبيت التلقائي الصامت لـ pyRevit (INSTALL.bat)
 * ============================================================================
@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion

set "SOURCE_EXT=%~dp0FirePipeSizer.extension"
set "PYREVIT_EXT_DIR=%APPDATA%\pyRevit\Extensions"
set "TARGET_EXT=%PYREVIT_EXT_DIR%\FirePipeSizer.extension"

if not exist "%PYREVIT_EXT_DIR%" (
    mkdir "%PYREVIT_EXT_DIR%" >nul 2>&1
)

if exist "%TARGET_EXT%" (
    rmdir /s /q "%TARGET_EXT%" >nul 2>&1
)

xcopy "%SOURCE_EXT%" "%TARGET_EXT%\" /E /I /Y /Q >nul 2>&1

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
    "$iniPath = Join-Path $env:APPDATA 'pyRevit\pyRevit_config.ini'; " ^
    "$extDir = Join-Path $env:APPDATA 'pyRevit\Extensions'; " ^
    "$extDirEsc = $extDir.Replace('\', '\\'); " ^
    "if (Test-Path $iniPath) { " ^
    "    $content = Get-Content $iniPath -Raw -Encoding UTF8; " ^
    "    if ($content -notmatch [regex]::Escape($extDir) -and $content -notmatch [regex]::Escape($extDirEsc)) { " ^
    "        if ($content -match 'userextensions\s*=\s*\[([^\]]*)\]') { " ^
    "            $inner = $matches[1].Trim(); " ^
    "            $newInner = if ($inner) { \"$inner, `\"$extDirEsc`\"\" } else { \"`\"$extDirEsc`\"\" }; " ^
    "            $content = $content -replace 'userextensions\s*=\s*\[[^\]]*\]', \"userextensions = [$newInner]\"; " ^
    "            Set-Content -Path $iniPath -Value $content -Encoding UTF8; " ^
    "        } " ^
    "    } " ^
    "}" >nul 2>&1

where pyrevit >nul 2>&1
if %ERRORLEVEL% EQU 0 (
    call pyrevit configs userextensions add "%PYREVIT_EXT_DIR%" >nul 2>&1
)

exit /b 0

 * ============================================================================
 * 4. ملف إلغاء التثبيت التلقائي الصامت لـ pyRevit (UNINSTALL.bat)
 * ============================================================================
@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion

set "TARGET_EXT=%APPDATA%\pyRevit\Extensions\FirePipeSizer.extension"
set "REVIT25_ADDIN=%APPDATA%\Autodesk\Revit\Addins\2025\FirePipeSizer.addin"
set "REVIT25_DLL_DIR=%APPDATA%\Autodesk\Revit\Addins\2025\FirePipeSizer"

if exist "%TARGET_EXT%" (
    rmdir /s /q "%TARGET_EXT%" >nul 2>&1
)

if exist "%REVIT25_ADDIN%" (
    del /f /q "%REVIT25_ADDIN%" >nul 2>&1
)

if exist "%REVIT25_DLL_DIR%" (
    rmdir /s /q "%REVIT25_DLL_DIR%" >nul 2>&1
)

exit /b 0
============================================================================ */