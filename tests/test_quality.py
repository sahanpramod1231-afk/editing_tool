import shutil
from PIL import Image, ImageChops, ImageStat
from app import core
from app.player import find_ffplay
from test_production import FF, FP, run, export

def frames(path, d):
    d.mkdir()
    run("-i", path, d / "%03d.png")
    return [Image.open(p).convert("RGB") for p in sorted(d.glob("*.png"))]

def test_tools():
    assert FF and FP and find_ffplay(FF)

def test_export_matches_renderer_and_no_flicker(tmp_path):
    Image.new("RGBA", (200, 100), (255, 0, 0, 128)).save(tmp_path / "l.png")
    src = tmp_path / "ünï बी.mp4"
    run("-f", "lavfi", "-i", "color=0x404040:s=1280x720:r=24:d=3", src)
    cfg = core.merged({"text": {"animate": False, "opacity": 60, "x": 1, "y": .8, "size": .1},
                       "logo": {"path": str(tmp_path / "l.png"), "opacity": 100, "x": .2, "y": .2}})
    out = export(src, cfg, tmp_path, "mkv")
    shots = frames(out, tmp_path / "a")
    want = frames(src, tmp_path / "b")[0]
    for kind in ("logo", "text"):
        layer, c = core.render(kind, cfg[kind], 1280, 720), cfg[kind]
        x = round(min(max(c["x"] * 1280 - layer.width / 2, 0), 1280 - layer.width))
        want.paste(layer, (x, round(core.y_at(c, 0, 720, layer.height))), layer)
    assert max(ImageStat.Stat(ImageChops.difference(want, shots[0])).mean) < 1.5
    assert len(shots) == 72
    assert all(max(ImageStat.Stat(ImageChops.difference(shots[0], f)).mean) < 1 for f in shots)
    r, g, b = shots[0].getpixel((256, 144))  # half-transparent red over grey
    assert 145 < r < 175 and 20 < g < 45
    want.save("/tmp/quality.png") if shutil.os.name == "posix" else None

def test_animation_smooth(tmp_path):
    src = tmp_path / "s.mp4"
    run("-f", "lavfi", "-i", "color=black:s=640x360:r=24:d=4", src)
    cfg = core.merged({"text": {"travel": 4, "delay": 0, "opacity": 100, "shadow": 0, "outline": 0, "size": .1, "x": .5}})
    boxes = [f.getbbox() for f in frames(export(src, cfg, tmp_path, "mp4"), tmp_path / "f")]
    tops = [b[1] for b in boxes[12:84] if b]
    steps = [a - b for a, b in zip(tops, tops[1:])]
    assert len(tops) == 72 and min(steps) >= 0 and max(steps) <= 8, steps

def test_warnings(tmp_path):
    src = tmp_path / "h.mkv"
    run("-f", "lavfi", "-i", "testsrc=s=720x576:d=1", "-vf", "setsar=16/11,setparams=color_trc=smpte2084",
        "-c:v", "libx265", "-pix_fmt", "yuv420p10le", src)
    text = " ".join(core.warnings(core.probe(src, FP)))
    assert all(k in text for k in ("HDR", "Anamorphic", "10-bit"))
    fake = dict(dv=True, transfer="", sar="1:1", pix="yuv420p", subs=["hdmv_pgs_subtitle"])
    text = " ".join(core.warnings(fake, "mp4"))
    assert "Dolby" in text and "DROPPED" in text
