from contracts import Notifier, Rule, Source


def run_once(source: Source, rules: tuple[Rule, ...], notifier: Notifier) -> None:
    for item in source.fetch():
        if all(rule.accepts(item) for rule in rules):
            notifier.send(item)
