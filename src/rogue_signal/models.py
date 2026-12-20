"""Typed Pydantic v2 models for Rogue Signal Dungeon state, crafting, mods & replays."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class TileType(StrEnum):
    VOID = "void"
    WALL = "wall"
    FLOOR = "floor"
    DOOR = "door"
    STAIRS_DOWN = "stairs_down"
    RELAY = "relay"
    HAZARD = "hazard"


class Direction(StrEnum):
    UP = "up"
    DOWN = "down"
    LEFT = "left"
    RIGHT = "right"
    WAIT = "wait"

    @property
    def delta(self) -> tuple[int, int]:
        return {
            Direction.UP: (0, -1),
            Direction.DOWN: (0, 1),
            Direction.LEFT: (-1, 0),
            Direction.RIGHT: (1, 0),
            Direction.WAIT: (0, 0),
        }[self]


class ItemKind(StrEnum):
    COMPONENT = "component"
    CONSUMABLE = "consumable"
    GADGET = "gadget"
    RELIC = "relic"


class EnemyKind(StrEnum):
    DRONE = "drone"
    SENTINEL = "sentinel"
    SNIPER = "sniper"
    PHANTOM = "phantom"
    CORE_WARDEN = "core_warden"
    CUSTOM = "custom"


class AbilityId(StrEnum):
    PING_PULSE = "ping_pulse"
    PHASE_DASH = "phase_dash"
    EMP_BURST = "emp_burst"
    OVERCLOCK = "overclock"


class RoomKind(StrEnum):
    SPAWN = "spawn"
    STANDARD = "standard"
    SERVER_VAULT = "server_vault"
    RELAY_NODE = "relay_node"
    HAZARD_CHAMBER = "hazard_chamber"
    BOSS_ARENA = "boss_arena"


class GameStatus(StrEnum):
    PLAYING = "playing"
    AWAITING_EVENT = "awaiting_event"
    VICTORY = "victory"
    DEFEAT = "defeat"


class Point(BaseModel):
    x: int
    y: int

    def as_tuple(self) -> tuple[int, int]:
        return (self.x, self.y)

    def manhattan(self, other: Point) -> int:
        return abs(self.x - other.x) + abs(self.y - other.y)


class Room(BaseModel):
    id: int
    x: int
    y: int
    width: int
    height: int
    kind: RoomKind = RoomKind.STANDARD
    label: str = "Sector"

    @property
    def center(self) -> Point:
        return Point(x=self.x + self.width // 2, y=self.y + self.height // 2)

    def contains(self, x: int, y: int) -> bool:
        return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height

    def intersects(self, other: Room, padding: int = 1) -> bool:
        return not (
            self.x + self.width + padding <= other.x
            or other.x + other.width + padding <= self.x
            or self.y + self.height + padding <= other.y
            or other.y + other.height + padding <= self.y
        )


class ItemDef(BaseModel):
    id: str
    name: str
    kind: ItemKind
    glyph: str = "*"
    color: str = "#00f5d4"
    description: str
    heal_hp: int = 0
    gain_shield: int = 0
    gain_energy: int = 0
    damage: int = 0
    aoe_radius: int = 0
    stun_turns: int = 0
    stealth_turns: int = 0
    range_tiles: int = 0
    permanent_atk: int = 0
    permanent_max_energy: int = 0
    shield_shred: int = 0
    flavor: str = ""


class InventoryStack(BaseModel):
    item_id: str
    quantity: int = Field(default=1, ge=1)
    custom_flavor: str = ""


class FloorItem(BaseModel):
    id: str
    item_id: str
    x: int
    y: int


class CraftRecipe(BaseModel):
    id: str
    result_item_id: str
    ingredients: dict[str, int]
    summary: str


class EnemyBlueprint(BaseModel):
    id: str
    name: str
    kind: EnemyKind = EnemyKind.CUSTOM
    glyph: str = "E"
    color: str = "#ff6b6b"
    max_hp: int = Field(ge=1)
    shield: int = Field(default=0, ge=0)
    attack: int = Field(ge=1)
    defense: int = Field(default=0, ge=0)
    vision_range: int = Field(default=7, ge=2)
    attack_range: int = Field(default=1, ge=1)
    xp_value: int = Field(default=15, ge=1)
    drop_table: list[str] = Field(default_factory=list)
    min_depth: int = Field(default=1, ge=1)


class EnemyState(BaseModel):
    id: str
    blueprint_id: str
    name: str
    kind: EnemyKind
    glyph: str
    color: str
    x: int
    y: int
    hp: int
    max_hp: int
    shield: int = 0
    max_shield: int = 0
    attack: int
    defense: int = 0
    vision_range: int = 7
    attack_range: int = 1
    xp_value: int = 15
    stunned_turns: int = 0
    alerted: bool = False
    phase: int = 1
    cooldown: int = 0
    drop_table: list[str] = Field(default_factory=list)


class TelegraphZone(BaseModel):
    source_enemy_id: str
    label: str
    tiles: list[Point]
    damage: int
    apply_stun: int = 0
    turns_remaining: int = 1


class EventOption(BaseModel):
    id: str
    label: str
    description: str
    hp_delta: int = 0
    shield_delta: int = 0
    energy_delta: int = 0
    atk_delta: int = 0
    grant_items: list[str] = Field(default_factory=list)
    reveal_map: bool = False
    score_delta: int = 0


class RelayEvent(BaseModel):
    id: str
    title: str
    transmission: str
    source_tile: Point
    options: list[EventOption]


class AbilitySpec(BaseModel):
    id: AbilityId
    hotkey: str
    name: str
    energy_cost: int
    cooldown: int
    description: str


class PlayerState(BaseModel):
    x: int
    y: int
    hp: int = 36
    max_hp: int = 36
    shield: int = 6
    max_shield: int = 18
    energy: int = 10
    max_energy: int = 12
    energy_regen: int = 1
    attack: int = 6
    defense: int = 1
    vision_radius: int = 7
    level: int = 1
    xp: int = 0
    next_level_xp: int = 40
    overclock_active: bool = False
    stealth_turns: int = 0
    sonar_turns: int = 0
    last_direction: Direction = Direction.RIGHT
    cooldowns: dict[str, int] = Field(default_factory=dict)
    inventory: list[InventoryStack] = Field(default_factory=list)


class FloorMap(BaseModel):
    depth: int
    width: int
    height: int
    tiles: list[list[TileType]]
    explored: list[list[bool]]
    visible: list[list[bool]]
    rooms: list[Room] = Field(default_factory=list)
    stairs_pos: Point
    spawn_pos: Point
    used_relays: list[Point] = Field(default_factory=list)
    enemies: list[EnemyState] = Field(default_factory=list)
    items: list[FloorItem] = Field(default_factory=list)
    telegraphs: list[TelegraphZone] = Field(default_factory=list)

    def in_bounds(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height

    def is_walkable(self, x: int, y: int) -> bool:
        if not self.in_bounds(x, y):
            return False
        return self.tiles[y][x] not in (TileType.VOID, TileType.WALL)

    def blocks_sight(self, x: int, y: int) -> bool:
        if not self.in_bounds(x, y):
            return True
        return self.tiles[y][x] in (TileType.VOID, TileType.WALL)


class LogEntry(BaseModel):
    turn: int
    category: Literal["system", "combat", "craft", "lore", "danger", "loot", "boss"] = "system"
    message: str


class ModEventTemplate(BaseModel):
    id: str
    title: str
    transmission: str
    options: list[EventOption]


class ModPack(BaseModel):
    name: str
    version: str = "1.0.0"
    author: str = "community"
    description: str = ""
    items: list[ItemDef] = Field(default_factory=list)
    recipes: list[CraftRecipe] = Field(default_factory=list)
    enemies: list[EnemyBlueprint] = Field(default_factory=list)
    events: list[ModEventTemplate] = Field(default_factory=list)


class GameState(BaseModel):
    schema_version: str = "1.0"
    seed: int
    max_depth: int = 3
    depth: int = 1
    turn: int = 0
    score: int = 0
    enemies_defeated: int = 0
    items_crafted: int = 0
    relays_hacked: int = 0
    status: GameStatus = GameStatus.PLAYING
    player: PlayerState
    floor: FloorMap
    active_event: RelayEvent | None = None
    logs: list[LogEntry] = Field(default_factory=list)
    action_history: list[str] = Field(default_factory=list)
    mod_name: str = ""
    lore_mode: str = "OFFLINE"


class ReplayRecord(BaseModel):
    schema_version: str = "1.0"
    seed: int
    max_depth: int = 3
    mod_name: str = ""
    actions: list[str] = Field(default_factory=list)
    final_status: GameStatus = GameStatus.PLAYING
    final_turn: int = 0
    final_depth: int = 1
    final_score: int = 0
    enemies_defeated: int = 0
    items_crafted: int = 0
