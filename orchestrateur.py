import argparse
import csv
import io
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))

IP_RE = re.compile(r"^(\d{1,3}\.){3}\d{1,3}$")


def load_config(path):
    with open(path) as f:
        return json.load(f)


def send_command(host, port, command, timeout=1.0):
    try:
        with socket.create_connection((host, port), timeout=timeout) as s:
            s.sendall(json.dumps({"command": command}).encode() + b"\n")
            s.settimeout(timeout)
            try:
                s.recv(256)
            except OSError:
                pass
        return True
    except OSError as exc:
        print(f"[orchestrateur] envoi '{command}' vers {host}:{port} echoue: {exc}")
        return False


def check_rover_stream(host, timeout=2.0):
    try:
        req = urllib.request.Request(f"http://{host}/stream", method="HEAD")
        urllib.request.urlopen(req, timeout=timeout)
        return True
    except Exception:
        try:
            urllib.request.urlopen(f"http://{host}/", timeout=timeout)
            return True
        except Exception as exc:
            print(f"[orchestrateur] rover {host} injoignable (stream video): {exc}")
            return False


def sync_clock(host, port, name, samples=3, timeout=1.0):
    offsets = []
    for _ in range(samples):
        t0 = time.time()
        try:
            with socket.create_connection((host, port), timeout=timeout) as s:
                s.sendall(json.dumps({"ping": t0}).encode() + b"\n")
                s.settimeout(timeout)
                data = s.recv(256)
            t1 = time.time()
            pong = json.loads(data.decode().strip()).get("pong")
            if pong is not None:
                rtt = t1 - t0
                offsets.append(float(pong) - (t0 + rtt / 2.0))
        except (OSError, ValueError) as exc:
            print(f"[orchestrateur] synchro {name} echouee: {exc}")
    if not offsets:
        return None
    offsets.sort()
    off = offsets[len(offsets) // 2]
    print(f"[orchestrateur] horloge {name} ({host}:{port}): offset = {off * 1000:.1f} ms (mediane de {len(offsets)} echos)")
    return off


def check_port(host, port, timeout=1.0):
    try:
        socket.create_connection((host, port), timeout=timeout).close()
        return True
    except OSError as exc:
        print(f"[orchestrateur] {host}:{port} injoignable: {exc}")
        return False


def ask_ip(console, prompt, default):
    while True:
        val = console.input(f"[bold cyan]{prompt}[/bold cyan] [dim](defaut: {default})[/dim] ").strip() or default
        if IP_RE.match(val) and all(0 <= int(p) <= 255 for p in val.split(".")):
            return val
        console.print(f"[red]Adresse IP invalide: {val!r}[/red]")


def interactive_config(cfg_path):
    from rich.console import Console
    from rich.panel import Panel
    from rich.table import Table
    from rich import box

    console = Console()
    example = os.path.join(ROOT, "config.example.json")
    base = load_config(example)
    console.print()
    console.print(Panel.fit(
        "[bold white]PROJET 1 — TELEOPERATION PAR LA PENSEE[/bold white]\n"
        "[dim]orchestrateur des 3 briques : casque EEG · decodeur · rover · VR[/dim]",
        border_style="cyan", box=box.DOUBLE, padding=(1, 4)))
    console.print("[dim]Le casque (Muse 2 / Muse S Athena) est detecte automatiquement — rien a saisir.[/dim]\n")

    table = Table(box=box.SIMPLE, show_header=False)
    table.add_column(style="bold cyan")
    table.add_column()
    table.add_row("Rover (ESP32-CAM)", "IP du vehicule, port 8080 — ex. 192.168.4.1")
    table.add_row("Casque VR (Quest 3)", "IP du Quest, port 8081 — l'app brique 2 doit tourner dessus")
    table.add_row("Paradigme", "ssvep (defaut) / p300 / motor-imagery")
    table.add_row("Duree", "duree de la session en secondes")
    console.print(table)
    console.print()

    rover_host = ask_ip(console, "IP du rover", base["rover_host"])
    quest_host = ask_ip(console, "IP du casque VR (Quest)", base["quest_host"])
    paradigm = console.input(f"[bold cyan]Paradigme[/bold cyan] [dim](ssvep/p300/motor-imagery, defaut: ssvep)[/dim] ").strip() or "ssvep"
    while paradigm not in ("ssvep", "p300", "motor-imagery"):
        console.print("[red]Choix invalide.[/red]")
        paradigm = console.input(f"[bold cyan]Paradigme[/bold cyan] [dim](ssvep/p300/motor-imagery)[/dim] ").strip()
    limite = console.input(f"[bold cyan]Limiter la duree de la session ?[/bold cyan] [dim](o/n, defaut: o)[/dim] ").strip().lower() or "o"
    if limite in ("n", "non", "no"):
        duration = None
        console.print(Panel(
            "[bold yellow]Session en continu (sans limite de duree).[/bold yellow]\n"
            "[dim]Note scientifique : la fixation repetee de stimuli clignotants peut provoquer une\n"
            "fatigue visuelle en session prolongee. Il est recommande de borner la session et de\n"
            "prevoir des pauses regulieres entre les essais.[/dim]",
            title="[bold]Avertissement[/bold]", border_style="yellow"))
    else:
        duration = console.input(f"[bold cyan]Duree (s)[/bold cyan] [dim](defaut: {base['duration_sec']})[/dim] ").strip() or str(base["duration_sec"])
        try:
            duration = float(duration)
        except ValueError:
            duration = float(base["duration_sec"])

    cfg = {
        "brique1_dir": "brique1",
        "rover_host": rover_host,
        "rover_port": base["rover_port"],
        "quest_host": quest_host,
        "quest_port": base["quest_port"],
        "paradigm": paradigm,
        "duration_sec": duration,
        "calibration": None,
    }
    with open(cfg_path, "w") as f:
        json.dump(cfg, f, indent=2)
    console.print(f"\n[green]Configuration enregistree dans {os.path.basename(cfg_path)}[/green]")
    console.print(Panel(
        f"rover  [bold]{rover_host}[/bold]:8080\nquest  [bold]{quest_host}[/bold]:8081\n"
        f"paradigme [bold]{paradigm}[/bold] · duree [bold]{'illimitee (Ctrl+C pour arreter)' if duration is None else f'{duration:.0f}s'}[/bold]",
        title="[bold]Recapitulatif[/bold]", border_style="green"))
    return cfg


class CommandRelay(threading.Thread):
    def __init__(self, csv_path, quest_host, quest_port):
        super().__init__(daemon=True)
        self.csv_path = csv_path
        self.quest = (quest_host, quest_port)
        self.last_sent = None
        self.offset = 0
        self.stopped = False

    def run(self):
        while not self.stopped:
            if os.path.exists(self.csv_path):
                with open(self.csv_path, newline="") as f:
                    f.seek(self.offset)
                    chunk = f.read()
                    self.offset = f.tell()
                lines = [l for l in chunk.splitlines() if l and not l.lstrip().lstrip('"').startswith("#")]
                if lines and lines[0].startswith("commande_emise"):
                    lines = lines[1:]
                for row in csv.DictReader(io.StringIO("commande_emise\n" + "\n".join(lines))):
                    cmd = row.get("commande_emise", "")
                    if cmd and cmd != self.last_sent:
                        self.last_sent = cmd
                        print(f"[orchestrateur] commande '{cmd}' relayee vers le casque VR {self.quest[0]}:{self.quest[1]}")
                        send_command(self.quest[0], self.quest[1], cmd)
            time.sleep(0.2)

    def stop(self):
        self.stopped = True


def summarize(csv_path, rover_offset=None):
    if not os.path.exists(csv_path):
        return
    with open(csv_path, newline="") as f:
        clean = "".join(l for l in f if not l.lstrip().lstrip('"').startswith("#"))
    rows = list(csv.DictReader(io.StringIO(clean)))
    lats = [(float(r["t_decode"]) - float(r["t_brain"])) * 1000 for r in rows if r.get("t_decode") and r.get("t_brain")]
    cmds = [r["commande_emise"] for r in rows if r.get("commande_emise")]
    print(f"[orchestrateur] {len(rows)} fenetres, {len(cmds)} commande(s): {cmds}")
    if lats:
        print(f"[orchestrateur] latence decode moyenne {sum(lats)/len(lats):.1f} ms, max {max(lats):.1f} ms")


def main():
    parser = argparse.ArgumentParser(description="Orchestrateur: synchronise casque EEG, decodeur, rover et VR")
    parser.add_argument("--config", default=os.path.join(ROOT, "config.json"))
    parser.add_argument("--simulate", action="store_true", help="mode sans materiel (brique 1 en simulation, pas de rover/Quest)")
    parser.add_argument("--duration", type=float, default=None)
    parser.add_argument("--no-ui", action="store_true", help="desactive l'interface interactive")
    parser.add_argument("--wait", type=float, default=None, help="duree max d'attente des briques (s), defaut: config wait_sec ou 60")
    args = parser.parse_args()

    cfg_path = args.config
    if not os.path.exists(cfg_path) and not args.no_ui:
        cfg = interactive_config(cfg_path)
    else:
        if not os.path.exists(cfg_path):
            print(f"config manquante: lancer sans --no-ui pour l'interface, ou copier config.example.json -> {cfg_path}")
            sys.exit(1)
        cfg = load_config(cfg_path)
    brique1 = os.path.join(ROOT, cfg.get("brique1_dir", "brique1"))
    rover = (cfg.get("rover_host", "192.168.4.1"), int(cfg.get("rover_port", 8080)))
    quest = (cfg.get("quest_host", "192.168.4.10"), int(cfg.get("quest_port", 8081)))
    paradigm = cfg.get("paradigm", "ssvep")
    duration = args.duration if args.duration is not None else cfg.get("duration_sec", 60)
    if duration is not None and duration <= 0:
        duration = None

    if not os.path.exists(os.path.join(brique1, "main.py")):
        sys.exit(f"brique 1 introuvable dans {brique1}")

    offsets = {}
    if not args.simulate:
        wait_sec = args.wait if args.wait is not None else float(cfg.get("wait_sec", 60))
        deadline = time.time() + wait_sec
        print(f"[orchestrateur] attente (max {wait_sec:.0f}s) : casque EEG Muse allumé à proximité, rover (brique 3) allumé, et casque VR Quest 3 avec l'app brique 2 lancée...")
        rover_ok = False
        while time.time() < deadline:
            if check_rover_stream(rover[0]):
                rover_ok = True
                break
            print(f"[orchestrateur] rover {rover[0]} pas encore joignable, nouvel essai dans 3 s...")
            time.sleep(3)
        if not rover_ok:
            sys.exit(f"rover {rover[0]} injoignable apres {wait_sec:.0f}s: verifier l'IP dans config.json et le firmware (brique 3)")
        print(f"[orchestrateur] rover OK ({rover[0]})")
        quest_ok = False
        while time.time() < deadline:
            if check_port(*quest):
                quest_ok = True
                break
            print(f"[orchestrateur] casque VR (Quest {quest[0]}:{quest[1]}) pas encore joignable, nouvel essai dans 3 s...")
            time.sleep(3)
        if not quest_ok:
            print(f"[orchestrateur] avertissement: casque VR (Quest {quest[0]}:{quest[1]}) injoignable apres attente — l'app brique 2 tourne-t-elle bien sur le Quest 3 ? Le relay VR sera inactif.")
        print("[orchestrateur] synchronisation des horloges (echo bidirectionnel)...")
        offsets["rover"] = sync_clock(rover[0], rover[1], "rover")
        if quest_ok:
            offsets["quest"] = sync_clock(quest[0], quest[1], "quest")
    else:
        print("[orchestrateur] mode simulation: pas de preflight rover/Quest")

    import datetime
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    log_path = os.path.join(ROOT, "logs", f"session_{paradigm}_{stamp}.csv")
    os.makedirs(os.path.dirname(log_path), exist_ok=True)

    cmd = [sys.executable, os.path.join(brique1, "main.py"),
           "--paradigm", paradigm, "--duration", str(duration if duration is not None else 0), "--log", log_path]
    if args.simulate:
        cmd.append("--simulate")
        cmd.append("--no-link")
    else:
        cmd += ["--muse-auto", "--host", rover[0], "--port", str(rover[1])]
        if cfg.get("calibration"):
            cmd += ["--calibration", os.path.join(ROOT, cfg["calibration"])]
    print(f"[orchestrateur] lancement brique 1: {' '.join(cmd)}")
    proc = subprocess.Popen(cmd, cwd=brique1)

    relay = None
    if not args.simulate:
        relay = CommandRelay(log_path, quest[0], quest[1])
        relay.start()

    def watchdog():
        while proc.poll() is None:
            time.sleep(1)
        if not args.simulate:
            print("[orchestrateur] decodeur arrete -> stop de securite envoye au rover")
            send_command(rover[0], rover[1], "stop")

    threading.Thread(target=watchdog, daemon=True).start()
    rc = proc.wait()
    if relay is not None:
        relay.stop()
    if not args.simulate:
        send_command(rover[0], rover[1], "stop")
    print(f"[orchestrateur] session terminee (rc={rc}), log: {log_path}")
    if offsets:
        with open(log_path, "a", newline="") as f:
            w = csv.writer(f)
            for k, v in offsets.items():
                if v is not None:
                    w.writerow([f"# offset_{k}_s={v:.6f}"])
        print(f"[orchestrateur] offsets horloges enregistres dans {log_path}")
    summarize(log_path, offsets.get("rover"))


if __name__ == "__main__":
    main()
