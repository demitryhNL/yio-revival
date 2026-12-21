import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import ".."   // MaterialIcon.qml (apps/ root, synced next to every app)

Item {
    id: notesRoot

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 12

        // Local web editor hint pill
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 44
            radius: 14
            color: "#1b222e"
            border.color: "#2b3548"
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 14
                anchors.rightMargin: 14
                Text {
                    text: "Web sync: http://" + ((bridge.state.sysInfo && bridge.state.sysInfo.ipAddr) || "yio.local") + ":8080/notes"
                    color: "#93c5fd"
                    font.pixelSize: 13
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }
            }
        }

        // Quick-add input row
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            TextField {
                id: noteInput
                Layout.fillWidth: true
                placeholderText: "Add quick note..."
                color: "#ffffff"
                font.pixelSize: 15
                background: Rectangle { radius: 14; color: "#1c202a"; border.color: "#2a2f3d" }
                onAccepted: {
                    if (text.trim().length) {
                        bridge.addNote(text)
                        text = ""
                    }
                }
            }
            Rectangle {
                width: 68; height: 42; radius: 14
                color: "#f59e0b"
                Text { anchors.centerIn: parent; text: "Add"; color: "#111318"; font.pixelSize: 14; font.weight: Font.Bold }
                MouseArea {
                    anchors.fill: parent
                    onClicked: {
                        if (noteInput.text.trim().length) {
                            bridge.addNote(noteInput.text)
                            noteInput.text = ""
                        }
                    }
                }
            }
        }

        // Quick-add couch preset chips
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Repeater {
                model: ["Coffee", "Groceries", "Watchlist"]
                delegate: Rectangle {
                    Layout.fillWidth: true
                    height: 36; radius: 12
                    color: "#1c202a"; border.color: "#2a2f3d"
                    Text { anchors.centerIn: parent; text: "+ " + modelData; color: "#cbd5e1"; font.pixelSize: 12 }
                    MouseArea { anchors.fill: parent; onClicked: bridge.addNote(modelData) }
                }
            }
        }

        // Checklist
        ListView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: 8
            model: bridge.state.notes || []

            delegate: Rectangle {
                width: ListView.view.width
                height: 58
                radius: 18
                color: modelData.done ? "#161820" : "#1c202a"
                border.color: modelData.done ? "#222632" : "#2f3545"

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 14
                    anchors.rightMargin: 12
                    spacing: 12

                    MaterialIcon {
                        name: modelData.done ? "check_box" : "check_box_blank"
                        size: 26
                        color: modelData.done ? "#f59e0b" : "#9aa3b2"
                    }
                    Text {
                        text: modelData.text
                        color: modelData.done ? "#6b7485" : "#ffffff"
                        font.strikeout: modelData.done
                        font.pixelSize: 15
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                    Rectangle {
                        width: 32; height: 32; radius: 10; color: "#262b38"
                        MaterialIcon { anchors.centerIn: parent; name: "close"; size: 18; color: "#9aa3b2" }
                        MouseArea { anchors.fill: parent; onClicked: bridge.deleteNote(modelData.id) }
                    }
                }
                MouseArea {
                    anchors.fill: parent
                    anchors.rightMargin: 48
                    onClicked: bridge.toggleNote(modelData.id)
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            height: 44; radius: 14
            color: "#1c202a"; border.color: "#2a2f3d"
            Text { anchors.centerIn: parent; text: "Clear Completed"; color: "#9aa3b2"; font.pixelSize: 14 }
            MouseArea { anchors.fill: parent; onClicked: bridge.clearDoneNotes() }
        }
    }
}
