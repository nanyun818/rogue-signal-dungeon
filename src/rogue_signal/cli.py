"""Typer + Rich CLI entrypoint for playing, demoing, inspecting seeds, and validating mods."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.live import Live
from rich.panel import Panel
from rich.table import Table

from rogue_signal.bot import run_bot_step
from rogue_signal.dungeon import generate_floor
from rogue_signal.engine import GameEngine
from rogue_signal.models import GameStatus, ModPack, ReplayRecord
from rogue_signal.mods import load_mod_pack
from rogue_signal.renderer import render_blueprint_text, render_dungeon_text, render_vitals_text
from rogue_signal.tui import RogueSignalApp

app = typer.Typer(
    name="rogue-signal",
    help="Rogue Signal Dungeon — Cyber-terminal roguelike with procedural maps, FOV, crafting & boss fights.",
    no_args_is_help=True,
)
console = Console()


def _maybe_load_mod(mod_path: Optional[Path]) -> ModPack | None:
    if mod_path is None:
        return None
    return load_mod_pack(mod_path)


@app.command()
def play(
    seed: int = typer.Option(2026, "--seed", "-s", help="Deterministic integer dungeon seed."),
    depth: int = typer.Option(3, "--max-depth", "-d", min=1, max=5, help="Total dungeon floors before Boss."),
    mod: Optional[Path] = typer.Option(None, "--mod", "-m", help="Path to custom .json or .toml mod pack."),
    load: Optional[Path] = typer.Option(None, "--load", "-l", help="Resume from a saved JSON snapshot."),
    save_path: Path = typer.Option(Path("saves/latest_run.json"), "--save-path", help="Destination for F5 quick-save."),
    api_base: Optional[str] = typer.Option(None, "--llm-url", help="Optional OpenAI/Ollama-compatible base URL."),
    model: Optional[str] = typer.Option(None, "--llm-model", help="Optional LLM model name for live flavor text."),
) -> None:
    """Launch the full interactive Textual cyberpunk roguelike TUI."""
    mod_pack = _maybe_load_mod(mod)
    engine: GameEngine | None = None
    if load is not None:
        engine = GameEngine.load_from_file(load, mod_pack=mod_pack, api_base=api_base, model=model)

    tui = RogueSignalApp(
        seed=seed,
        max_depth=depth,
        mod_pack=mod_pack,
        engine=engine,
        save_path=save_path,
        api_base=api_base,
        model=model,
    )
    tui.run()


@app.command()
def demo(
    seed: int = typer.Option(2026, "--seed", "-s", help="Dungeon seed for autonomous showcase."),
    turns: int = typer.Option(80, "--turns", "-t", min=10, max=400, help="Maximum bot steps to simulate."),
    mod: Optional[Path] = typer.Option(None, "--mod", "-m", help="Optional mod pack to load in demo mode."),
    headless: bool = typer.Option(False, "--headless", help="Run at full speed without live frame delay."),
    delay: float = typer.Option(0.06, "--delay", help="Seconds per frame in live animated demo mode."),
    export_replay: Optional[Path] = typer.Option(None, "--export-replay", help="Optional path to save replay JSON."),
) -> None:
    """Run an out-of-the-box autonomous tactical bot playthrough (live or headless)."""
    mod_pack = _maybe_load_mod(mod)
    engine = GameEngine(seed=seed, max_depth=3, mod_pack=mod_pack)

    if headless:
        for _ in range(turns):
            if engine.state.status in (GameStatus.VICTORY, GameStatus.DEFEAT):
                break
            run_bot_step(engine)
    else:
        with Live(console=console, refresh_per_second=15) as live:
            for _ in range(turns):
                if engine.state.status in (GameStatus.VICTORY, GameStatus.DEFEAT):
                    break
                action = run_bot_step(engine)
                panel = Panel(
                    render_dungeon_text(engine),
                    title=f"ROGUE SIGNAL DEMO // Seed {seed} | Depth {engine.state.depth} | Turn {engine.state.turn} | {action}",
                    border_style="#00f5d4",
                )
                live.update(panel)
                time.sleep(delay)

    console.print(Panel(render_dungeon_text(engine), title="Final Tactical Snapshot", border_style="#38bdf8"))
    console.print(Panel(render_vitals_text(engine), title="Run Telemetry", border_style="#a855f7"))

    summary = Table(title="Demo Run Summary", border_style="#00f5d4")
    summary.add_column("Metric", style="bold cyan")
    summary.add_column("Value", style="white")
    summary.add_row("Seed", str(engine.state.seed))
    summary.add_row("Outcome", engine.state.status.value.upper())
    summary.add_row("Depth Reached", f"{engine.state.depth}/{engine.state.max_depth}")
    summary.add_row("Turns Taken", str(engine.state.turn))
    summary.add_row("Enemies Defeated", str(engine.state.enemies_defeated))
    summary.add_row("Items Crafted", str(engine.state.items_crafted))
    summary.add_row("Relays Hacked", str(engine.state.relays_hacked))
    summary.add_row("Final Score", str(engine.state.score))
    console.print(summary)

    if export_replay is not None:
        engine.export_replay(export_replay)
        console.print(f"[green]Replay exported to {export_replay}[/green]")


@app.command("inspect-seed")
def inspect_seed(
    seed: int = typer.Option(2026, "--seed", "-s", help="Dungeon seed to inspect."),
    depth: int = typer.Option(1, "--depth", "-d", min=1, max=3, help="Floor depth (1-3, 3 = Boss Citadel)."),
    mod: Optional[Path] = typer.Option(None, "--mod", "-m", help="Optional mod pack."),
) -> None:
    """Preview a deterministic dungeon floor blueprint and room telemetry."""
    mod_pack = _maybe_load_mod(mod)
    floor = generate_floor(seed=seed, depth=depth, max_depth=3, mod_pack=mod_pack)
    console.print(
        Panel(
            render_blueprint_text(floor),
            title=f"Dungeon Blueprint // Seed #{seed} · Depth {depth} ({len(floor.rooms)} Rooms)",
            border_style="#00f5d4",
        )
    )
    tbl = Table(title="Room & Encounter Manifest", border_style="#38bdf8")
    tbl.add_column("Room #", style="cyan")
    tbl.add_column("Archetype", style="magenta")
    tbl.add_column("Label", style="white")
    tbl.add_column("Size", style="green")
    for rm in floor.rooms:
        tbl.add_row(str(rm.id), rm.kind.value, rm.label, f"{rm.width}x{rm.height}")
    console.print(tbl)
    console.print(
        f"Enemies: [bold red]{len(floor.enemies)}[/bold red] | "
        f"Loot Nodes: [bold yellow]{len(floor.items)}[/bold yellow] | "
        f"Spawn: ({floor.spawn_pos.x},{floor.spawn_pos.y}) -> Stairs: ({floor.stairs_pos.x},{floor.stairs_pos.y})"
    )


@app.command("validate-mod")
def validate_mod(
    mod_path: Path = typer.Argument(..., help="Path to a .json or .toml mod pack to validate."),
) -> None:
    """Validate a custom JSON/TOML mod pack against the Pydantic schema & item references."""
    mod = load_mod_pack(mod_path)
    console.print(f"[bold green]VALID MOD PACK:[/bold green] {mod.name} v{mod.version} by {mod.author}")
    console.print(
        f"  Items: {len(mod.items)} | Recipes: {len(mod.recipes)} | "
        f"Enemies: {len(mod.enemies)} | Relay Events: {len(mod.events)}"
    )


@app.command()
def replay(
    replay_path: Path = typer.Argument(..., help="Path to a saved replay .json file."),
    mod: Optional[Path] = typer.Option(None, "--mod", "-m", help="Optional mod pack used during recording."),
) -> None:
    """Deterministically replay and verify a recorded run file."""
    mod_pack = _maybe_load_mod(mod)
    raw = json.loads(replay_path.read_text(encoding="utf-8"))
    record = ReplayRecord.model_validate(raw)
    replayed = GameEngine.replay_record(record, mod_pack=mod_pack)
    matched = (
        replayed.state.turn == record.final_turn
        and replayed.state.score == record.final_score
        and replayed.state.status == record.final_status
    )
    badge = "[bold green]VERIFIED DETERMINISTIC MATCH[/bold green]" if matched else "[bold red]STATE DIVERGENCE[/bold red]"
    console.print(f"{badge} — Seed {record.seed}, {len(record.actions)} actions")
    console.print(
        f"  Recorded: turn={record.final_turn} score={record.final_score} status={record.final_status.value}\n"
        f"  Replayed: turn={replayed.state.turn} score={replayed.state.score} status={replayed.state.status.value}"
    )
    if not matched:
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
