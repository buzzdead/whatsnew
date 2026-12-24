"""What the app talks about. No network, files or UI in here."""

from dataclasses import dataclass

EpisodeKey = tuple[int, int]  # season, number


@dataclass(frozen=True, slots=True)
class Premiere:
    """The first episode of a season; season 1 means the show itself is new."""

    show_id: int
    name: str
    season: int
    airdate: str
    kind: str
    language: str
    genres: tuple[str, ...]
    network: str
    rating: float | None
    summary: str
    url: str
    image: str = ""
    popularity: float = 0


@dataclass(frozen=True, slots=True)
class Movie:
    movie_id: int
    title: str
    released: str  # for home viewing: digital or on disc
    language: str
    genres: tuple[str, ...]
    rating: float | None
    summary: str
    url: str
    image: str = ""
    popularity: float = 0


@dataclass(frozen=True, slots=True)
class WatchedMovie:
    """A movie on the user's list."""

    movie_id: int
    title: str
    released: str = ""  # empty while no date is known
    told: bool = False
    got: bool = False
    transfer_id: str = ""  # while it is being downloaded
    since: float = 0


@dataclass(frozen=True, slots=True)
class Episode:
    season: int
    number: int
    name: str
    airdate: str
    airstamp: str  # ISO 8601 with offset, or empty when no time is set yet

    @property
    def key(self) -> EpisodeKey:
        return (self.season, self.number)

    @property
    def code(self) -> str:
        return f"S{self.season:02d}E{self.number:02d}"


@dataclass(frozen=True, slots=True)
class Show:
    show_id: int
    name: str
    status: str
    premiered: str
    network: str
    episodes: tuple[Episode, ...] = ()


@dataclass(frozen=True, slots=True)
class Getting:
    """Episodes on their way; they count as seen when this download is done."""

    transfer_id: str
    keys: tuple[EpisodeKey, ...]
    since: float


@dataclass(frozen=True, slots=True)
class Favourite:
    """A followed show: everything up to `seen` and all of `got` is taken care of."""

    show_id: int
    name: str
    seen: EpisodeKey | None = None
    told: EpisodeKey | None = None  # the last one the user was notified about
    got: tuple[EpisodeKey, ...] = ()
    getting: tuple[Getting, ...] = ()


@dataclass(frozen=True, slots=True)
class Followed:
    favourite: Favourite
    status: str
    latest: Episode | None
    upcoming: Episode | None
    unseen: tuple[Episode, ...]
    coming: tuple[Episode, ...] = ()  # being downloaded


@dataclass(frozen=True, slots=True)
class Wanted:
    """The show a search is for, so that the download gets the right folder and is ticked off."""

    show_id: int
    show: str
    season: int
    number: int | None = None


@dataclass(frozen=True, slots=True)
class WantedMovie:
    """The movie a search is for."""

    movie_id: int


@dataclass(frozen=True, slots=True)
class Torrent:
    info_hash: str
    name: str
    size_bytes: int
    seeders: int
    leechers: int
    source: str
    magnet: str
    link: str = ""
    added: int | None = None


@dataclass(frozen=True, slots=True)
class SearchReport:
    torrents: tuple[Torrent, ...]
    failed_sources: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Transfer:
    id: str
    name: str
    status: str
    done: bool
    progress: float  # 0 to 1
    down_speed: float  # bytes per second, like up_speed
    up_speed: float
    peers: int
    ratio: float
    total_bytes: int
    path: str = ""  # its file, or the folder with its files
    checked: bool = False  # looked at for programs

    @property
    def paused(self) -> bool:
        return self.status in ("paused", "finished", "failed")

    @property
    def unfinished(self) -> bool:
        return not self.done and not self.paused
