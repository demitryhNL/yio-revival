import QtQuick 2.15
import QtQuick.Layouts 1.15

Item {
    id: convRoot
    property int catIdx: 0
    property bool swapped: false
    property string inputStr: "20"

    readonly property var cats: [
        { name: "Temp",   a: "°C",  b: "°F",   fwd: function(x){ return x * 9/5 + 32 }, rev: function(x){ return (x - 32) * 5/9 } },
        { name: "Dist",   a: "km",  b: "mi",   fwd: function(x){ return x * 0.621371 }, rev: function(x){ return x / 0.621371 } },
        { name: "Weight", a: "g",   b: "oz",   fwd: function(x){ return x * 0.035274 }, rev: function(x){ return x / 0.035274 } },
        { name: "Volume", a: "ml",  b: "cups", fwd: function(x){ return x / 236.588 },  rev: function(x){ return x * 236.588 } },
        { name: "Money",  a: "EUR", b: "USD",  fwd: function(x){ return x * 1.08 },     rev: function(x){ return x / 1.08 } }
    ]

    function convertedValue() {
        var n = parseFloat(inputStr)
        if (isNaN(n)) return "0"
        var c = cats[catIdx]
        var res = swapped ? c.rev(n) : c.fwd(n)
        return String(Math.round(res * 100) / 100)
    }

    function pressKey(k) {
        bridge.haptic("click")
        if (k === "C") inputStr = "0"
        else if (k === "⌫") inputStr = inputStr.length > 1 ? inputStr.slice(0, -1) : "0"
        else if (k === "⇄") swapped = !swapped
        else if (k === "." && inputStr.indexOf(".") >= 0) return
        else inputStr = (inputStr === "0" && k !== ".") ? k : (inputStr + k)
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 12

        RowLayout {
            Layout.fillWidth: true; spacing: 6
            Repeater {
                model: convRoot.cats
                delegate: Rectangle {
                    Layout.fillWidth: true; height: 38; radius: 12
                    color: convRoot.catIdx === index ? "#134e4a" : "#1c202a"
                    border.color: convRoot.catIdx === index ? "#14b8a6" : "#2a2f3d"
                    Text { anchors.centerIn: parent; text: modelData.name; color: "#fff"; font.pixelSize: 12; font.weight: Font.Medium }
                    MouseArea { anchors.fill: parent; onClicked: { bridge.haptic("click"); convRoot.catIdx = index } }
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 140
            radius: 24
            color: "#1c202a"; border.color: "#14b8a6"
            ColumnLayout {
                anchors.fill: parent; anchors.margins: 16; spacing: 8
                RowLayout {
                    Layout.fillWidth: true
                    Text { text: convRoot.inputStr; color: "#ffffff"; font.pixelSize: 34; font.weight: Font.Bold }
                    Item { Layout.fillWidth: true }
                    Text { text: convRoot.swapped ? convRoot.cats[convRoot.catIdx].b : convRoot.cats[convRoot.catIdx].a; color: "#9aa3b2"; font.pixelSize: 20 }
                }
                Rectangle { Layout.fillWidth: true; height: 1; color: "#2b3242" }
                RowLayout {
                    Layout.fillWidth: true
                    Text { text: convRoot.convertedValue(); color: "#2dd4bf"; font.pixelSize: 34; font.weight: Font.Bold }
                    Item { Layout.fillWidth: true }
                    Text { text: convRoot.swapped ? convRoot.cats[convRoot.catIdx].a : convRoot.cats[convRoot.catIdx].b; color: "#5eead4"; font.pixelSize: 20 }
                }
            }
        }

        GridLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            columns: 3
            columnSpacing: 10
            rowSpacing: 10
            Repeater {
                model: ["7", "8", "9", "4", "5", "6", "1", "2", "3", ".", "0", "⌫", "C", "⇄", "±"]
                delegate: Rectangle {
                    Layout.fillWidth: true; Layout.fillHeight: true; radius: 18
                    color: modelData === "⇄" ? "#0f766e" : "#1c202a"
                    border.color: "#2a2f3d"
                    Text { anchors.centerIn: parent; text: modelData; color: "#fff"; font.pixelSize: 22; font.weight: Font.DemiBold }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: {
                            if (modelData === "±") {
                                bridge.haptic("click")
                                convRoot.inputStr = convRoot.inputStr.charAt(0) === "-" ? convRoot.inputStr.slice(1) : "-" + convRoot.inputStr
                            } else {
                                convRoot.pressKey(modelData)
                            }
                        }
                    }
                }
            }
        }
    }
}
