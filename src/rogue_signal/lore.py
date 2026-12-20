"""Built-in offline procedural lore/event engine with optional OpenAI/Ollama-compatible narrator."""

from __future__ import annotations

import os
import random

import httpx

from rogue_signal.models import EventOption, ModPack, Point, RelayEvent


BUILTIN_RELAY_TEMPLATES: list[tuple[str, str, list[EventOption]]] = [
    (
        "ENCRYPTED BLACKBOX TERMINAL",
        "A humming transit terminal flashes a broken maintenance handshake. Residual power surges across its decryption bus.",
        [
            EventOption(
                id="extract_cipher",
                label="Crack Cipher Vault",
                description="Salvage a Cipher Core + Flux Capacitor (-3 HP shock).",
                hp_delta=-3,
                grant_items=["cipher_core", "capacitor"],
                score_delta=35,
            ),
            EventOption(
                id="siphon_shield",
                label="Siphon Capacitor Grid",
                description="Restore +10 Shield and +6 Signal Energy safely.",
                shield_delta=10,
                energy_delta=6,
                score_delta=20,
            ),
            EventOption(
                id="download_blueprint",
                label="Dump Sector Blueprint",
                description="Reveal the entire floor map and gain +15 Score.",
                reveal_map=True,
                score_delta=15,
            ),
        ],
    ),
    (
        "ABANDONED MED-DRONE DOCK",
        "A cracked telemetry kiosk still stores bio-gel canisters and tactical firmware updates behind an amber firewall.",
        [
            EventOption(
                id="patch_chassis",
                label="Run Auto-Repair Protocol",
                description="Restore +14 HP and gain a Nano Paste canister.",
                hp_delta=14,
                grant_items=["nano_paste"],
                score_delta=20,
            ),
            EventOption(
                id="overclock_bus",
                label="Flash Weapon Bus",
                description="Permanently gain +1 ATK and +4 Signal Energy.",
                atk_delta=1,
                energy_delta=4,
                score_delta=35,
            ),
            EventOption(
                id="strip_optics",
                label="Strip Sensor Array",
                description="Collect Optic Lens + Shield Coil and reveal floor map.",
                grant_items=["optic_lens", "shield_coil"],
                reveal_map=True,
                score_delta=25,
            ),
        ],
    ),
    (
        "GHOST OPERATOR BEACON",
        "An echo from a previous runner loops on frequency 94.7 MHz: 'Watch the Warden's yellow lock-on tiles—step sideways before the beam fires.'",
        [
            EventOption(
                id="claim_stash",
                label="Retrieve Dead-Drop Stash",
                description="Gain an Arc Grenade and +4 Shield.",
                shield_delta=4,
                grant_items=["arc_grenade"],
                score_delta=30,
            ),
            EventOption(
                id="sync_sonar",
                label="Synchronize Ghost Map",
                description="Reveal entire floor + restore +8 Signal Energy.",
                energy_delta=8,
                reveal_map=True,
                score_delta=25,
            ),
        ],
    ),
]

FLOOR_TRANSMISSIONS: dict[int, list[str]] = {
    1: [
        "SIGNAL LOCKED // Perimeter Sub-Net 01. Scavenge components and reach the descent shaft [>].",
        "UPLINK LIVE // Security drones detected on Sector 01. Craft tactical gear with [C].",
    ],
    2: [
        "DEPTH 02 // Encrypted Routing Layer. Watch for Laser Snipers telegraphing amber lock lines.",
        "SIGNAL INTERCEPT // Phase Phantoms patrol this deck. Use Ping Pulse [1] to scan ahead.",
    ],
    3: [
        "FINAL LAYER // CORE CITADEL. Eliminate CORE WARDEN MK-IX to sever the lock and escape!",
        "WARNING // High-output reactor signature detected ahead. Prepare EMP Shredder or Phase Dash!",
    ],
}

CRAFT_FLAVORS: dict[str, list[str]] = {
    "med_injector": [
        "Cold cyan bio-gel hisses as it seals torn armor conduits.",
        "Emergency field patch compiled from raw polymer and surge cells.",
    ],
    "arc_grenade": [
        "Overwound coils crackle with violet ozone—built to fry sentry optics.",
        "Compact shock canister tuned to disrupt automated shielding.",
    ],
    "rail_spike": [
        "A needle of coherent plasma balanced on a salvaged optical prism.",
        "Zero-recoil rail dart etched with an improvised firing circuit.",
    ],
    "phase_cloak": [
        "Refractive static folds around your silhouette like dead CRT snow.",
        "Short-burst optical jammer that erases your signature from lidar.",
    ],
    "aegis_battery": [
        "Layered magnetic windings hum with crisp defensive harmonics.",
        "Heavy backup cell that expands your tactical signal capacitor.",
    ],
    "overdrive_chip": [
        "Clock-unlocked silicon running dangerously hot at 4.8 THz.",
        "Illicit combat firmware boosting every kinetic discharge.",
    ],
    "emp_mine": [
        "A brutal wide-band pulse core forged specifically to crack boss shields.",
        "High-voltage shield breaker humming on an unstable resonant loop.",
    ],
}


class LoreNarrator:
    """Offline-first lore generator with optional OpenAI/Ollama-compatible HTTP enrichment."""

    def __init__(
        self,
        seed: int,
        mod_pack: ModPack | None = None,
        api_base: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        timeout_seconds: float = 3.5,
    ) -> None:
        self._rng = random.Random(seed * 31337 + 17)
        self._mod_pack = mod_pack
        self.api_base = (api_base or os.getenv("ROGUE_SIGNAL_API_BASE") or "").strip().rstrip("/")
        self.api_key = (api_key or os.getenv("ROGUE_SIGNAL_API_KEY") or "").strip()
        self.model = (model or os.getenv("ROGUE_SIGNAL_MODEL") or "llama3.2").strip()
        self.timeout_seconds = timeout_seconds

    @property
    def mode_label(self) -> str:
        return f"LLM:{self.model}" if self.api_base else "OFFLINE"

    def _query_llm(self, prompt: str, fallback: str) -> str:
        """Query an OpenAI/Ollama-compatible /chat/completions endpoint; always fall back cleanly."""
        if not self.api_base:
            return fallback
        url = f"{self.api_base}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": "You write crisp, punchy 1-sentence cyberpunk roguelike terminal transmissions under 130 characters.",
                },
                {"role": "user", "content": prompt},
            ],
            "max_tokens": 60,
            "temperature": 0.7,
        }
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.post(url, headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
                text = data["choices"][0]["message"]["content"].strip()
                return text[:160] if text else fallback
        except Exception:
            return fallback

    def floor_intro(self, depth: int) -> str:
        pool = FLOOR_TRANSMISSIONS.get(depth, FLOOR_TRANSMISSIONS[2])
        fallback = self._rng.choice(pool)
        return self._query_llm(f"Generate a 1-sentence cyber dungeon entry alert for floor {depth}.", fallback)

    def craft_flavor(self, item_id: str, item_name: str) -> str:
        pool = CRAFT_FLAVORS.get(item_id) or [f"Custom-forged {item_name} calibrated for subterranean combat."]
        fallback = self._rng.choice(pool)
        return self._query_llm(f"Describe a newly crafted cyberpunk roguelike item '{item_name}' in one vivid sentence.", fallback)

    def build_relay_event(self, depth: int, tile: Point) -> RelayEvent:
        templates: list[tuple[str, str, str, list[EventOption]]] = [
            (f"builtin_{idx}", title, body, opts)
            for idx, (title, body, opts) in enumerate(BUILTIN_RELAY_TEMPLATES)
        ]
        if self._mod_pack and self._mod_pack.events:
            for ev in self._mod_pack.events:
                templates.append((ev.id, ev.title, ev.transmission, list(ev.options)))

        ev_id, title, transmission, options = self._rng.choice(templates)
        enriched = self._query_llm(
            f"Rewrite this cyber-terminal discovery on floor {depth} in one tense sentence: {transmission}",
            transmission,
        )
        return RelayEvent(
            id=f"{ev_id}_{depth}_{tile.x}_{tile.y}",
            title=title,
            transmission=enriched,
            source_tile=tile,
            options=[opt.model_copy(deep=True) for opt in options],
        )
