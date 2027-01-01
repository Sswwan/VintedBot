from contracts import Listing
from modules.catalog import Catalog
from modules.console import Console
from modules.price import MaxPrice
from orchestrator import run_once


if __name__ == "__main__":
    source = Catalog((Listing("1", "Veste", 1800), Listing("2", "Sac", 3500)))
    run_once(source, (MaxPrice(2000),), Console())
