import QtQuick 2.15
import QtQuick.Layouts 1.15
import ".."   // MaterialIcon.qml (apps/ root, synced next to every app)

Item {
    id: ambRoot
    property int bedtimeMins: 30

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 14

        Rectangle {
            Layout.fillWidth: true
            height: 76; radius: 22
            color: bridge.state.activeAmbience ? "#262018" : "#1c202a"
            border.color: bridge.state.activeAmbience ? "#fb923c" : "#2a2f3d"
            RowLayout {
                anchors.fill: parent; anchors.margins: 16
                ColumnLayout {
                    spacing: 2
                    Text {
                        text: bridge.state.activeAmbience ? ("Active: " + bridge.state.activeAmbience.toUpperCase()) : "No Ambience Running"
                        color: "#ffffff"; font.pixelSize: 16; font.weight: Font.Bold
                    }
                    Text {
                        text: bridge.state.activeAmbience === "bedtime"
                              ? ("Fading out — " + Math.ceil((bridge.state.ambienceRemainingSec || 0) / 60) + " min left")
                              : "Animates your Living Room Hue lights locally"
                        color: "#9aa3b2"; font.pixelSize: 13
                    }
                }
                Item { Layout.fillWidth: true }
                Rectangle {
                    visible: !!bridge.state.activeAmbience
                    width: 72; height: 38; radius: 12; color: "#ef4444"
                    Text { anchors.centerIn: parent; text: "Stop"; color: "#fff"; font.pixelSize: 14; font.weight: Font.Bold }
                    MouseArea { anchors.fill: parent; onClicked: bridge.stopAmbience() }
                }
            }
        }

        // Dynamic Hue Mood Cards
        Repeater {
            model: [
                { id: "fireplace", icon: "fireplace", title: "Fireplace Flicker", sub: "Warm amber & ember flicker", accent: "#f97316" },
                { id: "aurora",    icon: "star", title: "Northern Aurora",   sub: "Slow teal, mint & violet drift", accent: "#38d9c0" }
            ]
            delegate: Rectangle {
                Layout.fillWidth: true
                height: 92; radius: 24
                color: bridge.state.activeAmbience === modelData.id ? "#282430" : "#1c202a"
                border.width: bridge.state.activeAmbience === modelData.id ? 2 : 1
                border.color: modelData.accent
                RowLayout {
                    anchors.fill: parent; anchors.margins: 16; spacing: 14
                    MaterialIcon { name: modelData.icon; size: 34; color: modelData.accent }
                    ColumnLayout {
                        spacing: 2
                        Text { text: modelData.title; color: "#ffffff"; font.pixelSize: 17; font.weight: Font.DemiBold }
                        Text { text: modelData.sub; color: "#9aa3b2"; font.pixelSize: 13 }
                    }
                }
                MouseArea {
                    anchors.fill: parent
                    onClicked: bridge.startAmbience(modelData.id, 0)
                }
            }
        }

        // Bedtime Fade Card
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 168
            radius: 24
            color: bridge.state.activeAmbience === "bedtime" ? "#261f2b" : "#1c202a"
            border.color: "#a78bfa"

            ColumnLayout {
                anchors.fill: parent; anchors.margins: 16; spacing: 12
                RowLayout {
                    MaterialIcon { name: "bedtime"; size: 30; color: "#a78bfa" }
                    ColumnLayout {
                        spacing: 2
                        Text { text: "Bedtime Fade + TV Off"; color: "#ffffff"; font.pixelSize: 17; font.weight: Font.DemiBold }
                        Text { text: "Gradually dims Hue lights to off, then powers off TV"; color: "#9aa3b2"; font.pixelSize: 12 }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true; spacing: 8
                    Repeater {
                        model: [15, 30, 45, 60]
                        delegate: Rectangle {
                            Layout.fillWidth: true; height: 40; radius: 12
                            color: ambRoot.bedtimeMins === modelData ? "#7c3aed" : "#252936"
                            Text { anchors.centerIn: parent; text: modelData + "m"; color: "#fff"; font.pixelSize: 14; font.weight: Font.Medium }
                            MouseArea { anchors.fill: parent; onClicked: { bridge.haptic("click"); ambRoot.bedtimeMins = modelData } }
                        }
                    }
                }
                Rectangle {
                    Layout.fillWidth: true; height: 44; radius: 14; color: "#8b5cf6"
                    Text { anchors.centerIn: parent; text: "Start " + ambRoot.bedtimeMins + "m Bedtime Fade"; color: "#fff"; font.pixelSize: 15; font.weight: Font.Bold }
                    MouseArea { anchors.fill: parent; onClicked: bridge.startAmbience("bedtime", ambRoot.bedtimeMins) }
                }
            }
        }

        Item { Layout.fillHeight: true }
    }
}
