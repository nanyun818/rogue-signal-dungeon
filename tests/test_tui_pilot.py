"""Headless Textual Pilot UI integration tests for RogueSignalApp."""

from __future__ import annotations

from pathlib import Path

import pytest

from rogue_signal.tui import CraftModal, HelpModal, RogueSignalApp


@pytest.mark.asyncio
async def test_tui_pilot_navigation_abilities_modals_and_save(tmp_path: Path) -> None:
    save_file = tmp_path / "pilot_save.json"
    app = RogueSignalApp(seed=2026, max_depth=3, save_path=save_file)

    async with app.run_test(size=(120, 38)) as pilot:
        await pilot.pause()
        assert app.engine.state.turn == 0

        # Wait 1 turn using spacebar
        await pilot.press("space")
        await pilot.pause()
        assert app.engine.state.turn == 1

        # Trigger Ping Pulse [1]
        await pilot.press("1")
        await pilot.pause()
        assert app.engine.player.sonar_turns > 0

        # Open and close Crafting Workbench [c] -> [escape]
        await pilot.press("c")
        await pilot.pause()
        assert isinstance(app.screen, CraftModal)
        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, CraftModal)

        # Open and close Tactical Help [?] -> [escape]
        await pilot.press("?")
        await pilot.pause()
        assert isinstance(app.screen, HelpModal)
        await pilot.press("escape")
        await pilot.pause()

        # Execute autonomous bot step [b] and quick-save [f5]
        turn_before_bot = app.engine.state.turn
        await pilot.press("b")
        await pilot.pause()
        assert app.engine.state.turn >= turn_before_bot

        await pilot.press("f5")
        await pilot.pause()
        assert save_file.is_file()
