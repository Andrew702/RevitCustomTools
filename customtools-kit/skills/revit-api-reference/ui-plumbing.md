# Autodesk.Revit.UI.Plumbing

NAMESPACE: Autodesk.Revit.UI.Plumbing
--------------------------------------------------------------------------------

[INTERFACE] IPipeFittingAndAccessoryPressureDropUIServer
Full Name: Autodesk.Revit.UI.Plumbing.IPipeFittingAndAccessoryPressureDropUIServer
Description: Interface for external servers providing optional UI for pipe fitting and pipe accessory coefficient calculation.
Remarks: This service works with pipe fitting and accessory pressure drop service. It provides the settings for the pipe fitting and accessory pressure drop server if needed; and it also provides UI for user to input the settings in Revit. A typical way to use the external server can be: Implement a server class that derives from this interfaceCreate a new server object and register it with the service.

  METHODS:
    ShowSettings(PipeFittingAndAccessoryPressureDropUIData data)
      Description: Shows the settings UI.
    GetDBServerId()
      Description: Returns the Id of the corresponding DB server for which this server provides an optional UI.

--------------------------------------------------------------------------------

[INTERFACE] IPipeFittingAndAccessoryPressureDropUIServerProxy
Full Name: Autodesk.Revit.UI.Plumbing.IPipeFittingAndAccessoryPressureDropUIServerProxy

  METHODS:
    ShowSettings(PipeFittingAndAccessoryPressureDropUIData data)
      Description: Shows the settings UI.
    GetDBServerId()
      Description: Returns the Id of the corresponding DB server for which this server provides an optional UI.

--------------------------------------------------------------------------------

[TYPE] PipeFittingAndAccessoryPressureDropUIData
Full Name: Autodesk.Revit.UI.Plumbing.PipeFittingAndAccessoryPressureDropUIData
Description: The input and output data used by external UI servers for storing UI settings.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.

  METHODS:
    GetUIDataItems()
      Description: Gets all UI data items stored in the UI data.
    GetUnits()
      Description: Gets units.

--------------------------------------------------------------------------------

[TYPE] PipeFittingAndAccessoryPressureDropUIDataItem
Full Name: Autodesk.Revit.UI.Plumbing.PipeFittingAndAccessoryPressureDropUIDataItem
Description: The input and output data used by external UI servers for initializing and storing the UI settings.
Remarks: One family instance has one UI data item. The UI data item contains a corresponding PipeFittingAndAccessoryData which is used for initialing the UI settings and an entity which is used for storing the UI settings.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.

  METHODS:
    GetPipeFittingAndAccessoryData()
      Description: Gets the fitting data stored in the UI data item.
    SetEntity(Entity entity)
      Description: Stores the entity in the UI data item.
    GetEntity()
      Description: Returns the entity set by UI server. or an invalid entity otherwise.

--------------------------------------------------------------------------------
