pragma Singleton

import QtQuick
import Quickshell
import Quickshell.Io

Singleton {
    id: root

    property bool active: false
    property string state: "stopped"
    property int port: 8765
    property int pending: 0
    property string renderedAt: "never"
    property int rotation: 0
    property string timewActive: ""
    property var topTasks: []
    property bool busy: false
    property string lastError: ""

    readonly property string ctlPath: "/home/v/.local/bin/k4-task-dashboard-ctl"

    function refresh(): void {
        if (!statusProc.running)
            statusProc.exec([root.ctlPath, "status", "--json"]);
    }

    function runAction(action: string): void {
        root.runCommand([action]);
    }

    function runCommand(args: list<string>): void {
        if (actionProc.running || args.length === 0)
            return;
        root.busy = true;
        root.lastError = "";
        actionProc.exec([root.ctlPath, ...args]);
    }

    Process {
        id: statusProc

        stdout: StdioCollector {
            id: statusOut
        }

        stderr: StdioCollector {
            id: statusErr
        }

        onExited: code => { // qmllint disable signal-handler-parameters
            if (code !== 0) {
                root.lastError = statusErr.text.trim() || `status failed (${code})`;
                return;
            }
            const raw = statusOut.text.trim();
            if (!raw)
                return;
            try {
                const obj = JSON.parse(raw);
                root.active = !!obj.active;
                root.state = obj.state || (root.active ? "running" : "stopped");
                root.port = obj.port ?? 8765;
                root.pending = obj.pending ?? 0;
                root.renderedAt = obj.renderedAt || "never";
                root.rotation = obj.rotation ?? 0;
                root.timewActive = obj.timew_active || "";
                root.topTasks = Array.isArray(obj.top_tasks) ? obj.top_tasks : [];
                root.lastError = "";
            } catch (e) {
                root.lastError = `parse error: ${e}`;
            }
        }
    }

    Process {
        id: actionProc

        stderr: StdioCollector {
            id: actionErr
        }

        onExited: code => { // qmllint disable signal-handler-parameters
            root.busy = false;
            if (code !== 0)
                root.lastError = actionErr.text.trim() || `action failed (${code})`;
            root.refresh();
        }
    }

    Timer {
        interval: 10000
        running: true
        repeat: true
        triggeredOnStart: true
        onTriggered: root.refresh()
    }
}
