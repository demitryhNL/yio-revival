import QtQuick 2.15
import QtQuick.Layouts 1.15
import ".."   // MaterialIcon.qml (apps/ root, synced next to every app)

Item {
    id: weatherRoot
    Component.onCompleted: bridge.refreshWeather()

    readonly property var w: bridge.state.weather || {}

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 14

        // Hero Weather Card
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 196
            radius: 26
            color: "#172030"
            border.color: "#38bdf8"

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 20
                spacing: 6

                RowLayout {
                    Layout.fillWidth: true
                    Text { text: (w.city || "Local") + " Weather"; color: "#93c5fd"; font.pixelSize: 15; font.weight: Font.Medium }
                    Item { Layout.fillWidth: true }
                    Rectangle {
                        width: 78; height: 32; radius: 10; color: "#22324a"
                        Row {
                            anchors.centerIn: parent; spacing: 4
                            MaterialIcon { anchors.verticalCenter: parent.verticalCenter; name: "refresh"; size: 18; color: "#e0f2fe" }
                            Text { anchors.verticalCenter: parent.verticalCenter; text: "Sync"; color: "#e0f2fe"; font.pixelSize: 13 }
                        }
                        MouseArea { anchors.fill: parent; onClicked: { bridge.haptic("click"); bridge.refreshWeather() } }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 16
                    MaterialIcon { name: w.icon || "partly_cloudy"; size: 72; color: "#fde68a" }
                    ColumnLayout {
                        spacing: 2
                        Text { text: (w.tempC !== undefined ? w.tempC : 7) + "°C"; color: "#ffffff"; font.pixelSize: 48; font.weight: Font.Bold }
                        Text { text: w.condition || "Partly Cloudy"; color: "#cbd5e1"; font.pixelSize: 16 }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 18
                    Text { text: "Feels " + (w.feelsC !== undefined ? w.feelsC : 5) + "°C"; color: "#94a3b8"; font.pixelSize: 14 }
                    Row {
                        spacing: 4
                        MaterialIcon { anchors.verticalCenter: parent.verticalCenter; name: "water_drop"; size: 18; color: "#7dd3fc" }
                        Text { anchors.verticalCenter: parent.verticalCenter; text: (w.rainChance || 0) + "%"; color: "#7dd3fc"; font.pixelSize: 14 }
                    }
                    Row {
                        spacing: 4
                        MaterialIcon { anchors.verticalCenter: parent.verticalCenter; name: "air"; size: 18; color: "#94a3b8" }
                        Text { anchors.verticalCenter: parent.verticalCenter; text: (w.windKmh || 0) + " km/h"; color: "#94a3b8"; font.pixelSize: 14 }
                    }
                }
            }
        }

        Text {
            text: "NEXT 6 HOURS (OPEN-METEO)"
            color: "#8e97a8"
            font.pixelSize: 12
            font.letterSpacing: 1.2
            font.weight: Font.DemiBold
        }

        // Hourly forecast rows
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 8
            Repeater {
                model: w.hourly || []
                delegate: Rectangle {
                    Layout.fillWidth: true
                    height: 52; radius: 16
                    color: "#1c202a"; border.color: "#2a2f3d"
                    RowLayout {
                        anchors.fill: parent; anchors.leftMargin: 16; anchors.rightMargin: 16; spacing: 12
                        Text { text: modelData.hour; color: "#9aa3b2"; font.pixelSize: 15; Layout.preferredWidth: 58 }
                        Text { text: modelData.icon; font.pixelSize: 22 }
                        Rectangle {
                            Layout.fillWidth: true; height: 8; radius: 4; color: "#262c3a"
                            Rectangle {
                                width: parent.width * (Math.min(100, modelData.rain) / 100.0)
                                height: parent.height; radius: 4; color: "#38bdf8"
                            }
                        }
                        Text { text: modelData.rain + "%"; color: "#7dd3fc"; font.pixelSize: 13; Layout.preferredWidth: 42; horizontalAlignment: Text.AlignRight }
                        Text { text: modelData.temp + "°"; color: "#ffffff"; font.pixelSize: 17; font.weight: Font.Bold; Layout.preferredWidth: 42; horizontalAlignment: Text.AlignRight }
                    }
                }
            }
        }

        Item { Layout.fillHeight: true }
    }
}
