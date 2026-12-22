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

    property int currentTab: 0 // 0=Home, 1=Lights, 2=TV, 3=Apps, 4=Setup
    // Single cached snapshot from Python (avoids 78x PyQt5 dict->QVariantMap copies per signal)
    property var ui: bridge.state || ({})
    property var cachedLights: []
    property var cachedRooms: []
    property var cachedNotes: []
    property var cachedCities: ["Doetinchem", "Ede", "Silvolde"]
    property int _revLights: -1
    property int _revRooms: -1
    property int _revNotes: -1
    property bool _citiesLoaded: false

    function syncCachedLists() {
        var st = root.ui || ({})
        var lr = st.lightsRev || 0
        if (lr !== _revLights) { _revLights = lr; cachedLights = st.lights || [] }
        var rr = st.roomsRev || 0
        if (rr !== _revRooms) { _revRooms = rr; cachedRooms = st.rooms || [] }
        var nr = st.notesRev || 0
        if (nr !== _revNotes) { _revNotes = nr; cachedNotes = st.notes || [] }
        if (!_citiesLoaded && st.weatherCities) { _citiesLoaded = true; cachedCities = st.weatherCities }
    }

    Connections {
        target: bridge
        function onStateChanged() {
            root.ui = bridge.state || ({})
            root.syncCachedLists()
        }
    }

    Component.onCompleted: {
        root.syncCachedLists()
        if (root.ui && root.ui.settings && root.ui.settings.defaultTab !== undefined) {
            var dt = root.ui.settings.defaultTab
            root.currentTab = (dt >= 0 && dt <= 4) ? dt : 0
        }
    }
    property string settingsSection: "network" // network | display | buttons | style | system
    property string lightsView: "lights" // lights | rooms
    property var cfg: root.ui.settings || ({})
    property color accentColor: (cfg && cfg.accentHex) ? cfg.accentHex : "#38bdf8"
    function hexAlpha(hex, a) {
        var h = String(hex || "#38bdf8").replace("#", "")
        if (h.length !== 6) return "#5538bdf8"
        var aa = Math.max(0, Math.min(255, Math.round(a * 255))).toString(16)
        if (aa.length < 2) aa = "0" + aa
        return "#" + aa + h
    }
    property var activeRoom: null
    property var activeLight: null
    property bool showPinModal: false
    property string pinEntry: ""
    property bool showWifiModal: false
    property bool showNotesModal: false
    property bool showWeatherModal: false
    property bool showNavMenu: false
    function fmtTemp(c) {
        var v = (c !== undefined && c !== null) ? Number(c) : 0
        return (cfg && cfg.tempUnit === "F") ? (Math.round(v * 9 / 5 + 32) + "°F") : (Math.round(v) + "°C")
    }
    property string requestedAppTool: ""
    property string selectedWifiSsid: ""
    property string wifiPassword: ""
    property string remapButtonId: ""
    property string remapButtonLabel: ""
    property string remapPressType: "short"
    readonly property var physicalButtons: [
        { id: "DPAD_UP",      label: "D-Pad Up" },
        { id: "DPAD_DOWN",    label: "D-Pad Down" },
        { id: "DPAD_LEFT",    label: "D-Pad Left" },
        { id: "DPAD_RIGHT",   label: "D-Pad Right" },
        { id: "DPAD_MIDDLE",  label: "D-Pad Center" },
        { id: "TOP_LEFT",     label: "Top Left (Back)" },
        { id: "TOP_RIGHT",    label: "Top Right (Home)" },
        { id: "VOLUME_UP",    label: "Volume Up" },
        { id: "VOLUME_DOWN",  label: "Volume Down" },
        { id: "CHANNEL_UP",   label: "Channel / Dim Up" },
        { id: "CHANNEL_DOWN", label: "Channel / Dim Down" },
        { id: "BOTTOM_LEFT",  label: "Bottom Left (Play)" },
        { id: "BOTTOM_RIGHT", label: "Bottom Right (Mute)" }
    ]
    function formatButtonAction(spec) {
        if (!spec || spec.length === 0) return "Default"
        if (spec.indexOf("macro:") === 0) return "Macro: " + spec.slice(6)
        if (spec.indexOf("tv:") === 0) return "TV: " + spec.slice(3)
        if (spec.indexOf("light_toggle:") === 0) {
            var lid = spec.slice(13)
            for (var i = 0; i < cachedLights.length; i++) {
                if (cachedLights[i].id === lid) return "Light: " + cachedLights[i].name
            }
            return "Toggle Light"
        }
        if (spec.indexOf("room_toggle:") === 0 || spec.indexOf("room_dim_up:") === 0 || spec.indexOf("room_dim_down:") === 0) {
            var parts = spec.split(":")
            var rid = parts[1] || ""
            var prefix = parts[0] === "room_toggle" ? "Room: " : (parts[0] === "room_dim_up" ? "Dim+: " : "Dim-: ")
            for (var j = 0; j < cachedRooms.length; j++) {
                if (cachedRooms[j].groupedLightId === rid) return prefix + cachedRooms[j].name
            }
            return prefix + "Room"
        }
        if (spec.indexOf("scene:") === 0) {
            var sid = spec.slice(6)
            for (var r = 0; r < cachedRooms.length; r++) {
                var scs = cachedRooms[r].scenes || []
                for (var s = 0; s < scs.length; s++) {
                    if (scs[s].id === sid) return "Scene: " + scs[s].name
                }
            }
            return "Hue Scene"
        }
        return spec
    }
    property string clockText: Qt.formatTime(new Date(), (cfg && cfg.clock24h === false) ? "h:mm AP" : "HH:mm")
    property string dateText: Qt.formatDate(new Date(), "ddd, d MMM")

    readonly property var colorSwatches: [
        "#ff9d3b", "#ffbd59", "#ffe1a8", "#f5f7ff", "#64a8ff", "#b57cff",
        "#ff6b8b", "#ff784f", "#5ce69a", "#38d9c0", "#3b6dff", "#ff5e62"
    ]
    readonly property var accentPresets: [
        { name: "Sky",     hex: "#38bdf8" },
        { name: "Amber",   hex: "#f59e0b" },
        { name: "Emerald", hex: "#34d399" },
        { name: "Violet",  hex: "#a78bfa" },
        { name: "Rose",    hex: "#fb7185" },
        { name: "Coral",   hex: "#fb923c" }
    ]

    Timer {
        interval: 10000
        running: true
        repeat: true
        onTriggered: root.clockText = Qt.formatTime(new Date(), (root.cfg && root.cfg.clock24h === false) ? "h:mm AP" : "HH:mm")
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
                    color: root.ui.hueConnected ? "#34d399" : "#ef4444"
                }
                Text { text: "Hue"; color: "#9aa3b2"; font.pixelSize: 13 }

                Rectangle {
                    Layout.leftMargin: 8
                    width: 10; height: 10; radius: 5
                    color: root.ui.tvConnected ? "#38bdf8" : "#64748b"
                }
                Text { text: "TV"; color: "#9aa3b2"; font.pixelSize: 13 }

                MaterialIcon {
                    Layout.leftMargin: 12
                    visible: root.ui.batteryCharging
                    name: "bolt"; size: 16; color: "#facc15"
                }
                Text {
                    text: root.ui.batteryPct + "%"
                    color: root.ui.batteryPct <= 15 ? "#f87171" : "#eef1f6"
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
            // TAB 0: HOME (Daily Cloud Wallpaper + Conditional Mini Media Player)
            // -----------------------------------------------------------------
            Item {
                anchors.fill: parent
                visible: root.currentTab === 0

                // Solid dark fallback behind daily cloud wallpaper (hidden once photo loads)
                Rectangle {
                    anchors.fill: parent
                    color: "#111827"
                    visible: !homeWallpaperImg.visible
                }

                // Daily cloud wallpaper downloaded & cached locally per day
                Image {
                    id: homeWallpaperImg
                    anchors.fill: parent
                    fillMode: Image.PreserveAspectCrop
                    sourceSize.width: 480
                    sourceSize.height: 800
                    asynchronous: true
                    cache: true
                    smooth: false
                    visible: (root.cfg.dailyWallpaper !== false) && root.ui.wallpaper && (root.ui.wallpaper.localPath || "").length > 0
                    source: (root.ui.wallpaper && root.ui.wallpaper.localPath) ? ("file://" + root.ui.wallpaper.localPath) : ""
                }

                // Lightweight flat readability tint (much faster than multi-stop Gradient on Pi Zero W)
                Rectangle {
                    anchors.fill: parent
                    color: "#660b0e14"
                    visible: homeWallpaperImg.visible
                }

                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 18
                    spacing: 14

                    // Cloud wallpaper attribution pill + cycle button
                    RowLayout {
                        Layout.fillWidth: true
                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredHeight: 34
                            radius: 17
                            color: "#88121620"
                            border.color: "#33ffffff"
                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 12; anchors.rightMargin: 10
                                MaterialIcon { name: "cloud"; size: 16; color: "#cbd5e1" }
                                Text {
                                    text: ((root.ui.wallpaper && root.ui.wallpaper.title) || "Daily Cloud Photo")
                                    color: "#e2e8f0"
                                    font.pixelSize: 12
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                }
                            }
                        }
                        Rectangle {
                            width: 34; height: 34; radius: 17
                            color: "#88121620"; border.color: "#33ffffff"
                            MaterialIcon { anchors.centerIn: parent; name: "refresh"; size: 20; color: "#ffffff" }
                            MouseArea {
                                anchors.fill: parent
                                onClicked: {
                                    var cur = (root.ui.wallpaper && root.ui.wallpaper.dayOffset) || 0
                                    bridge.refreshWallpaper((cur + 1) % 7)
                                }
                            }
                        }
                    }

                    // Large Glass Clock + Date + Weather Pill
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.topMargin: 14
                        spacing: 4
                        Text {
                            text: root.clockText
                            color: "#ffffff"
                            font.pixelSize: 64
                            font.weight: Font.Bold
                        }
                        RowLayout {
                            spacing: 10
                            Text {
                                text: root.dateText
                                color: "#cbd5e1"
                                font.pixelSize: 16
                                font.weight: Font.Medium
                            }
                            Rectangle {
                                radius: 12
                                color: "#88121620"
                                border.color: "#33ffffff"
                                implicitWidth: homeWeatherTxt.implicitWidth + 44
                                implicitHeight: 28
                                Row {
                                    anchors.centerIn: parent
                                    spacing: 6
                                    MaterialIcon { anchors.verticalCenter: parent.verticalCenter; name: homeWeatherTxt.w.icon || "partly_cloudy"; size: 17; color: "#fde68a" }
                                    Text {
                                        id: homeWeatherTxt
                                        anchors.verticalCenter: parent.verticalCenter
                                        property var w: root.ui.weather || ({})
                                        property int tC: w.tempC !== undefined ? w.tempC : 18
                                        property string tStr: (root.cfg.tempUnit === "F") ? (Math.round(tC * 9 / 5 + 32) + "°F") : (tC + "°C")
                                        text: tStr + " • " + (root.cfg.weatherCity || "Doetinchem")
                                        color: "#f8fafc"
                                        font.pixelSize: 12
                                    }
                                }
                                MouseArea {
                                    anchors.fill: parent
                                    onClicked: {
                                        bridge.haptic("click")
                                        root.showWeatherModal = true
                                    }
                                }
                            }
                            // Quick Notes Shortcut Pill on Home Page
                            Rectangle {
                                radius: 12
                                color: "#88121620"
                                border.color: "#33ffffff"
                                implicitWidth: homeNotesRow.implicitWidth + 18
                                implicitHeight: 28
                                Row {
                                    id: homeNotesRow
                                    anchors.centerIn: parent
                                    spacing: 5
                                    MaterialIcon { anchors.verticalCenter: parent.verticalCenter; name: "notes"; size: 16; color: "#fbbf24" }
                                    Text {
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: "Notes" + ((root.ui.openNotesCount || 0) > 0 ? (" (" + root.ui.openNotesCount + ")") : "")
                                        color: "#f8fafc"
                                        font.pixelSize: 12
                                        font.weight: Font.Medium
                                    }
                                }
                                MouseArea {
                                    anchors.fill: parent
                                    onClicked: {
                                        bridge.haptic("click")
                                        root.showNotesModal = true
                                    }
                                }
                            }
                        }

                        // Dutch Rain Alert Pill (Buienradar 2-hour forecast — hidden when dry!)
                        Rectangle {
                            visible: root.ui.weather && root.ui.weather.rainComing === true
                            radius: 12
                            color: "#99102a43"
                            border.color: "#6638bdf8"
                            implicitWidth: rainAlertRow.implicitWidth + 22
                            implicitHeight: 30
                            Row {
                                id: rainAlertRow
                                anchors.centerIn: parent
                                spacing: 6
                                MaterialIcon { anchors.verticalCenter: parent.verticalCenter; name: "rainy"; size: 17; color: "#38bdf8" }
                                Text {
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: (root.ui.weather && root.ui.weather.rainAlertText) || ""
                                    color: "#e0f2fe"
                                    font.pixelSize: 12
                                    font.weight: Font.DemiBold
                                }
                            }
                            MouseArea {
                                anchors.fill: parent
                                onClicked: {
                                    bridge.haptic("click")
                                    root.showWeatherModal = true
                                }
                            }
                        }

                        // Kliko / Afvalkalender Reminder Pill (Oude IJsselstreek — only shown Today/Tomorrow!)
                        Rectangle {
                            visible: root.ui.afval && root.ui.afval.reminderActive === true
                            radius: 12
                            color: "#aa121a16"
                            border.color: (root.ui.afval && root.ui.afval.reminderColor) || "#22c55e"
                            implicitWidth: homeAfvalRow.implicitWidth + 22
                            implicitHeight: 30
                            Row {
                                id: homeAfvalRow
                                anchors.centerIn: parent
                                spacing: 6
                                MaterialIcon {
                                    anchors.verticalCenter: parent.verticalCenter
                                    name: "recycling"; size: 17
                                    color: (root.ui.afval && root.ui.afval.reminderColor) || "#22c55e"
                                }
                                Text {
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: (root.ui.afval && root.ui.afval.reminderText) || ""
                                    color: "#f8fafc"
                                    font.pixelSize: 12
                                    font.weight: Font.DemiBold
                                }
                            }
                            MouseArea {
                                anchors.fill: parent
                                onClicked: {
                                    bridge.haptic("click")
                                    root.requestedAppTool = "afval"
                                    root.currentTab = 3
                                }
                            }
                        }

                        // Live Energy (HomeWizard P1 + EnergyZero NL Dynamic Price) Pill
                        Rectangle {
                            property var en: root.ui.energy || ({})
                            property var p1: en.p1 || ({})
                            property var pr: en.prices || ({})
                            visible: p1.connected === true || pr.available === true
                            radius: 12
                            color: "#aa121620"
                            border.color: en.isSolarExport ? "#22c55e" : "#44f59e0b"
                            implicitWidth: homeEnergyRow.implicitWidth + 22
                            implicitHeight: 30
                            Row {
                                id: homeEnergyRow
                                anchors.centerIn: parent
                                spacing: 6
                                MaterialIcon {
                                    anchors.verticalCenter: parent.verticalCenter
                                    name: (root.ui.energy && root.ui.energy.isSolarExport) ? "solar" : "bolt"
                                    size: 16
                                    color: (root.ui.energy && root.ui.energy.isSolarExport) ? "#22c55e" : "#f59e0b"
                                }
                                Text {
                                    anchors.verticalCenter: parent.verticalCenter
                                    property var en: root.ui.energy || ({})
                                    property var p1: en.p1 || ({})
                                    property var pr: en.prices || ({})
                                    text: (p1.connected ? ((en.powerLabel || "0 W") + (pr.available ? " • " : "")) : "")
                                        + (pr.available ? ("€" + Number(pr.currentPriceEur || 0).toFixed(2) + (pr.cheapestHour ? (" • Low " + pr.cheapestHour) : "")) : "")
                                    color: "#f8fafc"
                                    font.pixelSize: 12
                                    font.weight: Font.Medium
                                }
                            }
                            MouseArea {
                                anchors.fill: parent
                                onClicked: {
                                    bridge.haptic("click")
                                    root.requestedAppTool = "energy"
                                    root.currentTab = 3
                                }
                            }
                        }
                    }

                    Item { Layout.fillHeight: true }

                    // CONDITIONAL SMALL MEDIA PLAYER (ONLY visible when media is playing!)
                    Rectangle {
                        id: homeMediaCard
                        Layout.fillWidth: true
                        Layout.preferredHeight: 112
                        radius: 22
                        color: "#181c26"
                        border.color: (root.ui.media && root.ui.media.accentHex) ? root.ui.media.accentHex : root.accentColor
                        visible: root.ui.media && root.ui.media.active === true

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 12
                            spacing: 8
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 10
                                Rectangle {
                                    width: 40; height: 40; radius: 12
                                    color: (root.ui.media && root.ui.media.accentHex) ? root.ui.media.accentHex : "#ef4444"
                                    MaterialIcon {
                                        anchors.centerIn: parent
                                        name: (root.ui.media && root.ui.media.icon) || "tv"
                                        size: 24; color: "#ffffff"
                                    }
                                }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 1
                                    Text {
                                        text: (root.ui.media && root.ui.media.title) || ""
                                        color: "#ffffff"
                                        font.pixelSize: 15
                                        font.weight: Font.Bold
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                    Text {
                                        text: (root.ui.media && root.ui.media.subtitle) || ""
                                        color: "#cbd5e1"
                                        font.pixelSize: 12
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                }
                                Rectangle {
                                    width: 30; height: 30; radius: 10; color: "#283044"
                                    MaterialIcon { anchors.centerIn: parent; name: "stop"; size: 20; color: "#cbd5e1" }
                                    MouseArea { anchors.fill: parent; onClicked: bridge.mediaAction("stop") }
                                }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 8
                                Repeater {
                                    model: [
                                        { act: "prev",       ico: "skip_previous" },
                                        { act: "play_pause", ico: (root.ui.media && root.ui.media.playing) ? "pause" : "play" },
                                        { act: "next",       ico: "skip_next" },
                                        { act: "vol_down",   ico: "volume_down" },
                                        { act: "vol_up",     ico: "volume_up" }
                                    ]
                                    delegate: Rectangle {
                                        Layout.fillWidth: modelData.act === "play_pause"
                                        Layout.preferredWidth: modelData.act === "play_pause" ? 110 : 44
                                        Layout.preferredHeight: 34
                                        radius: 12
                                        color: modelData.act === "play_pause" ? root.accentColor : "#262d3d"
                                        MaterialIcon {
                                            anchors.centerIn: parent
                                            name: modelData.ico
                                            size: modelData.act === "play_pause" ? 26 : 22
                                            color: modelData.act === "play_pause" ? "#0b0e14" : "#ffffff"
                                        }
                                        MouseArea { anchors.fill: parent; onClicked: bridge.mediaAction(modelData.act) }
                                    }
                                }
                            }
                        }
                    }

                    // (Home page kept clean: daily wallpaper + clock/weather + conditional media player only)
                }
            }

            // -----------------------------------------------------------------
            // TAB 1: LIGHTS (Google Home style rounded drag-to-dim pills)
            // -----------------------------------------------------------------
            Flickable {
                anchors.fill: parent
                anchors.margins: 16
                visible: root.currentTab === 1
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
                        visible: (root.ui.rooms || []).length === 0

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
                                onClicked: root.currentTab = 4
                            }
                        }
                    }

                    // All Individual Lights | Rooms switcher
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        Repeater {
                            model: [
                                { id: "lights", label: "All Lights (" + root.cachedLights.length + ")", ico: "lightbulb" },
                                { id: "rooms",  label: "Rooms (" + root.cachedRooms.length + ")",   ico: "weekend" }
                            ]
                            delegate: Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 40
                                radius: 14
                                color: root.lightsView === modelData.id ? root.accentColor : "#1c202a"
                                border.color: root.lightsView === modelData.id ? root.accentColor : "#2a2f3d"
                                Row {
                                    anchors.centerIn: parent; spacing: 6
                                    MaterialIcon {
                                        anchors.verticalCenter: parent.verticalCenter
                                        name: modelData.ico; size: 18
                                        color: root.lightsView === modelData.id ? "#0b0e14" : "#cbd5e1"
                                    }
                                    Text {
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: modelData.label
                                        color: root.lightsView === modelData.id ? "#0b0e14" : "#cbd5e1"
                                        font.pixelSize: 13; font.weight: Font.DemiBold
                                    }
                                }
                                MouseArea {
                                    anchors.fill: parent
                                    onClicked: { bridge.haptic("click"); root.lightsView = modelData.id }
                                }
                            }
                        }
                    }

                    // INDIVIDUAL HUE LIGHTS GRID (drag-to-dim, tap to toggle, ⋯ for color)
                    GridLayout {
                        Layout.fillWidth: true
                        columns: 2
                        columnSpacing: 12
                        rowSpacing: 12
                        visible: root.lightsView === "lights"

                        Repeater {
                            model: root.cachedLights

                            delegate: Rectangle {
                                id: lightPill
                                Layout.fillWidth: true
                                Layout.preferredHeight: 118
                                radius: 22
                                clip: true
                                color: modelData.on ? "#242730" : "#181a21"
                                border.width: 1
                                border.color: modelData.on ? root.hexAlpha(modelData.colorHex, 0.55) : "#262a34"

                                property int localBri: modelData.brightness
                                property bool dragging: false

                                Connections {
                                    target: bridge
                                    function onStateChanged() {
                                        if (!lightPill.dragging) lightPill.localBri = modelData.brightness
                                    }
                                }

                                Rectangle {
                                    anchors.left: parent.left
                                    anchors.top: parent.top
                                    anchors.bottom: parent.bottom
                                    width: modelData.on ? parent.width * (lightPill.localBri / 100.0) : 0
                                    radius: 22
                                    color: root.hexAlpha(modelData.colorHex, 0.34)
                                }

                                MouseArea {
                                    anchors.fill: parent
                                    property real startX: 0
                                    onPressed: {
                                        startX = mouse.x
                                        lightPill.dragging = false
                                    }
                                    onPositionChanged: {
                                        if (Math.abs(mouse.x - startX) > 12) {
                                            lightPill.dragging = true
                                        }
                                        if (lightPill.dragging) {
                                            var pct = Math.max(1, Math.min(100, Math.round((mouse.x / lightPill.width) * 100)))
                                            lightPill.localBri = pct
                                        }
                                    }
                                    onReleased: {
                                        if (lightPill.dragging) {
                                            bridge.setLightBrightness(modelData.id, lightPill.localBri)
                                            lightPill.dragging = false
                                        } else {
                                            bridge.toggleLight(modelData.id)
                                        }
                                    }
                                }

                                ColumnLayout {
                                    anchors.fill: parent
                                    anchors.margins: 12
                                    spacing: 2

                                    RowLayout {
                                        Layout.fillWidth: true
                                        MaterialIcon {
                                            name: "lightbulb"
                                            size: 24
                                            color: modelData.on ? modelData.colorHex : "#64748b"
                                        }
                                        Item { Layout.fillWidth: true }
                                        Rectangle {
                                            width: 32; height: 26; radius: 10
                                            color: "#22ffffff"
                                            visible: modelData.supportsColor !== false
                                            Text {
                                                anchors.centerIn: parent
                                                text: "⋯"
                                                color: "#ffffff"
                                                font.pixelSize: 16
                                                font.weight: Font.Bold
                                            }
                                            MouseArea {
                                                anchors.fill: parent
                                                onClicked: {
                                                    bridge.haptic("click")
                                                    root.activeRoom = null
                                                    root.activeLight = modelData
                                                }
                                            }
                                        }
                                    }

                                    Item { Layout.fillHeight: true }

                                    Text {
                                        text: modelData.name
                                        color: "#ffffff"
                                        font.pixelSize: 15
                                        font.weight: Font.DemiBold
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                    Text {
                                        text: (modelData.roomName ? (modelData.roomName + " • ") : "") + (modelData.on ? (lightPill.localBri + "%") : "Off")
                                        color: modelData.on ? "#e2e8f0" : "#6b7280"
                                        font.pixelSize: 12
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                }
                            }
                        }
                    }

                    // 2-Column Google-Home Rooms Grid
                    GridLayout {
                        Layout.fillWidth: true
                        columns: 2
                        columnSpacing: 12
                        rowSpacing: 12
                        visible: root.lightsView === "rooms"

                        Repeater {
                            model: root.cachedRooms

                            delegate: Rectangle {
                                id: pill
                                Layout.fillWidth: true
                                Layout.preferredHeight: 124
                                radius: 24
                                clip: true
                                color: modelData.on ? "#22252e" : "#181a21"
                                border.width: 1.5
                                border.color: modelData.on ? root.hexAlpha(modelData.colorHex, 0.55) : "#262a34"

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
                                    color: root.hexAlpha(modelData.colorHex, 0.34)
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
                                        MaterialIcon {
                                            name: modelData.icon
                                            size: 28
                                            color: modelData.on ? "#fde68a" : "#8891a2"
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
                                { id: "movie",   icon: "movie", title: "Movie Mode", sub: "TV + 15%" },
                                { id: "bright",  icon: "wb_sunny", title: "Bright",     sub: "All 100%" },
                                { id: "relax",   icon: "relax", title: "Relax",      sub: "Warm 45%" },
                                { id: "all_off", icon: "bedtime", title: "All Off",    sub: "Lights out" }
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
                                    MaterialIcon { name: modelData.icon; size: 26; color: root.accentColor }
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
            // TAB 2: ANDROID TV & APPS
            // -----------------------------------------------------------------
            Flickable {
                anchors.fill: parent
                anchors.margins: 16
                visible: root.currentTab === 2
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
                                    Text { text: root.ui.tvName || "Android TV"; color: "#ffffff"; font.pixelSize: 18; font.weight: Font.DemiBold }
                                    Text {
                                        text: root.ui.tvPowerOn ? ("On • " + root.ui.tvCurrentApp) : "Standby"
                                        color: root.ui.tvPowerOn ? "#38bdf8" : "#8891a2"
                                        font.pixelSize: 14
                                    }
                                }
                                Item { Layout.fillWidth: true }
                                Rectangle {
                                    width: 96; height: 42; radius: 14
                                    color: pwrMa.pressed ? "#3b4254" : "#2b3140"
                                    Row {
                                        anchors.centerIn: parent; spacing: 6
                                        MaterialIcon { anchors.verticalCenter: parent.verticalCenter; name: "power"; size: 18; color: "#ffffff" }
                                        Text { anchors.verticalCenter: parent.verticalCenter; text: "Power"; color: "#ffffff"; font.pixelSize: 14; font.weight: Font.Medium }
                                    }
                                    MouseArea { id: pwrMa; anchors.fill: parent; onClicked: bridge.sendTvKey("POWER") }
                                }
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 10
                                Rectangle {
                                    width: 48; height: 40; radius: 12; color: "#2b3140"
                                    MaterialIcon { anchors.centerIn: parent; name: root.ui.tvMuted ? "volume_off" : "volume_up"; size: 22; color: "#ffffff" }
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
                                        width: parent.width * ((root.ui.tvMuted ? 0 : root.ui.tvVolume) / 100.0)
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

                    // NOW PLAYING COVER ART & PLAYBACK CARD
                    Rectangle {
                        id: tvNowPlayingCard
                        property var np: root.ui.tvNowPlaying || ({})
                        property string npAccent: np.accentHex || "#38bdf8"
                        Layout.fillWidth: true
                        Layout.preferredHeight: 332
                        radius: 26
                        color: "#181c26"
                        border.width: 1.5
                        border.color: root.hexAlpha(npAccent, 0.5)

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 18
                            spacing: 14

                            Text {
                                text: "NOW PLAYING"
                                color: "#8e97a8"
                                font.pixelSize: 12
                                font.letterSpacing: 1.2
                                font.weight: Font.DemiBold
                            }

                            // Cover Art Box (live artwork image when available, rich Material You cover fallback)
                            Rectangle {
                                Layout.alignment: Qt.AlignHCenter
                                width: 152
                                height: 152
                                radius: 26
                                clip: true
                                color: root.hexAlpha(tvNowPlayingCard.npAccent, 0.22)
                                border.width: 1.5
                                border.color: root.hexAlpha(tvNowPlayingCard.npAccent, 0.6)

                                MaterialIcon {
                                    anchors.centerIn: parent
                                    name: tvNowPlayingCard.np.icon || "tv"
                                    size: 72
                                    color: tvNowPlayingCard.npAccent
                                    visible: !tvCoverImg.visible
                                }

                                Image {
                                    id: tvCoverImg
                                    anchors.fill: parent
                                    fillMode: Image.PreserveAspectCrop
                                    sourceSize.width: 152
                                    sourceSize.height: 152
                                    asynchronous: true
                                    cache: true
                                    smooth: false
                                    visible: (tvNowPlayingCard.np.artworkUrl || "").length > 0 && status === Image.Ready
                                    source: tvNowPlayingCard.np.artworkUrl || ""
                                }
                            }

                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 2
                                Text {
                                    Layout.alignment: Qt.AlignHCenter
                                    text: tvNowPlayingCard.np.title || "TV Standby"
                                    color: "#ffffff"
                                    font.pixelSize: 22
                                    font.weight: Font.Bold
                                    elide: Text.ElideRight
                                }
                                Text {
                                    Layout.alignment: Qt.AlignHCenter
                                    text: tvNowPlayingCard.np.subtitle || "Android TV"
                                    color: "#9aa3b2"
                                    font.pixelSize: 13
                                    elide: Text.ElideRight
                                }
                            }

                            // Playback Transport Controls (Prev | Play/Pause | Next | Back | Home)
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 8
                                Repeater {
                                    model: [
                                        { key: "BACK",             ico: "backspace",     primary: false },
                                        { key: "MEDIA_PREVIOUS",   ico: "skip_previous", primary: false },
                                        { key: "MEDIA_PLAY_PAUSE", ico: "play",          primary: true  },
                                        { key: "MEDIA_NEXT",       ico: "skip_next",     primary: false },
                                        { key: "HOME",             ico: "home",          primary: false }
                                    ]
                                    delegate: Rectangle {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: 44
                                        radius: 14
                                        color: modelData.primary ? tvNowPlayingCard.npAccent : "#262d3d"
                                        MaterialIcon {
                                            anchors.centerIn: parent
                                            name: modelData.ico
                                            size: modelData.primary ? 26 : 22
                                            color: modelData.primary ? "#0b0e14" : "#ffffff"
                                        }
                                        MouseArea {
                                            anchors.fill: parent
                                            onClicked: bridge.sendTvKey(modelData.key)
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // -----------------------------------------------------------------
            // TAB 3: APPS & UTILITIES (Guest Wi-Fi QR, Energy/P1, Afvalkalender)
            // -----------------------------------------------------------------
            Loader {
                id: appsTabLoader
                anchors.fill: parent
                visible: root.currentTab === 3
                active: root.currentTab === 3 || item !== null
                source: "AppsTab.qml"
                onLoaded: {
                    item.ui = Qt.binding(function() { return root.ui })
                    item.accentColor = Qt.binding(function() { return root.accentColor })
                    item.openNotesRequested.connect(function() { root.showNotesModal = true })
                    if (root.requestedAppTool !== "") {
                        item.activeTool = root.requestedAppTool
                        root.requestedAppTool = ""
                    }
                }
            }

            Connections {
                target: root
                function onRequestedAppToolChanged() {
                    if (appsTabLoader.item && root.requestedAppTool !== "") {
                        appsTabLoader.item.activeTool = root.requestedAppTool
                        root.requestedAppTool = ""
                    }
                }
            }

            // -----------------------------------------------------------------
            // TAB 4: SETUP & PAIRING (Wi-Fi + Hue + Android TV + Settings)
            // -----------------------------------------------------------------
            Flickable {
                anchors.fill: parent
                anchors.margins: 16
                visible: root.currentTab === 4
                contentWidth: width
                contentHeight: setupCol.implicitHeight + 92
                boundsBehavior: Flickable.StopAtBounds

                ColumnLayout {
                    id: setupCol
                    width: parent.width
                    spacing: 14

                    // Category Pill Switcher (Network | Display | Buttons | Style | System)
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 6
                        Repeater {
                            model: [
                                { id: "network", label: "Network", ico: "wifi" },
                                { id: "display", label: "Display", ico: "wb_sunny" },
                                { id: "buttons", label: "Buttons", ico: "gamepad" },
                                { id: "style",   label: "Style",   ico: "palette" },
                                { id: "system",  label: "System",  ico: "tune" }
                            ]
                            delegate: Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 38
                                radius: 14
                                color: root.settingsSection === modelData.id ? root.accentColor : "#1c202a"
                                border.color: root.settingsSection === modelData.id ? root.accentColor : "#2a2f3d"
                                Row {
                                    anchors.centerIn: parent
                                    spacing: 4
                                    MaterialIcon {
                                        anchors.verticalCenter: parent.verticalCenter
                                        name: modelData.ico; size: 16
                                        color: root.settingsSection === modelData.id ? "#0b0e14" : "#cbd5e1"
                                    }
                                    Text {
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: modelData.label
                                        color: root.settingsSection === modelData.id ? "#0b0e14" : "#cbd5e1"
                                        font.pixelSize: 12
                                        font.weight: Font.DemiBold
                                    }
                                }
                                MouseArea {
                                    anchors.fill: parent
                                    onClicked: {
                                        bridge.haptic("click")
                                        root.settingsSection = modelData.id
                                    }
                                }
                            }
                        }
                    }

                    // Status toast
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: statusText.implicitHeight + 20
                        radius: 16
                        color: "#1b2838"
                        border.color: root.accentColor
                        visible: (root.ui.statusMessage || "").length > 0
                        Text {
                            id: statusText
                            anchors.fill: parent
                            anchors.margins: 10
                            text: root.ui.statusMessage || ""
                            color: "#e0f2fe"
                            font.pixelSize: 13
                            wrapMode: Text.WordWrap
                        }
                    }

                    // =========================================================
                    // SECTION 1: NETWORK & SMART HOME (Wi-Fi + Hue + Android TV)
                    // =========================================================
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 12
                        visible: root.settingsSection === "network"

                        // Wi-Fi Network Card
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
                                            text: (root.ui.wifi && root.ui.wifi.connected && root.ui.wifi.ssid)
                                                  ? (root.ui.wifi.ssid + " • " + root.ui.wifi.signal + "% • " + ((root.ui.sysInfo && root.ui.sysInfo.ipAddr) || ""))
                                                  : "Not connected"
                                            color: (root.ui.wifi && root.ui.wifi.connected) ? "#34d399" : "#f59e0b"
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
                                    text: "OTA SSH: ssh pi@" + ((root.ui.sysInfo && root.ui.sysInfo.hostname) || "yio") + ".local"
                                    color: "#8891a2"
                                    font.pixelSize: 12
                                }
                            }
                        }

                        // Hue Bridge Pairing + Primary Room Card
                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredHeight: 226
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
                                    text: root.ui.hueBridgeIp || ""
                                    color: "#ffffff"
                                    background: Rectangle { radius: 12; color: "#12151c"; border.color: "#2e3545" }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 10
                                    Button { Layout.fillWidth: true; text: "Discover"; onClicked: bridge.discoverHue() }
                                    Button { Layout.fillWidth: true; text: "Pair (Link Btn)"; onClicked: bridge.pairHue(hueIpField.text) }
                                }
                                Text { text: "PRIMARY ROOM (PHYSICAL ROCKER & MACROS)"; color: "#8891a2"; font.pixelSize: 11; font.letterSpacing: 0.8 }
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 6
                                    Repeater {
                                        model: root.cachedRooms
                                        delegate: Rectangle {
                                            Layout.fillWidth: true
                                            Layout.preferredHeight: 32
                                            radius: 10
                                            property bool isPrimary: (root.cfg.primaryRoomName || "Living Room") === modelData.name
                                            color: isPrimary ? root.accentColor : "#12151c"
                                            border.color: isPrimary ? root.accentColor : "#2e3545"
                                            Text {
                                                anchors.centerIn: parent
                                                width: parent.width - 8
                                                horizontalAlignment: Text.AlignHCenter
                                                elide: Text.ElideRight
                                                text: modelData.name.split(" ")[0]
                                                color: isPrimary ? "#0b0e14" : "#cbd5e1"
                                                font.pixelSize: 12
                                                font.weight: Font.DemiBold
                                            }
                                            MouseArea {
                                                anchors.fill: parent
                                                onClicked: bridge.updateSetting("hue", "primary_room_name", modelData.name)
                                            }
                                        }
                                    }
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
                                    text: root.ui.tvHost || ""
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

                        // HomeWizard P1 Meter Card
                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredHeight: p1CardCol.implicitHeight + 28
                            radius: 22
                            color: "#1c202a"
                            border.color: "#2a2f3d"

                            ColumnLayout {
                                id: p1CardCol
                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                anchors.margins: 14
                                spacing: 8
                                RowLayout {
                                    Layout.fillWidth: true
                                    MaterialIcon { name: "electric_meter"; size: 20; color: "#f59e0b" }
                                    Text { text: "HomeWizard P1 Meter"; color: "#ffffff"; font.pixelSize: 16; font.weight: Font.DemiBold }
                                    Item { Layout.fillWidth: true }
                                    Text {
                                        property bool ok: root.ui.energy && root.ui.energy.p1 && root.ui.energy.p1.connected === true
                                        text: ok ? "Connected" : "Not set"
                                        color: ok ? "#34d399" : "#94a3b8"
                                        font.pixelSize: 12
                                        font.weight: Font.DemiBold
                                    }
                                }
                                TextField {
                                    id: p1IpField
                                    Layout.fillWidth: true
                                    placeholderText: "P1 Meter IP (e.g. 192.168.2.40)"
                                    text: root.cfg.p1Host || ""
                                    color: "#ffffff"
                                    background: Rectangle { radius: 12; color: "#12151c"; border.color: "#2e3545" }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 10
                                    Button { Layout.fillWidth: true; text: "Discover"; onClicked: bridge.discoverP1() }
                                    Button {
                                        Layout.fillWidth: true
                                        text: "Save P1"
                                        onClicked: {
                                            bridge.updateSetting("household", "p1_host", p1IpField.text)
                                            bridge.refreshHousehold()
                                        }
                                    }
                                }
                            }
                        }

                        // Guest Wi-Fi QR Code Configuration Card
                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredHeight: gwCardCol.implicitHeight + 28
                            radius: 22
                            color: "#1c202a"
                            border.color: "#2a2f3d"

                            ColumnLayout {
                                id: gwCardCol
                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                anchors.margins: 14
                                spacing: 8
                                RowLayout {
                                    Layout.fillWidth: true
                                    MaterialIcon { name: "qr_code"; size: 20; color: "#34d399" }
                                    Text { text: "Guest Wi-Fi QR Code"; color: "#ffffff"; font.pixelSize: 16; font.weight: Font.DemiBold }
                                }
                                Text {
                                    text: "Shown in Apps & Tools. Leave SSID blank to share current Wi-Fi."
                                    color: "#8891a2"
                                    font.pixelSize: 11
                                    wrapMode: Text.WordWrap
                                    Layout.fillWidth: true
                                }
                                TextField {
                                    id: gwSsidField
                                    Layout.fillWidth: true
                                    placeholderText: "Guest SSID (blank = current Wi-Fi)"
                                    text: root.cfg.guestWifiSsid || ""
                                    color: "#ffffff"
                                    background: Rectangle { radius: 12; color: "#12151c"; border.color: "#2e3545" }
                                }
                                TextField {
                                    id: gwPwdField
                                    Layout.fillWidth: true
                                    placeholderText: "Guest Wi-Fi Password"
                                    text: root.cfg.guestWifiPassword || ""
                                    color: "#ffffff"
                                    background: Rectangle { radius: 12; color: "#12151c"; border.color: "#2e3545" }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 8
                                    Repeater {
                                        model: [
                                            { val: "WPA",    lbl: "WPA / WPA2" },
                                            { val: "nopass", lbl: "Open" }
                                        ]
                                        delegate: Rectangle {
                                            Layout.fillWidth: true; Layout.preferredHeight: 34; radius: 10
                                            property bool active: (root.cfg.guestWifiSecurity || "WPA") === modelData.val
                                            color: active ? root.accentColor : "#12151c"
                                            border.color: active ? root.accentColor : "#2e3545"
                                            Text { anchors.centerIn: parent; text: modelData.lbl; color: active ? "#0b0e14" : "#cbd5e1"; font.pixelSize: 12; font.weight: Font.DemiBold }
                                            MouseArea { anchors.fill: parent; onClicked: bridge.updateSetting("household", "guest_wifi_security", modelData.val) }
                                        }
                                    }
                                    Button {
                                        text: "Save QR"
                                        onClicked: {
                                            bridge.updateSetting("household", "guest_wifi_ssid", gwSsidField.text)
                                            bridge.updateSetting("household", "guest_wifi_password", gwPwdField.text)
                                        }
                                    }
                                }
                            }
                        }

                    }

                    // =========================================================
                    // SECTION 2: DISPLAY, SLEEP & POWER
                    // =========================================================
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 12
                        visible: root.settingsSection === "display"

                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredHeight: dispCardCol.implicitHeight + 28
                            radius: 22
                            color: "#1c202a"
                            border.color: "#2a2f3d"

                            ColumnLayout {
                                id: dispCardCol
                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                anchors.margins: 14
                                spacing: 10
                                Text { text: "Sharp 3.5\" Display & Backlight"; color: "#ffffff"; font.pixelSize: 16; font.weight: Font.DemiBold }
                                RowLayout {
                                    Layout.fillWidth: true
                                    Text { text: "Auto-Brightness (APDS-9960)"; color: "#e2e8f0"; font.pixelSize: 14 }
                                    Item { Layout.fillWidth: true }
                                    Switch {
                                        checked: root.cfg.autoBrightness !== false
                                        onToggled: bridge.updateSetting("hardware", "auto_brightness", checked)
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    Text { text: "Manual Brightness (GPIO12 PWM)"; color: "#94a3b8"; font.pixelSize: 13 }
                                    Item { Layout.fillWidth: true }
                                    Text { text: (root.cfg.manualBrightness || 80) + "%"; color: root.accentColor; font.pixelSize: 13; font.weight: Font.Bold }
                                }
                                Slider {
                                    Layout.fillWidth: true
                                    from: 10; to: 100; stepSize: 5
                                    value: root.cfg.manualBrightness || 80
                                    onMoved: bridge.updateSetting("hardware", "manual_brightness", Math.round(value))
                                }
                                Text { text: "SCREEN SLEEP TIMEOUT"; color: "#8891a2"; font.pixelSize: 11; font.letterSpacing: 0.8 }
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 6
                                    Repeater {
                                        model: [
                                            { val: 15,  lbl: "15s" },
                                            { val: 25,  lbl: "25s" },
                                            { val: 60,  lbl: "60s" },
                                            { val: 120, lbl: "2m" },
                                            { val: 0,   lbl: "Never" }
                                        ]
                                        delegate: Rectangle {
                                            Layout.fillWidth: true; Layout.preferredHeight: 34; radius: 10
                                            property bool active: (root.cfg.sleepTimeoutSec !== undefined ? root.cfg.sleepTimeoutSec : 25) === modelData.val
                                            color: active ? root.accentColor : "#12151c"
                                            border.color: active ? root.accentColor : "#2e3545"
                                            Text { anchors.centerIn: parent; text: modelData.lbl; color: active ? "#0b0e14" : "#cbd5e1"; font.pixelSize: 12; font.weight: Font.DemiBold }
                                            MouseArea { anchors.fill: parent; onClicked: bridge.updateSetting("hardware", "sleep_timeout_sec", modelData.val) }
                                        }
                                    }
                                }
                            }
                        }

                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredHeight: sensorsCardCol.implicitHeight + 28
                            radius: 22
                            color: "#1c202a"
                            border.color: "#2a2f3d"

                            ColumnLayout {
                                id: sensorsCardCol
                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                anchors.margins: 14
                                spacing: 10
                                Text { text: "Always-On Display, Sensors & Battery"; color: "#ffffff"; font.pixelSize: 16; font.weight: Font.DemiBold }
                                RowLayout {
                                    Layout.fillWidth: true
                                    ColumnLayout {
                                        spacing: 1
                                        Text { text: "Always-On Display"; color: "#e2e8f0"; font.pixelSize: 14; font.weight: Font.Medium }
                                        Text { text: "Show moving clock when idle on battery"; color: "#8891a2"; font.pixelSize: 11 }
                                    }
                                    Item { Layout.fillWidth: true }
                                    Switch {
                                        checked: root.cfg.alwaysOnClock !== false
                                        onToggled: bridge.updateSetting("hardware", "always_on_clock", checked)
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    ColumnLayout {
                                        spacing: 1
                                        Text { text: "Always-On Display in Dock"; color: "#e2e8f0"; font.pixelSize: 14; font.weight: Font.Medium }
                                        Text { text: "Show moving clock when idle in charger dock"; color: "#8891a2"; font.pixelSize: 11 }
                                    }
                                    Item { Layout.fillWidth: true }
                                    Switch {
                                        checked: root.cfg.dockStandbyClock !== false
                                        onToggled: bridge.updateSetting("hardware", "dock_standby_clock", checked)
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    Text { text: "Proximity Hand-Wave Wake"; color: "#e2e8f0"; font.pixelSize: 14 }
                                    Item { Layout.fillWidth: true }
                                    Switch {
                                        checked: root.cfg.proximityWake !== false
                                        onToggled: bridge.updateSetting("hardware", "proximity_wake", checked)
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    Text { text: "Keep Awake on YIO Dock"; color: "#e2e8f0"; font.pixelSize: 14 }
                                    Item { Layout.fillWidth: true }
                                    Switch {
                                        checked: root.cfg.keepAwakeOnDock !== false
                                        onToggled: bridge.updateSetting("hardware", "keep_awake_on_dock", checked)
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 6
                                    Text { text: "Low Battery Alert:"; color: "#94a3b8"; font.pixelSize: 13 }
                                    Item { Layout.fillWidth: true }
                                    Repeater {
                                        model: [10, 15, 20]
                                        delegate: Rectangle {
                                            width: 52; height: 30; radius: 10
                                            property bool active: (root.cfg.lowBatteryPct || 15) === modelData
                                            color: active ? root.accentColor : "#12151c"
                                            border.color: active ? root.accentColor : "#2e3545"
                                            Text { anchors.centerIn: parent; text: modelData + "%"; color: active ? "#0b0e14" : "#cbd5e1"; font.pixelSize: 12; font.weight: Font.DemiBold }
                                            MouseArea { anchors.fill: parent; onClicked: bridge.updateSetting("hardware", "low_battery_pct", modelData) }
                                        }
                                    }
                                }
                            }
                        }
                    }

                    // =========================================================
                    // SECTION 3: PHYSICAL BUTTONS & HAPTICS
                    // =========================================================
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 12
                        visible: root.settingsSection === "buttons"

                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredHeight: hapticsCardCol.implicitHeight + 28
                            radius: 22
                            color: "#1c202a"
                            border.color: "#2a2f3d"

                            ColumnLayout {
                                id: hapticsCardCol
                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                anchors.margins: 14
                                spacing: 10
                                RowLayout {
                                    Layout.fillWidth: true
                                    Text { text: "Haptics (DRV2605)"; color: "#ffffff"; font.pixelSize: 16; font.weight: Font.DemiBold }
                                    Item { Layout.fillWidth: true }
                                    Button { text: "Test Buzz"; onClicked: bridge.haptic("buzz") }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    Text { text: "Enable Haptic Feedback"; color: "#e2e8f0"; font.pixelSize: 14 }
                                    Item { Layout.fillWidth: true }
                                    Switch {
                                        checked: root.cfg.hapticsEnabled !== false
                                        onToggled: bridge.updateSetting("hardware", "haptics_enabled", checked)
                                    }
                                }
                                Text { text: "HAPTIC STRENGTH"; color: "#8891a2"; font.pixelSize: 11; font.letterSpacing: 0.8 }
                                RowLayout {
                                    Layout.fillWidth: true; spacing: 8
                                    Repeater {
                                        model: [
                                            { val: "soft",   lbl: "Soft" },
                                            { val: "medium", lbl: "Medium" },
                                            { val: "strong", lbl: "Strong" }
                                        ]
                                        delegate: Rectangle {
                                            Layout.fillWidth: true; Layout.preferredHeight: 34; radius: 10
                                            property bool active: (root.cfg.hapticStrength || "medium") === modelData.val
                                            color: active ? root.accentColor : "#12151c"
                                            border.color: active ? root.accentColor : "#2e3545"
                                            Text { anchors.centerIn: parent; text: modelData.lbl; color: active ? "#0b0e14" : "#cbd5e1"; font.pixelSize: 12; font.weight: Font.DemiBold }
                                            MouseArea { anchors.fill: parent; onClicked: bridge.updateSetting("hardware", "haptic_strength", modelData.val) }
                                        }
                                    }
                                }
                            }
                        }

                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredHeight: btnMapCardCol.implicitHeight + 28
                            radius: 22
                            color: "#1c202a"
                            border.color: "#2a2f3d"

                            ColumnLayout {
                                id: btnMapCardCol
                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                anchors.margins: 14
                                spacing: 10
                                Text { text: "Physical Button Behavior"; color: "#ffffff"; font.pixelSize: 16; font.weight: Font.DemiBold }

                                Text { text: "LONG-PRESS THRESHOLD"; color: "#8891a2"; font.pixelSize: 11; font.letterSpacing: 0.8 }
                                RowLayout {
                                    Layout.fillWidth: true; spacing: 8
                                    Repeater {
                                        model: [300, 500, 800]
                                        delegate: Rectangle {
                                            Layout.fillWidth: true; Layout.preferredHeight: 34; radius: 10
                                            property bool active: (root.cfg.longPressMs || 500) === modelData
                                            color: active ? root.accentColor : "#12151c"
                                            border.color: active ? root.accentColor : "#2e3545"
                                            Text { anchors.centerIn: parent; text: modelData + " ms"; color: active ? "#0b0e14" : "#cbd5e1"; font.pixelSize: 12; font.weight: Font.DemiBold }
                                            MouseArea { anchors.fill: parent; onClicked: bridge.updateSetting("hardware", "long_press_ms", modelData) }
                                        }
                                    }
                                }

                                Text { text: "CHANNEL ROCKER (+/-)"; color: "#8891a2"; font.pixelSize: 11; font.letterSpacing: 0.8 }
                                RowLayout {
                                    Layout.fillWidth: true; spacing: 6
                                    Repeater {
                                        model: [
                                            { val: "hue_dim",    lbl: "Dim Hue" },
                                            { val: "tv_channel", lbl: "TV Ch" },
                                            { val: "tv_volume",  lbl: "TV Vol" }
                                        ]
                                        delegate: Rectangle {
                                            Layout.fillWidth: true; Layout.preferredHeight: 34; radius: 10
                                            property bool active: (root.cfg.channelRockerAction || "hue_dim") === modelData.val
                                            color: active ? root.accentColor : "#12151c"
                                            border.color: active ? root.accentColor : "#2e3545"
                                            Text { anchors.centerIn: parent; text: modelData.lbl; color: active ? "#0b0e14" : "#cbd5e1"; font.pixelSize: 12; font.weight: Font.DemiBold }
                                            MouseArea { anchors.fill: parent; onClicked: bridge.updateSetting("hardware", "channel_rocker_action", modelData.val) }
                                        }
                                    }
                                }

                                Text { text: "HOLD MUTE SHORTCUT"; color: "#8891a2"; font.pixelSize: 11; font.letterSpacing: 0.8 }
                                RowLayout {
                                    Layout.fillWidth: true; spacing: 6
                                    Repeater {
                                        model: [
                                            { val: "toggle_room", lbl: "Toggle Room" },
                                            { val: "movie_mode",  lbl: "Movie Mode" },
                                            { val: "all_off",     lbl: "All Off" }
                                        ]
                                        delegate: Rectangle {
                                            Layout.fillWidth: true; Layout.preferredHeight: 34; radius: 10
                                            property bool active: (root.cfg.holdMuteAction || "toggle_room") === modelData.val
                                            color: active ? root.accentColor : "#12151c"
                                            border.color: active ? root.accentColor : "#2e3545"
                                            Text { anchors.centerIn: parent; text: modelData.lbl; color: active ? "#0b0e14" : "#cbd5e1"; font.pixelSize: 12; font.weight: Font.DemiBold }
                                            MouseArea { anchors.fill: parent; onClicked: bridge.updateSetting("hardware", "hold_mute_action", modelData.val) }
                                        }
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    ColumnLayout {
                                        spacing: 1
                                        Text { text: "Context-Aware Standby Buttons"; color: "#e2e8f0"; font.pixelSize: 14 }
                                        Text { text: "When TV is off, Vol/D-pad dims Hue lights"; color: "#8891a2"; font.pixelSize: 11 }
                                    }
                                    Item { Layout.fillWidth: true }
                                    Switch {
                                        checked: root.cfg.contextAwareButtons !== false
                                        onToggled: bridge.updateSetting("hardware", "context_aware_buttons", checked)
                                    }
                                }
                            }
                        }

                        // Visual Button Remapper (All 13 Physical Buttons)
                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredHeight: remapCardCol.implicitHeight + 28
                            radius: 22
                            color: "#1c202a"
                            border.color: "#2a2f3d"

                            ColumnLayout {
                                id: remapCardCol
                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                anchors.margins: 14
                                spacing: 8
                                RowLayout {
                                    Layout.fillWidth: true
                                    Text { text: "Remap All 13 Buttons"; color: "#ffffff"; font.pixelSize: 16; font.weight: Font.DemiBold }
                                    Item { Layout.fillWidth: true }
                                    Button { text: "Reset All"; onClicked: bridge.resetButtonMap() }
                                }
                                Text {
                                    text: "Tap Short or Long to assign any Hue light, room, scene, macro, or TV key."
                                    color: "#8891a2"
                                    font.pixelSize: 11
                                    wrapMode: Text.WordWrap
                                    Layout.fillWidth: true
                                }
                                Repeater {
                                    model: root.physicalButtons
                                    delegate: Rectangle {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: 62
                                        radius: 14
                                        color: "#12151c"
                                        border.color: "#262c3a"
                                        property var curMap: (root.cfg.buttonMap && root.cfg.buttonMap[modelData.id]) ? root.cfg.buttonMap[modelData.id] : ({})
                                        property string shortAct: curMap.short || ""
                                        property string longAct: curMap.long || ""

                                        ColumnLayout {
                                            anchors.fill: parent
                                            anchors.margins: 8
                                            spacing: 4
                                            Text {
                                                text: modelData.label
                                                color: "#f1f5f9"
                                                font.pixelSize: 12
                                                font.weight: Font.DemiBold
                                            }
                                            RowLayout {
                                                Layout.fillWidth: true
                                                spacing: 6
                                                Rectangle {
                                                    Layout.fillWidth: true; Layout.preferredHeight: 26; radius: 8
                                                    color: shortAct.length > 0 ? root.hexAlpha(root.accentColor, 0.22) : "#1c202a"
                                                    border.color: shortAct.length > 0 ? root.accentColor : "#2e3545"
                                                    Text {
                                                        anchors.centerIn: parent; width: parent.width - 10
                                                        elide: Text.ElideRight; horizontalAlignment: Text.AlignHCenter
                                                        text: "Short: " + root.formatButtonAction(shortAct)
                                                        color: shortAct.length > 0 ? "#ffffff" : "#94a3b8"
                                                        font.pixelSize: 11
                                                    }
                                                    MouseArea {
                                                        anchors.fill: parent
                                                        onClicked: {
                                                            bridge.haptic("click")
                                                            root.remapButtonId = modelData.id
                                                            root.remapButtonLabel = modelData.label
                                                            root.remapPressType = "short"
                                                        }
                                                    }
                                                }
                                                Rectangle {
                                                    Layout.fillWidth: true; Layout.preferredHeight: 26; radius: 8
                                                    color: longAct.length > 0 ? root.hexAlpha(root.accentColor, 0.22) : "#1c202a"
                                                    border.color: longAct.length > 0 ? root.accentColor : "#2e3545"
                                                    Text {
                                                        anchors.centerIn: parent; width: parent.width - 10
                                                        elide: Text.ElideRight; horizontalAlignment: Text.AlignHCenter
                                                        text: "Long: " + root.formatButtonAction(longAct)
                                                        color: longAct.length > 0 ? "#ffffff" : "#94a3b8"
                                                        font.pixelSize: 11
                                                    }
                                                    MouseArea {
                                                        anchors.fill: parent
                                                        onClicked: {
                                                            bridge.haptic("click")
                                                            root.remapButtonId = modelData.id
                                                            root.remapButtonLabel = modelData.label
                                                            root.remapPressType = "long"
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }

                    // =========================================================
                    // SECTION 4: APPEARANCE, CLOCK, WEATHER & AFVALKALENDER
                    // =========================================================
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 12
                        visible: root.settingsSection === "style"

                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredHeight: styleCardCol.implicitHeight + 28
                            radius: 22
                            color: "#1c202a"
                            border.color: "#2a2f3d"

                            ColumnLayout {
                                id: styleCardCol
                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                anchors.margins: 14
                                spacing: 10
                                Text { text: "Appearance & Units"; color: "#ffffff"; font.pixelSize: 16; font.weight: Font.DemiBold }

                                Text { text: "ACCENT COLOR"; color: "#8891a2"; font.pixelSize: 11; font.letterSpacing: 0.8 }
                                RowLayout {
                                    Layout.fillWidth: true; spacing: 8
                                    Repeater {
                                        model: root.accentPresets
                                        delegate: Rectangle {
                                            Layout.fillWidth: true; Layout.preferredHeight: 36; radius: 12
                                            color: modelData.hex
                                            border.width: (root.cfg.accentHex || "#38bdf8") === modelData.hex ? 3 : 0
                                            border.color: "#ffffff"
                                            MouseArea { anchors.fill: parent; onClicked: bridge.updateSetting("ui", "accent_hex", modelData.hex) }
                                        }
                                    }
                                }

                                Text { text: "DEFAULT START TAB"; color: "#8891a2"; font.pixelSize: 11; font.letterSpacing: 0.8 }
                                RowLayout {
                                    Layout.fillWidth: true; spacing: 6
                                    Repeater {
                                        model: [
                                            { idx: 0, lbl: "Home",   ico: "home" },
                                            { idx: 1, lbl: "Lights", ico: "lightbulb" },
                                            { idx: 2, lbl: "TV",     ico: "tv" },
                                            { idx: 3, lbl: "Apps",   ico: "apps" }
                                        ]
                                        delegate: Rectangle {
                                            Layout.fillWidth: true; Layout.preferredHeight: 34; radius: 10
                                            property bool active: (root.cfg.defaultTab || 0) === modelData.idx
                                            color: active ? root.accentColor : "#12151c"
                                            border.color: active ? root.accentColor : "#2e3545"
                                            Row {
                                                anchors.centerIn: parent; spacing: 4
                                                MaterialIcon { anchors.verticalCenter: parent.verticalCenter; name: modelData.ico; size: 15; color: active ? "#0b0e14" : "#cbd5e1" }
                                                Text { anchors.verticalCenter: parent.verticalCenter; text: modelData.lbl; color: active ? "#0b0e14" : "#cbd5e1"; font.pixelSize: 11; font.weight: Font.DemiBold }
                                            }
                                            MouseArea { anchors.fill: parent; onClicked: bridge.updateSetting("ui", "default_tab", modelData.idx) }
                                        }
                                    }
                                }

                                RowLayout {
                                    Layout.fillWidth: true
                                    Text { text: "Daily Cloud Wallpaper"; color: "#e2e8f0"; font.pixelSize: 14 }
                                    Item { Layout.fillWidth: true }
                                    Switch {
                                        checked: root.cfg.dailyWallpaper !== false
                                        onToggled: bridge.updateSetting("ui", "daily_wallpaper", checked)
                                    }
                                }

                                RowLayout {
                                    Layout.fillWidth: true
                                    Text { text: "24-Hour Clock"; color: "#e2e8f0"; font.pixelSize: 14 }
                                    Item { Layout.fillWidth: true }
                                    Switch {
                                        checked: root.cfg.clock24h !== false
                                        onToggled: bridge.updateSetting("ui", "clock_24h", checked)
                                    }
                                }

                                RowLayout {
                                    Layout.fillWidth: true; spacing: 8
                                    Text { text: "Temperature Unit"; color: "#e2e8f0"; font.pixelSize: 14 }
                                    Item { Layout.fillWidth: true }
                                    Repeater {
                                        model: ["C", "F"]
                                        delegate: Rectangle {
                                            width: 48; height: 30; radius: 10
                                            property bool active: (root.cfg.tempUnit || "C") === modelData
                                            color: active ? root.accentColor : "#12151c"
                                            border.color: active ? root.accentColor : "#2e3545"
                                            Text { anchors.centerIn: parent; text: "°" + modelData; color: active ? "#0b0e14" : "#cbd5e1"; font.pixelSize: 12; font.weight: Font.Bold }
                                            MouseArea { anchors.fill: parent; onClicked: bridge.updateSetting("ui", "temp_unit", modelData) }
                                        }
                                    }
                                }
                            }
                        }

                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredHeight: weatherLocCol.implicitHeight + 28
                            radius: 22
                            color: "#1c202a"
                            border.color: "#2a2f3d"

                            ColumnLayout {
                                id: weatherLocCol
                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                anchors.margins: 14
                                spacing: 10
                                Text { text: "Weather Location (Open-Meteo)"; color: "#ffffff"; font.pixelSize: 16; font.weight: Font.DemiBold }
                                GridLayout {
                                    Layout.fillWidth: true
                                    columns: 3
                                    columnSpacing: 8
                                    rowSpacing: 8
                                    Repeater {
                                        model: root.cachedCities
                                        delegate: Rectangle {
                                            Layout.fillWidth: true; Layout.preferredHeight: 34; radius: 10
                                            property bool active: (root.cfg.weatherCity || "Doetinchem") === modelData
                                            color: active ? root.accentColor : "#12151c"
                                            border.color: active ? root.accentColor : "#2e3545"
                                            Text { anchors.centerIn: parent; text: modelData; color: active ? "#0b0e14" : "#cbd5e1"; font.pixelSize: 12; font.weight: Font.DemiBold }
                                            MouseArea { anchors.fill: parent; onClicked: bridge.updateSetting("ui", "weather_city", modelData) }
                                        }
                                    }
                                }
                            }
                        }

                        // Afvalkalender (Oude IJsselstreek) Address Card
                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredHeight: afvalCfgCol.implicitHeight + 28
                            radius: 22
                            color: "#1c202a"
                            border.color: "#2a2f3d"

                            ColumnLayout {
                                id: afvalCfgCol
                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                anchors.margins: 14
                                spacing: 8
                                RowLayout {
                                    Layout.fillWidth: true
                                    MaterialIcon { name: "recycling"; size: 20; color: "#34d399" }
                                    Text { text: "Afvalkalender (Oude IJsselstreek)"; color: "#ffffff"; font.pixelSize: 15; font.weight: Font.DemiBold }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 8
                                    TextField {
                                        id: afvalPcField
                                        Layout.fillWidth: true
                                        placeholderText: "Postcode (7064GM)"
                                        text: root.cfg.afvalPostcode || "7064GM"
                                        color: "#ffffff"
                                        background: Rectangle { radius: 12; color: "#12151c"; border.color: "#2e3545" }
                                    }
                                    TextField {
                                        id: afvalHnField
                                        Layout.preferredWidth: 100
                                        placeholderText: "Nr (13A)"
                                        text: root.cfg.afvalHouseNumber || "13A"
                                        color: "#ffffff"
                                        background: Rectangle { radius: 12; color: "#12151c"; border.color: "#2e3545" }
                                    }
                                }
                                Button {
                                    Layout.fillWidth: true
                                    text: "Save & Sync Afvalkalender"
                                    onClicked: {
                                        bridge.updateSetting("household", "afval_postcode", afvalPcField.text)
                                        bridge.updateSetting("household", "afval_house_number", afvalHnField.text)
                                        bridge.refreshHousehold()
                                    }
                                }
                            }
                        }
                    }

                    // =========================================================
                    // SECTION 5: SYSTEM, CALIBRATION & MAINTENANCE
                    // =========================================================
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 12
                        visible: root.settingsSection === "system"

                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredHeight: sysInfoCardCol.implicitHeight + 28
                            radius: 22
                            color: "#1c202a"
                            border.color: "#2a2f3d"

                            ColumnLayout {
                                id: sysInfoCardCol
                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                anchors.margins: 14
                                spacing: 8
                                Text { text: "Local Services & Hardware"; color: "#ffffff"; font.pixelSize: 16; font.weight: Font.DemiBold }
                                Text {
                                    text: "Web Portal: http://" + ((root.ui.sysInfo && root.ui.sysInfo.ipAddr) || "127.0.0.1") + ":8080"
                                    color: root.accentColor
                                    font.pixelSize: 13
                                    font.weight: Font.DemiBold
                                }
                                Text {
                                    text: "BQ27441: " + root.ui.batteryPct + "% • " + root.ui.batteryVoltageMv + " mV • " + root.ui.batteryMa + " mA • SoH " + root.ui.batterySohPct + "%"
                                    color: "#94a3b8"
                                    font.pixelSize: 12
                                }
                                Text {
                                    text: "Pi Zero W: " + ((root.ui.sysInfo && root.ui.sysInfo.ipAddr) || "127.0.0.1")
                                        + " • " + (root.ui.isMockHw ? "Desktop Mock" : "YIO PCB")
                                        + ((root.ui.sysInfo && root.ui.sysInfo.cpuTempC) ? (" • " + root.ui.sysInfo.cpuTempC + "°C") : "")
                                    color: "#8891a2"
                                    font.pixelSize: 12
                                }
                            }
                        }

                        // Touchscreen Calibration Card (Goodix GT9271 evdev)
                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredHeight: touchCardCol.implicitHeight + 28
                            radius: 22
                            color: "#1c202a"
                            border.color: "#2a2f3d"

                            ColumnLayout {
                                id: touchCardCol
                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                anchors.margins: 14
                                spacing: 8
                                RowLayout {
                                    Layout.fillWidth: true
                                    MaterialIcon { name: "touch"; size: 20; color: root.accentColor }
                                    Text { text: "Touchscreen Calibration"; color: "#ffffff"; font.pixelSize: 16; font.weight: Font.DemiBold }
                                }
                                Text { text: "INPUT DEVICE"; color: "#8891a2"; font.pixelSize: 11; font.letterSpacing: 0.8 }
                                TextField {
                                    id: touchDevField
                                    Layout.fillWidth: true
                                    placeholderText: "/dev/input/event0"
                                    text: root.cfg.touchDevice || "/dev/input/event0"
                                    color: "#ffffff"
                                    background: Rectangle { radius: 12; color: "#12151c"; border.color: "#2e3545" }
                                }
                                Text { text: "EVDEV PARAMETERS (RESTART APP TO APPLY)"; color: "#8891a2"; font.pixelSize: 11; font.letterSpacing: 0.8 }
                                TextField {
                                    id: touchParField
                                    Layout.fillWidth: true
                                    placeholderText: "rotate=90:invertx"
                                    text: root.cfg.touchParams || "rotate=90:invertx"
                                    color: "#ffffff"
                                    background: Rectangle { radius: 12; color: "#12151c"; border.color: "#2e3545" }
                                }
                                Button {
                                    Layout.fillWidth: true
                                    text: "Save Touch Config"
                                    onClicked: {
                                        bridge.updateSetting("hardware", "touch_device", touchDevField.text)
                                        bridge.updateSetting("hardware", "touch_params", touchParField.text)
                                    }
                                }
                            }
                        }

                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredHeight: maintCardCol.implicitHeight + 28
                            radius: 22
                            color: "#1c202a"
                            border.color: "#2a2f3d"

                            ColumnLayout {
                                id: maintCardCol
                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                anchors.margins: 14
                                spacing: 10
                                Text { text: "Maintenance & About"; color: "#ffffff"; font.pixelSize: 16; font.weight: Font.DemiBold }
                                Button {
                                    Layout.fillWidth: true
                                    text: "Update from GitHub"
                                    onClicked: bridge.systemAction("update_github")
                                }
                                RowLayout {
                                    Layout.fillWidth: true; spacing: 8
                                    Button { Layout.fillWidth: true; text: "Restart App"; onClicked: bridge.systemAction("restart_app") }
                                    Button { Layout.fillWidth: true; text: "Reboot Pi"; onClicked: bridge.systemAction("reboot_pi") }
                                }
                                Button {
                                    Layout.fillWidth: true
                                    text: "Reset Preferences to Defaults"
                                    onClicked: bridge.resetSettings()
                                }
                                Text {
                                    text: "YIO Remote v1 Revival • Qt5/QML • OTA: ./deploy/sync_pi.sh"
                                    color: "#6b7485"
                                    font.pixelSize: 11
                                }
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
                visible: root.activeRoom !== null || root.activeLight !== null
                z: 20

                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 18
                    spacing: 14

                    RowLayout {
                        Layout.fillWidth: true
                        MaterialIcon { name: root.activeRoom ? root.activeRoom.icon : "lightbulb"; size: 28; color: "#fde68a" }
                        Text {
                            Layout.leftMargin: 8
                            text: root.activeRoom ? root.activeRoom.name : (root.activeLight ? root.activeLight.name : "")
                            color: "#ffffff"; font.pixelSize: 20; font.weight: Font.Bold
                        }
                        Item { Layout.fillWidth: true }
                        Button { text: "Done"; onClicked: { root.activeRoom = null; root.activeLight = null } }
                    }

                    Text { text: "BRIGHTNESS"; color: "#8e97a8"; font.pixelSize: 12; font.letterSpacing: 1 }
                    Slider {
                        Layout.fillWidth: true
                        from: 1; to: 100
                        value: root.activeRoom ? root.activeRoom.brightness : (root.activeLight ? root.activeLight.brightness : 50)
                        onMoved: if (root.activeRoom) bridge.setRoomBrightness(root.activeRoom.groupedLightId, Math.round(value)); else if (root.activeLight) bridge.setLightBrightness(root.activeLight.id, Math.round(value))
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
                                    onClicked: if (root.activeRoom) bridge.setRoomColor(root.activeRoom.groupedLightId, modelData); else if (root.activeLight) bridge.setLightColor(root.activeLight.id, modelData)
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
                        text: (root.ui.wifi && root.ui.wifi.scanning)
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
                        model: (root.ui.wifi && root.ui.wifi.networks) || []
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
                                        text: modelData.ssid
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
                                MaterialIcon { visible: modelData.active; name: "check"; size: 18; color: "#34d399" }
                                MaterialIcon { name: "wifi"; size: 18; color: "#cbd5e1" }
                                Text {
                                    text: modelData.signal + "%"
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

    }

    // =========================================================================
    // FLOATING HAMBURGER MENU FAB (Bottom-Right Corner — replaces bottom nav bar)
    // =========================================================================
    Rectangle {
        id: navFab
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.rightMargin: 16
        anchors.bottomMargin: 16
        width: 56
        height: 56
        radius: 18
        z: 55
        color: root.showNavMenu ? "#242a38" : root.accentColor
        border.width: 1
        border.color: root.showNavMenu ? "#475569" : "#ffffff"
        visible: !dockClockOverlay.visible && !touchKeyboard.isOpen && root.remapButtonId === "" && !root.showWeatherModal && !root.showNotesModal

        MaterialIcon {
            anchors.centerIn: parent
            name: root.showNavMenu ? "close" : "menu"
            size: 28
            color: root.showNavMenu ? "#ffffff" : "#0b0e14"
        }

        MouseArea {
            anchors.fill: parent
            onClicked: {
                bridge.haptic("click")
                root.showNavMenu = !root.showNavMenu
            }
        }
    }

    // Floating Material You Navigation Menu Sheet
    Rectangle {
        id: navDrawerBackdrop
        anchors.fill: parent
        color: "#aa080a0f"
        z: 54
        visible: root.showNavMenu

        MouseArea {
            anchors.fill: parent
            onClicked: root.showNavMenu = false
        }

        Rectangle {
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            anchors.rightMargin: 16
            anchors.bottomMargin: 82
            width: 226
            height: navMenuCol.implicitHeight + 24
            radius: 24
            color: "#161a24"
            border.width: 1
            border.color: "#2d3548"

            MouseArea { anchors.fill: parent }

            ColumnLayout {
                id: navMenuCol
                anchors.fill: parent
                anchors.margins: 12
                spacing: 6

                Repeater {
                    model: [
                        { idx: 0, icon: "home",      label: "Home" },
                        { idx: 1, icon: "lightbulb", label: "Lights" },
                        { idx: 2, icon: "tv",        label: "TV" },
                        { idx: 3, icon: "apps",      label: "Apps & Tools" },
                        { idx: 4, icon: "settings",  label: "Setup" }
                    ]
                    delegate: Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 48
                        radius: 16
                        property bool active: root.currentTab === modelData.idx
                        color: active ? root.hexAlpha(root.accentColor, 0.25) : "transparent"
                        border.width: active ? 1 : 0
                        border.color: active ? root.accentColor : "transparent"

                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 14
                            anchors.rightMargin: 14
                            spacing: 12
                            MaterialIcon {
                                name: modelData.icon
                                size: 22
                                color: active ? root.accentColor : "#cbd5e1"
                            }
                            Text {
                                text: modelData.label
                                color: active ? "#ffffff" : "#cbd5e1"
                                font.pixelSize: 15
                                font.weight: active ? Font.Bold : Font.Medium
                                Layout.fillWidth: true
                            }
                        }

                        MouseArea {
                            anchors.fill: parent
                            onClicked: {
                                bridge.haptic("click")
                                root.showNavMenu = false
                                root.activeRoom = null
                                root.activeLight = null
                                root.showPinModal = false
                                root.showWifiModal = false
                                root.showNotesModal = false
                                root.showWeatherModal = false
                                root.remapButtonId = ""
                                touchKeyboard.userHidden = true
                                if (modelData.idx === 3 && appsTabLoader.item) {
                                    appsTabLoader.item.activeTool = ""
                                }
                                root.currentTab = modelData.idx
                            }
                        }
                    }
                }
            }
        }
    }

    // =========================================================================
    // PHYSICAL BUTTON REMAP PICKER OVERLAY (Short / Long Action Selector)
    // =========================================================================
    Rectangle {
        id: btnRemapOverlay
        anchors.fill: parent
        color: "#111318"
        visible: root.remapButtonId !== ""
        z: 45

        MouseArea { anchors.fill: parent }

        function pickAction(spec) {
            bridge.setButtonMapping(root.remapButtonId, root.remapPressType, spec)
            root.remapButtonId = ""
        }

        property string currentAssigned: {
            if (!root.remapButtonId) return ""
            var bm = (root.cfg && root.cfg.buttonMap) ? root.cfg.buttonMap[root.remapButtonId] : null
            if (!bm) return ""
            return bm[root.remapPressType] || ""
        }

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 16
            spacing: 10

            RowLayout {
                Layout.fillWidth: true
                MaterialIcon { name: "gamepad"; size: 22; color: root.accentColor }
                ColumnLayout {
                    spacing: 1
                    Layout.fillWidth: true
                    Text {
                        text: root.remapButtonLabel
                        color: "#ffffff"
                        font.pixelSize: 18
                        font.weight: Font.Bold
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                    Text {
                        text: (root.remapPressType === "long" ? "Long Press" : "Short Press") + " Action"
                        color: "#94a3b8"
                        font.pixelSize: 12
                    }
                }
                Button { text: "Cancel"; onClicked: root.remapButtonId = "" }
            }

            Flickable {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                contentWidth: width
                contentHeight: remapPickerCol.implicitHeight + 24
                boundsBehavior: Flickable.StopAtBounds

                ColumnLayout {
                    id: remapPickerCol
                    width: parent.width
                    spacing: 8

                    // Reset to Default / Context-Aware
                    Rectangle {
                        Layout.fillWidth: true; Layout.preferredHeight: 46; radius: 14
                        property bool sel: btnRemapOverlay.currentAssigned === ""
                        color: sel ? root.hexAlpha(root.accentColor, 0.25) : "#1c202a"
                        border.color: sel ? root.accentColor : "#2a2f3d"
                        Text {
                            anchors.centerIn: parent
                            text: "Default / Context-Aware"
                            color: "#ffffff"; font.pixelSize: 14; font.weight: Font.DemiBold
                        }
                        MouseArea { anchors.fill: parent; onClicked: btnRemapOverlay.pickAction("") }
                    }

                    Text { text: "MACROS"; color: "#8891a2"; font.pixelSize: 11; font.letterSpacing: 0.8; Layout.topMargin: 4 }
                    GridLayout {
                        Layout.fillWidth: true; columns: 2; columnSpacing: 8; rowSpacing: 8
                        Repeater {
                            model: [
                                { val: "macro:movie",   lbl: "Movie Mode" },
                                { val: "macro:bright",  lbl: "Bright All" },
                                { val: "macro:relax",   lbl: "Relax" },
                                { val: "macro:all_off", lbl: "All Off" }
                            ]
                            delegate: Rectangle {
                                Layout.fillWidth: true; Layout.preferredHeight: 42; radius: 12
                                property bool sel: btnRemapOverlay.currentAssigned === modelData.val
                                color: sel ? root.accentColor : "#1c202a"
                                border.color: sel ? root.accentColor : "#2a2f3d"
                                Text { anchors.centerIn: parent; text: modelData.lbl; color: sel ? "#0b0e14" : "#e2e8f0"; font.pixelSize: 13; font.weight: Font.DemiBold }
                                MouseArea { anchors.fill: parent; onClicked: btnRemapOverlay.pickAction(modelData.val) }
                            }
                        }
                    }

                    Text { text: "INDIVIDUAL HUE LIGHTS"; color: "#8891a2"; font.pixelSize: 11; font.letterSpacing: 0.8; Layout.topMargin: 4; visible: root.cachedLights.length > 0 }
                    Repeater {
                        model: root.cachedLights
                        delegate: Rectangle {
                            Layout.fillWidth: true; Layout.preferredHeight: 42; radius: 12
                            property string spec: "light_toggle:" + modelData.id
                            property bool sel: btnRemapOverlay.currentAssigned === spec
                            color: sel ? root.accentColor : "#1c202a"
                            border.color: sel ? root.accentColor : "#2a2f3d"
                            Text {
                                anchors.verticalCenter: parent.verticalCenter
                                anchors.left: parent.left; anchors.right: parent.right; anchors.margins: 12
                                elide: Text.ElideRight
                                text: "Toggle: " + modelData.name + (modelData.roomName ? (" (" + modelData.roomName + ")") : "")
                                color: sel ? "#0b0e14" : "#e2e8f0"; font.pixelSize: 13; font.weight: Font.Medium
                            }
                            MouseArea { anchors.fill: parent; onClicked: btnRemapOverlay.pickAction(spec) }
                        }
                    }

                    Text { text: "HUE ROOMS"; color: "#8891a2"; font.pixelSize: 11; font.letterSpacing: 0.8; Layout.topMargin: 4; visible: root.cachedRooms.length > 0 }
                    Repeater {
                        model: root.cachedRooms
                        delegate: RowLayout {
                            id: roomRow
                            property var roomData: modelData
                            Layout.fillWidth: true; spacing: 6
                            Repeater {
                                model: [
                                    { kind: "room_toggle:",   lbl: roomRow.roomData.name },
                                    { kind: "room_dim_up:",   lbl: "Dim+" },
                                    { kind: "room_dim_down:", lbl: "Dim-" }
                                ]
                                delegate: Rectangle {
                                    Layout.fillWidth: index === 0
                                    Layout.preferredWidth: index === 0 ? 180 : 66
                                    Layout.preferredHeight: 38; radius: 12
                                    property string spec: modelData.kind + roomRow.roomData.groupedLightId
                                    property bool sel: btnRemapOverlay.currentAssigned === spec
                                    color: sel ? root.accentColor : "#1c202a"
                                    border.color: sel ? root.accentColor : "#2a2f3d"
                                    Text {
                                        anchors.centerIn: parent; width: parent.width - 10
                                        elide: Text.ElideRight; horizontalAlignment: Text.AlignHCenter
                                        text: modelData.lbl
                                        color: sel ? "#0b0e14" : "#e2e8f0"; font.pixelSize: 12; font.weight: Font.Medium
                                    }
                                    MouseArea { anchors.fill: parent; onClicked: btnRemapOverlay.pickAction(spec) }
                                }
                            }
                        }
                    }

                    Text { text: "HUE SCENES"; color: "#8891a2"; font.pixelSize: 11; font.letterSpacing: 0.8; Layout.topMargin: 4; visible: root.cachedRooms.length > 0 }
                    Repeater {
                        model: root.cachedRooms
                        delegate: ColumnLayout {
                            id: sceneRoomCol
                            property var roomData: modelData
                            Layout.fillWidth: true
                            spacing: 6
                            visible: (roomData.scenes || []).length > 0
                            Repeater {
                                model: sceneRoomCol.roomData.scenes || []
                                delegate: Rectangle {
                                    Layout.fillWidth: true; Layout.preferredHeight: 38; radius: 12
                                    property string spec: "scene:" + modelData.id
                                    property bool sel: btnRemapOverlay.currentAssigned === spec
                                    color: sel ? root.accentColor : "#1c202a"
                                    border.color: sel ? root.accentColor : "#2a2f3d"
                                    Text {
                                        anchors.verticalCenter: parent.verticalCenter
                                        anchors.left: parent.left; anchors.right: parent.right; anchors.margins: 12
                                        elide: Text.ElideRight
                                        text: sceneRoomCol.roomData.name + " — " + modelData.name
                                        color: sel ? "#0b0e14" : "#e2e8f0"; font.pixelSize: 12; font.weight: Font.Medium
                                    }
                                    MouseArea { anchors.fill: parent; onClicked: btnRemapOverlay.pickAction(spec) }
                                }
                            }
                        }
                    }

                    Text { text: "ANDROID TV KEYS"; color: "#8891a2"; font.pixelSize: 11; font.letterSpacing: 0.8; Layout.topMargin: 4 }
                    GridLayout {
                        Layout.fillWidth: true; columns: 3; columnSpacing: 6; rowSpacing: 6
                        Repeater {
                            model: [
                                { val: "tv:POWER",            lbl: "Power" },
                                { val: "tv:HOME",             lbl: "Home" },
                                { val: "tv:BACK",             lbl: "Back" },
                                { val: "tv:MUTE",             lbl: "Mute" },
                                { val: "tv:VOLUME_UP",        lbl: "Vol +" },
                                { val: "tv:VOLUME_DOWN",      lbl: "Vol -" },
                                { val: "tv:MEDIA_PLAY_PAUSE", lbl: "Play/Pause" },
                                { val: "tv:MEDIA_NEXT",       lbl: "Next" },
                                { val: "tv:MEDIA_PREVIOUS",   lbl: "Prev" },
                                { val: "tv:DPAD_UP",          lbl: "Up" },
                                { val: "tv:DPAD_DOWN",        lbl: "Down" },
                                { val: "tv:DPAD_CENTER",      lbl: "OK" }
                            ]
                            delegate: Rectangle {
                                Layout.fillWidth: true; Layout.preferredHeight: 38; radius: 10
                                property bool sel: btnRemapOverlay.currentAssigned === modelData.val
                                color: sel ? root.accentColor : "#1c202a"
                                border.color: sel ? root.accentColor : "#2a2f3d"
                                Text { anchors.centerIn: parent; text: modelData.lbl; color: sel ? "#0b0e14" : "#e2e8f0"; font.pixelSize: 12; font.weight: Font.Medium }
                                MouseArea { anchors.fill: parent; onClicked: btnRemapOverlay.pickAction(modelData.val) }
                            }
                        }
                    }
                }
            }
        }
    }

    // =========================================================================
    // WEATHER DETAIL OVERLAY (Opened by tapping Home Weather or Rain Pill)
    // =========================================================================
    Rectangle {
        id: weatherOverlay
        anchors.fill: parent
        color: "#111318"
        visible: root.showWeatherModal
        z: 42

        property var w: root.ui.weather || ({})

        // Absorb all touches so underlying Home controls can never be triggered
        MouseArea { anchors.fill: parent }

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 16
            spacing: 10

            // Header bar
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                MaterialIcon { name: weatherOverlay.w.icon || "partly_cloudy"; size: 26; color: "#fde68a" }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 0
                    Text {
                        text: (root.cfg.weatherCity || weatherOverlay.w.city || "Doetinchem")
                        color: "#ffffff"
                        font.pixelSize: 20
                        font.weight: Font.Bold
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                    Text {
                        text: (weatherOverlay.w.condition || "Partly Cloudy") + " • Open-Meteo & Buienradar"
                        color: "#8891a2"
                        font.pixelSize: 11
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                }
                Rectangle {
                    width: 36; height: 36; radius: 12
                    color: "#1c202a"; border.color: "#2a2f3d"
                    MaterialIcon { anchors.centerIn: parent; name: "refresh"; size: 20; color: root.accentColor }
                    MouseArea { anchors.fill: parent; onClicked: bridge.refreshWeather() }
                }
                Button { text: "Done"; onClicked: root.showWeatherModal = false }
            }

            // Quick City Switcher (Doetinchem | Ede | Silvolde)
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Repeater {
                    model: root.cachedCities
                    delegate: Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 32
                        radius: 10
                        property bool active: (root.cfg.weatherCity || "Doetinchem") === modelData
                        color: active ? root.accentColor : "#1c202a"
                        border.color: active ? root.accentColor : "#2a2f3d"
                        Text {
                            anchors.centerIn: parent
                            text: modelData
                            color: active ? "#0b0e14" : "#cbd5e1"
                            font.pixelSize: 12
                            font.weight: Font.DemiBold
                        }
                        MouseArea {
                            anchors.fill: parent
                            onClicked: bridge.updateSetting("ui", "weather_city", modelData)
                        }
                    }
                }
            }

            // Scrollable Weather Details Body
            Flickable {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                contentWidth: width
                contentHeight: weatherDetailCol.implicitHeight + 24
                boundsBehavior: Flickable.StopAtBounds

                ColumnLayout {
                    id: weatherDetailCol
                    width: parent.width
                    spacing: 12

                    // Hero Current Temperature Card
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: heroWCol.implicitHeight + 28
                        radius: 22
                        color: "#19202e"
                        border.color: "#2a3548"

                        RowLayout {
                            id: heroWCol
                            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                            anchors.margins: 14
                            spacing: 14

                            MaterialIcon {
                                name: weatherOverlay.w.icon || "partly_cloudy"
                                size: 62
                                color: "#fde68a"
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 2
                                Text {
                                    text: root.fmtTemp(weatherOverlay.w.tempC !== undefined ? weatherOverlay.w.tempC : 7)
                                    color: "#ffffff"
                                    font.pixelSize: 44
                                    font.weight: Font.Bold
                                }
                                Text {
                                    text: "Feels like " + root.fmtTemp(weatherOverlay.w.feelsC !== undefined ? weatherOverlay.w.feelsC : 5)
                                        + "  •  H " + root.fmtTemp(weatherOverlay.w.highC !== undefined ? weatherOverlay.w.highC : 9)
                                        + " / L " + root.fmtTemp(weatherOverlay.w.lowC !== undefined ? weatherOverlay.w.lowC : 3)
                                    color: "#cbd5e1"
                                    font.pixelSize: 13
                                }
                            }
                        }
                    }

                    // Buienradar 2-Hour Rain Card
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: brCardCol.implicitHeight + 26
                        radius: 20
                        color: weatherOverlay.w.rainComing ? "#102336" : "#1c202a"
                        border.color: weatherOverlay.w.rainComing ? "#38bdf8" : "#2a2f3d"

                        ColumnLayout {
                            id: brCardCol
                            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                            anchors.margins: 13
                            spacing: 8

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 6
                                MaterialIcon {
                                    name: weatherOverlay.w.rainComing ? "rainy" : "wb_sunny"
                                    size: 18
                                    color: weatherOverlay.w.rainComing ? "#38bdf8" : "#34d399"
                                }
                                Text {
                                    text: "Buienradar • Next 2 Hours"
                                    color: "#ffffff"
                                    font.pixelSize: 14
                                    font.weight: Font.DemiBold
                                }
                                Item { Layout.fillWidth: true }
                                Text {
                                    text: weatherOverlay.w.rainComing
                                        ? ((weatherOverlay.w.rainAlertText || "Rain expected") + (weatherOverlay.w.rainPeakMm ? (" • Peak " + weatherOverlay.w.rainPeakMm + " mm/h") : ""))
                                        : "Dry for next 2h"
                                    color: weatherOverlay.w.rainComing ? "#7dd3fc" : "#34d399"
                                    font.pixelSize: 12
                                    font.weight: Font.DemiBold
                                }
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 54
                                spacing: 4
                                visible: (weatherOverlay.w.rainBars || []).length > 0
                                Repeater {
                                    model: weatherOverlay.w.rainBars || []
                                    delegate: ColumnLayout {
                                        Layout.fillWidth: true
                                        Layout.fillHeight: true
                                        spacing: 2
                                        Item { Layout.fillHeight: true }
                                        Rectangle {
                                            Layout.fillWidth: true
                                            Layout.preferredHeight: Math.max(4, Math.min(36, Math.round((Number(modelData.mm || 0) / 5.0) * 36)))
                                            radius: 4
                                            color: Number(modelData.mm || 0) >= 0.1 ? "#38bdf8" : "#263042"
                                        }
                                        Text {
                                            Layout.alignment: Qt.AlignHCenter
                                            text: (index % 3 === 0) ? (modelData.time || "") : ""
                                            color: "#8891a2"
                                            font.pixelSize: 9
                                        }
                                    }
                                }
                            }
                        }
                    }

                    // 2x3 Detailed Metrics Grid
                    GridLayout {
                        Layout.fillWidth: true
                        columns: 3
                        columnSpacing: 8
                        rowSpacing: 8

                        Repeater {
                            model: [
                                { ico: "air",        col: "#38bdf8", lbl: "Wind",      val: (weatherOverlay.w.windKmh || 0) + " km/h", sub: "Gusts " + (weatherOverlay.w.windGustKmh || weatherOverlay.w.windKmh || 0) },
                                { ico: "water_drop", col: "#60a5fa", lbl: "Humidity",  val: (weatherOverlay.w.humidityPct || 0) + "%",  sub: "Rain " + (weatherOverlay.w.rainChance || 0) + "%" },
                                { ico: "monitoring", col: "#a78bfa", lbl: "Pressure",  val: (weatherOverlay.w.pressureHpa || 1013) + "", sub: "hPa" },
                                { ico: "wb_sunny",   col: "#f59e0b", lbl: "Sunrise",   val: weatherOverlay.w.sunrise || "--:--",        sub: "Local" },
                                { ico: "bedtime",    col: "#fb923c", lbl: "Sunset",    val: weatherOverlay.w.sunset || "--:--",         sub: "Local" },
                                { ico: "weather",    col: "#34d399", lbl: "UV Max",    val: String(weatherOverlay.w.uvMax !== undefined ? weatherOverlay.w.uvMax : 0), sub: "Today" }
                            ]
                            delegate: Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 74
                                radius: 16
                                color: "#1c202a"
                                border.color: "#2a2f3d"
                                ColumnLayout {
                                    anchors.fill: parent
                                    anchors.margins: 10
                                    spacing: 2
                                    RowLayout {
                                        spacing: 4
                                        MaterialIcon { name: modelData.ico; size: 15; color: modelData.col }
                                        Text { text: modelData.lbl; color: "#8891a2"; font.pixelSize: 11 }
                                    }
                                    Text { text: modelData.val; color: "#ffffff"; font.pixelSize: 15; font.weight: Font.Bold; elide: Text.ElideRight; Layout.fillWidth: true }
                                    Text { text: modelData.sub; color: "#94a3b8"; font.pixelSize: 10; elide: Text.ElideRight; Layout.fillWidth: true }
                                }
                            }
                        }
                    }

                    // Hourly Forecast Strip
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 132
                        radius: 20
                        color: "#1c202a"
                        border.color: "#2a2f3d"

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 12
                            spacing: 8
                            Text { text: "HOURLY FORECAST"; color: "#8891a2"; font.pixelSize: 11; font.letterSpacing: 0.8 }
                            Flickable {
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                clip: true
                                contentWidth: hourlyRow.implicitWidth
                                contentHeight: height
                                boundsBehavior: Flickable.StopAtBounds

                                Row {
                                    id: hourlyRow
                                    spacing: 8
                                    Repeater {
                                        model: weatherOverlay.w.hourly || []
                                        delegate: Rectangle {
                                            width: 66
                                            height: 84
                                            radius: 14
                                            color: index === 0 ? root.hexAlpha(root.accentColor, 0.22) : "#12151c"
                                            border.color: index === 0 ? root.accentColor : "#262c3a"
                                            Column {
                                                anchors.centerIn: parent
                                                spacing: 3
                                                Text { anchors.horizontalCenter: parent.horizontalCenter; text: modelData.hour || ""; color: "#cbd5e1"; font.pixelSize: 11; font.weight: Font.DemiBold }
                                                MaterialIcon { anchors.horizontalCenter: parent.horizontalCenter; name: modelData.icon || "cloud"; size: 20; color: "#fde68a" }
                                                Text { anchors.horizontalCenter: parent.horizontalCenter; text: root.fmtTemp(modelData.temp); color: "#ffffff"; font.pixelSize: 13; font.weight: Font.Bold }
                                                Text { anchors.horizontalCenter: parent.horizontalCenter; text: (modelData.rain || 0) + "%"; color: (modelData.rain || 0) >= 35 ? "#38bdf8" : "#64748b"; font.pixelSize: 10 }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }

                    // 5-Day Forecast Card
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: dailyCardCol.implicitHeight + 26
                        radius: 20
                        color: "#1c202a"
                        border.color: "#2a2f3d"

                        ColumnLayout {
                            id: dailyCardCol
                            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                            anchors.margins: 13
                            spacing: 8
                            Text { text: "5-DAY FORECAST"; color: "#8891a2"; font.pixelSize: 11; font.letterSpacing: 0.8 }
                            Repeater {
                                model: weatherOverlay.w.daily || []
                                delegate: Rectangle {
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 40
                                    radius: 12
                                    color: "#12151c"
                                    RowLayout {
                                        anchors.fill: parent
                                        anchors.leftMargin: 12
                                        anchors.rightMargin: 12
                                        spacing: 10
                                        Text {
                                            text: modelData.day || ""
                                            color: index === 0 ? "#ffffff" : "#cbd5e1"
                                            font.pixelSize: 13
                                            font.weight: index === 0 ? Font.Bold : Font.Medium
                                            Layout.preferredWidth: 56
                                        }
                                        MaterialIcon { name: modelData.icon || "cloud"; size: 20; color: "#fde68a" }
                                        Row {
                                            spacing: 3
                                            MaterialIcon { anchors.verticalCenter: parent.verticalCenter; name: "water_drop"; size: 13; color: "#38bdf8" }
                                            Text { anchors.verticalCenter: parent.verticalCenter; text: (modelData.rain || 0) + "%"; color: "#7dd3fc"; font.pixelSize: 12 }
                                        }
                                        Item { Layout.fillWidth: true }
                                        Text { text: root.fmtTemp(modelData.minC); color: "#94a3b8"; font.pixelSize: 13 }
                                        Text { text: "/"; color: "#475569"; font.pixelSize: 12 }
                                        Text { text: root.fmtTemp(modelData.maxC); color: "#ffffff"; font.pixelSize: 13; font.weight: Font.Bold }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // =========================================================================
    // NOTES OVERLAY (Opened from Home Page Notes Shortcut)
    // =========================================================================
    Rectangle {
        id: notesOverlay
        anchors.fill: parent
        color: "#111318"
        visible: root.showNotesModal
        z: 40

        // Absorb all touches so underlying Home/TV controls and nav bar can never be triggered
        MouseArea { anchors.fill: parent }

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 16
            spacing: 12

            RowLayout {
                Layout.fillWidth: true
                MaterialIcon { name: "notes"; size: 24; color: "#fbbf24" }
                Text {
                    Layout.leftMargin: 6
                    text: "Notes & Checklist"
                    color: "#ffffff"
                    font.pixelSize: 20
                    font.weight: Font.Bold
                }
                Item { Layout.fillWidth: true }
                Button { text: "Clear Done"; onClicked: bridge.clearDoneNotes() }
                Button { text: "Done"; onClicked: { touchKeyboard.userHidden = true; root.showNotesModal = false } }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                TextField {
                    id: noteInputField
                    Layout.fillWidth: true
                    placeholderText: "Add a quick note..."
                    color: "#ffffff"
                    onAccepted: {
                        if (text.trim().length > 0) {
                            bridge.addNote(text.trim())
                            text = ""
                        }
                    }
                }
                Button {
                    text: "Add"
                    onClicked: {
                        if (noteInputField.text.trim().length > 0) {
                            bridge.addNote(noteInputField.text.trim())
                            noteInputField.text = ""
                        }
                    }
                }
            }

            ListView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                spacing: 8
                boundsBehavior: Flickable.StopAtBounds
                model: root.cachedNotes
                delegate: Rectangle {
                    width: ListView.view.width
                    height: 54
                    radius: 16
                    color: "#1c202a"
                    border.color: "#2a2f3d"
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 14
                        anchors.rightMargin: 10
                        spacing: 10
                        MaterialIcon {
                            name: modelData.done ? "check_box" : "check_box_blank"
                            size: 24
                            color: modelData.done ? "#fbbf24" : "#9aa3b2"
                        }
                        Text {
                            text: modelData.text
                            color: modelData.done ? "#6b7485" : "#ffffff"
                            font.strikeout: modelData.done
                            font.pixelSize: 15
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                        Rectangle {
                            width: 32; height: 32; radius: 10; color: "#262b38"
                            MaterialIcon { anchors.centerIn: parent; name: "close"; size: 18; color: "#9aa3b2" }
                            MouseArea { anchors.fill: parent; onClicked: bridge.deleteNote(modelData.id) }
                        }
                    }
                    MouseArea {
                        anchors.fill: parent
                        anchors.rightMargin: 46
                        onClicked: bridge.toggleNote(modelData.id)
                    }
                }
            }
        }
    }

    // =========================================================================
    // DOCK STANDBY CLOCK OVERLAY (Pure black + anti-burn-in pixel shift)
    // =========================================================================
    Rectangle {
        id: dockClockOverlay
        anchors.fill: parent
        color: "#000000"
        z: 85
        visible: root.ui.dockClockActive === true

        // 9 well-spaced anchor offsets across 480x800 to prevent LCD/burn-in persistence
        property int shiftStep: 0
        readonly property var shiftOffsets: [
            { dx:   0, dy: -150 },
            { dx: -48, dy:  -60 },
            { dx:  48, dy:   60 },
            { dx:   0, dy:  150 },
            { dx: -48, dy:  110 },
            { dx:  48, dy: -110 },
            { dx: -36, dy:    0 },
            { dx:  36, dy:    0 },
            { dx:   0, dy:  -30 }
        ]

        Timer {
            interval: 60000
            running: dockClockOverlay.visible
            repeat: true
            onTriggered: {
                dockClockOverlay.shiftStep = (dockClockOverlay.shiftStep + 1) % dockClockOverlay.shiftOffsets.length
            }
        }

        Column {
            z: 1
            spacing: 10
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.verticalCenter: parent.verticalCenter
            anchors.horizontalCenterOffset: dockClockOverlay.shiftOffsets[dockClockOverlay.shiftStep].dx
            anchors.verticalCenterOffset: dockClockOverlay.shiftOffsets[dockClockOverlay.shiftStep].dy

            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: root.clockText
                color: "#f1f5f9"
                font.pixelSize: 82
                font.weight: Font.Bold
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: root.dateText
                color: "#94a3b8"
                font.pixelSize: 20
                font.weight: Font.Medium
            }
            Row {
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: 8
                MaterialIcon {
                    anchors.verticalCenter: parent.verticalCenter
                    name: (root.ui.weather && root.ui.weather.icon) || "partly_cloudy"
                    size: 22; color: "#fde68a"
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    property var w: root.ui.weather || ({})
                    property int tC: w.tempC !== undefined ? w.tempC : 18
                    property string tStr: (root.cfg.tempUnit === "F") ? (Math.round(tC * 9 / 5 + 32) + "°F") : (tC + "°C")
                    text: tStr + " • " + (root.cfg.weatherCity || "Doetinchem")
                    color: "#cbd5e1"
                    font.pixelSize: 16
                }
            }
            Rectangle {
                anchors.horizontalCenter: parent.horizontalCenter
                radius: 14
                color: root.ui.batteryCharging ? "#111c17" : "#14171f"
                border.color: root.ui.batteryCharging ? "#1f4d38" : "#272d3b"
                implicitWidth: dockBatRow.implicitWidth + 24
                implicitHeight: 30
                Row {
                    id: dockBatRow
                    anchors.centerIn: parent
                    spacing: 6
                    MaterialIcon {
                        anchors.verticalCenter: parent.verticalCenter
                        name: root.ui.batteryCharging ? "bolt" : "battery"
                        size: 16
                        color: root.ui.batteryCharging ? "#34d399" : "#94a3b8"
                    }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: (root.ui.batteryCharging ? "Charging " : "Battery ") + (root.ui.batteryPct || 0) + "%"
                        color: root.ui.batteryCharging ? "#34d399" : "#94a3b8"
                        font.pixelSize: 13
                        font.weight: Font.DemiBold
                    }
                }
            }

            // Live HomeWizard P1 + EnergyZero Price compact readout on AOD Clock
            Row {
                property var en: root.ui.energy || ({})
                property var p1: en.p1 || ({})
                property var pr: en.prices || ({})
                visible: p1.connected === true || pr.available === true
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: 6
                MaterialIcon {
                    anchors.verticalCenter: parent.verticalCenter
                    name: (root.ui.energy && root.ui.energy.isSolarExport) ? "solar" : "bolt"
                    size: 16
                    color: (root.ui.energy && root.ui.energy.isSolarExport) ? "#34d399" : "#f59e0b"
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    property var en: root.ui.energy || ({})
                    property var p1: en.p1 || ({})
                    property var pr: en.prices || ({})
                    text: (p1.connected ? ((en.powerLabel || "0 W") + (pr.available ? " • " : "")) : "")
                        + (pr.available ? ("€" + Number(pr.currentPriceEur || 0).toFixed(2)) : "")
                    color: (root.ui.energy && root.ui.energy.isSolarExport) ? "#34d399" : "#cbd5e1"
                    font.pixelSize: 14
                    font.weight: Font.Medium
                }
            }

            // Kliko / Afval Reminder pill on AOD Clock (only when Today or Tomorrow!)
            Rectangle {
                visible: root.ui.afval && root.ui.afval.reminderActive === true
                anchors.horizontalCenter: parent.horizontalCenter
                radius: 14
                color: "#11181c"
                border.color: (root.ui.afval && root.ui.afval.reminderColor) || "#22c55e"
                implicitWidth: aodAfvalRow.implicitWidth + 24
                implicitHeight: 30
                Row {
                    id: aodAfvalRow
                    anchors.centerIn: parent
                    spacing: 6
                    MaterialIcon {
                        anchors.verticalCenter: parent.verticalCenter
                        name: "recycling"; size: 16
                        color: (root.ui.afval && root.ui.afval.reminderColor) || "#22c55e"
                    }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: (root.ui.afval && root.ui.afval.reminderText) || ""
                        color: "#f1f5f9"
                        font.pixelSize: 13
                        font.weight: Font.DemiBold
                    }
                }
            }

            // "Lights Still On" subtle amber indicator with 1-tap All Off directly from StandBy/AOD
            Rectangle {
                visible: (root.ui.lightsOnCount || 0) > 0
                anchors.horizontalCenter: parent.horizontalCenter
                radius: 16
                color: "#291c0a"
                border.color: "#f59e0b"
                border.width: 1
                implicitWidth: aodLightsRow.implicitWidth + 26
                implicitHeight: 34
                z: 2
                Row {
                    id: aodLightsRow
                    anchors.centerIn: parent
                    spacing: 8
                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: 8; height: 8; radius: 4; color: "#f59e0b"
                    }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: (root.ui.lightsOnCount || 0) + ((root.ui.lightsOnCount || 0) === 1 ? " light on  •  All Off" : " lights on  •  All Off")
                        color: "#fde68a"
                        font.pixelSize: 13
                        font.weight: Font.DemiBold
                    }
                }
                MouseArea {
                    anchors.fill: parent
                    onClicked: {
                        mouse.accepted = true
                        bridge.runMacro("all_off")
                    }
                }
            }
        }

        // Tap anywhere else on StandBy/AOD Clock to wake immediately
        MouseArea {
            anchors.fill: parent
            z: 0
            onClicked: bridge.wake()
        }
    }

    // Global Slide-Up / Hideable QWERTY Touch Keyboard (works in Notes, Wi-Fi, Setup)
    TouchKeyboard {
        id: touchKeyboard
        anchors.fill: parent
        z: 100
        targetItem: root.activeFocusItem
        accentColor: root.accentColor
    }
}
