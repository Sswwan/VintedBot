import argparse
import logging
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from modules.console import Console
from modules.discord import Discord, DiscordError
from modules.monitor import Monitor
from modules.outbox import Outbox
from modules.price import MaxPrice
from modules.vinted import VintedError, VintedSource
from orchestrator import watch


def main() -> None:
    parser = argparse.ArgumentParser(description="Surveiller une recherche Vinted")
    parser.add_argument("url")
    parser.add_argument("--interval", type=int, default=60, help="Pause en secondes (60 par défaut)")
    parser.add_argument("--cycles", type=int, help="Nombre de relevés, référence comprise")
    parser.add_argument("--db", type=Path, default=Path("vinted.sqlite3"))
    parser.add_argument("--discord", action="store_true", help="Envoyer les alertes via DISCORD_WEBHOOK_URL")
    parser.add_argument("--max-price", metavar="EUR", help="Prix maximal inclus, hors frais (ex. 19,99)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    try:
        rules = (MaxPrice.from_euros(args.max_price),) if args.max_price is not None else ()
        source = VintedSource(args.url)
        with closing(sqlite3.connect(args.db)) as db:
            monitor = Monitor(source, source.url, db)
            if args.discord:
                discord = Discord(os.environ.pop("DISCORD_WEBHOOK_URL", ""))
                queue = Outbox(db, source.url, discord.channel, discord)
                watch(monitor, rules, queue, args.interval, args.cycles, flush=queue.flush)
            else:
                watch(monitor, rules, Console(), args.interval, args.cycles)
    except KeyboardInterrupt:
        logging.info("Surveillance arrêtée")
    except (DiscordError, VintedError, ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
