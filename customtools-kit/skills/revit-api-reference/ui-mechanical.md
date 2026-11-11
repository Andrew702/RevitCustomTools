# Autodesk.Revit.UI.Mechanical

NAMESPACE: Autodesk.Revit.UI.Mechanical
--------------------------------------------------------------------------------

[TYPE] DuctFittingAndAccessoryPressureDropUIData
Full Name: Autodesk.Revit.UI.Mechanical.DuctFittingAndAccessoryPressureDropUIData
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

[TYPE] DuctFittingAndAccessoryPressureDropUIDataItem
Full Name: Autodesk.Revit.UI.Mechanical.DuctFittingAndAccessoryPressureDropUIDataItem
Description: Each duct fitting or duct accessory FamilyInstance has one DuctFittingAndAccessoryPressureDropUIDataItem.
Remarks: One family instance has one UI data item. The UI data item contains a corresponding DuctFittingAndAccessoryData which is used for initialing the UI settings and an entity which is used for storing the UI settings.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.

  METHODS:
    GetDuctFittingAndAccessoryData()
      Description: Gets the fitting data stored in the UI data item.
    SetEntity(Entity entity)
      Description: Stores the entity in the UI data item.
    GetEntity()
      Description: Returns the entity set by UI server. or an invalid entity otherwise.

--------------------------------------------------------------------------------

[INTERFACE] IDuctFittingAndAccessoryPressureDropUIServer
Full Name: Autodesk.Revit.UI.Mechanical.IDuctFittingAndAccessoryPressureDropUIServer
Description: Interface for external servers providing optional UI for duct fitting and duct accessory coefficient calculation.
Remarks: This service works with duct fitting and accessory pressure drop service. It provides the settings for the duct fitting and accessory pressure drop server if needed; and it also provides UI for user to input the settings in Revit. A typical way to use the external server can be: Implement a server class that derives from this interfaceCreate a new server object and register it with the service.

  METHODS:
    ShowSettings(DuctFittingAndAccessoryPressureDropUIData data)
      Description: Shows the settings UI.
    GetDBServerId()
      Description: Returns the Id of the corresponding DB server for which this server provides an optional UI.

--------------------------------------------------------------------------------

[INTERFACE] IDuctFittingAndAccessoryPressureDropUIServerProxy
Full Name: Autodesk.Revit.UI.Mechanical.IDuctFittingAndAccessoryPressureDropUIServerProxy

  METHODS:
    ShowSettings(DuctFittingAndAccessoryPressureDropUIData data)
      Description: Shows the settings UI.
    GetDBServerId()
      Description: Returns the Id of the corresponding DB server for which this server provides an optional UI.

--------------------------------------------------------------------------------
