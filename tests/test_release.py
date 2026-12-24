from dataclasses import replace

import pytest
from fakes import FakeGuide, MemoryStore

from whatsnew.core.following import Following
from whatsnew.core.models import Favourite, Getting, Transfer, Wanted
from whatsnew.core.release import folder_for, parse, programs

DOWNLOAD = Transfer("h", "n", "downloading", False, 0.5, 0, 0, 1, 0, 1)


@pytest.mark.parametrize(
    ("name", "show", "season", "episodes"),
    [
        ("Frisco King S01E02 1080p WEB H264-CAKES EZTV", "Frisco King", 1, [2]),
        ("Frisco.King.S01E02.720p.x264", "Frisco King", 1, [2]),
        ("[site] The.Show.2024.s03e10-1080p", "The Show 2024", 3, [10]),
        ("Show S01E01E02 720p", "Show", 1, [1, 2]),
        ("Show S01E01-E03", "Show", 1, [1, 2, 3]),
        ("FRISCO KING (2026) SEASON 01EP01-02 OF 08", "FRISCO KING (2026)", None, None),
        ("Show 2x05 HDTV", "Show", 2, [5]),
        ("The Wire S01 1080p BluRay", "The Wire", 1, []),
        ("The Wire Season 2 Complete", "The Wire", 2, []),
        ("The Wire S01-S05 1080p", "The Wire", None, []),
        ("1923 S01E01 1080p", "1923", 1, [1]),
    ],
)
def test_reads_release_names(name: str, show: str, season: int | None, episodes: list[int] | None) -> None:
    release = parse(name)
    if episodes is None:
        return  # odd spelling: only has to survive
    assert (release.show, release.season) == (show, season)
    assert release.episodes == tuple((season, n) for n in episodes)


def test_movies_are_not_shows() -> None:
    for name in ("Dune Part Two 2024 1080p x265", "Blade.Runner.2049.2017.2160p", "Se7en 1995 1920x1080"):
        assert not parse(name).is_show, name
        assert folder_for(name, None) == ""


def test_folders() -> None:
    wanted = Wanted(1, "Law & Order: UK", 2, 3)
    assert folder_for("law.and.order.uk.s02e03.1080p", wanted) == "Law & Order UK/Season 02"
    assert folder_for("Law and Order UK S01-S04", wanted) == "Law & Order UK"
    assert folder_for("odd name", wanted) == "Law & Order UK/Season 02"
    assert folder_for("Slow.Horses.S06E01.1080p", None) == "Slow Horses/Season 06"


@pytest.mark.parametrize("name", ["../../etc S01E01", "/abs/x S01E01", "... S01E01", "a/../../b S01E01"])
def test_a_name_cannot_leave_the_download_folder(name: str) -> None:
    parts = folder_for(name, None).split("/")
    assert ".." not in parts and len(parts) <= 2 and not folder_for(name, None).startswith("/")


def test_finds_programs() -> None:
    assert programs(["a/video.mkv.EXE", "a/b.lnk", "a/v.mkv", "a/s.srt", "a/noext"]) == ["a/video.mkv.EXE", "a/b.lnk"]


async def tracked(name: str, number: int | None = 1) -> tuple[Following, MemoryStore[list[Favourite]]]:
    store = MemoryStore([Favourite(1, "Show")])
    following = Following(store, FakeGuide())
    await following.overview()
    following.track("H", name, Wanted(1, "Show", 1, number))
    return following, store


async def test_a_season_pack_completes_every_missing_episode() -> None:
    following, store = await tracked("Show S01 1080p", None)
    assert store.value[0].getting[0].keys == ((1, 1), (1, 2))
    [show] = await following.overview()
    assert show.unseen == () and len(show.coming) == 2
    assert following.settle([replace(DOWNLOAD, done=True)])
    assert store.value[0].got == ((1, 1), (1, 2))


async def test_a_removed_download_is_missing_again() -> None:
    following, store = await tracked("Show S01E01 720p")
    assert not following.settle([])  # just added: it may not be listed yet
    old = [replace(g, since=0) for g in store.value[0].getting]
    store.value = [replace(store.value[0], getting=tuple(old))]
    following = Following(store, FakeGuide())
    assert not following.settle([DOWNLOAD])
    assert following.settle([])
    [show] = await following.overview()
    assert len(show.unseen) == 2 and store.value[0].getting == ()


def test_two_programs_can_change_the_list() -> None:
    store = MemoryStore([Favourite(1, "A"), Favourite(2, "B")])
    window, check = Following(store, FakeGuide()), Following(store, FakeGuide())
    window.unfollow(1)
    check.mark_seen(2, (1, 1))
    assert store.value == [Favourite(2, "B", (1, 1))]


def test_getting_survives_a_restart(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from whatsnew.adapters.stores import JsonFavourites

    favourites = [Favourite(1, "A", got=((1, 2),), getting=(Getting("h", ((1, 3),), 5.0),))]
    JsonFavourites(tmp_path / "f.json").save(favourites)
    assert JsonFavourites(tmp_path / "f.json").load() == favourites
