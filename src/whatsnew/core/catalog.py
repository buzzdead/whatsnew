"""Which shows and movies to list, and how to search for one."""

import unicodedata
from collections.abc import Iterable

from whatsnew.core.models import Movie, Premiere

NOISE_KINDS = frozenset({"Talk Show", "News", "Sports", "Game Show", "Panel Show", "Award Show"})


def select_premieres(
    premieres: Iterable[Premiere], *, new_seasons: bool, every_kind: bool, language: str | None
) -> list[Premiere]:
    """Newest first, one row per show and season."""
    kept: dict[tuple[int, int], Premiere] = {}
    for p in premieres:
        if not new_seasons and p.season != 1:
            continue
        if not every_kind and p.kind in NOISE_KINDS:
            continue
        if language and p.language != language:
            continue
        kept.setdefault((p.show_id, p.season), p)
    by_name = sorted(kept.values(), key=lambda p: p.name.casefold())
    return sorted(by_name, key=lambda p: p.airdate, reverse=True)


def release_name(name: str) -> str:
    """A show's name the way release names spell it."""
    out: list[str] = []
    for ch in name.replace("&", " and "):
        if ch in "'’‘`" or unicodedata.category(ch) == "No":
            continue
        for part in unicodedata.normalize("NFKD", ch):
            if not unicodedata.combining(part):
                out.append(part if part.isalnum() else " ")
    return " ".join("".join(out).split())


def search_query(premiere: Premiere) -> str:
    """The show, plus the season when it is not the first."""
    name = release_name(premiere.name)
    return f"{name} S{premiere.season:02d}" if premiere.season > 1 else name


def select_movies(movies: Iterable[Movie], *, language: str | None, upcoming: bool) -> list[Movie]:
    """Newest first, or the soonest first when they are still to come."""
    kept = [m for m in movies if not language or m.language == language]
    return sorted(kept, key=lambda m: m.released, reverse=not upcoming)


def movie_query(movie: Movie) -> str:
    return release_name(movie.title)
