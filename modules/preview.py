"""Diagnostic sans historique, notification ni écriture."""
from collections import defaultdict

from contracts import DiagnosticRule, Listing, Source


def describe(name: str, source: Source, rules: tuple[DiagnosticRule, ...]) -> str:
    lines = []
    items = list(source.fetch())
    groups = defaultdict(list)
    accepted = []
    for item in items:
        reasons = [reason for rule in rules for reason in rule.reasons(item)]
        if not reasons:
            accepted.append(item)
        for reason in reasons:
            groups[reason].append(item)

    lines.append(f"\n{name} — Lecture {len(items)} | Retenues {len(accepted)} | "
          f"Rejetées {len(items) - len(accepted)}")
    lines.append("Historique ignoré. Une annonce retenue peut déjà être connue.")
    for label, rows in [("Retenues", accepted), *groups.items()]:
        if not rows:
            continue
        lines.append(f"{label} ({len(rows)})")
        for item in rows[:3]:
            lines.append(f"  {item.title} — {item.price_cents / 100:.2f} € — "
                  f"{item.brand or 'marque inconnue'} — {item.size or 'taille inconnue'} "
                  f"{item.url or '#' + item.id}")
    if groups:
        lines.append("Une annonce peut cumuler plusieurs motifs.")
    return "\n".join(lines)


def preview(name: str, source: Source, rules: tuple[DiagnosticRule, ...]) -> None:
    print(describe(name, source, rules))
