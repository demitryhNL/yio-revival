import QtQuick 2.15
import QtQuick.Layouts 1.15
import ".."   // MaterialIcon.qml (apps/ root, synced next to every app)

Item {
    id: diceRoot
    property string mode: "D6"
    property string result: "6"
    property string subtext: "Tap Roll to toss"
    property var history: []

    readonly property var dinnerPicks: ["🍕 Pizza", "🍣 Sushi", "🍔 Burgers", "🌮 Tacos", "🍜 Ramen", "🍝 Pasta", "🥗 Thai"]
    readonly property var moviePicks:  ["🚀 Sci-Fi", "😂 Comedy", "🔪 Thriller", "🎬 Action", "🌍 Documentary", "👻 Horror"]

    function roll() {
        bridge.haptic("bump")
        var out = ""
        if (mode === "D6") out = String(1 + Math.floor(Math.random() * 6))
        else if (mode === "D10") out = String(1 + Math.floor(Math.random() * 10))
        else if (mode === "D20") out = String(1 + Math.floor(Math.random() * 20))
        else if (mode === "COIN") out = Math.random() < 0.5 ? "HEADS" : "TAILS"
        else if (mode === "FOOD") out = dinnerPicks[Math.floor(Math.random() * dinnerPicks.length)]
        else if (mode === "MOVIE") out = moviePicks[Math.floor(Math.random() * moviePicks.length)]

        result = out
        subtext = mode + " rolled"
        var h = history.slice(0, 5)
        h.unshift(mode + ": " + out)
        history = h
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 14

        GridLayout {
            Layout.fillWidth: true
            columns: 3
            columnSpacing: 8
            rowSpacing: 8
            Repeater {
                model: [
                    { id: "D6",    lbl: "D6",    ico: "casino" },
                    { id: "D10",   lbl: "D10",   ico: "casino" },
                    { id: "D20",   lbl: "D20",   ico: "casino" },
                    { id: "COIN",  lbl: "Coin",  ico: "coin" },
                    { id: "FOOD",  lbl: "Food",  ico: "restaurant" },
                    { id: "MOVIE", lbl: "Movie", ico: "movie" }
                ]
                delegate: Rectangle {
                    Layout.fillWidth: true; height: 46; radius: 14
                    color: diceRoot.mode === modelData.id ? "#3b2754" : "#1c202a"
                    border.color: diceRoot.mode === modelData.id ? "#c084fc" : "#2a2f3d"
                    Row {
                        anchors.centerIn: parent; spacing: 8
                        MaterialIcon { anchors.verticalCenter: parent.verticalCenter; name: modelData.ico; size: 20; color: "#ffffff" }
                        Text { anchors.verticalCenter: parent.verticalCenter; text: modelData.lbl; color: "#fff"; font.pixelSize: 14; font.weight: Font.Medium }
                    }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: {
                            bridge.haptic("click")
                            diceRoot.mode = modelData.id
                            diceRoot.roll()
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
            border.color: "#c084fc"

            ColumnLayout {
                anchors.centerIn: parent
                spacing: 8
                Text {
                    text: diceRoot.result
                    color: "#ffffff"
                    font.pixelSize: diceRoot.result.length > 4 ? 38 : 78
                    font.weight: Font.Bold
                    Layout.alignment: Qt.AlignHCenter
                }
                Text {
                    text: diceRoot.subtext
                    color: "#a78bfa"
                    font.pixelSize: 15
                    Layout.alignment: Qt.AlignHCenter
                }
            }
            MouseArea { anchors.fill: parent; onClicked: diceRoot.roll() }
        }

        Rectangle {
            Layout.fillWidth: true; height: 58; radius: 20; color: "#a855f7"
            Row {
                anchors.centerIn: parent; spacing: 8
                MaterialIcon { anchors.verticalCenter: parent.verticalCenter; name: "casino"; size: 26; color: "#ffffff" }
                Text { anchors.verticalCenter: parent.verticalCenter; text: "Roll / Pick Again"; color: "#ffffff"; font.pixelSize: 18; font.weight: Font.Bold }
            }
            MouseArea { anchors.fill: parent; onClicked: diceRoot.roll() }
        }

        Text {
            text: diceRoot.history.length ? ("Recent: " + diceRoot.history.join("  •  ")) : ""
            color: "#7f899c"
            font.pixelSize: 13
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }

        Item { Layout.fillHeight: true }
    }
}
