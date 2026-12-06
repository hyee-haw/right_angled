# Blender Add-on: Right-Angled Node Connection

![RIGHT-ANGLED](images/RIGHT_ANGLED_1920x1080.png)

## Overview

This Blender add-on provides tools for creating right-angled connections between nodes.
It includes the following features:

- Right-Angle Connection
- Curve to Lines
- Set Uniform Node Width
- Align Selected Nodes
- Set Consistent Spacing Between Selected Nodes

This might be useful for people who prefer right-angled wiring connections,
such as electrical schematic design engineers.

![Sample_Node](images/Sample_Node_1920x1080.png)

## Requirements

Blender 4.4 or newer.

Linux and macOS have not been tested by the maintainers.
If you encounter problems on these platforms,
please [report an issue](https://github.com/hyee-haw/right_angled/issues).
New Blender releases will be tested after release, and issues found will be
addressed.

## Usage

### Right-Angle Connection

Adjusts the positions of selected nodes relative to the active node
so that their connecting lines form straight horizontal segments.
However, if both ends of a connection are Reroute nodes,
the result may instead become a vertical line.

The active node stays fixed. A selected Frame and all its descendants move as
one group, even when its children are not selected. If the active node is
inside a selected Frame, the whole Frame stays fixed. When selected Frames are
nested, the outermost selected Frame is the group. Connections within a group
are left unchanged, and connections to unselected external nodes are ignored.

Connections between selected nodes and groups in the active node's connected
group are considered together, including branches and cycles. A selected Frame
can also move horizontally to align a Reroute inside it with an external
Reroute. Multi-input connections are excluded with a warning. Other selected
groups retain the existing Reroute horizontalization behavior, limited to
selected Reroutes outside selected Frames.

If a group containing a selected Frame cannot align every connection, the
operation prioritizes connections with the smallest initial alignment gap and
warns about the others. The gap is the vertical difference, or the smaller
horizontal or vertical difference for two Reroutes. Without a selected Frame
in the active group, a
conflict cancels the operation without moving nodes, as before. If the
orientation search reaches its limit, the operation also cancels without
moving nodes. The orientation search favors smaller total node movement.
Blender can recalculate socket positions after movement, so small alignment
differences may remain after redraw.

![Right-Angle Connection](images/Right-Angle_Connection_1920x1080.png)

### Curve to Lines

Hold Shift+Ctrl+Alt and drag with the right mouse button across node links.
Alternatively, enable **Curve to Lines** in the Right-Angled sidebar and then
right-drag across the links. The button resets when the mouse is released;
press it again or press Esc to cancel.
The enabled shortcut can also be viewed and changed below the sidebar button.
While its modifier keys are held, the sidebar button shows a pressed state.
The indicator follows right-mouse shortcuts using Shift, Ctrl, Alt, or OS key
modifiers; other shortcut types are not previewed before activation.

Crossed links are converted into horizontal and vertical segments using
Reroute nodes, regardless of node selection. Existing Reroute nodes may move,
which can also change the appearance of other connected links. A connection
that is already horizontal or vertical is left unchanged, except when it is
part of a selected branching group or a Reroute chain being adjusted.

The add-on approximates Blender's standard Reroute gesture hit testing without
changing links during detection. The exact result may differ in some layouts
or Blender versions. Multi-input connection order and link mute states are
preserved. Cyclic selected Reroute chains are reported and not converted.
Non-normalized multi-input link orders also prevent conversion.

### Horizontalize Reroutes

Added in 1.0.6.
Straightens Reroute nodes connected to regular nodes so they align horizontally.

![Horizontalize_Reroutes](images/Horizontalize_Reroutes_1920x1080.png)

### Set Uniform Node Width

Sets the width of all selected nodes to the same value.
Nodes whose width cannot be changed, such as Reroute or Frame nodes, are ignored.

![Set Uniform Node Width](images/Set_Uniform_Node_Width_1920x1080.png)

### Align Selected Nodes

Aligns the edges of the selected nodes with the active node.

Each node position is based on its top-left corner.
For best results,
use "Align-Left" to align the x-coordinates and "Align-Top" to align the y-coordinates.

![Align Selected Nodes](images/Align_Selected_Nodes_1920x1080.png)

### Set Consistent Spacing Between Selected Nodes

Adjusts the selected nodes, excluding the active node,
so that the gap between neighboring nodes remains a constant value.

Spacing is applied wherever node positions differ.
Nodes with the same x-coordinate are aligned vertically,
while nodes with the same y-coordinate are aligned horizontally.

![Set Consistent Spacing](images/Set_Consistent_Spacing_1920x1080.png)

### Preferences

Several settings are available under Edit > Preferences... > Add-ons.

- You can configure the shortcut key used to open the pop-up menu,
  or disable the shortcut entirely.
- You can configure or disable the Curve to Lines shortcut.
- You can hide the Node Editor's side panel.

![Preference_Popup](images/Preference_Popup_1920x1080.png)

## Limitations

At present, the Blender Python API does not provide a way to retrieve the
location of a node socket.
For this reason, the add-on uses a nonstandard, tricky approach to obtain it.
This depends on Blender's internal memory layout and may crash Blender on
untested versions or platforms.

The values obtained this way appear to be rounded at some stage.
As a result, connection lines do not always align perfectly horizontally,
and moving nodes may introduce additional misalignment.

![Change_Resolution_Scale](images/Change_Resolution_Scale_1920x1080.png)

Blender's internal layout calculations depend on the display DPI and the following interface settings:

- Display DPI
- Preferences > Interface > Display > Resolution Scale
- Preferences > Interface > Display > Line Width

Changing these values affects the height of regular nodes and the position of each socket. As a result, Reroute nodes placed directly next to sockets may shift out of alignment.

## Reference

[Blender Extensions](https://extensions.blender.org/) -
[Node Align (节点对齐)](https://extensions.blender.org/add-ons/node-align/)
: How to get the location of a node sockets.

## Author

Hyee Haw ([X: @hyee_haw](https://x.com/hyee_haw))

## License

This project is licensed under the GNU General Public License v3.0 or later.
See the [LICENSE](LICENSE) file for details.

Copyright (C) 2026 Hyee Haw

