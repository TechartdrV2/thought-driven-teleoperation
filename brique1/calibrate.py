import argparse
import json
import time

import numpy as np

from ssvep_pipeline.acquisition import LSLSource, SimulatedSource
from ssvep_pipeline.config import Settings
from ssvep_pipeline.features import spectral_features
from ssvep_pipeline.preprocessing import preprocess, quality_mask


def main():
    parser = argparse.ArgumentParser(description="Phase de calibration sujet (reference sans cible)")
    parser.add_argument("--simulate", action="store_true")
    parser.add_argument("--duration", type=float, default=20.0)
    parser.add_argument("--out", default="calibration.json")
    args = parser.parse_args()

    settings = Settings()
    source = SimulatedSource(settings.sample_rate) if args.simulate else LSLSource(settings.sample_rate)
    buffer = np.zeros((0, len(settings.channels)))
    win = int(settings.window_sec * settings.sample_rate)
    step = int(settings.step_sec * settings.sample_rate)
    samples = []
    started = time.time()
    while time.time() - started < args.duration:
        chunk = source.next_chunk()
        if chunk is None:
            continue
        _, data = chunk
        buffer = np.vstack([buffer, data[:, : len(settings.channels)]])[-win - step:]
        if buffer.shape[0] >= win and buffer.shape[0] % step < settings.sample_rate // 8:
            x = preprocess(buffer[-win:], settings)
            mask = quality_mask(x, settings.max_abs_uv)
            if mask.any():
                rel, _ = spectral_features(x[:, mask], settings.sample_rate, settings.target_freqs)
                samples.append(rel)
    source.close()
    if not samples:
        raise SystemExit("aucun echantillon de calibration exploitable")
    baseline = {k: float(np.mean([s[k] for s in samples])) for k in settings.target_freqs}
    payload = {"baseline_rel": baseline, "n_windows": len(samples), "duration_s": args.duration}
    with open(args.out, "w") as f:
        json.dump(payload, f, indent=2)
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
