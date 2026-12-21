import QtQuick 2.15
import "MaterialIcons.js" as Icons

// Lightweight Material You vector icon — shares one .pragma library path table in RAM,
// rasterizes at native 1x size, cached & async for snappy Pi Zero W software rendering.
Item {
    id: iconRoot
    property string name: "apps"
    property int size: 22
    property color color: "#ffffff"

    implicitWidth: size
    implicitHeight: size
    width: size
    height: size

    Image {
        anchors.fill: parent
        sourceSize.width: iconRoot.size
        sourceSize.height: iconRoot.size
        cache: true
        asynchronous: true
        smooth: false
        source: Icons.svgUri(iconRoot.name, iconRoot.color)
    }
}
