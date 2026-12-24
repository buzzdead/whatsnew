"""A show's poster and description, beside the list of new shows."""

import asyncio

from rich.text import Text
from textual import work
from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.widgets import Static
from textual_image.widget import Image  # looks at the terminal when imported, so before the app starts

from whatsnew.core.models import Premiere
from whatsnew.core.ports import Posters


class ShowCard(VerticalScroll, can_focus=False):
    DEFAULT_CSS = """
    ShowCard { padding: 0 2; border-left: solid $panel; }
    ShowCard Image { width: auto; height: 16; margin-bottom: 1; }
    """

    def __init__(self, posters: Posters) -> None:
        super().__init__()
        self._posters = posters

    def compose(self) -> ComposeResult:
        poster = Image()
        poster.display = False
        yield poster
        yield Static()

    def show(self, premiere: Premiere | None) -> None:
        self.query_one(Static).update(describe(premiere) if premiere else "")
        self.scroll_home(animate=False)
        self._load_poster(premiere)

    @work(exclusive=True)
    async def _load_poster(self, premiere: Premiere | None) -> None:
        await asyncio.sleep(0.12)  # skip the shows that are only scrolled past
        path = await self._posters.poster(premiere.show_id, premiere.image) if premiere else None
        poster = self.query_one(Image)
        poster.display = path is not None
        if path:
            poster.image = path


def describe(p: Premiere) -> Text:
    facts = [f"Season {p.season} started {p.airdate}", p.network, p.kind, ", ".join(p.genres), p.language]
    if p.rating:
        facts.append(f"Rated {p.rating:g}/10")
    about = Text(p.name, style="bold")
    about.append("\n" + " · ".join(f for f in facts if f), style="not bold dim")
    about.append(f"\n\n{p.summary or 'No description yet.'}", style="not bold")
    about.append(f"\n\n{p.url}", style="not bold dim")
    return about
