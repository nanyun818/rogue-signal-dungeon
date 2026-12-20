"""Line-of-sight and symmetric shadowcasting Fog of War for Rogue Signal Dungeon."""

from __future__ import annotations

import math

from rogue_signal.models import FloorMap, Point


def bresenham_line(x0: int, y0: int, x1: int, y1: int) -> list[tuple[int, int]]:
    """Return integer grid coordinates along the Bresenham segment from (x0, y0) to (x1, y1)."""
    points: list[tuple[int, int]] = []
    dx = abs(x1 - x0)
    dy = abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx - dy
    cx, cy = x0, y0
    while True:
        points.append((cx, cy))
        if cx == x1 and cy == y1:
            break
        e2 = 2 * err
        if e2 > -dy:
            err -= dy
            cx += sx
        if e2 < dx:
            err += dx
            cy += sy
    return points


def has_line_of_sight(floor: FloorMap, start: Point, end: Point, max_distance: int | None = None) -> bool:
    """Return True if an unobstructed sight line exists between start and end."""
    dist = math.hypot(end.x - start.x, end.y - start.y)
    if max_distance is not None and dist > max_distance:
        return False
    line = bresenham_line(start.x, start.y, end.x, end.y)
    # Intermediate tiles must not block sight; the target tile itself may be a wall or enemy tile.
    for x, y in line[1:-1]:
        if floor.blocks_sight(x, y):
            return False
    return True


def _cast_octant(
    floor: FloorMap,
    ox: int,
    oy: int,
    radius: int,
    row: int,
    start_slope: float,
    end_slope: float,
    xx: int,
    xy: int,
    yx: int,
    yy: int,
    visible: set[tuple[int, int]],
) -> None:
    """Recursive shadowcasting over a single octant for smooth roguelike FOV."""
    if start_slope < end_slope:
        return
    radius_sq = radius * radius
    next_start = start_slope

    for i in range(row, radius + 1):
        blocked = False
        dy = -i
        for dx in range(-i, 1):
            l_slope = (dx - 0.5) / (dy + 0.5)
            r_slope = (dx + 0.5) / (dy - 0.5)
            if next_start < r_slope:
                continue
            if end_slope > l_slope:
                break

            ax = ox + dx * xx + dy * xy
            ay = oy + dx * yx + dy * yy
            if not floor.in_bounds(ax, ay):
                continue

            if dx * dx + dy * dy <= radius_sq:
                visible.add((ax, ay))

            is_opaque = floor.blocks_sight(ax, ay)
            if blocked:
                if is_opaque:
                    next_start = r_slope
                    continue
                blocked = False
                start_slope = next_start
            else:
                if is_opaque and i < radius:
                    blocked = True
                    _cast_octant(
                        floor,
                        ox,
                        oy,
                        radius,
                        i + 1,
                        start_slope,
                        l_slope,
                        xx,
                        xy,
                        yx,
                        yy,
                        visible,
                    )
                    next_start = r_slope
        if blocked:
            break


_OCTANT_TRANSFORMS = (
    (1, 0, 0, 1),
    (0, 1, 1, 0),
    (0, -1, 1, 0),
    (-1, 0, 0, 1),
    (-1, 0, 0, -1),
    (0, -1, -1, 0),
    (0, 1, -1, 0),
    (1, 0, 0, -1),
)


def compute_fov(floor: FloorMap, origin: Point, radius: int, sonar_bonus: int = 0) -> set[tuple[int, int]]:
    """Update floor.visible and floor.explored using 8-octant recursive shadowcasting."""
    for y in range(floor.height):
        for x in range(floor.width):
            floor.visible[y][x] = False

    visible_coords: set[tuple[int, int]] = set()
    if floor.in_bounds(origin.x, origin.y):
        visible_coords.add((origin.x, origin.y))

    for xx, xy, yx, yy in _OCTANT_TRANSFORMS:
        _cast_octant(floor, origin.x, origin.y, radius, 1, 1.0, 0.0, xx, xy, yx, yy, visible_coords)

    # Active Ping Pulse sonar reveals silhouettes & walls within extended radar radius.
    if sonar_bonus > 0:
        sonar_r = radius + sonar_bonus
        sonar_sq = sonar_r * sonar_r
        for y in range(max(0, origin.y - sonar_r), min(floor.height, origin.y + sonar_r + 1)):
            for x in range(max(0, origin.x - sonar_r), min(floor.width, origin.x + sonar_r + 1)):
                if (x - origin.x) ** 2 + (y - origin.y) ** 2 <= sonar_sq:
                    floor.explored[y][x] = True
                    if floor.is_walkable(x, y):
                        visible_coords.add((x, y))

    for x, y in visible_coords:
        floor.visible[y][x] = True
        floor.explored[y][x] = True

    return visible_coords
