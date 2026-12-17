// Mond — SDDM login theme, hyprlock style. Colours come from theme.conf (written by matugen).
import QtQuick
import QtQuick.Effects

Rectangle {
    id: root
    width: 1920; height: 1200
    color: "#0f1417"

    // ---------- context (falls back to demo values when previewed outside SDDM) ----------
    readonly property bool live: typeof sddm !== "undefined"
    function cfg(k, d) { return (typeof config !== "undefined" && config[k]) ? config[k] : d }
    readonly property color cPrimary:  cfg("primary",  "#8ccff0")
    readonly property color cSurface:  cfg("surface",  "#0f1417")
    readonly property color cOn:       cfg("on_surface", "#dfe3e7")
    readonly property color cOutline:  cfg("outline",  "#40484c")
    readonly property color cError:    cfg("error",    "#ffb4ab")
    readonly property string bgPath:   cfg("background", "bg.png")

    readonly property real s: height / 800          // scale: designed at 1280x800 logical
    property int userIndex: live ? Math.max(userModel.lastIndex, 0) : 0
    property int sessionIndex: live ? Math.max(sessionModel.lastIndex, 0) : 0
    property string userName: "user"
    property string realName: "User"
    property string userIcon: ""
    property string sessionName: "Hyprland"
    property bool busy: false

    // pick up user + session names from SDDM's models
    Repeater {
        model: root.live ? userModel : 0
        delegate: Item { Component.onCompleted: if (index === root.userIndex) {
            root.userName = model.name; root.realName = model.realName || model.name; root.userIcon = (model.icon && model.icon.indexOf("/usr/share/sddm/faces") < 0) ? model.icon : "" } }
    }
    Repeater {
        id: sessions
        model: root.live ? sessionModel : 0
        delegate: Item { property string sname: model.name
            Component.onCompleted: if (index === root.sessionIndex) root.sessionName = model.name }
    }
    function cycleSession() {
        if (!live || sessions.count < 2) return
        sessionIndex = (sessionIndex + 1) % sessions.count
        sessionName = sessions.itemAt(sessionIndex).sname
    }
    function doLogin() {
        if (pw.text.length === 0 || busy) return
        busy = true; err.text = ""
        if (live) sddm.login(userName, pw.text, sessionIndex)
        else busyTimer.start()
    }
    Timer { id: busyTimer; interval: 900; onTriggered: { root.busy = false; root.fail() } }
    function fail() { pw.text = ""; err.text = "Wrong password, try again"; shake.restart(); pw.forceActiveFocus() }
    Connections {
        target: root.live ? sddm : null
        ignoreUnknownSignals: true
        function onLoginFailed() { root.busy = false; root.fail() }
    }

    // ---------- background ----------
    Image {
        anchors.fill: parent
        source: root.bgPath
        fillMode: Image.PreserveAspectCrop
        asynchronous: false
    }
    Rectangle {   // soft vignette, darker at the bottom
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: Qt.rgba(0, 0, 0, 0.10) }
            GradientStop { position: 0.6; color: Qt.rgba(0, 0, 0, 0.18) }
            GradientStop { position: 1.0; color: Qt.rgba(0, 0, 0, 0.45) }
        }
    }

    // ---------- clock block (same layout as hyprlock) ----------
    property date now: new Date()
    Timer { interval: 1000; running: true; repeat: true; onTriggered: root.now = new Date() }
    function spaced(t) { return t.toUpperCase().split("").join(" ") }
    function greeting() {
        var h = now.getHours()
        return h < 5 ? "Good Night" : h < 12 ? "Good Morning" : h < 17 ? "Good Afternoon" : h < 21 ? "Good Evening" : "Good Night"
    }

    Column {
        id: clock
        anchors.horizontalCenter: parent.horizontalCenter
        y: parent.height * 0.17
        spacing: 6 * s
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.spaced(Qt.formatDate(root.now, "dddd"))
            font.family: "Anurati"; font.pixelSize: 64 * s
            color: Qt.rgba(1, 1, 1, 0.95)
            layer.enabled: true
            layer.effect: MultiEffect { shadowEnabled: true; shadowBlur: 0.6; shadowOpacity: 0.45; shadowVerticalOffset: 2 }
        }
        Item { width: 1; height: 4 * s }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: Qt.formatDate(root.now, "dd MMMM, yyyy").toUpperCase()
            font.family: "Quicksand"; font.weight: Font.Medium; font.pixelSize: 21 * s; font.letterSpacing: 2 * s
            color: Qt.rgba(1, 1, 1, 0.92)
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: "-  " + Qt.formatTime(root.now, "HH:mm") + "  -"
            font.family: "Quicksand"; font.weight: Font.Medium; font.pixelSize: 21 * s
            color: Qt.rgba(1, 1, 1, 0.92)
        }
    }

    // ---------- login block ----------
    Column {
        id: login
        anchors.horizontalCenter: parent.horizontalCenter
        y: parent.height * 0.50
        spacing: 14 * s

        // avatar: user picture, or initial in a theme-coloured circle
        Item {
            anchors.horizontalCenter: parent.horizontalCenter
            width: 84 * s; height: width
            Rectangle {
                anchors.fill: parent; radius: width / 2
                color: Qt.rgba(root.cSurface.r, root.cSurface.g, root.cSurface.b, 0.45)
                border.color: root.cPrimary; border.width: 2
            }
            Text {
                anchors.centerIn: parent
                visible: avatar.status !== Image.Ready
                text: root.realName.charAt(0).toUpperCase()
                font.family: "Quicksand"; font.weight: Font.Bold; font.pixelSize: 36 * s
                color: root.cPrimary
            }
            Image {
                id: avatar
                anchors.fill: parent; anchors.margins: 4
                source: root.userIcon
                fillMode: Image.PreserveAspectCrop
                visible: false
            }
            MultiEffect {
                anchors.fill: avatar; source: avatar
                visible: avatar.status === Image.Ready
                maskEnabled: true; maskSource: mask
            }
            Item { id: mask; anchors.fill: avatar; layer.enabled: true; visible: false
                Rectangle { anchors.fill: parent; radius: width / 2 } }
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.greeting() + ", " + root.realName.split(" ")[0]
            font.family: "Quicksand"; font.weight: Font.Medium; font.pixelSize: 15 * s
            color: Qt.rgba(1, 1, 1, 0.75)
        }
        Item { width: 1; height: 2 * s }

        // password pill
        Rectangle {
            id: field
            anchors.horizontalCenter: parent.horizontalCenter
            width: 300 * s; height: 50 * s; radius: height / 2
            color: Qt.rgba(root.cSurface.r, root.cSurface.g, root.cSurface.b, 0.45)
            border.width: 2
            border.color: err.text !== "" ? root.cError : pw.activeFocus ? root.cPrimary : Qt.rgba(root.cOutline.r, root.cOutline.g, root.cOutline.b, 0.9)
            Behavior on border.color { ColorAnimation { duration: 200 } }
            transform: Translate { id: shakeX }
            SequentialAnimation {
                id: shake
                NumberAnimation { target: shakeX; property: "x"; to: -10; duration: 50 }
                NumberAnimation { target: shakeX; property: "x"; to: 10; duration: 70 }
                NumberAnimation { target: shakeX; property: "x"; to: -6; duration: 70 }
                NumberAnimation { target: shakeX; property: "x"; to: 0; duration: 60 }
            }

            TextInput {
                id: pw
                anchors.fill: parent
                anchors.leftMargin: 26 * s; anchors.rightMargin: 52 * s
                verticalAlignment: TextInput.AlignVCenter
                horizontalAlignment: TextInput.AlignHCenter
                echoMode: TextInput.Password
                passwordCharacter: "●"
                font.family: "Quicksand"; font.pixelSize: 15 * s; font.letterSpacing: 3 * s
                color: root.cOn
                selectionColor: root.cPrimary
                focus: true
                clip: true
                enabled: !root.busy
                onAccepted: root.doLogin()
                // 4-digit PIN: log in as soon as the 4th digit is typed, no Enter needed
                onTextChanged: { if (text.length) err.text = ""; if (/^[0-9]{4}$/.test(text)) Qt.callLater(root.doLogin) }
            }
            Text {
                anchors.centerIn: parent
                visible: pw.text.length === 0
                text: root.busy ? "Signing in…" : "Password"
                font.family: "Quicksand"; font.italic: true; font.pixelSize: 15 * s
                color: Qt.rgba(1, 1, 1, 0.45)
            }
            // arrow button
            Rectangle {
                anchors.right: parent.right; anchors.rightMargin: 6 * s
                anchors.verticalCenter: parent.verticalCenter
                width: 38 * s; height: width; radius: width / 2
                color: go.containsMouse ? Qt.lighter(root.cPrimary, 1.1) : root.cPrimary
                opacity: pw.text.length ? 1 : 0.35
                Behavior on opacity { NumberAnimation { duration: 150 } }
                Text {
                    anchors.centerIn: parent
                    text: "→"
                    font.pixelSize: 20 * s; font.bold: true
                    color: root.cSurface
                }
                MouseArea { id: go; anchors.fill: parent; hoverEnabled: true; onClicked: root.doLogin() }
            }
        }
        Text {
            id: err
            anchors.horizontalCenter: parent.horizontalCenter
            text: ""
            font.family: "Quicksand"; font.pixelSize: 13 * s
            color: root.cError
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            visible: root.live && typeof keyboard !== "undefined" && keyboard.capsLock
            text: "Caps Lock is on"
            font.family: "Quicksand"; font.pixelSize: 12 * s
            color: Qt.rgba(1, 1, 1, 0.6)
        }
    }

    // ---------- bottom bar: session (left), power (right) ----------
    component Glass: Rectangle {
        property alias label: lbl.text
        property string icon: ""
        signal clicked()
        height: 38 * root.s
        width: icon !== "" ? height : lbl.implicitWidth + 32 * root.s
        radius: height / 2
        color: ma.containsMouse ? Qt.rgba(1, 1, 1, 0.14) : Qt.rgba(root.cSurface.r, root.cSurface.g, root.cSurface.b, 0.35)
        border.color: Qt.rgba(1, 1, 1, ma.containsMouse ? 0.30 : 0.12); border.width: 1
        Behavior on color { ColorAnimation { duration: 150 } }
        Text { id: lbl; anchors.centerIn: parent; visible: text !== ""
               font.family: "Quicksand"; font.weight: Font.Medium; font.pixelSize: 13 * root.s; color: Qt.rgba(1, 1, 1, 0.8) }
        Image { anchors.centerIn: parent; visible: parent.icon !== ""; source: parent.icon
                width: 18 * root.s; height: width; sourceSize.width: 64; sourceSize.height: 64; opacity: 0.85 }
        MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: parent.clicked() }
    }

    Glass {
        anchors.left: parent.left; anchors.bottom: parent.bottom
        anchors.margins: 28 * s
        label: "◉  " + root.sessionName
        onClicked: root.cycleSession()
    }
    Row {
        anchors.right: parent.right; anchors.bottom: parent.bottom
        anchors.margins: 28 * s
        spacing: 10 * s
        Glass { icon: "file:///usr/share/icons/breeze-dark/actions/22/system-suspend.svg";
                onClicked: if (root.live) sddm.suspend() }
        Glass { icon: "file:///usr/share/icons/breeze-dark/actions/22/system-reboot.svg";
                onClicked: if (root.live) sddm.reboot() }
        Glass { icon: "file:///usr/share/icons/breeze-dark/actions/22/system-shutdown.svg";
                onClicked: if (root.live) sddm.powerOff() }
    }

    Component.onCompleted: pw.forceActiveFocus()
}
