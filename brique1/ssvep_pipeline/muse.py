import re
import subprocess
import time


class MuseAutoConnector:
    def __init__(self, mac=None, scan_timeout=30, connect_timeout=45, stream_wait=40):
        self.mac = mac
        self.scan_timeout = scan_timeout
        self.connect_timeout = connect_timeout
        self.stream_wait = stream_wait
        self.muselsl_proc = None
        self.model = "muse"
        self._stopped = True
        self._stream_log = None

    @staticmethod
    def parse_muse(devices_output):
        for line in devices_output.splitlines():
            m = re.match(r"Device\s+([0-9A-Fa-f:]{17})\s+(.*)", line.strip())
            if m and "muse" in m.group(2).lower():
                return m.group(1).upper(), m.group(2).strip()
        return None, None

    @staticmethod
    def parse_muses(devices_output):
        out = []
        for line in devices_output.splitlines():
            m = re.match(r"Device\s+([0-9A-Fa-f:]{17})\s+(.*)", line.strip())
            if m and "muse" in m.group(2).lower():
                out.append((m.group(1).upper(), m.group(2).strip()))
        return out

    @staticmethod
    def detect_model(name):
        n = (name or "").lower().replace(" ", "")
        if "athena" in n or "muses" in n:
            return "muse_s_athena"
        if "muse" in n:
            return "muse_2"
        return "muse"

    @staticmethod
    def parse_muse_mac(devices_output):
        return MuseAutoConnector.parse_muse(devices_output)[0]

    def _bt(self, *args):
        return subprocess.run(
            ["bluetoothctl", *args], capture_output=True, text=True, timeout=30
        ).stdout

    def _scan(self, duration):
        proc = subprocess.Popen(
            ["bluetoothctl"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        self._scan_output = ""
        try:
            proc.stdin.write("power on\nagent on\nscan on\n")
            proc.stdin.flush()
            time.sleep(duration)
            proc.stdin.write("scan off\nquit\n")
            proc.stdin.flush()
            self._scan_output = proc.stdout.read()
        finally:
            proc.terminate()
        return self._scan_output

    def find_candidates(self):
        if self.mac:
            return [(self.mac.upper(), "force")]
        self._bt("power", "on")
        self._bt("agent", "on")
        print(f"scan Bluetooth pendant {self.scan_timeout}s (casque Muse allume, LED clignotante si 1er appairage) ...")
        scan_out = self._scan(self.scan_timeout)
        scanned = self.parse_muses(scan_out)
        known = self.parse_muses(self._bt("devices"))
        seen = set()
        ordered = []
        for mac, name in scanned + known:
            if mac not in seen:
                seen.add(mac)
                ordered.append((mac, name))
        return ordered

    def find_mac(self):
        candidates = self.find_candidates()
        if not candidates:
            raise RuntimeError(
                "Casque Muse introuvable en Bluetooth. Mets le casque allume "
                "(LED clignotante si 1er appairage) ou precise --muse-mac AA:BB:CC:DD:EE:FF"
            )
        for mac, name in candidates:
            self._bt("pair", mac)
            self._bt("trust", mac)
            self._bt("connect", mac)
            deadline = time.time() + min(self.connect_timeout, 15)
            alive = False
            while time.time() < deadline:
                if "Connected: yes" in self._bt("info", mac):
                    alive = True
                    break
                time.sleep(1)
            self._bt("disconnect", mac)
            if alive:
                self.model = self.detect_model(name)
                print(f"casque detecte et vivant: {name} ({self.model}) [{mac}]")
                return mac
            print(f"casque {name} [{mac}] ne repond pas (eteint ?) -> on l'oublie")
            self._bt("remove", mac)
        raise RuntimeError("aucun casque Muse vivant detecte")

    def connect(self):
        mac = self.find_mac()
        self._bt("pair", mac)
        self._bt("trust", mac)
        self._bt("disconnect", mac)
        self.mac = mac
        return mac

    def _launch(self):
        self._stream_log = open("muselsl.log", "a")
        cmd = ["muselsl", "stream", "-b", "bleak", "--retries", "50", "--ppg", "--acc", "--gyro"]
        if self.mac:
            cmd += ["-a", self.mac]
        self.muselsl_proc = subprocess.Popen(
            cmd,
            stdout=self._stream_log,
            stderr=subprocess.STDOUT,
        )

    def _supervise(self):
        while not self._stopped:
            time.sleep(5)
            if self.muselsl_proc is not None and self.muselsl_proc.poll() is not None:
                print("muselsl arrete, relance...")
                self._launch()

    def start_stream(self):
        self._stopped = False
        self._launch()
        import threading

        threading.Thread(target=self._supervise, daemon=True).start()
        from pylsl import resolve_byprop

        deadline = time.time() + self.stream_wait
        while time.time() < deadline:
            if resolve_byprop("type", "EEG", timeout=2.0):
                print("flux LSL Muse detecte")
                return True
            if self.muselsl_proc.poll() is not None:
                break
            time.sleep(1)
        self._stream_log.flush()
        with open("muselsl.log") as f:
            tail = "".join(f.readlines()[-15:])
        raise RuntimeError(
            "flux LSL Muse non detecte. Sortie de 'muselsl stream' (voir muselsl.log):\n" + tail
        )

    def stop(self):
        self._stopped = True
        if self.muselsl_proc is not None:
            self.muselsl_proc.terminate()
            self.muselsl_proc = None
        if getattr(self, "_stream_log", None) is not None:
            self._stream_log.close()
            self._stream_log = None
