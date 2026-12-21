pragma Singleton

// Follows the rendered active palette written by `theme-mode`
// (~/.cache/theme-quickshell.json) and repaints live, no reload.
import Quickshell
import Quickshell.Io
import QtQuick

Singleton {
    id: root

    property string family: "dredge"
    property string mode: "dark"

    // Fallback used before ~/.cache/theme-quickshell.json exists (dredge-dark).
    property var p: ({
        bg: "#0b191c", panel: "#061416", border: "#334345",
        fg: "#96a3aa", muted: "#858990",
        green: "#5ba768", red: "#ce4f61", teal: "#41a69d",
        orange: "#de7e49", yellow: "#b4870e", magenta: "#b35d99"
    })

    readonly property color bg: p.bg
    readonly property color panel: p.panel
    readonly property color border: p.border
    readonly property color fg: p.fg
    readonly property color muted: p.muted
    readonly property color green: p.green
    readonly property color red: p.red
    readonly property color teal: p.teal
    readonly property color orange: p.orange
    readonly property color yellow: p.yellow
    readonly property color magenta: p.magenta

    readonly property color accent: teal

    readonly property string fontFamily: "FiraCode Nerd Font Mono"
    readonly property int fontSize: 13
    readonly property int barHeight: 36

    FileView {
        path: Quickshell.env("HOME") + "/.cache/theme-quickshell.json"
        watchChanges: true
        onFileChanged: reload()
        onLoaded: {
            const raw = text().trim();
            if (!raw) return;
            try {
                const data = JSON.parse(raw);
                if (data.family) root.family = data.family;
                if (data.mode) root.mode = data.mode;
                if (data.bg) root.p = data;
            } catch (e) {}
        }
    }
}
