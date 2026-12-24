"""What is downloading and seeding right now."""

from collections.abc import Awaitable

from rich.text import Text
from textual import on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.widgets import DataTable, Static

from whatsnew.core.errors import WhatsnewError
from whatsnew.core.models import Transfer
from whatsnew.core.ports import Downloader, Opener
from whatsnew.ui import format

STYLES = {"downloading": "cyan", "seeding": "green", "finished": "green", "failed": "red"}


class DownloadsPane(Vertical):
    BINDINGS = [
        Binding("enter", "play", "Play"),  # for the footer; the list handles the key
        Binding("o", "show_folder", "Open folder"),
        Binding("p", "pause_resume", "Pause/resume"),
        Binding("x", "remove", "Remove (keeps files)"),
    ]

    def __init__(self, downloader: Downloader, opener: Opener) -> None:
        super().__init__()
        self._downloader = downloader
        self._opener = opener
        self._rows: list[Transfer] = []

    def compose(self) -> ComposeResult:
        yield Static("Nothing downloading yet", classes="status")
        yield DataTable(id="downloads-table", cursor_type="row")

    def on_mount(self) -> None:
        table = self.query_one(DataTable)
        for name in ("Name", "Status", "Progress", "Down", "Up", "Peers", "Ratio", "Size"):
            table.add_column(name, key=name)

    def show(self, transfers: list[Transfer]) -> None:
        table = self.query_one(DataTable)
        if [t.id for t in transfers] != [t.id for t in self._rows]:
            row = table.cursor_row
            table.clear()
            for t in transfers:
                table.add_row(*cells(t), key=t.id)
            table.move_cursor(row=min(row, max(len(transfers) - 1, 0)))
        else:
            for t in transfers:
                for column, cell in zip(table.columns, cells(t), strict=True):
                    table.update_cell(t.id, column, cell, update_width=True)
        self._rows = transfers
        done = sum(t.done for t in transfers)
        text = f"{len(transfers) - done} to go · {done} done" if transfers else "Nothing downloading yet"
        self.query_one(".status", Static).update(text)

    def _selected(self) -> Transfer | None:
        row = self.query_one(DataTable).cursor_row
        return self._rows[row] if 0 <= row < len(self._rows) else None

    @on(DataTable.RowSelected)
    def action_play(self) -> None:
        t = self._selected()
        if t and t.done:
            self._do(self._opener.play(t.path))
        elif t:
            self.notify("Not finished yet", severity="warning")

    def action_show_folder(self) -> None:
        if t := self._selected():
            self._do(self._opener.show_folder(t.path))

    def action_pause_resume(self) -> None:
        if t := self._selected():
            self._do(self._downloader.resume(t.id) if t.paused else self._downloader.pause(t.id))

    def action_remove(self) -> None:
        if t := self._selected():
            self._do(self._downloader.remove(t.id))

    @work(group="control")
    async def _do(self, change: Awaitable[None]) -> None:
        try:
            await change
        except WhatsnewError as exc:
            self.notify(str(exc), severity="error", markup=False)


def cells(t: Transfer) -> tuple[Text, ...]:
    def number(text: str) -> Text:
        return Text(text, justify="right")

    return (
        Text(t.name or t.id),
        Text(t.status, style=STYLES.get(t.status, "dim")),
        Text(format.bar(t.progress)),
        number(format.speed(t.down_speed)),
        number(format.speed(t.up_speed)),
        number(str(t.peers)),
        number(f"{t.ratio:.2f}"),
        number(format.size(t.total_bytes)),
    )
