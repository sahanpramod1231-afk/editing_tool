import shutil, subprocess, threading
import pytest
from PIL import Image
from app import core
FF, FP = shutil.which("ffmpeg"), shutil.which("ffprobe")
run = lambda *a: subprocess.run([FF, "-v", "error", "-y", *map(str, a)], check=True)
export = lambda src, cfg, d, ext: core.export(core.probe(src, FP), cfg, d, ext, FF, FP, threading.Event(),
                                             lambda *a: None, preset="ultrafast")

def stamps(path, stream):
    out = subprocess.run([FP, "-v", "error", "-select_streams", stream, "-show_entries", "packet=pts_time",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True).stdout
    return sorted(float(x.strip(",")) for x in out.split() if x.strip(",") != "N/A")

@pytest.mark.parametrize("ext", ["mkv", "mp4"])
def test_sync_vfr_offset_sample_rates(tmp_path, ext):
    src = tmp_path / f"vfr.{ext}"
    run("-f", "lavfi", "-i", "testsrc=s=320x240:r=30:d=20", "-itsoffset", "0.5", "-f", "lavfi", "-i",
        "sine=r=44100:d=19", "-f", "lavfi", "-i", "sine=r=48000:d=20", "-map", "0", "-map", "1", "-map", "2",
        "-vf", "select='lt(t,10)+not(mod(n,3))'", "-fps_mode", "vfr", "-c:a", "aac", src)
    out = export(src, core.merged({}), tmp_path, ext)
    a, b = stamps(src, "v:0"), stamps(out, "v:0")
    assert len(a) == len(b)
    assert max(abs((x - a[0]) - (y - b[0])) for x, y in zip(a, b)) < .005
    for s in ("a:0", "a:1"):
        for i in (0, -1):
            assert abs((stamps(src, s)[i] - a[0]) - (stamps(out, s)[i] - b[0])) < .03

@pytest.mark.parametrize("w,h", [(640, 360), (360, 640), (1920, 800), (720, 576)])
def test_position_and_animation(tmp_path, w, h):
    Image.new("RGB", (100, 50), "red").save(tmp_path / "l.png")
    src = tmp_path / "s.mp4"
    run("-f", "lavfi", "-i", f"color=black:s={w}x{h}:d=4", src)
    for animate, x, y in ((False, 1, 1), (False, 0, 0), (True, .5, .5)):
        cfg = core.merged({"text": {"visible": False}, "logo": dict(path=str(tmp_path / "l.png"), opacity=100,
                           size=.2, x=x, y=y, animate=animate, travel=4, delay=0)})
        out = export(src, cfg, tmp_path, "mp4")
        for t in (1, 2, 3):
            run("-ss", t, "-i", out, "-frames:v", "1", tmp_path / "f.png")
            box = Image.open(tmp_path / "f.png").convert("RGB").split()[0].point(lambda v: 255 * (v > 100)).getbbox()
            layer = core.render("logo", cfg["logo"], w, h)
            left = min(max(x * w - layer.width / 2, 0), w - layer.width)
            top = max(core.y_at(cfg["logo"], t, h, layer.height), 0)
            assert box and abs(box[0] - left) <= 3 and abs(box[1] - top) <= 3, (t, box, left, top)

def test_errors(tmp_path, monkeypatch):
    bad = tmp_path / "bad.mkv"
    bad.write_bytes(b"junk" * 100)
    with pytest.raises(ValueError, match="Cannot read"):
        core.probe(bad, FP)
    with pytest.raises(RuntimeError, match="not found"):
        core.tool("ffmpeg", str(tmp_path / "nope"))
    for cfg in ({"logo": {"path": str(bad)}}, {"logo": {"path": "/no/logo.png"}}, {"text": {"font": "/no.ttf"}}):
        with pytest.raises(ValueError):
            core.preflight(core.merged(cfg))
    src = tmp_path / "s.mkv"
    run("-f", "lavfi", "-i", "testsrc=d=30:s=640x360", src)
    cancel = threading.Event()
    with pytest.raises(RuntimeError, match="Cancelled"):
        core.export(core.probe(src, FP), core.merged({}), tmp_path, "mkv", FF, FP, cancel,
                    lambda *a: cancel.set(), preset="veryslow")
    assert not list(tmp_path.glob("*rivocinema*"))
    (tmp_path / "s_rivocinema.part.mkv").write_bytes(b"stale")
    assert export(src, core.merged({}), tmp_path, "mkv").exists()
    monkeypatch.setattr(core.shutil, "disk_usage", lambda p: type("U", (), {"free": 0}))
    with pytest.raises(RuntimeError, match="disk space"):
        export(src, core.merged({}), tmp_path, "mkv")
