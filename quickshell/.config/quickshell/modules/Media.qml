import Quickshell
import Quickshell.Services.Mpris
import QtQuick
import ".."

// Whatever is playing, over MPRIS. Click toggles, wheel skips tracks — the same
// thing the XF86Audio keys do, without needing playerctl in the loop.
BarItem {
    id: root

    // First player that is actually playing, else the first that exists, so a
    // paused Spotify still shows rather than the bar going blank.
    readonly property var player: {
        const all = Mpris.players.values;
        return all.find(p => p.isPlaying) ?? all[0] ?? null;
    }

    readonly property string title: player?.trackTitle ?? ""

    readonly property string artist: player?.trackArtist ? " — " + player.trackArtist : ""

    text: title === "" ? "" : (player?.isPlaying ? " " : " ") + title + artist
    color: player?.isPlaying ? Theme.green : Theme.muted
    maximumWidth: 280
    clickable: true
    onClicked: if (player?.canTogglePlaying) player.togglePlaying()
    onWheel: wheelEvent => {
        if (!player) return;
        if (wheelEvent.angleDelta.y > 0) player.next();
        else player.previous();
    }
}
