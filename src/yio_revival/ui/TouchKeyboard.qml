import QtQuick 2.15
import QtQuick.Layouts 1.15

// Reusable slide-up / hideable QWERTY on-screen keyboard for YIO Remote v1 (480x800).
// Works automatically with any focused TextField/TextInput across Notes, YT Music, Wi-Fi, and Setup.
Item {
    id: kbRoot

    property var targetItem: null
    property bool userHidden: false
    property bool shifted: false
    property bool symbols: false
    property color accentColor: "#38bdf8"

    readonly property bool hasTextTarget: targetItem !== null && targetItem !== undefined && typeof targetItem.insert === "function" && typeof targetItem.cursorPosition === "number"
    readonly property bool isOpen: hasTextTarget && !userHidden

    onTargetItemChanged: {
        if (hasTextTarget) {
            userHidden = false
        }
    }

    function pressChar(ch) {
        if (!hasTextTarget) return
        bridge.haptic("click")
        var pos = targetItem.cursorPosition
        targetItem.insert(pos, ch)
        if (shifted) shifted = false
    }

    function pressBackspace() {
        if (!hasTextTarget) return
        bridge.haptic("click")
        var pos = targetItem.cursorPosition
        if (pos > 0) {
            targetItem.remove(pos - 1, pos)
        }
    }

    function pressEnter() {
        if (!hasTextTarget) return
        bridge.haptic("bump")
        if (typeof targetItem.accepted === "function") {
            targetItem.accepted()
        }
        userHidden = true
    }

    readonly property var row1Alpha: ["q", "w", "e", "r", "t", "y", "u", "i", "o", "p"]
    readonly property var row2Alpha: ["a", "s", "d", "f", "g", "h", "j", "k", "l"]
    readonly property var row3Alpha: ["z", "x", "c", "v", "b", "n", "m"]

    readonly property var row1Sym: ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0"]
    readonly property var row2Sym: ["@", "#", "$", "%", "&", "-", "_", "+", "(", ")"]
    readonly property var row3Sym: [".", ",", ":", ";", "!", "?", "/"]

    // Compact reopen pill when user hid the keyboard while an input is still focused
    Rectangle {
        visible: kbRoot.hasTextTarget && kbRoot.userHidden
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.rightMargin: 12
        anchors.bottomMargin: 82
        width: 96
        height: 36
        radius: 18
        color: "#1c2230"
        border.color: kbRoot.accentColor
        z: 2

        Row {
            anchors.centerIn: parent
            spacing: 6
            MaterialIcon { anchors.verticalCenter: parent.verticalCenter; name: "keyboard"; size: 20; color: "#ffffff" }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: "Keys"
                color: "#ffffff"
                font.pixelSize: 13
                font.weight: Font.DemiBold
            }
        }
        MouseArea {
            anchors.fill: parent
            onClicked: {
                bridge.haptic("click")
                kbRoot.userHidden = false
            }
        }
    }

    // Main QWERTY Keyboard Panel
    Rectangle {
        id: panel
        visible: kbRoot.isOpen
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        height: 256
        color: "#0d1017"
        border.color: "#262d3d"
        border.width: 1

        // Absorb all touches on keyboard background/gaps so nothing underneath is ever clicked
        MouseArea { anchors.fill: parent }

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 6
            spacing: 6

            // Top bar with live field preview + Hide button
            RowLayout {
                Layout.fillWidth: true
                Layout.preferredHeight: 30
                spacing: 6

                Text {
                    text: kbRoot.hasTextTarget ? (kbRoot.targetItem.placeholderText || "Type text...") : ""
                    color: "#8891a2"
                    font.pixelSize: 12
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                    Layout.leftMargin: 6
                }

                Rectangle {
                    width: 78; height: 28; radius: 10
                    color: "#1e2433"; border.color: "#334155"
                    Row {
                        anchors.centerIn: parent; spacing: 2
                        MaterialIcon { anchors.verticalCenter: parent.verticalCenter; name: "expand_more"; size: 20; color: "#e2e8f0" }
                        Text { anchors.verticalCenter: parent.verticalCenter; text: "Hide"; color: "#e2e8f0"; font.pixelSize: 12; font.weight: Font.DemiBold }
                    }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: {
                            bridge.haptic("click")
                            kbRoot.userHidden = true
                        }
                    }
                }
            }

            // Row 1
            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 4
                Repeater {
                    model: kbRoot.symbols ? kbRoot.row1Sym : kbRoot.row1Alpha
                    delegate: Rectangle {
                        Layout.fillWidth: true; Layout.fillHeight: true; radius: 8
                        color: k1Ma.pressed ? kbRoot.accentColor : "#1c2230"
                        property string ch: (!kbRoot.symbols && kbRoot.shifted) ? modelData.toUpperCase() : modelData
                        Text { anchors.centerIn: parent; text: parent.ch; color: k1Ma.pressed ? "#0b0e14" : "#ffffff"; font.pixelSize: 16; font.weight: Font.Medium }
                        MouseArea { id: k1Ma; anchors.fill: parent; onClicked: kbRoot.pressChar(parent.ch) }
                    }
                }
            }

            // Row 2
            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.leftMargin: kbRoot.symbols ? 0 : 12
                Layout.rightMargin: kbRoot.symbols ? 0 : 12
                spacing: 4
                Repeater {
                    model: kbRoot.symbols ? kbRoot.row2Sym : kbRoot.row2Alpha
                    delegate: Rectangle {
                        Layout.fillWidth: true; Layout.fillHeight: true; radius: 8
                        color: k2Ma.pressed ? kbRoot.accentColor : "#1c2230"
                        property string ch: (!kbRoot.symbols && kbRoot.shifted) ? modelData.toUpperCase() : modelData
                        Text { anchors.centerIn: parent; text: parent.ch; color: k2Ma.pressed ? "#0b0e14" : "#ffffff"; font.pixelSize: 16; font.weight: Font.Medium }
                        MouseArea { id: k2Ma; anchors.fill: parent; onClicked: kbRoot.pressChar(parent.ch) }
                    }
                }
            }

            // Row 3 (Shift + Keys + Backspace)
            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 4

                Rectangle {
                    Layout.preferredWidth: 54; Layout.fillHeight: true; radius: 8
                    color: (!kbRoot.symbols && kbRoot.shifted) ? kbRoot.accentColor : "#262d3d"
                    Text {
                        visible: kbRoot.symbols
                        anchors.centerIn: parent
                        text: "#"
                        color: "#ffffff"
                        font.pixelSize: 16; font.weight: Font.Bold
                    }
                    MaterialIcon {
                        visible: !kbRoot.symbols
                        anchors.centerIn: parent
                        name: "shift"; size: 22
                        color: kbRoot.shifted ? "#0b0e14" : "#ffffff"
                    }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: {
                            bridge.haptic("click")
                            if (!kbRoot.symbols) kbRoot.shifted = !kbRoot.shifted
                        }
                    }
                }

                Repeater {
                    model: kbRoot.symbols ? kbRoot.row3Sym : kbRoot.row3Alpha
                    delegate: Rectangle {
                        Layout.fillWidth: true; Layout.fillHeight: true; radius: 8
                        color: k3Ma.pressed ? kbRoot.accentColor : "#1c2230"
                        property string ch: (!kbRoot.symbols && kbRoot.shifted) ? modelData.toUpperCase() : modelData
                        Text { anchors.centerIn: parent; text: parent.ch; color: k3Ma.pressed ? "#0b0e14" : "#ffffff"; font.pixelSize: 16; font.weight: Font.Medium }
                        MouseArea { id: k3Ma; anchors.fill: parent; onClicked: kbRoot.pressChar(parent.ch) }
                    }
                }

                Rectangle {
                    Layout.preferredWidth: 56; Layout.fillHeight: true; radius: 8
                    color: bkMa.pressed ? "#ef4444" : "#262d3d"
                    MaterialIcon { anchors.centerIn: parent; name: "backspace"; size: 22; color: "#ffffff" }
                    MouseArea { id: bkMa; anchors.fill: parent; onClicked: kbRoot.pressBackspace() }
                }
            }

            // Row 4 (123/abc + @ + Space + . + Enter)
            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 4

                Rectangle {
                    Layout.preferredWidth: 66; Layout.fillHeight: true; radius: 8
                    color: kbRoot.symbols ? kbRoot.accentColor : "#262d3d"
                    Text { anchors.centerIn: parent; text: kbRoot.symbols ? "abc" : "123"; color: kbRoot.symbols ? "#0b0e14" : "#ffffff"; font.pixelSize: 13; font.weight: Font.Bold }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: {
                            bridge.haptic("click")
                            kbRoot.symbols = !kbRoot.symbols
                        }
                    }
                }

                Rectangle {
                    Layout.preferredWidth: 42; Layout.fillHeight: true; radius: 8
                    color: atMa.pressed ? kbRoot.accentColor : "#1c2230"
                    Text { anchors.centerIn: parent; text: "@"; color: atMa.pressed ? "#0b0e14" : "#ffffff"; font.pixelSize: 15 }
                    MouseArea { id: atMa; anchors.fill: parent; onClicked: kbRoot.pressChar("@") }
                }

                Rectangle {
                    Layout.fillWidth: true; Layout.fillHeight: true; radius: 8
                    color: spMa.pressed ? kbRoot.accentColor : "#1c2230"
                    Text { anchors.centerIn: parent; text: "space"; color: spMa.pressed ? "#0b0e14" : "#94a3b8"; font.pixelSize: 13 }
                    MouseArea { id: spMa; anchors.fill: parent; onClicked: kbRoot.pressChar(" ") }
                }

                Rectangle {
                    Layout.preferredWidth: 42; Layout.fillHeight: true; radius: 8
                    color: dotMa.pressed ? kbRoot.accentColor : "#1c2230"
                    Text { anchors.centerIn: parent; text: "."; color: dotMa.pressed ? "#0b0e14" : "#ffffff"; font.pixelSize: 18; font.weight: Font.Bold }
                    MouseArea { id: dotMa; anchors.fill: parent; onClicked: kbRoot.pressChar(".") }
                }

                Rectangle {
                    Layout.preferredWidth: 74; Layout.fillHeight: true; radius: 8
                    color: kbRoot.accentColor
                    Row {
                        anchors.centerIn: parent; spacing: 4
                        MaterialIcon { anchors.verticalCenter: parent.verticalCenter; name: "check"; size: 18; color: "#0b0e14" }
                        Text { anchors.verticalCenter: parent.verticalCenter; text: "Done"; color: "#0b0e14"; font.pixelSize: 13; font.weight: Font.Bold }
                    }
                    MouseArea { anchors.fill: parent; onClicked: kbRoot.pressEnter() }
                }
            }
        }
    }
}
