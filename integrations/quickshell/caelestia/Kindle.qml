pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import Caelestia.Config
import qs.components
import qs.components.controls
import qs.services as Services
import qs.modules.bar.components as BarComponents

ColumnLayout {
    id: root

    required property PopoutState popouts

    readonly property bool active: BarComponents.KindleStore.active
    readonly property int port: BarComponents.KindleStore.port
    readonly property int pending: BarComponents.KindleStore.pending
    readonly property string renderedAt: BarComponents.KindleStore.renderedAt
    readonly property int dashRotation: BarComponents.KindleStore.rotation
    readonly property string timewActive: BarComponents.KindleStore.timewActive
    readonly property var topTasks: BarComponents.KindleStore.topTasks
    readonly property bool busy: BarComponents.KindleStore.busy
    readonly property string lastError: BarComponents.KindleStore.lastError

    property bool _isSidebarOpen: popouts.sidebarOpen && popouts.isHorizontal && popouts.currentSection === "end"

    width: Math.max(350, _isSidebarOpen ? Tokens.sizes.sidebar.width - Tokens.padding.extraLargeIncreased : 0)
    spacing: Tokens.spacing.small

    Component.onCompleted: BarComponents.KindleStore.refresh()

    StyledText {
        Layout.topMargin: Tokens.padding.medium
        Layout.leftMargin: Tokens.padding.small
        text: qsTr("Kindle 4 TaskDash")
        font.weight: 500
    }

    StyledRect {
        Layout.fillWidth: true
        implicitWidth: cardLayout.implicitWidth + Tokens.padding.medium * 2
        implicitHeight: cardLayout.implicitHeight + Tokens.padding.medium * 2
        radius: Tokens.rounding.medium
        color: Services.Colours.tPalette.m3surfaceContainer
        clip: true

        ColumnLayout {
            id: cardLayout

            width: parent.width - Tokens.padding.medium * 2
            x: Tokens.padding.medium
            y: Tokens.padding.medium
            spacing: Tokens.spacing.small

            RowLayout {
                Layout.fillWidth: true
                spacing: Tokens.spacing.small

                MaterialIcon {
                    text: root.active ? "check_circle" : "pause_circle"
                    fill: root.active ? 1 : 0
                    color: root.active ? Services.Colours.palette.m3primary : Services.Colours.palette.m3outline
                }

                StyledText {
                    Layout.fillWidth: true
                    text: root.active ? qsTr("Running (:%1)").arg(root.port) : qsTr("Stopped")
                    font.weight: 500
                    color: root.active ? Services.Colours.palette.m3onSurface : Services.Colours.palette.m3onSurfaceVariant
                }

                StyledSwitch {
                    checked: root.active
                    enabled: !root.busy
                    onToggled: BarComponents.KindleStore.runAction(checked ? "on" : "off")
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: Tokens.spacing.small

                MaterialIcon {
                    text: "checklist"
                    color: Services.Colours.palette.m3onSurfaceVariant
                }

                StyledText {
                    Layout.fillWidth: true
                    text: qsTr("%1 pending · updated %2").arg(root.pending).arg(root.renderedAt)
                    color: Services.Colours.palette.m3onSurfaceVariant
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: Tokens.spacing.small
                visible: root.timewActive.length > 0

                MaterialIcon {
                    text: "timer"
                    fill: root.timewActive.startsWith("Tracking:") ? 1 : 0
                    color: root.timewActive.startsWith("Tracking:") ? Services.Colours.palette.m3primary : Services.Colours.palette.m3onSurfaceVariant
                }

                StyledText {
                    Layout.fillWidth: true
                    text: root.timewActive
                    elide: Text.ElideRight
                    maximumLineCount: 1
                    color: root.timewActive.startsWith("Tracking:") ? Services.Colours.palette.m3primary : Services.Colours.palette.m3onSurfaceVariant
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: Tokens.spacing.small

                MaterialIcon {
                    text: "screen_rotation"
                    color: Services.Colours.palette.m3onSurfaceVariant
                }

                Repeater {
                    model: [0, 90, 180, 270]

                    delegate: TextButton {
                        id: rotBtn

                        required property int modelData

                        Layout.fillWidth: true
                        enabled: !root.busy
                        text: `${rotBtn.modelData}°`
                        checked: root.dashRotation === rotBtn.modelData
                        type: TextButton.Filled
                        activeColour: Services.Colours.palette.m3primary
                        activeOnColour: Services.Colours.palette.m3onPrimary
                        inactiveColour: Services.Colours.palette.m3secondaryContainer
                        inactiveOnColour: Services.Colours.palette.m3onSecondaryContainer
                        horizontalPadding: Tokens.padding.small
                        verticalPadding: Tokens.padding.extraSmall
                        onClicked: BarComponents.KindleStore.runCommand(["rotate", String(rotBtn.modelData)])
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: Tokens.spacing.small
                visible: root.lastError.length > 0

                MaterialIcon {
                    text: "error"
                    color: Services.Colours.palette.m3error
                }

                StyledText {
                    Layout.fillWidth: true
                    text: root.lastError
                    color: Services.Colours.palette.m3error
                    wrapMode: Text.Wrap
                }
            }
        }
    }

    StyledRect {
        Layout.fillWidth: true
        implicitWidth: tasksLayout.implicitWidth + Tokens.padding.medium * 2
        implicitHeight: tasksLayout.implicitHeight + Tokens.padding.medium * 2
        radius: Tokens.rounding.medium
        color: Services.Colours.tPalette.m3surfaceContainer
        clip: true

        ColumnLayout {
            id: tasksLayout

            width: parent.width - Tokens.padding.medium * 2
            x: Tokens.padding.medium
            y: Tokens.padding.medium
            spacing: Tokens.spacing.small

            RowLayout {
                Layout.fillWidth: true
                spacing: Tokens.spacing.small

                StyledText {
                    Layout.fillWidth: true
                    text: qsTr("Next Tasks")
                    font.weight: 500
                    color: Services.Colours.palette.m3onSurface
                }

                StyledText {
                    text: root.topTasks.length > 0 ? qsTr("top %1").arg(root.topTasks.length) : qsTr("empty")
                    color: Services.Colours.palette.m3onSurfaceVariant
                }
            }

            StyledText {
                Layout.fillWidth: true
                visible: root.topTasks.length === 0
                text: qsTr("All clear — no pending tasks.")
                color: Services.Colours.palette.m3onSurfaceVariant
            }

            Repeater {
                model: root.topTasks

                delegate: RowLayout {
                    id: taskRow

                    required property var modelData

                    readonly property bool isActive: !!taskRow.modelData.active
                    readonly property bool isUrgent: !!taskRow.modelData.overdue || taskRow.modelData.priority === "H"
                    readonly property string metaText: {
                        const parts = [];
                        if (taskRow.isActive)
                            parts.push("ACTIVE");
                        if (taskRow.modelData.priority)
                            parts.push(`P:${taskRow.modelData.priority}`);
                        if (taskRow.modelData.project)
                            parts.push(taskRow.modelData.project);
                        if (taskRow.modelData.due)
                            parts.push(taskRow.modelData.due);
                        return parts.join(" · ");
                    }

                    Layout.fillWidth: true
                    spacing: Tokens.spacing.small

                    StyledText {
                        text: `#${taskRow.modelData.id}`
                        font.weight: 600
                        color: taskRow.isActive
                            ? Services.Colours.palette.m3primary
                            : (taskRow.isUrgent ? Services.Colours.palette.m3error : Services.Colours.palette.m3onSurfaceVariant)
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 1

                        StyledText {
                            Layout.fillWidth: true
                            text: taskRow.modelData.description || "(no description)"
                            elide: Text.ElideRight
                            maximumLineCount: 1
                            font.weight: (taskRow.isActive || taskRow.isUrgent) ? 600 : 400
                            color: taskRow.isActive ? Services.Colours.palette.m3primary : Services.Colours.palette.m3onSurface
                        }

                        StyledText {
                            Layout.fillWidth: true
                            visible: taskRow.metaText.length > 0
                            text: taskRow.metaText
                            elide: Text.ElideRight
                            maximumLineCount: 1
                            color: taskRow.modelData.overdue ? Services.Colours.palette.m3error : Services.Colours.palette.m3onSurfaceVariant
                        }
                    }

                    IconButton {
                        enabled: !root.busy && taskRow.modelData.id > 0
                        icon: taskRow.isActive ? "pause" : "play_arrow"
                        font: Tokens.font.icon.small
                        padding: Tokens.padding.extraSmall
                        inactiveColour: taskRow.isActive ? Services.Colours.palette.m3primary : Services.Colours.palette.m3secondaryContainer
                        inactiveOnColour: taskRow.isActive ? Services.Colours.palette.m3onPrimary : Services.Colours.palette.m3onSecondaryContainer
                        onClicked: BarComponents.KindleStore.runCommand([taskRow.isActive ? "stop-task" : "start-task", String(taskRow.modelData.id)])
                    }

                    IconButton {
                        enabled: !root.busy && taskRow.modelData.id > 0
                        icon: "check"
                        font: Tokens.font.icon.small
                        padding: Tokens.padding.extraSmall
                        inactiveColour: Services.Colours.palette.m3primaryContainer
                        inactiveOnColour: Services.Colours.palette.m3onPrimaryContainer
                        onClicked: BarComponents.KindleStore.runCommand(["done", String(taskRow.modelData.id)])
                    }
                }
            }
        }
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: Tokens.spacing.small

        IconTextButton {
            Layout.fillWidth: true
            enabled: !root.busy
            inactiveColour: Services.Colours.palette.m3primaryContainer
            inactiveOnColour: Services.Colours.palette.m3onPrimaryContainer
            verticalPadding: Tokens.padding.small
            text: qsTr("Open TUI")
            icon: "terminal"
            onClicked: {
                root.popouts.hasCurrent = false;
                BarComponents.KindleStore.runCommand(["tui"]);
            }
        }

        IconTextButton {
            Layout.fillWidth: true
            enabled: !root.busy
            inactiveColour: Services.Colours.palette.m3secondaryContainer
            inactiveOnColour: Services.Colours.palette.m3onSecondaryContainer
            verticalPadding: Tokens.padding.small
            text: qsTr("Quick Add")
            icon: "add_task"
            onClicked: {
                root.popouts.hasCurrent = false;
                BarComponents.KindleStore.runCommand(["quick-add"]);
            }
        }
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: Tokens.spacing.small

        IconTextButton {
            Layout.fillWidth: true
            enabled: !root.busy
            inactiveColour: Services.Colours.palette.m3secondaryContainer
            inactiveOnColour: Services.Colours.palette.m3onSecondaryContainer
            verticalPadding: Tokens.padding.small
            text: qsTr("Refresh")
            icon: "refresh"
            onClicked: BarComponents.KindleStore.runAction("render")
        }

        IconTextButton {
            Layout.fillWidth: true
            enabled: !root.busy
            inactiveColour: Services.Colours.tPalette.m3surfaceContainer
            inactiveOnColour: Services.Colours.palette.m3onSurface
            verticalPadding: Tokens.padding.small
            text: qsTr("Preview")
            icon: "image"
            onClicked: {
                root.popouts.hasCurrent = false;
                BarComponents.KindleStore.runAction("preview");
            }
        }
    }
}
