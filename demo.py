import argparse
from pathlib import Path

from contracts import Listing, Source
from modules.catalog import Catalog
from modules.console import Console
from modules.price import MaxPrice
from modules.vinted import VintedError, VintedSource, parse_catalog
from orchestrator import run_once


def main() -> None:
    parser = argparse.ArgumentParser(description="Afficher une page de résultats Vinted")
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("url", nargs="?")
    inputs.add_argument("--html", type=Path, help="Page de recherche enregistrée")
    args = parser.parse_args()
    source: Source
    try:
        if args.url:
            source = VintedSource(args.url)
        elif args.html:
            source = Catalog(tuple(parse_catalog(args.html.read_text(encoding="utf-8"))))
        else:
            source = Catalog((Listing("1", "Veste", 1800), Listing("2", "Sac", 3500)))
        rules = () if args.url or args.html else (MaxPrice(2000),)
        run_once(source, rules, Console())
    except (VintedError, ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
