import argparse
import logging
import os
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Event, Thread, current_thread
from contextlib import closing
from pathlib import Path

from modules.config import load_searches
from modules.dedup import Deduplicated
from modules.console import Console
from modules.dashboard import serve
from modules.discord import Discord, DiscordError
from modules.editor import Editor
from modules.filters import Attributes, Keywords
from modules.monitor import Monitor
from modules.outbox import Outbox, resume, retry
from modules.status import Status, exclusive, report
from modules.preview import describe, preview
from modules.price import MaxPrice
from modules.vinted import VintedError, VintedSource
from orchestrator import watch


def discord_target():
    secret = os.environ.pop("DISCORD_WEBHOOK_URL", "")
    if not secret and os.environ.get("DISCORD_WEBHOOK_FILE"):
        secret = Path(os.environ["DISCORD_WEBHOOK_FILE"]).read_text(encoding="utf-8")
    return Discord(secret)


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


def configured_jobs(args: argparse.Namespace):
    if args.interval is not None or args.max_price is not None:
        raise ValueError("Définir interval et max_price dans le fichier")
    if args.cycles is not None and args.cycles < 1:
        raise ValueError("Nombre de cycles positif requis")
    if not getattr(args, "preview", False) and str(args.db) == ":memory:":
        raise ValueError("Base SQLite sur disque requise pour partager l’historique")
    return {entry.name: job for entry, job in validated(args.config) if not entry.paused}


def validated(path):
    jobs = []
    urls = set()
    for entry in load_searches(path):
        source = VintedSource(entry.url)
        if source.url in urls:
            raise ValueError(f"{entry.name} — URL en double")
        urls.add(source.url)
        rules = build_rules(entry.max_price, entry.include, entry.exclude, entry.brands, entry.sizes)
        jobs.append((entry, (source, rules, entry.interval, entry.price_drops)))
    return jobs


def run_job(args, name, job, discord, stop):
    current_thread().name = name
    source, rules, interval, drops = job
    with closing(sqlite3.connect(args.db, timeout=30)) as db:
        monitor = Monitor(source, source.url, db, price_drops=drops)
        queue = Outbox(db, source.url, discord.channel, discord, search_name=name) if discord else None
        notifier = Deduplicated(db, discord.channel if discord else "console", queue or Console())
        watch(monitor, rules, notifier, interval, args.cycles,
              flush=queue.flush if queue else None, wait=stop.wait,
              status=Status(db, source.url, name))


def manage(args):
    config = args.manage
    if config.resolve() == args.db.resolve() or str(args.db) == ":memory:":
        raise ValueError("Utiliser deux fichiers distincts pour la configuration et la base")
    jobs = validated(config) if config.exists() else []
    discord = discord_target() if args.discord else None
    active = {}

    def worker(entry, job, stop):
        try:
            run_job(args, entry.name, job, discord, stop)
        except (VintedError, sqlite3.Error, ValueError) as exc:
            logging.error("Recherche %s arrêtée — %s", entry.name, exc)

    def apply(entries):
        wanted = {entry for entry, job in entries if not entry.paused}
        for entry in set(active) - wanted:
            stop, thread = active.pop(entry)
            stop.set()
            thread.join()
        for entry, job in entries:
            if entry.paused:
                with closing(sqlite3.connect(args.db, timeout=30)) as db:
                    Status(db, job[0].url, entry.name)("pause")
            elif entry not in active:
                stop = Event()
                thread = Thread(target=worker, args=(entry, job, stop))
                thread.start()
                active[entry] = (stop, thread)

    def test(entries, index):
        entry, (source, rules, _, _) = entries[index]
        return describe(entry.name, source, rules)

    editor = Editor(config, validated, apply, test)
    with exclusive(args.db):
        try:
            apply(jobs)
            serve(args.db, args.port, editor)
        finally:
            with editor.lock:
                for stop, thread in active.values():
                    stop.set()
                for stop, thread in active.values():
                    thread.join()


def run_many(args: argparse.Namespace) -> None:
    jobs = configured_jobs(args)
    if not jobs:
        logging.info("Toutes les recherches sont en pause")
        return
    discord = discord_target() if args.discord else None
    stop = Event()

    def worker(name):
        run_job(args, name, jobs[name], discord, stop)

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
    inputs.add_argument("--retry", type=int, metavar="ID", help="Remettre une alerte isolée en file")
    inputs.add_argument("--resume-discord", action="store_true", help="Réactiver le webhook configuré")
    inputs.add_argument("--manage", type=Path, metavar="JSON", help="Gérer et surveiller les recherches locales")
    inputs.add_argument("--dashboard", action="store_true", help="Tableau local en lecture seule")
    parser.add_argument("--port", type=int, default=8765)
    inputs.add_argument("--status", action="store_true", help="Afficher le dernier état local")
    inputs.add_argument("--config", type=Path, help="Fichier JSON de recherches")
    parser.add_argument("--preview", action="store_true", help="Tester les filtres sans envoi ni historique")
    parser.add_argument("--interval", type=int, help="Pause en secondes (60 par défaut)")
    parser.add_argument("--cycles", type=int, help="Nombre de relevés, référence comprise")
    parser.add_argument("--db", type=Path, default=Path("vinted.sqlite3"))
    parser.add_argument("--discord", action="store_true", help="Envoyer les alertes via DISCORD_WEBHOOK_URL")
    parser.add_argument("--max-price", metavar="EUR", help="Prix maximal inclus, hors frais (ex. 19,99)")
    for flag in ("include", "exclude", "brand", "size"):
        parser.add_argument("--" + flag, action="append", default=[], help="Filtre répétable")
    parser.add_argument("--price-drops", action="store_true", help="Signaler les nouveaux prix les plus bas")
    args = parser.parse_args()
    if args.manage:
        if (args.cycles is not None or args.interval is not None or args.preview or args.price_drops
                or args.max_price is not None or args.include or args.exclude or args.brand or args.size):
            parser.error("Définir les options dans les formulaires de gestion")
        try:
            return manage(args)
        except KeyboardInterrupt:
            return
        except (OSError, sqlite3.Error, ValueError, DiscordError) as exc:
            parser.error(str(exc))
    if args.dashboard:
        if args.preview or args.discord:
            parser.error("Le tableau est en lecture seule")
        try:
            return serve(args.db, args.port)
        except KeyboardInterrupt:
            return
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
    if args.price_drops and (args.config or not args.url or args.preview):
        parser.error("--price-drops exige une URL en surveillance. En JSON utiliser price_drops.")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(threadName)s] %(message)s")
    try:
        if args.retry is not None or args.resume_discord:
            if args.preview:
                parser.error("Action incompatible avec la prévisualisation")
            with closing(sqlite3.connect(args.db.resolve().as_uri() + "?mode=rw", uri=True)) as db:
                if args.retry is not None:
                    retry(db, args.retry)
                else:
                    resume(db, discord_target().channel)
            print("Reprise programmée au prochain traitement de la file")
            return
        if args.preview:
            if args.status or args.cycles is not None or args.interval is not None:
                parser.error("--preview lit une seule page sans planification ni état")
            if args.config:
                if args.include or args.exclude or args.brand or args.size:
                    parser.error("Définir les filtres dans le fichier de recherches")
                jobs = configured_jobs(args)
            else:
                rules = build_rules(args.max_price, args.include, args.exclude, args.brand, args.size)
                jobs = {"Recherche unique": (VintedSource(args.url), rules, None, False)}
            failed = []
            for name, (source, rules, _, _) in jobs.items():
                try:
                    preview(name, source, rules)
                except VintedError as exc:
                    logging.error("%s — %s", name, exc)
                    failed.append(name)
            if failed:
                raise ValueError("Aperçu incomplet — " + ", ".join(failed))
            return
        if args.status:
            return report(args.db)
        with exclusive(args.db):
            if args.config:
                if args.include or args.exclude or args.brand or args.size:
                    parser.error("Définir les filtres dans le fichier de recherches")
                return run_many(args)
            if args.interval is None:
                args.interval = 60
            rules = build_rules(args.max_price, args.include, args.exclude, args.brand, args.size)
            source = VintedSource(args.url)
            with closing(sqlite3.connect(args.db)) as db:
                monitor = Monitor(source, source.url, db, price_drops=args.price_drops)
                status = Status(db, source.url, "Recherche unique")
                if args.discord:
                    discord = discord_target()
                    queue = Outbox(db, source.url, discord.channel, discord, search_name="Recherche unique")
                    watch(monitor, rules, queue, args.interval, args.cycles, flush=queue.flush, status=status)
                else:
                    watch(monitor, rules, Console(), args.interval, args.cycles, status=status)
    except KeyboardInterrupt:
        logging.info("Surveillance arrêtée")
    except (OSError, DiscordError, VintedError, ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    try:
        main()
    except SystemExit as exc:
        # Docker doit pouvoir redémarrer après un crash sans boucler sur un 403.
        if exc.code != 2 or os.environ.get("PAUSE_ON_ERROR") != "1" or "--status" in sys.argv or "--preview" in sys.argv or "--retry" in sys.argv or "--resume-discord" in sys.argv:
            raise
        logging.error("Service suspendu. Corriger la cause et redémarrer le service.")
        try:
            Event().wait()
        except KeyboardInterrupt:
            pass
