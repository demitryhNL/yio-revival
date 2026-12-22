import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15

// Lazy-loaded Apps / Tools Tab: Guest Wi-Fi QR Code, Live Energy & HomeWizard P1, Oude IJsselstreek Afvalkalender, Notes
Item {
    id: appsRoot
    property var ui: ({})
    property color accentColor: "#38bdf8"
    property string activeTool: "" // "" (grid) | "wifi_qr" | "energy" | "afval"
    signal openNotesRequested()

    readonly property var energy: (ui && ui.energy) ? ui.energy : ({})
    readonly property var p1: energy.p1 || ({})
    readonly property var prices: energy.prices || ({})
    readonly property var afval: (ui && ui.afval) ? ui.afval : ({})
    readonly property var guestWifi: (ui && ui.guestWifi) ? ui.guestWifi : ({})

    // =========================================================================
    // APPS GRID (2x2 clean Material You tiles)
    // =========================================================================
    Flickable {
        anchors.fill: parent
        anchors.margins: 16
        visible: appsRoot.activeTool === ""
        contentWidth: width
        contentHeight: gridCol.implicitHeight + 80
        boundsBehavior: Flickable.StopAtBounds

        ColumnLayout {
            id: gridCol
            width: parent.width
            spacing: 14

            RowLayout {
                Layout.fillWidth: true
                MaterialIcon { name: "apps"; size: 22; color: appsRoot.accentColor }
                Text { Layout.leftMargin: 6; text: "Apps & Utilities"; color: "#ffffff"; font.pixelSize: 20; font.weight: Font.Bold }
                Item { Layout.fillWidth: true }
                Rectangle {
                    width: 34; height: 34; radius: 12; color: "#1c202a"; border.color: "#2a2f3d"
                    MaterialIcon { anchors.centerIn: parent; name: "refresh"; size: 18; color: "#cbd5e1" }
                    MouseArea { anchors.fill: parent; onClicked: bridge.refreshHousehold() }
                }
            }

            GridLayout {
                Layout.fillWidth: true
                columns: 2
                columnSpacing: 12
                rowSpacing: 12

                // 1. Guest Wi-Fi QR Code
                Rectangle {
                    Layout.fillWidth: true; Layout.preferredHeight: 148; radius: 24
                    color: "#1c202a"; border.color: "#38bdf8"
                    ColumnLayout {
                        anchors.fill: parent; anchors.margins: 14; spacing: 6
                        Rectangle {
                            width: 44; height: 44; radius: 14; color: "#172c3f"
                            MaterialIcon { anchors.centerIn: parent; name: "qr_code"; size: 26; color: "#38bdf8" }
                        }
                        Item { Layout.fillHeight: true }
                        Text { text: "Guest Wi-Fi QR"; color: "#ffffff"; font.pixelSize: 16; font.weight: Font.Bold }
                        Text {
                            text: appsRoot.guestWifi.ssid ? ("Scan: " + appsRoot.guestWifi.ssid) : "Tap to configure"
                            color: "#94a3b8"; font.pixelSize: 12; elide: Text.ElideRight; Layout.fillWidth: true
                        }
                    }
                    MouseArea { anchors.fill: parent; onClicked: { bridge.haptic("click"); appsRoot.activeTool = "wifi_qr" } }
                }

                // 2. Live Energy & HomeWizard P1
                Rectangle {
                    Layout.fillWidth: true; Layout.preferredHeight: 148; radius: 24
                    color: "#1c202a"; border.color: appsRoot.energy.isSolarExport ? "#22c55e" : "#f59e0b"
                    ColumnLayout {
                        anchors.fill: parent; anchors.margins: 14; spacing: 6
                        Rectangle {
                            width: 44; height: 44; radius: 14
                            color: appsRoot.energy.isSolarExport ? "#122e22" : "#2d2211"
                            MaterialIcon {
                                anchors.centerIn: parent
                                name: appsRoot.energy.isSolarExport ? "solar" : "electric_meter"
                                size: 26; color: appsRoot.energy.isSolarExport ? "#22c55e" : "#f59e0b"
                            }
                        }
                        Item { Layout.fillHeight: true }
                        Text { text: "Energy & P1"; color: "#ffffff"; font.pixelSize: 16; font.weight: Font.Bold }
                        Text {
                            text: (appsRoot.p1.connected ? (appsRoot.energy.powerLabel + " • ") : "")
                                + (appsRoot.prices.available ? ("€" + Number(appsRoot.prices.currentPriceEur || 0).toFixed(2)) : "NL Prices")
                            color: appsRoot.energy.isSolarExport ? "#34d399" : "#fde68a"
                            font.pixelSize: 12; elide: Text.ElideRight; Layout.fillWidth: true
                        }
                    }
                    MouseArea { anchors.fill: parent; onClicked: { bridge.haptic("click"); appsRoot.activeTool = "energy" } }
                }

                // 3. Afvalkalender Oude IJsselstreek
                Rectangle {
                    Layout.fillWidth: true; Layout.preferredHeight: 148; radius: 24
                    color: "#1c202a"; border.color: "#22c55e"
                    ColumnLayout {
                        anchors.fill: parent; anchors.margins: 14; spacing: 6
                        Rectangle {
                            width: 44; height: 44; radius: 14; color: "#122e22"
                            MaterialIcon { anchors.centerIn: parent; name: "recycling"; size: 26; color: "#22c55e" }
                        }
                        Item { Layout.fillHeight: true }
                        Text { text: "Afvalkalender"; color: "#ffffff"; font.pixelSize: 16; font.weight: Font.Bold }
                        Text {
                            text: appsRoot.afval.nextSummary || "Oude IJsselstreek"
                            color: "#94a3b8"; font.pixelSize: 12; elide: Text.ElideRight; Layout.fillWidth: true
                        }
                    }
                    MouseArea { anchors.fill: parent; onClicked: { bridge.haptic("click"); appsRoot.activeTool = "afval" } }
                }

                // 4. Quick Notes & Checklist
                Rectangle {
                    Layout.fillWidth: true; Layout.preferredHeight: 148; radius: 24
                    color: "#1c202a"; border.color: "#fbbf24"
                    ColumnLayout {
                        anchors.fill: parent; anchors.margins: 14; spacing: 6
                        Rectangle {
                            width: 44; height: 44; radius: 14; color: "#2d2411"
                            MaterialIcon { anchors.centerIn: parent; name: "notes"; size: 26; color: "#fbbf24" }
                        }
                        Item { Layout.fillHeight: true }
                        Text { text: "Notes"; color: "#ffffff"; font.pixelSize: 16; font.weight: Font.Bold }
                        Text {
                            text: ((appsRoot.ui && appsRoot.ui.openNotesCount) || 0) + " open items"
                            color: "#94a3b8"; font.pixelSize: 12
                        }
                    }
                    MouseArea { anchors.fill: parent; onClicked: { bridge.haptic("click"); appsRoot.openNotesRequested() } }
                }
            }
        }
    }

    // =========================================================================
    // TOOL 1: GUEST WI-FI QR CODE (Crisp full-screen scanner view)
    // =========================================================================
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 14
        visible: appsRoot.activeTool === "wifi_qr"

        RowLayout {
            Layout.fillWidth: true
            Button { text: "Back"; onClicked: appsRoot.activeTool = "" }
            Text { Layout.leftMargin: 8; text: "Guest Wi-Fi QR"; color: "#ffffff"; font.pixelSize: 18; font.weight: Font.Bold; Layout.fillWidth: true }
        }

        Item { Layout.fillHeight: true }

        Rectangle {
            Layout.alignment: Qt.AlignHCenter
            width: 288; height: 288; radius: 24
            color: "#ffffff"
            visible: (appsRoot.guestWifi.qrUri || "").length > 0

            Image {
                anchors.fill: parent
                anchors.margins: 10
                sourceSize.width: 268
                sourceSize.height: 268
                smooth: false
                cache: true
                source: appsRoot.guestWifi.qrUri || ""
            }
        }

        ColumnLayout {
            Layout.fillWidth: true; spacing: 4
            Text {
                Layout.alignment: Qt.AlignHCenter
                text: appsRoot.guestWifi.ssid ? appsRoot.guestWifi.ssid : "No Guest Wi-Fi Configured"
                color: "#ffffff"; font.pixelSize: 20; font.weight: Font.Bold
            }
            Text {
                Layout.alignment: Qt.AlignHCenter
                text: appsRoot.guestWifi.ssid
                    ? (appsRoot.guestWifi.password ? ("Password: " + appsRoot.guestWifi.password) : "Open network (no password)")
                    : "Set SSID & password in Web Console -> All Settings"
                color: "#94a3b8"; font.pixelSize: 13
            }
            Text {
                Layout.alignment: Qt.AlignHCenter
                text: "Point any phone camera at this QR code to join"
                color: "#64748b"; font.pixelSize: 12
                visible: appsRoot.guestWifi.configured === true
            }
        }

        Item { Layout.fillHeight: true }
    }

    // =========================================================================
    // TOOL 2: LIVE ENERGY (HomeWizard P1 + EnergyZero NL Dynamic Prices)
    // =========================================================================
    Flickable {
        anchors.fill: parent
        anchors.margins: 16
        visible: appsRoot.activeTool === "energy"
        contentWidth: width
        contentHeight: energyCol.implicitHeight + 80
        boundsBehavior: Flickable.StopAtBounds

        ColumnLayout {
            id: energyCol
            width: parent.width
            spacing: 12

            RowLayout {
                Layout.fillWidth: true
                Button { text: "Back"; onClicked: appsRoot.activeTool = "" }
                Text { Layout.leftMargin: 8; text: "Energy & P1 Meter"; color: "#ffffff"; font.pixelSize: 18; font.weight: Font.Bold; Layout.fillWidth: true }
                Button { text: "Scan P1"; onClicked: bridge.discoverP1() }
            }

            // Live HomeWizard P1 Card
            Rectangle {
                Layout.fillWidth: true; Layout.preferredHeight: 136; radius: 22
                color: "#1c202a"
                border.color: appsRoot.energy.isSolarExport ? "#22c55e" : "#f59e0b"
                ColumnLayout {
                    anchors.fill: parent; anchors.margins: 16; spacing: 8
                    RowLayout {
                        Layout.fillWidth: true
                        MaterialIcon { name: appsRoot.energy.isSolarExport ? "solar" : "electric_meter"; size: 22; color: appsRoot.energy.isSolarExport ? "#22c55e" : "#f59e0b" }
                        Text {
                            text: appsRoot.p1.connected
                                ? (appsRoot.energy.isSolarExport ? "SOLAR EXPORTING" : "LIVE GRID USAGE")
                                : "HOMEWIZARD P1 METER"
                            color: "#94a3b8"; font.pixelSize: 12; font.letterSpacing: 1; font.weight: Font.DemiBold
                        }
                        Item { Layout.fillWidth: true }
                        Text { text: appsRoot.p1.connected ? (appsRoot.p1.host || "") : "Not linked"; color: "#64748b"; font.pixelSize: 11 }
                    }
                    Text {
                        text: appsRoot.p1.connected ? (appsRoot.energy.powerLabel || "0 W") : "Tap Scan P1 or set IP in Web Console"
                        color: appsRoot.p1.connected ? (appsRoot.energy.isSolarExport ? "#34d399" : "#ffffff") : "#94a3b8"
                        font.pixelSize: appsRoot.p1.connected ? 36 : 15; font.weight: Font.Bold
                    }
                    RowLayout {
                        Layout.fillWidth: true; spacing: 14
                        visible: appsRoot.p1.connected === true
                        Text { text: "In: " + (appsRoot.p1.importKwh || 0) + " kWh"; color: "#cbd5e1"; font.pixelSize: 12 }
                        Text { text: "Out: " + (appsRoot.p1.exportKwh || 0) + " kWh"; color: "#34d399"; font.pixelSize: 12 }
                        Text { text: "Gas: " + (appsRoot.p1.gasM3 || 0) + " m³"; color: "#94a3b8"; font.pixelSize: 12 }
                    }
                }
            }

            // Dynamic NL Electricity Prices (EnergyZero All-in incl. tax & BTW)
            Rectangle {
                Layout.fillWidth: true; Layout.preferredHeight: 230; radius: 22
                color: "#1c202a"; border.color: "#2a2f3d"
                ColumnLayout {
                    anchors.fill: parent; anchors.margins: 16; spacing: 10
                    RowLayout {
                        Layout.fillWidth: true
                        ColumnLayout {
                            spacing: 2
                            Text { text: "NL DYNAMIC POWER (ALL-IN)"; color: "#94a3b8"; font.pixelSize: 11; font.letterSpacing: 1 }
                            Text {
                                text: appsRoot.prices.available ? ("Now: €" + Number(appsRoot.prices.currentPriceEur || 0).toFixed(2) + " / kWh") : "Loading prices..."
                                color: "#ffffff"; font.pixelSize: 22; font.weight: Font.Bold
                            }
                        }
                        Item { Layout.fillWidth: true }
                        Rectangle {
                            visible: appsRoot.prices.available === true
                            radius: 12; color: "#122e22"; border.color: "#22c55e"
                            implicitWidth: cheapTxt.implicitWidth + 18; implicitHeight: 34
                            Text {
                                id: cheapTxt; anchors.centerIn: parent
                                text: "Best: " + (appsRoot.prices.cheapestHour || "") + " (€" + Number(appsRoot.prices.cheapestPriceEur || 0).toFixed(2) + ")"
                                color: "#34d399"; font.pixelSize: 12; font.weight: Font.DemiBold
                            }
                        }
                    }

                    // 24-hour bar chart
                    Row {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 110
                        spacing: 3
                        Repeater {
                            model: appsRoot.prices.slots || []
                            delegate: Item {
                                width: Math.max(8, (energyCol.width - 32 - 23 * 3) / 24)
                                height: 110
                                property real hi: Math.max(0.15, appsRoot.prices.highestPriceEur || 0.40)
                                property real frac: Math.max(0.10, Math.min(1.0, (modelData.price || 0) / hi))
                                Rectangle {
                                    anchors.bottom: parent.bottom
                                    width: parent.width
                                    height: Math.round(parent.height * parent.frac)
                                    radius: 4
                                    color: modelData.isCurrent ? "#ffffff"
                                         : (modelData.price <= (appsRoot.prices.cheapestPriceEur || 0) + 0.02 ? "#22c55e"
                                         : (modelData.price >= (appsRoot.prices.avgPriceEur || 0.25) + 0.04 ? "#f97316" : "#38bdf8"))
                                }
                            }
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        Text { text: "00:00"; color: "#64748b"; font.pixelSize: 11 }
                        Item { Layout.fillWidth: true }
                        Text { text: "12:00 (White = Now, Green = Cheapest)"; color: "#64748b"; font.pixelSize: 11 }
                        Item { Layout.fillWidth: true }
                        Text { text: "23:00"; color: "#64748b"; font.pixelSize: 11 }
                    }
                }
            }
        }
    }

    // =========================================================================
    // TOOL 3: AFVALKALENDER OUDE IJSSELSTREEK (Schoolstraat 13A, 7064GM)
    // =========================================================================
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 12
        visible: appsRoot.activeTool === "afval"

        RowLayout {
            Layout.fillWidth: true
            Button { text: "Back"; onClicked: appsRoot.activeTool = "" }
            ColumnLayout {
                Layout.leftMargin: 8; Layout.fillWidth: true; spacing: 0
                Text { text: "Afvalkalender"; color: "#ffffff"; font.pixelSize: 18; font.weight: Font.Bold }
                Text {
                    text: "Oude IJsselstreek • " + (appsRoot.afval.postcode || "7064GM") + " " + (appsRoot.afval.houseNumber || "13A")
                    color: "#94a3b8"; font.pixelSize: 12
                }
            }
            Button { text: "Sync"; onClicked: bridge.refreshHousehold() }
        }

        ListView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: 8
            boundsBehavior: Flickable.StopAtBounds
            model: appsRoot.afval.upcoming || []
            delegate: Rectangle {
                width: ListView.view.width; height: 58; radius: 16
                color: modelData.daysAway <= 1 ? "#1e2a24" : "#1c202a"
                border.color: modelData.daysAway <= 1 ? modelData.color : "#2a2f3d"
                RowLayout {
                    anchors.fill: parent; anchors.margins: 12; spacing: 12
                    Rectangle {
                        width: 14; height: 14; radius: 7; color: modelData.color || "#22c55e"
                    }
                    ColumnLayout {
                        Layout.fillWidth: true; spacing: 1
                        Text { text: modelData.label; color: "#ffffff"; font.pixelSize: 15; font.weight: Font.Bold }
                        Text { text: modelData.dateLabel; color: "#94a3b8"; font.pixelSize: 12 }
                    }
                    Rectangle {
                        radius: 10; color: "#262d3d"
                        implicitWidth: daTxt.implicitWidth + 16; implicitHeight: 26
                        Text {
                            id: daTxt; anchors.centerIn: parent
                            text: modelData.daysAway === 0 ? "Today!" : (modelData.daysAway === 1 ? "Tomorrow" : ("in " + modelData.daysAway + "d"))
                            color: modelData.daysAway <= 1 ? "#fde68a" : "#cbd5e1"
                            font.pixelSize: 12; font.weight: Font.DemiBold
                        }
                    }
                }
            }
        }
    }
}
