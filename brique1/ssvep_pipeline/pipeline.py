import time

import numpy as np

from .decoding import SSVEPDecoder, TemporalSmoother, band_powers
from .features import spectral_features
from .preprocessing import preprocess, quality_mask
from .transport import CommandLinkUnavailable


class Pipeline:
    def __init__(self, source, settings, decoder=None, link=None, logger=None, monitor=None, paradigm="ssvep", marker_source=None, event_queue=None, stop_flag=None):
        self.source = source
        self.s = settings
        self.paradigm = paradigm
        self.decoder = decoder or SSVEPDecoder(
            settings.target_freqs, settings.confidence_threshold, settings.min_snr
        )
        self.smoother = TemporalSmoother(settings.smoothing_windows)
        self.link = link
        self.logger = logger
        self.monitor = monitor
        self.marker_source = marker_source
        self.buffer = np.zeros((0, len(settings.channels)))
        self.buffer_ts = np.zeros(0)
        self.last_step_time = None
        self.stream_start = None
        self.last_heartbeat = None
        self.last_sent = None
        self.last_sent_time = None
        self.p300_scores = {}
        self.p300_count = 0
        self._pending_markers = []
        self.event_queue = event_queue      # monitoring graphique (--gui), thread-safe
        self.stop_flag = stop_flag or {"stop": False}

    def stop(self):
        self.stop_flag["stop"] = True

    def _gui(self, ev):
        if self.event_queue is not None:
            try:
                self.event_queue.put_nowait(ev)
            except Exception:
                pass

    def _emit(self, label, conf, t_brain):
        stable = label
        if stable is None:
            return None
        now = time.time()
        if stable == self.last_sent:
            # meme commande : on la reemet periodiquement (watchdog du rover = 1 s)
            if now - (self.last_sent_time or 0.0) < self.s.resend_interval_sec:
                return None
        t_decode = time.time()
        t_send, t_exec = None, None
        if self.link is not None:
            try:
                t_send, t_exec = self.link.send(stable)
            except (CommandLinkUnavailable, OSError):
                t_send = t_exec = None
        if self.logger is not None:
            self.logger.log_command(stable, t_brain, t_decode, t_send, t_exec, conf)
        self._gui({"type": "command", "label": stable, "conf": conf, "t": t_brain})
        self.last_sent = stable
        self.last_sent_time = now
        return stable, conf

    def _process_window(self, t_brain):
        win = self.buffer[-int(self.s.window_sec * self.s.sample_rate):]
        if win.shape[0] < int(self.s.window_sec * self.s.sample_rate):
            return
        x = preprocess(win, self.s)
        mask = quality_mask(x, self.s.max_abs_uv)
        if not mask.any():
            return
        x = x[:, mask]
        if self.paradigm == "motor-imagery":
            mu = band_powers(x, self.s.sample_rate)["mu"]
            ch_names = [c for c, m in zip(self.s.channels, mask) if m]
            label, conf = self.decoder.decide(dict(zip(ch_names, mu)))
            rel = {ch: float(v) for ch, v in zip(ch_names, mu)}
            if self.monitor is not None:
                self.monitor.log_window(t_brain, rel, label, conf)
            if self.logger is not None:
                self.logger.log_window(t_brain, time.time(), label, conf, rel)
            self._gui({"type": "window", "t": t_brain, "rel": rel, "label": label,
                       "conf": conf, "fs": self.s.sample_rate})
            stable = self.smoother.push(label)
            if stable is None:
                return None
            return self._emit(stable, conf, t_brain)
        rel, snr = spectral_features(x, self.s.sample_rate, self.s.target_freqs)
        label, conf = self.decoder.decide(rel, snr)
        if self.monitor is not None:
            self.monitor.log_window(t_brain, rel, label, conf)
        if self.logger is not None:
            self.logger.log_window(t_brain, time.time(), label, conf, rel)
        self._gui({"type": "window", "t": t_brain, "rel": {k: float(v) for k, v in rel.items()},
                   "label": label, "conf": conf, "fs": self.s.sample_rate})
        stable = self.smoother.push(label)
        if stable is None:
            return None
        return self._emit(stable, conf, t_brain)

    def _process_markers(self, chunk_len):
        src = self.marker_source or self.source
        markers = getattr(src, "next_markers", lambda n: [])(chunk_len)
        self._pending_markers.extend(markers)
        ready = [m for m in self._pending_markers if self.buffer_ts[-1] >= m[0] + 0.6]
        self._pending_markers = [m for m in self._pending_markers if self.buffer_ts[-1] < m[0] + 0.6]
        for tm, label in ready:
            lo, hi = tm - 0.1, tm + 0.6
            sel = (self.buffer_ts >= lo) & (self.buffer_ts <= hi)
            if sel.sum() < int(0.5 * self.s.sample_rate):
                continue
            epoch = self.buffer[sel]
            score = self.decoder.score_epoch(epoch)
            self.p300_scores[label] = self.p300_scores.get(label, 0.0) + score
            self.p300_count += 1
            if self.p300_count % 8 == 0:
                label_dec, conf = self.decoder.decide_round(self.p300_scores)
                if self.monitor is not None:
                    self.monitor.log_window(float(tm), dict(self.p300_scores), label_dec, conf)
                self.p300_scores = {}
                if label_dec is not None:
                    return self._emit(label_dec, conf, float(tm))
        return None

    def _watchdog(self):
        if self.last_sent not in (None, "stop") and self.link is not None:
            t_send, t_exec = self.link.stop()
            if self.logger is not None:
                self.logger.log_command("stop", None, time.time(), t_send, t_exec, 0.0)
            self.last_sent = "stop"
            self.smoother.reset()

    def run(self, duration_sec=None, max_commands=None):
        sent_count = 0
        while True:
            if self.stop_flag.get("stop"):
                break
            if max_commands is not None and sent_count >= max_commands:
                break
            chunk = self.source.next_chunk()
            if chunk is None:
                self._watchdog()
                continue
            timestamps, data = chunk
            t_brain = float(timestamps[-1])
            if self.stream_start is None:
                self.stream_start = t_brain
                self.last_step_time = t_brain
            if duration_sec is not None and t_brain - self.stream_start >= duration_sec:
                break
            if self.last_heartbeat is None or t_brain - self.last_heartbeat >= 10.0:
                self.last_heartbeat = t_brain
                print(f"... {t_brain - self.stream_start:.0f}s ecoulees, {self.buffer.shape[0]} ech. en fenetre, {sent_count} commande(s) emise(s)", flush=True)
            data = data[:, : len(self.s.channels)]
            self.buffer = np.vstack([self.buffer, data])
            self.buffer_ts = np.concatenate([self.buffer_ts, timestamps])
            max_len = int((self.s.window_sec + 1.0) * self.s.sample_rate)
            if self.buffer.shape[0] > max_len:
                self.buffer = self.buffer[-max_len:]
                self.buffer_ts = self.buffer_ts[-max_len:]
            if self.event_queue is not None:
                # trace live : derniers echantillons bruts des 4 canaux (alignes, sans chevauchement)
                self._gui({"type": "trace", "trace": self.buffer[-1024:].copy(), "fs": self.s.sample_rate})
            if self.paradigm == "p300":
                result = self._process_markers(len(timestamps))
                if result is not None:
                    sent_count += 1
                continue
            if t_brain - self.last_step_time >= self.s.step_sec:
                self.last_step_time = t_brain
                result = self._process_window(t_brain)
                if result is not None:
                    sent_count += 1
        return sent_count
