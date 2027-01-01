"""Diagnostic sans historique, notification ni écriture."""
from collections import defaultdict

from contracts import DiagnosticRule, Listing, Source


def preview(name: str, source: Source, rules: tuple[DiagnosticRule, ...]) -> None:
    items = list(source.fetch())
    groups = defaultdict(list)
    accepted = []
    for item in items:
        reasons = [reason for rule in rules for reason in rule.reasons(item)]
        if not reasons:
            accepted.append(item)
        for reason in reasons:
            groups[reason].append(item)

    print(f"\n{name} — Lecture {len(items)} | Retenues {len(accepted)} | "
          f"Rejetées {len(items) - len(accepted)}")
    print("Historique ignoré. Une annonce retenue peut déjà être connue.")
    for label, rows in [("Retenues", accepted), *groups.items()]:
        if not rows:
            continue
        print(f"{label} ({len(rows)})")
        for item in rows[:3]:
            print(f"  {item.title} — {item.price_cents / 100:.2f} € — "
                  f"{item.brand or 'marque inconnue'} — {item.size or 'taille inconnue'} "
                  f"{item.url or '#' + item.id}")
    if groups:
        print("Une annonce peut cumuler plusieurs motifs.")
