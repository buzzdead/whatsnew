"""The poster and description beside a list."""

import asyncio

from rich.text import Text
from textual import work
from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.widgets import Static
from textual_image.widget import Image  # looks at the terminal when imported, so before the app starts

from whatsnew.core.models import Movie, Premiere
from whatsnew.core.ports import Posters


class ShowCard(VerticalScroll, can_focus=False):
    DEFAULT_CSS = """
    ShowCard { width: 1fr; padding: 0 2; border-left: solid $panel; }
    ShowCard Image { width: auto; height: 16; margin-bottom: 1; }
    """

    def __init__(self, posters: Posters) -> None:
        super().__init__()
        self._posters = posters
        self._poster = Image()  # kept here: a poster can still arrive while the app is closing
        self._about = Static()

    def compose(self) -> ComposeResult:
        self._poster.display = False
        yield self._poster
        yield self._about

    def show(self, item: Premiere | Movie | None) -> None:
        about, name, url = Text(), "", ""
        if isinstance(item, Premiere):
            about, name, url = describe_show(item), str(item.show_id), item.image
        elif item:
            about, name, url = describe_movie(item), f"movie-{item.movie_id}", item.image
        self._about.update(about)
        self.scroll_home(animate=False)
        self._load_poster(name, url)

    @work(exclusive=True)
    async def _load_poster(self, name: str, url: str) -> None:
        await asyncio.sleep(0.12)  # skip the ones that are only scrolled past
        path = await self._posters.poster(name, url) if name else None
        if not self.is_running:
            return
        self._poster.display = path is not None
        if path:
            self._poster.image = path


def describe_show(p: Premiere) -> Text:
    facts = [f"Season {p.season} started {p.airdate}", p.network, p.kind, ", ".join(p.genres), p.language]
    return describe(p.name, facts, p.rating, p.summary, p.url)


def describe_movie(m: Movie) -> Text:
    facts = [f"Out {m.released}", ", ".join(m.genres), m.language]
    about = describe(m.title, facts, m.rating, m.summary, m.url)
    return about.append("\n\nThis product uses the TMDB API but is not endorsed or certified by TMDB.", "not bold dim")


def describe(title: str, facts: list[str], rating: float | None, summary: str, url: str) -> Text:
    if rating:
        facts = [*facts, f"Rated {rating:.2g}/10"]
    about = Text(title, style="bold")
    about.append("\n" + " · ".join(f for f in facts if f), style="not bold dim")
    about.append(f"\n\n{summary or 'No description yet.'}", style="not bold")
    return about.append(f"\n\n{url}", style="not bold dim")
