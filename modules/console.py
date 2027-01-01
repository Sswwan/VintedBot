from contracts import Listing


class Console:
    def send(self, item: Listing) -> None:
        print(f"{item.title} — {item.price_cents / 100:.2f} €")
