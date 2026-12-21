import QtQuick 2.15
import QtQuick.Layouts 1.15

Item {
    id: calcRoot
    property string expr: ""
    property string display: "0"
    property string history: ""

    function tap(k) {
        bridge.haptic("click")
        if (k === "C") {
            expr = ""; display = "0"; history = ""
        } else if (k === "⌫") {
            expr = expr.slice(0, -1)
            display = expr.length ? expr : "0"
        } else if (k === "±") {
            if (display !== "0") {
                display = display.charAt(0) === "-" ? display.slice(1) : "-" + display
                expr = display
            }
        } else if (k === "%") {
            var n = parseFloat(display)
            if (!isNaN(n)) {
                display = String(Math.round((n / 100) * 1e8) / 1e8)
                expr = display
            }
        } else if (k === "=") {
            try {
                var clean = expr.replace(/×/g, "*").replace(/÷/g, "/").replace(/[^0-9+\-*/().]/g, "")
                if (clean.length) {
                    var res = eval(clean)
                    history = expr + " ="
                    display = String(Math.round(res * 1e8) / 1e8)
                    expr = display
                }
            } catch (e) {
                display = "Error"; expr = ""
            }
        } else {
            if (display === "Error") expr = ""
            expr += k
            display = expr
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 12

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 132
            radius: 24
            color: "#181b23"
            border.color: "#2a2f3d"

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 16
                spacing: 4
                Text {
                    text: calcRoot.history
                    color: "#7f899c"
                    font.pixelSize: 16
                    horizontalAlignment: Text.AlignRight
                    Layout.fillWidth: true
                    elide: Text.ElideLeft
                }
                Text {
                    text: calcRoot.display
                    color: "#ffffff"
                    font.pixelSize: 42
                    font.weight: Font.Bold
                    horizontalAlignment: Text.AlignRight
                    Layout.fillWidth: true
                    elide: Text.ElideLeft
                }
            }
        }

        GridLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            columns: 4
            columnSpacing: 10
            rowSpacing: 10

            Repeater {
                model: [
                    "C", "⌫", "%", "÷",
                    "7", "8", "9", "×",
                    "4", "5", "6", "-",
                    "1", "2", "3", "+",
                    "±", "0", ".", "="
                ]
                delegate: Rectangle {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    radius: 20
                    property bool isOp: ["÷", "×", "-", "+"].indexOf(modelData) >= 0
                    property bool isEq: modelData === "="
                    property bool isFn: ["C", "⌫", "%", "±"].indexOf(modelData) >= 0
                    color: isEq ? "#6366f1"
                         : isOp ? "#272d42"
                         : isFn ? "#232631"
                         : (ma.pressed ? "#2f3545" : "#1c202a")
                    border.color: isEq ? "#818cf8" : "#2a2f3d"

                    Text {
                        anchors.centerIn: parent
                        text: modelData
                        color: isOp ? "#a5b4fc" : "#ffffff"
                        font.pixelSize: 24
                        font.weight: Font.DemiBold
                    }
                    MouseArea {
                        id: ma
                        anchors.fill: parent
                        onClicked: calcRoot.tap(modelData)
                    }
                }
            }
        }
    }
}
