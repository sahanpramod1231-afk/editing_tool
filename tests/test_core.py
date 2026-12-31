import shutil, subprocess, threading, hashlib
from app import core

def test_preset_roundtrip(tmp_path):
    cfg = core.merged({"text": {"x": 0.3}})
    core.write_json(tmp_path / "p.json", cfg)
    assert core.merged(core.read_json(tmp_path / "p.json", {})) == cfg

def test_animation():
    c = core.merged({})["text"]
    assert core.y_at(c, 0, 100, 10) == 100
    assert core.y_at(c, 6, 100, 10) == 45
    assert core.y_at(c, 15, 100, 10) == 100

def test_real_export(tmp_path):
    ff, fp = shutil.which("ffmpeg"), shutil.which("ffprobe")
    src = tmp_path / "film ünï.mkv"
    subprocess.run([ff, "-v", "error", "-f", "lavfi", "-i", "testsrc=s=640x360:d=3", "-f", "lavfi",
                    "-i", "sine=d=3", "-shortest", str(src)], check=True)
    before = hashlib.md5(src.read_bytes()).hexdigest()
    for ext in ("mp4", "mkv"):
        out = core.export(core.probe(src, fp), core.merged({}), tmp_path, ext, ff, fp,
                          threading.Event(), lambda *a: None, preset="ultrafast")
        assert core.probe(out, fp)["width"] == 640
    assert hashlib.md5(src.read_bytes()).hexdigest() == before

def test_logo_multitrack_h265_persistence(tmp_path):
    from PIL import Image
    ff, fp = shutil.which("ffmpeg"), shutil.which("ffprobe")
    Image.new("RGBA", (100, 50), (255, 0, 0, 255)).save(tmp_path / "logo.png")
    (tmp_path / "s.srt").write_text("1\n00:00:00,000 --> 00:00:02,000\nhi\n")
    src, srt = tmp_path / "multi.mkv", str(tmp_path / "s.srt")
    subprocess.run([ff, "-v", "error", "-f", "lavfi", "-i", "testsrc=s=640x360:d=3", "-f", "lavfi", "-i", "sine=d=3",
                    "-i", srt, "-i", srt, "-map", "0", "-map", "1", "-map", "1", "-map", "2", "-map", "3", str(src)], check=True)
    cfg = core.merged({"logo": {"path": str(tmp_path / "logo.png"), "opacity": 100, "x": .5, "y": .5},
                       "text": {"visible": False}})
    core.write_json(tmp_path / "p.json", cfg)
    cfg = core.validate(core.read_json(tmp_path / "p.json", None))
    out = core.export(core.probe(src, fp), cfg, tmp_path, "mkv", ff, fp, threading.Event(), lambda *a: None,
                      codec="libx265", preset="ultrafast", audio="aac")
    info = core.probe(out, fp)
    assert (info["codec"], info["audio"], len(info["subs"])) == ("hevc", 2, 2)
    subprocess.run([ff, "-v", "error", "-i", str(out), "-frames:v", "1", str(tmp_path / "f.png")], check=True)
    r, g, b = Image.open(tmp_path / "f.png").convert("RGB").getpixel((320, 180))
    assert r > 200 and g < 60 and b < 60
