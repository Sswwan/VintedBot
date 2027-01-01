from contracts import Listing


class Console:
    def send(self, item: Listing) -> None:
        link = f" — {item.url}" if item.url else ""
        print(f"{item.title} — {item.price_cents / 100:.2f} €{link}")
