from dataclasses import replace
from datetime import UTC, datetime

import pytest
from fakes import EPISODES, SHOW, SHOWS, TORRENTS, FakeGuide, MemoryStore

from whatsnew.core.catalog import search_query, select_movies, select_premieres
from whatsnew.core.errors import WhatsnewError
from whatsnew.core.following import Following, follow_up
from whatsnew.core.models import Favourite, Movie, Show
from whatsnew.core.ranking import rank
from whatsnew.core.settings import Settings, parse_fields


def names(**options: object) -> list[str]:
    defaults = {"new_seasons": False, "every_kind": False, "language": "English"}
    return [p.name for p in select_premieres(SHOWS + SHOWS, **{**defaults, **options})]


def test_lists_new_shows_newest_first_without_duplicates() -> None:
    assert names() == [SHOW.name, "Older"]


def test_toggles_widen_the_list() -> None:
    assert "Returning" in names(new_seasons=True)
    assert "Chatter" in names(every_kind=True)
    assert "Лиля" in names(language=None)


def test_query_is_spelled_like_release_names() -> None:
    assert search_query(SHOW) == "Law and Order Unit X"
    assert search_query(replace(SHOW, name="Adrian Mole Aged 13¾")) == "Adrian Mole Aged 13"
    assert search_query(replace(SHOW, name="Who's Next?", season=4)) == "Whos Next S04"
    assert search_query(replace(SHOW, name="Лиля")) == "Лиля"


def test_follow_up_splits_aired_from_upcoming() -> None:
    show = Show(1, "A", "Running", "", "", EPISODES[::-1])
    now = datetime(2020, 1, 8, 20, 0, tzinfo=UTC)
    assert [e.code for e in follow_up(Favourite(1, "A"), show, now).unseen] == ["S01E01", "S01E02"]
    followed = follow_up(Favourite(1, "A", seen=(1, 1)), show, now)
    assert [e.code for e in followed.unseen] == ["S01E02"]
    assert followed.upcoming and followed.upcoming.code == "S01E03"
    early = follow_up(Favourite(1, "A"), show, datetime(2020, 1, 8, 19, 59, tzinfo=UTC))
    assert early.latest and early.latest.code == "S01E01"


async def test_an_old_show_starts_caught_up_and_news_is_told_once() -> None:
    store: MemoryStore[list[Favourite]] = MemoryStore([Favourite(7, "B", seen=(1, 1), told=(1, 1))])
    following = Following(store, FakeGuide())
    await following.follow(1, "A", caught_up=True)
    overview = await following.overview()
    assert [(f.favourite.name, len(f.unseen)) for f in overview] == [("B", 1), ("A", 0)]
    assert [(name, e.code) for name, e in following.news(overview)] == [("B", "S01E02")]
    assert following.news(await Following(store, FakeGuide()).overview()) == []


async def test_downloading_an_older_episode_does_not_move_seen_back() -> None:
    store = MemoryStore([Favourite(7, "B", seen=(1, 2))])
    Following(store, FakeGuide()).mark_seen(7, (1, 1))
    assert store.value[0].seen == (1, 2)


def test_preferred_quality_goes_first_unless_dead() -> None:
    assert [t.info_hash[0] for t in rank(TORRENTS, "seeders", "any")] == ["b", "a"]
    assert [t.info_hash[0] for t in rank(TORRENTS, "seeders", "1080p")] == ["a", "b"]
    dead = (replace(TORRENTS[0], seeders=0), TORRENTS[1])
    assert [t.info_hash[0] for t in rank(dead, "seeders", "1080p")] == ["b", "a"]


TYPED = {
    "download_dir": " ", "down_limit": "2,5", "up_limit": "", "seed_amount": "1",
    "days": "30", "countries": "us, gb no us", "language": "norwegian", "tmdb_key": " abc \n",
}  # fmt: skip


def test_settings_accept_what_people_type() -> None:
    fields = parse_fields(TYPED)
    assert fields["down_limit"] == 2.5 and fields["up_limit"] == 0
    assert fields["countries"] == ("US", "GB", "NO") and fields["language"] == "Norwegian"
    assert fields["tmdb_key"] == "abc"


def test_the_key_never_shows_in_logs() -> None:
    assert "abc" not in repr(Settings(tmdb_key="abc"))


@pytest.mark.parametrize(
    ("name", "value"),
    [("down_limit", "fast"), ("up_limit", "-1"), ("up_limit", "nan"), ("days", "0"), ("days", "1.5"), ("countries", "USA")],
)
def test_settings_refuse_nonsense(name: str, value: str) -> None:
    with pytest.raises(WhatsnewError):
        parse_fields({**TYPED, name: value})


def test_lists_can_be_sorted_four_ways() -> None:
    def movie(title: str, day: str, rating: float | None, popularity: float) -> Movie:
        return Movie(1, title, day, "English", (), rating, "", "", "", popularity)

    movies = [movie("b", "2026-12-01", 8, 1), movie("A", "2026-12-03", None, 9), movie("c", "2026-12-02", 8, 5)]

    def titles(order: str, *, upcoming: bool = False) -> str:
        return "".join(m.title for m in select_movies(movies, language=None, upcoming=upcoming, order=order))

    assert titles("date") == "Acb" and titles("date", upcoming=True) == "bcA"
    assert titles("popular") == "Acb" and titles("rating") == "cbA" and titles("name") == "Abc"
