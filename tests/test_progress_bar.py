"""Off-Pi tests for qml/components/ProgressBar.qml: it sweeps back to the
start when the value falls from far along to near zero, glides between ticks
while a song plays, and snaps otherwise.
Runs in a subprocess because other test modules hold a QCoreApplication.

    python3 -m unittest tests.test_progress_bar
"""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

try:
    import PyQt6.QtQml  # noqa: F401
except ImportError:
    raise unittest.SkipTest("PyQt6 isn't installed")

ROOT = Path(__file__).resolve().parent.parent

SCRIPT = r'''
import json, sys
from pathlib import Path
from PyQt6.QtCore import QEventLoop, QMetaObject, QObject, QTimer, QUrl
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtQml import QQmlComponent, QQmlEngine

ROOT = Path(sys.argv[1])
app = QGuiApplication(sys.argv)
engine = QQmlEngine()


def make(initial, extra=""):
    component = QQmlComponent(engine)
    component.setData(
        ('import QtQuick\nimport "qml/components"\nProgressBar { width: 200; value: %s; %s }'
         % (initial, extra)).encode(),
        QUrl.fromLocalFile(str(ROOT / "x.qml")))
    obj = component.create()
    if obj is None:
        print([e.toString() for e in component.errors()])
        sys.exit(1)
    return obj


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def shown(obj):
    return obj.property("shown")


out = {}
obj = make(0.4)
out["initial"] = shown(obj)

obj = make(0.30)
obj.setProperty("value", 0.31)
out["small_step"] = shown(obj)

obj = make(0.9)
obj.setProperty("value", 0.4)
out["backward"] = shown(obj)

obj = make(0.2)
obj.setProperty("value", 0.95)
out["forward"] = shown(obj)

obj = make(0.95)
obj.setProperty("value", 0.0)
out["sweep_start"] = shown(obj)
wait(500)
out["sweep_end"] = shown(obj)

obj = make(0.95)
obj.setProperty("value", 0.0)
wait(30)
obj.setProperty("value", 0.01)
out["interrupt_now"] = shown(obj)
wait(500)
out["interrupt_later"] = shown(obj)

obj = make(0.5)
obj.setProperty("value", 1.5)
out["above"] = shown(obj)
obj.setProperty("value", -0.5)
wait(500)
out["below"] = shown(obj)

def flash(obj):
    return obj.findChild(QObject, "seekFlash")


obj = make(0.4)
out["fresh_flash"] = flash(obj).property("opacity")

# Value changes alone never flash, however big or small.
obj = make(0.2)
obj.setProperty("value", 0.6)
out["fwd_value_flash"] = flash(obj).property("opacity")

obj = make(0.9)
obj.setProperty("value", 0.4)
out["back_value_flash"] = flash(obj).property("opacity")

obj = make(0.3)
obj.setProperty("value", 0.0)
out["restart_value_flash"] = flash(obj).property("opacity")

obj = make(0.0)
for i in range(1, 11):
    obj.setProperty("value", i / 10.0)
    out["tick_flash_%d" % i] = flash(obj).property("opacity")

obj = make(0.95)
obj.setProperty("value", 0.0)
out["sweep_flash"] = flash(obj).property("opacity")

# flashSeek() flashes once without moving the fill, then clears.
obj = make(0.6)
f = flash(obj)
QMetaObject.invokeMethod(obj, "flashSeek")
out["seek_flash_now"] = f.property("opacity")
out["seek_flash_vis_now"] = f.property("visible")
out["seek_flash_shown"] = shown(obj)
wait(500)
out["seek_flash_later"] = f.property("opacity")
out["seek_flash_vis_later"] = f.property("visible")

obj = make(0.2)
obj.setProperty("visible", False)
QMetaObject.invokeMethod(obj, "flashSeek")
out["hidden_flash"] = flash(obj).property("opacity")

# ---- gliding: a 10 s song, so the value moves 0.1 a second ----
def gliding(initial, rate=0.1):
    return make(initial, "running: true; rate: %s" % rate)


obj = gliding(0.2)
out["glide_start"] = shown(obj)
wait(500)
out["glide_half_s"] = shown(obj)

# A tick that agrees with the glide (a second on) doesn't move the fill.
obj = gliding(0.2)
wait(600)
before = shown(obj)
obj.setProperty("value", 0.3)
out["agree_before"] = before
out["agree_after"] = shown(obj)

# A seek far off jumps there and glides on from it.
obj = gliding(0.2)
wait(200)
obj.setProperty("value", 0.7)
out["seek_now"] = shown(obj)
wait(300)
out["seek_later"] = shown(obj)

# Pausing stops it where it is; playing again carries on from there.
obj = gliding(0.2)
wait(300)
obj.setProperty("running", False)
out["pause_at"] = shown(obj)
wait(300)
out["pause_later"] = shown(obj)
obj.setProperty("running", True)
out["resume_now"] = shown(obj)
wait(300)
out["resume_later"] = shown(obj)

# A hidden bar doesn't animate.
obj = gliding(0.2)
obj.setProperty("visible", False)
wait(300)
out["hidden_glide"] = shown(obj)

# Not running (volume, a countdown): nothing moves on its own.
obj = make(0.2, "rate: 0.1")
wait(300)
out["still"] = shown(obj)

# No rate (length unknown): no glide either.
obj = make(0.2, "running: true; rate: 0")
wait(300)
out["no_rate"] = shown(obj)

# A new song sweeps back, then glides on from the start.
obj = gliding(0.95)
obj.setProperty("value", 0.0)
wait(500)
out["sweep_then_glide"] = shown(obj)

# It stops at the end.
obj = gliding(0.8, rate=1)
wait(400)
out["end"] = shown(obj)

# No ticks for 2.5 s while "playing": back to the value, and it waits.
obj = gliding(0.2)
wait(2800)
out["stalled"] = shown(obj)
wait(300)
out["stalled_later"] = shown(obj)

# One step per pixel: 200 px at 0.1 a second is 20 px a second; a 4-minute
# song on a 700 px bar moves about 3 px a second.
obj = gliding(0.2)
out["step_ms_fast"] = obj.findChild(QObject, "glide").property("interval")
obj = make(0.2, "running: true; rate: 1 / 240")
obj.setProperty("width", 700)
out["step_ms_song"] = obj.findChild(QObject, "glide").property("interval")

# Dragging the seek bar: running goes false and the fill follows the value.
obj = gliding(0.2)
wait(200)
obj.setProperty("running", False)
obj.setProperty("value", 0.55)
out["drag"] = shown(obj)

print(json.dumps(out))
'''


class ProgressBarTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
        result = subprocess.run([sys.executable, "-c", SCRIPT, str(ROOT)], cwd=ROOT,
                                capture_output=True, text=True, timeout=60, env=env)
        if result.returncode != 0:
            raise AssertionError(result.stdout + result.stderr)
        cls.out = json.loads(result.stdout.strip().splitlines()[-1])

    def test_initial_value_shows_at_once(self):
        self.assertAlmostEqual(self.out["initial"], 0.4)

    def test_small_step_snaps(self):
        self.assertAlmostEqual(self.out["small_step"], 0.31)

    def test_backward_jump_snaps(self):
        self.assertAlmostEqual(self.out["backward"], 0.4)

    def test_forward_jump_snaps(self):
        self.assertAlmostEqual(self.out["forward"], 0.95)

    def test_new_track_sweeps_to_start(self):
        self.assertGreater(self.out["sweep_start"], 0.5)
        self.assertEqual(self.out["sweep_end"], 0.0)

    def test_tick_during_sweep_snaps_and_stays(self):
        self.assertAlmostEqual(self.out["interrupt_now"], 0.01)
        self.assertAlmostEqual(self.out["interrupt_later"], 0.01)

    def test_values_are_clamped(self):
        self.assertEqual(self.out["above"], 1.0)
        self.assertEqual(self.out["below"], 0.0)

    def test_fresh_bar_has_no_flash(self):
        self.assertEqual(self.out["fresh_flash"], 0)

    def test_value_changes_never_flash(self):
        self.assertEqual(self.out["fwd_value_flash"], 0)
        self.assertEqual(self.out["back_value_flash"], 0)
        self.assertEqual(self.out["restart_value_flash"], 0)

    def test_one_second_ticks_on_a_short_track_do_not_flash(self):
        for i in range(1, 11):
            self.assertEqual(self.out["tick_flash_%d" % i], 0)

    def test_new_track_sweep_does_not_flash(self):
        self.assertEqual(self.out["sweep_flash"], 0)

    def test_flash_seek_flashes_without_moving_then_clears(self):
        self.assertGreater(self.out["seek_flash_now"], 0)
        self.assertTrue(self.out["seek_flash_vis_now"])
        self.assertAlmostEqual(self.out["seek_flash_shown"], 0.6)
        self.assertEqual(self.out["seek_flash_later"], 0)
        self.assertFalse(self.out["seek_flash_vis_later"])

    def test_invisible_bar_does_not_flash(self):
        self.assertEqual(self.out["hidden_flash"], 0)

    def test_a_playing_song_glides_between_ticks(self):
        self.assertAlmostEqual(self.out["glide_start"], 0.2)
        # half a second of a 10 s song: 0.05 on (generous for a slow machine)
        self.assertGreater(self.out["glide_half_s"], 0.22)
        self.assertLess(self.out["glide_half_s"], 0.29)

    def test_a_tick_that_agrees_leaves_the_glide_alone(self):
        self.assertAlmostEqual(self.out["agree_after"], self.out["agree_before"], delta=0.01)
        self.assertLess(self.out["agree_after"], 0.29)

    def test_a_seek_jumps_and_glides_on(self):
        self.assertAlmostEqual(self.out["seek_now"], 0.7)
        self.assertGreater(self.out["seek_later"], 0.71)

    def test_pause_stops_it_where_it_is_and_play_carries_on(self):
        self.assertGreater(self.out["pause_at"], 0.21)
        self.assertEqual(self.out["pause_later"], self.out["pause_at"])
        self.assertEqual(self.out["resume_now"], self.out["pause_at"])
        self.assertGreater(self.out["resume_later"], self.out["pause_at"])

    def test_hidden_bar_does_not_glide(self):
        self.assertAlmostEqual(self.out["hidden_glide"], 0.2)

    def test_it_only_glides_when_running_with_a_rate(self):
        self.assertAlmostEqual(self.out["still"], 0.2)
        self.assertAlmostEqual(self.out["no_rate"], 0.2)

    def test_new_song_sweeps_back_then_glides(self):
        self.assertGreater(self.out["sweep_then_glide"], 0.0)
        self.assertLess(self.out["sweep_then_glide"], 0.05)

    def test_it_stops_at_the_end(self):
        self.assertEqual(self.out["end"], 1.0)

    def test_it_goes_back_and_waits_when_the_ticks_stop(self):
        self.assertAlmostEqual(self.out["stalled"], 0.2)
        self.assertAlmostEqual(self.out["stalled_later"], 0.2)

    def test_it_redraws_once_a_pixel_not_every_frame(self):
        self.assertEqual(self.out["step_ms_fast"], 50)
        self.assertEqual(self.out["step_ms_song"], 342)

    def test_a_drag_holds_it_to_the_finger(self):
        self.assertAlmostEqual(self.out["drag"], 0.55)

    def test_song_bars_glide_and_others_dont(self):
        music = (ROOT / "qml" / "pages" / "MusicPage.qml").read_text()
        home = (ROOT / "qml" / "components" / "NowPlaying.qml").read_text()
        self.assertEqual(music.count("rate: media.duration > 0 ? 1 / media.duration : 0"), 2)
        self.assertIn("running: media.playing && !seekArea.dragging", music)
        self.assertIn("running: media.playing", home)
        for other in ("VolumeOverlay.qml", "KeyOffCountdown.qml"):
            self.assertNotIn("running:", (ROOT / "qml" / "components" / other).read_text())

    def test_music_page_flashes_only_on_seek_release(self):
        src = (ROOT / "qml" / "pages" / "MusicPage.qml").read_text()
        self.assertEqual(src.count("flashSeek()"), 1)
        released = src[src.index("onReleased"):]
        self.assertIn("seekBar.flashSeek()", released[:300])


if __name__ == "__main__":
    unittest.main()
