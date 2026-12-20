"""Loader and validator for user-imported JSON/TOML mod packs."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

from rogue_signal.crafting import BASE_ITEMS
from rogue_signal.models import ModPack


def load_mod_pack(path: str | Path) -> ModPack:
    """Load and validate a .json or .toml custom encounter/crafting mod pack."""
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"Mod pack not found: {file_path}")

    suffix = file_path.suffix.lower()
    raw_text = file_path.read_text(encoding="utf-8")
    if suffix == ".json":
        payload = json.loads(raw_text)
    elif suffix == ".toml":
        payload = tomllib.loads(raw_text)
    else:
        raise ValueError(f"Unsupported mod format '{suffix}'. Use .json or .toml.")

    mod = ModPack.model_validate(payload)
    validate_mod_integrity(mod)
    return mod


def validate_mod_integrity(mod: ModPack) -> None:
    """Verify cross-references inside a mod pack (recipe items, drop tables, event grants)."""
    known_items = set(BASE_ITEMS.keys()) | {item.id for item in mod.items}

    for recipe in mod.recipes:
        if recipe.result_item_id not in known_items:
            raise ValueError(
                f"Recipe '{recipe.id}' references unknown result_item_id '{recipe.result_item_id}'."
            )
        for ing_id, qty in recipe.ingredients.items():
            if ing_id not in known_items:
                raise ValueError(
                    f"Recipe '{recipe.id}' references unknown ingredient '{ing_id}'."
                )
            if qty <= 0:
                raise ValueError(f"Recipe '{recipe.id}' ingredient '{ing_id}' quantity must be >= 1.")

    for enemy in mod.enemies:
        for drop_id in enemy.drop_table:
            if drop_id not in known_items:
                raise ValueError(
                    f"Enemy '{enemy.id}' drop_table references unknown item '{drop_id}'."
                )

    for event in mod.events:
        if not event.options:
            raise ValueError(f"Event '{event.id}' must define at least one option.")
        for opt in event.options:
            for item_id in opt.grant_items:
                if item_id not in known_items:
                    raise ValueError(
                        f"Event '{event.id}' option '{opt.id}' references unknown item '{item_id}'."
                    )
