import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import ".."   // MaterialIcon.qml (apps/ root, synced next to every app)

Item {
    id: ytmRoot
    readonly property var heos: bridge.state.heos || ({})
    property bool showLoginSheet: false

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 14
        spacing: 10

        // Account Sign-In + HEOS Target Bar
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 96
            radius: 18
            color: "#1c202a"
            border.color: heos.connected ? "#34d399" : "#2a2f3d"

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 10
                spacing: 6

                // Row 1: YouTube Music Account status + Sign In / Out
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6
                    MaterialIcon { name: heos.loggedIn ? "person" : "music"; size: 18; color: heos.loggedIn ? "#34d399" : "#e2e8f0" }
                    Text {
                        text: heos.loggedIn ? (heos.account || "Signed In") : "YouTube Music (Guest)"
                        color: heos.loggedIn ? "#34d399" : "#e2e8f0"
                        font.pixelSize: 12
                        font.weight: Font.DemiBold
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                    Rectangle {
                        width: 78; height: 26; radius: 10
                        color: heos.loggedIn ? "#2a1b20" : "#ef4444"
                        Text {
                            anchors.centerIn: parent
                            text: heos.loggedIn ? "Sign Out" : "Sign In"
                            color: heos.loggedIn ? "#fda4af" : "#ffffff"
                            font.pixelSize: 11
                            font.weight: Font.Bold
                        }
                        MouseArea {
                            anchors.fill: parent
                            onClicked: {
                                if (heos.loggedIn) bridge.logoutYtMusic()
                                else ytmRoot.showLoginSheet = true
                            }
                        }
                    }
                }

                // Row 2: Target HEOS Speaker Selector
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6
                    MaterialIcon { name: "speaker"; size: 18; color: "#cbd5e1" }
                    Repeater {
                        model: heos.players || []
                        delegate: Rectangle {
                            Layout.fillWidth: true; height: 26; radius: 8
                            property bool isActive: modelData.pid === heos.activePid
                            color: isActive ? "#ef4444" : "#12151c"
                            Text {
                                anchors.centerIn: parent
                                width: parent.width - 8
                                horizontalAlignment: Text.AlignHCenter
                                elide: Text.ElideRight
                                text: modelData.name
                                color: "#ffffff"
                                font.pixelSize: 11
                                font.weight: Font.DemiBold
                            }
                            MouseArea { anchors.fill: parent; onClicked: bridge.selectHeosPlayer(modelData.pid) }
                        }
                    }
                    Rectangle {
                        width: 64; height: 26; radius: 8; color: "#283044"
                        Text { anchors.centerIn: parent; text: "Scan"; color: "#7dd3fc"; font.pixelSize: 11; font.weight: Font.DemiBold }
                        MouseArea { anchors.fill: parent; onClicked: bridge.discoverHeos() }
                    }
                }
            }
        }

        // Personal Playlists Row (when signed in)
        RowLayout {
            Layout.fillWidth: true
            spacing: 6
            visible: heos.loggedIn && (heos.playlists || []).length > 0
            Repeater {
                model: (heos.playlists || []).slice(0, 3)
                delegate: Rectangle {
                    Layout.fillWidth: true; height: 32; radius: 10
                    property bool active: heos.activePlaylist === modelData.id
                    color: active ? "#ef4444" : "#221820"
                    border.color: active ? "#ef4444" : "#4c2630"
                    Text {
                        anchors.centerIn: parent
                        width: parent.width - 8
                        horizontalAlignment: Text.AlignHCenter
                        elide: Text.ElideRight
                        text: modelData.name
                        color: "#ffffff"
                        font.pixelSize: 11
                        font.weight: Font.DemiBold
                    }
                    MouseArea { anchors.fill: parent; onClicked: bridge.loadYtPlaylist(modelData.id) }
                }
            }
        }

        // YouTube Music Search Row (pops up QWERTY keyboard automatically!)
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            TextField {
                id: searchField
                Layout.fillWidth: true
                placeholderText: "Search YouTube Music..."
                color: "#ffffff"
                font.pixelSize: 14
                background: Rectangle { radius: 14; color: "#1c202a"; border.color: "#2a2f3d" }
                onAccepted: bridge.searchYtMusic(text)
            }
            Rectangle {
                width: 68; height: 40; radius: 14; color: "#ef4444"
                Text { anchors.centerIn: parent; text: "Find"; color: "#ffffff"; font.pixelSize: 13; font.weight: Font.Bold }
                MouseArea { anchors.fill: parent; onClicked: bridge.searchYtMusic(searchField.text) }
            }
        }

        // Track Results List
        ListView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: 8
            model: heos.results || []

            delegate: Rectangle {
                width: ListView.view.width
                height: 60
                radius: 16
                property bool isNowPlaying: heos.title === modelData.title && heos.playState !== "stop"
                color: isNowPlaying ? "#2b161b" : "#1c202a"
                border.color: isNowPlaying ? "#ef4444" : "#2a2f3d"

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 12
                    anchors.rightMargin: 12
                    spacing: 10

                    Rectangle {
                        width: 36; height: 36; radius: 12
                        color: modelData.accent || "#ef4444"
                        MaterialIcon { anchors.centerIn: parent; name: isNowPlaying ? "volume_up" : "play"; size: 22; color: "#ffffff" }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        Text {
                            text: modelData.title
                            color: "#ffffff"
                            font.pixelSize: 14
                            font.weight: Font.DemiBold
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                        Text {
                            text: modelData.artist + " • " + (modelData.duration || "")
                            color: "#94a3b8"
                            font.pixelSize: 12
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                    }
                }
                MouseArea {
                    anchors.fill: parent
                    onClicked: bridge.castYtMusic(modelData.id)
                }
            }
        }

        // Now Playing & HEOS Volume Bar (only visible while playing/paused)
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 92
            radius: 18
            color: "#1b1418"
            border.color: "#ef4444"
            visible: (heos.playState === "play" || heos.playState === "pause") && (heos.title || "").length > 0

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 10
                spacing: 6
                RowLayout {
                    Layout.fillWidth: true
                    ColumnLayout {
                        Layout.fillWidth: true; spacing: 1
                        Text { text: heos.title || ""; color: "#ffffff"; font.pixelSize: 13; font.weight: Font.Bold; elide: Text.ElideRight; Layout.fillWidth: true }
                        Text { text: (heos.artist || "") + " → " + (heos.activePlayerName || "HEOS"); color: "#fca5a5"; font.pixelSize: 11; elide: Text.ElideRight; Layout.fillWidth: true }
                    }
                    Rectangle {
                        width: 32; height: 30; radius: 10; color: "#2a2f3d"
                        MaterialIcon { anchors.centerIn: parent; name: "skip_previous"; size: 20; color: "#ffffff" }
                        MouseArea { anchors.fill: parent; onClicked: bridge.mediaAction("prev") }
                    }
                    Rectangle {
                        width: 36; height: 30; radius: 10; color: "#ef4444"
                        MaterialIcon { anchors.centerIn: parent; name: heos.playState === "play" ? "pause" : "play"; size: 22; color: "#ffffff" }
                        MouseArea { anchors.fill: parent; onClicked: bridge.mediaAction("play_pause") }
                    }
                    Rectangle {
                        width: 32; height: 30; radius: 10; color: "#2a2f3d"
                        MaterialIcon { anchors.centerIn: parent; name: "skip_next"; size: 20; color: "#ffffff" }
                        MouseArea { anchors.fill: parent; onClicked: bridge.mediaAction("next") }
                    }
                    Rectangle {
                        width: 32; height: 30; radius: 10; color: "#2a2f3d"
                        MaterialIcon { anchors.centerIn: parent; name: "stop"; size: 20; color: "#ffffff" }
                        MouseArea { anchors.fill: parent; onClicked: bridge.mediaAction("stop") }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true; spacing: 8
                    MaterialIcon { name: "volume_up"; size: 16; color: "#cbd5e1" }
                    Text { text: (heos.volume || 0) + "%"; color: "#cbd5e1"; font.pixelSize: 11 }
                    Slider {
                        Layout.fillWidth: true
                        from: 0; to: 100
                        value: heos.volume || 35
                        onMoved: bridge.setHeosVolume(Math.round(value))
                    }
                }
            }
        }
    }

    // Direct On-Remote YouTube Music Sign-In Overlay (uses global QWERTY keyboard!)
    Rectangle {
        anchors.fill: parent
        color: "#f2111318"
        visible: ytmRoot.showLoginSheet
        z: 10

        ColumnLayout {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 16
            spacing: 10

            RowLayout {
                Layout.fillWidth: true
                Text { text: "Sign in to YouTube Music"; color: "#ffffff"; font.pixelSize: 17; font.weight: Font.Bold }
                Item { Layout.fillWidth: true }
                Rectangle {
                    width: 68; height: 30; radius: 10; color: "#262d3d"
                    Text { anchors.centerIn: parent; text: "Cancel"; color: "#cbd5e1"; font.pixelSize: 12 }
                    MouseArea { anchors.fill: parent; onClicked: ytmRoot.showLoginSheet = false }
                }
            }

            Text {
                text: "Tap a field for the QWERTY keyboard, or open http://" + ((bridge.state.sysInfo && bridge.state.sysInfo.ipAddr) || "yio.local") + ":8080/ytmusic on your phone/PC to paste your Cookie."
                color: "#94a3b8"
                font.pixelSize: 12
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }

            TextField {
                id: ytmEmailField
                Layout.fillWidth: true
                placeholderText: "Google email or @handle"
                color: "#ffffff"
                font.pixelSize: 14
                background: Rectangle { radius: 12; color: "#1c202a"; border.color: "#2e3545" }
            }

            TextField {
                id: ytmCredField
                Layout.fillWidth: true
                placeholderText: "Browser Cookie / OAuth token (optional)"
                echoMode: TextInput.Password
                color: "#ffffff"
                font.pixelSize: 14
                background: Rectangle { radius: 12; color: "#1c202a"; border.color: "#2e3545" }
                onAccepted: {
                    bridge.loginYtMusic(ytmEmailField.text, ytmCredField.text)
                    ytmRoot.showLoginSheet = false
                }
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 44
                radius: 14
                color: "#ef4444"
                Text { anchors.centerIn: parent; text: "Sign In & Load Library"; color: "#ffffff"; font.pixelSize: 14; font.weight: Font.Bold }
                MouseArea {
                    anchors.fill: parent
                    onClicked: {
                        bridge.loginYtMusic(ytmEmailField.text, ytmCredField.text)
                        ytmRoot.showLoginSheet = false
                    }
                }
            }
        }
    }
}
