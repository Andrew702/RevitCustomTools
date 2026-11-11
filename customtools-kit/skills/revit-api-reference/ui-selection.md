# Autodesk.Revit.UI.Selection

NAMESPACE: Autodesk.Revit.UI.Selection
--------------------------------------------------------------------------------

[INTERFACE] ISelectionFilter
Full Name: Autodesk.Revit.UI.Selection.ISelectionFilter
Description: An interface that provides the ability to filter objects during a selection operation.

  METHODS:
    AllowReference(Reference reference, XYZ position)
      Description: Override this post-filter method to specify if a reference to a piece of geometry is permitted to be selected.
    AllowElement(Element elem)
      Description: Override this pre-filter method to specify if the element should be permitted to be selected.

--------------------------------------------------------------------------------

[ENUM] ObjectSnapTypes
Full Name: Autodesk.Revit.UI.Selection.ObjectSnapTypes
Description: This enumerated type contains object snap types allowed to be set during PickPoint operations.

  VALUES:
    CoordinationModelPoints
      Description: Snaps to Coordination Model points.
    Remote
      Description: Remote snaps to objects.
    Points
      Description: Snaps to site points.
    Quadrants
      Description: Snaps to quadrant points. For arcs, jump snaps are enabled.
    Tangents
      Description: Snaps tangent to an arc.
    Perpendicular
      Description: Snaps to perpendicular elements or components.
    Centers
      Description: Snaps to the center of an arc.
    Intersections
      Description: Snaps to intersections.
    WorkPlaneGrid
      Description: Snaps to a work plane grid.
    Nearest
      Description: Snaps to the nearest element or component.
    Midpoints
      Description: Snaps to the midpoint of an element or component.
    Endpoints
      Description: Snaps to the endpoint of an element or component.
    None
      Description: Snaps to nothing.

--------------------------------------------------------------------------------

[ENUM] ObjectType
Full Name: Autodesk.Revit.UI.Selection.ObjectType
Description: This enumerated type contains object types allowed to be selected during selection operations.

  VALUES:
    Subelement
      Description: Whole element or subelement.
    LinkedElement
      Description: Elements in linked RVT files.
    Face
      Description: Any face.
    Edge
      Description: Any model edge.
    PointOnElement
      Description: Any point on an element (on a face or curve).
    Element
      Description: Whole element.
    Nothing
      Description: Nothing.

--------------------------------------------------------------------------------

[ENUM] PickBoxStyle
Full Name: Autodesk.Revit.UI.Selection.PickBoxStyle
Description: The enum that controls the style of the pick box.

  VALUES:
    Directional
      Description: The style of the box depends on the direction in which the box is being drawn. It uses the Crossing style if it is being drawn from right to left, or the Enclosing style when drawn in the opposite direction.
    Enclosing
      Description: Draws the box with the style that is used when selecting objects that are completely enclosed by the box.
    Crossing
      Description: Draws the box with the style that is used when selecting objects completely or partially inside the box.

--------------------------------------------------------------------------------

[TYPE] PickedBox
Full Name: Autodesk.Revit.UI.Selection.PickedBox
Description: A class that contains two XYZ points representing the pick box on the screen.

  PROPERTIES:
    Max
      Description: Maximum coordinates (upper-right-front corner of the pick box).
    Min
      Description: Minimum coordinates (lower-left-rear corner of the pick box).

--------------------------------------------------------------------------------

[TYPE] SelectableInViewFilter
Full Name: Autodesk.Revit.UI.Selection.SelectableInViewFilter
Description: A filter that passes elements that are selectable in the given view.
Remarks: This filter is a slow filter. Slow filters require that the Element be obtained and expanded in memory first. Thus it is preferable to couple this filter with at least one ElementQuickFilter, which should minimize the number of Elements that are expanded. This filter is designed to operate on a list of elements visible in the given view. This can be obtained from a FilteredElementCollector constructed with the view id. This filter may not correctly restrict elements which are not a part of the visible elements of the view.

  METHODS:
    SelectableInViewFilter(Document document, ElementId viewId, Boolean inverted)
      Description: Constructs a new instance of an SelectableInViewFilter, with the option to pass all non-selectable elements.
    SelectableInViewFilter(Document document, ElementId viewId)
      Description: Constructs a new instance of an SelectableInViewFilter.

--------------------------------------------------------------------------------

[TYPE] Selection
Full Name: Autodesk.Revit.UI.Selection.Selection
Description: Contains the current user selection of elements within the project.
Remarks: The Selection object is used to retrieve the current user selected elements when an external API command is executed.

  PROPERTIES:
    IsValidObject
      Description: Specifies whether the .NET object represents a valid Revit entity.

  METHODS:
    SetReferences(IList<Reference> references)
      Description: Selects the references. The references can be an element or a subelement in the host or a linked document.
    GetReferences()
      Description: Returns the references that are currently selected.
    GetElementIds()
      Description: Returns the ids of the elements that are currently selected within the project. The selection may not be complete. See GetReferences for more options.
    SetElementIds(ICollection<ElementId> elementIds)
      Description: Selects the elements.
    PickElementsByRectangle(ISelectionFilter selectionFilter, String statusPrompt)
      Description: Prompts the user to select multiple elements by drawing a rectangle which pass a customer filter while showing a custom status prompt string.
    PickElementsByRectangle(ISelectionFilter selectionFilter)
      Description: Prompts the user to select multiple elements by drawing a rectangle which pass a customer filter.
    PickElementsByRectangle(String statusPrompt)
      Description: Prompts the user to select multiple elements by drawing a rectangle while showing a custom status prompt string.
    PickElementsByRectangle()
      Description: Prompts the user to select multiple elements by drawing a rectangle.
    PickBox(PickBoxStyle style, String statusPrompt)
      Description: Invokes a general purpose two-click editor that lets the user to specify a rectangular area on the screen.
    PickBox(PickBoxStyle style)
      Description: Invokes a general purpose two-click editor that lets the user to specify a rectangular area on the screen.
    PickPoint(ObjectSnapTypes snapSettings, String statusPrompt)
      Description: Prompts the user to pick a point on the active work plane using specified snap settings while showing a custom status prompt string.
    PickPoint(String statusPrompt)
      Description: Prompts the user to pick a point on the active work plane while showing a custom status prompt string.
    PickPoint(ObjectSnapTypes snapSettings)
      Description: Prompts the user to pick a point on the active work plane using specified snap settings.
    PickPoint()
      Description: Prompts the user to pick a point on the active work plane.
    PickObjects(ObjectType objectType, ISelectionFilter selectionFilter, String statusPrompt, IList<Reference> pPreSelected)
      Description: Prompts the user to select multiple objects which pass a custom filter while showing a custom status prompt string. A preselected set of objects may be supplied and will be selected at the start of the selection.
    PickObjects(ObjectType objectType, ISelectionFilter selectionFilter, String statusPrompt)
      Description: Prompts the user to select multiple objects which pass a custom filter while showing a custom status prompt string.
    PickObjects(ObjectType objectType, ISelectionFilter selectionFilter)
      Description: Prompts the user to select multiple objects which pass a customer filter.
    PickObjects(ObjectType objectType, String statusPrompt)
      Description: Prompts the user to select multiple objects while showing a custom status prompt string.
    PickObjects(ObjectType objectType)
      Description: Prompts the user to select multiple objects.
    PickObject(ObjectType objectType, ISelectionFilter selectionFilter, String statusPrompt)
      Description: Prompts the user to select one object which passes a custom filter while showing a custom status prompt string.
    PickObject(ObjectType objectType, ISelectionFilter selectionFilter)
      Description: Prompts the user to select one object which passes a custom filter.
    PickObject(ObjectType objectType, String statusPrompt)
      Description: Prompts the user to select one object while showing a custom status prompt string.
    PickObject(ObjectType objectType)
      Description: Prompts the user to select one object.

--------------------------------------------------------------------------------
