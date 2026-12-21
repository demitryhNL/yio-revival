import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import QtQuick.Window 2.15

Window {
    id: root
    width: 480
    height: 800
    visible: true
    color: "#111318"
    title: "YIO Remote v1"

    property int currentTab: 0 // 0=Lights, 1=TV, 2=Apps, 3=Setup
    property var activeRoom: null
    property var activeAppSlot: null
    property string activeLocalAppQml: ""
    property string activeLocalAppTitle: ""
    property bool showPinModal: false
    property string pinEntry: ""
    property bool showWifiModal: false
    property string selectedWifiSsid: ""
    property string wifiPassword: ""
    property string clockText: Qt.formatTime(new Date(), "HH:mm")

    readonly property var colorSwatches: [
        "#ff9d3b", "#ffbd59", "#ffe1a8", "#f5f7ff", "#64a8ff", "#b57cff",
        "#ff6b8b", "#ff784f", "#5ce69a", "#38d9c0", "#3b6dff", "#ff5e62"
    ]

    Timer {
        interval: 10000
        running: true
        repeat: true
        onTriggered: root.clockText = Qt.formatTime(new Date(), "HH:mm")
    }

    // Desktop keyboard shortcuts emulating the 13 physical MCP23017 buttons
    Item {
        anchors.fill: parent
        focus: true
        Keys.onPressed: {
            if (event.key === Qt.Key_Up)           bridge.simulateButton("DPAD_UP", false)
            else if (event.key === Qt.Key_Down)    bridge.simulateButton("DPAD_DOWN", false)
            else if (event.key === Qt.Key_Left)    bridge.simulateButton("DPAD_LEFT", false)
            else if (event.key === Qt.Key_Right)   bridge.simulateButton("DPAD_RIGHT", false)
            else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) bridge.simulateButton("DPAD_MIDDLE", false)
            else if (event.key === Qt.Key_Escape || event.key === Qt.Key_Backspace) bridge.simulateButton("TOP_LEFT", false)
            else if (event.key === Qt.Key_H)       bridge.simulateButton("TOP_RIGHT", false)
            else if (event.key === Qt.Key_Plus || event.key === Qt.Key_Equal) bridge.simulateButton("VOLUME_UP", false)
            else if (event.key === Qt.Key_Minus)   bridge.simulateButton("VOLUME_DOWN", false)
            else if (event.key === Qt.Key_Space)   bridge.simulateButton("BOTTOM_LEFT", false)
            else if (event.key === Qt.Key_M)       bridge.simulateButton("BOTTOM_RIGHT", false)
            else if (event.key === Qt.Key_P)       bridge.simulateButton("TOP_LEFT", true)
        }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        // =====================================================================
        // STATUS BAR
        // =====================================================================
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 46
            color: "#0e1015"

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 18
                anchors.rightMargin: 18

                Text {
                    text: root.clockText
                    color: "#eef1f6"
                    font.pixelSize: 18
                    font.weight: Font.DemiBold
                }

                Item { Layout.fillWidth: true }

                Rectangle {
                    width: 10; height: 10; radius: 5
                    color: bridge.state.hueConnected ? "#34d399" : "#ef4444"
                }
                Text { text: "Hue"; color: "#9aa3b2"; font.pixelSize: 13 }

                Rectangle {
                    Layout.leftMargin: 8
                    width: 10; height: 10; radius: 5
                    color: bridge.state.tvConnected ? "#38bdf8" : "#64748b"
                }
                Text { text: "TV"; color: "#9aa3b2"; font.pixelSize: 13 }

                Text {
                    Layout.leftMargin: 12
                    text: (bridge.state.batteryCharging ? "⚡ " : "") + bridge.state.batteryPct + "%"
                    color: bridge.state.batteryPct <= 15 ? "#f87171" : "#eef1f6"
                    font.pixelSize: 15
                    font.weight: Font.Medium
                }
            }

            Rectangle {
                anchors.bottom: parent.bottom
                width: parent.width; height: 1
                color: "#1e222c"
            }
        }

        // =====================================================================
        // MAIN PAGE STACK
        // =====================================================================
        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true

            // -----------------------------------------------------------------
            // TAB 0: LIGHTS (Google Home style rounded drag-to-dim pills)
            // -----------------------------------------------------------------
            Flickable {
                anchors.fill: parent
                anchors.margins: 16
                visible: root.currentTab === 0
                contentWidth: width
                contentHeight: lightsCol.implicitHeight + 16
                boundsBehavior: Flickable.StopAtBounds

                ColumnLayout {
                    id: lightsCol
                    width: parent.width
                    spacing: 14

                    RowLayout {
                        Layout.fillWidth: true
                        Text {
                            text: "HUE ROOMS"
                            color: "#8e97a8"
                            font.pixelSize: 13
                            font.letterSpacing: 1.2
                            font.weight: Font.DemiBold
                        }
                        Item { Layout.fillWidth: true }
                        Text {
                            text: "Tap or drag"
                            color: "#6b7485"
                            font.pixelSize: 13
                        }
                    }

                    // Empty state when not paired yet
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 110
                        radius: 22
                        color: "#1a1d25"
                        border.color: "#2b303d"
                        visible: (bridge.state.rooms || []).length === 0

                        ColumnLayout {
                            anchors.centerIn: parent
                            spacing: 8
                            Text {
                                text: "No Hue Bridge paired yet"
                                color: "#eef1f6"
                                font.pixelSize: 16
                                Layout.alignment: Qt.AlignHCenter
                            }
                            Button {
                                text: "Open Setup to Pair Hue"
                                Layout.alignment: Qt.AlignHCenter
                                onClicked: root.currentTab = 3
                            }
                        }
                    }

                    // 2-Column Google-Home Pill Grid
                    GridLayout {
                        Layout.fillWidth: true
                        columns: 2
                        columnSpacing: 12
                        rowSpacing: 12

                        Repeater {
                            model: bridge.state.rooms || []

                            delegate: Rectangle {
                                id: pill
                                Layout.fillWidth: true
                                Layout.preferredHeight: 124
                                radius: 24
                                clip: true
                                color: modelData.on ? "#22252e" : "#181a21"
                                border.width: 1.5
                                border.color: modelData.on ? Qt.rgba(Qt.color(modelData.colorHex).r, Qt.color(modelData.colorHex).g, Qt.color(modelData.colorHex).b, 0.55) : "#262a34"

                                property int localBri: modelData.brightness
                                property bool dragging: false

                                Connections {
                                    target: bridge
                                    function onStateChanged() {
                                        if (!pill.dragging) pill.localBri = modelData.brightness
                                    }
                                }

                                // Live brightness fill bar
                                Rectangle {
                                    anchors.top: parent.top
                                    anchors.bottom: parent.bottom
                                    anchors.left: parent.left
                                    width: modelData.on ? parent.width * (pill.localBri / 100.0) : 0
                                    color: Qt.rgba(Qt.color(modelData.colorHex).r, Qt.color(modelData.colorHex).g, Qt.color(modelData.colorHex).b, 0.34)
                                }

                                // Drag-to-dim & tap-to-toggle interaction
                                MouseArea {
                                    anchors.fill: parent
                                    property real pressX: 0
                                    property real lastSentMs: 0

                                    onPressed: {
                                        pressX = mouse.x
                                        pill.dragging = false
                                    }
                                    onPositionChanged: {
                                        if (Math.abs(mouse.x - pressX) > 10) {
                                            pill.dragging = true
                                        }
                                        if (pill.dragging) {
                                            var pct = Math.max(1, Math.min(100, Math.round((mouse.x / pill.width) * 100)))
                                            pill.localBri = pct
                                            var now = Date.now()
                                            if (now - lastSentMs > 120) {
                                                lastSentMs = now
                                                bridge.setRoomBrightness(modelData.groupedLightId, pct)
                                            }
                                        }
                                    }
                                    onReleased: {
                                        if (pill.dragging) {
                                            bridge.setRoomBrightness(modelData.groupedLightId, pill.localBri)
                                            pill.dragging = false
                                        } else {
                                            bridge.toggleRoom(modelData.groupedLightId)
                                        }
                                    }
                                }

                                ColumnLayout {
                                    anchors.fill: parent
                                    anchors.margins: 14
                                    spacing: 4

                                    RowLayout {
                                        Layout.fillWidth: true
                                        Text {
                                            text: modelData.icon
                                            font.pixelSize: 24
                                        }
                                        Item { Layout.fillWidth: true }
                                        Rectangle {
                                            width: 34; height: 28; radius: 10
                                            color: "#22ffffff"
                                            Text {
                                                anchors.centerIn: parent
                                                text: "⋯"
                                                color: "#eef1f6"
                                                font.pixelSize: 18
                                            }
                                            MouseArea {
                                                anchors.fill: parent
                                                onClicked: root.activeRoom = modelData
                                            }
                                        }
                                    }

                                    Item { Layout.fillHeight: true }

                                    Text {
                                        text: modelData.name
                                        color: "#ffffff"
                                        font.pixelSize: 16
                                        font.weight: Font.DemiBold
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                    Text {
                                        text: modelData.on ? (pill.localBri + "%") : "Off"
                                        color: modelData.on ? "#d8dee9" : "#6f7787"
                                        font.pixelSize: 14
                                    }
                                }
                            }
                        }
                    }

                    // Quick Scenes / Macros
                    Text {
                        Layout.topMargin: 6
                        text: "QUICK SCENES"
                        color: "#8e97a8"
                        font.pixelSize: 13
                        font.letterSpacing: 1.2
                        font.weight: Font.DemiBold
                    }

                    GridLayout {
                        Layout.fillWidth: true
                        columns: 2
                        columnSpacing: 12
                        rowSpacing: 12

                        Repeater {
                            model: [
                                { id: "movie",   icon: "🎬", title: "Movie Mode", sub: "TV + 15%" },
                                { id: "bright",  icon: "☀️", title: "Bright",     sub: "All 100%" },
                                { id: "relax",   icon: "🕯️", title: "Relax",      sub: "Warm 45%" },
                                { id: "all_off", icon: "🌙", title: "All Off",    sub: "Lights out" }
                            ]
                            delegate: Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 74
                                radius: 20
                                color: macroMouse.pressed ? "#2a303f" : "#1c202a"
                                border.color: "#2a2f3d"
                                RowLayout {
                                    anchors.fill: parent
                                    anchors.margins: 14
                                    spacing: 12
                                    Text { text: modelData.icon; font.pixelSize: 22 }
                                    ColumnLayout {
                                        spacing: 1
                                        Text { text: modelData.title; color: "#ffffff"; font.pixelSize: 15; font.weight: Font.Medium }
                                        Text { text: modelData.sub; color: "#8891a2"; font.pixelSize: 13 }
                                    }
                                }
                                MouseArea {
                                    id: macroMouse
                                    anchors.fill: parent
                                    onClicked: bridge.runMacro(modelData.id)
                                }
                            }
                        }
                    }
                }
            }

            // -----------------------------------------------------------------
            // TAB 1: ANDROID TV & APPS
            // -----------------------------------------------------------------
            Flickable {
                anchors.fill: parent
                anchors.margins: 16
                visible: root.currentTab === 1
                contentWidth: width
                contentHeight: tvCol.implicitHeight + 16
                boundsBehavior: Flickable.StopAtBounds

                ColumnLayout {
                    id: tvCol
                    width: parent.width
                    spacing: 14

                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 138
                        radius: 24
                        color: "#1c202a"
                        border.color: "#2a2f3d"

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 16
                            spacing: 12

                            RowLayout {
                                Layout.fillWidth: true
                                ColumnLayout {
                                    spacing: 2
                                    Text { text: bridge.state.tvName || "Android TV"; color: "#ffffff"; font.pixelSize: 18; font.weight: Font.DemiBold }
                                    Text {
                                        text: bridge.state.tvPowerOn ? ("On • " + bridge.state.tvCurrentApp) : "Standby"
                                        color: bridge.state.tvPowerOn ? "#38bdf8" : "#8891a2"
                                        font.pixelSize: 14
                                    }
                                }
                                Item { Layout.fillWidth: true }
                                Rectangle {
                                    width: 96; height: 42; radius: 14
                                    color: pwrMa.pressed ? "#3b4254" : "#2b3140"
                                    Text { anchors.centerIn: parent; text: "⏻ Power"; color: "#ffffff"; font.pixelSize: 14; font.weight: Font.Medium }
                                    MouseArea { id: pwrMa; anchors.fill: parent; onClicked: bridge.sendTvKey("POWER") }
                                }
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 10
                                Rectangle {
                                    width: 48; height: 40; radius: 12; color: "#2b3140"
                                    Text { anchors.centerIn: parent; text: bridge.state.tvMuted ? "🔇" : "🔊"; font.pixelSize: 16 }
                                    MouseArea { anchors.fill: parent; onClicked: bridge.sendTvKey("MUTE") }
                                }
                                Rectangle {
                                    width: 48; height: 40; radius: 12; color: "#2b3140"
                                    Text { anchors.centerIn: parent; text: "−"; color: "#fff"; font.pixelSize: 20; font.weight: Font.Bold }
                                    MouseArea { anchors.fill: parent; onClicked: bridge.sendTvKey("VOLUME_DOWN") }
                                }
                                Rectangle {
                                    Layout.fillWidth: true; height: 10; radius: 5; color: "#2b3140"
                                    Rectangle {
                                        width: parent.width * ((bridge.state.tvMuted ? 0 : bridge.state.tvVolume) / 100.0)
                                        height: parent.height; radius: 5; color: "#38bdf8"
                                    }
                                }
                                Rectangle {
                                    width: 48; height: 40; radius: 12; color: "#2b3140"
                                    Text { anchors.centerIn: parent; text: "+"; color: "#fff"; font.pixelSize: 20; font.weight: Font.Bold }
                                    MouseArea { anchors.fill: parent; onClicked: bridge.sendTvKey("VOLUME_UP") }
                                }
                            }
                        }
                    }

                    Text {
                        text: "LAUNCH APP"
                        color: "#8e97a8"
                        font.pixelSize: 13
                        font.letterSpacing: 1.2
                        font.weight: Font.DemiBold
                    }

                    GridLayout {
                        Layout.fillWidth: true
                        columns: 2
                        columnSpacing: 12
                        rowSpacing: 12

                        Repeater {
                            model: bridge.state.tvApps || []
                            delegate: Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 82
                                radius: 22
                                color: tvAppMa.pressed ? "#2a3040" : "#1c202a"
                                border.color: Qt.rgba(Qt.color(modelData.accent).r, Qt.color(modelData.accent).g, Qt.color(modelData.accent).b, 0.45)

                                ColumnLayout {
                                    anchors.fill: parent
                                    anchors.margins: 16
                                    spacing: 2
                                    Text { text: modelData.name; color: modelData.accent; font.pixelSize: 17; font.weight: Font.Bold }
                                    Text { text: modelData.url === "HOME" ? "Home screen" : "Deep link"; color: "#8891a2"; font.pixelSize: 13 }
                                }
                                MouseArea {
                                    id: tvAppMa
                                    anchors.fill: parent
                                    onClicked: bridge.launchTvApp(modelData.name, modelData.url)
                                }
                            }
                        }
                    }
                }
            }

            // -----------------------------------------------------------------
            // TAB 2: LOCAL APPS (Extensible /apps directory)
            // -----------------------------------------------------------------
            Flickable {
                anchors.fill: parent
                anchors.margins: 16
                visible: root.currentTab === 2
                contentWidth: width
                contentHeight: appsCol.implicitHeight + 16
                boundsBehavior: Flickable.StopAtBounds

                ColumnLayout {
                    id: appsCol
                    width: parent.width
                    spacing: 14

                    RowLayout {
                        Layout.fillWidth: true
                        Text {
                            text: "LOCAL APPS"
                            color: "#8e97a8"
                            font.pixelSize: 13
                            font.letterSpacing: 1.2
                            font.weight: Font.DemiBold
                        }
                        Item { Layout.fillWidth: true }
                        Text { text: "/opt/yio/apps"; color: "#6b7485"; font.pixelSize: 13 }
                    }

                    GridLayout {
                        Layout.fillWidth: true
                        columns: 2
                        columnSpacing: 12
                        rowSpacing: 12

                        Repeater {
                            model: bridge.state.localApps || []
                            delegate: Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 136
                                radius: 24
                                color: appMa.pressed ? "#272d3d" : "#1c202a"
                                border.color: Qt.rgba(Qt.color(modelData.accentHex).r, Qt.color(modelData.accentHex).g, Qt.color(modelData.accentHex).b, 0.45)

                                ColumnLayout {
                                    anchors.fill: parent
                                    anchors.margins: 16
                                    spacing: 6
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Text { text: modelData.icon; font.pixelSize: 28 }
                                        Item { Layout.fillWidth: true }
                                        Rectangle {
                                            radius: 10
                                            color: modelData.status === "installed" ? "#1e3a2f" : "#282c38"
                                            implicitWidth: statusLbl.implicitWidth + 14
                                            implicitHeight: 24
                                            Text {
                                                id: statusLbl
                                                anchors.centerIn: parent
                                                text: modelData.status === "installed" ? "Ready" : "Slot"
                                                color: modelData.status === "installed" ? "#34d399" : "#9aa3b2"
                                                font.pixelSize: 12
                                            }
                                        }
                                    }
                                    Item { Layout.fillHeight: true }
                                    Text { text: modelData.name; color: "#ffffff"; font.pixelSize: 17; font.weight: Font.DemiBold }
                                    Text { text: modelData.subtitle; color: "#8891a2"; font.pixelSize: 13 }
                                }
                                MouseArea {
                                    id: appMa
                                    anchors.fill: parent
                                    onClicked: {
                                        if (modelData.status === "installed" && modelData.entryQml) {
                                            root.activeLocalAppTitle = modelData.name
                                            root.activeLocalAppQml = "file://" + modelData.entryQml
                                        } else {
                                            root.activeAppSlot = modelData
                                        }
                                    }
                                }
                            }
                        }
                    }

                    // Placeholder info card when tapping a reserved slot
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 112
                        radius: 20
                        color: "#181c26"
                        border.color: "#333a4c"
                        visible: root.activeAppSlot !== null

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 16
                            spacing: 6
                            RowLayout {
                                Layout.fillWidth: true
                                Text {
                                    text: root.activeAppSlot ? (root.activeAppSlot.icon + " " + root.activeAppSlot.name) : ""
                                    color: "#ffffff"; font.pixelSize: 16; font.weight: Font.DemiBold
                                }
                                Item { Layout.fillWidth: true }
                                Text {
                                    text: "✕"; color: "#9aa3b2"; font.pixelSize: 16
                                    MouseArea { anchors.fill: parent; onClicked: root.activeAppSlot = null }
                                }
                            }
                            Text {
                                text: "Reserved local mini-app slot — drop Main.qml here to activate."
                                color: "#a6b0c3"; font.pixelSize: 13; wrapMode: Text.WordWrap; Layout.fillWidth: true
                            }
                            Text {
                                text: root.activeAppSlot ? root.activeAppSlot.path : ""
                                color: "#6b7485"; font.pixelSize: 12; elide: Text.ElideMiddle; Layout.fillWidth: true
                            }
                        }
                    }
                }
            }

            // -----------------------------------------------------------------
            // TAB 3: SETUP & PAIRING (Hue Bridge + Android TV + Hardware)
            // -----------------------------------------------------------------
            Flickable {
                anchors.fill: parent
                anchors.margins: 16
                visible: root.currentTab === 3
                contentWidth: width
                contentHeight: setupCol.implicitHeight + 24
                boundsBehavior: Flickable.StopAtBounds

                ColumnLayout {
                    id: setupCol
                    width: parent.width
                    spacing: 14

                    // Status toast
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: statusText.implicitHeight + 20
                        radius: 16
                        color: "#1b2838"
                        border.color: "#38bdf8"
                        visible: (bridge.state.statusMessage || "").length > 0
                        Text {
                            id: statusText
                            anchors.fill: parent
                            anchors.margins: 10
                            text: bridge.state.statusMessage || ""
                            color: "#e0f2fe"
                            font.pixelSize: 13
                            wrapMode: Text.WordWrap
                        }
                    }

                    // Wi-Fi Network Card (NetworkManager / nmcli)
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 112
                        radius: 22
                        color: "#1c202a"
                        border.color: "#2a2f3d"

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 14
                            spacing: 8
                            RowLayout {
                                Layout.fillWidth: true
                                ColumnLayout {
                                    spacing: 2
                                    Text { text: "Wi-Fi Network"; color: "#ffffff"; font.pixelSize: 16; font.weight: Font.DemiBold }
                                    Text {
                                        text: (bridge.state.wifi && bridge.state.wifi.connected && bridge.state.wifi.ssid)
                                              ? (bridge.state.wifi.ssid + " • " + bridge.state.wifi.signal + "% • " + ((bridge.state.sysInfo && bridge.state.sysInfo.ipAddr) || ""))
                                              : "Not connected"
                                        color: (bridge.state.wifi && bridge.state.wifi.connected) ? "#34d399" : "#f59e0b"
                                        font.pixelSize: 13
                                        elide: Text.ElideRight
                                        Layout.maximumWidth: 270
                                    }
                                }
                                Item { Layout.fillWidth: true }
                                Button {
                                    text: "Networks"
                                    onClicked: {
                                        root.selectedWifiSsid = ""
                                        root.wifiPassword = ""
                                        root.showWifiModal = true
                                        bridge.scanWifi()
                                    }
                                }
                            }
                            Text {
                                text: "OTA SSH: ssh pi@" + ((bridge.state.sysInfo && bridge.state.sysInfo.hostname) || "yio") + ".local"
                                color: "#8891a2"
                                font.pixelSize: 12
                            }
                        }
                    }

                    // Hue Bridge Pairing Card
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 158
                        radius: 22
                        color: "#1c202a"
                        border.color: "#2a2f3d"

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 14
                            spacing: 10
                            Text { text: "Philips Hue Bridge (CLIP v2)"; color: "#ffffff"; font.pixelSize: 16; font.weight: Font.DemiBold }
                            TextField {
                                id: hueIpField
                                Layout.fillWidth: true
                                placeholderText: "Bridge IP (e.g. 192.168.1.42)"
                                text: bridge.state.hueBridgeIp || ""
                                color: "#ffffff"
                                background: Rectangle { radius: 12; color: "#12151c"; border.color: "#2e3545" }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 10
                                Button { Layout.fillWidth: true; text: "Discover"; onClicked: bridge.discoverHue() }
                                Button { Layout.fillWidth: true; text: "Pair (Link Btn)"; onClicked: bridge.pairHue(hueIpField.text) }
                            }
                        }
                    }

                    // Android TV Pairing Card
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 158
                        radius: 22
                        color: "#1c202a"
                        border.color: "#2a2f3d"

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 14
                            spacing: 10
                            Text { text: "Android TV (Remote v2)"; color: "#ffffff"; font.pixelSize: 16; font.weight: Font.DemiBold }
                            TextField {
                                id: tvIpField
                                Layout.fillWidth: true
                                placeholderText: "TV IP (e.g. 192.168.1.88)"
                                text: bridge.state.tvHost || ""
                                color: "#ffffff"
                                background: Rectangle { radius: 12; color: "#12151c"; border.color: "#2e3545" }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 10
                                Button { Layout.fillWidth: true; text: "Discover"; onClicked: bridge.discoverTv() }
                                Button {
                                    Layout.fillWidth: true
                                    text: "PIN Pair"
                                    onClicked: {
                                        bridge.startTvPairing(tvIpField.text)
                                        root.pinEntry = ""
                                        root.showPinModal = true
                                    }
                                }
                            }
                        }
                    }

                    // Hardware Settings Card
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 148
                        radius: 22
                        color: "#1c202a"
                        border.color: "#2a2f3d"

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 14
                            spacing: 10
                            RowLayout {
                                Layout.fillWidth: true
                                Text { text: "Auto-Brightness (APDS-9960)"; color: "#ffffff"; font.pixelSize: 15 }
                                Item { Layout.fillWidth: true }
                                Switch {
                                    checked: bridge.state.autoBrightness
                                    onToggled: bridge.setAutoBrightness(checked)
                                }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                Text { text: "Haptic Feedback (DRV2605)"; color: "#ffffff"; font.pixelSize: 15 }
                                Item { Layout.fillWidth: true }
                                Switch {
                                    checked: bridge.state.hapticsEnabled
                                    onToggled: bridge.setHaptics(checked)
                                }
                            }
                            Text {
                                text: "Battery: " + bridge.state.batteryVoltageMv + " mV • " + bridge.state.batteryMa + " mA" + (bridge.state.isMockHw ? " (Desktop Mock)" : " (YIO PCB)")
                                color: "#8891a2"
                                font.pixelSize: 13
                            }
                        }
                    }
                }
            }

            // =================================================================
            // OVERLAY 1: ROOM DETAIL SHEET (Scenes + Color Picker)
            // =================================================================
            Rectangle {
                anchors.fill: parent
                color: "#111318"
                visible: root.activeRoom !== null
                z: 20

                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 18
                    spacing: 14

                    RowLayout {
                        Layout.fillWidth: true
                        Text {
                            text: root.activeRoom ? (root.activeRoom.icon + " " + root.activeRoom.name) : ""
                            color: "#ffffff"; font.pixelSize: 20; font.weight: Font.Bold
                        }
                        Item { Layout.fillWidth: true }
                        Button { text: "Done"; onClicked: root.activeRoom = null }
                    }

                    Text { text: "BRIGHTNESS"; color: "#8e97a8"; font.pixelSize: 12; font.letterSpacing: 1 }
                    Slider {
                        Layout.fillWidth: true
                        from: 1; to: 100
                        value: root.activeRoom ? root.activeRoom.brightness : 50
                        onMoved: if (root.activeRoom) bridge.setRoomBrightness(root.activeRoom.groupedLightId, Math.round(value))
                    }

                    Text { text: "COLOR & WARMTH"; color: "#8e97a8"; font.pixelSize: 12; font.letterSpacing: 1 }
                    GridLayout {
                        Layout.fillWidth: true
                        columns: 6
                        columnSpacing: 10
                        rowSpacing: 10
                        Repeater {
                            model: root.colorSwatches
                            delegate: Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 44
                                radius: 12
                                color: modelData
                                border.color: "#44ffffff"
                                MouseArea {
                                    anchors.fill: parent
                                    onClicked: if (root.activeRoom) bridge.setRoomColor(root.activeRoom.groupedLightId, modelData)
                                }
                            }
                        }
                    }

                    Text { text: "HUE SCENES"; color: "#8e97a8"; font.pixelSize: 12; font.letterSpacing: 1 }
                    Flickable {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        clip: true
                        contentWidth: width
                        contentHeight: scenesGrid.implicitHeight
                        GridLayout {
                            id: scenesGrid
                            width: parent.width
                            columns: 2
                            columnSpacing: 10
                            rowSpacing: 10
                            Repeater {
                                model: root.activeRoom ? (root.activeRoom.scenes || []) : []
                                delegate: Rectangle {
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 54
                                    radius: 16
                                    color: "#1e222d"
                                    border.color: "#2e3545"
                                    RowLayout {
                                        anchors.fill: parent
                                        anchors.margins: 12
                                        spacing: 10
                                        Rectangle { width: 14; height: 14; radius: 7; color: modelData.accentHex }
                                        Text { text: modelData.name; color: "#ffffff"; font.pixelSize: 14; elide: Text.ElideRight; Layout.fillWidth: true }
                                    }
                                    MouseArea {
                                        anchors.fill: parent
                                        onClicked: bridge.activateScene(modelData.id)
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // =================================================================
            // OVERLAY 2: ANDROID TV 6-DIGIT PIN TOUCHSCREEN NUMPAD
            // =================================================================
            Rectangle {
                anchors.fill: parent
                color: "#111318"
                visible: root.showPinModal
                z: 25

                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 18
                    spacing: 14

                    RowLayout {
                        Layout.fillWidth: true
                        Text { text: "Enter TV 6-Digit PIN"; color: "#ffffff"; font.pixelSize: 19; font.weight: Font.Bold }
                        Item { Layout.fillWidth: true }
                        Button { text: "Cancel"; onClicked: root.showPinModal = false }
                    }

                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 64
                        radius: 16
                        color: "#090b0f"
                        border.color: "#38bdf8"
                        Text {
                            anchors.centerIn: parent
                            text: (root.pinEntry + "------").slice(0, 6)
                            color: "#7dd3fc"
                            font.pixelSize: 30
                            font.letterSpacing: 10
                            font.family: "monospace"
                        }
                    }

                    GridLayout {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        columns: 3
                        columnSpacing: 10
                        rowSpacing: 10

                        Repeater {
                            model: ["1", "2", "3", "4", "5", "6", "7", "8", "9", "CLR", "0", "PAIR"]
                            delegate: Rectangle {
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                radius: 18
                                color: modelData === "PAIR" ? "#0284c7" : (pinMa.pressed ? "#2e3545" : "#1c202a")
                                Text {
                                    anchors.centerIn: parent
                                    text: modelData
                                    color: "#ffffff"
                                    font.pixelSize: modelData.length > 1 ? 16 : 24
                                    font.weight: Font.DemiBold
                                }
                                MouseArea {
                                    id: pinMa
                                    anchors.fill: parent
                                    onClicked: {
                                        if (modelData === "CLR") {
                                            root.pinEntry = ""
                                        } else if (modelData === "PAIR") {
                                            bridge.finishTvPairing(root.pinEntry)
                                            root.showPinModal = false
                                        } else if (root.pinEntry.length < 6) {
                                            root.pinEntry += modelData
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // =================================================================
            // OVERLAY 3: DYNAMIC LOCAL MINI-APP HOST (Loader)
            // =================================================================
            Rectangle {
                anchors.fill: parent
                color: "#111318"
                visible: root.activeLocalAppQml !== ""
                z: 30

                ColumnLayout {
                    anchors.fill: parent
                    spacing: 0
                    Rectangle {
                        Layout.fillWidth: true; Layout.preferredHeight: 48; color: "#171a22"
                        RowLayout {
                            anchors.fill: parent; anchors.margins: 12
                            Text { text: root.activeLocalAppTitle; color: "#fff"; font.pixelSize: 16; font.weight: Font.Bold }
                            Item { Layout.fillWidth: true }
                            Button { text: "Close"; onClicked: root.activeLocalAppQml = "" }
                        }
                    }
                    Loader {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        source: root.activeLocalAppQml
                    }
                }
            }

            // =================================================================
            // OVERLAY 4: WI-FI SCANNER & PASSWORD SHEET (NetworkManager nmcli)
            // =================================================================
            Rectangle {
                anchors.fill: parent
                color: "#111318"
                visible: root.showWifiModal
                z: 28

                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 16
                    spacing: 12

                    RowLayout {
                        Layout.fillWidth: true
                        Text { text: "Wi-Fi Networks"; color: "#ffffff"; font.pixelSize: 19; font.weight: Font.Bold }
                        Item { Layout.fillWidth: true }
                        Button { text: "Scan"; onClicked: bridge.scanWifi() }
                        Button { text: "Done"; onClicked: root.showWifiModal = false }
                    }

                    Text {
                        text: (bridge.state.wifi && bridge.state.wifi.scanning)
                              ? "Scanning nearby 2.4 GHz networks..."
                              : "Tap a network to connect (Pi Zero W supports 2.4 GHz Wi-Fi)."
                        color: "#8891a2"
                        font.pixelSize: 12
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                    }

                    ListView {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        clip: true
                        spacing: 8
                        model: (bridge.state.wifi && bridge.state.wifi.networks) || []
                        delegate: Rectangle {
                            width: ListView.view.width
                            height: 62
                            radius: 18
                            color: root.selectedWifiSsid === modelData.ssid ? "#232e42" : "#1c202a"
                            border.color: modelData.active ? "#34d399" : (root.selectedWifiSsid === modelData.ssid ? "#38bdf8" : "#2a2f3d")

                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 14
                                anchors.rightMargin: 14
                                spacing: 10
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 2
                                    Text {
                                        text: (modelData.active ? "✓ " : "") + modelData.ssid
                                        color: modelData.active ? "#34d399" : "#ffffff"
                                        font.pixelSize: 15
                                        font.weight: Font.DemiBold
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                    Text {
                                        text: modelData.security + (modelData.active ? " • Connected" : "")
                                        color: "#8891a2"
                                        font.pixelSize: 12
                                    }
                                }
                                Text {
                                    text: "📶 " + modelData.signal + "%"
                                    color: "#cbd5e1"
                                    font.pixelSize: 13
                                }
                            }
                            MouseArea {
                                anchors.fill: parent
                                onClicked: {
                                    root.selectedWifiSsid = modelData.ssid
                                    root.wifiPassword = ""
                                }
                            }
                        }
                    }

                    // Password & Connect bar when a network is selected
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 118
                        radius: 20
                        color: "#181c26"
                        border.color: "#38bdf8"
                        visible: root.selectedWifiSsid !== ""

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 12
                            spacing: 8
                            Text {
                                text: "Connect to " + root.selectedWifiSsid
                                color: "#ffffff"
                                font.pixelSize: 14
                                font.weight: Font.DemiBold
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 8
                                TextField {
                                    id: wifiPwdField
                                    Layout.fillWidth: true
                                    placeholderText: "Wi-Fi password"
                                    echoMode: TextInput.Password
                                    text: root.wifiPassword
                                    onTextChanged: root.wifiPassword = text
                                    color: "#ffffff"
                                    background: Rectangle { radius: 12; color: "#111318"; border.color: "#2e3545" }
                                }
                                Button {
                                    text: "Join"
                                    onClicked: {
                                        bridge.connectWifi(root.selectedWifiSsid, root.wifiPassword)
                                        root.showWifiModal = false
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        // =====================================================================
        // BOTTOM 4-TAB NAVIGATION BAR (Lights | TV | Apps | Setup)
        // =====================================================================
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 74
            color: "#0c0e12"

            Rectangle { anchors.top: parent.top; width: parent.width; height: 1; color: "#1e222c" }

            RowLayout {
                anchors.fill: parent
                anchors.margins: 8
                spacing: 6

                Repeater {
                    model: [
                        { idx: 0, icon: "💡", label: "Lights" },
                        { idx: 1, icon: "📺", label: "TV" },
                        { idx: 2, icon: "🧩", label: "Apps" },
                        { idx: 3, icon: "⚙️", label: "Setup" }
                    ]
                    delegate: Rectangle {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        radius: 16
                        color: root.currentTab === modelData.idx ? "#242936" : "transparent"

                        ColumnLayout {
                            anchors.centerIn: parent
                            spacing: 2
                            Text { text: modelData.icon; font.pixelSize: 20; Layout.alignment: Qt.AlignHCenter }
                            Text {
                                text: modelData.label
                                color: root.currentTab === modelData.idx ? "#ffffff" : "#80899a"
                                font.pixelSize: 12
                                font.weight: root.currentTab === modelData.idx ? Font.DemiBold : Font.Normal
                                Layout.alignment: Qt.AlignHCenter
                            }
                        }

                        MouseArea {
                            anchors.fill: parent
                            onClicked: {
                                root.activeRoom = null
                                root.showPinModal = false
                                root.showWifiModal = false
                                root.activeLocalAppQml = ""
                                root.currentTab = modelData.idx
                            }
                        }
                    }
                }
            }
        }
    }
}
