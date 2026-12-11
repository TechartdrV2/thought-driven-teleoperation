import argparse
import datetime as _dt
import time

from ssvep_pipeline.acquisition import PARADIGMS, AuxLSLSource, CSVRecorder, LSLSource, ParadigmMarkers, SimulatedSource
from ssvep_pipeline.config import Settings
from ssvep_pipeline.monitor import TerminalMonitor
from main import build_source  # reutilise l'auto-connexion Muse (--muse-auto)


def main():
    parser = argparse.ArgumentParser(description="Enregistrement du flux EEG + marqueurs de paradigme en CSV")
    parser.add_argument("--simulate", action="store_true")
    parser.add_argument("--muse-auto", action="store_true", help="connexion Bluetooth automatique du casque Muse (Muse 2 / Muse S Athena) + flux LSL")
    parser.add_argument("--muse-mac", default=None, help="adresse MAC du casque (optionnel, detectee sinon)")
    parser.add_argument("--paradigm", choices=PARADIGMS, default="all",
                        help="ssvep, p300, motor-imagery ou all (tout enregistrer, avec PPG/ACC si Muse S Athena)")
    parser.add_argument("--duration", type=float, default=30.0)
    parser.add_argument("--out", default=None)
    parser.add_argument("--monitor", action="store_true", help="affiche chaque mesure dans le terminal")
    parser.add_argument("--gui", action=argparse.BooleanOptionalAction, default=False,
                        help="ouvre le tableau de bord graphique live (traces EEG + marqueurs) — necessite python3-tkinter")
    args = parser.parse_args()

    settings = Settings()
    out = args.out or f"logs/eeg_{args.paradigm}.csv"
    try:
        source, muse = build_source(args, settings)
    except RuntimeError as exc:
        raise SystemExit(f"ERREUR: {exc}\n-> aucun casque detecte : allume le Muse (LED clignotante) ou lance avec --simulate pour tester sans materiel.")
    except Exception as exc:
        raise SystemExit(f"ERREUR connexion casque: {exc}\n-> --simulate pour tester sans materiel.")
    with_aux = args.paradigm == "all"
    extra_cols = ("marker", "ppg_1", "ppg_2", "ppg_3", "acc_x", "acc_y", "acc_z", "gyro_x", "gyro_y", "gyro_z") if with_aux else ("marker",)
    headset = getattr(source, "stream_name", "muse").replace(" ", "_").lower()
    recorder = CSVRecorder(out, settings.channels, extra_cols=extra_cols, meta={
        "modele": headset,
        "paradigme": args.paradigm,
        "date": _dt.datetime.now().isoformat(timespec="seconds"),
        "fs_hz": settings.sample_rate,
    })
    aux = None if args.simulate else AuxLSLSource() if with_aux else None
    last_aux = {}
    markers = ParadigmMarkers(args.paradigm, settings.sample_rate)
    monitor = TerminalMonitor(settings.channels) if args.monitor else None

    gui_q = None
    if args.gui:
        import queue as _queue
        gui_q = _queue.Queue()

    def record_loop():
        started = time.time()
        n = 0
        while time.time() - started < args.duration:
            chunk = source.next_chunk()
            if chunk is None:
                continue
            timestamps, data = chunk
            ms = markers.next(len(timestamps))
            n = len(timestamps)
            if with_aux:
                if args.simulate:
                    aux_chunk = source.next_aux(n)
                else:
                    aux_chunk = aux.next_aux(n) if aux is not None else {}
                for t, arr in aux_chunk.items():
                    if len(arr):
                        last_aux[t] = arr[-1]
                has_aux = (aux is not None and len(aux.inlets)) or args.simulate
                if has_aux:
                    ppg = last_aux.get("PPG", [0.0, 0.0, 0.0])
                    acc = last_aux.get("ACC", [0.0, 0.0, 0.0])
                    gyro = last_aux.get("GYRO", [0.0, 0.0, 0.0])
                    extras = [[m, *ppg, *acc, *gyro] for m in ms]
                else:
                    extras = [[m, "", "", "", "", "", "", "", "", ""] for m in ms]
            else:
                extras = [[m] for m in ms]
            recorder.write(timestamps, data[:, : len(settings.channels)], extras)
            if gui_q is not None:
                gui_q.put({"type": "trace", "trace": data[:, : len(settings.channels)],
                           "fs": settings.sample_rate, "markers": [m for m in ms if m]})
            if monitor is not None:
                monitor.log_chunk(timestamps, data[:, : len(settings.channels)], ms, stride=max(1, settings.sample_rate // 4))
            n += len(timestamps)
        return n

    if args.gui:
        import threading
        from ssvep_pipeline.gui import EEGDashboard
        th = threading.Thread(target=record_loop, daemon=True)
        th.start()
        dash = EEGDashboard(gui_q, title=f"Enregistrement live — {headset} ({args.paradigm})",
                            status=f"{headset} | {args.paradigm} | fs {settings.sample_rate} Hz | out: {out}")
        dash.run()
        th.join(timeout=2.0)
        n = 0
    else:
        n = record_loop()

    recorder.close()
    source.close()
    if aux is not None:
        aux.close()
    if muse is not None:
        muse.stop()
    print(f"{n} echantillons enregistres (paradigme: {args.paradigm}) dans {out}")


if __name__ == "__main__":
    main()
