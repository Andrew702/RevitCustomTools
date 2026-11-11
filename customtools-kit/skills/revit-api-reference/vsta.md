# Autodesk.Revit.VSTA

NAMESPACE: Autodesk.Revit.VSTA
--------------------------------------------------------------------------------

[TYPE] ApplicationEntryPoint
Full Name: Autodesk.Revit.VSTA.ApplicationEntryPoint

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.
    IsViewerModeActive
      Description: Determines if Revit session is in Viewer mode.
    Application
      Description: Returns the database level Application represented by this UI level Application.
    MainWindowHandle
      Description: Get the handle of the Revit main window.
    ProductIsRS
      Description: Identifies if the current Revit product has an RS designation. Most add-ins will not need to use this information.
    ActiveAddInId
      Description: Get current active external application or external command id.
    LoadedApplications
      Description: Returns an array of successfully loaded external applications.
    DrawingAreaExtents
      Description: Get the rectangle that represents the screen pixel coordinates of drawing area.
    MainWindowExtents
      Description: Get the rectangle that represents the screen pixel coordinates of the Revit main window.
    ActiveUIDocument
      Description: Provides access to an object that represents the currently active project.

  METHODS:
    UpdateWorksharingActivityIndicator(Boolean centralIsBusy, IList<String> syncingUsernames)
      Description: Updates model status on the Worksharing activity indicator.
    UpdateWorksharingActivityIndicator(Boolean centralIsBusy)
      Description: Updates model status on the Worksharing activity indicator.
    OpenAndActivateDocumentOperationInternal(ModelPath arg0, IOpenFromCloudCallback arg1)
      Description: Opens and activates a Revit document.
    OpenAndActivateDocument(ModelPath modelPath, OpenOptions openOptions, Boolean detachAndPrompt, IOpenFromCloudCallback openFromCloudCallback)
      Description: Opens and activates a Revit document, include both local document or cloud document.
    OpenAndActivateDocument(ModelPath modelPath, OpenOptions openOptions, Boolean detachAndPrompt)
      Description: Opens and activates a Revit document, include both local document or cloud document.
    OpenAndActivateDocument(String fileName)
      Description: Opens and activates a Revit document.
    OpenRecentFileOnRevitHome(ModelPath arg0)
      Description: Open a recent model on revit home.
    RegisterContextMenu(String fullClassName, IContextMenuCreator creator)
      Description: Adds a new context menu creator.
    RegisterDockablePane(DockablePaneId id, String title, IDockablePaneProvider provider)
      Description: Adds a new dockable pane to the Revit user interface.
    GetDockablePane(DockablePaneId id)
      Description: Gets a DockablePane object by its ID.
    LoadPackageContents(String packageContentsPath)
      Description: Loads add-ins from the given packageContents.xml file.
    LoadAddIn(String fileName)
      Description: Loads add-ins from the given manifest file.
    RemoveAddInCommandBinding(RevitCommandId revitCommandId)
      Description: Removes an AddInCommandBinding.
    CreateAddInCommandBinding(RevitCommandId revitCommandId)
      Description: Creates a new AddInCommandBinding.
    GetRibbonPanels(String tabName)
      Description: Get all the custom Panels on a designated Revit tab.
    GetRibbonPanels(Tab tab)
      Description: Get all the custom Panels on a designated standard Revit tab.
    GetRibbonPanels()
      Description: Get all the custom Panels on Add-Ins tab of Revit.
    CreateRibbonPanel(Tab tab, String panelName)
      Description: Create a new RibbonPanel on the designated standard Revit tab.
    CreateRibbonPanel(String panelName)
      Description: Create a new RibbonPanel on the Add-Ins tab.
    CreateRibbonPanel(String tabName, String panelName)
      Description: Create a new RibbonPanel on the specified tab.
    CreateRibbonTab(String tabName)
      Description: Creates a new tab on the Revit user interface.
    PostCommand(RevitCommandId commandId)
      Description: Posts the command to the Revit message queue to be invoked when control returns from the current API context.
    CanPostCommand(RevitCommandId commandId)
      Description: Identifies if the given command can be posted, using PostCommand(RevitCommandId).
    DoDragDrop(Object dropData, IDropHandler handler)
      Description: Initiates a drag and drop operation with a custom drop implementation.
    DoDragDrop(ICollection<String> dropData)
      Description: Initiates a drag and drop operation of a collection of file names on the Revit user interface.
    ApplicationEntryPoint(Application arg0)
      Description: Use a database level Application to construct a UI-level Application.
    ApplicationEntryPoint(ControlledApplication arg0)
      Description: Use a database level Application to construct a UI-level Application.
    ApplicationEntryPoint(ControlledApplication arg0)
      Description: Use a database level Application to construct a UI-level Application.

  EVENTS:
    MacroUpdated
      Description: MacroUpdated.
    ProjectVisibilityOptionsChanged
      Description: Subscribe to the ProjectVisibilityOptionsChanged event to be notified after the project visibility options were changed.
    RecentPinStatusChanged
      Description: Subscribe to the RecentPinStatusChanged event to be notified after the pin status changed.
    UserInterfaceOptionsChanged
      Description: Subscribe to the UserInterfaceOptionsChanged event to be notified after the user interface options were changed.
    ThemeChanged
      Description: Subscribe to the ThemeChanged event to be notified after the theme was changed.
    SelectionChanged
      Description: Subscribe to the SelectionChanged event to be notified after the selection was changed.
    TransferredProjectStandards
      Description: Subscribe to the TransferredProjectStandards event to be notified after the scope of a Transfer Project Standards operation has been finalized.
    TransferringProjectStandards
      Description: Subscribe to the TransferringProjectStandards event to be notified before the scope of an impending Transfer Project Standards operation has been finalized in the Transfer Project Standards dialog.
    ExternalDataManagerChanged
      Description: Subscribe to ExternalDataManager changed event to be notified.
    FabricationPartBrowserChanged
      Description: Subscribe to MEP Fabrication part browser changed event to be notified when MEP Fabrication part browser is updated.
    DockableFrameFocusChanged
      Description: Subscribe to this event to be notified when a Revit GenericDockableFrame has gained focus or lost focus in the Revit user interface. This event is called only for API-created GenericDockableFrames.
    DockableFrameVisibilityChanged
      Description: Subscribe to this event to be notified when a Revit GenericDockableFrame has been shown or hidden in the Revit user interface. This event is called only for API-created GenericDockableFrames.
    DisplayingOptionsDialog
      Description: Subscribe to the options dialog displaying event to be notified when Revit options dialog is displaying.
    ApplicationClosing
      Description: Subscribe to the ApplicationClosing event to be notified when the Revit application is just about to be closed.
    Idling
      Description: Subscribe to the Idling event to be notified when Revit is not in an active tool or transaction.
    FormulaEditing
      Description: Subscribe to the FormulaEditing event to be notified when the edit formula button has been clicked.
    DialogBoxShowing
      Description: Subscribe to the DialogBoxShowing event to be notified when Revit is just about to show a dialog box or a message box.
    ViewActivated
      Description: Subscribe to the ViewActivated event to be notified immediately after Revit has finished activating a view of a document.
    ViewActivating
      Description: Subscribe to the ViewActivating event to be notified when Revit is just about to activate a view of a document.

--------------------------------------------------------------------------------

[TYPE] DocumentEntryPoint
Full Name: Autodesk.Revit.VSTA.DocumentEntryPoint

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.
    ActiveGraphicalView
      Description: The currently active graphical view of the currently active document.
    Application
      Description: Retrieves an object that represents the current Application.
    Document
      Description: Returns the database level document represented by this UI-level document.
    ActiveView
      Description: The currently active view of the currently active document.
    Selection
      Description: Retrieve the currently selected Elements in Autodesk Revit.

  METHODS:
    UpdateAllOpenViews()
      Description: Update all open views in this document after elements have been changed, deleted, selected or de-selected. Graphics in the views are fully redrawn regardless of which elements have changed.
    GetPlacementTypes(FamilySymbol familySymbol, View pDBView)
      Description: Get a collection of valid placement types for input family symbol.
    SaveAs(UISaveAsOptions options)
      Description: Saves the document to a file name obtained from the Revit user optionally prompting the user to overwrite file if it exists.
    SaveAs()
      Description: Saves the document to a file name obtained from the Revit user without prompting the user to overwrite file if it exists.
    CanPlaceElementType(ElementType elementType)
      Description: Verifies that the user can be prompted to place the input element type interactively.
    PromptToMatchElementType(ElementType elementType)
      Description: Prompts the user to select elements to change them to the input type.
    PromptToPlaceElementTypeOnLegendView(ElementType elementType)
      Description: Prompts the user to place an element type onto a legend view.
    PostRequestForElementTypePlacement(ElementType elementType)
      Description: Places a request on Revit's command queue for the user to place instances of the specified ElementType. This does not execute immediately, but instead when control returns to Revit from the current API context.
    PromptToPlaceViewOnSheet(View view, Boolean allowReplaceExistingSheetViewport)
      Description: Prompts the user to place a specified view onto a sheet.
    GetSketchGalleryOptions(FamilySymbol familySymbol)
      Description: Gets the valid sketch gallery options of a family symbol.
    GetOpenUIViews()
      Description: Get a list of all open view windows in the Revit user interface.
    PromptForFamilyInstancePlacement(FamilySymbol familySymbol, PromptForFamilyInstancePlacementOptions options)
      Description: Prompts the user to place instances of the specified FamilySymbol.
    PromptForFamilyInstancePlacement(FamilySymbol familySymbol)
      Description: Prompts the user to place instances of the specified FamilySymbol.
    RequestViewChange(View view)
      Description: Requests an asynchronous change of the active view in the currently active document.
    RefreshActiveView()
      Description: Refresh the display of the active view in the active document.
    ShowElements(ICollection<ElementId> elementIds)
      Description: Shows the elements by zoom to fit.
    ShowElements(ElementSet elements)
      Description: Shows the elements by zoom to fit.
    ShowElements(Element element)
      Description: Shows the element by zoom to fit.
    ShowElements(ElementId elementId)
      Description: Shows the element by zoom to fit.
    SaveAndClose()
      Description: Close the document, prompting the user for saving it when necessary.
    GetRevitUIFamilyLoadOptions()
      Description: Return the option object that allows you to use Revit's dialog boxes to let the user respond to questions that arise during loading of families.
    DocumentEntryPoint(Document document)
      Description: Use a database level Document to construct a UI-level Document.

--------------------------------------------------------------------------------
