"""The order search results are shown in."""

from collections.abc import Callable, Iterable

from whatsnew.core.models import Torrent

ORDERS: dict[str, Callable[[Torrent], int]] = {
    "seeders": lambda t: t.seeders,
    "newest": lambda t: t.added or 0,
    "size": lambda t: t.size_bytes,
}


def has_quality(torrent: Torrent, quality: str) -> bool:
    name = torrent.name.lower()
    return quality in name or (quality == "2160p" and "4k" in name.replace(".", " ").split())


def rank(torrents: Iterable[Torrent], order: str, quality: str) -> list[Torrent]:
    """Biggest first by the chosen order, with the preferred quality above the rest while it has seeders."""
    by = ORDERS[order]

    def key(t: Torrent) -> tuple[bool, int]:
        return (quality != "any" and t.seeders > 0 and has_quality(t, quality), by(t))

    return sorted(torrents, key=key, reverse=True)
