"""Favourite shows and which of their episodes the user does not have yet."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime

from whatsnew.core.models import Episode, EpisodeKey, Favourite, Followed, Show
from whatsnew.core.ports import FavouriteStore, ShowGuide


def has_aired(episode: Episode, now: datetime) -> bool:
    if episode.airstamp:
        return datetime.fromisoformat(episode.airstamp) <= now
    return bool(episode.airdate) and episode.airdate <= now.date().isoformat()


def follow_up(favourite: Favourite, show: Show, now: datetime) -> Followed:
    episodes = sorted(show.episodes, key=lambda e: e.key)
    aired = [e for e in episodes if has_aired(e, now)]
    coming = [e for e in episodes if not has_aired(e, now) and e.airdate]
    seen = favourite.seen or (0, 0)
    return Followed(
        favourite=favourite,
        status=show.status,
        latest=aired[-1] if aired else None,
        upcoming=min(coming, key=lambda e: (e.airdate, e.key)) if coming else None,
        unseen=tuple(e for e in aired if e.key > seen),
    )


class Following:
    def __init__(self, store: FavouriteStore, guide: ShowGuide) -> None:
        self._store = store
        self._guide = guide
        self._favourites = {f.show_id: f for f in store.load()}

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
        self._put(Favourite(show_id, name, seen, told=seen))

    def unfollow(self, show_id: int) -> None:
        self._favourites.pop(show_id, None)
        self._save()

    def mark_seen(self, show_id: int, key: EpisodeKey) -> None:
        favourite = self._favourites.get(show_id)
        if favourite and key > (favourite.seen or (0, 0)):
            self._put(replace(favourite, seen=key))

    async def overview(self, refresh: bool = False) -> list[Followed]:
        """Shows with something to get first, then by when the next episode airs."""
        favourites = list(self._favourites.values())
        shows = await asyncio.gather(*(self._guide.show(f.show_id, refresh) for f in favourites))
        now = datetime.now(UTC)
        found = [follow_up(f, show, now) for f, show in zip(favourites, shows, strict=True)]
        return sorted(
            found,
            key=lambda f: (not f.unseen, f.upcoming.airdate if f.upcoming else "9999", f.favourite.name.casefold()),
        )

    def news(self, overview: list[Followed]) -> list[tuple[str, Episode]]:
        """New episodes not mentioned before; each is returned once."""
        found = []
        for followed in overview:
            current = self._favourites.get(followed.favourite.show_id)
            if current and followed.unseen and followed.unseen[-1].key > (current.told or (0, 0)):
                newest = followed.unseen[-1]
                found.append((current.name, newest))
                self._put(replace(current, told=newest.key))
        return found

    def _put(self, favourite: Favourite) -> None:
        self._favourites[favourite.show_id] = favourite
        self._save()

    def _save(self) -> None:
        self._store.save(list(self._favourites.values()))
