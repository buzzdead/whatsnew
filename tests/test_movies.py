from datetime import date
from pathlib import Path

import httpx
import pytest
from fakes import Rig
from textual.widgets import DataTable, Input, Static, TabbedContent

from whatsnew.adapters.json_api import JsonApi
from whatsnew.adapters.tmdb import BASE_URL, TmdbMovies
from whatsnew.core.errors import KeyRefusedError, WhatsnewError

SIZE = (150, 45)
TOKEN = "t" * 200


def tmdb(tmp_path: Path, asked: list[httpx.Request], status: int = 200) -> TmdbMovies:
    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        if status != 200:
            return httpx.Response(status)
        if "genre" in request.url.path:
            return httpx.Response(200, json={"genres": [{"id": 18, "name": "Drama"}]})
        if "languages" in request.url.path:
            return httpx.Response(200, json=[{"iso_639_1": "en", "english_name": "English", "name": ""}])
        movie = {
            "id": 5, "title": "A", "release_date": date.today().isoformat(), "original_language": "en", "genre_ids": [18, 99],
            "vote_average": 7.1, "vote_count": 3, "poster_path": "/p.jpg", "overview": "Story",
        }  # fmt: skip
        reissue = {**movie, "id": 6, "title": "Old film, new disc", "release_date": "2023-10-03"}
        return httpx.Response(200, json={"page": 1, "results": [movie, reissue]})

    api = JsonApi("TMDB", BASE_URL, tmp_path)
    api._client = httpx.AsyncClient(base_url=BASE_URL, transport=httpx.MockTransport(answer))
    return TmdbMovies(api)


async def test_reads_tmdb_and_asks_for_home_releases(tmp_path: Path) -> None:
    asked: list[httpx.Request] = []
    guide = tmdb(tmp_path, asked)
    [movie] = await guide.releases(TOKEN, 21, "NO", upcoming=False)
    assert movie.genres == ("Drama",) and movie.language == "English" and movie.rating is None  # 3 votes say little
    assert movie.image == "https://image.tmdb.org/t/p/w342/p.jpg"
    query = asked[0].url.params
    assert query["with_release_type"] == "4|5" and query["region"] == "NO"
    assert query["release_date.lte"] == date.today().isoformat()
    assert asked[0].headers["Authorization"] == f"Bearer {TOKEN}" and TOKEN not in str(asked[0].url)
    before = len(asked)
    await guide.releases(TOKEN, 21, "NO", upcoming=False)
    assert len(asked) == before  # from the cache
    await guide.releases("k" * 32, 21, "NO", upcoming=True)
    assert asked[-1].url.params["api_key"] == "k" * 32


@pytest.mark.parametrize(("status", "kind"), [(401, KeyRefusedError), (500, WhatsnewError)])
async def test_errors_never_contain_the_key(tmp_path: Path, status: int, kind: type[Exception]) -> None:
    with pytest.raises(kind) as caught:
        await tmdb(tmp_path, [], status).releases("k" * 32, 21, "US", upcoming=False)
    assert "kkk" not in str(caught.value)


def status(rig: Rig) -> str:
    return str(rig.app.query_one("#movies-status", Static).content)


async def test_asks_for_a_key_then_lists_movies() -> None:
    rig = Rig()
    async with rig.app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        await pilot.press("m")
        await pilot.pause()
        assert "themoviedb.org/settings/api" in status(rig) and rig.movies.asked == []
        for key, expected in (("wrong", "does not accept"), ("good", "2 movies")):
            await pilot.press("5")
            rig.app.query_one("#tmdb_key", Input).value = key
            await pilot.press("ctrl+s")
            await pilot.pause()
            await pilot.press("1")
            assert expected in status(rig)
        await pilot.press("l")
        assert rig.app.query_one("#movies-table", DataTable).row_count == 3
        await pilot.press("l", "down", "enter")
        await pilot.pause()
        assert rig.search.asked == [("Old Part One", "movies")]
        await pilot.press("d")
        await pilot.pause(0.1)
        assert rig.downloader.folders == [""]
        await pilot.press("1", "u")
        await pilot.pause()
        assert rig.movies.asked[-1] == ("good", True) and "coming soon" in status(rig)


async def test_switching_between_shows_and_movies_keeps_the_keys_working() -> None:
    rig = Rig()
    async with rig.app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        await pilot.press("m", "right")
        assert rig.app.query_one(TabbedContent).active == "favourites"
        await pilot.press("left", "m", "enter")
        await pilot.pause()
        assert rig.search.asked == [("Law and Order Unit X", "tv")]
