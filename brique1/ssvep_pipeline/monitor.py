class TerminalMonitor:
    def __init__(self, channels, target_freqs=None):
        self.channels = list(channels)
        self.target_freqs = target_freqs or {}

    def log_sample(self, ts, row, marker=""):
        vals = " ".join(f"{ch}={v:8.3f}" for ch, v in zip(self.channels, row))
        line = f"t={ts:.4f} {vals}"
        if marker:
            line += f"  [{marker}]"
        print(line, flush=True)

    def log_chunk(self, timestamps, data, markers=None, stride=1):
        for i in range(0, len(timestamps), stride):
            marker = markers[i] if markers else ""
            self.log_sample(timestamps[i], data[i], marker)

    def log_window(self, t_brain, rel, label, conf, latency_ms=None):
        freqs = " ".join(
            f"{name}={rel.get(name, 0.0):.4f}" for name in self.target_freqs
        )
        cmd = label if label else "-"
        line = f"[fenetre t={t_brain:.3f}] {freqs} -> commande={cmd} conf={conf:.3f}"
        if latency_ms is not None:
            line += f" latence={latency_ms:.1f}ms"
        print(line, flush=True)
