"""Rich cyberpunk ASCII/Unicode renderer shared by the Textual TUI and CLI."""

from __future__ import annotations

from rich.style import Style
from rich.text import Text

from rogue_signal.engine import ABILITIES, GameEngine
from rogue_signal.models import AbilityId, EnemyKind, FloorMap, GameStatus, Point, TileType


TILE_GLYPHS: dict[TileType, str] = {
    TileType.VOID: " ",
    TileType.WALL: "#",
    TileType.FLOOR: "·",
    TileType.DOOR: "+",
    TileType.STAIRS_DOWN: ">",
    TileType.RELAY: "&",
    TileType.HAZARD: "^",
}

VISIBLE_TILE_STYLES: dict[TileType, Style] = {
    TileType.VOID: Style(color="#0b0f17"),
    TileType.WALL: Style(color="#38bdf8", bold=True),
    TileType.FLOOR: Style(color="#334155"),
    TileType.DOOR: Style(color="#f59e0b", bold=True),
    TileType.STAIRS_DOWN: Style(color="#22c55e", bold=True),
    TileType.RELAY: Style(color="#00f5d4", bold=True),
    TileType.HAZARD: Style(color="#f97316", bold=True),
}

EXPLORED_TILE_STYLES: dict[TileType, Style] = {
    TileType.VOID: Style(color="#0b0f17"),
    TileType.WALL: Style(color="#1e293b"),
    TileType.FLOOR: Style(color="#172033"),
    TileType.DOOR: Style(color="#475569"),
    TileType.STAIRS_DOWN: Style(color="#166534"),
    TileType.RELAY: Style(color="#0f766e"),
    TileType.HAZARD: Style(color="#7c2d12"),
}


def render_bar(current: int, maximum: int, width: int, filled_color: str, empty_color: str = "#1e293b") -> Text:
    """Render a compact Rich progress bar."""
    maximum = max(1, maximum)
    ratio = max(0.0, min(1.0, current / maximum))
    filled = int(round(ratio * width))
    bar = Text()
    bar.append("█" * filled, style=Style(color=filled_color, bold=True))
    bar.append("░" * (width - filled), style=Style(color=empty_color))
    return bar


def render_dungeon_text(engine: GameEngine, reveal_all: bool = False) -> Text:
    """Render the current dungeon floor with Fog of War, telegraphs, items, enemies, and player."""
    floor = engine.floor
    player = engine.player

    telegraph_coords: set[tuple[int, int]] = set()
    for zone in floor.telegraphs:
        for pt in zone.tiles:
            telegraph_coords.add(pt.as_tuple())

    enemy_map = {(e.x, e.y): e for e in floor.enemies if e.hp > 0}
    item_map = {(it.x, it.y): it for it in floor.items}
    used_relays = {pt.as_tuple() for pt in floor.used_relays}

    out = Text(no_wrap=True)
    for y in range(floor.height):
        for x in range(floor.width):
            is_visible = reveal_all or floor.visible[y][x]
            is_explored = reveal_all or floor.explored[y][x]
            tile = floor.tiles[y][x]

            if not is_explored:
                out.append(" ", style=Style(color="#0b0f17"))
                continue

            in_telegraph = is_visible and (x, y) in telegraph_coords
            bg_color = "#5c3b09" if in_telegraph else None

            if (x, y) == (player.x, player.y):
                p_color = "#c084fc" if player.stealth_turns > 0 else "#00f5d4"
                out.append("@", style=Style(color=p_color, bgcolor=bg_color, bold=True))
                continue

            if is_visible and (x, y) in enemy_map:
                enemy = enemy_map[(x, y)]
                e_color = "#94a3b8" if enemy.stunned_turns > 0 else enemy.color
                out.append(enemy.glyph, style=Style(color=e_color, bgcolor=bg_color, bold=True))
                continue

            if is_visible and (x, y) in item_map:
                item_def = engine.catalog.get_item(item_map[(x, y)].item_id)
                out.append(item_def.glyph, style=Style(color=item_def.color, bgcolor=bg_color, bold=True))
                continue

            if in_telegraph:
                out.append("!", style=Style(color="#facc15", bgcolor=bg_color, bold=True))
                continue

            glyph = TILE_GLYPHS[tile]
            if tile == TileType.RELAY and (x, y) in used_relays:
                style = Style(color="#475569")
            elif is_visible:
                style = VISIBLE_TILE_STYLES[tile]
            else:
                style = EXPLORED_TILE_STYLES[tile]
            out.append(glyph, style=style)

        if y < floor.height - 1:
            out.append("\n")
    return out


def render_blueprint_text(floor: FloorMap) -> Text:
    """Render a fully revealed architectural map blueprint (used by `inspect-seed`)."""
    enemy_map = {(e.x, e.y): e for e in floor.enemies}
    item_map = {(it.x, it.y): it for it in floor.items}
    out = Text(no_wrap=True)
    for y in range(floor.height):
        for x in range(floor.width):
            if (x, y) == floor.spawn_pos.as_tuple():
                out.append("@", style=Style(color="#00f5d4", bold=True))
            elif (x, y) in enemy_map:
                e = enemy_map[(x, y)]
                out.append(e.glyph, style=Style(color=e.color, bold=True))
            elif (x, y) in item_map:
                out.append("*", style=Style(color="#facc15", bold=True))
            else:
                tile = floor.tiles[y][x]
                out.append(TILE_GLYPHS[tile], style=VISIBLE_TILE_STYLES[tile])
        if y < floor.height - 1:
            out.append("\n")
    return out


def render_vitals_text(engine: GameEngine) -> Text:
    """Render player HP, Shield, Signal Energy, stats, statuses, and Boss telemetry."""
    p = engine.player
    t = Text()
    t.append(f"OPERATOR Lv.{p.level}  ", style="bold #00f5d4")
    t.append(f"DEPTH {engine.state.depth}/{engine.state.max_depth}\n", style="bold #facc15")
    t.append(f"SEED {engine.state.seed}  TURN {engine.state.turn}  SCORE {engine.state.score}\n\n", style="#94a3b8")

    t.append(f"HP  {p.hp:>2}/{p.max_hp:<2} ", style="bold #22c55e")
    t.append_text(render_bar(p.hp, p.max_hp, 14, "#22c55e"))
    t.append("\n")

    t.append(f"SHD {p.shield:>2}/{p.max_shield:<2} ", style="bold #38bdf8")
    t.append_text(render_bar(p.shield, p.max_shield, 14, "#38bdf8"))
    t.append("\n")

    t.append(f"ENG {p.energy:>2}/{p.max_energy:<2} ", style="bold #a855f7")
    t.append_text(render_bar(p.energy, p.max_energy, 14, "#a855f7"))
    t.append("\n\n")

    t.append(f"ATK {p.attack}   DEF {p.defense}   XP {p.xp}/{p.next_level_xp}\n", style="#e2e8f0")

    flags: list[str] = []
    if p.overclock_active:
        flags.append("[OVERCLOCK 2x]")
    if p.stealth_turns > 0:
        flags.append(f"[STEALTH {p.stealth_turns}t]")
    if p.sonar_turns > 0:
        flags.append(f"[SONAR {p.sonar_turns}t]")
    if flags:
        t.append(" ".join(flags) + "\n", style="bold #facc15")

    boss = next((e for e in engine.floor.enemies if e.kind == EnemyKind.CORE_WARDEN and e.hp > 0), None)
    if boss is not None:
        t.append(f"\nBOSS: {boss.name} (P{boss.phase})\n", style="bold #ff2e63")
        t.append(f"HP  {boss.hp:>2}/{boss.max_hp:<2} ", style="bold #ff2e63")
        t.append_text(render_bar(boss.hp, boss.max_hp, 12, "#ff2e63"))
        t.append(f"\nSHD {boss.shield:>2}/{boss.max_shield:<2}\n", style="#38bdf8")

    if engine.state.status == GameStatus.VICTORY:
        t.append("\n★ VICTORY! SIGNAL LIBERATED ★\n", style="bold #22c55e")
    elif engine.state.status == GameStatus.DEFEAT:
        t.append("\n✖ SIGNAL LOST — PRESS [R] ✖\n", style="bold #ff2e63")
    return t


def render_abilities_text(engine: GameEngine) -> Text:
    """Render the 4 Signal Hacking abilities with energy cost & cooldown status."""
    t = Text()
    t.append("SIGNAL DECK\n", style="bold #00f5d4")
    for aid in (AbilityId.PING_PULSE, AbilityId.PHASE_DASH, AbilityId.EMP_BURST, AbilityId.OVERCLOCK):
        spec = ABILITIES[aid]
        cd = engine.player.cooldowns.get(aid.value, 0)
        ready = cd == 0 and engine.player.energy >= spec.energy_cost
        status = f"CD:{cd}t" if cd > 0 else f"{spec.energy_cost} ENG"
        style = "bold #e2e8f0" if ready else "#64748b"
        t.append(f"[{spec.hotkey}] ", style="bold #facc15" if ready else "#475569")
        t.append(f"{spec.name:<11} ", style=style)
        t.append(f"{status}\n", style="#22c55e" if ready else "#f97316")
    return t


def render_inventory_text(engine: GameEngine) -> Text:
    """Render held components & usable gadgets plus craftable count."""
    craftable = engine.catalog.craftable_recipes(engine.player.inventory)
    t = Text()
    t.append("INVENTORY ", style="bold #00f5d4")
    if craftable:
        t.append(f"([C] {len(craftable)} Craftable!)\n", style="bold #22c55e")
    else:
        t.append("([C] Workbench)\n", style="#64748b")

    if not engine.player.inventory:
        t.append("  (empty)\n", style="#64748b")
        return t

    for idx, stack in enumerate(engine.player.inventory[:9], start=1):
        item_def = engine.catalog.get_item(stack.item_id)
        tag = "COMP" if item_def.kind.value == "component" else "USE "
        t.append(f" {item_def.glyph} ", style=Style(color=item_def.color, bold=True))
        t.append(f"{item_def.name:<15} x{stack.quantity} ", style="#e2e8f0")
        t.append(f"[{tag}]\n", style="#64748b" if tag == "COMP" else "#facc15")
    return t


def format_log_entry(turn: int, category: str, message: str) -> Text:
    """Color-code an intercept log message for RichLog."""
    palette = {
        "system": "#94a3b8",
        "combat": "#fb923c",
        "craft": "#22c55e",
        "lore": "#00f5d4",
        "danger": "#ff2e63",
        "loot": "#facc15",
        "boss": "#f43f5e",
    }
    color = palette.get(category, "#e2e8f0")
    line = Text()
    line.append(f"[T{turn:03d}] ", style="#64748b")
    line.append(message, style=Style(color=color, bold=category in ("boss", "danger")))
    return line
