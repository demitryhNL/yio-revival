import QtQuick 2.15
import QtQuick.Layouts 1.15
import ".."   // MaterialIcon.qml (apps/ root, synced next to every app)

Item {
    id: scoreRoot
    property var players: [
        { name: "Player 1", score: 0, color: "#38bdf8" },
        { name: "Player 2", score: 0, color: "#f59e0b" }
    ]
    readonly property var palette: ["#38bdf8", "#f59e0b", "#34d399", "#f472b6", "#a78bfa", "#fb7185"]

    function bump(idx, delta) {
        bridge.haptic("click")
        var copy = players.slice()
        copy[idx] = { name: copy[idx].name, score: copy[idx].score + delta, color: copy[idx].color }
        players = copy
    }

    function addPlayer() {
        if (players.length >= 6) return
        bridge.haptic("click")
        var n = players.length + 1
        var copy = players.slice()
        copy.push({ name: "Player " + n, score: 0, color: palette[(n - 1) % palette.length] })
        players = copy
    }

    function removePlayer() {
        if (players.length <= 2) return
        bridge.haptic("click")
        players = players.slice(0, -1)
    }

    function resetAll() {
        bridge.haptic("bump")
        var copy = []
        for (var i = 0; i < players.length; i++) {
            copy.push({ name: players[i].name, score: 0, color: players[i].color })
        }
        players = copy
    }

    function topScore() {
        var m = -999999
        for (var i = 0; i < players.length; i++) if (players[i].score > m) m = players[i].score
        return m
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 12

        RowLayout {
            Layout.fillWidth: true; spacing: 8
            Rectangle {
                Layout.fillWidth: true; height: 42; radius: 14; color: "#1c202a"; border.color: "#2a2f3d"
                Text { anchors.centerIn: parent; text: "+ Player"; color: "#34d399"; font.pixelSize: 14; font.weight: Font.DemiBold }
                MouseArea { anchors.fill: parent; onClicked: scoreRoot.addPlayer() }
            }
            Rectangle {
                Layout.fillWidth: true; height: 42; radius: 14; color: "#1c202a"; border.color: "#2a2f3d"
                Text { anchors.centerIn: parent; text: "− Player"; color: "#9aa3b2"; font.pixelSize: 14 }
                MouseArea { anchors.fill: parent; onClicked: scoreRoot.removePlayer() }
            }
            Rectangle {
                Layout.fillWidth: true; height: 42; radius: 14; color: "#1c202a"; border.color: "#2a2f3d"
                Text { anchors.centerIn: parent; text: "Reset"; color: "#f87171"; font.pixelSize: 14 }
                MouseArea { anchors.fill: parent; onClicked: scoreRoot.resetAll() }
            }
        }

        ListView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: 10
            model: scoreRoot.players

            delegate: Rectangle {
                id: playerCard
                property int playerIndex: index
                width: ListView.view.width
                height: 88; radius: 22
                color: "#1c202a"
                border.color: modelData.color

                RowLayout {
                    anchors.fill: parent; anchors.margins: 14; spacing: 10
                    ColumnLayout {
                        spacing: 2
                        Row {
                            spacing: 6
                            MaterialIcon { visible: modelData.score === scoreRoot.topScore() && modelData.score > 0; anchors.verticalCenter: parent.verticalCenter; name: "emoji_events"; size: 20; color: "#facc15" }
                            Text {
                                anchors.verticalCenter: parent.verticalCenter
                                text: modelData.name
                                color: "#eef1f6"; font.pixelSize: 16; font.weight: Font.DemiBold
                            }
                        }
                        Text { text: String(modelData.score); color: modelData.color; font.pixelSize: 28; font.weight: Font.Bold }
                    }
                    Item { Layout.fillWidth: true }
                    Repeater {
                        model: [{ lbl: "−1", d: -1 }, { lbl: "+1", d: 1 }, { lbl: "+5", d: 5 }]
                        delegate: Rectangle {
                            width: 56; height: 52; radius: 14; color: "#272c3a"
                            Text { anchors.centerIn: parent; text: modelData.lbl; color: "#fff"; font.pixelSize: 16; font.weight: Font.Bold }
                            MouseArea { anchors.fill: parent; onClicked: scoreRoot.bump(playerCard.playerIndex, modelData.d) }
                        }
                    }
                }
            }
        }
    }
}
