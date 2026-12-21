import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15

Item {
    id: ytmRoot
    readonly property var heos: bridge.state.heos || ({})

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 14
        spacing: 10

        // Target HEOS Speaker Selector Bar
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 68
            radius: 18
            color: "#1c202a"
            border.color: heos.connected ? "#34d399" : "#2a2f3d"

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 10
                spacing: 6
                RowLayout {
                    Layout.fillWidth: true
                    Text {
                        text: "🔊 Cast Target: " + (heos.activePlayerName || "HEOS Speaker")
                        color: "#ffffff"
                        font.pixelSize: 13
                        font.weight: Font.DemiBold
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                    Rectangle {
                        width: 74; height: 26; radius: 10; color: "#283044"
                        Text { anchors.centerIn: parent; text: "Discover"; color: "#7dd3fc"; font.pixelSize: 11; font.weight: Font.DemiBold }
                        MouseArea { anchors.fill: parent; onClicked: bridge.discoverHeos() }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6
                    Repeater {
                        model: heos.players || []
                        delegate: Rectangle {
                            Layout.fillWidth: true; height: 24; radius: 8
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
                }
            }
        }

        // YouTube Music Search Row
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

        // Quick Mood Chips
        RowLayout {
            Layout.fillWidth: true
            spacing: 6
            Repeater {
                model: ["Lofi Chill", "Daft Punk", "Queen", "Top Pop"]
                delegate: Rectangle {
                    Layout.fillWidth: true; height: 30; radius: 10
                    color: "#1c202a"; border.color: "#2a2f3d"
                    Text { anchors.centerIn: parent; text: modelData; color: "#cbd5e1"; font.pixelSize: 11 }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: {
                            searchField.text = modelData
                            bridge.searchYtMusic(modelData)
                        }
                    }
                }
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
                height: 62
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
                        width: 38; height: 38; radius: 12
                        color: modelData.accent || "#ef4444"
                        Text { anchors.centerIn: parent; text: isNowPlaying ? "🔊" : "▶"; color: "#ffffff"; font.pixelSize: 16 }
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
            Layout.preferredHeight: 96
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
                        width: 32; height: 32; radius: 10; color: "#2a2f3d"
                        Text { anchors.centerIn: parent; text: "⏮"; color: "#ffffff"; font.pixelSize: 13 }
                        MouseArea { anchors.fill: parent; onClicked: bridge.mediaAction("prev") }
                    }
                    Rectangle {
                        width: 36; height: 32; radius: 10; color: "#ef4444"
                        Text { anchors.centerIn: parent; text: heos.playState === "play" ? "⏸" : "▶"; color: "#ffffff"; font.pixelSize: 14 }
                        MouseArea { anchors.fill: parent; onClicked: bridge.mediaAction("play_pause") }
                    }
                    Rectangle {
                        width: 32; height: 32; radius: 10; color: "#2a2f3d"
                        Text { anchors.centerIn: parent; text: "⏭"; color: "#ffffff"; font.pixelSize: 13 }
                        MouseArea { anchors.fill: parent; onClicked: bridge.mediaAction("next") }
                    }
                    Rectangle {
                        width: 32; height: 32; radius: 10; color: "#2a2f3d"
                        Text { anchors.centerIn: parent; text: "⏹"; color: "#ffffff"; font.pixelSize: 13 }
                        MouseArea { anchors.fill: parent; onClicked: bridge.mediaAction("stop") }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true; spacing: 8
                    Text { text: "🔊 " + (heos.volume || 0) + "%"; color: "#cbd5e1"; font.pixelSize: 11 }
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
}
