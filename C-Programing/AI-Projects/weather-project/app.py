"""Tkinter UI for the weather forecaster.

Run with:  py -3 app.py

Live conditions come from Open-Meteo (no API key) for the selected city only.
The model is trained on the 18 synthetic rows in forecaster.py, so forecasts
for cities outside that training range are extrapolations - the UI says so.
"""

import math
import queue
import threading
import tkinter as tk
from tkinter import ttk

import forecaster as fc
import world

BG = "#f0f3f8"
CARD = "#ffffff"
BORDER = "#dde3ec"
TEXT = "#1c2430"
MUTED = "#6b7785"
ACCENT = "#2f6fed"
ACCENT_DARK = "#1d4fc4"
WARN = "#b45309"
SOFT = "#5b6675"
FONT = "Segoe UI"

DEFAULTS = {"temp": 23.0, "hum": 50.0, "wind": 10.0}


# --------------------------------------------------------------- advice

def feels_like(t, rh, wind):
    """Wind chill when cold and windy, humidex when warm and humid."""
    if t <= 10.0 and wind > 4.8:
        v = wind ** 0.16
        return 13.12 + 0.6215 * t - 11.37 * v + 0.3965 * t * v
    return t


def wear_advice(feels, wind, wet=False, delta=None):
    """Rule-based clothing advice as a detailed paragraph (max ~5 sentences)."""
    bands = [
        (30, "Very hot", "light, loose, breathable fabrics like cotton or linen are",
         "shorts and a short-sleeve shirt", "a wide-brimmed hat, sunglasses and sunscreen",
         "they shield you from the sun", "pick shaded routes and drink plenty of water"),
        (24, "Warm", "light fabrics are",
         "a T-shirt with shorts or light pants", "sunglasses and sunscreen",
         "the sun will be strong", "keep hydrated, especially in the midday sun"),
        (18, "Mild", "comfortable everyday layers are",
         "a T-shirt with jeans or chinos, plus an optional light layer you can take off",
         None, None, "it is easy-going weather for walking or commuting"),
        (12, "Cool", "a medium layer over a long-sleeve top is",
         "long pants and closed shoes, with a light jacket or hoodie on top",
         None, None, "layers let you adjust as the day warms up or cools down"),
        (5, "Chilly", "a proper jacket over a sweater is",
         "long pants and closed, warm shoes", "a light scarf or beanie",
         "your head and neck lose heat fastest", "keep the outer layer on if you will be outside for long"),
        (-5, "Cold", "a warm winter coat over a thick sweater is",
         "insulated pants or warm trousers and boots", "a hat, gloves and a scarf",
         "your head, hands and neck lose heat fastest", "limit time standing still outdoors"),
        (-15, "Very cold", "an insulated winter coat over a thermal base layer plus fleece is",
         "warm waterproof boots and lined pants", "a heavy hat, thick gloves and a scarf over your face",
 "exposed skin can freeze quickly at this temperature", "watch for frostbite and keep outdoor trips short"),
    ]
    for limit, label, top, bottom, extras, why, tip in bands:
        if feels >= limit:
            break
    else:
        label = "Extreme cold"
        top = "a heavy parka over a thermal base layer plus fleece is"
        bottom = "insulated waterproof boots and lined pants"
        extras = "a toque or balaclava, mittens and a scarf"
        why = "exposed skin can freeze within minutes at this temperature"
        tip = "keep any time outside short and stay dry"

    sentences = [
        f"It currently feels like {feels:.0f} C, which counts as {label.lower()} weather, so {top} the way to go.",
        f"On the bottom half, {bottom} will keep you comfortable.",
    ]
    if extras:
        sentences.append(f"Add {extras}, because {why}.")
    if wind >= 30:
        sentences.append(f"With wind at about {wind:.0f} km/h it will cut through thin fabrics, so choose a windproof outer layer.")
    if delta is not None and abs(delta) >= 5:
        direction = "colder" if delta < 0 else "warmer"
        action = "pack an extra layer for tomorrow" if delta < 0 else "you can dress a little lighter tomorrow"
        sentences.append(f"Tomorrow looks about {abs(delta):.0f} C {direction}, so {action}.")
    sentences.append(tip[0].upper() + tip[1:] + ".")
    return " ".join(sentences[:5])


def describe(t, h, w):
    """Brief, plain-language description of the weather and humidity."""
    if t >= 30:
        temp_txt = f"It is hot ({t:.1f} C)"
    elif t >= 20:
        temp_txt = f"It is warm ({t:.1f} C)"
    elif t >= 12:
        temp_txt = f"It is mild ({t:.1f} C)"
    elif t >= 0:
        temp_txt = f"It is cool ({t:.1f} C)"
    elif t >= -15:
        temp_txt = f"It is cold ({t:.1f} C)"
    else:
        temp_txt = f"It is extremely cold ({t:.1f} C)"

    if h >= 85:
        hum_txt = f"humidity is very high ({h:.0f}%) - the air feels muggy and damp"
    elif h >= 65:
        hum_txt = f"humidity is high ({h:.0f}%) - the air feels a little heavy"
    elif h >= 40:
        hum_txt = f"humidity is comfortable ({h:.0f}%)"
    else:
        hum_txt = f"humidity is low ({h:.0f}%) - the air feels dry"

    if w >= 40:
        wind_txt = f"and it is very windy ({w:.0f} km/h)."
    elif w >= 20:
        wind_txt = f"and it is breezy ({w:.0f} km/h)."
    else:
        wind_txt = f"and winds are light ({w:.0f} km/h)."

    return f"{temp_txt}, {hum_txt}, {wind_txt}"


class App:
    def __init__(self, root):
        self.root = root
        root.title("Weather Forecaster")
        root.geometry("1040x760")
        root.minsize(960, 680)
        root.configure(bg=BG)

        try:
            ttk.Style().theme_use("vista")
        except tk.TclError:
            pass

        self.model, self.train_rows, self.val_rows = fc.build()
        self._busy = False
        self._results = queue.Queue()

        root.columnconfigure(0, weight=1)
        root.rowconfigure(1, weight=1)

        self._build_header()
        self._build_body()
        self._build_footer()
        self.refresh()
        self._poll()

    # ------------------------------------------------------------------ UI

    def _card(self, parent, title=None):
        """A white rounded-feel card; optional section title with accent bar."""
        card = tk.Frame(parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        if title:
            bar = tk.Frame(card, bg=ACCENT, width=3)
            bar.pack(side="left", fill="y", padx=(10, 0), pady=12)
            tk.Label(card, text=title, bg=CARD, fg=TEXT,
                     font=(FONT, 12, "bold")).pack(anchor="w", padx=(8, 16), pady=(14, 8))
        return card

    def _build_header(self):
        head = tk.Frame(self.root, bg=BG)
        head.grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 10))
        tk.Label(head, text="Weather Forecaster", bg=BG, fg=TEXT,
                 font=(FONT, 22, "bold")).pack(anchor="w")
        tk.Label(head, text="Linear regression on today's conditions, predicting tomorrow's change",
                 bg=BG, fg=MUTED, font=(FONT, 10)).pack(anchor="w", pady=(2, 0))

    def _build_body(self):
        body = tk.Frame(self.root, bg=BG)
        body.grid(row=1, column=0, sticky="nsew", padx=24)
        body.columnconfigure(0, weight=1, uniform="col")
        body.columnconfigure(1, weight=1, uniform="col")
        body.rowconfigure(0, weight=1)

        # Left card: city picker + live conditions + description
        left = self._card(body, "Today's conditions")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        picker = tk.Frame(left, bg=CARD)
        picker.pack(fill="x", padx=20, pady=(0, 8))
        self.city_var = tk.StringVar(value=world.LABELS[0])
        ttk.Combobox(picker, textvariable=self.city_var, values=world.LABELS,
                     state="readonly", width=30).pack(side="left")
        self.fetch_btn = ttk.Button(picker, text="Fetch live", command=self.fetch_live)
        self.fetch_btn.pack(side="left", padx=(8, 0))

        # Live readout: only the selected city's current temperature.
        self.live_label = tk.Label(left, text="Select a city and press Fetch live",
                                   bg=CARD, fg=ACCENT_DARK, font=(FONT, 17, "bold"))
        self.live_label.pack(anchor="w", padx=20, pady=(4, 0))
        self.status = tk.Label(left, text="", bg=CARD, fg=MUTED, font=(FONT, 8))
        self.status.pack(anchor="w", padx=20, pady=(0, 8))

        tk.Label(left, text="Description", bg=CARD, fg=SOFT,
                 font=(FONT, 9, "bold")).pack(anchor="w", padx=20, pady=(10, 2))
        self.desc_label = tk.Label(left, text="", bg=CARD, fg=TEXT, font=(FONT, 10),
                                   wraplength=420, justify="left")
        self.desc_label.pack(anchor="w", padx=20, pady=(0, 12))

        tk.Label(left, text="What to wear", bg=CARD, fg=SOFT,
                 font=(FONT, 9, "bold")).pack(anchor="w", padx=20, pady=(8, 2))
        self.wear_label = tk.Label(left, text="", bg="#f6f8fc", fg=TEXT, font=(FONT, 10),
                                   wraplength=420, justify="left",
                                   highlightbackground=BORDER, highlightthickness=1,
                                   padx=10, pady=8)
        self.wear_label.pack(anchor="w", padx=20, pady=(0, 16), fill="x")

        # Right card: tomorrow's forecast
        right = self._card(body, "Tomorrow")
        right.grid(row=0, column=1, sticky="nsew", padx=(10, 0))

        self.result_label = tk.Label(right, text="--", bg=CARD, fg=ACCENT_DARK,
                                     font=(FONT, 52, "bold"))
        self.result_label.pack(anchor="w", padx=20, pady=(8, 0))

        self.band_label = tk.Label(right, text="", bg=CARD, fg=MUTED, font=(FONT, 10))
        self.band_label.pack(anchor="w", padx=20)

        self.delta_label = tk.Label(right, text="", bg=CARD, fg=TEXT, font=(FONT, 11))
        self.delta_label.pack(anchor="w", padx=20, pady=(10, 0))

        self.warn_label = tk.Label(right, text="", bg=CARD, fg=WARN, font=(FONT, 9),
                                   wraplength=380, justify="left")
        self.warn_label.pack(anchor="w", padx=20, pady=(8, 0))

        tk.Label(right, text="95% band from validation residuals", bg=CARD, fg=MUTED,
                 font=(FONT, 8)).pack(anchor="w", padx=20, pady=(14, 16), side="bottom")

    def _build_footer(self):
        foot = tk.Frame(self.root, bg=BG)
        foot.grid(row=2, column=0, sticky="ew", padx=24, pady=(16, 20))
        foot.columnconfigure(0, weight=3)
        foot.columnconfigure(1, weight=2)

        acc = self._card(foot, "Accuracy")
        acc.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        ttk.Style().configure("Acc.Treeview", rowheight=24, font=(FONT, 10))
        tv = ttk.Treeview(acc, columns=("set", "mae", "rmse", "skill"),
                          show="headings", height=2, style="Acc.Treeview")
        for col, text, width, anchor in (("set", "set", 110, "w"), ("mae", "MAE", 80, "e"),
                                         ("rmse", "RMSE", 80, "e"), ("skill", "skill", 90, "e")):
            tv.heading(col, text=text)
            tv.column(col, width=width, anchor=anchor)
        tv.pack(fill="x", padx=20, pady=(0, 14))
        for rows, name in ((self.train_rows, "train"), (self.val_rows, "validation")):
            r = fc.evaluate(self.model, rows, name)
            tv.insert("", "end", values=(r["name"], f"{r['mae']:.2f}",
                                         f"{r['rmse']:.2f}", f"{r['skill']:+.1f}%"))

        weights = self._card(foot, "Weights")
        weights.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        grid = tk.Frame(weights, bg=CARD)
        grid.pack(fill="x", padx=20, pady=(0, 14))
        grid.columnconfigure(1, weight=1)
        for i, (name, val) in enumerate(zip(fc.FEATURE_NAMES, self.model.w)):
            tk.Label(grid, text=name, bg=CARD, fg=MUTED,
                     font=(FONT, 9)).grid(row=i, column=0, sticky="w")
            tk.Label(grid, text=f"{val:+.3f}", bg=CARD, fg=TEXT,
                     font=(FONT, 9, "bold")).grid(row=i, column=1, sticky="e", padx=(12, 0))

    # ------------------------------------------------------------ live fetch

    def fetch_live(self):
        if self._busy:
            return
        label = self.city_var.get()
        self._busy = True
        self.fetch_btn.state(["disabled"])
        self.status.config(text=f"Fetching {label}...", fg=MUTED)

        # The worker only touches the queue. Tk widgets are updated by _poll on
        # the main thread, because calling Tk from a worker thread is unsafe.
        def work():
            try:
                self._results.put((label, world.fetch_city(label), None))
            except RuntimeError as e:
                self._results.put((label, None, str(e)))

        threading.Thread(target=work, daemon=True).start()

    def _poll(self):
        try:
            while True:
                label, result, error = self._results.get_nowait()
                self._apply_live(label, result, error)
        except queue.Empty:
            pass
        self.root.after(80, self._poll)

    def _apply_live(self, label, result, error):
        self._busy = False
        self.fetch_btn.state(["!disabled"])
        if error:
            self.status.config(text=f"{label}: {error}", fg=WARN)
            return
        # Only the selected city's conditions are shown, with advice for them.
        self.current = {
            "temp": result["temperature"],
            "hum": result["humidity"],
            "wind": result["wind"],
        }
        stamp = result["time"].replace("T", " ")
        self.live_label.config(text=f"Now in {label.split(',')[0]}: "
                                    f"{result['temperature']:.1f} C, "
                                    f"{result['humidity']:.0f}% humidity")
        self.status.config(text=f"live at {stamp}", fg=MUTED)
        self.refresh()

    # -------------------------------------------------------------- refresh

    def refresh(self, *_):
        if not hasattr(self, "result_label"):
            return

        # Conditions: live values if fetched, otherwise the defaults.
        cur = getattr(self, "current", DEFAULTS)
        t, h, w = cur["temp"], cur["hum"], cur["wind"]
        self.desc_label.config(text=describe(t, h, w))

        pred = self.model.forecast(t, h, w)
        band = 1.96 * self.model.residual_std
        self.result_label.config(text=f"{pred:.1f} C")
        self.band_label.config(text=f"+/- {band:.1f} C")
        self.delta_label.config(text=f"{pred - t:+.1f} C vs today")

        in_range = fc.TRAIN_MIN <= t <= fc.TRAIN_MAX
        self.warn_label.config(
            text="" if in_range else
            f"Outside the {fc.TRAIN_MIN:.0f}-{fc.TRAIN_MAX:.0f} C range this model "
            f"was trained on - treat as extrapolation.")

        # Clothing advice: use "feels like"; mention tomorrow's change only in range.
        feels = feels_like(t, h, w)
        delta = (pred - t) if in_range else None
        self.wear_label.config(text=wear_advice(feels, w, delta=delta))


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
