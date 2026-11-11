# Autodesk.Revit.UI [R-V]

NAMESPACE: Autodesk.Revit.UI
--------------------------------------------------------------------------------

[TYPE] RibbonItem
Full Name: Autodesk.Revit.UI.RibbonItem
Description: The RibbonItem object represents an item on RibbonPanel, can be a push-button or a pull-down which should contain the information for creating one RibbonItem.
Remarks: This class is not supported in Revit Macros.

  PROPERTIES:
    ItemType
      Description: Gets the item type.
    Visible
      Description: Gets or sets a value indicating whether the item is visible.
    Enabled
      Description: Gets or sets a value indicating whether the item is enabled.
    ToolTipImage
      Description: The image to show as a part of the button extended tooltip
    LongDescription
      Description: Long description of the command tooltip
    ToolTip
      Description: The description that appears as a ToolTip for the item.
    ItemText
      Description: Gets or sets the text displayed on the item.
    Name
      Description: The name of the item.

  METHODS:
    SetContextualHelp(ContextualHelp contextualHelp)
      Description: Sets the contextual help bound with this button.
    GetContextualHelp()
      Description: Gets the contextual help bound with this control.
    Equals(Object obj)
      Description: Determines whether the specified Object is equal to the current Object.

--------------------------------------------------------------------------------

[TYPE] RibbonItemData
Full Name: Autodesk.Revit.UI.RibbonItemData
Description: Base class used to contain information necessary to construct a RibbonItem in the Ribbon.

  PROPERTIES:
    ToolTipImage
      Description: The image to show as a part of the button extended tooltip
    LongDescription
      Description: Long description of the command tooltip

  METHODS:
    SetContextualHelp(ContextualHelp contextualHelp)
      Description: Sets the contextual help bound with this button data.
    GetContextualHelp()
      Description: Gets the contextual help bound with this control.

--------------------------------------------------------------------------------

[ENUM] RibbonItemType
Full Name: Autodesk.Revit.UI.RibbonItemType
Description: An enumerated type listing all the toolbar item styles.

  VALUES:
    TextBox
      Description: A text-based control that allows the user to enter text.
    ComboBox
      Description: A selection control with a drop-down list that can be shown or hidden by clicking the arrow on the control.
    ComboBoxMember
      Description: An item in the drop-down list of a ComboBox.
    RadioButtonGroup
      Description: An item that contains a collection of RibbonToggleButton items.
    ToggleButton
      Description: A standard button that can be added to RadioButtonGroup.
    SplitButton
      Description: A split button with a default button and a pull-down menu list.
    PulldownButton
      Description: A button with a pull-down menu list.
    PushButton
      Description: A standard button with text and image.

--------------------------------------------------------------------------------

[TYPE] RibbonPanel
Full Name: Autodesk.Revit.UI.RibbonPanel
Description: Represents a panel added by an External Application or External Command into the Add-Ins tab.
Remarks: The Panel class provides read and write access to the RibbonItems contained in the panel. Use of this class is not supported in Revit Macros.

  PROPERTIES:
    Enabled
      Description: Gets or sets a value indicating whether the RibbonPanel can respond to user interaction.
    Visible
      Description: Gets or sets a value indicating whether the RibbonPanel is displayed.
    Title
      Description: Gets or sets the text of the RibbonPanel.
    Name
      Description: Gets or sets the name of the RibbonPanel.

  METHODS:
    Equals(Object obj)
      Description: Determines whether the specified Object is equal to the current Object.
    AddSlideOut()
      Description: Adds a slideout to the current panel.
    AddStackedItems(RibbonItemData item1, RibbonItemData item2, RibbonItemData item3)
      Description: Adds three stacked items to the panel.
    AddStackedItems(RibbonItemData item1, RibbonItemData item2)
      Description: Adds two stacked items to the panel.
    AddItem(RibbonItemData itemData)
      Description: Adds a Ribbon item to the panel.
    AddSeparator()
      Description: Adds a new Separator to the panel.
    GetItems()
      Description: Gets a copy of the collection of RibbonItems assigned to the RibbonPanel.

--------------------------------------------------------------------------------

[ENUM] ScrollbarVisibility
Full Name: Autodesk.Revit.UI.ScrollbarVisibility
Description: Lists all the visibility types of the scrollbar in the preview view.

  VALUES:
    Both
      Description: The both scrollbars are visible.
    Vertical
      Description: The vertical scrollbar is visible.
    Horizontal
      Description: The horizontal scrollbar is visible.
    None
      Description: No scrollbars are visible.

--------------------------------------------------------------------------------

[TYPE] SelectionUIOptions
Full Name: Autodesk.Revit.UI.SelectionUIOptions
Description: Provides access to user settings related to how selection will behave in Revit's UI.
Remarks: The settings in this class define how selection will behave when the user is selecting one or more elements in a graphical view. These settings do not affect programmatic selection behavior. Some UI commands may override the user's settings while the command is active. These settings are per user and will affect the selection behavior in all projects and families. The settings are not stored in the project.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.
    ActivateControlsAndDimensionsOnMultiSelect
      Description: Indicates whether controls and temporary dimensions are activated on selection of multiple elements.
    SelectPinned
      Description: Indicates whether pinned elements can be selected.
    DragOnSelection
      Description: Indicates whether elements can be dragged immediately when they are selected.
    SelectUnderlay
      Description: Indicates whether elements that are displayed as underlay can be selected.
    SelectLinks
      Description: Indicates whether Revit and CAD link instances can be selected.
    SelectFaces
      Description: Indicates whether elements can be selected by clicking on the interior of a face.

  METHODS:
    ElementSelectsAsPinned(Document document, Element element)
      Description: Checks whether the specified element will be treated as pinned for the purposes of selection.
    GetSelectionUIOptions()
      Description: Returns the current user's SelectionOptions.

--------------------------------------------------------------------------------

[TYPE] SeparatorItem
Full Name: Autodesk.Revit.UI.SeparatorItem
Description: A class representing a context menu separator.
Remarks: A separator can be added between menu items when needed.

  METHODS:
    SeparatorItem()
      Description: Default constructor.

--------------------------------------------------------------------------------

[TYPE] SiteLinkerUIData
Full Name: Autodesk.Revit.UI.SiteLinkerUIData
Description: The data associated with the site insert service.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.
    LevelId
      Description: TopographyLink member element level id.
    ElemTypeId
      Description: TopographyLink member element type id.
    FilePath
      Description: The path of file to link.

--------------------------------------------------------------------------------

[ENUM] SketchGalleryOptions
Full Name: Autodesk.Revit.UI.SketchGalleryOptions
Description: Enumerates all the sketch options.

  VALUES:
    SGO_SketchLanding
      Description: Sketch a landing.
    SGO_SketchRun
      Description: Sketch a run.
    SGO_LandingWithTwoRuns
      Description: Pick two runs to create a landing.
    SGO_WinderUShape
      Description: Sketch a U-Shape winder.
    SGO_SupportPickLine
      Description: Pick a line to create a support.
    SGO_WinderPattern
      Description: Pick winder pattern.
    SGO_WinderLShape
      Description: Sketch a L-Shape winder.
    SGO_LandingSquare
      Description: Sketch a landing square.
    SGO_RunArcCenterEnds
      Description: Sketch a Center-Ends spiral for a run of stairs.
    SGO_RunArcFullStep
      Description: Sketch a Full-Step spiral for a run of stairs.
    SGO_RunLine
      Description: Sketch a line for a run of stairs.
    SGO_PointElement
      Description: Pick point element.
    SGO_PickPoints
      Description: Pick points.
    SGO_Point
      Description: Pick a point.
    SGO_PickRoofs
      Description: Pick roofs.
    SGO_PickSupports
      Description: Pick supports.
    SGO_PickWalls
      Description: Pick walls.
    SGO_PickFaces
      Description: Pick faces.
    SGO_PickLines
      Description: Pick lines.
    SGO_PartialEllipse
      Description: Sketch a partial ellipse.
    SGO_FullEllipse
      Description: Sketch a full ellipse.
    SGO_SplineByPoints
      Description: Sketch a spline by points.
    SGO_Spline
      Description: Sketch a spline.
    SGO_ArcFillet
      Description: Sketch a fillet arc.
    SGO_ArcTanEnd
      Description: Sketch a Tangent-End arc.
    SGO_ArcCenterEnds
      Description: Sketch a Center-Ends arc.
    SGO_Arc3Point
      Description: Sketch a Start-End-Radius arc.
    SGO_Circle
      Description: Sketch a circle.
    SGO_CircumscribedPolygon
      Description: Sketch a circumscribed polygon.
    SGO_InscribedPolygon
      Description: Sketch an inscribed polygon.
    SGO_Rect
      Description: Sketch a rectangle.
    SGO_Line
      Description: Sketch a line.
    SGO_Default
      Description: The default option which means the real option is decided by Revit internally.

--------------------------------------------------------------------------------

[ENUM] SnappingServers
Full Name: Autodesk.Revit.UI.SnappingServers
Description: Snapping Servers for elements like Point Clouds or Coordination Models.

  VALUES:
    CoordinationModel
      Description: Snapping to Coordination Models elements is enabled.
    PointCloud
      Description: Snapping to Point Cloud elements is enabled.
    None
      Description: No element snaps enabled.

--------------------------------------------------------------------------------

[TYPE] SnappingServiceData
Full Name: Autodesk.Revit.UI.SnappingServiceData
Description: This is a container for data and some functions which is passed from Revit to an instance of ISnappingServer.
Remarks: The snapping server reads the data and uses the functions to assist in finding snaps, then sends the snaps back to SnappingServiceData using AddLineSnaps() and AddPointSnaps(), which gives them back to Revit.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.
    InPoint
      Description: Gets the point to snap near.
    DBView
      Description: Gets the View in which snapping is being done.
    SnappingServers
      Description: Gets the snapping servers that are enabled.

  METHODS:
    GetWorkPlane()
      Description: Returns a copy of the current sketch plane
    GetInPoint()
      Description: Gets the point to snap near.
    GetLocalToPage(XYZ Inpoint)
      Description: Transforms local coordinates of a point to page coordinates.
    AddPointSnaps(IList<XYZ> pointSnaps, ElementId elemId)
      Description: Takes point snaps from the instance of ISnappingServer and passes them to Revit.
    AddBoundedLineSnaps(IList<XYZ> lineSnaps, Boolean projectToWorkPlane, ElementId elemId)
      Description: Takes line snaps from the instance of ISnappingServer and passes them to Revit.
    AddLineSnaps(IList<XYZ> lineSnaps, Boolean projectToWorkPlane, ElementId elemId)
      Description: Takes line snaps from the instance of ISnappingServer and passes them to Revit.
    GetViewRectangle()
      Description: Returns the view rectangle in local coordinates.
    GetPointSnappingRadius()
      Description: The size of the sampling region for the nearest best point detection.
    GetViewDirection()
      Description: A unit vector from the eye to the point around which to detect features.
    GetScreenMMToModelMM()
      Description: Returns the conversion factor between mm on the screen and mm in the model.
    GetScreenMMToModelUnits()
      Description: Returns the conversion factor between mm on the screen and model units.

--------------------------------------------------------------------------------

[TYPE] SplitButton
Full Name: Autodesk.Revit.UI.SplitButton
Description: The SplitButton object represents a button with a clickable button appearing above a pulldown.
Remarks: Use of this class is not supported in Revit Macros.

  PROPERTIES:
    CurrentButton
      Description: Gets or sets the current PushButton of the SplitButton.
    IsSynchronizedWithCurrentItem
      Description: Indicates whether the top PushButton on the SplitButton changes based on the CurrentButton property.

--------------------------------------------------------------------------------

[TYPE] SplitButtonData
Full Name: Autodesk.Revit.UI.SplitButtonData
Description: This class contains information necessary to construct a split button in the Ribbon.

  METHODS:
    SplitButtonData(String name, String ?)
      Description: Constructs a new instance of SplitButtonData.

--------------------------------------------------------------------------------

[TYPE] SubMenuItem
Full Name: Autodesk.Revit.UI.SubMenuItem
Description: A class representing a menu flyout.
Remarks: To add a child menu, create a new ContextMenu object and add MenuItem on it, pass the child ContextMenu object to SubMenuItem constructor and create SubMenuItem object, use AddItem() method to add the SubMenuItem object to parent ContextMenu.

  METHODS:
    SubMenuItem(String name, ContextMenu subMenu)
      Description: Initialize the item data.

--------------------------------------------------------------------------------

[ENUM] Tab
Full Name: Autodesk.Revit.UI.Tab
Description: An enumerated type listing static tabs which support addition of panels via the API.

  VALUES:
    Analyze
      Description: The Analyze tab.
    AddIns
      Description: The Add-Ins tab.

--------------------------------------------------------------------------------

[TYPE] TabbedDialogAction
Full Name: Autodesk.Revit.UI.TabbedDialogAction
Description: Delegate for tabbed dialog actions, such as OnOK, OnCancel and RestoreDefaults.

--------------------------------------------------------------------------------

[TYPE] TabbedDialogExtension
Full Name: Autodesk.Revit.UI.TabbedDialogExtension
Description: Contains the information required to create and implement the behavior for the new tab inside the Revit options dialog.
Remarks: Each page has an associated user interface control and the handlers of buttons Cancel, Restore Defaults and help can optionally be set. The size of the control is limited to 305 (height) x 288 (width) in physical pixels.

  PROPERTIES:
    OnRestoreDefaultsAction
      Description: The restore defaults handler.
    OnCancelAction
      Description: The cancel handler.
    OnOKAction
      Description: The ok handler.
    Control
      Description: The control.

  METHODS:
    SetContextualHelp(ContextualHelp contextualHelp)
      Description: Sets the contextual help.
    GetContextualHelp()
      Description: Gets the contextual help.
    TabbedDialogExtension(UserControl userControl, TabbedDialogAction onOK)
      Description: Constructs a extension instance with a control and ok action handler.

--------------------------------------------------------------------------------

[TYPE] TableViewUIUtils
Full Name: Autodesk.Revit.UI.TableViewUIUtils
Description: This utility class contains members that involve the Revit UI and operate on schedule views or MEP electrical panel schedules.

  METHODS:
    TestCellAndPromptToEditTypeParameter(TableView tableView, SectionType sectionType, Int32 row, Int32 column)
      Description: Prompts the end-user to control whether a type parameter contained in the specified table cell should be allowed edited.

--------------------------------------------------------------------------------

[TYPE] TaskDialog
Full Name: Autodesk.Revit.UI.TaskDialog
Description: A task dialog is a dialog box that can be used to display information and receive simple input from the user. It has a common set of controls that are arranged in a standard order to assure consistent look and feel.
Remarks: There are two ways to create and show a task dialog to the user. The first option is to construct the TaskDialog, set its properties individually, and use the instance method Show() to show it to the user. The second is to use one of the static Show() methods to construct and show the dialog in one step. When you use the static methods only a subset of the options can be specified. Please follow Revit standards to create task dialogs. The standards are listed in the remarks of each property or method.

  PROPERTIES:
    EnableMarqueeProgressBar
      Description: Enables a marquee style progress bar to be displayed in the TaskDialog.
    TitleAutoPrefix
      Description: Whether the TaskDialog's title will automatically have the add-in name added as a prefix.
    CommonButtons
      Description: The push buttons displayed in the task dialog.
    MainIcon
      Description: The icon shown in the task dialog.
    DefaultButton
      Description: The default button for the dialog.
    AllowCancellation
      Description: Whether the task dialog can be cancelled if no cancel button is specified.
    FooterText
      Description: FooterText is used in the footer area of the task dialog.
    ExtraCheckBoxText
      Description: ExtraCheckBoxText is used to label the extra checkbox.
    VerificationText
      Description: VerificationText is used to label the verification checkbox.
    ExpandedContent
      Description: ExpandedContent is hidden by default and will display at the bottom of the task dialog when the "Show details" button is pressed.
    MainContent
      Description: MainContent is the smaller text that appears just below the main instructions.
    Id
      Description: The Id of the task dialog.
    MainInstruction
      Description: The large primary text that appears at the top of a task dialog.
    Title
      Description: Title of the task dialog.

  METHODS:
    EnableDoNotShowAgain(String dialogId, Boolean enableDoNotShow, String doNotShowText)
      Description: Enables the "Do not show again" for a task dialog.
    WasExtraCheckBoxChecked()
      Description: Gets the status of the extra checkbox.
    Show(String title, String mainInstruction, TaskDialogCommonButtons buttons, TaskDialogResult defaultButton)
      Description: Shows a task dialog with title, main instruction, common buttons and default buttons.
    Show(String title, String mainInstruction, TaskDialogCommonButtons buttons)
      Description: Shows a task dialog with title, main instruction and common buttons.
    Show(String title, String mainInstruction)
      Description: Shows a task dialog with title, main instruction and a Close button.
    WasVerificationChecked()
      Description: Gets the status of the verification checkbox.
    Show()
      Description: Shows the task dialog.
    AddCommandLink(TaskDialogCommandLinkId id, String mainContent)
      Description: Adds a CommandLink associated to the given id, displaying the indicating main content.
    AddCommandLink(TaskDialogCommandLinkId id, String mainContent, String supportingContent)
      Description: Adds a CommandLink associated to the given id, displaying the indicating main and supporting content.
    TaskDialog(String arg0)
      Description: Creates a task dialog with title.

--------------------------------------------------------------------------------

[ENUM] TaskDialogCommandLinkId
Full Name: Autodesk.Revit.UI.TaskDialogCommandLinkId
Description: Enum to specify the Id of CommandLink.

  VALUES:
    CommandLink4
      Description: CommandLink4.
    CommandLink3
      Description: CommandLink3.
    CommandLink2
      Description: CommandLink2.
    CommandLink1
      Description: CommandLink1.

--------------------------------------------------------------------------------

[ENUM] TaskDialogCommonButtons
Full Name: Autodesk.Revit.UI.TaskDialogCommonButtons
Description: A enumerated type containing the standard buttons available for Task Dialogs.

  VALUES:
    Close
      Description: Close button.
    Retry
      Description: Retry button.
    Cancel
      Description: Cancel button.
    No
      Description: No button.
    Yes
      Description: Yes button.
    Ok
      Description: OK button.
    None
      Description: No common button.

--------------------------------------------------------------------------------

[ENUM] TaskDialogIcon
Full Name: Autodesk.Revit.UI.TaskDialogIcon
Description: Standard icons to be used in the task dialog.

  VALUES:
    TaskDialogIconShield
      Description: Shield icon.
    TaskDialogIconInformation
      Description: Information icon.
    TaskDialogIconError
      Description: Error icon.
    TaskDialogIconWarning
      Description: Warning icon.
    TaskDialogIconNone
      Description: No icon.

--------------------------------------------------------------------------------

[ENUM] TaskDialogResult
Full Name: Autodesk.Revit.UI.TaskDialogResult
Description: Enum to specify the task dialog result.

  VALUES:
    CommandLink4
      Description: The return value for CommandLink whose Id is TaskDialogCommmandLinkId.CommandLink4.
    CommandLink3
      Description: The return value for CommandLink whose Id is TaskDialogCommmandLinkId.CommandLink3.
    CommandLink2
      Description: The return value for CommandLink whose Id is TaskDialogCommmandLinkId.CommandLink2.
    CommandLink1
      Description: The return value for CommandLink whose Id is TaskDialogCommmandLinkId.CommandLink1.
    Close
      Description: The return value for TaskDialogCommonButtons.Close.
    No
      Description: The return value for TaskDialogCommonButtons.No.
    Yes
      Description: The return value for TaskDialogCommonButtons.Yes.
    Retry
      Description: The return value for TaskDialogCommonButtons.Retry.
    Cancel
      Description: The return value for TaskDialogCommonButtons.Cancel or the task dialog is cancelled by ESC, Alt+F4 or the X close button.
    Ok
      Description: The return value for TaskDialogCommonButtons.Ok.
    None
      Description: Nothing is returned from the task dialog.

--------------------------------------------------------------------------------

[TYPE] TemporaryGraphicsCommandData
Full Name: Autodesk.Revit.UI.TemporaryGraphicsCommandData
Description: The context data that can be provided to OnClick(TemporaryGraphicsCommandData).

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.
    Index
      Description: The unique index of the temporary graphics object managed by TemporaryGraphicsManager.
    Document
      Description: The document.

  METHODS:
    TemporaryGraphicsCommandData()

--------------------------------------------------------------------------------

[TYPE] TextBox
Full Name: Autodesk.Revit.UI.TextBox
Description: The TextBox object represents text-based control that allows the user to enter text.
Remarks: The ItemText property inherited from RibbonItem has no effect. The text entered in the TextBox is edited by the UI user is accepted only if the user presses the Enter key or click the image button when ShowImageAsButton is true. If the user clicks off of this component without pressing Enter or click the image button; then the text will be reverted to the previous value. Use of this class is not supported in Revit Macros.

  PROPERTIES:
    Width
      Description: Gets or sets the width of the TextBox.
    ShowImageAsButton
      Description: Gets or sets a value that indicates if the Image set in the text box should be displayed as a clickable button.
    Image
      Description: The image of the TextBox.
    Value
      Description: The object that supplies the text value.
    SelectTextOnFocus
      Description: A value that indicates if the text is selected when the text box gains focus.
    PromptText
      Description: The prompt text for the text box.

  EVENTS:
    EnterPressed
      Description: Subscribe to this event to be notified when the Enter button is pressed in the text box.

--------------------------------------------------------------------------------

[TYPE] TextBoxData
Full Name: Autodesk.Revit.UI.TextBoxData
Description: This class contains information necessary to construct a text box in the Ribbon.

  PROPERTIES:
    Image
      Description: The image of the TextBox.

  METHODS:
    TextBoxData(String name)
      Description: Constructs a new instance of TextBoxData.

--------------------------------------------------------------------------------

[TYPE] TextEditorOptions
Full Name: Autodesk.Revit.UI.TextEditorOptions
Description: Provides access to settings that control Revit's Text Editor appearance and functionality.
Remarks: These settings are stored in the Revit.ini file. All documents in Revit instances which use this Revit.ini will follow these settings.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.
    ShowOpaqueBackground
      Description: Show opaque background behind the text during editing.
    ShowBorder
      Description: Show the border box around the text during editing.

  METHODS:
    GetTextEditorOptions()
      Description: Returns the current Revit instance's TextEditorOptions.

--------------------------------------------------------------------------------

[ENUM] ThemeType
Full Name: Autodesk.Revit.UI.ThemeType
Description: The application frame theme Type.

  VALUES:
    UITheme
      Description: UITheme.
    CanvasTheme
      Description: CanvasTheme.

--------------------------------------------------------------------------------

[TYPE] ThinLinesOptions
Full Name: Autodesk.Revit.UI.ThinLinesOptions
Description: A utility class containing setting related to the Thin Lines option which affects the display in the UI.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.
    AreThinLinesEnabled
      Description: A static property defining if the 'Thin Lines' setting is on or off in current Revit Application Session.

--------------------------------------------------------------------------------

[TYPE] ToggleButton
Full Name: Autodesk.Revit.UI.ToggleButton
Description: The ToggleButton object represents a button that has been added to a RadioButtonGroup.
Remarks: Use of this class is not supported in Revit Macros.

--------------------------------------------------------------------------------

[TYPE] ToggleButtonData
Full Name: Autodesk.Revit.UI.ToggleButtonData
Description: This class contains information necessary to construct a toggle button in a RadioButtonGroup.

  METHODS:
    ToggleButtonData(String name, String text)
      Description: Constructs a new instance of ToggleButtonData, where the ToggleButton will not be associated to an ExternalCommand.
    ToggleButtonData(String name, String text, String assemblyName, String className)
      Description: Constructs a new instance of ToggleButtonData, where the ToggleButton will execute an ExternalCommand when clicked.

--------------------------------------------------------------------------------

[TYPE] UIApplication
Full Name: Autodesk.Revit.UI.UIApplication
Description: Represents an active session of the Autodesk Revit user interface, providing access to UI customization methods, events, the main window, and the active document.
Remarks: You can access documents from the database level Application object, obtained from the Application property. If you have an instance of the database level Application object, you can construct a UIApplication instance from it.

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
    UIApplication(Application arg0)
      Description: Use a database level Application to construct a UI-level Application.
    UIApplication(ControlledApplication arg0)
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

[TYPE] UIControlledApplication
Full Name: Autodesk.Revit.UI.UIControlledApplication
Description: Represents the Autodesk Revit user interface, providing access to UI customization methods and events.
Remarks: This class does not provide access to documents because it is provided to you through the ExternalApplication OnStartup()/OnShutdown() methods, and those methods are when it is not possible to work with Revit documents. You can work with documents by getting them from the UIApplication class; that class is obtained from events and ExternalCommand callbacks.

  PROPERTIES:
    IsViewerModeActive
      Description: Identifies if the current Revit session is running in Viewer mode
    IsLateAddinLoading
      Description: Indicates whether this add-in is loaded on the fly or not. If it is loaded when Revit is starting up, it is false, otherwise it should be true.
    ControlledApplication
      Description: Returns the database level ControlledApplication represented by this UI-level ControlledApplication.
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
    SetModelBrowserContent(Object arg0)
      Description: Set the content of backstage.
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
    UIControlledApplication(Application arg0)
      Description: Use a database level Application to construct a UI-level Application.
    UIControlledApplication(ControlledApplication arg0)
      Description: Use a database level Application to construct a UI-level Application.
    UIControlledApplication(ControlledApplication arg0)
      Description: Use a database level Application to construct a UI-level Application.

  EVENTS:
    ThemeChanged
      Description: Subscribe to the ThemeChanged event to be notified after the theme was changed.
    SelectionChanged
      Description: Subscribe to the SelectionChanged event to be notified after the selection was changed.
    TransferredProjectStandards
      Description: Subscribe to the TransferredProjectStandards event to be notified after the scope of a Transfer Project Standards operation has been finalized in the Transfer Project Standards dialog.
    TransferringProjectStandards
      Description: Subscribe to the TransferringProjectStandards event to be notified before the scope of an impending Transfer Project Standards operation has been finalized.
    ExternalDataManagerChanged
      Description: Subscribe to the ExternalDataManager changed event to be notified.
    FabricationPartBrowserChanged
      Description: Subscribe to MEP Fabrication part browser changed event to be notified when MEP Fabrication part browser is updated.
    DockableFrameFocusChanged
      Description: Subscribe to GenericDockableFrame activated event to be notified when Revit GenericDockableFrame is active or inactive.
    DockableFrameVisibilityChanged
      Description: Subscribe to GenericDockableFrame showing or hiding event to be notified when Revit GenericDockableFrame is showing or hiding.
    DisplayingOptionsDialog
      Description: Subscribe to the options dialog displaying event to be notified when Revit options dialog is displaying.
    Idling
      Description: Subscribe to the Idling event to be notified when Revit is not in an active tool or transaction.
    DialogBoxShowing
      Description: Subscribe to the DialogBoxShowing event to be notified when Revit is just about to show a dialog box or a message box.
    ApplicationClosing
      Description: Subscribe to the ApplicationClosing event to be notified when the Revit application is just about to be closed.
    FormulaEditing
      Description: Subscribe to the FormulaEditing event
    ViewActivated
      Description: Subscribe to the ViewActivated event to be notified immediately after Revit has finished activating a view of a document.
    ViewActivating
      Description: Subscribe to the ViewActivating event to be notified when Revit is just about to activate a view of a document.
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

[TYPE] UIDocument
Full Name: Autodesk.Revit.UI.UIDocument
Description: An object that represents an Autodesk Revit project opened in the Revit user interface.
Remarks: This class represents a document opened in the user interface and therefore offers interfaces to work with settings and operations in the UI (for example, the active selection). Revit can have multiple projects open and multiple views to those projects. The active or top most view will be the active project and hence the active document which is available from the UIApplication object. Obtain the database level Document (which contains interfaces not related to the UI) via the Document property. If you have a database level Document and need to access it from the UI, you can construct a new UIDocument from that object (the document must be open and visible in the UI to allow the methods to work successfully).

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
    UIDocument(Document document)
      Description: Use a database level Document to construct a UI-level Document.

--------------------------------------------------------------------------------

[TYPE] UIFabricationUtils
Full Name: Autodesk.Revit.UI.UIFabricationUtils
Description: General Fabrication UI utility methods in Revit UI.

  METHODS:
    ResetChangeServiceMappings(Document document, Int32 serviceId)
      Description: Resets the mappings associated to the passed in service identifier.
    SetChangeServiceDeleteFailuresState(Document document, Boolean state)
      Description: Sets the state for change service to either keep or delete parts that encounter errors.
    SetChangeServiceMappingState(Document document, Boolean state)
      Description: Sets the state for change service mappings to either use or ignore the mappings.
    GetCanFinishChangeService(Document doc)
      Description: Checks if Change Service can finish or not.
    SetCanFinishChangeService(Document doc, Boolean canFinish)
      Description: Sets if finishing Change Service is allowed or not.
    CancelSwapOutMode()
      Description: Cancels the service and size swap out modes.
    FinishSwapOutMode()
      Description: Finishes the service and size swap out modes.
    SetServiceSwapOutShapeForMouseOver(Document document, Int32 serviceId, ConnectorProfileType shape)
      Description: Sets the shape information to select the elements in the model from moused-over shapes.
    ServiceSwapOutPartTypeMouseOver(Document document, ElementId partTypeId)
      Description: Sets the required information to select the part types in the model from the moused-over fittings.
    SetServiceSwapOutServiceIdForMouseOver(Document document, Int32 serviceId)
      Description: Sets the service id to select the elements in the model from the moused-over service.
    SetServiceSwapOutSizesForMouseOver(Document document, Int32 serviceId, ConnectorProfileType profileType, Double widthOrDiameter, Double depth)
      Description: Sets the required information to select the elements in the model from the moused-over sizes.
    SetServiceSwapOutSizeMappings(Document document, ISet<FabricationPartSizeMap> mappings)
      Description: Sets the service swap out size mappings
    SetServiceSwapOutPartTypeMappings(Document document, IDictionary<ElementId,ElementId> mappings)
      Description: Sets the service swap out part type mappings
    SetRestrictServicePaletteForSwapOut(Document document, Boolean restrictPalette)
      Description: Sets the restrict service palette state for service swap out.
    SetServicePaletteForSwapOut(Document document, Int32 paletteIndex)
      Description: Sets the service palette for service swap out.
    SetServiceForSwapOut(Document document, Int32 serviceId)
      Description: Sets the service for service swap out.
    GetConditionSizeDescription(Document document, FabricationServiceButton button, Int32 conditionIndex, FormatOptions formatOptions)
      Description: Gets the condition description for a service button's sizing condition.
    RouteAndFillPartBrowserOnMouseLeave(Document document)
      Description: The mouse leaves the fabrication route and fill part browser.
    RouteAndFillPartBrowserOnPartTypeChanged(Document doc, ElementId requiredTypeId, ElementId optionalTypeId, ElementId selectedTypeId)
      Description: The fabrication route and fill part types are changed from the fabrication part browser, so the available solutions are needed to updated.
    SetupFabricationPrinters(Document arg0, Int32 arg1)
    SetFabricationPrinterToDefault(Document arg0, Int32 arg1)
    GetFabricationPrinterFile(Document arg0, Int32 arg1)
    ExportFabricationData(Document file, FabricationExportType partIds, String arg2, IList<ElementId> arg3)
    SetupFabricationExports(Document partIds, FabricationExportType arg1, IList<ElementId> arg2)
      Description: shows modal UI to setup all fabrication exports of the specified type.
    GetFabricationExports(Document arg0, FabricationExportType arg1)
    SetupFabricationReports(Document arg0, FabricationReportType arg1, IList<ElementId> arg2)
    PrintFabricationReports(Document arg0, IList<ElementId> arg1)
    SetReportBinaryPath(Document arg0, String arg1)
      Description: set path where qrcode and barcode Dlls can be found
    EditConfiguration(Document arg0, String arg1, String arg2)
    RebuildLoadedDatabase(Document arg0)
      Description: we need the for fabrication setting form when user clicked sync with source and cancel the form. when the internal rebuildLoadedDatabase is not called because transaction was rolled back, but we need the reload the workspace
    IsFabConfigConnectedToSource(Document arg0)
      Description: checks if the fabrication is connected to source
    IsAllowedToPlacePart(Document doc)
      Description: Checks if placing part is allowed or not. For example, placing part is not allowed if the document is not allowed to change.
    GetIsLT()
      Description: Checks if the current product discipline is LT.
    GetIsMPR(Document doc)
      Description: Checks if starting MPR is currently active
    SetIsMPR(Document doc, Boolean isMPR)
      Description: Sets if MPR is currently active or not.
    GetCanMPR(Document doc)
      Description: Checks if starting MPR is allowed or not.
    SetCanMPR(Document doc, Boolean canMPR)
      Description: Sets if starting MPR is allowed or not.
    IsJournalReplaying()
      Description: Indicates whether it is in journal replaying mode.
    RestartMPR(Document arg0)
      Description: Call to restart multi point routing service.
    RouteFabricationService(Document serviceId, Int32 paletteIndex, Int32 arg2)
      Description: Call to start routing fabrication service.
    PlaceFabricationPart(Document doc, Int32 serviceId, FabricationItemFile itemFile)
      Description: Call to place a fabrication part from an item file.
    PlaceFabricationPart(Document serviceButton, FabricationServiceButton arg1)
      Description: Call to place a fabrication part.
    SetCurrentServiceInfo(Document arg0, Int32 arg1, Int32 arg2)
      Description: call to initialise what service / palette will be used if MPR command is initiated from outside the part browser.
    GetOpenConnectorIndicatorAwayColor()
      Description: Gets the color of the open connector indicator in away direction.
    SetOpenConnectorIndicatorAwayColor(Color arg0)
      Description: Sets the color of the open connector indicator in away direction
    GetOpenConnectorIndicatorTowardsColor()
      Description: Gets the color of the open connector indicator in towards direction.
    SetOpenConnectorIndicatorTowardsColor(Color arg0)
      Description: Sets the color of the open connector indicator in towards direction
    GetOpenConnectorIndicatorPlanColor()
      Description: Gets the color of the open connector indicator in plan view.
    SetOpenConnectorIndicatorPlanColor(Color arg0)
      Description: Sets the color of the open connector indicator in plan view.

--------------------------------------------------------------------------------

[TYPE] UIPlumbingUtils
Full Name: Autodesk.Revit.UI.UIPlumbingUtils
Description: General UI utility methods in Revit UI.

  METHODS:
    PrepareDataForPipeEditor(Document typeId, ElementId systemTypeId, ElementId diameter, Double arg3)
      Description: Prepare data for pipe editor.

--------------------------------------------------------------------------------

[TYPE] UISaveAsOptions
Full Name: Autodesk.Revit.UI.UISaveAsOptions
Description: This class contains UI options available for saving a document to disk with a new filename.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.
    ShowOverwriteWarning
      Description: Identifies if UI should show an overwrite warning dialog.

  METHODS:
    UISaveAsOptions()
      Description: Default constructor.

--------------------------------------------------------------------------------

[ENUM] UITheme
Full Name: Autodesk.Revit.UI.UITheme
Description: The application frame theme.

  VALUES:
    Light
      Description: Light.
    Dark
      Description: Dark.

--------------------------------------------------------------------------------

[TYPE] UIThemeManager
Full Name: Autodesk.Revit.UI.UIThemeManager
Description: Manager object for the UITheme class.

  PROPERTIES:
    CurrentCanvasTheme
      Description: current canvas theme.
    FollowSystemColorTheme
      Description: Indicate if the overall theme follows operating system color theme.
    CurrentTheme
      Description: The current overall theme which impacts the Revit frame and canvas.

  METHODS:
    GetCurrentFrameBackgroundColor()
      Description: Return the frame background color from the given theme.
    GetThemeName(UITheme frameTheme)
      Description: Gets the theme name for the given theme type.

--------------------------------------------------------------------------------

[TYPE] UIView
Full Name: Autodesk.Revit.UI.UIView
Description: A class containing data about view windows in the Revit user interface.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.
    ViewId
      Description: The id of the View associated with a UIView.

  METHODS:
    GetZoomCorners()
      Description: Gets the corners of the view's rectangle. The two points that define the corners of the view's rectangle in model coordinates.
    ZoomAndCenterRectangle(XYZ viewCorner1, XYZ viewCorner2)
      Description: Zoom and center the view to a specified rectangle.
    ZoomSheetSize()
      Description: Zoom to the sheet size.
    Zoom(Double zoomFactor)
      Description: Zoom the view.
    ZoomToFit()
      Description: Zoom the view to fit its contents.
    Close()
      Description: Closes the view.
    GetWindowRectangle()
      Description: Gets the rectangle containing the coordinates of the view's drawing area.

--------------------------------------------------------------------------------

[TYPE] ViewSheetSetUI
Full Name: Autodesk.Revit.UI.ViewSheetSetUI
Description: The UI on managing ViewSheetSet.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.

  METHODS:
    LaunchDialog(Document document, ElementId defaultViewSheetSetId, IntPtr parentHwnd)
      Description: Launches the UI managing the ViewSheetSet.

--------------------------------------------------------------------------------

[TYPE] ViewSheetSetUIData
Full Name: Autodesk.Revit.UI.ViewSheetSetUIData
Description: UI data wrapper for ViewSheetSetData.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.

  METHODS:
    Create(String name, ElementId sheetSchemaId, ElementId viewSchemaId, IList<ElementId> viewIds)
      Description: Create a new view sheet set in auto sort mode
    Create(String name, IList<ElementId> viewIds)
      Description: Create a new view sheet set in manual sort mode
    Save(ElementId elementId, ElementId sheetSchemaId, ElementId viewSchemaId, IList<ElementId> viewIds)
      Description: Save the changes for the current view sheet set in auto sort mode
    Save(ElementId elementId, IList<ElementId> viewIds)
      Description: Save the changes for the current view sheet set in manual sort mode
    Rename(ElementId elementId, String newName)
      Description: Rename the current view sheet set.
    Delete(ElementId elementId)
      Description: Delete the view sheet set
    UseCurrentElement()
      Description: Call NamedElemData::useCurrentElement for ViewSheetSet
    SetDefaultViewSheetSetId(ElementId elementId)
      Description: Sets the id of default view sheet set.
    GetDefaultViewSheetSetId()
      Description: Gets the id of default view sheet set. If default is in-session, the id is -1
    SetInSessionAutoSortSchemas(ElementId sheetSchemaId, ElementId viewSchemaId)
      Description: Sets the set of in-session to auto sort mode with schemas' id.
    GetInSessionViewSchemaId()
      Description: Gets the id of in-session set's view schema.
    GetInSessionSheetSchemaId()
      Description: Gets the id of in-session set's sheet schema.
    SetInSessionViewIds(IList<ElementId> elementIds)
      Description: Sets the set of in-session's views' id.
    GetInSessionViewIds()
      Description: Update and get the set of in-session views's id.
    SetInSessionIsAutoSortMode(Boolean isAutoSort)
      Description: Set in session set's sort mode
    GetInSessionIsAutoSortMode()
      Description: Gets if in session set is in auto sort mode
    SetParentHwnd(IntPtr arg0)
      Description: Sets the parent hwnd
    GetParentHwnd()
      Description: Gets the parent hwnd

--------------------------------------------------------------------------------
