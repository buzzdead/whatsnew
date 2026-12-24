"""What a torrent's name says about its show, and the folder it belongs in."""

import re
from dataclasses import dataclass

from whatsnew.core.models import EpisodeKey, Wanted

EPISODES = re.compile(r"\bS(\d{1,2})[ ._-]?EP?(\d{1,3})(?:-?E(\d{2,3})|-(\d{2}))?(?!\d)", re.IGNORECASE)
CROSS = re.compile(r"\b(\d{1,2})x(\d{2,3})\b", re.IGNORECASE)
SEASONS = re.compile(r"\b(?:S|Seasons?[ ._]?)(\d{1,2})\b(?P<more>[ ._]?(?:-|to)[ ._]?(?:S|Season[ ._]?)?\d{1,2}\b)?", re.IGNORECASE)
FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
PROGRAMS = frozenset(
    ["exe", "msi", "scr", "bat", "cmd", "pif", "lnk", "vbs", "vbe", "js", "jse", "wsf", "hta", "ps1", "jar", "apk", "dmg", "pkg", "app", "sh", "run", "desktop", "appimage"]
)


@dataclass(frozen=True, slots=True)
class Release:
    show: str
    season: int | None = None  # None with no episodes: several seasons, or not a show at all
    episodes: tuple[EpisodeKey, ...] = ()
    is_show: bool = False


def parse(name: str) -> Release:
    if m := EPISODES.search(name):
        season, first = int(m[1]), int(m[2])
        last = int(m[3] or m[4] or first)
        numbers = range(first, last + 1) if first <= last < first + 30 else [first]
        return Release(show_name(name[: m.start()]), season, tuple((season, n) for n in numbers), True)
    if m := CROSS.search(name):
        return Release(show_name(name[: m.start()]), int(m[1]), ((int(m[1]), int(m[2])),), True)
    if m := SEASONS.search(name):
        return Release(show_name(name[: m.start()]), None if m["more"] else int(m[1]), (), True)
    return Release(show_name(name))


def show_name(text: str) -> str:
    text = re.sub(r"^\s*\[[^\]]*\]", "", text)  # [group] or [site] in front
    return " ".join(re.sub(r"[._]", " ", text).split()).strip(" -([")


def folder_for(torrent_name: str, wanted: Wanted | None) -> str:
    """`Show/Season 01`, or empty for something that is not a show."""
    release = parse(torrent_name)
    if not wanted and not release.is_show:
        return ""
    show = safe_folder(wanted.show if wanted else release.show)
    if not show:
        return ""
    season = release.season if release.is_show else wanted.season if wanted else None
    return f"{show}/Season {season:02d}" if season is not None else show


def safe_folder(name: str) -> str:
    """One folder name that every system accepts and that cannot point anywhere else."""
    return " ".join(FORBIDDEN.sub(" ", name).split()).strip(". ")[:120].strip(". ")


def programs(files: list[str]) -> list[str]:
    """Files that would run something when opened. A video never needs one."""
    return [f for f in files if "." in f and f.rsplit(".", 1)[-1].strip().lower() in PROGRAMS]
