# Autodesk.Revit.UI [I-R]

NAMESPACE: Autodesk.Revit.UI
--------------------------------------------------------------------------------

[INTERFACE] IExternalEventHandler
Full Name: Autodesk.Revit.UI.IExternalEventHandler
Description: An interface to be executed when an external event is raised.
Remarks: An instance of a class implementing this interface will be registered with Revit first, and every time the corresponding external event is raised, the Execute method of this interface will be invoked.

  METHODS:
    GetName()
      Description: String identification of the event handler.
    Execute(UIApplication arg0)
      Description: This method is called to handle the external event.
    Execute(UIControlledApplication arg0)
      Description: This method is called to handle the external event.
    Execute(ApplicationEntryPoint arg0)
      Description: This method is called to handle the external event.

--------------------------------------------------------------------------------

[INTERFACE] IExternalResourceUIServer
Full Name: Autodesk.Revit.UI.IExternalResourceUIServer
Description: The interface used to provide custom handling of UI operations related to external resources.
Remarks: IExternalResourceUIServer is the UI server associated with IExternalResourceServer. IExternalResourceServer provides an interface for loading an external resource (such as a Revit link or the keynote data) from a source outside of Revit. IExternalResourceUIServer provides an interface for displaying the results of such an operation to the Revit user. IExternalResourceUIServers must be associated with an IExternalResourceServer in order to display any UI. Implement GetDBServerId to declare a relationship between an IExternalResourceUIServer and an IExternalResourceServer. The primary method in IExternalResourceUIServer is HandleLoadResourceResults(Document,IList`1<ExternalResourceLoadData>). After an IExternalResourceServer loads an external resource, Revit will call HandleLoadResourceResults() on the IExternalResourceUIServer, so that it may display any related UI. Revit will provide an ExternalResourceLoadData to the UI server, which will contain information about the resource which was loaded, information about the context of the load operation, and any Revit-side errors. The ExternalResourceLoadData passed to HandleLoadResourceResults will also contain a GUID to uniquely identify the load request. This identifier can help IExternalResourceUIServers query their IExternalResourceServers for additional information about errors that occurred during specific load operations. Particularly, the IExternalResourceUIServer may wish to ask the IExternalResourceServer about errors which Revit is not aware of. For example, if the IExternalResourceServer includes a website and the user is not logged in, Revit will not have any information about this error.

  METHODS:
    HandleBrowseResult(ExternalResourceUIBrowseResultType resultType, String browsingItemPath)
      Description: Implement this method to handle results from browsing external resources in the UI. It is recommended that the server only respond in the case of a critical error.
    HandleLoadResourceResults(Document document, IList<ExternalResourceLoadData> loadData)
      Description: Implement this method to display any UI related to messages or errors that result when the DB server associated with this UI server attempts to load an external resource.
    GetDBServerId()
      Description: Implement this method to return the id of the server which is associated with this UI server.

--------------------------------------------------------------------------------

[INTERFACE] IExternalResourceUIServerProxy
Full Name: Autodesk.Revit.UI.IExternalResourceUIServerProxy

  METHODS:
    HandleBrowseResult(ExternalResourceUIBrowseResultType resultType, String browsingItemPath)
      Description: Implement this method to handle results from browsing external resources in the UI. It is recommended that the server only respond in the case of a critical error.
    HandleLoadResourceResults(Document document, IList<ExternalResourceLoadData> loadData)
      Description: Implement this method to display any UI related to messages or errors that result when the DB server associated with this UI server attempts to load an external resource.
    GetDBServerId()
      Description: Implement this method to return the id of the server which is associated with this UI server.

--------------------------------------------------------------------------------

[INTERFACE] IFCExternalServiceUIData
Full Name: Autodesk.Revit.UI.IFCExternalServiceUIData
Description: UI data wrapper for IFCExternalServiceUIData.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.
    Document
      Description: return the document
    IsReset
      Description: flag to indicate the value has been reset
    ParamId
      Description: the parameter id
    SelectedIFCItem
      Description: The selected IFC Item (can be IFC Entity, or PredefinedType)

  METHODS:
    GetRevitElementIds()
      Description: return the list of revit Element Ids
    GetParentHwnd()
      Description: return the parent handle

--------------------------------------------------------------------------------

[INTERFACE] IFrameworkElementCreator
Full Name: Autodesk.Revit.UI.IFrameworkElementCreator
Description: Interface that the Revit UI will call, if present, to construct the FrameworkElement for the pane.

  METHODS:
    CreateFrameworkElement()
      Description: Method called to create the FrameworkElement.

--------------------------------------------------------------------------------

[INTERFACE] IIFCEntityTreeUIServer
Full Name: Autodesk.Revit.UI.IIFCEntityTreeUIServer
Description: The interface used to provide UI on IFC Entity selection.

  METHODS:
    ShowDialog(IFCExternalServiceUIData data)
      Description: Shows dialog on managing IFCEntityTreeUI.

--------------------------------------------------------------------------------

[INTERFACE] IIFCEntityTreeUIServerProxy
Full Name: Autodesk.Revit.UI.IIFCEntityTreeUIServerProxy

  METHODS:
    ShowDialog(IFCExternalServiceUIData data)
      Description: Shows dialog on managing IFCEntityTreeUI.

--------------------------------------------------------------------------------

[INTERFACE] IMacroManagerUIServer
Full Name: Autodesk.Revit.UI.IMacroManagerUIServer
Description: The interface used to provide Macro Manager UI.

  METHODS:
    ShowMacroManagerDialog(MacroManagerUIData data)
      Description: Shows dialog Macro Manager main dialog.

--------------------------------------------------------------------------------

[INTERFACE] IMacroManagerUIServerProxy
Full Name: Autodesk.Revit.UI.IMacroManagerUIServerProxy

  METHODS:
    ShowMacroManagerDialog(MacroManagerUIData data)
      Description: Shows dialog Macro Manager main dialog.

--------------------------------------------------------------------------------

[INTERFACE] IParamDefExternalButtonUIProvider
Full Name: Autodesk.Revit.UI.IParamDefExternalButtonUIProvider
Description: IParamDefExternalButtonUIProvider.

  METHODS:
    GetProviderName()
    GetProviderId()
    OnClickedButton(Document arg0, ElementId arg1, ElementId arg2)

--------------------------------------------------------------------------------

[INTERFACE] IParamDefExternalButtonUIProviderProxy
Full Name: Autodesk.Revit.UI.IParamDefExternalButtonUIProviderProxy

  METHODS:
    GetProviderName()
    GetProviderId()
    OnClickedButton(Document arg0, ElementId arg1, ElementId arg2)

--------------------------------------------------------------------------------

[INTERFACE] IRevisionsOnSheetUIServer
Full Name: Autodesk.Revit.UI.IRevisionsOnSheetUIServer
Description: The interface used to provide UI for sheet's Revisions On Sheet property.

  METHODS:
    ShowDialog(RevisionsOnSheetUIServiceData data)
      Description: Shows dialog on managing RevisionsOnSheetUI.

--------------------------------------------------------------------------------

[INTERFACE] IRevisionsOnSheetUIServerProxy
Full Name: Autodesk.Revit.UI.IRevisionsOnSheetUIServerProxy

  METHODS:
    ShowDialog(RevisionsOnSheetUIServiceData data)
      Description: Shows dialog on managing RevisionsOnSheetUI.

--------------------------------------------------------------------------------

[INTERFACE] ISiteLinkerUIServer
Full Name: Autodesk.Revit.UI.ISiteLinkerUIServer
Description: The interface used to provide UI of link topography.

  METHODS:
    ShowLinkDlg(Document document, Boolean popSignin, SiteLinkerUIData data)
      Description: The method that Revit will invoke to show link topography dialog.
    GetDBServerId()
      Description: Implement this method to return the id of the server which is associated with this UI server.

--------------------------------------------------------------------------------

[INTERFACE] ISiteLinkerUIServerProxy
Full Name: Autodesk.Revit.UI.ISiteLinkerUIServerProxy

  METHODS:
    ShowLinkDlg(Document document, Boolean popSignin, SiteLinkerUIData data)
      Description: The method that Revit will invoke to show link topography dialog.
    GetDBServerId()
      Description: Implement this method to return the id of the server which is associated with this UI server.

--------------------------------------------------------------------------------

[INTERFACE] ISnappingServer
Full Name: Autodesk.Revit.UI.ISnappingServer
Description: An interface that all servers of SnappingService implement.

  METHODS:
    FindSnaps(SnappingServiceData arg0)
      Description: Finds snaps to the nearest point and to planes perpendicular to the work plane.

--------------------------------------------------------------------------------

[INTERFACE] ISnappingServerProxy
Full Name: Autodesk.Revit.UI.ISnappingServerProxy

  METHODS:
    FindSnaps(SnappingServiceData arg0)
      Description: Finds snaps to the nearest point and to planes perpendicular to the work plane.

--------------------------------------------------------------------------------

[INTERFACE] ITemporaryGraphicsHandler
Full Name: Autodesk.Revit.UI.ITemporaryGraphicsHandler
Description: Interface class for external server of TemporaryGraphicsHandlerService.

  METHODS:
    OnClick(TemporaryGraphicsCommandData data)
      Description: Handles mouse click event on a given temporary graphics object managed by TemporaryGraphicsManager.

--------------------------------------------------------------------------------

[INTERFACE] ITemporaryGraphicsHandlerProxy
Full Name: Autodesk.Revit.UI.ITemporaryGraphicsHandlerProxy

  METHODS:
    OnClick(TemporaryGraphicsCommandData data)
      Description: Handles mouse click event on a given temporary graphics object managed by TemporaryGraphicsManager.

--------------------------------------------------------------------------------

[INTERFACE] IViewSheetSetUIServer
Full Name: Autodesk.Revit.UI.IViewSheetSetUIServer
Description: The interface used to provide UI on managing ViewSheetSet.

  METHODS:
    ShowDialog(Document document, ViewSheetSetUIData data)
      Description: Shows dialog on managing ViewSheetSet.

--------------------------------------------------------------------------------

[INTERFACE] IViewSheetSetUIServerProxy
Full Name: Autodesk.Revit.UI.IViewSheetSetUIServerProxy

  METHODS:
    ShowDialog(Document document, ViewSheetSetUIData data)
      Description: Shows dialog on managing ViewSheetSet.

--------------------------------------------------------------------------------

[TYPE] ItemData
Full Name: Autodesk.Revit.UI.ItemData
Description: Base class used to contain information necessary to construct RibbonItem and ContextMenuItem

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.
    ToolTip
      Description: The tooltip of item.
    Name
      Description: The internal name of the item.

  METHODS:
    ItemData(String arg0)
      Description: Initialize the member

--------------------------------------------------------------------------------

[ENUM] ItemSelectionDialogResult
Full Name: Autodesk.Revit.UI.ItemSelectionDialogResult
Description: An enumerated type listing the possible responses from a prompted dialog where the user is asked to select one or more items.

  VALUES:
    Canceled
      Description: The user canceled the prompted dialog. No selected item(s) are available from the dialog interfaces.
    Confirmed
      Description: The user selected one or more item(s) from the prompted dialog and confirmed the selection. The selected item(s) are available from the dialog interfaces.

--------------------------------------------------------------------------------

[TYPE] LicensingUtils
Full Name: Autodesk.Revit.UI.LicensingUtils
Description: A collection of functions related to a product license checking.

  METHODS:
    CheckExtensionLicense(Guid productId)
      Description: Checks if the user has a valid extension license for given product.
    ReleaseLicense(Guid productId)
      Description: Releases a license for a given product obtained by CheckLicense(Guid).
    CheckLicense(Guid productId)
      Description: Checks if the user has a valid license for given product.
    GetProductId(String productName, String productKey, String featureId)
      Description: Registers a product with the licensing component and returns an id of the product to be used when checking for a valid license.

--------------------------------------------------------------------------------

[TYPE] MacroManagerUI
Full Name: Autodesk.Revit.UI.MacroManagerUI
Description: The Macro managing UI.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.

  METHODS:
    LaunchMacroManagerDialog(Application application)
      Description: Launches the Macro manager dialog.
    LaunchMacroManagerDialog(ControlledApplication application)
      Description: Launches the Macro manager dialog.

--------------------------------------------------------------------------------

[TYPE] MacroManagerUIData
Full Name: Autodesk.Revit.UI.MacroManagerUIData
Description: Macro Manager UI data wrapper.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.

  METHODS:
    GetApplication()
      Description: Returns the Application.
    MacroManagerUIData(Application arg0)
    MacroManagerUIData(ControlledApplication arg0)

--------------------------------------------------------------------------------

[TYPE] MenuItem
Full Name: Autodesk.Revit.UI.MenuItem
Description: An abstract base class that represent a context menu item.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.

--------------------------------------------------------------------------------

[TYPE] ParamDefExternalButtonUIProviderRegistry
Full Name: Autodesk.Revit.UI.ParamDefExternalButtonUIProviderRegistry
Description: ParamDefExternalButtonUIProviderRegistry

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.

  METHODS:
    GetProvider(ElementId arg0)
    GetProvider(Guid arg0)
    UnregisterProvider(ElementId arg0)
    UnregisterProvider(Guid arg0)
    RegisterProvider(ElementId arg0, IParamDefExternalButtonUIProvider arg1)
    RegisterProvider(Guid arg0, IParamDefExternalButtonUIProvider arg1)

--------------------------------------------------------------------------------

[TYPE] PointCloudSnappingUtilities
Full Name: Autodesk.Revit.UI.PointCloudSnappingUtilities
Description: This is a utilities class for accessing PointClouds.

  METHODS:
    GetARCQueryForActiveView(PointCloudType type)
      Description: Gets ARCQuery corresponding to the type and active view.
    GetVisibleScanGUIDs(PointCloudInstance pointCloudInstance, View dbView)
      Description: Given a PointCloudInstance, get those of its scans which are visible in the given view.
    GetPlanes(PointCloudInstance pointCloudInstance, View dbView)
      Description: Gets the bounding planes for the given point cloud and view.
    GetReCapNativeAccess(PointCloudType type)
      Description: Returns native pointer to IRCData object that corresponds to a loaded and open point cloud in ReCap SDK

--------------------------------------------------------------------------------

[ENUM] PostableCommand
Full Name: Autodesk.Revit.UI.PostableCommand
Description: Enumerates all of the built-in commands which can be posted by an API application.

  VALUES:
    StatusBar
      Description: Displays the status bar at the bottom of the Revit window.
    ExitRevit
      Description: Exit Revit.
    CanvasTheme
      Description: Sets the color theme of the canvas to dark or light.
    TileViews
      Description: Arranges all open views within the application window, tiled so you can see each one in the drawing area.
    TabViews
      Description: Arranges all open views in the drawing area as tabs in a single window.
    PasteFromClipboard
      Description: Pastes elements from the clipboard into the current view.
    CutToClipboard
      Description: Removes selected elements, and places them on the clipboard.
    CopyToClipboard
      Description: Copies selected elements to the clipboard.
    PrintPreview
      Description: Displays a preview version of the current view or sheet to print.
    Print
      Description: Sends the current drawing area or selected views and sheets to a printer or a printable file.
    PrintSetup
      Description: Specifies print options.
    SaveAsProject
      Description: Saves the current Revit project file.
    Save
      Description: Saves the currently open project file.
    Close
      Description: Close Revit.
    OpenRevitFile
      Description: Opens any Revit file type.
    AddInsManager
      Description: Opens the Add-Ins Manager dialog, where you can enable and disable add-ins.
    Optimize
      Description: Access energy and environmental performance data in Insight.
    LinkTopography
      Description: Links existing topography to the current Revit model.
    RepairCentralModel
      Description: Repairs a corrupt central model.
    DynamoPlayer
      Description: Preview, select, and run your Dynamo graphs from a single dialog.
    SpaceNaming
      Description: Assigns the names and numbers from architectural rooms to MEP spaces used for building performance analysis.
    SubstitutionSettings
      Description: Opens the Twinmotion Substitution Settings dialog.
    LaunchInDockedWindow
      Description: Access the Content Catalog in the Revit session from a docked window.
    LaunchInBrowser
      Description: Access the Content Catalog in the default browser.
    LaunchAsApp
      Description: Open the Content Catalog in a separate window.
    ToposolidSmoothShading
      Description: Display toposolid elements in the model with smoothed surfaces.
    OperatingSchedules
      Description: Opens the Building Operation Schedules Editor.
    ToposolidByFace
      Description: Creates an element using a non-vertical face of a mass.
    CoordinationModelChanges
      Description: Displays the overview of changes between the current version of a linked coordination model from Autodesk Docs and any of its previous versions.
    PDF
      Description: Creates PDF files.
    PropertyLineData
      Description: Define the angle display and units used when creating and labeling property lines.
    Loads
      Description: Defines point, line, and area loads in an analytical model.
    CoordinationModelAutodeskDocs
      Description: Links a coordination model view from Autodesk Docs into the current project.
    CoordinationModelLocal
      Description: Links a NWD or NWC file to provide context for the Revit model.
    PanelByExtrusion
      Description: Creates an analytical panel perpendicular to the current work plane after a sketch of the path.
    RebarBendingDetail
      Description: Creates realistic or schematic bar bending details for the selected individual rebar or sets.
    AnalyticalAutomation
      Description: Automates the creation, element connection, and update of the analytical model, using the physical representation as context.
    CreateFromImport
      Description: Creates a solid topographical element.
    Toposolid
      Description: Creates a solid topographical element.
    PanelByBoundary
      Description: Creates a planar analytical panel for the current work plane after a sketch of the contour.
    DynamoPlayerForSteel
      Description: Places steel connections on selected elements using pre-defined rules.
    OpenCloudModel
      Description: Opens a Revit cloud model.
    ElectricalAnalyticalLoadTypeSettings
      Description: Opens the Electrical Analytical Load Type Settings dialog to define the power requirement for area-based loads.
    ResetSharedCoordinates
      Description: Eliminate shared coordinates in the host model.
    SharedViews
      Description: Opens and closes the Shared Views palette.
    WorksharingMonitor
      Description: Launches Worksharing Monitor to manage a file-based workshared model.
    BatchPrint
      Description: Print a large number of drawings with a batch job.
    AnalyticalMember
      Description: Places an analytical member in the project.
    LinkImage
      Description: Inserts a link to an image into a model view.
    LinkPDF
      Description: Inserts a link to a PDF into a model view.
    SystemsAnalysis
      Description: Performs a systems analysis and generates a report for whole building energy simulation and analysis.
    SaveAsCloudModel
      Description: Saves the current Revit model to the cloud.
    ToggleHome
      Description: Toggle Revit Home.
    CutBy
      Description: Creates a cut on a model element along the shape of another intersecting model element and a cut through the intersecting element. The connection between the two elements is also created.
    CutThrough
      Description: Creates a cut through a model element around the contour of another intersecting model element. The weld between the two elements is also created.
    SawCutWeb
      Description: Creates a cut on a beam adjusted according to the web of another intersecting beam and the related connection between the beams.
    SawCutFlange
      Description: Creates a cut on a beam adjusted according to the flange of another intersecting beam and the related connection between the beams.
    Miter
      Description: Creates a miter cut vertically or at the bisecting line of two beams and the related connection between the beams.
    Cope
      Description: Creates a parametric cope on intersecting beams and the related connection between the beams.
    ContourCut
      Description: Creates a contour cut on the selected faces of a beam or a plate.
    ShearStuds
      Description: Creates shear studs and the related welds on the selected face of model elements.
    Anchors
      Description: Inserts anchors and the related holes in the selected model elements.
    Holes
      Description: Inserts holes on the selected face of model elements.
    Bolts
      Description: Inserts bolts and the related holes in the selected model elements.
    Plate
      Description: Creates a structural plate in the building model.
    Welds
      Description: Inserts a weld on one of the available edges of the model elements to be connected.
    CornerCut
      Description: Creates a cut on the corner of a selected plate.
    CopeSkewed
      Description: Creates a skewed cope at the selected beam end, either at the top or at the bottom.
    Shorten
      Description: Creates a shorten object on the selected beam that can trim or extend the beam.
    DeleteEnergyModel
      Description: Removes the energy analytical model from the Revit project.
    Dynamo
      Description: Provides access to Dynamo, an open source visual programming platform for designers.
    LoadRebarShapeIntoProjectAndClose
      Description: Loads the rebar shape into open projects or family files and closes the family after it loads.
    FabricationPart
      Description: Displays the MEP Fabrication Parts palette.
    LoadFamilyIntoProjectAndClose
      Description: Loads the family into open projects or family files and closes the family after it loads.
    SpatialGrid
      Description: Place a square or hexagonal grid in a room element.
    PeopleContent
      Description: Place a family to indicate a person and a physical distance radius into the view.
    OneWayIndicator
      Description: Place a one-way annotation family into the view.
    MultiplePaths
      Description: Places multiple paths of travel between two selected points using a specified minimum path separation for each path.
    MultipleValuesIndication
      Description: Specifies the value indicated for a parameter when multiple elements with different parameter values are selected.
    PathOfTravel
      Description: Creates a path of travel along the shortest distance between 2 selected points.
    RevealObstacles
      Description: Highlights categories that are considered obstacles in the view.
    AssemblyCode
      Description: Specifies the location of the assembly code file or reloads the assembly code table from the current file.
    PublishSettings
      Description: Selects the views and sheets to publish to the cloud.
    CollaborateInCloud
      Description: Enables collaboration in the cloud, which allows team members to work on a model simultaneously.
    Collaborate
      Description: Enables collaboration so team members can work on a model simultaneously.
    GlobalParameters
      Description: Specifies parameters that can be added to a project, and used to define values of other parameters.
    DisplaceElements
      Description: Creates a view-specific representation of model elements that can be displaced in the view.
    CreateEnergyModel
      Description: Creates the energy analytical model.
    RenderGallery
      Description: Opens your online gallery of completed and in-progress renderings in a web browser.
    RenderInCloud
      Description: Renders 3D views online to create still images or interactive panoramas.
    ManageConnectionToARevitServerAccelerator
      Description: Specifies the Revit Server Accelerator to use for worksharing, or changes the accelerator to which you are connected.
    StairTreadOrRiserNumber
      Description: Creates a sequence of tread or riser numbers for a run in plan, elevation, or section views.
    CreateAssembly
      Description: Creates an assembly from elements you select in the drawing area.
    GuideGrid
      Description: Creates a new guide element in the active sheet to help align elements within and between sheets.
    ExportGBXML
      Description: Saves the model as a gbXML file.
    Generate
      Description: Creates the energy analytical model and generates design options and potential performance outcomes with Insight.
    EnergySettings
      Description: Specifies parameters used to create the energy analytical model.
    FindOrReplace
      Description: Finds and replaces text in an open project file.
    LoadsScalingDisplay
      Description: Overrides the load type graphics scale using the project scale.
    BoundaryConditionsSettings
      Description: Selects the family symbol and adjusts the spacing for boundary conditions.
    LoadCasesAndCombinations
      Description: Adds and edits load combinations for the analytical model.
    LoadCasesDisplay
      Description: Adds and edits load cases for the analytical model.
    OpenProject
      Description: Opens a Revit project.
    Multiplanar
      Description: Toggles the ability to define a rebar shape bent in more than one plane.
    HalftoneOrUnderlay
      Description: Customizes halftone and underlay elements in view.
    SaveAsFamily
      Description: Saves the current family.
    SaveAsTemplate
      Description: Saves the current Revit project file as a template.
    BeamOrColumnJoins
      Description: Adjusts how beams and columns frame into one another.
    KeyboardShortcuts
      Description: Assigns key sequences to tools.
    MirrorDrawAxis
      Description: Draws a temporary line to use as an axis for mirroring.
    MeasureAlongAnElement
      Description: Measures the length of an element.
    MeasureBetweenTwoReferences
      Description: Measures the distance between two elements or references.
    ArcLengthDimension
      Description: Places a dimension that measures the length of a curved wall or other element.
    RadialDimension
      Description: Places a dimension that measures the radius of an inner curve or fillet.
    AngularDimension
      Description: Places a dimension that measures the angle between reference points sharing a common intersection.
    LinearDimension
      Description: Places horizontal or vertical dimensions that measure the distance between reference points.
    AlignedDimension
      Description: Places dimensions between parallel references, or between multiple points.
    TrimOrExtendMultipleElements
      Description: Trims or extends multiple elements (such as walls, lines, and beams) to a boundary defined by another element.
    TrimOrExtendSingleElement
      Description: Trims or extends one element (such as a wall, line, or beam) to a boundary defined by another element.
    TrimOrExtendToCorner
      Description: Trims or extends elements (such as walls or beams) to form a corner.
    AnalyticalLink
      Description: Creates an analytical element that connects two separate analytical nodes.
    ColorSchemes
      Description: Creates or modifies a color fill scheme for rooms and areas.
    EditRebarCover
      Description: Edits the rebar cover references of an entire rebar host or an individual face.
    VoidSweptBlend
      Description: Creates a blend that sweeps along a defined path, and uses the resulting 3D shape to remove part of a solid 3D shape.
    SolidSweptBlend
      Description: Creates a blend that sweeps along a defined path.
    AreaReinforcementSymbol
      Description: Places a symbol that shows extents and hook types for the selected area reinforcement.
    StructuralAreaReinforcement
      Description: Sketches the boundary of an area to populate with rebar.
    BeamSystemSymbol
      Description: Places a beam system span tag.
    RemoveCoping
      Description: Removes coping from steel beams and columns.
    ApplyCoping
      Description: Adds coping to steel beams and columns.
    GraphicalColumnSchedule
      Description: Creates a graphical column schedule for the project.
    ShowLastReport
      Description: Displays the most recent interference check report.
    HideBoundaryOpenEnds
      Description: Hides dots that display on the open ends of area based load boundary lines.
    PlumbingEquipment
      Description: Places plumbing equipment such as hot water heaters, domestic water pumps, and sewage pumps.
    MechanicalControlDevice
      Description: Places a mechanical control device such as thermostats, CO2 sensors, and humidistats.
    ShowBoundaryOpenEnds
      Description: Displays dots on the open ends of area based load boundary lines.
    MEPFabricationDuctworkStiffener
      Description: Places a stiffener on fabrication ductwork.
    EquipmentLoad
      Description: Opens the System Browser to define equipment loads, such as a chiller or other specific equipment.
    AreaBasedLoadBoundary
      Description: Places a boundary line for electrical area based loads.
    CreateAnAreaBasedLoad
      Description: Creates an area based load from the area defined by the area based load boundaries.
    StructuralTrusses
      Description: Adds a truss to the structure model.
    SynchronizeNow
      Description: Updates a local copy of a workshared project using settings from the Synchronize with Central dialog.
    InPlaceMass
      Description: Creates a mass that is unique to the project.
    PlaceMass
      Description: Places an instance of a mass family in the project.
    AutomaticBeamSystem
      Description: Creates a layout that is used to control the number and spacing of a series of parallel beams.
    SaveAsLibraryView
      Description: Saves a copy of all loaded families, the selected family, group, or view to your library.
    Insert2DElementsFromFile
      Description: Copies 2D elements from a detail view (saved in another project) into a detail view in the current project.
    InsertViewsFromFile
      Description: Copies specified views (sheets, schedules, or drafting views) from a project file and saves them in the current project.
    RepeatingDetailComponent
      Description: Repeats a detail component along a path.
    CheckSpelling
      Description: Checks the spelling of text notes in a selection or in the current view or sheet.
    SlabEdgeFloor
      Description: Shapes the horizontal edge of a floor slab.
    Gutter
      Description: Adds a gutter to the edge of a roof, soffit, or fascia, or to model lines.
    Fascia
      Description: Adds fascia to the edge of a roof, soffit, or other fascia, or to model lines.
    ShowWorkPlane
      Description: Displays or hides the active work plane in the view.
    AreaAndVolumeComputations
      Description: Specifies how areas and volumes are calculated, and creates area schemes.
    SiteComponent
      Description: Adds site-specific elements, such as trees, parking islands, and fire hydrants.
    SystemZone
      Description: Create a system-zone for analytical spaces.
    MultiPointRouting
      Description: Automatically build a run of connected MEP fabrication parts by clicking points in the model.
    ShowDisconnects
      Description: Controls the display of graphical disconnect warnings for duct, pipe, conduit, cable tray, electrical circuits, and fabrication hangers.
    ParallelPipes
      Description: Creates parallel runs of pipe based on an initial pipe run.
    PipePlaceholder
      Description: Draws placeholder pipe without elbow or tee fittings.
    DuctPlaceholder
      Description: Draws placeholder duct without elbow or tee fittings.
    ParallelConduits
      Description: Creates parallel runs of conduit based on an initial conduit run.
    EditATemplate
      Description: Modifies a specific panel schedule template.
    ManageTemplates
      Description: Manages and applies panel schedule templates to existing schedules in the project.
    Conduit
      Description: Draws rigid conduit runs.
    CableTray
      Description: Draws cable tray runs such as rigid ladder or channel cable tray.
    ConduitFitting
      Description: Places a conduit fitting. These fittings include elbows, tees, wyes, crosses, and other unions.
    CableTrayFitting
      Description: Places a cable tray fitting. These fittings include elbows, tees, wyes, crosses, and other unions.
    ConduitConnector
      Description: Adds a conduit connector to a component.
    CableTrayConnector
      Description: Adds a cable tray connector to a component.
    Telephone
      Description: Places a telephone jack.
    Security
      Description: Places security devices such as door locks, motion sensors, and surveillance cameras.
    NurseCall
      Description: Places nurse call devices such as call stations, code blue stations, and door lights.
    Lighting
      Description: Places lighting switches such as daylight sensors, occupancy sensors, and manual switches.
    FireAlarm
      Description: Places fire alarm devices such as smoke detectors, manual pull stations, and annunciators.
    Data
      Description: Places data devices such as ethernet and other network connections.
    Communication
      Description: Places communication devices such as intercom system components.
    SplineWire
      Description: Draws splined wire runs.
    ChamferedWire
      Description: Draws chamfered wire runs.
    BuildingOrSpaceTypeSettings
      Description: Opens the Building and Space Type Settings dialog to manage building and space parameters and schedules.
    Zone
      Description: Defines HVAC zones within a project.
    PipeConnector
      Description: Adds a pipe connector to a component.
    DuctConnector
      Description: Adds a duct connector to a component.
    ElectricalConnector
      Description: Adds an electrical connector to a component.
    Sprinkler
      Description: Places a sprinkler.
    PlumbingFixture
      Description: Places plumbing fixtures. These fixtures include sinks, water closets, tubs, drains, and various appliances.
    MechanicalSettings
      Description: Opens the Mechanical Settings dialog.
    CheckDuctSystems
      Description: Verifies all duct systems for properly connected ductwork and valid system assignments.
    CheckPipeSystems
      Description: Verifies all pipe systems for properly connected pipes and valid system assignments.
    PipeLegend
      Description: Places a legend to indicate the color fills associated with piping systems.
    ArcWire
      Description: Draws arced wire runs.
    PipeAccessory
      Description: Places a pipe accessory. These accessories include connectors, valves, and inline water heaters.
    PipeFitting
      Description: Places a pipe fitting. These fittings include elbows, tees, wyes, crosses, unions, and other types of fittings.
    FlexPipe
      Description: Draws flexible piping.
    Pipe
      Description: Draws rigid piping.
    DemandFactors
      Description: Applies demand factors to a panel.
    CheckCircuits
      Description: Verifies all circuits for proper connections to panels and valid system assignments. Errors are reported in a warning dialog.
    ElectricalFixture
      Description: Places electrical devices such as receptacles, junction boxes, and other power devices.
    ElectricalEquipment
      Description: Places electrical equipment such as panels and switch gear.
    LightingFixture
      Description: Places lighting fixtures such as ceiling, wall, and recessed lights.
    LoadClassifications
      Description: Assigns and specifies demand factors to a load classification.
    ElectricalSettings
      Description: Opens the Electrical Settings dialog to define distribution systems, wire types, cable tray and conduit sizes, and demand factors.
    PanelSchedules
      Description: Generates a panel schedule for a specified panel.
    DuctLegend
      Description: Places a legend to indicate the color fills associated with ductwork in duct systems.
    ConvertToFlexDuct
      Description: Changes a length of ductwork connected to an air terminal from rigid duct to flexible duct.
    FlexDuct
      Description: Draws round and rectangular flexible ductwork.
    DuctFitting
      Description: Places a duct fitting. These fittings include elbows, tees, wyes, crosses, and other types of fittings.
    MechanicalEquipment
      Description: Places mechanical equipment such as boilers, furnaces, or fans.
    Duct
      Description: Draws rigid round, rectangular, or oval ductwork.
    AirTerminal
      Description: Places a register, grille, or diffuser.
    DuctAccessory
      Description: Places a duct accessory. These accessories include dampers, filters and smoke detectors.
    ReCenterReference
      Description: Move the reference lines of all of the rooms in the view back to the center of the rooms.
    TogglePAndIDModelerBrowser
      Description: Toggle P&ID Modeler browser.
    PAndIDSettings
      Description: Manage the mappings between elements, such as services and families, between the P&ID drawing and the Revit model.
    PAndIDModeler
      Description: Create a 3D piping model directly from a 2D P&ID drawing in the cloud.
    InsertCoupler
      Description: Places a reinforcement coupler element to join rebar in a host.
    SelectionBox
      Description: Isolates selected elements in the current view (if a 3D isometric view) or the default 3D view.
    LinkIFC
      Description: Links an IFC file to the current project to reference its information for additional design work.
    FabricationSettings
      Description: Opens the Fabrication Settings dialog.
    LinearMultiRebarAnnotation
      Description: Tags multiple elements with a single annotation that displays linear dimensions between references as well as parameters from the referenced elements. For example, all rebar in a rebar set can be referenced with a single tag.
    AlignedMultiRebarAnnotation
      Description: Tags multiple elements with a single annotation that displays aligned dimensions between references as well as parameters from the referenced elements. For example, all rebar in a rebar set can be referenced with a single tag.
    SingleFabricSheetPlacement
      Description: Places a single fabric sheet on floors, walls, and foundation slabs.
    OpenSampleFiles
      Description: Opens a Revit sample file.
    PipePressureLossReport
      Description: Generates a pressure loss report for one or more pipe systems.
    DuctPressureLossReport
      Description: Generates a pressure loss report for one or more duct systems.
    PlaceOnStairOrRamp
      Description: Places a railing on a stair or ramp.
    FabricReinforcementSymbol
      Description: Located on the Symbol panel of the Annotate tab.Places a symbol that represents the fabric sheet.
    StructuralFabricArea
      Description: Located on the Reinforcement panel of the Structure tab (or Modify tab for floors, walls and foundation slabs).Sketches the boundary of a fabric area to populate with fabric sheets.
    DiameterDimensionTypes
      Description: Defines attributes for diameter dimensions.
    DiameterDimension
      Description: Places a dimension that measures the diameter of an arc or circle.
    ReconcileHosting
      Description: Lists tags and elements hosted by the linked model that require review, due to changes in the linked model.
    FormWorkPlaneView
      Description: Enables the Workplane Viewer.
    NavigationBar
      Description: Shows or hides the navigation bar, which provides access to the ViewCube, SteeringWheels, and zoom/pan functions.
    MacroSecurity
      Description: Specifies the default security settings for macros in the Revit application.
    MacroManager
      Description: Opens the Macro Manager to run, create, or delete a macro.
    AllowableBarTypes
      Description: Defines the allowable rebar types (diameters) of the shape type.
    BeamAnnotations
      Description: Places multiple beam tags, annotations, and spot elevations.
    ViewCube
      Description: Shows or hides the ViewCube, which allows you to change the orientation of a 3D view.
    CreateParts
      Description: Creates parts from the layers or subcomponents of a selected element.
    OpenFamily
      Description: Opens a Revit family.
    ExportFBX
      Description: Saves a 3D view as an FBX file.
    ReinforcementSettings
      Description: Customizes reinforcement settings such as rounding parameters, rebar hosting and abbreviations of area/path reinforcement tagging.
    MajorSegment
      Description: Identifies one segment of the rebar shape that maintains its general position in rotation and auto-expansion behaviors.
    MaskingRegion
      Description: Creates a graphic that obscures elements in a project or family.
    DuplicateAsDependent
      Description: Creates a view that is dependent on the original view.
    OverrideByFilter
      Description: Changes the graphic display settings for all elements in the view that meet the criteria specified in a filter.
    OverrideByElement
      Description: Changes the graphic display settings for selected elements in the current view.
    ToggleRevealHiddenElementsMode
      Description: Toggle reveal hidden elements mode.
    HideElements
      Description: Hides selected elements in the current view.
    SpotSlope
      Description: Displays the slope at a specific point on a face or an edge of a model element.
    ShaftOpening
      Description: Creates a vertical opening that spans multiple levels, cutting through intervening roofs, floors, and ceilings.
    WallOpening
      Description: Cuts a rectangular opening in a straight or curved wall.
    DormerOpening
      Description: Cuts a roof to create an opening for a dormer.
    VerticalOpening
      Description: Cuts a vertical opening through a roof, floor, or ceiling.
    OpeningByFace
      Description: Creates an opening that is perpendicular to the selected face of a roof, floor, or ceiling.
    PathReinforcementSymbol
      Description: Places a symbol that shows extents and hook types for the selected path reinforcement.
    StructuralPathReinforcement
      Description: Sketches the path of evenly placed reinforcing bars that are created perpendicular to the sketch.
    BoundaryConditions
      Description: Defines point, line, and area boundary conditions in an analytical model.
    MultiCategoryTag
      Description: Attaches tags to elements of multiple categories, based on a shared parameter.
    ShowWorksharingMakeEditableControls
      Description: Enables/Disables display of "Make Editable" controls when elements are selected.
    ActivateControlsAndDimensions
      Description: Enable or disable the visibility of pins, constraints, and temporary dimensions when multiple elements are selected.
    EditSelection
      Description: Edits a previously saved selection set.
    SaveSelection
      Description: Saves the currently selected elements as a set.
    LoadSelection
      Description: Loads a previously saved selection set.
    UserKeynote
      Description: Tags an element with a keynote that you select.
    MaterialKeynote
      Description: Tags a selected element using the keynote specified for its material.
    ElementKeynote
      Description: Tags a selected element using the keynote specified for the element type.
    Slab
      Description: Adds a foundation slab to the building model.
    CoordinationSettings
      Description: Specifies mapping behavior when copying MEP fixtures from a linked model into the current project.
    MaterialTag
      Description: Tags a selected element using the description specified for its material.
    Isolated
      Description: Adds footings or pile caps to the building model.
    Wall
      Description: Creates foundations hosted by walls.
    CoordinationSelectLink
      Description: Displays warnings for monitored elements between linked projects and the host project.
    CoordinationReviewUseCurrentProject
      Description: Displays warnings for monitored elements in the current project.
    CopyMonitorSelectLink
      Description: Copies selected elements from a linked project to the host project, and monitors changes to these elements.
    CopyMonitorUseCurrentProject
      Description: Monitors grids, levels, columns, walls, floors, and openings within the current project.
    StructuralRebar
      Description: Places planar, multi-planar or free form rebar.
    ShowMassZonesAndShades
      Description: Displays mass zones, glazing, and shades if they have been specified.
    ShowMassSurfaceTypes
      Description: Displays mass faces, including any glazing and shades that have been specified.
    ShowMassByViewSettings
      Description: Displays masses based on the settings for the current view. By default, masses are turned off.
    WallByFaceWall
      Description: Creates walls using faces of a mass or generic model.
    CurtainSystemByFace
      Description: Creates a curtain system on the face of a mass or generic model.
    ShowMassFormAndFloors
      Description: Displays mass forms and any mass floors you have specified in all views.
    RebarCoverSettings
      Description: Adds, removes, or modifies the default rebar cover settings.
    ReferenceLine
      Description: Creates a reference line that you can use when creating a new family, or to create constraints for the family.
    StructuralSettings
      Description: Defines settings for analytical elements and the display of structural framing.
    Scale
      Description: Resizes the selected item.
    StructuralFloor
      Description: Creates a structural floor (slab) for the current level of the building model.
    SpanDirectionSymbol
      Description: Places a span direction symbol on a structural floor.
    StructuralWall
      Description: Creates a load-bearing or shear wall in the building model.
    StructuralColumn
      Description: Adds a vertical load-bearing element to the building model.
    Brace
      Description: Adds diagonal structural members connected to beams and columns.
    Beam
      Description: Adds individual beams, a chain of beams, or beams along grid lines.
    Railing
      Description: Creates a railing by sketching the railing path.
    SaveAsLibraryFamily
      Description: Saves a copy of all loaded families, the selected family, group, or view to your library.
    EditingRequests
      Description: Displays a list of other users' requests to borrow elements in your worksets, and your pending requests.
    PickToEdit
      Description: Opens a design option for editing by selecting an element contained in the option.
    AddToSet
      Description: Moves selected elements from the main model to one or more design options in a set.
    DesignOptions
      Description: Creates and manages design option sets and individual design options for the project.
    ViewReference
      Description: Adds an annotation indicating the sheet number and detail number for a selected view.
    Matchline
      Description: Adds matchlines to indicate where a view is split.
    BrowserOrganization
      Description: Changes the way that views are listed in the Project Browser.
    PlanRegion
      Description: Creates a plan region within a view.
    ParametersService
      Description: Use the Parameters Service to manage shared parameters and import them into a Revit session.
    PublishCoordinates
      Description: Determines the coordinates used in the current model, and uses them for a linked model.
    SelectById
      Description: Uses an element's unique identifier to locate and select the element in the current view.
    IdsOfSelection
      Description: Displays unique identifiers for the selected elements.
    ReportSharedCoordinates
      Description: Displays shared coordinates of a linked model within a host model.
    AcquireCoordinates
      Description: Determines the coordinates used in a linked project, and uses them for the current project.
    Location
      Description: Specifies the geographic location for the project.
    DuplicateWithDetailing
      Description: Creates a view that includes model geometry and view-specific elements from the current view.
    RotateTrueNorth
      Description: Changes the angle for a project relative to True North.
    RelocateProject
      Description: Moves the model relative to the shared coordinate system.
    ProjectParameters
      Description: Specifies parameters that can be added to categories of elements in a project, and used in schedules.
    ExportImagesandAnimationsImage
      Description: Saves animations or image files.
    LinkRevit
      Description: Links another Revit model to the current model.
    ThinLines
      Description: Displays all lines on screen as a single width, regardless of zoom level.
    SplitWithGap
      Description: Splits a wall, pipe, duct, cable tray, conduit, structural framing or a column into 2 segments with a defined gap.
    LabelContours
      Description: Displays the elevations of contour lines.
    RebarLine
      Description: Defines lines and geometry of the rebar shape.
    TitleBlock
      Description: Creates a title block element in a sheet view.
    PlaceDecal
      Description: Places an image on surfaces of a building model for rendering.
    PurgeUnused
      Description: Removes unused families and types from a project.
    Offset
      Description: Copies or moves a selected element (such as a line, wall, or beam) a specified distance perpendicular to its length.
    LegendComponent
      Description: Adds a graphic representation of a selected model element to a legend view.
    SharedParameters
      Description: Specifies parameters that can be used in multiple families and projects.
    TagAllNotTagged
      Description: Adds tags to multiple elements in one step.
    SwitchJoinOrder
      Description: Changes the order in which elements join with one another.
    UnjoinGeometry
      Description: Removes a join between 2 or more elements.
    JoinGeometry
      Description: Creates clean joins between 2 or more host elements that share a common face, such as walls and floors.
    Area
      Description: Creates an area defined by walls and boundary lines.
    AreaBoundary
      Description: Defines boundaries for areas.
    AreaTag
      Description: Tags the selected area.
    CloseInactiveViews
      Description: Closes open views except for the currently active view. The current view remains open in the drawing area.
    ExportReportsSchedule
      Description: Saves a schedule or Room/Area report.
    CutProfile
      Description: Changes the shape of elements that are cut in a view, such as roofs, walls, floors, and the layers of compound structures.
    SymbolicLine
      Description: Creates lines that are meant for symbolic purposes only, and are not part of the actual geometry of the component or building model.
    TransferProjectStandards
      Description: Copies selected project settings from another open project to the current project.
    ParkingComponent
      Description: Adds parking spaces to a topography.
    SaveAsLibraryGroup
      Description: Saves a copy of all loaded families, the selected family, group, or view to your library.
    LoadAsGroup
      Description: Loads a Revit file as a group.
    ExportODBCDatabase
      Description: Saves model data to an ODBC database.
    RestoreBackup
      Description: Rolls back changes made to a workshared project, or saves a selected backup version to be the current working model.
    SplitFace
      Description: Divides the face of an element (such as a wall or floor) into regions for the application of different materials.
    CreateTemplateFromCurrentView
      Description: Creates a view template using the properties of the current view as the basis for the new template.
    ManageViewTemplates
      Description: Displays parameters for view templates in the project.
    RemoveHiddenLinesByElement
      Description: Removes hidden lines for model elements and detail elements that are obscured by other elements in the active view only.
    ShowHiddenLinesByElement
      Description: Displays hidden lines for individual model elements and detail elements that are obscured by other elements in the current view.
    ModelText
      Description: Adds 3D text to the building model.
    NoteBlock
      Description: Creates a schedule of annotations added using the Symbol tool.
    RemovePaint
      Description: Removes paint from selected faces.
    Paint
      Description: Applies a material to the face of an element.
    SweepWall
      Description: Creates a wall sweep by extruding a profile along a path.
    RevealWall
      Description: Extrudes a profile along a path to create a cutout in a wall.
    ApplyTemplatePropertiesToCurrentView
      Description: Applies properties stored in a view template to the current view.
    ManageImages
      Description: Lists all raster images used in the project.
    GradedRegion
      Description: Modifies topography to indicate changes during the construction process.
    AreaPlan
      Description: Creates an area plan view.
    SheetList
      Description: Creates a schedule that lists the drawings in the project.
    ModelInPlace
      Description: Creates a component that is unique to the project.
    ProjectInformation
      Description: Specifies basic information about the project, including the project status and client information.
    SynchronizeAndModifySettings
      Description: Allows you to specify options for the synchronization operation.
    RevisionCloud
      Description: Adds a revision cloud to the current view or sheet to indicate design areas that have changed.
    Demolish
      Description: Marks elements as demolished in the current phase.
    Legend
      Description: Creates a list of building components and annotations used in a project.
    DraftingView
      Description: Creates a view showing details that are not directly associated with the building model.
    SetWorkPlane
      Description: Specifies the work plane for the current view or for a selected work-plane-based element.
    Linework
      Description: Overrides the line style for a selected line in the active view only.
    ScopeBox
      Description: Controls the visibility of datum elements (grids, levels, and reference planes) in specific views.
    MatchTypeProperties
      Description: Converts one or more elements to match the type of another element in the same view.
    ImportPDF
      Description: Inserts a PDF file into a model view to use as a background image or visual aid.
    ImportImage
      Description: Imports a raster image into a Revit project to use as a background image or visual aid during the creation or presentation of the model.
    PropertyLine
      Description: Creates a property line in a plan view.
    Phases
      Description: Specifies project phases, phase filters, and graphic overrides for phases.
    Worksets
      Description: Creates worksets and adds elements to them.
    CreateSimilar
      Description: Places an element of the same type as the selected element
    Insulation
      Description: Places a batt insulation graphic in a detail view.
    DetailLine
      Description: Creates view-specific lines.
    DetailComponent
      Description: Adds a view-specific detail component to a view.
    OverrideByCategory
      Description: Changes the graphic display settings for all elements that belong to the same category as the selected element in the current view.
    PlaceDetailGroup
      Description: Places an instance of a detail group in the view.
    UncutGeometry
      Description: Selects which geometry does not get cut when you join geometry.
    CutGeometry
      Description: Selects the geometry to cut.
    VoidSweep
      Description: Creates a 3D shape by sweeping a 2D profile along a path, and uses the resulting 3D shape to remove part of a solid 3D shape.
    VoidRevolve
      Description: Creates a 3D shape by sweeping a 2D profile around an axis, and uses the 3D shape to remove part of a solid 3D shape.
    VoidBlend
      Description: Creates a 3D blend, which is then used to remove part of a solid 3D shape.
    VoidExtrusion
      Description: Creates a 3D shape that is then used to remove part of a solid 3D shape.
    DetailLevel
      Description: Specifies the detail level (coarse, medium, or fine) that applies to each view scale by default.
    ReflectedCeilingPlan
      Description: Creates a reflected ceiling plan view.
    LineStyles
      Description: Creates or modifies line styles.
    AlignmentStationLabelTypes
      Description: Defines attributes for Alignment Station Labels.
    ReviewWarnings
      Description: Displays a list of messages that you can ignore or resolve.
    SpotCoordinateTypes
      Description: Defines attributes for spot coordinates.
    SpotElevationTypes
      Description: Defines attributes for spot elevations.
    Arrowheads
      Description: Specifies line weights, fills, and styles for annotation arrowheads.
    SpotSlopeTypes
      Description: Defines attributes for spot slopes.
    AlignedToSamePlace
      Description: Pastes the elements to the same place from which they were cut or copied.
    NewAnnotationSymbol
      Description: Creates a tag or symbol to identify elements in the project.
    LoadedTagsAndSymbols
      Description: Lists the tags and symbols that will be used for each element category.
    AlignedToSelectedViews
      Description: Pastes selected elements, including view-specific elements such as dimensions, into specified views.
    TagByCategory
      Description: Attaches a tag to an element based on the element category.
    AlignedToSelectedLevels
      Description: Pastes multiple elements from one level to specified levels.
    StartingView
      Description: Specifies the view that first displays when you open the model.
    WallJoins
      Description: Changes how walls join together (butt, miter, square off).
    AlignedToPickedLevel
      Description: Pastes the selected elements into a elevation view or a section view.
    AlignedToCurrentView
      Description: Pastes elements that were cut or copied from another view into the current view.
    RoomSeparator
      Description: Creates a separation line to bound rooms where no walls or other room-bounding elements exist.
    Ramp
      Description: Adds a ramp to the building model.
    CreateGroup
      Description: Creates a group of elements for easy reuse.
    SolidSweep
      Description: Creates a 3D shape by sweeping a 2D profile along a path.
    Callout
      Description: Creates a rectangular callout in the view.
    ScheduleOrQuantities
      Description: Creates a key schedule or a schedule of building components.
    SolidRevolve
      Description: Creates a 3D shape by sweeping a 2D profile around an axis.
    ManageLinks
      Description: Provides options for managing linked files to building models.
    SolidBlend
      Description: Creates a solid 3D shape that changes along its length, blending from a starting shape to an ending shape.
    JoinOrUnjoinRoof
      Description: Connects roofs to other roofs or walls, or reverses a previous join.
    BuildingElevation
      Description: Creates an elevation view.
    ColorFillLegend
      Description: Places a legend in a view to indicate the meanings of color fills for rooms or areas.
    ExportOptionsExportSetupsDWGOrDXF
      Description: Sets export options for CAD.
    ExportOptionsExportSetupsDGN
      Description: Sets export options for CAD.
    DuplicateView
      Description: Creates a view that contains only the model geometry from the current view.
    Symbol
      Description: Places a 2D annotation drawing symbol in the current view.
    Align
      Description: Aligns one or more elements with a selected element.
    RoomTag
      Description: Tags the selected room.
    FilledRegion
      Description: Creates a 2D, view-specific graphic with a fill pattern and a boundary line.
    FamilyTypes
      Description: Allows you to enter parameter values for existing family types, add parameters to the family, or create new types within the family.
    CurtainWallMullion
      Description: Creates a horizontal or vertical mullion on a curtain grid.
    CurtainGrid
      Description: Creates a grid line in a curtain wall or curtain system.
    Room
      Description: Creates a room bounded by model elements (such as walls, floors, and ceilings) and separation lines.
    Options
      Description: Display Revit Options Dialog.
    DecalTypes
      Description: Creates a decal that you can use to place images on surfaces of a building model for rendering.
    MaterialAssets
      Description: Modifies the assets that define a material.
    DeactivateView
      Description: Deactivates the view, so you can no longer change the view from the sheet.
    Materials
      Description: Specifies the materials and associated properties to apply to model elements or families.
    ActivateView
      Description: Enables you to modify the selected view without leaving the sheet.
    NewProject
      Description: Creates a Revit project file.
    Opening
      Description: Creates an opening in a host, such as a wall or ceiling.
    VisibilityOrGraphics
      Description: Overrides the default visibility and graphic display of model elements and annotations in the current view.
    Label
      Description: Creates a label for the annotation symbol.
    Default3DView
      Description: Opens the default orthographic 3D view.
    FillPatterns
      Description: Creates or modifies drafting patterns and model patterns.
    AutomaticCeiling
      Description: Creates a ceiling at a specified distance above the level in which it resides.
    NewTitleBlock
      Description: Opens a template for creating a Title Block family.
    Text
      Description: Adds text annotations (notes) to the current view.
    PlaceView
      Description: Adds a view to a sheet.
    Copy
      Description: Copies selected elements and places them in the specified location in the current view.
    Move
      Description: Moves selected elements to the specified location in the current view.
    Array
      Description: Creates a linear or radial array of selected elements.
    LinePatterns
      Description: Creates or modifies line patterns.
    TemporaryDimensions
      Description: Specifies the placement and component references for temporary dimensions.
    Filters
      Description: Creates a filter to modify the visibility and graphics of elements in views based on element parameters.
    PickAPlane
      Description: Select a plane in the view to define a new workplane.
    Control
      Description: Adds a flip arrow to the view.
    Undo
      Description: Reverses the most recent action
    Redo
      Description: Reverses the effects of the previous UNDO command
    ReferencePlane
      Description: Creates a reference plane using drawing tools.
    StairPath
      Description: Annotates the slope direction and walk line of a stair.
    ModelLine
      Description: Creates a line that exists in 3D space and is visible in all views of a project.
    PlaceAComponent
      Description: Places an element in the building model, based on a selected element type.
    SolidExtrusion
      Description: Creates a 3D solid by extruding a 2D shape (profile).
    Unpin
      Description: Unlocks a model element so it can move.
    Walkthrough
      Description: Creates an animated 3D walkthrough of a model.
    Pin
      Description: Locks a model element in place.
    LoadAutodeskFamily
      Description: Load an Autodesk family from the cloud.
    NewConceptualMass
      Description: Opens a template for creating a conceptual massing model.
    LoadShapes
      Description: Loads a Revit family into the current file.
    NewFamily
      Description: Creates a set of custom components to use in projects.
    PointCloud
      Description: Links a Point Cloud file (*.rcp or *.rcs) into the current project.
    LinkCAD
      Description: Links a CAD file to the current Revit project.
    ImportCAD
      Description: Imports data or 3D geometry from other CAD programs to a Revit model or family.
    NewSheet
      Description: Creates a page for a document set.
    ProjectBrowser
      Description: Displays the Project Browser.
    Camera
      Description: Creates a 3D view from the perspective of a camera placed in the view.
    Section
      Description: Creates a section view.
    FloorPlan
      Description: Creates a floor plan view.
    StructuralPlan
      Description: Creates a structural plan view.
    ProjectUnits
      Description: Specifies the display format for units of measure.
    Snaps
      Description: Specifies snap increments, and enables or disables snap points.
    AnalysisDisplayStyles
      Description: Specifies a presentation format for visualizing analysis results.
    ObjectStyles
      Description: Specifies line weights, colors, and patterns, and materials for model objects, annotation objects, and imported objects.
    LineWeights
      Description: Creates or modifies line weights.
    MirrorPickAxis
      Description: Reverses the position of selected elements, using an existing line or edge as the mirror axis.
    Rotate
      Description: Rotates selected elements around an axis.
    RotateProjectNorth
      Description: Changes the relationship of elements relative to Project North (the top of the drawing area) in plan views.
    MirrorProject
      Description: Flips the position of a project around a selected axis.
    ArchitecturalColumn
      Description: Adds architectural columns to the building model.
    Stair
      Description: Adds a stair to the building model by creating common run, landing, and support components.
    ArchitecturalFloor
      Description: Creates a floor for the current level of the building model.
    FramingElevation
      Description: Creates a framing elevation to show vertical bracing.
    Level
      Description: Adds a level to the model.
    TypeProperties
      Description: Displays properties for the family type to which the selected element belongs.
    SpaceSeparator
      Description: Draws a space separation line to divide space.
    SpaceTag
      Description: Labels spaces in a project.
    Space
      Description: Places analytical spaces to account for the entire volume within the model. This includes rooms, plenums and chases.
    Delete
      Description: Removes selected elements from the building model.
    Window
      Description: Adds windows to the building model.
    Door
      Description: Adds doors to the building model.
    ArchitecturalWall
      Description: Creates a non-structural wall in the building model.
    Grid
      Description: Places column grid lines in the building design.
    SunSettings
      Description: Specifies the location of the sun for solar studies, walkthroughs, and rendered images.
    ExportImagesandAnimationsSolarStudy
      Description: Saves animations or image files.
    ExportImagesandAnimationsWalkthrough
      Description: Saves animations or image files.
    FamilyCategoryAndParameters
      Description: Assigns the properties of a predefined family category to the component you are creating.
    ReinforcementNumbers
      Description: Defines or edits numbering sequences by partition for rebar and fabric sheets.
    StatusBarDesignOptions
      Description: Displays the active design option in the status bar.
    StatusBarWorksets
      Description: For a workshared project, displays the active workset and the number of Others' pending Editing Requests in the status bar.
    TogglePropertiesPalette
      Description: Displays or hides a palette where you can view and edit instance properties.
    ShapeStatus
      Description: When enabled, this button indicates that the rebar shape is not valid.
    BottomChord
      Description: Draws the bottom chord of the truss family.
    TopChord
      Description: Draws the top chord of the truss family.
    Web
      Description: Draws the web elements between the chords.
    KeynotingSettings
      Description: Specifies the location of the keynote table and the numbering method for keynotes.
    KeynoteLegend
      Description: Creates a list of the keynotes used in a project, and their definitions.
    OpenIFCOptions
      Description: Sets options for the IFC template and class mapping.
    ExportExportTypes
      Description: Exports family types from the current family to a text (.txt) file.
    ImportTypes
      Description: Imports family types from a text (.txt) file into the current family.
    DWFMarkup
      Description: Links marked-up DWF files into a Revit project so you can see the markups on corresponding sheets.
    MaterialTakeoff
      Description: Creates a list of the sub-components or materials of any Revit family category.
    RelinquishAllMine
      Description: Releases ownership of worksets and borrowed elements that have not been changed.
    OpenIFC
      Description: Opens an IFC file.
    ExportCADFormatsOBJ
      Description: Creates DWG, DXF, DGN, OBJ, SAT, STL or STEP files.
    ExportCADFormatsSTL
      Description: Creates DWG, DXF, DGN, OBJ, SAT, STL or STEP files.
    ExportPDF
      Description: Creates PDF files.
    ExportCADFormatsACIS_SAT
      Description: Creates DWG, DXF, DGN, OBJ, SAT, STL or STEP files.
    ExportCADFormatsDGN
      Description: Creates DWG, DXF, DGN, OBJ, SAT, STL or STEP files.
    ExportCADFormatsDXF
      Description: Creates DWG, DXF, DGN, OBJ, SAT, STL or STEP files.
    ExportCADFormatsDWG
      Description: Creates DWG, DXF, DGN, OBJ, SAT, STL or STEP files.
    ExportDWFOrDWFx
      Description: Creates DWF or DWFx files.
    ExportCADFormatsSTEP
      Description: Creates DWG, DXF, DGN, OBJ, SAT, STL or STEP files.
    SystemBrowser
      Description: Displays the System Browser. Displays a hierarchical list of all the components in each discipline in a project, either by system or by zone.
    ExportIFC
      Description: Creates IFC files.
    SpecifyCoordinatesAtPoint
      Description: Relocates a model and rotates the model to True North by specifying coordinates for North/South, East/West, and Elevation.
    RunInterferenceCheck
      Description: Locates invalid intersections between elements in a project.
    HideCategory
      Description: Hides all elements that belong to a selected category in the current view.
    FloorByFaceFloor
      Description: Converts a mass floor into a floor of the building model.
    SectionTags
      Description: Specifies the shape of heads and tails for section tags.
    ElevationTags
      Description: Defines properties for elevation tags.
    CalloutTags
      Description: Specifies the callout head for callout tags, and the radius of the callout bubble.
    RevisionSchedule
      Description: Adds a revision schedule to a custom title block.
    SheetIssuesOrRevisions
      Description: Specifies revision information for the project.
    ExportReportsRoomOrAreaReport
      Description: Saves a schedule or Room/Area report.
    ImportGBXML
      Description: Imports analysis data from a gbXML file.
    DrawOnWorkPlane
      Description: Draws lines on the active work plane.
    DrawOnFace
      Description: Draws lines on existing surfaces.
    GrayInactiveWorksets
      Description: Displays elements in inactive worksets as gray to visually distinguish them from elements in active worksets.
    ShowHistory
      Description: Displays a list of all the times a workshared file (the central model or a local copy of the central model) was saved and who saved it.
    Render
      Description: Creates a photorealistic image of a building model.
    ReloadLatest
      Description: Loads updates from the central model to your local copy of the project.
    RadialDimensionTypes
      Description: Defines attributes for radial dimensions.
    RoofByExtrusion
      Description: Creates a roof by extruding a profile that you sketch.
    RoofByFootprint
      Description: Creates a roof using the building footprint to define its boundaries.
    AlignmentStationSet
      Description: Add a series of alignment station annotations.
    AlignmentStation
      Description: Add an individual alignment station annotation.
    SpotCoordinate
      Description: Displays the North/South and East/West coordinates of points in a project.
    SpotElevation
      Description: Displays the elevation of a selected point.
    SplitElement
      Description: Cuts an element into separate individual elements.
    AngularDimensionTypes
      Description: Defines attributes for angular dimensions.
    LinearDimensionTypes
      Description: Defines attributes for linear (horizontal and vertical) dimensions.
    ViewList
      Description: Creates a schedule of the views in the project.
    ShowWarningsInViews
      Description: Select to show structural connection warning marks in your project views. Deselect to hide warning marks.
    StructuralConnection
      Description: Adds a structural connection to structural elements.
    ConnectionSettings
      Description: Opens the Structural Connections Settings dialog in which you can load and unload add-in connections into Revit. If no add-ins are present, no connections are available in the Connections tab.
    RepeatComponent
      Description: Repeats the selected applied component along a divide path or surface.
    LoadIntoProject
      Description: Loads the rebar shape into open projects or family files.
    LoadAsGroupIntoOpenProjects
      Description: Loads the current project as a group into another open project or family.
    Soffit
      Description: Creates a roof soffit in the building model.
    RoofByFace
      Description: Creates an element using a non-vertical face of a mass.

--------------------------------------------------------------------------------

[TYPE] PreviewControl
Full Name: Autodesk.Revit.UI.PreviewControl
Description: Presents a preview control to browse the Revit model.
Remarks: The dialog or form or window host this preview control must be modal. The view can be any graphical view but not a non-graphical view. And only one can be active. The view can be manipulated by embedded view cube and the visibility and graphical settings set on the view will be evident in the preview control.

  PROPERTIES:
    ScrollbarVisibility
      Description: The visibility of the preview view scrollbars.
    UIView
      Description: The UI view representing the preview view.
    ViewId
      Description: The view Id.

  METHODS:
    viewControl_UnLoaded(Object arg0, RoutedEventArgs arg1)
      Description: This is the unloaded event handler and raised when the control is removed from within an element tree of loaded elements (dispose the control explicitly by users).
    Dispose()
      Description: This method is called if the user explicitly disposes of the object (by calling the Dispose method in other managed languages, or the destructor in C++).
    PreviewControl(Document document, ElementId viewId)
      Description: Constructs a preview control.

--------------------------------------------------------------------------------

[TYPE] PreviewHwndHost
Full Name: Autodesk.Revit.UI.PreviewHwndHost
Description: Hosts a Win32 window as an element within Windows Presentation Foundation (WPF) content.

  PROPERTIES:
    ScrollbarVisibility
      Description: The visibility of the preview view scrollbars.

  METHODS:
    destroyHwndWindow()
      Description: Destroy the window and release the modal scope and update the active view to NULL.
    BuildWindowCore(HandleRef arg0)
      Description: Creates the Hwnd of given db view as the child of hwndParent.
    PreviewHwndHost(Document arg0, ElementId arg1)
      Description: Constructs the Preview host window to interop with win32 control.

--------------------------------------------------------------------------------

[TYPE] ProjectBrowserDataProvider
Full Name: Autodesk.Revit.UI.ProjectBrowserDataProvider
Description: A class provides ProjectBrowser data.

  METHODS:
    SetActiveTab(Document arg0, Int32 arg1)
      Description: set active Tab
    IsTabEnable()
      Description: Returns if project browser Tab is enabled
    IsAddinPBEnable()
      Description: Returns if web project browser is enabled
    CreateContextMenu(Document arg0, Boolean arg1)
      Description: create context menu
    EndLabelEdit(Document arg0, Int32 arg1, String arg2)
      Description: End tree item name editing
    Rename()
      Description: Rename tree item
    UpdateBrowserData(Document arg0)
    ShouldRefreshProjectBrowser()
      Description: Returns if web project browser should refresh
    IsBrowserDataClean(Document arg0)
      Description: Returns if project browser data clean
    OnDoubleClick(Document arg0, Int32 arg1)
      Description: Double-click a tree item
    DropTreeItem(Int32 arg0)
      Description: Drop tree item
    BeginDragTreeItem()
      Description: Drag tree item
    ExpandOrCollapse(Document arg0, IList<Int32> arg1, Boolean arg2)
      Description: Set the selected tree item as expanded
    ExpandInSearch(Document arg0, IList<Int32> arg1)
      Description: Set the expanded items in search mode
    SelectBrowserItems(IList<Int32> arg0)
      Description: Set the selected tree items in UI to internal
    GetAllExpandedItemsIndex(Document arg0)
      Description: Returns all project browser expanded items' index
    GetAllActiveItemsIndex(Document arg0)
      Description: Returns all project browser active items' index
    GetAllExpandedItemsIndexInSearch(Document arg0)
      Description: Returns all project browser expanded items' index in search mode
    GetAllSelectedItemsIndex(Document arg0)
      Description: Returns all project browser selected items' index
    GetAllBrowserItems(Document arg0)
      Description: Returns all project browser items

--------------------------------------------------------------------------------

[TYPE] ProjectBrowserItemInfo
Full Name: Autodesk.Revit.UI.ProjectBrowserItemInfo
Description: A class visit data of ProjectBrowser Item.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.

  METHODS:
    IsEdited(Document arg0)
    CanExpandByDoubleClick()
    GetTypeForImage(Document arg0)
    GetStateImgIndex(Document arg0)
    GetItemType()
    GetParentIndex()
    GetIndex()
    GetName()

--------------------------------------------------------------------------------

[TYPE] ProjectBrowserOptions
Full Name: Autodesk.Revit.UI.ProjectBrowserOptions
Description: Provides access to settings that control Revit's Project Browser appearance and functionality.
Remarks: These settings are stored in the Revit.ini file. All documents in Revit instances which use this Revit.ini will follow these settings.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.
    ShowViewPlacementOnSheetStatusIcons
      Description: Show the icons indicating view placement on sheet status.

  METHODS:
    GetProjectBrowserOptions()
      Description: Returns the current Revit instance's ProjectBrowserOptions.

--------------------------------------------------------------------------------

[TYPE] PromptForFamilyInstancePlacementOptions
Full Name: Autodesk.Revit.UI.PromptForFamilyInstancePlacementOptions
Description: This class contains options to control the behavior of interactive placement of family instances.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.
    FaceBasedPlacementType
      Description: The placement type to be used if prompting to place an instance of a face-based family. This option is ignored if placing a non-face-based family. If placing a face-based family, Default is an acceptable value, but will correspond to the first available selection in the user interface.
    SketchGalleryOptions
      Description: The sketch option provided when promt to place a family instance.
    PlaceAirTerminalOnDuct
      Description: If true, when placing an air terminal, the terminal will be placed directly on the duct without fittings. If fase, the terminal will be placed with generated fittings.

  METHODS:
    PromptForFamilyInstancePlacementOptions(PromptForFamilyInstancePlacementOptions other)
      Description: Creates a copy of an existing options object.
    PromptForFamilyInstancePlacementOptions()
      Description: Creates a new PromptForFamilyInstancePlacementOptions using default options.

--------------------------------------------------------------------------------

[TYPE] PulldownButton
Full Name: Autodesk.Revit.UI.PulldownButton
Description: The PulldownButton object represents a button with a drop-down list on RibbonPanel.
Remarks: Use of this class is not supported in Revit Macros.

  METHODS:
    AddSeparator()
      Description: Adds a separator to the drop-down list.
    AddPushButton(PushButtonData buttonData)
      Description: Adds a new pushbutton to the pulldown button and associates it with an ExternalCommand.
    GetItems()
      Description: Gets a copy of the collection of buttons assigned to the pulldown button.

--------------------------------------------------------------------------------

[TYPE] PulldownButtonData
Full Name: Autodesk.Revit.UI.PulldownButtonData
Description: This class contains information necessary to construct a pulldown button in the Ribbon.

  METHODS:
    PulldownButtonData(String name, String ?)
      Description: Constructs a new instance of PulldownButtonData.

--------------------------------------------------------------------------------

[TYPE] PushButton
Full Name: Autodesk.Revit.UI.PushButton
Description: The PushButton object represents an button on a RibbonPanel.
Remarks: Use of this class is not supported in Revit Macros.

  PROPERTIES:
    isInPulldown
      Description: Indicates whether the PushButton is in the drop-down list of a PulldownButton.
    AvailabilityClassName
      Description: The full class name for the class providing the entry point to decide availability of this push button.
    ClassName
      Description: The name of the class containing the implementation for the command.
    AssemblyName
      Description: The assembly path of the button.

--------------------------------------------------------------------------------

[TYPE] PushButtonData
Full Name: Autodesk.Revit.UI.PushButtonData
Description: This class contains information necessary to construct a push button in the Ribbon.

  PROPERTIES:
    AvailabilityClassName
      Description: The full class name for the class providing the entry point to decide availability of this push button.
    AssemblyName
      Description: The assembly path of the button.
    ClassName
      Description: The name of the class containing the implementation for the command.

  METHODS:
    PushButtonData(String name, String text, String assemblyName, String className)
      Description: Constructs a new instance of PushButtonData.

--------------------------------------------------------------------------------

[TYPE] RadioButtonGroup
Full Name: Autodesk.Revit.UI.RadioButtonGroup
Description: Represents a group of related buttons in the Ribbon.
Remarks: This class contains a collection of ToggleButtons. Only one of the ToggleButtons will appear active at a given time. When a different button is clicked in the UI the current ToggleButton will be changed, and the ToggleButton's external command will be invoked. Use of this class is not supported in Revit Macros.

  PROPERTIES:
    Current
      Description: Gets or sets the current checked ToggleButton of the RadioButtonGroup.

  METHODS:
    GetItems()
      Description: Gets the collection of ToggleButtons assigned to the RadioButtonGroup.
    AddItems(IList<ToggleButtonData> buttonData)
      Description: Adds new ToggleButtons to the RadioButtonGroup.
    AddItem(ToggleButtonData buttonData)
      Description: Adds a new ToggleButton to the RadioButtonGroup.

--------------------------------------------------------------------------------

[TYPE] RadioButtonGroupData
Full Name: Autodesk.Revit.UI.RadioButtonGroupData
Description: This class contains information necessary to construct a ribbon gallery in the Ribbon.

  METHODS:
    RadioButtonGroupData(String name)
      Description: Constructs a new instance of RadioButtonGroupData.

--------------------------------------------------------------------------------

[TYPE] RecentFileProvider
Full Name: Autodesk.Revit.UI.RecentFileProvider
Description: A class contains data of Most Recent File .

  METHODS:
    TogglePin(String name)
      Description: toggle the pin status of recent files, only call it for UDA home
    GetDefaultLocalSavingFolder()
      Description: Returns the default saving folder when open a central file.
    IsRecentFilePageDisabled()
      Description: Indicates if recent file is disabled.
    GetAllRecentAndSampleFiles(Boolean generateThumbnails, Boolean withPinStatus)
    GetAllSampleFiles()
      Description: Returns sample files of Revit
    GetAllRecentFiles(Boolean generateThumbnails)
      Description: Returns most recent files of Revit

--------------------------------------------------------------------------------

[ENUM] Result
Full Name: Autodesk.Revit.UI.Result
Description: Informs Autodesk Revit of the status of your application after execution.

  VALUES:
    Cancelled
      Description: Signifies that the external application is cancelled.
    Succeeded
      Description: The external application completed successfully. Autodesk Revit will keep this object during the entire Revit session.
    Failed
      Description: The external application was unable to complete its task.

--------------------------------------------------------------------------------

[TYPE] RevisionsOnSheetUIServiceData
Full Name: Autodesk.Revit.UI.RevisionsOnSheetUIServiceData
Description: UI data wrapper for RevisionsOnSheetUIService.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.
    Document
      Description: return the document
    IsReset
      Description: flag to indicate the value has been reset
    ParamId
      Description: the parameter id

  METHODS:
    GetRevitElementIds()
      Description: return the list of revit Element Ids
    GetParentHwnd()
      Description: return the parent handle

--------------------------------------------------------------------------------

[TYPE] RevitCommandId
Full Name: Autodesk.Revit.UI.RevitCommandId
Description: Represents a command id in Autodesk Revit.
Remarks: Each Revit command is assigned a command id and non-localized name. This class allows you to look up a command by its name, and represents any Revit command in the use of an AddInCommandBinding.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.
    HasBinding
      Description: Indicates whether a replacement of either the Execute or CanExecute events (or both) have been applied to this command.
    CanHaveBinding
      Description: Indicates whether the command can be assigned a binding to an external add-in.
    Id
      Description: The command id.
    Name
      Description: The command name.

  METHODS:
    GetInternalCommandName()
    LookupCommandId(String name)
      Description: Looks up and retrieves the Revit command id with the given id string.
    LookupPostableCommandId(PostableCommand postableCommand)
      Description: Looks up and retrieves the Revit command id with the given id string.
    RevitCommandId(String arg0, UInt32 arg1)

--------------------------------------------------------------------------------

[TYPE] RevitFileInfo
Full Name: Autodesk.Revit.UI.RevitFileInfo
Description: A class contains data of Revit File.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.
    IsPinned
      Description: If it is pinned.
    IsCloud
      Description: If it is a cloud file.
    IsWorkshared
      Description: If it is a workshared file.
    Size
      Description: The size of the recent file.
    ModelType
      Description: The model type of the recent file.
    LastModifiedTime
      Description: The last modified time of the recent file.
    ThumbnailPath
      Description: The path of the thumbnail file.
    ExtensionType
      Description: The extension type of the recent file. such as .rfa /.rvt
    LocalPath
      Description: The path of the cached file. If a cloud file, the path looks like "%USERPROFILE%\AppData\Local \Autodesk\Revit\{Revit Version}\CollaborationCache\YZVYJQWWXXXX {GUID}\{GUID}.rvt" if a local file, localPath and path are the same.
    Path
      Description: The path of the recent file. If a cloud file, the path looks like "cld://region/{GUID}Shanghai%20Design%20Center/{GUID}4walls.rvt" If a local file, the path looks like "c:\4wall.rvt".
    Name
      Description: The name of the recent file. If a cloud file, it looks like "Autodesk Docs://Shanghai Design Center/4walls.rvt" If a local file, path, localPath and name are all the same.
    DisplayName
      Description: The display Name of the recent file. such as 4walls (no extention)

  METHODS:
    SetLocalPath(String arg0)

--------------------------------------------------------------------------------

[TYPE] RevitLinkUIUtils
Full Name: Autodesk.Revit.UI.RevitLinkUIUtils
Description: A class containing functions for displaying user interface related to Revit links.

  METHODS:
    ReportLinkLoadResults(Document doc, IDictionary<String,LinkLoadResult> loadResults)
      Description: This function reports any errors which were encountered when loading the Revit links represented by the given LinkLoadResult map.

--------------------------------------------------------------------------------

[TYPE] RibbonButton
Full Name: Autodesk.Revit.UI.RibbonButton
Description: This class is the base class of PushButton and PulldownButton.

  PROPERTIES:
    IsEnabledByContext
      Description: Indicates if this button can be executed. True if the pushbutton is permitted to be executed based on the current Revit context (active document, active view and active tool). False if the pushbutton is disabled because of the active context.
    Image
      Description: The image of the button.
    LargeImage
      Description: The large image shown on the button.

--------------------------------------------------------------------------------

[TYPE] RibbonButtonOptions
Full Name: Autodesk.Revit.UI.RibbonButtonOptions
Description: A utility class containing the Revit.ini options settings related to ribbon buttons

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.

--------------------------------------------------------------------------------
