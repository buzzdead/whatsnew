from dataclasses import replace

from fakes import EPISODES, SHOW, Rig
from textual.pilot import Pilot
from textual.widgets import DataTable, Input, OptionList, Switch, TabbedContent

from whatsnew.core.models import Favourite

SIZE = (150, 45)


def rows(rig: Rig, table: str) -> int:
    return rig.app.query_one(f"#{table}-table", DataTable).row_count


async def test_from_new_show_to_download() -> None:
    rig = Rig()
    async with rig.app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        assert rows(rig, "new") == 2
        await pilot.press("n")
        assert rows(rig, "new") == 3
        await pilot.press("n", "enter")
        await pilot.pause()
        assert rig.search.asked == [("Law and Order Unit X", "tv")]
        await pilot.press("d")
        await pilot.pause()
        assert rig.downloader.items[0].name == "Show 720p"  # most seeders first
        await pilot.press("4", "p", "x")
        await pilot.pause()
        assert rows(rig, "downloads") == 1
        assert rig.downloader.done == [("pause", "b" * 40), ("remove", "b" * 40)]


async def test_typing_a_search_does_not_trigger_shortcuts() -> None:
    rig = Rig()
    async with rig.app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        await pilot.press("slash", *"q123sd", "enter")
        await pilot.pause()
        assert rig.app.query_one(TabbedContent).active == "search"
        assert rig.search.asked == [("q123sd", "tv")]
        await pilot.press("escape")
        assert rig.app.query_one(TabbedContent).active == "new"


async def test_enter_works_after_a_slow_load() -> None:
    rig = Rig(delay=0.3)
    async with rig.app.run_test(size=SIZE) as pilot:
        await pilot.pause(0.6)
        await pilot.press("enter")
        await pilot.pause()
        assert rig.search.asked == [("Law and Order Unit X", "tv")]


async def finish(rig: Rig, pilot: Pilot[None], index: int) -> None:
    done = replace(rig.downloader.items[index], status="seeding", done=True, progress=1, path="/videos/x")
    rig.downloader.items[index] = done
    await poll(rig, pilot)


async def poll(rig: Rig, pilot: Pilot[None]) -> None:
    rig.app._watch.poll()
    await pilot.pause(0.1)


async def test_an_episode_counts_only_when_its_download_is_done() -> None:
    rig = Rig()
    async with rig.app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        await pilot.press("f")
        await pilot.pause()
        await pilot.press("2", "enter")
        await pilot.pause()
        assert rig.search.asked[-1] == ("Law and Order Unit X S01E01", "tv")
        await pilot.press("d")
        await poll(rig, pilot)
        assert rig.favourites.value[0].got == () and rig.favourites.value[0].getting[0].keys == ((1, 1),)
        assert rig.downloader.folders == ["Law & Order Ünit [X]/Season 01"]
        await pilot.press("2", "enter")  # the first is on its way, so this looks for the second
        await pilot.pause()
        assert rig.search.asked[-1] == ("Law and Order Unit X S01E02", "tv")
        await finish(rig, pilot, 0)
        assert rig.favourites.value[0].got == ((1, 1),) and rig.favourites.value[0].getting == ()
        await pilot.press("2", "m")
        await pilot.pause()
        assert rig.favourites.value[0].seen == EPISODES[1].key and rig.favourites.value[0].got == ()
        await pilot.press("x")
        await pilot.pause()
        assert rig.favourites.value == [] and rows(rig, "favourites") == 0


async def test_play_and_open_folder() -> None:
    rig = Rig()
    async with rig.app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        await pilot.press("slash", "z", "enter")
        await pilot.pause()
        await pilot.press("d")
        await poll(rig, pilot)
        await pilot.press("4", "enter")
        await pilot.pause()
        assert rig.opener.opened == []  # not finished yet
        await finish(rig, pilot, 0)
        await pilot.press("enter", "o")
        await pilot.pause()
        assert rig.opener.opened == [("play", "/videos/x"), ("folder", "/videos/x")]


async def test_a_program_in_a_torrent_pauses_it_once() -> None:
    rig = Rig()
    rig.downloader.contents = ["Show/Show.S01E01.mkv.exe", "Show/readme.txt"]
    async with rig.app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        await pilot.press("slash", "z", "enter")
        await pilot.pause()
        await pilot.press("d")
        for _ in range(3):
            await poll(rig, pilot)
        assert rig.downloader.done == [("pause", "b" * 40)]
        assert rig.notifier.sent == ["Paused: this may be a fake"]


async def test_another_search_does_not_tick_off_the_episode() -> None:
    rig = Rig(favourites=[Favourite(1, "A", told=(1, 2))])
    async with rig.app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        await pilot.press("2", "enter")
        await pilot.pause()
        await pilot.press("slash", "z", "enter")
        await pilot.pause()
        await pilot.press("d")
        await pilot.pause()
        assert len(rig.downloader.items) == 1 and rig.favourites.value[0].seen is None


async def test_add_any_show() -> None:
    rig = Rig()
    async with rig.app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        await pilot.press("2", "n")
        await pilot.press(*"found", "enter")
        await pilot.pause()
        assert rig.app.screen.query_one(OptionList).option_count == 1
        await pilot.press("enter")
        await pilot.pause()
        assert rig.favourites.value == [Favourite(9, "Found [it]", (1, 2), (1, 2))]


async def test_settings_are_saved_and_used() -> None:
    rig = Rig()
    async with rig.app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        await pilot.press("5")
        rig.app.query_one("#down_limit", Input).value = "2.5"
        rig.app.query_one("#days", Input).value = "7"
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert rig.settings.value.down_limit == 2.5
        assert rig.downloader.applied[-1] == rig.settings.value
        assert rig.schedule.asked == [(21, ("US", "GB")), (7, ("US", "GB"))]
        rig.app.query_one("#days", Input).value = "many"
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert rig.settings.value.days == 7 and rig.background.switched == []
        rig.app.query_one("#days", Input).value = "7"
        rig.app.query_one("#background_check", Switch).value = True
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert rig.background.switched == [True]
        rig.app.theme = "nord"
        await pilot.pause()
        assert rig.settings.value.theme == "nord" and rig.settings.value.days == 7


async def test_notifies_once_when_a_download_finishes_and_for_new_episodes() -> None:
    rig = Rig(favourites=[Favourite(1, "A", seen=(1, 1), told=(1, 1))])
    async with rig.app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        assert rig.notifier.sent == ["New episode of A"]
        await pilot.press("slash", "z", "enter")
        await pilot.pause()
        await pilot.press("d")
        await pilot.pause()
        await poll(rig, pilot)
        await finish(rig, pilot, 0)
        await poll(rig, pilot)
        assert rig.notifier.sent == ["New episode of A", "Download finished"]


async def test_s_sorts_both_lists() -> None:
    rig = Rig(tmdb_key="x")

    def first(table: str, column: int) -> str:
        return str(rig.app.query_one(f"#{table}-table", DataTable).get_row_at(0)[column])

    async with rig.app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        assert first("new", 2) == SHOW.name
        await pilot.press("c")
        await pilot.pause()
        seen = []
        for _ in range(5):
            seen.append(first("movies", 2))
            await pilot.press("s")
        old = "Old: Part [One]"
        assert seen == ["Newest", "Newest", old, "Newest", "Newest"]  # date, popular, rating, name, date


async def test_wait_for_a_movie_and_download_it_when_it_is_out() -> None:
    rig = Rig(tmdb_key="x")
    async with rig.app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        await pilot.press("c")
        await pilot.pause()
        await pilot.press("f")  # Newest: not out yet according to its release dates
        await pilot.pause()
        assert [(m.title, m.released, m.told) for m in rig.watched.value] == [("Newest", "2999-01-01", False)]
        assert str(rig.app.query_one("#movies-table", DataTable).get_row_at(0)[0]) == "★"
        await pilot.press("2")
        assert rig.notifier.sent == []
        rig.movies.dates[2] = "2026-12-01"
        for _ in range(2):
            await pilot.press("r")
            await pilot.pause(0.1)
        assert rig.notifier.sent == ["Movie out now"]
        await pilot.press("enter")
        await pilot.pause()
        assert rig.search.asked == [("Newest", "movies")]
        await pilot.press("d")
        await poll(rig, pilot)
        assert rig.watched.value[0].transfer_id == "b" * 40 and not rig.watched.value[0].got
        assert rig.downloader.folders == [""]
        await finish(rig, pilot, 0)
        assert rig.watched.value[0].got
        await pilot.press("2", "x")
        await pilot.pause()
        assert rig.watched.value == []


async def test_add_any_movie_by_name() -> None:
    rig = Rig(tmdb_key="x")
    async with rig.app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        await pilot.press("2", "n", "w", "enter")
        await pilot.pause()
        assert rig.app.screen.query_one(OptionList).option_count == 2  # a show and a movie
        await pilot.press("down", "enter")
        await pilot.pause()
        assert [(m.title, m.released) for m in rig.watched.value] == [("Wanted [film]", "")]
        assert "no date yet" in str(rig.app.query_one("#favourites-table", DataTable).get_row_at(0)[3])
