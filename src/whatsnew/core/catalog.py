"""Which shows and movies to list, in what order, and how to search for one."""

import unicodedata
from collections.abc import Callable, Iterable

from whatsnew.core.models import Movie, Premiere

NOISE_KINDS = frozenset({"Talk Show", "News", "Sports", "Game Show", "Panel Show", "Award Show"})
LIST_ORDERS = ("date", "popular", "rating", "name")


def arrange[T: (Premiere, Movie)](
    items: Iterable[T], order: str, *, name: Callable[[T], str], day: Callable[[T], str], soonest_first: bool = False
) -> list[T]:
    """By the chosen order; equal ones by date and then by name."""
    result = sorted(items, key=lambda i: name(i).casefold())
    if order == "name":
        return result
    result.sort(key=day, reverse=not soonest_first)
    if order == "popular":
        result.sort(key=lambda i: i.popularity, reverse=True)
    elif order == "rating":
        result.sort(key=lambda i: i.rating or 0, reverse=True)
    return result


def select_premieres(
    premieres: Iterable[Premiere], *, new_seasons: bool, every_kind: bool, language: str | None, order: str = "date"
) -> list[Premiere]:
    """One row per show and season."""
    kept: dict[tuple[int, int], Premiere] = {}
    for p in premieres:
        if not new_seasons and p.season != 1:
            continue
        if not every_kind and p.kind in NOISE_KINDS:
            continue
        if language and p.language != language:
            continue
        kept.setdefault((p.show_id, p.season), p)
    return arrange(kept.values(), order, name=lambda p: p.name, day=lambda p: p.airdate)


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


def select_movies(
    movies: Iterable[Movie], *, language: str | None, upcoming: bool, order: str = "date"
) -> list[Movie]:
    """By date: newest first, or the soonest first when they are still to come."""
    kept = [m for m in movies if not language or m.language == language]
    return arrange(kept, order, name=lambda m: m.title, day=lambda m: m.released, soonest_first=upcoming)


def movie_query(movie: Movie) -> str:
    return release_name(movie.title)
