import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import ".."   // MaterialIcon.qml (apps/ root, synced next to every app)

Item {
    id: timerRoot
    property bool stopwatchMode: false
    property int totalSec: 300
    property int remainingSec: 300
    property int elapsedSec: 0
    property bool running: false
    property bool blinkHueOnDone: true
    property bool finishedAlert: false

    function fmt(sec) {
        var m = Math.floor(sec / 60)
        var s = sec % 60
        return (m < 10 ? "0" : "") + m + ":" + (s < 10 ? "0" : "") + s
    }

    Timer {
        interval: 1000
        running: timerRoot.running
        repeat: true
        onTriggered: {
            if (timerRoot.stopwatchMode) {
                timerRoot.elapsedSec += 1
            } else if (timerRoot.remainingSec > 1) {
                timerRoot.remainingSec -= 1
            } else {
                timerRoot.remainingSec = 0
                timerRoot.running = false
                timerRoot.finishedAlert = true
                if (timerRoot.blinkHueOnDone) {
                    bridge.blinkHue()
                } else {
                    bridge.haptic("buzz")
                }
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 14

        // Mode toggle pill
        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            Repeater {
                model: [{ lbl: "Countdown", ico: "hourglass", sw: false }, { lbl: "Stopwatch", ico: "timer", sw: true }]
                delegate: Rectangle {
                    Layout.fillWidth: true; height: 42; radius: 14
                    color: timerRoot.stopwatchMode === modelData.sw ? "#242a38" : "#181b23"
                    border.color: timerRoot.stopwatchMode === modelData.sw ? "#38bdf8" : "#262a34"
                    Row {
                        anchors.centerIn: parent; spacing: 8
                        MaterialIcon { anchors.verticalCenter: parent.verticalCenter; name: modelData.ico; size: 20; color: "#ffffff" }
                        Text { anchors.verticalCenter: parent.verticalCenter; text: modelData.lbl; color: "#ffffff"; font.pixelSize: 14; font.weight: Font.Medium }
                    }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: {
                            bridge.haptic("click")
                            timerRoot.running = false
                            timerRoot.finishedAlert = false
                            timerRoot.stopwatchMode = modelData.sw
                        }
                    }
                }
            }
        }

        // Big readout card
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 190
            radius: 28
            color: timerRoot.finishedAlert ? "#2b1d14" : "#1c202a"
            border.width: 2
            border.color: timerRoot.finishedAlert ? "#f59e0b" : (timerRoot.running ? "#38bdf8" : "#2a2f3d")

            ColumnLayout {
                anchors.centerIn: parent
                spacing: 6
                Text {
                    text: timerRoot.fmt(timerRoot.stopwatchMode ? timerRoot.elapsedSec : timerRoot.remainingSec)
                    color: "#ffffff"
                    font.pixelSize: 64
                    font.weight: Font.Bold
                    font.family: "monospace"
                    Layout.alignment: Qt.AlignHCenter
                }
                Text {
                    text: timerRoot.finishedAlert ? "Time's up! (Hue blinked)" : (timerRoot.running ? "Running..." : "Ready")
                    color: timerRoot.finishedAlert ? "#fbbf24" : "#8891a2"
                    font.pixelSize: 15
                    Layout.alignment: Qt.AlignHCenter
                }
            }
        }

        // Quick preset chips (Countdown only)
        GridLayout {
            Layout.fillWidth: true
            columns: 4
            columnSpacing: 8
            rowSpacing: 8
            visible: !timerRoot.stopwatchMode

            Repeater {
                model: [
                    { lbl: "1m", sec: 60 },
                    { lbl: "5m", sec: 300 },
                    { lbl: "10m", sec: 600 },
                    { lbl: "15m", sec: 900 },
                    { lbl: "20m", sec: 1200 },
                    { lbl: "30m", sec: 1800 },
                    { lbl: "+1m", sec: -1 },
                    { lbl: "−1m", sec: -2 }
                ]
                delegate: Rectangle {
                    Layout.fillWidth: true; height: 48; radius: 14
                    color: "#1c202a"; border.color: "#2a2f3d"
                    Text { anchors.centerIn: parent; text: modelData.lbl; color: "#eef1f6"; font.pixelSize: 15; font.weight: Font.Medium }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: {
                            bridge.haptic("click")
                            timerRoot.finishedAlert = false
                            if (modelData.sec === -1) {
                                timerRoot.remainingSec += 60
                                timerRoot.totalSec = timerRoot.remainingSec
                            } else if (modelData.sec === -2) {
                                timerRoot.remainingSec = Math.max(10, timerRoot.remainingSec - 60)
                                timerRoot.totalSec = timerRoot.remainingSec
                            } else {
                                timerRoot.running = false
                                timerRoot.totalSec = modelData.sec
                                timerRoot.remainingSec = modelData.sec
                            }
                        }
                    }
                }
            }
        }

        // Hue Blink toggle
        Rectangle {
            Layout.fillWidth: true
            height: 56; radius: 18
            color: "#1c202a"; border.color: "#2a2f3d"
            visible: !timerRoot.stopwatchMode
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 16; anchors.rightMargin: 12
                MaterialIcon { name: "lightbulb"; size: 22; color: "#fde68a" }
                Text { Layout.leftMargin: 8; text: "Blink Living Room Hue when done"; color: "#eef1f6"; font.pixelSize: 14 }
                Item { Layout.fillWidth: true }
                Switch {
                    checked: timerRoot.blinkHueOnDone
                    onToggled: timerRoot.blinkHueOnDone = checked
                }
            }
        }

        Item { Layout.fillHeight: true }

        // Start / Reset controls
        RowLayout {
            Layout.fillWidth: true
            spacing: 12
            Rectangle {
                Layout.fillWidth: true; height: 60; radius: 20
                color: timerRoot.running ? "#f59e0b" : "#38bdf8"
                Row {
                    anchors.centerIn: parent; spacing: 8
                    MaterialIcon { anchors.verticalCenter: parent.verticalCenter; name: timerRoot.running ? "pause" : "play"; size: 28; color: "#091018" }
                    Text { anchors.verticalCenter: parent.verticalCenter; text: timerRoot.running ? "Pause" : "Start"; color: "#091018"; font.pixelSize: 18; font.weight: Font.Bold }
                }
                MouseArea {
                    anchors.fill: parent
                    onClicked: {
                        bridge.haptic("bump")
                        timerRoot.finishedAlert = false
                        if (!timerRoot.stopwatchMode && timerRoot.remainingSec === 0) timerRoot.remainingSec = timerRoot.totalSec
                        timerRoot.running = !timerRoot.running
                    }
                }
            }
            Rectangle {
                width: 110; height: 60; radius: 20
                color: "#232734"; border.color: "#32384a"
                Text { anchors.centerIn: parent; text: "Reset"; color: "#ffffff"; font.pixelSize: 16; font.weight: Font.Medium }
                MouseArea {
                    anchors.fill: parent
                    onClicked: {
                        bridge.haptic("click")
                        timerRoot.running = false
                        timerRoot.finishedAlert = false
                        timerRoot.elapsedSec = 0
                        timerRoot.remainingSec = timerRoot.totalSec
                    }
                }
            }
        }
    }
}
