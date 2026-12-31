"""Run twice with the same HOME: 'save', then 'load'."""
import os, sys, tempfile
os.environ["HOME"] = os.environ["USERPROFILE"] = os.environ["RIVO_HOME"]; sys.path.insert(0, ".")
from PIL import Image
import main
T = tempfile.gettempdir()
app = main.App()
if sys.argv[1] == "save":
    Image.new("RGBA", (50, 50), "red").save(T + "/brand.png")
    app.set_logo(T + "/brand.png"); app.cfg["text"].update(x=.33, opacity=55, speed=2)
    app.ask_name = lambda: "brand"; app.set_default()
    main.core.write_json(T + "/expected.json", app.cfg); os.remove(T + "/brand.png")
else:
    assert app.cfg == main.core.read_json(T + "/expected.json", None)
    import subprocess
    subprocess.run("ffmpeg -v error -y -f lavfi -i testsrc=d=2".split() + [T + "/other.mp4"], check=True)
    app.open_files([T + "/other.mp4"]); app.update()
    assert app.cfg == main.core.read_json(T + "/expected.json", None)
    print("RESTART OK")
app.destroy()
