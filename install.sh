#!/usr/bin/env bash
set -euo pipefail

# Installer for k4-task-dashboard
# Author: Vikyek

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="${HOME}/.local/bin"
SYSTEMD_USER_DIR="${HOME}/.config/systemd/user"
TASK_HOOKS_DIR="${HOME}/.task/hooks"
CAELESTIA_DIR="${HOME}/.config/quickshell/caelestia"

CTL_SOURCE="${SCRIPT_DIR}/bin/k4-task-dashboard-ctl"
CTL_TARGET="${BIN_DIR}/k4-task-dashboard-ctl"
SERVICE_SOURCE="${SCRIPT_DIR}/systemd/k4-task-dashboard.service"
SERVICE_TARGET="${SYSTEMD_USER_DIR}/k4-task-dashboard.service"
HOOK_SOURCE="${SCRIPT_DIR}/hooks/on-exit-k4-dashboard.py"
HOOK_TARGET="${TASK_HOOKS_DIR}/on-exit-k4-dashboard.py"

usage() {
    cat <<EOF
k4-task-dashboard installer

Usage: $(basename "$0") [options]

Options:
  --all            Install CLI binary, systemd service, task hook, and Caelestia files (default)
  --client         Install CLI binary, task hook, and Caelestia files (for client/desktop syncing with remote server)
  --server         Install systemd service and CLI binary (for dashboard host server like MG314)
  --bin-only       Only install CLI controller to ~/.local/bin
  --service-only   Only install systemd user service to ~/.config/systemd/user
  --hook-only      Only install Taskwarrior on-exit hook to ~/.task/hooks
  --caelestia      Install or link QML integration files to Caelestia
  --uninstall      Remove installed symlinks and disable systemd service
  -h, --help       Show this help message
EOF
}

check_dependencies() {
    local missing=()
    command -v python3 >/dev/null 2>&1 || missing+=("python3")
    command -v task >/dev/null 2>&1 || missing+=("task (Taskwarrior)")
    python3 -c "import PIL" >/dev/null 2>&1 || missing+=("python-pillow (Pillow)")

    if [[ ${#missing[@]} -gt 0 ]]; then
        echo "⚠️  Missing recommended host dependencies:" >&2
        for dep in "${missing[@]}"; do
            echo "   - $dep" >&2
        done
        echo "   Install them using paru: paru -S task python-pillow" >&2
    fi
}

install_bin() {
    mkdir -p "${BIN_DIR}"
    chmod +x "${CTL_SOURCE}"
    ln -sf "${CTL_SOURCE}" "${CTL_TARGET}"
    echo "✓ Linked CLI controller: ${CTL_TARGET} -> ${CTL_SOURCE}"
}

install_service() {
    mkdir -p "${SYSTEMD_USER_DIR}"
    ln -sf "${SERVICE_SOURCE}" "${SERVICE_TARGET}"
    systemctl --user daemon-reload || true
    echo "✓ Linked systemd unit: ${SERVICE_TARGET} -> ${SERVICE_SOURCE}"
}

install_hook() {
    mkdir -p "${TASK_HOOKS_DIR}"
    chmod +x "${HOOK_SOURCE}"
    ln -sf "${HOOK_SOURCE}" "${HOOK_TARGET}"
    echo "✓ Linked Taskwarrior hook: ${HOOK_TARGET} -> ${HOOK_SOURCE}"
}

install_caelestia() {
    if [[ -d "${CAELESTIA_DIR}" ]]; then
        local bar_comps="${CAELESTIA_DIR}/modules/bar/components"
        local bar_popouts="${CAELESTIA_DIR}/modules/bar/popouts"
        mkdir -p "${bar_comps}" "${bar_popouts}"

        cp -p "${SCRIPT_DIR}/integrations/quickshell/caelestia/KindleStore.qml" "${bar_comps}/"
        cp -p "${SCRIPT_DIR}/integrations/quickshell/caelestia/KindleTaskDash.qml" "${bar_comps}/"
        cp -p "${SCRIPT_DIR}/integrations/quickshell/caelestia/Kindle.qml" "${bar_popouts}/"
        echo "✓ Synchronized Caelestia QML integration files in ${CAELESTIA_DIR}"
    else
        echo "ℹ️  Caelestia directory not found (${CAELESTIA_DIR}); skipping Caelestia QML install."
    fi
}

uninstall_all() {
    echo "Removing k4-task-dashboard links..."
    systemctl --user stop k4-task-dashboard.service 2>/dev/null || true
    systemctl --user disable k4-task-dashboard.service 2>/dev/null || true
    rm -f "${CTL_TARGET}"
    rm -f "${SERVICE_TARGET}"
    rm -f "${HOOK_TARGET}"
    systemctl --user daemon-reload || true
    echo "✓ Uninstalled successfully."
}

MODE="all"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --all) MODE="all"; shift ;;
        --client) MODE="client"; shift ;;
        --server) MODE="server"; shift ;;
        --bin-only) MODE="bin"; shift ;;
        --service-only) MODE="service"; shift ;;
        --hook-only) MODE="hook"; shift ;;
        --caelestia) MODE="caelestia"; shift ;;
        --uninstall) MODE="uninstall"; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Unknown option: $1" >&2; usage >&2; exit 1 ;;
    esac
done

case "$MODE" in
    all)
        check_dependencies
        install_bin
        install_service
        install_hook
        install_caelestia
        echo "🎉 k4-task-dashboard setup complete!"
        ;;
    client)
        check_dependencies
        install_bin
        install_hook
        install_caelestia
        echo "🎉 k4-task-dashboard client setup complete!"
        ;;
    server)
        check_dependencies
        install_bin
        install_service
        echo "🎉 k4-task-dashboard server setup complete!"
        ;;
    bin)
        install_bin
        ;;
    service)
        install_service
        ;;
    hook)
        install_hook
        ;;
    caelestia)
        install_caelestia
        ;;
    uninstall)
        uninstall_all
        ;;
esac
