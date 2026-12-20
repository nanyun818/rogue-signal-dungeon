"""Item catalog and deterministic tactical crafting system for Rogue Signal Dungeon."""

from __future__ import annotations

from rogue_signal.models import CraftRecipe, InventoryStack, ItemDef, ItemKind, ModPack


BASE_ITEMS: dict[str, ItemDef] = {
    # Scavengeable crafting components
    "capacitor": ItemDef(
        id="capacitor",
        name="Flux Capacitor",
        kind=ItemKind.COMPONENT,
        glyph="c",
        color="#38bdf8",
        description="High-density charge cell scavenged from security drones.",
    ),
    "optic_lens": ItemDef(
        id="optic_lens",
        name="Optic Lens",
        kind=ItemKind.COMPONENT,
        glyph="o",
        color="#c084fc",
        description="Precision coherent prism used for laser targeting and cloaking.",
    ),
    "shield_coil": ItemDef(
        id="shield_coil",
        name="Shield Coil",
        kind=ItemKind.COMPONENT,
        glyph="s",
        color="#60a5fa",
        description="Magnetic containment winding that absorbs kinetic and arc pulses.",
    ),
    "cipher_core": ItemDef(
        id="cipher_core",
        name="Cipher Core",
        kind=ItemKind.COMPONENT,
        glyph="k",
        color="#f59e0b",
        description="Encrypted logic die capable of rewriting tactical firmware.",
    ),
    "nano_paste": ItemDef(
        id="nano_paste",
        name="Nano Paste",
        kind=ItemKind.COMPONENT,
        glyph="n",
        color="#34d399",
        description="Self-assembling polymer gel for rapid chassis reconstruction.",
    ),
    # Crafted / usable tactical gear
    "med_injector": ItemDef(
        id="med_injector",
        name="Med-Injector",
        kind=ItemKind.CONSUMABLE,
        glyph="+",
        color="#22c55e",
        description="Restores 16 HP and stabilizes neural feedback.",
        heal_hp=16,
    ),
    "arc_grenade": ItemDef(
        id="arc_grenade",
        name="Arc Grenade",
        kind=ItemKind.GADGET,
        glyph="*",
        color="#f97316",
        description="Detonates in radius 2 around you for 10 shock DMG + 2-turn STUN.",
        damage=10,
        aoe_radius=2,
        stun_turns=2,
    ),
    "phase_cloak": ItemDef(
        id="phase_cloak",
        name="Phase Cloak",
        kind=ItemKind.GADGET,
        glyph="~",
        color="#a855f7",
        description="Grants 4 turns of optical stealth and restores +4 Signal Energy.",
        stealth_turns=4,
        gain_energy=4,
    ),
    "rail_spike": ItemDef(
        id="rail_spike",
        name="Rail Spike",
        kind=ItemKind.GADGET,
        glyph="/",
        color="#facc15",
        description="Fires a piercing 14 DMG bolt at the nearest visible threat (range 6).",
        damage=14,
        range_tiles=6,
    ),
    "aegis_battery": ItemDef(
        id="aegis_battery",
        name="Aegis Battery",
        kind=ItemKind.CONSUMABLE,
        glyph="]",
        color="#38bdf8",
        description="Restores +12 Shield and permanently adds +2 Max Signal Energy.",
        gain_shield=12,
        gain_energy=4,
        permanent_max_energy=2,
    ),
    "overdrive_chip": ItemDef(
        id="overdrive_chip",
        name="Overdrive Chip",
        kind=ItemKind.RELIC,
        glyph="^",
        color="#f43f5e",
        description="Permanently upgrades Attack by +2 and restores +5 Signal Energy.",
        permanent_atk=2,
        gain_energy=5,
    ),
    "emp_mine": ItemDef(
        id="emp_mine",
        name="EMP Shredder",
        kind=ItemKind.GADGET,
        glyph="!",
        color="#fb7185",
        description="Strips 14 Shield from all threats within radius 3 and deals 8 DMG + 2 STUN.",
        damage=8,
        aoe_radius=3,
        stun_turns=2,
        shield_shred=14,
    ),
}


BASE_RECIPES: list[CraftRecipe] = [
    CraftRecipe(
        id="craft_med_injector",
        result_item_id="med_injector",
        ingredients={"nano_paste": 1, "capacitor": 1},
        summary="Heal +16 HP",
    ),
    CraftRecipe(
        id="craft_arc_grenade",
        result_item_id="arc_grenade",
        ingredients={"capacitor": 1, "shield_coil": 1},
        summary="10 AoE DMG + 2t STUN",
    ),
    CraftRecipe(
        id="craft_rail_spike",
        result_item_id="rail_spike",
        ingredients={"optic_lens": 1, "capacitor": 1},
        summary="14 Ranged Piercing DMG",
    ),
    CraftRecipe(
        id="craft_phase_cloak",
        result_item_id="phase_cloak",
        ingredients={"optic_lens": 1, "cipher_core": 1},
        summary="4t Stealth + 4 ENG",
    ),
    CraftRecipe(
        id="craft_aegis_battery",
        result_item_id="aegis_battery",
        ingredients={"shield_coil": 1, "nano_paste": 1},
        summary="+12 Shield & +2 Max ENG",
    ),
    CraftRecipe(
        id="craft_overdrive_chip",
        result_item_id="overdrive_chip",
        ingredients={"cipher_core": 1, "capacitor": 1},
        summary="Permanent +2 ATK",
    ),
    CraftRecipe(
        id="craft_emp_mine",
        result_item_id="emp_mine",
        ingredients={"shield_coil": 1, "cipher_core": 1},
        summary="Shred 14 Boss Shield + STUN",
    ),
]


class CraftingCatalog:
    """Merged catalog of built-in items/recipes plus optional user mod pack additions."""

    def __init__(self, mod_pack: ModPack | None = None) -> None:
        self.items: dict[str, ItemDef] = dict(BASE_ITEMS)
        self.recipes: list[CraftRecipe] = list(BASE_RECIPES)
        if mod_pack is not None:
            for item in mod_pack.items:
                self.items[item.id] = item
            existing_ids = {r.id for r in self.recipes}
            for recipe in mod_pack.recipes:
                if recipe.id in existing_ids:
                    self.recipes = [recipe if r.id == recipe.id else r for r in self.recipes]
                else:
                    self.recipes.append(recipe)

    def get_item(self, item_id: str) -> ItemDef:
        if item_id not in self.items:
            raise KeyError(f"Unknown item_id: {item_id}")
        return self.items[item_id]

    def get_recipe(self, recipe_id: str) -> CraftRecipe | None:
        for recipe in self.recipes:
            if recipe.id == recipe_id:
                return recipe
        return None

    def count_item(self, inventory: list[InventoryStack], item_id: str) -> int:
        for stack in inventory:
            if stack.item_id == item_id:
                return stack.quantity
        return 0

    def can_craft(self, inventory: list[InventoryStack], recipe: CraftRecipe) -> bool:
        return all(
            self.count_item(inventory, ing_id) >= needed
            for ing_id, needed in recipe.ingredients.items()
        )

    def craftable_recipes(self, inventory: list[InventoryStack]) -> list[CraftRecipe]:
        return [recipe for recipe in self.recipes if self.can_craft(inventory, recipe)]

    def add_item(
        self,
        inventory: list[InventoryStack],
        item_id: str,
        quantity: int = 1,
        custom_flavor: str = "",
    ) -> None:
        for stack in inventory:
            if stack.item_id == item_id:
                stack.quantity += quantity
                if custom_flavor and not stack.custom_flavor:
                    stack.custom_flavor = custom_flavor
                return
        inventory.append(InventoryStack(item_id=item_id, quantity=quantity, custom_flavor=custom_flavor))

    def consume_item(self, inventory: list[InventoryStack], item_id: str, quantity: int = 1) -> bool:
        for idx, stack in enumerate(inventory):
            if stack.item_id == item_id and stack.quantity >= quantity:
                stack.quantity -= quantity
                if stack.quantity == 0:
                    inventory.pop(idx)
                return True
        return False

    def execute_craft(
        self,
        inventory: list[InventoryStack],
        recipe_id: str,
        custom_flavor: str = "",
    ) -> tuple[bool, str, ItemDef | None]:
        recipe = self.get_recipe(recipe_id)
        if recipe is None:
            return False, f"Unknown recipe '{recipe_id}'.", None
        if not self.can_craft(inventory, recipe):
            missing = [
                f"{self.get_item(ing).name} x{need - self.count_item(inventory, ing)}"
                for ing, need in recipe.ingredients.items()
                if self.count_item(inventory, ing) < need
            ]
            return False, f"Missing components: {', '.join(missing)}.", None
        for ing_id, needed in recipe.ingredients.items():
            self.consume_item(inventory, ing_id, needed)
        result_def = self.get_item(recipe.result_item_id)
        self.add_item(inventory, result_def.id, 1, custom_flavor=custom_flavor)
        return True, f"Forged {result_def.name} ({recipe.summary}).", result_def
