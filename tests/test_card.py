import asyncio

import pytest
from fakes import Rig


@pytest.mark.parametrize("wait", [0, 0.05, 0.1, 0.12, 0.13, 0.15])
async def test_quitting_while_a_poster_loads(wait: float) -> None:
    rig = Rig()
    async with rig.app.run_test(size=(150, 45)) as pilot:
        await pilot.pause()
        await pilot.press("down")
        await asyncio.sleep(wait)
