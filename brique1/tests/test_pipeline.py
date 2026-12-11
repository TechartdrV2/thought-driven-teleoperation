import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ssvep_pipeline.acquisition import CSVRecorder, SimulatedSource
from ssvep_pipeline.config import Settings
from ssvep_pipeline.decoding import MotorImageryDecoder, P300Decoder, SSVEPDecoder, TemporalSmoother, make_decoder, band_powers
from ssvep_pipeline.features import spectral_features
from ssvep_pipeline.logging_utils import CommandLogger
from ssvep_pipeline.pipeline import Pipeline
from ssvep_pipeline.preprocessing import preprocess, quality_mask

FS = 256


def synth_window(freq, fs=FS, dur=2.0, seed=0):
    rng = np.random.default_rng(seed)
    t = np.arange(int(dur * fs)) / fs
    data = np.zeros((len(t), 4))
    for ch in range(4):
        amp = 8.0 if ch in (0, 3) else 3.0
        data[:, ch] = amp * np.sin(2 * np.pi * freq * t) + rng.normal(0, 12.0, len(t))
    return data


class TestPreprocessing(unittest.TestCase):
    def test_shapes_and_units(self):
        s = Settings()
        x = preprocess(synth_window(10.0) * 1e-6, s)
        self.assertEqual(x.shape, (FS * 2, 4))
        self.assertLess(np.abs(x).max(), 500.0)

    def test_quality_mask_flags_flat_channel(self):
        x = synth_window(10.0)
        x[:, 2] = 0.0
        mask = quality_mask(x, 200.0)
        self.assertFalse(mask[2])
        self.assertTrue(mask[0])


class TestFeatures(unittest.TestCase):
    def test_peak_at_injected_frequency(self):
        s = Settings()
        for cmd, f in s.target_freqs.items():
            x = preprocess(synth_window(f), s)
            rel, snr = spectral_features(x, s.sample_rate, s.target_freqs)
            best = max(rel, key=rel.get)
            self.assertEqual(best, cmd)
            self.assertGreater(snr[cmd], 2.0)


class TestDecoder(unittest.TestCase):
    def test_classifies_all_four_commands(self):
        s = Settings()
        dec = SSVEPDecoder(s.target_freqs, s.confidence_threshold, s.min_snr)
        for cmd, f in s.target_freqs.items():
            x = preprocess(synth_window(f, seed=hash(cmd) % 1000), s)
            rel, snr = spectral_features(x, s.sample_rate, s.target_freqs)
            label, conf = dec.decide(rel, snr)
            self.assertEqual(label, cmd)
            self.assertGreaterEqual(conf, s.confidence_threshold)

    def test_rejects_low_confidence(self):
        dec = SSVEPDecoder({"forward": 8.0, "left": 10.0, "right": 12.0, "stop": 15.0}, 0.99, 0.0)
        rel = {"forward": 0.2, "left": 0.2, "right": 0.2, "stop": 0.2}
        label, _ = dec.decide(rel, {"forward": 5.0, "left": 5.0, "right": 5.0, "stop": 5.0})
        self.assertIsNone(label)

    def test_smoother_requires_consistency(self):
        sm = TemporalSmoother(2)
        self.assertIsNone(sm.push("forward"))
        self.assertEqual(sm.push("forward"), "forward")
        self.assertIsNone(sm.push("left"))
        self.assertIsNone(sm.push("forward"))


class TestPipelineEndToEnd(unittest.TestCase):
    def test_simulated_session_decodes_schedule(self):
        s = Settings()
        s.log_path = os.path.join(tempfile.mkdtemp(), "commands.csv")
        source = SimulatedSource(s.sample_rate)
        logger = CommandLogger(s.log_path)
        pipe = Pipeline(source, s, logger=logger)
        pipe.run(duration_sec=26.0)
        logger.close()
        rows = logger.summary()
        labels = [r["commande_emise"] for r in rows if r["commande_emise"]]
        self.assertEqual(labels, ["forward", "left", "right", "stop", "forward"])
        for r in rows:
            self.assertIn("decode_ms", r)


class TestLoggerAndRecorder(unittest.TestCase):
    def test_logger_writes_header_and_row(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "c.csv")
            log = CommandLogger(path, freq_names=("forward", "left", "right", "stop"))
            log.log_command("forward", 1.0, 1.1, 1.12, 1.2, 0.55)
            log.log_window(1.0, 1.1, "forward", 0.55, {"forward": 0.5, "left": 0.1, "right": 0.1, "stop": 0.1})
            log.close()
            with open(path) as f:
                lines = f.read().strip().splitlines()
            self.assertEqual(lines[0], "commande_emise,t_brain,t_decode,t_send,t_exec,label,confidence,rel_forward,rel_left,rel_right,rel_stop")
            self.assertTrue(lines[1].startswith("forward"))

    def test_csv_recorder(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "eeg.csv")
            rec = CSVRecorder(path, Settings().channels)
            src = SimulatedSource(FS)
            ts, data = src.next_chunk(32)
            rec.write(ts, data)
            rec.close()
            with open(path) as f:
                lines = f.read().strip().splitlines()
            self.assertEqual(len(lines), 33)


if __name__ == "__main__":
    unittest.main()


class TestParadigmDecoders(unittest.TestCase):
    def test_factory_loads_only_requested_paradigm(self):
        s = Settings()
        self.assertIsInstance(make_decoder("ssvep", s), SSVEPDecoder)
        self.assertIsInstance(make_decoder("motor-imagery", s), MotorImageryDecoder)
        self.assertIsInstance(make_decoder("p300", s), P300Decoder)

    def test_motor_imagery_left_right(self):
        s = Settings()
        dec = MotorImageryDecoder(s.channels)
        self.assertEqual(dec.decide({"AF7": 20.0, "AF8": 5.0})[0], "left")
        self.assertEqual(dec.decide({"AF7": 5.0, "AF8": 20.0})[0], "right")
        self.assertEqual(dec.decide({"AF7": 1.0, "AF8": 1.0})[0], "stop")

    def test_p300_epoch_scoring(self):
        fs = 256
        dec = P300Decoder(fs)
        t = np.arange(int(0.8 * fs)) / fs
        epoch = np.zeros((len(t), 4))
        epoch[(t >= 0.25) & (t <= 0.45)] += 10.0
        self.assertGreater(dec.score_epoch(epoch), 3.0)
        self.assertLess(dec.score_epoch(np.zeros_like(epoch)), 1.0)

    def test_mi_simulation_emits_commands(self):
        s = Settings()
        s.log_path = os.path.join(tempfile.mkdtemp(), "c.csv")
        source = SimulatedSource(s.sample_rate, paradigm="motor-imagery")
        logger = CommandLogger(s.log_path, freq_names=s.target_freqs.keys())
        pipe = Pipeline(source, s, decoder=make_decoder("motor-imagery", s), logger=logger, paradigm="motor-imagery")
        pipe.run(duration_sec=14.0)
        rows = logger.summary()
        labels = [r["commande_emise"] for r in rows if r["commande_emise"]]
        self.assertIn("left", labels)
        self.assertIn("right", labels)

    def test_p300_simulation_emits_target(self):
        s = Settings()
        s.log_path = os.path.join(tempfile.mkdtemp(), "c.csv")
        source = SimulatedSource(s.sample_rate, paradigm="p300")
        logger = CommandLogger(s.log_path, freq_names=s.target_freqs.keys())
        pipe = Pipeline(source, s, decoder=make_decoder("p300", s), logger=logger, paradigm="p300")
        pipe.run(duration_sec=15.0)
        rows = logger.summary()
        labels = [r["commande_emise"] for r in rows if r["commande_emise"]]
        self.assertIn("right", labels)


def test_pipeline_emet_evenements_gui():
    import queue
    from ssvep_pipeline.acquisition import SimulatedSource
    from ssvep_pipeline.config import Settings
    from ssvep_pipeline.pipeline import Pipeline
    s = Settings()
    q = queue.Queue()
    pipe = Pipeline(SimulatedSource(s.sample_rate), s, event_queue=q)
    pipe.run(duration_sec=3.0)
    events = []
    while not q.empty():
        events.append(q.get_nowait())
    kinds = {e["type"] for e in events}
    assert "window" in kinds
    w = next(e for e in events if e["type"] == "window")
    assert set(w["rel"].keys()) == set(s.target_freqs.keys())
    assert w["trace"].shape[1] == len(s.channels)
    assert w["fs"] == s.sample_rate


def test_pipeline_stop_flag():
    from ssvep_pipeline.acquisition import SimulatedSource
    from ssvep_pipeline.config import Settings
    from ssvep_pipeline.pipeline import Pipeline
    s = Settings()
    flag = {"stop": False}
    pipe = Pipeline(SimulatedSource(s.sample_rate), s, stop_flag=flag)
    flag["stop"] = True
    assert pipe.run(duration_sec=None) == 0


def test_reemission_periodique_commande_stable():
    import queue
    from ssvep_pipeline.acquisition import SimulatedSource
    from ssvep_pipeline.config import Settings
    from ssvep_pipeline.pipeline import Pipeline
    s = Settings()
    s.resend_interval_sec = 0.2
    sent = []
    class FakeLink:
        def send(self, cmd):
            sent.append(cmd)
            return None, None
        def stop(self):
            return None, None
    q = queue.Queue()
    pipe = Pipeline(SimulatedSource(s.sample_rate, paradigm="ssvep"), s, link=FakeLink(), event_queue=q)
    # force une etiquette stable "forward" via le smoother
    pipe.smoother.push("forward"); pipe.smoother.push("forward")
    pipe._emit("forward", 0.9, 100.0)   # 1er envoi
    pipe._emit("forward", 0.9, 100.0)   # meme label, intervalle non ecoule -> ignore
    assert sent == ["forward"]
    import time as _t
    _t.sleep(0.25)
    pipe._emit("forward", 0.9, 100.2)   # intervalle ecoule -> reemis
    assert sent == ["forward", "forward"]
