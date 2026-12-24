"""Follows the downloads for every tab: the line at the bottom, and a note when something happens."""

from rich.text import Text
from textual import work
from textual.message import Message
from textual.widgets import Static

from whatsnew.core.errors import WhatsnewError
from whatsnew.core.models import Transfer
from whatsnew.core.oversight import Oversight
from whatsnew.core.settings import Settings
from whatsnew.ui import format
from whatsnew.ui.messages import FavouritesChanged, Tell

POLL_SECONDS = 1.5


class TransferWatch(Static):
    DEFAULT_CSS = "TransferWatch { height: 1; padding: 0 1; color: $text-muted; background: $panel; }"

    class Polled(Message):
        def __init__(self, transfers: list[Transfer]) -> None:
            super().__init__()
            self.transfers = transfers

    def __init__(self, oversight: Oversight, settings: Settings) -> None:
        super().__init__()
        self._oversight = oversight
        self._settings = settings
        self._busy = False
        self._failing = False

    def configure(self, settings: Settings) -> None:
        self._settings = settings

    def on_mount(self) -> None:
        self.set_interval(POLL_SECONDS, self.poll)
        self.poll()

    @work
    async def poll(self) -> None:
        if self._busy:  # never cut one short: it may be pausing a fake
            return
        self._busy = True
        try:
            found = await self._oversight.look()
            self._failing = False
        except WhatsnewError as exc:
            if not self._failing:  # say it once, not at every poll
                self.notify(str(exc), severity="error", markup=False)
            self._failing = True
            return
        finally:
            self._busy = False
        for alert in found.alerts:
            self.post_message(Tell(alert.title, alert.body, danger=alert.danger))
        if found.favourites_changed:
            self.post_message(FavouritesChanged())
        self.update(self._line(found.transfers))
        self.post_message(self.Polled(found.transfers))

    def _line(self, transfers: list[Transfer]) -> Text:
        def limit(value: float) -> str:
            return f" (max {value:g})" if value else ""

        down, up = sum(t.down_speed for t in transfers), sum(t.up_speed for t in transfers)
        active = sum(t.unfinished for t in transfers)
        seeding = sum(t.status == "seeding" for t in transfers)
        line = Text(f"↓ {format.speed(down)}{limit(self._settings.down_limit)}", style="cyan" if active else "")
        line.append(f"   ↑ {format.speed(up)}{limit(self._settings.up_limit)}")
        return line.append(f"   {active} downloading · {seeding} seeding")
