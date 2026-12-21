import QtQuick 2.15
import QtQuick.Layouts 1.15
import ".."   // MaterialIcon.qml (apps/ root, synced next to every app)

Item {
    id: sysRoot
    Component.onCompleted: bridge.refreshSysInfo()

    Timer {
        interval: 3000
        running: true
        repeat: true
        onTriggered: bridge.refreshSysInfo()
    }

    readonly property var info: bridge.state.sysInfo || {}

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 12

        // Pi Zero W Telemetry Grid
        GridLayout {
            Layout.fillWidth: true
            columns: 2
            columnSpacing: 10
            rowSpacing: 10

            Repeater {
                model: [
                    { lbl: "CPU Load",    val: (info.cpuPct || 0) + "%",                                             accent: "#38bdf8" },
                    { lbl: "SoC Temp",    val: (info.socTempC || 0) + " °C",                                         accent: "#fb923c" },
                    { lbl: "RAM Used",    val: (info.memUsedMb || 0) + " / " + (info.memTotalMb || 512) + " MB",     accent: "#a78bfa" },
                    { lbl: "Swap Used",   val: (info.swapUsedMb || 0) + " / " + (info.swapTotalMb || 1280) + " MB",  accent: "#2dd4bf" }
                ]
                delegate: Rectangle {
                    Layout.fillWidth: true; height: 92; radius: 20
                    color: "#1c202a"; border.color: "#2a2f3d"
                    ColumnLayout {
                        anchors.fill: parent; anchors.margins: 14; spacing: 4
                        Text { text: modelData.lbl; color: "#8e97a8"; font.pixelSize: 13 }
                        Text { text: modelData.val; color: modelData.accent; font.pixelSize: 20; font.weight: Font.Bold }
                    }
                }
            }
        }

        // BQ27441 Battery Gauge Card
        Rectangle {
            Layout.fillWidth: true
            height: 136; radius: 22
            color: "#1c202a"; border.color: "#2a2f3d"
            ColumnLayout {
                anchors.fill: parent; anchors.margins: 16; spacing: 8
                Text { text: "BQ27441 BATTERY FUEL GAUGE (0x55)"; color: "#8e97a8"; font.pixelSize: 12; font.letterSpacing: 1 }
                RowLayout {
                    Layout.fillWidth: true
                    MaterialIcon { visible: bridge.state.batteryCharging; name: "bolt"; size: 30; color: "#34d399" }
                    Text {
                        text: bridge.state.batteryPct + "%"
                        color: "#34d399"; font.pixelSize: 30; font.weight: Font.Bold
                    }
                    Item { Layout.fillWidth: true }
                    Text { text: bridge.state.batteryVoltageMv + " mV  •  " + bridge.state.batteryMa + " mA"; color: "#cbd5e1"; font.pixelSize: 15 }
                }
                Text {
                    text: "Temp: " + (bridge.state.batteryTempC || 25) + " °C  •  Health (SoH): " + (bridge.state.batterySohPct || 100) + "%"
                    color: "#8e97a8"; font.pixelSize: 14
                }
            }
        }

        // Network & Connections Card
        Rectangle {
            Layout.fillWidth: true
            height: 134; radius: 22
            color: "#1c202a"; border.color: "#2a2f3d"
            ColumnLayout {
                anchors.fill: parent; anchors.margins: 16; spacing: 6
                Text { text: "NETWORK & INTEGRATIONS"; color: "#8e97a8"; font.pixelSize: 12; font.letterSpacing: 1 }
                Text { text: "Host: " + (info.hostname || "yio") + "  (" + (info.ipAddr || "127.0.0.1") + ")"; color: "#ffffff"; font.pixelSize: 14 }
                Text { text: "Hue Bridge: " + (bridge.state.hueConnected ? "Connected (" + bridge.state.hueBridgeIp + ")" : "Disconnected"); color: bridge.state.hueConnected ? "#34d399" : "#f87171"; font.pixelSize: 14 }
                Text { text: "Android TV: " + (bridge.state.tvConnected ? "Connected (" + bridge.state.tvHost + ")" : "Disconnected"); color: bridge.state.tvConnected ? "#38bdf8" : "#9aa3b2"; font.pixelSize: 14 }
            }
        }

        Item { Layout.fillHeight: true }
    }
}
