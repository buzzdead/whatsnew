"""Watches the downloads: what is finished, what looks dangerous, and which favourites it completes."""

from dataclasses import dataclass
from typing import Protocol

from whatsnew.core.models import Transfer
from whatsnew.core.ports import Downloader
from whatsnew.core.release import programs


@dataclass(frozen=True, slots=True)
class Alert:
    title: str
    body: str
    danger: bool = False


@dataclass(frozen=True, slots=True)
class Findings:
    transfers: list[Transfer]
    alerts: list[Alert]
    favourites_changed: bool


class Tracker(Protocol):
    """A list of favourites that knows which downloads belong to it."""

    def settle(self, transfers: list[Transfer]) -> bool: ...


class Oversight:
    def __init__(self, downloader: Downloader, *trackers: Tracker) -> None:
        self._downloader = downloader
        self._trackers = trackers
        self._unfinished: set[str] = set()

    async def look(self) -> Findings:
        transfers = await self._downloader.transfers()
        alerts = [Alert("Download finished", t.name) for t in transfers if t.done and t.id in self._unfinished]
        self._unfinished = {t.id for t in transfers if not t.done}
        for t in transfers:
            if not t.checked and t.status != "finding info" and (alert := await self._inspect(t)):
                alerts.append(alert)
        changed = [tracker.settle(transfers) for tracker in self._trackers]
        return Findings(transfers, alerts, any(changed))

    async def _inspect(self, transfer: Transfer) -> Alert | None:
        """Once per download, so that the user can still decide to go on with it."""
        files = await self._downloader.files(transfer.id)
        if not files:
            return None
        found = programs(files)
        if found:
            await self._downloader.pause(transfer.id)
        await self._downloader.mark_checked(transfer.id)
        if not found:
            return None
        name = found[0].rsplit("/", 1)[-1]
        return Alert(
            "Paused: this may be a fake", f"{transfer.name} contains a program ({name}). Do not open it.", danger=True
        )
