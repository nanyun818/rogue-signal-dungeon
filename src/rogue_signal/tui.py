"""Interactive cyberpunk Textual TUI application for Rogue Signal Dungeon."""

from __future__ import annotations

from pathlib import Path

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Footer, Header, Label, RichLog, Static

from rogue_signal.bot import run_bot_step
from rogue_signal.engine import GameEngine
from rogue_signal.models import AbilityId, Direction, GameStatus, ItemKind, ModPack, RelayEvent
from rogue_signal.renderer import (
    format_log_entry,
    render_abilities_text,
    render_dungeon_text,
    render_inventory_text,
    render_vitals_text,
)


class CraftModal(ModalScreen[str | None]):
    """Interactive tactical crafting workbench modal."""

    BINDINGS = [Binding("escape", "dismiss_modal", "Close")]

    def __init__(self, engine: GameEngine) -> None:
        super().__init__()
        self.engine = engine

    def compose(self) -> ComposeResult:
        with Vertical(id="modal-box"):
            yield Label("⚙ TACTICAL CRAFTING WORKBENCH", id="modal-title")
            yield Label("Combine scavenged components into gadgets, heals & relics (free action):", id="modal-subtitle")
            with VerticalScroll(id="craft-list"):
                for recipe in self.engine.catalog.recipes:
                    result_item = self.engine.catalog.get_item(recipe.result_item_id)
                    can = self.engine.catalog.can_craft(self.engine.player.inventory, recipe)
                    ings = ", ".join(
                        f"{self.engine.catalog.get_item(k).name} x{v}"
                        for k, v in recipe.ingredients.items()
                    )
                    label = f"{'✓' if can else '✗'} {result_item.name} — {recipe.summary}  [{ings}]"
                    btn = Button(
                        label,
                        id=f"recipe-{recipe.id}",
                        variant="success" if can else "default",
                        disabled=not can,
                        classes="modal-item-btn",
                    )
                    yield btn
            yield Button("Close [ESC]", id="close-craft", variant="primary")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id or ""
        if btn_id == "close-craft":
            self.dismiss(None)
        elif btn_id.startswith("recipe-"):
            self.dismiss(btn_id.removeprefix("recipe-"))

    def action_dismiss_modal(self) -> None:
        self.dismiss(None)


class UseItemModal(ModalScreen[str | None]):
    """Modal selector for activating consumables, gadgets, and relics."""

    BINDINGS = [Binding("escape", "dismiss_modal", "Close")]

    def __init__(self, engine: GameEngine) -> None:
        super().__init__()
        self.engine = engine

    def compose(self) -> ComposeResult:
        usable = [
            stack
            for stack in self.engine.player.inventory
            if self.engine.catalog.get_item(stack.item_id).kind != ItemKind.COMPONENT
        ]
        with Vertical(id="modal-box"):
            yield Label("⚡ ACTIVATE TACTICAL GEAR", id="modal-title")
            with VerticalScroll(id="craft-list"):
                if not usable:
                    yield Label("No usable gadgets or consumables yet. Scavenge & press [C] to craft!", id="modal-subtitle")
                for stack in usable:
                    item_def = self.engine.catalog.get_item(stack.item_id)
                    yield Button(
                        f"{item_def.glyph} {item_def.name} (x{stack.quantity}) — {item_def.description}",
                        id=f"use-{stack.item_id}",
                        variant="warning",
                        classes="modal-item-btn",
                    )
            yield Button("Close [ESC]", id="close-use", variant="primary")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id or ""
        if btn_id == "close-use":
            self.dismiss(None)
        elif btn_id.startswith("use-"):
            self.dismiss(btn_id.removeprefix("use-"))

    def action_dismiss_modal(self) -> None:
        self.dismiss(None)


class EventModal(ModalScreen[int]):
    """Branching cyber-relay terminal dilemma modal."""

    def __init__(self, relay_event: RelayEvent) -> None:
        super().__init__()
        self.relay_event = relay_event

    def compose(self) -> ComposeResult:
        with Vertical(id="modal-box"):
            yield Label(f"📡 {self.relay_event.title}", id="modal-title")
            yield Label(self.relay_event.transmission, id="modal-subtitle")
            for idx, opt in enumerate(self.relay_event.options):
                yield Button(
                    f"[{idx + 1}] {opt.label} — {opt.description}",
                    id=f"opt-{idx}",
                    variant="success" if idx == 0 else "primary",
                    classes="modal-item-btn",
                )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id or ""
        if btn_id.startswith("opt-"):
            self.dismiss(int(btn_id.removeprefix("opt-")))


class HelpModal(ModalScreen[None]):
    """Tactical guide, glyph legend, and keybindings modal."""

    BINDINGS = [Binding("escape", "dismiss_modal", "Close"), Binding("question_mark", "dismiss_modal", "Close")]

    def compose(self) -> ComposeResult:
        guide = (
            "MOVEMENT & COMBAT\n"
            "  W/A/S/D or Arrows or H/J/K/L : Move / Bump-Attack adjacent hostiles\n"
            "  Space or .                   : Wait 1 turn (+2 Signal Energy)\n\n"
            "SIGNAL HACKING ABILITIES\n"
            "  [1] Ping Pulse  : Sonar reveals corridors & enemies through walls (3t)\n"
            "  [2] Phase Dash  : Blink 2 tiles in facing direction over hazards\n"
            "  [3] EMP Burst   : AoE shield shred + 2-turn STUN (radius 2)\n"
            "  [4] Overclock   : Next melee strike deals 2x DMG + gain 4 Shield\n\n"
            "CRAFTING & UTILITIES\n"
            "  [C] Craft Bench   [U] Use Item   [B] Auto-Bot Step\n"
            "  [F5] Save JSON    [R] Reboot Run  [Q] Quit\n\n"
            "MAP LEGEND\n"
            "  @ Operator   # Bulkhead   > Descent Shaft   & Signal Relay   ^ Arc Hazard\n"
            "  ! Amber Telegraph (DODGE!)   d Drone   S Sentinel   R Sniper   P Phantom   W CORE WARDEN"
        )
        with Vertical(id="modal-box"):
            yield Label("? ROGUE SIGNAL DUNGEON — TACTICAL MANUAL", id="modal-title")
            yield Static(guide, id="help-body")
            yield Button("Close [ESC]", id="close-help", variant="primary")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(None)

    def action_dismiss_modal(self) -> None:
        self.dismiss(None)


class RogueSignalApp(App[None]):
    """Full-featured Textual TUI for Rogue Signal Dungeon."""

    TITLE = "ROGUE SIGNAL DUNGEON"
    SUB_TITLE = "Cyber-Terminal Roguelike"

    CSS = """
    Screen {
        background: #0b0f17;
        color: #e2e8f0;
    }

    #main-grid {
        height: 1fr;
        padding: 0 1;
    }

    #map-panel {
        width: 2fr;
        height: 100%;
        border: heavy #00f5d4;
        background: #0f172a;
        padding: 0 1;
    }

    #dungeon-view {
        width: 100%;
        height: 1fr;
        content-align: center middle;
    }

    #map-legend {
        height: 1;
        color: #64748b;
        text-align: center;
    }

    #sidebar {
        width: 36;
        height: 100%;
        margin-left: 1;
    }

    .side-card {
        border: round #38bdf8;
        background: #0f172a;
        padding: 0 1;
        margin-bottom: 1;
    }

    #vitals-card {
        height: auto;
    }

    #abilities-card {
        height: auto;
    }

    #inventory-card {
        height: 1fr;
    }

    #log-panel {
        height: 9;
        border: round #a855f7;
        background: #0f172a;
        margin: 0 1;
        padding: 0 1;
    }

    ModalScreen {
        align: center middle;
        background: rgba(5, 8, 15, 0.82);
    }

    #modal-box {
        width: 78;
        max-height: 85%;
        border: double #00f5d4;
        background: #0f172a;
        padding: 1 2;
    }

    #modal-title {
        color: #00f5d4;
        text-style: bold;
        margin-bottom: 1;
    }

    #modal-subtitle {
        color: #cbd5e1;
        margin-bottom: 1;
    }

    #craft-list {
        height: auto;
        max-height: 16;
        margin-bottom: 1;
    }

    .modal-item-btn {
        width: 100%;
        margin-bottom: 1;
    }

    #help-body {
        color: #cbd5e1;
        margin-bottom: 1;
    }
    """

    BINDINGS = [
        Binding("w,up,k", "move('up')", "Up", show=False),
        Binding("s,down,j", "move('down')", "Down", show=False),
        Binding("a,left,h", "move('left')", "Left", show=False),
        Binding("d,right,l", "move('right')", "Right", show=False),
        Binding("space,full_stop", "move('wait')", "Wait"),
        Binding("1", "ability('ping_pulse')", "1:Ping"),
        Binding("2", "ability('phase_dash')", "2:Dash"),
        Binding("3", "ability('emp_burst')", "3:EMP"),
        Binding("4", "ability('overclock')", "4:Overclock"),
        Binding("c", "open_craft", "Craft"),
        Binding("u", "open_use", "Use"),
        Binding("b", "bot_step", "Bot"),
        Binding("f5", "save_snapshot", "Save"),
        Binding("r", "restart_run", "Reboot"),
        Binding("question_mark", "open_help", "Help"),
        Binding("q", "quit", "Quit"),
    ]

    def __init__(
        self,
        seed: int = 2026,
        max_depth: int = 3,
        mod_pack: ModPack | None = None,
        engine: GameEngine | None = None,
        save_path: Path | None = None,
        api_base: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
    ) -> None:
        super().__init__()
        self._seed = seed
        self._max_depth = max_depth
        self._mod_pack = mod_pack
        self._api_base = api_base
        self._api_key = api_key
        self._model = model
        self._save_path = save_path or Path("saves/latest_run.json")
        self.engine = engine or GameEngine(
            seed=seed,
            max_depth=max_depth,
            mod_pack=mod_pack,
            api_base=api_base,
            api_key=api_key,
            model=model,
        )
        self._rendered_log_count = 0

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        with Horizontal(id="main-grid"):
            with Vertical(id="map-panel"):
                yield Static(id="dungeon-view")
                yield Static(
                    "@ You | # Wall | > Stairs | & Relay | ^ Hazard | ! Dodge | d/S/R/P/W Hostiles",
                    id="map-legend",
                )
            with Vertical(id="sidebar"):
                yield Static(id="vitals-card", classes="side-card")
                yield Static(id="abilities-card", classes="side-card")
                yield Static(id="inventory-card", classes="side-card")
        yield RichLog(id="log-panel", highlight=False, markup=False, wrap=True)
        yield Footer()

    def on_mount(self) -> None:
        self.sub_title = f"Seed #{self.engine.state.seed} | Lore: {self.engine.state.lore_mode}"
        self.refresh_ui()

    def refresh_ui(self) -> None:
        self.query_one("#dungeon-view", Static).update(render_dungeon_text(self.engine))
        self.query_one("#vitals-card", Static).update(render_vitals_text(self.engine))
        self.query_one("#abilities-card", Static).update(render_abilities_text(self.engine))
        self.query_one("#inventory-card", Static).update(render_inventory_text(self.engine))

        log_widget = self.query_one("#log-panel", RichLog)
        logs = self.engine.state.logs
        if self._rendered_log_count > len(logs):
            log_widget.clear()
            self._rendered_log_count = 0
        for entry in logs[self._rendered_log_count :]:
            log_widget.write(format_log_entry(entry.turn, entry.category, entry.message))
        self._rendered_log_count = len(logs)

        if self.engine.state.status == GameStatus.AWAITING_EVENT and self.engine.state.active_event:
            if not isinstance(self.screen, EventModal):
                self.push_screen(EventModal(self.engine.state.active_event), self._handle_event_choice)

    def _handle_event_choice(self, option_index: int | None) -> None:
        if option_index is not None:
            self.engine.resolve_event(option_index)
        self.refresh_ui()

    def action_move(self, direction_name: str) -> None:
        self.engine.step(Direction(direction_name))
        self.refresh_ui()

    def action_ability(self, ability_name: str) -> None:
        self.engine.use_ability(AbilityId(ability_name))
        self.refresh_ui()

    def action_open_craft(self) -> None:
        if self.engine.state.status != GameStatus.PLAYING:
            return
        self.push_screen(CraftModal(self.engine), self._handle_craft_choice)

    def _handle_craft_choice(self, recipe_id: str | None) -> None:
        if recipe_id:
            self.engine.craft_recipe(recipe_id)
        self.refresh_ui()

    def action_open_use(self) -> None:
        if self.engine.state.status != GameStatus.PLAYING:
            return
        self.push_screen(UseItemModal(self.engine), self._handle_use_choice)

    def _handle_use_choice(self, item_id: str | None) -> None:
        if item_id:
            self.engine.use_item(item_id)
        self.refresh_ui()

    def action_bot_step(self) -> None:
        run_bot_step(self.engine)
        self.refresh_ui()

    def action_save_snapshot(self) -> None:
        self.engine.save_to_file(self._save_path)
        self.refresh_ui()

    def action_restart_run(self) -> None:
        self._seed += 1
        self.engine = GameEngine(
            seed=self._seed,
            max_depth=self._max_depth,
            mod_pack=self._mod_pack,
            api_base=self._api_base,
            api_key=self._api_key,
            model=self._model,
        )
        self._rendered_log_count = 0
        self.query_one("#log-panel", RichLog).clear()
        self.sub_title = f"Seed #{self.engine.state.seed} | Lore: {self.engine.state.lore_mode}"
        self.refresh_ui()

    def action_open_help(self) -> None:
        self.push_screen(HelpModal())
