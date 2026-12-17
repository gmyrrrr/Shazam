#!/usr/bin/env python3
"""Identify ambient music with ShazamIO and display synced LRCLIB lyrics in Tk."""

import asyncio
import bisect
import io
import json
import queue
import re
import threading
import time
import tkinter as tk
import urllib.parse
import urllib.request
import wave

SAMPLE_SECONDS = 8
RESYNC_WAIT = 8
STAMP = re.compile(r"\[(\d+):(\d+(?:[.,]\d+)?)\]")


def parse_lrc(lrc):
    rows = []
    for line in lrc.splitlines():
        text = STAMP.sub("", line).strip()
        for m in STAMP.finditer(line):
            rows.append((int(m[1]) * 60 + float(m[2].replace(",", ".")), text))
    return sorted(rows, key=lambda x: x[0])


def field(obj, name, default=None):
    return (
        obj.get(name, default) if isinstance(obj, dict) else getattr(obj, name, default)
    )


def fetch_lyrics(title, artist):
    params = urllib.parse.urlencode({"track_name": title, "artist_name": artist})
    req = urllib.request.Request(
        "https://lrclib.net/api/search?" + params,
        headers={"User-Agent": "PersonalKaraoke/1.0"},
    )
    with urllib.request.urlopen(req, timeout=12) as response:
        records = json.load(response)

    def norm(s):
        return "".join(c for c in s.casefold() if c.isalnum())

    records.sort(
        key=lambda r: (
            norm(r.get("trackName", "")) == norm(title),
            norm(r.get("artistName", "")) == norm(artist),
        ),
        reverse=True,
    )
    for record in records:
        if record.get("syncedLyrics"):
            rows = parse_lrc(record["syncedLyrics"])
            if rows:
                return rows, float(record.get("duration") or 0)
    return [], 0


def capture(sd):
    rate = int(sd.query_devices(kind="input")["default_samplerate"])
    with sd.RawInputStream(samplerate=rate, channels=1, dtype="int16") as stream:
        started = time.monotonic()
        data, overflow = stream.read(rate * SAMPLE_SECONDS)
    if overflow:
        raise RuntimeError("Microphone input overflow. Try again.")
    audio = io.BytesIO()
    with wave.open(audio, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(data))
    return audio.getvalue(), started


async def listen(events, stop):
    import sounddevice as sd
    from shazamio import Shazam

    cache = {}
    misses = 0
    async with Shazam() as shazam:
        while not stop.is_set():
            try:
                events.put(("status", "Listening to microphone…"))
                audio, started = await asyncio.to_thread(capture, sd)
                if stop.is_set():
                    break
                events.put(("status", "Identification…"))
                result = await asyncio.wait_for(shazam.recognize(audio), timeout=25)
                track, matches = field(result, "track"), field(result, "matches", [])
                if not track or not matches or field(matches[0], "offset") is None:
                    misses += 1
                    if misses >= 2:
                        events.put(("clear",))
                    events.put(("status", "No match. Retrying…"))
                else:
                    misses = 0
                    title, artist = field(track, "title"), field(track, "subtitle")
                    offset = float(field(matches[0], "offset"))
                    key = (title, artist)
                    if key not in cache:
                        events.put(("status", "Looking up lyrics…"))
                        rows, duration = await asyncio.to_thread(
                            fetch_lyrics, title, artist
                        )
                        if rows:
                            cache[key] = rows, duration
                    else:
                        rows, duration = cache[key]
                    events.put(("song", key, rows, duration, offset, started))
                    events.put(("status", "Synced" if rows else "No timed lyrics"))
            except Exception as e:
                events.put(("status", f"{type(e).__name__}: {e}"))
            for _ in range(RESYNC_WAIT * 4):
                if stop.is_set():
                    return
                await asyncio.sleep(0.25)


class Karaoke:
    def __init__(self, root):
        self.root = root
        self.events = queue.Queue()
        self.stop = threading.Event()
        self.key = None
        self.rows = []
        self.times = []
        self.duration = 0
        self.anchor = self.offset = self.correction = 0.0
        root.title("Karaoke Live")
        root.geometry("820x440")
        root.minsize(420, 330)
        root.configure(bg="#141419")
        root.attributes("-topmost", True)
        self.title = self.label("KARAOKE LIVE", 25, "#ffffff", True)
        self.title.pack(pady=(23, 3))
        self.artist = self.label("Nearby music", 15, "#a4a4b1")
        self.artist.pack()
        self.previous = self.label("", 20, "#787885")
        self.previous.pack(expand=True, fill="x", padx=24)
        self.current = self.label("Listening…", 30, "#80f5b5", True)
        self.current.pack(expand=True, fill="x", padx=24)
        self.next = self.label("", 20, "#b0b0bc")
        self.next.pack(expand=True, fill="x", padx=24)
        self.clock = self.label("00:00", 13, "#a4a4b1")
        self.clock.pack()
        self.status = self.label("Starting…", 12, "#a4a4b1")
        self.status.pack(pady=4)
        bar = tk.Frame(root, bg="#141419")
        bar.pack(pady=(0, 12))
        tk.Button(bar, text="− 0.5 s", command=lambda: self.adjust(-0.5)).pack(
            side="left"
        )
        tk.Button(bar, text="Reset", command=lambda: self.adjust(0, True)).pack(
            side="left", padx=5
        )
        tk.Button(bar, text="+ 0.5 s", command=lambda: self.adjust(0.5)).pack(
            side="left"
        )
        top = tk.BooleanVar(value=True)
        tk.Checkbutton(
            bar,
            text="Always on top",
            variable=top,
            command=lambda: root.attributes("-topmost", top.get()),
            bg="#141419",
            fg="white",
            selectcolor="#33333a",
        ).pack(side="left", padx=8)
        root.bind("<Configure>", self.resize)
        root.protocol("WM_DELETE_WINDOW", self.close)
        threading.Thread(target=self.worker, daemon=True).start()
        self.tick()

    def label(self, text, size, color, bold=False):
        return tk.Label(
            self.root,
            text=text,
            bg="#141419",
            fg=color,
            font=("Helvetica", size, "bold" if bold else "normal"),
            wraplength=760,
            justify="center",
        )

    def resize(self, event):
        if event.widget is self.root:
            for label in (
                self.title,
                self.artist,
                self.previous,
                self.current,
                self.next,
                self.status,
            ):
                label.configure(wraplength=max(300, event.width - 48))

    def adjust(self, delta, reset=False):
        self.correction = 0 if reset else self.correction + delta

    def close(self):
        self.stop.set()
        self.root.destroy()

    def worker(self):
        try:
            asyncio.run(listen(self.events, self.stop))
        except Exception as e:
            self.events.put(("status", f"{type(e).__name__}: {e}"))

    def tick(self):
        while True:
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                break
            if event[0] == "status":
                self.status.configure(text=event[1])
            elif event[0] == "clear":
                self.key, self.rows, self.times = None, [], []
                self.title.configure(text="KARAOKE LIVE")
                self.artist.configure(text="Nearby music")
            elif event[0] == "song":
                _, key, rows, duration, offset, anchor = event
                if key != self.key:
                    self.correction = 0
                self.key, self.rows, self.duration = key, rows, duration
                self.times = [row[0] for row in rows]
                self.offset, self.anchor = offset, anchor
                self.title.configure(text=key[0])
                self.artist.configure(text=key[1])
        if self.key:
            p = max(0, self.offset + time.monotonic() - self.anchor + self.correction)
            self.clock.configure(
                text=f"{int(p) // 60:02}:{int(p) % 60:02}   |   Offset {self.correction:+.1f} s"
            )
            i = bisect.bisect_right(self.times, p) - 1

            def line(j):
                return self.rows[j][1] if 0 <= j < len(self.rows) else ""

            if not self.rows:
                values = ("", "No synced lyrics available", "")
            elif self.duration and p >= self.duration:
                values = ("", "Waiting for the next track…", "")
            else:
                values = (line(i - 1), line(i) or "♪", line(i + 1))
        else:
            self.clock.configure(text="00:00")
            values = ("", "Listening…", "")
        for widget, value in zip((self.previous, self.current, self.next), values):
            if widget.cget("text") != value:
                widget.configure(text=value)
        self.root.after(75, self.tick)


if __name__ == "__main__":
    Karaoke(tk.Tk())
    tk.mainloop()
