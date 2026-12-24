"""Settings and favourites as JSON files."""

from pathlib import Path

from platformdirs import user_downloads_path
from pydantic import TypeAdapter, ValidationError

from whatsnew.adapters import files
from whatsnew.core.errors import WhatsnewError
from whatsnew.core.models import Favourite, WatchedMovie
from whatsnew.core.settings import Settings

SETTINGS = TypeAdapter(Settings)
FAVOURITES = TypeAdapter(list[Favourite])
MOVIES = TypeAdapter(list[WatchedMovie])


def download_folder(settings: Settings) -> Path:
    return Path(settings.download_dir).expanduser() if settings.download_dir else user_downloads_path()


def existing_folder(base: Path, folder: str) -> Path:
    """`folder` inside `base`, reusing folders that differ only in upper and lower case."""
    path = base
    for part in filter(None, folder.split("/")):
        same = path / part
        if not same.exists() and path.is_dir():
            same = next((d for d in path.iterdir() if d.is_dir() and d.name.casefold() == part.casefold()), same)
        path = same
    return path


def load[T](path: Path, shape: TypeAdapter[T], empty: T) -> T:
    try:
        return shape.validate_json(path.read_bytes())
    except FileNotFoundError:
        return empty
    except (OSError, ValidationError) as exc:
        raise WhatsnewError(f"Could not read {path}; fix or remove it and start again") from exc


class JsonSettings:
    def __init__(self, path: Path) -> None:
        self._path = path

    def load(self) -> Settings:
        return load(self._path, SETTINGS, Settings())

    def save(self, settings: Settings) -> None:
        folder = download_folder(settings)
        if not folder.is_absolute() or not folder.is_dir():
            raise WhatsnewError(f"Download folder: {folder} does not exist")
        files.write(self._path, SETTINGS.dump_json(settings, indent=2))


class JsonFavourites:
    def __init__(self, path: Path) -> None:
        self._path = path

    def load(self) -> list[Favourite]:
        return load(self._path, FAVOURITES, [])

    def save(self, favourites: list[Favourite]) -> None:
        files.write(self._path, FAVOURITES.dump_json(favourites, indent=2))


class JsonWatchlist:
    def __init__(self, path: Path) -> None:
        self._path = path

    def load(self) -> list[WatchedMovie]:
        return load(self._path, MOVIES, [])

    def save(self, movies: list[WatchedMovie]) -> None:
        files.write(self._path, MOVIES.dump_json(movies, indent=2))
