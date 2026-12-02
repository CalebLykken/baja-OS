import QtQuick

// Thin bar for track progress, volume, and similar 0..1 values.
Rectangle {
    id: bar
    property real value: 0
    property color fill: Theme.accent

    // Read-only view of the seek-flash overlay's opacity (0 when idle).
    readonly property real flashOpacity: seekFlash.opacity

    // Song progress only: set `running` while the song plays and `rate` to
    // how far the value moves per second (1 / the song's length). The fill
    // then glides on its own instead of stepping with each position tick
    // (whole seconds, once a second: a visible tick-tick-tick). A tick that
    // agrees with the glide leaves it alone; one that doesn't (a seek, a
    // skip, a stall) puts it right and it carries on from there. Pausing stops
    // it where it is. It moves a pixel at a time, only as often as the song
    // covers a pixel of bar (about 3 times a second for a 4-minute song), not
    // every frame: the screen redraws only when the fill really moves. Nothing
    // runs while paused or hidden (a hidden page is invisible, see PageHost).
    property bool running: false
    property real rate: 0

    // What the fill actually draws; follows value, except for the sweep and glide below.
    property real shown: 0
    // Last clamped value, to tell a new track from an ordinary change.
    property real _prev: 0
    // Where the glide set off from, and when (ms since the epoch).
    property real _from: 0
    property real _since: 0
    readonly property bool gliding: running && rate > 0 && visible
    // How far a tick may differ from the glide and still agree with it: the
    // ticks are whole seconds, so up to a second either side is normal.
    readonly property real _slack: 1.5 * rate

    function _clamp(v) { return Math.max(0, Math.min(1, v)) }

    // Glide from `from` to the end, at `rate`.
    function _glideFrom(from) {
        glide.stop()
        shown = from
        if (!gliding || from >= 1)
            return
        _from = from
        _since = Date.now()
        glide.start()
        stall.restart()
    }

    // Start (or restart) gliding from where the fill is if that's close to
    // the value, else from the value.
    function _glideNear(v) {
        _glideFrom(Math.abs(shown - v) <= _slack ? shown : v)
    }

    onGlidingChanged: {
        if (sweep.running)
            return                      // it glides on once the sweep is done
        if (gliding)
            _glideNear(_clamp(value))
        else
            glide.stop()                // paused or hidden: stay put
    }
    onRateChanged: if (glide.running) _glideNear(_clamp(value))

    // Call when the user has just seeked (tap or drag release): brightens the
    // fill once. Never triggered by value changes, so 1 s ticks, drags and
    // track changes cannot flash.
    function flashSeek() {
        if (bar.visible)
            flash.restart()
    }

    height: 6
    radius: 3
    color: Theme.line

    Rectangle {
        width: parent.width * parent.shown
        height: parent.height
        radius: parent.radius
        color: parent.fill
    }

    // Seek acknowledgement: a lighter copy of the fill laid over it that
    // brightens once and fades. Invisible (not drawn) except for 280 ms after
    // flashSeek(); the bar's position is untouched.
    Rectangle {
        id: seekFlash
        objectName: "seekFlash"
        width: parent.width * parent.shown
        height: parent.height
        radius: parent.radius
        color: Qt.lighter(parent.fill, 1.5)
        opacity: 0
        visible: opacity > 0
    }

    // One-shot fade of the overlay; same timing as the sweep, ends by itself.
    NumberAnimation {
        id: flash
        target: seekFlash
        property: "opacity"
        from: 0.6
        to: 0
        duration: 280
        easing.type: Easing.OutCubic
    }

    // One-shot drain back to the start; never loops or runs while idle.
    NumberAnimation {
        id: sweep
        target: bar
        property: "shown"
        duration: 280
        easing.type: Easing.OutCubic
        onFinished: if (bar.gliding) bar._glideFrom(bar.shown)
    }

    // The steady glide to the end of the song (see `running`): one step per
    // pixel of bar, worked out from the clock so late steps don't fall behind.
    Timer {
        id: glide
        objectName: "glide"
        repeat: true
        interval: Math.max(16, Math.min(1000, 1000 / Math.max(1e-6, bar.rate * bar.width)))
        onTriggered: {
            var v = Math.min(1, bar._from + (Date.now() - bar._since) / 1000 * bar.rate)
            bar.shown = v
            if (v >= 1)
                glide.stop()
        }
    }

    // If the ticks stop while it glides (the song stuck, but still "playing"),
    // it mustn't run on alone: after 2.5 s without one it goes back to the
    // value and waits for the next. Each tick restarts it, so it never fires
    // while the song is moving.
    Timer {
        id: stall
        interval: 2500
        onTriggered: if (glide.running) { glide.stop(); bar.shown = bar._clamp(bar.value) }
    }

    Component.onCompleted: {
        var v = _clamp(value)
        shown = v
        _prev = v
        if (gliding)
            _glideFrom(v)
    }

    onValueChanged: {
        var v = _clamp(value)
        // Only a drop from past halfway to within the first 5% (a new track,
        // or Previous restarting the song) sweeps. A gliding bar takes ticks
        // that agree with it as they come and glides on from any that don't.
        // Otherwise it snaps: forward jumps must not animate, and drags must
        // follow the finger. A tick arriving mid-sweep stops it and snaps (or
        // glides on), so the bar always ends on the true position.
        if (_prev >= 0.5 && v <= 0.05 && bar.visible) {
            glide.stop()
            sweep.from = shown
            sweep.to = v
            sweep.restart()
        } else if (gliding) {
            sweep.stop()
            if (glide.running && Math.abs(shown - v) <= _slack)
                stall.restart()
            else
                _glideNear(v)
        } else {
            sweep.stop()
            glide.stop()
            shown = v
        }
        _prev = v
    }
}
