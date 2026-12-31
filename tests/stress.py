"""python tests/stress.py <GB> : synthetic 1080p H.264 input of that size."""
import sys, shutil, subprocess, tempfile, threading, time, resource
from pathlib import Path
sys.path.insert(0, ".")
from app import core
gb, ff, fp = float(sys.argv[1]), shutil.which("ffmpeg"), shutil.which("ffprobe")
with tempfile.TemporaryDirectory(dir=".") as d:
    d = Path(d); seed, src = d / "seed.mkv", d / "big.mkv"
    subprocess.run([ff, "-v", "error", "-f", "lavfi", "-i", "color=gray:s=1920x1080:r=30:d=4,noise=alls=100:allf=t",
                    "-f", "lavfi", "-i", "sine=d=4", "-c:v", "libx264", "-preset", "ultrafast", "-qp", "0",
                    "-c:a", "aac", str(seed)], check=True)
    n = int(gb * 1e9 / seed.stat().st_size) + 1
    (d / "list").write_text(f"file '{seed.name}'\n" * n)
    subprocess.run([ff, "-v", "error", "-f", "concat", "-i", str(d / "list"), "-c", "copy", str(src)], check=True)
    seed.unlink()
    info, start = core.probe(src, fp), time.time()
    out = core.export(info, core.merged({}), d, "mkv", ff, fp, threading.Event(), lambda *a: None,
                      preset="ultrafast", crf=30)
    use = resource.getrusage(resource.RUSAGE_CHILDREN)
    print(f"{info['size']/1e9:.2f}GB {info['duration']:.0f}s -> {out.stat().st_size/1e9:.2f}GB, export {time.time()-start:.0f}s, "
          f"peak child RSS {use.ru_maxrss/1024:.0f}MB, total child CPU {use.ru_utime+use.ru_stime:.0f}s, "
          f"out duration {core.probe(out, fp)['duration']:.1f}s")
