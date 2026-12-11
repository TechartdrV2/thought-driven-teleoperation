import csv
import os
import time

BASE_HEADER = ["commande_emise", "t_brain", "t_decode", "t_send", "t_exec", "label", "confidence"]


class CommandLogger:
    def __init__(self, path, freq_names=(), meta=None):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self.path = path
        self.freq_names = list(freq_names)
        self._new = not os.path.exists(path)
        self._file = open(path, "a", newline="")
        self._writer = csv.writer(self._file)
        if self._new:
            for k, v in (meta or {}).items():
                self._writer.writerow([f"# {k}={v}"])
            self._writer.writerow(BASE_HEADER + [f"rel_{n}" for n in self.freq_names])
            self._file.flush()

    def log_window(self, t_brain, t_decode, label, confidence, rel, command_sent=""):
        self._writer.writerow([
            command_sent,
            f"{t_brain:.6f}",
            f"{t_decode:.6f}",
            "",
            "",
            label if label else "",
            f"{confidence:.4f}",
            *[f"{rel.get(n, 0.0):.6f}" for n in self.freq_names],
        ])
        self._file.flush()

    def log_command(self, command, t_brain, t_decode, t_send=None, t_exec=None, confidence=0.0):
        self._writer.writerow([
            command,
            f"{t_brain:.6f}" if t_brain is not None else "",
            f"{t_decode:.6f}" if t_decode is not None else "",
            f"{t_send:.6f}" if t_send is not None else "",
            f"{t_exec:.6f}" if t_exec is not None else "",
            command,
            f"{confidence:.4f}",
            *["" for _ in self.freq_names],
        ])
        self._file.flush()

    def close(self):
        self._file.close()

    def summary(self):
        import io

        rows = []
        with open(self.path, newline="") as f:
            clean = "".join(l for l in f if not l.lstrip().lstrip('"').startswith("#"))
        for row in csv.DictReader(io.StringIO(clean)):
            if row["t_decode"] and row["t_brain"]:
                    rows.append({
                        "label": row["label"], "commande_emise": row["commande_emise"], "confidence": row["confidence"],
                        "decode_ms": (float(row["t_decode"]) - float(row["t_brain"])) * 1000.0,
                        "send_ms": (float(row["t_send"]) - float(row["t_decode"])) * 1000.0 if row["t_send"] else None,
                        "exec_ms": (float(row["t_exec"]) - float(row["t_send"])) * 1000.0 if row["t_exec"] and row["t_send"] else None,
                    })
        return rows


class Clock:
    @staticmethod
    def now():
        return time.time()
