from dataclasses import replace

from fakes import EPISODES, SHOW, Rig
from textual.widgets import DataTable, Input, OptionList, TabbedContent

from whatsnew.core.models import Favourite

SIZE = (150, 45)


def rows(rig: Rig, table: str) -> int:
    return rig.app.query_one(f"#{table}-table", DataTable).row_count


async def test_from_new_show_to_download() -> None:
    rig = Rig()
    async with rig.app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        assert rows(rig, "new") == 2
        await pilot.press("s")
        assert rows(rig, "new") == 3
        await pilot.press("s", "enter")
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


async def test_follow_then_get_each_episode() -> None:
    rig = Rig()
    async with rig.app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        await pilot.press("f")
        await pilot.pause()
        assert [f.show_id for f in rig.favourites.value] == [SHOW.show_id]
        await pilot.press("2", "enter")
        await pilot.pause()
        assert rig.search.asked[-1] == ("Law and Order Unit X S01E01", "tv")
        await pilot.press("d")
        await pilot.pause()
        assert rig.favourites.value[0].seen == (1, 1)
        await pilot.press("2", "enter")
        await pilot.pause()
        assert rig.search.asked[-1] == ("Law and Order Unit X S01E02", "tv")
        await pilot.press("2", "m")
        await pilot.pause()
        assert rig.favourites.value[0].seen == EPISODES[1].key
        await pilot.press("x")
        await pilot.pause()
        assert rig.favourites.value == [] and rows(rig, "favourites") == 0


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
        assert rig.settings.value.days == 7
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
        rig.downloader.items[0] = replace(rig.downloader.items[0], status="seeding", done=True, progress=1)
        for _ in range(2):
            rig.app._watch.poll()
            await pilot.pause()
        assert rig.notifier.sent == ["New episode of A", "Download finished"]
