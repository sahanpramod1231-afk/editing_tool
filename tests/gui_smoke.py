import os, sys, time, subprocess, tempfile, types
from pathlib import Path
os.environ["HOME"] = os.environ["USERPROFILE"] = tempfile.mkdtemp()
sys.path.insert(0, ".")
from PIL import Image
import main
d = Path(tempfile.mkdtemp())
src, logo = d / "चित्रपट ü.mp4", d / "logo.png"
subprocess.run("ffmpeg -v error -f lavfi -i testsrc=s=640x360:d=8 -f lavfi -i sine=d=8 -shortest".split() + [str(src)], check=True)
Image.new("RGBA", (200, 100), (255, 0, 0, 128)).save(logo)
app = main.App()
def pump(s):
    end = time.time() + s
    while time.time() < end:
        app.update(); time.sleep(.01)
pump(.5); app.open_files([logo, src]); pump(1.5)
assert {"logo"} <= set(app.boxes), app.boxes
start = time.time(); app.seek(False); app.frame = None
while app.frame is None and time.time() - start < 10: pump(.02)
print("first preview frame ms:", round((time.time() - start) * 1000))
start = time.time()
for _ in range(30): app.draw()
print("overlay draw ms:", round((time.time() - start) / 30 * 1000, 1))
app.toggle_play(); pump(2); t = app.time.get(); assert 1 < t < 2.6, t
app.toggle_play(); pump(.3)
b = app.boxes["logo"]; E = types.SimpleNamespace
app.press(E(x=b[0] + 5, y=b[1] + 5)); x = app.cfg["logo"]["x"]; app.drag(E(x=b[0] + 45, y=b[1] + 5))
assert app.cfg["logo"]["x"] > x
for page in ("Dashboard", "Animation", "Presets", "Export", "Settings", "Editor"):
    app.show(page); pump(.1)
print("GUI OK, playback position after 2 s:", round(t, 2)); app.destroy()
