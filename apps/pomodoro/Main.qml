import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import ".."   // MaterialIcon.qml (apps/ root, synced next to every app)

Item {
    id: pomoRoot
    property string phase: "focus" // "focus" | "break"
    property int remainingSec: 25 * 60
    property bool running: false
    property int completedSessions: 0
    property bool syncHue: true

    function fmt(sec) {
        var m = Math.floor(sec / 60)
        var s = sec % 60
        return (m < 10 ? "0" : "") + m + ":" + (s < 10 ? "0" : "") + s
    }

    function switchPhase(newPhase) {
        phase = newPhase
        remainingSec = (newPhase === "focus" ? 25 : 5) * 60
        if (syncHue) bridge.setPomodoroHue(newPhase)
    }

    Timer {
        interval: 1000
        running: pomoRoot.running
        repeat: true
        onTriggered: {
            if (pomoRoot.remainingSec > 1) {
                pomoRoot.remainingSec -= 1
            } else {
                bridge.haptic("buzz")
                if (pomoRoot.phase === "focus") {
                    pomoRoot.completedSessions += 1
                    pomoRoot.switchPhase("break")
                } else {
                    pomoRoot.switchPhase("focus")
                }
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 14

        RowLayout {
            Layout.fillWidth: true; spacing: 10
            Repeater {
                model: [{ id: "focus", lbl: "Focus (25m)", ico: "self_improvement" }, { id: "break", lbl: "Break (5m)", ico: "fireplace" }]
                delegate: Rectangle {
                    Layout.fillWidth: true; height: 46; radius: 14
                    color: pomoRoot.phase === modelData.id ? (modelData.id === "focus" ? "#3b1b26" : "#2e2416") : "#1c202a"
                    border.color: pomoRoot.phase === modelData.id ? (modelData.id === "focus" ? "#f43f5e" : "#f59e0b") : "#2a2f3d"
                    Row {
                        anchors.centerIn: parent; spacing: 8
                        MaterialIcon { anchors.verticalCenter: parent.verticalCenter; name: modelData.ico; size: 20; color: "#ffffff" }
                        Text { anchors.verticalCenter: parent.verticalCenter; text: modelData.lbl; color: "#fff"; font.pixelSize: 14; font.weight: Font.Medium }
                    }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: {
                            bridge.haptic("click")
                            pomoRoot.running = false
                            pomoRoot.switchPhase(modelData.id)
                        }
                    }
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 220
            radius: 28
            color: "#1c202a"
            border.width: 2
            border.color: pomoRoot.phase === "focus" ? "#f43f5e" : "#f59e0b"

            ColumnLayout {
                anchors.centerIn: parent
                spacing: 8
                Text {
                    text: pomoRoot.phase === "focus" ? "DEEP FOCUS" : "TAKE A BREAK"
                    color: pomoRoot.phase === "focus" ? "#fda4af" : "#fcd34d"
                    font.pixelSize: 14; font.letterSpacing: 1.5; font.weight: Font.Bold
                    Layout.alignment: Qt.AlignHCenter
                }
                Text {
                    text: pomoRoot.fmt(pomoRoot.remainingSec)
                    color: "#ffffff"
                    font.pixelSize: 70; font.weight: Font.Bold; font.family: "monospace"
                    Layout.alignment: Qt.AlignHCenter
                }
                Text {
                    text: "Completed sessions: " + pomoRoot.completedSessions
                    color: "#9aa3b2"; font.pixelSize: 14
                    Layout.alignment: Qt.AlignHCenter
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            height: 58; radius: 18
            color: "#1c202a"; border.color: "#2a2f3d"
            RowLayout {
                anchors.fill: parent; anchors.leftMargin: 16; anchors.rightMargin: 12
                MaterialIcon { name: "lightbulb"; size: 22; color: "#fde68a" }
                Text { Layout.leftMargin: 8; text: "Sync Hue (Cool Focus / Warm Break)"; color: "#eef1f6"; font.pixelSize: 14 }
                Item { Layout.fillWidth: true }
                Switch {
                    checked: pomoRoot.syncHue
                    onToggled: pomoRoot.syncHue = checked
                }
            }
        }

        Item { Layout.fillHeight: true }

        RowLayout {
            Layout.fillWidth: true; spacing: 12
            Rectangle {
                Layout.fillWidth: true; height: 60; radius: 20
                color: pomoRoot.phase === "focus" ? "#f43f5e" : "#f59e0b"
                Row {
                    anchors.centerIn: parent; spacing: 8
                    MaterialIcon { anchors.verticalCenter: parent.verticalCenter; name: pomoRoot.running ? "pause" : "play"; size: 28; color: "#ffffff" }
                    Text { anchors.verticalCenter: parent.verticalCenter; text: pomoRoot.running ? "Pause" : "Start"; color: "#ffffff"; font.pixelSize: 18; font.weight: Font.Bold }
                }
                MouseArea {
                    anchors.fill: parent
                    onClicked: {
                        bridge.haptic("bump")
                        pomoRoot.running = !pomoRoot.running
                        if (pomoRoot.running && pomoRoot.syncHue) bridge.setPomodoroHue(pomoRoot.phase)
                    }
                }
            }
            Rectangle {
                width: 110; height: 60; radius: 20; color: "#232734"; border.color: "#32384a"
                Text { anchors.centerIn: parent; text: "Reset"; color: "#fff"; font.pixelSize: 16 }
                MouseArea {
                    anchors.fill: parent
                    onClicked: {
                        bridge.haptic("click")
                        pomoRoot.running = false
                        pomoRoot.remainingSec = (pomoRoot.phase === "focus" ? 25 : 5) * 60
                    }
                }
            }
        }
    }
}
