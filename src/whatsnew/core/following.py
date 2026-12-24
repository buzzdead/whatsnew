"""Favourite shows and which of their episodes the user does not have yet."""

import asyncio
import time
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime

from whatsnew.core.models import Episode, EpisodeKey, Favourite, Followed, Getting, Show, Transfer, Wanted
from whatsnew.core.ports import FavouriteStore, ShowGuide
from whatsnew.core.release import parse

APPEAR_SECONDS = 60  # a download can take a moment to show up in the list


def has_aired(episode: Episode, now: datetime) -> bool:
    if episode.airstamp:
        return datetime.fromisoformat(episode.airstamp) <= now
    return bool(episode.airdate) and episode.airdate <= now.date().isoformat()


def follow_up(favourite: Favourite, show: Show, now: datetime) -> Followed:
    episodes = sorted(show.episodes, key=lambda e: e.key)
    aired = [e for e in episodes if has_aired(e, now)]
    later = [e for e in episodes if not has_aired(e, now) and e.airdate]
    seen, got = favourite.seen or (0, 0), set(favourite.got)
    getting = {key for g in favourite.getting for key in g.keys}
    missing = [e for e in aired if e.key > seen and e.key not in got]
    return Followed(
        favourite=favourite,
        status=show.status,
        latest=aired[-1] if aired else None,
        upcoming=min(later, key=lambda e: (e.airdate, e.key)) if later else None,
        unseen=tuple(e for e in missing if e.key not in getting),
        coming=tuple(e for e in missing if e.key in getting),
    )


class Following:
    """The stored list is read again before every change: the background check may have written it."""

    def __init__(self, store: FavouriteStore, guide: ShowGuide) -> None:
        self._store = store
        self._guide = guide
        self._favourites = {f.show_id: f for f in store.load()}
        self._overview: dict[int, Followed] = {}

    def __contains__(self, show_id: int) -> bool:
        return show_id in self._favourites

    async def find(self, name: str) -> list[Show]:
        return await self._guide.find(name)

    async def follow(self, show_id: int, name: str, *, caught_up: bool) -> None:
        """`caught_up` counts everything aired so far as seen, for a show that is not new to the user."""
        seen = None
        if caught_up:
            show = await self._guide.show(show_id)
            latest = follow_up(Favourite(show_id, name), show, datetime.now(UTC)).latest
            seen = latest.key if latest else None
        self._read()
        self._favourites[show_id] = Favourite(show_id, name, seen, told=seen)
        self._save()

    def unfollow(self, show_id: int) -> None:
        self._read()
        self._favourites.pop(show_id, None)
        self._save()

    def mark_seen(self, show_id: int, key: EpisodeKey) -> None:
        """This episode and everything before it."""

        def change(f: Favourite) -> Favourite:
            seen = max(key, f.seen or (0, 0))
            return replace(f, seen=seen, got=tuple(k for k in f.got if k > seen))

        self._change(show_id, change)

    def track(self, transfer_id: str, torrent_name: str, wanted: Wanted) -> None:
        """Tick off what this torrent holds once it is done: its episodes, or all that are missing of its season."""
        release = parse(torrent_name)
        keys = release.episodes
        if not keys and release.is_show and (known := self._overview.get(wanted.show_id)):
            keys = tuple(e.key for e in known.unseen if release.season in (None, e.season))
        elif not keys and wanted.number is not None:
            keys = ((wanted.season, wanted.number),)
        if keys:
            new = Getting(transfer_id.lower(), keys, time.time())
            self._change(wanted.show_id, lambda f: replace(f, getting=(*f.getting, new)))

    def settle(self, transfers: list[Transfer]) -> bool:
        """Compare with the downloads: done is got, and gone from the list is missing again. True on a change."""
        listed = {t.id.lower(): t for t in transfers}
        changed = False
        for favourite in list(self._favourites.values()):
            for g in favourite.getting:
                transfer = listed.get(g.transfer_id)
                if transfer and transfer.done:
                    self._finish(favourite.show_id, g, g.keys)
                elif transfer is None and time.time() - g.since > APPEAR_SECONDS:
                    self._finish(favourite.show_id, g, ())
                else:
                    continue
                changed = True
        return changed

    async def overview(self, refresh: bool = False) -> list[Followed]:
        """Shows with something to get first, then by when the next episode airs."""
        self._read()
        favourites = list(self._favourites.values())
        shows = await asyncio.gather(*(self._guide.show(f.show_id, refresh) for f in favourites))
        now = datetime.now(UTC)
        found = [
            follow_up(self._favourites.get(f.show_id, f), show, now) for f, show in zip(favourites, shows, strict=True)
        ]
        self._overview = {f.favourite.show_id: f for f in found}
        return sorted(
            found,
            key=lambda f: (not f.unseen, f.upcoming.airdate if f.upcoming else "9999", f.favourite.name.casefold()),
        )

    def news(self, overview: list[Followed]) -> list[tuple[str, Episode]]:
        """New episodes not mentioned before; each is returned once."""
        self._read()
        found = []
        for followed in overview:
            current = self._favourites.get(followed.favourite.show_id)
            if current and followed.unseen and followed.unseen[-1].key > (current.told or (0, 0)):
                newest = followed.unseen[-1]
                found.append((current.name, newest))
                self._change(current.show_id, lambda f, told=newest.key: replace(f, told=told))  # type: ignore[misc]
        return found

    def _finish(self, show_id: int, done: Getting, got: tuple[EpisodeKey, ...]) -> None:
        def change(f: Favourite) -> Favourite:
            waiting = tuple(g for g in f.getting if g.transfer_id != done.transfer_id)
            return replace(f, getting=waiting, got=tuple(sorted({*f.got, *got})))

        self._change(show_id, change)

    def _change(self, show_id: int, change: Callable[[Favourite], Favourite]) -> None:
        self._read()
        if favourite := self._favourites.get(show_id):
            self._favourites[show_id] = change(favourite)
            self._save()

    def _read(self) -> None:
        self._favourites = {f.show_id: f for f in self._store.load()}

    def _save(self) -> None:
        self._store.save(list(self._favourites.values()))
