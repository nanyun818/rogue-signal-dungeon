"""Deterministic procedural dungeon generator with guaranteed BFS connectivity & boss arenas."""

from __future__ import annotations

import random
from collections import deque

from rogue_signal.models import (
    EnemyBlueprint,
    EnemyKind,
    EnemyState,
    FloorItem,
    FloorMap,
    ModPack,
    Point,
    Room,
    RoomKind,
    TileType,
)


BASE_ENEMIES: dict[str, EnemyBlueprint] = {
    "drone": EnemyBlueprint(
        id="drone",
        name="Scout Drone",
        kind=EnemyKind.DRONE,
        glyph="d",
        color="#f97316",
        max_hp=11,
        shield=0,
        attack=4,
        defense=0,
        vision_range=7,
        attack_range=1,
        xp_value=14,
        drop_table=["capacitor", "nano_paste"],
        min_depth=1,
    ),
    "sentinel": EnemyBlueprint(
        id="sentinel",
        name="Aegis Sentinel",
        kind=EnemyKind.SENTINEL,
        glyph="S",
        color="#ef4444",
        max_hp=18,
        shield=6,
        attack=6,
        defense=1,
        vision_range=6,
        attack_range=1,
        xp_value=22,
        drop_table=["shield_coil", "capacitor"],
        min_depth=1,
    ),
    "sniper": EnemyBlueprint(
        id="sniper",
        name="Laser Sniper",
        kind=EnemyKind.SNIPER,
        glyph="R",
        color="#facc15",
        max_hp=14,
        shield=2,
        attack=8,
        defense=0,
        vision_range=9,
        attack_range=5,
        xp_value=25,
        drop_table=["optic_lens", "capacitor"],
        min_depth=1,
    ),
    "phantom": EnemyBlueprint(
        id="phantom",
        name="Phase Phantom",
        kind=EnemyKind.PHANTOM,
        glyph="P",
        color="#c084fc",
        max_hp=16,
        shield=4,
        attack=7,
        defense=1,
        vision_range=8,
        attack_range=1,
        xp_value=28,
        drop_table=["cipher_core", "optic_lens"],
        min_depth=2,
    ),
    "core_warden": EnemyBlueprint(
        id="core_warden",
        name="CORE WARDEN MK-IX",
        kind=EnemyKind.CORE_WARDEN,
        glyph="W",
        color="#ff2e63",
        max_hp=64,
        shield=18,
        attack=9,
        defense=2,
        vision_range=12,
        attack_range=4,
        xp_value=120,
        drop_table=["cipher_core", "overdrive_chip"],
        min_depth=3,
    ),
}

ROOM_LABELS: dict[RoomKind, list[str]] = {
    RoomKind.SPAWN: ["Uplink Airlock", "Drop Pod Bay", "Entry Bus"],
    RoomKind.STANDARD: ["Routing Hall", "Cooling Spine", "Packet Junction", "Fiber Vault"],
    RoomKind.SERVER_VAULT: ["Cold Storage Vault", "Cache Treasury", "Parts Locker"],
    RoomKind.RELAY_NODE: ["Signal Relay Hub", "Blackbox Terminal", "Cipher Switchboard"],
    RoomKind.HAZARD_CHAMBER: ["Arc Reactor Grid", "Firewall Surge Bay", "Live Bus Chamber"],
    RoomKind.BOSS_ARENA: ["CORE CITADEL"],
}

COMPONENT_POOL = ["capacitor", "optic_lens", "shield_coil", "cipher_core", "nano_paste"]


def spawn_enemy_from_blueprint(bp: EnemyBlueprint, enemy_id: str, x: int, y: int, depth: int) -> EnemyState:
    """Instantiate an EnemyState scaled modestly by dungeon depth."""
    depth_scale = max(0, depth - bp.min_depth)
    hp = bp.max_hp + depth_scale * 3
    shield = bp.shield + depth_scale * 2
    atk = bp.attack + depth_scale
    return EnemyState(
        id=enemy_id,
        blueprint_id=bp.id,
        name=bp.name,
        kind=bp.kind,
        glyph=bp.glyph,
        color=bp.color,
        x=x,
        y=y,
        hp=hp,
        max_hp=hp,
        shield=shield,
        max_shield=shield,
        attack=atk,
        defense=bp.defense,
        vision_range=bp.vision_range,
        attack_range=bp.attack_range,
        xp_value=bp.xp_value + depth_scale * 5,
        drop_table=list(bp.drop_table),
    )


def _carve_room(tiles: list[list[TileType]], room: Room) -> None:
    for y in range(room.y, room.y + room.height):
        for x in range(room.x, room.x + room.width):
            tiles[y][x] = TileType.FLOOR


def _carve_h_tunnel(tiles: list[list[TileType]], x1: int, x2: int, y: int) -> None:
    for x in range(min(x1, x2), max(x1, x2) + 1):
        if tiles[y][x] == TileType.VOID:
            tiles[y][x] = TileType.FLOOR


def _carve_v_tunnel(tiles: list[list[TileType]], y1: int, y2: int, x: int) -> None:
    for y in range(min(y1, y2), max(y1, y2) + 1):
        if tiles[y][x] == TileType.VOID:
            tiles[y][x] = TileType.FLOOR


def _wrap_walls(tiles: list[list[TileType]], width: int, height: int) -> None:
    """Surround carved floor tiles with solid walls."""
    for y in range(height):
        for x in range(width):
            if tiles[y][x] != TileType.VOID:
                continue
            touches_floor = False
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < width and 0 <= ny < height and tiles[ny][nx] == TileType.FLOOR:
                        touches_floor = True
                        break
                if touches_floor:
                    break
            if touches_floor:
                tiles[y][x] = TileType.WALL


def verify_connectivity(floor: FloorMap) -> bool:
    """BFS check verifying spawn can reach stairs and every room center."""
    visited: set[tuple[int, int]] = set()
    start = floor.spawn_pos.as_tuple()
    queue: deque[tuple[int, int]] = deque([start])
    visited.add(start)

    while queue:
        cx, cy = queue.popleft()
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            nx, ny = cx + dx, cy + dy
            if (nx, ny) not in visited and floor.is_walkable(nx, ny):
                visited.add((nx, ny))
                queue.append((nx, ny))

    if floor.stairs_pos.as_tuple() not in visited:
        return False
    for room in floor.rooms:
        c = room.center.as_tuple()
        if floor.is_walkable(c[0], c[1]) and c not in visited:
            return False
    return True


def _pick_free_tile_in_room(
    rng: random.Random,
    tiles: list[list[TileType]],
    room: Room,
    occupied: set[tuple[int, int]],
    avoid_hazards: bool = True,
) -> tuple[int, int] | None:
    candidates: list[tuple[int, int]] = []
    for y in range(room.y, room.y + room.height):
        for x in range(room.x, room.x + room.width):
            if (x, y) in occupied:
                continue
            tile = tiles[y][x]
            if tile == TileType.FLOOR or (not avoid_hazards and tile == TileType.HAZARD):
                candidates.append((x, y))
    if not candidates:
        return None
    return rng.choice(candidates)


def generate_floor(
    seed: int,
    depth: int,
    max_depth: int = 3,
    width: int = 48,
    height: int = 24,
    mod_pack: ModPack | None = None,
) -> FloorMap:
    """Generate a complete, connected, deterministic dungeon floor."""
    rng = random.Random(seed * 7919 + depth * 104729)
    tiles = [[TileType.VOID for _ in range(width)] for _ in range(height)]
    explored = [[False for _ in range(width)] for _ in range(height)]
    visible = [[False for _ in range(width)] for _ in range(height)]

    is_boss_floor = depth >= max_depth
    rooms: list[Room] = []

    if is_boss_floor:
        # Boss floor: Left spawn wing, middle relay/staging rooms, right grand Boss Arena.
        spawn_room = Room(
            id=0,
            x=2,
            y=height // 2 - 3,
            width=7,
            height=6,
            kind=RoomKind.SPAWN,
            label="Citadel Breach",
        )
        relay_room = Room(
            id=1,
            x=13,
            y=4,
            width=8,
            height=6,
            kind=RoomKind.RELAY_NODE,
            label="Override Relay",
        )
        vault_room = Room(
            id=2,
            x=13,
            y=height - 10,
            width=8,
            height=6,
            kind=RoomKind.SERVER_VAULT,
            label="Armory Cache",
        )
        boss_room = Room(
            id=3,
            x=width - 19,
            y=3,
            width=16,
            height=height - 6,
            kind=RoomKind.BOSS_ARENA,
            label="CORE CITADEL",
        )
        rooms = [spawn_room, relay_room, vault_room, boss_room]
        for rm in rooms:
            _carve_room(tiles, rm)

        # Carve cover pillars inside the Boss Arena (4 symmetrical tactical cover blocks)
        cx, cy = boss_room.center.x, boss_room.center.y
        for px, py in ((cx - 4, cy - 3), (cx - 4, cy + 3), (cx + 4, cy - 3), (cx + 4, cy + 3)):
            if boss_room.contains(px, py):
                tiles[py][px] = TileType.WALL

        # Connect spawn -> relay, spawn -> vault, relay -> boss, vault -> boss
        for a, b in ((spawn_room, relay_room), (spawn_room, vault_room), (relay_room, boss_room), (vault_room, boss_room)):
            ac, bc = a.center, b.center
            _carve_h_tunnel(tiles, ac.x, bc.x, ac.y)
            _carve_v_tunnel(tiles, ac.y, bc.y, bc.x)
    else:
        target_rooms = 8 + depth
        for _ in range(70):
            if len(rooms) >= target_rooms:
                break
            rw = rng.randint(6, 10)
            rh = rng.randint(4, 7)
            rx = rng.randint(2, width - rw - 3)
            ry = rng.randint(2, height - rh - 3)
            candidate = Room(id=len(rooms), x=rx, y=ry, width=rw, height=rh)
            if any(candidate.intersects(existing, padding=1) for existing in rooms):
                continue
            _carve_room(tiles, candidate)
            if rooms:
                prev = rooms[-1].center
                curr = candidate.center
                if rng.random() < 0.5:
                    _carve_h_tunnel(tiles, prev.x, curr.x, prev.y)
                    _carve_v_tunnel(tiles, prev.y, curr.y, curr.x)
                else:
                    _carve_v_tunnel(tiles, prev.y, curr.y, prev.x)
                    _carve_h_tunnel(tiles, prev.x, curr.x, curr.y)
            rooms.append(candidate)

        # Fallback guaranteed minimum rooms if RNG was tightly packed
        if len(rooms) < 3:
            r0 = Room(id=0, x=3, y=3, width=8, height=6)
            r1 = Room(id=1, x=width - 12, y=height - 10, width=8, height=6)
            rooms = [r0, r1]
            _carve_room(tiles, r0)
            _carve_room(tiles, r1)
            _carve_h_tunnel(tiles, r0.center.x, r1.center.x, r0.center.y)
            _carve_v_tunnel(tiles, r0.center.y, r1.center.y, r1.center.x)

        # Add one loop corridor for tactical flanking
        if len(rooms) >= 4:
            a, b = rooms[0].center, rooms[-2].center
            _carve_h_tunnel(tiles, a.x, b.x, a.y)
            _carve_v_tunnel(tiles, a.y, b.y, b.x)

        # Assign room archetypes
        rooms[0].kind = RoomKind.SPAWN
        if len(rooms) >= 3:
            rooms[1].kind = RoomKind.RELAY_NODE
        if len(rooms) >= 4:
            rooms[2].kind = RoomKind.SERVER_VAULT
        if len(rooms) >= 5:
            rooms[3].kind = RoomKind.HAZARD_CHAMBER
        for rm in rooms:
            rm.label = rng.choice(ROOM_LABELS[rm.kind])

    _wrap_walls(tiles, width, height)

    spawn_pos = rooms[0].center
    # Place stairs in the room farthest from spawn
    farthest_room = max(rooms[1:], key=lambda r: r.center.manhattan(spawn_pos))
    stairs_pos = farthest_room.center
    if not is_boss_floor:
        tiles[stairs_pos.y][stairs_pos.x] = TileType.STAIRS_DOWN

    occupied: set[tuple[int, int]] = {spawn_pos.as_tuple(), stairs_pos.as_tuple()}

    # Place special room features: Relay terminals & Hazard floor tiles
    for rm in rooms:
        if rm.kind == RoomKind.RELAY_NODE:
            rc = rm.center
            if rc.as_tuple() not in occupied:
                tiles[rc.y][rc.x] = TileType.RELAY
                occupied.add(rc.as_tuple())
        elif rm.kind == RoomKind.HAZARD_CHAMBER:
            rc = rm.center
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                hx, hy = rc.x + dx, rc.y + dy
                if rm.contains(hx, hy) and (hx, hy) not in occupied and tiles[hy][hx] == TileType.FLOOR:
                    tiles[hy][hx] = TileType.HAZARD

    # Assemble enemy blueprint pool (built-in + optional mod pack)
    blueprints = dict(BASE_ENEMIES)
    if mod_pack is not None:
        for bp in mod_pack.enemies:
            blueprints[bp.id] = bp

    regular_pool = [
        bp
        for bp in blueprints.values()
        if bp.kind != EnemyKind.CORE_WARDEN and bp.min_depth <= depth
    ]

    enemies: list[EnemyState] = []
    items: list[FloorItem] = []
    item_seq = 0
    enemy_seq = 0

    for rm in rooms:
        if rm.kind == RoomKind.SPAWN:
            # Give a guaranteed starter component in spawn room on Floor 1
            if depth == 1:
                pos = _pick_free_tile_in_room(rng, tiles, rm, occupied)
                if pos:
                    occupied.add(pos)
                    items.append(FloorItem(id=f"item-{depth}-{item_seq}", item_id="capacitor", x=pos[0], y=pos[1]))
                    item_seq += 1
            continue

        if rm.kind == RoomKind.BOSS_ARENA:
            boss_bp = blueprints["core_warden"]
            bx, by = rm.center.x + 2, rm.center.y
            if not (0 <= bx < width and 0 <= by < height and tiles[by][bx] == TileType.FLOOR):
                bx, by = rm.center.x, rm.center.y
            occupied.add((bx, by))
            enemies.append(spawn_enemy_from_blueprint(boss_bp, f"boss-{depth}", bx, by, depth))
            # Spawn two escort drones near arena flanks
            for _ in range(2):
                pos = _pick_free_tile_in_room(rng, tiles, rm, occupied)
                if pos:
                    occupied.add(pos)
                    enemies.append(
                        spawn_enemy_from_blueprint(blueprints["drone"], f"e-{depth}-{enemy_seq}", pos[0], pos[1], depth)
                    )
                    enemy_seq += 1
            continue

        # Regular rooms get 1-2 enemies
        num_enemies = 1 if rm.kind == RoomKind.RELAY_NODE else rng.randint(1, 2)
        for _ in range(num_enemies):
            pos = _pick_free_tile_in_room(rng, tiles, rm, occupied)
            if pos and regular_pool:
                bp = rng.choice(regular_pool)
                occupied.add(pos)
                enemies.append(spawn_enemy_from_blueprint(bp, f"e-{depth}-{enemy_seq}", pos[0], pos[1], depth))
                enemy_seq += 1

        # Loot distribution by room archetype
        loot_count = 2 if rm.kind in (RoomKind.SERVER_VAULT, RoomKind.HAZARD_CHAMBER) else (1 if rng.random() < 0.75 else 0)
        for _ in range(loot_count):
            pos = _pick_free_tile_in_room(rng, tiles, rm, occupied)
            if pos:
                occupied.add(pos)
                if rm.kind == RoomKind.SERVER_VAULT and rng.random() < 0.35:
                    chosen_item = rng.choice(["med_injector", "arc_grenade", "cipher_core"])
                elif rm.kind == RoomKind.HAZARD_CHAMBER:
                    chosen_item = rng.choice(["cipher_core", "optic_lens", "shield_coil"])
                else:
                    chosen_item = rng.choice(COMPONENT_POOL)
                items.append(FloorItem(id=f"item-{depth}-{item_seq}", item_id=chosen_item, x=pos[0], y=pos[1]))
                item_seq += 1

    floor = FloorMap(
        depth=depth,
        width=width,
        height=height,
        tiles=tiles,
        explored=explored,
        visible=visible,
        rooms=rooms,
        stairs_pos=stairs_pos,
        spawn_pos=spawn_pos,
        enemies=enemies,
        items=items,
    )
    if not verify_connectivity(floor):
        raise RuntimeError(f"Generated disconnected floor for seed={seed} depth={depth}")
    return floor
