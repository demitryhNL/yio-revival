import QtQuick 2.15
import QtQuick.Layouts 1.15
import ".."   // MaterialIcon.qml (apps/ root, synced next to every app)

Item {
    id: clockRoot
    property date now: new Date()

    Timer {
        interval: 1000
        running: true
        repeat: true
        onTriggered: clockRoot.now = new Date()
    }

    Rectangle {
        anchors.fill: parent
        color: "#07080b"

        ColumnLayout {
            anchors.centerIn: parent
            spacing: 14

            Text {
                text: Qt.formatTime(clockRoot.now, "HH:mm")
                color: "#f8fafc"
                font.pixelSize: 112
                font.weight: Font.Bold
                Layout.alignment: Qt.AlignHCenter
            }
            Text {
                text: Qt.formatDate(clockRoot.now, "dddd, d MMMM")
                color: "#94a3b8"
                font.pixelSize: 22
                Layout.alignment: Qt.AlignHCenter
            }

            Rectangle {
                Layout.topMargin: 18
                Layout.alignment: Qt.AlignHCenter
                implicitWidth: weatherRow.implicitWidth + 36
                height: 54; radius: 27
                color: "#141821"
                border.color: "#232a38"

                RowLayout {
                    id: weatherRow
                    anchors.centerIn: parent
                    spacing: 10
                    MaterialIcon { name: (bridge.state.weather && bridge.state.weather.icon) || "partly_cloudy"; size: 28; color: "#fde68a" }
                    Text {
                        text: ((bridge.state.weather && bridge.state.weather.tempC !== undefined) ? bridge.state.weather.tempC : 7) + "°C  •  " + ((bridge.state.weather && bridge.state.weather.condition) || "Cloudy")
                        color: "#e2e8f0"
                        font.pixelSize: 16
                    }
                }
            }

            Row {
                Layout.topMargin: 12
                Layout.alignment: Qt.AlignHCenter
                spacing: 6
                MaterialIcon { anchors.verticalCenter: parent.verticalCenter; name: bridge.state.batteryCharging ? "bolt" : "battery"; size: 20; color: bridge.state.batteryCharging ? "#34d399" : "#64748b" }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: (bridge.state.batteryCharging ? "Docked • Charging " : "Battery ") + bridge.state.batteryPct + "%"
                    color: bridge.state.batteryCharging ? "#34d399" : "#64748b"
                    font.pixelSize: 15
                }
            }
        }
    }
}
