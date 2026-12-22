import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15

// Lazy-loaded YouTube Music + Multi-Target Cast UI (Android TV Cast / HEOS Soundbar / Bluetooth Speaker)
Item {
    id: musicRoot
    property var ui: ({})
    property color accentColor: "#ef4444"

    readonly property var m: (ui && ui.music) ? ui.music : ({})
    readonly property var np: m.nowPlaying || null
    property string viewMode: "browse"  // browse | player | queue
    property bool showCastSheet: false
    property var contextTrack: null

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 14
        spacing: 10

        // Top Bar: Brand + Cast Target Picker button
        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            MaterialIcon { name: "music"; size: 22; color: "#ef4444" }
            ColumnLayout {
                spacing: 0
                Layout.fillWidth: true
                Text {
                    text: "YouTube Music"
                    color: "#ffffff"; font.pixelSize: 16; font.weight: Font.Bold
                }
                Text {
                    text: m.loggedIn ? (m.account || "Signed In") : "Guest • Sign in at :8080/music"
                    color: m.loggedIn ? "#34d399" : "#94a3b8"
                    font.pixelSize: 11; elide: Text.ElideRight; Layout.fillWidth: true
                }
            }

            Rectangle {
                radius: 14; color: "#1c2230"; border.color: "#ef4444"
                implicitWidth: castBtnRow.implicitWidth + 18; implicitHeight: 34
                Row {
                    id: castBtnRow
                    anchors.centerIn: parent; spacing: 5
                    MaterialIcon { anchors.verticalCenter: parent.verticalCenter; name: "cast"; size: 17; color: "#ef4444" }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: m.activeTargetLabel || "Cast To"
                        color: "#ffffff"; font.pixelSize: 12; font.weight: Font.DemiBold
                        maximumLineCount: 1
                    }
                }
                MouseArea {
                    anchors.fill: parent
                    onClicked: { bridge.haptic("click"); musicRoot.showCastSheet = true }
                }
            }
        }

        // View Switcher Pills: Home | Library | Search | Player | Queue
        RowLayout {
            Layout.fillWidth: true
            spacing: 5
            Repeater {
                model: [
                    { id: "home",    lbl: "Home",    ico: "home" },
                    { id: "library", lbl: "Library", ico: "album" },
                    { id: "search",  lbl: "Search",  ico: "search" },
                    { id: "player",  lbl: "Playing", ico: "play" },
                    { id: "queue",   lbl: "Queue",   ico: "queue_music" }
                ]
                delegate: Rectangle {
                    Layout.fillWidth: true; Layout.preferredHeight: 34; radius: 12
                    property bool active: (modelData.id === "player" && musicRoot.viewMode === "player")
                                       || (modelData.id === "queue"  && musicRoot.viewMode === "queue")
                                       || (musicRoot.viewMode === "browse" && (m.browseTab || "home") === modelData.id)
                    color: active ? "#ef4444" : "#1c202a"
                    border.color: active ? "#ef4444" : "#2a2f3d"
                    Row {
                        anchors.centerIn: parent; spacing: 3
                        MaterialIcon { anchors.verticalCenter: parent.verticalCenter; name: modelData.ico; size: 14; color: active ? "#ffffff" : "#94a3b8" }
                        Text { anchors.verticalCenter: parent.verticalCenter; text: modelData.lbl; color: active ? "#ffffff" : "#cbd5e1"; font.pixelSize: 11; font.weight: Font.DemiBold }
                    }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: {
                            bridge.haptic("click")
                            if (modelData.id === "player") { musicRoot.viewMode = "player" }
                            else if (modelData.id === "queue") { musicRoot.viewMode = "queue" }
                            else {
                                musicRoot.viewMode = "browse"
                                if (modelData.id === "home") bridge.musicLoadHome()
                                else if (modelData.id === "library") bridge.musicLoadLibrary()
                                else bridge.musicSearch(searchBox.text, m.searchFilter || "songs")
                            }
                        }
                    }
                }
            }
        }

        // Status banner (when busy or status present)
        Text {
            visible: (m.status || "").length > 0
            text: (m.busy ? "Loading... " : "") + (m.status || "")
            color: "#fca5a5"; font.pixelSize: 11; elide: Text.ElideRight; Layout.fillWidth: true
        }

        // =====================================================================
        // MODE 1: BROWSE (Home Feed / Library Playlists / Search Results)
        // =====================================================================
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 8
            visible: musicRoot.viewMode === "browse"

            // Search bar (visible on Search tab)
            RowLayout {
                Layout.fillWidth: true; spacing: 6
                visible: (m.browseTab || "home") === "search"
                TextField {
                    id: searchBox
                    Layout.fillWidth: true
                    placeholderText: "Search songs, artists, albums..."
                    color: "#ffffff"
                    onAccepted: bridge.musicSearch(text, m.searchFilter || "songs")
                }
                Button { text: "Go"; onClicked: bridge.musicSearch(searchBox.text, m.searchFilter || "songs") }
            }

            // Library playlists strip (visible on Library tab)
            Flickable {
                Layout.fillWidth: true
                Layout.preferredHeight: 36
                visible: (m.browseTab || "home") === "library" && (m.playlists || []).length > 0
                contentWidth: plRow.implicitWidth
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                Row {
                    id: plRow
                    spacing: 6
                    Repeater {
                        model: m.playlists || []
                        delegate: Rectangle {
                            height: 32; radius: 12; color: "#1c202a"; border.color: "#334155"
                            width: plLbl.implicitWidth + 20
                            Text { id: plLbl; anchors.centerIn: parent; text: modelData.name; color: "#f8fafc"; font.pixelSize: 12; font.weight: Font.Medium }
                            MouseArea { anchors.fill: parent; onClicked: bridge.musicOpenPlaylist(modelData.id, modelData.name) }
                        }
                    }
                }
            }

            Text {
                text: (m.collectionTitle || "Quick Picks").toUpperCase()
                color: "#8e97a8"; font.pixelSize: 11; font.letterSpacing: 1.0; font.weight: Font.DemiBold
            }

            ListView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                spacing: 8
                boundsBehavior: Flickable.StopAtBounds
                model: m.tracks || []
                delegate: Rectangle {
                    width: ListView.view.width
                    height: 62
                    radius: 16
                    property bool isPlaying: musicRoot.np && musicRoot.np.id === modelData.id && m.playState === "play"
                    color: isPlaying ? "#281820" : "#1c202a"
                    border.color: isPlaying ? "#ef4444" : "#2a2f3d"

                    RowLayout {
                        anchors.fill: parent; anchors.margins: 8; spacing: 10
                        Rectangle {
                            width: 44; height: 44; radius: 12; clip: true
                            color: modelData.accent || "#ef4444"
                            MaterialIcon { anchors.centerIn: parent; name: isPlaying ? "volume_up" : "music"; size: 22; color: "#ffffff"; visible: !trImg.visible }
                            Image {
                                id: trImg
                                anchors.fill: parent; fillMode: Image.PreserveAspectCrop
                                sourceSize.width: 44; sourceSize.height: 44
                                asynchronous: true; cache: true; smooth: false
                                visible: (modelData.localThumb || "").length > 0 && status === Image.Ready
                                source: modelData.localThumb || ""
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 1
                            Text { text: modelData.title; color: "#ffffff"; font.pixelSize: 14; font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.fillWidth: true }
                            Text { text: modelData.artist + (modelData.duration ? (" • " + modelData.duration) : ""); color: "#94a3b8"; font.pixelSize: 11; elide: Text.ElideRight; Layout.fillWidth: true }
                        }
                        Rectangle {
                            width: 32; height: 32; radius: 10; color: "#252b3b"
                            MaterialIcon { anchors.centerIn: parent; name: "star"; size: 18; color: modelData.liked ? "#facc15" : "#64748b" }
                            MouseArea { anchors.fill: parent; onClicked: bridge.musicToggleLike(modelData.id) }
                        }
                        Rectangle {
                            width: 32; height: 32; radius: 10; color: "#252b3b"
                            Text { anchors.centerIn: parent; text: "⋯"; color: "#ffffff"; font.pixelSize: 16; font.weight: Font.Bold }
                            MouseArea { anchors.fill: parent; onClicked: { bridge.haptic("click"); musicRoot.contextTrack = modelData } }
                        }
                    }

                    MouseArea {
                        anchors.fill: parent
                        anchors.rightMargin: 76
                        onClicked: {
                            bridge.musicPlayTrack(modelData.id)
                            musicRoot.viewMode = "player"
                        }
                    }
                }
            }
        }

        // =====================================================================
        // MODE 2: OFFICIAL-STYLE NOW PLAYING SCREEN
        // =====================================================================
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 12
            visible: musicRoot.viewMode === "player"

            Item { Layout.fillHeight: true }

            Rectangle {
                Layout.alignment: Qt.AlignHCenter
                width: 196; height: 196; radius: 28; clip: true
                color: (musicRoot.np && musicRoot.np.accent) ? musicRoot.np.accent : "#262d3d"
                border.width: 2
                border.color: (musicRoot.np && musicRoot.np.accent) ? musicRoot.np.accent : "#38bdf8"

                MaterialIcon {
                    anchors.centerIn: parent; name: "music"; size: 84; color: "#ffffff"
                    visible: !npArt.visible
                }
                Image {
                    id: npArt
                    anchors.fill: parent; fillMode: Image.PreserveAspectCrop
                    sourceSize.width: 196; sourceSize.height: 196
                    asynchronous: true; cache: true; smooth: false
                    visible: musicRoot.np && (musicRoot.np.localThumb || musicRoot.np.thumb || "").length > 0 && status === Image.Ready
                    source: musicRoot.np ? (musicRoot.np.localThumb || musicRoot.np.thumb || "") : ""
                }
            }

            ColumnLayout {
                Layout.fillWidth: true; spacing: 3
                Text {
                    Layout.alignment: Qt.AlignHCenter; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter
                    text: musicRoot.np ? musicRoot.np.title : "Nothing Playing"
                    color: "#ffffff"; font.pixelSize: 21; font.weight: Font.Bold; elide: Text.ElideRight
                }
                Text {
                    Layout.alignment: Qt.AlignHCenter; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter
                    text: musicRoot.np ? (musicRoot.np.artist + " • " + (m.activeTargetLabel || "")) : "Pick a track in Home, Library, or Search"
                    color: "#94a3b8"; font.pixelSize: 13; elide: Text.ElideRight
                }
            }

            // Primary transport row: Shuffle | Prev | Play/Pause | Next | Repeat
            RowLayout {
                Layout.fillWidth: true; spacing: 8
                Rectangle {
                    Layout.preferredWidth: 44; Layout.preferredHeight: 44; radius: 14
                    color: m.shuffle ? "#ef4444" : "#1c202a"
                    Text { anchors.centerIn: parent; text: "SHF"; color: "#ffffff"; font.pixelSize: 11; font.weight: Font.Bold }
                    MouseArea { anchors.fill: parent; onClicked: bridge.musicToggleShuffle() }
                }
                Rectangle {
                    Layout.fillWidth: true; Layout.preferredHeight: 48; radius: 16; color: "#262d3d"
                    MaterialIcon { anchors.centerIn: parent; name: "skip_previous"; size: 26; color: "#ffffff" }
                    MouseArea { anchors.fill: parent; onClicked: bridge.mediaAction("prev") }
                }
                Rectangle {
                    Layout.preferredWidth: 74; Layout.preferredHeight: 56; radius: 20; color: "#ef4444"
                    MaterialIcon { anchors.centerIn: parent; name: m.playState === "play" ? "pause" : "play"; size: 34; color: "#ffffff" }
                    MouseArea { anchors.fill: parent; onClicked: bridge.mediaAction("play_pause") }
                }
                Rectangle {
                    Layout.fillWidth: true; Layout.preferredHeight: 48; radius: 16; color: "#262d3d"
                    MaterialIcon { anchors.centerIn: parent; name: "skip_next"; size: 26; color: "#ffffff" }
                    MouseArea { anchors.fill: parent; onClicked: bridge.mediaAction("next") }
                }
                Rectangle {
                    Layout.preferredWidth: 44; Layout.preferredHeight: 44; radius: 14
                    color: (m.repeat && m.repeat !== "off") ? "#ef4444" : "#1c202a"
                    Text { anchors.centerIn: parent; text: m.repeat === "one" ? "1x" : (m.repeat === "all" ? "ALL" : "RPT"); color: "#ffffff"; font.pixelSize: 11; font.weight: Font.Bold }
                    MouseArea { anchors.fill: parent; onClicked: bridge.musicCycleRepeat() }
                }
            }

            // Volume + Like + Radio + Stop row
            RowLayout {
                Layout.fillWidth: true; spacing: 8
                MaterialIcon { name: "volume_up"; size: 20; color: "#cbd5e1" }
                Slider {
                    Layout.fillWidth: true; from: 0; to: 100
                    value: m.volume || 40
                    onMoved: bridge.musicSetVolume(Math.round(value))
                }
                Text { text: (m.volume || 40) + "%"; color: "#cbd5e1"; font.pixelSize: 12; Layout.preferredWidth: 34 }
                Rectangle {
                    width: 38; height: 34; radius: 12; color: "#262d3d"
                    MaterialIcon { anchors.centerIn: parent; name: "stop"; size: 20; color: "#f87171" }
                    MouseArea { anchors.fill: parent; onClicked: bridge.mediaAction("stop") }
                }
            }

            Item { Layout.fillHeight: true }
        }

        // =====================================================================
        // MODE 3: UP NEXT QUEUE
        // =====================================================================
        ListView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: musicRoot.viewMode === "queue"
            clip: true
            spacing: 8
            boundsBehavior: Flickable.StopAtBounds
            model: m.queue || []
            delegate: Rectangle {
                width: ListView.view.width; height: 54; radius: 14
                property bool current: index === (m.queueIndex || 0)
                color: current ? "#281820" : "#1c202a"
                border.color: current ? "#ef4444" : "#2a2f3d"
                RowLayout {
                    anchors.fill: parent; anchors.margins: 10; spacing: 10
                    MaterialIcon { name: current ? "volume_up" : "music"; size: 18; color: current ? "#ef4444" : "#94a3b8" }
                    ColumnLayout {
                        Layout.fillWidth: true; spacing: 1
                        Text { text: modelData.title; color: "#ffffff"; font.pixelSize: 13; font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.fillWidth: true }
                        Text { text: modelData.artist; color: "#94a3b8"; font.pixelSize: 11; elide: Text.ElideRight; Layout.fillWidth: true }
                    }
                }
                MouseArea { anchors.fill: parent; onClicked: { bridge.musicJumpQueue(index); musicRoot.viewMode = "player" } }
            }
        }
    }

    // =========================================================================
    // CAST OUTPUT PICKER SHEET (Android TV Cast | HEOS Soundbar | Bluetooth)
    // =========================================================================
    Rectangle {
        anchors.fill: parent
        color: "#ee0d1017"
        visible: musicRoot.showCastSheet
        z: 30
        MouseArea { anchors.fill: parent }

        ColumnLayout {
            anchors.fill: parent; anchors.margins: 16; spacing: 12
            RowLayout {
                Layout.fillWidth: true
                MaterialIcon { name: "cast"; size: 22; color: "#ef4444" }
                Text { Layout.leftMargin: 6; text: "Cast Audio To"; color: "#ffffff"; font.pixelSize: 19; font.weight: Font.Bold }
                Item { Layout.fillWidth: true }
                Button { text: "Scan All"; onClicked: bridge.musicDiscoverAll() }
                Button { text: "Done"; onClicked: musicRoot.showCastSheet = false }
            }

            Flickable {
                Layout.fillWidth: true; Layout.fillHeight: true; clip: true
                contentWidth: width; contentHeight: castListCol.implicitHeight + 16
                boundsBehavior: Flickable.StopAtBounds
                ColumnLayout {
                    id: castListCol
                    width: parent.width; spacing: 10

                    Text { text: "DENON / MARANTZ HEOS"; color: "#8e97a8"; font.pixelSize: 11; font.letterSpacing: 1 }
                    Repeater {
                        model: m.heosPlayers || []
                        delegate: Rectangle {
                            Layout.fillWidth: true; height: 50; radius: 14
                            property bool sel: m.activeTarget === "heos" && m.heosPid === modelData.pid
                            color: sel ? "#281820" : "#1c202a"; border.color: sel ? "#ef4444" : "#2a2f3d"
                            RowLayout {
                                anchors.fill: parent; anchors.margins: 12; spacing: 10
                                MaterialIcon { name: "speaker"; size: 20; color: sel ? "#ef4444" : "#cbd5e1" }
                                Text { text: modelData.name; color: "#ffffff"; font.pixelSize: 14; font.weight: Font.DemiBold; Layout.fillWidth: true }
                                MaterialIcon { visible: sel; name: "check"; size: 18; color: "#34d399" }
                            }
                            MouseArea { anchors.fill: parent; onClicked: { bridge.musicSelectTarget("heos", String(modelData.pid)); musicRoot.showCastSheet = false } }
                        }
                    }

                    Text { text: "ANDROID TV / GOOGLE CAST"; color: "#8e97a8"; font.pixelSize: 11; font.letterSpacing: 1 }
                    Repeater {
                        model: m.castDevices || []
                        delegate: Rectangle {
                            Layout.fillWidth: true; height: 50; radius: 14
                            property bool sel: m.activeTarget === "cast" && m.activeCastName === modelData.name
                            color: sel ? "#172536" : "#1c202a"; border.color: sel ? "#38bdf8" : "#2a2f3d"
                            RowLayout {
                                anchors.fill: parent; anchors.margins: 12; spacing: 10
                                MaterialIcon { name: "tv"; size: 20; color: sel ? "#38bdf8" : "#cbd5e1" }
                                Text { text: modelData.name; color: "#ffffff"; font.pixelSize: 14; font.weight: Font.DemiBold; Layout.fillWidth: true }
                                MaterialIcon { visible: sel; name: "check"; size: 18; color: "#34d399" }
                            }
                            MouseArea { anchors.fill: parent; onClicked: { bridge.musicSelectTarget("cast", modelData.name); musicRoot.showCastSheet = false } }
                        }
                    }

                    Text { text: "BLUETOOTH SPEAKERS"; color: "#8e97a8"; font.pixelSize: 11; font.letterSpacing: 1 }
                    Repeater {
                        model: m.btDevices || []
                        delegate: Rectangle {
                            Layout.fillWidth: true; height: 50; radius: 14
                            property bool sel: m.activeTarget === "bluetooth" && m.btMac === modelData.mac
                            color: sel ? "#1b2838" : "#1c202a"; border.color: sel ? "#60a5fa" : "#2a2f3d"
                            RowLayout {
                                anchors.fill: parent; anchors.margins: 12; spacing: 10
                                MaterialIcon { name: "headphones"; size: 20; color: sel ? "#60a5fa" : "#cbd5e1" }
                                Text { text: modelData.name; color: "#ffffff"; font.pixelSize: 14; font.weight: Font.DemiBold; Layout.fillWidth: true }
                                MaterialIcon { visible: sel; name: "check"; size: 18; color: "#34d399" }
                            }
                            MouseArea { anchors.fill: parent; onClicked: { bridge.musicSelectTarget("bluetooth", modelData.mac); musicRoot.showCastSheet = false } }
                        }
                    }
                }
            }
        }
    }

    // =========================================================================
    // TRACK CONTEXT ACTION SHEET (Play Next | Add to Queue | Start Song Radio)
    // =========================================================================
    Rectangle {
        anchors.fill: parent
        color: "#cc0b0e14"
        visible: musicRoot.contextTrack !== null
        z: 35
        MouseArea { anchors.fill: parent; onClicked: musicRoot.contextTrack = null }

        Rectangle {
            anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
            height: 248; radius: 24; color: "#1c202a"; border.color: "#334155"
            MouseArea { anchors.fill: parent }
            ColumnLayout {
                anchors.fill: parent; anchors.margins: 16; spacing: 10
                Text {
                    text: musicRoot.contextTrack ? (musicRoot.contextTrack.title + " — " + musicRoot.contextTrack.artist) : ""
                    color: "#ffffff"; font.pixelSize: 15; font.weight: Font.Bold; elide: Text.ElideRight; Layout.fillWidth: true
                }
                Button {
                    Layout.fillWidth: true; text: "Play Next"
                    onClicked: { if (musicRoot.contextTrack) bridge.musicPlayNext(musicRoot.contextTrack.id); musicRoot.contextTrack = null }
                }
                Button {
                    Layout.fillWidth: true; text: "Add to Queue"
                    onClicked: { if (musicRoot.contextTrack) bridge.musicAddQueue(musicRoot.contextTrack.id); musicRoot.contextTrack = null }
                }
                Button {
                    Layout.fillWidth: true; text: "Start Song Radio"
                    onClicked: { if (musicRoot.contextTrack) { bridge.musicStartRadio(musicRoot.contextTrack.id); musicRoot.viewMode = "player" } musicRoot.contextTrack = null }
                }
                Button { Layout.fillWidth: true; text: "Cancel"; onClicked: musicRoot.contextTrack = null }
            }
        }
    }
}
