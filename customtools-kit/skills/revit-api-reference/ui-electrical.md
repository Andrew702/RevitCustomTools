# Autodesk.Revit.UI.Electrical

NAMESPACE: Autodesk.Revit.UI.Electrical
--------------------------------------------------------------------------------

[TYPE] ElectricalAnalyticalLoadCombinationUIData
Full Name: Autodesk.Revit.UI.Electrical.ElectricalAnalyticalLoadCombinationUIData
Description: The input and output data used by external UI servers for storing UI settings. Load and its belonged LoadSet mapping.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.

  METHODS:
    GetLoadLoadSetMap()
      Description: Get the mapping of Load and the LoadSet it belongs to(will be invalidElementId if the Load doesn't belong to any LoadSets).
    Initialize(Document arg0)

--------------------------------------------------------------------------------

[TYPE] ElectricalAnalyticalLoadSetUIData
Full Name: Autodesk.Revit.UI.Electrical.ElectricalAnalyticalLoadSetUIData
Description: The input and output data used by external UI servers for storing UI settings. TODO: Change to ElementIdSet after getLoadSet exposed as public api in PointLoadData.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.

  METHODS:
    GetEditedLoadSetId()
      Description: Get current edited load set.
    SetEditedLoadSetId(ElementId arg0)
      Description: Set current edited load set.
    SetCurrentLoads(ISet<ElementId> arg0)
      Description: Set current loads in current load set.
    GetCurrentLoads()
      Description: Get current loads in current load set.
    SetAvailableLoads(Document arg0, ISet<ElementId> arg1)
      Description: Set all the available loads that can be added to current load set.
    GetAvailableLoadMap()
      Description: Get the available load map contains all the loads that can be added to current load set, and its current corresponding LoadSet id.

--------------------------------------------------------------------------------

[INTERFACE] IElectricalAnalyticalLoadCombinationUIServer
Full Name: Autodesk.Revit.UI.Electrical.IElectricalAnalyticalLoadCombinationUIServer
Description: The interface used to provide UI on managing Electrical Analytical Load Combination.

  METHODS:
    ShowDialog(Document document, ElectricalAnalyticalLoadCombinationUIData data)
      Description: Shows dialog on managing Electrical Analytical Load Combination.

--------------------------------------------------------------------------------

[INTERFACE] IElectricalAnalyticalLoadCombinationUIServerProxy
Full Name: Autodesk.Revit.UI.Electrical.IElectricalAnalyticalLoadCombinationUIServerProxy

  METHODS:
    ShowDialog(Document document, ElectricalAnalyticalLoadCombinationUIData data)
      Description: Shows dialog on managing Electrical Analytical Load Combination.

--------------------------------------------------------------------------------

[INTERFACE] IElectricalAnalyticalLoadSetUIServer
Full Name: Autodesk.Revit.UI.Electrical.IElectricalAnalyticalLoadSetUIServer
Description: The interface used to provide UI on managing Electrical Analytical Load Set.

  METHODS:
    ShowDialog(Document document, ElectricalAnalyticalLoadSetUIData data)
      Description: Shows dialog on managing Electrical Analytical Load Set.

--------------------------------------------------------------------------------

[INTERFACE] IElectricalAnalyticalLoadSetUIServerProxy
Full Name: Autodesk.Revit.UI.Electrical.IElectricalAnalyticalLoadSetUIServerProxy

  METHODS:
    ShowDialog(Document document, ElectricalAnalyticalLoadSetUIData data)
      Description: Shows dialog on managing Electrical Analytical Load Set.

--------------------------------------------------------------------------------
