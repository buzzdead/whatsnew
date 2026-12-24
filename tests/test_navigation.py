from fakes import Rig
from textual.pilot import Pilot
from textual.widgets import Input, Select, TabbedContent

SIZE = (150, 45)


def page(rig: Rig) -> str:
    return rig.app.query_one(TabbedContent).active


async def pages(rig: Rig, pilot: Pilot[None], *keys: str) -> list[str]:
    seen = []
    for key in keys:
        await pilot.press(key)
        await pilot.pause()
        seen.append(page(rig))
    return seen


async def test_arrows_go_round_all_pages() -> None:
    rig = Rig()
    async with rig.app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        order = ["favourites", "search", "downloads", "settings", "new"]
        assert await pages(rig, pilot, *["right"] * 5) == order
        assert await pages(rig, pilot, *["left"] * 5) == ["settings", "downloads", "search", "favourites", "new"]


async def test_number_keys_work_from_every_page() -> None:
    rig = Rig()
    async with rig.app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        for start in "35":
            for key, name in zip("1245", ("new", "favourites", "downloads", "settings"), strict=True):
                assert (await pages(rig, pilot, start, key))[-1] == name
        assert rig.app.query_one("#search-box", Input).value == ""


async def test_arrows_edit_text_while_typing() -> None:
    rig = Rig()
    async with rig.app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        assert await pages(rig, pilot, "slash", "right") == ["search", "downloads"]  # nothing typed yet
        await pilot.press("slash", *"193", "left", "2")
        box = rig.app.query_one("#search-box", Input)
        assert box.value == "1923" and page(rig) == "search"
        assert await pages(rig, pilot, "escape", "1") == ["search", "new"]
        assert box.value == "1923"
        await pilot.press("slash", "down")
        assert await pages(rig, pilot, "right") == ["downloads"]


async def test_up_and_down_walk_through_the_settings() -> None:
    rig = Rig()
    async with rig.app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        await pilot.press("5")
        visited = []
        for _ in range(13):
            await pilot.press("down")
            visited.append(rig.app.focused.id if rig.app.focused else None)
        assert visited[:4] == ["download_dir", "down_limit", "up_limit", "seed_rule"]
        assert visited[-1] == "language"
        await pilot.press("up")
        assert rig.app.focused and rig.app.focused.id == "countries"
        choice = rig.app.query_one("#quality", Select)
        choice.focus()
        await pilot.press("enter", "down", "enter", "ctrl+s")
        await pilot.pause()
        assert rig.settings.value.quality == "2160p"
