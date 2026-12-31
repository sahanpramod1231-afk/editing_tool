"""Video frames piped from FFmpeg, audio from ffplay, paced by the wall clock."""
import shutil, subprocess, threading, time
from pathlib import Path
from PIL import Image

NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

def find_ffplay(ffmpeg):
    beside = Path(ffmpeg).with_name("ffplay" + Path(ffmpeg).suffix)
    return str(beside) if beside.is_file() else shutil.which("ffplay")

class Player:
    FPS = 24
    def __init__(self):
        self.procs, self.gen, self.latest, self.playing, self.error = [], 0, None, False, None

    def stop(self):
        self.gen += 1
        self.playing = False
        for p in self.procs:
            p.kill()
        self.procs = []

    def start(self, ffmpeg, path, t, size, volume=80, play=True):
        self.stop()
        self.playing = play
        cmd = [ffmpeg, "-v", "error", "-nostdin", "-ss", str(t), "-i", path, "-an", "-sn",
               "-vf", f"scale={size[0]}:{size[1]}" + (f",fps={self.FPS}" if play else ""),
               *([] if play else ["-frames:v", "1"]), "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
        video = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=NOWIN)
        self.procs.append(video)
        threading.Thread(target=self.read, args=(video, self.gen, ffmpeg, path, t, size, volume, play), daemon=True).start()

    def read(self, proc, gen, ffmpeg, path, t, size, volume, play):
        clock, n = None, 0
        while gen == self.gen:
            raw = proc.stdout.read(size[0] * size[1] * 3)
            if len(raw) < size[0] * size[1] * 3:
                break
            if clock is None:
                clock = time.monotonic()
                ffplay = find_ffplay(ffmpeg)
                if play and not ffplay:
                    self.error = "ffplay not found: preview has no sound. Export is not affected."
                if play and ffplay and volume and gen == self.gen:
                    self.procs.append(subprocess.Popen(
                        [ffplay, "-nodisp", "-autoexit", "-loglevel", "quiet", "-vn", "-volume", str(int(volume)),
                         "-ss", str(t), path], stdin=subprocess.DEVNULL, creationflags=NOWIN))
            wait = clock + n / self.FPS - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            if wait > -0.1 and gen == self.gen:  # drop late frames on slow machines
                self.latest = (gen, t + n / self.FPS, Image.frombytes("RGB", size, raw))
            n += 1
        if gen == self.gen:
            self.playing = False
            if clock is None:
                self.error = "No preview frame: unsupported codec or damaged video."
