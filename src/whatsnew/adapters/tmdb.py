"""Movies that came out for home viewing, from TMDB. Everyone needs a free key of their own: its terms forbid sharing."""

import asyncio
from collections.abc import Generator
from datetime import date, timedelta

import httpx
from pydantic import BaseModel, TypeAdapter

from whatsnew.adapters.json_api import JsonApi
from whatsnew.core.models import Movie

BASE_URL = "https://api.themoviedb.org"
POSTERS = "https://image.tmdb.org/t/p/w342"
HOUR = 3600
PAGES = 5  # of 20 movies, the most popular first
DIGITAL_OR_DISC = "4|5"
SOON_DAYS = 60
RECENT_DAYS = 540  # cinemas come first; anything older is a new edition of an old film


class TmdbKey(httpx.Auth):
    """Takes both kinds that TMDB hands out: the short API key and the long read access token."""

    def __init__(self, key: str) -> None:
        self._key = key

    def auth_flow(self, request: httpx.Request) -> Generator[httpx.Request, httpx.Response, None]:
        if len(self._key) > 40:
            request.headers["Authorization"] = f"Bearer {self._key}"
        else:
            request.url = request.url.copy_merge_params({"api_key": self._key})
        yield request


class MovieDto(BaseModel):
    id: int
    title: str
    release_date: str = ""
    original_language: str = ""
    genre_ids: list[int] = []
    overview: str = ""
    vote_average: float = 0
    vote_count: int = 0
    popularity: float = 0
    poster_path: str | None = None


class PageDto(BaseModel):
    results: list[MovieDto]


class NamedDto(BaseModel):
    id: int
    name: str


class GenresDto(BaseModel):
    genres: list[NamedDto]


class LanguageDto(BaseModel):
    iso_639_1: str
    english_name: str


class ReleaseDto(BaseModel):
    type: int
    release_date: str


class CountryDto(BaseModel):
    iso_3166_1: str
    release_dates: list[ReleaseDto]


class CountriesDto(BaseModel):
    results: list[CountryDto]


PAGE = TypeAdapter(PageDto)
RELEASES = TypeAdapter(CountriesDto)
GENRES = TypeAdapter(GenresDto)
LANGUAGES = TypeAdapter(list[LanguageDto])


class TmdbMovies:
    def __init__(self, api: JsonApi) -> None:
        self._api = api

    async def releases(self, key: str, days: int, country: str, *, upcoming: bool, refresh: bool = False) -> list[Movie]:
        today, secret = date.today(), TmdbKey(key)
        first, last = (
            (today + timedelta(days=1), today + timedelta(days=SOON_DAYS))
            if upcoming
            else (today - timedelta(days=days), today)
        )
        params = {
            "region": country,
            "with_release_type": DIGITAL_OR_DISC,
            "release_date.gte": first.isoformat(),
            "release_date.lte": last.isoformat(),
            "primary_release_date.gte": (first - timedelta(days=RECENT_DAYS)).isoformat(),
            "sort_by": "popularity.desc",
            "include_adult": "false",
        }
        kind = "soon" if upcoming else f"last{days}"
        max_age = 0 if refresh else 6 * HOUR
        month = 30 * 24 * HOUR
        cache = f"tmdb/{country}-{kind}-{today.isoformat()}"
        pages = await asyncio.gather(
            *(
                self._api.get(
                    "/3/discover/movie", {**params, "page": str(n)}, PAGE, f"{cache}-{n}.json", max_age, secret
                )
                for n in range(1, PAGES + 1)
            )
        )
        genres, languages = await asyncio.gather(
            self._api.get("/3/genre/movie/list", {}, GENRES, "tmdb/genres.json", month, secret),
            self._api.get("/3/configuration/languages", {}, LANGUAGES, "tmdb/languages.json", month, secret),
        )
        genre_names = {g.id: g.name for g in genres.genres}
        language_names = {entry.iso_639_1: entry.english_name for entry in languages}
        found = {m.id: to_core(m, genre_names, language_names) for page in pages for m in page.results}
        # A later disc also matches the search, but the date given is that of the first home release.
        return [m for m in found.values() if first.isoformat() <= m.released <= last.isoformat()]

    async def find(self, key: str, name: str) -> list[Movie]:
        params = {"query": name, "include_adult": "false"}
        page = await self._api.get("/3/search/movie", params, PAGE, secret=TmdbKey(key))
        return [to_core(m, {}, {}) for m in page.results]

    async def home_release(self, key: str, movie_id: int, country: str, *, refresh: bool = False) -> str:
        cache, max_age = f"tmdb/release-{movie_id}.json", 0 if refresh else 6 * HOUR
        path = f"/3/movie/{movie_id}/release_dates"
        found = await self._api.get(path, {}, RELEASES, cache, max_age, TmdbKey(key))
        dates = [
            r.release_date[:10]
            for c in found.results
            if c.iso_3166_1 == country
            for r in c.release_dates
            if str(r.type) in DIGITAL_OR_DISC.split("|")
        ]
        return min(dates, default="")


def to_core(m: MovieDto, genres: dict[int, str], languages: dict[str, str]) -> Movie:
    return Movie(
        movie_id=m.id,
        title=m.title,
        released=m.release_date,
        language=languages.get(m.original_language, m.original_language),
        genres=tuple(genres[g] for g in m.genre_ids if g in genres),
        rating=m.vote_average if m.vote_count >= 5 else None,
        summary=m.overview,
        url=f"https://www.themoviedb.org/movie/{m.id}",
        image=f"{POSTERS}{m.poster_path}" if m.poster_path else "",
        popularity=m.popularity,
    )
