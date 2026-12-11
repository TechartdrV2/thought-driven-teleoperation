import json
import socket
import time


class CommandLinkUnavailable(Exception):
    pass


class CommandLink:
    def __init__(self, host, port, timeout=0.5):
        self.addr = (host, port)
        self.timeout = timeout
        self.sock = None

    def connect(self):
        try:
            self.sock = socket.create_connection(self.addr, timeout=self.timeout)
        except OSError as exc:
            raise CommandLinkUnavailable(f"cible {self.addr} unreachable: {exc}") from exc
        self.sock.settimeout(self.timeout)
        return self

    def send(self, command):
        if self.sock is None:
            raise CommandLinkUnavailable("not connected")
        payload = json.dumps({"command": command, "ts": time.time()}).encode() + b"\n"
        self.sock.sendall(payload)
        t_send = time.time()
        ack = self._read_ack()
        t_exec = self.ack_device_time(ack)
        if t_exec is None:
            t_exec = time.time() if ack else None
        return t_send, t_exec

    def stop(self):
        try:
            return self.send("stop")
        except (CommandLinkUnavailable, OSError):
            return None, None

    def _read_ack(self):
        try:
            data = self.sock.recv(256)
        except (socket.timeout, OSError):
            return None
        if not data:
            return None
        try:
            return json.loads(data.decode().strip())
        except ValueError:
            return None

    @staticmethod
    def ack_device_time(ack):
        if isinstance(ack, dict) and "t" in ack:
            return float(ack["t"]) / 1000.0
        return None

    def close(self):
        if self.sock is not None:
            try:
                self.sock.close()
            finally:
                self.sock = None
