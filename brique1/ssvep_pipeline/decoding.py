from collections import deque

import numpy as np
from scipy.signal import welch


def band_powers(window, fs, bands=(("mu", 8.0, 12.0), ("beta", 18.0, 26.0))):
    freqs, psd = welch(window, fs=fs, nperseg=window.shape[0], axis=0)
    out = {}
    for name, lo, hi in bands:
        m = (freqs >= lo) & (freqs <= hi)
        out[name] = psd[m].mean(axis=0)
    return out


class SSVEPDecoder:
    def __init__(self, target_freqs, threshold=0.40, min_snr=2.0, baseline=None):
        self.target_freqs = dict(target_freqs)
        self.threshold = threshold
        self.min_snr = min_snr
        self.baseline = dict(baseline or {})

    def decide(self, rel, snr):
        scores = {}
        for name in self.target_freqs:
            base = self.baseline.get(name, 0.0)
            scores[name] = max(0.0, rel[name] - base)
        total = sum(scores.values()) + 1e-12
        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        label, top = ranked[0]
        confidence = top / total
        if confidence < self.threshold or snr.get(label, 0.0) < self.min_snr:
            return None, confidence
        return label, confidence


class MotorImageryDecoder:
    def __init__(self, channels, threshold=0.60, min_power=5.0):
        self.channels = list(channels)
        self.threshold = threshold
        self.min_power = min_power

    def decide(self, mu):
        vals = mu if isinstance(mu, dict) else dict(zip(self.channels, mu))
        vals = {ch: float(v) for ch, v in vals.items()}
        af7 = vals.get("AF7", 0.0)
        af8 = vals.get("AF8", 0.0)
        total = af7 + af8
        if total < self.min_power:
            return "stop", 1.0
        conf = max(af7, af8) / total
        if conf < self.threshold:
            return None, conf
        return ("left" if af7 > af8 else "right"), conf


class P300Decoder:
    def __init__(self, fs, tmin=0.25, tmax=0.50, threshold=0.40):
        self.fs = fs
        self.tmin = tmin
        self.tmax = tmax
        self.threshold = threshold

    def score_epoch(self, epoch):
        n0 = int(self.tmin * self.fs)
        n1 = int(self.tmax * self.fs)
        return float(np.asarray(epoch)[n0:n1].mean())

    def decide_round(self, scores):
        total = sum(scores.values()) + 1e-12
        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        label, top = ranked[0]
        conf = top / total
        if conf < self.threshold:
            return None, conf
        return label, conf


class TemporalSmoother:
    def __init__(self, k):
        self.k = max(1, k)
        self.history = deque(maxlen=self.k)

    def push(self, label):
        self.history.append(label)
        if len(self.history) == self.k and all(h == self.history[0] for h in self.history):
            return self.history[0]
        return None

    def reset(self):
        self.history.clear()


def make_decoder(paradigm, settings, baseline=None):
    if paradigm == "motor-imagery":
        return MotorImageryDecoder(settings.channels)
    if paradigm == "p300":
        return P300Decoder(settings.sample_rate)
    return SSVEPDecoder(settings.target_freqs, settings.confidence_threshold, settings.min_snr, baseline)
