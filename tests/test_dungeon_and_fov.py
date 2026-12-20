"""Tests for procedural dungeon generation, BFS connectivity, and shadowcasting FOV."""

from __future__ import annotations

import pytest

from rogue_signal.dungeon import generate_floor, verify_connectivity
from rogue_signal.fov import bresenham_line, compute_fov, has_line_of_sight
from rogue_signal.models import EnemyKind, Point, TileType


@pytest.mark.parametrize("seed", [101, 2026, 7777, 99991])
@pytest.mark.parametrize("depth", [1, 2, 3])
def test_procedural_floors_are_deterministic_and_connected(seed: int, depth: int) -> None:
    floor_a = generate_floor(seed=seed, depth=depth, max_depth=3)
    floor_b = generate_floor(seed=seed, depth=depth, max_depth=3)

    assert floor_a.tiles == floor_b.tiles
    assert floor_a.spawn_pos == floor_b.spawn_pos
    assert floor_a.stairs_pos == floor_b.stairs_pos
    assert verify_connectivity(floor_a)
    assert len(floor_a.rooms) >= 3

    if depth < 3:
        assert floor_a.tiles[floor_a.stairs_pos.y][floor_a.stairs_pos.x] == TileType.STAIRS_DOWN
    else:
        assert any(e.kind == EnemyKind.CORE_WARDEN for e in floor_a.enemies)


def test_shadowcasting_fov_respects_walls_and_sonar() -> None:
    floor = generate_floor(seed=2026, depth=1, max_depth=3)
    origin = floor.spawn_pos

    visible = compute_fov(floor, origin, radius=6, sonar_bonus=0)
    assert origin.as_tuple() in visible
    assert floor.visible[origin.y][origin.x] is True
    assert floor.explored[origin.y][origin.x] is True

    # Ensure distant tiles far outside radius are hidden before sonar
    far_hidden = any(
        not floor.visible[y][x]
        for y in range(floor.height)
        for x in range(floor.width)
        if floor.tiles[y][x] == TileType.FLOOR and abs(x - origin.x) + abs(y - origin.y) > 15
    )
    assert far_hidden

    # Sonar bonus expands explored & visible footprint
    sonar_visible = compute_fov(floor, origin, radius=6, sonar_bonus=6)
    assert len(sonar_visible) > len(visible)


def test_bresenham_and_line_of_sight_block_on_walls() -> None:
    pts = bresenham_line(0, 0, 4, 2)
    assert pts[0] == (0, 0)
    assert pts[-1] == (4, 2)

    floor = generate_floor(seed=2026, depth=3, max_depth=3)
    boss_room = floor.rooms[-1]
    c = boss_room.center
    # Boss room has cover pillars at (cx - 4, cy - 3); test LOS through pillar is blocked
    pillar_x, pillar_y = c.x - 4, c.y - 3
    assert floor.tiles[pillar_y][pillar_x] == TileType.WALL
    assert has_line_of_sight(floor, Point(x=pillar_x - 1, y=pillar_y), Point(x=pillar_x + 1, y=pillar_y)) is False
    assert has_line_of_sight(floor, c, Point(x=c.x + 2, y=c.y)) is True
