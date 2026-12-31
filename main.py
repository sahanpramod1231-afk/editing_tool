import base64, queue, shutil, threading
from pathlib import Path
from tkinter import filedialog, colorchooser, messagebox
import customtkinter as ctk
from PIL import Image, ImageTk
from tkinterdnd2 import TkinterDnD, DND_FILES
from app import core
from app.player import Player

PRESETS, SETTINGS = core.HOME / "presets", core.HOME / "settings.json"
ENCODE = {"ext": ["mkv", "mp4"], "codec": ["libx264", "libx265"], "crf": ["18", "16", "20", "23"],
          "preset": ["medium", "slow", "fast", "veryfast"], "audio": ["copy", "aac", "ac3"]}

class App(ctk.CTk, TkinterDnD.DnDWrapper):
    def __init__(self):
        super().__init__()
        self.TkdndVersion = TkinterDnD._require(self)
        self.title("Rivo Cinema Watermark Studio")
        self.geometry("1280x760")
        self.minsize(1000, 640)
        self.configure(fg_color="#0b1020")
        self.settings = {"default": "default", "ffmpeg": "", "ffprobe": "", **core.read_json(SETTINGS, {})}
        self.jobs, self.current, self.frame, self.boxes, self.cache = [], None, None, {}, {}
        self.selected, self.page, self.busy, self.dirty = "text", "Editor", False, False
        self.msgs, self.cancel, self.player = queue.Queue(), threading.Event(), Player()
        preset, warning = PRESETS / f"{self.settings['default']}.json", None
        try:
            data = core.read_json(preset, None)
            if data is None and (preset.exists() or self.settings["default"] != "default"):
                raise ValueError("file is missing or damaged")
            self.cfg = core.repair(core.validate(data or core.DEFAULT))
        except (ValueError, TypeError) as e:
            self.cfg, warning = core.merged({}), f"WARNING default preset not loaded ({e}). Using built-in settings."
        self.enc = {k: ctk.StringVar(value=v[0]) for k, v in ENCODE.items()}
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        nav = ctk.CTkFrame(self, width=160, fg_color="#080b16")
        nav.grid(row=0, column=0, rowspan=2, sticky="ns")
        ctk.CTkLabel(nav, text="🎬 RIVO CINEMA", font=("", 16, "bold")).pack(padx=12, pady=16)
        for icon, page in (("🏠", "Dashboard"), ("📥", "Import"), ("✏", "Editor"), ("🎞", "Animation"),
                           ("💾", "Presets"), ("📤", "Export"), ("⚙", "Settings")):
            ctk.CTkButton(nav, text=f"{icon}  {page}", anchor="w", fg_color="transparent", hover_color="#2b2766",
                          command=self.pick_movies if page == "Import" else lambda p=page: self.show(p)).pack(fill="x", padx=8, pady=3)
        center = ctk.CTkFrame(self, fg_color="#121728")
        center.grid(row=0, column=1, sticky="nsew", padx=8, pady=8)
        controls = ctk.CTkFrame(center, fg_color="transparent")
        controls.pack(side="bottom", fill="x", padx=8, pady=6)
        self.time, self.volume = ctk.DoubleVar(), ctk.DoubleVar(value=80)
        self.timeline = ctk.CTkSlider(controls, from_=0, to=1, variable=self.time)
        self.timeline.pack(fill="x")
        self.timeline.bind("<ButtonRelease-1>", lambda e: self.seek(self.player.playing))
        self.play = ctk.CTkButton(controls, text="▶ Play", width=90, command=self.toggle_play)
        self.play.pack(side="left")
        self.clock = ctk.CTkLabel(controls, text="Drop a movie or logo here")
        self.clock.pack(side="left", padx=10)
        vol = ctk.CTkSlider(controls, from_=0, to=100, variable=self.volume, width=100)
        vol.pack(side="right")
        vol.bind("<ButtonRelease-1>", lambda e: self.player.playing and self.seek(True))
        ctk.CTkLabel(controls, text="🔊").pack(side="right")
        self.canvas = ctk.CTkCanvas(center, width=480, height=270, bg="black", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, padx=8, pady=8)
        self.canvas.bind("<Configure>", lambda e: self.seek(self.player.playing))
        self.canvas.bind("<Button-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.drag)
        self.canvas.bind("<ButtonRelease-1>", lambda e: self.show(self.page))
        self.right = ctk.CTkScrollableFrame(self, width=290, fg_color="#121728")
        self.right.grid(row=0, column=2, sticky="ns", pady=8, padx=(0, 8))
        bottom = ctk.CTkFrame(self, fg_color="#121728")
        bottom.grid(row=1, column=1, columnspan=2, sticky="ew", padx=8, pady=(0, 8))
        self.row(bottom, ("📤 Export queue", self.start), ("✖ Cancel", self.cancel.set), ("Clear queue", self.clear))
        self.progress = ctk.CTkProgressBar(bottom)
        self.progress.set(0)
        self.progress.pack(fill="x", padx=12)
        self.status = ctk.CTkLabel(bottom, text="Idle")
        self.status.pack()
        self.queue_box = ctk.CTkTextbox(bottom, height=70)
        self.queue_box.pack(fill="x", padx=8)
        self.queue_box.bind("<Button-1>", self.select_job)
        self.log = ctk.CTkTextbox(bottom, height=70)
        self.log.pack(fill="x", padx=8, pady=6)
        self.show("Editor")
        try:
            core.preflight(self.cfg)
            self.tools()
        except (ValueError, RuntimeError) as e:
            warning = f"{warning or ''} WARNING {e}"
        if warning:
            self.say(warning)
        self.drop_target_register(DND_FILES)
        self.dnd_bind("<<Drop>>", lambda e: self.open_files(self.tk.splitlist(e.data)))
        self.after(30, self.poll)

    def row(self, parent, *buttons):
        f = ctk.CTkFrame(parent, fg_color="transparent")
        f.pack(pady=4)
        for text, cmd in buttons:
            ctk.CTkButton(f, text=text, command=cmd, width=100, fg_color="#5146c9").pack(side="left", padx=3)
        return f

    def build_panel(self):
        self.show(self.page)

    def show(self, page):
        self.page = page
        box = self.right
        for w in box.winfo_children():
            w.destroy()
        label = lambda text: ctk.CTkLabel(box, text=text, wraplength=270, justify="left").pack(anchor="w", pady=3)
        label(page.upper())
        if page == "Dashboard":
            i = self.current
            label(f"Default preset: {self.settings['default']}\nMovies queued: {len(self.jobs)}")
            if i:
                label(f"{Path(i['path']).name}\n{i['width']}x{i['height']}, {i['codec']}, {i['fps']} fps\n"
                      f"{i['duration'] / 60:.1f} min, {i['size'] / 1e9:.2f} GB, {i['audio']} audio, {len(i['subs'])} subtitle")
        elif page == "Presets":
            for pair in ((("Save", self.save_preset), ("Load", self.load_preset)),
                         (("Set default", self.set_default), ("Delete", self.delete_preset)),
                         (("Import", self.import_preset), ("Export", self.export_preset))):
                self.row(box, *pair)
        elif page == "Export":
            for key, values in ENCODE.items():
                label(key)
                ctk.CTkOptionMenu(box, values=values, variable=self.enc[key]).pack(fill="x")
            label("Watermarking re-encodes video. Audio is copied unless you pick a codec.")
        elif page == "Settings":
            self.row(box, ("FFmpeg path", lambda: self.set_tool("ffmpeg")), ("FFprobe path", lambda: self.set_tool("ffprobe")))
        else:
            for kind in ("text", "logo"):
                self.layer_controls(box, kind, page == "Animation", label)

    def layer_controls(self, box, kind, animation, label):
        c = self.cfg[kind]
        label(f"━━ {kind.upper()} ━━")
        def switch(key):
            v = ctk.BooleanVar(value=c[key])
            ctk.CTkSwitch(box, text=key, variable=v, command=lambda: self.put(kind, key, v.get())).pack(anchor="w")
        def menu(values, value, command):
            ctk.CTkOptionMenu(box, values=values, variable=ctk.StringVar(value=value), command=command).pack(fill="x", pady=2)
        if animation:
            switch("animate")
            menu(["up", "down"], c["direction"], lambda v: self.put(kind, "direction", v))
            keys = ["speed", "travel", "delay", "offset"]
            label(f"Repeats every {c['travel'] / c['speed'] + c['delay']:.1f} s (travel ÷ speed + delay)")
        elif kind == "text":
            switch("visible")
            entry = ctk.CTkEntry(box)
            entry.insert(0, c["text"])
            entry.pack(fill="x")
            entry.bind("<KeyRelease>", lambda e: self.put(kind, "text", entry.get()))
            menu(sorted(core.families()) or [""], c["family"] or "Default font",
                 lambda v: (self.cfg["text"].update(font=""), self.put(kind, "family", v)))
            switch("bold")
            switch("italic")
            self.row(box, ("Color", lambda: self.pick_color("color")), ("Outline", lambda: self.pick_color("outline_color")))
            keys = ["size", "opacity", "x", "y", "outline", "shadow", "rotation"]
        else:
            switch("visible")
            switch("lock")
            self.row(box, ("Choose logo", self.pick_logo))
            keys = ["size", "height", "opacity", "x", "y"]
        for key in keys:
            text = ctk.CTkLabel(box, text=f"{key}: {c[key]:g}")
            text.pack(anchor="w")
            def change(v, n=key, lb=text):
                lb.configure(text=f"{n}: {v:.3g}")
                self.put(kind, n, round(v, 3))
            s = ctk.CTkSlider(box, from_=core.RANGES[key][0], to=core.RANGES[key][1], command=change)
            s.set(c[key])
            s.pack(fill="x")

    def import_preset(self):
        if not (p := filedialog.askopenfilename(filetypes=[("Preset", "*.json")])):
            return
        try:
            data = core.read_json(p, None)
            cfg = core.validate(data)
            if blob := data.get("logo_data"):
                target = core.HOME / "logos" / (Path(p).stem + Path(cfg["logo"]["path"]).suffix)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(base64.b64decode(blob))
                cfg["logo"]["path"] = str(target)
            core.write_json(PRESETS / Path(p).name, cfg)
            self.cfg = cfg
            self.show(self.page)
            self.draw()
            self.say(f"Imported {Path(p).stem}")
        except (ValueError, TypeError, AttributeError) as e:
            self.say(f"Invalid preset: {e}")

    def export_preset(self):
        if p := filedialog.asksaveasfilename(defaultextension=".json"):
            logo = Path(self.cfg["logo"]["path"])
            extra = {"logo_data": base64.b64encode(logo.read_bytes()).decode()} if logo.is_file() else {}
            core.write_json(p, {**self.cfg, **extra})

    def put(self, kind, key, value):
        self.cfg[kind][key], self.dirty, self.selected = value, True, kind
        self.draw()

    def say(self, text):
        self.log.insert("end", text + "\n")
        self.log.see("end")

    def tools(self):
        return [core.tool(n, self.settings[n]) for n in ("ffmpeg", "ffprobe")]

    def set_tool(self, name):
        if p := filedialog.askopenfilename():
            self.settings[name] = p
            core.write_json(SETTINGS, self.settings)

    def pick_movies(self):
        self.open_files(filedialog.askopenfilenames(filetypes=[("Movies", "*.mkv *.mp4")]))

    def open_files(self, paths):
        for p in map(Path, paths):
            ext = p.suffix.lower()
            try:
                if ext in (".png", ".jpg", ".jpeg", ".webp"):
                    self.set_logo(p)
                elif ext in (".mkv", ".mp4"):
                    info = core.probe(p, self.tools()[1])  # current watermark settings stay as they are
                    info["status"] = "Waiting"
                    self.jobs.append(info)
                    self.open_job(info)
                    for w in core.warnings(info, self.enc["ext"].get(), self.enc["codec"].get()):
                        self.say(f"WARNING {p.name}: {w}")
                else:
                    self.say(f"Unsupported file: {p.name}")
            except Exception as e:
                self.say(f"ERROR {p.name}: {e}")
        self.list_jobs()

    def open_job(self, info):
        self.player.stop()
        self.current, self.frame = info, None
        self.timeline.configure(to=info["duration"])
        self.time.set(0)
        self.seek(False)

    def select_job(self, e):
        n = int(self.queue_box.index(f"@{e.x},{e.y}").split(".")[0]) - 1
        if n < len(self.jobs):
            self.open_job(self.jobs[n])

    def list_jobs(self):
        self.queue_box.delete("1.0", "end")
        self.queue_box.insert("end", "\n".join(
            f"{i['status']:<10} {Path(i['path']).name} | {i['size'] / 1e9:.2f} GB | {i['duration'] / 60:.1f} min | "
            f"{i['width']}x{i['height']}" for i in self.jobs))

    def set_logo(self, src):
        Image.open(src).verify()
        dest = core.HOME / "logos" / Path(src).name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if Path(src).resolve() != dest.resolve():
            shutil.copy2(src, dest)
        self.put("logo", "path", str(dest))

    def pick_logo(self):
        if p := filedialog.askopenfilename(filetypes=[("Images", "*.png *.jpg *.jpeg *.webp")]):
            self.set_logo(p)

    def pick_font(self):
        if p := filedialog.askopenfilename(filetypes=[("Fonts", "*.ttf *.otf")]):
            self.put("text", "font", p)

    def pick_color(self, key):
        if color := colorchooser.askcolor(self.cfg["text"][key])[1]:
            self.put("text", key, color)

    def ask_name(self):
        return Path(ctk.CTkInputDialog(text="Preset name:", title="Preset").get_input() or "").name

    def save_preset(self):
        if name := self.ask_name():
            core.write_json(PRESETS / f"{name}.json", self.cfg)
            self.dirty = False
            self.say(f"Saved preset {name}")

    def load_preset(self):
        if p := filedialog.askopenfilename(initialdir=PRESETS, filetypes=[("Preset", "*.json")]):
            self.cfg, self.dirty = core.validate(core.read_json(p, None)), True
            self.build_panel()
            self.draw()

    def set_default(self):
        if name := self.ask_name():
            core.write_json(PRESETS / f"{name}.json", self.cfg)
            self.settings["default"], self.dirty = name, False
            core.write_json(SETTINGS, self.settings)
            self.say(f"{name} is now the default preset")

    def delete_preset(self):
        if p := filedialog.askopenfilename(title="Delete preset", initialdir=PRESETS, filetypes=[("Preset", "*.json")]):
            Path(p).unlink()

    def seek(self, play):
        if not (i := self.current):
            return
        k = min(max(self.canvas.winfo_width(), 160) / i["width"], max(self.canvas.winfo_height(), 90) / i["height"])
        size = (max(2, int(i["width"] * k) // 2 * 2), max(2, int(i["height"] * k) // 2 * 2))
        try:
            self.player.start(self.tools()[0], i["path"], self.time.get(), size, self.volume.get(), play)
        except (RuntimeError, OSError) as e:
            self.say(f"ERROR {e}")

    def draw(self):
        if self.frame is None:
            return
        img, t, info = self.frame.copy(), self.time.get(), self.current
        W, H = img.size
        ox, oy = (self.canvas.winfo_width() - W) // 2, (self.canvas.winfo_height() - H) // 2
        self.boxes = {}
        for kind in ("logo", "text"):
            c = self.cfg[kind]
            key = (kind, str(c), info["width"], info["height"], W)
            if key not in self.cache:
                if len(self.cache) > 20:
                    self.cache.clear()
                # render at export resolution, then downscale, so preview matches output
                full = core.render(kind, c, info["width"], info["height"])
                k = W / info["width"]
                self.cache[key] = full and (full.resize((max(1, round(full.width * k)), max(1, round(full.height * k)))), full.height)
            if self.cache[key]:
                layer, full_h = self.cache[key]
                x = round(min(max(c["x"] * W - layer.width / 2, 0), max(W - layer.width, 0)))
                y = round(core.y_at(c, t, info["height"], full_h) * H / info["height"])
                img.paste(layer, (x, y), layer)
                self.boxes[kind] = (x + ox, y + oy, x + ox + layer.width, y + oy + layer.height)
        self.photo = ImageTk.PhotoImage(img)
        self.canvas.delete("all")
        self.canvas.create_image(ox, oy, image=self.photo, anchor="nw")
        self.canvas.create_rectangle(ox + W * .05, oy + H * .05, ox + W * .95, oy + H * .95, outline="#555", dash=(4, 4))
        if box := self.boxes.get(self.selected):
            self.canvas.create_rectangle(*box, outline="#8b7cff")
            self.canvas.create_rectangle(box[2] - 5, box[3] - 5, box[2] + 5, box[3] + 5, fill="#8b7cff")
        total = info["duration"]
        self.clock.configure(text=" / ".join(f"{int(s // 3600):02}:{int(s % 3600 // 60):02}:{int(s % 60):02}" for s in (t, total)))

    def press(self, e):
        box = self.boxes.get(self.selected)
        self.resizing = bool(box) and abs(e.x - box[2]) < 9 and abs(e.y - box[3]) < 9
        if not self.resizing:
            hit = [k for k, b in self.boxes.items() if b[0] <= e.x <= b[2] and b[1] <= e.y <= b[3]]
            self.selected = hit[-1] if hit else None
        self.last = (e.x, e.y)
        self.draw()

    def drag(self, e):
        if not self.selected or self.frame is None:
            return
        c, (W, H) = self.cfg[self.selected], self.frame.size
        dx, dy, self.last = e.x - self.last[0], e.y - self.last[1], (e.x, e.y)
        if self.resizing:
            b = self.boxes[self.selected]
            c["size"] = min(.5, max(.01, c["size"] * max(.5, 1 + dx / max(20, b[2] - b[0]))))
            if not c.get("lock", True):
                c["height"] = min(.5, max(.01, c["height"] + dy / H))
        else:
            c["x"] = round(min(1, max(0, c["x"] + dx / W)), 4)
            if not c["animate"]:
                c["y"] = round(min(1, max(0, c["y"] + dy / H)), 4)
        self.dirty = True
        self.draw()

    def toggle_play(self):
        if self.current:
            if self.time.get() >= self.current["duration"] - .1:
                self.time.set(0)
            self.seek(not self.player.playing)



    def clear(self):
        if not self.busy:
            self.player.stop()
            self.jobs.clear()
            self.current = self.frame = None
            self.canvas.delete("all")
            self.list_jobs()

    def start(self):
        if self.busy or not self.jobs or not (folder := filedialog.askdirectory()):
            return
        try:
            ff, fp = self.tools()
            core.preflight(self.cfg)
        except (RuntimeError, ValueError) as e:
            return self.say(str(e))
        self.player.stop()
        jobs, cfg = [j for j in self.jobs if j["status"] != "Done"], core.merged(self.cfg)
        enc = {k: v.get() for k, v in self.enc.items()}
        ext = enc.pop("ext")
        found = [f"{Path(j['path']).name}: {w}" for j in jobs for w in core.warnings(j, ext, enc["codec"])]
        if found and not messagebox.askyesno("Export warnings", "\n\n".join(found[:8]) + "\n\nExport anyway?"):
            return
        self.busy = True
        self.cancel.clear()
        def work():
            for info in jobs:
                name = Path(info["path"]).name
                if self.cancel.is_set():
                    break
                info["status"] = "Encoding"
                self.msgs.put(("log", f"Processing {name}"))
                try:
                    out = core.export(info, cfg, folder, ext, ff, fp, self.cancel,
                                      lambda *a: self.msgs.put(("progress", a)), **enc)
                    self.msgs.put(("log", f"Done: {out}"))
                    info["status"] = "Done"
                except Exception as e:
                    info["status"] = "Failed"
                    self.msgs.put(("log", f"FAILED {name}: {e}"))
            self.msgs.put(("idle", None))
        threading.Thread(target=work).start()

    def poll(self):
        if (latest := self.player.latest) and latest[0] == self.player.gen:
            self.player.latest = None
            self.frame = latest[2].convert("RGBA")
            self.time.set(latest[1])
            self.draw()
        if self.player.error:
            self.say(self.player.error)
            self.player.error = None
        self.play.configure(text="⏸ Pause" if self.player.playing else "▶ Play")
        while not self.msgs.empty():
            kind, data = self.msgs.get()
            if kind == "log":
                self.say(data)
                self.list_jobs()
            elif kind == "idle":
                self.busy = False
                self.list_jobs()
            else:
                frac, speed, eta = data
                self.progress.set(frac)
                self.status.configure(text=f"{frac:.1%} | {speed:g}x | {int(eta // 60)}m {int(eta % 60)}s left")
        self.after(30, self.poll)

    def destroy(self):
        self.cancel.set()
        self.player.stop()
        super().destroy()

if __name__ == "__main__":
    ctk.set_appearance_mode("dark")
    App().mainloop()
