// Shared chrome for every right-side module: hover wash, uniform padding,
// optional click and wheel. Text wider than `maximumWidth` is elided.
import QtQuick
import QtQuick.Layouts

Item {
    id: root

    property string text: ""
    property color color: Theme.fg
    property bool bold: false
    property real maximumWidth: Infinity
    property bool clickable: false
    property alias acceptedButtons: mouse.acceptedButtons
    signal clicked(var mouseEvent)
    signal wheel(var wheelEvent)

    visible: text !== ""
    Layout.fillHeight: true
    implicitWidth: visible ? Math.min(maximumWidth, label.implicitWidth + 20) : 0

    Rectangle {
        anchors.fill: parent
        color: (root.clickable && mouse.containsMouse) ? Theme.panel : "transparent"

        // Covers both the hover wash and a theme flip, which is why every
        // color in this package animates rather than snapping.
        Behavior on color { ColorAnimation { duration: 140; easing.type: Easing.OutCubic } }
    }

    Text {
        id: label
        anchors.centerIn: parent
        width: Math.min(implicitWidth, root.width - 20)
        text: root.text
        color: root.color
        font.family: Theme.fontFamily
        font.pixelSize: Theme.fontSize
        font.bold: root.bold
        elide: Text.ElideRight

        Behavior on color { ColorAnimation { duration: 140; easing.type: Easing.OutCubic } }
    }

    MouseArea {
        id: mouse
        anchors.fill: parent
        enabled: root.clickable
        hoverEnabled: root.clickable
        onClicked: mouseEvent => root.clicked(mouseEvent)
        onWheel: wheelEvent => root.wheel(wheelEvent)
    }
}
