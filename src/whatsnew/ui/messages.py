"""What the tabs tell the app."""

from textual.message import Message

from whatsnew.core.models import Torrent, Wanted, WantedMovie
from whatsnew.core.settings import Settings


class FindTorrents(Message):
    def __init__(self, query: str, wanted: Wanted | WantedMovie | None = None, category: str = "tv") -> None:
        super().__init__()
        self.query = query
        self.category = category
        self.wanted = wanted


class Download(Message):
    def __init__(self, torrent: Torrent, wanted: Wanted | WantedMovie | None) -> None:
        super().__init__()
        self.torrent = torrent
        self.wanted = wanted


class Loaded(Message):
    """A tab's list is ready; loading took the keyboard focus away from it."""

    def __init__(self, tab: str) -> None:
        super().__init__()
        self.tab = tab


class FavouritesChanged(Message):
    pass


class SettingsSaved(Message):
    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.settings = settings


class Tell(Message):
    """Something worth a desktop notification."""

    def __init__(self, title: str, body: str, *, danger: bool = False) -> None:
        super().__init__()
        self.title = title
        self.body = body
        self.danger = danger
