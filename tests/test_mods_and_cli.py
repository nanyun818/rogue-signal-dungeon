"""Tests for JSON/TOML mod packs, offline LLM fallback, and Typer CLI subcommands."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from rogue_signal.cli import app as cli_app
from rogue_signal.engine import GameEngine
from rogue_signal.lore import LoreNarrator
from rogue_signal.mods import load_mod_pack


REPO_ROOT = Path(__file__).resolve().parent.parent
JSON_MOD = REPO_ROOT / "examples" / "neon_overdrive_mod.json"
TOML_MOD = REPO_ROOT / "examples" / "cyber_relay_mod.toml"
runner = CliRunner()


def test_load_builtin_json_and_toml_mods() -> None:
    json_mod = load_mod_pack(JSON_MOD)
    assert json_mod.name == "Neon Overdrive Pack"
    assert any(it.id == "plasma_lance" for it in json_mod.items)

    toml_mod = load_mod_pack(TOML_MOD)
    assert toml_mod.name == "Cipher Vault Expansion"
    assert any(r.id == "craft_nanite_surge" for r in toml_mod.recipes)

    # Verify mod integrates into GameEngine crafting catalog
    engine = GameEngine(seed=2026, mod_pack=json_mod)
    assert "plasma_lance" in engine.catalog.items
    assert engine.catalog.get_recipe("craft_plasma_lance") is not None


def test_invalid_mod_reference_raises_value_error(tmp_path: Path) -> None:
    bad = tmp_path / "broken.json"
    bad.write_text(
        json.dumps(
            {
                "name": "Broken Pack",
                "recipes": [
                    {
                        "id": "bad_recipe",
                        "result_item_id": "nonexistent_laser",
                        "ingredients": {"capacitor": 1},
                        "summary": "Broken",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="unknown result_item_id"):
        load_mod_pack(bad)


def test_lore_narrator_falls_back_cleanly_when_llm_unreachable() -> None:
    narrator = LoreNarrator(
        seed=99,
        api_base="http://127.0.0.1:9/v1",
        model="local-test",
        timeout_seconds=0.2,
    )
    assert narrator.mode_label == "LLM:local-test"
    intro = narrator.floor_intro(1)
    assert isinstance(intro, str) and len(intro) > 10
    flavor = narrator.craft_flavor("med_injector", "Med-Injector")
    assert isinstance(flavor, str) and len(flavor) > 10


def test_cli_commands_demo_inspect_validate_and_replay(tmp_path: Path) -> None:
    res_inspect = runner.invoke(cli_app, ["inspect-seed", "--seed", "2026", "--depth", "3"])
    assert res_inspect.exit_code == 0, res_inspect.output
    assert "CORE CITADEL" in res_inspect.output

    res_val = runner.invoke(cli_app, ["validate-mod", str(JSON_MOD)])
    assert res_val.exit_code == 0, res_val.output
    assert "VALID MOD PACK" in res_val.output

    replay_path = tmp_path / "demo.replay.json"
    res_demo = runner.invoke(
        cli_app,
        [
            "demo",
            "--seed",
            "2026",
            "--turns",
            "45",
            "--headless",
            "--mod",
            str(JSON_MOD),
            "--export-replay",
            str(replay_path),
        ],
    )
    assert res_demo.exit_code == 0, res_demo.output
    assert replay_path.is_file()

    res_replay = runner.invoke(cli_app, ["replay", str(replay_path), "--mod", str(JSON_MOD)])
    assert res_replay.exit_code == 0, res_replay.output
    assert "VERIFIED DETERMINISTIC MATCH" in res_replay.output
