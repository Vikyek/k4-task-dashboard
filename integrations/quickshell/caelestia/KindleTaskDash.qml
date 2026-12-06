pragma ComponentBehavior: Bound

import QtQuick
import Caelestia.Config
import qs.components
import qs.services
import qs.modules.bar.components as BarComponents

Item {
    id: root

    required property var popouts

    readonly property bool isHorizontal: Config.bar.position === "top" || Config.bar.position === "bottom"
    readonly property bool active: BarComponents.KindleStore.active

    implicitWidth: isHorizontal ? (icon.implicitWidth + Tokens.padding.small * 2) : Tokens.sizes.bar.innerWidth
    implicitHeight: isHorizontal ? Tokens.sizes.bar.innerWidth : (icon.implicitHeight + Tokens.padding.small * 2)

    StateLayer {
        anchors.fill: undefined
        anchors.centerIn: parent
        implicitWidth: icon.implicitHeight + Tokens.padding.small
        implicitHeight: icon.implicitHeight + Tokens.padding.small
        radius: Tokens.rounding.full
        onClicked: BarComponents.KindleStore.runAction("toggle")
    }

    MaterialIcon {
        id: icon

        anchors.centerIn: parent
        animate: true
        text: "menu_book"
        color: root.active ? Colours.palette.m3primary : Colours.palette.m3outline
        fill: root.active ? 1 : 0
        fontStyle: Tokens.font.icon.medium
    }
}
