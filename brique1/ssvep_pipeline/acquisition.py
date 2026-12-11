import csv
import time

import numpy as np


class LSLSource:
    def __init__(self, sample_rate=256, timeout=1.0, reconnect_after=5):
        from pylsl import StreamInlet, resolve_byprop

        self.timeout = timeout
        self.reconnect_after = reconnect_after
        self.expected_fs = sample_rate
        self.stream_name = "simulator"
        self._empty = 0
        self.inlet = None
        self._open(resolve_byprop)

    def _open(self, resolve_byprop):
        from pylsl import StreamInlet

        streams = resolve_byprop("type", "EEG", timeout=5.0)
        if not streams:
            raise RuntimeError("no LSL EEG stream found (start muselsl/BlueMuse first)")
        self.inlet = StreamInlet(streams[0], max_buflen=360)
        self.inlet.open_stream(timeout=5.0)
        self.stream_name = self.inlet.info().name()

    def _reconnect(self, attempts=15, delay=2.0):
        from pylsl import resolve_byprop

        for _ in range(attempts):
            try:
                self.inlet.close_stream()
            except Exception:
                pass
            try:
                self._open(resolve_byprop)
                print("flux LSL reconnecte")
                return
            except Exception:
                time.sleep(delay)

    def next_chunk(self, max_samples=64):
        data, timestamps = self.inlet.pull_chunk(timeout=self.timeout, max_samples=max_samples)
        if not data:
            self._empty += 1
            if self._empty >= self.reconnect_after:
                self._empty = 0
                self._reconnect()
            return None
        self._empty = 0
        data = np.asarray(data, dtype=float)
        if data.shape[1] > 4:
            data = data[:, :4]
        return np.asarray(timestamps, dtype=float), data

    def close(self):
        self.inlet.close_stream()


class SimulatedSource:
    def __init__(self, sample_rate=256, schedule=None, seed=42, paradigm="ssvep"):
        self.fs = sample_rate
        self.stream_name = "simulator"
        self.paradigm = paradigm
        self._aux_t = 0
        self.rng = np.random.default_rng(seed)
        if schedule is not None:
            self.schedule = schedule
        elif paradigm == "motor-imagery":
            self.schedule = [
                (6.0, "mi:left"),
                (6.0, "mi:right"),
                (6.0, "mi:rest"),
                (6.0, "mi:left"),
            ]
        else:
            self.schedule = [
                (6.0, "forward"),
                (6.0, "left"),
                (6.0, "right"),
                (6.0, "stop"),
                (6.0, "forward"),
            ]
        self.t0 = time.time()
        self.index = 0
        self.current = None
        self._schedule_pos = 0
        self._p300_target = "right"
        self._p300_next = 0.5

    def _target(self, n_samples):
        elapsed = self.index / self.fs
        while self._schedule_pos < len(self.schedule):
            dur, cmd = self.schedule[self._schedule_pos]
            if elapsed < sum(d for d, _ in self.schedule[: self._schedule_pos + 1]):
                return cmd
            self._schedule_pos += 1
        return self.schedule[-1][1]

    def next_chunk(self, chunk_size=64):
        self.current = self._target(chunk_size)
        n = chunk_size
        t = (self.index + np.arange(n)) / self.fs
        data = np.zeros((n, 4))
        for ch in range(4):
            noise = self.rng.normal(0, 12.0, n) + 4.0 * np.sin(2 * np.pi * 1.5 * t + ch)
            data[:, ch] = noise
        if self.paradigm == "motor-imagery":
            mu = 10.0 * np.sin(2 * np.pi * 10.0 * t)
            if self.current == "mi:left":
                data[:, 1] += mu
            elif self.current == "mi:right":
                data[:, 2] += mu
        elif self.paradigm == "p300":
            t0 = t[0]
            cmds = ["forward", "left", "right", "stop"]
            self._last_markers = []
            while self._p300_next < t0 + n / self.fs:
                label = cmds[int(self.rng.integers(0, 4))]
                tm = self._p300_next
                self._last_markers.append((self.t0 + tm, label))
                if label == self._p300_target:
                    i0 = int((tm - t0) * self.fs)
                    dur = int(0.35 * self.fs)
                    i1 = min(n, i0 + dur)
                    if 0 <= i0 < n:
                        bump = 15.0 * np.sin(np.pi * np.arange(i1 - max(i0, 0)) / dur)
                        for ch in (0, 3):
                            data[max(i0, 0):i1, ch] += bump[: i1 - max(i0, 0)]
                self._p300_next += 0.3
        else:
            f = {"forward": 8.0, "left": 10.0, "right": 12.0, "stop": 15.0}[self.current]
            sig = 8.0 * np.sin(2 * np.pi * f * t)
            for ch in range(4):
                amp = 1.0 if ch in (0, 3) else 0.35
                data[:, ch] += amp * sig
        blink = (self.rng.random(n) < 0.002).astype(float)
        data[:, 1] += blink * 60.0
        data[:, 2] += blink * 60.0
        timestamps = self.t0 + t
        self.index += n
        return timestamps, data

    def next_markers(self, n):
        if self.paradigm != "p300":
            return []
        return list(getattr(self, "_last_markers", []))

    def next_aux(self, n):
        t = self._aux_t + np.arange(n) / self.fs
        self._aux_t += n / self.fs
        ppg = np.stack(
            [50 + 10 * np.sin(2 * np.pi * 1.2 * t), 30 + 5 * np.sin(2 * np.pi * 1.2 * t + 1), 40 + 5 * np.cos(2 * np.pi * 1.2 * t)],
            axis=1,
        )
        acc = self.rng.normal(0, 0.02, (n, 3)) + np.array([0.0, 0.0, 1.0])
        gyro = self.rng.normal(0, 0.01, (n, 3))
        return {"PPG": ppg, "ACC": acc, "GYRO": gyro}

    def close(self):
        pass


PARADIGMS = ("ssvep", "p300", "motor-imagery", "all")
SSVEP_FREQS = (8.0, 10.0, 12.0, 15.0)


class AuxLSLSource:
    def __init__(self, types=("PPG", "ACC", "GYRO"), timeout=1.0):
        from pylsl import StreamInlet, resolve_byprop

        self.inlets = {}
        for t in types:
            streams = resolve_byprop("type", t, timeout=3.0)
            if streams:
                inlet = StreamInlet(streams[0], max_buflen=360)
                inlet.open_stream(timeout=5.0)
                self.inlets[t] = inlet

    def next_aux(self, max_samples=64):
        out = {}
        for t, inlet in self.inlets.items():
            data, ts = inlet.pull_chunk(timeout=0.1, max_samples=max_samples)
            if data:
                out[t] = (np.asarray(ts, dtype=float), np.asarray(data, dtype=float))
        return out

    def close(self):
        for inlet in self.inlets.values():
            inlet.close_stream()


class MarkerLSLSource:
    def __init__(self, timeout=1.0):
        from pylsl import StreamInlet, resolve_byprop

        streams = resolve_byprop("type", "Markers", timeout=5.0)
        if not streams:
            raise RuntimeError("no LSL Markers stream found")
        self.inlet = StreamInlet(streams[0], max_buflen=360)
        self.inlet.open_stream(timeout=5.0)

    def next_markers(self, n=64):
        out = []
        data, ts = self.inlet.pull_chunk(timeout=0.1, max_samples=n)
        for t, d in zip(ts, data):
            out.append((float(t), str(d[0])))
        return out

    def close(self):
        self.inlet.close_stream()


class ParadigmMarkers:
    def __init__(self, paradigm, fs, seed=7):
        self.paradigm = paradigm
        self.fs = fs
        self._rng = np.random.default_rng(seed)
        self._t = 0.0
        self._next = 0.0
        self._idx = 0

    def next(self, n):
        out = [""] * n
        for i in range(n):
            ti = self._t + i / self.fs
            if ti >= self._next:
                out[i] = self._event(ti)
                self._next = ti + self._interval()
        self._t += n / self.fs
        return out

    def _interval(self):
        if self.paradigm == "ssvep":
            return 6.0
        if self.paradigm == "p300":
            return float(self._rng.uniform(2.0, 5.0))
        if self.paradigm == "motor-imagery":
            return 8.0
        return 4.0

    def _event(self, ti):
        if self.paradigm == "ssvep":
            f = SSVEP_FREQS[self._idx % 4]
            self._idx += 1
            return f"ssvep:{f:g}"
        if self.paradigm == "p300":
            return "p300:target" if self._rng.random() < 0.2 else "p300:nontarget"
        if self.paradigm == "motor-imagery":
            labels = ("mi:left", "mi:right", "mi:rest")
            lab = labels[self._idx % 3]
            self._idx += 1
            return lab
        kinds = ("ssvep", "p300", "mi")
        kind = kinds[self._idx % 3]
        self._idx += 1
        if kind == "ssvep":
            return f"ssvep:{SSVEP_FREQS[self._idx % 4]:g}"
        if kind == "p300":
            return "p300:target" if self._rng.random() < 0.2 else "p300:nontarget"
        return ("mi:left", "mi:right", "mi:rest")[self._idx % 3]


class CSVRecorder:
    def __init__(self, path, channels, extra_cols=(), meta=None):
        import os

        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self._file = open(path, "w", newline="")
        self._writer = csv.writer(self._file)
        self._header = ["timestamp", *channels, *extra_cols]
        for k, v in (meta or {}).items():
            self._writer.writerow([f"# {k}={v}"])
        self._writer.writerow(self._header)
        self.channels = list(channels)
        self._markers = bool(extra_cols)

    def write(self, timestamps, data, extras=None):
        for i, (ts, row) in enumerate(zip(timestamps, data)):
            line = [f"{ts:.6f}", *[f"{v:.4f}" for v in row]]
            if self._markers:
                line.extend(extras[i] if extras is not None else [""] * (len(self._header) - 1 - len(self.channels)))
            self._writer.writerow(line)

    def close(self):
        self._file.close()
