import configparser
import stat
from pathlib import Path

import pytest

from whatsnew.adapters.instances import Instances
from whatsnew.adapters.opener import biggest_video
from whatsnew.adapters.qbittorrent import TorrentDto, preferences
from whatsnew.adapters.qbittorrent_process import QbittorrentProcess
from whatsnew.adapters.schemas import EpisodeDto, SearchDto, ShowDto
from whatsnew.adapters.stores import JsonFavourites, JsonSettings, existing_folder
from whatsnew.core.errors import WhatsnewError
from whatsnew.core.models import Favourite
from whatsnew.core.settings import Settings


def test_reads_both_tvmaze_schedule_shapes() -> None:
    show = {"id": 1, "name": "A", "summary": "<p>One &amp; <b>two</b></p><p>three</p>", "webChannel": {"name": "Netflix"}}
    web = EpisodeDto.model_validate({"season": 1, "number": 1, "_embedded": {"show": show}}).to_premiere()
    tv = EpisodeDto.model_validate({"season": 2, "number": 1, "show": show}).to_premiere()
    assert web and web.network == "Netflix" and web.summary == "One & two\n\nthree"
    assert tv and tv.season == 2
    assert EpisodeDto.model_validate({"season": 1, "number": 2, "show": show}).to_premiere() is None


def test_specials_are_not_episodes() -> None:
    episodes = [{"season": 1, "number": 1}, {"season": 1, "number": None}]
    show = ShowDto.model_validate({"id": 1, "name": "A", "_embedded": {"episodes": episodes}}).to_core()
    assert [e.code for e in show.episodes] == ["S01E01"]


def test_search_names_the_sources_that_failed() -> None:
    doc = {"results": [{"name": "x", "infoHash": "h"}], "sources": {"eztv": {"ok": True}, "tpb": {"ok": False}}}
    report = SearchDto.model_validate(doc).to_core()
    assert report.failed_sources == ("tpb",) and report.torrents[0].info_hash == "h"


def test_qbittorrent_states() -> None:
    def transfer(state: str, progress: float) -> tuple[str, bool, bool]:
        t = TorrentDto(hash="h", state=state, progress=progress).to_core()
        return t.status, t.done, t.unfinished

    assert transfer("stalledDL", 0.5) == ("waiting", False, True)
    assert transfer("stoppedDL", 0.5) == ("paused", False, False)
    assert transfer("stalledUP", 1) == ("seeding", True, False)
    assert transfer("stoppedUP", 1) == ("finished", True, False)


def test_limits_and_seeding_rules_reach_qbittorrent() -> None:
    sent = preferences(Settings(down_limit=2.5, seed_rule="hours", seed_amount=1.5))
    assert sent["dl_limit"] == 2_500_000 and sent["up_limit"] == 0
    assert sent["max_seeding_time"] == 90 and not sent["max_ratio_enabled"]
    never = preferences(Settings(seed_rule="never"))
    assert not never["max_ratio_enabled"] and not never["max_seeding_time_enabled"]


def test_starting_again_keeps_what_qbittorrent_saved(tmp_path: Path) -> None:
    process = QbittorrentProcess("qbittorrent-nox", tmp_path / "profile", tmp_path)
    file = tmp_path / "profile/qBittorrent/config/qBittorrent.conf"
    file.parent.mkdir(parents=True)
    file.write_text("[BitTorrent]\nSession\\Port=20920\n\n[WebUI]\nPort=1\nTheme=x\n", encoding="utf-8")
    process._configure(4242, "secret")
    config = configparser.ConfigParser(interpolation=None)
    config.optionxform = str  # type: ignore[assignment, method-assign]
    config.read(file, encoding="utf-8")
    assert config["BitTorrent"]["Session\\Port"] == "20920"
    assert config["WebUI"]["Port"] == "4242" and config["WebUI"]["Theme"] == "x"
    assert config["WebUI"]["Address"] == "127.0.0.1" and "secret" not in file.read_text(encoding="utf-8")
    assert stat.S_IMODE(file.stat().st_mode) == 0o600


def test_stores_round_trip_and_never_overwrite_a_broken_file(tmp_path: Path) -> None:
    settings = JsonSettings(tmp_path / "settings.json")
    assert settings.load() == Settings()
    changed = Settings(download_dir=str(tmp_path), down_limit=3, countries=("NO",))
    settings.save(changed)
    assert settings.load() == changed
    with pytest.raises(WhatsnewError, match="does not exist"):
        settings.save(Settings(download_dir=str(tmp_path / "typo")))
    favourites = JsonFavourites(tmp_path / "favourites.json")
    favourites.save([Favourite(1, "A", (1, 2))])
    assert favourites.load() == [Favourite(1, "A", (1, 2))]
    (tmp_path / "favourites.json").write_text("{", encoding="utf-8")
    with pytest.raises(WhatsnewError):
        favourites.load()


def test_knows_about_another_open_window(tmp_path: Path) -> None:
    first, second = Instances(tmp_path / "lock"), Instances(tmp_path / "lock")
    first.join()
    assert not first.others_open()
    first.join()
    second.join()
    assert first.others_open()


def test_plays_the_biggest_video_and_nothing_else(tmp_path: Path) -> None:
    (tmp_path / "sub").mkdir()
    for name, size in (("sample.mkv", 1), ("sub/show.mkv", 5), ("setup.exe", 9)):
        (tmp_path / name).write_bytes(b"x" * size)
    assert biggest_video(tmp_path) == tmp_path / "sub/show.mkv"
    assert biggest_video(tmp_path / "setup.exe") is None
    assert biggest_video(tmp_path / "gone.mkv") is None


def test_reuses_a_folder_spelled_with_other_capitals(tmp_path: Path) -> None:
    (tmp_path / "Slow Horses").mkdir()
    assert existing_folder(tmp_path, "slow horses/Season 01") == tmp_path / "Slow Horses/Season 01"
    assert existing_folder(tmp_path, "") == tmp_path


def test_the_check_notices_an_open_window(tmp_path: Path) -> None:
    window, check = Instances(tmp_path / "lock"), Instances(tmp_path / "lock")
    assert not check.any_open()
    window.join()
    assert check.any_open()
