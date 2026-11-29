"""Tkinter UI for the weather forecaster.

Run with:  py -3 app.py

Live conditions come from Open-Meteo (no API key) for the selected city only.
The model is trained on the 18 synthetic rows in forecaster.py, so forecasts
for cities outside that training range are extrapolations - the UI says so.
"""

import queue
import threading
import tkinter as tk
from tkinter import ttk

import forecaster as fc
import world

BG = "#eef1f5"
CARD = "#ffffff"
BORDER = "#d7dde5"
TEXT = "#1c2430"
MUTED = "#6b7785"
ACCENT = "#2f6fed"
WARN = "#b45309"
FONT = "Segoe UI"

DEFAULTS = {"temp": 23.0, "hum": 50.0, "wind": 10.0}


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
        root.geometry("980x700")
        root.minsize(900, 620)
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

    def _card(self, parent):
        return tk.Frame(parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1)

    def _build_header(self):
        head = tk.Frame(self.root, bg=BG)
        head.grid(row=0, column=0, sticky="ew", padx=20, pady=(18, 8))
        tk.Label(head, text="Weather Forecaster", bg=BG, fg=TEXT,
                 font=(FONT, 20, "bold")).pack(anchor="w")
        tk.Label(head, text="Linear regression on today's conditions, predicting tomorrow's change",
                 bg=BG, fg=MUTED, font=(FONT, 10)).pack(anchor="w", pady=(2, 0))

    def _build_body(self):
        body = tk.Frame(self.root, bg=BG)
        body.grid(row=1, column=0, sticky="nsew", padx=20)
        body.columnconfigure(0, weight=1, uniform="col")
        body.columnconfigure(1, weight=1, uniform="col")
        body.rowconfigure(0, weight=1)

        # Left card: city picker + live conditions + description
        left = self._card(body)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        tk.Label(left, text="Today's conditions", bg=CARD, fg=TEXT,
                 font=(FONT, 12, "bold")).pack(anchor="w", padx=16, pady=(14, 8))

        picker = tk.Frame(left, bg=CARD)
        picker.pack(fill="x", padx=16, pady=(0, 8))
        self.city_var = tk.StringVar(value=world.LABELS[0])
        ttk.Combobox(picker, textvariable=self.city_var, values=world.LABELS,
                     state="readonly", width=30).pack(side="left")
        self.fetch_btn = ttk.Button(picker, text="Fetch live", command=self.fetch_live)
        self.fetch_btn.pack(side="left", padx=(8, 0))

        # Live readout: only the selected city's current temperature.
        self.live_label = tk.Label(left, text="Select a city and press Fetch live",
                                   bg=CARD, fg=ACCENT, font=(FONT, 18, "bold"))
        self.live_label.pack(anchor="w", padx=16, pady=(4, 0))
        self.status = tk.Label(left, text="", bg=CARD, fg=MUTED, font=(FONT, 8))
        self.status.pack(anchor="w", padx=16, pady=(0, 8))

        tk.Label(left, text="Description", bg=CARD, fg=TEXT,
                 font=(FONT, 10, "bold")).pack(anchor="w", padx=16, pady=(10, 2))
        self.desc_label = tk.Label(left, text="", bg=CARD, fg=TEXT, font=(FONT, 10),
                                   wraplength=400, justify="left")
        self.desc_label.pack(anchor="w", padx=16, pady=(0, 16))

        # Right card: tomorrow's forecast
        right = self._card(body)
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        tk.Label(right, text="Tomorrow", bg=CARD, fg=TEXT,
                 font=(FONT, 12, "bold")).pack(anchor="w", padx=16, pady=(14, 0))

        self.result_label = tk.Label(right, text="--", bg=CARD, fg=ACCENT,
                                     font=(FONT, 46, "bold"))
        self.result_label.pack(anchor="w", padx=16, pady=(6, 0))

        self.band_label = tk.Label(right, text="", bg=CARD, fg=MUTED, font=(FONT, 10))
        self.band_label.pack(anchor="w", padx=16)

        self.delta_label = tk.Label(right, text="", bg=CARD, fg=TEXT, font=(FONT, 11))
        self.delta_label.pack(anchor="w", padx=16, pady=(10, 0))

        self.warn_label = tk.Label(right, text="", bg=CARD, fg=WARN, font=(FONT, 9),
                                   wraplength=380, justify="left")
        self.warn_label.pack(anchor="w", padx=16, pady=(8, 0))

        tk.Label(right, text="95% band from validation residuals", bg=CARD, fg=MUTED,
                 font=(FONT, 8)).pack(anchor="w", padx=16, pady=(14, 16), side="bottom")

    def _build_footer(self):
        foot = tk.Frame(self.root, bg=BG)
        foot.grid(row=2, column=0, sticky="ew", padx=20, pady=(16, 18))
        foot.columnconfigure(0, weight=3)
        foot.columnconfigure(1, weight=2)

        acc = self._card(foot)
        acc.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        tk.Label(acc, text="Accuracy", bg=CARD, fg=TEXT,
                 font=(FONT, 12, "bold")).pack(anchor="w", padx=16, pady=(12, 6))

        ttk.Style().configure("Acc.Treeview", rowheight=24, font=(FONT, 10))
        tv = ttk.Treeview(acc, columns=("set", "mae", "rmse", "skill"),
                          show="headings", height=2, style="Acc.Treeview")
        for col, text, width, anchor in (("set", "set", 110, "w"), ("mae", "MAE", 80, "e"),
                                         ("rmse", "RMSE", 80, "e"), ("skill", "skill", 90, "e")):
            tv.heading(col, text=text)
            tv.column(col, width=width, anchor=anchor)
        tv.pack(fill="x", padx=16, pady=(0, 14))
        for rows, name in ((self.train_rows, "train"), (self.val_rows, "validation")):
            r = fc.evaluate(self.model, rows, name)
            tv.insert("", "end", values=(r["name"], f"{r['mae']:.2f}",
                                         f"{r['rmse']:.2f}", f"{r['skill']:+.1f}%"))

        weights = self._card(foot)
        weights.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        tk.Label(weights, text="Weights", bg=CARD, fg=TEXT,
                 font=(FONT, 12, "bold")).pack(anchor="w", padx=16, pady=(12, 6))
        grid = tk.Frame(weights, bg=CARD)
        grid.pack(fill="x", padx=16, pady=(0, 14))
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
        # Only the selected city's conditions are shown, with a brief description.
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

        if t < fc.TRAIN_MIN or t > fc.TRAIN_MAX:
            self.warn_label.config(
                text=f"Outside the {fc.TRAIN_MIN:.0f}-{fc.TRAIN_MAX:.0f} C range this model "
                     f"was trained on - treat as extrapolation.")
        else:
            self.warn_label.config(text="")


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
