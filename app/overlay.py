"""
Overlay über dem Spiel: kleines, immer obenliegendes, durchklickbares Fenster mit Kill-Zahlen.

Läuft in einem eigenen Thread mit tkinter. Alle Daten holt es über get_data() aus dem Tracker.
Hinweis: Über einem Spiel im exklusiven Vollbild kann Windows kein Fenster anzeigen.
Dafür im Spiel „Randloses Fenster“ (Borderless) einstellen.
"""
import ctypes, sys, threading, time

POSITIONS = ("tl", "tc", "tr", "ml", "mr", "bl", "bc", "br")

BG, LINE, TEXT, MUTED = "#101511", "#3b4a3d", "#e8efe6", "#93a191"
GOLD, DIA, RARE, OK = "#ffc928", "#5ee0ff", "#c792ff", "#7be07b"


def _win32():
    return sys.platform == "win32"


class Overlay:
    def __init__(self, get_data):
        self.get_data = get_data   # -> dict oder None
        self.root = None
        self.hwnd = None
        self.layout_key = None
        self.visible = None

    # ---------------------------------------------------------------- Windows-Helfer
    def _setup_window_styles(self):
        if not _win32():
            return
        u = ctypes.windll.user32
        self.hwnd = u.GetParent(self.root.winfo_id()) or self.root.winfo_id()
        GWL_EXSTYLE = -20
        WS_EX_LAYERED, WS_EX_TRANSPARENT = 0x80000, 0x20
        WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE, WS_EX_TOPMOST = 0x80, 0x8000000, 0x8
        get = getattr(u, "GetWindowLongPtrW", u.GetWindowLongW)
        set_ = getattr(u, "SetWindowLongPtrW", u.SetWindowLongW)
        get.restype = set_.restype = ctypes.c_ssize_t
        get.argtypes = [ctypes.c_void_p, ctypes.c_int]
        set_.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
        style = get(self.hwnd, GWL_EXSTYLE)
        set_(self.hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW
             | WS_EX_NOACTIVATE | WS_EX_TOPMOST)

    def _keep_on_top(self):
        if self.hwnd and _win32():
            HWND_TOPMOST, SWP_NOMOVE, SWP_NOSIZE, SWP_NOACTIVATE = -1, 0x2, 0x1, 0x10
            ctypes.windll.user32.SetWindowPos(self.hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                                              SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)

    @staticmethod
    def _game_in_foreground():
        if not _win32():
            return True
        u = ctypes.windll.user32
        h = u.GetForegroundWindow()
        buf = ctypes.create_unicode_buffer(256)
        u.GetWindowTextW(h, buf, 256)
        return "thehunter" in buf.value.lower()

    # ---------------------------------------------------------------- Aufbau
    def _build(self, scale):
        import tkinter as tk
        for w in self.root.winfo_children():
            w.destroy()
        f = lambda size, bold=False: ("Segoe UI", max(7, round(size * scale)), "bold" if bold else "normal")
        pad = max(4, round(10 * scale))
        box = tk.Frame(self.root, bg=BG, highlightthickness=1, highlightbackground=LINE, padx=pad, pady=round(pad * .7))
        box.pack()
        self.w = {}
        self.w["title"] = tk.Label(box, bg=BG, fg=GOLD, font=f(10, True), anchor="w")
        self.w["title"].grid(row=0, column=0, sticky="w")
        # Werte: Symbol direkt neben der Zahl (farbige Emoji wie in der App)
        row = tk.Frame(box, bg=BG)
        row.grid(row=1, column=0, sticky="w", pady=(round(2 * scale), 0))
        sym = ("Segoe UI Emoji", max(7, round(13 * scale)))
        cells = [("total", "🎯", TEXT), ("session", "⏱️", OK), ("dia", "💎", DIA), ("rare", "✨", RARE)]
        for i, (key, icon, col) in enumerate(cells):
            tk.Label(row, text=icon, bg=BG, fg=col, font=sym).pack(side="left", padx=(0 if i == 0 else round(16 * scale), round(4 * scale)))
            v = tk.Label(row, bg=BG, fg=col, font=f(18, True))
            v.pack(side="left")
            self.w[key] = v
        self.w["sub"] = tk.Label(box, bg=BG, fg=MUTED, font=f(8), anchor="w")
        self.w["sub"].grid(row=2, column=0, sticky="w", pady=(round(2 * scale), 0))

    def _place(self, pos, margin):
        self.root.update_idletasks()
        w, h = self.root.winfo_reqwidth(), self.root.winfo_reqheight()
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        x = {"l": margin, "c": (sw - w) // 2, "r": sw - w - margin}[pos[1]]
        y = {"t": margin, "m": (sh - h) // 2, "b": sh - h - margin}[pos[0]]
        self.root.geometry(f"+{x}+{y}")

    # ---------------------------------------------------------------- Schleife
    def _tick(self):
        try:
            d = self.get_data()
        except Exception:
            d = None
        st = (d or {}).get("settings", {})
        enabled = bool(st.get("overlay"))
        preview = d and d.get("preview")
        show = bool(d) and (preview or (enabled and (not st.get("overlayOnlyGame", True) or self._game_in_foreground())))
        if d and show:
            scale = max(.6, min(2.5, float(st.get("overlayScale", 1) or 1)))
            pos = st.get("overlayPos") if st.get("overlayPos") in POSITIONS else "tr"
            margin = int(st.get("overlayMargin", 24) or 0)
            if self.layout_key is None or self.layout_key[0] != scale:
                self._build(scale)
            fmt = lambda n: f"{n:,}".replace(",", ".")
            self.w["title"].config(text=d["title"])
            self.w["total"].config(text=fmt(d["total"]))
            self.w["session"].config(text=fmt(d["session"]))
            self.w["dia"].config(text=fmt(d["dia"]) + (f" +{d['diaS']}" if d["diaS"] else ""))
            self.w["rare"].config(text=fmt(d["rare"]) + (f" +{d['rareS']}" if d["rareS"] else ""))
            self.w["sub"].config(text=d["sub"])
            key = (scale, pos, margin, d["title"], d["total"], d["session"], d["dia"], d["rare"], d["sub"], d["diaS"], d["rareS"])
            if key != self.layout_key:
                self._place(pos, margin)
                self.layout_key = key
            self.root.attributes("-alpha", max(.3, min(1.0, float(st.get("overlayOpacity", .9) or .9))))
            self._keep_on_top()
        elif self.visible is not False:
            self.root.attributes("-alpha", 0.0)   # unsichtbar, ohne dem Spiel den Fokus zu nehmen
        self.visible = bool(d and show)
        self.root.after(500 if show else 1000, self._tick)

    def run(self):
        try:
            import tkinter as tk
            if _win32():
                try:
                    ctypes.windll.shcore.SetProcessDpiAwareness(1)   # scharfe Schrift bei Windows-Skalierung
                except Exception:
                    pass
            self.root = tk.Tk()
            self.root.title("Great One Tracker Overlay")
            self.root.overrideredirect(True)
            self.root.configure(bg=BG)
            self.root.attributes("-alpha", 0.0)
            self.root.attributes("-topmost", True)
            self._build(1.0)
            self.layout_key = (1.0,)
            self.root.geometry("+-2000+-2000")
            self.root.update()
            self._setup_window_styles()
            self.root.after(300, self._tick)
            self.root.mainloop()
        except Exception as ex:
            print("Overlay nicht verfügbar:", ex)


def start(get_data):
    threading.Thread(target=Overlay(get_data).run, daemon=True, name="overlay").start()
