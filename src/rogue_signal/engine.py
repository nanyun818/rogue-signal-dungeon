"""Core deterministic turn-based roguelike simulation engine for Rogue Signal Dungeon."""

from __future__ import annotations

import json
import random
from collections import deque
from pathlib import Path
from typing import Literal

from rogue_signal.crafting import CraftingCatalog
from rogue_signal.dungeon import BASE_ENEMIES, generate_floor, spawn_enemy_from_blueprint
from rogue_signal.fov import bresenham_line, compute_fov, has_line_of_sight
from rogue_signal.lore import LoreNarrator
from rogue_signal.models import (
    AbilityId,
    AbilitySpec,
    Direction,
    EnemyKind,
    EnemyState,
    FloorItem,
    GameState,
    GameStatus,
    InventoryStack,
    ItemKind,
    LogEntry,
    ModPack,
    PlayerState,
    Point,
    ReplayRecord,
    TelegraphZone,
    TileType,
)


ABILITIES: dict[AbilityId, AbilitySpec] = {
    AbilityId.PING_PULSE: AbilitySpec(
        id=AbilityId.PING_PULSE,
        hotkey="1",
        name="Ping Pulse",
        energy_cost=3,
        cooldown=4,
        description="Sonar scan: reveals enemies & corridors through walls (+6 radius) for 3 turns.",
    ),
    AbilityId.PHASE_DASH: AbilitySpec(
        id=AbilityId.PHASE_DASH,
        hotkey="2",
        name="Phase Dash",
        energy_cost=4,
        cooldown=3,
        description="Blink 2 tiles in your facing direction, bypassing hazards and enemies.",
    ),
    AbilityId.EMP_BURST: AbilitySpec(
        id=AbilityId.EMP_BURST,
        hotkey="3",
        name="EMP Burst",
        energy_cost=5,
        cooldown=5,
        description="Shockwave radius 2: strips 8 Shield, deals 5 DMG & stuns nearby enemies 2t.",
    ),
    AbilityId.OVERCLOCK: AbilitySpec(
        id=AbilityId.OVERCLOCK,
        hotkey="4",
        name="Overclock",
        energy_cost=4,
        cooldown=4,
        description="Supercharge next strike for 2x damage + gain +4 Shield immediately.",
    ),
}


class GameEngine:
    """Deterministic simulation controller powering TUI, headless demo bot, and replays."""

    def __init__(
        self,
        seed: int = 2026,
        max_depth: int = 3,
        width: int = 48,
        height: int = 24,
        mod_pack: ModPack | None = None,
        api_base: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        state: GameState | None = None,
    ) -> None:
        self.mod_pack = mod_pack
        self.catalog = CraftingCatalog(mod_pack)
        self.width = width
        self.height = height
        self._rng = random.Random(seed * 9973 + 42)
        self.narrator = LoreNarrator(
            seed=seed,
            mod_pack=mod_pack,
            api_base=api_base,
            api_key=api_key,
            model=model,
        )

        if state is not None:
            self.state = state
            self.width = state.floor.width
            self.height = state.floor.height
            # Advance RNG deterministically to match loaded turn count
            self._rng = random.Random(state.seed * 9973 + state.turn * 131 + state.depth * 17)
            self._recompute_fov()
            return

        floor = generate_floor(
            seed=seed,
            depth=1,
            max_depth=max_depth,
            width=width,
            height=height,
            mod_pack=mod_pack,
        )
        player = PlayerState(
            x=floor.spawn_pos.x,
            y=floor.spawn_pos.y,
            inventory=[
                InventoryStack(item_id="med_injector", quantity=1),
                InventoryStack(item_id="nano_paste", quantity=1),
            ],
        )
        self.state = GameState(
            seed=seed,
            max_depth=max_depth,
            depth=1,
            player=player,
            floor=floor,
            mod_name=mod_pack.name if mod_pack else "",
            lore_mode=self.narrator.mode_label,
        )
        self._recompute_fov()
        self.log(self.narrator.floor_intro(1), "lore")
        if mod_pack:
            self.log(f"Mod pack loaded: {mod_pack.name} v{mod_pack.version} by {mod_pack.author}.", "system")

    @property
    def player(self) -> PlayerState:
        return self.state.player

    @property
    def floor(self):
        return self.state.floor

    def log(
        self,
        message: str,
        category: Literal["system", "combat", "craft", "lore", "danger", "loot", "boss"] = "system",
    ) -> None:
        self.state.logs.append(LogEntry(turn=self.state.turn, category=category, message=message))
        if len(self.state.logs) > 80:
            self.state.logs = self.state.logs[-80:]

    def _recompute_fov(self) -> None:
        sonar_bonus = 6 if self.player.sonar_turns > 0 else 0
        compute_fov(
            self.floor,
            Point(x=self.player.x, y=self.player.y),
            self.player.vision_radius,
            sonar_bonus=sonar_bonus,
        )

    def _enemy_at(self, x: int, y: int) -> EnemyState | None:
        for enemy in self.floor.enemies:
            if enemy.hp > 0 and enemy.x == x and enemy.y == y:
                return enemy
        return None

    def _pickup_items_at(self, x: int, y: int) -> None:
        remaining: list[FloorItem] = []
        for item in self.floor.items:
            if item.x == x and item.y == y:
                item_def = self.catalog.get_item(item.item_id)
                self.catalog.add_item(self.player.inventory, item.item_id, 1)
                self.state.score += 10
                self.log(f"Scavenged [{item_def.name}] ({item_def.kind.value}).", "loot")
            else:
                remaining.append(item)
        self.floor.items = remaining

    def _damage_player(self, raw_damage: int, source_name: str, ignore_defense: bool = False) -> int:
        dmg = raw_damage if ignore_defense else max(1, raw_damage - self.player.defense)
        shield_absorbed = min(self.player.shield, dmg)
        self.player.shield -= shield_absorbed
        hp_loss = dmg - shield_absorbed
        self.player.hp = max(0, self.player.hp - hp_loss)
        if shield_absorbed > 0 and hp_loss > 0:
            self.log(
                f"{source_name} hits for {dmg} ({shield_absorbed} SHD absorbed, -{hp_loss} HP)!",
                "danger",
            )
        elif shield_absorbed > 0:
            self.log(f"{source_name} strikes your shield (-{shield_absorbed} SHD).", "combat")
        else:
            self.log(f"{source_name} strikes you for -{hp_loss} HP!", "danger")

        if self.player.hp <= 0:
            self.state.status = GameStatus.DEFEAT
            self.log("SIGNAL LOST // Your chassis collapsed in the sub-net. Press [R] to reboot.", "danger")
        return dmg

    def _damage_enemy(
        self,
        enemy: EnemyState,
        raw_damage: int,
        shield_shred: int = 0,
        source_label: str = "Strike",
    ) -> int:
        if shield_shred > 0 and enemy.shield > 0:
            shred = min(enemy.shield, shield_shred)
            enemy.shield -= shred
            self.log(f"{source_label} shreds {shred} Shield off {enemy.name}!", "combat")

        dmg = max(1, raw_damage - enemy.defense)
        absorbed = min(enemy.shield, dmg)
        enemy.shield -= absorbed
        hp_loss = dmg - absorbed
        enemy.hp = max(0, enemy.hp - hp_loss)
        enemy.alerted = True

        self.log(
            f"{source_label} hits {enemy.name} for {dmg} DMG (HP {enemy.hp}/{enemy.max_hp}, SHD {enemy.shield}).",
            "combat",
        )

        # Phase Phantom blinks away when struck and still alive
        if enemy.hp > 0 and enemy.kind == EnemyKind.PHANTOM and enemy.cooldown <= 0:
            self._phantom_blink(enemy)
            enemy.cooldown = 3

        # Boss Phase 2 transition at <= 50% HP
        if enemy.hp > 0 and enemy.kind == EnemyKind.CORE_WARDEN and enemy.phase == 1 and enemy.hp <= enemy.max_hp // 2:
            enemy.phase = 2
            enemy.shield = min(enemy.max_shield, enemy.shield + 10)
            enemy.attack += 2
            self.log(
                "CORE WARDEN MK-IX ENTERS PHASE 2 // OVERLOAD PROTOCOL! Shield regenerated & EMP surges active!",
                "boss",
            )

        if enemy.hp <= 0:
            self._handle_enemy_death(enemy)
        return dmg

    def _phantom_blink(self, enemy: EnemyState) -> None:
        candidates: list[tuple[int, int]] = []
        for dy in range(-3, 4):
            for dx in range(-3, 4):
                nx, ny = enemy.x + dx, enemy.y + dy
                if abs(dx) + abs(dy) < 2:
                    continue
                if (
                    self.floor.is_walkable(nx, ny)
                    and (nx, ny) != (self.player.x, self.player.y)
                    and self._enemy_at(nx, ny) is None
                ):
                    candidates.append((nx, ny))
        if candidates:
            nx, ny = self._rng.choice(candidates)
            enemy.x, enemy.y = nx, ny
            self.log(f"{enemy.name} phase-blinks through static to ({nx}, {ny})!", "combat")

    def _handle_enemy_death(self, enemy: EnemyState) -> None:
        self.floor.enemies = [e for e in self.floor.enemies if e.id != enemy.id]
        self.floor.telegraphs = [t for t in self.floor.telegraphs if t.source_enemy_id != enemy.id]
        self.state.enemies_defeated += 1
        self.state.score += enemy.xp_value * 3
        self.player.xp += enemy.xp_value
        self.log(f"Destroyed {enemy.name} (+{enemy.xp_value} XP).", "combat")

        # Component drop
        if enemy.drop_table and (enemy.kind == EnemyKind.CORE_WARDEN or self._rng.random() < 0.72):
            drop_id = self._rng.choice(enemy.drop_table)
            if drop_id in self.catalog.items:
                self.floor.items.append(
                    FloorItem(
                        id=f"drop-{self.state.turn}-{enemy.id}",
                        item_id=drop_id,
                        x=enemy.x,
                        y=enemy.y,
                    )
                )
                self.log(f"{enemy.name} dropped {self.catalog.get_item(drop_id).name}.", "loot")

        self._check_level_up()

        if enemy.kind == EnemyKind.CORE_WARDEN:
            self.state.status = GameStatus.VICTORY
            self.state.score += 500
            self.log(
                "CORE WARDEN MK-IX NEUTRALIZED // Signal lockdown shattered! You escaped the sub-net!",
                "boss",
            )

    def _check_level_up(self) -> None:
        while self.player.xp >= self.player.next_level_xp:
            self.player.xp -= self.player.next_level_xp
            self.player.level += 1
            self.player.next_level_xp = int(self.player.next_level_xp * 1.45)
            self.player.max_hp += 6
            self.player.hp = min(self.player.max_hp, self.player.hp + 10)
            self.player.attack += 1
            self.player.max_shield += 2
            self.player.shield = min(self.player.max_shield, self.player.shield + 4)
            self.log(
                f"FIRMWARE UPGRADE Lv.{self.player.level}! +6 Max HP, +1 ATK, +4 Shield.",
                "system",
            )

    def step(self, direction: Direction) -> bool:
        """Perform a movement, melee bump attack, wait, or interact with relay/stairs."""
        if self.state.status != GameStatus.PLAYING:
            return False

        self.state.action_history.append(f"move:{direction.value}")
        if direction != Direction.WAIT:
            self.player.last_direction = direction

        dx, dy = direction.delta
        tx, ty = self.player.x + dx, self.player.y + dy

        if direction == Direction.WAIT:
            self.player.energy = min(self.player.max_energy, self.player.energy + 2)
            self.log("Held position and recharged +2 Signal Energy.", "system")
            self._finish_turn()
            return True

        target_enemy = self._enemy_at(tx, ty)
        if target_enemy is not None:
            raw = self.player.attack
            label = "Melee Strike"
            if self.player.overclock_active:
                raw *= 2
                self.player.overclock_active = False
                label = "OVERCLOCK STRIKE"
            elif self._rng.random() < 0.15:
                raw = int(raw * 1.5)
                label = "Critical Strike"
            self._damage_enemy(target_enemy, raw, source_label=label)
            if self.state.status == GameStatus.PLAYING:
                self._finish_turn()
            return True

        if not self.floor.is_walkable(tx, ty):
            self.log("Blocked by reinforced bulkhead.", "system")
            return False

        self.player.x, self.player.y = tx, ty
        self._pickup_items_at(tx, ty)

        tile = self.floor.tiles[ty][tx]
        if tile == TileType.HAZARD:
            self._damage_player(3, "Arc Floor Hazard", ignore_defense=True)
            if self.state.status != GameStatus.PLAYING:
                return True
        elif tile == TileType.RELAY and Point(x=tx, y=ty) not in self.floor.used_relays:
            event = self.narrator.build_relay_event(self.state.depth, Point(x=tx, y=ty))
            self.state.active_event = event
            self.state.status = GameStatus.AWAITING_EVENT
            self.log(f"Signal Relay intercepted: {event.title}. Choose a protocol!", "lore")
            self._recompute_fov()
            return True
        elif tile == TileType.STAIRS_DOWN:
            self.descend_floor()
            return True

        self._finish_turn()
        return True

    def descend_floor(self) -> bool:
        """Descend to the next dungeon layer when standing on stairs."""
        if self.state.status != GameStatus.PLAYING:
            return False
        if self.floor.tiles[self.player.y][self.player.x] != TileType.STAIRS_DOWN:
            return False
        if self.state.depth >= self.state.max_depth:
            return False

        self.state.depth += 1
        self.state.score += 100
        self.state.floor = generate_floor(
            seed=self.state.seed,
            depth=self.state.depth,
            max_depth=self.state.max_depth,
            width=self.width,
            height=self.height,
            mod_pack=self.mod_pack,
        )
        self.player.x = self.floor.spawn_pos.x
        self.player.y = self.floor.spawn_pos.y
        self.player.shield = min(self.player.max_shield, self.player.shield + 6)
        self.player.energy = min(self.player.max_energy, self.player.energy + 4)
        self._recompute_fov()
        self.log(f"Descended to Depth {self.state.depth}/{self.state.max_depth} (+6 Shield).", "system")
        self.log(self.narrator.floor_intro(self.state.depth), "lore")
        return True

    def resolve_event(self, option_index: int) -> bool:
        """Apply the chosen option from an active Relay Terminal event."""
        if self.state.status != GameStatus.AWAITING_EVENT or self.state.active_event is None:
            return False
        event = self.state.active_event
        if not (0 <= option_index < len(event.options)):
            return False

        self.state.action_history.append(f"event:{option_index}")
        opt = event.options[option_index]
        self.floor.used_relays.append(event.source_tile)
        self.state.relays_hacked += 1
        self.state.active_event = None
        self.state.status = GameStatus.PLAYING

        if opt.hp_delta > 0:
            self.player.hp = min(self.player.max_hp, self.player.hp + opt.hp_delta)
        elif opt.hp_delta < 0:
            self._damage_player(abs(opt.hp_delta), "Relay Feedback", ignore_defense=True)

        if opt.shield_delta:
            self.player.shield = max(0, min(self.player.max_shield, self.player.shield + opt.shield_delta))
        if opt.energy_delta:
            self.player.energy = max(0, min(self.player.max_energy, self.player.energy + opt.energy_delta))
        if opt.atk_delta:
            self.player.attack += opt.atk_delta
        for item_id in opt.grant_items:
            if item_id in self.catalog.items:
                self.catalog.add_item(self.player.inventory, item_id, 1)
        if opt.reveal_map:
            for y in range(self.floor.height):
                for x in range(self.floor.width):
                    if self.floor.tiles[y][x] != TileType.VOID:
                        self.floor.explored[y][x] = True
        self.state.score += opt.score_delta
        self.log(f"Relay resolved [{opt.label}]: {opt.description}", "lore")

        if self.state.status == GameStatus.PLAYING:
            self._finish_turn()
        return True

    def use_ability(self, ability_id: AbilityId) -> bool:
        """Trigger one of the 4 Signal Hacking abilities."""
        if self.state.status != GameStatus.PLAYING:
            return False
        spec = ABILITIES[ability_id]
        cd = self.player.cooldowns.get(ability_id.value, 0)
        if cd > 0:
            self.log(f"{spec.name} is recharging ({cd}t remaining).", "system")
            return False
        if self.player.energy < spec.energy_cost:
            self.log(f"Need {spec.energy_cost} ENG for {spec.name} (have {self.player.energy}).", "system")
            return False

        self.state.action_history.append(f"ability:{ability_id.value}")
        self.player.energy -= spec.energy_cost
        self.player.cooldowns[ability_id.value] = spec.cooldown

        if ability_id == AbilityId.PING_PULSE:
            self.player.sonar_turns = 3
            self.log("PING PULSE active! Radar reveals threats through walls for 3 turns.", "system")
            self._recompute_fov()
            self._finish_turn()
            return True

        if ability_id == AbilityId.PHASE_DASH:
            dx, dy = self.player.last_direction.delta
            if (dx, dy) == (0, 0):
                dx, dy = (1, 0)
            dest: tuple[int, int] | None = None
            for dist in (2, 1):
                nx, ny = self.player.x + dx * dist, self.player.y + dy * dist
                if self.floor.is_walkable(nx, ny) and self._enemy_at(nx, ny) is None:
                    dest = (nx, ny)
                    break
            if dest is None:
                # Refund if completely walled in
                self.player.energy += spec.energy_cost
                self.player.cooldowns[ability_id.value] = 0
                self.log("Phase Dash destination obstructed!", "system")
                return False
            self.player.x, self.player.y = dest
            self._pickup_items_at(dest[0], dest[1])
            self.log(f"PHASE DASH blinked to ({dest[0]}, {dest[1]}).", "system")
            if self.floor.tiles[dest[1]][dest[0]] == TileType.STAIRS_DOWN:
                self.descend_floor()
                return True
            self._finish_turn()
            return True

        if ability_id == AbilityId.EMP_BURST:
            hits = 0
            for enemy in list(self.floor.enemies):
                if abs(enemy.x - self.player.x) + abs(enemy.y - self.player.y) <= 2:
                    enemy.stunned_turns = max(enemy.stunned_turns, 2)
                    self._damage_enemy(enemy, 5, shield_shred=8, source_label="EMP Burst")
                    hits += 1
            if hits == 0:
                self.log("EMP Burst crackled harmlessly (no enemies in radius 2).", "combat")
            if self.state.status == GameStatus.PLAYING:
                self._finish_turn()
            return True

        if ability_id == AbilityId.OVERCLOCK:
            self.player.overclock_active = True
            self.player.shield = min(self.player.max_shield, self.player.shield + 4)
            self.log("OVERCLOCK engaged! Next melee strike deals 2x DMG (+4 Shield).", "system")
            self._finish_turn()
            return True

        return False

    def craft_recipe(self, recipe_id: str) -> tuple[bool, str]:
        """Craft a tactical item from scavenged components (free action, does not forfeit turn)."""
        if self.state.status != GameStatus.PLAYING:
            return False, "Cannot craft right now."
        recipe = self.catalog.get_recipe(recipe_id)
        if recipe is None:
            return False, f"Unknown recipe: {recipe_id}"
        if not self.catalog.can_craft(self.player.inventory, recipe):
            ok, msg, _ = self.catalog.execute_craft(self.player.inventory, recipe_id)
            self.log(msg, "craft")
            return ok, msg

        result_def = self.catalog.get_item(recipe.result_item_id)
        flavor = self.narrator.craft_flavor(result_def.id, result_def.name)
        ok, msg, _ = self.catalog.execute_craft(self.player.inventory, recipe_id, custom_flavor=flavor)
        if ok:
            self.state.action_history.append(f"craft:{recipe_id}")
            self.state.items_crafted += 1
            self.state.score += 25
            self.log(f"{msg} — \"{flavor}\"", "craft")
        return ok, msg

    def use_item(self, item_id: str) -> tuple[bool, str]:
        """Activate a consumable, gadget, or relic from inventory."""
        if self.state.status != GameStatus.PLAYING:
            return False, "Cannot use items right now."
        if self.catalog.count_item(self.player.inventory, item_id) <= 0:
            return False, f"You do not hold '{item_id}'."

        item_def = self.catalog.get_item(item_id)
        if item_def.kind == ItemKind.COMPONENT:
            return False, f"{item_def.name} is a crafting component. Press [C] to craft with it."

        # Check ranged targeting before consuming
        ranged_target: EnemyState | None = None
        if item_def.range_tiles > 0 and item_def.aoe_radius == 0:
            visible_enemies = [
                e
                for e in self.floor.enemies
                if self.floor.visible[e.y][e.x]
                and abs(e.x - self.player.x) + abs(e.y - self.player.y) <= item_def.range_tiles
            ]
            if not visible_enemies:
                msg = f"No visible target within {item_def.range_tiles} tiles for {item_def.name}."
                self.log(msg, "system")
                return False, msg
            ranged_target = min(
                visible_enemies,
                key=lambda e: abs(e.x - self.player.x) + abs(e.y - self.player.y),
            )

        self.catalog.consume_item(self.player.inventory, item_id, 1)
        self.state.action_history.append(f"use:{item_id}")

        if item_def.heal_hp > 0:
            before = self.player.hp
            self.player.hp = min(self.player.max_hp, self.player.hp + item_def.heal_hp)
            self.log(f"Used {item_def.name}: restored +{self.player.hp - before} HP.", "loot")
        if item_def.gain_shield > 0:
            self.player.shield = min(self.player.max_shield, self.player.shield + item_def.gain_shield)
            self.log(f"Used {item_def.name}: +{item_def.gain_shield} Shield.", "loot")
        if item_def.permanent_max_energy > 0:
            self.player.max_energy += item_def.permanent_max_energy
        if item_def.gain_energy > 0:
            self.player.energy = min(self.player.max_energy, self.player.energy + item_def.gain_energy)
        if item_def.stealth_turns > 0:
            self.player.stealth_turns = max(self.player.stealth_turns, item_def.stealth_turns)
            self.log(f"Phase Cloak active: invisible to hostiles for {item_def.stealth_turns} turns.", "system")
        if item_def.permanent_atk > 0:
            self.player.attack += item_def.permanent_atk
            self.log(f"Installed {item_def.name}: permanently +{item_def.permanent_atk} ATK!", "craft")

        if ranged_target is not None:
            if item_def.stun_turns > 0:
                ranged_target.stunned_turns = max(ranged_target.stunned_turns, item_def.stun_turns)
            self._damage_enemy(
                ranged_target,
                item_def.damage,
                shield_shred=item_def.shield_shred,
                source_label=item_def.name,
            )

        if item_def.aoe_radius > 0:
            hits = 0
            for enemy in list(self.floor.enemies):
                dist = max(abs(enemy.x - self.player.x), abs(enemy.y - self.player.y))
                if dist <= item_def.aoe_radius:
                    if item_def.stun_turns > 0:
                        enemy.stunned_turns = max(enemy.stunned_turns, item_def.stun_turns)
                    self._damage_enemy(
                        enemy,
                        item_def.damage,
                        shield_shred=item_def.shield_shred,
                        source_label=item_def.name,
                    )
                    hits += 1
            if hits == 0:
                self.log(f"Deployed {item_def.name}, but no hostiles were within blast radius.", "combat")

        if self.state.status == GameStatus.PLAYING:
            self._finish_turn()
        return True, f"Activated {item_def.name}."

    def _finish_turn(self) -> None:
        self.state.turn += 1
        # Tick cooldowns & energy regen
        for key in list(self.player.cooldowns.keys()):
            if self.player.cooldowns[key] > 0:
                self.player.cooldowns[key] -= 1
        if self.player.stealth_turns > 0:
            self.player.stealth_turns -= 1
        if self.player.sonar_turns > 0:
            self.player.sonar_turns -= 1
        self.player.energy = min(self.player.max_energy, self.player.energy + self.player.energy_regen)

        # 1. Resolve existing telegraphs whose countdown hits 0
        self._resolve_telegraphs()
        if self.state.status != GameStatus.PLAYING:
            self._recompute_fov()
            return

        # 2. Run enemy AI turns
        self._run_enemy_turns()
        self._recompute_fov()

    def _resolve_telegraphs(self) -> None:
        active_next: list[TelegraphZone] = []
        player_pos = (self.player.x, self.player.y)
        for zone in self.floor.telegraphs:
            zone.turns_remaining -= 1
            if zone.turns_remaining > 0:
                active_next.append(zone)
                continue
            hit_coords = {pt.as_tuple() for pt in zone.tiles}
            if player_pos in hit_coords:
                self._damage_player(zone.damage, zone.label)
                if self.state.status != GameStatus.PLAYING:
                    self.floor.telegraphs = []
                    return
            else:
                self.log(f"Evaded {zone.label}!", "combat")
        self.floor.telegraphs = active_next

    def _bfs_next_step(self, start: tuple[int, int], goal: tuple[int, int], max_nodes: int = 160) -> tuple[int, int] | None:
        """Compute shortest next walkable step toward goal avoiding other enemies."""
        if start == goal:
            return None
        occupied = {(e.x, e.y) for e in self.floor.enemies if e.hp > 0 and (e.x, e.y) != start}
        queue: deque[tuple[int, int]] = deque([start])
        came_from: dict[tuple[int, int], tuple[int, int] | None] = {start: None}
        explored = 0

        while queue and explored < max_nodes:
            curr = queue.popleft()
            explored += 1
            if curr == goal:
                break
            cx, cy = curr
            for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                nxt = (cx + dx, cy + dy)
                if nxt in came_from:
                    continue
                if nxt != goal and (not self.floor.is_walkable(nxt[0], nxt[1]) or nxt in occupied):
                    continue
                came_from[nxt] = curr
                queue.append(nxt)

        if goal not in came_from:
            return None
        step = goal
        while came_from[step] is not None and came_from[step] != start:
            step = came_from[step]  # type: ignore[assignment]
        return step

    def _run_enemy_turns(self) -> None:
        player_pt = Point(x=self.player.x, y=self.player.y)
        for enemy in list(self.floor.enemies):
            if enemy.hp <= 0 or self.state.status != GameStatus.PLAYING:
                continue
            if enemy.cooldown > 0:
                enemy.cooldown -= 1
            if enemy.stunned_turns > 0:
                enemy.stunned_turns -= 1
                self.log(f"{enemy.name} is stunned ({enemy.stunned_turns}t left).", "combat")
                continue

            enemy_pt = Point(x=enemy.x, y=enemy.y)
            dist = enemy_pt.manhattan(player_pt)
            can_see = (
                self.player.stealth_turns == 0
                and dist <= enemy.vision_range
                and has_line_of_sight(self.floor, enemy_pt, player_pt, enemy.vision_range)
            )
            if can_see:
                enemy.alerted = True
            if not enemy.alerted or self.player.stealth_turns > 0:
                continue

            # Boss tactical patterns
            if enemy.kind == EnemyKind.CORE_WARDEN:
                self._boss_ai_turn(enemy, player_pt, dist)
                continue

            # Laser Sniper telegraphs a dodgeable beam line from distance
            if enemy.kind == EnemyKind.SNIPER and 2 <= dist <= enemy.attack_range and can_see and enemy.cooldown == 0:
                line_pts = [
                    Point(x=px, y=py)
                    for px, py in bresenham_line(enemy.x, enemy.y, self.player.x, self.player.y)[1:]
                    if self.floor.is_walkable(px, py)
                ]
                if line_pts:
                    self.floor.telegraphs.append(
                        TelegraphZone(
                            source_enemy_id=enemy.id,
                            label=f"{enemy.name} Beam",
                            tiles=line_pts,
                            damage=enemy.attack,
                            turns_remaining=1,
                        )
                    )
                    enemy.cooldown = 2
                    self.log(f"WARNING! {enemy.name} locks a beam onto your lane! Step sideways!", "danger")
                    continue

            # Adjacent melee attack
            if dist == 1:
                self._damage_player(enemy.attack, enemy.name)
                continue

            # Chase player using BFS pathfinding
            nxt = self._bfs_next_step((enemy.x, enemy.y), (self.player.x, self.player.y))
            if nxt is not None and nxt != (self.player.x, self.player.y):
                enemy.x, enemy.y = nxt

    def _boss_ai_turn(self, boss: EnemyState, player_pt: Point, dist: int) -> None:
        """Multi-phase tactical Boss AI with telegraphed attacks and escort summons."""
        if boss.cooldown == 0:
            if boss.phase == 2 and dist <= 4:
                # Phase 2 radial EMP Surge around boss
                ring: list[Point] = []
                for dy in range(-3, 4):
                    for dx in range(-3, 4):
                        if dx == 0 and dy == 0:
                            continue
                        if abs(dx) + abs(dy) <= 3:
                            nx, ny = boss.x + dx, boss.y + dy
                            if self.floor.is_walkable(nx, ny):
                                ring.append(Point(x=nx, y=ny))
                self.floor.telegraphs.append(
                    TelegraphZone(
                        source_enemy_id=boss.id,
                        label="WARDEN EMP SURGE",
                        tiles=ring,
                        damage=boss.attack + 2,
                        turns_remaining=1,
                    )
                )
                boss.cooldown = 3
                self.log("BOSS TELEGRAPH // CORE WARDEN charges a radial EMP SURGE! Evacuate yellow tiles!", "boss")
                return

            # Cross-beam laser sweep along boss row and column
            sweep: list[Point] = []
            for ddx, ddy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                for step in range(1, 8):
                    nx, ny = boss.x + ddx * step, boss.y + ddy * step
                    if not self.floor.is_walkable(nx, ny):
                        break
                    sweep.append(Point(x=nx, y=ny))
            self.floor.telegraphs.append(
                TelegraphZone(
                    source_enemy_id=boss.id,
                    label="WARDEN CROSS-LASER",
                    tiles=sweep,
                    damage=boss.attack + 1,
                    turns_remaining=1,
                )
            )
            boss.cooldown = 2 if boss.phase == 2 else 3
            self.log("BOSS TELEGRAPH // CORE WARDEN aims a 4-way CROSS-LASER! Move off the axes!", "boss")

            # Occasionally summon a Scout Drone if arena is sparse
            if len(self.floor.enemies) < 3:
                for dx, dy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
                    sx, sy = boss.x + dx, boss.y + dy
                    if (
                        self.floor.is_walkable(sx, sy)
                        and (sx, sy) != (self.player.x, self.player.y)
                        and self._enemy_at(sx, sy) is None
                    ):
                        drone = spawn_enemy_from_blueprint(
                            BASE_ENEMIES["drone"],
                            f"summon-{self.state.turn}",
                            sx,
                            sy,
                            self.state.depth,
                        )
                        drone.alerted = True
                        self.floor.enemies.append(drone)
                        self.log("CORE WARDEN deploys a backup Scout Drone!", "boss")
                        break
            return

        if dist == 1:
            self._damage_player(boss.attack, boss.name)
            return

        nxt = self._bfs_next_step((boss.x, boss.y), (player_pt.x, player_pt.y))
        if nxt is not None and nxt != (player_pt.x, player_pt.y):
            boss.x, boss.y = nxt

    def save_to_file(self, path: str | Path) -> Path:
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(self.state.model_dump_json(indent=2), encoding="utf-8")
        self.log(f"Saved run snapshot to {out_path.name}.", "system")
        return out_path

    @classmethod
    def load_from_file(
        cls,
        path: str | Path,
        mod_pack: ModPack | None = None,
        api_base: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
    ) -> GameEngine:
        raw = Path(path).read_text(encoding="utf-8")
        loaded = GameState.model_validate_json(raw)
        return cls(
            seed=loaded.seed,
            max_depth=loaded.max_depth,
            width=loaded.floor.width,
            height=loaded.floor.height,
            mod_pack=mod_pack,
            api_base=api_base,
            api_key=api_key,
            model=model,
            state=loaded,
        )

    def export_replay(self, path: str | Path | None = None) -> ReplayRecord:
        record = ReplayRecord(
            seed=self.state.seed,
            max_depth=self.state.max_depth,
            mod_name=self.state.mod_name,
            actions=list(self.state.action_history),
            final_status=self.state.status,
            final_turn=self.state.turn,
            final_depth=self.state.depth,
            final_score=self.state.score,
            enemies_defeated=self.state.enemies_defeated,
            items_crafted=self.state.items_crafted,
        )
        if path is not None:
            out = Path(path)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(record.model_dump(mode="json"), indent=2), encoding="utf-8")
        return record

    def apply_action_code(self, code: str) -> bool:
        """Replay a single recorded action token (e.g., 'move:right', 'ability:emp_burst')."""
        if ":" not in code:
            return False
        verb, arg = code.split(":", 1)
        if verb == "move":
            return self.step(Direction(arg))
        if verb == "ability":
            return self.use_ability(AbilityId(arg))
        if verb == "craft":
            ok, _ = self.craft_recipe(arg)
            return ok
        if verb == "use":
            ok, _ = self.use_item(arg)
            return ok
        if verb == "event":
            return self.resolve_event(int(arg))
        return False

    @classmethod
    def replay_record(cls, record: ReplayRecord, mod_pack: ModPack | None = None) -> GameEngine:
        """Deterministically replay a ReplayRecord from scratch."""
        engine = cls(seed=record.seed, max_depth=record.max_depth, mod_pack=mod_pack)
        for code in record.actions:
            engine.apply_action_code(code)
            if engine.state.status in (GameStatus.VICTORY, GameStatus.DEFEAT):
                break
        return engine
