"""Downloads through qBittorrent's web API, started when it is first needed."""

import asyncio
import json
from typing import Any

import httpx
from pydantic import BaseModel, TypeAdapter, ValidationError

from whatsnew.adapters.qbittorrent_process import USER, QbittorrentProcess, Session
from whatsnew.adapters.stores import download_folder, existing_folder
from whatsnew.core.errors import WhatsnewError
from whatsnew.core.models import Torrent, Transfer
from whatsnew.core.settings import Settings

START_SECONDS = 15
MB = 1_000_000
CHECKED = "checked"  # a tag, so that it is remembered with the torrent
STATUSES = {
    "downloading": "downloading", "forcedDL": "downloading",
    "metaDL": "finding info", "forcedMetaDL": "finding info",
    "stalledDL": "waiting", "queuedDL": "queued", "stoppedDL": "paused", "allocating": "checking",
    "checkingDL": "checking", "checkingUP": "checking", "checkingResumeData": "checking", "moving": "moving",
    "uploading": "seeding", "forcedUP": "seeding", "stalledUP": "seeding", "queuedUP": "queued",
    "stoppedUP": "finished", "error": "failed", "missingFiles": "failed",
}  # fmt: skip


class TorrentDto(BaseModel):
    hash: str
    name: str = ""
    state: str = ""
    progress: float = 0
    dlspeed: float = 0
    upspeed: float = 0
    num_seeds: int = 0
    num_leechs: int = 0
    ratio: float = 0
    size: int = 0
    content_path: str = ""
    tags: str = ""

    def to_core(self) -> Transfer:
        status = STATUSES.get(self.state, self.state)
        return Transfer(
            id=self.hash,
            name=self.name,
            status=status,
            done=self.progress >= 1 and status != "finding info",
            progress=self.progress,
            down_speed=self.dlspeed,
            up_speed=self.upspeed,
            peers=self.num_seeds + self.num_leechs,
            ratio=self.ratio,
            total_bytes=max(self.size, 0),
            path=self.content_path,
            checked=CHECKED in self.tags.split(", "),
        )


class FileDto(BaseModel):
    name: str


TORRENTS = TypeAdapter(list[TorrentDto])
FILES = TypeAdapter(list[FileDto])


def preferences(settings: Settings) -> dict[str, Any]:
    ratio, hours = settings.seed_rule == "ratio", settings.seed_rule == "hours"
    return {
        "save_path": str(download_folder(settings)),
        "dl_limit": int(settings.down_limit * MB),
        "up_limit": int(settings.up_limit * MB),
        "max_ratio_enabled": ratio,
        "max_ratio": settings.seed_amount if ratio else -1,
        "max_seeding_time_enabled": hours,
        "max_seeding_time": round(settings.seed_amount * 60) if hours else -1,
        "max_ratio_act": 0,  # at the limit: stop, and keep the torrent and its files
    }


class Qbittorrent:
    def __init__(self, process: QbittorrentProcess, settings: Settings) -> None:
        self._process = process
        self._settings = settings
        self._client: httpx.AsyncClient | None = None
        self._starting = asyncio.Lock()

    async def add(self, torrent: Torrent, folder: str) -> bool:
        client = await self._running()
        path = existing_folder(download_folder(self._settings), folder)
        body = {"urls": torrent.magnet or torrent.link, "savepath": str(path), "autoTMM": "false"}
        res = await self._request(client, "POST", "torrents/add", body)
        if res.status_code == 409:  # it is in the list, or the link is no good
            known = await self._call(client, "GET", "torrents/info", {"hashes": torrent.info_hash or "none"})
            if TORRENTS.validate_json(known):
                return False
            raise WhatsnewError("qBittorrent could not use this torrent")
        self._check(res)
        return True

    async def transfers(self) -> list[Transfer]:
        """Empty when qBittorrent was never needed: looking must not start it."""
        if self._client is None and not self._process.used_before:
            return []
        body = await self._call(await self._running(), "GET", "torrents/info", {"sort": "added_on", "reverse": "true"})
        try:
            return [t.to_core() for t in TORRENTS.validate_json(body)]
        except ValidationError as exc:
            raise WhatsnewError("qBittorrent sent something this app does not understand") from exc

    async def pause(self, transfer_id: str) -> None:
        await self._call(await self._running(), "POST", "torrents/stop", {"hashes": transfer_id})

    async def resume(self, transfer_id: str) -> None:
        await self._call(await self._running(), "POST", "torrents/start", {"hashes": transfer_id})

    async def remove(self, transfer_id: str) -> None:
        body = {"hashes": transfer_id, "deleteFiles": "false"}
        await self._call(await self._running(), "POST", "torrents/delete", body)

    async def files(self, transfer_id: str) -> list[str]:
        body = await self._call(await self._running(), "GET", "torrents/files", {"hash": transfer_id})
        return [f.name for f in FILES.validate_json(body)]

    async def mark_checked(self, transfer_id: str) -> None:
        body = {"hashes": transfer_id, "tags": CHECKED}
        await self._call(await self._running(), "POST", "torrents/addTags", body)

    async def apply(self, settings: Settings) -> None:
        self._settings = settings
        if self._client is not None:
            await self._send_settings(self._client)

    async def close(self, *, others_open: bool) -> bool:
        """Stop qBittorrent unless something still needs it. True when it keeps running."""
        if self._process.session() is None:
            return False
        try:
            needed = others_open or any(
                t.unfinished or (self._settings.seed_after_quit and t.status == "seeding")
                for t in await self.transfers()
            )
        except WhatsnewError:
            needed = False
        if self._client:
            await self._client.aclose()
            self._client = None
        if not needed:
            await self._process.stop()
        return needed

    async def _running(self) -> httpx.AsyncClient:
        async with self._starting:
            session = self._process.session()
            if self._client and session:
                return self._client
            if self._client:
                await self._client.aclose()
                self._client = None
            proc = None
            if session is None:
                proc, session = await asyncio.to_thread(self._process.start)
            client = httpx.AsyncClient(base_url=f"http://127.0.0.1:{session.port}/api/v2/", timeout=15)
            for _ in range(START_SECONDS * 10):
                if await self._log_in(client, session):
                    await self._send_settings(client)
                    self._client = client
                    return client
                if proc and proc.poll() is not None:
                    break
                await asyncio.sleep(0.1)
            await client.aclose()
            raise WhatsnewError(f"qBittorrent did not start; see {self._process.log_file}")

    async def _log_in(self, client: httpx.AsyncClient, session: Session) -> bool:
        try:
            res = await client.post("auth/login", data={"username": USER, "password": session.password})
        except httpx.HTTPError:
            return False
        return res.is_success and res.text != "Fails."

    async def _send_settings(self, client: httpx.AsyncClient) -> None:
        await self._call(client, "POST", "app/setPreferences", {"json": json.dumps(preferences(self._settings))})

    async def _call(self, client: httpx.AsyncClient, method: str, path: str, values: dict[str, str]) -> bytes:
        res = await self._request(client, method, path, values)
        self._check(res)
        return res.content

    @staticmethod
    def _check(res: httpx.Response) -> None:
        if res.is_error or res.text == "Fails.":
            raise WhatsnewError(f"qBittorrent said no: {res.text[:200] or res.status_code}")

    async def _request(
        self, client: httpx.AsyncClient, method: str, path: str, values: dict[str, str]
    ) -> httpx.Response:
        query, form = (values, None) if method == "GET" else (None, values)
        try:
            res = await client.request(method, path, params=query, data=form)
            if res.status_code == 403 and (session := self._process.session()) and await self._log_in(client, session):
                res = await client.request(method, path, params=query, data=form)
            return res
        except httpx.HTTPError as exc:
            raise WhatsnewError("qBittorrent is not answering") from exc
