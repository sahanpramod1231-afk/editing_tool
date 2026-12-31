"""Presets, probing, watermark rendering and FFmpeg export (no GUI code)."""
import functools, json, shutil, subprocess, tempfile, threading
from pathlib import Path
from PIL import Image, ImageColor, ImageDraw, ImageFont

HOME = Path.home() / ".rivo_cinema"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # no console popups on Windows
COMMON = dict(visible=True, opacity=80, animate=False, direction="up", speed=1.0, travel=12.0, delay=8.0, offset=0.0)
DEFAULT = {
    "text": {**COMMON, "text": "@rivocinema", "font": "", "family": "", "bold": True, "italic": False, "size": 0.045, "color": "#ffffff",
             "outline_color": "#000000", "outline": 2, "shadow": 3, "rotation": 0,
             "x": 0.85, "y": 0.90, "animate": True},
    "logo": {**COMMON, "path": "", "lock": True, "height": 0.1, "size": 0.12, "x": 0.10, "y": 0.10},
}

def merged(data):
    return {k: {**v, **data.get(k, {})} for k, v in DEFAULT.items()}

RANGES = dict(size=(.01, .5), height=(.01, .5), opacity=(0, 100), x=(0, 1), y=(0, 1), speed=(.25, 4),
              travel=(1, 60), delay=(0, 300), offset=(0, 300), outline=(0, 10), shadow=(0, 15), rotation=(-180, 180))

def validate(data):
    """Raise ValueError on a bad preset, clamp numbers into range."""
    if not isinstance(data, dict) or not any(k in data for k in DEFAULT):
        raise ValueError("Not a Rivo preset")
    cfg = merged(data)
    for kind, layer in cfg.items():
        for key, default in DEFAULT[kind].items():
            v = layer[key]
            number = type(default) in (int, float)
            if not isinstance(v, (int, float) if number else type(default)):
                raise ValueError(f"Invalid {kind}.{key}: {v!r}")
            if key in RANGES:
                layer[key] = min(RANGES[key][1], max(RANGES[key][0], v))
    for key in ("color", "outline_color"):
        ImageColor.getrgb(cfg["text"][key])
    return cfg

@functools.lru_cache(1)
def families():
    found = {}
    for root in ("C:/Windows/Fonts", "/usr/share/fonts", Path.home() / ".local/share/fonts", Path.home() / "AppData/Local/Microsoft/Windows/Fonts", Path.home() / ".fonts"):
        for p in Path(root).rglob("*"):
            if p.suffix.lower() in (".ttf", ".otf"):
                try:
                    family, style = ImageFont.truetype(str(p), 10).getname()
                except OSError:
                    continue
                s = style.lower()
                if set(s.split()) <= {"regular", "book", "roman", "bold", "italic", "oblique"}:
                    found.setdefault(family, {})[("bold" in s, "italic" in s or "oblique" in s)] = str(p)
    return found

def font_file(c):
    styles = families().get(c["family"]) or families().get("Arial") or families().get("DejaVu Sans") or {}
    return c["font"] or styles.get((c["bold"], c["italic"])) or next(iter(styles.values()), "")

def read_json(path, fallback):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return fallback

def write_json(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(f"{path}.tmp")  # atomic: a crash cannot corrupt the preset
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(path)

def tool(name, override=""):
    found = shutil.which(override or name)
    if not found:
        raise RuntimeError(f"{name} not found. Install FFmpeg or select its path.")
    return found

def probe(path, ffprobe):
    run = subprocess.run([ffprobe, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
                         capture_output=True, creationflags=NOWIN)
    data = json.loads(run.stdout or b"{}")
    video = next((s for s in data.get("streams", []) if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    if run.returncode or not video or "duration" not in data.get("format", {}):
        raise ValueError("Cannot read video (corrupted, incomplete or unsupported): "
                         + run.stderr.decode(errors="replace")[-300:])
    w, h = video["width"], video["height"]
    if any(abs(int(d.get("rotation", 0))) % 180 == 90 for d in video.get("side_data_list", [])):
        w, h = h, w
    return dict(transfer=video.get("color_transfer", ""), pix=video.get("pix_fmt", ""),
                sar=video.get("sample_aspect_ratio", "1:1"),
                dv=any("DOVI" in d.get("side_data_type", "") for d in video.get("side_data_list", [])),
                path=str(path), width=w, height=h, codec=video["codec_name"],
                fps=video.get("avg_frame_rate", "0/0"), duration=float(data["format"]["duration"]),
                size=Path(path).stat().st_size,
                audio=sum(s["codec_type"] == "audio" for s in data["streams"]),
                subs=[s["codec_name"] for s in data["streams"] if s["codec_type"] == "subtitle"])

def warnings(info, ext="mkv", codec="libx264"):
    """What this export cannot faithfully keep."""
    out = []
    if info["dv"]:
        out.append("Dolby Vision: not preserved. Colours may be wrong after re-encoding.")
    if info["transfer"] in ("smpte2084", "arib-std-b67"):
        out.append("HDR: preservation is not verified; metadata may be lost and watermark brightness may look wrong.")
    if info["sar"] not in ("1:1", "0:1", "N/A"):
        out.append(f"Anamorphic video (pixel aspect {info['sar']}): the watermark will look stretched on playback.")
    if "10" in info["pix"] and codec == "libx264":
        out.append("10-bit source with H.264: many players and TVs cannot play the result. Choose libx265.")
    if ext == "mp4":
        image = sum(s in ("hdmv_pgs_subtitle", "dvd_subtitle", "dvb_subtitle") for s in info["subs"])
        if image:
            out.append(f"MP4 cannot hold {image} image-based subtitle track(s): they will be DROPPED. Choose MKV.")
        if any(s in ("ass", "ssa") for s in info["subs"]):
            out.append("MP4 output removes ASS/SSA subtitle styling.")
    return out

def load_font(name, px):
    for candidate in (name, "arialbd.ttf", "DejaVuSans-Bold.ttf"):
        try:
            if candidate:
                return ImageFont.truetype(candidate, px)
        except OSError:
            pass
    return ImageFont.load_default(px)

def render(kind, c, W, H):
    """RGBA layer at video scale, used by BOTH preview and export. None if hidden."""
    if not c["visible"]:
        return None
    if kind == "logo":
        if not c["path"] or not Path(c["path"]).is_file():
            return None
        img = Image.open(c["path"]).convert("RGBA")
        w = max(2, round(W * c["size"]))
        img = img.resize((w, max(2, round(img.height * w / img.width if c["lock"] else H * c["height"]))), Image.LANCZOS)
    else:
        if not c["text"].strip():
            return None
        font = load_font(font_file(c), max(6, round(H * c["size"])))
        k = H / 1080
        stroke, shadow = round(c["outline"] * k), round(c["shadow"] * k)
        l, t, r, b = font.getbbox(c["text"], stroke_width=stroke)
        img = Image.new("RGBA", (int(r - l) + shadow + 4, int(b - t) + shadow + 4))
        draw = ImageDraw.Draw(img)
        if shadow:
            draw.text((2 - l + shadow, 2 - t + shadow), c["text"], font=font, fill=(0, 0, 0, 160))
        draw.text((2 - l, 2 - t), c["text"], font=font, fill=c["color"],
                  stroke_width=stroke, stroke_fill=c["outline_color"])
        if c["rotation"]:
            img = img.rotate(c["rotation"], expand=True, resample=Image.BICUBIC)
    img.putalpha(img.getchannel("A").point(lambda a: round(a * c["opacity"] / 100)))
    return img

def preflight(cfg):
    """Fail loudly instead of exporting with the wrong branding."""
    logo, text = cfg["logo"], cfg["text"]
    if logo["visible"] and logo["path"]:
        try:
            with Image.open(logo["path"]) as img:
                img.load()
        except OSError:
            raise ValueError(f"Logo is missing or invalid: {logo['path']}. Choose it again.")
    if text["visible"]:
        if text["font"] and not Path(text["font"]).is_file():
            raise ValueError(f"Font file is missing: {text['font']}")
        if text["family"] and not text["font"] and text["family"] not in families():
            raise ValueError(f"Font is not installed: {text['family']}")

def repair(cfg):
    """Find a moved logo by name in the app's own logo folder."""
    p = cfg["logo"]["path"]
    local = HOME / "logos" / Path(p.replace("\\", "/")).name
    if p and not Path(p).is_file() and local.is_file():
        cfg["logo"]["path"] = str(local)
    return cfg

def y_at(c, t, H, h):
    """Top edge at time t. Must match y_expr."""
    if not c["animate"]:
        return min(max(c["y"] * H - h / 2, 0), max(H - h, 0))
    T = c["travel"] / c["speed"]
    p = (t + c["offset"]) % (T + c["delay"])
    if p >= T:
        return H
    d = (H + h) * p / T
    return H - d if c["direction"] == "up" else d - h

def y_expr(c):
    if not c["animate"]:
        return f"min(max(H*{c['y']}-h/2,0),max(H-h,0))"
    T = c["travel"] / c["speed"]
    p = f"mod(t+{c['offset']},{T + c['delay']})"
    d = f"(H+h)*{p}/{T}"
    move = f"H-{d}" if c["direction"] == "up" else f"{d}-h"
    return f"if(lt({p},{T}),{move},H)"

@functools.lru_cache(4)
def timing_args(ffmpeg):
    """Keep source frame timestamps (variable frame rate). The option name depends on FFmpeg's age."""
    text = subprocess.run([ffmpeg, "-hide_banner", "-h", "long"], capture_output=True, creationflags=NOWIN).stdout
    return ["-fps_mode" if b"fps_mode" in text else "-vsync", "passthrough"]

def build_command(ffmpeg, info, cfg, out, tmp, codec="libx264", crf=18, preset="medium", audio="copy"):
    preflight(cfg)
    inputs, chain, last = [], [], "0:v:0"
    for kind in ("logo", "text"):
        layer = render(kind, cfg[kind], info["width"], info["height"])
        if layer is None:
            continue
        png = Path(tmp) / f"{kind}.png"
        layer.save(png)
        inputs += ["-i", str(png)]
        n = len(inputs) // 2
        chain.append(f"[{last}][{n}:v]overlay=x='min(max(W*{cfg[kind]['x']}-w/2,0),max(W-w,0))':y='{y_expr(cfg[kind])}'"
                     f":eval=frame:format=auto[v{n}]")
        last = f"v{n}"
    if not chain:
        raise ValueError("Nothing to apply: enable the text or select a logo.")
    cmd = [ffmpeg, "-hide_banner", "-nostdin", "-y", "-i", info["path"], *inputs,
           "-filter_complex", ";".join(chain), "-map", f"[{last}]", "-map", "0:a?",
           *timing_args(ffmpeg), "-c:v", codec, "-crf", str(int(crf)), "-preset", preset, "-c:a", audio, *([] if audio == "copy" else ["-b:a", "256k"])]
    if Path(out).suffix == ".mkv":
        cmd += ["-map", "0:s?", "-map", "0:t?", "-c:s", "copy"]
        # MP4-style text subtitles cannot be copied into MKV
        for i, s in enumerate(info["subs"]):
            if s == "mov_text":
                cmd += [f"-c:s:{i}", "srt"]
    else:  # MP4 holds text subtitles only; image-based ones are dropped
        for i, s in enumerate(info["subs"]):
            if s in ("subrip", "ass", "ssa", "mov_text", "webvtt"):
                cmd += ["-map", f"0:s:{i}"]
        cmd += ["-c:s", "mov_text", "-movflags", "+faststart"]
        if codec == "libx265":
            cmd += ["-tag:v", "hvc1"]
    return cmd + ["-progress", "pipe:1", "-nostats", str(out)]

def output_path(src, folder, ext):
    out, n = Path(folder) / f"{Path(src).stem}_rivocinema.{ext}", 2
    while out.exists():
        out, n = Path(folder) / f"{Path(src).stem}_rivocinema_{n}.{ext}", n + 1
    return out

def export(info, cfg, folder, ext, ffmpeg, ffprobe, cancel: threading.Event, progress, **enc):
    if shutil.disk_usage(folder).free < info["size"] * 1.2:
        raise RuntimeError("Not enough free disk space in the output folder.")
    out = output_path(info["path"], folder, ext)
    part = out.with_name(out.stem + ".part" + out.suffix)
    try:
        with tempfile.TemporaryDirectory() as tmp, open(Path(tmp) / "log.txt", "w+b") as log:
            proc = subprocess.Popen(build_command(ffmpeg, info, cfg, part, tmp, **enc), stdout=subprocess.PIPE,
                                    stderr=log, text=True, errors="replace", creationflags=NOWIN)
            state = {}
            try:
                for line in proc.stdout:
                    if cancel.is_set():
                        break
                    key, _, val = line.strip().partition("=")
                    state[key] = val
                    if key == "progress":
                        try:
                            done = int(state["out_time_us"]) / 1e6
                            speed = float(state["speed"].rstrip("x"))
                        except (KeyError, ValueError):
                            continue
                        eta = (info["duration"] - done) / speed if speed else 0
                        progress(min(done / info["duration"], 1), speed, max(eta, 0))
            finally:
                if cancel.is_set():
                    proc.terminate()
                proc.wait()
            if cancel.is_set():
                raise RuntimeError("Cancelled")
            if proc.returncode:
                log.seek(0)
                raise RuntimeError(log.read().decode(errors="replace")[-1500:])
        result = probe(part, ffprobe)
        if abs(result["duration"] - info["duration"]) > 2 or result["audio"] != info["audio"]:
            raise RuntimeError("Output failed validation: duration or audio tracks differ from the source.")
        part.rename(out)
        return out
    finally:
        part.unlink(missing_ok=True)
