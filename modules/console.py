from contracts import Listing


class Console:
    def send(self, item: Listing) -> None:
        link = f" — {item.url}" if item.url else ""
        price = item.price_change or f"{item.price_cents / 100:.2f} €"
        print(f"{item.title} — {price}{link}")
