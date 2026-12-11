import numpy as np
from scipy.signal import welch

BAND = (6.0, 40.0)
HARMONIC_WEIGHT = 0.5


def _bin_index(freqs, f):
    return int(np.argmin(np.abs(freqs - f)))


def spectral_features(window, fs, target_freqs):
    n = window.shape[0]
    freqs, psd = welch(window, fs=fs, nperseg=n, axis=0)
    band = (freqs >= BAND[0]) & (freqs <= BAND[1])
    total = psd[band].sum(axis=0)
    mean_total = total.mean() + 1e-12
    targets = np.array(list(target_freqs.values()))
    rel = {}
    snr = {}
    for name, f in target_freqs.items():
        i = _bin_index(freqs, f)
        p = psd[i].mean()
        rel[name] = float(p / mean_total)
        i2 = _bin_index(freqs, 2.0 * f)
        rel[name] += HARMONIC_WEIGHT * float(psd[i2].mean() / mean_total)
        dist = np.abs(freqs - f)
        near_target = np.min(np.abs(freqs[:, None] - targets[None, :]), axis=1) < 0.75
        neighbors = psd[(dist >= 1.0) & (dist <= 2.0) & ~near_target]
        snr[name] = float(p / (neighbors.mean() + 1e-12))
    return rel, snr
