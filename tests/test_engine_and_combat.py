"""Tests for combat, abilities, crafting, relay events, boss phases, saves, and replays."""

from __future__ import annotations

from pathlib import Path

from rogue_signal.bot import run_bot_step
from rogue_signal.engine import GameEngine
from rogue_signal.models import (
    AbilityId,
    Direction,
    EnemyKind,
    GameStatus,
    Point,
    TileType,
)


def test_crafting_and_item_usage() -> None:
    engine = GameEngine(seed=2026, max_depth=3)
    # Give player crafting components
    engine.catalog.add_item(engine.player.inventory, "capacitor", 2)
    engine.catalog.add_item(engine.player.inventory, "shield_coil", 1)
    engine.catalog.add_item(engine.player.inventory, "cipher_core", 1)

    ok, msg = engine.craft_recipe("craft_overdrive_chip")
    assert ok, msg
    assert engine.state.items_crafted == 1

    before_atk = engine.player.attack
    used, _ = engine.use_item("overdrive_chip")
    assert used
    assert engine.player.attack == before_atk + 2

    # Craft and trigger Arc Grenade near a placed enemy
    ok2, _ = engine.craft_recipe("craft_arc_grenade")
    assert ok2
    foe = engine.floor.enemies[0]
    foe.x, foe.y = engine.player.x + 1, engine.player.y
    foe_hp_before = foe.hp + foe.shield
    used2, _ = engine.use_item("arc_grenade")
    assert used2
    assert (foe.hp + foe.shield) < foe_hp_before or foe.hp <= 0


def test_signal_abilities_and_overclock_strike() -> None:
    engine = GameEngine(seed=2026, max_depth=3)
    assert engine.use_ability(AbilityId.PING_PULSE) is True
    assert engine.player.sonar_turns >= 2

    # Move enemy adjacent and hit with Overclock 2x strike
    engine.player.energy = engine.player.max_energy
    assert engine.use_ability(AbilityId.OVERCLOCK) is True
    assert engine.player.overclock_active is True

    foe = engine.floor.enemies[0]
    foe.hp = 30
    foe.max_hp = 30
    foe.shield = 0
    foe.defense = 0
    foe.x = engine.player.x + 1
    foe.y = engine.player.y
    expected_dmg = engine.player.attack * 2

    assert engine.step(Direction.RIGHT) is True
    assert foe.hp == 30 - expected_dmg
    assert engine.player.overclock_active is False


def test_relay_event_branching_and_resolution() -> None:
    engine = GameEngine(seed=2026, max_depth=3)
    # Place an active relay tile right next to player
    rx, ry = engine.player.x + 1, engine.player.y
    engine.floor.tiles[ry][rx] = TileType.RELAY
    # Clear any enemy occupying that tile
    engine.floor.enemies = [e for e in engine.floor.enemies if (e.x, e.y) != (rx, ry)]

    assert engine.step(Direction.RIGHT) is True
    assert engine.state.status == GameStatus.AWAITING_EVENT
    assert engine.state.active_event is not None

    assert engine.resolve_event(0) is True
    assert engine.state.status == GameStatus.PLAYING
    assert engine.state.relays_hacked == 1
    assert Point(x=rx, y=ry) in engine.floor.used_relays


def test_boss_phase_transition_telegraph_and_victory() -> None:
    engine = GameEngine(seed=2026, max_depth=1)  # Depth 1 = Boss Citadel directly
    boss = next(e for e in engine.floor.enemies if e.kind == EnemyKind.CORE_WARDEN)
    assert boss.phase == 1

    # Position player within sight of Boss and let Boss telegraph a cross-laser
    boss.alerted = True
    boss.cooldown = 0
    engine.player.x = boss.x - 3
    engine.player.y = boss.y
    engine.floor.tiles[engine.player.y][engine.player.x] = TileType.FLOOR
    engine.step(Direction.WAIT)
    assert len(engine.floor.telegraphs) >= 1

    # Damage Boss below 50% HP to trigger Phase 2
    engine._damage_enemy(boss, boss.max_hp // 2 + boss.shield + 6, source_label="Test Rail")
    assert boss.phase == 2

    # Finish Boss -> Victory!
    engine._damage_enemy(boss, boss.hp + boss.shield + 50, source_label="Finisher")
    assert engine.state.status == GameStatus.VICTORY
    assert engine.state.score >= 500


def test_save_load_and_deterministic_replay(tmp_path: Path) -> None:
    engine = GameEngine(seed=4242, max_depth=3)
    for _ in range(35):
        if engine.state.status in (GameStatus.VICTORY, GameStatus.DEFEAT):
            break
        run_bot_step(engine)

    save_file = tmp_path / "slot1.json"
    engine.save_to_file(save_file)
    restored = GameEngine.load_from_file(save_file)
    assert restored.state.seed == engine.state.seed
    assert restored.state.turn == engine.state.turn
    assert restored.state.score == engine.state.score
    assert (restored.player.x, restored.player.y) == (engine.player.x, engine.player.y)

    replay_file = tmp_path / "run.replay.json"
    record = engine.export_replay(replay_file)
    replayed = GameEngine.replay_record(record)
    assert replayed.state.turn == record.final_turn
    assert replayed.state.score == record.final_score
    assert replayed.state.status == record.final_status
