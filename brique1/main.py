import argparse
import time

from ssvep_pipeline.acquisition import LSLSource, SimulatedSource
from ssvep_pipeline.config import Settings
from ssvep_pipeline.decoding import make_decoder
from ssvep_pipeline.acquisition import PARADIGMS
from ssvep_pipeline.logging_utils import CommandLogger
from ssvep_pipeline.monitor import TerminalMonitor
from ssvep_pipeline.muse import MuseAutoConnector
from ssvep_pipeline.pipeline import Pipeline
from ssvep_pipeline.transport import CommandLink, CommandLinkUnavailable


def build_source(args, settings):
    if args.simulate:
        return SimulatedSource(settings.sample_rate, paradigm=args.paradigm), None
    if args.muse_auto:
        connector = MuseAutoConnector(mac=args.muse_mac)
        mac = connector.connect()
        print(f"casque appaire ({mac}), connexion BLE laissee a muselsl...")
        connector.start_stream()
        return LSLSource(settings.sample_rate, timeout=settings.stream_timeout_sec), connector
    return LSLSource(settings.sample_rate, timeout=settings.stream_timeout_sec), None


def main():
    parser = argparse.ArgumentParser(description="Décodage EEG temps réel (casque Muse -> commandes TCP)")
    parser.add_argument("--simulate", action="store_true", help="source EEG simulee (sans casque)")
    parser.add_argument("--muse-auto", action="store_true", help="connexion Bluetooth automatique du casque Muse (Muse 2 / Muse S Athena) + flux LSL")
    parser.add_argument("--muse-mac", default=None, help="adresse MAC du casque (optionnel, détectée sinon)")
    parser.add_argument("--host", default=None, help="adresse IP du recepteur de commandes")
    parser.add_argument("--port", type=int, default=None, help="port TCP du recepteur de commandes")
    parser.add_argument("--no-link", action="store_true", help="decodage seul, sans envoi de commandes")
    parser.add_argument("--duration", type=float, default=30.0, help="duree de la session (s), 0 = illimite (Ctrl+C pour arreter)")
    parser.add_argument("--log", default=None, help="fichier CSV de log des commandes")
    parser.add_argument("--calibration", default=None, help="fichier JSON de calibration sujet")
    parser.add_argument("--monitor", action=argparse.BooleanOptionalAction, default=True, help="affiche chaque fenetre de mesure dans le terminal (defaut: on)")
    parser.add_argument("--paradigm", choices=PARADIGMS, default="ssvep", help="paradigme de la session (nomme le fichier de resultats)")
    parser.add_argument("--gui", action=argparse.BooleanOptionalAction, default=False,
                        help="ouvre le tableau de bord graphique live (traces EEG, puissances cibles, confiance, commandes) — necessite python3-tkinter")
    args = parser.parse_args()

    settings = Settings()
    if args.host:
        settings.target_host = args.host
    if args.port:
        settings.target_port = args.port
    if args.log:
        settings.log_path = args.log

    import json
    import os

    baseline = None
    if args.calibration and os.path.exists(args.calibration):
        with open(args.calibration) as f:
            baseline = json.load(f).get("baseline_rel")

    source, muse = build_source(args, settings)
    import datetime

    headset = getattr(muse, "model", None) or getattr(source, "stream_name", "muse").replace(" ", "_").lower()
    if not args.log:
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        settings.log_path = f"results/{headset}_{args.paradigm}_{stamp}.csv"
    decoder = make_decoder(args.paradigm, settings, baseline)
    print(f"decodeur actif: {type(decoder).__name__} (paradigme: {args.paradigm})")
    link = None
    if not args.no_link:
        try:
            link = CommandLink(settings.target_host, settings.target_port, settings.target_timeout_sec).connect()
            print(f"connecte a la cible {settings.target_host}:{settings.target_port}")
        except CommandLinkUnavailable as exc:
            print(f"{exc} -> mode decodage seul (log uniquement)")
    import datetime as _dt
    logger = CommandLogger(settings.log_path, freq_names=settings.target_freqs.keys(), meta={
        "modele": headset,
        "paradigme": args.paradigm,
        "date": _dt.datetime.now().isoformat(timespec="seconds"),
        "fs_hz": settings.sample_rate,
        "canaux": ",".join(settings.channels),
    })
    monitor = TerminalMonitor(settings.channels, settings.target_freqs) if args.monitor else None
    pipeline = Pipeline(source, settings, decoder=decoder, link=link, logger=logger, monitor=monitor, paradigm=args.paradigm)
    print(f"demarrage ({'simulation' if args.simulate else 'LSL'}), duree {args.duration}s, log: {settings.log_path}")
    t0 = time.time()
    if args.gui:
        import queue as _queue
        from ssvep_pipeline.gui import run_with_gui
        q = _queue.Queue()
        pipeline.event_queue = q
        status = f"{headset} | paradigme {args.paradigm} | fs {settings.sample_rate} Hz | canaux {','.join(settings.channels)}"
        run_with_gui(q, pipeline.run, title=f"SSVEP Live — {headset} ({args.paradigm})",
                     status=status,
                     kwargs={"duration_sec": args.duration if args.duration > 0 else None})
        n = 0
    else:
        try:
            n = pipeline.run(duration_sec=args.duration if args.duration > 0 else None)
        except KeyboardInterrupt:
            n = 0
            print("\ninterruption clavier, arret propre...")
    rows = logger.summary()
    print(f"{n} commande(s) emise(s) en {time.time() - t0:.1f}s, {len(rows)} fenetres analysees")
    lats = [r["decode_ms"] for r in rows if r["decode_ms"] is not None]
    if lats:
        print(f"latence decode: moyenne {sum(lats)/len(lats):.1f} ms, max {max(lats):.1f} ms")
    for row in rows:
        if row["commande_emise"]:
            print(f"commande emise: {row['commande_emise']} (conf={row['confidence']}, decode={row['decode_ms']:.1f} ms)")
    logger.close()
    if link is not None:
        link.stop()
        link.close()
    source.close()
    if muse is not None:
        muse.stop()


if __name__ == "__main__":
    main()
