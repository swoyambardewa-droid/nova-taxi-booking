"""Street map (tkinter + Pillow). OpenStreetMap tiles are cached in map_cache/.
Click = pickup (A), click again = drop-off (B). Drag to move, wheel to zoom."""
import io
import math
import os
import queue
import threading
import time
import urllib.request
import tkinter as tk

from PIL import Image, ImageTk

TILE = 256
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "map_cache")
URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
KATHMANDU = (27.7172, 85.3240)
ROAD_FACTOR = 1.3  # straight-line distance -> rough road distance


def to_world(lat, lon, z):
    n = TILE * 2 ** z
    s = math.sin(math.radians(lat))
    return ((lon + 180) / 360 * n,
            (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n)


def to_latlon(x, y, z):
    n = TILE * 2 ** z
    return (math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n)))),
            x / n * 360 - 180)


def distance_km(a, b):
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dlat, dlon = p2 - p1, math.radians(b[1] - a[1])
    h = math.sin(dlat / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlon / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


class MapView(tk.Canvas):
    def __init__(self, master, on_change=None, width=480, height=520):
        super().__init__(master, width=width, height=height, bg="#E5E3DF",
                         highlightthickness=1, highlightbackground="#D9DEE7")
        self.on_change = on_change
        self.zoom = 13
        self.cx, self.cy = to_world(*KATHMANDU, self.zoom)  # centre in world pixels
        self.pickup = self.drop = None
        self.tiles, self.pending, self.failed = {}, set(), {}
        self.inbox = queue.Queue()
        self.start = self.last = None
        self.moved = False
        self.last_retry = time.time()

        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<ButtonPress-1>", self.press)
        self.bind("<B1-Motion>", self.drag)
        self.bind("<ButtonRelease-1>", self.release)
        self.bind("<MouseWheel>",
                  lambda e: self.zoom_at(e.x, e.y, 1 if e.delta > 0 else -1))
        self.bind("<Button-4>", lambda e: self.zoom_at(e.x, e.y, 1))
        self.bind("<Button-5>", lambda e: self.zoom_at(e.x, e.y, -1))

        for i, (text, step) in enumerate((("+", 1), ("\u2212", -1))):
            tk.Button(
                self, text=text, width=2, relief="flat", bg="white", fg="#0B1F3A",
                font=("Segoe UI", 12, "bold"),
                command=lambda s=step: self.zoom_at(
                    self.winfo_width() // 2, self.winfo_height() // 2, s),
            ).place(relx=1.0, x=-10, y=10 + i * 36, anchor="ne")

        self.poll_job = self.after(150, self.poll)

    def destroy(self):
        try:
            self.after_cancel(self.poll_job)
        except Exception:
            pass
        super().destroy()

    # ---------------------------------------------------------- public
    def km(self):
        if self.pickup and self.drop:
            return distance_km(self.pickup, self.drop) * ROAD_FACTOR
        return None

    def clear(self):
        self.pickup = self.drop = None
        self.redraw()

    # ---------------------------------------------------------- mouse
    def press(self, e):
        self.start = self.last = (e.x, e.y)
        self.moved = False

    def drag(self, e):
        if self.start is None:
            return
        if abs(e.x - self.start[0]) + abs(e.y - self.start[1]) > 4:
            self.moved = True
        if self.moved:
            self.cx -= e.x - self.last[0]
            self.cy -= e.y - self.last[1]
            self.last = (e.x, e.y)
            self.redraw()

    def release(self, e):
        if self.start and not self.moved:
            self.pick(e.x, e.y)
        self.start = None

    def pick(self, x, y):
        w, h = self.winfo_width(), self.winfo_height()
        point = to_latlon(self.cx + x - w / 2, self.cy + y - h / 2, self.zoom)
        if self.pickup is None or self.drop is not None:
            self.pickup, self.drop = point, None
        else:
            self.drop = point
        self.redraw()
        if self.on_change:
            self.on_change(self.pickup, self.drop, self.km())

    def zoom_at(self, x, y, step):
        z = self.zoom + step
        if not 3 <= z <= 18:
            return
        w, h = self.winfo_width(), self.winfo_height()
        lat, lon = to_latlon(self.cx + x - w / 2, self.cy + y - h / 2, self.zoom)
        self.zoom = z
        wx, wy = to_world(lat, lon, z)
        self.cx, self.cy = wx - (x - w / 2), wy - (y - h / 2)
        self.redraw()

    # ---------------------------------------------------------- tiles
    def fetch(self, key):
        self.pending.add(key)
        threading.Thread(target=self.worker, args=(key,), daemon=True).start()

    def worker(self, key):
        z, x, y = key
        path = os.path.join(CACHE, f"{z}_{x}_{y}.png")
        try:
            if os.path.exists(path):
                with open(path, "rb") as f:
                    data = f.read()
            else:
                req = urllib.request.Request(
                    URL.format(z=z, x=x, y=y),
                    headers={"User-Agent": "NovaTaxiStudentProject/1.0"})
                with urllib.request.urlopen(req, timeout=8) as r:
                    data = r.read()
                os.makedirs(CACHE, exist_ok=True)
                with open(path, "wb") as f:
                    f.write(data)
        except Exception:
            data = None
        self.inbox.put((key, data))

    def poll(self):
        got = False
        while not self.inbox.empty():
            key, data = self.inbox.get()
            self.pending.discard(key)
            try:
                img = Image.open(io.BytesIO(data)).convert("RGB")
                self.tiles[key] = ImageTk.PhotoImage(img)
                self.failed.pop(key, None)
            except Exception:
                self.failed[key] = time.time()
                try:  # remove a broken cached file
                    os.remove(os.path.join(CACHE, f"{key[0]}_{key[1]}_{key[2]}.png"))
                except OSError:
                    pass
            got = True
        if got or (self.failed and time.time() - self.last_retry > 6):
            self.last_retry = time.time()
            self.redraw()
        self.poll_job = self.after(150, self.poll)

    # ---------------------------------------------------------- drawing
    def screen(self, p):
        wx, wy = to_world(p[0], p[1], self.zoom)
        return (wx - self.cx + self.winfo_width() / 2,
                wy - self.cy + self.winfo_height() / 2)

    def pin(self, p, text, color):
        x, y = self.screen(p)
        self.create_oval(x - 14, y - 14, x + 14, y + 14, fill=color,
                         outline="white", width=3)
        self.create_text(x, y, text=text, fill="white", font=("Segoe UI", 11, "bold"))

    def redraw(self):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 10 or h < 10:
            return
        self.delete("all")
        z, n = self.zoom, 2 ** self.zoom
        left, top = self.cx - w / 2, self.cy - h / 2
        need = set()
        for tx in range(int(left // TILE), int((left + w) // TILE) + 1):
            for ty in range(int(top // TILE), int((top + h) // TILE) + 1):
                if not 0 <= ty < n:
                    continue
                key = (z, tx % n, ty)
                need.add(key)
                if key in self.tiles:
                    self.create_image(tx * TILE - left, ty * TILE - top,
                                      image=self.tiles[key], anchor="nw")
                elif key not in self.pending and time.time() - self.failed.get(key, 0) > 6:
                    self.fetch(key)
        if len(self.tiles) > 150:  # keep memory small
            self.tiles = {k: v for k, v in self.tiles.items() if k in need}

        if self.failed and not any(k in self.tiles for k in need):
            self.create_text(w / 2, h / 2, fill="#6B7280", justify="center",
                             font=("Segoe UI", 11, "bold"),
                             text="Map can't load.\nCheck your internet / Wi-Fi login.")

        if self.pickup and self.drop:
            a, b = self.screen(self.pickup), self.screen(self.drop)
            self.create_line(*a, *b, fill="#0B1F3A", width=3, dash=(6, 4))
        if self.pickup:
            self.pin(self.pickup, "A", "#12805C")
        if self.drop:
            self.pin(self.drop, "B", "#D92D20")

        hint = ("Click the map to set pickup (A)" if not self.pickup else
                "Click again to set drop-off (B)" if not self.drop else
                "Click to start a new route")
        t = self.create_text(16, 14, text=hint, anchor="nw", fill="#0B1F3A",
                             font=("Segoe UI", 10, "bold"))
        x1, y1, x2, y2 = self.bbox(t)
        r = self.create_rectangle(x1 - 6, y1 - 4, x2 + 6, y2 + 4,
                                  fill="white", outline="#D9DEE7")
        self.tag_raise(t, r)
        self.create_text(w - 6, h - 4, text="\u00a9 OpenStreetMap contributors",
                         anchor="se", fill="#444", font=("Segoe UI", 8))