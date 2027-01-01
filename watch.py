import argparse
import logging
import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Event, current_thread
from contextlib import closing
from pathlib import Path

from modules.config import load_searches
from modules.dedup import Deduplicated
from modules.console import Console
from modules.discord import Discord, DiscordError
from modules.filters import Attributes, Keywords
from modules.monitor import Monitor
from modules.outbox import Outbox
from modules.price import MaxPrice
from modules.vinted import VintedError, VintedSource
from orchestrator import watch


def build_rules(max_price, include, exclude, brands, sizes):
    rules = []
    if max_price is not None:
        rules.append(MaxPrice.from_euros(max_price))
    if include or exclude:
        rules.append(Keywords(tuple(include), tuple(exclude)))
    if brands or sizes:
        if any(not value.strip() for value in (*brands, *sizes)):
            raise ValueError("Marque ou taille vide")
        rules.append(Attributes(tuple(brands), tuple(sizes)))
    return tuple(rules)


def run_many(args: argparse.Namespace) -> None:
    if args.interval is not None or args.max_price is not None:
        raise ValueError("Définir interval et max_price dans le fichier")
    if args.cycles is not None and args.cycles < 1:
        raise ValueError("Nombre de cycles positif requis")
    if str(args.db) == ":memory:":
        raise ValueError("Base SQLite sur disque requise pour partager l’historique")
    jobs = {}
    urls = set()
    for search in load_searches(args.config):
        source = VintedSource(search.url)
        if source.url in urls:
            raise ValueError(f"{search.name} — URL en double")
        urls.add(source.url)
        rules = build_rules(search.max_price, search.include, search.exclude, search.brands, search.sizes)
        jobs[search.name] = (source, rules, search.interval)

    discord = Discord(os.environ.pop("DISCORD_WEBHOOK_URL", "")) if args.discord else None
    stop = Event()

    def worker(name: str) -> None:
        current_thread().name = name
        source, rules, interval = jobs[name]
        with closing(sqlite3.connect(args.db, timeout=30)) as db:
            monitor = Monitor(source, source.url, db)
            queue = Outbox(db, source.url, discord.channel, discord) if discord else None
            notifier = Deduplicated(db, discord.channel if discord else "console", queue or Console())
            watch(monitor, rules, notifier, interval, args.cycles,
                  flush=queue.flush if queue else None, wait=stop.wait)

    failed = []
    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        try:
            tasks = {pool.submit(worker, name): name for name in jobs}
            for task in as_completed(tasks):
                try:
                    task.result()
                except (VintedError, sqlite3.Error, ValueError) as exc:
                    failed.append(tasks[task])
                    logging.error("Recherche %s arrêtée — %s", tasks[task], exc)
        finally:
            stop.set()
    if failed:
        raise ValueError("Recherches arrêtées — " + ", ".join(failed))


def main() -> None:
    parser = argparse.ArgumentParser(description="Surveiller une recherche Vinted")
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("url", nargs="?")
    inputs.add_argument("--config", type=Path, help="Fichier JSON de recherches")
    parser.add_argument("--interval", type=int, help="Pause en secondes (60 par défaut)")
    parser.add_argument("--cycles", type=int, help="Nombre de relevés, référence comprise")
    parser.add_argument("--db", type=Path, default=Path("vinted.sqlite3"))
    parser.add_argument("--discord", action="store_true", help="Envoyer les alertes via DISCORD_WEBHOOK_URL")
    parser.add_argument("--max-price", metavar="EUR", help="Prix maximal inclus, hors frais (ex. 19,99)")
    for flag in ("include", "exclude", "brand", "size"):
        parser.add_argument("--" + flag, action="append", default=[], help="Filtre répétable")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(threadName)s] %(message)s")
    try:
        if args.config:
            if args.include or args.exclude or args.brand or args.size:
                parser.error("Définir les filtres dans le fichier de recherches")
            return run_many(args)
        if args.interval is None:
            args.interval = 60
        rules = build_rules(args.max_price, args.include, args.exclude, args.brand, args.size)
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
    except (OSError, DiscordError, VintedError, ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
