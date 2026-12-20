"""Autonomous tactical Demo Bot for instant out-of-the-box showcase runs."""

from __future__ import annotations

from collections import deque

from rogue_signal.engine import ABILITIES, GameEngine
from rogue_signal.models import AbilityId, Direction, GameStatus, Point, TileType


def _telegraph_coords(engine: GameEngine) -> set[tuple[int, int]]:
    coords: set[tuple[int, int]] = set()
    for zone in engine.floor.telegraphs:
        for pt in zone.tiles:
            coords.add(pt.as_tuple())
    return coords


def _bfs_direction(
    engine: GameEngine,
    targets: set[tuple[int, int]],
    avoid: set[tuple[int, int]],
) -> Direction | None:
    start = (engine.player.x, engine.player.y)
    if start in targets:
        return None
    queue: deque[tuple[int, int]] = deque([start])
    came_from: dict[tuple[int, int], tuple[int, int] | None] = {start: None}
    found: tuple[int, int] | None = None

    while queue:
        curr = queue.popleft()
        if curr in targets:
            found = curr
            break
        cx, cy = curr
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            nxt = (cx + dx, cy + dy)
            if nxt in came_from:
                continue
            if not engine.floor.is_walkable(nxt[0], nxt[1]):
                continue
            if nxt != start and nxt in avoid and nxt not in targets:
                continue
            came_from[nxt] = curr
            queue.append(nxt)

    if found is None:
        return None
    step = found
    while came_from[step] is not None and came_from[step] != start:
        step = came_from[step]  # type: ignore[assignment]
    dx = step[0] - start[0]
    dy = step[1] - start[1]
    return {
        (0, -1): Direction.UP,
        (0, 1): Direction.DOWN,
        (-1, 0): Direction.LEFT,
        (1, 0): Direction.RIGHT,
    }.get((dx, dy))


def run_bot_step(engine: GameEngine) -> str:
    """Execute one smart tactical turn on the provided engine and return a short action label."""
    if engine.state.status == GameStatus.AWAITING_EVENT and engine.state.active_event:
        # Pick highest-value safe option
        best_idx = 0
        best_score = -999
        for idx, opt in enumerate(engine.state.active_event.options):
            val = opt.score_delta + opt.shield_delta * 2 + opt.atk_delta * 25 + len(opt.grant_items) * 15
            if engine.player.hp < engine.player.max_hp * 0.5:
                val += opt.hp_delta * 3
            if val > best_score:
                best_score = val
                best_idx = idx
        engine.resolve_event(best_idx)
        return f"event:{best_idx}"

    if engine.state.status != GameStatus.PLAYING:
        return "done"

    # 1. Craft tactical upgrades whenever possible
    for recipe_id in ("craft_overdrive_chip", "craft_emp_mine", "craft_med_injector", "craft_arc_grenade", "craft_rail_spike"):
        recipe = engine.catalog.get_recipe(recipe_id)
        if recipe and engine.catalog.can_craft(engine.player.inventory, recipe):
            ok, _ = engine.craft_recipe(recipe_id)
            if ok:
                return f"craft:{recipe_id}"

    # 2. Install permanent relics or heal if HP is low
    if engine.catalog.count_item(engine.player.inventory, "overdrive_chip") > 0:
        engine.use_item("overdrive_chip")
        return "use:overdrive_chip"

    if engine.player.hp <= engine.player.max_hp * 0.55 and engine.catalog.count_item(engine.player.inventory, "med_injector") > 0:
        engine.use_item("med_injector")
        return "use:med_injector"

    danger_tiles = _telegraph_coords(engine)
    pos = (engine.player.x, engine.player.y)

    # 3. Dodge imminent telegraphed Sniper/Boss lasers!
    if pos in danger_tiles:
        for direction in (Direction.UP, Direction.DOWN, Direction.LEFT, Direction.RIGHT):
            dx, dy = direction.delta
            nx, ny = pos[0] + dx, pos[1] + dy
            if (
                engine.floor.is_walkable(nx, ny)
                and (nx, ny) not in danger_tiles
                and engine.floor.tiles[ny][nx] != TileType.HAZARD
                and not any(e.x == nx and e.y == ny for e in engine.floor.enemies)
            ):
                engine.step(direction)
                return f"dodge:{direction.value}"

    # 4. Use EMP Burst or Arc Grenade if surrounded or adjacent to strong foe
    nearby = [e for e in engine.floor.enemies if abs(e.x - pos[0]) + abs(e.y - pos[1]) <= 2]
    if nearby:
        if engine.catalog.count_item(engine.player.inventory, "emp_mine") > 0 and any(e.shield >= 6 for e in nearby):
            engine.use_item("emp_mine")
            return "use:emp_mine"
        if (
            engine.player.energy >= ABILITIES[AbilityId.EMP_BURST].energy_cost
            and engine.player.cooldowns.get(AbilityId.EMP_BURST.value, 0) == 0
            and (len(nearby) >= 2 or any(e.shield >= 4 for e in nearby))
        ):
            engine.use_ability(AbilityId.EMP_BURST)
            return "ability:emp_burst"
        if engine.catalog.count_item(engine.player.inventory, "arc_grenade") > 0:
            engine.use_item("arc_grenade")
            return "use:arc_grenade"

    # 5. Fire Rail Spike at visible enemy within range
    if engine.catalog.count_item(engine.player.inventory, "rail_spike") > 0:
        ok, _ = engine.use_item("rail_spike")
        if ok:
            return "use:rail_spike"

    # 6. Engage adjacent enemy (with Overclock if ready)
    for direction in (Direction.UP, Direction.DOWN, Direction.LEFT, Direction.RIGHT):
        dx, dy = direction.delta
        nx, ny = pos[0] + dx, pos[1] + dy
        if any(e.x == nx and e.y == ny for e in engine.floor.enemies):
            if (
                not engine.player.overclock_active
                and engine.player.energy >= ABILITIES[AbilityId.OVERCLOCK].energy_cost
                and engine.player.cooldowns.get(AbilityId.OVERCLOCK.value, 0) == 0
            ):
                engine.use_ability(AbilityId.OVERCLOCK)
                return "ability:overclock"
            engine.step(direction)
            return f"attack:{direction.value}"

    # 7. Prioritize nearby items, unused relays, visible enemies, then stairs/boss
    hazards = {
        (x, y)
        for y in range(engine.floor.height)
        for x in range(engine.floor.width)
        if engine.floor.tiles[y][x] == TileType.HAZARD
    }
    avoid = danger_tiles | hazards

    item_targets = {(it.x, it.y) for it in engine.floor.items if engine.floor.explored[it.y][it.x]}
    relay_targets = {
        (x, y)
        for y in range(engine.floor.height)
        for x in range(engine.floor.width)
        if engine.floor.tiles[y][x] == TileType.RELAY and Point(x=x, y=y) not in engine.floor.used_relays
    }
    enemy_targets = {(e.x, e.y) for e in engine.floor.enemies}
    stairs_targets = {engine.floor.stairs_pos.as_tuple()} if engine.state.depth < engine.state.max_depth else set()

    for target_group in (item_targets, relay_targets, enemy_targets, stairs_targets):
        if not target_group:
            continue
        chosen = _bfs_direction(engine, target_group, avoid)
        if chosen is None:
            chosen = _bfs_direction(engine, target_group, danger_tiles)
        if chosen is not None:
            engine.step(chosen)
            return f"move:{chosen.value}"

    engine.step(Direction.WAIT)
    return "wait"
