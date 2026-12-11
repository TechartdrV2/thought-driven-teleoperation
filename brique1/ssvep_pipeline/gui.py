"""Tableau de bord graphique live pour le suivi de l'analyse EEG.

Stack 100% pip : **PyQt6** (Qt) + **pyqtgraph** (traces scientifiques temps reel).
Interface construite selon les règles de design d'application : thème sombre
cohérent (QSS), cartes arrondies, hiérarchie typographique, badges d'état,
jauge de confiance avec historique (sparkline).

Lancer via ``main.py --gui`` ou ``record.py --gui``.
Le pipeline pousse des evenements dans une queue thread-safe ; la GUI les
consomme via un QTimer (thread principal Qt uniquement).

Evenements attendus :
  {"type": "status",  "text": str}
  {"type": "window",  "t": float, "rel": {freq: score}, "label": str|None, "conf": float,
   "trace": ndarray (n, 4) pretraite, "fs": float}
  {"type": "trace",   "trace": ndarray (n, 4), "fs": float, "markers": [...]}   (record.py)
  {"type": "command", "label": str, "conf": float, "t": float}
"""

import queue
import time
from collections import deque

import numpy as np

# ---------- charte graphique ----------
BG = "#0d1117"
CARD = "#161b22"
BORDER = "#30363d"
FG = "#e6edf3"
MUTED = "#8b949e"
ACCENT = "#58a6ff"
GOOD = "#3fb950"
WARN = "#d29922"
BAD = "#f85149"
CH_COLORS = ["#3fb950", "#58a6ff", "#d29922", "#f85149"]
CH_NAMES = ["TP9", "AF7", "AF8", "TP10"]
TARGET_COLORS = {"forward": "#3fb950", "left": "#58a6ff", "right": "#d29922", "stop": "#f85149"}

QSS = f"""
QMainWindow {{ background: {BG}; }}
QWidget {{ background: {BG}; color: {FG}; font-family: 'Noto Sans', 'DejaVu Sans', sans-serif; }}
QLabel {{ color: {FG}; }}
QFrame.card {{
    background: {CARD}; border: 1px solid {BORDER}; border-radius: 10px;
}}
QLabel.cardTitle {{
    color: {MUTED}; font-size: 10pt; font-weight: 700; text-transform: uppercase;
    letter-spacing: 1px;
}}
QLabel.bigValue {{ color: {FG}; font-size: 24pt; font-weight: 700; }}
QLabel.chip {{
    background: {CARD}; border: 1px solid {BORDER}; border-radius: 9px;
    padding: 3px 10px; color: {MUTED}; font-size: 9pt;
}}
QListWidget {{
    background: {CARD}; border: 1px solid {BORDER}; border-radius: 8px;
    color: {FG}; font-size: 10pt; outline: none;
}}
QListWidget::item {{ padding: 4px 8px; border-radius: 5px; }}
QListWidget::item:selected {{ background: {ACCENT}; color: #000; }}
QProgressBar {{
    background: {BG}; border: 1px solid {BORDER}; border-radius: 6px;
    height: 12px; text-align: center; color: {FG};
}}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 6px; }}
"""


class EEGDashboard:
    """Fenetre Qt de monitoring live (thread principal)."""

    def __init__(self, events: "queue.Queue", title: str = "SSVEP Live Monitor",
                 status: str = "", history_sec: float = 4.0):
        self.events = events
        self.title = title
        self.status_text = status
        self.history_sec = history_sec
        self.traces = {}
        self.conf_history = deque(maxlen=600)   # (t, conf)
        self.last_rel = {}
        self.last_label = None
        self.last_conf = 0.0
        self.commands = deque(maxlen=12)
        self.n_samples = 0
        self.t0 = time.time()

    def push_event(self, ev: dict):
        self.events.put(ev)

    # ---------- construction UI (inspire du tableau de bord muse-s-athena-eeg :
    # GraphicsLayoutWidget, un plot par canal, echelle Y fixe, setData direct) ----------
    def _card(self, title: str) -> tuple:
        from PyQt6 import QtWidgets
        frame = QtWidgets.QFrame()
        frame.setProperty("class", "card")
        lay = QtWidgets.QVBoxLayout(frame)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(8)
        t = QtWidgets.QLabel(title)
        t.setProperty("class", "cardTitle")
        lay.addWidget(t)
        return frame, lay

    def run(self):
        from PyQt6 import QtWidgets, QtCore
        import pyqtgraph as pg

        pg.setConfigOption("background", CARD)
        pg.setConfigOption("foreground", MUTED)
        pg.setConfigOption("antialias", False)

        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.app.setStyleSheet(QSS)

        self.win = QtWidgets.QMainWindow()
        self.win.setWindowTitle(self.title)
        self.win.resize(1150, 660)
        self.win.setStyleSheet(f"QMainWindow {{ background: {BG}; }}")

        central = QtWidgets.QWidget()
        root = QtWidgets.QVBoxLayout(central)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(12)

        # header : titre + chips
        header = QtWidgets.QHBoxLayout()
        title_lbl = QtWidgets.QLabel(self.title)
        title_lbl.setStyleSheet(f"color:{FG};font-size:16pt;font-weight:700;")
        header.addWidget(title_lbl)
        header.addStretch(1)
        self.chip_paradigm = QtWidgets.QLabel("")
        self.chip_fs = QtWidgets.QLabel("")
        self.chip_time = QtWidgets.QLabel("0 s")
        self.chip_n = QtWidgets.QLabel("0 éch.")
        for c in (self.chip_paradigm, self.chip_fs, self.chip_time, self.chip_n):
            c.setProperty("class", "chip")
            header.addWidget(c)
        root.addLayout(header)
        parts = [p.strip() for p in self.status_text.split("|")]
        if len(parts) >= 3:
            self.chip_paradigm.setText(parts[1])
            self.chip_fs.setText(parts[2])

        body = QtWidgets.QHBoxLayout()
        body.setSpacing(12)

        # carte traces : 4 plots empiles (style repo reference)
        trace_card, trace_lay = self._card("Signaux EEG — TP9 / AF7 / AF8 / TP10 (µV)")
        self.win_graphs = pg.GraphicsLayoutWidget()
        self.plots = []
        self.curves = []
        for i, name in enumerate(CH_NAMES):
            pl = self.win_graphs.addPlot(row=i, col=0)
            pl.setLabel("left", name, units="uV")
            pl.setYRange(-200, 200)          # echelle FIXE : pas d'autoscale -> fluide
            pl.showGrid(x=True, y=True, alpha=0.2)
            pl.getAxis("bottom").setStyle(showValues=(i == 3))
            if i < 3:
                pl.getAxis("bottom").setStyle(showValues=False)
            else:
                pl.setLabel("bottom", "temps (echantillons)")
            curve = pl.plot(pen=pg.mkPen(CH_COLORS[i], width=1.4))
            self.plots.append(pl)
            self.curves.append(curve)
        trace_lay.addWidget(self.win_graphs)
        body.addWidget(trace_card, stretch=3)

        # sidebar
        side = QtWidgets.QVBoxLayout()
        side.setSpacing(12)

        dec_card, dec_lay = self._card("Décision en cours")
        self.conf_lbl = QtWidgets.QLabel("-")
        self.conf_lbl.setProperty("class", "bigValue")
        dec_lay.addWidget(self.conf_lbl)
        self.gauge = QtWidgets.QProgressBar()
        self.gauge.setRange(0, 100)
        self.gauge.setValue(0)
        self.gauge.setFormat("%p%")
        dec_lay.addWidget(self.gauge)
        self.cmd_lbl = QtWidgets.QLabel("commande : —")
        self.cmd_lbl.setStyleSheet(f"color:{GOOD};font-size:13pt;font-weight:bold;")
        dec_lay.addWidget(self.cmd_lbl)
        side.addWidget(dec_card)

        bar_card, bar_lay = self._card("Puissance relative — cibles SSVEP")
        self.bar_plot = pg.PlotWidget()
        self.bar_plot.setFixedHeight(170)
        self.bar_plot.setYRange(0, 1.0)
        self.bar_plot.setMouseEnabled(x=False, y=False)
        self.bars = pg.BarGraphItem(x=[0, 1, 2, 3], height=[0, 0, 0, 0], width=0.55, brushes=[])
        self.bar_plot.addItem(self.bars)
        self.thr_line = pg.InfiniteLine(pos=0.40, angle=0,
                                        pen=pg.mkPen(BAD, style=QtCore.Qt.PenStyle.DashLine, width=1.5))
        self.bar_plot.addItem(self.thr_line)
        bar_lay.addWidget(self.bar_plot)
        side.addWidget(bar_card)

        hist_card, hist_lay = self._card("Historique des commandes")
        self.hist = QtWidgets.QListWidget()
        self.hist.setFixedHeight(100)
        hist_lay.addWidget(self.hist)
        side.addWidget(hist_card)

        side_widget = QtWidgets.QWidget()
        side_widget.setLayout(side)
        side_widget.setFixedWidth(360)
        body.addWidget(side_widget, stretch=1)

        root.addLayout(body, stretch=1)

        self.footer = QtWidgets.QLabel(self.status_text)
        self.footer.setStyleSheet(f"color:{MUTED};font-size:9pt;")
        root.addWidget(self.footer)

        self.win.setCentralWidget(central)
        self.win.show()

        self.timer = QtCore.QTimer()
        self.timer.timeout.connect(self._poll)
        self.timer.start(50)   # comme le repo de reference
        self.app.exec()

    # ---------- réception des événements ----------
    def _poll(self):
        try:
            while True:
                ev = self.events.get_nowait()
                try:
                    self._handle(ev)
                except Exception:
                    pass  # un evenement mal forme ne doit jamais tuer la GUI
        except queue.Empty:
            pass
        self._redraw()
        self.chip_time.setText(f"{time.time() - self.t0:.0f} s")
        self.chip_n.setText(f"{self.n_samples} éch.")

    def _handle(self, ev):
        t = ev.get("type")
        if t == "status":
            self.status_text = ev.get("text", self.status_text)
            self.footer.setText(self.status_text)
        elif t == "window":
            self.last_rel = {}
            for k, v in ev.get("rel", {}).items():
                try:
                    self.last_rel[str(k)] = float(v)
                except (TypeError, ValueError):
                    pass
            self.last_label = ev.get("label")
            self.last_conf = float(ev.get("conf", 0.0))
            self.conf_history.append((float(ev.get("t", time.time())), self.last_conf))
            self._push_trace(ev.get("trace"), ev.get("fs", 256.0))
        elif t == "trace":
            self._push_trace(ev.get("trace"), ev.get("fs", 256.0))
        elif t == "command":
            self.commands.append(f"{float(ev.get('t', 0)):.1f}s  {ev.get('label')}  (conf {float(ev.get('conf', 0)):.2f})")
            if hasattr(self, "hist"):   # UI pas encore construite (test headless)
                self.hist.clear()
                for c in self.commands:
                    self.hist.addItem(c)

    def _push_trace(self, trace, fs):
        if trace is None or not fs or fs <= 0:
            return
        arr = np.asarray(trace, dtype=float)
        if arr.ndim != 2 or arr.shape[0] < 2:
            return
        self.n_samples += arr.shape[0]
        for ch in range(arr.shape[1]):
            buf = self.traces.setdefault(ch, deque(maxlen=1024))   # 4 s a 256 Hz
            buf.extend(arr[:, ch].tolist())

    # ---------- rendu (setData direct, comme le repo reference) ----------
    def _redraw(self):
        import pyqtgraph as pg
        for ch, buf in self.traces.items():
            if ch < len(self.curves) and len(buf) > 1:
                self.curves[ch].setData(np.asarray(buf, dtype=float))

        rel = self.last_rel
        if rel and getattr(self, "_bar_names", None) != list(rel.keys()):
            names = list(rel.keys())
            self._bar_names = names
            self._bar_brushes = [pg.mkBrush(TARGET_COLORS.get(n, ACCENT)) for n in names]
            self.bar_plot.getAxis("bottom").setTicks([[(i, n) for i, n in enumerate(names)]])
            self.bar_plot.showAxis("bottom")
        if rel:
            names = list(rel.keys())
            self.bars.setOpts(x=np.arange(len(names)), height=np.array([rel[n] for n in names]),
                              width=0.55, brushes=self._bar_brushes)

        conf_pct = int(self.last_conf * 100)
        self.gauge.setValue(conf_pct)
        self.gauge.setStyleSheet(
            f"QProgressBar::chunk {{ background: {GOOD if conf_pct >= 40 else WARN if conf_pct > 0 else BORDER}; border-radius:6px; }}"
            f"QProgressBar {{ background:{BG}; border:1px solid {BORDER}; border-radius:6px; height:12px; color:{FG}; }}"
        )
        label = self.last_label or "—"
        self.conf_lbl.setText(f"{conf_pct} %  ·  {label}")
        self.cmd_lbl.setText(f"commande : {label}")
        cmd_color = TARGET_COLORS.get(label, GOOD)
        self.cmd_lbl.setStyleSheet(f"color:{cmd_color};font-size:13pt;font-weight:700;")


def run_with_gui(events: "queue.Queue", target, title: str, status: str, kwargs: dict | None = None):
    """Lance ``target(**kwargs)`` dans un thread et la GUI Qt sur le thread principal
    (meme process, comme le tableau de bord de reference muse-s-athena-eeg).

    Si PyQt6/pyqtgraph ne sont pas installes -> repli propre en mode terminal.
    """
    import threading

    kwargs = dict(kwargs or {})
    stop_flag = {"stop": False}

    try:
        import PyQt6  # noqa: F401
        import pyqtgraph  # noqa: F401
    except ImportError:
        print("[gui] PyQt6/pyqtgraph non installes (pip install -r requirements.txt) "
              "-> mode terminal uniquement, --gui ignore.")
        kwargs.pop("event_queue", None)
        kwargs.pop("stop_flag", None)
        return target(**kwargs)

    def _wrapper():
        try:
            target(event_queue=events, stop_flag=stop_flag, **kwargs)
        except TypeError:
            target(**kwargs)

    # QApplication cree sur le thread principal AVANT de lancer le pipeline (anti-segfault)
    from PyQt6 import QtWidgets
    _app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    th = threading.Thread(target=_wrapper, daemon=True)
    th.start()
    dash = EEGDashboard(events, title=title, status=status)
    try:
        dash.run()
    finally:
        stop_flag["stop"] = True
    th.join(timeout=2.0)
    return dash
