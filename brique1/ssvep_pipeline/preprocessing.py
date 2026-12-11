import numpy as np
from scipy.signal import butter, filtfilt, iirnotch, savgol_filter, sosfiltfilt


def to_microvolts(data):
    data = np.asarray(data, dtype=float)
    if np.nanmax(np.abs(data)) < 1.0:
        return data * 1e6
    return data


def bandpass(data, low, high, fs):
    sos = butter(4, [low, high], btype="bandpass", fs=fs, output="sos")
    return sosfiltfilt(sos, data, axis=0)


def notch(data, freq, fs, quality=30.0):
    b, a = iirnotch(freq, quality, fs)
    return filtfilt(b, a, data, axis=0)


def savitzky_golay(data, fs, window_sec, poly):
    win = int(round(window_sec * fs))
    win = win if win % 2 == 1 else win + 1
    if win <= poly:
        win = poly + 2 if (poly + 2) % 2 == 1 else poly + 3
    return savgol_filter(data, win, poly, axis=0)


def quality_mask(data, max_abs_uv):
    data = np.abs(data)
    flat = data.max(axis=0) < 1.0
    saturated = (data > max_abs_uv).mean(axis=0) > 0.05
    return ~(flat | saturated)


def preprocess(window, settings):
    x = to_microvolts(window)
    x = bandpass(x, settings.bandpass_hz[0], settings.bandpass_hz[1], settings.sample_rate)
    x = notch(x, settings.notch_hz, settings.sample_rate)
    x = savitzky_golay(x, settings.sample_rate, settings.savgol_window_sec, settings.savgol_poly)
    return x
