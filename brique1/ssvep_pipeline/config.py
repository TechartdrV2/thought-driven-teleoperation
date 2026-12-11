from dataclasses import dataclass, field

COMMANDS = ("forward", "left", "right", "stop")

TARGET_FREQS = {
    "forward": 8.0,
    "left": 10.0,
    "right": 12.0,
    "stop": 15.0,
}

CHANNELS = ("TP9", "AF7", "AF8", "TP10")


@dataclass
class Settings:
    sample_rate: int = 256
    channels: tuple = CHANNELS
    bandpass_hz: tuple = (1.0, 40.0)
    notch_hz: float = 50.0
    savgol_window_sec: float = 0.02
    savgol_poly: int = 3
    window_sec: float = 2.0
    step_sec: float = 0.5
    confidence_threshold: float = 0.40
    min_snr: float = 2.0
    smoothing_windows: int = 2
    resend_interval_sec: float = 1.0   # reemission periodique de la commande stable (watchdog rover 1 s)
    stream_timeout_sec: float = 1.0
    max_abs_uv: float = 200.0
    commands: tuple = COMMANDS
    target_freqs: dict = field(default_factory=lambda: dict(TARGET_FREQS))
    target_host: str = "192.168.4.1"
    target_port: int = 8080
    target_timeout_sec: float = 0.5
    log_path: str = "logs/commands.csv"
