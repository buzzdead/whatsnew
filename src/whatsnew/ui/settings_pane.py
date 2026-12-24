"""The settings page."""

from dataclasses import replace

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Button, Input, Label, Select, Static, Switch

from whatsnew.core.errors import WhatsnewError
from whatsnew.core.ports import SettingsStore
from whatsnew.core.settings import QUALITIES, SEED_RULES, Settings, parse_fields
from whatsnew.ui.messages import SettingsSaved

SEED_LABELS = {"ratio": "at this ratio", "hours": "after this many hours", "never": "never"}


class Choice(Select[str], inherit_bindings=False):
    """Opens with enter or space only, so that up and down move between the settings."""

    BINDINGS = [Binding("enter,space", "show_overlay", "Choose", show=False)]


class SettingsPane(VerticalScroll, can_focus=True, inherit_bindings=False):
    BINDINGS = [
        Binding("down", "app.focus_next", "Next setting"),
        Binding("up", "app.focus_previous", "Previous setting"),
        Binding("ctrl+s", "save", "Save"),
    ]
    DEFAULT_CSS = """
    SettingsPane Horizontal { height: 3; }
    SettingsPane Label { width: 30; padding: 1; }
    SettingsPane Input, SettingsPane Select { width: 44; }
    SettingsPane .hint { color: $text-muted; padding: 1; width: 1fr; }
    SettingsPane .group { text-style: bold; color: $primary; padding: 1 1 0 1; }
    SettingsPane Button { margin: 1; }
    """

    def __init__(self, settings: Settings, store: SettingsStore, folder: str) -> None:
        super().__init__()
        self._settings = settings
        self._store = store
        self._folder = folder

    def compose(self) -> ComposeResult:
        s = self._settings
        yield Static("Downloads", classes="group")
        yield from self._text("download_dir", "Download folder", s.download_dir, f"empty: {self._folder}")
        yield from self._text("down_limit", "Download limit", f"{s.down_limit:g}", "MB/s, 0 is unlimited")
        yield from self._text("up_limit", "Upload limit", f"{s.up_limit:g}", "MB/s, 0 is unlimited")
        rules = [(SEED_LABELS[rule], rule) for rule in SEED_RULES]
        yield from self._choice("seed_rule", "Stop seeding", rules, s.seed_rule)
        yield from self._text("seed_amount", "Ratio or hours", f"{s.seed_amount:g}", "ratio 1: upload as much as you got")
        yield from self._switch("seed_after_quit", "Seed after quitting", s.seed_after_quit, "")
        yield from self._switch("tidy_folders", "Folder per show", s.tidy_folders, "such as Slow Horses/Season 01")
        yield from self._switch("notifications", "Desktop notifications", s.notifications, "")
        yield from self._switch(
            "background_check", "Check while closed", s.background_check, "new episodes of favourites, 4 times a day"
        )
        yield Static("Shows", classes="group")
        qualities = [(q, q) for q in QUALITIES]
        yield from self._choice("quality", "Preferred quality", qualities, s.quality)
        yield from self._text("days", "Days to look back", str(s.days), "1 to 90")
        yield from self._text("countries", "TV from countries", " ".join(s.countries), "streaming is always included")
        yield from self._text("language", "Language", s.language, "")
        hint = "free, from themoviedb.org/settings/api; for the list of new movies"
        yield from self._text("tmdb_key", "TMDB key", s.tmdb_key, hint, secret=True)
        yield Button("Save (ctrl+s)", variant="primary")

    @staticmethod
    def _text(name: str, label: str, value: str, hint: str, *, secret: bool = False) -> ComposeResult:
        yield Horizontal(Label(label), Input(value, id=name, password=secret), Static(hint, classes="hint", markup=False))

    @staticmethod
    def _choice(name: str, label: str, options: list[tuple[str, str]], value: str) -> ComposeResult:
        yield Horizontal(Label(label), Choice(options, value=value, allow_blank=False, id=name))

    @staticmethod
    def _switch(name: str, label: str, value: bool, hint: str) -> ComposeResult:
        yield Horizontal(Label(label), Switch(value, id=name), Static(hint, classes="hint", markup=False))

    def remember_theme(self, theme: str) -> None:
        if theme != self._settings.theme:
            self._keep(replace(self._settings, theme=theme))

    @on(Button.Pressed)
    @on(Input.Submitted)
    def action_save(self) -> None:
        typed = {field.id or "": field.value for field in self.query(Input)}
        chosen = {field.id or "": field.value for field in self.query(Choice)}
        switched = {field.id or "": field.value for field in self.query(Switch)}
        try:
            fields = parse_fields(typed)
        except WhatsnewError as exc:
            self.notify(str(exc), severity="error", markup=False)
            return
        if self._keep(replace(self._settings, **fields, **chosen, **switched)):  # type: ignore[arg-type]
            self.notify("Settings saved")

    def _keep(self, settings: Settings) -> bool:
        try:
            self._store.save(settings)
        except (WhatsnewError, OSError) as exc:
            self.notify(str(exc), severity="error", markup=False)
            return False
        self._settings = settings
        self.post_message(SettingsSaved(settings))
        return True
