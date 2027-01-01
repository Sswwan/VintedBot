import time

from contracts import Notifier, Rule, Source


def run_once(source: Source, rules: tuple[Rule, ...], notifier: Notifier) -> None:
    for item in source.fetch():
        if all(rule.accepts(item) for rule in rules):
            notifier.send(item)


def watch(source: Source, rules: tuple[Rule, ...], notifier: Notifier,
          interval: int = 60, cycles: int | None = None) -> None:
    if interval < 1 or (cycles is not None and cycles < 1):
        raise ValueError("Intervalle et nombre de cycles strictement positifs requis")
    while True:
        run_once(source, rules, notifier)
        if cycles is not None:
            cycles -= 1
            if not cycles:
                return
        time.sleep(interval)
