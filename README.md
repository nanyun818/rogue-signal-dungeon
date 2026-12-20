# Rogue Signal Dungeon (`rogue-signal`)

> **Cyber-terminal tactical roguelike built with Python, Textual, Rich & Pydantic — featuring seeded procedural dungeons, recursive shadowcasting fog of war, 7-recipe tactical crafting, telegraphed multi-phase boss battles, JSON/TOML mod packs, and optional OpenAI/Ollama lore narration.**
>
> **赛博终端风回合制肉鸽网格地牢小游戏** —— 基于 `Python + Textual + Rich + Pydantic + Typer` 打造，内置确定性随机地牢生成、8 象限对称阴影投射视野迷雾、4 大信号骇入技能、7 种战术道具合成、可预判闪避的激光/Boss 二阶段预警战、JSON/TOML 自定义 Mod 扩展、全键盘/鼠标 TUI 交互与可选 OpenAI/Ollama 剧情引擎（离线零 Key 开箱即玩）。

---

## ✨ Highlights / 核心亮点

- **Deterministic Procedural Dungeons & Boss Citadel (`dungeon.py`)**: Seeded room-and-corridor layouts with `Server Vault`, `Signal Relay Hub`, `Arc Reactor Hazard Chamber`, and the Depth-3 `CORE CITADEL` Boss Arena with tactical cover pillars — BFS-verified so no floor is ever soft-locked.
- **8-Octant Shadowcasting Fog of War (`fov.py`)**: Real roguelike visibility with Unexplored / Remembered Blueprint / Active Neon Vision layers, plus `Ping Pulse [1]` sonar radar that reveals hostiles through bulkheads.
- **Tactical Signal Deck & Crafting Workbench (`crafting.py`)**: Scavenge `Flux Capacitor`, `Optic Lens`, `Shield Coil`, `Cipher Core`, and `Nano Paste` to forge 7 game-changing items (`Med-Injector`, `Arc Grenade`, `Rail Spike`, `Phase Cloak`, `Aegis Battery`, `Overdrive Chip`, `EMP Shredder`) without losing a turn.
- **Telegraphed Sniper Beams & 2-Phase Core Warden Boss (`engine.py`)**: Watch amber `!` danger tiles! Laser Snipers lock beams a turn ahead, Phase Phantoms blink when damaged, and **CORE WARDEN MK-IX** shifts into Phase 2 at 50% HP with radial `EMP SURGE` rings and escort drones.
- **Offline Procedural Lore + Optional OpenAI/Ollama Narrator (`lore.py`)**: Branching Relay Terminal hacking dilemmas and crafted gear flavor text work 100% offline out of the box; optionally set `ROGUE_SIGNAL_API_BASE` (e.g. local Ollama `http://localhost:11434/v1`) for live LLM flavor with automatic timeout fallback.
- **Real File Import/Export (`mods.py` & `cli.py`)**: Load custom `.json` / `.toml` mod packs (`examples/neon_overdrive_mod.json`, `examples/cyber_relay_mod.toml`), F5 save/load Pydantic JSON snapshots, and export/verify deterministic run replays.
- **Out-of-the-Box Tactical Demo Bot (`bot.py`)**: Run `rogue-signal demo` to watch the autonomous tactical bot navigate rooms, dodge yellow boss lasers, craft upgrades, and hack relays immediately.

---

## 🏗 Architecture / 核心架构

```mermaid
flowchart LR
    CLI["Typer CLI<br/>play / demo / inspect-seed / validate-mod / replay"] --> TUI["Textual TUI<br/>RogueSignalApp + Modals"]
    CLI --> BOT["Autonomous Tactical Bot<br/>bot.py"]
    TUI --> ENG["Deterministic Simulation Engine<br/>engine.py (Pydantic v2 GameState)"]
    BOT --> ENG
    ENG --> DUN["Procedural Dungeon + BFS Verifier<br/>dungeon.py"]
    ENG --> FOV["8-Octant Shadowcasting FOV<br/>fov.py"]
    ENG --> CRF["Crafting Catalog & Gear<br/>crafting.py"]
    ENG --> LORE["Offline Lore + Optional LLM<br/>lore.py (httpx fallback)"]
    MOD["JSON / TOML Mod Packs<br/>mods.py"] --> DUN
    MOD --> CRF
    MOD --> LORE
    ENG --> REN["Shared Rich Cyberpunk Renderer<br/>renderer.py"]
    REN --> TUI
    REN --> CLI
```

---

## 🚀 Quick Start / 快速上手

```bash
# Install editable package with dev dependencies
pip install -e ".[dev]"

# 1. Play the interactive cyberpunk Textual TUI
rogue-signal play --seed 2026

# 2. Watch an instant out-of-the-box autonomous tactical demo run
rogue-signal demo --seed 2026 --turns 80

# 3. Preview any seed's dungeon blueprint & Boss Citadel layout
rogue-signal inspect-seed --seed 2026 --depth 3

# 4. Play or demo with a custom JSON/TOML Mod Pack
rogue-signal validate-mod examples/neon_overdrive_mod.json
rogue-signal play --seed 2026 --mod examples/neon_overdrive_mod.json

# 5. Optional: connect local Ollama or any OpenAI-compatible narrator (auto-falls back offline)
rogue-signal play --seed 2026 --llm-url http://localhost:11434/v1 --llm-model llama3.2
```

---

## 🎮 Controls & Legend / 操作键位与图例

| Key | Action |
| :--- | :--- |
| `W/A/S/D` / Arrows / `H/J/K/L` | Move / Bump-Attack adjacent enemy / Interact with Relay `&` or Stairs `>` |
| `Space` or `.` | Wait 1 turn (+2 Signal Energy) |
| `1` / `2` / `3` / `4` | Signal Deck: `Ping Pulse` / `Phase Dash` / `EMP Burst` / `Overclock` |
| `C` | Open Tactical Crafting Workbench Modal (free action) |
| `U` | Open Gear / Consumable Activation Modal |
| `B` | Let the built-in Tactical Bot take 1 smart turn |
| `F5` / `R` / `?` / `Q` | Save JSON snapshot / Reboot new seed / Tactical Manual / Quit |

| Glyph | Meaning |
| :--- | :--- |
| `@` | Operator (You; turns purple while in Phase Cloak stealth) |
| `#` / `·` / `>` | Bulkhead Wall / Floor / Descent Shaft to next depth |
| `&` / `^` / `!` | Hackable Signal Relay / Arc Hazard Floor / **Telegraphed Danger Tile (Dodge!)** |
| `d` / `S` / `R` / `P` / `W` | Scout Drone / Aegis Sentinel / Laser Sniper / Phase Phantom / **CORE WARDEN Boss** |

---

## 🧪 Verification & Test Transcript / 实测构建与测试实录

### 1. Automated Test Suite (`pytest tests -v`, including headless Textual Pilot UI)

```text
collected 24 items

tests/test_dungeon_and_fov.py::test_procedural_floors_are_deterministic_and_connected[1-101] PASSED [  4%]
tests/test_dungeon_and_fov.py::test_procedural_floors_are_deterministic_and_connected[1-2026] PASSED [  8%]
tests/test_dungeon_and_fov.py::test_procedural_floors_are_deterministic_and_connected[1-7777] PASSED [ 12%]
tests/test_dungeon_and_fov.py::test_procedural_floors_are_deterministic_and_connected[1-99991] PASSED [ 16%]
tests/test_dungeon_and_fov.py::test_procedural_floors_are_deterministic_and_connected[2-101] PASSED [ 20%]
tests/test_dungeon_and_fov.py::test_procedural_floors_are_deterministic_and_connected[2-2026] PASSED [ 25%]
tests/test_dungeon_and_fov.py::test_procedural_floors_are_deterministic_and_connected[2-7777] PASSED [ 29%]
tests/test_dungeon_and_fov.py::test_procedural_floors_are_deterministic_and_connected[2-99991] PASSED [ 33%]
tests/test_dungeon_and_fov.py::test_procedural_floors_are_deterministic_and_connected[3-101] PASSED [ 37%]
tests/test_dungeon_and_fov.py::test_procedural_floors_are_deterministic_and_connected[3-2026] PASSED [ 41%]
tests/test_dungeon_and_fov.py::test_procedural_floors_are_deterministic_and_connected[3-7777] PASSED [ 45%]
tests/test_dungeon_and_fov.py::test_procedural_floors_are_deterministic_and_connected[3-99991] PASSED [ 50%]
tests/test_dungeon_and_fov.py::test_shadowcasting_fov_respects_walls_and_sonar PASSED [ 54%]
tests/test_dungeon_and_fov.py::test_bresenham_and_line_of_sight_block_on_walls PASSED [ 58%]
tests/test_engine_and_combat.py::test_crafting_and_item_usage PASSED     [ 62%]
tests/test_engine_and_combat.py::test_signal_abilities_and_overclock_strike PASSED [ 66%]
tests/test_engine_and_combat.py::test_relay_event_branching_and_resolution PASSED [ 70%]
tests/test_engine_and_combat.py::test_boss_phase_transition_telegraph_and_victory PASSED [ 75%]
tests/test_engine_and_combat.py::test_save_load_and_deterministic_replay PASSED [ 79%]
tests/test_mods_and_cli.py::test_load_builtin_json_and_toml_mods PASSED  [ 83%]
tests/test_mods_and_cli.py::test_invalid_mod_reference_raises_value_error PASSED [ 87%]
tests/test_mods_and_cli.py::test_lore_narrator_falls_back_cleanly_when_llm_unreachable PASSED [ 91%]
tests/test_mods_and_cli.py::test_cli_commands_demo_inspect_validate_and_replay PASSED [ 95%]
tests/test_tui_pilot.py::test_tui_pilot_navigation_abilities_modals_and_save PASSED [100%]

============================= 24 passed in 6.84s ==============================
```

### 2. Autonomous Tactical Demo Output (`rogue-signal demo --seed 2026 --turns 60 --headless --mod examples/neon_overdrive_mod.json`)

```text
┌─────────────────────────────── Run Telemetry ───────────────────────────────┐
│ OPERATOR Lv.2  DEPTH 1/3                                                    │
│ SEED 2026  TURN 57  SCORE 294                                               │
│                                                                             │
│ HP  42/42 ██████████████                                                    │
│ SHD 13/20 █████████░░░░░                                                    │
│ ENG 12/12 ██████████████                                                    │
│                                                                             │
│ ATK 7   DEF 1   XP 8/58                                                     │
└─────────────────────────────────────────────────────────────────────────────┘
       Demo Run Summary
┌──────────────────┬─────────┐
│ Metric           │ Value   │
├──────────────────┼─────────┤
│ Seed             │ 2026    │
│ Outcome          │ PLAYING │
│ Depth Reached    │ 1/3     │
│ Turns Taken      │ 57      │
│ Enemies Defeated │ 2       │
│ Items Crafted    │ 2       │
│ Relays Hacked    │ 1       │
│ Final Score      │ 294     │
└──────────────────┴─────────┘
```

---

## 📄 License

MIT License © 2026 `nanyun818`
