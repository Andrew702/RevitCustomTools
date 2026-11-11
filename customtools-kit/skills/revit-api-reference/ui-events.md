# Autodesk.Revit.UI.Events

NAMESPACE: Autodesk.Revit.UI.Events
--------------------------------------------------------------------------------

[TYPE] ApplicationClosingEventArgs
Full Name: Autodesk.Revit.UI.Events.ApplicationClosingEventArgs
Description: The event arguments used by the ApplicationClosing event.

--------------------------------------------------------------------------------

[TYPE] BeforeExecutedEventArgs
Full Name: Autodesk.Revit.UI.Events.BeforeExecutedEventArgs
Description: The event arguments used by AddInCommandBinding's BeforeExecuted event.
Remarks: This event is cancellable. If your callback sets the Cancel property to true, the command will not execute.

  PROPERTIES:
    UsingCommandData
      Description: Indicates whether or not the Revit journal will include custom data populated by the application associated with this command.

--------------------------------------------------------------------------------

[TYPE] CanExecuteEventArgs
Full Name: Autodesk.Revit.UI.Events.CanExecuteEventArgs
Description: The event arguments used by AddInCommandBinding's CanExecute event.

  PROPERTIES:
    IsAllowedInEditMode
      Description: The value that indicates whether the command is allowed to execute in Edit Modes
    IsChecked
      Description: The value that indicates whether the UI associated with the Command associated with this event is in a checked state.
    CanExecute
      Description: The value that indicates whether the Command associated with this event can be executed.

  METHODS:
    GetSelectedCategoryIds()
      Description: Gets the category ids of selected elements.

--------------------------------------------------------------------------------

[TYPE] ComboBoxCurrentChangedEventArgs
Full Name: Autodesk.Revit.UI.Events.ComboBoxCurrentChangedEventArgs
Description: The event arguments used by ComboBox's CurrentChanged event.

  PROPERTIES:
    NewValue
      Description: The current item for the ComboBox after the change.
    OldValue
      Description: The current item for the ComboBox before the change.

--------------------------------------------------------------------------------

[TYPE] ComboBoxDropDownClosedEventArgs
Full Name: Autodesk.Revit.UI.Events.ComboBoxDropDownClosedEventArgs
Description: The event arguments used by ComboBox's DropDownClosed event.

--------------------------------------------------------------------------------

[TYPE] ComboBoxDropDownOpenedEventArgs
Full Name: Autodesk.Revit.UI.Events.ComboBoxDropDownOpenedEventArgs
Description: The event arguments used by ComboBox's DropDownOpened event.

--------------------------------------------------------------------------------

[TYPE] CommandEventArgs
Full Name: Autodesk.Revit.UI.Events.CommandEventArgs
Description: The base class of the command Executed and CanExecute event arguments.

  PROPERTIES:
    CommandId
      Description: The command id.
    ActiveDocument
      Description: The active document.

--------------------------------------------------------------------------------

[TYPE] DialogBoxData
Full Name: Autodesk.Revit.UI.Events.DialogBoxData
Description: An object that is passed to your application when a dialog is displayed in Revit.
Remarks: When the application receives this object, a dialog has been displayed in Revit that requires user interaction. The OverrideResult function can be used to cause the dialog to be dismissed and return a desired result code.

  PROPERTIES:
    HelpId
      Description: An ID that represents the dialog that has been displayed.

  METHODS:
    OverrideResult(Int32 result)
      Description: Call this method to cause the Autodesk Revit dialog to be dismissed with the specified return value.

--------------------------------------------------------------------------------

[TYPE] DialogBoxShowingEventArgs
Full Name: Autodesk.Revit.UI.Events.DialogBoxShowingEventArgs
Description: The base class for the event arguments used by the DialogBoxShowing event.
Remarks: The actual type of the event arguments will be different depending upon the type of dialog shown. When the application receives this object, a dialog is to be displayed in Revit that requires user interaction. The OverrideResult function can be used to cause the dialog to be dismissed and return a desired result code.

  PROPERTIES:
    DialogId
      Description: A unique string identifier for DialogBox and TaskDialog type dialogs in Revit.
    Result

  METHODS:
    OverrideResult(Int32 resultCode)
      Description: Call this method to cause the Autodesk Revit dialog to be dismissed with the specified return value.

--------------------------------------------------------------------------------

[TYPE] DisplayingOptionsDialogEventArgs
Full Name: Autodesk.Revit.UI.Events.DisplayingOptionsDialogEventArgs
Description: The event arguments used by DisplayingOptionDialog event.

  PROPERTIES:
    PagesCount
      Description: The count of pages in the options dialog (include the default pages added by Revit).

  METHODS:
    AddTab(String newTabName, TabbedDialogExtension tabbedDialogExtension)
      Description: Add tab to option dialog with tab name and handler information.

--------------------------------------------------------------------------------

[TYPE] DockableFrameFocusChangedEventArgs
Full Name: Autodesk.Revit.UI.Events.DockableFrameFocusChangedEventArgs
Description: The event arguments used by the DockableFrameActivatedChanged event.

  PROPERTIES:
    PaneId
      Description: The identifier for dockable pane.
    FocusGained
      Description: True if the pane is being activated, false if it is being inactivated.

--------------------------------------------------------------------------------

[TYPE] DockableFrameVisibilityChangedEventArgs
Full Name: Autodesk.Revit.UI.Events.DockableFrameVisibilityChangedEventArgs
Description: The event arguments used by the DockableFrameVisibilityChanged event.

  PROPERTIES:
    PaneId
      Description: The identifier for dockable pane.
    DockableFrameShown
      Description: True if the pane is being shown, false if it is being hidden.

--------------------------------------------------------------------------------

[TYPE] ExecutedEventArgs
Full Name: Autodesk.Revit.UI.Events.ExecutedEventArgs
Description: The event arguments used by AddInCommandBinding's Executed event.

  METHODS:
    SetJournalData(IDictionary<String,String> arg0)
      Description: Sets the journal data associated to this command (on journal playback).
    GetJournalData()
      Description: Gets the journal data associated to this command (on journal playback).

--------------------------------------------------------------------------------

[TYPE] ExternalDataManagerChangedEventArgs
Full Name: Autodesk.Revit.UI.Events.ExternalDataManagerChangedEventArgs
Description: The event arguments used by the ExternalDataManager changed event.

--------------------------------------------------------------------------------

[TYPE] FabricationPartBrowserChangedEventArgs
Full Name: Autodesk.Revit.UI.Events.FabricationPartBrowserChangedEventArgs
Description: The event arguments used by the FabricationPartBrowserChangedEventArgs event.

  PROPERTIES:
    DeleteFailuresState
      Description: The state to enable or disable the deletion of elements that encountered failures.
    MappingState
      Description: The state to enable or disable the mappings page.
    NumberOfSolutions
      Description: The number of active solutions in routing solution mode.
    ServiceId
      Description: The identifier for the fabrication service.
    Operation
      Description: The operation associated with this event

  METHODS:
    GetServiceSwapOutInitialSizes()
      Description: Gets the service swap out initial sizes.
    SwitchToInlineFittingsTab()
      Description: Makes the innline fittings tab active in the Change Service window.
    GetServiceSwapOutProfiles()
      Description: Gets the service swap out profile types.
    GetServiceSwapOutDomain()
      Description: Gets the service swap out domain.
    GetServiceSwapOutSizeMappings()
      Description: Gets the set of service swap out size mappings.
    GetDefaultTypeMappings()
      Description: Gets the set of default maps for part type mappings.
    GetServiceSwapOutPartTypeMappings()
      Description: Gets the set of service swap out part type mappings.
    GetServiceSwapOutServiceIds()
      Description: Gets the set of service ids to be swapped out.
    GetCurrentSolutionPartTypeIds()
      Description: Returns set of fabrication part types that are used in the currently selected solution.
    GetAllSolutionsPartsTypeCounts()
      Description: Returns the total fabrication part type usage count in all routing solutions.
    GetFilteredSolutionsPartsTypeCounts()
      Description: Returns the active fabrication part type usage count in fitlered routing solutions.
    GetRequiredFabricationPartTypeIds()
      Description: Returns set of required fabrication part types in use in routing solution mode.
    GetFabricationPartTypeIds()
      Description: Returns set of fabrication part types in use in the routing solution mode.

--------------------------------------------------------------------------------

[ENUM] FabricationPartBrowserOperation
Full Name: Autodesk.Revit.UI.Events.FabricationPartBrowserOperation
Description: Operations for the FabricationPartBrowserChangedEventArgs Event

  VALUES:
    SwitchToInlineFittingsTab
      Description: Make the inline fittings tab active in Change Service.
    FinishSizeSwapOutMode
      Description: Finish size swap out mode.
    StartSizeSwapOutMode
      Description: Start size swap-out mode.
    UpdateServiceSwapOutSizes
      Description: Service swap out size mappings has changed.
    UpdateServiceSwapOutPartTypes
      Description: Service swap out part type mappings has changed.
    FinishServiceSwapOutMode
      Description: Finish service swap-out mode
    StartServiceSwapOutMode
      Description: Start service swap-out mode
    FinishMPRoutingMode
      Description: Finish multi-point routing mode
    StartMPRoutingMode
      Description: Start multi-point routing mode
    FinishRoutingSolutionMode
      Description: Finish routing solution mode
    RoutingSolutionChanged
      Description: Active Routing solution has changed
    CreatedRoutingSolutions
      Description: Routing solutions (re)created
    StartRoutingSolutionMode
      Description: Start routing solution mode
    ShowService
      Description: Select current service
    HideBrowser
      Description: Hide browser window
    ShowBrowser
      Description: Show browser window
    UnknownOperation
      Description: Unknown operation

--------------------------------------------------------------------------------

[TYPE] FormulaEditingEventArgs
Full Name: Autodesk.Revit.UI.Events.FormulaEditingEventArgs
Description: The event arguments used by the DocumentSaving event.

  PROPERTIES:
    Formula
      Description: Returns text of the formula that will be modified
    ParameterId
      Description: Returns the Id of the modified parameter
    CurrentDocument
      Description: Returns the current document

  METHODS:
    Apply(String arg0)
      Description: Applies formula to the parameter

--------------------------------------------------------------------------------

[TYPE] IdlingEventArgs
Full Name: Autodesk.Revit.UI.Events.IdlingEventArgs
Description: The event arguments used by the Idling event.

  METHODS:
    SetRaiseWithoutDelay()
      Description: Sets the next invocation of the idling event to be called promptly, rather than relying on the default recurrence of idling from the Revit application. For more details see the remarks describing the Idling event.

--------------------------------------------------------------------------------

[TYPE] MacroUpdatedEventArgs
Full Name: Autodesk.Revit.UI.Events.MacroUpdatedEventArgs
Description: The event arguments used by the MacroUpdated event.

--------------------------------------------------------------------------------

[TYPE] MessageBoxData
Full Name: Autodesk.Revit.UI.Events.MessageBoxData
Description: An object that represents a simple message box that prompts the user for some action.
Remarks: When the application receives this object, a simple message box is displayed in Revit that requires user interaction. The OverrideResult function can be used to cause the dialog to be dismissed and return a desired result code.

  PROPERTIES:
    DialogType
      Description: An integer that describes the standard windows type of the dialog box.
    Message
      Description: The message that has been displayed in the dialog box.

--------------------------------------------------------------------------------

[TYPE] MessageBoxShowingEventArgs
Full Name: Autodesk.Revit.UI.Events.MessageBoxShowingEventArgs
Description: The event arguments used by the DialogBoxShowing event when a Windows message box is about to be displayed in Revit.
Remarks: When the application receives this object, a simple message box is about to be displayed in Revit that requires user interaction. The OverrideResult function can be used to cause the dialog to be dismissed and return a desired result code.

  PROPERTIES:
    DialogType
      Description: An integer that describes the standard Windows type of the dialog box.
    Message
      Description: The message that has been displayed in the dialog box.

--------------------------------------------------------------------------------

[TYPE] ProjectVisibilityOptionsChangedEventArgs
Full Name: Autodesk.Revit.UI.Events.ProjectVisibilityOptionsChangedEventArgs
Description: The event arguments used by the ProjectVisibilityOptionsChanged event.

--------------------------------------------------------------------------------

[TYPE] RecentPinStatusChangedEventArgs
Full Name: Autodesk.Revit.UI.Events.RecentPinStatusChangedEventArgs
Description: The event arguments used by the RecentPinStatusChanged event.

--------------------------------------------------------------------------------

[TYPE] RibbonItemEventArgs
Full Name: Autodesk.Revit.UI.Events.RibbonItemEventArgs
Description: The base class of the RibbonItem event arguments which have UIApplication property.

  PROPERTIES:
    Application
      Description: The current UIApplication.

--------------------------------------------------------------------------------

[TYPE] SelectionChangedEventArgs
Full Name: Autodesk.Revit.UI.Events.SelectionChangedEventArgs
Description: The event arguments used by the SelectionChanged event.

  METHODS:
    GetDocument()
      Description: Returns the document associated with this event.
    GetSelectedElements()
      Description: Returns ElementIds of selected elements.
    GetReferences()
      Description: Returns the references that are currently selected.

--------------------------------------------------------------------------------

[TYPE] TaskDialogShowingEventArgs
Full Name: Autodesk.Revit.UI.Events.TaskDialogShowingEventArgs
Description: The event arguments used by the DialogBoxShowing event when a Revit task dialog that prompts the user for some action is shown.
Remarks: When the application receives this object, a task dialog is about to be displayed in Revit that requires user interaction. The OverrideResult function can be used to cause the dialog to be dismissed and return a desired result code.

  PROPERTIES:
    Message
      Description: The message that has been displayed in the dialog box.

--------------------------------------------------------------------------------

[TYPE] TextBoxEnterPressedEventArgs
Full Name: Autodesk.Revit.UI.Events.TextBoxEnterPressedEventArgs
Description: The event arguments used by TextBox's EnterPressed event.

--------------------------------------------------------------------------------

[TYPE] ThemeChangedEventArgs
Full Name: Autodesk.Revit.UI.Events.ThemeChangedEventArgs
Description: The event arguments used by the ThemeChanged event.

  PROPERTIES:
    ThemeChangedType
      Description: Get the application frame theme Type.

--------------------------------------------------------------------------------

[TYPE] TransferredProjectStandardsEventArgs
Full Name: Autodesk.Revit.UI.Events.TransferredProjectStandardsEventArgs
Description: The event arguments used by the TransferredProjectStandards event.

  PROPERTIES:
    TargetDocument
      Description: Target document.
    SourceDocument
      Description: Source document.

  METHODS:
    GetSelectedExternalItems()
      Description: Gets the collection of externally added items that the user opted to enable for transfer in the Transfer Project Standards dialog.

--------------------------------------------------------------------------------

[TYPE] TransferringProjectStandardsEventArgs
Full Name: Autodesk.Revit.UI.Events.TransferringProjectStandardsEventArgs
Description: The event arguments used by the TransferringProjectStandards event.

  PROPERTIES:
    TargetDocument
      Description: Target document.
    SourceDocument
      Description: Source document.

  METHODS:
    SetExternalItems(IDictionary<Guid,String> externalItems)
      Description: Sets the collection of externally added items which should be shown in the Transfer Project Standards dialog as options.
    GetExternalItems()
      Description: Gets the collection of externally added items which should be shown in the Transfer Project Standards dialog as options.

--------------------------------------------------------------------------------

[TYPE] UserInterfaceOptionsChangedEventArgs
Full Name: Autodesk.Revit.UI.Events.UserInterfaceOptionsChangedEventArgs
Description: The event arguments used by the UserInterfaceOptionsChanged event.

--------------------------------------------------------------------------------

[TYPE] ViewActivatedEventArgs
Full Name: Autodesk.Revit.UI.Events.ViewActivatedEventArgs
Description: The event arguments used by the ViewActivated event.

  PROPERTIES:
    PreviousActiveView
      Description: The previously active view.
    CurrentActiveView
      Description: The view that has just become active.

--------------------------------------------------------------------------------

[TYPE] ViewActivatingEventArgs
Full Name: Autodesk.Revit.UI.Events.ViewActivatingEventArgs
Description: The event arguments used by the ViewActivating event.

  PROPERTIES:
    CurrentActiveView
      Description: The view that is currently active.
    NewActiveView
      Description: The view that is going to become active.

--------------------------------------------------------------------------------
