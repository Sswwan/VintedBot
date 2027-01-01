import logging
from typing import Callable
import time

from contracts import Notifier, Rule, Source, TemporarySourceError


def run_once(source: Source, rules: tuple[Rule, ...], notifier: Notifier) -> None:
    for item in source.fetch():
        if all(rule.accepts(item) for rule in rules):
            notifier.send(item)


def watch(source: Source, rules: tuple[Rule, ...], notifier: Notifier,
          interval: int = 60, cycles: int | None = None, *,
          flush: Callable[[], None] | None = None,
          wait: Callable[[int], bool] | None = None,
          status: Callable[[str, int | None], None] = lambda state, delay: None) -> None:
    if interval < 1 or (cycles is not None and cycles < 1):
        raise ValueError("Intervalle et nombre de cycles strictement positifs requis")
    delay = min(interval, 300)
    status("démarrage", None)
    if flush:
        flush()
    while True:
        try:
            status("lecture", None)
            run_once(source, rules, notifier)
        except TemporarySourceError as exc:
            pause = max(interval, delay, exc.retry_after)
            logging.warning("%s — nouvelle lecture dans %d s", exc, pause)
            if flush:
                flush()
            status("reprise", pause)
            if wait is None:
                time.sleep(pause)
            elif wait(pause):
                return
            delay = min(300, delay * 2)
            continue
        except Exception:
            status("suspendue", None)
            raise
        delay = min(interval, 300)
        if flush:
            flush()
        status("succès", None if cycles == 1 else interval)
        if cycles is not None:
            cycles -= 1
            if not cycles:
                return
        if wait is None:
            time.sleep(interval)
        elif wait(interval):
            return
