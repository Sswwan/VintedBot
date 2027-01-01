import argparse
import logging
import sqlite3
from pathlib import Path

from modules.console import Console
from modules.monitor import Monitor
from modules.vinted import VintedError, VintedSource
from orchestrator import watch


def main() -> None:
    parser = argparse.ArgumentParser(description="Surveiller une recherche Vinted")
    parser.add_argument("url")
    parser.add_argument("--interval", type=int, default=60, help="Pause en secondes (60 par défaut)")
    parser.add_argument("--cycles", type=int, help="Nombre de relevés, référence comprise")
    parser.add_argument("--db", type=Path, default=Path("vinted.sqlite3"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    try:
        source = VintedSource(args.url)
        monitor = Monitor(source, source.url, args.db)
        watch(monitor, (), Console(), args.interval, args.cycles)
    except KeyboardInterrupt:
        logging.info("Surveillance arrêtée")
    except (VintedError, ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
