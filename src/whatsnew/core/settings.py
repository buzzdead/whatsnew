"""The user's settings, and reading them from what was typed."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from whatsnew.core.errors import WhatsnewError

QUALITIES = ("any", "2160p", "1080p", "720p", "480p")
SEED_RULES = ("ratio", "hours", "never")  # what ends seeding


@dataclass(frozen=True, slots=True)
class Settings:
    download_dir: str = ""  # empty: the system's downloads folder
    down_limit: float = 0  # MB/s, 0 is unlimited
    up_limit: float = 0
    seed_rule: str = "ratio"
    seed_amount: float = 1
    seed_after_quit: bool = False
    quality: str = "any"
    days: int = 21
    countries: tuple[str, ...] = ("US", "GB")
    language: str = "English"
    tidy_folders: bool = True
    notifications: bool = True
    background_check: bool = False
    tmdb_key: str = field(default="", repr=False)  # the user's own; never shown or logged
    theme: str = "tokyo-night"


def parse_number(typed: str, label: str) -> float:
    try:
        value = float(typed.strip().replace(",", ".") or 0)
    except ValueError:
        value = -1
    if not 0 <= value < 1_000_000:
        raise WhatsnewError(f"{label}: type a number, such as 2 or 1.5")
    return value


def parse_countries(typed: str) -> tuple[str, ...]:
    codes = tuple(dict.fromkeys(typed.replace(",", " ").upper().split()))
    if any(len(code) != 2 or not code.isalpha() for code in codes):
        raise WhatsnewError("Countries: use two-letter codes, such as US GB NO")
    return codes


def parse_fields(typed: Mapping[str, str]) -> dict[str, object]:
    """The text fields of the settings page as `Settings` values."""
    days = parse_number(typed["days"], "Days")
    if not 1 <= days <= 90 or days != int(days):
        raise WhatsnewError("Days: type a whole number from 1 to 90")
    return {
        "download_dir": typed["download_dir"].strip(),
        "down_limit": parse_number(typed["down_limit"], "Download limit"),
        "up_limit": parse_number(typed["up_limit"], "Upload limit"),
        "seed_amount": parse_number(typed["seed_amount"], "Seeding"),
        "days": int(days),
        "countries": parse_countries(typed["countries"]),
        "tmdb_key": "".join(typed["tmdb_key"].split()),
        "language": typed["language"].strip().capitalize() or "English",
    }
