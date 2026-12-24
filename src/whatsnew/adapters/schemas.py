"""The JSON that TVmaze and torlink send, checked before it reaches the core."""

import html
import re

from pydantic import BaseModel, ConfigDict, Field

from whatsnew.core.models import Episode, Premiere, SearchReport, Show, Torrent


class Dto(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)


class Named(Dto):
    name: str = ""


class ImageDto(Dto):
    medium: str | None = None


class RatingDto(Dto):
    average: float | None = None


class ShowDto(Dto):
    id: int
    name: str
    url: str = ""
    type: str | None = None
    language: str | None = None
    genres: list[str] = []
    network: Named | None = None
    web_channel: Named | None = Field(default=None, alias="webChannel")
    rating: RatingDto = RatingDto()
    summary: str | None = None
    image: ImageDto | None = None
    status: str | None = None
    premiered: str | None = None
    weight: float | None = None
    embedded: "EmbeddedDto | None" = Field(default=None, alias="_embedded")

    @property
    def channel(self) -> str:
        channel = self.network or self.web_channel
        return channel.name if channel else ""

    def to_core(self) -> Show:
        listed = self.embedded.episodes if self.embedded else []
        return Show(
            show_id=self.id,
            name=self.name,
            status=self.status or "",
            premiered=self.premiered or "",
            network=self.channel,
            episodes=tuple(
                Episode(e.season, e.number, e.name or "", e.airdate or "", e.airstamp or "")
                for e in listed
                if e.season and e.number  # specials have no number
            ),
        )


class FoundShowDto(Dto):
    show: ShowDto


class EmbeddedDto(Dto):
    show: ShowDto | None = None
    episodes: "list[EpisodeDto]" = []


class EpisodeDto(Dto):
    name: str | None = None
    airstamp: str | None = None
    season: int | None = None
    number: int | None = None
    airdate: str | None = None
    show: ShowDto | None = None
    embedded: EmbeddedDto | None = Field(default=None, alias="_embedded")

    def to_premiere(self) -> Premiere | None:
        show = self.show or (self.embedded.show if self.embedded else None)
        if show is None or self.number != 1 or not self.season:
            return None
        return Premiere(
            show_id=show.id,
            name=show.name,
            season=self.season,
            airdate=self.airdate or "",
            kind=show.type or "",
            language=show.language or "",
            genres=tuple(show.genres),
            network=show.channel,
            rating=show.rating.average,
            summary=plain_text(show.summary or ""),
            url=show.url,
            image=(show.image.medium or "") if show.image else "",
            popularity=show.weight or 0,
        )


def plain_text(markup: str) -> str:
    text = re.sub(r"</p>\s*<p>|<br\s*/?>", "\n\n", markup)
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()


class TorrentDto(Dto):
    info_hash: str = Field(default="", alias="infoHash")
    name: str
    size_bytes: float = Field(default=0, alias="sizeBytes")
    seeders: int = 0
    leechers: int = 0
    source: str = ""
    magnet: str = ""
    link: str = ""
    added: float | None = None

    def to_core(self) -> Torrent:
        return Torrent(
            info_hash=self.info_hash,
            name=self.name,
            size_bytes=int(self.size_bytes),
            seeders=self.seeders,
            leechers=self.leechers,
            source=self.source,
            magnet=self.magnet,
            link=self.link,
            added=int(self.added) if self.added else None,
        )


class SourceDto(Dto):
    ok: bool


class SearchDto(Dto):
    results: list[TorrentDto] = []
    sources: dict[str, SourceDto] = {}

    def to_core(self) -> SearchReport:
        failed = tuple(name for name, s in self.sources.items() if not s.ok)
        return SearchReport(tuple(t.to_core() for t in self.results), failed)
