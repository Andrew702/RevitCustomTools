# Autodesk.Revit.UI [A-I]

NAMESPACE: Autodesk.Revit.UI
--------------------------------------------------------------------------------

[TYPE] AddInCommandBinding
Full Name: Autodesk.Revit.UI.AddInCommandBinding
Description: This object represents a binding between a Revit command and one or more handlers which override the behavior of the command in Revit.

  PROPERTIES:
    RevitCommandId
      Description: The Revit command Id.

  METHODS:
    AddInCommandBinding(UIApplication uiApplication, RevitCommandId revitCommandId)
      Description: Constructs a new AddInCommandBinding.
    AddInCommandBinding(UIControlledApplication uiApplication, RevitCommandId revitCommandId)
      Description: Constructs a new AddInCommandBinding.
    AddInCommandBinding(ApplicationEntryPoint uiApplication, RevitCommandId revitCommandId)
      Description: Constructs a new AddInCommandBinding.

  EVENTS:
    CanExecute
      Description: Occurs when the command associated with this AddInCommandBinding initiates a check to determine whether the command can be executed on the command target.
    Executed
      Description: Occurs when the command associated with this AddInCommandBinding executes.
    BeforeExecuted
      Description: Occurs before the command associated with this AddInCommandBinding executes.

--------------------------------------------------------------------------------

[TYPE] AddLinkDialog
Full Name: Autodesk.Revit.UI.AddLinkDialog
Description: This class allows an add-in to prompt the user with the Revit dialog used to navigate to and select an existing file path, with additional options for linking the selected file in the Revit model (for now the postioning).
Remarks: The behavior and appearance of this dialog matches the Revit "FileOpen" dialog. This is a general-purpose dialog for opening a given file type, with the purpose of adding a link of that file to the Revit model. In addition to the selected file path, this dialog can provide the user with the selected desired positioning of the link in the Revit model. Since the positioning options can differ between link types, the corresponding field is an int to increase reusability.

  PROPERTIES:
    Positioning

  METHODS:
    AddLinkDialog(String filter, String initialFolder)
      Description: Constructs a new instance of a File Open dialog.

--------------------------------------------------------------------------------

[TYPE] AvailabilityCommands
Full Name: Autodesk.Revit.UI.AvailabilityCommands
Description: Store all the ObjectHandlers to the availability command.
Remarks: In order to enhance the performance, we just create ObjectHandler for each availability command only once.

--------------------------------------------------------------------------------

[TYPE] ButtonData
Full Name: Autodesk.Revit.UI.ButtonData
Description: Base class used to contain information necessary to construct a button in the Ribbon.

  PROPERTIES:
    Image
      Description: The image of the button.
    LargeImage
      Description: The large image of the button.
    Text
      Description: The user-visible text of the button.

--------------------------------------------------------------------------------

[TYPE] ColorSelectionDialog
Full Name: Autodesk.Revit.UI.ColorSelectionDialog
Description: Allows display of the Revit Color dialog.
Remarks: The class provides the option to launch the Revit Color dialog to select the color.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.
    OriginalColor
      Description: The original color.
    SelectedColor
      Description: The new color selected by the user.

  METHODS:
    Show()
      Description: Shows the Revit Color dialog as a modal dialog.
    ColorSelectionDialog()
      Description: Default constructor.

--------------------------------------------------------------------------------

[TYPE] ComboBox
Full Name: Autodesk.Revit.UI.ComboBox
Description: This class represents a selection control with a drop-down list that can be shown or hidden by clicking the arrow.
Remarks: The order of items shown in the ComboBox depends upon the order which they were added, unless the ComboBoxMembers have been assigned to groups. If the members have been assigned groups, they will be sorted to fall under their groups regardless of the order in which they were added. Use of this class is not supported in Revit Macros.

  PROPERTIES:
    Image
      Description: The image shown on the ComboBox.
    Current
      Description: Gets or sets the current checked ComboBox member of the ComboBox.

  METHODS:
    GetItems()
      Description: Gets the copy of a collection of the ComboBoxMembers assigned to the ComboBox.
    AddSeparator()
      Description: Adds a separator to the drop-down list.
    AddItems(IList<ComboBoxMemberData> memberData)
      Description: Adds a new items to the ComboBox.
    AddItem(ComboBoxMemberData memberData)
      Description: Adds a new item to the ComboBox.

  EVENTS:
    CurrentChanged
      Description: Subscribe to this event to be notified when the current item of the ComboBox is changed.
    DropDownClosed
      Description: Subscribe to this event to be notified when the drop-down of the ComboBox is closed.
    DropDownOpened
      Description: Subscribe to this event to be notified when the drop-down of the ComboBox is opened.

--------------------------------------------------------------------------------

[TYPE] ComboBoxData
Full Name: Autodesk.Revit.UI.ComboBoxData
Description: This class contains information necessary to construct a combo box in the Ribbon.

  PROPERTIES:
    Image
      Description: The image shown on the ComboBox.

  METHODS:
    ComboBoxData(String name)
      Description: Constructs a new instance of ComboBoxData.

--------------------------------------------------------------------------------

[TYPE] ComboBoxMember
Full Name: Autodesk.Revit.UI.ComboBoxMember
Description: This class represents an item in the drop-down list of a ComboBox.
Remarks: Note that a ComboBoxMember will not show an individual tool tip. Use of this class is not supported in Revit Macros.

  PROPERTIES:
    GroupName
      Description: The group to which the ComboBoxMember is assigned.
    Image
      Description: The image shown on the ComboBoxMember.

--------------------------------------------------------------------------------

[TYPE] ComboBoxMemberData
Full Name: Autodesk.Revit.UI.ComboBoxMemberData
Description: This class contains information necessary to construct a ComboBoxMember.

  PROPERTIES:
    GroupName
      Description: Gets or sets a group name for the ComboBoxMember.
    Image
      Description: The image shown on the ComboBoxMember.
    Text
      Description: The user-visible text of the ComboBoxMember.

  METHODS:
    ComboBoxMemberData(String name, String text)
      Description: Constructs a new instance of ComboBoxMemberData.

--------------------------------------------------------------------------------

[TYPE] CommandMenuItem
Full Name: Autodesk.Revit.UI.CommandMenuItem
Description: A class representing a single command menu item.
Remarks: To add a menu item that can be executed, implement IExternalCommand interface and pass external command class name to CommandMenuItem constructor, create the CommandMenuItem object and use AddItem() method to add the object to context menu.

  METHODS:
    SetAvailabilityClassName(String arg0)
      Description: Set availabilityClassName of CommandMenuItem
    SetToolTip(String arg0)
      Description: Set toolTip of CommandMenuItem
    CommandMenuItem(String name, String className, String assemblyName)
      Description: Initialize the item data.

--------------------------------------------------------------------------------

[TYPE] ContextMenu
Full Name: Autodesk.Revit.UI.ContextMenu
Description: A class that owns context menu items.
Remarks: There are three types of menu items (CommandMenuItem, SubMenuItem, SeparatorItem) that can be added to a ContextMenu object.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.

  METHODS:
    AddItem(MenuItem arg0)
      Description: Add an item to the Context Menu.
    ContextMenu()
      Description: Default constructor

--------------------------------------------------------------------------------

[TYPE] ContextMenuManager
Full Name: Autodesk.Revit.UI.ContextMenuManager
Description: A class to manage context menu creators.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.

  METHODS:
    AddContextMenuCreator(String arg0, IContextMenuCreator arg1)
      Description: Add a context menu creator.
    GetSingletonContextMenuManager()
      Description: Get the singleton of ContextMenuManager.
    ContextMenuManager()
      Description: Default constructor.

--------------------------------------------------------------------------------

[TYPE] ContextualHelp
Full Name: Autodesk.Revit.UI.ContextualHelp
Description: Contains the details for how Revit should allow invocation of contextual help for an item added by an application.
Remarks: An instance of this class may be used to assign a contextual help location to any RibbonItem (through the RibbonItem.SetContextualHelp() method). It is also possible to use an instance of this class to launch the help path and topic at any time (this permits association of help topics with user interface components inside dialogs created by the add-in application).

  PROPERTIES:
    HelpTopicUrl
      Description: The help topic URL.
    HelpPath
      Description: The context id, help URL, or help file path.
    HelpType
      Description: The contextual help type.

  METHODS:
    Launch()
      Description: Launches and displays the help topic specified by the contents of this ContextualHelp object.
    ContextualHelp(ContextualHelpType helpType, String helpPath)
      Description: Constructs a contextual help object.

--------------------------------------------------------------------------------

[ENUM] ContextualHelpType
Full Name: Autodesk.Revit.UI.ContextualHelpType
Description: Represents the contextual help type.

  VALUES:
    ChmFile
      Description: Represents the path to a file on disk. When users invoke help for this item, Revit will launch this file.
    Url
      Description: Represents an arbitrary URL. When users invoke help for this item, Revit will load this URL into the user's default browser.
    ContextId
      Description: Represents an Autodesk help context id, which will automatically be mapped to a URL in the Revit help system.
    None
      Description: None.

--------------------------------------------------------------------------------

[TYPE] DocTestHandlersUtil
Full Name: Autodesk.Revit.UI.DocTestHandlersUtil
Description: This utility is used to translate content files

  METHODS:
    FamRetrival(String arg0)
      Description: famRetrival all family documents in the give folder. default metric always
    LoadSave(String arg0)
      Description: loadSave all family documents in the give folder. default metric always

--------------------------------------------------------------------------------

[TYPE] DocTranslateUIUtil
Full Name: Autodesk.Revit.UI.DocTranslateUIUtil
Description: This utility is used to translate content files

  METHODS:
    RegenAll(Document arg0, String arg1)
      Description: RegenAll a family doocumment and saveas in the give folder
    UpgradeFamilies(String arg0)
      Description: Upgrade all family documents in the give folder.

--------------------------------------------------------------------------------

[TYPE] DockPosition
Full Name: Autodesk.Revit.UI.DockPosition
Description: Which part of the Revit application frame the pane should dock to.

--------------------------------------------------------------------------------

[TYPE] DockablePane
Full Name: Autodesk.Revit.UI.DockablePane
Description: A user interface pane that participates in Revit's docking window system.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.
    Id
      Description: The unique identifier for this dockable pane.

  METHODS:
    PaneExists(DockablePaneId arg0)
      Description: Returns true if %id% refers to a dockable pane window that currently exists in the Revit user interface, whether it's hidden or shown.
    PaneIsRegistered(DockablePaneId arg0)
      Description: Returns true if %id% refers to a built-in Revit dockable pane, or an add-in pane that has been properly registered with %Autodesk.Revit.UI.UIApplication.RegisterDockablePane%.
    PaneIsBuiltIn(DockablePaneId arg0)
      Description: Returns true if %id% refers to a built-in Revit dockable pane, rather than one created by an add-in.
    IsShown()
      Description: Identify the pane is currently visible or in a tab.
    Hide()
      Description: If the pane is on screen, hide it. Has no effect on built-in Revit dockable panes.
    Show()
      Description: If the pane is not currently visible or in a tab, display the pane in the Revit user interface at its last docked location.
    GetTitle()
      Description: Returns the current title (a.k.a. window caption) of the dockable pane.
    DockablePane(DockablePane arg0)
      Description: Constructs a new copy of the input DockablePane object.
    DockablePane(DockablePaneId arg0)
      Description: Gets the pane with identifier %id%.

--------------------------------------------------------------------------------

[TYPE] DockablePaneId
Full Name: Autodesk.Revit.UI.DockablePaneId
Description: Identifier for a pane that participates in the Revit docking window system.

  METHODS:
    op_Inequality(DockablePaneId first, DockablePaneId second)
      Description: Compares two DockablePaneId instances.
    op_Equality(DockablePaneId first, DockablePaneId second)
      Description: Compares two DockablePaneId instances.
    DockablePaneId(Guid guid)
      Description: Creates a new DockablePaneId instance.

--------------------------------------------------------------------------------

[TYPE] DockablePaneProviderData
Full Name: Autodesk.Revit.UI.DockablePaneProviderData
Description: Information about a new dockable pane being added to the Revit user interface.

  PROPERTIES:
    VisibleByDefault
      Description: Controls the default visibility of the pane upon the first time the pane/plugin is loaded into Revit.
    EditorInteraction
      Description: Defines the interaction this pane has with the Active Editor when the pane becomes active.
    ContextualHelp
      Description: The contextual help associated with the pane.
    InitialState
      Description: The initial position of the docking pane.
    FrameworkElementCreator
      Description: A creator that will be called for the pane if the FrameworkElement is not set.
    FrameworkElement
      Description: The Windows Presentation Framework object containing the pane's user interface.

  METHODS:
    GetFrameworkElement()
      Description: Wrapper function that returns the FrameworkElement for this provider.

--------------------------------------------------------------------------------

[TYPE] DockablePaneState
Full Name: Autodesk.Revit.UI.DockablePaneState
Description: Describes where a dockable pane window should appear in the Revit user interface.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.
    MinimumHeight
      Description: When %dockPosition% is anything other than floating, the minimum height to use for the pane. Default is 200 pixels.
    MinimumWidth
      Description: When %dockPosition% is anything other than floating, the minimum width to use for the pane. Default is 200 pixels.
    TabBehind
      Description: Ignored unless %dockPosition% is Tabbed. The new pane will appear in a tab behind the specified existing pane ID.
    FloatingRectangle
      Description: When %dockPosition% is Floating, this rectangle determines the size and position of the pane. Coordinates are relative to the upper-left-hand corner of the main Revit window. Note: the returned Rectangle is a copy. In order to change the pane state, you must call SetFloatingRectangle with a modified rectangle.
    DockPosition
      Description: Which part of the Revit application frame the pane should dock to.

  METHODS:
    SetFloatingRectangle(Rectangle rect)
      Description: When %dockPosition% is Floating, sets the rectangle used to determine the size and position of the pane when %dockPosition% is Floating. Coordinates are relative to the upper-left-hand corner of the main Revit window.
    DockablePaneState(DockablePaneState arg0)
      Description: Constructs a new copy of the input DockablePaneState object.
    DockablePaneState()
      Description: Creates a new DockablePaneState object.

--------------------------------------------------------------------------------

[TYPE] DockablePanes
Full Name: Autodesk.Revit.UI.DockablePanes
Description: Provides a container of all Revit built-in DockablePaneId instances.

--------------------------------------------------------------------------------

[TYPE] DockablePanes.BuiltInDockablePanes
Full Name: Autodesk.Revit.UI.DockablePanes.BuiltInDockablePanes
Description: A collection of ids of the dockable panes provided by Revit.

  PROPERTIES:
    ViewBrowser
      Description: The View browser pane.
    SystemNavigator
      Description: The system browser pane.
    SharedViews
      Description: The shared view pane.
    RebarBrowser
      Description: The rebar browser pane.
    PropertiesPalette
      Description: The properties palette pane.
    ProjectBrowser
      Description: The project browser pane.
    PnIdModelerBrowser
      Description: The P&ID modeler browser pane.
    HostByLinkNavigator
      Description: The host by link navigator pane.
    FabricationPartBrowser
      Description: The Fabrication part browser pane.
    ElementView
      Description: The element view pane.
    ContentDelivery
      Description: The content delivery pane.

--------------------------------------------------------------------------------

[ENUM] DoubleClickAction
Full Name: Autodesk.Revit.UI.DoubleClickAction
Description: Possible actions Revit can take in response to the user double-clicking on an element.

  VALUES:
    DeactivateView
      Description: Double-click should deactivate the active view.
    EnterEditMode
      Description: Double-click will enter a specific edit mode for the element.
    ActivateView
      Description: Double-click should activate the view or schedule.
    EditType
      Description: Double-click should take the user to the edit type dialog.
    EditFamily
      Description: Double-click should open the family for editing.
    NoAction
      Description: Double-clicks should be ignored.

--------------------------------------------------------------------------------

[TYPE] DoubleClickOptions
Full Name: Autodesk.Revit.UI.DoubleClickOptions
Description: Provides access to settings that control what happens when the current user double-clicks on an element.
Remarks: These settings are stored on a per-user basis. Revit will follow these settings for all projects and families for this user.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.

  METHODS:
    IsSupportedAction(DoubleClickTarget target, DoubleClickAction action)
      Description: Checks whether the specified double-click target supports the specified action.
    SetAction(DoubleClickTarget target, DoubleClickAction action)
      Description: Changes the double-click action associated with a specified target.
    GetAction(DoubleClickTarget target)
      Description: Returns the active user's desired action for a particular double-click target.
    SetRenameOnSlowDoubleClickInProjectBrowser(Boolean arg0)
      Description: Sets whether the desired action is to rename item in project browser on slow double-click.
    GetRenameOnSlowDoubleClickInProjectBrowser()
      Description: Returns the user's desire to rename item in project browser on slow double-click.
    GetDoubleClickOptions()
      Description: Returns the current user's DoubleClickOptions.

--------------------------------------------------------------------------------

[ENUM] DoubleClickTarget
Full Name: Autodesk.Revit.UI.DoubleClickTarget
Description: Elements that support double-click in Revit. Note that this is meant to cover cases where the element itself is a double-click target. Individual controls that are targets are handled separately.

  VALUES:
    OutsideViewOnSheet
      Description: Outside active view on sheet
    ComponentStairs
      Description: Component-based stairs
    Group
      Description: Groups
    Assembly
      Description: Assemblies
    ViewOnSheet
      Description: Views on sheets
    SketchedElement
      Description: Sketch-based elements
    Family
      Description: Family instances

--------------------------------------------------------------------------------

[TYPE] EditorInteraction
Full Name: Autodesk.Revit.UI.EditorInteraction
Description: Wraps the EditorInteractionType for the Pane to allow for clients to override their type dynamically if need be.

  PROPERTIES:
    InteractionType
      Description: The type of interaction.

  METHODS:
    EditorInteraction(EditorInteractionType arg0)
      Description: Construct the interaction with the specified type.
    EditorInteraction()
      Description: Construct a default interaction.

--------------------------------------------------------------------------------

[ENUM] EditorInteractionType
Full Name: Autodesk.Revit.UI.EditorInteractionType
Description: Defines the type of interactions a pane has with the active editor when it becomes active in the Revit UI.

  VALUES:
    KeepAlive
      Description: Keeps the active editor alive during pane activation. This results in the current selection being kept active and available to the pane. One example built-in dockable pane that uses this mode is the Revit Property Palette.
    Dismiss
      Description: Dismiss the active editor during pane activation. This results in the current selection being cleared and the editor canceled. One example built-in dockable pane that uses this mode is the Revit Project Browser.

--------------------------------------------------------------------------------

[TYPE] ElemAttribDialogUtil
Full Name: Autodesk.Revit.UI.ElemAttribDialogUtil
Description: Provides internal utility methods that display the element attribute dialog.

  METHODS:
    ShowEnergyDataSettingsDialog(Document doc, Boolean isAdvanced)
      Description: Shows the Energy Data Settings dialog.

--------------------------------------------------------------------------------

[TYPE] ExternalCommandData
Full Name: Autodesk.Revit.UI.ExternalCommandData
Description: A class contains reference to Application and View which are needed by external command.

  PROPERTIES:
    JournalData
      Description: A data map that can be used to read and write data to the Autodesk Revit journal file.
    View
      Description: Retrieves an object that represents the View external command work on.
    Application
      Description: Retrieves an object that represents the current Application for external command.

--------------------------------------------------------------------------------

[TYPE] ExternalCommandsData
Full Name: Autodesk.Revit.UI.ExternalCommandsData
Description: Base class used to contain external command information necessary to construct PushButtonData and MenuItem.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.
    AvailabilityClassName
      Description: The full class name for the class providing the entry point to decide availability of this menu item.
    AssemblyName
      Description: The assembly path of the menu item.
    ClassName
      Description: The name of the class containing the implementation for the command.

--------------------------------------------------------------------------------

[TYPE] ExternalEvent
Full Name: Autodesk.Revit.UI.ExternalEvent
Description: A class that represent an external event.
Remarks: An instance if this class will be returned to an external event's owner upon the event's creation. The event's owner will use this instance to signal that his application needs to be called by Revit. Revit will periodically check if any of the events have been signaled (raised), and will execute all events that were signaled (raised) by calling the Execute method on the events' respective handlers.

  PROPERTIES:
    IsPending
      Description: Checking whether an event has been raised but not yet executed.

  METHODS:
    Raise()
      Description: Instructing Revit to raise (signal) the external event.
    CreateJournalable(IExternalEventHandler handler)
      Description: Creates an instance of external event which will have the ability to record its executions in the journal.
    Create(IExternalEventHandler handler)
      Description: Creates an instance of external event.

--------------------------------------------------------------------------------

[ENUM] ExternalEventRequest
Full Name: Autodesk.Revit.UI.ExternalEventRequest
Description: Represents the possible outcomes of a request for raising an external event.

  VALUES:
    TimedOut
      Description: Request not accepted due to synchronization issues with other thread(s).
    Denied
      Description: Request was denied due to failures of the corresponding event handler.
    Pending
      Description: Request not accepted, because the previous request is still pending (not executed).
    Accepted
      Description: Request accepted; event was added into the event queue and will be executed momentarily.

--------------------------------------------------------------------------------

[ENUM] FaceBasedPlacementType
Full Name: Autodesk.Revit.UI.FaceBasedPlacementType
Description: This enumerated type specifies options available for placement of a face-based family instance.

  VALUES:
    PlaceOnWorkPlane
      Description: Placement on current workplane.
    PlaceOnFace
      Description: Placement on a selected face from existing geometry.
    PlaceOnVerticalFace
      Description: Placement on a vertical face.
    Default
      Description: Placement the instance which is not face-based.

--------------------------------------------------------------------------------

[TYPE] FamilyInstancePlacingArgs
Full Name: Autodesk.Revit.UI.FamilyInstancePlacingArgs
Description: The class is used to access necessary data during the placement of a FamilyInstance.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.
    TooltipMessage
      Description: The message to be shown via tooltip
    StatusMessage
      Description: The message to be shown on the status bar
    IsBanned
      Description: Indicates if the cursor is banned or not.
    ActiveView
      Description: The active view

--------------------------------------------------------------------------------

[TYPE] FedRampSupportService
Full Name: Autodesk.Revit.UI.FedRampSupportService
Description: UI service guarding accesses to cloud features in FedRAMP environment.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.

  METHODS:
    CheckFedRampEnvironment(Boolean toShowFeatureNotAvailable)
      Description: Checks whether the current Revit process is running in FedRAMP environment.

--------------------------------------------------------------------------------

[TYPE] FileDialog
Full Name: Autodesk.Revit.UI.FileDialog
Description: Base class supporting display of the dialog used to navigate to and select a file from Autodesk Revit.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.
    HelpTopic
      Description: A string representation of the help topic.
    DefaultFilterEntry
      Description: The default entry (from the filter) to be selected in the dialog.
    Title
      Description: The title to show on the dialog.
    Filter
      Description: The filter string representing a collection of extensions allowed by the dialog.

  METHODS:
    IsValidFilterString(String filterString)
      Description: Determines if the input string is acceptable as input for a FileDialog filter string.
    Show()
      Description: Shows the dialog using the stored settings.
    GetSelectedModelPath()
      Description: Returns the selected file path chosen by the user.

--------------------------------------------------------------------------------

[TYPE] FileOpenDialog
Full Name: Autodesk.Revit.UI.FileOpenDialog
Description: This class allows an add-in to prompt the user with the Revit dialog used to navigate to and select an existing file path. This dialog is typically used to select a file for opening or importing.
Remarks: The behavior and appearance of this dialog matches the Revit "Open" dialog. This is a general-purpose dialog for opening any given file type, and options to configure settings like worksharing options will not be included. The user will be prompted to select an existing file that matches one of the provided filters. The user may not enter a file name that does not exist. The folder location shown when the dialog is displayed defaults to the most recently used file location for opening or importing. Use of this dialog does not actually open an existing file, but it will provide the selected file path back to the caller to take any action necessary.

  PROPERTIES:
    ShowPreview
      Description: Identifies if the dialog should include a region showing a preview of the selected file.

  METHODS:
    FileOpenDialog(String filter, String initialFolder)
      Description: Constructs a new instance of a File Open dialog with initial folder.
    FileOpenDialog(String filter)
      Description: Constructs a new instance of a File Open dialog.

--------------------------------------------------------------------------------

[TYPE] FileSaveDialog
Full Name: Autodesk.Revit.UI.FileSaveDialog
Description: This class allows an add-in to prompt the user with the Revit dialog used to navigate to and select an existing or new file path. This dialog is typically used to enter a file name for saving or exporting.
Remarks: The behavior and appearance of this dialog matches the Revit "Save as" dialog. This is a general-purpose dialog for saving any given file type, and the Options shown in the dialog for Revit projects and families will not be shown. To prompt the user to save the active Revit document specifically, use UIDocument.SaveAs(UISaveAsOptions) instead. The user will be requested to select or enter a file name matching the corresponding filter. If an existing file is selected, there will be a default prompt about overwriting the file shown, where the user can confirm or cancel this file selection. The folder location shown when the dialog is displayed defaults to the most recently used file location for saving or exporting. Use of this dialog does not actually save an existing file, but it will provide the selected file path back to the caller to take any action necessary.

  PROPERTIES:
    EnableCloudWorkflow
      Description: Indicates if the File Save Dialog should enable working with files in the cloud.
    InitialFileName
      Description: The initial file name to be shown for this save operation.

  METHODS:
    FileSaveDialog(String filter)
      Description: Constructs a new instance of a File Save dialog.

--------------------------------------------------------------------------------

[TYPE] FilterDialog
Full Name: Autodesk.Revit.UI.FilterDialog
Description: Allows display of the dialog used to create and edit FilterElements in Autodesk Revit.
Remarks: The class provides the option to launch the dialog by selecting an existing FilterElement, or automatically creating a new ParameterFilterElement. In both cases the affected element will be selected for editing. Note that the user may opt to add, delete or edit any of the available filter elements (or make no changes at all).

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.
    NewFilterName
      Description: The name of the new ParameterFilterElement to be created and selected once Show is invoked.
    FilterToSelect
      Description: The filter element to be selected once Show is invoked.
    NewFilterId
      Description: The ElementId of the new filter created. The value is populated after Show method is executed.

  METHODS:
    Show()
      Description: Shows the FilterDialog editing dialog to the user.
    FilterDialog(Document doc, String name)
      Description: Constructs a new instance of the FilterDialog class, while setting the name of the new ParameterFilterElement to be created and selected for editing.
    FilterDialog(Document doc, ElementId filterToSelect)
      Description: Constructs a new instance of the FilterDialog class, while setting the id of the FilterElement to be selected when the dialog is shown.

--------------------------------------------------------------------------------

[INTERFACE] IContextMenuCreator
Full Name: Autodesk.Revit.UI.IContextMenuCreator
Description: Interface class for Context Menu creation.
Remarks: In order to customize Autodesk Revit context menus, create a class that implements the IContextMenuCreator interface. An IExternalApplication can register one or more IContextMenuCreator subclasses using the RegisterContextMenu() method. Whenever an end user right-clicks in Canvas or ProjectBrowser, all IContextMenuCreator buildContextMenu implementations are called on by one. Each buildContextMenu implementation is passed in an empty ContextMenu object. Depending on the active document, view and selection, you can add one or more MenuItems to the ContextMenu object. All MenuItems will be added in the end of the context menu presented to the user.

  METHODS:
    BuildContextMenu(ContextMenu arg0)
      Description: Build a Context Menu.

--------------------------------------------------------------------------------

[INTERFACE] IContextMenuCreatorProxy
Full Name: Autodesk.Revit.UI.IContextMenuCreatorProxy

  METHODS:
    BuildContextMenu(ContextMenu arg0)
      Description: Build a Context Menu.

--------------------------------------------------------------------------------

[INTERFACE] IControllableDropHandler
Full Name: Autodesk.Revit.UI.IControllableDropHandler
Description: An interface to be executed when custom data is dragged and dropped onto the Revit user interface. This interface is different from IDropHandler in that it allows the handler to verify whether the drop event can be executed on the given view.
Remarks: Custom data is supported for drag and drop only during an invocation of the DoDragDrop method on Application.

  METHODS:
    CanExecute(UIDocument document, Object data, ElementId dropViewId)
      Description: Implement this method to inform Revit whether the drop event can be executed onto the given view.
    CanExecute(DocumentEntryPoint document, Object data, ElementId dropViewId)
      Description: Implement this method to inform Revit whether the drop event can be executed onto the given view.

--------------------------------------------------------------------------------

[INTERFACE] ICustomFieldEditPropertiesServer
Full Name: Autodesk.Revit.UI.ICustomFieldEditPropertiesServer
Description: Represents an interface that should be overridden to allow the possibility to edit through a dialog the custom field properties. This is part of the Schedule Custom Field implementation. This server was designed to be public_api but in the end it was decided to be moved to public_api_internal because the a custom field defined by a third party can't be computed when publish the rvt file into the cloud. The computation of the value and graphics is done in generateGrep and if the addon the defines the server is not present it the cell will be empty. Decision can be found here: https://autodesk.slack.com/archives/C02KQUH4519/p1673018478447789 https://wiki.autodesk.com/display/aeceng/Public+availability+of+the+Custom+Graphics+API#decision_framework-1761429744

  METHODS:
    EditProperties(ICustomFieldProperties customFieldPropertiesToBeEdited, ScheduleField scheduleField, IntPtr parentWindowHandle)
      Description: Override this function to start editing the custom field properties. When this function is called it should launch the properties dialog which will allow the user to modify the values for the input properties. The edited properties should not be written into the Revit document during the call of this function, they should just be returned. Once that the parent dialog is closed by pressing the OK button it will be called SetCustomFieldProperties(ICustomFieldProperties,ScheduleField). which will have as an argument the properties returned by this function. If the parent dialog is closed by pressing the Cancel button, the edited properties will be discarded (they will not be saved into the document).
    GetCustomFieldServerId()
      Description: Gets the id of the server that defines the custom field whose properties are edited.

--------------------------------------------------------------------------------

[INTERFACE] ICustomFieldEditPropertiesServerProxy
Full Name: Autodesk.Revit.UI.ICustomFieldEditPropertiesServerProxy

  METHODS:
    EditProperties(ICustomFieldProperties customFieldPropertiesToBeEdited, ScheduleField scheduleField, IntPtr parentWindowHandle)
      Description: Override this function to start editing the custom field properties. When this function is called it should launch the properties dialog which will allow the user to modify the values for the input properties. The edited properties should not be written into the Revit document during the call of this function, they should just be returned. Once that the parent dialog is closed by pressing the OK button it will be called SetCustomFieldProperties(ICustomFieldProperties,ScheduleField). which will have as an argument the properties returned by this function. If the parent dialog is closed by pressing the Cancel button, the edited properties will be discarded (they will not be saved into the document).
    GetCustomFieldServerId()
      Description: Gets the id of the server that defines the custom field whose properties are edited.

--------------------------------------------------------------------------------

[INTERFACE] IDockablePaneProvider
Full Name: Autodesk.Revit.UI.IDockablePaneProvider
Description: Interface that the Revit UI will call during initialization of the user interface to gather information about add-in dockable pane windows.

  METHODS:
    SetupDockablePane(DockablePaneProviderData data)
      Description: Method called during initialization of the user interface to gather information about a dockable pane window.

--------------------------------------------------------------------------------

[INTERFACE] IDropHandler
Full Name: Autodesk.Revit.UI.IDropHandler
Description: An interface to be executed when custom data is dragged and dropped onto the Revit user interface.
Remarks: Custom data is supported for drag and drop only during an invocation of the DoDragDrop method on Application.

  METHODS:
    Execute(UIDocument document, Object data)
      Description: Implement this method to handle the drop event for your data.
    Execute(DocumentEntryPoint document, Object data)
      Description: Implement this method to handle the drop event for your data.

--------------------------------------------------------------------------------

[INTERFACE] IExternalApplication
Full Name: Autodesk.Revit.UI.IExternalApplication
Description: An interface that supports addition of external applications to Revit.
Remarks: External applications are permitted to customize the Revit UI, and to add events and updaters to the session.

  METHODS:
    OnShutdown(UIControlledApplication application)
      Description: Implement this method to execute some tasks when Autodesk Revit shuts down.
    OnStartup(UIControlledApplication application)
      Description: Implement this method to execute some tasks when Autodesk Revit starts.

--------------------------------------------------------------------------------

[INTERFACE] IExternalCommand
Full Name: Autodesk.Revit.UI.IExternalCommand
Description: An interface that should be implemented to provide the implementation for a Revit add-in External Command.
Remarks: To add an external command to Autodesk Revit the developer should implement an object that supports the IExternalCommand interface.

  METHODS:
    Execute(ExternalCommandData commandData, String& message, ElementSet elements)
      Description: Overload this method to implement and external command within Revit.

--------------------------------------------------------------------------------

[INTERFACE] IExternalCommandAvailability
Full Name: Autodesk.Revit.UI.IExternalCommandAvailability
Description: An interface that should be implemented to provide the implementation for a accessibility check for a Revit add-in External Command.
Remarks: This interface should share the same assembly with add-in External Command.

  METHODS:
    IsCommandAvailable(UIApplication applicationData, CategorySet selectedCategories)
      Description: Implement this method to provide control over whether your external command is enabled or disabled.
    IsCommandAvailable(UIControlledApplication applicationData, CategorySet selectedCategories)
      Description: Implement this method to provide control over whether your external command is enabled or disabled.
    IsCommandAvailable(ApplicationEntryPoint applicationData, CategorySet selectedCategories)
      Description: Implement this method to provide control over whether your external command is enabled or disabled.

--------------------------------------------------------------------------------
